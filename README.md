# Plantas vs Zombies

API Flask y aplicación web estática para registrar y consultar lecturas de plantas. El
frontend se ejecuta por separado y consulta la API con `fetch`; no se renderiza desde
Flask.

## Requisitos

- Python 3.12 o superior
- Navegador web moderno
- PowerShell en Windows (o una terminal equivalente)

## Ejecutar el backend

En una terminal:

```powershell
cd .\backend
py -3.12 -m pip install -r .\requirements.txt
$env:MATERA_JWT_SECRET = "cambia-esto-por-un-secreto-largo"
py -3.12 .\run.py
```

La API queda disponible en `http://127.0.0.1:5000`. La base SQLite guarda usuarios,
plantas y lecturas en `backend/app/infrastructure/data/matera.sqlite3`. Define
`MATERA_DATABASE_PATH` para usar otra ubicación.

Si no se define `MATERA_JWT_SECRET`, el backend genera un secreto una sola vez y lo
guarda en `backend/app/infrastructure/data/jwt_secret.key`; en los siguientes arranques
lo reutiliza, así que los tokens de los dispositivos siguen siendo válidos. Puedes
sobrescribirlo con `MATERA_JWT_SECRET` o cambiar la ruta con `MATERA_JWT_SECRET_PATH`.

La tabla de referencia se selecciona por configuración:

```powershell
$env:MATERA_REFERENCE_ADAPTER = "csv"
```

Usa `"sqlite"` para leer la tabla de referencia desde SQLite. La primera ejecución en
ese modo importa las especies del CSV actual si la tabla está vacía. Ambos adaptadores
implementan el mismo puerto y la selección no cambia el dominio.

## Ejecutar el frontend

En otra terminal, desde la raíz del repositorio:

```powershell
cd .\frontend
py -3.12 -m http.server 8000
```

Abre `http://127.0.0.1:8000`. Regístrate o inicia sesión, agrega una planta y elige su
especie. La interfaz responsive incluye panel del jardín, colección con filtros, detalle
por planta, gráficas e historial exportable, diagnóstico manual, notificaciones locales y
configuración. El panel mantiene una consulta de respaldo cada cinco segundos y recibe las
lecturas nuevas por WebSocket sin refrescar la página.

El alta de planta usa un flujo de tres pasos. Al crear la planta, el backend escribe
automáticamente el identificador, la clave secreta del dispositivo y la especie en
`arduino/matera_esp32/config.h`. `BACKEND_BASE_URL` es solo el valor inicial; si el backend
está encendido, la ESP32 pregunta por broadcast UDP al puerto **5001** y guarda la IP real que
responde el servidor. No hay que copiar tokens: la ESP32 usa esa clave para pedir su JWT y
guarda la configuración del WiFi en memoria no volátil. El descubrimiento necesita que el
firewall permita UDP/5001 para `python.exe` en la red correspondiente.

Si la ESP32 está encendida y conectada al backend al crear la planta, el backend emite
`planta_asignada` en el namespace `/dispositivos` con el ID, el token, la clave y la especie.
La placa guarda esos valores en NVS, vuelve a conectarse con la nueva identidad y empieza a
enviar lecturas sin recompilar ni escanear el QR.

Si estaba apagada, **también se actualiza sola al encender**: con el token que ya tenía en
NVS llama a `POST /api/dispositivos/{id}/configuracion`; el backend busca la planta más
reciente de ese usuario, le genera una clave nueva y devuelve la identidad completa. La placa
la guarda en NVS y se reconecta. No hace falta volver a grabar `config.h` por cada planta:
ese archivo queda como respaldo y como **identidad de autoridad**: al arrancar, si la NVS
tiene un dispositivo distinto al de `config.h`, la placa adopta el compilado sin borrar WiFi
ni URL. Por eso, si borraste una planta o quieres mover la ESP32 a otra, abre
«Credenciales ESP32» en la planta deseada (el backend reescribe `config.h` y regenera la
clave) y vuelve a grabar el firmware. Sí hay que grabar el firmware actualizado **una sola
vez** para incluir esta sincronización.

La gamificación se basa solo en rachas: **100 pts por cada día saludable consecutivo** y
**100 pts al pasar de `CRITICO` a `SALUDABLE`**. Los estados `EN_RIESGO` no suman ni rompen la
racha; **cuatro días seguidos en `CRITICO` sí la reinician**. Según la racha se muestra la
insignia `🌱` 1 día, `🌿` 3 días, `🌳` 7 días, `🌻` 15 días o `🏆` 30 días.

