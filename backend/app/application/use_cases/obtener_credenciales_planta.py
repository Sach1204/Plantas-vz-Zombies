from dataclasses import replace
from hashlib import sha256
from secrets import token_urlsafe

from app.domain.entities.usuario_id import UsuarioId
from app.domain.exceptions import RecursoNoEncontrado


class ObtenerCredencialesPlanta:
    def __init__(self, plantas, emisor_token, configurador_dispositivo=None):
        self.plantas = plantas
        self.emisor_token = emisor_token
        self.configurador_dispositivo = configurador_dispositivo

    def ejecutar(self, planta_id, usuario_id: UsuarioId, rotar=False):
        planta = self.plantas.obtener(planta_id)
        if planta is None:
            raise RecursoNoEncontrado("PLANTA_NO_ENCONTRADA")
        planta.asegurar_propietario(usuario_id)

        actual = None
        if self.configurador_dispositivo is not None:
            leer_actual = getattr(
                self.configurador_dispositivo, "dispositivo_actual", None
            )
            if callable(leer_actual):
                actual = leer_actual()
        cambiar_dispositivo = bool(actual) and actual != planta.dispositivo_id

        if rotar or cambiar_dispositivo:
            version = self.plantas.incrementar_version_token(planta.id)
            if version is None:
                raise RecursoNoEncontrado("PLANTA_NO_ENCONTRADA")
            planta = replace(planta, version_token=version)

        device_key = None
        if cambiar_dispositivo:
            # La clave anterior pertenece a otra planta: se genera una nueva.
            device_key = token_urlsafe(24)
            self.plantas.actualizar_device_key(
                planta.id,
                sha256(device_key.encode("utf-8")).hexdigest(),
            )

        token = self.emisor_token.emitir_dispositivo(
            planta.dispositivo_id,
            planta.id,
            planta.version_token,
        )
        if self.configurador_dispositivo is not None:
            self.configurador_dispositivo.escribir(
                planta,
                token,
                device_key=device_key,
            )
        respuesta = {
            "planta_id": planta.id,
            "nombre": planta.nombre,
            "especie": planta.especie.nombre,
            "dispositivo_id": planta.dispositivo_id,
            "token_dispositivo": token,
            "version_token": planta.version_token,
        }
        if device_key:
            respuesta["device_key"] = device_key
        return respuesta
