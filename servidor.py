
import argparse
import os
import random
import socket
import threading
import time
from datetime import datetime

from comun.protocolo import (
    enviar_mensaje,
    recibir_mensaje,
    enviar_udp,
    recibir_udp,
)

# ==================================================
# CONFIGURACIÓN
# ==================================================

HOST = os.getenv("HOST", "0.0.0.0")
PORT_TCP = int(os.getenv("PORT_TCP", "5001"))
PORT_ADMIN = int(os.getenv("PORT_ADMIN", "5002"))
PORT_UDP = int(os.getenv("PORT_UDP", "6000"))

CAP_A = int(os.getenv("CAP_A", "4"))
CAP_B = int(os.getenv("CAP_B", "4"))
CAP_C = int(os.getenv("CAP_C", "4"))

PERDIDA = float(os.getenv("PERDIDA", "0"))

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "parkups")
DB_USER = os.getenv("DB_USER", "parkups")
DB_PASSWORD = os.getenv("DB_PASSWORD", "parkups123")

# ==================================================
# ESTADO COMPARTIDO
# ==================================================

lock = threading.RLock()
udp = None
secuencia = 0
siguiente_zona = 0

zonas = {
    "A": {"capacidad": CAP_A, "ocupados": 0, "bloqueada": False},
    "B": {"capacidad": CAP_B, "ocupados": 0, "bloqueada": False},
    "C": {"capacidad": CAP_C, "ocupados": 0, "bloqueada": False},
}

garitas = {}
paneles = set()
historial_memoria = []
zonas_orden = ["A", "B", "C"]


# ==================================================
# BASE DE DATOS POSTGRESQL
# ==================================================

def obtener_conexion_db():
    try:
        import psycopg2

        return psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            connect_timeout=3,
        )
    except Exception as error:
        print(f"[DB] No se pudo conectar: {error}")
        return None


def guardar_evento(evento, resultado, motivo=""):
    registro = {
        "tipo_evento": evento.get("tipo", "EVENTO"),
        "placa": evento.get("placa", ""),
        "tipo_vehiculo": evento.get("vehiculo", ""),
        "zona": evento.get("zona", ""),
        "garita": evento.get("garita", ""),
        "movimiento": evento.get("mov", ""),
        "marca_tiempo": datetime.now().isoformat(timespec="seconds"),
        "resultado": resultado,
        "motivo": motivo,
    }

    with lock:
        historial_memoria.append(registro)

    conexion = obtener_conexion_db()

    if conexion is None:
        return

    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            INSERT INTO eventos
            (tipo_evento, placa, tipo_vehiculo, zona, garita,
             movimiento, resultado, motivo)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                registro["tipo_evento"],
                registro["placa"],
                registro["tipo_vehiculo"],
                registro["zona"],
                registro["garita"],
                registro["movimiento"],
                registro["resultado"],
                registro["motivo"],
            ),
        )
        conexion.commit()
        cursor.close()
        print("[DB] Evento guardado correctamente.")

    except Exception as error:
        conexion.rollback()
        print(f"[DB] Error guardando evento: {error}")

    finally:
        conexion.close()


def consultar_historial(limite=20):
    conexion = obtener_conexion_db()

    if conexion is None:
        with lock:
            return historial_memoria[-limite:]

    try:
        cursor = conexion.cursor()
        cursor.execute(
            """
            SELECT tipo_evento, placa, tipo_vehiculo, zona, garita,
                   movimiento, marca_tiempo, resultado, motivo
            FROM eventos
            ORDER BY id DESC
            LIMIT %s
            """,
            (limite,),
        )

        filas = cursor.fetchall()
        columnas = [columna[0] for columna in cursor.description]
        cursor.close()

        resultado = []

        for fila in filas:
            registro = dict(zip(columnas, fila))

            if isinstance(registro["marca_tiempo"], datetime):
                registro["marca_tiempo"] = (
                    registro["marca_tiempo"].isoformat()
                )

            resultado.append(registro)

        return resultado

    except Exception as error:
        print(f"[DB] Error consultando historial: {error}")
        with lock:
            return historial_memoria[-limite:]

    finally:
        conexion.close()


