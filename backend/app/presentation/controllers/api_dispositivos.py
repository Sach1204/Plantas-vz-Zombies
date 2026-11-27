from flask import Blueprint, current_app, g, jsonify, request

from app.presentation.controllers.socket_controller import emitir_lectura
from app.presentation.lecturas_dispositivo import registrar_lectura_dispositivo
from app.presentation.security import requiere_dispositivo

api_dispositivos_bp = Blueprint(
    "api_dispositivos",
    __name__,
    url_prefix="/api/dispositivos",
)


@api_dispositivos_bp.post("/<dispositivo_id>/token")
def obtener_token_dispositivo(dispositivo_id):
    token = current_app.extensions["matera"]["obtener_token_dispositivo"].ejecutar(
        dispositivo_id,
        request.headers.get("X-Device-Key", ""),
    )
    return jsonify({"token_dispositivo": token})


@api_dispositivos_bp.post("/<dispositivo_id>/configuracion")
@requiere_dispositivo
def sincronizar_configuracion(dispositivo_id):
    resultado = current_app.extensions["matera"][
        "sincronizar_configuracion_dispositivo"
    ].ejecutar(dispositivo_id)
    return jsonify(resultado)


@api_dispositivos_bp.post("/<dispositivo_id>/lecturas")
@requiere_dispositivo
def reportar_lectura(dispositivo_id):
    lectura, diagnostico, marca_temporal = registrar_lectura_dispositivo(
        request.get_json(silent=True),
        dispositivo_id,
        g.planta_id,
    )
    emitir_lectura(g.planta_id, lectura, diagnostico)
    return jsonify(
        {
            "registrada": True,
            "estado": diagnostico.estado.value,
            "marca_temporal": marca_temporal.isoformat(),
        }
    ), 201
