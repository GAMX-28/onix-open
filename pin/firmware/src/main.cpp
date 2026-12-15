// Ónix Pin · diseñado por Gael Méndez, México · Licencia AGPL-3.0
// Ónix Pin: firmware v0.4
// Habla con Ónix en tu PC por Wi-Fi: mantén el botón, habla, suéltalo; Ónix contesta en la bocina y los ojos
// muestran lo que está haciendo (escuchando, pensando, hablando...). La corona sube y baja el volumen y el
// switch de mute apaga los micrófonos de verdad.
//
// v0.2: la pantalla también enseña lo que Ónix le manda (texto, una lista, un dato grande o una imagen). Las listas
// largas se pasan con la corona, un toque corto al botón la cierra, y sola se regresa a los ojos cuando se acaba
// su tiempo (el anillo de la orilla va marcando cuánto le queda).
//
// v0.3: Ónix dibuja las pantallas en la PC (letra IBM Plex, íconos, todo centrado para la pantalla redonda) y aquí
// solo se enseñan sus JPEG, de varias páginas que se pasan con la corona. Los timers y el modo enfoque corren aquí
// mismo (anillo y números suaves, aunque se vaya el Wi-Fi), y mientras Ónix graba una clase sale arriba de los ojos
// un punto rojo con el tiempo. Si una imagen no llega, se dibuja la versión sencilla de antes.
//
// Grabación larga (modo Plaud): «graba la clase» desde el Pin (o pulsación larga de la corona en la M6.9) y el Pin
// graba él solo en su memoria (eMMC en la M6.9, la flash en la Fase 1) en pedazos de 10 s que va subiendo a Ónix
// cuando hay Wi-Fi; al terminar, Ónix la transcribe y la resume como las clases grabadas en la PC.
//
// Despertador: Ónix le pasa al Pin tus alarmas y el Pin las guarda (aunque se reinicie) y suena él solo a su hora,
// aunque la PC esté apagada o dormida: la hora la saca de internet (NTP) y de Ónix. Suena bajito y va subiendo;
// un toque al botón la pospone 9 minutos y mantenerlo apretado (1 s) la apaga.
//
// v0.4: la corona se gira para ver y se aprieta para hablar. Desde las caritas, girar pasa las carátulas como en un
// reloj (hora, agenda, clima, monedas, acciones...: las escoges y acomodas en Ajustes de Ónix); para atrás o al
// final regresa a los ojos, y solo regresa a los ojos a los pocos segundos sin tocarla. Mientras algo suena (Ónix
// hablando, la alarma) la corona es volumen, con su anillo en la orilla. Al hablar, Ónix sabe qué carátula tenías
// enfrente. Un timer se queda alrededor de los ojos. Sin usarlo se duerme (baja el brillo) y en la noche también.
//
// v0.5: se conecta desde la app sin tocar código (include/conectar.h): el Pin prende su red Onix-XXXX, la página
// te pide tu Wi-Fi y el código de la app, y él solo encuentra tu PC y guarda su token (hasta 5 Wi-Fi). El botón del
// puntito graba la clase: un toque empieza, otro toque marca el momento y mantenerlo 2 s la para. Ónix te dice
// si quieres que hable, poco o nada (Ajustes de la app) y el Pin calla sus bips en silencio y de noche. Dormido:
// dos rayitas grises y nada más. Para hablarle tienes hasta 30 s (se corta solo cuando te callas).
//
// v0.6: túnel cifrado a tu nube (WireGuard, include/tunel.h) para cuando tu PC está apagada o andas fuera de casa.
// El Pin hace sus propias llaves y solo manda la pública; por el túnel solo va 10.77.0.1 (tu nube) y lo demás sigue
// por tu Wi-Fi. Primero busca tu PC como siempre; si no contesta, abre el túnel y le habla a la nube con la misma API.
// Se conecta también con tu PC apagada: la app le pasa lo del túnel por su red Onix-XXXX (rutas nuevas del portal).
// Configuración › Nube lo apaga; con TUNEL_NUBE 0 en platformio.ini ni se compila.
#include <Arduino.h>
#include <new>
#include "esp_mac.h"
#include "esp_heap_caps.h"
#include "esp_eap_client.h"                                // redes con cuenta (WPA2-Enterprise)
// HTTPS a la nube: el cifrado (mbedTLS) pide ~40 KB por conexión y por defecto los toma de la RAM interna, que no
// alcanza ("SSL - Memory allocation failed"). Aquí le decimos que los tome de la PSRAM (8 MB). Es "weak": si el núcleo
// no trae esa función, compila igual y al arrancar lo dice.
extern "C" int mbedtls_platform_set_calloc_free(void *(*)(size_t, size_t), void (*)(void *)) __attribute__((weak));
static void *tls_calloc(size_t n, size_t t) {
  void *p = heap_caps_calloc(n, t, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  return p ? p : heap_caps_calloc(n, t, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
}
static void tls_free(void *p) { heap_caps_free(p); }
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <LittleFS.h>
#if defined(PLACA_M69)
  #include <SD_MMC.h>
#endif
#include <Preferences.h>
#include <Update.h>                                     // actualizar el firmware por Wi-Fi (App › Pin › Actualizar)
#include "esp_ota_ops.h"
#include "mbedtls/sha256.h"
#include <time.h>
#include <sys/time.h>
#include <vector>
#include <map>
#include <algorithm>
#include <functional>
#include <Arduino_GFX_Library.h>
#include <ArduinoJson.h>
#include <JPEGDEC.h>
#include <U8g2lib.h>
#include "Audio.h"
#include "driver/i2s_std.h"
#include "driver/gpio.h"
#include "driver/i2s_pdm.h"
#include "pines.h"
#if MIC_ANALOG
  #include "esp_adc/adc_continuous.h"
#endif
#if defined(PLACA_M69)
  #include "panel_w022.h"
#endif
#include "config_local.h"
#include "digitos.h"
#define VERSION_PIN "0.9.10"
#if defined(PLACA_M69)
  #define MODELO_PIN "M6.9"
#elif defined(PLACA_PROTO) && PROTO_ZERO
  #define MODELO_PIN "zero"
#elif defined(PLACA_PROTO)
  #define MODELO_PIN "proto"
#else
  #define MODELO_PIN "fase1"
#endif

// ------------------------------------------------------------------ estado compartido
static SemaphoreHandle_t candado;
static String ojos = "dormido";          // reposo, escuchando, pensando, hablando, feliz, triste, alerta, dormido, mute
static String texto_estado;
static String audio_pendiente;            // ruta del MP3 que mandó Ónix
static int version_estado = -1;
static volatile bool grabando = false, mandar_audio = false, muteado = false;
static int16_t *buf_voz = nullptr;
static int16_t *buf_libre = nullptr;      // manos libres junta aparte: el botón nunca se queda esperando
static size_t muestras_libre = 0;
static volatile bool oled_ojos = false;     // la OLED enseña los ojos: tamaño fijo (que no brinquen)
static size_t muestras = 0;
static const int TASA = 16000, MAX_SEG = VOZ_MAX_SEG;   // hasta 30 s por vez (15 en la Zero); se corta solo a 1.5 s de silencio
static const size_t MAX_MUESTRAS = TASA * MAX_SEG;
static uint8_t volumen = VOL_MAX < 21 ? VOL_MAX * 2 / 3 : 14;   // 0..VOL_MAX (la librería llega a 21)

// lo que Ónix quiere enseñar en la pantalla
struct Jpg { uint8_t *p = nullptr; int n = 0; };
struct Pantalla {
  String id, tipo, titulo, texto, valor, etiqueta, imagen;
  std::vector<String> items, urls;         // urls: las páginas ya dibujadas por Ónix (JPEG)
  std::vector<Jpg> jpgs;                   // ya bajadas (PSRAM)
  uint32_t desde = 0, hasta = 0;          // millis()
  uint32_t total = 0, fin = 0;            // cuenta (timer / enfoque): segundos totales y cuándo acaba (millis)
};
static Pantalla pant;
static String cerrada_id;                 // la que cerraste con un toque: no se vuelve a abrir aunque Ónix la siga mandando
static int pagina = 0, pagina_lista = -1;  // la que se ve y la que ya está decodificada en img_fb
static uint16_t *img_fb = nullptr;        // la imagen ya decodificada (LCD_W x LCD_H, en PSRAM)
static volatile bool img_lista = false;
static uint32_t grabando_desde = 0;       // Ónix está grabando una clase (millis de cuando empezó), 0 si no

// carátulas (v0.4): las dibuja Ónix, aquí se guardan ya bajadas para que girar la corona sea instantáneo
struct Tarjeta { String id, url, dig; Jpg j; };
static std::vector<Tarjeta> tarjetas;      // en el orden en que pasan
static String tarjeta_lista;               // la url que ya está decodificada en img_fb
static bool en_tarjeta = false;            // false: los ojos
static int idx_tarjeta = 0;
static String saltar_a;                    // al empezar un timer, se enseña su carátula
static volatile uint32_t ultimo_toque = 0, actividad = 0;
static uint32_t vol_hasta = 0, niega_hasta = 0, alerta_hasta = 0;
// volumen de la PC desde la carátula de música: un toque a la perilla lo prende, girar sube o baja la PC
static bool modo_vol_pc = false;
static uint32_t vol_pc_hasta = 0;
static volatile int vol_pc_delta = 0, vol_pc_pct = -1;
static TaskHandle_t tarea_vol = nullptr;
// ---- apps con la perilla: dos propias al final del carrusel (Timer y Alarma) y, en las demás, un clic para ver su lista
enum AppModo { APP_NADA, APP_LISTA, APP_TIMER, APP_ALARMA, APP_CONFIG };
static const int NATIVAS = 4;                       // "app_timer", "app_alarma", "avisos" y "app_config", después de las de Ónix
static volatile AppModo app_modo = APP_NADA;
static uint32_t app_hasta = 0;
static int confirmar_idx = -1;                      // en "Timers y alarmas": el renglón que espera otro clic
static uint32_t confirmar_hasta = 0;                      // sin tocarla 30 s, se sale sola
static String app_titulo, app_pedir, rapido_pendiente, app_origen;   // app_origen: la carátula de donde entraste
static std::vector<String> app_items;
static volatile bool app_cargando = false;
static int app_idx = 0, timer_min = 5, timer_seg = 0, timer_campo = 0, alarma_h = 7, alarma_m = 0, alarma_campo = 0;
static const int TIMER_PASOS[] = {-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 20, 25, 30, 40, 45, 50, 60, 75, 90, 120};
static const int N_TIMER = sizeof(TIMER_PASOS) / sizeof(int);
static volatile bool push_nuevo = false;
struct Cuenta { String id; uint32_t total = 0, fin = 0; };
static Cuenta cuenta;                      // el timer que corre (alrededor de los ojos y en su carátula)
struct Esfera { int volver = 8, dormir = 60, noche_desde = 23, noche_hasta = 7; bool hora = false, noche = false,
                noche_activa = true, clima = false; int clima_t = 0; String clima_i;
                String contesta = "poco";                   // silencio / poco / habla (Ajustes de la app)
                // tu carátula de los ojos (App › Pin › Tu carátula): qué va arriba, qué va abajo y el aro de la orilla.
                // k: "hora", "clima", "texto" (s lo trae ya escrito Ónix), "nada"; vacío = como antes (hora/clima)
                String arriba_k, arriba_s, abajo_k, abajo_s;
                String aro_k; float aro_f = 0; };           // aro: "claude" (f de 0 a 1), "dia" (lo calcula el Pin), "nada"
static Esfera esfera;
// lo que cambias en Configuración, desde el Pin: le gana a lo que mande Ónix (-1 = lo que diga Ónix)
struct AjustesPin { int brillo = 6, volver = -1, dormir = -1, hora = -1, noche = -1, respuestas = 1, clima = -1;
                    bool voltear = false, invertir = false;
                    int mute = 0;                         // switch de mute: 0 normal, 1 al revés, 2 no tengo switch
                    int ojos = 0, color = 0;              // Configuración › Ojos y Color de ojos
                    int centro_x = 3, centro_y = 2; };    // Configuración › Centrar pantalla (el vidrio no queda al centro)
static AjustesPin aj;
static void aplicar_giro();
static void aplicar_ajustes() {
  aplicar_giro();
  if (aj.volver >= 0) esfera.volver = aj.volver;
  if (aj.dormir >= 0) esfera.dormir = aj.dormir;
  if (aj.hora >= 0) esfera.hora = aj.hora;
  if (aj.noche >= 0) esfera.noche_activa = aj.noche;
  if (aj.clima == 0) esfera.clima = false;             // apagado en el Pin (prendido: solo si Ónix manda el dato)
}
static bool dormido_visual = false;
static String viendo_al_hablar = "ojos";

// despertador
struct Alarma { String id, texto, fondo; int64_t t = 0; };
static std::vector<Alarma> alarmas;       // las que vienen (epoch), guardadas en NVS
static String alarmas_json;               // tal como llegaron (para no reescribir NVS si no cambió)
static String sonando_id, sonando_fondo, callar_id;
static uint32_t sonando_desde = 0;
static String buscar_pendiente, buscar_ultimo;    // «encontrar mi Pin» desde la app: suena aunque sea de noche
static inline bool es_buscar() { return sonando_id.startsWith("buscar"); }
static inline const char *sonido_alarma() { return es_buscar() ? "/buscar.wav" : "/alarma.wav"; }
static const char *vista_actual = "?";             // qué se está dibujando (para el monitor)
static uint32_t cuadros_seg = 0;
static String conectar_ultimo;                    // «conectar a otro Wi-Fi» desde la app
static volatile bool conectar_ya = false;
// actualizar el firmware desde la app: tu PC manda {id, sha256, n} en /pin/estado y el Pin baja /pin/firmware.bin
struct OtaPedido { String id, sha, firma; int n = 0; };
static OtaPedido ota_pedido;
static String ota_ultimo;
static char pc_nombre[32] = "";                          // con qué compu habla (lo manda Ónix en /pin/estado)
static volatile uint32_t pc_visto = 0;                            // cuándo contestó por última vez (millis)
static volatile bool actualizando = false;
static volatile int ota_pct = 0;
static const char *volatile ota_msg = "";
#if defined(PLACA_M69)
  #define FW_PLACA "onix-m69"
#elif defined(PLACA_PROTO) && PROTO_ZERO
  #define FW_PLACA "onix-zero"                            // otra placa (4 MB): nunca recibe el firmware de la de 16 MB
#elif defined(PLACA_PROTO) && PROTO_REDONDA
  #define FW_PLACA "onix-proto-nuevo"
#elif defined(PLACA_PROTO)
  #define FW_PLACA "onix-proto"
#else
  #define FW_PLACA "onix-fase1"
#endif
static int32_t utc_offset = -6 * 3600;    // lo manda Ónix (la hora local de tu PC)
static std::vector<String> ya_sonaron;
static String evento_pendiente;           // para mandarlo desde la tarea de red
static std::vector<String> eventos_cola;  // grabar / marcar / parar: en orden, y se reintentan hasta que Ónix los recibe
static void encolar_evento(const String &e);
static bool fs_ok = false;
static bool soltar = false;               // apagaste la alarma con el botón: hasta que lo sueltes no graba
// grabación larga
static fs::FS *almacen = nullptr;         // dónde se guardan los pedazos
static volatile bool grabando_largo = false;
static String grab_id, grab_nombre, ultima_orden_grab, orden_grab, orden_grab_nombre;
static int grab_n = 0;
static uint32_t grab_desde_local = 0;
static int16_t *trozos[2] = {nullptr, nullptr}, *trozo = nullptr;   // dos: uno se llena mientras el otro se escribe
static size_t trozo_len = 0;
static QueueHandle_t cola_trozos;          // los llenos van a la tarea que escribe (para no frenar al micrófono)
struct Trozo { int16_t *p; size_t n; int num; char id[24]; };
static const size_t TROZO = 16000 * TROZO_SEG;   // 10 s por archivo (320 KB); 5 s en la Zero
static int64_t ahora_epoch() { struct timeval tv; gettimeofday(&tv, nullptr); return tv.tv_sec; }
static bool hora_valida() { return ahora_epoch() > 1700000000; }

#ifndef WIFI_SSID2
#define WIFI_SSID2 ""
#define WIFI_PASS2 ""
#endif
#include "tunel.h"                                       // el túnel cifrado a tu nube (v0.6)
#include "firma.h"                                       // solo acepta firmwares firmados por tu PC (v0.7.5)
// ---- a dónde se conecta. Lo guarda «Conectar un Pin» (desde la app) en la memoria del Pin; si nunca se ha
// conectado así, usa lo de config_local.h, como siempre. El token no se imprime nunca.
struct RedWifi { String ssid, clave, cuenta; };           // cuenta: el usuario en redes de escuela u oficina (WPA2-Enterprise); vacía en las de casa
static const int MAX_REDES = 5;                           // antes 3: con el hotspot, la del Tec y otra, la de tu casa se salía
static std::vector<RedWifi> redes;                        // hasta MAX_REDES; la primera es la última que funcionó
static String g_host, g_token;
static int g_puerto = ONIX_PUERTO;
static String pin_id;                                     // Onix-XXXX: los últimos 4 de la MAC
static Preferences red_nvs;
static volatile bool modo_conectar = false;
static void entrar_modo_conectar();
static void guardar_redes() {
  red_nvs.putInt("n", redes.size());
  for (size_t i = 0; i < redes.size(); i++) {
    red_nvs.putString(("s" + String(i)).c_str(), redes[i].ssid);
    red_nvs.putString(("p" + String(i)).c_str(), redes[i].clave);
    red_nvs.putString(("u" + String(i)).c_str(), redes[i].cuenta);
  }
}
static void cargar_red() {
  uint8_t mac[6] = {0};
  esp_read_mac(mac, ESP_MAC_WIFI_SOFTAP);
  char id[16]; snprintf(id, sizeof(id), "Onix-%02X%02X", mac[4], mac[5]);
  pin_id = id;
  red_nvs.begin("onix_red", false);
  int n = red_nvs.getInt("n", 0);
  for (int i = 0; i < n && i < MAX_REDES; i++) {
    RedWifi r{red_nvs.getString(("s" + String(i)).c_str(), ""), red_nvs.getString(("p" + String(i)).c_str(), ""),
              red_nvs.getString(("u" + String(i)).c_str(), "")};
    if (r.ssid.length()) redes.push_back(r);
  }
  g_host = red_nvs.getString("host", "");
  g_puerto = red_nvs.getInt("puerto", ONIX_PUERTO);
  g_token = red_nvs.getString("token", "");
  if (!g_token.length() && strcmp(ONIX_TOKEN, "pega-aqui-el-token")) g_token = ONIX_TOKEN;   // el prototipo de siempre
  if (!g_host.length()) g_host = ONIX_HOST;
  if (redes.empty()) {
    if (strcmp(WIFI_SSID, "tu_red")) redes.push_back({WIFI_SSID, WIFI_PASS, ""});
    if (strlen(WIFI_SSID2)) redes.push_back({WIFI_SSID2, WIFI_PASS2, ""});
  }
}
// con un Wi-Fi y el token de la casa (tu PC) o, si lo conectaste con tu PC apagada, solo con su túnel a la nube
static bool configurado() { return !redes.empty() && (g_token.length() || tunel_cfg_lista()); }
static void recordar_red(const String &ssid, const String &clave, const String &cuenta = "") {   // al frente, sin repetir, máximo MAX_REDES
  std::vector<RedWifi> n{{ssid, clave, cuenta}};
  for (RedWifi &r : redes) if (r.ssid != ssid && n.size() < (size_t)MAX_REDES) n.push_back(r);
  redes = n;
  guardar_redes();
}
static void guardar_pc(const String &host, int puerto, const String &token) {
  g_host = host; g_puerto = puerto;
  red_nvs.putString("host", g_host); red_nvs.putInt("puerto", g_puerto);
  if (token.length()) { g_token = token; red_nvs.putString("token", g_token); }
}
// Entrar a una red. Las de casa: nombre y contraseña. Las de escuela u oficina (WPA2-Enterprise, PEAP con MSCHAPv2):
// además una cuenta (la matrícula o el correo); ahí quien revisa la contraseña es un servidor de la escuela, no la
// antena. El Pin NO revisa el certificado de ese servidor (no hay cómo cargárselo), así que confía en la red por su
// nombre: úsalo solo con redes que conozcas.
static void wifi_entrar(const String &ssid, const String &clave, const String &cuenta) {
  if (cuenta.length()) {
    WiFi.begin(ssid.c_str(), WPA2_AUTH_PEAP, cuenta.c_str(), cuenta.c_str(), clave.c_str());
  } else {
    esp_wifi_sta_enterprise_disable();                    // si la anterior fue de escuela, que esta no lo herede
    WiFi.begin(ssid.c_str(), clave.c_str());
  }
}
// prueba las redes guardadas en orden; la que funcione pasa al frente.
// v0.9.10: se sale en cuanto entras al modo conectar. Antes seguía probando las redes guardadas (hasta 20 s por red)
// mientras el Pin ya tenía prendida su propia red: cada intento mueve la antena de canal y el iPhone decía
// «No se puede conectar a la red» al querer entrar a Onix-XXXX. Pasaba justo cuando más se necesita: cuando el
// Pin no encuentra tu Wi-Fi y se queda buscándolo.
static bool conectar_wifi(uint32_t por_red_ms, void (*esperando)()) {
  for (size_t i = 0; i < redes.size(); i++) {
    if (modo_conectar) return false;
    if (i) { WiFi.disconnect(); delay(200); }
    if (modo_conectar) return false;
    wifi_entrar(redes[i].ssid, redes[i].clave, redes[i].cuenta);
    uint32_t t0 = millis();
    const uint32_t tope = por_red_ms + (redes[i].cuenta.length() ? 10000 : 0);   // con cuenta tarda más: va y viene al servidor
    while (WiFi.status() != WL_CONNECTED && millis() - t0 < tope) {
      if (modo_conectar) return false;                   // la tarea del modo conectar ya apagó el intento
      if (esperando) esperando();
      delay(250);
    }
    if (WiFi.status() == WL_CONNECTED) {
      if (i) { RedWifi r = redes[i]; redes.erase(redes.begin() + i); redes.insert(redes.begin(), r); guardar_redes(); }
      return true;
    }
    Serial.printf("No entré a %s\n", redes[i].ssid.c_str());
  }
  return false;
}
// A dónde le habla a Ónix: la dirección que guardó (o la que encontró descubrir_pc). Antes, en la red de respaldo
// (WIFI_SSID2, el hotspot de la laptop) daba por hecho que Ónix vivía en la puerta de enlace, y en cualquier red con
// ese nombre (otro hotspot llamado igual) se quedaba hablándole al router aunque descubrir_pc ya hubiera encontrado a
// Ónix en otra IP. Ahora siempre lo busca: descubrir_pc prueba UDP, la puerta de enlace (preguntando si de verdad es
// Ónix) y toda la red, así que el hotspot de la laptop sigue funcionando. La red de respaldo se queda guardada.
static String host_onix() {
  return g_host;
}
// Si tu PC no contesta (apagada, o andas fuera de casa), el Pin se va a Ónix en la nube por el túnel cifrado
// (include/tunel.h). Ya no hay respaldo por HTTPS: el núcleo y la librería de audio no revisaban el certificado, así
// que el token de la casa le llegaba a quien contestara (y esa dirección ya no existe: SUBIR_A_NUBE.bat la apaga).
// Cada minuto revisa si tu PC regresó y, en cuanto contesta, vuelve con ella.
static volatile bool en_nube = false;                    // hablando con la nube (siempre por el túnel)
static uint32_t ultimo_intento_pc = 0;
// si Ónix no reconoce la llave (401) o ya bloqueó al Pin (429), se espera antes de volver a mandar nada: si no, cinco
// intentos seguidos lo bloquean 30 min (y con la llave del túnel equivocada, lejos de casa no se arreglaría solo)
static volatile uint32_t pausa_hasta = 0;
static bool en_pausa() { uint32_t p = pausa_hasta; return p && (int32_t)(millis() - p) < 0; }
static String base() {
  if (en_pausa()) return String("");                     // vacía: nada se manda mientras tanto
  if (en_nube) return tunel_activo && tunel_arriba() ? tunel_base() : String("");   // sin túnel no sale nada
  return String("http://") + host_onix() + ":" + g_puerto;
}
// el token de lo que se pide: por el túnel va la llave del túnel de este Pin; con tu PC, el de siempre
static String tok() {
  if (en_nube && tunel_activo) return tunel_copia().token;
  return g_token;
}
#include "firma_pc.h"                                    // peticiones firmadas a tu PC (v0.7.7)
static volatile int bat_pct = -1;                         // batería en %, -1 si este Pin no la sabe medir
static volatile bool bat_cargando = false;                // el voltaje va subiendo: está conectado al cargador
static volatile uint32_t bat_carga_desde = 0;             // cuándo empezó a cargar (para la pantalla de carga)
static bool pc_responde() {                              // ¿hay alguien escuchando en tu PC? (menos de 1 s)
  WiFiClient c;
  bool ok = c.connect(host_onix().c_str(), g_puerto, 800);
  c.stop();
  return ok;
}
static void poner_ojos(const String &o, const String &t = "") {
  xSemaphoreTake(candado, portMAX_DELAY); ojos = o; if (t.length()) texto_estado = t; xSemaphoreGive(candado);
  if (o != "reposo" && o != "dormido" && o != "mute") actividad = millis();   // algo pasa: despierta
}
static String leer_ojos() { xSemaphoreTake(candado, portMAX_DELAY); String o = ojos; xSemaphoreGive(candado); return o; }
static bool hay_pantalla() {
  xSemaphoreTake(candado, portMAX_DELAY);
  bool si = pant.id.length() && millis() < pant.hasta && pant.id != cerrada_id;
  xSemaphoreGive(candado);
  return si && !grabando && !muteado;
}

// ------------------------------------------------------------------ pantalla y ojos
#if defined(PLACA_M69)
  // AMOLED AUO X120BLN02 por SPI de 4 hilos (los buffers U14–U16 la bajan a 1.8 V)
  static Arduino_DataBus *bus = new Arduino_ESP32SPI(LCD_DC, LCD_CS, LCD_SCK, LCD_MOSI, GFX_NOT_DEFINED);
  static Panel_W022 *panel = new Panel_W022(bus, LCD_RST, AMOLED_EN, LCD_SWIRE);
  static Arduino_GFX *gfx = panel;
  static Arduino_Canvas *lienzo = new Arduino_Canvas(LCD_W, LCD_H, gfx);
#elif LCD_OLED
  // OLED 1.3" 128x64 por I2C (SH1106): se dibuja igual que en la redonda (240x240) y aquí se encoge a la mitad,
  // quedándose con la franja de en medio, que es donde van los ojos, la hora y los números.
  class OledOut : public Arduino_G {
   public:
    OledOut() : Arduino_G(LCD_W, LCD_H) {}
    bool begin(int32_t) override {
      Wire.begin(OLED_SDA, OLED_SCL);
      // ¿contesta la pantalla por I2C? (0x3C o 0x3D). Si no, son los cables SDA/SCK/VCC/GND
      int hallada = 0;
      for (uint8_t dir : {0x3C, 0x3D}) { Wire.beginTransmission(dir); if (Wire.endTransmission() == 0) hallada = dir; }
      if (hallada) { dir = hallada; Serial.printf("Pantalla OLED encontrada en 0x%02X\n", hallada); }
      else Serial.printf("La pantalla OLED NO contesta por I2C (SDA=%d, SCL=%d): revisa sus 4 cables\n", OLED_SDA, OLED_SCL);
      u.setBusClock(200000);                       // más lento pero más seguro con cables largos
      bool ok = u.begin();
      u.setContrast(80);
      return ok;
    }
    // la OLED jala corriente a pulsos (~92 veces por segundo) y eso se mete al micrófono como zumbido: entre
    // menos brillo, menos zumbido. Se aplica en el siguiente cuadro, desde la misma tarea que dibuja.
    volatile int contraste_pend = -1;
    void contraste(uint8_t c) { contraste_pend = c; }
    // En protoboard un cable flojo o un pico de corriente deja la OLED sin contestar y se queda con la última imagen
    // ("congelada") aunque el Pin siga funcionando. Cada 3 s se pregunta si contesta: si no, se reinicia el bus I2C;
    // cuando vuelve, se reinicia la pantalla. Y cada 10 s se reenvía la imagen aunque no haya cambiado.
    void revisar(uint32_t ahora) {
      if (ahora - ult_rev < 3000) return;
      ult_rev = ahora;
      Wire.beginTransmission(dir);
      bool contesta = Wire.endTransmission() == 0;
      if (!contesta) {
        if (!perdida) Serial.println("La OLED dejó de contestar por I2C: reinicio el bus (revisa sus cables)");
        perdida = true;
        Wire.end(); Wire.begin(OLED_SDA, OLED_SCL);
        return;
      }
      if (perdida) {
        Serial.println("La OLED volvió a contestar: la reinicio");
        perdida = false;
        u.setBusClock(200000); u.begin(); u.setContrast(contraste_actual);
        memset(previo, 0xA5, sizeof(previo));          // que el siguiente cuadro sí se mande
      } else if (ahora - ult_envio > 10000) {
        memset(previo, 0xA5, sizeof(previo));
      }
    }
    void drawBitmap(int16_t, int16_t, uint8_t *, int16_t, int16_t, uint16_t, uint16_t) override {}
    void drawIndexedBitmap(int16_t, int16_t, uint8_t *, uint16_t *, int16_t, int16_t, int16_t) override {}
    void draw3bitRGBBitmap(int16_t, int16_t, uint8_t *, int16_t, int16_t) override {}
    void draw24bitRGBBitmap(int16_t, int16_t, uint8_t *, int16_t, int16_t) override {}
    void draw16bitRGBBitmap(int16_t, int16_t, uint16_t *fb, int16_t w, int16_t h) override {
      if (w != LCD_W || h != LCD_H) return;
      revisar(millis());
      if (perdida) return;
      if (contraste_pend >= 0) { contraste_actual = (uint8_t)contraste_pend; u.setContrast(contraste_actual); contraste_pend = -1; }
      uint8_t *buf = u.getBufferPtr();                  // 8 páginas de 128 bytes, un bit por pixel
      memset(buf, 0, 1024);
      auto luz = [](uint16_t c) { return (int)(((c >> 11) & 31) * 2 + ((c >> 5) & 63) + (c & 31) * 2); };
      auto prender = [&](int px, int py) {
        if (aj.voltear) { px = 127 - px; py = 63 - py; }   // de cabeza (Configuración > Voltear)
        buf[(py >> 3) * 128 + px] |= 1 << (py & 7);
      };
      // lo que está prendido (su caja), escalado para que quepa entero en 128x64 sin deformarse, a lo más a la mitad
      int x1 = LCD_W, y1 = LCD_H, x2 = -1, y2 = -1;
      for (int y = 0; y < LCD_H; y++) {
        const uint16_t *f = fb + y * LCD_W;
        for (int x = 0; x < LCD_W; x++)
          if (luz(f[x]) > 45) { if (x < x1) x1 = x; if (x > x2) x2 = x; if (y < y1) y1 = y; if (y > y2) y2 = y; }
      }
      if (x2 >= 0) {
        // centrado en el centro de la pantalla (para que los ojos no brinquen cuando cambian de forma)
        const int cx = LCD_W / 2, cy = LCD_H / 2;
        int mx = max(cx - x1, x2 - cx) + 2, my = max(cy - y1, y2 - cy) + 2;
        // siempre a la mitad: antes, si algo se salía de la franja (un anillo, una orilla redonda), todo se
        // encogía para que cupiera y salía un circulito. Ahora lo de afuera simplemente no se ve.
        float esc = 0.5f; (void)mx; (void)my;
        float paso = 1.0f / esc;
        for (int oy = 0; oy < 64; oy++) {
          int ya = (int)(cy + (oy - 32) * paso), yb = (int)(cy + (oy - 31) * paso);
          if (yb <= 0 || ya >= LCD_H) continue;
          ya = max(ya, 0); yb = min(max(yb, ya + 1), (int)LCD_H);
          for (int ox = 0; ox < 128; ox++) {
            int xa = (int)(cx + (ox - 64) * paso), xb = (int)(cx + (ox - 63) * paso);
            if (xb <= 0 || xa >= LCD_W) continue;
            xa = max(xa, 0); xb = min(max(xb, xa + 1), (int)LCD_W);
            int l = 0;
            for (int y = ya; y < yb && l <= 45; y++)
              for (int x = xa; x < xb; x++) { int v = luz(fb[y * LCD_W + x]); if (v > l) l = v; }
            if (l > 45) prender(ox, oy);
          }
        }
      }
      if (memcmp(buf, previo, 1024)) { memcpy(previo, buf, 1024); u.sendBuffer(); ult_envio = millis(); }   // solo si cambió algo
    }
   private:
  #if OLED_SSD1306
    U8G2_SSD1306_128X64_NONAME_F_HW_I2C u{U8G2_R0, U8X8_PIN_NONE};
  #else
    U8G2_SH1106_128X64_NONAME_F_HW_I2C u{U8G2_R0, U8X8_PIN_NONE};
  #endif
    uint8_t previo[1024] = {1};
    uint8_t dir = 0x3C, contraste_actual = 80;
    bool perdida = false;
    uint32_t ult_rev = 0, ult_envio = 0;
  };
  static OledOut *oled = new OledOut();
  static Arduino_Canvas *lienzo = new Arduino_Canvas(LCD_W, LCD_H, oled);
#else
  static Arduino_DataBus *bus = new Arduino_ESP32SPI(LCD_DC, LCD_CS, LCD_SCK, LCD_MOSI, GFX_NOT_DEFINED);
  #if LCD_ST7789
  static Arduino_GFX *gfx = new Arduino_ST7789(bus, LCD_RST, 0, true, 240, 240, 0, 0, 0, 80);   // 240x240 cuadrada
  #else
  static Arduino_GFX *gfx = new Arduino_GC9A01(bus, LCD_RST, 0, true);
  #endif
  // el lienzo se puede correr unos pixeles: en estas pantallas el círculo de vidrio no queda justo en medio de los
  // pixeles y todo se veía cargado a un lado (Configuración › Centrar pantalla)
  // Se corre aquí, en memoria, y a la pantalla siempre se le manda el cuadro completo desde (0,0): mandarle el
  // lienzo recorrido (con la orilla cortada) hacía que cada renglón saliera corrido un poco más que el anterior y todo
  // se veía chueco, como estirado en diagonal.
  class LienzoCorrido : public Arduino_Canvas {
   public:
    LienzoCorrido(int16_t w, int16_t h, Arduino_G *o) : Arduino_Canvas(w, h, o) {}
    void correr(int16_t x, int16_t y) { _cx = x; _cy = y; }
    void flush(bool force_flush = false) override {
      if (!_output) return;
      if (!_cx && !_cy) { _output->draw16bitRGBBitmap(0, 0, _framebuffer, WIDTH, HEIGHT); return; }
      if (!_corrido) _corrido = (uint16_t *)ps_malloc((size_t)WIDTH * HEIGHT * 2);
      if (!_corrido) { _output->draw16bitRGBBitmap(0, 0, _framebuffer, WIDTH, HEIGHT); return; }
      memset(_corrido, 0, (size_t)WIDTH * HEIGHT * 2);
      int16_t sx = _cx < 0 ? -_cx : 0, dx = _cx > 0 ? _cx : 0, w = WIDTH - abs(_cx);
      int16_t sy = _cy < 0 ? -_cy : 0, dy = _cy > 0 ? _cy : 0, h = HEIGHT - abs(_cy);
      for (int16_t j = 0; j < h; j++)
        memcpy(_corrido + (size_t)(dy + j) * WIDTH + dx, _framebuffer + (size_t)(sy + j) * WIDTH + sx, (size_t)w * 2);
      _output->draw16bitRGBBitmap(0, 0, _corrido, WIDTH, HEIGHT);
    }
   private:
    int16_t _cx = 0, _cy = 0;
    uint16_t *_corrido = nullptr;
  };
  static LienzoCorrido *lienzo = new LienzoCorrido(LCD_W, LCD_H, gfx);
  #define LIENZO_CORRIDO 1
#endif
// Voltear (Configuración): la OLED se voltea al dibujar; las pantallas a color se voltean en el panel mismo
static void aplicar_giro() {
#if !LCD_OLED && !defined(PLACA_M69)
  static int antes = -1;
  int r = aj.voltear ? 2 : 0;
  if (r != antes) { gfx->setRotation(r); antes = r; }
#endif
#ifdef LIENZO_CORRIDO
  static int ox_antes = 999, oy_antes = 999;
  int ox = aj.voltear ? -aj.centro_x : aj.centro_x, oy = aj.voltear ? -aj.centro_y : aj.centro_y;   // volteada: al revés
  if (ox != ox_antes || oy != oy_antes) {
    ox_antes = ox; oy_antes = oy;
    lienzo->correr(ox, oy);                              // (la orilla que queda descubierta sale en negro sola)
  }
#endif
}
static inline uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) { return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3); }
// La paleta del Pin es la de la noche de la app (Vitrina): negro, hueso y dos grises cálidos. Casi nada de color:
// el ámbar solo dice «te escucho» y «cuánto llevas» (las marcas de la orilla, las barritas) y el rojo solo avisa.
static const uint16_t NEGRO = 0;                         // el negro del panel: se pierde con el marco, sin orilla
static const uint16_t TINTA = rgb(0xED, 0xE8, 0xDF), TENUE = rgb(0xA6, 0x9E, 0x93), LINEA = rgb(0x3A, 0x33, 0x2E);
static const uint16_t AMBAR = rgb(0xD9, 0xA0, 0x4A), ROJO = rgb(0xF2, 0x66, 0x5E);
static const uint16_t GRIS = rgb(0x5E, 0x5B, 0x56);      // dormido y mute

