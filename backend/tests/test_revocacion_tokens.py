from datetime import datetime, timezone

import jwt
import pytest

from app import create_app


@pytest.fixture
def entorno(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "matera.sqlite3"),
            "JWT_SECRET": "revocacion-test-secret",
            "DEVICE_CONFIG_PATH": str(tmp_path / "config.h"),
        }
    )
    cliente = app.test_client()
    usuario = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "revocacion@example.com", "contrasena": "contrasena-segura"},
    ).get_json()
    planta = cliente.post(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {usuario['token']}"},
        json={"nombre": "Potos", "especie": "sansevieria"},
    ).get_json()
    return app, cliente, usuario["token"], planta


def _headers_dispositivo(planta, token=None):
    return {"Authorization": f"Bearer {token or planta['token_dispositivo']}"}


def _enviar_lectura(cliente, planta, token=None):
    return cliente.post(
        f"/api/dispositivos/{planta['dispositivo_id']}/lecturas",
        headers=_headers_dispositivo(planta, token),
        json={
            "dispositivo_id": planta["dispositivo_id"],
            "especie": planta["especie"],
            "marca_temporal": datetime.now(timezone.utc).isoformat(),
            "humedad": 45,
            "luz": 700,
            "temperatura": 22,
        },
    )


def test_rotar_credenciales_revoca_token_anterior(entorno):
    _, cliente, token_usuario, planta = entorno
    token_original = planta["token_dispositivo"]

    assert _enviar_lectura(cliente, planta).status_code == 201

    respuesta = cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {token_usuario}"},
    )
    assert respuesta.status_code == 200
    credenciales = respuesta.get_json()
    assert credenciales["token_dispositivo"] != token_original
    assert credenciales["version_token"] == 1

    rechazada = _enviar_lectura(cliente, planta, token_original)
    assert rechazada.status_code == 401
    assert rechazada.get_json()["error"] == "TOKEN_REVOCADO"

    aceptada = _enviar_lectura(cliente, planta, credenciales["token_dispositivo"])
    assert aceptada.status_code == 201


def test_get_credenciales_no_rota_token(entorno):
    _, cliente, token_usuario, planta = entorno
    token_original = planta["token_dispositivo"]

    respuesta = cliente.get(
        f"/api/v1/plantas/{planta['id']}/credenciales",
        headers={"Authorization": f"Bearer {token_usuario}"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["token_dispositivo"] == token_original
    assert respuesta.get_json()["version_token"] == 0
    assert _enviar_lectura(cliente, planta, token_original).status_code == 201


def test_token_heredado_sin_version_sigue_siendo_valido_hasta_rotar(entorno):
    app, cliente, token_usuario, planta = entorno
    claims = jwt.decode(
        planta["token_dispositivo"],
        options={"verify_signature": False},
    )
    claims.pop("ver", None)
    token_heredado = jwt.encode(claims, app.config["JWT_SECRET"], algorithm="HS256")

    assert _enviar_lectura(cliente, planta, token_heredado).status_code == 201

    cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {token_usuario}"},
    )
    rechazada = _enviar_lectura(cliente, planta, token_heredado)
    assert rechazada.status_code == 401
    assert rechazada.get_json()["error"] == "TOKEN_REVOCADO"


def test_solo_el_dueno_puede_rotar_credenciales(entorno):
    _, cliente, _, planta = entorno
    otro = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "otro@example.com", "contrasena": "contrasena-segura"},
    ).get_json()

    respuesta = cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {otro['token']}"},
    )

    assert respuesta.status_code == 403
    assert _enviar_lectura(cliente, planta).status_code == 201


def test_editar_planta_no_invalida_token_vigente(entorno):
    _, cliente, token_usuario, planta = entorno
    credenciales = cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {token_usuario}"},
    ).get_json()

    respuesta = cliente.put(
        f"/api/v1/plantas/{planta['id']}",
        headers={"Authorization": f"Bearer {token_usuario}"},
        json={"nombre": "Potos editado", "especie": "sansevieria"},
    )
    assert respuesta.status_code == 200

    lectura = _enviar_lectura(cliente, planta, credenciales["token_dispositivo"])
    assert lectura.status_code == 201


def test_rotar_credenciales_actualiza_config_h(entorno, tmp_path):
    _, cliente, token_usuario, planta = entorno

    respuesta = cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {token_usuario}"},
    )
    assert respuesta.status_code == 200
    token_nuevo = respuesta.get_json()["token_dispositivo"]

    contenido = (tmp_path / "config.h").read_text(encoding="utf-8")
    assert f'#define DEVICE_TOKEN "{token_nuevo}"' in contenido
    assert planta["token_dispositivo"] not in contenido


def test_dispositivo_puede_renovar_su_token_con_la_clave_de_arranque(entorno):
    _, cliente, _, planta = entorno

    respuesta = cliente.post(
        f"/api/dispositivos/{planta['dispositivo_id']}/token",
        headers={"X-Device-Key": planta["device_key"]},
    )

    assert respuesta.status_code == 200
    token = respuesta.get_json()["token_dispositivo"]
    assert _enviar_lectura(cliente, planta, token).status_code == 201


def test_dispositivo_no_puede_renovar_token_con_clave_incorrecta(entorno):
    _, cliente, _, planta = entorno

    respuesta = cliente.post(
        f"/api/dispositivos/{planta['dispositivo_id']}/token",
        headers={"X-Device-Key": "clave-incorrecta"},
    )

    assert respuesta.status_code == 403


def test_tras_rotar_el_dispositivo_renueva_el_token_automaticamente(entorno):
    _, cliente, token_usuario, planta = entorno
    cliente.post(
        f"/api/v1/plantas/{planta['id']}/credenciales/rotar",
        headers={"Authorization": f"Bearer {token_usuario}"},
    )

    assert _enviar_lectura(cliente, planta).status_code == 401

    respuesta = cliente.post(
        f"/api/dispositivos/{planta['dispositivo_id']}/token",
        headers={"X-Device-Key": planta["device_key"]},
    )
    token_nuevo = respuesta.get_json()["token_dispositivo"]

    assert token_nuevo != planta["token_dispositivo"]
    assert _enviar_lectura(cliente, planta, token_nuevo).status_code == 201