# ==================================================
# ESTADO DEL SISTEMA
# ==================================================

def obtener_estado():
    with lock:
        return {
            "tipo": "ESTADO",
            "seq": secuencia,
            "zonas": {
                nombre: datos.copy()
                for nombre, datos in zonas.items()
            },
            "garitas": {
                nombre: {
                    clave: valor
                    for clave, valor in datos.items()
                    if clave != "ultimo_latido"
                }
                for nombre, datos in garitas.items()
            },
        }


def enviar_estados():
    if udp is None:
        return

    estado = obtener_estado()

    with lock:
        destinos = list(paneles)

    for destino in destinos:
        # La pérdida simulada afecta las actualizaciones UDP al panel.
        if random.random() < PERDIDA:
            print(f"[UDP] Actualización simulada como perdida: {destino}")
            continue

        try:
            enviar_udp(udp, estado, destino)
        except OSError as error:
            print(f"[UDP] Error enviando estado a {destino}: {error}")


# ==================================================
# ASIGNACIÓN DE ZONAS A GARITAS
# ==================================================

def asignar_zona():
    global siguiente_zona

    with lock:
        zona = zonas_orden[siguiente_zona % len(zonas_orden)]
        siguiente_zona += 1
        return zona


def registrar_latido(mensaje):
    global secuencia

    nombre = mensaje.get("garita", "garita")
    zona = str(mensaje.get("zona", "AUTO")).upper()

    with lock:
        if zona == "AUTO" or zona not in zonas:
            if nombre in garitas:
                zona = garitas[nombre]["zona"]
            else:
                zona = asignar_zona()

        garitas[nombre] = {
            "zona": zona,
            "estado": "ACTIVA",
            "ultimo_latido": time.time(),
        }

        secuencia += 1

    print(f"[LATIDO] Garita {nombre} activa en zona {zona}")
    enviar_estados()


# ==================================================
# PROCESAMIENTO DE EVENTOS DE GARITAS
# ==================================================

def procesar_evento(evento):
    global secuencia

    nombre = evento.get("garita", "garita")
    zona = str(evento.get("zona", "AUTO")).upper()
    movimiento = str(evento.get("mov", "")).upper()
    placa = evento.get("placa", "")

    with lock:
        if zona == "AUTO" or zona not in zonas:
            if nombre in garitas:
                zona = garitas[nombre]["zona"]
            else:
                zona = asignar_zona()

        motivo = ""

        if zona not in zonas:
            motivo = "ZONA_INVALIDA"

        elif zonas[zona]["bloqueada"]:
            motivo = "ZONA_BLOQUEADA"

        elif movimiento == "ENTRADA":
            if zonas[zona]["ocupados"] >= zonas[zona]["capacidad"]:
                motivo = "ZONA_LLENA"
            else:
                zonas[zona]["ocupados"] += 1

        elif movimiento == "SALIDA":
            if zonas[zona]["ocupados"] <= 0:
                motivo = "ZONA_VACIA"
            else:
                zonas[zona]["ocupados"] -= 1

        else:
            motivo = "MOVIMIENTO_INVALIDO"

        if nombre not in garitas:
            garitas[nombre] = {
                "zona": zona,
                "estado": "ACTIVA",
                "ultimo_latido": time.time(),
            }
        else:
            garitas[nombre]["zona"] = zona
            garitas[nombre]["estado"] = "ACTIVA"
            garitas[nombre]["ultimo_latido"] = time.time()

        secuencia += 1

    aceptado = motivo == ""
    resultado = "ACEPTADO" if aceptado else "RECHAZADO"

    guardar_evento(evento, resultado, motivo)

    respuesta = {
        "tipo": "ACK" if aceptado else "NACK",
        "resultado": resultado,
        "zona": zona,
        "placa": placa,
        "motivo": motivo,
    }

    print(
        f"[EVENTO] {movimiento} | Placa {placa} | "
        f"Zona {zona} | {resultado} | {motivo}"
    )

    enviar_estados()
    return respuesta