// ---- dibujo suave (orillas con alfa) directo en el lienzo
static inline void mezclar(int x, int y, uint16_t c, uint8_t a) {
  if (!a || x < 0 || y < 0 || x >= LCD_W || y >= LCD_H) return;
  uint16_t *fb = lienzo->getFramebuffer();
  uint16_t &d = fb[y * LCD_W + x];
  if (a == 255) { d = c; return; }
  uint32_t r = ((c >> 11) * a + (d >> 11) * (255 - a)) / 255;
  uint32_t g = (((c >> 5) & 63) * a + ((d >> 5) & 63) * (255 - a)) / 255;
  uint32_t b = ((c & 31) * a + (d & 31) * (255 - a)) / 255;
  d = (r << 11) | (g << 5) | b;
}
static void circulo_suave(float cx, float cy, float r, uint16_t c) {
  for (int y = (int)(cy - r - 1); y <= (int)(cy + r + 1); y++)
    for (int x = (int)(cx - r - 1); x <= (int)(cx + r + 1); x++) {
      float d = r + 0.5f - sqrtf((x - cx) * (x - cx) + (y - cy) * (y - cy));
      if (d > 0) mezclar(x, y, c, d >= 1 ? 255 : (uint8_t)(d * 255));
    }
}
// rectángulo de esquinas redondas con orillas suaves (fillRoundRect se ve en escalones en la redonda)
static void rect_suave(float x, float y, float w, float h, float r, uint16_t c) {
  r = fminf(r, fminf(w, h) / 2);
  if (r < 1) { lienzo->fillRect((int)roundf(x), (int)roundf(y), (int)roundf(w), (int)roundf(h), c); return; }
  circulo_suave(x + r, y + r, r, c); circulo_suave(x + w - r - 1, y + r, r, c);
  circulo_suave(x + r, y + h - r - 1, r, c); circulo_suave(x + w - r - 1, y + h - r - 1, r, c);
  lienzo->fillRect((int)roundf(x + r), (int)roundf(y), (int)roundf(w - 2 * r), (int)roundf(h), c);
  lienzo->fillRect((int)roundf(x), (int)roundf(y + r), (int)roundf(w), (int)roundf(h - 2 * r), c);
}
// un anillo con orillas suaves (no borra lo de adentro)
static void anillo_suave(float cx, float cy, float r, float grueso, uint16_t c) {
  const float media = grueso / 2;
  for (int y = (int)(cy - r - media - 1); y <= (int)(cy + r + media + 1); y++)
    for (int x = (int)(cx - r - media - 1); x <= (int)(cx + r + media + 1); x++) {
      float d = media + 0.5f - fabsf(sqrtf((x - cx) * (x - cx) + (y - cy) * (y - cy)) - r);
      if (d > 0) mezclar(x, y, c, d >= 1 ? 255 : (uint8_t)(d * 255));
    }
}
// ---- letras suaves (IBM Plex con orillas de 8 bits, include/letras.h): las de u8g2 son de 1 bit y en la redonda se
// veían pixeleadas. linea() las usa sola cuando hay una equivalente; si no, sigue con u8g2.
#include "letras.h"
static const uint8_t *const F_MONO = u8g2_font_profont12_tf, *const F_MONO_G = u8g2_font_profont22_tf;
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
static const Letras *letras_para(const uint8_t *f) {
  if (f == u8g2_font_helvB24_tf) return &LT_TITULO_B;
  if (f == u8g2_font_helvB18_tf) return &LT_GRANDE_B;
  if (f == u8g2_font_helvB14_tf) return &LT_NORMAL_B;
  if (f == u8g2_font_helvR18_tf || f == u8g2_font_helvR14_tf) return &LT_NORMAL;
  if (f == u8g2_font_helvB10_tf || f == u8g2_font_helvB12_tf) return &LT_CHICA_B;
  if (f == u8g2_font_helvR10_tf || f == u8g2_font_helvR12_tf) return &LT_CHICA;
  if (f == F_MONO) return &LT_MONO;                       // el renglón de estado
  if (f == F_MONO_G) return &LT_MONO_G;                   // las claves que se copian letra por letra
  return nullptr;
}
static int letra_idx(uint32_t cp) {
  for (int i = 0; i < LETRAS_N; i++) if (LETRAS_CODIGOS[i] == cp) return i;
  return '?' - 32;
}
static void a_codigos(const String &s, std::vector<uint16_t> &out) {     // UTF-8 -> índices de letras
  out.clear();
  const uint8_t *p = (const uint8_t *)s.c_str();
  while (*p) {
    uint32_t cp = *p++;
    if (cp >= 0xF0) { cp &= 0x07; for (int k = 0; k < 3 && (*p & 0xC0) == 0x80; k++) cp = (cp << 6) | (*p++ & 0x3F); }
    else if (cp >= 0xE0) { cp &= 0x0F; for (int k = 0; k < 2 && (*p & 0xC0) == 0x80; k++) cp = (cp << 6) | (*p++ & 0x3F); }
    else if (cp >= 0xC0) { cp &= 0x1F; if ((*p & 0xC0) == 0x80) cp = (cp << 6) | (*p++ & 0x3F); }
    if (cp == '\n' || cp == '\r') cp = ' ';
    out.push_back((uint16_t)letra_idx(cp));
  }
}
static int ancho_suave(const Letras &L, const std::vector<uint16_t> &c, size_t n) {
  int w = 0;
  for (size_t i = 0; i < n && i < c.size(); i++) w += L.g[c[i]].avance;
  return w;
}
static void dibujar_suave(const Letras &L, const std::vector<uint16_t> &c, size_t n, int x, int base, uint16_t color) {
  const int y0 = base - L.base;
  for (size_t i = 0; i < n && i < c.size(); i++) {
    const GlifoL &g = L.g[c[i]];
    const uint8_t *px = L.px + g.inicio;
    for (int yy = 0; yy < L.alto; yy++)
      for (int xx = 0; xx < g.ancho; xx++) {
        uint8_t a = pgm_read_byte(px + yy * g.ancho + xx);
        if (a) mezclar(x + g.izq + xx, y0 + yy, color, a);
      }
    x += g.avance;
  }
}
// cuánto mide de ancho el círculo a la altura de un renglón con la base en y (con su margen a cada lado)
static int cuerda_renglon(const Letras &L, int y, int margen = 11) {
  float r = LCD_W / 2.0f, d = fmaxf(fabsf(y - L.base - r), fabsf(y + 2 - r));
  return d >= r ? 0 : (int)(2 * sqrtf(r * r - d * d)) - 2 * margen;
}
// igual que dibujar_suave, pero lo que pasa de x_fin se va apagando en los últimos 22 px (sin «…»)
static void dibujar_desvanecido(const Letras &L, const std::vector<uint16_t> &c, int x, int base, uint16_t color, int x_fin) {
  const int y0 = base - L.base, FUGA = 22;
  for (size_t i = 0; i < c.size() && x < x_fin; i++) {
    const GlifoL &g = L.g[c[i]];
    const uint8_t *px = L.px + g.inicio;
    for (int yy = 0; yy < L.alto; yy++)
      for (int xx = 0; xx < g.ancho; xx++) {
        int X = x + g.izq + xx;
        if (X >= x_fin) break;
        uint16_t a = pgm_read_byte(px + yy * g.ancho + xx);
        if (!a) continue;
        if (X > x_fin - FUGA) a = a * (x_fin - X) / FUGA;
        mezclar(X, y0 + yy, color, (uint8_t)a);
      }
    x += g.avance;
  }
}
static const Letras *letra_menor(const Letras *L) {      // el tamaño que sigue hacia abajo (mismo peso)
  if (L == &LT_TITULO_B) return &LT_GRANDE_B;
  if (L == &LT_GRANDE_B) return &LT_NORMAL_B;
  if (L == &LT_NORMAL_B) return &LT_CHICA_B;
  if (L == &LT_NORMAL) return &LT_CHICA;
  if (L == &LT_MONO_G) return &LT_MONO;
  return nullptr;
}
// el texto centrado en la redonda con letras suaves. Nunca corta con «…»: si no cabe a esa altura baja de tamaño
// y, si ni así, se desvanece hacia la orilla (lo largo de verdad va con parrafo(), en varios renglones)
static bool linea_suave(const String &txt, int y, const uint8_t *fuente, uint16_t color) {
  const Letras *L = letras_para(fuente);
  if (!L) return false;
  static std::vector<uint16_t> c;
  a_codigos(txt, c);
  int cabe = cuerda_renglon(*L, y), w = ancho_suave(*L, c, c.size());
  for (const Letras *m = letra_menor(L); w > cabe && m; m = letra_menor(m)) { L = m; cabe = cuerda_renglon(*L, y); w = ancho_suave(*L, c, c.size()); }
  if (w <= cabe) { dibujar_suave(*L, c, c.size(), (LCD_W - w) / 2, y, color); return true; }
  dibujar_desvanecido(*L, c, (LCD_W - cabe) / 2, y, color, (LCD_W + cabe) / 2);
  return true;
}
// un texto en los renglones que haga falta, cada uno con el ancho que tiene el círculo a su altura. «centro» es
// la altura a la que queda centrado el bloque. Regresa cuántos renglones salieron (para acomodar lo de abajo).
static int parrafo(const String &txt, int centro, const Letras &L, uint16_t color, int max_renglones = 4, int inter = 0,
                   bool pintar = true, int margen = 16) {
  static std::vector<uint16_t> c;
  a_codigos(txt, c);
  if (!inter) inter = L.alto + 1;
  const uint16_t ESP = (uint16_t)letra_idx(' ');
  std::vector<std::pair<size_t, size_t>> rs;             // (desde, cuántas) de cada renglón
  for (int pasada = 0, n_prev = 1; pasada < 3; pasada++) {   // el corte depende de la altura y la altura del corte
    rs.clear();
    size_t i = 0;
    while (i < c.size() && (int)rs.size() < max_renglones) {
      int y = centro - (n_prev - 1) * inter / 2 + (int)rs.size() * inter + L.base / 2 - 1;
      int cabe = cuerda_renglon(L, y, margen);
      bool ultimo = (int)rs.size() == max_renglones - 1;
      size_t j = i, corte = i; int w = 0;
      while (j < c.size()) {
        w += L.g[c[j]].avance;
        if (w > cabe && corte > i && !ultimo) break;
        if (c[j] == ESP) corte = j;
        j++;
      }
      if (j >= c.size() || ultimo) { rs.push_back({i, c.size() - i}); i = c.size(); }
      else { rs.push_back({i, corte - i}); i = corte + 1; }
    }
    if ((int)rs.size() == n_prev) break;
    n_prev = max(1, (int)rs.size());
  }
  if (!pintar) return rs.size();
  for (size_t k = 0; k < rs.size(); k++) {
    int y = centro - ((int)rs.size() - 1) * inter / 2 + (int)k * inter + L.base / 2 - 1;
    std::vector<uint16_t> r(c.begin() + rs[k].first, c.begin() + rs[k].first + rs[k].second);
    int w = ancho_suave(L, r, r.size()), cabe = cuerda_renglon(L, y, margen);
    if (w <= cabe) dibujar_suave(L, r, r.size(), (LCD_W - w) / 2, y, color);
    else dibujar_desvanecido(L, r, (LCD_W - cabe) / 2, y, color, (LCD_W + cabe) / 2);
  }
  return rs.size();
}
#endif
static int ancho_digitos(const Juego &J, const char *s) {
  int w = 0;
  for (; *s; s++) { int i = *s == ':' ? 10 : *s - '0'; if (i >= 0 && i <= 10) w += J.g[i].ancho; }
  return w;
}
// números de Plex (los mismos que usa Ónix en la PC), centrados en cx con la base en "base"
static void digitos(const Juego &J, const char *s, int cx, int base, uint16_t c) {
  int x = cx - ancho_digitos(J, s) / 2, y0 = base - J.alto;
  for (; *s; s++) {
    int i = *s == ':' ? 10 : *s - '0';
    if (i < 0 || i > 10) continue;
    const uint8_t *px = J.px + J.g[i].inicio;
    int w = J.g[i].ancho;
    for (int yy = 0; yy < J.alto; yy++)
      for (int xx = 0; xx < w; xx++) mezclar(x + xx, y0 + yy, c, pgm_read_byte(px + yy * w + xx));
    x += w;
  }
}

// ---- la orilla: 120 marcas finas, como la de la esfera de un reloj. Todo lo que avanza (un timer, el uso, el
// volumen, lo que falta al mantener la corona) prende marcas desde arriba, con el reloj. Se calcula una vez qué pixeles
// toca cada marca. Mismas medidas que pin_pantallas.py (ORILLA_*): margen 7 u, largo 6 u, ancho 1.3 u.
#define ORILLA_MARCAS 120
struct PixAnillo { uint32_t i; uint16_t ang; uint8_t a; };
static PixAnillo *anillo = nullptr;
static int n_anillo = 0;
static void preparar_anillo() {
  const float u = LCD_W / 240.0f, c = LCD_W / 2.0f - 0.5f;
  const float rext = LCD_W / 2.0f - 7 * u, rint = rext - 6 * u, medio = 1.3f * u / 2;
  const float paso = 2 * PI / ORILLA_MARCAS;
  int cap = (int)(ORILLA_MARCAS * (rext - rint + 3) * (2 * medio + 3));
  anillo = (PixAnillo *)ps_malloc(cap * sizeof(PixAnillo));
  if (!anillo) return;
  for (int y = 0; y < LCD_H; y++)
    for (int x = 0; x < LCD_W; x++) {
      float dx = x - c, dy = y - c, d = sqrtf(dx * dx + dy * dy);
      float banda = fminf(d - rint + 0.5f, rext + 0.5f - d);       // qué tanto cae entre los dos radios
      if (banda <= 0) continue;
      float ang = atan2f(dx, -dy);                                   // 0 arriba, crece con el reloj
      if (ang < 0) ang += 2 * PI;
      int k = (int)roundf(ang / paso) % ORILLA_MARCAS;               // la marca más cercana
      float da = ang - k * paso; if (da > PI) da -= 2 * PI; if (da < -PI) da += 2 * PI;
      float raya = medio + 0.5f - fabsf(sinf(da) * d);               // y qué tan cerca de su raya
      if (raya <= 0 || n_anillo >= cap) continue;
      anillo[n_anillo++] = {(uint32_t)(y * LCD_W + x), (uint16_t)k, (uint8_t)(fminf(banda, 1) * fminf(raya, 1) * 255)};
    }
}
// las marcas de la 0 a la que toca según «fraccion» (de arriba, con el reloj), en el color c
static void dibujar_anillo(float fraccion, uint16_t c) {
#if LCD_OLED
  // la OLED solo enseña la franja de en medio: un anillo de orilla a orilla hacía que todo se encogiera a la
  // cuarta parte (salía un círculo chiquito en vez del texto). Aquí es una barrita abajo.
  if (fraccion <= 0) return;
  lienzo->fillRect(20, 176, ((int)(fminf(fraccion, 1.0f) * 200)) & ~1, 4, c);
  return;
#endif
  if (!anillo || fraccion <= 0) return;
  const int hasta = fraccion >= 0.999f ? ORILLA_MARCAS : max(1, (int)roundf(fraccion * ORILLA_MARCAS));
  for (int k = 0; k < n_anillo; k++) {
    const PixAnillo &p = anillo[k];
    if (p.ang < hasta) mezclar(p.i % LCD_W, p.i / LCD_W, c, p.a);
  }
}
// lo de siempre: todas las marcas apagadas y encima las que llevas
static void orilla(float fraccion, uint16_t c, uint16_t pista = LINEA) { dibujar_anillo(1.0f, pista); dibujar_anillo(fraccion, c); }
static void mmss(char *b, int seg) {
  seg = max(0, seg);
  if (seg >= 3600) sprintf(b, "%d:%02d:%02d", seg / 3600, (seg / 60) % 60, seg % 60);
  else sprintf(b, "%d:%02d", seg / 60, seg % 60);
}

static String hora_local();
// el dibujito del clima en una cajita de 20x16 (x, y = esquina de arriba a la izquierda): de línea fina y de un solo
// color, como una marca más de la esfera (antes iba relleno y a colores: sol amarillo, gotas azules)
static void dibujar_icono_clima(int x, int y, const String &i, uint16_t c) {
  const float G = 1.5f;                                   // el grueso del trazo
  auto nube = [&](float ox, float oy) {                   // el contorno de un cúmulo: la figura llena y, encima, la misma más chica en negro
    for (int paso = 0; paso < 2; paso++) {
      const float m = paso ? G : 0; const uint16_t col = paso ? NEGRO : c;
      circulo_suave(ox + 6.0f, oy + 10.0f, 4.4f - m, col);
      circulo_suave(ox + 11.0f, oy + 7.2f, 5.8f - m, col);
      circulo_suave(ox + 15.6f, oy + 10.4f, 3.9f - m, col);
      rect_suave(ox + 1.6f + m, oy + 9.0f + m * 0.3f, 18.0f - 2 * m, 5.6f - m * 1.3f, 2.8f - m * 0.6f, col);
    }
  };
  auto trazo = [&](float x0, float y0, float x1, float y1) {
    for (float f = 0; f <= 1.0f; f += 0.12f) circulo_suave(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, G / 2, c);
  };
  if (i == "sol") {
    anillo_suave(x + 10, y + 8, 3.6f, G, c);
    for (int k = 0; k < 8; k++) {                         // 8 rayitos
      float a = k * PI / 4, ca = cosf(a), sa = sinf(a);
      trazo(x + 10 + 6.4f * ca, y + 8 + 6.4f * sa, x + 10 + 8.0f * ca, y + 8 + 8.0f * sa);
    }
  } else if (i == "luna") {
    circulo_suave(x + 10, y + 8, 6.4f, c);
    circulo_suave(x + 12.6f, y + 6.0f, 6.0f, NEGRO);
  } else if (i == "nube") {
    nube(x, y);
  } else if (i == "lluvia") {
    nube(x, y - 3);
    for (int k = 0; k < 3; k++) trazo(x + 6.5f + k * 4.5f, y + 13.4f, x + 5.3f + k * 4.5f, y + 16.2f);   // gotitas inclinadas
  } else {                                                // "gota": va a llover
    for (int paso = 0; paso < 2; paso++)
      for (int k = 0; k <= 8; k++)
        circulo_suave(x + 10, y + 11.5f - k * 1.15f, fmaxf(0.0f, 4.6f * (1.0f - k / 9.0f) + 0.4f - (paso ? G : 0)), paso ? NEGRO : c);
  }
}
static void linea(const String &txt, int y, const uint8_t *fuente, uint16_t color);
static void avisar(const String &txt, uint32_t ms, float barra);
// los ojos que escoges en Configuración: forma y color
static const char *const OJOS_NOMBRE[] = {"clásicos", "píldora", "brillitos", "robot", "grandes"};
static const char *const COLOR_NOMBRE[] = {"hueso", "menta", "ámbar", "cielo", "rosa", "lavanda"};
static const int N_OJOS = 5, N_COLORES = 6;
static uint16_t color_ojos() {
  // de fábrica, hueso (lo más claro de la pantalla). El color solo cambia los ojos: lo demás se queda sobrio
  static const uint16_t C[] = {TINTA, rgb(0x5E, 0xE6, 0xB0), rgb(0xFF, 0xB4, 0x47), rgb(0x62, 0xC2, 0xFF),
                               rgb(0xFF, 0x8C, 0xC6), rgb(0xB7, 0xA6, 0xFF)};
  return C[constrain(aj.color, 0, N_COLORES - 1)];
}
static void un_ojo(int x, int y, int r, float esc, uint16_t co) {   // el ojo normal (abierto) según la forma escogida
  int rr = (int)(r * esc);
  switch (aj.ojos) {
    case 1: {                                            // píldora: alto y redondeado
      int w = (int)(r * 0.72f * esc), h = (int)(r * 1.45f * esc);
      rect_suave(x - w, y - h, 2 * w, 2 * h, w, co);
      break;
    }
    case 2:                                              // brillitos: con dos reflejos
      circulo_suave(x, y, rr, co);
      circulo_suave(x + rr / 3.0f, y - rr / 3.0f, fmaxf(2, rr / 4.0f), NEGRO);
      circulo_suave(x - rr / 3.0f, y + rr / 3.0f, fmaxf(1, rr / 9.0f), NEGRO);
      break;
    case 3:                                              // robot: cuadritos
      rect_suave(x - rr, y - rr, 2 * rr, 2 * rr, fmaxf(3, rr / 3.0f), co);
      break;
    case 4:                                              // grandes: con pupila oscura que mira un poquito
      circulo_suave(x, y, rr * 1.25f, co);
      circulo_suave(x + rr * 0.25f * sinf(millis() / 1500.0f), y, rr * 0.55f, NEGRO);
      break;
    default: circulo_suave(x, y, rr, co);
  }
}
// La pila: abajo al centro, debajo de lo de la carátula (y ≈ 0.88 del alto, donde el círculo aún mide ~135 px de ancho),
// para no tocar los ojos ni la hora. No se queda siempre (como en los relojes): sale 4 s al despertar la pantalla,
// se queda fija abajo de 20 % (ámbar) y abajo de 10 % parpadea en rojo. Sin medidor de batería, nada.
// Es el renglón de estado: una pila de línea fina y el número en Plex Mono. Cargando no lleva dibujo: lo dice.
static void dibujar_pila(uint32_t t) {
#if !LCD_OLED
  static bool dormia = true; static uint32_t hasta = 0; static int nivel_antes = -1;
  int p = bat_pct;
  if (dormia && !dormido_visual) hasta = t + 4000;         // despertó: enséñala un momento
  dormia = dormido_visual;
  if (p < 0) return;
  // cambia de color con margen (2 puntos) para que no titile en la frontera
  int nivel = p <= 10 ? 2 : p <= 20 ? 1 : 0;
  if (nivel_antes == 2 && p <= 12) nivel = 2; else if (nivel_antes == 1 && p <= 22 && nivel == 0) nivel = 1;
  nivel_antes = nivel;
  const bool carga = bat_cargando;
  if (carga && t - bat_carga_desde < 4500) orilla(constrain(p, 1, 100) / 100.0f, TINTA);   // recién conectado: la orilla dice cuánto lleva
  if (!carga && nivel == 0 && (int32_t)(t - hasta) > 0) return;
  if (!carga && nivel == 2 && (t / 700) % 2) return;        // baja: parpadea
  const float u = LCD_W / 240.0f;
  uint16_t c = carga ? TENUE : nivel == 2 ? ROJO : nivel == 1 ? AMBAR : (dormido_visual ? GRIS : TENUE);
  static std::vector<uint16_t> cs;
  a_codigos(carga ? "Cargando " + String(p) + "%" : String(p) + "%", cs);
  const int w = ancho_suave(LT_MONO, cs, cs.size());
  const int yc = (int)(LCD_H * 0.865f), base = yc + 4;
  if (carga) { dibujar_suave(LT_MONO, cs, cs.size(), (LCD_W - w) / 2, base, c); return; }
  const float bw = 19 * u, bh = 9 * u, sep = 6 * u;
  const float x0 = (LCD_W - (bw + 2 * u + sep + w)) / 2, yt = yc - bh / 2;
  rect_suave(x0, yt, bw, bh, 2.6f * u, c);                                    // el cuerpo, de línea
  rect_suave(x0 + 1.2f * u, yt + 1.2f * u, bw - 2.4f * u, bh - 2.4f * u, 1.6f * u, NEGRO);
  rect_suave(x0 + bw + 0.8f * u, yc - 1.8f * u, 1.6f * u, 3.6f * u, 0.8f * u, c);   // el polo
  float lleno = (bw - 5.2f * u) * constrain(p, 0, 100) / 100.0f;
  if (lleno < 1.5f && p > 0) lleno = 1.5f;
  if (lleno > 0) rect_suave(x0 + 2.6f * u, yt + 2.6f * u, lleno, bh - 5.2f * u, 0.8f * u, c);
  dibujar_suave(LT_MONO, cs, cs.size(), (int)(x0 + bw + 2 * u + sep), base, c);
#endif
}

