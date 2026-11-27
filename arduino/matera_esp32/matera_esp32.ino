#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "qrcode.h"
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <Preferences.h>
#include <HTTPClient.h>
#include <WiFiUdp.h>
#include <WebSocketsClient.h>
#include <DHTesp.h>
#include <time.h>
#include "config.h"

#ifndef LDR_DO_ACTIVO_LOW
#define LDR_DO_ACTIVO_LOW 1
#endif
#ifndef LDR_LUX_OSCURO
#define LDR_LUX_OSCURO 100.0f
#endif
#ifndef LDR_LUX_CLARO
#define LDR_LUX_CLARO 1000.0f
#endif
#ifndef IR_ACTIVO_LOW
#define IR_ACTIVO_LOW 1
#endif

#define OLED_WIDTH 128
#define OLED_HEIGHT 64
#define WS_NAMESPACE "/dispositivos"
#define WS_PATH "/socket.io/?EIO=4&transport=websocket"
#define DESCUBRIMIENTO_PUERTO 5001
#define DESCUBRIMIENTO_PETICION "MATERA_BUSCAR_BACKEND_V1"
#define DESCUBRIMIENTO_RESPUESTA "MATERA_BACKEND|"

Adafruit_SSD1306 display(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);
DHTesp dht;
Preferences prefs;
WebServer servidor(80);
DNSServer dns;
WebSocketsClient webSocket;

String ssidGuardado;
String passGuardado;
String deviceIdGuardado;
String tokenGuardado;
String deviceKeyGuardado;
String especieGuardada;
String backendGuardado;
String opcionesRedes;
bool modoProvisioning = false;
bool wsConectado = false;
bool wsAckPendiente = false;
bool wsReconectarPendiente = false;
unsigned long ultimoEnvio = 0;
unsigned long wsIdAck = 0;
unsigned long wsFechaAck = 0;
unsigned long ultimoEstadoOk = 0;
unsigned long ultimoAvisoSinLectura = 0;
String wsPayloadPendiente;
String wsTokenConectado;
const unsigned long intervaloEnvio = INTERVALO_SEGUNDOS * 1000UL;
unsigned long ultimoDescubrimiento = 0;

void iniciarProvisioning();
void configurarWebSocket();
void guardarIdentidad(
  const String& id,
  const String& token,
  const String& clave,
  const String& especie
);
bool renovarToken();
bool descubrirBackend();
bool asegurarBackend();

void escanearI2C() {
  Serial.println(F("[I2C] Dispositivos encontrados:"));
  for (uint8_t direccion = 1; direccion < 127; direccion++) {
    Wire.beginTransmission(direccion);
    if (Wire.endTransmission() == 0) {
      Serial.printf("[I2C]  0x%02X\n", direccion);
    }
  }
}

void revisarComandosSerie() {
  if (Serial.available() == 0) return;
  String linea = Serial.readStringUntil('\n');
  linea.trim();
  String comando = linea;
  comando.toUpperCase();
  Serial.print(F("[CMD] Recibido: "));
  Serial.println(linea);
  if (comando == "QR" || comando == "RESET") {
    Serial.println(F("[CMD] Borrando toda la configuración; reiniciando en modo QR..."));
    prefs.begin("matera", false);
    prefs.clear();
    prefs.end();
    delay(500);
    ESP.restart();
  } else if (comando == "RECONF") {
    Serial.println(F("[CMD] Borrando WiFi y backend guardados; conservo la planta..."));
    prefs.begin("matera", false);
    prefs.remove("wifi_ssid");
    prefs.remove("wifi_pass");
    prefs.remove("backend");
    prefs.remove("provisioned");
    prefs.end();
    delay(500);
    ESP.restart();
  } else if (comando == "ESTADO") {
    Serial.printf(
      "[Estado] WiFi=%s IP=%s Backend=%s Device=%s WS=%s\n",
      WiFi.status() == WL_CONNECTED ? "OK" : "NO",
      WiFi.localIP().toString().c_str(),
      backendGuardado.c_str(),
      deviceIdGuardado.c_str(),
      wsConectado ? "OK" : "NO"
    );
  } else if (comando.startsWith("BACKEND ") || comando.startsWith("IP ")) {
    int espacio = linea.indexOf(' ');
    String url = espacio > 0 ? linea.substring(espacio + 1) : "";
    url.trim();
    while (url.endsWith("/")) url.remove(url.length() - 1);
    if (url.length() == 0) {
      Serial.println(F("[CMD] Uso: BACKEND http://IP:5000"));
      return;
    }
    if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://" + url;
    prefs.begin("matera", false);
    prefs.putString("backend", url);
    prefs.end();
    backendGuardado = url;
    Serial.printf("[CMD] Backend guardado: %s\n", url.c_str());
    Serial.println(F("[CMD] Reiniciando con la nueva IP..."));
    delay(500);
    ESP.restart();
  } else {
    Serial.println(F("[CMD] Usa RECONF (solo WiFi), QR/RESET (todo), ESTADO o BACKEND http://IP:5000."));
  }
}

