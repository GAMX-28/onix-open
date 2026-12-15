// Tres cosas chiquitas para conectar el Pin, sin nada de Arduino para poder probarlas en la PC
// (pruebas/test_pin_wireguard.py de Ónix las compila y las compara con la app y con la nube):
//
// - huella_corta: la huella de la llave pública del Pin, los primeros 8 bytes del SHA-256 de la llave (sus 32 bytes)
//   en hexadecimal de 4 en 4 («A1B2 C3D4 E5F6 0718»). La enseña la pantalla del Pin y la app te pregunta si es la
//   misma: si alguien hizo una red falsa con el nombre del Pin, o se hizo pasar por tu PC, su huella no coincide. Igual
//   que pin_nube.huella_corta() y app_cel/src/huella.js. El SHA-256 va aquí mismo (chiquito) para poder probarlo en la
//   PC sin nada del ESP32.
// - clave_ap: la contraseña de la red del Pin (Onix-XXXX) mientras lo conectas, 10 letras al azar que salen en su
//   pantalla. Sin esa contraseña nadie entra a su red ni puede hacer una igual.
// - origen_de_tu_nube: si una página que le pide cosas al Pin es la app abierta desde tu nube (por http, con la IP de
//   tu nube en Tailscale o su nombre corto). Igual que origenParaElPin() de app_cel/src/huella.js.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

static int huella_b64(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}