def manejar_garita(mensaje):
    if mensaje.get("tipo") != "EVENTO":
        return {
            "tipo": "ERROR",
            "motivo": "MENSAJE_INVALIDO",
        }

    return procesar_evento(mensaje)


# ==================================================
# COMANDOS DEL ADMINISTRADOR
# ==================================================

def administrar(comando):
    global secuencia

    tipo = str(
        comando.get("tipo", comando.get("comando", ""))
    ).strip().upper()

    equivalencias = {
        "CONSULTAR_ESTADO": "CONSULTAR",
        "VER_ESTADO": "CONSULTAR",
        "VER_CAPACIDAD": "CAPACIDAD",
        "CONSULTAR_CAPACIDAD": "CAPACIDAD",
        "BLOQUEAR_ZONA": "BLOQUEAR",
        "DESBLOQUEAR_ZONA": "DESBLOQUEAR",
    }

    tipo = equivalencias.get(tipo, tipo)

    print(f"[ADMIN] Comando recibido: {comando}")
    print(f"[ADMIN] Tipo reconocido: {tipo}")

    if tipo == "CONSULTAR":
        estado = obtener_estado()

        # El administrador actual espera zonas y garitas directamente.
        return {
            "tipo": "ESTADO",
            "zonas": estado["zonas"],
            "garitas": estado["garitas"],
            "seq": estado["seq"],
        }

    elif tipo == "CAPACIDAD":
        return {
            "tipo": "OK",
            "zonas": obtener_estado()["zonas"],
        }

    elif tipo == "BLOQUEAR":
        zona = str(comando.get("zona", "")).strip().upper()

        if zona not in zonas:
            return {"tipo": "ERROR", "motivo": "ZONA_INVALIDA"}

        with lock:
            zonas[zona]["bloqueada"] = True
            secuencia += 1

        enviar_estados()

        return {
            "tipo": "OK",
            "mensaje": f"Zona {zona} bloqueada",
        }

    elif tipo == "DESBLOQUEAR":
        zona = str(comando.get("zona", "")).strip().upper()

        if zona not in zonas:
            return {"tipo": "ERROR", "motivo": "ZONA_INVALIDA"}

        with lock:
            zonas[zona]["bloqueada"] = False
            secuencia += 1

        enviar_estados()

        return {
            "tipo": "OK",
            "mensaje": f"Zona {zona} desbloqueada",
        }

    elif tipo == "HISTORIAL":
        try:
            limite = int(comando.get("limite", 20))
            limite = max(1, min(limite, 100))
        except (TypeError, ValueError):
            limite = 20

        return {
            "tipo": "OK",
            "historial": consultar_historial(limite),
        }

    return {
        "tipo": "ERROR",
        "motivo": "COMANDO_DESCONOCIDO",
    }


def manejar_admin(mensaje):
    return administrar(mensaje)


# ==================================================
# CONEXIONES TCP
# ==================================================

def atender_cliente(conexion, direccion, procesar):
    print(f"[TCP] Cliente conectado: {direccion}")

    try:
        while True:
            mensaje = recibir_mensaje(conexion)
            respuesta = procesar(mensaje)
            enviar_mensaje(conexion, respuesta)

    except (ConnectionError, OSError):
        pass

    except Exception as error:
        print(f"[TCP] Error con {direccion}: {error}")

    finally:
        conexion.close()
        print(f"[TCP] Cliente desconectado: {direccion}")