void iniciarOled() {
  Wire.begin(OLED_SDA, OLED_SCL);
  escanearI2C();

  if (display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDRESS)) {
    Serial.printf("[OLED] Iniciada en 0x%02X\n", OLED_ADDRESS);
  } else if (display.begin(SSD1306_SWITCHCAPVCC, 0x3D)) {
    Serial.println(F("[OLED] Iniciada en 0x3D"));
  } else {
    Serial.println(F("[OLED] No se pudo iniciar"));
    return;
  }

  display.clearDisplay();
  display.setTextSize(2);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(20, 24);
  display.print(F("MATERA"));
  display.display();
  delay(1200);
}

String idLimpio() {
  String id = String(DEVICE_ID);
  id.replace("-", "");
  id.toUpperCase();
  while (id.length() < 10) id += "0";
  return id;
}

String apSsid() {
  return "MATERA-" + idLimpio().substring(0, 6);
}

String escaparHtml(const String& valor) {
  String salida;
  salida.reserve(valor.length() + 16);
  for (unsigned int i = 0; i < valor.length(); i++) {
    char c = valor[i];
    switch (c) {
      case '&': salida += "&amp;"; break;
      case '<': salida += "&lt;"; break;
      case '>': salida += "&gt;"; break;
      case '"': salida += "&quot;"; break;
      case '\'': salida += "&#39;"; break;
      default: salida += c; break;
    }
  }
  return salida;
}

void mostrarTexto(const String& a, const String& b, const String& c) {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setTextWrap(false);
  display.setCursor(0, 4);
  display.println(a);
  display.setCursor(0, 24);
  display.println(b);
  display.setCursor(0, 44);
  display.println(c);
  display.display();
}

void mostrarQr() {
  char qrTexto[64];
  snprintf(qrTexto, sizeof(qrTexto), "WIFI:T:nopass;S:%s;;", apSsid().c_str());

  QRCode qr;
  uint8_t buffer[qrcode_getBufferSize(2)];
  qrcode_initText(&qr, buffer, 2, ECC_LOW, qrTexto);

  const int silencio = 2;
  const int total = qr.size + silencio * 2;
  const int escala = OLED_HEIGHT / total;
  const int origenX = (OLED_WIDTH - qr.size * escala) / 2;
  const int origenY = (OLED_HEIGHT - total * escala) / 2;

  display.clearDisplay();
  for (uint8_t y = 0; y < qr.size; y++) {
    for (uint8_t x = 0; x < qr.size; x++) {
      if (qrcode_getModule(&qr, x, y)) {
        display.fillRect(
          origenX + x * escala,
          origenY + y * escala,
          escala,
          escala,
          SSD1306_WHITE
        );
      }
    }
  }
  display.display();
}

void cargarConfiguracion() {
  prefs.begin("matera", false);
  ssidGuardado = prefs.getString("wifi_ssid", WIFI_SSID);
  passGuardado = prefs.getString("wifi_pass", WIFI_PASSWORD);
  deviceIdGuardado = prefs.getString("device", DEVICE_ID);
  tokenGuardado = prefs.getString("token", DEVICE_TOKEN);
  deviceKeyGuardado = prefs.getString("device_key", DEVICE_KEY);
  especieGuardada = prefs.getString("specie", ESPECIE);
  backendGuardado = prefs.getString("backend", BACKEND_BASE_URL);
  bool configurada = prefs.getBool("provisioned", false);
  prefs.end();

  // El backend reescribe config.h al crear una planta o al consultar credenciales.
  // Si la NVS quedó con una identidad anterior (planta borrada, cambio de
  // dispositivo), la identidad compilada manda: se guarda sin tocar WiFi ni URL.
  if (String(DEVICE_ID).length() > 0 && deviceIdGuardado != String(DEVICE_ID)) {
    Serial.println(F("[Config] Identidad del config.h adoptada (NVS desactualizada)."));
    guardarIdentidad(DEVICE_ID, DEVICE_TOKEN, DEVICE_KEY, ESPECIE);
  }

  if (!configurada) {
    iniciarProvisioning();
  }
}

