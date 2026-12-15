// El túnel cifrado a tu nube (WireGuard), para cuando tu PC está apagada o andas fuera de casa (firmware v0.6).
// Cómo funciona todo: docs/pin-nube-wireguard.md de Ónix. Se incluye en main.cpp antes de base(); no usa nada de abajo.
//
// - El Pin hace sus propias llaves (X25519) la primera vez que prende el Wi-Fi y las guarda en su memoria (NVS
//   «onix_wg»). Solo la pública sale del Pin; la privada nunca se manda ni se imprime.
// - Por el túnel solo va 10.77.0.1 (tu nube): la interfaz tiene la red 10.77.0.0/24 y el único peer solo deja pasar
//   10.77.0.1/32. Todo lo demás sigue por tu Wi-Fi como siempre: el túnel nunca es la ruta por defecto.
// - Es el ÚNICO camino a la nube (ya no hay respaldo por HTTPS). Se usa si tu PC no contesta (o si el Pin no tiene el
//   token de la casa porque lo conectaste con tu PC apagada), si está prendido en Configuración › Nube del Pin y si
//   Ónix dice que sí (Ajustes › Pin › «Usar la nube si mi PC está apagada»). Con TUNEL_NUBE 0 ni se compila.
// - La nube contesta en http://10.77.0.1:8766 con la misma API del puente. El token ahí es la llave del túnel de este
//   Pin (otra, no la de la casa) y solo sirve desde su IP del túnel.
// - Mientras el túnel no está arriba, base() no da dirección: nada sale por tu Wi-Fi hacia 10.77.0.1 sin cifrar.
// - Lo de aquí lo leen varias tareas a la vez (red, voz, la pantalla): siempre se copia con su candado (tunel_copia).
#pragma once
#include <Preferences.h>
#include "esp_random.h"
#include "huella.h"

#ifndef TUNEL_NUBE
#define TUNEL_NUBE 1
#endif
#if TUNEL_NUBE
  #include <esp_wireguard.h>
  #include <sodium.h>
  #include <mbedtls/base64.h>
  #include <lwip/netif.h>
  #include <lwip/tcpip.h>
#endif

#define TUNEL_IP_NUBE "10.77.0.1"
static const int TUNEL_PUERTO_PUENTE = 8766;
static const uint16_t TUNEL_KEEPALIVE = 25;               // segundos: así el módem de donde estés no cierra el túnel

struct TunelCfg { String host, server_pub, ip, token; uint16_t puerto = 51820; };
static Preferences wg_nvs;
static SemaphoreHandle_t tunel_mtx = nullptr;             // el candado de tunel y wg_pub_b64
static TunelCfg tunel;                    // lo que contestó la nube (vacío: este Pin no tiene túnel). Solo con el candado
static String wg_pub_b64;                 // la llave pública del Pin (con el candado); la privada solo se lee de NVS
static bool tunel_permitido = true;       // Configuración › Nube (en el Pin)
static bool tunel_onix = true;            // lo último que dijo Ónix ("nube" en /pin/estado)
static bool tunel_mal = false;            // la última vez no abrió: pedirle otra vez a tu PC lo del túnel
static volatile bool tunel_activo = false;  // la tarea de red habla con la nube por el túnel
static volatile bool tunel_cerrar = false;  // lo apagaste en Configuración: la tarea de red lo cierra

static void tunel_tomar() { if (tunel_mtx) xSemaphoreTake(tunel_mtx, portMAX_DELAY); }
static void tunel_soltar() { if (tunel_mtx) xSemaphoreGive(tunel_mtx); }
static TunelCfg tunel_copia() { tunel_tomar(); TunelCfg c = tunel; tunel_soltar(); return c; }
static void tunel_poner(const TunelCfg &c) { tunel_tomar(); tunel = c; tunel_soltar(); }
static String wg_pub() { tunel_tomar(); String p = wg_pub_b64; tunel_soltar(); return p; }

