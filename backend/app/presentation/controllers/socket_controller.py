from flask import current_app, request
from flask_socketio import SocketIO, disconnect, join_room, leave_room

from app.domain.entities.usuario_id import UsuarioId
from app.domain.exceptions import (
    AccesoDenegado,
    DominioError,
    RecursoNoEncontrado,
    TokenInvalido,
)
from app.presentation.lecturas_dispositivo import registrar_lectura_dispositivo
from app.presentation.serializers import diagnostico_a_json, lectura_a_json

NAMESPACE_DISPOSITIVOS = "/dispositivos"

socketio = SocketIO()
_sesiones = {}
_sesiones_dispositivos = {}


def sala_de_planta(planta_id):
    return f"planta:{planta_id}"


def inicializar_socketio(app):
    socketio.init_app(
        app,
        cors_allowed_origins="*",
        async_mode="threading",
    )
    return socketio


def _token_del_socket(auth):
    token = auth.get("token") if isinstance(auth, dict) else None
    if not token:
        token = request.args.get("token")
    if not isinstance(token, str) or not token.strip():
        return None
    return token.strip()


def _usuario_del_socket(auth):
    token = _token_del_socket(auth)
    if not token:
        return None
    try:
        claims = current_app.extensions["jwt_tokens"].verificar(
            token,
            "usuario",
        )
    except TokenInvalido:
        return None
    if "plantas:consultar" not in claims.get("scope", []):
        return None
    return claims.get("sub")


def _claims_dispositivo(token):
    claims = current_app.extensions["matera"]["autenticar_dispositivo"].ejecutar(token)
    if "lecturas:reportar" not in claims.get("scope", []):
        raise TokenInvalido("ALCANCE_INSUFICIENTE")
    return claims


@socketio.on("connect")
def al_conectar(auth):
    usuario_id = _usuario_del_socket(auth)
    if not usuario_id:
        raise ConnectionRefusedError("TOKEN_REQUERIDO")
    _sesiones[request.sid] = usuario_id


@socketio.on("disconnect")
def al_desconectar():
    _sesiones.pop(request.sid, None)


@socketio.on("connect", namespace=NAMESPACE_DISPOSITIVOS)
def al_conectar_dispositivo(auth):
    token = _token_del_socket(auth)
    if not token:
        raise ConnectionRefusedError("TOKEN_REQUERIDO")
    try:
        claims = _claims_dispositivo(token)
    except TokenInvalido as error:
        raise ConnectionRefusedError(str(error) or "TOKEN_INVALIDO") from None
    _sesiones_dispositivos[request.sid] = {"claims": claims, "token": token}


@socketio.on("disconnect", namespace=NAMESPACE_DISPOSITIVOS)
def al_desconectar_dispositivo():
    _sesiones_dispositivos.pop(request.sid, None)


@socketio.on("lectura", namespace=NAMESPACE_DISPOSITIVOS)
def recibir_lectura_dispositivo(data):
    sesion = _sesiones_dispositivos.get(request.sid)
    if not sesion:
        return {"ok": False, "error": "NO_AUTORIZADO"}
    try:
        claims = _claims_dispositivo(sesion["token"])
    except TokenInvalido as error:
        _sesiones_dispositivos.pop(request.sid, None)
        return {"ok": False, "error": str(error) or "TOKEN_INVALIDO"}
    _sesiones_dispositivos[request.sid] = {
        "claims": claims,
        "token": sesion["token"],
    }

    try:
        lectura, diagnostico, marca_temporal = registrar_lectura_dispositivo(
            data,
            claims["sub"],
            claims["planta_id"],
        )
    except DominioError as error:
        return {"ok": False, "error": str(error) or "ERROR_DE_DATOS"}

    emitir_lectura(claims["planta_id"], lectura, diagnostico)
    return {
        "ok": True,
        "registrada": True,
        "estado": diagnostico.estado.value,
        "marca_temporal": marca_temporal.isoformat(),
    }


@socketio.on("suscribir_planta")
def suscribir_planta(data):
    usuario_id = _sesiones.get(request.sid)
    if not usuario_id:
        disconnect()
        return {"ok": False, "error": "NO_AUTORIZADO"}
    planta_id = data.get("planta_id") if isinstance(data, dict) else None
    if not isinstance(planta_id, str) or not planta_id.strip():
        return {"ok": False, "error": "PLANTA_INVALIDA"}

    try:
        current_app.extensions["matera"]["listar_equipo_cuidado"].ejecutar(
            planta_id,
            UsuarioId(usuario_id),
        )
    except (AccesoDenegado, RecursoNoEncontrado):
        return {"ok": False, "error": "ACCESO_DENEGADO"}

    join_room(sala_de_planta(planta_id))
    return {"ok": True, "planta_id": planta_id}


@socketio.on("desuscribir_planta")
def desuscribir_planta(data):
    planta_id = data.get("planta_id") if isinstance(data, dict) else None
    if isinstance(planta_id, str) and planta_id.strip():
        leave_room(sala_de_planta(planta_id))
        return {"ok": True, "planta_id": planta_id}
    return {"ok": False, "error": "PLANTA_INVALIDA"}


def emitir_lectura(planta_id, lectura, diagnostico):
    socketio.emit(
        "lectura_registrada",
        {
            "planta_id": planta_id,
            "lectura": lectura_a_json(lectura),
            "diagnostico": diagnostico_a_json(diagnostico),
        },
        to=sala_de_planta(planta_id),
    )


def emitir_actividad(planta_id, actividad):
    socketio.emit(
        "actividad_registrada",
        {"planta_id": planta_id, "actividad": actividad},
        to=sala_de_planta(planta_id),
    )


def emitir_planta_asignada(datos):
    socketio.emit("planta_asignada", datos, namespace=NAMESPACE_DISPOSITIVOS)
