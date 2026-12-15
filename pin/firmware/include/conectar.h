// Conectar un Pin desde la app (docs/pin-conectar.md de Ónix). Se incluye a la mitad de main.cpp: usa lienzo,
// linea, candado, redes, recordar_red, guardar_pc, pin_id y modo_conectar, que ya están declarados arriba.
//
// Cómo lo vive la persona: en la app pide un código de 6 números; en el Pin mantiene la corona y el botón de grabar
// 3 s (o Configuración › Conectar a otro Wi-Fi, o sale solo si el Pin no tiene ningún Wi-Fi guardado). El Pin prende
// su red Onix-XXXX (con la contraseña que sale en su pantalla); el iPhone abre solo la página (portal cautivo), ahí
// escoge su Wi-Fi, pone la contraseña y el código. El Pin entra a ese Wi-Fi, busca la PC, le manda el código, recibe su token y se reinicia ya conectado.
// v0.6: al vincularse también manda su llave pública ("wg_pub") y, si tu PC lo da de alta en tu nube, guarda lo del túnel.
//
// Con tu PC apagada (v0.6): la app le habla directo al Pin en http://192.168.4.1 (rutas con CORS, solo para la página de
// tu nube por Tailscale): /hola (con la llave pública del Pin), /redes, POST /nube {ssid, clave, codigo, nube:
// {endpoint, server_pub, ip}} contesta otra vez la llave pública y su nombre, y POST /cerrar_red apaga la red del Pin
// para que tu cel regrese a su Wi-Fi. La app le pasa la llave pública a tu nube; el Pin entra a tu Wi-Fi, abre el
// túnel y manda el código a 10.77.0.1.
//
// Contra una red falsa con el nombre del Pin (v0.6): la red Onix-XXXX lleva contraseña (10 letras al azar que salen en
// la pantalla del Pin, nueva cada vez), y con tu PC apagada la pantalla enseña la huella de la llave del Pin para que
// la compares con la de la app antes de que la app le pase tu Wi-Fi al Pin (y su llave a tu nube).
// Contra alguien de tu Wi-Fi que se haga pasar por tu PC (con tu PC prendida): al darle Conectar, la pantalla enseña la
// huella y se queda unos minutos después de «Listo»; la app enseña la de la llave que le llegó a tu PC. Si no
// coinciden, tu PC suelta esa llave y la quita de tu nube. Por el túnel el Pin solo recibe su llave del
// túnel, nunca el token de la casa.
#pragma once
#include <WebServer.h>
#include <DNSServer.h>
#include <WiFiUdp.h>
#include <lwip/sockets.h>
#include "portal.h"
#include "huella.h"                                     // huella, contraseña de la red y origen de la app
#if __has_include("qrcode.h")                           // el generador de QR que ya trae el núcleo del ESP32
extern "C" {
#include "qrcode.h"
}
#define CON_QR 1
#else
#define CON_QR 0
#endif

static const int PUERTO_DESCUBRIR = 8769;               // UDP: «ONIX?» y la PC contesta {"onix":1,"puerto":8766}
static const uint32_t CONECTAR_MAX_MS = 10UL * 60 * 1000;   // sin conectar en 10 min, se sale solo

// ------------------------------------------------------------------ encontrar tu PC en la red
static bool hola(const IPAddress &ip, int puerto, int espera_ms) {      // ¿ahí está Ónix? (no pide token)
  HTTPClient h; h.setConnectTimeout(espera_ms); h.setTimeout(espera_ms + 400);
  if (!h.begin(String("http://") + ip.toString() + ":" + puerto + "/pin/hola")) return false;
  int c = h.GET();
  bool ok = c == 200 && h.getString().indexOf("\"onix\"") >= 0;
  h.end();
  return ok;
}
static bool descubrir_udp(IPAddress &ip, int &puerto) {
  WiFiUDP u;
  if (!u.begin(48769)) return false;
  for (int intento = 0; intento < 2; intento++) {
    u.beginPacket(WiFi.broadcastIP(), PUERTO_DESCUBRIR); u.print("ONIX?"); u.endPacket();
    uint32_t t0 = millis();
    while (millis() - t0 < 1500) {
      if (u.parsePacket() > 0) {
        char b[200]; int k = u.read(b, sizeof(b) - 1); b[max(k, 0)] = 0;
        JsonDocument d;
        if (!deserializeJson(d, b) && (d["onix"] | 0) == 1) { ip = u.remoteIP(); puerto = d["puerto"] | 8766; u.stop(); return true; }
      }
      delay(20);
    }
  }
  u.stop();
  return false;
}
// toda la red (/24) de 8 en 8: se abren las conexiones al puerto del puente a la vez y se espera 300 ms
static bool descubrir_barrido(IPAddress &ip, int puerto) {
  IPAddress yo = WiFi.localIP();
  for (int desde = 1; desde < 255; desde += 8) {
    int fds[8]; IPAddress cand[8]; bool hecho[8] = {}; int n = 0;
    for (int k = 0; k < 8 && desde + k < 255; k++) {
      IPAddress c(yo[0], yo[1], yo[2], desde + k);
      if (c == yo) continue;
      int fd = lwip_socket(AF_INET, SOCK_STREAM, 0);
      if (fd < 0) continue;
      lwip_fcntl(fd, F_SETFL, lwip_fcntl(fd, F_GETFL, 0) | O_NONBLOCK);
      struct sockaddr_in a = {};
      a.sin_family = AF_INET; a.sin_port = htons(puerto); a.sin_addr.s_addr = (uint32_t)c;
      lwip_connect(fd, (struct sockaddr *)&a, sizeof(a));
      fds[n] = fd; cand[n] = c; n++;
    }
    std::vector<IPAddress> abiertos;
    uint32_t t0 = millis();
    while (millis() - t0 < 300) {
      fd_set ws; FD_ZERO(&ws); int m = -1;
      for (int i = 0; i < n; i++) if (!hecho[i]) { FD_SET(fds[i], &ws); m = max(m, fds[i]); }
      if (m < 0) break;
      struct timeval tv = {0, (long)(300 - (millis() - t0)) * 1000};
      if (lwip_select(m + 1, nullptr, &ws, nullptr, &tv) <= 0) break;
      for (int i = 0; i < n; i++) if (!hecho[i] && FD_ISSET(fds[i], &ws)) {
        hecho[i] = true;
        int err = 0; socklen_t l = sizeof(err);
        lwip_getsockopt(fds[i], SOL_SOCKET, SO_ERROR, &err, &l);
        if (!err) abiertos.push_back(cand[i]);
      }
    }
    for (int i = 0; i < n; i++) lwip_close(fds[i]);
    for (IPAddress &c : abiertos) if (hola(c, puerto, 800)) { ip = c; return true; }
  }
  return false;
}
// en este orden: UDP, la puerta de enlace (el hotspot de la laptop) y toda la red
static bool descubrir_pc(IPAddress &ip, int &puerto) {
  if (WiFi.status() != WL_CONNECTED) return false;
  if (descubrir_udp(ip, puerto)) { Serial.printf("PC encontrada por UDP: %s\n", ip.toString().c_str()); return true; }
  puerto = g_puerto ? g_puerto : 8766;
  IPAddress gw = WiFi.gatewayIP();
  if (hola(gw, puerto, 800)) { ip = gw; Serial.println("PC encontrada en la puerta de enlace"); return true; }
  if (descubrir_barrido(ip, puerto)) { Serial.printf("PC encontrada barriendo la red: %s\n", ip.toString().c_str()); return true; }
  return false;
}

