#pragma once
// Peticiones firmadas a tu PC (v0.7.7). El token de la casa ya no viaja por tu Wi-Fi: con él y el id del Pin se saca
// una llave (HMAC-SHA256(token, "onix-pin:" + id)) que también calcula tu PC, y cada petición va firmada con ella:
//   X-Onix-Firma = HMAC(llave, MÉTODO \n RUTA \n HORA \n NONCE \n SHA256(cuerpo))
// Tu PC firma lo que contesta (X-Onix-Firma-R) y el Pin lo revisa en /pin/estado, que es de donde salen las órdenes.
// Una vez que vio una respuesta firmada, ya no acepta respuestas sin firma: alguien en tu Wi-Fi que se haga pasar por
// tu PC no se queda con nada y no le puede dar órdenes. Por el túnel de la nube no cambia nada (ya va por WireGuard).
// Del lado de la PC: nucleo/pin_firma.py.
#include "mbedtls/md.h"
#include "mbedtls/sha256.h"
#include "esp_random.h"
#include <time.h>

static const char *SHA_VACIO = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855";
static uint8_t llave_pin[32];
static String llave_de;                                  // el token con el que se calculó (si cambia, se recalcula)
static bool pc_firma = false;                            // ya vi a mi PC firmar: sin firma ya no se acepta nada
static uint32_t legado_hasta = 0;                        // una PC con Ónix viejo: el token en claro por 10 min

static void a_hex(const uint8_t *b, int n, char *out) {
  static const char *H = "0123456789abcdef";
  for (int i = 0; i < n; i++) { out[2 * i] = H[b[i] >> 4]; out[2 * i + 1] = H[b[i] & 15]; }
  out[2 * n] = 0;
}
static void sha_hex(const uint8_t *d, size_t n, char out[65]) {
  uint8_t h[32]; mbedtls_sha256(d, n, h, 0); a_hex(h, 32, out);
}
static bool llave_lista() {
  if (!g_token.length() || !pin_id.length()) return false;
  if (llave_de != g_token) {
    String m = "onix-pin:" + pin_id;
    mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), (const uint8_t *)g_token.c_str(), g_token.length(),
                    (const uint8_t *)m.c_str(), m.length(), llave_pin);
    llave_de = g_token;
  }
  return true;
}
static String hmac_hex(const String &msg) {
  uint8_t h[32]; char out[65];
  mbedtls_md_hmac(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256), llave_pin, 32, (const uint8_t *)msg.c_str(), msg.length(), h);
  a_hex(h, 32, out);
  return String(out);
}
// ¿esta petición va firmada? (por el túnel no; con una PC vieja tampoco, mientras dure el permiso)
static bool usar_firma() {
  if (en_nube && tunel_activo) return false;
  if (!llave_lista()) return false;
  return pc_firma || (int32_t)(millis() - legado_hasta) >= 0;
}
static String nuevo_nonce() {
  char n[17]; sprintf(n, "%08lx%08lx", (unsigned long)esp_random(), (unsigned long)esp_random()); return String(n);
}
// pone la autorización en la petición; regresa el nonce si fue firmada (para revisar la respuesta) o "" si no
static String autorizar(HTTPClient &h, const char *metodo, const String &ruta, const char *cuerpo_sha) {
  if (!usar_firma()) { h.addHeader("X-Onix-Token", tok()); return String(""); }
  String nonce = nuevo_nonce(), ts = String((unsigned long)time(nullptr));
  h.addHeader("X-Onix-Pin", pin_id);
  h.addHeader("X-Onix-Ts", ts);
  h.addHeader("X-Onix-Nonce", nonce);
  h.addHeader("X-Onix-Firma", hmac_hex(String(metodo) + "\n" + ruta + "\n" + ts + "\n" + nonce + "\n" + cuerpo_sha));
  return nonce;
}
static String autorizar(HTTPClient &h, const char *metodo, const String &ruta, const uint8_t *cuerpo, size_t n) {
  char s[65]; sha_hex(cuerpo, n, s); return autorizar(h, metodo, ruta, s);
}
static String autorizar(HTTPClient &h, const char *metodo, const String &ruta, const String &cuerpo) {
  return autorizar(h, metodo, ruta, (const uint8_t *)cuerpo.c_str(), cuerpo.length());
}
// para el reproductor de audio, que no pone encabezados: la firma va en la dirección
static String query_firmada(const String &ruta) {
  if (!usar_firma()) return "?t=" + tok();
  String nonce = nuevo_nonce(), ts = String((unsigned long)time(nullptr));
  String f = hmac_hex("GET\n" + ruta + "\n" + ts + "\n" + nonce + "\n" + SHA_VACIO);
  return "?t=s1." + pin_id + "." + ts + "." + nonce + "." + f;
}
static bool respuesta_firmada(const String &nonce, const String &cuerpo, const String &firma_r) {
  if (firma_r.length() != 64 || !llave_lista()) return false;
  char s[65]; sha_hex((const uint8_t *)cuerpo.c_str(), cuerpo.length(), s);
  String bien = hmac_hex("R\n" + nonce + "\n" + s);
  uint8_t dif = 0;                                       // comparación sin atajos (mismo tiempo siempre)
  for (int i = 0; i < 64; i++) dif |= (uint8_t)(bien[i] ^ tolower(firma_r[i]));
  return dif == 0;
}