static void pila_grande(uint32_t t, uint16_t c) {           // batería crítica: la pila tapa los ojos un momento
  const float u = LCD_W / 240.0f, w = 74 * u, h = 34 * u, x = LCD_W / 2 - w / 2 - 2 * u, y = LCD_H / 2 - h / 2 - 8 * u;
  lienzo->fillRect(0, 0, LCD_W, LCD_H, NEGRO);
  rect_suave(x, y, w, h, 9 * u, c);
  rect_suave(x + 2 * u, y + 2 * u, w - 4 * u, h - 4 * u, 7 * u, NEGRO);
  rect_suave(x + w + 2 * u, LCD_H / 2 - 13 * u, 3 * u, 10 * u, 1.5f * u, c);
  if ((t / 500) % 2) rect_suave(x + 6 * u, y + 6 * u, 5 * u, h - 12 * u, 2 * u, c);   // la rayita que queda, parpadeando
  linea("Batería baja", (int)(LCD_H / 2 + 34 * u), u8g2_font_helvR14_tf, TENUE);
}

static void dibujar_ojos(uint32_t t) {
  if (!lienzo) return;
#if !LCD_OLED
  if (bat_pct >= 0 && bat_pct <= 5 && !bat_cargando && t % 60000 < 2000) { pila_grande(t, ROJO); return; }
#endif
  const uint16_t co = color_ojos();
  String o = leer_ojos();
  if (t < alerta_hasta) o = "alerta";                       // llegó algo: los ojos se abren antes de enseñarlo
  else if (dormido_visual && o == "reposo") o = "dormido";
  static String ojos_antes; static uint32_t ojos_desde = 0;  // la cara triste dura poquito y regresa sola a la normal
  if (o != ojos_antes) { ojos_antes = o; ojos_desde = t; }
  // las caras de un momento (triste, feliz, alerta) duran poquito y regresan solas a la normal
  if ((o == "triste" || o == "feliz" || o == "alerta") && t - ojos_desde > 3500) o = "reposo";
  int cx = LCD_W / 2;
  const int cy = LCD_H / 2 + LCD_H / 60, sep = LCD_W * 7 / 48, r = LCD_W * 3 / 40;   // como en la app: más finos, con aire
  if (t < niega_hasta) {                                    // mute y le picaste: los ojos dicen que no
    float k = (niega_hasta - t) / 1200.0f;
    cx += (int)(LCD_W / 26.0f * k * sinf(t / 45.0f));
  }
  // Parpadeo como de verdad: cada 2 a 6.5 s al azar, a veces doble; el párpado baja rápido (60 ms) y sube más
  // despacio (110 ms). Y en reposo, de vez en cuando mira tantito a un lado y regresa (los ojos nunca se ven congelados).
  static uint32_t parp_ini = 0, parp_sig = 2500; static bool parp_doble = false;
  static uint32_t mira_ini = 0, mira_sig = 4000; static float mira_x = 0, mira_desde = 0, mira_hacia = 0;
  float abre = 1.0f;                                         // 1 abierto, 0 cerrado
  const bool parpadea = o == "reposo" || o == "escuchando";
  if (t == 0) { parp_ini = 0; }
  else if (parpadea) {
    if (!parp_ini && t >= parp_sig) parp_ini = t;
    if (parp_ini) {
      auto cierre = [](uint32_t d) -> float {                 // qué tan abierto, d ms después de empezar (0..170)
        if (d < 60) { float p = d / 60.0f; return 1 - p * p * (3 - 2 * p); }     // baja rápido
        float p = fminf(1.0f, (d - 60) / 110.0f); return p * p * (3 - 2 * p);    // sube más despacio
      };
      uint32_t d = t - parp_ini;
      if (d < 170) abre = cierre(d);
      else if (parp_doble && d >= 230 && d < 400) abre = cierre(d - 230);
      else if (d >= (parp_doble ? 400u : 170u)) { parp_ini = 0; parp_doble = random(100) < 20; parp_sig = t + 2000 + random(4500); }
      abre = constrain(abre, 0.0f, 1.0f);
    }
  } else { parp_ini = 0; if (parp_sig < t) parp_sig = t + 1500; }
  if (o == "reposo" && !dormido_visual && t) {
    if (t >= mira_sig) {
      mira_desde = mira_x; mira_ini = t;
      mira_hacia = mira_x != 0 ? 0 : ((random(2) ? 1 : -1) * (0.22f + random(14) / 100.0f));
      mira_sig = t + (mira_hacia != 0 ? 900 + random(1500) : 3500 + random(6000));
    }
    float p = constrain((t - mira_ini) / 200.0f, 0.0f, 1.0f);
    p = p * p * (3 - 2 * p);
    mira_x = mira_desde + (mira_hacia - mira_desde) * p;
  } else if (mira_x != 0) { mira_x *= 0.8f; if (fabsf(mira_x) < 0.01f) mira_x = 0; mira_hacia = mira_desde = 0; }
  if (o == "reposo" && bat_pct >= 0 && bat_pct <= 20 && !bat_cargando) abre = fminf(abre, 0.62f);   // batería baja: cansado
  bool parpadeo = abre < 0.12f;
  float esc = 1.0f;
  if (o == "reposo") esc = 1.0f + 0.012f * sinf(t / 1700.0f);  // respira, apenas
  if (o == "escuchando") esc = 1.15f + 0.08f * sinf(t / 180.0f);
  if (o == "hablando") esc = 0.9f + 0.18f * fabsf(sinf(t / 90.0f));
  lienzo->fillScreen(NEGRO);
  // el aro de tu carátula (uso de Claude, el día): en la orilla, detrás de todo. Si corre un timer, el aro es el suyo.
  if (!(cuenta.id.length() && cuenta.total) && o != "pensando") {
    float f = -1;
    if (esfera.aro_k == "claude") f = esfera.aro_f;
    else if (esfera.aro_k == "dia" && hora_valida()) {
      time_t ahora_t = (time_t)(ahora_epoch() + utc_offset); struct tm tm; gmtime_r(&ahora_t, &tm);   // como hora_local()
      f = (tm.tm_hour * 3600 + tm.tm_min * 60 + tm.tm_sec) / 86400.0f;
    }
    if (f >= 0) {
#if !LCD_OLED
      dibujar_anillo(1.0f, dormido_visual ? rgb(0x22, 0x1E, 0x1B) : LINEA);
#endif
      // el uso va en ámbar (rojo ya casi al tope); el día, en hueso
      dibujar_anillo(constrain(f, 0.0f, 1.0f), dormido_visual ? GRIS : esfera.aro_k != "claude" ? TENUE : f >= 0.9f ? ROJO : AMBAR);
    }
  }
#if !LCD_OLED
  if (o == "escuchando") dibujar_anillo(1.0f, AMBAR);      // te escucho: se prende toda la orilla (el único color que hay)
#endif
  for (int lado = -1; lado <= 1; lado += 2) {
    int x = cx + lado * sep + (int)(mira_x * r), y = cy;
    if (o == "pensando") { x += (int)(6 * sinf(t / 400.0f)); y -= r / 2; }
    if (o == "dormido") {                                  // dos rayitas grises un poco curvas hacia abajo, sin nada más
      const float baja = r * 0.32f, grueso = max(2.0f, r * 0.13f);
      for (int k = -r; k <= r; k++) {
        float u = (float)k / r;
        circulo_suave(x + k, y - baja / 2 + baja * (1 - u * u), grueso, GRIS);
      }
    } else if (o == "mute") {                              // mute: dos puntitos grises
      circulo_suave(x, y, r * 0.42f, GRIS);
    } else if (parpadeo) {                                // cerrado del todo: una rayita
      rect_suave(x - r, y - 1.5f, 2 * r, 3, 1.5f, co);
    } else if (o == "feliz") {
      anillo_suave(x, y + r / 2.0f, r - 2.0f, 4, co);
      lienzo->fillRect(x - r, y + r / 2, 2 * r + 1, r + 1, NEGRO);
    } else if (o == "triste") {
      un_ojo(x, y, r, 1.0f, co);
      lienzo->fillTriangle(x - 2 * r, y - 2 * r, x + 2 * r, y - 2 * r, x + lado * (r + 2), y - r / 3, NEGRO);
    } else {
      un_ojo(x, y, r, esc, co);
      if (o == "alerta") anillo_suave(x, y, r * esc + 7, 1.5f, co);
      if (abre < 0.999f) {                                   // los párpados: tapan de arriba y de abajo hacia el centro
        const int ext = (int)(r * 1.55f * esc) + 3;
        const int vis = (int)(ext * 2 * abre);
        const int arriba = y - vis / 2, abajo = y + (vis + 1) / 2;
        lienzo->fillRect(x - ext - 2, y - ext, 2 * ext + 4, arriba - (y - ext), NEGRO);
        lienzo->fillRect(x - ext - 2, abajo, 2 * ext + 4, (y + ext) - abajo + 1, NEGRO);
      }
    }
  }
  if (o == "pensando") for (int k = 0; k < 3; k++) {
    int on = ((t / 300) % 3) == (uint32_t)k;
    circulo_suave(cx - 12 + 12 * k, cy + 2 * r + 10, 2.5f, on ? TINTA : LINEA);
  }
  uint32_t desde_badge = grab_desde_local ? grab_desde_local : grabando_desde;
  // arriba de los ojos: la hora (si la pediste o si está dormido), salvo que esté grabando una clase
  // arriba: lo que escogiste en tu carátula (o, como antes, la hora si la prendiste). Configuración del Pin le gana.
  String arriba = esfera.arriba_k.length() ? esfera.arriba_k : String(esfera.hora ? "hora" : "");
  if (aj.hora == 0 && arriba == "hora") arriba = "";
  else if (aj.hora == 1 && arriba == "") arriba = "hora";
  bool con_hora = arriba == "hora" && hora_valida();   // dormido: solo si la tienes prendida, y en gris
  if (arriba == "texto" && esfera.arriba_s.length() && !desde_badge && o != "pensando") {
#if LCD_OLED
    linea(esfera.arriba_s, 96, u8g2_font_helvB10_tf, TINTA);
#else
    linea(esfera.arriba_s, (int)(LCD_H * 0.29f), LCD_W >= 300 ? u8g2_font_helvR18_tf : u8g2_font_helvR14_tf, dormido_visual ? GRIS : TENUE);
#endif
  }
  if (con_hora && !desde_badge && o != "pensando") {
#if LCD_OLED
    linea(hora_local(), 96, u8g2_font_helvB14_tf, TINTA);
#else
    // la hora arriba de los ojos, con los números angostos de la app
    digitos(DIG_MEDIO, hora_local().c_str(), LCD_W / 2, (int)(LCD_H * 0.285f) + DIG_MEDIO.abajo, dormido_visual ? GRIS : TINTA);
#endif
  }
  if (desde_badge) {                                        // grabando una clase (el Pin o la PC): punto rojo y el tiempo
    char b[12]; mmss(b, (t - desde_badge) / 1000);
#if LCD_OLED
    // en la OLED: arriba de los ojos, dentro de la franja que se ve, con letra nítida
    if ((t / 600) % 2 == 0) lienzo->fillRect(LCD_W / 2 - 40, 72, 6, 6, TINTA);
    linea(String(b), 80, u8g2_font_helvB14_tf, TINTA);
    if (false)
#endif
    {
    const float u = LCD_W / 240.0f;
    int w = ancho_digitos(DIG_CHICO, b), punto = (int)(4 * u), sep = (int)(7 * u);
    int x0 = LCD_W / 2 - (w + 2 * punto + sep) / 2, base = (int)(LCD_H * 0.24f);
    bool late = (t / 600) % 2 == 0;
    circulo_suave(x0 + punto, base - DIG_CHICO.alto / 2.0f, punto, late ? ROJO : rgb(0x6E, 0x2E, 0x2A));
    digitos(DIG_CHICO, b, x0 + 2 * punto + sep + w / 2, base, TINTA);
    }
  }
  dibujar_pila(t);
  // abajo de los ojos: el timer que corre (con su anillo en la orilla) o, si lo pediste, la hora
  int base_abajo = (int)(LCD_H * 0.745f);
  // pensando, los puntitos van justo abajo de los ojos: ahí no cabe nada más (se encimaban)
  bool hay_lugar = o != "pensando";
  if (!hay_lugar) {}
  else if (cuenta.id.length() && cuenta.total) {
    int quedan = cuenta.fin > t ? (cuenta.fin - t + 999) / 1000 : 0;
    float f = cuenta.fin > t ? (float)(cuenta.fin - t) / (cuenta.total * 1000.0f) : 0;
#if !LCD_OLED
    dibujar_anillo(1.0f, dormido_visual ? rgb(0x22, 0x1E, 0x1B) : LINEA);
#endif
    dibujar_anillo(constrain(f, 0.0f, 1.0f), dormido_visual ? GRIS : TINTA);
    char b[12]; mmss(b, quedan);
#if LCD_OLED
    if (!(quedan <= 10 && quedan % 2)) linea(String(b), 174, u8g2_font_helvB14_tf, TINTA);   // abajo de los ojos, nítido
#else
    digitos(DIG_CHICO, b, LCD_W / 2, base_abajo, quedan <= 10 && quedan % 2 ? TENUE : TINTA);
#endif
  } else if ((esfera.abajo_k == "texto" && esfera.abajo_s.length()) || (esfera.abajo_k == "hora" && hora_valida())) {
    const String txt = esfera.abajo_k == "hora" ? hora_local() : esfera.abajo_s;   // abajo: lo de tu carátula
#if LCD_OLED
    linea(txt, 174, u8g2_font_helvB10_tf, TINTA);
#else
    if (esfera.abajo_k == "hora") digitos(DIG_CHICO, txt.c_str(), LCD_W / 2, base_abajo, dormido_visual ? GRIS : TINTA);
    else linea(txt, base_abajo, LCD_W >= 300 ? u8g2_font_helvR18_tf : u8g2_font_helvR14_tf, dormido_visual ? GRIS : TENUE);
#endif
  } else if (esfera.clima && o != "dormido" && esfera.abajo_k != "nada" && (esfera.abajo_k == "" || esfera.abajo_k == "clima")) {   // abajo: la temperatura
    String grados = String(esfera.clima_t) + "°";
#if LCD_OLED
    lienzo->setUTF8Print(true); lienzo->setFont(u8g2_font_helvB08_tf); lienzo->setTextSize(2);
    const int base = 174;
#else
    lienzo->setUTF8Print(true); lienzo->setFont(u8g2_font_helvB14_tf);
    const int base = base_abajo;
#endif
    int16_t x1, y1; uint16_t w, h;
    lienzo->getTextBounds(grados.c_str(), 0, 0, &x1, &y1, &w, &h);
    const int ICONO = 20, sep = 6;
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
    static std::vector<uint16_t> cg;                     // con la letra suave
    a_codigos(grados, cg);
    w = ancho_suave(LT_NORMAL_B, cg, cg.size()); x1 = 0;
#endif
    int x0 = ((LCD_W - (ICONO + sep + (int)w)) / 2) & ~1;
    const int xt = x0 + ICONO + sep;                    // primero su dibujito (sol, nube, lluvia...) y luego los grados
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
    dibujar_suave(LT_NORMAL_B, cg, cg.size(), xt, base, dormido_visual ? GRIS : TINTA);
#else
    lienzo->setTextColor(dormido_visual ? GRIS : TINTA);
    lienzo->setCursor(xt - x1, base); lienzo->print(grados);
#endif
    int16_t nx1, ny1; uint16_t nw, nh;                   // el alto de los números (sin el °) para centrar el dibujito
    lienzo->getTextBounds(String(esfera.clima_t).c_str(), 0, 0, &nx1, &ny1, &nw, &nh);
    int y_icono = (base + ny1 + ((int)nh - 16) / 2) & ~1;
    dibujar_icono_clima(x0, y_icono, esfera.clima_i, dormido_visual ? GRIS : TENUE);
    lienzo->setTextSize(1);
  }
  if (t < niega_hasta && o == "mute")
    linea("Micrófono apagado", (int)(LCD_H * 0.745f), LCD_W >= 300 ? u8g2_font_helvR14_tf : F_MONO, TENUE);
}

// ---- letras (u8g2, con acentos y ñ). En la pantalla grande todo sube un escalón.
#if LCD_W >= 300
  static const uint8_t *F_TITULO = u8g2_font_helvB18_tf, *F_CUERPO = u8g2_font_helvR18_tf,
                       *F_CHICO = u8g2_font_helvR14_tf, *F_GRANDE = u8g2_font_logisoso50_tf;
#else
  static const uint8_t *F_TITULO = u8g2_font_helvB12_tf, *F_CUERPO = u8g2_font_helvR12_tf,
                       *F_CHICO = u8g2_font_helvR10_tf, *F_GRANDE = u8g2_font_logisoso32_tf;
#endif

static int ancho(const String &s) {
  int16_t x1, y1; uint16_t w, h;
  lienzo->getTextBounds(s.c_str(), 0, 0, &x1, &y1, &w, &h);
  return w;
}
static void centrado(const String &s, int y, uint16_t color) {
  int16_t x1, y1; uint16_t w, h;
  lienzo->getTextBounds(s.c_str(), 0, 0, &x1, &y1, &w, &h);
  lienzo->setTextColor(color);
  lienzo->setCursor((LCD_W - (int)w) / 2 - x1, y);
  lienzo->print(s);
}
static String recortar(String s, int max) {             // corta con "…" si no cabe
  if (ancho(s) <= max) return s;
  while (s.length() > 1 && ancho(s + "…") > max) {
    int i = s.length() - 1;
    while (i > 0 && (s[i] & 0xC0) == 0x80) i--;        // no partir una letra con acento a la mitad
    s.remove(i);
  }
  return s + "…";
}
// ancho útil de la pantalla redonda a la altura y (la cuerda del círculo), con un margen
static int util(int y) {
  float r = LCD_W / 2.0f, d = fabsf(y - r);
  return d >= r ? 0 : (int)(2 * sqrtf(r * r - d * d)) - LCD_W / 6;
}
static std::vector<String> partir(const String &texto, int max_lineas, int y0, int alto) {
  std::vector<String> lineas;
  String linea, palabra;
  String t = texto + " ";
  for (size_t i = 0; i < t.length(); i++) {
    char c = t[i];
    if (c == ' ' || c == '\n') {
      int y = y0 + (int)lineas.size() * alto;
      String prueba = linea.length() ? linea + " " + palabra : palabra;
      if (ancho(prueba) > util(y) && linea.length()) { lineas.push_back(linea); linea = palabra; }
      else linea = prueba;
      palabra = "";
      if (c == '\n' && linea.length()) { lineas.push_back(linea); linea = ""; }
      if ((int)lineas.size() >= max_lineas) break;
    } else palabra += c;
  }
  if (linea.length() && (int)lineas.size() < max_lineas) lineas.push_back(linea);
  if ((int)lineas.size() == max_lineas && lineas.back().length())
    lineas.back() = recortar(lineas.back(), util(y0 + (max_lineas - 1) * alto) - 6);
  return lineas;
}

static int paginas_lista() {
  if (pant.urls.size()) return pant.urls.size();
  return pant.tipo == "lista" ? max(1, ((int)pant.items.size() + 3) / 4) : 1;
}
static JPEGDEC jpeg;
static int jpeg_dibuja(JPEGDRAW *d);
// decodifica la página que toca (si ya llegó) en img_fb. Corre en el ciclo principal, con el candado puesto.
static void decodificar_pagina() {
  if (!img_fb || pagina == pagina_lista || pagina >= (int)pant.jpgs.size()) return;
  Jpg &j = pant.jpgs[pagina];
  if (!j.p || !j.n) return;
  if (jpeg.openRAM(j.p, j.n, jpeg_dibuja)) {
    memset(img_fb, 0, LCD_W * LCD_H * 2);
    jpeg.setPixelType(RGB565_LITTLE_ENDIAN);
    jpeg.decode(0, 0, 0);
    jpeg.close();
    pagina_lista = pagina;
    tarjeta_lista = "";                                    // img_fb ya no tiene la carátula
  }
}

// la cuenta de un timer: las marcas de la orilla y los números. Los últimos 10 s laten.
static void dibujar_cuenta(uint32_t t, uint32_t total, uint32_t fin) {
  int quedan = fin > t ? (fin - t + 999) / 1000 : 0;
  float f = total && fin > t ? (float)(fin - t) / (total * 1000.0f) : 0;
  const bool late = quedan <= 10 && quedan % 2;
  orilla(constrain(f, 0.0f, 1.0f), late ? TENUE : TINTA);
  char b[12]; mmss(b, quedan);
  // centrado por lo que se ve (sin lo que baja de la base el 0 o el 8), igual que lo mide pin_pantallas.py
  digitos(DIG_GRANDE, b, LCD_W / 2, (int)roundf(LCD_H / 2.0f + (DIG_GRANDE.alto - DIG_GRANDE.abajo) / 2.0f), TINTA);
}
static void dibujar_pantalla(uint32_t t) {
  if (!lienzo) return;
  const int D = LCD_W;
  xSemaphoreTake(candado, portMAX_DELAY);
  decodificar_pagina();
  bool dibujada = pant.urls.size() && pagina_lista == pagina;
  String tipo = pant.tipo;
  uint32_t total = pant.total, fin = pant.fin;
  Pantalla p;
  if (!dibujada) p = pant;
  xSemaphoreGive(candado);
  lienzo->fillScreen(NEGRO);
  lienzo->setUTF8Print(true);

  if (dibujada) {                                          // la pantalla que dibujó Ónix, tal cual
    lienzo->draw16bitRGBBitmap(0, 0, img_fb, LCD_W, LCD_H);
    if (tipo == "cuenta" && total) dibujar_cuenta(t, total, fin);   // timer / enfoque: el avance y los números corren aquí
    return;
  }
  if (p.tipo == "cuenta") { dibujar_cuenta(t, total, fin); return; }   // aún no llega el fondo: solo la orilla y los números
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
  // Lo que se ve el instante en que la imagen de Ónix todavía no llega: mismo acomodo, misma letra
  if (p.tipo == "imagen") {
    if (img_lista && img_fb) lienzo->draw16bitRGBBitmap(0, 0, img_fb, LCD_W, LCD_H);
    else linea("Cargando la imagen", D / 2 + 5, F_MONO, TENUE);
  } else if (p.tipo == "dato") {
    if (p.titulo.length()) linea(p.titulo, D / 2 - 34, u8g2_font_helvR10_tf, TENUE);
    bool numero = p.valor.length() > 0 && p.valor.length() <= 6;
    for (size_t k = 0; k < p.valor.length(); k++) if (!isdigit(p.valor[k]) && p.valor[k] != ':') numero = false;
    if (numero) digitos(DIG_GRANDE, p.valor.c_str(), D / 2, D / 2 + 20, TINTA);
    else parrafo(p.valor, D / 2 + 2, LT_TITULO_B, TINTA, 2);
    if (p.etiqueta.length()) linea(p.etiqueta, D / 2 + 46, u8g2_font_helvR10_tf, TENUE);
  } else if (p.tipo == "lista") {
    if (p.titulo.length()) linea(p.titulo, D / 2 - 72, u8g2_font_helvR10_tf, TENUE);
    int total_p = paginas_lista(), pg = min(pagina, total_p - 1);
    const int alto = 34, y0 = D / 2 - 40;
    for (int k = 0; k < 4; k++) {
      int i = pg * 4 + k;
      if (i >= (int)p.items.size()) break;
      int y = y0 + k * alto;
      if (k) { int w = cuerda_renglon(LT_NORMAL, y - 8, 30); lienzo->drawFastHLine((D - w) / 2, y - 22, w, LINEA); }
      linea(p.items[i], y, u8g2_font_helvR10_tf, TINTA);
    }
    if (total_p > 1) {                                     // en qué página vas
      const int sep = 9, x0 = D / 2 - (total_p - 1) * sep / 2;
      for (int k = 0; k < total_p; k++) circulo_suave(x0 + k * sep, D - 19, 2.0f, k == pg ? TINTA : LINEA);
    }
  } else {                                                 // texto
    int centro = D / 2;
    if (p.titulo.length()) { linea(p.titulo, D / 2 - 62, u8g2_font_helvR10_tf, TENUE); centro += 8; }
    parrafo(p.texto, centro, LT_NORMAL, TINTA, 5, 21);
  }
  return;
#endif
  if (p.tipo == "imagen") {
    if (img_lista && img_fb) lienzo->draw16bitRGBBitmap(0, 0, img_fb, LCD_W, LCD_H);
    else { lienzo->setFont(F_CHICO); centrado("Cargando imagen", D / 2, TENUE); }
  } else if (p.tipo == "dato") {
    lienzo->setFont(F_CHICO);
    if (p.titulo.length()) centrado(recortar(p.titulo, util(D * 30 / 100)), D * 33 / 100, TENUE);
    lienzo->setFont(F_GRANDE);
    String v = p.valor;
    if (ancho(v) > util(D / 2)) lienzo->setFont(F_TITULO);
    centrado(recortar(v, util(D / 2)), D * 58 / 100, TINTA);
    lienzo->setFont(F_CHICO);
    if (p.etiqueta.length()) centrado(recortar(p.etiqueta, util(D * 70 / 100)), D * 71 / 100, TINTA);
  } else if (p.tipo == "lista") {
    lienzo->setFont(F_TITULO);
    if (p.titulo.length()) centrado(recortar(p.titulo, util(D * 22 / 100)), D * 25 / 100, TINTA);
    lienzo->setFont(F_CUERPO);
    const int alto = D * 13 / 100, y0 = D * 40 / 100, x = D * 19 / 100;
    int total = paginas_lista(), pg = min(pagina, total - 1);
    for (int k = 0; k < 4; k++) {
      int i = pg * 4 + k;
      if (i >= (int)p.items.size()) break;
      int y = y0 + k * alto;
      lienzo->fillCircle(x - D / 30, y - D / 40, max(2, D / 80), TINTA);
      lienzo->setTextColor(TINTA);
      lienzo->setCursor(x, y);
      lienzo->print(recortar(p.items[i], D / 2 + util(y - D / 40) / 2 - x));   // lo que cabe en ese renglón del círculo
    }
    if (total > 1) {                                       // en qué página vas
      int sep = D / 26, x0 = D / 2 - (total - 1) * sep / 2;
      for (int k = 0; k < total; k++)
        lienzo->fillCircle(x0 + k * sep, D * 88 / 100, max(2, D / 90), k == pg ? TINTA : LINEA);
    }
  } else {                                                 // texto
    lienzo->setFont(F_TITULO);
    int y = D * 30 / 100;
    if (p.titulo.length()) { centrado(recortar(p.titulo, util(D * 26 / 100)), D * 27 / 100, TINTA); y = D * 40 / 100; }
    lienzo->setFont(F_CUERPO);
    const int alto = D * 11 / 100;
    std::vector<String> lineas = partir(p.texto, p.titulo.length() ? 4 : 5, y, alto);
    int arranque = y + max(0, (int)((p.titulo.length() ? 4 : 5) - lineas.size())) * alto / 2;
    for (size_t k = 0; k < lineas.size(); k++) centrado(lineas[k], arranque + k * alto, TINTA);
  }
}

// ---- JPEG de Ónix -> img_fb
static int jpeg_dibuja(JPEGDRAW *d) {
  for (int yy = 0; yy < d->iHeight; yy++) {
    int y = d->y + yy;
    if (y < 0 || y >= LCD_H) continue;
    int w = min(d->iWidth, LCD_W - d->x);
    if (w > 0) memcpy(&img_fb[y * LCD_W + d->x], &d->pPixels[yy * d->iWidth], w * 2);
  }
  return 1;
}
static Jpg bajar(const String &ruta) {                   // un JPEG de Ónix a PSRAM
  Jpg j;
  HTTPClient h; h.setTimeout(15000);
  h.begin(base() + ruta);
  autorizar(h, "GET", ruta, SHA_VACIO);
  if (h.GET() != 200) { h.end(); return j; }
  int largo = h.getSize();
  if (largo <= 0 || largo > 400000) { h.end(); return j; }
  uint8_t *datos = (uint8_t *)ps_malloc(largo);
  if (!datos) { h.end(); return j; }
  WiFiClient *s = h.getStreamPtr();
  int leido = 0; uint32_t t0 = millis();
  while (leido < largo && millis() - t0 < 15000) {
    int n = s->readBytes(datos + leido, largo - leido);
    if (n <= 0) delay(5); else leido += n;
  }
  h.end();
  if (leido != largo) { free(datos); return j; }
  j.p = datos; j.n = largo;
  return j;
}
static void bajar_imagen(const String &ruta) {
  if (!img_fb) return;
  Jpg j = bajar(ruta);
  uint8_t *datos = j.p; int largo = j.n;
  if (!datos) return;
  if (jpeg.openRAM(datos, largo, jpeg_dibuja)) {
    memset(img_fb, 0, LCD_W * LCD_H * 2);
    jpeg.setPixelType(RGB565_LITTLE_ENDIAN);
    int ox = max(0, (LCD_W - jpeg.getWidth()) / 2), oy = max(0, (LCD_H - jpeg.getHeight()) / 2);
    jpeg.decode(ox, oy, 0);
    jpeg.close();
    img_lista = true;
  }
  free(datos);
}

// ------------------------------------------------------------------ micrófonos
static i2s_chan_handle_t mic = nullptr;
#if MIC_ANALOG
// MAX4466 analógico: el ADC1 lee el pin 16,000 veces por segundo por DMA, sin ocupar el procesador
static adc_continuous_handle_t adc_mic = nullptr;
static void iniciar_mic() {
  adc_continuous_handle_cfg_t hc = {};
  hc.max_store_buf_size = 65536;                        // ~1 s de colchón
  hc.conv_frame_size = 1024;
  if (adc_continuous_new_handle(&hc, &adc_mic) != ESP_OK) { Serial.println("Mic: no se pudo abrir el ADC"); adc_mic = nullptr; return; }
  adc_unit_t unidad; adc_channel_t canal;
  adc_continuous_io_to_channel(MIC_ADC_GPIO, &unidad, &canal);
  adc_digi_pattern_config_t pat = {};
  pat.atten = ADC_ATTEN_DB_12; pat.channel = canal; pat.unit = unidad; pat.bit_width = SOC_ADC_DIGI_MAX_BITWIDTH;
  adc_continuous_config_t cc = {};
  cc.pattern_num = 1; cc.adc_pattern = &pat; cc.sample_freq_hz = TASA;
  cc.conv_mode = ADC_CONV_SINGLE_UNIT_1; cc.format = ADC_DIGI_OUTPUT_FORMAT_TYPE2;
  adc_continuous_config(adc_mic, &cc);
  adc_continuous_start(adc_mic);
}
#else
static void iniciar_mic() {
#if MIC_PDM
  i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);   // en el S3 el PDM solo va en I2S0
  cc.dma_desc_num = 8; cc.dma_frame_num = 512;            // ~250 ms de colchón: no se pierde audio al dibujar
  i2s_new_channel(&cc, NULL, &mic);
  i2s_pdm_rx_config_t pc;
  memset(&pc, 0, sizeof(pc));
  pc.clk_cfg = I2S_PDM_RX_CLK_DEFAULT_CONFIG(TASA);
  pc.slot_cfg = I2S_PDM_RX_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
  pc.gpio_cfg.clk = (gpio_num_t)MIC_CLK;
  pc.gpio_cfg.din = (gpio_num_t)MIC_DATA;
  i2s_channel_init_pdm_rx_mode(mic, &pc);
