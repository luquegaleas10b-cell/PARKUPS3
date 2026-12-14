
import os
import socket

from comun.protocolo import enviar_mensaje, recibir_mensaje


HOST = os.getenv("HOST", "127.0.0.1")
PORT_ADMIN = int(os.getenv("PORT_ADMIN", "5002"))


def conectar():
    cliente = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    cliente.settimeout(10)
    cliente.connect((HOST, PORT_ADMIN))
    return cliente


def enviar_comando(cliente, comando):
    enviar_mensaje(cliente, comando)
    return recibir_mensaje(cliente)


def mostrar_respuesta(respuesta):
    print("\n--- RESPUESTA DEL SERVIDOR ---")
    print(respuesta)

    if respuesta.get("tipo") == "ESTADO":
        print("\nESTADO DE LAS ZONAS")

        for zona, datos in respuesta.get("zonas", {}).items():
            print(
                f"Zona {zona}: "
                f"{datos['ocupados']} ocupados de "
                f"{datos['capacidad']} espacios"
            )

        print("\nESTADO DE LAS GARITAS")

        for nombre, datos in respuesta.get("garitas", {}).items():
            print(
                f"{nombre}: zona {datos['zona']} - "
                f"{datos['estado']}"
            )


def main():
    print("[ADMIN] Conectando al servidor...")

    try:
        with conectar() as cliente:
            print("[ADMIN] Conexión establecida.")

            while True:
                print("\n========== PARKUPS ADMIN ==========")
                print("1. Consultar estado")
                print("2. Consultar capacidades")
                print("3. Bloquear zona")
                print("4. Desbloquear zona")
                print("5. Consultar historial")
                print("6. Salir")

                opcion = input("Seleccione una opción: ").strip()

                if opcion == "1":
                    comando = {"tipo": "CONSULTAR"}

                elif opcion == "2":
                    comando = {"tipo": "CAPACIDAD"}

                elif opcion == "3":
                    zona = input("Ingrese la zona (A, B o C): ").upper()
                    comando = {
                        "tipo": "BLOQUEAR",
                        "zona": zona
                    }

                elif opcion == "4":
                    zona = input("Ingrese la zona (A, B o C): ").upper()
                    comando = {
                        "tipo": "DESBLOQUEAR",
                        "zona": zona
                    }

                elif opcion == "5":
                    limite = input("Cantidad de registros (20 por defecto): ")
                    limite = int(limite) if limite.isdigit() else 20

                    comando = {
                        "tipo": "HISTORIAL",
                        "limite": limite
                    }

                elif opcion == "6":
                    print("[ADMIN] Cerrando programa.")
                    break

                else:
                    print("Opción no válida.")
                    continue

                try:
                    respuesta = enviar_comando(cliente, comando)
                    mostrar_respuesta(respuesta)

                except (ConnectionError, OSError, ValueError) as error:
                    print("[ADMIN] Error de comunicación:", error)
                    break

    except (ConnectionRefusedError, TimeoutError, OSError) as error:
        print("[ADMIN] No se pudo conectar con el servidor:", error)


if __name__ == "__main__":
    main()
