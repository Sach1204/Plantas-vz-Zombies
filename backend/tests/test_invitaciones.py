import pytest
from app import create_app


@pytest.fixture
def entorno(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": str(tmp_path / "matera.sqlite3"),
            "JWT_SECRET": "invitaciones-test-secret",
            "DEVICE_CONFIG_PATH": None,
        }
    )
    cliente = app.test_client()
    dueno = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "dueno@example.com", "contrasena": "contrasena-123"},
    ).get_json()
    amigo = cliente.post(
        "/api/v1/auth/registro",
        json={"email": "amigo@example.com", "contrasena": "contrasena-456"},
    ).get_json()
    planta = cliente.post(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {dueno['token']}"},
        json={"nombre": "Mi Potos", "especie": "potos"},
    ).get_json()
    return cliente, dueno, amigo, planta


def invitar(cliente, dueno, planta, email="amigo@example.com"):
    return cliente.post(
        f"/api/v1/plantas/{planta['id']}/colaboradores",
        headers={"Authorization": f"Bearer {dueno['token']}"},
        json={"email": email},
    )


def test_invitacion_pendiente_no_da_acceso(entorno):
    cliente, dueno, amigo, planta = entorno

    assert invitar(cliente, dueno, planta).status_code == 201

    res_plantas = cliente.get(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_plantas.get_json()["plantas"] == []

    res_estado = cliente.get(
        f"/api/v1/plantas/{planta['id']}/estado",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_estado.status_code == 403

    res_lecturas = cliente.get(
        f"/api/v1/plantas/{planta['id']}/lecturas",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_lecturas.status_code == 403


def test_aceptar_invitacion_da_acceso_de_solo_lectura(entorno):
    cliente, dueno, amigo, planta = entorno
    invitar(cliente, dueno, planta)

    res_aceptar = cliente.post(
        f"/api/v1/invitaciones/{planta['id']}/aceptar",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_aceptar.status_code == 200

    res_plantas = cliente.get(
        "/api/v1/plantas",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    visibles = res_plantas.get_json()["plantas"]
    assert [item["id"] for item in visibles] == [planta["id"]]
    assert visibles[0]["es_propietario"] is False

    res_estado = cliente.get(
        f"/api/v1/plantas/{planta['id']}/estado",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_estado.status_code == 200

    res_lecturas = cliente.get(
        f"/api/v1/plantas/{planta['id']}/lecturas",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_lecturas.status_code == 200

    res_invitaciones = cliente.get(
        "/api/v1/invitaciones",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_invitaciones.get_json()["invitaciones"] == []

    # El cuidador no puede administrar la planta ni invitar a otros
    assert cliente.put(
        f"/api/v1/plantas/{planta['id']}",
        headers={"Authorization": f"Bearer {amigo['token']}"},
        json={"nombre": "Hackeada", "especie": "potos"},
    ).status_code == 403
    assert cliente.get(
        f"/api/v1/plantas/{planta['id']}/credenciales",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    ).status_code == 403
    assert cliente.post(
        f"/api/v1/plantas/{planta['id']}/colaboradores",
        headers={"Authorization": f"Bearer {amigo['token']}"},
        json={"email": "otro@example.com"},
    ).status_code == 403


def test_rechazar_invitacion_no_da_acceso_pero_permite_reenviar(entorno):
    cliente, dueno, amigo, planta = entorno

    assert invitar(cliente, dueno, planta).status_code == 201
    res_rechazar = cliente.post(
        f"/api/v1/invitaciones/{planta['id']}/rechazar",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_rechazar.status_code == 200

    res_estado = cliente.get(
        f"/api/v1/plantas/{planta['id']}/estado",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert res_estado.status_code == 403

    assert invitar(cliente, dueno, planta).status_code == 201
    res_pendientes = cliente.get(
        "/api/v1/invitaciones",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    assert len(res_pendientes.get_json()["invitaciones"]) == 1

    assert cliente.post(
        f"/api/v1/invitaciones/{planta['id']}/aceptar",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    ).status_code == 200


def test_no_se_puede_invitar_dos_veces_al_mismo_cuidador(entorno):
    cliente, dueno, amigo, planta = entorno

    assert invitar(cliente, dueno, planta).status_code == 201
    cliente.post(
        f"/api/v1/invitaciones/{planta['id']}/aceptar",
        headers={"Authorization": f"Bearer {amigo['token']}"},
    )
    res_duplicada = invitar(cliente, dueno, planta)
    assert res_duplicada.status_code == 400
    assert res_duplicada.get_json()["error"] == "YA_ES_COLABORADOR"


def test_no_se_puede_invitar_al_propietario(entorno):
    cliente, dueno, _amigo, planta = entorno

    res = invitar(cliente, dueno, planta, email="dueno@example.com")
    assert res.status_code == 400
    assert res.get_json()["error"] == "NO_PUEDES_INVITARTE_A_TI_MISMO"