// ------------------------------------------------------------------ revisar lo que llega (de la app o de Ónix)
static bool b64_32(const char *k) {                      // base64 de 32 bytes, como las llaves de WireGuard
  if (!k || strnlen(k, 46) != 44 || k[43] != '=') return false;
  for (int i = 0; i < 43; i++) {
    char c = k[i];
    if (!(isalnum((unsigned char)c) || c == '+' || c == '/')) return false;
  }
  return strchr("AEIMQUYcgkosw480", k[42]) != nullptr;
}
static bool b64_32(const String &k) { return b64_32(k.c_str()); }
static bool ip_del_tunel(const String &s) {              // 10.77.0.2 a 10.77.0.254
  IPAddress a;
  return a.fromString(s) && a[0] == 10 && a[1] == 77 && a[2] == 0 && a[3] >= 2 && a[3] <= 254;
}
static bool host_tunel_ok(const String &h) {             // la IP pública de tu nube
  IPAddress a;
  return h.length() <= 15 && a.fromString(h) && a[0] != 0 && a[0] != 127 && a[0] < 224 && !(a[0] == 10 && a[1] == 77);
}
static bool token_tunel_ok(const String &t) {
  if (t.length() < 20 || t.length() > 100) return false;
  for (size_t i = 0; i < t.length(); i++) {
    char c = t[i];
    if (!(isalnum((unsigned char)c) || c == '-' || c == '_')) return false;
  }
  return true;
}
static bool cfg_completa(const TunelCfg &c) {
  return host_tunel_ok(c.host) && b64_32(c.server_pub) && ip_del_tunel(c.ip) && token_tunel_ok(c.token);
}
// {"endpoint": "IP:puerto", "server_pub", "ip", "token"}; sin token cuando lo manda la app (llega después, por el túnel)
static bool tunel_de_json(JsonVariantConst n, TunelCfg &c, bool con_token) {
  String ep = n["endpoint"] | "", srv = n["server_pub"] | "", ip = n["ip"] | "", tok = n["token"] | "";
  int p = ep.lastIndexOf(':');
  if (p <= 0) return false;
  String host = ep.substring(0, p);
  long puerto = ep.substring(p + 1).toInt();
  if (!host_tunel_ok(host) || puerto <= 0 || puerto > 65535 || !b64_32(srv) || !ip_del_tunel(ip)) return false;
  if (con_token && !token_tunel_ok(tok)) return false;
  c.host = host; c.puerto = (uint16_t)puerto; c.server_pub = srv; c.ip = ip; c.token = con_token ? tok : String("");
  return true;
}

// ------------------------------------------------------------------ memoria del Pin
#if TUNEL_NUBE
// libsodium (la usa WireGuard y las llaves de abajo) busca su azar en /dev/urandom, que el ESP32 no tiene: al primer
// uso abortaba («sodium_misuse») y el Pin se reiniciaba en bucle. Aquí se le da el azar del hardware del ESP32.
static uint32_t onix_azar32() { return esp_random(); }
static void onix_azar_buf(void *const buf, const size_t n) { esp_fill_random(buf, n); }
static const char *onix_azar_nombre() { return "esp32"; }
static randombytes_implementation onix_azar = {
  onix_azar_nombre,   // implementation_name
  onix_azar32,        // random
  nullptr,            // stir (no hace falta)
  nullptr,            // uniform (libsodium lo saca de random)
  onix_azar_buf,      // buf
  nullptr,            // close
};
static bool tunel_sodium() {                              // una vez, antes de cualquier cosa de libsodium
  static int listo = 0;
  if (!listo) {
    randombytes_set_implementation(&onix_azar);
    listo = sodium_init() >= 0 ? 1 : -1;
  }
  return listo == 1;
}
#endif

static void tunel_cargar() {
  static bool abierta = false;
#if TUNEL_NUBE
  tunel_sodium();
#endif
  if (!tunel_mtx) tunel_mtx = xSemaphoreCreateMutex();
  if (!abierta) abierta = wg_nvs.begin("onix_wg", false);
  TunelCfg c;
  String pub = wg_nvs.getString("pub", "");
  c.host = wg_nvs.getString("host", ""); c.puerto = wg_nvs.getUShort("puerto", 51820);
  c.server_pub = wg_nvs.getString("srv", ""); c.ip = wg_nvs.getString("ip", "");
  c.token = wg_nvs.getString("tok", "");
  tunel_tomar();
  tunel = c;
  wg_pub_b64 = b64_32(pub) ? pub : String("");
  tunel_soltar();
  tunel_permitido = wg_nvs.getBool("on", true);
  tunel_onix = wg_nvs.getBool("onix", true);
  tunel_mal = wg_nvs.getBool("mal", false);
}
static bool tunel_cfg_lista() { return cfg_completa(tunel_copia()) && wg_pub().length() && wg_nvs.isKey("priv"); }
static bool tunel_usable() { return TUNEL_NUBE && tunel_permitido && tunel_onix && tunel_cfg_lista(); }
static void tunel_poner_onix(bool si) { if (si != tunel_onix) { tunel_onix = si; wg_nvs.putBool("onix", si); } }
static void tunel_poner_permitido(bool si) { tunel_permitido = si; wg_nvs.putBool("on", si); }
static void tunel_marcar_mal(bool mal) { if (mal != tunel_mal) { tunel_mal = mal; wg_nvs.putBool("mal", mal); } }
// la huella corta de mi llave pública («A1B2 C3D4»), o "" si todavía no tengo llaves
static String tunel_huella() {                           // «A1B2 C3D4 E5F6 0718» (huella.h)
  char h[HUELLA_LARGO];
  String p = wg_pub();
  return p.length() && huella_corta(p.c_str(), h, sizeof(h)) ? String(h) : String("");
}