void guardarConfiguracion(const String& ssid, const String& pass, const String& backend) {
  String id = deviceIdGuardado.length() > 0 ? deviceIdGuardado : String(DEVICE_ID);
  String token = tokenGuardado.length() > 0 ? tokenGuardado : String(DEVICE_TOKEN);
  String clave = deviceKeyGuardado.length() > 0 ? deviceKeyGuardado : String(DEVICE_KEY);
  String specie = especieGuardada.length() > 0 ? especieGuardada : String(ESPECIE);
  String url = backend.length() > 0 ? backend : backendGuardado;

  prefs.begin("matera", false);
  prefs.putString("wifi_ssid", ssid);
  prefs.putString("wifi_pass", pass);
  prefs.putString("device", id);
  prefs.putString("device_key", clave);
  prefs.putString("specie", specie);
  prefs.putString("backend", url);
  prefs.putString("token", token);
  prefs.putBool("provisioned", true);
  prefs.end();

  ssidGuardado = ssid;
  passGuardado = pass;
  deviceIdGuardado = id;
  deviceKeyGuardado = clave;
  especieGuardada = specie;
  backendGuardado = url;
  tokenGuardado = token;
}

void guardarIdentidad(
  const String& id,
  const String& token,
  const String& clave,
  const String& especie
) {
  prefs.begin("matera", false);
  prefs.putString("device", id);
  prefs.putString("token", token);
  prefs.putString("device_key", clave);
  if (especie.length() > 0) prefs.putString("specie", especie);
  prefs.putBool("provisioned", true);
  prefs.end();

  deviceIdGuardado = id;
  tokenGuardado = token;
  deviceKeyGuardado = clave;
  if (especie.length() > 0) especieGuardada = especie;
}

void manejarRaiz() {
  String token = servidor.arg("t");
  String specie = servidor.arg("e");
  String backend = servidor.arg("b");
  if (token.length() == 0) token = tokenGuardado;
  if (specie.length() == 0) specie = especieGuardada;
  if (backend.length() == 0) backend = backendGuardado;

  String html = "<!doctype html><html lang='es'><head><meta charset='utf-8'>";
  html += "<meta name='viewport' content='width=device-width,initial-scale=1'>";
  html += "<title>Configurar ESP32</title><style>";
  html += "body{font-family:system-ui,sans-serif;max-width:480px;margin:2rem auto;padding:0 1rem;color:#172033}";
  html += "h1{font-size:1.4rem}label{display:block;margin:.8rem 0;font-weight:600}";
  html += "input{width:100%;box-sizing:border-box;padding:.6rem;border:1px solid #cbd5e1;border-radius:.4rem}";
  html += "button{margin-top:1rem;padding:.7rem 1rem;background:#2563eb;color:#fff;border:0;border-radius:.4rem;font-weight:700}";
  html += "</style></head><body><h1>Configurar sensor ESP32</h1>";
  html += "<p>Elige tu WiFi y guarda. El token se descarga automáticamente del backend.</p>";
  html += "<form action='/save' method='GET'>";
  html += "<input type='hidden' name='d' value='" + escaparHtml(DEVICE_ID) + "'>";
  html += "<input type='hidden' name='t' value='" + escaparHtml(token) + "'>";
  html += "<input type='hidden' name='e' value='" + escaparHtml(specie) + "'>";
  html += "<label>Backend (URL del servidor)<input name='b' value='" + escaparHtml(backend)
       + "' placeholder='http://IP:5000' required></label>";
  html += "<label>Red WiFi<input name='s' list='redes' value='" + escaparHtml(ssidGuardado)
       + "' placeholder='Selecciona tu WiFi' required></label>";
  html += "<datalist id='redes'>" + opcionesRedes + "</datalist>";
  html += "<label>Contraseña<input type='password' name='p'></label>";
  html += "<button type='submit'>Guardar y reiniciar</button></form></body></html>";
  servidor.send(200, "text/html; charset=utf-8", html);
}

