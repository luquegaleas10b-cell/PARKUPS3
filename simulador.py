
import os
import time
import socket
import random
import threading
import argparse

from comun.protocolo import (
    enviar_mensaje,
    recibir_mensaje,
    enviar_udp
)


HOST = os.getenv("HOST", "127.0.0.1")
PORT_TCP = int(os.getenv("PORT_TCP", "5001"))
PORT_UDP = int(os.getenv("PORT_UDP", "6000"))

GARITA = os.getenv("GARITA", socket.gethostname())
ZONA = os.getenv("ZONA", "A").upper()
TASA = float(os.getenv("TASA", "2"))


def enviar_latidos(detener, zona):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    while not detener.is_set():
        mensaje = {
            "tipo": "LATIDO",
            "garita": GARITA,
            "zona": zona,
            "ts": time.time()
        }

        try:
            enviar_udp(sock, mensaje, (HOST, PORT_UDP))
        except OSError as error:
            print("[GARITA] Error enviando latido:", error)

        detener.wait(2)

    sock.close()


def generar_placa():
    letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return (
        random.choice(letras)
        + random.choice(letras)
        + random.choice(letras)
        + "-"
        + str(random.randint(1000, 9999))
    )


def main():
    parser = argparse.ArgumentParser(
        description="Simulador de garita ParkUPS"
    )

    parser.add_argument("--zona", default=ZONA)
    parser.add_argument("--tasa", type=float, default=TASA)
    parser.add_argument("--cantidad", type=int, default=0)

    args = parser.parse_args()

    zona = args.zona.upper()

    detener = threading.Event()

    hilo = threading.Thread(
        target=enviar_latidos,
        args=(detener, zona),
        daemon=True
    )
    hilo.start()

    cliente = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    cliente.settimeout(10)

    contador = 0

    try:
        cliente.connect((HOST, PORT_TCP))
        print(f"[GARITA] {GARITA} conectada. Zona: {zona}")

        while args.cantidad <= 0 or contador < args.cantidad:
            movimiento = random.choice(["ENTRADA", "SALIDA"])

            evento = {
                "tipo": "EVENTO",
                "garita": GARITA,
                "zona": zona,
                "mov": movimiento,
                "placa": generar_placa(),
                "vehiculo": random.choice([
                    "AUTOMOVIL",
                    "MOTOCICLETA",
                    "CAMIONETA"
                ]),
                "ts": time.time()
            }

            enviar_mensaje(cliente, evento)
            respuesta = recibir_mensaje(cliente)

            print(
                f"[GARITA] {movimiento} - "
                f"{evento['placa']} - "
                f"Respuesta: {respuesta}"
            )

            contador += 1
            time.sleep(max(0.1, 60 / args.tasa))

    except KeyboardInterrupt:
        print("\n[GARITA] Simulación detenida.")

    except (ConnectionError, OSError, ValueError) as error:
        print("[GARITA] Error de comunicación:", error)

    finally:
        detener.set()
        cliente.close()


if __name__ == "__main__":
    main()