def iniciar_tcp(puerto, procesar, nombre):
    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor.bind((HOST, puerto))
    servidor.listen(50)

    print(f"[TCP] {nombre} escuchando en {HOST}:{puerto}")

    while True:
        conexion, direccion = servidor.accept()

        hilo = threading.Thread(
            target=atender_cliente,
            args=(conexion, direccion, procesar),
            daemon=True,
        )
        hilo.start()


# ==================================================
# COMUNICACIÓN UDP: PANEL Y LATIDOS
# ==================================================

def manejar_udp():
    print(f"[UDP] Escuchando en {HOST}:{PORT_UDP}")

    while True:
        try:
            mensaje, direccion = recibir_udp(udp)
            tipo = str(mensaje.get("tipo", "")).upper()

            if tipo == "SUSCRIBIR":
                with lock:
                    paneles.add(direccion)

                print(f"[PANEL] Suscripción recibida: {direccion}")

                # Enviar el primer estado sin aplicar pérdida simulada.
                enviar_udp(udp, obtener_estado(), direccion)

            elif tipo == "LATIDO":
                registrar_latido(mensaje)

        except Exception as error:
            print(f"[UDP] Error recibiendo datagrama: {error}")


def iniciar_udp():
    global udp

    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    udp.bind((HOST, PORT_UDP))

    hilo = threading.Thread(
        target=manejar_udp,
        daemon=True,
    )
    hilo.start()


# ==================================================
# DETECCIÓN DE GARITAS INACTIVAS
# ==================================================

def monitorear_garitas():
    global secuencia

    while True:
        time.sleep(3)
        ahora = time.time()
        hubo_cambios = False

        with lock:
            for nombre, datos in garitas.items():
                tiempo_sin_latido = ahora - datos["ultimo_latido"]

                if (
                    datos["estado"] == "ACTIVA"
                    and tiempo_sin_latido > 10
                ):
                    datos["estado"] = "INACTIVA"
                    datos["tiempo_inactivo"] = round(
                        tiempo_sin_latido, 1
                    )

                    print(f"[FALLO] Garita {nombre} INACTIVA")
                    secuencia += 1
                    hubo_cambios = True

        if hubo_cambios:
            enviar_estados()


# ==================================================
# INICIO DEL SERVIDOR
# ==================================================

def iniciar():
    global HOST, PORT_TCP, PORT_ADMIN, PORT_UDP, PERDIDA

    parser = argparse.ArgumentParser(
        description="Servidor central ParkUPS"
    )

    parser.add_argument("--host", default=HOST)
    parser.add_argument("--port-tcp", type=int, default=PORT_TCP)
    parser.add_argument("--port-admin", type=int, default=PORT_ADMIN)
    parser.add_argument("--port-udp", type=int, default=PORT_UDP)
    parser.add_argument("--cap-a", type=int, default=CAP_A)
    parser.add_argument("--cap-b", type=int, default=CAP_B)
    parser.add_argument("--cap-c", type=int, default=CAP_C)
    parser.add_argument("--perdida", type=float, default=PERDIDA)

    args = parser.parse_args()

    HOST = args.host
    PORT_TCP = args.port_tcp
    PORT_ADMIN = args.port_admin
    PORT_UDP = args.port_udp
    PERDIDA = max(0.0, min(1.0, args.perdida))

    zonas["A"]["capacidad"] = args.cap_a
    zonas["B"]["capacidad"] = args.cap_b
    zonas["C"]["capacidad"] = args.cap_c

    iniciar_udp()

    threading.Thread(
        target=iniciar_tcp,
        args=(PORT_TCP, manejar_garita, "Garitas"),
        daemon=True,
    ).start()

    threading.Thread(
        target=iniciar_tcp,
        args=(PORT_ADMIN, manejar_admin, "Administración"),
        daemon=True,
    ).start()

    threading.Thread(
        target=monitorear_garitas,
        daemon=True,
    ).start()

    print("[PARKUPS] Servidor central iniciado correctamente.")

    while True:
        time.sleep(1)


if __name__ == "__main__":
    iniciar()