void manejarGuardado() {
  String dispositivo = servidor.arg("d");
  if (dispositivo.length() > 0 && dispositivo != String(DEVICE_ID)) {
    servidor.send(403, "text/plain", "DISPOSITIVO_NO_AUTORIZADO");
    return;
  }

  String ssid = servidor.arg("s");
  String pass = servidor.arg("p");
  String backend = servidor.arg("b");
  if (ssid.length() == 0 || backend.length() == 0) {
    manejarRaiz();
    return;
  }

  guardarConfiguracion(ssid, pass, backend);
  servidor.send(
    200,
    "text/html; charset=utf-8",
    "<!doctype html><html lang='es'><head><meta charset='utf-8'></head><body>"
    "<h1>Configuración guardada</h1><p>La ESP32 se reiniciará y conectará a tu WiFi.</p>"
    "</body></html>"
  );
  delay(800);
  servidor.client().stop();
  ESP.restart();
}

void iniciarProvisioning() {
  if (modoProvisioning) return;
  modoProvisioning = true;

  WiFi.disconnect(true);
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAPConfig(
    IPAddress(192, 168, 4, 1),
    IPAddress(192, 168, 4, 1),
    IPAddress(255, 255, 255, 0)
  );
  WiFi.softAP(apSsid().c_str());

  opcionesRedes = "";
  int cantidad = WiFi.scanNetworks();
  for (int i = 0; i < cantidad; i++) {
    String red = WiFi.SSID(i);
    if (red.length() == 0) continue;
    opcionesRedes += "<option value='" + escaparHtml(red) + "'>" + escaparHtml(red) + "</option>";
  }
  WiFi.scanDelete();

  dns.start(53, "*", WiFi.softAPIP());
  servidor.on("/", manejarRaiz);
  servidor.on("/save", manejarGuardado);
  servidor.onNotFound(manejarRaiz);
  servidor.begin();

  mostrarQr();
  Serial.printf("[AP] SSID=%s | Portal=http://192.168.4.1/\n", apSsid().c_str());
}

bool conectarWiFi() {
  if (WiFi.status() == WL_CONNECTED) return true;
  Serial.printf("[WiFi] Conectando a %s", ssidGuardado.c_str());
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.persistent(false);
  WiFi.begin(ssidGuardado.c_str(), passGuardado.c_str());
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) {
    delay(500);
    Serial.print(F("."));
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] IP=%s\n", WiFi.localIP().toString().c_str());
    return true;
  }
  Serial.println(F("\n[WiFi] No conectó."));
  return false;
}

void sincronizarHora() {
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  for (int i = 0; i < 20 && time(nullptr) < 100000; i++) delay(500);
}

time_t horaBaseCompilacion() {
  static time_t base = 0;
  if (base != 0) return base;
  const char* meses = "JanFebMarAprMayJunJulAugSepOctNovDec";
  char nombreMes[4] = {0};
  int dia = 1, anio = 2026, hora = 0, minuto = 0, segundo = 0;
  sscanf(__DATE__, "%3s %d %d", nombreMes, &dia, &anio);
  sscanf(__TIME__, "%d:%d:%d", &hora, &minuto, &segundo);
  int mes = 0;
  for (int i = 0; i < 12; i++) {
    if (strncmp(nombreMes, meses + i * 3, 3) == 0) {
      mes = i;
      break;
    }
  }
  struct tm t = {};
  t.tm_year = anio - 1900;
  t.tm_mon = mes;
  t.tm_mday = dia;
  t.tm_hour = hora;
  t.tm_min = minuto;
  t.tm_sec = segundo;
  base = mktime(&t);
  if (base < 100000) base = 100000;
  return base;
}

String marcaTemporal() {
  time_t ahora = time(nullptr);
  if (ahora < 100000) ahora = horaBaseCompilacion() + millis() / 1000UL;
  struct tm info;
  if (!gmtime_r(&ahora, &info)) return "";
  char buffer[32];
  strftime(buffer, sizeof(buffer), "%Y-%m-%dT%H:%M:%SZ", &info);
  return String(buffer);
}

