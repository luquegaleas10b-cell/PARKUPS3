
import json
import socket
import struct


def enviar_mensaje(sock, mensaje):
    datos = json.dumps(mensaje, ensure_ascii=False).encode("utf-8")
    cabecera = struct.pack("!I", len(datos))
    sock.sendall(cabecera + datos)


def recibir_mensaje(sock):
    def recibir_bytes(cantidad):
        datos = bytearray()

        while len(datos) < cantidad:
            parte = sock.recv(cantidad - len(datos))

            if not parte:
                raise ConnectionError("La conexión TCP se cerró.")

            datos.extend(parte)

        return bytes(datos)

    cabecera = recibir_bytes(4)
    longitud = struct.unpack("!I", cabecera)[0]

    if longitud <= 0 or longitud > 10_000_000:
        raise ValueError("Longitud de mensaje inválida.")

    datos = recibir_bytes(longitud)
    return json.loads(datos.decode("utf-8"))


def enviar_udp(sock, mensaje, destino):
    datos = json.dumps(mensaje, ensure_ascii=False).encode("utf-8")
    sock.sendto(datos, destino)


def recibir_udp(sock):
    datos, direccion = sock.recvfrom(65535)
    mensaje = json.loads(datos.decode("utf-8"))
    return mensaje, direccion