#else
  i2s_chan_config_t cc = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
  cc.dma_desc_num = 8; cc.dma_frame_num = 512;            // ~250 ms de colchón: no se pierde audio al dibujar
  i2s_new_channel(&cc, NULL, &mic);
  i2s_std_config_t sc;
  memset(&sc, 0, sizeof(sc));
  sc.clk_cfg.sample_rate_hz = TASA;
  sc.clk_cfg.clk_src = I2S_CLK_SRC_DEFAULT;
  sc.clk_cfg.mclk_multiple = I2S_MCLK_MULTIPLE_256;
  sc.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
  sc.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;     // INMP441 con L/R a GND
  sc.gpio_cfg.mclk = I2S_GPIO_UNUSED;
  sc.gpio_cfg.bclk = (gpio_num_t)MIC_CLK;
  sc.gpio_cfg.ws = (gpio_num_t)MIC_WS;
  sc.gpio_cfg.dout = I2S_GPIO_UNUSED;
  sc.gpio_cfg.din = (gpio_num_t)MIC_DATA;
  i2s_channel_init_std_mode(mic, &sc);
#endif
  i2s_channel_enable(mic);
}
#endif

static void guardar_trozo();
// ---- manos libres: el Pin oye todo el tiempo y, cuando alguien habla, junta esa frase (con medio segundo de antes)
// y se la manda a Ónix; Ónix solo hace caso si empieza con «Ónix». Sin botón.
static bool manos_libres = MANOS_LIBRES;
static bool vad_capturando = false;
static volatile bool libre_listo = false;            // hay una frase de manos libres esperando a mandarse
static int16_t vad_previo[TASA / 2];                    // el último medio segundo, para no cortar el «Ó» de Ónix
static int vad_pi = 0, vad_pn = 0, vad_fn = 0, vad_altos = 0;
static uint32_t vad_acc = 0, vad_descanso = 0;
static float vad_piso = 600;
static size_t vad_ultimo = 0, vad_inicio = 0;
static String viendo_libre;
static void vad_cancelar() { vad_capturando = false; vad_altos = 0; }
static inline void vad(int16_t v) {
  vad_previo[vad_pi] = v; vad_pi = (vad_pi + 1) % (TASA / 2); if (vad_pn < TASA / 2) vad_pn++;
  if (vad_capturando && muestras_libre < (size_t)TASA * 6) buf_libre[muestras_libre++] = v;
  vad_acc += abs(v);
  if (++vad_fn < 320) return;                           // cada 20 ms
  float nivel = vad_acc / 320.0f; vad_acc = 0; vad_fn = 0;
  // el ruido de fondo: baja rápido y sube despacito (si hay ruido parejo, deja de dispararse solo)
  vad_piso += (nivel - vad_piso) * (nivel < vad_piso ? 0.05f : 0.004f);
  if (vad_descanso) { vad_descanso--; return; }
  if (!vad_capturando) {
    if (nivel > max(vad_piso * 4.0f, 2000.0f)) vad_altos++; else vad_altos = 0;
    if (vad_altos >= 4) {                                // 80 ms de voz clara: empieza a juntar
      vad_capturando = true; vad_altos = 0;
      int ini = (vad_pi - vad_pn + TASA / 2) % (TASA / 2);
      for (int k = 0; k < vad_pn; k++) buf_libre[k] = vad_previo[(ini + k) % (TASA / 2)];
      muestras_libre = vad_pn; vad_inicio = muestras_libre; vad_ultimo = muestras_libre;
    }
  } else {
    if (nivel > max(vad_piso * 2.5f, 1200.0f)) vad_ultimo = muestras_libre;
    if (muestras_libre - vad_ultimo > TASA * 7 / 10 || muestras_libre >= (size_t)TASA * 6) {   // 0.7 s callado o 6 s
      vad_capturando = false;
      bool largo = muestras_libre >= (size_t)TASA * 6;
      if (!largo && vad_ultimo > vad_inicio + TASA * 4 / 10) {   // una frase de verdad (ni golpe ni ruido sin fin)
        xSemaphoreTake(candado, portMAX_DELAY);
        viendo_libre = en_tarjeta && idx_tarjeta < (int)tarjetas.size() ? tarjetas[idx_tarjeta].id : String("ojos");
        xSemaphoreGive(candado);
        libre_listo = true;
      }
      vad_descanso = largo ? 150 : 25;                   // tras ruido largo se calma 3 s
    }
  }
}
static volatile float nivel_mic = 0, piso_mic = 600;    // qué tan fuerte se oye (cada 20 ms) y el ruido de fondo
static inline void medir(int16_t v) {
  static uint32_t acc = 0; static int n = 0;
  acc += abs(v);
  if (++n < 320) return;
  float l = acc / 320.0f; acc = 0; n = 0;
  // nivel suavizado (~100 ms): el ruido brinca de cuadro en cuadro, la voz se sostiene
  nivel_mic += (l - nivel_mic) * 0.3f;
  // el ruido de fondo es el PROMEDIO del cuarto (~1 s) mientras nadie habla; mientras te graba se congela.
  // Antes era el mínimo y con la ganancia alta el ruido normal ya parecía voz (no cortaba nunca).
  if (!grabando) piso_mic += (l - piso_mic) * (l < piso_mic ? 0.05f : 0.02f);
}
static inline void muestra(int16_t v) {                 // a donde toque: tu voz para Ónix o la grabación larga
  medir(v);
  if (grabando && muestras < MAX_MUESTRAS) buf_voz[muestras++] = v;
  else if (manos_libres && !grabando && !libre_listo && !muteado && !grabando_largo && buf_libre && app_modo == APP_NADA) vad(v);
  if (grabando_largo && trozo) { trozo[trozo_len++] = v; if (trozo_len >= TROZO) guardar_trozo(); }
}
#if MIC_ANALOG
// el ADC se lee en su propia tarea (núcleo 0), así la pantalla nunca hace que se pierdan pedazos de tu voz
static void tarea_mic(void *) {
  static uint8_t crudo[1024];
  static int32_t media = 2048 << 8;                    // promedio lento, en 24.8 para que no brinque
  for (;;) {
    uint32_t leidos = 0;
    if (!adc_mic || adc_continuous_read(adc_mic, crudo, sizeof(crudo), &leidos, 50) != ESP_OK || !leidos) continue;
    for (uint32_t i = 0; i + SOC_ADC_DIGI_RESULT_BYTES <= leidos; i += SOC_ADC_DIGI_RESULT_BYTES) {
      adc_digi_output_data_t *d = (adc_digi_output_data_t *)&crudo[i];
      int v = d->type2.data;                           // 12 bits
      media += ((v << 8) - media) >> 10;
      // pasa-altas de 4o orden a 250 Hz (dos biquads Butterworth): el zumbido de 92/184 Hz que se mete por los
      // cables baja ~35 dB y la voz queda; así se nota cuándo te callas
      static float a1x1 = 0, a1x2 = 0, a1y1 = 0, a1y2 = 0, a2x1 = 0, a2x2 = 0, a2y1 = 0, a2y2 = 0;
      float x = (float)(v - (media >> 8));
      float y1 = 0.9147563f * x - 1.8295125f * a1x1 + 0.9147563f * a1x2 + 1.8250971f * a1y1 - 0.833928f * a1y2;
      a1x2 = a1x1; a1x1 = x; a1y2 = a1y1; a1y1 = y1;
      float y2 = 0.961527f * y1 - 1.9230539f * a2x1 + 0.961527f * a2x2 + 1.9184127f * a2y1 - 0.9276951f * a2y2;
      a2x2 = a2x1; a2x1 = y1; a2y2 = a2y1; a2y1 = y2;
      int32_t s = (int32_t)(y2 * 16);                  // de 12 a 16 bits
      muestra((int16_t)constrain(s, -32768, 32767));
    }
  }
}
static void leer_mic() {}                              // lo hace tarea_mic
#else
static void leer_mic() {   // vacía lo que trae el I2S (todo, para no perder nada en una grabación larga)
  static int32_t crudo32[256];
  for (int vuelta = 0; vuelta < 8; vuelta++) {
    size_t leidos = 0;
#if MIC_PDM
    int16_t *dst = (int16_t *)crudo32;
    if (i2s_channel_read(mic, dst, sizeof(crudo32), &leidos, 0) != ESP_OK || !leidos) return;
    size_t n = leidos / 2;
    for (size_t i = 0; i < n; i++) muestra(dst[i]);
#else
    if (i2s_channel_read(mic, crudo32, sizeof(crudo32), &leidos, 0) != ESP_OK || !leidos) return;
    size_t n = leidos / 4;
    // INMP441: 24 bits alineados a la izquierda. Pasa-altas de 4o orden a 250 Hz (los mismos dos biquads del micro
    // analógico): este micrófono oye hasta lo más grave (el bajo de la música, el aire de un ventilador, tu aliento
    // de cerca) y eso llenaba la señal, la saturaba y hacía que el Pin creyera que siempre había voz. Y menos
    // ganancia: con x8 tu voz de cerca llegaba al tope; con x4 y sin graves queda limpia.
    static float a1x1 = 0, a1x2 = 0, a1y1 = 0, a1y2 = 0, a2x1 = 0, a2x2 = 0, a2y1 = 0, a2y2 = 0;
    for (size_t i = 0; i < n; i++) {
      float x = (float)(crudo32[i] >> 8);         // la muestra de 24 bits
      float y1 = 0.9147563f * x - 1.8295125f * a1x1 + 0.9147563f * a1x2 + 1.8250971f * a1y1 - 0.833928f * a1y2;
      a1x2 = a1x1; a1x1 = x; a1y2 = a1y1; a1y1 = y1;
      float y2 = 0.961527f * y1 - 1.9230539f * a2x1 + 0.961527f * a2x2 + 1.9184127f * a2y1 - 0.9276951f * a2y2;
      a2x2 = a2x1; a2x1 = y1; a2y2 = a2y1; a2y1 = y2;
      int32_t v = (int32_t)(y2 * (1.0f / 64.0f)); // de 24 a 16 bits con x4 de ganancia
      muestra((int16_t)constrain(v, -32768, 32767));
    }
#endif
    if (leidos < sizeof(crudo32)) return;
  }
}
#endif

// ------------------------------------------------------------------ grabación larga (modo Plaud)
static uint64_t libre() {
#if defined(PLACA_M69)
  if (almacen == &SD_MMC) return SD_MMC.totalBytes() - SD_MMC.usedBytes();
#endif
  return LittleFS.totalBytes() - LittleFS.usedBytes();
}
static void parar_grab_larga(const char *de = "boton");
static volatile bool sin_espacio = false;
static void tarea_escribir(void *) {                     // escribe los pedazos llenos (núcleo 0)
  Trozo t;
  for (;;) {
    if (xQueueReceive(cola_trozos, &t, portMAX_DELAY) != pdTRUE) continue;
    char nombre[64];
    snprintf(nombre, sizeof(nombre), "/grab/%s_%05d.pcm", t.id, t.num);
    File f = almacen->open(String(nombre) + ".tmp", "w");
    bool ok = f && f.write((uint8_t *)t.p, t.n * 2) == t.n * 2;
    if (f) f.close();
    if (ok) almacen->rename(String(nombre) + ".tmp", nombre);
    if (!ok || libre() < TROZO * 2 + 48 * 1024) sin_espacio = true;   // ya no cabe otro pedazo: el ciclo principal la cierra
  }
}
static void guardar_trozo() {                            // manda a escribir el pedazo lleno y sigue con el otro
  if (!trozo_len || !almacen || !cola_trozos) return;
  Trozo t; t.p = trozo; t.n = trozo_len; t.num = grab_n++;
  strncpy(t.id, grab_id.c_str(), sizeof(t.id) - 1); t.id[sizeof(t.id) - 1] = 0;
  xQueueSend(cola_trozos, &t, pdMS_TO_TICKS(2000));
  trozo = trozo == trozos[0] ? trozos[1] : trozos[0];
  trozo_len = 0;
  if (tarea_vol) xTaskNotifyGive(tarea_vol);             // que la tarea rápida lo suba ya (ver subir_grabaciones)
}
static void empezar_grab_larga(const String &nombre) {
  if (grabando_largo || !almacen || !trozo) return;
  grab_id = hora_valida() ? String((long)ahora_epoch()) : String("m") + String(esp_random() & 0xFFFFFF, HEX);
  grab_nombre = nombre; grab_n = 0; trozo_len = 0; trozo = trozos[0]; sin_espacio = false;
  grab_desde_local = millis() | 1;
  grabando = false;
  grabando_largo = true;
  Serial.printf("Grabación larga %s\n", grab_id.c_str());
  encolar_evento("{\"tipo\":\"grabacion\",\"accion\":\"empezar\",\"de\":\"boton\"}");   // que Ónix ponga su carátula
}
static void parar_grab_larga(const char *de) {
  if (!grabando_largo) return;
  grabando_largo = false;
  guardar_trozo();
  for (int i = 0; i < 100 && uxQueueMessagesWaiting(cola_trozos); i++) delay(20);   // que termine de escribir
  File f = almacen->open("/grab/" + grab_id + ".fin", "w");    // marca: ya acabó, con su nombre y cuántos pedazos
  if (f) { f.printf("%d\n%s", grab_n, grab_nombre.c_str()); f.close(); }
  grab_desde_local = 0;
  encolar_evento(String("{\"tipo\":\"grabacion\",\"accion\":\"parar\",\"de\":\"") + de + "\"}");
  poner_ojos("feliz", "Grabación guardada");
}
// sube a Ónix lo que haya (un pedazo por vuelta) y cierra las grabaciones completas. La llaman la tarea de red y la
// tarea rápida. Antes solo la de red, que después de cada pedazo se queda hasta 20 s esperando a Ónix en /pin/estado:
// en la Zero (896 KB para grabaciones, 160 KB por pedazo de 5 s) en esos 20 s se llenaba la memoria y la grabación se
// paraba sola a los 40 o 60 s. La tarea rápida despierta con cada pedazo nuevo y lo sube de una vez.
static bool subir_grabaciones_una();
static bool subir_grabaciones() {
  static volatile bool subiendo = false;                   // una a la vez: las dos tareas no deben mandar el mismo pedazo
  xSemaphoreTake(candado, portMAX_DELAY);
  bool libre_ya = !subiendo; if (libre_ya) subiendo = true;
  xSemaphoreGive(candado);
  if (!libre_ya) return false;
  bool r = subir_grabaciones_una();
  subiendo = false;
  return r;
}
static bool subir_grabaciones_una() {
  if (!almacen) return false;
  File d = almacen->open("/grab");
  if (!d) return false;
  String pcm, fin;
  for (File f = d.openNextFile(); f; f = d.openNextFile()) {
    String n = f.name();
    if (n.endsWith(".pcm") && (!pcm.length() || n < pcm)) pcm = n;
    if (n.endsWith(".fin") && (!fin.length() || n < fin)) fin = n;
  }
  d.close();
  if (pcm.length()) {
    String id = pcm.substring(0, pcm.indexOf('_')), num = pcm.substring(pcm.indexOf('_') + 1, pcm.indexOf('.'));
    File f = almacen->open("/grab/" + pcm, "r");
    if (!f) return false;
    HTTPClient h; h.setTimeout(30000);
    String ruta_t = "/pin/grabacion/trozo?id=" + id + "&n=" + num.toInt();
    char sha_t[65];
    {                                                    // el SHA-256 del pedazo (va en la firma), y de vuelta al inicio
      mbedtls_sha256_context cx; mbedtls_sha256_init(&cx); mbedtls_sha256_starts(&cx, 0);
      static uint8_t bt[2048];
      while (f.available()) { int k = f.read(bt, sizeof(bt)); if (k <= 0) break; mbedtls_sha256_update(&cx, bt, k); }
      uint8_t hh[32]; mbedtls_sha256_finish(&cx, hh); mbedtls_sha256_free(&cx); a_hex(hh, 32, sha_t);
      f.seek(0);
    }
    h.begin(base() + ruta_t);
    autorizar(h, "POST", ruta_t, sha_t); h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
    h.addHeader("Content-Type", "application/octet-stream");
    int c = h.sendRequest("POST", &f, f.size());
    h.end(); f.close();
    if (c == 200) { almacen->remove("/grab/" + pcm); return true; }
    return false;
  }
  if (fin.length()) {                                      // ya subieron todos sus pedazos: que Ónix la procese
    String id = fin.substring(0, fin.indexOf('.'));
    if (id == grab_id && grabando_largo) return false;
    File f = almacen->open("/grab/" + fin, "r");
    String total = f.readStringUntil('\n'), nombre = f.readString(); f.close();
    HTTPClient h; h.setTimeout(30000);
    String q;                                              // el nombre, codificado para la URL (acentos incluidos)
    for (size_t i = 0; i < nombre.length(); i++) {
      uint8_t c = nombre[i];
      if (isalnum(c) || c == '-' || c == '_' || c == '.') q += (char)c;
      else { char b[4]; sprintf(b, "%%%02X", c); q += b; }
    }
    String ruta_f = "/pin/grabacion/fin?id=" + id + "&n=" + total + "&nombre=" + q;
    h.begin(base() + ruta_f);
    autorizar(h, "POST", ruta_f, SHA_VACIO); h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
    int c = h.POST("");
    h.end();
    if (c == 200) { almacen->remove("/grab/" + fin); return true; }
  }
  return false;
}

// ------------------------------------------------------------------ bocina
// La bocina se crea en setup() y no aquí (ver i2s_en_ram_interna): creada aquí, su canal I2S caía en la PSRAM, el DMA
// lo rechazaba («user context not in internal RAM») y el Pin se reiniciaba en bucle.
#if MIC_PDM
  #define AUDIO_PUERTO I2S_NUM_1   // el PDM ocupa I2S0
#else
  #define AUDIO_PUERTO I2S_NUM_0
#endif
alignas(Audio) static uint8_t audio_mem[sizeof(Audio)];
static Audio &audio = *reinterpret_cast<Audio *>(audio_mem);

// En el S3 la PSRAM queda antes que la RAM interna en la lista de memoria, así que el driver I2S (que pide memoria
// «por defecto») crea ahí su canal; el DMA exige que el canal viva en la RAM interna. Mientras se crean el micrófono y
// la bocina, se aparta toda la PSRAM libre un instante para que el canal caiga en la interna, y luego se suelta.
template <typename F> static void i2s_en_ram_interna(F hacer) {
  static void *apartado[64];
  int n = 0;
  size_t b;
  while (n < 64 && (b = heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM)) >= 32) {
    void *p = heap_caps_malloc(b, MALLOC_CAP_SPIRAM);
    if (!p) break;
    apartado[n++] = p;
  }
  hacer();
  while (n) heap_caps_free(apartado[--n]);
}

