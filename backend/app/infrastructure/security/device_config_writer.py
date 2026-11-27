from pathlib import Path
import re


PLANTILLA = """\
#ifndef CONFIG_H
#define CONFIG_H

// ============================================================================
// CREDENCIALES DEL DISPOSITIVO
// Este archivo se actualiza automáticamente desde el backend al crear una
// planta. No hace falta editar estas líneas ni copiar tokens a mano.
// ============================================================================
#define DEVICE_ID    "{dispositivo_id}"
#define DEVICE_TOKEN "{token_dispositivo}"
#define DEVICE_KEY   "{device_key}"
#define ESPECIE      "{especie}" // Opciones: sansevieria, potos, suculenta, helecho, lavanda, manito

// ============================================================================
// CONFIGURACIÓN INICIAL (se sobrescribe desde el portal de la OLED)
// ============================================================================
#define WIFI_SSID        "TU_WIFI_2.4GHZ"
#define WIFI_PASSWORD    "TU_PASSWORD"
#define BACKEND_BASE_URL "http://192.168.1.50:5000"

#define INTERVALO_SEGUNDOS 10

#define PIN_DHT        15
#define PIN_LDR        26
#define PIN_IR         4
#define OLED_SDA       21
#define OLED_SCL       22
#define OLED_ADDRESS   0x3C

#define DHT_ES_DHT11 0

#define LDR_DO_ACTIVO_LOW    1
#define LDR_LUX_OSCURO       100.0f
#define LDR_LUX_CLARO        1000.0f
#define IR_ACTIVO_LOW        1

#endif // CONFIG_H
"""


class EscritorConfiguracionDispositivo:
    def __init__(self, ruta):
        self.ruta = Path(ruta) if ruta else None

    def dispositivo_actual(self):
        """ID de dispositivo que tiene hoy el ``config.h`` (o ``None``)."""
        if self.ruta is None:
            return None
        try:
            contenido = self.ruta.read_text(encoding="utf-8")
        except OSError:
            return None
        encontrado = re.search(r'#define\s+DEVICE_ID\s+"([^"]*)"', contenido)
        return encontrado.group(1) if encontrado else None

    def escribir(self, planta, token_dispositivo, device_key=None):
        if self.ruta is None:
            return
        try:
            contenido = self.ruta.read_text(encoding="utf-8")
        except FileNotFoundError:
            contenido = PLANTILLA
        except OSError:
            return

        contenido = _definir(contenido, "DEVICE_ID", planta.dispositivo_id)
        contenido = _definir(contenido, "DEVICE_TOKEN", token_dispositivo)
        contenido = _definir(contenido, "ESPECIE", planta.especie.nombre)
        if device_key:
            contenido = _definir(contenido, "DEVICE_KEY", device_key)

        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(contenido, encoding="utf-8")
        except OSError:
            return


def _definir(contenido, nombre, valor):
    patron = re.compile(r'(#define\s+' + re.escape(nombre) + r'\s+)"[^"]*"')
    nuevo, reemplazos = patron.subn(lambda coincidencia: f'{coincidencia.group(1)}"{valor}"', contenido)
    if reemplazos:
        return nuevo
    indice = contenido.rfind("#endif")
    if indice == -1:
        return contenido.rstrip() + f'\n#define {nombre} "{valor}"\n'
    return contenido[:indice] + f'#define {nombre} "{valor}"\n' + contenido[indice:]