// ------------------------------------------------------------------ el modo conectar (red propia + página)
static WebServer *web = nullptr;
static DNSServer *dns = nullptr;
static String cx_estado = "esperando", cx_detalle, cx_ssid, cx_clave, cx_codigo, cx_usuario;
static String cx_cuenta;                                 // la cuenta del Wi-Fi (redes de escuela u oficina); vacía en las de casa
static volatile bool cx_ocupado = false, cx_salir = false;
static uint32_t cx_desde = 0, cx_listo_desde = 0;
static String redes_json = "[]";
static uint32_t redes_t = 0;
static int canal_ap = 1;
// con tu PC apagada: lo que mandó la app (lo público del túnel, sin token: ese llega por el túnel)
static TunelCfg cx_tunel;
static char cx_clave_ap[12];                             // la contraseña de la red del Pin (sale en su pantalla)
static String cx_huella;                                 // la huella de mi llave, para compararla con la de la app
static volatile bool cx_ver_huella = false;              // con tu PC: ya me conecté y la app te pide comparar la huella
static const uint32_t HUELLA_MAX_MS = 3UL * 60 * 1000;  // cuánto se queda la huella en la pantalla después de «Listo»
static String cx_origen;                                 // la página de la app que ya le habló al Pin (las demás no)
static volatile uint32_t cx_cerrar_red_en = 0;          // cuándo apagar la red del Pin (0: todavía no)
static volatile bool cx_red_cerrada = false;
static const uint32_t NUBE_MAX_MS = 12UL * 60 * 1000;   // el código de la app dura 15 min

static void cx_poner(const String &e, const String &d = "") {
  xSemaphoreTake(candado, portMAX_DELAY); cx_estado = e; cx_detalle = d; xSemaphoreGive(candado);
  Serial.printf("Conectar: %s %s\n", e.c_str(), d.c_str());
}
static String cx_leer() { xSemaphoreTake(candado, portMAX_DELAY); String e = cx_estado; xSemaphoreGive(candado); return e; }

static void escanear() {                                 // las redes de 2.4 GHz, sin repetir, de la más fuerte a la más débil
  int n = WiFi.scanNetworks(false, false);
  std::vector<int> idx;
  for (int i = 0; i < n; i++) idx.push_back(i);
  std::sort(idx.begin(), idx.end(), [](int a, int b) { return WiFi.RSSI(a) > WiFi.RSSI(b); });
  JsonDocument d; JsonArray arr = d.to<JsonArray>();
  std::vector<String> vistas;
  for (int i : idx) {
    String s = WiFi.SSID(i);
    if (!s.length() || s == pin_id || std::find(vistas.begin(), vistas.end(), s) != vistas.end()) continue;
    if (vistas.empty()) canal_ap = WiFi.channel(i);       // la red propia va en el canal de la más fuerte (casi siempre
    vistas.push_back(s);                                 // la de la casa): así al entrar a ella el cel no se sale
    JsonObject o = arr.add<JsonObject>();
    o["ssid"] = s; o["rssi"] = WiFi.RSSI(i); o["segura"] = WiFi.encryptionType(i) != WIFI_AUTH_OPEN;
    { wifi_auth_mode_t m = WiFi.encryptionType(i);       // pide cuenta además de contraseña
      if (m == WIFI_AUTH_WPA2_ENTERPRISE || m == WIFI_AUTH_WPA3_ENTERPRISE || m == WIFI_AUTH_WPA2_WPA3_ENTERPRISE) o["cuenta"] = true; }
    if (vistas.size() >= 20) break;
  }
  String js; serializeJson(d, js);
  xSemaphoreTake(candado, portMAX_DELAY); redes_json = js; xSemaphoreGive(candado);
  WiFi.scanDelete();
  redes_t = millis();
}