// las llaves del Pin: se hacen una vez y se quedan (solo con el radio prendido: el azar del ESP32 es bueno así)
static bool tunel_llaves() {
#if TUNEL_NUBE
  if (wg_pub().length() && wg_nvs.isKey("priv")) return true;
  if (WiFi.getMode() == WIFI_OFF) return false;
  uint8_t priv[32], pub[32];
  char b_priv[48], b_pub[48];
  size_t n1 = 0, n2 = 0;
  esp_fill_random(priv, sizeof(priv));
  priv[0] &= 248; priv[31] &= 127; priv[31] |= 64;        // igual que «wg genkey»
  bool ok = tunel_sodium() && crypto_scalarmult_curve25519_base(pub, priv) == 0;
  ok = ok && mbedtls_base64_encode((unsigned char *)b_priv, sizeof(b_priv), &n1, priv, sizeof(priv)) == 0 && n1 == 44;
  ok = ok && mbedtls_base64_encode((unsigned char *)b_pub, sizeof(b_pub), &n2, pub, sizeof(pub)) == 0 && n2 == 44;
  sodium_memzero(priv, sizeof(priv));
  if (ok) {
    b_priv[44] = 0; b_pub[44] = 0;
    ok = wg_nvs.putString("priv", b_priv) > 0 && wg_nvs.putString("pub", b_pub) > 0;
  }
  sodium_memzero(b_priv, sizeof(b_priv));
  if (!ok) { Serial.println("Túnel: no pude hacer las llaves del Pin"); return false; }
  tunel_tomar(); wg_pub_b64 = b_pub; tunel_soltar();
  Serial.printf("Túnel: llaves nuevas del Pin (la pública: %s; la privada no sale de aquí)\n", b_pub);
  return true;
#else
  return false;
#endif
}

#if TUNEL_NUBE
// las funciones de lwIP se llaman con su candado (Arduino 3 revisa que nadie las llame a la mitad de otra)
struct CandadoLwip {
  CandadoLwip() {
#if LWIP_TCPIP_CORE_LOCKING
    LOCK_TCPIP_CORE();
#endif
  }
  ~CandadoLwip() {
#if LWIP_TCPIP_CORE_LOCKING
    UNLOCK_TCPIP_CORE();
#endif
  }
};
static wireguard_config_t wg_conf = ESP_WIREGUARD_CONFIG_DEFAULT();
static wireguard_ctx_t wg_ctx = ESP_WIREGUARD_CONTEXT_DEFAULT();
static bool wg_iniciado = false, wg_conectado = false;
static char wg_k_priv[48], wg_k_srv[48], wg_ip[16], wg_host[16];
#endif

