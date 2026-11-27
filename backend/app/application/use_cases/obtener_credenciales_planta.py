from dataclasses import replace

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

        if rotar:
            version = self.plantas.incrementar_version_token(planta.id)
            if version is None:
                raise RecursoNoEncontrado("PLANTA_NO_ENCONTRADA")
            planta = replace(planta, version_token=version)

        token = self.emisor_token.emitir_dispositivo(
            planta.dispositivo_id,
            planta.id,
            planta.version_token,
        )
        if self.configurador_dispositivo is not None:
            self.configurador_dispositivo.escribir(planta, token)
        return {
            "planta_id": planta.id,
            "nombre": planta.nombre,
            "especie": planta.especie.nombre,
            "dispositivo_id": planta.dispositivo_id,
            "token_dispositivo": token,
            "version_token": planta.version_token,
        }