// entrar al Wi-Fi que escogiste (la red del Pin sigue prendida mientras tanto). Solo aquí se reintenta solo: mientras
// esperas en la página la antena se queda quieta en el canal de la red del Pin (ver tarea_conectar)
static bool cx_entrar_wifi(const String &ssid, const String &clave, const String &cuenta) {
  if (!(WiFi.status() == WL_CONNECTED && WiFi.SSID() == ssid)) {
    WiFi.disconnect(false, false);
    vTaskDelay(pdMS_TO_TICKS(200));
    WiFi.setAutoReconnect(true);
    wifi_entrar(ssid, clave, cuenta);
    uint32_t t0 = millis();
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < (cuenta.length() ? 25000u : 15000u)) vTaskDelay(pdMS_TO_TICKS(250));
  }
  if (WiFi.status() == WL_CONNECTED) return true;
  WiFi.setAutoReconnect(false);                          // que no siga buscándola y moviendo el canal de la red del Pin
  WiFi.disconnect(false, false);
  return false;
}

// v0.9.9: el QR de la red del Pin. Lo escaneas con la cámara del cel y entra a Onix-XXXX sin escribir la contraseña;
// el cel abre solo la página. Se hace una vez por clave (la clave cambia cada vez que entras a este modo).
static uint8_t qr_mod[57 * 57];                         // hasta la versión 10 (57x57); la red del Pin cabe en la 3
static int qr_lado = 0;
static String qr_de;
#if CON_QR
static void qr_copiar(esp_qrcode_handle_t q) {
  int n = esp_qrcode_get_size(q);
  if (n <= 0 || n > 57) { qr_lado = 0; return; }
  for (int y = 0; y < n; y++)
    for (int x = 0; x < n; x++) qr_mod[y * n + x] = esp_qrcode_get_module(q, x, y) ? 1 : 0;
  qr_lado = n;
}
#endif
static String qr_escapar(const String &s) {             // en «WIFI:» los ; , : \ y " van con diagonal
  String r;
  for (char ch : s) { if (strchr("\\;,:\"", ch)) r += '\\'; r += ch; }
  return r;
}
static bool qr_red(const String &ssid, const String &clave) {
#if CON_QR
  String texto = "WIFI:T:WPA;S:" + qr_escapar(ssid) + ";P:" + qr_escapar(clave) + ";;";
  if (qr_de == texto) return qr_lado > 0;
  qr_de = texto; qr_lado = 0;
  esp_qrcode_config_t cfg = ESP_QRCODE_CONFIG_DEFAULT();
  cfg.display_func = qr_copiar;
  esp_qrcode_generate(&cfg, texto.c_str());
  return qr_lado > 0;
#else
  return false;
#endif
}
// los lectores esperan cuadritos oscuros sobre claro, con 2 de margen: un cuadro claro en medio de la pantalla
static void dibujar_qr(int cx, int cy, int lado_px) {
  const int n = qr_lado, total = n + 4;
  if (!n) return;
  const int m = max(2, lado_px / total), ancho = m * total, x0 = cx - ancho / 2, y0 = cy - ancho / 2;
  lienzo->fillRoundRect(x0, y0, ancho, ancho, m * 2, TINTA);
  for (int y = 0; y < n; y++)
    for (int x = 0; x < n; x++)
      if (qr_mod[y * n + x]) lienzo->fillRect(x0 + (x + 2) * m, y0 + (y + 2) * m, m, m, NEGRO);
}

// un intento: entrar al Wi-Fi, encontrar la PC y mandarle el código (en su propia tarea: la página sigue contestando)
static void tarea_intento(void *) {
  xSemaphoreTake(candado, portMAX_DELAY);
  String ssid = cx_ssid, clave = cx_clave, codigo = cx_codigo, cuenta = cx_cuenta;
  xSemaphoreGive(candado);
  cx_poner("probando");
  if (!cx_entrar_wifi(ssid, clave, cuenta)) {
    cx_poner("wifi_mal");
    cx_ocupado = false; vTaskDelete(nullptr); return;
  }
  if (!codigo.length()) {                               // v0.9.9: ya es tuyo, solo cambias de Wi-Fi (su llave se queda)
    recordar_red(ssid, clave, cuenta);
    cx_poner("buscando");
    IPAddress ip; int puerto = g_puerto ? g_puerto : 8766;
    if (descubrir_pc(ip, puerto)) guardar_pc(ip.toString(), puerto, "");   // si no está tu PC, se va a tu nube
    cx_ver_huella = false;
    cx_listo_desde = millis();
    cx_poner("listo", "Wi-Fi guardado");
    cx_ocupado = false; vTaskDelete(nullptr); return;
  }
  cx_poner("buscando");
  IPAddress ip; int puerto = 8766;
  if (!descubrir_pc(ip, puerto)) {
    cx_poner("sin_pc");
    cx_ocupado = false; vTaskDelete(nullptr); return;
  }
  cx_poner("vinculando");
  JsonDocument q;
  q["codigo"] = codigo; q["id"] = pin_id; q["modelo"] = MODELO_PIN; q["version"] = VERSION_PIN;
  bool con_llave = TUNEL_NUBE && tunel_permitido && tunel_llaves();
  if (con_llave) q["wg_pub"] = wg_pub();                // solo la pública: tu PC la amarra al código
  String cuerpo; serializeJson(q, cuerpo);
  HTTPClient h; h.setTimeout(12000);
  h.begin(String("http://") + ip.toString() + ":" + puerto + "/pin/vincular");
  h.addHeader("Content-Type", "application/json");
  int c = h.POST(cuerpo);
  String r = c > 0 ? h.getString() : String("");
  h.end();
  JsonDocument d; deserializeJson(d, r);
  String token = d["token"] | "";
  if (c == 200 && token.length()) {
    recordar_red(ssid, clave, cuenta);
    guardar_pc(ip.toString(), d["puerto"] | puerto, token);   // el token no se imprime nunca
    TunelCfg t;                                           // tu PC ya lo dio de alta en tu nube: el túnel queda listo
    if (!d["nube"].isNull() && tunel_de_json(d["nube"], t, true)) tunel_guardar(t);
    else if (d["nube_pendiente"] | false) Serial.println("Túnel: tu nube no contestó; se lo pido a tu PC más tarde");
    String h = con_llave ? tunel_huella() : String("");
    xSemaphoreTake(candado, portMAX_DELAY); cx_usuario = String(d["usuario"] | ""); cx_huella = h; xSemaphoreGive(candado);
    // la app te enseña la huella de la llave que le llegó a tu PC: la mía se queda en la pantalla para compararla
    cx_ver_huella = h.length() > 0;
    cx_listo_desde = millis();
    cx_poner("listo");
  } else if (c == 401) {
    cx_poner("codigo_mal", String(d["error"] | "Código equivocado. Revísalo en la app."));
  } else if (c == 403) {
    cx_poner("sin_pc", String(d["error"] | "Tu PC no aceptó al Pin desde esta red."));
  } else {
    cx_poner("sin_pc", "Encontré tu PC pero no contestó. Intenta otra vez.");
  }
  cx_ocupado = false;
  vTaskDelete(nullptr);
}

