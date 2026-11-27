from hashlib import sha256
from secrets import token_urlsafe

from app.domain.exceptions import RecursoNoEncontrado


class SincronizarConfiguracionDispositivo:
    """Entrega a la placa la planta más reciente de su propietario.

    La ESP32 llama a esto al arrancar con el token que ya tenía en NVS. Si se creó
    una planta nueva mientras estaba apagada, recibe una identidad nueva (con una
    clave propia recién generada) y deja de usar la anterior.
    """

    def __init__(self, plantas, emisor_token, configurador_dispositivo=None):
        self.plantas = plantas
        self.emisor_token = emisor_token
        self.configurador_dispositivo = configurador_dispositivo

    def ejecutar(self, dispositivo_id_actual):
        actual = self.plantas.obtener_por_dispositivo(dispositivo_id_actual)
        if actual is None:
            raise RecursoNoEncontrado("DISPOSITIVO_NO_ENCONTRADO")

        objetivo = self.plantas.ultima_por_usuario(actual.propietario_id)
        if objetivo is None or objetivo.id == actual.id:
            return {"actualizado": False}

        device_key = token_urlsafe(24)
        version = self.plantas.incrementar_version_token(objetivo.id)
        if version is None:
            raise RecursoNoEncontrado("PLANTA_NO_ENCONTRADA")
        self.plantas.actualizar_device_key(
            objetivo.id,
            sha256(device_key.encode("utf-8")).hexdigest(),
        )
        token = self.emisor_token.emitir_dispositivo(
            objetivo.dispositivo_id,
            objetivo.id,
            version,
        )
        if self.configurador_dispositivo is not None:
            self.configurador_dispositivo.escribir(
                objetivo,
                token,
                device_key=device_key,
            )
        return {
            "actualizado": True,
            "planta_id": objetivo.id,
            "nombre": objetivo.nombre,
            "dispositivo_id": objetivo.dispositivo_id,
            "token_dispositivo": token,
            "device_key": device_key,
            "especie": objetivo.especie.nombre,
        }
