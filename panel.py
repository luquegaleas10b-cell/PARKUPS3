
import os
import socket
import time

from comun.protocolo import enviar_udp, recibir_udp


HOST = os.getenv("HOST", "127.0.0.1")
PORT_UDP = int(os.getenv("PORT_UDP", "6000"))


def mostrar_estado(mensaje):
    print("\n========== PANEL PARKUPS ==========")

    for zona, datos in mensaje.get("zonas", {}).items():
        ocupados = datos.get("ocupados", 0)
        capacidad = datos.get("capacidad", 0)
        disponibles = datos.get("disponibles", capacidad - ocupados)
        bloqueada = datos.get("bloqueada", False)

        estado = "BLOQUEADA" if bloqueada else "DISPONIBLE"

        print(
            f"Zona {zona}: {ocupados}/{capacidad} ocupados | "
            f"{disponibles} disponibles | {estado}"
        )

    print("\nGARITAS")

    for nombre, datos in mensaje.get("garitas", {}).items():
        print(
            f"{nombre}: zona {datos.get('zona')} - "
            f"{datos.get('estado')}"
        )

    print("===================================")


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(5)

    destino = (HOST, PORT_UDP)
    ultima_secuencia = -1

    print("[PANEL] Suscribiendo al servidor...")

    try:
        while True:
            try:
                enviar_udp(
                    sock,
                    {"tipo": "SUSCRIBIR"},
                    destino
                )

                mensaje, direccion = recibir_udp(sock)

                if mensaje.get("tipo") != "ESTADO":
                    continue

                secuencia = mensaje.get("seq", 0)

                if ultima_secuencia >= 0 and secuencia > ultima_secuencia + 1:
                    perdidos = secuencia - ultima_secuencia - 1
                    print(f"[PANEL] Actualizaciones no recibidas: {perdidos}")

                ultima_secuencia = secuencia
                mostrar_estado(mensaje)

            except socket.timeout:
                print("[PANEL] Sin actualización. Reintentando...")
                time.sleep(2)

            except (OSError, ValueError) as error:
                print("[PANEL] Error:", error)
                time.sleep(2)

    except KeyboardInterrupt:
        print("\n[PANEL] Cerrando panel.")

    finally:
        sock.close()


if __name__ == "__main__":
    main()