float leerLuzDigital() {
  int valor = digitalRead(PIN_LDR);
#if LDR_DO_ACTIVO_LOW
  bool conLuz = (valor == LOW);
#else
  bool conLuz = (valor == HIGH);
#endif
  float luz = conLuz ? LDR_LUX_CLARO : LDR_LUX_OSCURO;
  Serial.printf("[LDR] DO=%d -> %.0f lux\n", valor, luz);
  return luz;
}

String extraerCampo(const String& json, const char* nombre) {
  String clave = String("\"") + nombre + "\"";
  int inicio = json.indexOf(clave);
  if (inicio < 0) return "";
  inicio = json.indexOf(':', inicio + clave.length());
  if (inicio < 0) return "";
  inicio++;
  while (inicio < (int)json.length() && isspace((unsigned char)json[inicio])) inicio++;
  if (inicio >= (int)json.length() || json[inicio] != '"') return "";
  inicio++;
  int fin = json.indexOf('"', inicio);
  if (fin < 0) return "";
  return json.substring(inicio, fin);
}

bool esVerdadero(const String& json, const char* nombre) {
  String clave = String("\"") + nombre + "\"";
  int inicio = json.indexOf(clave);
  if (inicio < 0) return false;
  inicio = json.indexOf(':', inicio + clave.length());
  if (inicio < 0) return false;
  inicio++;
  while (inicio < (int)json.length() && isspace((unsigned char)json[inicio])) inicio++;
  return json.substring(inicio, inicio + 4) == "true";
}

void datosDelBackend(String& host, uint16_t& puerto, bool& usaTls) {
  String direccion = backendGuardado;
  usaTls = direccion.startsWith("https://");
  int esquema = direccion.indexOf("://");
  if (esquema >= 0) direccion = direccion.substring(esquema + 3);
  int barra = direccion.indexOf('/');
  if (barra >= 0) direccion = direccion.substring(0, barra);
  int separador = direccion.lastIndexOf(':');
  if (separador >= 0) {
    host = direccion.substring(0, separador);
    puerto = direccion.substring(separador + 1).toInt();
  } else {
    host = direccion;
    puerto = usaTls ? 443 : 80;
  }
  if (puerto == 0) puerto = usaTls ? 443 : 80;
}

void mostrarCarita(const String& estado) {
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);
  const int centroX = OLED_WIDTH / 2;
  const int centroY = OLED_HEIGHT / 2 - 4;
  display.drawCircle(centroX, centroY, 22, SSD1306_WHITE);

  if (estado == "SALUDABLE") {
    display.fillCircle(centroX - 8, centroY - 7, 3, SSD1306_WHITE);
    display.fillCircle(centroX + 8, centroY - 7, 3, SSD1306_WHITE);
    display.drawLine(centroX - 12, centroY + 5, centroX - 6, centroY + 11, SSD1306_WHITE);
    display.drawLine(centroX - 6, centroY + 11, centroX + 6, centroY + 11, SSD1306_WHITE);
    display.drawLine(centroX + 6, centroY + 11, centroX + 12, centroY + 5, SSD1306_WHITE);
  } else if (estado == "EN_RIESGO") {
    display.fillCircle(centroX - 8, centroY - 7, 3, SSD1306_WHITE);
    display.fillCircle(centroX + 8, centroY - 7, 3, SSD1306_WHITE);
    display.drawLine(centroX - 13, centroY - 14, centroX - 5, centroY - 11, SSD1306_WHITE);
    display.drawLine(centroX + 5, centroY - 11, centroX + 13, centroY - 14, SSD1306_WHITE);
    display.drawLine(centroX - 10, centroY + 9, centroX + 10, centroY + 9, SSD1306_WHITE);
  } else if (estado == "CRITICO") {
    display.fillCircle(centroX - 8, centroY - 7, 3, SSD1306_WHITE);
    display.fillCircle(centroX + 8, centroY - 7, 3, SSD1306_WHITE);
    display.drawLine(centroX - 12, centroY + 11, centroX - 6, centroY + 5, SSD1306_WHITE);
    display.drawLine(centroX - 6, centroY + 5, centroX + 6, centroY + 5, SSD1306_WHITE);
    display.drawLine(centroX + 6, centroY + 5, centroX + 12, centroY + 11, SSD1306_WHITE);
  } else {
    display.fillCircle(centroX - 8, centroY - 7, 3, SSD1306_WHITE);
    display.fillCircle(centroX + 8, centroY - 7, 3, SSD1306_WHITE);
    display.drawLine(centroX - 10, centroY + 9, centroX + 10, centroY + 9, SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(8, 56);
    display.print("Esperando lectura");
  }
  display.display();
}