// con tu PC apagada: entrar al Wi-Fi, esperar a que tu cel le pase mi llave a tu nube, abrir el túnel y mandar el código
static void tarea_nube_intento(void *) {
  xSemaphoreTake(candado, portMAX_DELAY);
  String ssid = cx_ssid, clave = cx_clave, codigo = cx_codigo, cuenta = cx_cuenta;
  TunelCfg cfg = cx_tunel;
  xSemaphoreGive(candado);
  cx_poner("probando");
  if (!cx_entrar_wifi(ssid, clave, cuenta)) {
    cx_poner("wifi_mal");
    cx_ocupado = false; vTaskDelete(nullptr); return;
  }
  cx_poner("esperando_nube");                            // ya tengo Wi-Fi: falta que tu cel le avise a tu nube
  if (!cx_cerrar_red_en) cx_cerrar_red_en = (millis() + 90000) | 1;   // si la app no avisa, la red se apaga sola
  tunel_bajar();
  tunel_poner(cfg);                                      // todavía sin guardar: solo se guarda si todo sale bien
  bool listo = false;
  uint32_t t0 = millis();
  while (millis() - t0 < NUBE_MAX_MS && !cx_salir) {
    if (WiFi.status() != WL_CONNECTED) { WiFi.reconnect(); vTaskDelay(pdMS_TO_TICKS(3000)); continue; }
    if (!tunel_subir(6000)) continue;                    // tu nube todavía no conoce mi llave (tu cel no le ha avisado)
    cx_poner("vinculando");
    JsonDocument q;
    q["codigo"] = codigo; q["id"] = pin_id; q["modelo"] = MODELO_PIN; q["version"] = VERSION_PIN; q["wg_pub"] = wg_pub();
    String cuerpo; serializeJson(q, cuerpo);
    HTTPClient h; h.setTimeout(12000);
    h.begin(tunel_base() + "/pin/vincular");             // por el túnel: solo llega a 10.77.0.1, cifrado
    h.addHeader("Content-Type", "application/json");
    int c = h.POST(cuerpo);
    String r = c > 0 ? h.getString() : String("");
    h.end();
    JsonDocument d; deserializeJson(d, r);
    TunelCfg con_llave;
    // por el túnel solo llega la llave del túnel (nunca el token de la casa): este Pin le habla a tu nube; para que
    // también hable directo con tu PC en tu Wi-Fi, se conecta una vez con tu PC prendida
    if (c == 200 && tunel_de_json(d["nube"], con_llave, true)) {
      recordar_red(ssid, clave, cuenta);
      tunel_guardar(con_llave);                           // la llave del túnel no se imprime
      tunel_poner_permitido(true); tunel_poner_onix(true);
      xSemaphoreTake(candado, portMAX_DELAY); cx_usuario = String(d["usuario"] | ""); xSemaphoreGive(candado);
      cx_listo_desde = millis();
      cx_poner("listo");
      listo = true;
      break;
    }
    if (c == 401) { cx_poner("codigo_mal", String(d["error"] | "Ese código ya no sirve. Pide otro en la app.")); break; }
    cx_poner("esperando_nube", String(d["error"] | ""));
    vTaskDelay(pdMS_TO_TICKS(4000));
  }
  if (!listo) {
    tunel_bajar();
    tunel_cargar();                                      // lo que tenía antes, tal cual
    if (cx_leer() != "codigo_mal") cx_poner("sin_nube", "No llegué a tu nube. Pide otro código en la app e intenta otra vez.");
  }
  cx_ocupado = false;
  vTaskDelete(nullptr);
}

