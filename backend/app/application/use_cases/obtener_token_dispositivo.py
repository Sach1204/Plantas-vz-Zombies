from hashlib import sha256
from hmac import compare_digest

from app.domain.exceptions import DispositivoNoAutorizado, RecursoNoEncontrado


class ObtenerTokenDispositivo:
    def __init__(self, plantas, emisor_token):
        self.plantas = plantas
        self.emisor_token = emisor_token

    def ejecutar(self, dispositivo_id, device_key):
        planta = self.plantas.obtener_por_dispositivo(dispositivo_id)
        if planta is None:
            raise RecursoNoEncontrado("DISPOSITIVO_NO_ENCONTRADO")
        if not planta.device_key_hash or not device_key:
            raise DispositivoNoAutorizado("DISPOSITIVO_NO_AUTORIZADO")

        hashed = sha256(device_key.encode("utf-8")).hexdigest()
        if not compare_digest(hashed, planta.device_key_hash):
            raise DispositivoNoAutorizado("DISPOSITIVO_NO_AUTORIZADO")

        return self.emisor_token.emitir_dispositivo(
            planta.dispositivo_id,
            planta.id,
            planta.version_token,
        )