// ------------------------------------------------------------------ corona (volumen, o páginas si hay una lista)
static int angulo_previo = -1, acumulado = 0;
static bool lista_saltada = false;                     // acabas de salir de una lista girando: no la vuelvas a abrir
// abriste un renglón de una lista (una tarea): al terminar de leerlo girando, regresas a esa lista, no a otra carátula
static String regresar_lista;
static int regresar_idx = 1;
static uint32_t regresar_hasta = 0;
#if ENC_KY040
// KY-040: cuadratura leída por interrupción (no se pierden pasos aunque el ciclo esté dibujando)
static volatile int32_t enc_cuenta = 0;
static volatile uint8_t enc_estado = 0;
static void IRAM_ATTR enc_isr() {
  static const DRAM_ATTR int8_t tabla[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  uint8_t ab = (digitalRead(ENC_CLK) << 1) | digitalRead(ENC_DT);
  enc_estado = ((enc_estado << 2) | ab) & 0x0F;
  enc_cuenta += tabla[enc_estado];
}
static void iniciar_encoder() {
  pinMode(ENC_CLK, INPUT_PULLUP); pinMode(ENC_DT, INPUT_PULLUP);
  enc_estado = (digitalRead(ENC_CLK) << 1) | digitalRead(ENC_DT);
  attachInterrupt(ENC_CLK, enc_isr, CHANGE);
  attachInterrupt(ENC_DT, enc_isr, CHANGE);
}
#endif
static int leer_angulo() {
#if ENC_MT6701
  Wire.beginTransmission(0x06); Wire.write(0x03); if (Wire.endTransmission(false)) return -1;
  if (Wire.requestFrom(0x06, 2) != 2) return -1;
  int a = (Wire.read() << 6) | (Wire.read() >> 2);   // 14 bits
  return a * 4096 / 16384;
#else
  Wire.beginTransmission(0x36); Wire.write(0x0C); if (Wire.endTransmission(false)) return -1;
  if (Wire.requestFrom(0x36, 2) != 2) return -1;
  return ((Wire.read() & 0x0F) << 8) | Wire.read();   // 12 bits
#endif
}
static void alargar_pantalla() {                      // si la estás leyendo, que no se cierre a media página
  xSemaphoreTake(candado, portMAX_DELAY); pant.hasta = max(pant.hasta, (uint32_t)(millis() + 15000)); xSemaphoreGive(candado);
}
static void tocar() { ultimo_toque = millis(); actividad = ultimo_toque; }

// ---- la corona apretada (M6.9). Lo que hace se decide al SOLTAR, para que no haya errores:
//   toque (menos de 0.6 s)              hablar
//   soltar entre 2.5 y 6 s              grabar la clase en el Pin (o pararla)
//   mantener 6 s                        apagar (no llega a grabar)
//   toque, toque y mantener 5 s         reiniciar
// Mientras la mantienes, un anillo se va llenando y dice qué pasa si la sueltas ahí. Si el programa se congela,
// mantenerla 10 s apaga todo por hardware (el AXP).
static uint32_t toques[2] = {0, 0};
static bool reinicio_armado = false;
static uint32_t reinicio_desde = 0;
static const uint32_t REINICIO_MS = 5000, LARGA_MS = 2500, APAGAR_MS = 6000, TOQUE_MS = 600;
static void anotar_toque(uint32_t t) { toques[0] = toques[1]; toques[1] = t; }
static bool dos_toques(uint32_t t) { return toques[0] && t - toques[1] < 800 && toques[1] - toques[0] < 800; }
static int n_tarjetas() { xSemaphoreTake(candado, portMAX_DELAY); int n = tarjetas.size(); xSemaphoreGive(candado); return n; }
static String id_actual() {                            // la carátula en la que estás ("" = los ojos)
  if (!en_tarjeta) return "";
  xSemaphoreTake(candado, portMAX_DELAY);
  int n = tarjetas.size();
  String id = idx_tarjeta < n ? tarjetas[idx_tarjeta].id
             : idx_tarjeta == n ? String("app_timer") : idx_tarjeta == n + 1 ? String("app_alarma")
             : idx_tarjeta == n + 2 ? String("avisos") : String("app_config");
  xSemaphoreGive(candado);
  return id;
}
static bool en_musica() {
  xSemaphoreTake(candado, portMAX_DELAY);
  bool si = en_tarjeta && idx_tarjeta < (int)tarjetas.size() && tarjetas[idx_tarjeta].id.startsWith("musica");
  xSemaphoreGive(candado);
  return si;
}
static void cerrar_push() { xSemaphoreTake(candado, portMAX_DELAY); cerrada_id = pant.id; xSemaphoreGive(candado); }
// un paso de la corona: + adelante, - atrás. Mientras algo suena es volumen; si Ónix enseña algo de varias páginas,
// las pasa; si no, las carátulas (los ojos son la posición de en medio: adelante la primera, atrás la última).
static bool en_musica();
static void abrir_app(const String &id);
static void salir_app();
// carátulas que tienen una lista detrás (tus tareas, tu agenda, tus pendientes): girar la perilla entra a la lista y
// la recorre; al pasar del último renglón sigue a la siguiente carátula. Antes la perilla se saltaba la carátula y
// para ver tus tareas había que tocarla
static bool carat_con_lista(const String &id) {
  return id.startsWith("tareas") || id.startsWith("agenda") || id.startsWith("pendientes") || id.startsWith("entregas");
}
static void config_perilla(int dir);
static void paso_corona(int dir) {
  // para revisar la perilla en el monitor: qué estaba en pantalla cuando giraste
  Serial.printf("[perilla] %+d app=%d tarjeta=%d/%d en_tarjeta=%d pantalla=%d sonando=%d dormido=%d ojos=%s\n", dir,
                (int)app_modo, idx_tarjeta, n_tarjetas() + NATIVAS, (int)en_tarjeta, (int)hay_pantalla(),
                (int)audio.isRunning(), (int)dormido_visual, leer_ojos().c_str());
  if (dormido_visual) { tocar(); return; }             // dormido: el primer giro solo lo despierta
  if (aj.invertir) dir = -dir;                         // Configuración > Invertir perilla
  tocar();
  if (app_modo != APP_NADA) {                          // dentro de una app la perilla mueve lo de adentro
    app_hasta = millis() + 30000;
    if (app_modo == APP_CONFIG) config_perilla(dir);
    else if (app_modo == APP_LISTA) {
      int nuevo = app_idx + dir;
      if (carat_con_lista(app_origen) && !app_cargando && (nuevo > (int)app_items.size() || nuevo < 1)) {
        // te saliste de la lista girando: adelante sigue a la siguiente carátula, atrás regresa a esta carátula
        salir_app();
        if (nuevo > (int)app_items.size()) {
          int n = n_tarjetas() + NATIVAS;
          idx_tarjeta += 1;
          if (idx_tarjeta >= n) { en_tarjeta = false; idx_tarjeta = 0; }
        }
        return;
      }
      app_idx = constrain(nuevo, 0, (int)app_items.size());   // 0 = Salir
    }
    else if (app_modo == APP_TIMER) {
      if (timer_campo == 0) {                           // minutos (-1 = Salir)
        int k = 0; while (k < N_TIMER - 1 && TIMER_PASOS[k] < timer_min) k++;
        timer_min = TIMER_PASOS[constrain(k + dir, 0, N_TIMER - 1)];
      } else timer_seg = (timer_seg + dir * 5 + 60) % 60; // segundos de 5 en 5
    } else if (app_modo == APP_ALARMA) {
      if (alarma_campo == 0) alarma_h = constrain(alarma_h + dir, -1, 23);    // -1 = Salir
      else alarma_m = (alarma_m + dir * 5 + 60) % 60;
    }
    return;
  }
  if (modo_vol_pc && en_musica()) {                    // carátula de música en modo volumen: la PC sube o baja
    // girando rápido sube de 3 en 3 (cada paso es 2% en la PC): de 0 a 100 sin darle mil vueltas
    static uint32_t ultimo_paso = 0;
    int mult = millis() - ultimo_paso < 120 ? 3 : 1;
    ultimo_paso = millis();
    xSemaphoreTake(candado, portMAX_DELAY); vol_pc_delta += dir * mult; xSemaphoreGive(candado);
    vol_pc_hasta = millis() + 20000; vol_hasta = millis() + 1500;
    return;
  }
  int n = n_tarjetas() + NATIVAS;
  // mientras habla (o suena algo) la perilla es el volumen; pero si el audio se quedó «sonando» sin sonar nada
  // (un MP3 que no llegó completo), la perilla se quedaba atorada en el volumen y no pasaba de carátula
  if (audio.isRunning() && (leer_ojos() == "hablando" || sonando_id.length())) {
    int v = constrain((int)volumen + dir, 0, VOL_MAX);
    if (v != volumen) { volumen = v; audio.setVolume(volumen); }
    vol_hasta = millis() + 1500;
    return;
  }
  if (hay_pantalla()) {
    int total = paginas_lista();
    if (dir > 0 && pagina < total - 1) { pagina++; alargar_pantalla(); return; }
    if (dir < 0 && pagina > 0) { pagina--; alargar_pantalla(); return; }
    cerrar_push();                                    // se acabaron sus páginas: sigue a las carátulas o a los ojos
    if (regresar_lista.length() && (int32_t)(millis() - regresar_hasta) < 0) {
      // venías de una lista (tus tareas): de regreso a ella, en el mismo renglón
      String id = regresar_lista; int k = regresar_idx;
      regresar_lista = "";
      abrir_app(id);
      app_idx = max(1, k);
      app_hasta = millis() + 30000;
      return;
    }
    regresar_lista = "";
    en_tarjeta = dir > 0;
    idx_tarjeta = 0;
    return;
  }
  if (!en_tarjeta) { en_tarjeta = true; idx_tarjeta = dir > 0 ? 0 : n - 1; }
  else {
    // Girar siempre pasa a la siguiente carátula. Antes, en tus tareas (o agenda o pendientes) girar hacia adelante
    // abría la lista y había que recorrerla completa para llegar a la carátula de al lado. La lista se abre con un
    // clic; ya adentro, la perilla la recorre y al pasarte del final sigues a la que sigue.
    lista_saltada = false;
    idx_tarjeta += dir;
    if (idx_tarjeta < 0 || idx_tarjeta >= n) { en_tarjeta = false; idx_tarjeta = 0; }
  }
}
static void revisar_corona() {
#if ENC_KY040
  // la de antes (que sí jalaba), sin el «medio clic cuenta» que hacía que bajara y luego regresara
  noInterrupts(); int32_t c = enc_cuenta; interrupts();
  static int32_t previo = 0, ultimo_c = 0;
  static int pasos = 4;                                  // cambios por clic: 4 en la mayoría de los KY-040, 2 en otros
  static uint32_t quieto_desde = 0, ultimo_paso = 0;
  static int ultima_dir = 0, en_cero = 0;
  static bool revisado = true;
  uint32_t ahora = millis();
  if (c != ultimo_c) { ultimo_c = c; quieto_desde = ahora; revisado = false; }
  int d = c - previo;
  while (d >= pasos || d <= -pasos) {
    int dir = d > 0 ? +1 : -1;
    d -= dir * pasos; previo += dir * pasos;
    if (dir != ultima_dir && ahora - ultimo_paso < 80) continue;   // al revés pegadito al anterior: rebote
    ultima_dir = dir; ultimo_paso = ahora;
    paso_corona(dir);
  }
  if (!revisado && ahora - quieto_desde > 150) {         // se quedó quieta en un clic
    uint8_t ab = (digitalRead(ENC_CLK) << 1) | digitalRead(ENC_DT);
    // Un encoder de paso completo solo descansa con sus dos contactos abiertos (11). Si se quedó quieto en 00, es de
    // medio paso (como el EC11 de 30 clics y 15 pulsos): cada clic son 2 cambios, no 4. Antes hacían falta tres
    // descansos en 00 para darse cuenta y mientras tanto un clic sí contaba y el siguiente no.
    if (ab == 0 && pasos == 4) { pasos = 2; (void)en_cero; }
    int dir_d = d > 0 ? 1 : -1;
    if (abs(d) >= pasos) { ultima_dir = dir_d; ultimo_paso = ahora; paso_corona(dir_d); }      // el clic que quedó pendiente al descubrirlo
    else if (d != 0 && abs(d) >= pasos / 2 && dir_d == ultima_dir) paso_corona(ultima_dir);   // medio clic, solo hacia donde ibas
    revisado = true;
    previo = c;                                          // sin residuos
  }
#else
  int a = leer_angulo();
  if (a < 0) return;
  if (angulo_previo < 0) { angulo_previo = a; return; }
  int d = a - angulo_previo;
  if (d > 2048) d -= 4096;
  if (d < -2048) d += 4096;
  angulo_previo = a;
  acumulado += d;
  const int PASO = 4096 / 24;                       // un clic cada 15°
  while (acumulado >= PASO) { acumulado -= PASO; paso_corona(+1); }
  while (acumulado <= -PASO) { acumulado += PASO; paso_corona(-1); }
#endif
}

// ------------------------------------------------------------------ despertador
static Preferences nvs;
static void cargar_alarmas(const String &json, bool guardar) {
  JsonDocument d;
  if (deserializeJson(d, json)) return;
  std::vector<Alarma> nuevas;
  for (JsonVariantConst x : d.as<JsonArrayConst>()) {
    Alarma a;
    a.id = String(x["id"] | ""); a.texto = String(x["texto"] | "Alarma"); a.fondo = String(x["fondo"] | "");
    a.t = x["t"] | (int64_t)0;
    if (a.id.length() && a.t) nuevas.push_back(a);
  }
  xSemaphoreTake(candado, portMAX_DELAY);
  // las pospuestas aquí mismo (id~p) no las conoce Ónix: se quedan
  for (const Alarma &a : alarmas) if (a.id.endsWith("~p") && a.t > ahora_epoch() - 600) nuevas.push_back(a);
  alarmas = nuevas;
  xSemaphoreGive(candado);
  if (guardar && json != alarmas_json) { alarmas_json = json; nvs.putString("alarmas", json); }
}
static void hora_de_onix(int64_t epoch, int32_t offset) {          // por si el NTP no responde
  if (offset != utc_offset) nvs.putInt("offset", offset);
  utc_offset = offset;
  if (epoch > 1700000000 && llabs(epoch - ahora_epoch()) > 5) {
    struct timeval tv = {(time_t)epoch, 0};
    settimeofday(&tv, nullptr);
  }
}
static String hora_local() {                                       // "7:05"
  time_t t = (time_t)(ahora_epoch() + utc_offset);
  struct tm tm; gmtime_r(&t, &tm);
  char b[8]; sprintf(b, "%d:%02d", tm.tm_hour % 12 ? tm.tm_hour % 12 : 12, tm.tm_min);
  return String(b);
}
static bool cargar_jpg_fs(const String &ruta) {                    // un JPEG guardado en el Pin -> img_fb
  if (!fs_ok || !img_fb || !LittleFS.exists(ruta)) return false;
  File f = LittleFS.open(ruta, "r");
  int n = f.size();
  uint8_t *b = (uint8_t *)ps_malloc(n);
  bool ok = false;
  if (b && f.read(b, n) == n && jpeg.openRAM(b, n, jpeg_dibuja)) {
    memset(img_fb, 0, LCD_W * LCD_H * 2);
    jpeg.setPixelType(RGB565_LITTLE_ENDIAN);
    jpeg.decode(0, 0, 0);
    jpeg.close();
    ok = true;
  }
  f.close(); free(b);
  return ok;
}
static bool fondo_alarma = false;
static void empezar_alarma(const Alarma &a) {
  sonando_id = a.id; sonando_fondo = a.fondo; sonando_desde = millis();
  ya_sonaron.push_back(a.id);
  if (ya_sonaron.size() > 20) ya_sonaron.erase(ya_sonaron.begin());
  grabando = false;
  audio.stopSong();
  audio.setVolume(es_buscar() ? min(10, VOL_MAX) : 6);   // empieza bajito y va subiendo (buscando: ya fuerte)
  if (TIENE_BOCINA && fs_ok && LittleFS.exists(sonido_alarma())) { audio.connecttoFS(LittleFS, sonido_alarma()); audio.setFileLoop(true); }
  pagina_lista = -1; tarjeta_lista = "";                 // img_fb se va a usar para el fondo de la alarma
  fondo_alarma = cargar_jpg_fs("/al-" + a.id.substring(0, 24) + ".jpg");
  Serial.printf("Alarma: %s\n", a.texto.c_str());
}
static void parar_alarma(const char *accion) {
  if (!sonando_id.length()) return;
  const bool buscar = es_buscar();
  audio.setFileLoop(false);
  audio.stopSong();
  audio.setVolume(volumen);
  if (!buscar && !strcmp(accion, "posponer")) {         // 9 minutos, aquí mismo (funciona sin la PC)
    Alarma p; p.id = sonando_id.endsWith("~p") ? sonando_id : sonando_id + "~p";
    p.t = ahora_epoch() + 9 * 60; p.texto = "Alarma pospuesta"; p.fondo = sonando_fondo;
    ya_sonaron.erase(std::remove(ya_sonaron.begin(), ya_sonaron.end(), p.id), ya_sonaron.end());
    xSemaphoreTake(candado, portMAX_DELAY);
    alarmas.erase(std::remove_if(alarmas.begin(), alarmas.end(), [&](const Alarma &x) { return x.id == p.id; }), alarmas.end());
    alarmas.push_back(p);
    xSemaphoreGive(candado);
  }
  if (!buscar && strcmp(accion, "callada")) {
    xSemaphoreTake(candado, portMAX_DELAY);
    evento_pendiente = String("{\"tipo\":\"alarma\",\"accion\":\"") + accion + "\",\"id\":\"" + sonando_id + "\"}";
    xSemaphoreGive(candado);
  }
  sonando_id = ""; fondo_alarma = false; pagina_lista = -1; tarjeta_lista = "";
  poner_ojos("feliz", buscar ? "Aquí estoy" : "");
}
static void revisar_alarmas(uint32_t t) {
  if (sonando_id.length()) {
    uint32_t lleva = t - sonando_desde;
    if (es_buscar()) audio.setVolume(min(VOL_MAX, 10 + (int)(lleva / 1500)));   // buscando: sube rápido al tope
    else audio.setVolume(min(min(19, VOL_MAX), 6 + (int)(lleva / 4000)));    // +1 cada 4 s
    if (TIENE_BOCINA && fs_ok && !audio.isRunning() && LittleFS.exists(sonido_alarma())) audio.connecttoFS(LittleFS, sonido_alarma());
    bool callar;
    xSemaphoreTake(candado, portMAX_DELAY); callar = callar_id.length() && sonando_id.startsWith(callar_id); xSemaphoreGive(candado);
    if (callar) parar_alarma("callada");                 // la apagaste en la PC, en Telegram o el celular
    else if (lleva > (es_buscar() ? 90 * 1000UL : 10 * 60 * 1000UL)) parar_alarma("sola");
    return;
  }
  String bid;                                            // la app lo está buscando: suena como el «Buscar» del iPhone
  xSemaphoreTake(candado, portMAX_DELAY); bid = buscar_pendiente; buscar_pendiente = ""; xSemaphoreGive(candado);
  if (bid.length()) {
    Alarma b; b.id = "buscar-" + bid; b.texto = "Aquí estoy";
    empezar_alarma(b);
    actividad = millis();
    return;
  }
  static uint32_t t_rev = 0;
  if (t - t_rev < 500 || !hora_valida()) return;
  t_rev = t;
  int64_t ahora = ahora_epoch();
  Alarma toca;
  xSemaphoreTake(candado, portMAX_DELAY);
  for (const Alarma &a : alarmas)
    if (a.t <= ahora && ahora - a.t < 600 &&
        std::find(ya_sonaron.begin(), ya_sonaron.end(), a.id) == ya_sonaron.end()) { toca = a; break; }
  xSemaphoreGive(candado);
  if (toca.id.length()) empezar_alarma(toca);
}
static void dibujar_alarma(uint32_t t) {
  if (!lienzo) return;
  if (fondo_alarma) lienzo->draw16bitRGBBitmap(0, 0, img_fb, LCD_W, LCD_H);
  else lienzo->fillScreen(NEGRO);
  float pulso = 0.5f + 0.5f * sinf(t / 260.0f);          // la orilla late entre apagada y hueso
  dibujar_anillo(1.0f, rgb(0x3A + (uint8_t)(0xB3 * pulso), 0x33 + (uint8_t)(0xB5 * pulso), 0x2E + (uint8_t)(0xB1 * pulso)));
  if (es_buscar()) {                                     // lo están buscando desde la app: qué es y cómo callarlo
    linea("Tu Pin está aquí", LCD_H / 2 + 2, u8g2_font_helvB18_tf, TINTA);
    linea("Clic para silenciarlo", LCD_H / 2 + 26, u8g2_font_helvR10_tf, TENUE);
    lienzo->flush();
    return;
  }
  String h = hora_local();
  digitos(DIG_GRANDE, h.c_str(), LCD_W / 2, (int)roundf(LCD_H / 2.0f + (DIG_GRANDE.alto - DIG_GRANDE.abajo) / 2.0f), TINTA);
  lienzo->flush();
}
static bool bajar_a_fs(const String &ruta, const String &archivo) {   // de Ónix a la memoria del Pin
  if (!fs_ok) return false;
  HTTPClient h; h.setTimeout(15000);
  h.begin(base() + ruta);
  autorizar(h, "GET", ruta, SHA_VACIO);
  if (h.GET() != 200) { h.end(); return false; }
  File f = LittleFS.open(archivo + ".tmp", "w");
  int n = h.writeToStream(&f);
  f.close(); h.end();
  if (n <= 0) { LittleFS.remove(archivo + ".tmp"); return false; }
  LittleFS.remove(archivo);
  return LittleFS.rename(archivo + ".tmp", archivo);
}
static void sincronizar_archivos_alarma() {               // el sonido y los fondos, para sonar sin la PC
  if (!fs_ok) return;
  if (!LittleFS.exists("/alarma.wav")) bajar_a_fs("/pin/sonido/alarma.wav", "/alarma.wav");
  std::vector<Alarma> copia;
  xSemaphoreTake(candado, portMAX_DELAY); copia = alarmas; xSemaphoreGive(candado);
  std::vector<String> quedan;
  for (const Alarma &a : copia) {
    if (a.id.endsWith("~p")) continue;
    String nombre = "/al-" + a.id.substring(0, 24) + ".jpg";
    quedan.push_back(nombre);
    if (a.fondo.length() && !LittleFS.exists(nombre)) bajar_a_fs(a.fondo, nombre);
  }
  File raiz = LittleFS.open("/");
  std::vector<String> borrar;
  for (File f = raiz.openNextFile(); f; f = raiz.openNextFile()) {
    String n = String("/") + f.name();
    if (n.startsWith("/al-") && std::find(quedan.begin(), quedan.end(), n) == quedan.end()) borrar.push_back(n);
  }
  for (const String &n : borrar) LittleFS.remove(n);
}

// ------------------------------------------------------------------ apagar, reiniciar y sonidos cortos
static void poner_brillo(uint8_t nivel);
static bool es_noche();
static void bip(bool subiendo) {                               // dos notitas: arriba = empezó, abajo = paró
  if (!fs_ok || !TIENE_BOCINA) return;
  if (esfera.contesta == "silencio" || es_noche()) return;   // en silencio y de noche solo suenan alarmas y timers
  const char *ruta = subiendo ? "/bip-si.wav" : "/bip-no.wav";
  if (!LittleFS.exists(ruta)) return;
  audio.stopSong();
  audio.connecttoFS(LittleFS, ruta);
}
static void crear_sonido_buscar() {                            // 1.4 s, 45 KB; se genera una vez
  const char *ruta = "/buscar.wav";
  if (!fs_ok || LittleFS.exists(ruta)) return;
  const int tasa = 16000, n = tasa * 14 / 10;
  static const float NOTAS[3] = {1568, 1976, 2349};      // sol, si, re: brillantes, se oyen desde lejos
  File f = LittleFS.open(ruta, "w");
  if (!f) return;
  uint32_t datos = n * 2, total = 36 + datos;
  uint8_t h[44] = {'R','I','F','F', 0,0,0,0, 'W','A','V','E', 'f','m','t',' ', 16,0,0,0, 1,0, 1,0,
                   0,0,0,0, 0,0,0,0, 2,0, 16,0, 'd','a','t','a', 0,0,0,0};
  memcpy(h + 4, &total, 4); uint32_t tz = tasa, bps = tasa * 2; memcpy(h + 24, &tz, 4); memcpy(h + 28, &bps, 4);
  memcpy(h + 40, &datos, 4);
  f.write(h, 44);
  int16_t bloque[256]; int k = 0;
  for (int i = 0; i < n; i++) {
    float v = 0;
    for (int j = 0; j < 3; j++) {                         // cada nota entra 0.14 s después de la anterior
      float tt = (float)(i - j * tasa * 14 / 100) / tasa;
      if (tt < 0) continue;
      float env = fminf(1.0f, tt / 0.003f) * expf(-tt * 9.0f);
      v += env * (sinf(2 * PI * NOTAS[j] * tt) + 0.25f * sinf(2 * PI * 2 * NOTAS[j] * tt) * expf(-tt * 20.0f));
    }
    bloque[k++] = (int16_t)constrain(v * 11000.0f, -30000.0f, 30000.0f);
    if (k == 256) { f.write((uint8_t *)bloque, k * 2); k = 0; }
  }
  if (k) f.write((uint8_t *)bloque, k * 2);
  f.close();
}
static void crear_bips() {                                     // se generan una vez y se guardan (6 KB cada uno)
  if (!fs_ok) return;
  crear_sonido_buscar();
  for (int k = 0; k < 2; k++) {
    const char *ruta = k == 0 ? "/bip-si.wav" : "/bip-no.wav";
    if (LittleFS.exists(ruta)) continue;
    const int tasa = 16000, n = tasa * 2 / 10;                  // 0.2 s: dos notas de 0.1 s
    const float f1 = k == 0 ? 660 : 990, f2 = k == 0 ? 990 : 660;
    File f = LittleFS.open(ruta, "w");
    if (!f) continue;
    uint32_t datos = n * 2, total = 36 + datos;
    uint8_t h[44] = {'R','I','F','F', 0,0,0,0, 'W','A','V','E', 'f','m','t',' ', 16,0,0,0, 1,0, 1,0,
                     0,0,0,0, 0,0,0,0, 2,0, 16,0, 'd','a','t','a', 0,0,0,0};
    memcpy(h + 4, &total, 4); uint32_t tz = tasa, bps = tasa * 2; memcpy(h + 24, &tz, 4); memcpy(h + 28, &bps, 4);
    memcpy(h + 40, &datos, 4);
    f.write(h, 44);
    for (int i = 0; i < n; i++) {
      int j = i % (n / 2);
      float tt = (float)j / tasa, fr = i < n / 2 ? f1 : f2;
      float env = fminf(1.0f, j / 80.0f) * expf(-tt * 22.0f);
      int16_t v = (int16_t)(9000 * env * sinf(2 * PI * fr * tt));
      f.write((uint8_t *)&v, 2);
    }
    f.close();
  }
}
static void apagar_pin() {
  Serial.println("Apagando");
  audio.stopSong();
  if (grabando_largo) parar_grab_larga();
  if (AMP_SD >= 0) digitalWrite(AMP_SD, LOW);
  poner_brillo(0);
  if (lienzo) { lienzo->fillScreen(NEGRO); lienzo->flush(); }
  delay(100);
#if !defined(PLACA_M69) && !LCD_OLED
  gfx->displayOff();                                           // el panel a dormir
  if (LCD_BL >= 0) {                                           // y su luz apagada mientras duerme (el pin suelto la prendía)
    ledcDetach(LCD_BL); pinMode(LCD_BL, OUTPUT); digitalWrite(LCD_BL, LOW);
    gpio_hold_en((gpio_num_t)LCD_BL); gpio_deep_sleep_hold_en();
  }
#endif
#if defined(PLACA_M69)
  axp::apagar();                                               // corta todo; mantener la corona 1 s lo prende
  delay(1000);
#endif
  // Fase 1 (o si el AXP no apagó): sueño profundo, despierta con el botón
  esp_sleep_enable_ext0_wakeup((gpio_num_t)PIN_HABLAR, 0);
  esp_deep_sleep_start();
}
static void linea(const String &txt, int y, const uint8_t *fuente, uint16_t color);
static void texto_centro(const char *l, int y, uint16_t color, bool chico) {
  linea(String(l), y, chico ? u8g2_font_helvR10_tf : u8g2_font_helvB18_tf, color);
}
static void dibujar_reinicio(uint32_t t) {                    // toque, toque y mantener: la orilla se llena y reinicia
  float f = (float)(t - reinicio_desde) / REINICIO_MS;
  lienzo->fillScreen(NEGRO);
  orilla(fminf(f, 1.0f), TINTA);
  texto_centro(f >= 1 ? "Reiniciando" : "Reiniciar", LCD_H / 2 + 2, TINTA, false);
  if (f < 1) texto_centro("Suelta para cancelar", LCD_H / 2 + 26, TENUE, true);
}
// la corona apretada (sin el toque, toque): la orilla va de 0 a 6 s; la marquita es donde ya graba si la sueltas
static void dibujar_mantener(uint32_t t, uint32_t lleva) {
  lienzo->fillScreen(NEGRO);
  orilla(fminf((float)lleva / APAGAR_MS, 1.0f), lleva >= LARGA_MS ? TINTA : TENUE);
  float a = (float)LARGA_MS / APAGAR_MS * 2 * PI;               // la marquita de los 2.5 s, por dentro de la orilla
  float r = LCD_W / 2.0f - LCD_W / 240.0f * 19.0f;
  circulo_suave(LCD_W / 2.0f + r * sinf(a), LCD_H / 2.0f - r * cosf(a), LCD_W / 150.0f, TINTA);
  bool para = grabando_largo;
  if (lleva >= APAGAR_MS) { texto_centro("Apagando", LCD_H / 2 + 6, TINTA, false); return; }
  if (lleva < LARGA_MS) {
    texto_centro("Sigue apretando", LCD_H / 2 - 2, TENUE, true);
    texto_centro(para ? "para parar la grabación" : "para grabar", LCD_H / 2 + 16, TENUE, true);
  } else {
    texto_centro(para ? "Suelta para parar" : "Suelta para grabar", LCD_H / 2 + 2, TINTA, false);
    texto_centro("Sigue para apagar", LCD_H / 2 + 26, TENUE, true);
  }
}
static void seguir_reinicio(uint32_t t, bool apretado) {
  if (!apretado) { reinicio_armado = false; return; }         // lo soltaste antes: no pasa nada
  if (t - reinicio_desde >= REINICIO_MS) {
    dibujar_reinicio(t); lienzo->flush();
    Serial.println("Reiniciando");
    if (grabando_largo) parar_grab_larga();
    delay(400);
    ESP.restart();
  }
}

// ------------------------------------------------------------------ carátulas, volumen y brillo (v0.4)
// letras grandes para las apps (en la OLED todo sale a la mitad); corta lo que no quepa
// el acomodo de todos los menús (lista, Juegos, Configuración), respecto al centro: título, rayita, renglón de
// arriba, marco del elegido, elegido y renglón de abajo. Con aire parejo entre cada cosa.
#if !LCD_OLED && LCD_W < 300
static const int MENU_TITULO = -50, MENU_RAYA = -42, MENU_ANTES = -16, MENU_CAJA = -8, MENU_CAJA_ALTO = 26,
                 MENU_SEL = 10, MENU_DESPUES = 38, MENU_X = 22;   // redonda de 240: letra de 12 px
#else
static const int MENU_TITULO = -46, MENU_RAYA = -38, MENU_ANTES = -14, MENU_CAJA = -6, MENU_CAJA_ALTO = 28,
                 MENU_SEL = 15, MENU_DESPUES = 46, MENU_X = 6;
#endif
static void linea(const String &txt, int y, const uint8_t *fuente, uint16_t color) {
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
  if (linea_suave(txt, y, fuente, color)) return;
#endif
#if LCD_OLED
  // en la OLED las letras grandes se veían raras al encogerlas (la i como l, rayas pegadas): se usa la letra
  // chica de 8 puntos al doble y en pixeles pares, así cada pixel cae exacto en uno de la OLED
  if (fuente != u8g2_font_logisoso32_tf) {
    bool negrita = fuente == u8g2_font_helvB14_tf || fuente == u8g2_font_helvB18_tf || fuente == u8g2_font_helvB24_tf;
    fuente = negrita ? u8g2_font_helvB08_tf : u8g2_font_helvR08_tf;
    lienzo->setTextSize(2);
  }
#endif
#if !LCD_OLED && LCD_W < 300
  // la redonda de 240 es chiquita (3 cm): las letras que se veían bien encogidas en la OLED aquí llenaban todo.
  // Todo baja a la medida de las carátulas que dibuja Ónix (Plex de 12 a 15 px).
  if (fuente == u8g2_font_helvB24_tf) fuente = u8g2_font_helvB18_tf;
  else if (fuente == u8g2_font_helvB18_tf) fuente = u8g2_font_helvB14_tf;
  else if (fuente == u8g2_font_helvR18_tf || fuente == u8g2_font_helvR14_tf) fuente = u8g2_font_helvR12_tf;
  else if (fuente == u8g2_font_helvB14_tf) fuente = u8g2_font_helvB12_tf;
#endif
  lienzo->setUTF8Print(true); lienzo->setFont(fuente);
  String l = txt; int16_t x1, y1; uint16_t w, h;
  lienzo->getTextBounds(l.c_str(), 0, 0, &x1, &y1, &w, &h);
  int cabe = LCD_W - 12;
#if !LCD_OLED
  {                                                      // redonda: lo que cabe en el círculo a esa altura
    float r = LCD_W / 2.0f, d = fmaxf(fabsf(y - (int)h - r), fabsf(y + 2 - r));
    cabe = d >= r ? 0 : (int)(2 * sqrtf(r * r - d * d)) - 20;
  }
#endif
  while (w > cabe && l.length() > 3) {
    l.remove(l.length() - 1);
    while (l.length() && (l[l.length() - 1] & 0xC0) == 0x80) l.remove(l.length() - 1);   // sin partir acentos
    lienzo->getTextBounds((l + "...").c_str(), 0, 0, &x1, &y1, &w, &h);
    if (w <= cabe) { l += "..."; break; }
  }
  lienzo->getTextBounds(l.c_str(), 0, 0, &x1, &y1, &w, &h);
#if LCD_OLED
  lienzo->setTextColor(color); lienzo->setCursor(((LCD_W - w) / 2) & ~1, y & ~1); lienzo->print(l);
#else
  // centrado por la tinta: sin restar x1 (el espacio antes de la primera letra) todo quedaba corrido a la derecha
  lienzo->setTextColor(color); lienzo->setCursor((LCD_W - (int)w) / 2 - x1, y); lienzo->print(l);
#endif
  lienzo->setTextSize(1);
}
// Las carátulas que pone el Pin (Timer, Alarma, Timers y alarmas, Configuración): una palabra bien puesta y, si hay
// algo corriendo, su dato arriba en el renglón de estado. Sin dibujitos.
static void dibujar_nativa(int cual) {
  lienzo->fillScreen(NEGRO);
  static const char *NOMBRE[] = {"Timer", "Alarma", "Timers y alarmas", "Configuración"};
  cual = constrain(cual, 0, NATIVAS - 1);
#if LCD_OLED
  linea(NOMBRE[cual], LCD_H / 2, u8g2_font_helvB24_tf, TINTA);
  linea(cual == 2 ? "clic: ver o cancelar" : "clic para entrar", LCD_H / 2 + 26, u8g2_font_helvR18_tf, TENUE);
#else
  const int c = LCD_H / 2;
  // el dato vivo: lo que le queda al timer, la alarma que sigue, cuántos hay puestos
  String dato;
  const uint32_t t = millis();
  int64_t sigue = 0; int n_alarmas = 0;
  xSemaphoreTake(candado, portMAX_DELAY);
  for (const Alarma &a : alarmas) if (a.t > ahora_epoch()) { n_alarmas++; if (!sigue || a.t < sigue) sigue = a.t; }
  xSemaphoreGive(candado);
  const bool corre = cuenta.id.length() && cuenta.total && cuenta.fin > t;
  if (cual == 0 && corre) { char b[12]; mmss(b, (cuenta.fin - t + 999) / 1000); dato = b; }
  else if (cual == 1 && sigue) {
    time_t tl = (time_t)(sigue + utc_offset); struct tm tm; gmtime_r(&tl, &tm);
    char b[8]; sprintf(b, "%d:%02d", tm.tm_hour % 12 ? tm.tm_hour % 12 : 12, tm.tm_min); dato = b;
  } else if (cual == 2) {
    int n = n_alarmas + (corre ? 1 : 0);
    dato = n == 0 ? String("Nada puesto") : n == 1 ? String("1 puesto") : String(n) + " puestos";
  }
  // el bloque completo (dato si hay, palabra y renglón de ayuda) va centrado en la pantalla. Antes la palabra iba fija
  // en el centro y, sin dato arriba (o sin el dibujito que hubo), todo se veía corrido hacia abajo
  const int ayuda = cual == 2 ? 46 : 34;
  const int renglones = parrafo(NOMBRE[cual], c, LT_TITULO_B, TINTA, 2, 26, false);
  const int arriba = dato.length() ? -40 : -13 * renglones, abajo = ayuda;
  const int dy = -(arriba + abajo) / 2;
  if (dato.length()) linea(dato, c - 30 + dy, F_MONO, TENUE);
  parrafo(NOMBRE[cual], c + dy, LT_TITULO_B, TINTA, 2, 26);
  linea(cual == 2 ? "Clic para ver o cancelar" : "Clic para entrar", c + ayuda + dy, u8g2_font_helvR10_tf, TENUE);
#endif
}
// ---- los menús de adentro (listas de Ónix y Configuración) en la redonda. El elegido es el de en medio: se sabe por
// dónde está, por su tamaño y porque es lo más claro (sin pastilla ni marco, que no le quedaban a los renglones
// largos). Si no cabe en un renglón, toma dos. Los de arriba y abajo se achican y se apagan hacia la orilla; la
// lista se desliza al girar la perilla y una rayita a la derecha dice en qué parte vas.
static uint16_t color_entre(uint16_t a, uint16_t b, float f) {      // de a (f = 0) a b (f = 1)
  f = constrain(f, 0.0f, 1.0f);
  int r = ((a >> 11) & 31) + (int)((((b >> 11) & 31) - ((a >> 11) & 31)) * f);
  int g = ((a >> 5) & 63) + (int)((((b >> 5) & 63) - ((a >> 5) & 63)) * f);
  int bl = (a & 31) + (int)(((b & 31) - (a & 31)) * f);
  return (r << 11) | (g << 5) | bl;
}
static void dibujar_menu(const String &titulo, int n, int idx, std::function<String(int)> item,
                         const String &sel_texto = "") {
  const int c = LCD_H / 2, FILA = LCD_H * 33 / 240;
  static float pos = 0; static String clave; static int n_antes = -1;
  if (clave != titulo || n != n_antes) { clave = titulo; n_antes = n; pos = idx; }   // otro menú: sin animación
  pos += (idx - pos) * 0.38f;                            // se desliza hacia el elegido
  if (fabsf(idx - pos) < 0.02f) pos = idx;
#if defined(HAY_LETRAS_SUAVES) && !LCD_OLED
  // el elegido: su texto (y, si trae, un segundo renglón chico: el valor, cuándo se reinicia...)
  String sel = sel_texto.length() ? sel_texto : (idx >= 0 && idx < n ? item(idx) : String("")), sub;
  int nl = sel.indexOf('\n');
  if (nl >= 0) { sub = sel.substring(nl + 1); sel = sel.substring(0, nl); }
  if (sel.startsWith("< ")) sel = sel.substring(2);
  const Letras &LS = LT_GRANDE_B;
  const int INTER = 22;
  int renglones = parrafo(sel, c, LS, TINTA, 3, INTER, false, 20);
  const int alto_sel = renglones * INTER + (sub.length() ? 17 : 0);
  const int extra = max(0, (alto_sel - INTER) / 2);     // lo que el elegido empuja a sus vecinos
  for (int k = max(0, idx - 2); k <= min(n - 1, idx + 3); k++) {
    if (k == idx) continue;
    float d = k - pos;
    if (d > 2.6f || d < -1.5f) continue;                // arriba solo uno: ahí va el título
    int y = c + (int)roundf(d * FILA) + (d > 0 ? extra : -extra) + 5;
    String t = item(k);
    int corte = t.indexOf('\n');
    if (corte >= 0) t = t.substring(0, corte);          // de los vecinos, solo el nombre
    if (t.startsWith("< ")) t = t.substring(2);
    float lejos = fminf(fabsf(d), 2.4f) / 2.4f;          // 0 en medio, 1 en la orilla
    linea(t, y, fabsf(d) < 1.5f ? u8g2_font_helvR14_tf : u8g2_font_helvR10_tf, color_entre(TENUE, LINEA, lejos * 1.25f - 0.25f));
  }
  {
    float d = idx - pos;                                 // el elegido también viene deslizándose
    int y = c + (int)roundf(d * FILA) - (sub.length() ? 8 : 0);
    parrafo(sel, y, LS, TINTA, 3, INTER, true, 20);
    if (sub.length()) linea(sub, y + renglones * INTER / 2 + 14, u8g2_font_helvR10_tf, TENUE);
  }
#endif
  // el título arriba, chiquito (arriba de él no hay renglones); abajo la lista se pierde en la orilla
  linea(titulo, c - FILA * 2 - 10, u8g2_font_helvR10_tf, TENUE);
  // dónde vas: una rayita en la orilla derecha (la pista apagada y, más clara, la parte que ves)
  if (n > 1) {
    const float arco = 44.0f, a0 = -arco / 2, r = LCD_W / 2.0f - 8;
    float tramo_a = fmaxf(arco / n, 7.0f), ini = a0 + (arco - tramo_a) * (pos / (n - 1));
    for (float a = a0; a <= a0 + arco; a += 0.8f) circulo_suave(LCD_W / 2.0f + r * cosf(a * DEG_TO_RAD), c + r * sinf(a * DEG_TO_RAD), 0.9f, LINEA);
    for (float a = ini; a <= ini + tramo_a; a += 0.8f) circulo_suave(LCD_W / 2.0f + r * cosf(a * DEG_TO_RAD), c + r * sinf(a * DEG_TO_RAD), 0.9f, TENUE);
  }
}
#include "configuracion.h"                              // brillo, manos libres, voltear, etc.
#include "conectar.h"                                   // conectar el Pin desde la app (red propia + página)
// «12:30» con los números suaves: el campo que estás moviendo (0 izquierda, 1 derecha) va claro y con una rayita
// abajo; el otro se apaga. Sin parpadeos.
static void numeros_campos(const String &a, const String &b, int base, int campo) {
  int wa = ancho_digitos(DIG_GRANDE, a.c_str()), wp = ancho_digitos(DIG_GRANDE, ":"), wb = ancho_digitos(DIG_GRANDE, b.c_str());
  int x0 = LCD_W / 2 - (wa + wp + wb) / 2;
  digitos(DIG_GRANDE, a.c_str(), x0 + wa / 2, base, campo == 0 ? TINTA : TENUE);
  digitos(DIG_GRANDE, ":", x0 + wa + wp / 2, base, TENUE);
  digitos(DIG_GRANDE, b.c_str(), x0 + wa + wp + wb / 2, base, campo == 1 ? TINTA : TENUE);
  int xr = campo == 0 ? x0 : x0 + wa + wp, wr = campo == 0 ? wa : wb;
  rect_suave(xr + 3, base + 9, wr - 6, 2, 1, TINTA);
}
// la pantalla de Timer o de Alarma: qué es, los números y qué hace el clic
static void app_numeros(const char *nombre, const String &a, const String &b, int campo, const char *pista) {
  const int c = LCD_H / 2;
  linea(nombre, c - 44, u8g2_font_helvR10_tf, TENUE);
  numeros_campos(a, b, c + (DIG_GRANDE.alto - DIG_GRANDE.abajo) / 2, campo);
  linea(pista, c + 56, u8g2_font_helvR10_tf, TENUE);
}
static void app_salir(const char *nombre) {             // girando hacia atrás de 0: salir
  const int c = LCD_H / 2;
  linea(nombre, c - 44, u8g2_font_helvR10_tf, TENUE);
  linea("Salir", c + 8, u8g2_font_helvB24_tf, TINTA);
  linea("Clic para salir", c + 56, u8g2_font_helvR10_tf, TENUE);
}
static void dibujar_app(uint32_t t) {
  lienzo->fillScreen(NEGRO);
  const int c = LCD_H / 2;
  if (app_modo == APP_CONFIG) { config_dibujar(t); return; }
  if (app_modo == APP_LISTA) {
    if (app_cargando) {
#if !LCD_OLED
      linea(app_titulo, c + 2, u8g2_font_helvB18_tf, TINTA);
      for (int k = 0; k < 3; k++) circulo_suave(LCD_W / 2 - 12 + 12 * k, c + 24, 2.5f, ((millis() / 250) % 3) == (uint32_t)k ? TINTA : LINEA);
#else
      linea(app_titulo, c - 6, u8g2_font_helvB14_tf, TINTA); linea("cargando...", c + 22, u8g2_font_helvR14_tf, TINTA);
#endif
      return;
    }
    auto item = [&](int k) -> String { return k == 0 ? String("< Salir") : app_items[k - 1]; };
    int total = app_items.size() + 1;
#if !LCD_OLED
    {
      bool confirmando = app_origen == "avisos" && confirmar_idx == app_idx && millis() < confirmar_hasta;
      dibujar_menu(app_titulo, total, app_idx, item, confirmando ? String("Clic otra vez para cancelar") : String(""));
      return;
    }
#endif
    // todos los renglones con la misma letra; el elegido va en negritas y con su marco
    // cuatro renglones del mismo tamaño con aire entre ellos; el elegido en negritas dentro de un marco delgado
    linea(app_titulo + "  " + String(app_idx) + "/" + String(total - 1), c + MENU_TITULO, u8g2_font_helvR14_tf, TINTA);
    lienzo->drawFastHLine(60, c + MENU_RAYA, LCD_W - 120, TINTA);                    // rayita bajo el título
    if (app_idx > 0) linea(item(app_idx - 1), c + MENU_ANTES, u8g2_font_helvR14_tf, TINTA);
    lienzo->drawRoundRect(MENU_X, c + MENU_CAJA, LCD_W - 2 * MENU_X, MENU_CAJA_ALTO, 6, TINTA);
    bool confirmando = app_origen == "avisos" && confirmar_idx == app_idx && millis() < confirmar_hasta;
    linea(confirmando ? String("clic otra vez: cancelar") : item(app_idx), c + MENU_SEL, u8g2_font_helvB14_tf, TINTA);
    if (app_idx + 1 < total) linea(item(app_idx + 1), c + MENU_DESPUES, u8g2_font_helvR14_tf, TINTA);
  } else if (app_modo == APP_TIMER) {
    String mm = String(max(0, timer_min)), ss = (timer_seg < 10 ? "0" : "") + String(timer_seg);
#if LCD_OLED
    linea("Timer", c - 36, u8g2_font_helvR14_tf, TINTA);
    if (timer_min < 0) { linea("< Salir", c + 10, u8g2_font_helvB14_tf, TINTA); linea("clic para salir", c + 40, u8g2_font_helvR14_tf, TINTA); return; }
    bool late = (t / 400) % 2;                            // el campo que mueves parpadea (se apaga a medias)
    if (late && timer_campo == 0) { String esp; for (size_t i = 0; i < mm.length(); i++) esp += " "; mm = esp; }
    if (late && timer_campo == 1) ss = "  ";
    linea(mm + ":" + ss, c + 16, u8g2_font_logisoso32_tf, TINTA);
    linea(timer_campo == 0 ? "clic: segundos" : "clic: iniciar", c + 44, u8g2_font_helvR14_tf, TINTA);
#else
    if (timer_min < 0) { app_salir("Timer"); return; }
    app_numeros("Timer", mm, ss, timer_campo, timer_campo == 0 ? "Clic para los segundos" : "Clic para iniciar");
#endif
  } else if (app_modo == APP_ALARMA) {
    String hh = String(max(0, alarma_h)), mm = (alarma_m < 10 ? "0" : "") + String(alarma_m);
#if LCD_OLED
    linea("Alarma", c - 36, u8g2_font_helvR14_tf, TINTA);
    if (alarma_h < 0) { linea("< Salir", c + 10, u8g2_font_helvB14_tf, TINTA); linea("clic para salir", c + 40, u8g2_font_helvR14_tf, TINTA); return; }
    bool late = (t / 400) % 2;                            // el campo que mueves parpadea (se apaga a medias)
    if (late && alarma_campo == 0) { String esp; for (size_t i = 0; i < hh.length(); i++) esp += " "; hh = esp; }
    if (late && alarma_campo == 1) mm = "  ";
    linea(hh + ":" + mm, c + 16, u8g2_font_logisoso32_tf, TINTA);
    linea(alarma_campo == 0 ? "clic: minutos" : "clic: ponerla", c + 44, u8g2_font_helvR14_tf, TINTA);
#else
    if (alarma_h < 0) { app_salir("Alarma"); return; }
    app_numeros("Alarma", hh, mm, alarma_campo, alarma_campo == 0 ? "Clic para los minutos" : "Clic para ponerla");
#endif
  }
}
// bajando el firmware nuevo: la orilla dice cuánto lleva
static void dibujar_ota() {
  lienzo->fillScreen(NEGRO);
  orilla(ota_pct > 0 ? ota_pct / 100.0f : 0, TINTA);
  linea("Actualizando", LCD_H / 2 - 2, u8g2_font_helvB18_tf, TINTA);
  const bool va = ota_pct >= 0 && ota_pct < 100;
  linea(va ? String(ota_pct) + "%" : String((const char *)ota_msg), LCD_H / 2 + 22, va ? F_MONO : u8g2_font_helvR10_tf, ota_pct < 0 ? ROJO : TENUE);
  if (va) linea("No lo apagues", LCD_H / 2 + 46, u8g2_font_helvR10_tf, TENUE);
}
static void salir_app() {                                // de regreso a la carátula de donde entraste (no a los ojos)
  Serial.println("[perilla] salir de la app");
  app_modo = APP_NADA;
  modo_vol_pc = false;
  xSemaphoreTake(candado, portMAX_DELAY);
  int n = tarjetas.size(), k = -1;
  if (app_origen == "app_timer") k = n;
  else if (app_origen == "app_alarma") k = n + 1;
  else if (app_origen == "avisos") k = n + 2;
  else if (app_origen == "app_config") k = n + 3;
  else for (int i = 0; i < n; i++) if (tarjetas[i].id == app_origen) { k = i; break; }
  if (k >= 0) { idx_tarjeta = k; en_tarjeta = true; }
  xSemaphoreGive(candado);
  tocar();
}
static std::map<String, std::pair<String, std::vector<String>>> cache_apps;   // id -> (título, renglones)
static void abrir_app(const String &id) {                // clic en una carátula
  Serial.printf("[perilla] abrir %s\n", id.c_str());
  app_hasta = millis() + 30000;
  app_origen = id;
  if (id == "app_timer") { timer_min = 5; timer_seg = 0; timer_campo = 0; app_modo = APP_TIMER; return; }
  if (id == "app_config") { config_abrir(); app_modo = APP_CONFIG; return; }
  if (id == "app_alarma") {
    alarma_campo = 0; alarma_m = 0;
    alarma_h = hora_valida() ? ((int)((ahora_epoch() + utc_offset) / 3600 + 1) % 24) : 7;
    app_modo = APP_ALARMA; return;
  }
  // lo último que se vio de esa app sale al instante; la lista nueva llega por detrás y lo actualiza
  // (las de cancelar siempre se piden frescas: un timer que ya sonó no debe salir)
  auto it = cache_apps.find(id);
  if (it != cache_apps.end() && id != "avisos") { app_titulo = it->second.first; app_items = it->second.second; app_cargando = false; }
  else { app_titulo = id; app_items.clear(); app_cargando = true; }
  app_idx = 1;
  xSemaphoreTake(candado, portMAX_DELAY); app_pedir = id; xSemaphoreGive(candado);
  app_modo = APP_LISTA;
  if (tarea_vol) xTaskNotifyGive(tarea_vol);
}
static void clic_app() {                                 // clic estando dentro de una app
  Serial.printf("[perilla] clic adentro idx=%d\n", (int)app_idx);
  app_hasta = millis() + 30000;
  if (app_modo == APP_CONFIG) { if (config_clic()) salir_app(); return; }
  if (app_modo == APP_LISTA) {
    if (app_idx == 0 || app_cargando) { if (app_idx == 0) salir_app(); return; }
    if (app_origen == "avisos") {                       // cancelar pide un segundo clic (que no se borre por error)
      if (app_items.empty() || app_items[0].startsWith("No tienes")) return;
      if (confirmar_idx != app_idx || millis() > confirmar_hasta) { confirmar_idx = app_idx; confirmar_hasta = millis() + 4000; return; }
      confirmar_idx = -1;
    }
    if (app_origen.startsWith("musica")) {              // controles de la música: te quedas en la lista
      String it = app_idx - 1 < (int)app_items.size() ? app_items[app_idx - 1] : String("");
      if (it.startsWith("Volumen")) {                    // volumen de la PC: de regreso a la carátula, girando
        salir_app();
        modo_vol_pc = true; vol_pc_hasta = millis() + 20000;
        xSemaphoreTake(candado, portMAX_DELAY); vol_pc_delta = 0; vol_pc_pct = -1; xSemaphoreGive(candado);
        if (tarea_vol) xTaskNotifyGive(tarea_vol);
        return;
      }
      xSemaphoreTake(candado, portMAX_DELAY);
      rapido_pendiente = String("{\"tipo\":\"elegir\",\"app\":\"") + app_origen + "\",\"i\":" + (app_idx - 1) + "}";
      xSemaphoreGive(candado);
      if (tarea_vol) xTaskNotifyGive(tarea_vol);
      poner_ojos("feliz");                               // que se note que sí lo hizo
      return;
    }
    // elegiste un renglón: Ónix enseña su detalle en la pantalla (y te lo dice); al cerrarlo regresas a la carátula
    xSemaphoreTake(candado, portMAX_DELAY);
    rapido_pendiente = String("{\"tipo\":\"elegir\",\"app\":\"") + app_origen + "\",\"i\":" + (app_idx - 1) + "}";
    xSemaphoreGive(candado);
    if (tarea_vol) xTaskNotifyGive(tarea_vol);
    regresar_lista = app_origen; regresar_idx = app_idx; regresar_hasta = millis() + 180000;
    salir_app();
    avisar("Abriendo", 1500, -1);                          // el detalle tarda un segundo en llegar de Ónix
    return;
  }
  if (app_modo == APP_TIMER) {
    if (timer_min < 0) { salir_app(); return; }
    if (timer_campo == 0) { timer_campo = 1; return; }    // de minutos a segundos
    if (timer_min > 0 || timer_seg > 0) {
      xSemaphoreTake(candado, portMAX_DELAY);
      rapido_pendiente = String("{\"tipo\":\"timer\",\"min\":") + timer_min + ",\"seg\":" + timer_seg + "}";
      xSemaphoreGive(candado);
      if (tarea_vol) xTaskNotifyGive(tarea_vol);
      poner_ojos("feliz", "Timer puesto");
    }
    salir_app(); return;
  }
  if (app_modo == APP_ALARMA) {
    if (alarma_h < 0) { salir_app(); return; }
    if (alarma_campo == 0) { alarma_campo = 1; return; }
    xSemaphoreTake(candado, portMAX_DELAY);
    rapido_pendiente = String("{\"tipo\":\"alarma_nueva\",\"h\":") + alarma_h + ",\"m\":" + alarma_m + "}";
    xSemaphoreGive(candado);
    if (tarea_vol) xTaskNotifyGive(tarea_vol);
    poner_ojos("feliz", "Alarma puesta");
    salir_app();
  }
}
static void dibujar_tarjeta(uint32_t t) {
  { int n = n_tarjetas(); if (idx_tarjeta >= n) { dibujar_nativa(idx_tarjeta - n); return; } }
  String dig;
  bool lista = false;
  xSemaphoreTake(candado, portMAX_DELAY);
  if (idx_tarjeta < (int)tarjetas.size()) {
    Tarjeta &k = tarjetas[idx_tarjeta];
    dig = k.dig;
    if (tarjeta_lista == k.url) lista = true;
    else if (img_fb && k.j.p && jpeg.openRAM(k.j.p, k.j.n, jpeg_dibuja)) {
      memset(img_fb, 0, LCD_W * LCD_H * 2);
      jpeg.setPixelType(RGB565_LITTLE_ENDIAN);
      jpeg.decode(0, 0, 0);
      jpeg.close();
      tarjeta_lista = k.url;
      pagina_lista = -1;                                   // img_fb ya no tiene la página de la otra pantalla
      lista = true;
    }
  }
  xSemaphoreGive(candado);
  if (lista) lienzo->draw16bitRGBBitmap(0, 0, img_fb, LCD_W, LCD_H);
  else lienzo->fillScreen(NEGRO);
  // el número centrado por lo que se ve (sin lo que baja de la base el 0 o el 8), igual que lo mide pin_pantallas.py
  const int base = (int)roundf(LCD_H / 2.0f + (DIG_GRANDE.alto - DIG_GRANDE.abajo) / 2.0f);
  char b[12];
  if (dig == "hora") {
    if (hora_valida()) {
      // un reloj: la orilla lleva los minutos de esta hora y un punto va donde iría la manecilla de las horas
      // (encima de los 12 puntitos apagados que trae el fondo)
      time_t tl = (time_t)(ahora_epoch() + utc_offset); struct tm tm; gmtime_r(&tl, &tm);
      orilla((tm.tm_min * 60 + tm.tm_sec) / 3600.0f, TINTA);
      const float u = LCD_W / 240.0f, a = ((tm.tm_hour % 12) + tm.tm_min / 60.0f) / 12.0f * 2 * PI, r = LCD_W / 2.0f - 20 * u;
      circulo_suave(LCD_W / 2.0f - 0.5f + r * sinf(a), LCD_H / 2.0f - 0.5f - r * cosf(a), 2.6f * u, TINTA);
      digitos(DIG_GRANDE, hora_local().c_str(), LCD_W / 2, base, TINTA);
    }
  } else if (dig == "cuenta" && cuenta.total) {
    dibujar_cuenta(t, cuenta.total, cuenta.fin);
  } else if (dig == "grab") {
    uint32_t desde = grab_desde_local ? grab_desde_local : grabando_desde;
    if (desde) { mmss(b, (t - desde) / 1000); digitos(DIG_GRANDE, b, LCD_W / 2, base, TINTA); }
  }
}
// encima de lo que sea: el volumen (anillo y número) y en qué carátula vas (rayita a la derecha)
static void dibujar_encima(uint32_t t) {
  if (modo_vol_pc) {                                    // volumen de la PC: anillo siempre visible mientras está activo
    int pct = vol_pc_pct;
#if LCD_OLED
    // en la OLED: abajo, encima de la carátula, "Volumen 45%" y la barrita (antes el número quedaba fuera)
    lienzo->fillRect(0, 150, LCD_W, 34, NEGRO);
    linea(pct >= 0 ? "Volumen " + String(pct) + "%" : String("Volumen --"), 168, u8g2_font_helvB14_tf, TINTA);
    if (pct >= 0) dibujar_anillo(pct / 100.0f, TINTA);
    return;
#endif
    orilla(pct >= 0 ? pct / 100.0f : 0, TINTA);
    char b[8]; if (pct >= 0) sprintf(b, "%d", pct); else strcpy(b, "--");
    int base = (int)(LCD_H * 0.87f);
    lienzo->fillCircle(LCD_W / 2, base - DIG_CHICO.alto / 2, DIG_CHICO.alto * 1.5f, NEGRO);
    if (pct >= 0) digitos(DIG_CHICO, b, LCD_W / 2, base, TINTA); else linea("--", base, F_MONO, TENUE);
    return;
  }
  if (t < vol_hasta) {
#if LCD_OLED
    lienzo->fillRect(0, 150, LCD_W, 34, NEGRO);
    linea("Volumen " + String((int)roundf(volumen * 100.0f / VOL_MAX)) + "%", 168, u8g2_font_helvB14_tf, TINTA);
    dibujar_anillo(volumen / (float)VOL_MAX, TINTA);
    return;
#endif
    orilla(volumen / (float)VOL_MAX, TINTA);
    char b[6]; sprintf(b, "%d", (int)roundf(volumen * 100.0f / VOL_MAX));
    int base = (int)(LCD_H * 0.87f);
    lienzo->fillCircle(LCD_W / 2, base - DIG_CHICO.alto / 2, DIG_CHICO.alto * 1.5f, NEGRO);
    digitos(DIG_CHICO, b, LCD_W / 2, base, TINTA);
    return;
  }
}
// avisos de un momento abajo de la pantalla («Marcado 12:34», «Quita el mute para grabar»...), con barrita opcional
static String aviso_txt;
static uint32_t aviso_hasta = 0;
static float aviso_barra = -1;
static void avisar(const String &txt, uint32_t ms, float barra = -1) { aviso_txt = txt; aviso_hasta = millis() + ms; aviso_barra = barra; }
static void dibujar_aviso(uint32_t t) {
  if (t >= aviso_hasta || !aviso_txt.length()) return;
#if LCD_OLED
  lienzo->fillRect(0, 150, LCD_W, 34, NEGRO);
  linea(aviso_txt, 168, u8g2_font_helvB14_tf, TINTA);
  if (aviso_barra >= 0) lienzo->fillRect(LCD_W / 2 - 40, 176, (int)(80 * constrain(aviso_barra, 0.0f, 1.0f)) & ~1, 4, TINTA);
#else
  // el renglón de estado, en Plex Mono, abajo de los ojos: tapa lo que hubiera ahí (el clima, la pila) un momento.
  // Sin cajita: si es largo toma dos renglones
  const int y0 = (int)(LCD_H * 0.665f);
  lienzo->fillRect(0, y0, LCD_W, LCD_H - y0, NEGRO);
  const int centro = (int)(LCD_H * 0.77f);
  int n = parrafo(aviso_txt, centro, LT_MONO, TINTA, 2, 17, true, 26);
  if (aviso_barra >= 0) {                                  // la barrita de avance
    const int yb = centro + n * 9 + 5;
    rect_suave(LCD_W / 2 - 36, yb, 72, 2, 1, LINEA);
    rect_suave(LCD_W / 2 - 36, yb, fmaxf(2, 72 * constrain(aviso_barra, 0.0f, 1.0f)), 2, 1, AMBAR);
  }
#endif
}
// el puntito del botón de grabar: prendido mientras graba; parpadea al marcar (2) o si hay mute (1).
// En el prototipo es el LED RGB de la placa; en la M6.9 irá en su propio pin.
static int led_veces = 0;
static uint32_t led_desde = 0;
static void led_parpadeo(int n) { led_veces = n; led_desde = millis(); }
static bool es_noche();
static void led_actualizar(uint32_t t) {
#if defined(PIN_LED_RGB)
  bool prendido = grabando_largo;
  if (led_veces) {
    int fase = (t - led_desde) / 150;
    if (fase >= led_veces * 2) led_veces = 0;
    else prendido = grabando_largo ^ (fase % 2 == 0);
  }
  static int antes = -1;
  int k = prendido ? (es_noche() ? 6 : 40) : 0;
  if (k != antes) { antes = k; rgbLedWrite(PIN_LED_RGB, k, k * 70 / 255, k * 60 / 255); }   // rojo cálido: grabando
#else
  (void)t;
#endif
}
static void marcar_grab() {                              // un toque al botón mientras graba: marca este momento
  uint32_t seg = (millis() - grab_desde_local) / 1000;
  char b[12]; mmss(b, seg);
  avisar(String("Marcado ") + b, 1200);
  led_parpadeo(2);
  encolar_evento(String("{\"tipo\":\"grabacion\",\"accion\":\"marcar\",\"de\":\"boton\",\"seg\":") + seg +
                 ",\"t\":" + (hora_valida() ? (long)ahora_epoch() : 0L) + "}");
}
static bool es_noche() {                                       // con la hora del Pin (sirve aunque la PC esté apagada)
  if (!esfera.noche_activa) return false;
  if (!hora_valida()) return esfera.noche;
  time_t tt = (time_t)(ahora_epoch() + utc_offset);
  struct tm tm; gmtime_r(&tt, &tm);
  int h = tm.tm_hour, a = esfera.noche_desde, b = esfera.noche_hasta;
  return a > b ? (h >= a || h < b) : (h >= a && h < b);
}
static void poner_brillo(uint8_t nivel) {
  static int antes = -1;
  if (nivel == antes) return;
  antes = nivel;
#if defined(PLACA_M69)
  panel->brillo(nivel);
#elif LCD_OLED
  oled->contraste(nivel);
#else
  if (LCD_BL >= 0) analogWrite(LCD_BL, nivel);
#endif
}

// ------------------------------------------------------------------ red (núcleo 0)
static int evento(const String &cuerpo);
static void mandar_eventos();
static void enviar_voz() {
  HTTPClient h; h.setTimeout(30000);
  h.begin(base() + "/pin/voz"); autorizar(h, "POST", "/pin/voz", (const uint8_t *)buf_voz, muestras * 2);
  h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
  h.addHeader("X-Onix-Viendo", viendo_al_hablar);                     // lo que tenías enfrente al hablar
  h.addHeader("Content-Type", "application/octet-stream");
  int c = h.POST((uint8_t *)buf_voz, muestras * 2);
  Serial.printf("voz enviada (%u muestras): %d %s\n", (unsigned)muestras, c, c > 0 ? h.getString().c_str() : "");
  h.end();
  mandar_audio = false;
  if (c != 200) poner_ojos("triste", "Sin conexión con Ónix");
}
static void enviar_libre() {                             // manos libres: Ónix solo hace caso si empieza con «Ónix»
  HTTPClient h; h.setTimeout(30000);
  h.begin(base() + "/pin/voz"); autorizar(h, "POST", "/pin/voz", (const uint8_t *)buf_libre, muestras_libre * 2);
  h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
  h.addHeader("X-Onix-Viendo", viendo_libre);
  h.addHeader("X-Onix-Despertar", "1");
  h.addHeader("Content-Type", "application/octet-stream");
  int c = h.POST((uint8_t *)buf_libre, muestras_libre * 2);
  Serial.printf("manos libres (%u muestras): %d\n", (unsigned)muestras_libre, c);
  h.end();
  libre_listo = false;
}
// manda el volumen de la PC aparte de la tarea de red (esa se queda esperando hasta 20 s a Ónix)
static void tarea_volumen_pc(void *) {
  for (;;) {
    ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(1000));
    if (modo_conectar || WiFi.status() != WL_CONNECTED) continue;
    mandar_eventos();
    String pedir, rapido;
    // primero lo que estás viendo (la lista de la app, el clic): antes esperaba a que se mandara un audio
    xSemaphoreTake(candado, portMAX_DELAY); pedir = app_pedir; app_pedir = ""; rapido = rapido_pendiente; rapido_pendiente = ""; xSemaphoreGive(candado);
    if (rapido.length()) evento(rapido);
    if (pedir.length()) {                                 // la lista de la carátula en la que diste clic
      HTTPClient h; h.setTimeout(5000);
      h.begin(base() + "/pin/app?id=" + pedir); autorizar(h, "GET", "/pin/app?id=" + pedir, SHA_VACIO);
      h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
      std::vector<String> items; String titulo = pedir;
      if (h.GET() == 200) {
        JsonDocument r;
        if (!deserializeJson(r, h.getString())) {
          titulo = String((const char *)(r["titulo"] | pedir.c_str()));
          for (JsonVariantConst x : r["items"].as<JsonArrayConst>()) items.push_back(String((const char *)(x | "")));
        }
      }
      h.end();
      bool ok = !items.empty();
      if (!ok) items.push_back("Sin conexión con Ónix");
      if (ok) cache_apps[pedir] = std::make_pair(titulo, items);
      if (app_modo == APP_LISTA && app_origen == pedir && (ok || app_cargando)) {   // sigues en esa app
        bool era_cargando = app_cargando;
        app_titulo = titulo; app_items = items; app_cargando = false;
        app_idx = era_cargando ? 1 : constrain(app_idx, 0, (int)items.size());
      }
    }
    if (mandar_audio) { enviar_voz(); continue; }
    if (libre_listo) { enviar_libre(); continue; }
    if (!en_pausa() && base().length() && subir_grabaciones()) { xTaskNotifyGive(xTaskGetCurrentTaskHandle()); continue; }   // y sigue con el que falte
    if (!modo_vol_pc) continue;
    xSemaphoreTake(candado, portMAX_DELAY); int d = vol_pc_delta; vol_pc_delta = 0; xSemaphoreGive(candado);
    if (!d && vol_pc_pct >= 0) continue;
    HTTPClient h; h.setTimeout(3000);
    String cv = String("{\"tipo\":\"volumen_pc\",\"delta\":") + d + "}";
    h.begin(base() + "/pin/evento"); autorizar(h, "POST", "/pin/evento", cv);
    h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI())); h.addHeader("Content-Type", "application/json");
    int c = h.POST(cv);
    if (c == 200) { JsonDocument r; if (!deserializeJson(r, h.getString())) vol_pc_pct = r["pct"] | vol_pc_pct; }
    h.end();
  }
}
static int evento(const String &cuerpo) {
  HTTPClient h; h.setTimeout(6000);
  h.begin(base() + "/pin/evento"); autorizar(h, "POST", "/pin/evento", cuerpo);
  h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
  h.addHeader("Content-Type", "application/json"); int c = h.POST(cuerpo); h.end();
  return c;
}
static void encolar_evento(const String &e) {
  xSemaphoreTake(candado, portMAX_DELAY);
  if (eventos_cola.size() < 40) eventos_cola.push_back(e);
  xSemaphoreGive(candado);
  if (tarea_vol) xTaskNotifyGive(tarea_vol);
}
static void mandar_eventos() {                           // en orden; si uno no llega, se reintenta a la siguiente vuelta
  for (int k = 0; k < 10; k++) {
    xSemaphoreTake(candado, portMAX_DELAY);
    String e = eventos_cola.empty() ? String("") : eventos_cola.front();
    xSemaphoreGive(candado);
    if (!e.length() || evento(e) != 200) return;
    xSemaphoreTake(candado, portMAX_DELAY);
    if (!eventos_cola.empty() && eventos_cola.front() == e) eventos_cola.erase(eventos_cola.begin());
    xSemaphoreGive(candado);
  }
}

