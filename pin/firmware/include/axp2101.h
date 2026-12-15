#pragma once
// AXP2101 de la placa M6.9: arranque seguro y rieles de la pantalla.
// El AXP2101 "genérico" prende solo DCDC1–4, ALDO1, ALDO3, BLDO1 y CPUSLDO con voltajes de fábrica (OTP).
// En la M6.9 solo se usa DCDC1 (3.3 V del sistema); DCDC2–4, ALDO1, BLDO1 y CPUSLDO llevan su LC/capacitor
// para no disparar el UVP al arrancar y aquí se apagan. Los registros salen de la hoja de datos V1.4 y de la
// investigación del proyecto; se confirman con axp_volcar() en la primera placa antes de confiar en ellos.
#include <Arduino.h>
#include <Wire.h>

#define AXP_DIR 0x34

namespace axp {
static TwoWire *bus = &Wire;

static bool escribir(uint8_t reg, uint8_t v) {
  bus->beginTransmission(AXP_DIR); bus->write(reg); bus->write(v);
  return bus->endTransmission() == 0;
}
static int leer(uint8_t reg) {
  bus->beginTransmission(AXP_DIR); bus->write(reg);
  if (bus->endTransmission(false)) return -1;
  if (bus->requestFrom(AXP_DIR, 1) != 1) return -1;
  return bus->read();
}
static bool bits(uint8_t reg, uint8_t mascara, bool prender) {
  int v = leer(reg); if (v < 0) return false;
  return escribir(reg, prender ? (v | mascara) : (v & ~mascara));
}

// ---- registros
enum : uint8_t {
  R_COMUN = 0x10,      // bit0 = apagar todo por software (el botón lo vuelve a prender)
  R_IINLIM = 0x16,     // límite de corriente de VBUS: 1 = 500 mA
  R_APAGAR_POR = 0x22, // bit1 = mantener PWRON más de OFFLEVEL apaga todo (el seguro si el programa se congela)
  R_PWRON_T = 0x27,    // [5:4] IRQLEVEL (pulsación larga) 1/1.5/2/2.5 s, [3:2] OFFLEVEL 4/6/8/10 s, [1:0] ONLEVEL 128 ms/512 ms/1/2 s
  R_DC_UVP = 0x23,     // bit n = UVP de DCDC(n+1) apaga todo
  R_INTEN2 = 0x41,     // bit3 = IRQ de pulsación corta de PWRON, bit2 = larga, bit1 = se apretó, bit0 = se soltó
  R_INTSTS2 = 0x49,    // bit3 = hubo pulsación corta, bit2 = larga (se borran escribiendo 1)
  R_TS_CTRL = 0x50,
  R_TS_HTF = 0x54, R_TS_LTF = 0x55,
  R_ICC = 0x62,        // corriente de carga: 0x09 = 300 mA
  R_CV = 0x64,         // voltaje final: 0x03 = 4.20 V (la celda es HV 4.35 V, se queda en 4.2 hasta que Grepow confirme)
  R_DC_ONOFF = 0x80,   // bit0..4 = DCDC1..5
  R_DC1_V = 0x82,
  R_LDO_ONOFF0 = 0x90, // bit0 ALDO1, 1 ALDO2, 2 ALDO3, 3 ALDO4, 4 BLDO1, 5 BLDO2, 6 CPUSLDO, 7 DLDO1
  R_LDO_ONOFF1 = 0x91, // bit0 DLDO2
  R_ALDO1_V = 0x92,    // ALDO1..4 = 0x92..0x95, BLDO1/2 = 0x96/0x97: 0.5–3.5 V en pasos de 100 mV
};
enum : uint8_t { ALDO1 = 1 << 0, ALDO2 = 1 << 1, ALDO3 = 1 << 2, ALDO4 = 1 << 3, BLDO1 = 1 << 4, BLDO2 = 1 << 5, CPUSLDO = 1 << 6, DLDO1 = 1 << 7 };

static uint8_t ldo_mv(uint16_t mv) { return (uint8_t)((constrain(mv, 500, 3500) - 500) / 100); }

// Rieles de la M6.9
static const uint8_t RIEL_MIC = ALDO2;    // +1V8_MIC_SRC, 1.8 V (pasa por el switch de mute)
static const uint8_t RIEL_CORONA = ALDO3; // +3V3_ENC, 3.3 V (MT6701)
static const uint8_t RIEL_VCI = ALDO4;    // +3V3_DISP, VCI del panel
static const uint8_t RIEL_VDDIO = BLDO2;  // +1V8_DISP, VDDIO del panel y de los buffers U14–U17

// Imprime los registros importantes: la primera placa se arranca con esto para ver el OTP real.
static void volcar(Stream &s) {
  const uint8_t regs[] = {0x00, 0x03, 0x10, 0x16, 0x22, 0x27, 0x49, 0x18, 0x23, 0x24, 0x40, 0x41, 0x42, 0x50, 0x54, 0x55, 0x61, 0x62, 0x64,
                          0x80, 0x82, 0x83, 0x84, 0x85, 0x86, 0x90, 0x91, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98, 0x99, 0x9A};
  for (uint8_t r : regs) { int v = leer(r); s.printf("AXP %02X = %s%02X\n", r, v < 0 ? "ERR " : "", v < 0 ? 0 : v); }
}

// Lo primero que corre en setup(): deja el PMIC en un estado conocido.
static bool iniciar(TwoWire &w, Stream *log = nullptr) {
  bus = &w;
  if (leer(0x03) < 0) { if (log) log->println("AXP2101 no contesta en 0x34"); return false; }
  if (log) volcar(*log);
  bool ok = true;
  ok &= bits(R_DC_UVP, 0x0E, false);              // sin UVP en DCDC2–4: se van a apagar y no deben tumbar el sistema
  ok &= escribir(R_DC1_V, 18);                    // DCDC1 = 1.5 V + 18 × 0.1 = 3.3 V
  ok &= escribir(R_DC_ONOFF, 0x01);               // solo DCDC1
  ok &= escribir(R_ALDO1_V + 1, ldo_mv(1800));    // ALDO2 micrófonos
  ok &= escribir(R_ALDO1_V + 2, ldo_mv(3300));    // ALDO3 corona
  ok &= escribir(R_ALDO1_V + 3, ldo_mv(3300));    // ALDO4 VCI panel
  ok &= escribir(R_ALDO1_V + 5, ldo_mv(1800));    // BLDO2 VDDIO panel
  ok &= escribir(R_LDO_ONOFF0, RIEL_CORONA | RIEL_MIC);   // micros y corona; lo demás apagado (ALDO1, BLDO1, CPUSLDO, DLDO1)
  ok &= bits(R_LDO_ONOFF1, 0x01, false);          // DLDO2 apagado
  ok &= escribir(R_IINLIM, 0x01);                 // USB a 500 mA como máximo
  ok &= escribir(R_ICC, 0x09);                    // carga a 300 mA
  ok &= escribir(R_CV, 0x03);                     // hasta 4.20 V
  ok &= escribir(R_TS_CTRL, 0x0E);                // NTC 10 k del pack
  ok &= escribir(R_TS_HTF, 0x29);
  ok &= escribir(R_TS_LTF, 0x7B);
  // la corona: larga a los 2.5 s (grabar), se prende con 1 s apretada y a los 10 s apaga todo aunque el programa
  // esté congelado (como forzar el apagado de un cel)
  int t27 = leer(R_PWRON_T);
  if (t27 >= 0) ok &= escribir(R_PWRON_T, (t27 & 0xC0) | (0x3 << 4) | (0x3 << 2) | 0x2);
  ok &= bits(R_APAGAR_POR, 0x02, true);
  ok &= bits(R_INTEN2, 0x0F, true);               // IRQ por pulsación corta, larga, al apretar y al soltar
  escribir(R_INTSTS2, 0xFF);                      // borra lo que quedó del arranque
  if (log) log->printf("AXP2101 configurado %s\n", ok ? "bien" : "CON ERRORES");
  return ok;
}

static void riel(uint8_t cual, bool prender) { bits(R_LDO_ONOFF0, cual, prender); }

// Apaga todo el Pin (sigue cargando si está conectado). Se prende manteniendo la corona 1 s.
static void apagar() { escribir(R_INTSTS2, 0xFF); bits(R_COMUN, 0x01, true); }

// true si hubo pulsación corta desde la última vez (la borra)
static bool pulsacion_corta() {
  int v = leer(R_INTSTS2); if (v < 0 || !(v & 0x08)) return false;
  escribir(R_INTSTS2, 0x08); return true;
}
// Lo que pasó con el botón desde la última vez (y lo borra): CORTA y/o LARGA.
// Los bits salen de la hoja de datos (IRQ2: bit3 corta, bit2 larga); se confirman con volcar() en la primera placa.
// APRIETA / SUELTA: los bordes del botón (PWRON baja al apretar). Con ellos el Pin mide él mismo cuánto lo mantienes.
enum : uint8_t { CORTA = 0x08, LARGA = 0x04, APRIETA = 0x02, SUELTA = 0x01 };
static uint8_t boton() {
  int v = leer(R_INTSTS2); if (v < 0) return 0;
  uint8_t e = v & (CORTA | LARGA | APRIETA | SUELTA);
  if (e) escribir(R_INTSTS2, e);
  return e;
}
}  // namespace axp
