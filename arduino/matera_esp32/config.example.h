#ifndef CONFIG_H
#define CONFIG_H

// Generado por el backend al crear la planta. No editar a mano.
#define DEVICE_ID    "id-del-dispositivo"
#define DEVICE_TOKEN "token-inicial-del-dispositivo"
#define DEVICE_KEY   "clave-de-arranque-del-dispositivo"
#define ESPECIE      "suculenta"

// El portal abierto desde el QR de la OLED guarda estos valores en memoria no volátil.
#define WIFI_SSID        "TU_WIFI_2.4GHZ"
#define WIFI_PASSWORD    "TU_PASSWORD"
#define BACKEND_BASE_URL "http://192.168.2.13:5000"

#define INTERVALO_SEGUNDOS 10

// Pines físicos
#define PIN_DHT        15
#define PIN_LDR        26
#define PIN_IR         4
#define OLED_SDA       21
#define OLED_SCL       22
#define OLED_ADDRESS   0x3C

#define DHT_ES_DHT11 1

#define LDR_DO_ACTIVO_LOW    1
#define LDR_LUX_OSCURO       100.0f
#define LDR_LUX_CLARO        1000.0f
#define IR_ACTIVO_LOW        1

#endif // CONFIG_H