static void leer_pantalla(JsonVariantConst p) {
  if (p.isNull()) {                                       // Ónix ya no quiere enseñar nada
    xSemaphoreTake(candado, portMAX_DELAY); pant.id = ""; xSemaphoreGive(candado);
    return;
  }
  String id = p["id"] | "";
  int segundos = p["segundos"] | 30;
  std::vector<Jpg> viejas;
  xSemaphoreTake(candado, portMAX_DELAY);
  bool nueva = id != pant.id;
  if (nueva) {
    viejas = pant.jpgs;
    pant = Pantalla();
    pant.id = id;
    pant.tipo = String(p["tipo"] | "texto");
    pant.titulo = String(p["titulo"] | "");
    pant.texto = String(p["texto"] | "");
    pant.valor = String(p["valor"] | "");
    pant.etiqueta = String(p["etiqueta"] | "");
    pant.imagen = String(p["imagen"] | "");
    for (JsonVariantConst x : p["items"].as<JsonArrayConst>()) pant.items.push_back(String(x.as<const char *>()));
    for (JsonVariantConst x : p["paginas"].as<JsonArrayConst>()) pant.urls.push_back(String(x.as<const char *>()));
    pant.desde = millis();
    pagina = 0;
    pagina_lista = -1;
    img_lista = false;
    push_nuevo = true;
  }
  pant.hasta = millis() + (uint32_t)max(1, segundos) * 1000;
  if (!p["cuenta"].isNull()) {                            // se corrige con cada consulta (por si el reloj se fue)
    pant.total = p["cuenta"]["total"] | 0;
    pant.fin = millis() + (uint32_t)((float)(p["cuenta"]["quedan"] | 0.0f) * 1000);
  }
  String img = pant.imagen;
  std::vector<String> urls = pant.urls;
  xSemaphoreGive(candado);
  for (Jpg &j : viejas) free(j.p);
  if (!nueva) return;
  if (urls.size()) {                                       // las páginas que dibujó Ónix (máximo 8)
    std::vector<Jpg> bajadas;
    for (size_t i = 0; i < urls.size() && i < 8; i++) {
      bajadas.push_back(bajar(urls[i]));
      if (i == 0) {                                        // la primera en cuanto llega, las demás después
        xSemaphoreTake(candado, portMAX_DELAY);
        if (pant.id == id) { pant.jpgs = bajadas; bajadas.clear(); }
        xSemaphoreGive(candado);
        if (bajadas.size()) { for (Jpg &j : bajadas) free(j.p); return; }
      }
    }
    xSemaphoreTake(candado, portMAX_DELAY);
    bool sigue = pant.id == id;
    if (sigue) for (Jpg &j : bajadas) pant.jpgs.push_back(j);
    xSemaphoreGive(candado);
    if (!sigue) for (Jpg &j : bajadas) free(j.p);
    return;
  }
  if (img.length()) bajar_imagen(img);
}

// las carátulas que mandó Ónix: se bajan solo las que cambiaron (la url cambia cuando cambia lo que enseña)
static void leer_tarjetas(JsonVariantConst lista) {
  if (lista.isNull()) return;
  std::vector<Tarjeta> nuevas;
  for (JsonVariantConst x : lista.as<JsonArrayConst>()) {
    Tarjeta k; k.id = String(x["id"] | ""); k.url = String(x["url"] | ""); k.dig = String(x["dig"] | "");
    if (k.id.length() && k.url.length()) nuevas.push_back(k);
  }
  // reusar las que ya están
  xSemaphoreTake(candado, portMAX_DELAY);
  String antes_id = en_tarjeta && idx_tarjeta < (int)tarjetas.size() ? tarjetas[idx_tarjeta].id : "";
  for (Tarjeta &n : nuevas)
    for (Tarjeta &v : tarjetas)
      if (v.url == n.url && v.j.p) { n.j = v.j; v.j = Jpg(); break; }
  xSemaphoreGive(candado);
  for (Tarjeta &n : nuevas) if (!n.j.p) n.j = bajar(n.url);       // fuera del candado: puede tardar
  xSemaphoreTake(candado, portMAX_DELAY);
  for (Tarjeta &v : tarjetas) if (v.j.p) free(v.j.p);             // las que ya no vienen (las demás pasaron a "nuevas")
  tarjetas = nuevas;
  // que la que estabas viendo siga enfrente aunque cambie el orden (o se quite)
  if (en_tarjeta) {
    int i = -1;
    for (size_t k = 0; k < tarjetas.size(); k++) if (tarjetas[k].id == antes_id) i = k;
    if (i >= 0) idx_tarjeta = i; else if (idx_tarjeta >= (int)tarjetas.size()) { en_tarjeta = false; idx_tarjeta = 0; }
  }
  tarjeta_lista = "";
  xSemaphoreGive(candado);
}

