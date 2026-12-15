#pragma once
// Firma de las actualizaciones por Wi-Fi (OTA). La PC que compila el firmware tiene una llave privada Ed25519
// (~/.onix/firma_pin.key) y, antes de compilar, escribe su llave pública en include/llave_firma.h. Así el firmware
// que sale trae esa llave adentro y, a partir de ahí, solo acepta firmwares firmados por esa PC.
//
// Lo que se firma: "onix-pin-firmware\n<bytes>\n<sha256 en hex>\n". El SHA-256 se calcula mientras se baja, así que
// el binario que se escribe en la otra partición es exactamente el que la PC firmó.
//
// Límites: no es Secure Boot (eso va en eFuses y es la fase 3). Quien tenga el Pin en la mano y un cable USB puede
// cargarle lo que quiera. Esto cierra el camino de la red: alguien en tu Wi-Fi que se haga pasar por tu PC ya no
// puede mandarle un firmware suyo.
#include <Arduino.h>

#if __has_include("llave_firma.h")
  #include "llave_firma.h"                       // static const uint8_t LLAVE_FIRMA[32]
  #include <sodium.h>
  #define FIRMA_PIN 1

static int hex_a_bytes(const String &hex, uint8_t *out, int n) {
  if ((int)hex.length() != 2 * n) return -1;
  for (int i = 0; i < n; i++) {
    char par[3] = {hex[2 * i], hex[2 * i + 1], 0};
    char *fin = nullptr;
    long v = strtol(par, &fin, 16);
    if (fin != par + 2) return -1;
    out[i] = (uint8_t)v;
  }
  return n;
}

// true solo si `firma_hex` (128 caracteres) es una firma válida de LLAVE_FIRMA sobre ese tamaño y ese SHA-256
static bool firma_valida(const String &firma_hex, int n, const char *sha_hex) {
  uint8_t firma[64];
  if (hex_a_bytes(firma_hex, firma, 64) != 64) return false;
#if TUNEL_NUBE
  if (!tunel_sodium()) return false;
#endif
  String msg = String("onix-pin-firmware\n") + String(n) + "\n" + String(sha_hex) + "\n";
  return crypto_sign_verify_detached(firma, (const unsigned char *)msg.c_str(), msg.length(), LLAVE_FIRMA) == 0;
}
#else
  #warning "Sin include/llave_firma.h: este firmware acepta actualizaciones por Wi-Fi SIN firma"
  #define FIRMA_PIN 0
static bool firma_valida(const String &, int, const char *) { return true; }
#endif
