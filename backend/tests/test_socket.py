from datetime import datetime, timezone

import pytest

from app import create_app
from app.presentation.controllers.socket_controller import (
    NAMESPACE_DISPOSITIVOS,
    socketio,
)


@pytest.fixture
def entorno(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "matera.sqlite3"),
            "JWT_SECRET": "socket-test-secret",
            "DEVICE_CONFIG_PATH": None,
        }
    )
    cliente = app.test_client()
    usuario = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "socket@example.com", "contrasena": "contrasena-segura"},
    ).get_json()
    planta = cliente.post(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {usuario['token']}"},
        json={"nombre": "Potos en vivo", "especie": "sansevieria"},
    ).get_json()
    return app, cliente, usuario, planta


def conectar(app, cliente, usuario):
    ws = socketio.test_client(
        app,
        auth={"token": usuario["token"]},
        flask_test_client=cliente,
    )
    assert ws.is_connected()
    return ws


def test_socket_rechaza_conexion_sin_token(entorno):
    app, cliente, _, _ = entorno

    ws = socketio.test_client(app, flask_test_client=cliente)

    assert not ws.is_connected()


def test_socket_emite_lectura_del_sensor_a_suscritos(entorno):
    app, cliente, usuario, planta = entorno
    ws = conectar(app, cliente, usuario)

    respuesta = ws.emit(
        "suscribir_planta",
        {"planta_id": planta["id"]},
        callback=True,
    )
    assert respuesta["ok"] is True

    lectura = cliente.post(
        f"/api/dispositivos/{planta['dispositivo_id']}/lecturas",
        headers={"Authorization": f"Bearer {planta['token_dispositivo']}"},
        json={
            "dispositivo_id": planta["dispositivo_id"],
            "especie": planta["especie"],
            "marca_temporal": datetime.now(timezone.utc).isoformat(),
            "humedad": 0,
            "luz": 700,
            "temperatura": 22,
        },
    )
    assert lectura.status_code == 201

    eventos = [
        evento
        for evento in ws.get_received()
        if evento["name"] == "lectura_registrada"
    ]
    assert len(eventos) == 1
    payload = eventos[0]["args"][0]
    assert payload["planta_id"] == planta["id"]
    assert payload["lectura"]["origen"] == "SENSOR"
    assert payload["diagnostico"]["estado"] == "EN_RIESGO"


def test_socket_permite_suscribirse_a_colaboradores(entorno):
    app, cliente, usuario, planta = entorno
    colaborador = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "colaborador@example.com", "contrasena": "contrasena-segura"},
    ).get_json()
    cliente.post(
        f"/api/v1/plantas/{planta['id']}/colaboradores",
        headers={"Authorization": f"Bearer {usuario['token']}"},
        json={"email": "colaborador@example.com"},
    )
    cliente.post(
        f"/api/v1/invitaciones/{planta['id']}/aceptar",
        headers={"Authorization": f"Bearer {colaborador['token']}"},
    )
    ws = conectar(app, cliente, colaborador)

    respuesta = ws.emit(
        "suscribir_planta",
        {"planta_id": planta["id"]},
        callback=True,
    )

    assert respuesta["ok"] is True


def test_socket_no_suscribe_plantas_de_otros_usuarios(entorno):
    app, cliente, usuario, planta = entorno
    otro = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "ajeno@example.com", "contrasena": "contrasena-segura"},
    ).get_json()
    ws = conectar(app, cliente, otro)

    respuesta = ws.emit(
        "suscribir_planta",
        {"planta_id": planta["id"]},
        callback=True,
    )

    assert respuesta["ok"] is False
    assert respuesta["error"] == "ACCESO_DENEGADO"


def conectar_dispositivo(app, cliente, planta):
    ws = socketio.test_client(
        app,
        namespace=NAMESPACE_DISPOSITIVOS,
        auth={"token": planta["token_dispositivo"]},
        flask_test_client=cliente,
    )
    assert ws.is_connected(NAMESPACE_DISPOSITIVOS)
    return ws


def datos_lectura(planta):
    return {
        "dispositivo_id": planta["dispositivo_id"],
        "especie": planta["especie"],
        "marca_temporal": datetime.now(timezone.utc).isoformat(),
        "humedad": 0,
        "luz": 700,
        "temperatura": 22,
    }


def test_socket_dispositivo_rechaza_conexion_sin_token(entorno):
    app, cliente, _, _ = entorno

    ws = socketio.test_client(
        app,
        namespace=NAMESPACE_DISPOSITIVOS,
        flask_test_client=cliente,
    )

    assert not ws.is_connected(NAMESPACE_DISPOSITIVOS)


def test_socket_dispositivo_reporta_lectura_y_notifica(entorno):
    app, cliente, usuario, planta = entorno
    observador = conectar(app, cliente, usuario)
    assert observador.emit(
        "suscribir_planta",
        {"planta_id": planta["id"]},
        callback=True,
    )["ok"]
    dispositivo = conectar_dispositivo(app, cliente, planta)

    respuesta = dispositivo.emit(
        "lectura",
        datos_lectura(planta),
        namespace=NAMESPACE_DISPOSITIVOS,
        callback=True,
    )

    assert respuesta["ok"] is True
    assert respuesta["estado"] == "EN_RIESGO"
    eventos = [
        evento
        for evento in observador.get_received()
        if evento["name"] == "lectura_registrada"
    ]
    assert len(eventos) == 1
    assert eventos[0]["args"][0]["planta_id"] == planta["id"]


def test_socket_dispositivo_rechaza_token_revocado(entorno):
    app, cliente, usuario, planta = entorno
    dispositivo = conectar_dispositivo(app, cliente, planta)
    cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {usuario['token']}"},
    )

    respuesta = dispositivo.emit(
        "lectura",
        datos_lectura(planta),
        namespace=NAMESPACE_DISPOSITIVOS,
        callback=True,
    )

    assert respuesta["ok"] is False
    assert respuesta["error"] == "TOKEN_REVOCADO"


def test_socket_dispositivo_recibe_planta_nueva(entorno):
    app, cliente, usuario, planta = entorno
    dispositivo = conectar_dispositivo(app, cliente, planta)

    creada = cliente.post(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {usuario['token']}"},
        json={"nombre": "Planta nueva", "especie": "potos"},
    ).get_json()

    eventos = [
        evento
        for evento in dispositivo.get_received(NAMESPACE_DISPOSITIVOS)
        if evento["name"] == "planta_asignada"
    ]
    assert len(eventos) == 1
    datos = eventos[0]["args"][0]
    assert datos["dispositivo_id"] == creada["dispositivo_id"]
    assert datos["device_key"] == creada["device_key"]
    assert datos["especie"] == "potos"