La vista **Tienda de aspecto** muestra la racha/insignia de la planta seleccionada y permite
comprar cosméticos con los puntos disponibles (`🌱`, `🌿`, `🌳`, `🌻`, `🪴`, `✨`, `🌵`, `🍀`)
para cambiar cómo se ve en las tarjetas. El nivel del jardinero usa los puntos ganados en toda
la vida; la tienda gasta el saldo disponible. El progreso se guarda en el navegador por usuario.

Para conectar una placa nueva, enciéndela y mira la OLED: aparece un QR con el SSID del
punto de acceso `MATERA-XXXXXX`, sin contraseña. Escanéalo con el celular y se abrirá el
portal `http://192.168.4.1/`; elige tu WiFi, escribe la contraseña y guarda. La placa se
reinicia, se conecta y descarga su token sola. «Credenciales ESP32» en el detalle solo
muestra el ID del dispositivo y los pasos de conexión.

Si cambiaste de WiFi o de red, abre el Monitor Serie a 115200 y envía `RECONF`: borra solo
el WiFi y la URL guardada, conserva la identidad de la planta y abre el portal con la IP
compilada ya cargada. `QR` (o `RESET`) borra toda la configuración. En el mismo monitor
puedes enviar `ESTADO` para ver WiFi, IP, backend, dispositivo y si el WebSocket está
conectado, o `BACKEND http://IP:5000` para cambiar solo la URL sin perder nada.

Si la placa tiene WiFi pero el backend cambió de IP estando encendida, vuelve a descubrirlo
por UDP cada 60 s mientras no conecte el WebSocket; no necesitas tocar el monitor.

El botón de rotación (`POST /api/v1/plantas/{id}/credenciales/rotar`) incrementa la versión
del token. La ESP32 detecta el error `TOKEN_REVOCADO` en el callback del WebSocket, pide uno
nuevo con `DEVICE_KEY` y sigue enviando lecturas sin volver al modo de configuración. La
sincronización al arrancar rota la clave de la planta nueva del mismo modo. El backend guarda
siempre solo el hash de la clave del dispositivo.

### Cuidado compartido

`POST /api/v1/plantas/{id}/colaboradores` crea una **invitación pendiente**; no agrega al
usuario directamente. El invitado ve la invitación en **Cuidado compartido** (y un contador en
el menú) y debe responder con `POST /api/v1/invitaciones/{id}/aceptar` o `.../rechazar`.
Hasta que acepte, la planta no aparece en su jardín y el backend devuelve `403` si intenta
consultarla. Después de aceptar, la planta aparece en su lista con `es_propietario: false`:
puede ver el estado, el historial, recibir lecturas en tiempo real y registrar actividades de
cuidado, pero no editar/borrar la planta, ver credenciales ni invitar a otros.

Las alertas visibles se generan en este navegador cuando cambia el estado observado de una
planta; no son notificaciones push del servidor.

## Actualizaciones en tiempo real

El backend publica eventos con Flask-SocketIO en el mismo puerto que la API. El cliente de
Socket.IO se sirve desde `frontend/js/vendor/socket.io.min.js`, así que no hace falta
conexión a internet para usarlo.

- Al iniciar sesión, el navegador abre la conexión con su JWT y se suscribe a cada planta
  que puede consultar (propietario o colaborador).
- La ESP32 envía sus lecturas por Socket.IO en el namespace `/dispositivos`, evento
  `lectura`, autenticado con el JWT del dispositivo. El backend valida la versión del token,
  guarda la lectura y responde por callback con el estado calculado.
- Las lecturas manuales siguen entrando por `POST /api/v1/plantas/{id}/lecturas`; el
  endpoint HTTP de dispositivo se conserva como compatibilidad.
- En ambos casos el backend emite `lectura_registrada` a la sala de esa planta.
- El frontend actualiza el estado, las gráficas y las alertas con el evento recibido; no
  requirió cambios para el transporte de la ESP32.
- Los cambios de actividad compartida emiten `actividad_registrada`.

La conexión se autentica con el mismo JWT de usuario; el servidor comprueba el permiso de
cada planta antes de permitir la suscripción. Los dispositivos ESP32 reportan por Socket.IO,
así que el backend guarda lecturas aunque no haya ningún navegador conectado.

## Firmware ESP32 real

El sketch para Arduino IDE está en `arduino/matera_esp32/matera_esp32.ino`.

Conexiones usadas por el sketch:

| Sensor | Pin ESP32 |
| --- | --- |
| DHT11/DHT22 (humedad y temperatura) | GPIO 15 |
| LDR digital (DO) | GPIO 26 |
| Infrarrojo (digital) | GPIO 4 |
| OLED SDA | GPIO 21 |
| OLED SCL | GPIO 22 |
| OLED 3V3 / GND | 3V3 / GND |