// ------------------------------------------------------------------ la app le habla directo al Pin (CORS)
// Solo la página del mismo Pin o la de tu nube por Tailscale, abierta por http con su IP 100.x (100.64.0.0/10) o con el
// nombre corto de tu nube. Y en cuanto la app le manda tu Wi-Fi (POST /nube), solo esa misma página: otra que tengas
// abierta en el cel ya no le puede mandar nada (el navegador pregunta antes y aquí se le dice que no).
static bool origen_ok(const String &o) {
  if (!o.length()) return true;                           // sin Origin: no es una página web
  if (o == "http://192.168.4.1") return true;             // la página del Pin
  if (cx_origen.length()) return o == cx_origen;          // ya hay app: solo ella
  return origen_de_tu_nube(o.c_str());                    // huella.h: la app desde tu nube (100.64/10 o nombre corto)
}
static bool es_json() { return web->header("Content-Type").startsWith("application/json"); }
static void cors() {
  String o = web->header("Origin");
  if (o.length() && origen_ok(o)) { web->sendHeader("Access-Control-Allow-Origin", o); web->sendHeader("Vary", "Origin"); }
}
static void antes_de_pedir() {                           // la pregunta del navegador antes de un POST con JSON
  if (!origen_ok(web->header("Origin"))) { web->send(403, "text/plain", ""); return; }
  cors();
  web->sendHeader("Access-Control-Allow-Methods", "GET, POST");
  web->sendHeader("Access-Control-Allow-Headers", "Content-Type");
  web->sendHeader("Access-Control-Allow-Private-Network", "true");
  web->sendHeader("Access-Control-Max-Age", "600");
  web->send(204, "text/plain", "");
}
static bool pedido_ok() {                                // POST de la app o de la página del Pin: con JSON y de buen origen
  if (origen_ok(web->header("Origin")) && es_json()) return true;
  web->send(403, "application/json", "{\"ok\":false}");
  return false;
}

static void a_la_pagina() { web->sendHeader("Location", "http://192.168.4.1/", true); web->send(302, "text/plain", ""); }

static void cx_apagar_red(const char *por_que) {        // el Pin se queda en tu Wi-Fi; tu cel regresa al suyo
  cx_red_cerrada = true;
  web->stop();
  dns->stop();
  WiFi.softAPdisconnect(true);
  Serial.printf("Conectar: apagué mi red; %s\n", por_que);
}

static void cerrar_y_reiniciar() {
  if (grabando_largo) parar_grab_larga();               // lo grabado se queda guardado y se sube después
  if (web) web->stop();
  if (dns) dns->stop();
  WiFi.softAPdisconnect(true);
  vTaskDelay(pdMS_TO_TICKS(2600));                      // tiempo para enseñar «Hola» o «Listo»
  ESP.restart();
}