// ¿ya hay túnel? (el saludo con tu nube salió bien hace poco)
static bool tunel_arriba() {
#if TUNEL_NUBE
  if (!wg_conectado || !wg_ctx.netif) return false;
  CandadoLwip c;
  return esp_wireguard_peer_is_up(&wg_ctx) == ESP_OK && netif_is_link_up(wg_ctx.netif);
#else
  return false;
#endif
}
static void tunel_bajar() {
  tunel_activo = false;
#if TUNEL_NUBE
  if (wg_conectado) {
    CandadoLwip c;
    esp_wireguard_disconnect(&wg_ctx);
  }
  wg_conectado = false;
#endif
}
static void tunel_guardar(const TunelCfg &c) {
  TunelCfg antes = tunel_copia();
  bool cambio = c.host != antes.host || c.puerto != antes.puerto || c.server_pub != antes.server_pub || c.ip != antes.ip;
  if (cambio) tunel_bajar();                             // con lo nuevo se vuelve a abrir
  tunel_poner(c);
  wg_nvs.putString("host", c.host); wg_nvs.putUShort("puerto", c.puerto); wg_nvs.putString("srv", c.server_pub);
  wg_nvs.putString("ip", c.ip); wg_nvs.putString("tok", c.token);      // la llave del túnel no se imprime nunca
  tunel_marcar_mal(false);
  Serial.printf("Túnel: listo para tu nube (%s:%u, IP del Pin %s)\n", c.host.c_str(), (unsigned)c.puerto, c.ip.c_str());
}
// te quitaron de tu nube: ya no se intenta (las llaves del Pin se quedan; para volver, conéctalo desde la app)
static void tunel_olvidar() {
  tunel_bajar();
  tunel_poner(TunelCfg());
  for (const char *k : {"host", "puerto", "srv", "ip", "tok"}) wg_nvs.remove(k);
  tunel_marcar_mal(false);
}
// abre el túnel (si no estaba) y espera hasta espera_ms a que tu nube conteste el saludo
static bool tunel_subir(uint32_t espera_ms) {
#if TUNEL_NUBE
  TunelCfg t = tunel_copia();
  if (WiFi.status() != WL_CONNECTED || !host_tunel_ok(t.host) || !b64_32(t.server_pub) || !ip_del_tunel(t.ip))
    return false;
  if (!tunel_llaves()) return false;
  if (!wg_conectado) {
    if (wg_nvs.getString("priv", wg_k_priv, sizeof(wg_k_priv)) != 45 || !b64_32(wg_k_priv)) {
      sodium_memzero(wg_k_priv, sizeof(wg_k_priv));
      return false;
    }
    strlcpy(wg_k_srv, t.server_pub.c_str(), sizeof(wg_k_srv));
    strlcpy(wg_ip, t.ip.c_str(), sizeof(wg_ip));
    strlcpy(wg_host, t.host.c_str(), sizeof(wg_host));
    wg_conf.private_key = wg_k_priv;
    wg_conf.public_key = wg_k_srv;
    wg_conf.preshared_key = nullptr;
    wg_conf.address = wg_ip;
    wg_conf.netmask = "255.255.255.0";                   // solo 10.77.0.0/24 va por el túnel; lo demás, por tu Wi-Fi
    wg_conf.endpoint = wg_host;
    wg_conf.port = t.puerto;
    wg_conf.listen_port = 0;                             // un puerto al azar de este lado
    wg_conf.persistent_keepalive = TUNEL_KEEPALIVE;
    esp_err_t e = ESP_OK;
    if (!wg_iniciado) {
      CandadoLwip c;
      e = esp_wireguard_init(&wg_conf, &wg_ctx);
      wg_iniciado = e == ESP_OK;
    }
    if (e == ESP_OK) {
      for (int i = 0; i < 20; i++) {                     // con una IP no hay que esperar DNS, pero por si acaso
        { CandadoLwip c; e = esp_wireguard_connect(&wg_ctx); }
        if (e != ESP_ERR_RETRY) break;
        vTaskDelay(pdMS_TO_TICKS(100));
      }
    }
    sodium_memzero(wg_k_priv, sizeof(wg_k_priv));        // la librería ya la tiene adentro; aquí no se queda
    if (e == ESP_OK) {
      CandadoLwip c;
      e = esp_wireguard_add_allowed_ip(&wg_ctx, TUNEL_IP_NUBE, "255.255.255.255");
    }
    if (e != ESP_OK) {
      Serial.printf("Túnel: no se pudo abrir (error %d)\n", (int)e);
      if (wg_ctx.netif) { CandadoLwip c; esp_wireguard_disconnect(&wg_ctx); }
      return false;
    }
    wg_conectado = true;
    Serial.printf("Túnel: saludando a tu nube en %s:%u\n", wg_host, (unsigned)t.puerto);
  }
  uint32_t t0 = millis();
  while (!tunel_arriba() && millis() - t0 < espera_ms) vTaskDelay(pdMS_TO_TICKS(200));
  return tunel_arriba();
#else
  (void)espera_ms;
  return false;
#endif
}
static String tunel_base() { return String("http://" TUNEL_IP_NUBE ":") + TUNEL_PUERTO_PUENTE; }