// con tu PC en tu Wi-Fi: le pide lo del túnel. Tu PC solo se lo da a la llave con que el Pin se vinculó (con su
// código); con otra llave dice «sin_alta» y hay que conectarlo otra vez desde la app. Solo «quitado» (lo quitaste a
// propósito o dijiste que no era tu Pin) borra lo del túnel; «pendiente» o «reintenta» (tu nube todavía no lo tiene,
// p. ej. porque se reinstaló) no: el Pin se queda con su llave y pregunta otra vez, cada vez más espaciado.
// Regresa en cuántos ms volver a preguntar.
static uint32_t pedir_nube_a_tu_pc() {
  const uint32_t MINUTO = 60000, MEDIA_HORA = 30UL * 60 * 1000, SEIS_HORAS = 6UL * 3600 * 1000;
  static uint8_t pendientes = 0;                         // cuántas veces seguidas dijo «pendiente»: 1, 2, 4… 32 min
  if (en_nube || !g_token.length() || !tunel_llaves()) return MEDIA_HORA;
  String b = base();
  if (!b.length()) return MINUTO;
  JsonDocument q;
  q["id"] = pin_id; q["wg_pub"] = wg_pub();               // solo la pública
  String cuerpo; serializeJson(q, cuerpo);
  HTTPClient h; h.setTimeout(12000);
  h.begin(b + "/pin/nube");
  autorizar(h, "POST", "/pin/nube", cuerpo); h.addHeader("Content-Type", "application/json");
  int c = h.POST(cuerpo);
  String r = c == 200 ? h.getString() : String("");
  h.end();
  if (c != 200) return 5 * MINUTO;
  JsonDocument d;
  if (deserializeJson(d, r)) return 5 * MINUTO;
  TunelCfg cfg;
  if ((d["ok"] | false) && tunel_de_json(d["nube"], cfg, true)) { tunel_guardar(cfg); pendientes = 0; return MEDIA_HORA; }
  if ((d["pendiente"] | false) || (d["reintenta"] | false)) {
    uint32_t espera = MINUTO << (pendientes < 5 ? pendientes : 5);
    if (pendientes < 5) pendientes++;
    Serial.printf("Túnel: tu PC todavía lo está dando de alta en tu nube; pregunto otra vez en %lu min\n",
                  (unsigned long)(espera / MINUTO));
    return espera;
  }
  if (d["quitado"] | false) { tunel_olvidar(); Serial.println("Túnel: me quitaron de tu nube; conéctame otra vez desde la app"); return SEIS_HORAS; }
  if (d["sin_alta"] | false) { Serial.println("Túnel: conéctame otra vez desde la app para tener túnel"); return SEIS_HORAS; }
  if (d["apagado"] | false) Serial.println("Túnel: en Ajustes de Ónix la nube del Pin está apagada");
  return MEDIA_HORA;
}
static void entrar_a_la_nube(const char *por_que) {
  tunel_activo = true; en_nube = true; ultimo_intento_pc = millis();
  pausa_hasta = 0;                                       // otro servidor: sus intentos malos cuentan aparte
  tunel_marcar_mal(false);
  Serial.println(por_que);
}
static void salir_de_la_nube(const char *por_que) {
  en_nube = false;
  pausa_hasta = 0;
  if (tunel_activo) tunel_bajar();                       // con tu PC no hace falta (y el túnel gasta pila)
  Serial.println(por_que);
}

// baja el firmware nuevo de tu PC, revisa que su SHA-256 sea el que tu PC dijo y que venga firmado (firma.h), y lo deja listo para el siguiente
// arranque. Si algo falla, el Pin sigue con el que tenía (el nuevo se escribe en la otra mitad de la memoria).
static void actualizar_firmware(const OtaPedido &p) {
  if (p.n <= 0 || p.sha.length() != 64) return;
  {                                                      // ¿es el mismo que ya traigo? entonces no se vuelve a instalar
    uint8_t act[32]; char hex_act[65] = "";
    if (esp_partition_get_sha256(esp_ota_get_running_partition(), act) == ESP_OK) {
      for (int i = 0; i < 32; i++) sprintf(hex_act + 2 * i, "%02x", act[i]);
      if (p.sha.equalsIgnoreCase(hex_act)) { Serial.println("Firmware: ya traigo ese, no lo instalo otra vez"); return; }
    }
  }
  if (FIRMA_PIN && p.firma.length() != 128) {            // sin firma ni se baja
    Serial.println("Firmware: el pedido no trae firma, no lo instalo");
    ota_pct = -1; ota_msg = "Sin firma. Sigue el de antes"; actualizando = true;
    vTaskDelay(pdMS_TO_TICKS(3500)); actualizando = false;
    return;
  }
  Serial.printf("Actualizando el firmware (%d bytes)\n", p.n);
  ota_pct = 0; ota_msg = "Bajando la versión nueva"; actualizando = true;
  HTTPClient h; h.setTimeout(20000);
  h.begin(base() + "/pin/firmware.bin?id=" + p.id);
  autorizar(h, "GET", "/pin/firmware.bin?id=" + p.id, SHA_VACIO);
  int c = h.GET();
  bool ok = false;
  if (c == 200 && h.getSize() == p.n && Update.begin(p.n)) {
    WiFiClient *s = h.getStreamPtr();
    mbedtls_sha256_context ctx; mbedtls_sha256_init(&ctx); mbedtls_sha256_starts(&ctx, 0);
    static uint8_t buf[4096];
    int lleva = 0; uint32_t ultimo = millis();
    while (lleva < p.n && millis() - ultimo < 15000) {
      int hay = s->available();
      if (hay <= 0) { if (!h.connected()) break; vTaskDelay(pdMS_TO_TICKS(5)); continue; }
      int k = s->readBytes(buf, min(hay, (int)sizeof(buf)));
      if (k <= 0) continue;
      mbedtls_sha256_update(&ctx, buf, k);
      if (Update.write(buf, k) != (size_t)k) break;
      lleva += k; ultimo = millis();
      ota_pct = (int)((int64_t)lleva * 100 / p.n);
    }
    uint8_t dig[32]; mbedtls_sha256_finish(&ctx, dig); mbedtls_sha256_free(&ctx);
    char hex[65]; for (int i = 0; i < 32; i++) sprintf(hex + 2 * i, "%02x", dig[i]);
    bool firmado = lleva == p.n && p.sha.equalsIgnoreCase(hex) && firma_valida(p.firma, p.n, hex);
    if (firmado && Update.end(true)) ok = true;     // la partición nueva solo se marca para arrancar si la firma vale
    else {
      Serial.printf("Firmware: bajé %d de %d, sha %s, firma %s\n", lleva, p.n, hex, firmado ? "ok" : "NO VALE");
      Update.abort();
    }
  } else Serial.printf("Firmware: HTTP %d, tamaño %d (esperaba %d)\n", c, h.getSize(), p.n);
  h.end();
  if (ok) {
    ota_pct = 100; ota_msg = "Listo, reiniciando";
    Serial.println("Firmware nuevo listo, reiniciando");
    vTaskDelay(pdMS_TO_TICKS(1500));
    ESP.restart();
  }
  ota_pct = -1; ota_msg = "No se pudo. Sigue el de antes";
  vTaskDelay(pdMS_TO_TICKS(3500));
  actualizando = false;
}

static void tarea_red(void *) {
  int fallos = 0, rechazos = 0, pausas = 0;
  uint32_t sin_red_desde = 0, ult_busqueda = 0, ult_udp = 0, pc_no_antes = 0, ult_sondeo = 0;
  uint32_t pedir_nube_en = 0;                            // cuándo pedirle a tu PC lo del túnel (0: en cuanto se pueda)
  const uint32_t MEDIA_HORA = 30UL * 60 * 1000;
  for (;;) {
    if (modo_conectar) { vTaskDelay(pdMS_TO_TICKS(500)); continue; }
    if (ota_pedido.id.length() && WiFi.status() == WL_CONNECTED) {
      OtaPedido p;
      xSemaphoreTake(candado, portMAX_DELAY); p = ota_pedido; ota_pedido = OtaPedido(); xSemaphoreGive(candado);
      actualizar_firmware(p);
      continue;
    }
    if (WiFi.status() != WL_CONNECTED) {
      poner_ojos("dormido");
      if (!sin_red_desde) sin_red_desde = millis();
      if (redes.size() > 1 && millis() - sin_red_desde > 20000) { conectar_wifi(10000, nullptr); sin_red_desde = millis(); }
      else WiFi.reconnect();
      vTaskDelay(pdMS_TO_TICKS(3000));
      continue;
    }
    sin_red_desde = 0;
    if (tunel_cerrar) {                                   // apagaste la nube en Configuración del Pin (o en Ajustes)
      tunel_cerrar = false;
      if (en_nube) salir_de_la_nube("La nube del Pin está apagada: regreso con tu PC");
      tunel_bajar();
    }
    if (en_pausa()) { vTaskDelay(pdMS_TO_TICKS(500)); continue; }   // no me reconoció: espero antes de insistir
    // sin el token de la casa (lo conectaste con tu PC apagada) el Pin solo habla con tu nube, por el túnel
    bool con_pc = g_token.length() > 0;
    // si tu PC no reconoció el token, no se regresa con ella en 30 min (si no, brincaría cada minuto)
    bool puedo_pc = con_pc && (!pc_no_antes || (int32_t)(millis() - pc_no_antes) > 0);
    if (!en_nube && !con_pc) {
      if (!tunel_onix && tunel_permitido && (!ult_sondeo || millis() - ult_sondeo > MEDIA_HORA)) {
        ult_sondeo = millis() | 1;                       // ¿ya prendiste la nube en Ajustes? tu nube lo dice (403 si no)
        tunel_onix = true;
      }
      if (tunel_usable() && tunel_subir(8000)) { pausas = 0; entrar_a_la_nube("Le hablo a tu nube por el túnel cifrado"); }
      else {
        if (tunel_usable()) { tunel_bajar(); tunel_marcar_mal(true); }
        vTaskDelay(pdMS_TO_TICKS(15000));
        continue;
      }
    }
    if (en_nube && puedo_pc && millis() - ultimo_intento_pc > 60000) {    // ¿ya regresó tu PC?
      ultimo_intento_pc = millis();
      if (pc_responde()) { pausas = 0; salir_de_la_nube("Tu PC volvió: regreso con ella"); }
      else if (tunel_activo && (!ult_udp || millis() - ult_udp > 300000)) {   // ¿o está en esta red con otra IP?
        ult_udp = millis();
        IPAddress ip; int p = g_puerto;
        if (descubrir_udp(ip, p)) { guardar_pc(ip.toString(), p, ""); pausas = 0; salir_de_la_nube("Encontré tu PC en esta red: regreso con ella"); }
      }
    }
    // 1) tu voz a Ónix: la manda la tarea rápida (esta se queda esperando hasta 20 s a Ónix y la retrasaba)
    if (subir_grabaciones()) continue;                    // 2) los pedazos de la grabación larga, uno por vuelta
    String ev;                                            // 3) lo que pasó en el Pin (alarma pospuesta / apagada)
    xSemaphoreTake(candado, portMAX_DELAY); ev = evento_pendiente; evento_pendiente = ""; xSemaphoreGive(candado);
    if (ev.length()) evento(ev);
    // antes de quedarse esperando 25 s: ¿de verdad hay alguien en esa dirección? Con tu PC apagada o con otra IP,
    // cada intento tardaba 25 s y se buscaba hasta el tercero (más de un minuto en «conectarse»). Ahora, si no
    // contesta en menos de un segundo, se busca de una vez en la red (UDP, la puerta de enlace, toda la red).
    if (!en_nube && con_pc && !pc_responde()) {
      if (!ult_busqueda || millis() - ult_busqueda > 20000) {
        ult_busqueda = millis() | 1;
        IPAddress ip; int p = g_puerto;
        if (descubrir_pc(ip, p)) {
          if (ip.toString() != host_onix() || p != g_puerto) { guardar_pc(ip.toString(), p, ""); Serial.printf("Tu PC ahora está en %s\n", ip.toString().c_str()); }
          fallos = 0;
          continue;                                       // ya con la dirección buena: a la siguiente vuelta pide el estado
        }
      }
      fallos++;                                           // cuenta como intento fallido, pero sin esperar los 25 s
      if (fallos >= 3) { fallos = 0;
        if (tunel_usable() && tunel_subir(8000)) { pausas = 0; entrar_a_la_nube("Tu PC no contesta: me paso a tu nube por el túnel cifrado"); }
        else if (tunel_usable()) { tunel_bajar(); tunel_marcar_mal(true); }
      }
      vTaskDelay(pdMS_TO_TICKS(1500));
      continue;
    }
    HTTPClient h; h.setTimeout(25000);                   // 3) qué está haciendo Ónix (espera hasta 20 s)
    String ruta_e = "/pin/estado?v=" + String(version_estado);
    h.begin(base() + ruta_e);
    String nonce_e = autorizar(h, "GET", ruta_e, SHA_VACIO);
    h.addHeader("X-Onix-Rssi", String((int)WiFi.RSSI()));
    h.addHeader("X-Onix-Bat", String((int)bat_pct));      // batería (-1: no la sé medir)
    if (bat_cargando) h.addHeader("X-Onix-Carga", "1");
    { static const char *cab[] = {"X-Onix-Firma-R"}; h.collectHeaders(cab, 1); }
    h.addHeader("X-Onix-Pantalla", String(LCD_W));
    h.addHeader("X-Onix-Version", "6");
    h.addHeader("X-Onix-Placa", FW_PLACA);              // para que tu PC le dé el firmware de su placa
    h.addHeader("X-Onix-Compilado", __DATE__ " " __TIME__);   // y sepa si el que tiene es más nuevo
    if (LCD_OLED) h.addHeader("X-Onix-Oled", "1");     // Ónix dibuja las pantallas a la medida de la OLED
    int c = h.GET();
    String cuerpo_e = c == 200 ? h.getString() : String("");
    if (nonce_e.length()) {                              // la pedí firmada: ¿la contestó de verdad mi PC?
      if (c == 200 && respuesta_firmada(nonce_e, cuerpo_e, h.header("X-Onix-Firma-R"))) {
        if (!pc_firma) { pc_firma = true; nvs.putBool("pc_firma", true); Serial.println("Tu PC firma: listo, ya no se manda el token"); }
      } else if (c == 200 && pc_firma) {
        Serial.println("Respuesta sin firma válida: no la hago caso (¿alguien se hace pasar por tu PC?)");
        c = -77;
      } else if (c == 401 && !pc_firma) {
        legado_hasta = (millis() + 10UL * 60 * 1000) | 1;  // un Ónix viejo en tu PC: 10 min como antes
        Serial.println("Tu PC todavía no entiende firmas (actualiza Ónix); por ahora como antes");
      }
    }
    if (c == 200) {
      fallos = 0; rechazos = 0; pausas = 0;
      JsonDocument doc;
      DeserializationError err = deserializeJson(doc, cuerpo_e);
      h.end();
      if (!err) {
        version_estado = doc["v"] | version_estado;
        String o = doc["ojos"] | "", a = doc["audio"] | "";
        if (!grabando && !muteado && o.length()) poner_ojos(o, String(doc["texto"] | ""));
        if (a.length()) { xSemaphoreTake(candado, portMAX_DELAY); audio_pendiente = a; xSemaphoreGive(candado); }
        hora_de_onix(doc["ahora"] | (int64_t)0, doc["offset"] | utc_offset);
        if (!doc["alarmas"].isNull()) {
          String js; serializeJson(doc["alarmas"], js);
          if (js != alarmas_json) { cargar_alarmas(js, true); sincronizar_archivos_alarma(); }
        }
        xSemaphoreTake(candado, portMAX_DELAY); callar_id = String(doc["callar"] | "");
        if (!doc["pc"].isNull()) strlcpy(pc_nombre, doc["pc"] | "", sizeof(pc_nombre));
        pc_visto = millis();
        { String bid = doc["buscar"] | "";                 // «¿dónde está mi Pin?» desde la app: a sonar
          if (bid.length() && bid != buscar_ultimo) { buscar_ultimo = bid; buscar_pendiente = bid; } }
        { String cid = doc["conectar"] | "";               // App › Pin › Conectar a otro Wi-Fi
          if (cid.length() && cid != conectar_ultimo) { conectar_ultimo = cid; conectar_ya = true; } }
        if (!doc["actualizar"].isNull()) {                 // App › Pin › Actualizar
          String oid = doc["actualizar"]["id"] | "";
          if (oid.length() && oid != ota_ultimo) {
            ota_ultimo = oid; ota_pedido.id = oid;
            ota_pedido.sha = String((const char *)(doc["actualizar"]["sha256"] | ""));
            ota_pedido.n = doc["actualizar"]["n"] | 0;
            ota_pedido.firma = String((const char *)(doc["actualizar"]["firma"] | ""));
          }
        }
        xSemaphoreGive(candado);
        if (!doc["grabar"].isNull()) {                     // «graba la clase» que le dijiste desde el Pin
          String oid = doc["grabar"]["id"] | "", acc = doc["grabar"]["accion"] | "";
          if (oid.length() && oid != ultima_orden_grab) {
            ultima_orden_grab = oid;
            xSemaphoreTake(candado, portMAX_DELAY);
            orden_grab = acc; orden_grab_nombre = String(doc["grabar"]["nombre"] | "");
            xSemaphoreGive(candado);
          }
        }
        int g = doc["grabando"] | -1;                       // segundos que lleva Ónix grabando una clase
        grabando_desde = g >= 0 ? ((millis() - (uint32_t)g * 1000) | 1) : 0;
        if (!doc["esfera"].isNull()) {
          JsonVariantConst e = doc["esfera"];
          esfera.volver = max(3, (int)(e["volver"] | 8)); esfera.dormir = e["dormir"] | 60; esfera.hora = e["hora"] | false;
          esfera.noche = e["noche"] | false; esfera.noche_activa = e["noche_activa"] | true;
          esfera.noche_desde = e["noche_desde"] | 23; esfera.noche_hasta = e["noche_hasta"] | 7;
          esfera.clima = !e["clima"].isNull();
          esfera.contesta = String((const char *)(e["contesta"] | "poco"));
          if (esfera.clima) { esfera.clima_t = e["clima"]["t"] | 0; esfera.clima_i = String((const char *)(e["clima"]["i"] | "sol")); }
          esfera.arriba_k = String((const char *)(e["arriba"]["k"] | "")); esfera.arriba_s = String((const char *)(e["arriba"]["s"] | ""));
          esfera.abajo_k = String((const char *)(e["abajo"]["k"] | "")); esfera.abajo_s = String((const char *)(e["abajo"]["s"] | ""));
          esfera.aro_k = String((const char *)(e["aro"]["k"] | "")); esfera.aro_f = e["aro"]["f"] | 0.0f;
          {
            // lo que cambias en la app (tu carátula, los ojos y su color) le gana a lo que pusiste antes en
            // Configuración del Pin, pero solo cuando cambia en la app: si luego lo cambias en el Pin, se queda así
            static String cara_antes = "?";
            String cara = esfera.arriba_k + "|" + esfera.abajo_k;
            if (cara_antes != "?" && cara != cara_antes) { aj.hora = -1; aj.clima = -1; guardar_ajustes(); }
            cara_antes = cara;
            int vo = e["ojos"] | -1, vc = e["color"] | -1;
            bool cambio = false;
            if (vo >= 0 && vo != nvs.getInt("srv_ojos", -1)) { nvs.putInt("srv_ojos", vo); aj.ojos = constrain(vo, 0, N_OJOS - 1); cambio = true; }
            // La app numera los colores Lavanda 0 … Blanco 5; aquí el 0 es hueso (blanco) y el 5 lavanda desde la 0.9.0.
            // Sin traducirlo, escoger morado en la app ponía los ojos blancos y escoger blanco los ponía morados.
            // (la llave nueva «srv_color2» hace que el color de la app se vuelva a aplicar una vez, ya traducido)
            if (vc >= 0 && vc != nvs.getInt("srv_color2", -1)) {
              nvs.putInt("srv_color2", vc);
              aj.color = constrain(vc == 0 ? 5 : vc == 5 ? 0 : vc, 0, N_COLORES - 1); cambio = true;
            }
            if (cambio) guardar_ajustes();
          }
          aplicar_ajustes();                              // lo que cambiaste en el Pin manda
        }
        if (doc["cuenta"].isNull()) { xSemaphoreTake(candado, portMAX_DELAY); cuenta = Cuenta(); xSemaphoreGive(candado); }
        else {
          String cid = doc["cuenta"]["id"] | "";
          xSemaphoreTake(candado, portMAX_DELAY);
          if (cid != cuenta.id && cid.length()) saltar_a = "timer";       // timer nuevo: enséñalo
          cuenta.id = cid; cuenta.total = doc["cuenta"]["total"] | 0;
          cuenta.fin = millis() + (uint32_t)((float)(doc["cuenta"]["quedan"] | 0.0f) * 1000);
          xSemaphoreGive(candado);
        }
        leer_pantalla(doc["pantalla"]);
        leer_tarjetas(doc["tarjetas"]);
        if (!doc["nube"].isNull()) tunel_poner_onix(doc["nube"] | true);   // Ajustes › Pin › usar la nube
        // ¿tu nube cambió de IP o de llave? Ónix dice dónde está ahorita (público); si no es lo guardado, se pide otra vez
        String ep = doc["nube_ep"] | "", srv = doc["nube_srv"] | "";
        if (ep.length() && tunel_cfg_lista()) {
          TunelCfg t = tunel_copia();
          if ((ep != t.host + ":" + String(t.puerto) || (srv.length() && !t.server_pub.startsWith(srv))) && !tunel_mal) {
            tunel_marcar_mal(true);
            pedir_nube_en = 0;
            Serial.println("Túnel: tu nube cambió de lugar; le pido lo nuevo a tu PC");
          }
        }
      }
      // con tu PC: si al Pin le falta lo del túnel (o ya no sirve), se lo pide (cada vez menos seguido si no hay)
      if (!en_nube && con_pc && TUNEL_NUBE && tunel_permitido && tunel_onix && (!tunel_cfg_lista() || tunel_mal)
          && (!pedir_nube_en || (int32_t)(millis() - pedir_nube_en) > 0)) {
        pedir_nube_en = (millis() + pedir_nube_a_tu_pc()) | 1;
      }
      continue;
    }
    h.end();
    if (c == 401 || c == 429) {                         // no reconoce la llave o ya me bloqueó: esperar, cada vez más
      pausas = min(pausas + 1, 6);
      uint32_t espera = min(15UL * 60 * 1000, 20000UL << (pausas - 1));   // 20 s, 40 s, 80 s… hasta 15 min
      pausa_hasta = (millis() + espera) | 1;
      Serial.printf("Ónix no me reconoció (%d): espero %u s antes de volver a intentar\n", c, (unsigned)(espera / 1000));
      if (!en_nube) rechazos++;                         // tu PC no reconoce el token (¿lo cambiaste?)
      else if (tunel_activo) tunel_marcar_mal(true);    // ¿te quitaron de la nube? al volver a casa, se pide otra vez
    }
    if (c == 403 && en_nube) { tunel_poner_onix(false); tunel_cerrar = true; }   // la apagaste en Ajustes
    if (++fallos >= 3) {                                // tres veces sin respuesta
      fallos = 0;
      if (!en_nube) {
        bool pc_ok = pc_responde();
        if (!pc_ok && (!ult_busqueda || millis() - ult_busqueda > 300000)) {
          ult_busqueda = millis();                       // ¿tu PC cambió de IP? (el router le da otra) se busca otra vez
          IPAddress ip; int p = g_puerto;
          if (descubrir_pc(ip, p) && (ip.toString() != host_onix() || p != g_puerto)) {
            guardar_pc(ip.toString(), p, "");
            Serial.printf("Tu PC ahora está en %s\n", ip.toString().c_str());
            continue;
          }
        }
        if (!pc_ok && !tunel_onix && tunel_permitido && tunel_cfg_lista()
            && (!ult_sondeo || millis() - ult_sondeo > MEDIA_HORA)) {
          ult_sondeo = millis() | 1;                     // ¿ya prendiste la nube en Ajustes? tu nube lo dice (403 si no)
          tunel_onix = true;
        }
        if (!pc_ok || rechazos >= 3) {
          if (tunel_usable() && tunel_subir(8000)) {     // el túnel cifrado a tu nube
            if (rechazos >= 3) pc_no_antes = (millis() + MEDIA_HORA) | 1;
            rechazos = 0; pausas = 0;
            entrar_a_la_nube("Tu PC no contesta: me paso a tu nube por el túnel cifrado");
          } else if (tunel_usable()) {
            tunel_bajar(); tunel_marcar_mal(true);
            Serial.println("Túnel: tu nube no contestó el saludo");
          }
        }
      } else if (puedo_pc && pc_responde()) {
        pausas = 0;
        salir_de_la_nube("La nube no contesta y tu PC sí: regreso con ella");
      } else if (tunel_activo && !tunel_arriba()) {
        if (tunel_subir(5000)) Serial.println("Túnel: de vuelta con tu nube");
      }
    }
    vTaskDelay(pdMS_TO_TICKS(1500));
  }
}

// ------------------------------------------------------------------ arranque
void setup() {
  Serial.begin(115200);
  {
    bool tls_psram = mbedtls_platform_set_calloc_free && mbedtls_platform_set_calloc_free(tls_calloc, tls_free) == 0;
    Serial.printf("HTTPS en PSRAM: %s (PSRAM libre %u KB, RAM interna libre %u KB)\n", tls_psram ? "si" : "NO",
                  (unsigned)(heap_caps_get_free_size(MALLOC_CAP_SPIRAM) / 1024), (unsigned)(heap_caps_get_free_size(MALLOC_CAP_INTERNAL) / 1024));
  }
  candado = xSemaphoreCreateMutex();
  buf_voz = (int16_t *)ps_malloc(MAX_MUESTRAS * 2);
  buf_libre = (int16_t *)ps_malloc(TASA * 6 * 2);
  img_fb = (uint16_t *)ps_malloc(LCD_W * LCD_H * 2);
#if defined(PLACA_M69)
  Wire1.begin(PMU_SDA, PMU_SCL, 400000);         // AXP2101 primero: deja los rieles en un estado conocido
  axp::iniciar(Wire1, &Serial);
  pinMode(PMU_IRQ, INPUT);                       // open-drain con 4.7 k a 3.3 V
#endif
  pinMode(PIN_HABLAR, INPUT_PULLUP);
  pinMode(PIN_MUTE, INPUT_PULLUP);
  if (AMP_SD >= 0) { pinMode(AMP_SD, OUTPUT); digitalWrite(AMP_SD, HIGH); }
#if defined(PLACA_M69)
  Wire.begin(ENC_SDA, ENC_SCL);
#else
  #if ENC_KY040
  iniciar_encoder();
  #else
  Wire.begin(ENC_SDA, ENC_SCL);
  #endif
  if (PIN_HABLAR2 >= 0) pinMode(PIN_HABLAR2, INPUT_PULLUP);
  if (PIN_GRABAR >= 0) pinMode(PIN_GRABAR, INPUT_PULLUP);
  if (LCD_BL >= 0) { gpio_hold_dis((gpio_num_t)LCD_BL); pinMode(LCD_BL, OUTPUT); digitalWrite(LCD_BL, HIGH); }
#endif
#if defined(PLACA_PROTO) && PROTO_REDONDA
  // la redonda va con cables de protoboard de ~20 cm: a 40 MHz (lo normal) la señal llega sucia y no pinta nada
  if (lienzo) lienzo->begin(20000000);
#else
  if (lienzo) lienzo->begin();
#endif
#if defined(PLACA_M69)
  dibujar_ojos(0); lienzo->flush(); panel->brillo(0xC0);          // primero la imagen, luego el brillo (sin destello)
#endif
  preparar_anillo();
  fs_ok = LittleFS.begin(true, "/littlefs", 10, "spiffs");   // el sonido y los fondos del despertador
  almacen = fs_ok ? (fs::FS *)&LittleFS : nullptr;          // Fase 1: las grabaciones van a la flash (cabe poco)
#if defined(PLACA_M69)
  SD_MMC.setPins(EMMC_CLK, EMMC_CMD, EMMC_D0, EMMC_D1, EMMC_D2, EMMC_D3);
  if (SD_MMC.begin("/emmc", false, true)) almacen = &SD_MMC;  // la eMMC (se formatea sola la primera vez)
  else Serial.println("eMMC: no montó, grabo en la flash");
#endif
  if (almacen) almacen->mkdir("/grab");
  trozos[0] = (int16_t *)ps_malloc(TROZO * 2);
  trozos[1] = (int16_t *)ps_malloc(TROZO * 2);
  trozo = trozos[0];
  if (!trozos[0] || !trozos[1]) trozo = nullptr;
  cola_trozos = xQueueCreate(2, sizeof(Trozo));
  if (almacen) xTaskCreatePinnedToCore(tarea_escribir, "escribir", 6144, nullptr, 2, nullptr, 0);
  nvs.begin("onix", false);
  pc_firma = nvs.getBool("pc_firma", false);
  aj.brillo = nvs.getInt("aj_brillo", 6); aj.volver = nvs.getInt("aj_volver", -1); aj.dormir = nvs.getInt("aj_dormir", -1);
  aj.hora = nvs.getInt("aj_hora", -1); aj.clima = nvs.getInt("aj_clima", -1); aj.noche = nvs.getInt("aj_noche", -1); aj.respuestas = nvs.getInt("aj_resp", 1);
  aj.invertir = nvs.getBool("aj_invertir", false);
  aj.mute = nvs.getInt("aj_mute", 0);
  aj.ojos = nvs.getInt("aj_ojos", 0); aj.color = nvs.getInt("aj_color", 0);
  aj.centro_x = nvs.getInt("aj_cx3", 3); aj.centro_y = nvs.getInt("aj_cy3", 2);   // el vidrio no queda al centro: con 5 todo iba a la derecha; con 2 y 0 se veía a la izquierda y subido
#ifdef OLED_GIRAR
  aj.voltear = nvs.getBool("aj_voltear", OLED_GIRAR);
#else
  aj.voltear = nvs.getBool("aj_voltear", false);
#endif
  manos_libres = nvs.getBool("aj_manos", MANOS_LIBRES);
  aplicar_ajustes();
  utc_offset = nvs.getInt("offset", utc_offset);
  cargar_alarmas(nvs.getString("alarmas", "[]"), false);
  alarmas_json = nvs.getString("alarmas", "[]");
  crear_bips();
  i2s_en_ram_interna([] {
    new (audio_mem) Audio(AUDIO_PUERTO);                 // la bocina (su canal I2S en la RAM interna)
    iniciar_mic();
  });
#if MIC_ANALOG
  xTaskCreatePinnedToCore(tarea_mic, "mic", 4096, nullptr, 3, nullptr, 0);
#endif
  audio.setPinout(AUD_BCLK, AUD_LRC, AUD_DOUT);
  audio.setVolume(volumen);
  cargar_red();
  tunel_cargar();                                        // el túnel a tu nube (v0.6), si ya tiene uno
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  if (configurado()) {                                   // las redes guardadas, en orden (la última que funcionó primero)
    bool ok = conectar_wifi(12000, [] { dibujar_ojos(millis()); lienzo->flush(); });
    poner_ojos(ok ? "feliz" : "dormido");
  }
  configTime(0, 0, "pool.ntp.org", "time.google.com");    // la hora (en UTC; la local la pone utc_offset)
  String ip_tunel = tunel_copia().ip;
  Serial.printf("Ónix Pin %s (%s) listo. IP %s, Ónix en %s, túnel a tu nube: %s\n", VERSION_PIN, pin_id.c_str(),
                WiFi.localIP().toString().c_str(), g_token.length() ? base().c_str() : "(solo por el túnel)",
                !TUNEL_NUBE ? "no viene en este firmware" : !tunel_permitido ? "apagado en Configuración"
                : tunel_cfg_lista() ? ip_tunel.c_str() : "sin conectar");
  xTaskCreatePinnedToCore(tarea_red, "red", 12288, nullptr, 1, nullptr, 0);
  xTaskCreatePinnedToCore(tarea_volumen_pc, "vol_pc", 6144, nullptr, 1, &tarea_vol, 0);
  if (!configurado()) entrar_modo_conectar();            // nuevo o sin Wi-Fi guardado: a conectarlo desde la app
}