void enviarPayloadWebSocket(const String& payload) {
  wsIdAck++;
  String mensaje = "42" WS_NAMESPACE "," + String(wsIdAck) + "[\"lectura\"," + payload + "]";
  webSocket.sendTXT(mensaje);
  wsPayloadPendiente = payload;
  wsAckPendiente = true;
  wsFechaAck = millis();
}

void reconectarWebSocket() {
  wsConectado = false;
  wsTokenConectado = "";
  webSocket.disconnect();
  configurarWebSocket();
}

void procesarErrorToken(const String& error) {
  wsAckPendiente = false;
  if (error.length() == 0) return;
  if (error == "TOKEN_REVOCADO" || error == "TOKEN_INVALIDO"
      || error == "ALCANCE_INSUFICIENTE" || error == "TOKEN_REQUERIDO") {
    if (renovarToken()) {
      reconectarWebSocket();
      return;
    }
  }
  Serial.printf(
    "[WS] No pude renovar (%s). Device NVS=%s config.h=%s\n",
    error.c_str(),
    deviceIdGuardado.c_str(),
    DEVICE_ID
  );
  mostrarTexto("TOKEN REVOCADO", error, "Regraba firmware");
}

void procesarAckWebSocket(const String& mensaje) {
  wsAckPendiente = false;
  String payload = wsPayloadPendiente;
  wsPayloadPendiente = "";
  if (esVerdadero(mensaje, "ok")) {
    ultimoEstadoOk = millis();
    ultimoAvisoSinLectura = 0;
    String estado = extraerCampo(mensaje, "estado");
    if (estado.length() == 0) estado = "SIN_ESTADO";
    mostrarCarita(estado);
    return;
  }
  procesarErrorToken(extraerCampo(mensaje, "error"));
  if (payload.length() > 0) wsPayloadPendiente = payload;
}

void procesarPlantaAsignada(const String& mensaje) {
  String id = extraerCampo(mensaje, "dispositivo_id");
  String token = extraerCampo(mensaje, "token_dispositivo");
  String clave = extraerCampo(mensaje, "device_key");
  String especie = extraerCampo(mensaje, "especie");
  String backend = extraerCampo(mensaje, "backend_base_url");
  if (id.length() == 0 || token.length() == 0 || clave.length() == 0) return;

  guardarIdentidad(id, token, clave, especie);
  if (backend.length() > 0) {
    prefs.begin("matera", false);
    prefs.putString("backend", backend);
    prefs.end();
    backendGuardado = backend;
  }
  wsPayloadPendiente = "";
  wsAckPendiente = false;
  wsReconectarPendiente = true;
  mostrarCarita("SIN_ESTADO");
  Serial.println(F("[Config] Planta asignada por WebSocket."));
}

void manejarEventoWebSocket(WStype_t tipo, uint8_t* payload, size_t longitud) {
  if (tipo == WStype_DISCONNECTED) {
    wsConectado = false;
    return;
  }
  if (tipo != WStype_TEXT) return;

  String mensaje;
  mensaje.reserve(longitud);
  for (size_t i = 0; i < longitud; i++) mensaje += (char)payload[i];

  if (mensaje == "2") {
    webSocket.sendTXT("3");
    return;
  }
  if (mensaje.startsWith("0")) {
    String autenticacion = "40" WS_NAMESPACE ",{\"token\":\"" + tokenGuardado + "\"}";
    webSocket.sendTXT(autenticacion);
    return;
  }
  if (mensaje.startsWith("42" WS_NAMESPACE) && mensaje.indexOf("\"planta_asignada\"") >= 0) {
    procesarPlantaAsignada(mensaje);
    return;
  }
  if (mensaje.startsWith("40" WS_NAMESPACE)) {
    wsConectado = true;
    wsTokenConectado = tokenGuardado;
    mostrarCarita("SIN_ESTADO");
    if (wsPayloadPendiente.length() > 0) enviarPayloadWebSocket(wsPayloadPendiente);
    return;
  }
  if (mensaje.startsWith("44" WS_NAMESPACE)) {
    procesarErrorToken(extraerCampo(mensaje, "message"));
    return;
  }
  if (mensaje.startsWith("43" WS_NAMESPACE)) {
    procesarAckWebSocket(mensaje);
  }
}