El módulo LDR es digital: conecta `VCC` a 3V3, `GND` a GND y `DO` al GPIO 26. No hace falta
resistencia externa; el potenciómetro del módulo ajusta el umbral de luz. El firmware envía
`LDR_LUX_OSCURO` o `LDR_LUX_CLARO` según `DO`; si el estado está invertido, cambia
`LDR_DO_ACTIVO_LOW` a `0` en `config.h`.

La OLED es I2C de 128x64; usa dirección `0x3C` y prueba `0x3D` automáticamente. Si el módulo
infrarrojo entrega 5 V en la señal digital, usa un divisor de voltaje antes del GPIO 4.

Librerías a instalar en Arduino IDE:

- `DHT sensor library for ESPx`
- `Adafruit GFX Library`
- `Adafruit SSD1306`
- `QRCode` (de `ricmoo`)
- `WebSockets` (de `links2004`)

En Arduino IDE elige **Tools > Partition Scheme > Huge APP (3MB No OTA)**; el firmware con
OLED y QR no cabe en la partición por defecto de 1.3 MB. Para PlatformIO la partición ya
está configurada en `platformio.ini`. Compila y graba con:

```powershell
pio run --target upload
```

La ESP32 mantiene una conexión Socket.IO persistente con el backend en
`/socket.io/?EIO=4&transport=websocket`, entra al namespace `/dispositivos` enviando
`{"token":"..."}` y publica cada lectura como evento `lectura`. El callback del servidor
confirma el `estado` calculado. La renovación del JWT sigue siendo una petición HTTP puntual a
`POST /api/dispositivos/{id}/token` con `X-Device-Key`; si el callback devuelve
`TOKEN_REVOCADO`, la placa renueva y vuelve a conectarse sin mostrar el QR.

Con WiFi y token vigentes, la OLED ya no imprime humedad/luz/temperatura: muestra una carita
según el estado devuelto por el backend (`SALUDABLE` sonríe, `EN_RIESGO` preocupada,
`CRITICO` triste y `?` mientras espera la primera lectura).

Si no hay WiFi guardado o no se puede conectar, la placa levanta el AP abierto, muestra el QR
en la OLED y sirve el portal cautivo. No muestra el QR por una rotación de token.

## Endpoints principales

- `POST /api/v1/auth/registro` y `POST /api/v1/auth/login`: autenticación de usuarios.
- `GET /api/v1/especies`, `GET /api/v1/plantas` y `POST /api/v1/plantas`: requieren JWT
  de usuario.
- `GET /api/v1/plantas/{id}/estado` y `GET /api/v1/plantas/{id}/lecturas`: solo el
  propietario puede consultar estado e historial.
- `POST /api/v1/plantas/{id}/lecturas`: registra una lectura manual y requiere JWT de
  usuario.
- `GET /api/v1/plantas/{id}/credenciales`: devuelve las credenciales vigentes sin rotarlas.
- `POST /api/v1/plantas/{id}/credenciales/rotar`: revoca el token anterior y devuelve uno
  nuevo con la versión incrementada.
- `POST /api/dispositivos/{id}/token`: renueva el JWT del dispositivo usando el header
  `X-Device-Key` con la clave generada al crear la planta.
- `POST /api/dispositivos/{id}/configuracion`: con el JWT vigente, devuelve la planta más
  reciente del propietario; si es distinta, entrega una clave nueva y actualiza `config.h`.
- `POST /api/dispositivos/{id}/lecturas`: recibe lecturas del sensor por HTTP y requiere un
  JWT de dispositivo vigente para la versión de la planta; se conserva por compatibilidad.
- Socket.IO `/dispositivos` · evento `lectura`: canal preferido de la ESP32; usa el mismo JWT
  y devuelve por callback `{ ok, registrada, estado, marca_temporal }`.
- Socket.IO `/dispositivos` · evento `planta_asignada`: emitido al crear una planta para que
  la ESP32 conectada guarde la nueva identidad sin regrabar el firmware.

Un valor inválido (por ejemplo, humedad no numérica o fuera de los límites físicos) produce
HTTP 400. Una lectura físicamente válida que queda fuera del rango recomendado de su
especie se guarda y produce un estado como `EN_RIESGO` o `CRITICO`.

## Pruebas

Desde `backend`:

```powershell
py -3.12 -m pytest -q tests/test_dominio.py
py -3.12 -m pytest -q
```

Las pruebas de dominio invocan los casos de uso directamente con dobles de los puertos;
no inician Flask ni requieren archivos o base de datos.
