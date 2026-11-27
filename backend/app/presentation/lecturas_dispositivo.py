from datetime import datetime

from flask import current_app

from app.domain.entities.especie import Especie
from app.domain.entities.lectura import Lectura, OrigenLectura
from app.domain.exceptions import DatoInvalido, DispositivoNoAutorizado


def registrar_lectura_dispositivo(data, dispositivo_id, planta_id):
    if not isinstance(data, dict):
        raise DatoInvalido("DATOS_DE_ENTRADA_INVALIDOS")
    if data.get("dispositivo_id") != dispositivo_id:
        raise DispositivoNoAutorizado("DISPOSITIVO_NO_AUTORIZADO")

    marca_temporal = data.get("marca_temporal")
    if not isinstance(marca_temporal, str):
        raise DatoInvalido("MARCA_TEMPORAL_INVALIDA")
    try:
        marca_temporal = datetime.fromisoformat(
            marca_temporal.replace("Z", "+00:00")
        )
    except ValueError:
        raise DatoInvalido("MARCA_TEMPORAL_INVALIDA") from None

    lectura = Lectura(
        especie=Especie(data.get("especie")),
        humedad=data.get("humedad"),
        luz=data.get("luz"),
        temperatura=data.get("temperatura"),
        marca_temporal=marca_temporal,
        dispositivo_id=dispositivo_id,
        planta_id=planta_id,
        origen=OrigenLectura.SENSOR,
    )
    diagnostico = current_app.extensions["matera"]["registrar_lectura"].ejecutar(
        lectura,
        dispositivo_id=dispositivo_id,
    )
    return lectura, diagnostico, marca_temporal