// ------------------------------------------------------------------ ciclo (núcleo 1)
// batería del prototipo: divisor de dos resistencias de 3 kΩ (batería - 3k - BAT_ADC_GPIO - 3k - GND). Cada 20 s.
// Sin divisor soldado el pin queda al aire: se nota porque las lecturas brincan o salen fuera de rango, y no se manda.
static void medir_bateria() {
#if BAT_ADC_GPIO >= 0
  static uint32_t ult = 0; static float mv_suave = 0; static int avisado = 100;
  if (ult && millis() - ult < 20000) return;
  ult = millis();
  uint32_t suma = 0, mn = 99999, mx = 0;
  for (int i = 0; i < 16; i++) { uint32_t v = analogReadMilliVolts(BAT_ADC_GPIO); suma += v; mn = min(mn, v); mx = max(mx, v); }
  float mv = suma / 16.0f * BAT_FACTOR;
  if (mv < 2800 || mv > 4600 || (mx - mn) * BAT_FACTOR > 250) { bat_pct = -1; mv_suave = 0; return; }
  mv_suave = mv_suave ? mv_suave * 0.7f + mv * 0.3f : mv;
  // ¿cargando? El prototipo no tiene la señal del cargador: se ve en la tendencia (cada 20 s, contra hace 2 min)
  static float hist[6] = {0}; static int nh = 0;
  float hace = nh >= 6 ? hist[nh % 6] : 0;
  hist[nh % 6] = mv_suave; nh++;
  if (hace) {
    if (!bat_cargando && (mv_suave - hace > 25 || (mv_suave > 4170 && mv_suave - hace > 8))) {
      bat_cargando = true; bat_carga_desde = millis();
    } else if (bat_cargando && hace - mv_suave > 15) bat_cargando = false;
  }
  static const int16_t T[][2] = {{3300, 0}, {3500, 5}, {3600, 10}, {3700, 25}, {3750, 38}, {3800, 50}, {3850, 62},
                                 {3900, 70}, {4000, 80}, {4100, 91}, {4180, 100}};
  int p = 100;
  if (mv_suave <= T[0][0]) p = 0;
  for (int i = 1; i < 11; i++)
    if (mv_suave <= T[i][0]) { p = T[i - 1][1] + (int)((mv_suave - T[i - 1][0]) * (T[i][1] - T[i - 1][1]) / (T[i][0] - T[i - 1][0])); break; }
  bat_pct = constrain(p, 0, 100);
  if (bat_pct <= 10 && avisado > 10) {                   // una vez al bajar de 10 %: Ónix te avisa
    xSemaphoreTake(candado, portMAX_DELAY);
    rapido_pendiente = String("{\"tipo\":\"bateria\",\"pct\":") + bat_pct + "}";
    xSemaphoreGive(candado);
    if (tarea_vol) xTaskNotifyGive(tarea_vol);
  }
  if (bat_pct >= 20) avisado = 100; else if (bat_pct <= 10) avisado = bat_pct;
#endif
}

void loop() {
  medir_bateria();
  uint32_t t = millis();
  bool corona_ap = digitalRead(PIN_HABLAR) == LOW || (PIN_HABLAR2 >= 0 && digitalRead(PIN_HABLAR2) == LOW);
  if (modo_conectar) {                                   // conectando desde la app: solo su pantalla
    static uint32_t t_c = 0, b_desde = 0;
    static bool b_antes = true;
    if (t - t_c > 40) { t_c = t; dibujar_conectar(t); lienzo->flush(); }
    poner_brillo(0xC0);
    // un clic a la corona lo cancela (si ya tenía un Wi-Fi guardado; si no, no hay a dónde regresar)
    if (corona_ap && !b_antes) b_desde = t;
    if (!corona_ap && b_antes && b_desde && t - b_desde < 700 && t - cx_desde > 1500 && configurado()) cx_salir = true;
    // mantener la perilla 1.2 s: sale ya, aunque la tarea de conectar esté ocupada (antes a veces se quedaba atorado)
    if (corona_ap && b_desde && t - b_desde > 1200 && t - cx_desde > 1500 && configurado()) {
      lienzo->fillScreen(NEGRO); linea("Saliendo...", LCD_H / 2 + 6, u8g2_font_helvB18_tf, TINTA); lienzo->flush();
      WiFi.softAPdisconnect(true);
      delay(500); ESP.restart();
    }
    if (!corona_ap) b_desde = 0;                         // soltaste: el siguiente apretón cuenta desde cero
    b_antes = corona_ap;
    leer_mic();
    return;
  }
  if (actualizando) {                                    // bajando el firmware nuevo: solo su pantalla
    static uint32_t t_o = 0;
    if (audio.isRunning()) audio.stopSong();
    grabando = false;
    if (t - t_o > 100) {
      t_o = t;
      dibujar_ota();
      lienzo->flush();
    }
    poner_brillo(0xC0);
    leer_mic();
    return;
  }
  if (conectar_ya) { conectar_ya = false; entrar_modo_conectar(); return; }   // App › Pin › Conectar a otro Wi-Fi
  // corona + botón de grabar 3 s: conectar a otro Wi-Fi
  static uint32_t combo_desde = 0;
  if (corona_ap && PIN_GRABAR >= 0 && digitalRead(PIN_GRABAR) == LOW) {
    if (!combo_desde) combo_desde = t;
    grabando = false;                                    // no es para hablarle
    if (t - combo_desde > 800) avisar("Sigue para conectar", 200, (t - combo_desde) / 3000.0f);
    if (t - combo_desde >= 3000) { combo_desde = 0; entrar_modo_conectar(); return; }
  } else combo_desde = 0;
  // switch de mute: los micrófonos se apagan y los ojos lo dicen
  bool m = aj.mute == 2 ? false : ((digitalRead(PIN_MUTE) == MUTE_NIVEL) != (aj.mute == 1));
  if (m != muteado) {
    muteado = m; grabando = false;
    Serial.printf("[switch] micrófono %s\n", m ? "apagado" : "prendido");
    avisar(m ? "Micrófono apagado" : "Micrófono prendido", 1800);
    poner_ojos(m ? "mute" : "reposo");
    evento(String("{\"tipo\":\"mute\",\"activo\":") + (m ? "true" : "false") + "}");
  }
  // grabación larga: órdenes de Ónix («graba la clase» / «ya»)
  String og, ogn;
  xSemaphoreTake(candado, portMAX_DELAY); og = orden_grab; ogn = orden_grab_nombre; orden_grab = ""; xSemaphoreGive(candado);
  if (og == "empezar") { empezar_grab_larga(ogn); poner_ojos("feliz", "Grabando"); }
  if (og == "parar") parar_grab_larga("onix");
  if (grabando_largo && sin_espacio) {                    // se llenó la memoria del Pin (no hubo red para ir subiendo)
    parar_grab_larga("memoria"); bip(false);
    avisar("Memoria llena: guardé lo grabado", 4000);
  }
  // despertador: mientras suena, el botón solo la pospone (toque) o la apaga (1 s apretado)
  revisar_alarmas(t);
  bool boton = digitalRead(PIN_HABLAR) == LOW || (PIN_HABLAR2 >= 0 && digitalRead(PIN_HABLAR2) == LOW);
  const bool boton_crudo = boton;                           // sin el colchón de 120 ms: para medir clics
#if !defined(PLACA_M69)
  {                                                         // el botón de la perilla rebota: soltar cuenta tras 120 ms seguidos
    static bool estable = false; static uint32_t t_suelto = 0;
    if (boton) { estable = true; t_suelto = 0; }
    else if (estable) { if (!t_suelto) t_suelto = t; if (t - t_suelto > 120) estable = false; }
    boton = estable;
  }
#endif
#if !defined(PLACA_M69)
  if (PIN_GRABAR >= 0) {
    // el botón del puntito graba la clase (docs/pin-boton-grabar.md):
    //   toque sin grabar     empieza          toque grabando     marca este momento
    //   mantener 2 s grabando: la para        mantener sin grabar: nada (para que no empiece sola en la bolsa)
    static bool g_antes = false, g_usado = false;
    static uint32_t g_desde = 0;
    bool g = digitalRead(PIN_GRABAR) == LOW;
    if (g && !g_antes) { g_desde = t; g_usado = combo_desde != 0; tocar(); }
    if (combo_desde) g_usado = true;
    if (g && !g_usado && grabando_largo) {
      uint32_t lleva = t - g_desde;
      if (lleva >= 2000) { g_usado = true; parar_grab_larga(); bip(false); avisar("Resumiendo tu grabación", 2500); }
      else if (lleva >= 1000) avisar("Suelta para seguir, mantén para parar", 150, (lleva - 1000) / 1000.0f);
    }
    if (!g && g_antes && !g_usado && t - g_desde > 30 && t - g_desde < 700 && !sonando_id.length()) {
      if (muteado) { niega_hasta = t + 1200; avisar("Quita el mute para grabar", 1800); led_parpadeo(1); }
      else if (!grabando_largo) { grabando = false; empezar_grab_larga("Grabación del Pin"); bip(true); saltar_a = "grabacion"; }
      else marcar_grab();
    }
    g_antes = g;
  }
#endif
#if defined(PLACA_M69)
  // en la M6.9 el botón de la corona llega por el AXP. Con los bordes (se apretó / se soltó) el Pin mide cuánto lo
  // mantienes; si el AXP no los manda, se usan sus avisos de pulsación corta y larga (2.5 s).
  static bool hablar_toggle = false, apretado = false, por_bordes = false, usado = false;
  static uint32_t t_apreto = 0;
  uint8_t ev_boton = digitalRead(PMU_IRQ) == LOW ? axp::boton() : 0;
  uint8_t gesto = 0;                                       // 1 = toque, 2 = mantener 2.5 s
  if (ev_boton & (axp::APRIETA | axp::SUELTA)) por_bordes = true;
  if (por_bordes) {
    if (ev_boton & axp::APRIETA) {
      apretado = true; t_apreto = t; usado = false; tocar();
      if (dos_toques(t)) { reinicio_armado = true; reinicio_desde = t; }
    }
    uint32_t lleva = t - t_apreto;
    if (apretado && !usado && !reinicio_armado) {
      if (sonando_id.length() && lleva >= LARGA_MS) { gesto = 2; usado = true; }      // alarma: la apaga de una
      else if (!sonando_id.length() && lleva >= APAGAR_MS) {                        // 6 s: apagar
        dibujar_mantener(t, lleva); lienzo->flush(); delay(500);
        apagar_pin();
      }
    }
    if (ev_boton & axp::SUELTA) {
      if (apretado && !usado && !reinicio_armado) {
        if (lleva < TOQUE_MS) { gesto = 1; anotar_toque(t); }
        else if (lleva >= LARGA_MS) gesto = 2;                 // soltaste entre 2.5 y 6 s: grabar
      }
      apretado = false;
    }
    if (apretado && !usado && !reinicio_armado && !sonando_id.length() && lleva >= TOQUE_MS) {
      static uint32_t t_m = 0;                                 // la estás manteniendo: el anillo dice qué pasa
      if (t - t_m > 33) { t_m = t; dibujar_mantener(t, lleva); lienzo->flush(); }
      audio.loop();
      return;
    }
  } else {
    if (ev_boton & axp::CORTA) { gesto = 1; anotar_toque(t); tocar(); }
    if (ev_boton & axp::LARGA) gesto = 2;
  }
  if (reinicio_armado) {
    seguir_reinicio(t, apretado);
    if (reinicio_armado) { static uint32_t t_r = 0; if (t - t_r > 33) { t_r = t; dibujar_reinicio(t); lienzo->flush(); } }
    return;
  }
  if (sonando_id.length()) {
    if (gesto == 2) parar_alarma("apagar");
    else if (gesto == 1) parar_alarma("posponer");
    if (sonando_id.length()) { audio.loop(); static uint32_t t_a = 0; if (t - t_a > 33) { t_a = t; dibujar_alarma(t); } }
    return;
  }
  if (gesto == 2) {                                        // mantener 2.5 s: grabar la clase en el Pin (o pararla)
    hablar_toggle = false; grabando = false;
    if (grabando_largo) { parar_grab_larga(); bip(false); }
    else { empezar_grab_larga("Grabación del Pin"); bip(true); saltar_a = "grabacion"; tocar(); }
  }
  if (gesto == 1 && !grabando_largo && !muteado) hablar_toggle = !hablar_toggle;   // un toque escucha, otro lo manda
  if (gesto == 1 && muteado) niega_hasta = t + 1200;
  boton = boton || hablar_toggle;
#else
  // Fase 1: el BOOT de la DevKit se lee directo. Toque, toque y mantener = apagar / reiniciar.
  {
    static bool antes = false;
    static uint32_t t_bajo = 0;
    // el reinicio solo desde los ojos: en carátulas y apps los clics seguidos son para usarlas
    if (boton && !antes) { t_bajo = t; if (dos_toques(t) && app_modo == APP_NADA && !en_tarjeta && !hay_pantalla()) { reinicio_armado = true; reinicio_desde = t; } }
    if (!boton && antes && t - t_bajo < 350 + 120) anotar_toque(t);
    antes = boton;
    if (reinicio_armado) {
      grabando = false;
      seguir_reinicio(t, boton);
      if (reinicio_armado) { static uint32_t t_r = 0; if (t - t_r > 33) { t_r = t; dibujar_reinicio(t); lienzo->flush(); } }
      return;
    }
  }
#endif
  if (sonando_id.length()) {
    static uint32_t desde = 0;
    if (boton && !desde) desde = t;
    if (boton && desde && t - desde >= 1000) { parar_alarma("apagar"); desde = 0; soltar = true; }
    if (!boton && desde) { parar_alarma("posponer"); desde = 0; }
    audio.loop();
    static uint32_t t_al = 0;
    if (t - t_al > 33) { t_al = t; dibujar_alarma(t); }
    return;
  }
  if (soltar) { if (!boton) soltar = false; else { audio.loop(); return; } }
#if !defined(PLACA_M69)
  // botón (la perilla apretada):
  //   clic (menos de 0.3 s)   entrar a la carátula / elegir dentro de una app / cerrar lo que enseña Ónix
  //   mantener                hablarle (los ojos escuchan a partir de 0.3 s; lo de antes ya se está grabando)
  static uint32_t apretado_desde = 0;
  static bool habia_pantalla = false, boton_antes = false, en_app_al_apretar = false, escuchando_ya = false;
  // el botón del KY-040 es duro: un clic normal dura 300-450 ms. Con 300 ms muchos clics se volvían «hablarle»
  // (el Pin se ponía a escuchar y mandaba audio vacío). Con manos libres casi no se usa mantener para hablar.
  const uint32_t CLIC_MS = 550;
  static bool apreton_parar = false;
  static bool mantener_hecho = false;
  static bool solo_clic = false;                           // apretón que no puede grabar (Ónix todavía piensa): solo clic
  static float pico_voz = 0;                               // lo más fuerte que has hablado en esta escucha
  if (boton && !boton_antes && grabando && escuchando_ya) {   // ya escuchando: este apretón es para que pare
    apreton_parar = true;
  } else if (boton && !boton_antes) {
    tocar();
    Serial.println("[perilla] botón apretado");
    apretado_desde = t;
    en_app_al_apretar = app_modo != APP_NADA;
    mantener_hecho = false;
    escuchando_ya = false;
    solo_clic = false;
    // mientras Ónix piensa la respuesta (manda tu voz) no se puede grabar otra, pero el clic tiene que seguir
    // sirviendo (antes la perilla «dejaba de funcionar» justo después de preguntarle algo)
    if (!en_app_al_apretar && (grabando || mandar_audio || !buf_voz || grabando_largo)) {
      solo_clic = true; habia_pantalla = hay_pantalla();
    }
    // con mute el clic sigue sirviendo (abrir, elegir, cerrar); lo que no hace es oírte (ver abajo)
    if (!en_app_al_apretar && !grabando && !mandar_audio && buf_voz && !grabando_largo) {
      habia_pantalla = hay_pantalla();
      xSemaphoreTake(candado, portMAX_DELAY);              // qué tenías enfrente, para que Ónix entienda «¿y mañana?»
      if (habia_pantalla) viendo_al_hablar = "pantalla:" + pant.id;
      else if (en_tarjeta && idx_tarjeta < (int)tarjetas.size()) viendo_al_hablar = tarjetas[idx_tarjeta].id;
      else viendo_al_hablar = "ojos";
      xSemaphoreGive(candado);
      vad_cancelar();
      muestras = 0; grabando = true;                       // graba desde ya, pero callado hasta saber si es clic
    }
  }
  static uint32_t voz_ultima = 0;
  if (boton && boton_crudo && grabando && !escuchando_ya && t - apretado_desde >= CLIC_MS && muteado) {
    grabando = false; soltar = true;                       // mute: mantener no le habla; los ojos dicen que no
    niega_hasta = t + 1200; avisar("Quita el mute para hablarle", 1800);
  }
  if (boton && boton_crudo && grabando && !escuchando_ya && t - apretado_desde >= CLIC_MS) {   // ya no es clic: a escuchar
    escuchando_ya = true;
    voz_ultima = t; pico_voz = 0;
    apreton_parar = false;
    audio.stopSong();
    poner_ojos("escuchando");
  }
  // ya escuchando, soltar no corta (el botón de la perilla rebota): se para cuando te callas 1.2 s,
  // cuando vuelves a apretar o a los 15 s.
  bool parar_escucha = false;
  if (grabando && escuchando_ya) {
    // voz = claramente arriba del ruido de fondo Y cerca de lo fuerte que hablaste. Con ruido en el cuarto (un video,
    // la TV) solo contaba el ruido de fondo de antes de hablar y nunca cortaba: se quedó oyendo 24 s.
    float nv = nivel_mic;
    pico_voz = nv > pico_voz ? nv : pico_voz * 0.9995f;
    if (nv > max(max(piso_mic * 1.7f, piso_mic + 12.0f), pico_voz * 0.4f)) voz_ultima = t;
    if (apreton_parar) { apreton_parar = false; parar_escucha = true; }               // otro apretón: ya
    if (t - apretado_desde > 2000 && t - voz_ultima > 1200) parar_escucha = true;   // 1.2 s callado
    if (t - apretado_desde > 15000) parar_escucha = true;                              // a lo más 15 s
    if (parar_escucha) Serial.printf("[voz] dejé de oír a los %u ms (pico %.0f, ruido %.0f)\n",
                                     (unsigned)(t - apretado_desde), pico_voz, (float)piso_mic);
  }
  if (boton && en_app_al_apretar && app_modo != APP_NADA && t - apretado_desde >= 900 && !mantener_hecho) {
    mantener_hecho = true;                                  // una sola vez por apretón
    salir_app();                                            // salir, sin guardar nada
  }
  bool solto = !boton && boton_antes;
  if (solto) Serial.printf("[perilla] botón soltado (%u ms)\n", (unsigned)(t - apretado_desde));
  boton_antes = boton;
  if (solto && en_app_al_apretar) {                         // dentro de una app: solo clics
    if (t - apretado_desde < 900 + 120) clic_app();
  }
  // lo que hace un clic afuera de las apps: cerrar lo que enseña Ónix, abrir la carátula o, en los ojos, oírte
  auto accion_clic = [&](bool puede_oir) {
    String id = id_actual();
    if (habia_pantalla) {                                   // cerrar la pantalla; si era un timer o alarma sonando, Ónix lo apaga
      xSemaphoreTake(candado, portMAX_DELAY);
      cerrada_id = pant.id;
      rapido_pendiente = String("{\"tipo\":\"cerrar\",\"id\":\"") + pant.id + "\"}";
      xSemaphoreGive(candado);
      if (tarea_vol) xTaskNotifyGive(tarea_vol);
    }
    else if (id.startsWith("musica") && modo_vol_pc) modo_vol_pc = false;   // música en modo volumen: el clic lo apaga
    else if (id.length()) abrir_app(id);                   // cualquier carátula (música: siguiente, anterior, pausa, volumen)
    else if (muteado) { niega_hasta = t + 1200; avisar("Quita el mute para hablarle", 1800); }
    else if (!puede_oir) avisar("Espera, sigue pensando", 1800);
    else {                                                  // en los ojos: un clic y le hablas, sin mantener nada
      Serial.println("[perilla] clic en los ojos: te escucho");
      audio.stopSong();
      muestras = 0; grabando = true; escuchando_ya = true;
      apretado_desde = t; voz_ultima = t; apreton_parar = false; pico_voz = 0;
      poner_ojos("escuchando");
    }
  };
  if (solto && solo_clic && !en_app_al_apretar) {          // apretón mientras Ónix pensaba: solo el clic
    solo_clic = false;
    if (t - apretado_desde < CLIC_MS + 120) accion_clic(false);
  }
  if (grabando) {
    leer_mic();
    if ((!escuchando_ya && !boton) || parar_escucha || muestras >= MAX_MUESTRAS) {
      grabando = false;
      if (parar_escucha && boton) soltar = true;            // el apretón que lo paró no cuenta como clic
      bool clic = !escuchando_ya;                             // nunca llegó a escuchar: fue clic
      if (clic) accion_clic(true);
      else if (muestras > TASA / 2) { poner_ojos("pensando"); mandar_audio = true; avisar("Pensando", 2500); }
      else poner_ojos("reposo");
    }
  } else {
    leer_mic();   // vacía el buffer del micrófono para que no se llene
  }
#else
  // botón: mantenlo apretado mientras hablas; un toque corto cierra lo que hay en la pantalla
  static uint32_t apretado_desde = 0;
  static bool habia_pantalla = false, boton_antes = false;
  if (boton && !boton_antes) {
    tocar();
#if !defined(PLACA_M69)
    if (muteado) niega_hasta = t + 1200;                   // mute: los ojos dicen que no
#endif
  }
  boton_antes = boton;
  if (boton && !grabando && !mandar_audio && !muteado && buf_voz && !grabando_largo) {
    habia_pantalla = hay_pantalla();
    xSemaphoreTake(candado, portMAX_DELAY);                // qué tenías enfrente, para que Ónix entienda «¿y mañana?»
    if (habia_pantalla) viendo_al_hablar = "pantalla:" + pant.id;
    else if (en_tarjeta && idx_tarjeta < (int)tarjetas.size()) viendo_al_hablar = tarjetas[idx_tarjeta].id;
    else viendo_al_hablar = "ojos";
    xSemaphoreGive(candado);
    apretado_desde = t;
    audio.stopSong();
    muestras = 0; grabando = true; poner_ojos("escuchando");
  }
  if (grabando) {
    leer_mic();
    if (!boton || muestras >= MAX_MUESTRAS) {
      grabando = false;
#if defined(PLACA_M69)
      hablar_toggle = false;
#endif
      bool toque = t - apretado_desde < 350;
      if (toque && habia_pantalla) {
        xSemaphoreTake(candado, portMAX_DELAY); cerrada_id = pant.id; xSemaphoreGive(candado);
        poner_ojos("reposo");
      } else if (toque && en_musica()) {                  // carátula de música: un toque prende o apaga el volumen de la PC
        modo_vol_pc = !modo_vol_pc;
        vol_pc_hasta = t + 20000;
        if (modo_vol_pc) { xSemaphoreTake(candado, portMAX_DELAY); vol_pc_delta = 0; vol_pc_pct = -1; xSemaphoreGive(candado); if (tarea_vol) xTaskNotifyGive(tarea_vol); }
        poner_ojos("reposo");
      } else if (muestras > TASA / 2) { poner_ojos("pensando"); mandar_audio = true; }
      else poner_ojos("reposo");
    }
  } else {
    leer_mic();   // vacía el buffer del I2S para que no se llene
  }
#endif
  // lo que contesta Ónix
  String a;
  xSemaphoreTake(candado, portMAX_DELAY); a = audio_pendiente; audio_pendiente = ""; xSemaphoreGive(candado);
  String b_audio = a.length() ? base() : String("");      // vacía: el túnel se cayó justo ahora, no se pide nada
  if (a.length() && b_audio.length() && !grabando && TIENE_BOCINA) {   // sin bocina (prototipo) no se intenta: llenaba el log
    String url = b_audio + a + query_firmada(a);
    audio.connecttohost(url.c_str());
    poner_ojos("hablando");
  }
  audio.loop();
  static bool sonaba = false;
  if (sonaba && !audio.isRunning() && leer_ojos() == "hablando") poner_ojos("reposo");
  sonaba = audio.isRunning();
  static uint32_t t_corona = 0;
  if (t - t_corona > 30) { t_corona = t; revisar_corona(); }
  // la perilla y el botón marcan ultimo_toque con millis(), que ya va unos ms adelante de «t»: con la resta sin signo
  // (t - ultimo_toque) daba un número enorme y la carátula se cerraba en el mismo instante en que la abrías
  t = millis();
  // 20 s sin girar o te saliste (antes eran 5 s: se apagaba sin avisar y la perilla te cambiaba de carátula)
  if (modo_vol_pc && (t > vol_pc_hasta || !en_musica())) modo_vol_pc = false;
  if (modo_vol_pc && vol_pc_delta && tarea_vol) xTaskNotifyGive(tarea_vol);
  { static uint32_t t_diag = 0; if (t - t_diag > 1000) { t_diag = t; Serial.printf("mic: nivel %.0f  ruido %.0f%s | se ve: %s (%u cuadros/s)\n", (float)nivel_mic, (float)piso_mic, grabando ? "  (grabando)" : "", vista_actual, (unsigned)cuadros_seg); cuadros_seg = 0; } }
  { static bool mandaba = false, libre = false;
    if (((mandar_audio && !mandaba) || (libre_listo && !libre)) && tarea_vol) xTaskNotifyGive(tarea_vol);
    mandaba = mandar_audio; libre = libre_listo; }
  // lo que llegó: una pantalla de Ónix gana a las carátulas; un timer nuevo enseña su carátula
  if (push_nuevo) {
    push_nuevo = false;                                      // la pantalla de Ónix sale encima; al cerrarse sigues en tu carátula
    tocar();
    xSemaphoreTake(candado, portMAX_DELAY); bool notif = pant.tipo == "notificacion"; xSemaphoreGive(candado);
    if (notif) alerta_hasta = t + 500;
  }
  if (saltar_a.length()) {
    xSemaphoreTake(candado, portMAX_DELAY);
    for (size_t k = 0; k < tarjetas.size(); k++) if (tarjetas[k].id == saltar_a) { idx_tarjeta = k; en_tarjeta = true; saltar_a = ""; }
    xSemaphoreGive(candado);
    if (!saltar_a.length()) tocar();
    else if ((int32_t)(t - ultimo_toque) > 5000) saltar_a = "";       // su carátula no llegó: ya no
  }
  if (app_modo != APP_NADA && t > app_hasta) salir_app();                       // 30 s sin tocarla: se sale sola
  if (app_modo == APP_NADA && en_tarjeta && !modo_vol_pc && (int32_t)(t - ultimo_toque) > (int32_t)esfera.volver * 1000) en_tarjeta = false;
  // dormirse: sin usarlo baja el brillo y los ojos se cierran; de noche, más rápido y más bajito
  String o_ahora = leer_ojos();
  bool noche = es_noche();
  uint32_t ref_quieto = max((uint32_t)ultimo_toque, (uint32_t)actividad);
  uint32_t quieto = (int32_t)(t - ref_quieto) > 0 ? t - ref_quieto : 0;
  bool en_reposo = o_ahora == "reposo" && !audio.isRunning() && !hay_pantalla() && !en_tarjeta && !grabando;
  dormido_visual = en_reposo && ((esfera.dormir > 0 && quieto > (uint32_t)esfera.dormir * 1000) || (noche && quieto > 15000));
#if LCD_OLED
  // OLED: el brillo de Configuración; casi apagada mientras te escucha (su zumbido tapa tu voz en el micro)
  {
    static const uint8_t NIVEL[] = {4, 10, 20, 35, 55, 80, 110, 150, 200, 255};
    uint8_t b = NIVEL[constrain(aj.brillo, 1, 10) - 1];
    // dormido: al mínimo, como always on display (ojos cerrados y la hora); cualquier toque lo despierta
    poner_brillo(grabando ? 0x02 : dormido_visual ? 0x01 : (noche ? max(2, b / 3) : b));
  }
#else
  poner_brillo(dormido_visual ? (noche ? 0x0C : 0x40) : (noche ? 0x60 : 0xC0));
#endif
  static uint32_t t_ojos = 0;
  if (t - t_ojos > (dormido_visual ? 200u : 33u)) {         // ~30 cuadros por segundo (5 dormido)
    t_ojos = t;
    bool atendiendo = o_ahora == "escuchando" || o_ahora == "pensando";
    cuadros_seg++;
    if (app_modo != APP_NADA) { vista_actual = "app"; dibujar_app(t); }
    else if (hay_pantalla() && o_ahora != "pensando" && t >= alerta_hasta) { vista_actual = "pantalla de Onix"; dibujar_pantalla(t); }
    else if (en_tarjeta && !atendiendo) { vista_actual = "caratula"; dibujar_tarjeta(t); }
    else { vista_actual = "ojos"; dibujar_ojos(t); }
    oled_ojos = app_modo != APP_NADA || !(hay_pantalla() && o_ahora != "pensando" && t >= alerta_hasta) &&
                !(en_tarjeta && !atendiendo) && t >= vol_hasta && !modo_vol_pc;
    dibujar_encima(t);
    dibujar_aviso(t);
    lienzo->flush();
  }
  led_actualizar(t);
}