// SHA-256 (FIPS 180-4), solo para la huella
static const uint32_t HUELLA_K[64] = {
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
static uint32_t huella_rotr(uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
static void huella_bloque(uint32_t H[8], const uint8_t *p) {
  uint32_t w[64];
  for (int i = 0; i < 16; i++)
    w[i] = ((uint32_t)p[4 * i] << 24) | ((uint32_t)p[4 * i + 1] << 16) | ((uint32_t)p[4 * i + 2] << 8) | p[4 * i + 3];
  for (int i = 16; i < 64; i++) {
    uint32_t s0 = huella_rotr(w[i - 15], 7) ^ huella_rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
    uint32_t s1 = huella_rotr(w[i - 2], 17) ^ huella_rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
    w[i] = w[i - 16] + s0 + w[i - 7] + s1;
  }
  uint32_t a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
  for (int i = 0; i < 64; i++) {
    uint32_t t1 = h + (huella_rotr(e, 6) ^ huella_rotr(e, 11) ^ huella_rotr(e, 25)) + ((e & f) ^ (~e & g)) + HUELLA_K[i] + w[i];
    uint32_t t2 = (huella_rotr(a, 2) ^ huella_rotr(a, 13) ^ huella_rotr(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
    h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
  }
  H[0] += a; H[1] += b; H[2] += c; H[3] += d; H[4] += e; H[5] += f; H[6] += g; H[7] += h;
}
static void huella_sha256(const uint8_t *datos, size_t n, uint8_t salida[32]) {
  uint32_t H[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
  size_t i = 0;
  for (; i + 64 <= n; i += 64) huella_bloque(H, datos + i);
  uint8_t ult[128];
  size_t r = n - i, total = r + 9 <= 64 ? 64 : 128;
  memset(ult, 0, sizeof(ult));
  if (r) memcpy(ult, datos + i, r);
  ult[r] = 0x80;
  uint64_t bits = (uint64_t)n * 8;
  for (int k = 0; k < 8; k++) ult[total - 1 - k] = (uint8_t)(bits >> (8 * k));
  huella_bloque(H, ult);
  if (total == 128) huella_bloque(H, ult + 64);
  for (int k = 0; k < 8; k++) {
    salida[4 * k] = (uint8_t)(H[k] >> 24); salida[4 * k + 1] = (uint8_t)(H[k] >> 16);
    salida[4 * k + 2] = (uint8_t)(H[k] >> 8); salida[4 * k + 3] = (uint8_t)H[k];
  }
}

// una llave de WireGuard en base64 (44 caracteres con un = al final) → sus 32 bytes
static bool huella_b64_32(const char *b64, uint8_t salida[32]) {
  if (!b64 || strlen(b64) != 44 || b64[43] != '=') return false;
  uint32_t acc = 0;
  int bits = 0, k = 0;
  for (int i = 0; i < 43; i++) {
    int v = huella_b64(b64[i]);
    if (v < 0) return false;
    acc = (acc << 6) | (uint32_t)v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      if (k < 32) salida[k++] = (uint8_t)(acc >> bits);
      acc &= (1u << bits) - 1;
    }
  }
  return k == 32;
}

// salida: «A1B2 C3D4 E5F6 0718» (20 bytes con el cero). false si la llave no es base64 de 32 bytes.
static const size_t HUELLA_LARGO = 20;
static bool huella_corta(const char *b64, char *salida, size_t n) {
  if (!salida || n < HUELLA_LARGO) return false;
  uint8_t llave[32], h[32];
  if (!huella_b64_32(b64, llave)) return false;
  huella_sha256(llave, sizeof(llave), h);
  static const char X[] = "0123456789ABCDEF";
  int k = 0;
  for (int i = 0; i < 8; i++) {
    if (i && i % 2 == 0) salida[k++] = ' ';
    salida[k++] = X[h[i] >> 4];
    salida[k++] = X[h[i] & 15];
  }
  salida[k] = 0;
  return true;
}

// 10 letras sin las que se confunden (i, l, o), parejas al azar: solo se usan los bytes < 230 (230 = 23 × 10).
// azar: bytes al azar del radio (esp_fill_random con el Wi-Fi prendido). false si no alcanzaron los bytes.
static const char CLAVE_AP_LETRAS[] = "abcdefghjkmnpqrstuvwxyz";
static const int CLAVE_AP_LARGO = 10;
static bool clave_ap(const uint8_t *azar, size_t n, char *salida, size_t largo) {
  if (!azar || !salida || largo < (size_t)CLAVE_AP_LARGO + 1) return false;
  int k = 0;
  for (size_t i = 0; i < n && k < CLAVE_AP_LARGO; i++) {
    if (azar[i] >= 230) continue;
    salida[k++] = CLAVE_AP_LETRAS[azar[i] % 23];
  }
  salida[k] = 0;
  return k == CLAVE_AP_LARGO;
}

// o: el encabezado Origin («http://100.64.0.10:8780», «http://onix-nube»). Solo «http://» + la IP de tu nube en
// Tailscale (100.64.0.0/10) o un nombre corto sin puntos (MagicDNS), con o sin :puerto. Nada de https, dominios
// (ni *.ts.net de otra gente), usuarios (@), rutas ni IPv6.
static bool origen_de_tu_nube(const char *o) {
  if (!o || strncmp(o, "http://", 7) != 0) return false;
  const char *h = o + 7;
  size_t n = strlen(h);
  if (!n || n > 80) return false;
  const char *dp = strrchr(h, ':');
  size_t largo = dp ? (size_t)(dp - h) : n;
  if (dp) {                                              // el puerto: de 1 a 5 números
    size_t np = strlen(dp + 1);
    if (!np || np > 5) return false;
    for (const char *q = dp + 1; *q; q++) if (*q < '0' || *q > '9') return false;
  }
  if (!largo) return false;
  bool numeros = true;
  for (size_t i = 0; i < largo; i++) if (!((h[i] >= '0' && h[i] <= '9') || h[i] == '.')) { numeros = false; break; }
  if (numeros) {                                         // una IP: 4 partes de 0 a 255
    int parte[4];
    size_t i = 0;
    for (int k = 0; k < 4; k++) {
      int v = 0, d = 0;
      while (i < largo && h[i] >= '0' && h[i] <= '9') { v = v * 10 + (h[i] - '0'); i++; if (++d > 3) return false; }
      if (!d || v > 255) return false;
      parte[k] = v;
      if (k < 3) { if (i >= largo || h[i] != '.') return false; i++; }
    }
    if (i != largo) return false;
    return parte[0] == 100 && parte[1] >= 64 && parte[1] <= 127;   // la IP de tu nube en Tailscale
  }
  for (size_t i = 0; i < largo; i++) {                   // el nombre corto de tu nube, p. ej. onix-nube
    char c = h[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-')) return false;
  }
  return true;
}
