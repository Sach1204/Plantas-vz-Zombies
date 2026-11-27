"""Descubrimiento de la IP del backend para placas ESP32 en la misma LAN.

La placa emite un broadcast UDP con ``PETICION`` y este servicio le responde con
la IP que el backend usa en esa red. Así la ESP32 puede reconfigurarse sola
cuando cambia la IP del PC, sin recompilar ni escribir comandos en el monitor.
"""

import socket
import threading

PETICION = b"MATERA_BUSCAR_BACKEND_V1"
PREFIJO_RESPUESTA = "MATERA_BACKEND|"
PUERTO_DESCUBRIMIENTO = 5001
PUERTO_HTTP = 5000


def construir_respuesta(ip, puerto=PUERTO_HTTP):
    """Devuelve el mensaje UDP que recibe la ESP32."""
    return f"{PREFIJO_RESPUESTA}http://{ip}:{puerto}".encode("utf-8")


def ip_hacia(destino):
    """IP local usada para llegar a ``destino`` (sin depender de DNS ni Internet)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sondeo:
        sondeo.connect((destino, 9))
        return sondeo.getsockname()[0]


def atender_peticiones(socket_udp, puerto_http=PUERTO_HTTP):
    while True:
        datos, origen = socket_udp.recvfrom(1024)
        if not datos.startswith(PETICION):
            continue
        try:
            ip = ip_hacia(origen[0])
        except OSError as error:
            print(f"[Descubrimiento] No pude resolver la IP local: {error}", flush=True)
            continue
        respuesta = construir_respuesta(ip, puerto_http)
        socket_udp.sendto(respuesta, origen)
        print(f"[Descubrimiento] {origen[0]} -> {respuesta.decode('utf-8')}", flush=True)


def iniciar_servidor_descubrimiento(
    puerto=PUERTO_DESCUBRIMIENTO,
    puerto_http=PUERTO_HTTP,
):
    """Arranca el respondedor UDP en un hilo daemon.

    Se llama desde ``run.py``. Si el puerto está ocupado, el backend sigue
    funcionando y la ESP32 conserva la URL guardada o el valor de ``config.h``.
    """
    try:
        socket_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        socket_udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        socket_udp.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        socket_udp.bind(("0.0.0.0", puerto))
    except OSError as error:
        print(f"[Descubrimiento] No se pudo escuchar en UDP/{puerto}: {error}", flush=True)
        return None

    hilo = threading.Thread(
        target=atender_peticiones,
        args=(socket_udp, puerto_http),
        daemon=True,
        name="descubrimiento-backend",
    )
    hilo.start()
    print(f"[Descubrimiento] Escuchando UDP/{puerto} para ESP32", flush=True)
    return hilo
