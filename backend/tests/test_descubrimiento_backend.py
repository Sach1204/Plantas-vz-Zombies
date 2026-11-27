import socket

from app.infrastructure.network.descubrimiento_backend import (
    PETICION,
    PREFIJO_RESPUESTA,
    construir_respuesta,
    iniciar_servidor_descubrimiento,
)


def test_construir_respuesta_incluye_ip_y_puerto():
    assert construir_respuesta("172.20.10.2") == b"MATERA_BACKEND|http://172.20.10.2:5000"
    assert construir_respuesta("10.0.0.5", 8080) == b"MATERA_BACKEND|http://10.0.0.5:8080"


def test_el_backend_responde_el_broadcast_de_la_esp32():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as temporal:
        temporal.bind(("127.0.0.1", 0))
        puerto = temporal.getsockname()[1]

    hilo = iniciar_servidor_descubrimiento(puerto=puerto)
    assert hilo is not None

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cliente:
        cliente.settimeout(3)
        cliente.sendto(PETICION, ("127.0.0.1", puerto))
        datos, _ = cliente.recvfrom(1024)

    assert datos.startswith(PREFIJO_RESPUESTA.encode("utf-8"))
    assert datos.decode("utf-8").endswith(":5000")