static void tarea_conectar(void *) {
  // v0.9.10: el iPhone decía «No se puede conectar a la red» con Onix-XXXX. La antena del Pin es una sola: si el lado
  // de cliente sigue buscando tu Wi-Fi viejo, salta de canal en canal y la red del Pin se mueve con él. Pasaba sobre
  // todo cuando el Pin no encontraba tu Wi-Fi: el reintento automático del núcleo (cada «no encontré la red» vuelve a
  // empezar) y conectar_wifi de la tarea de red seguían corriendo. Ahora: sin reintento automático, conectar_wifi se
  // sale solo (mira modo_conectar) y se espera a que lo haga antes de prender la red del Pin.
  WiFi.setAutoReconnect(false);
  vTaskDelay(pdMS_TO_TICKS(800));                       // que las otras tareas suelten la red (conectar_wifi se sale en ≤ 250 ms)
  WiFi.disconnect(false, false);
  vTaskDelay(pdMS_TO_TICKS(200));
  WiFi.mode(WIFI_AP_STA);
  WiFi.setSleep(false);                                  // con ahorro de energía la red del Pin se pierde beacons
  escanear();
  if (canal_ap < 1 || canal_ap > 11) canal_ap = 6;       // el 12 y 13 no los usa un iPhone en México
  WiFi.softAPConfig(IPAddress(192, 168, 4, 1), IPAddress(192, 168, 4, 1), IPAddress(255, 255, 255, 0));
  {                                                      // la contraseña de la red del Pin: nueva cada vez
    uint8_t azar[64];
    esp_fill_random(azar, sizeof(azar));                 // con el radio ya prendido (WIFI_AP_STA): azar de verdad
    char c[12];
    while (!clave_ap(azar, sizeof(azar), c, sizeof(c))) esp_fill_random(azar, sizeof(azar));   // casi nunca repite
    memset(azar, 0, sizeof(azar));
    xSemaphoreTake(candado, portMAX_DELAY);
    strlcpy(cx_clave_ap, c, sizeof(cx_clave_ap));
    cx_huella = ""; cx_origen = ""; cx_ver_huella = false;
    xSemaphoreGive(candado);
  }
  WiFi.softAP(pin_id.c_str(), cx_clave_ap, canal_ap);    // WPA2: sin la contraseña de la pantalla nadie entra
  Serial.printf("Modo conectar: red %s en el canal %d (con contraseña, sale en la pantalla)\n", pin_id.c_str(), canal_ap);
  dns = new DNSServer();
  dns->setErrorReplyCode(DNSReplyCode::NoError);
  dns->start(53, "*", IPAddress(192, 168, 4, 1));      // todo lleva a la página: así iOS y Android la abren solos
  web = new WebServer(80);
  static const char *encabezados[] = {"Origin", "Content-Type"};
  web->collectHeaders(encabezados, 2);
  cx_cerrar_red_en = 0; cx_red_cerrada = false;
  web->on("/", HTTP_GET, [] { web->send_P(200, "text/html; charset=utf-8", PORTAL_HTML); });
  for (const char *r : {"/hola", "/redes", "/estado"}) web->on(r, HTTP_OPTIONS, antes_de_pedir);
  web->on("/hola", HTTP_GET, [] {                        // la app revisa que ya está en la red del Pin
    cors();
    JsonDocument d;
    d["onix_pin"] = 1; d["id"] = pin_id; d["version"] = VERSION_PIN; d["nube"] = (bool)TUNEL_NUBE;
    d["vinculado"] = g_token.length() > 0;               // ya es de alguien: la página no pide el código para cambiar de Wi-Fi
    // a la app de tu nube (no a la página del Pin): mi llave pública, para que compares su huella con la de mi
    // pantalla ANTES de pasarme tu Wi-Fi. Desde aquí la pantalla enseña la huella (ya entraste a mi red)
    String o = web->header("Origin");
    if (TUNEL_NUBE && o.length() && o != "http://192.168.4.1" && origen_ok(o) && tunel_llaves()) {
      d["wg_pub"] = wg_pub();                            // solo la pública
      String h = tunel_huella();
      xSemaphoreTake(candado, portMAX_DELAY); cx_huella = h; xSemaphoreGive(candado);
    }
    String js; serializeJson(d, js);
    web->send(200, "application/json", js);
  });
  web->on("/redes", HTTP_GET, [] {
    // buscar redes mueve la antena por todos los canales y el cel que acaba de entrar se puede salir: se usa la lista
    // de cuando prendió la red, y solo se vuelve a buscar si salió vacía o ya tiene 3 minutos
    bool vacia; xSemaphoreTake(candado, portMAX_DELAY); vacia = redes_json == "[]"; xSemaphoreGive(candado);
    if ((vacia || millis() - redes_t > 180000) && !cx_ocupado) escanear();
    xSemaphoreTake(candado, portMAX_DELAY); String js = redes_json; xSemaphoreGive(candado);
    cors();
    web->send(200, "application/json", js);
  });
  // con tu PC apagada: ya que comparaste la huella (de /hola), la app manda tu Wi-Fi, el código y lo público del túnel;
  // el Pin contesta su llave pública otra vez (la app revisa que sea la misma)
  web->on("/nube", HTTP_OPTIONS, antes_de_pedir);
  web->on("/nube", HTTP_POST, [] {
    if (!pedido_ok()) return;
    cors();
    if (!TUNEL_NUBE) { web->send(501, "application/json", "{\"ok\":false,\"error\":\"Este Pin no trae el túnel a la nube\"}"); return; }
    JsonDocument d;
    if (deserializeJson(d, web->arg("plain"))) { web->send(400, "application/json", "{\"ok\":false}"); return; }
    String ssid = d["ssid"] | "", clave = d["clave"] | "", codigo;
    for (char ch : String(d["codigo"] | "")) if (isdigit((unsigned char)ch)) codigo += ch;
    TunelCfg t;
    if (!ssid.length() || ssid.length() > 32 || clave.length() > 64 || codigo.length() != 6 || !tunel_de_json(d["nube"], t, false)) {
      web->send(400, "application/json", "{\"ok\":false,\"error\":\"Faltan datos o vienen raros\"}");
      return;
    }
    if (cx_ocupado || cx_leer() == "listo") { web->send(409, "application/json", "{\"ok\":false,\"error\":\"Ya me estoy conectando\"}"); return; }
    if (!tunel_llaves()) { web->send(500, "application/json", "{\"ok\":false,\"error\":\"No pude hacer mis llaves\"}"); return; }
    String origen = web->header("Origin");
    xSemaphoreTake(candado, portMAX_DELAY);
    cx_ssid = ssid; cx_clave = clave; cx_codigo = codigo; cx_tunel = t; cx_cuenta = String(d["cuenta"] | "").substring(0, 64);
    cx_huella = tunel_huella();                          // sale en la pantalla para compararla con la de la app
    xSemaphoreGive(candado);
    if (origen.length() && origen != "http://192.168.4.1") cx_origen = origen;   // de aquí en adelante, solo esta app
    cx_ocupado = true;
    cx_cerrar_red_en = 0;
    cx_poner("probando");
    xTaskCreatePinnedToCore(tarea_nube_intento, "nube_intento", 10240, nullptr, 1, nullptr, 0);
    JsonDocument r;
    r["ok"] = true; r["id"] = pin_id; r["wg_pub"] = wg_pub(); r["version"] = VERSION_PIN;   // nada secreto
    String js; serializeJson(r, js);
    web->send(200, "application/json", js);
  });
  // la app ya tiene todo: el Pin apaga su red en un momento y tu cel regresa solo a su Wi-Fi (o a sus datos)
  web->on("/cerrar_red", HTTP_OPTIONS, antes_de_pedir);
  web->on("/cerrar_red", HTTP_POST, [] {
    if (!pedido_ok()) return;
    cors();
    String e = cx_leer();
    if (e != "esperando_nube" && e != "vinculando") { web->send(409, "application/json", "{\"ok\":false}"); return; }
    cx_cerrar_red_en = (millis() + 2500) | 1;
    web->send(200, "application/json", "{\"ok\":true}");
  });
  web->on("/conectar", HTTP_POST, [] {
    if (!pedido_ok()) return;
    JsonDocument d;
    if (deserializeJson(d, web->arg("plain"))) { web->send(400, "application/json", "{\"ok\":false}"); return; }
    String ssid = d["ssid"] | "", clave = d["clave"] | "", codigo;
    for (char ch : String(d["codigo"] | "")) if (isdigit((unsigned char)ch)) codigo += ch;
    // sin código solo si el Pin ya tiene su llave con tu PC (cambiar de Wi-Fi); un Pin nuevo siempre lo pide
    bool sin_codigo = !codigo.length() && g_token.length();
    if (!ssid.length() || ssid.length() > 32 || (codigo.length() != 6 && !sin_codigo)) {
      web->send(400, "application/json", "{\"ok\":false}"); return;
    }
    if (cx_ocupado) { web->send(409, "application/json", "{\"ok\":false}"); return; }
    // desde aquí la pantalla enseña mi huella (la app te la va a pedir comparar cuando llegue a tu PC)
    String h = TUNEL_NUBE && tunel_permitido && tunel_llaves() ? tunel_huella() : String("");
    xSemaphoreTake(candado, portMAX_DELAY); cx_ssid = ssid; cx_clave = clave; cx_codigo = codigo; cx_huella = h; cx_cuenta = String(d["cuenta"] | "").substring(0, 64); xSemaphoreGive(candado);
    cx_ocupado = true;
    cx_poner("probando");
    xTaskCreatePinnedToCore(tarea_intento, "intento", 8192, nullptr, 1, nullptr, 0);
    web->send(200, "application/json", "{\"ok\":true}");
  });
  web->on("/estado", HTTP_GET, [] {
    JsonDocument d;
    xSemaphoreTake(candado, portMAX_DELAY); d["estado"] = cx_estado; d["detalle"] = cx_detalle; xSemaphoreGive(candado);
    String js; serializeJson(d, js);
    cors();
    web->send(200, "application/json", js);
  });
  // las direcciones con que los teléfonos revisan si hay internet: a la página, para que salga el portal
  for (const char *r : {"/hotspot-detect.html", "/library/test/success.html", "/generate_204", "/gen_204",
                        "/connecttest.txt", "/ncsi.txt", "/redirect", "/success.txt", "/canonical.html"})
    web->on(r, a_la_pagina);
  web->onNotFound(a_la_pagina);
  web->begin();
  for (;;) {
    if (!cx_red_cerrada) {
      dns->processNextRequest();
      web->handleClient();
    }
    uint32_t cerrar = cx_cerrar_red_en;
    if (cerrar && !cx_red_cerrada && (int32_t)(millis() - cerrar) > 0)   // con tu PC apagada: tu cel ya tiene lo suyo
      cx_apagar_red("sigo esperando a tu nube");
    if (cx_leer() == "listo" && millis() - cx_listo_desde > 6000) {    // la página ya leyó «listo»
      if (!cx_ver_huella) cerrar_y_reiniciar();
      // con tu PC: mi huella se queda unos minutos (o hasta un clic a la corona) para compararla con la app; mi red
      // se apaga para que tu cel regrese a su Wi-Fi y vea la app
      if (!cx_red_cerrada) cx_apagar_red("enseño mi huella para compararla con la app");
      if (millis() - cx_listo_desde > HUELLA_MAX_MS) cerrar_y_reiniciar();
      // ¿ya dijiste en la app «Sí, dice lo mismo»? Entonces la huella ya cumplió: fuera de esta pantalla de una vez
      // (antes se quedaba hasta 3 minutos o hasta un clic). Se le pregunta a tu PC cada 2 s, con petición firmada.
      static uint32_t ult_huella = 0;
      if (WiFi.status() == WL_CONNECTED && millis() - ult_huella > 2000) {
        ult_huella = millis();
        HTTPClient hv; hv.setTimeout(1500);
        const String ruta_v = "/pin/huella_vista";
        hv.begin(base() + ruta_v);
        autorizar(hv, "GET", ruta_v, SHA_VACIO);
        bool vista = false;
        if (hv.GET() == 200) { JsonDocument dv; if (!deserializeJson(dv, hv.getString())) vista = dv["ok"] | false; }
        hv.end();
        if (vista) { Serial.println("Huella confirmada en la app"); cerrar_y_reiniciar(); }
      }
    }
    if (cx_red_cerrada && !cx_ocupado && cx_leer() != "listo") cerrar_y_reiniciar();   // no se pudo: como estaba antes
    if (cx_salir || (!cx_ocupado && millis() - cx_desde > CONECTAR_MAX_MS)) cerrar_y_reiniciar();
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}

static void entrar_modo_conectar() {
  if (modo_conectar) return;
  modo_conectar = true;                                 // la tarea de red y la rápida se quedan quietas
  grabando = false;
  cx_desde = millis(); cx_salir = false; cx_ocupado = false;
  cx_poner("esperando");
  xTaskCreatePinnedToCore(tarea_conectar, "conectar", 12288, nullptr, 1, nullptr, 0);   // 12 K: además de la página, ahora pregunta por la huella
}

// lo que se ve en el Pin mientras tanto: su red, un circulito que gira y en qué va
static void dibujar_conectar(uint32_t t) {
  lienzo->fillScreen(NEGRO);
  String e = cx_leer();
  xSemaphoreTake(candado, portMAX_DELAY); String usuario = cx_usuario; xSemaphoreGive(candado);
  const int c = LCD_H / 2;
  if (e == "listo") {                                    // parpadea dos veces y saluda
    uint32_t d = t - cx_listo_desde;
    bool cerrados = (d / 160) % 2 == 0 && d < 640;
    const int cy = c - LCD_H / 12, sep = LCD_W / 6, r = LCD_W / 11;
    for (int lado = -1; lado <= 1; lado += 2) {
      if (cerrados) rect_suave(LCD_W / 2 + lado * sep - r, cy - 1.5f, 2 * r, 3, 1.5f, color_ojos());
      else circulo_suave(LCD_W / 2 + lado * sep, cy, r, color_ojos());
    }
    linea(usuario.length() ? "Hola, " + usuario : String("Listo"), c + LCD_H / 5, u8g2_font_helvB18_tf, TINTA);
    if (cx_ver_huella) {                                 // con tu PC: mi huella, en dos renglones como en la app
      xSemaphoreTake(candado, portMAX_DELAY); String h = cx_huella; xSemaphoreGive(candado);
      if (h.length() >= 19) {
        linea(h.substring(0, 9), c + LCD_H / 5 + LCD_H / 10, F_MONO, TENUE);
        linea(h.substring(10), c + LCD_H / 5 + LCD_H / 10 + LCD_H / 14, F_MONO, TENUE);
      }
    }
    return;
  }
  static const char *const ESTADOS[][2] = {
    {"esperando", "En tu cel: Wi-Fi"}, {"probando", "Entrando a tu Wi-Fi"}, {"buscando", "Buscando tu PC"},
    {"vinculando", "Conectando con Ónix"}, {"wifi_mal", "Sin acceso a tu Wi-Fi"}, {"sin_pc", "Tu PC no aparece"},
    {"codigo_mal", "Código equivocado"}, {"esperando_nube", "Esperando a tu nube"}, {"sin_nube", "Tu nube no contesta"}};
  String txt = e;
  for (auto &x : ESTADOS) if (e == x[0]) txt = x[1];
  bool mal = e == "wifi_mal" || e == "sin_pc" || e == "codigo_mal" || e == "sin_nube";
  // abajo: la contraseña de la red del Pin; en cuanto la app lo encuentra (con tu PC apagada) o le das Conectar en su
  // página (con tu PC), la huella de su llave en dos renglones: la app te pregunta si es la misma que ves aquí
  xSemaphoreTake(candado, portMAX_DELAY);
  String huella = cx_huella, clave = String(cx_clave_ap);
  xSemaphoreGive(candado);
  bool con_huella = huella.length() >= 19;
  // la contraseña va pegada (antes «abcde fghij» con un espacio para leerla, y parecía que el espacio era parte de ella)
  String abajo = con_huella ? huella.substring(0, 9) : clave.length() ? "Clave: " + clave : String("");
  String abajo2 = con_huella ? huella.substring(10) : String("");
#if LCD_OLED
  linea("Conecta tu Pin", 100, u8g2_font_helvB14_tf, TINTA);
  linea(e == "esperando" ? pin_id : txt, 140, u8g2_font_helvR14_tf, TINTA);
  linea(abajo, con_huella ? 168 : 176, u8g2_font_helvB14_tf, TINTA);
  if (con_huella) linea(abajo2, 190, u8g2_font_helvB14_tf, TINTA);
  if (!mal) for (int k = 0; k < 3; k++) if ((int)((t / 300) % 3) == k) lienzo->fillRect(LCD_W / 2 - 22 + 20 * k, con_huella ? 206 : 196, 6, 6, TINTA);
#else
  // en la redonda: qué hacer, el nombre de la red y su contraseña, cada uno con su etiqueta. La contraseña y la
  // huella van en Plex Mono, para que no se confunda ninguna letra al copiarlas.
  const float k = LCD_W / 240.0f;
  if (e == "esperando" && !con_huella && clave.length() && qr_red(pin_id, clave)) {
    // v0.9.9: el QR de su red en medio; abajo el nombre y la contraseña por si tu cámara no lo lee
    linea("Escanéalo con tu cel", c - (int)(82 * k), u8g2_font_helvR10_tf, TINTA);
    dibujar_qr(LCD_W / 2, c - (int)(4 * k), (int)(140 * k));
    linea(pin_id, c + (int)(80 * k), u8g2_font_helvR10_tf, TENUE);
    linea(clave, c + (int)(98 * k), F_MONO, TENUE);
    const int a = (t / 50) % ORILLA_MARCAS;              // las marcas de la orilla siguen dando la vuelta
    for (int q = 0; q < n_anillo; q++) {
      int d = ((int)anillo[q].ang - a + ORILLA_MARCAS) % ORILLA_MARCAS;
      if (d < 14) mezclar(anillo[q].i % LCD_W, anillo[q].i / LCD_W, TENUE, anillo[q].a * (d + 1) / 14);
    }
    return;
  }
  linea("Conecta tu Pin", c - (int)(60 * k), u8g2_font_helvB18_tf, TINTA);
  linea(e == "esperando" ? String("En tu cel: Ajustes, Wi-Fi") : txt, c - (int)(38 * k), u8g2_font_helvR10_tf, mal ? ROJO : TENUE);
  linea("Red", c - (int)(12 * k), u8g2_font_helvR10_tf, TENUE);
  linea(pin_id, c + (int)(8 * k), u8g2_font_helvB14_tf, TINTA);
  if (con_huella) {
    linea("Huella, compárala con la app", c + (int)(34 * k), u8g2_font_helvR10_tf, TENUE);
    linea(abajo, c + (int)(58 * k), F_MONO_G, TINTA);
    linea(abajo2, c + (int)(80 * k), F_MONO_G, TINTA);
  } else if (clave.length()) {
    linea("Contraseña de esa red", c + (int)(34 * k), u8g2_font_helvR10_tf, TENUE);
    linea(clave, c + (int)(60 * k), F_MONO_G, TINTA);
  }
  if (configurado() && !con_huella) linea("Mantén la perilla para salir", c + (int)(86 * k), u8g2_font_helvR10_tf, TENUE);
  if (!mal) {                                            // unas marcas de la orilla dan la vuelta mientras espera
    const int a = (t / 50) % ORILLA_MARCAS;
    for (int q = 0; q < n_anillo; q++) {
      int d = ((int)anillo[q].ang - a + ORILLA_MARCAS) % ORILLA_MARCAS;
      if (d < 14) mezclar(anillo[q].i % LCD_W, anillo[q].i / LCD_W, TENUE, anillo[q].a * (d + 1) / 14);
    }
  }
#endif
}