void configurarWebSocket() {
  String host;
  uint16_t puerto = 80;
  bool usaTls = false;
  datosDelBackend(host, puerto, usaTls);
  if (host.length() == 0) return;

  if (usaTls) {
    webSocket.beginSSL(host, puerto, WS_PATH);
  } else {
    webSocket.begin(host, puerto, WS_PATH);
  }
  webSocket.onEvent(manejarEventoWebSocket);
  webSocket.setReconnectInterval(5000);
  wsConectado = false;
  wsTokenConectado = "";
}

bool renovarToken() {
  HTTPClient http;
  String url = backendGuardado + "/api/dispositivos/" + deviceIdGuardado + "/token";
  if (!http.begin(url)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Key", deviceKeyGuardado);
  int codigo = http.POST("{}");
  String cuerpo = http.getString();
  http.end();
  if (codigo != 200) {
    Serial.printf("[Token] Error %d: %s\n", codigo, cuerpo.c_str());
    return false;
  }
  String nuevo = extraerCampo(cuerpo, "token_dispositivo");
  if (nuevo.length() < 40) return false;
  tokenGuardado = nuevo;
  prefs.begin("matera", false);
  prefs.putString("token", tokenGuardado);
  prefs.end();
  Serial.println(F("[Token] Renovado automáticamente."));
  return true;
}

bool guardarBackendDescubierto(const String& url) {
  String normalizada = url;
  normalizada.trim();
  while (normalizada.endsWith("/")) normalizada.remove(normalizada.length() - 1);
  if (!normalizada.startsWith("http://") && !normalizada.startsWith("https://")) {
    return false;
  }
  prefs.begin("matera", false);
  prefs.putString("backend", normalizada);
  prefs.end();
  backendGuardado = normalizada;
  Serial.printf("[Descubrimiento] Backend actualizado: %s\n", normalizada.c_str());
  return true;
}

bool descubrirBackend() {
  if (WiFi.status() != WL_CONNECTED) return false;

  WiFiUDP udp;
  if (!udp.begin(42124)) return false;
  udp.beginPacket("255.255.255.255", DESCUBRIMIENTO_PUERTO);
  udp.write(
    (const uint8_t*)DESCUBRIMIENTO_PETICION,
    strlen(DESCUBRIMIENTO_PETICION)
  );
  bool enviado = udp.endPacket();
  if (!enviado) {
    udp.stop();
    return false;
  }

  Serial.println(F("[Descubrimiento] Buscando backend en la red..."));
  unsigned long inicio = millis();
  char buf[256];
  while (millis() - inicio < 2000) {
    int tamano = udp.parsePacket();
    if (tamano > 0) {
      int leidos = udp.read(buf, sizeof(buf) - 1);
      if (leidos > 0) {
        buf[leidos] = '\0';
        String respuesta(buf);
        if (respuesta.startsWith(DESCUBRIMIENTO_RESPUESTA)) {
          String url = respuesta.substring(strlen(DESCUBRIMIENTO_RESPUESTA));
          udp.stop();
          return guardarBackendDescubierto(url);
        }
      }
    }
    delay(20);
  }
  udp.stop();
  Serial.println(F("[Descubrimiento] Sin respuesta; conservo la URL guardada."));
  return false;
}

bool asegurarBackend() {
  if (renovarToken()) return true;
  if (descubrirBackend()) return renovarToken();
  return false;
}

bool sincronizarConfiguracionDesdeBackend() {
  if (tokenGuardado.length() < 40) return false;

  HTTPClient http;
  String url = backendGuardado + "/api/dispositivos/" + deviceIdGuardado
             + "/configuracion";
  if (!http.begin(url)) return false;
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", "Bearer " + tokenGuardado);
  int codigo = http.POST("{}");
  String cuerpo = http.getString();
  http.end();

  if (codigo != 200) {
    Serial.printf("[Config] Sincronización %d: %s\n", codigo, cuerpo.c_str());
    return false;
  }
  if (!esVerdadero(cuerpo, "actualizado")) return true;

  String id = extraerCampo(cuerpo, "dispositivo_id");
  String token = extraerCampo(cuerpo, "token_dispositivo");
  String clave = extraerCampo(cuerpo, "device_key");
  String especie = extraerCampo(cuerpo, "especie");
  if (id.length() == 0 || token.length() < 40 || clave.length() == 0) return false;

  guardarIdentidad(id, token, clave, especie);
  wsPayloadPendiente = "";
  wsAckPendiente = false;
  Serial.println(F("[Config] Planta recuperada al arrancar."));
  return true;
}

void enviarLectura(float humedad, float luz, float temperatura, int infrarrojo) {
  if (tokenGuardado.length() < 40 && !renovarToken()) {
    mostrarTexto("SIN TOKEN", "No se pudo renovar", "Revisa el backend");
    return;
  }
  if (!wsConectado || wsTokenConectado != tokenGuardado) {
    configurarWebSocket();
    return;
  }

  String fecha = marcaTemporal();
  if (fecha.length() == 0) return;

  String payload = "{";
  payload += "\"dispositivo_id\":\"" + deviceIdGuardado + "\",";
  payload += "\"especie\":\"" + especieGuardada + "\",";
  payload += "\"marca_temporal\":\"" + fecha + "\",";
  payload += "\"humedad\":" + String(humedad, 1) + ",";
  payload += "\"luz\":" + String(luz, 1) + ",";
  payload += "\"temperatura\":" + String(temperatura, 1) + ",";
  payload += "\"infrarrojo\":" + String(infrarrojo) + "}";

  enviarPayloadWebSocket(payload);
}

void setup() {
  Serial.begin(115200);
  Serial.println(F("[CMD] RECONF: WiFi+IP | QR: todo | ESTADO | BACKEND http://IP:5000"));
  iniciarOled();

  pinMode(PIN_IR, INPUT_PULLUP);
  pinMode(PIN_LDR, INPUT);
#if DHT_ES_DHT11
  dht.setup(PIN_DHT, DHTesp::DHT11);
#else
  dht.setup(PIN_DHT, DHTesp::DHT22);
#endif

  cargarConfiguracion();
  if (modoProvisioning) return;

  if (!conectarWiFi()) {
    iniciarProvisioning();
    return;
  }

  sincronizarHora();
  bool tokenOk = asegurarBackend();
  ultimoDescubrimiento = millis();
  bool syncOk = sincronizarConfiguracionDesdeBackend();
  configurarWebSocket();
  if (tokenOk && syncOk) {
    mostrarTexto("WIFI OK", "Conectando WebSocket", apSsid());
  } else {
    mostrarTexto("BACKEND?", "Revisa IP del servidor", backendGuardado);
  }
}

void loop() {
  revisarComandosSerie();
  if (modoProvisioning) {
    dns.processNextRequest();
    servidor.handleClient();
    delay(10);
    return;
  }

  if (WiFi.status() != WL_CONNECTED && !conectarWiFi()) {
    iniciarProvisioning();
    return;
  }

  webSocket.loop();
  if (wsReconectarPendiente) {
    wsReconectarPendiente = false;
    reconectarWebSocket();
  }
  if (!wsConectado && millis() - ultimoDescubrimiento > 60000) {
    ultimoDescubrimiento = millis();
    if (descubrirBackend() && renovarToken()) reconectarWebSocket();
  }
  if (wsAckPendiente && millis() - wsFechaAck > 12000) {
    reconectarWebSocket();
  }
  if (wsConectado && millis() - ultimoEstadoOk > 30000
      && millis() - ultimoAvisoSinLectura > 30000) {
    ultimoAvisoSinLectura = millis();
    mostrarTexto("SIN LECTURAS", "Revisa backend / IP", backendGuardado);
  }

  if (millis() - ultimoEnvio >= intervaloEnvio) {
    ultimoEnvio = millis();
    TempAndHumidity lectura = dht.getTempAndHumidity();
    if (dht.getStatus() != DHTesp::ERROR_NONE
        || isnan(lectura.temperature)
        || isnan(lectura.humidity)) {
      mostrarTexto("SENSOR DHT", "Lectura invalida", "Revisa el cableado");
      return;
    }
    int valorIr = digitalRead(PIN_IR);
    int infrarrojo = IR_ACTIVO_LOW ? (valorIr == LOW ? 1 : 0) : (valorIr == HIGH ? 1 : 0);
    enviarLectura(lectura.humidity, leerLuzDigital(), lectura.temperature, infrarrojo);
  }
  delay(50);
}
