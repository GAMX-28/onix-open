#pragma once
// Panel AUO X120BLN02 (DM-OLED12-667), 1.2" redondo 390×390, driver W022 (familia RM67162), SPI de 4 hilos.
// Comandos DCS estándar (SLPOUT, COLMOD, CASET/RASET, RAMWR, brillo 0x51). Si DisplayModule manda un código de
// arranque propio del panel (páginas de fabricante), se pega en INIT_PROVEEDOR y corre antes de SLPOUT.
// Secuencia de encendido según AUO: VDDIO 1.8 V → VCI 3.3 V → RESX alto → SLPOUT → ELVDD/ELVSS → DISPON.
#include <Arduino_GFX_Library.h>
#include "axp2101.h"

#ifndef PANEL_X_OFF
#define PANEL_X_OFF 0      // si la imagen sale corrida, el driver tiene más columnas que el vidrio (se ajusta con la muestra)
#endif
#ifndef PANEL_Y_OFF
#define PANEL_Y_OFF 0
#endif

static const uint8_t INIT_PROVEEDOR[] = {
  BEGIN_WRITE,
  // (vacío hasta tener el código de DisplayModule)
  END_WRITE};

class Panel_W022 : public Arduino_TFT {
public:
  Panel_W022(Arduino_DataBus *bus, int8_t rst, int8_t en_amoled, int8_t swire)
      : Arduino_TFT(bus, rst, 0, false, 390, 390, PANEL_X_OFF, PANEL_Y_OFF, PANEL_X_OFF, PANEL_Y_OFF), _en(en_amoled), _swire(swire) {}

  bool begin(int32_t speed = 40000000) override {
    if (_en >= 0) { pinMode(_en, OUTPUT); digitalWrite(_en, LOW); }
    if (_swire >= 0) { pinMode(_swire, OUTPUT); digitalWrite(_swire, LOW); }
    if (_rst >= 0) { pinMode(_rst, OUTPUT); digitalWrite(_rst, LOW); }
    axp::riel(axp::RIEL_VDDIO, true); delay(2);   // 1) VDDIO (también prende los buffers)
    axp::riel(axp::RIEL_VCI, true); delay(10);    // 2) VCI
    return Arduino_TFT::begin(speed);              // 3) reset + tftInit()
  }

  void setRotation(uint8_t r) override {
    Arduino_TFT::setRotation(r);
    static const uint8_t M[4] = {0x00, 0x60, 0xC0, 0xA0};   // MADCTL: normal, MX|MV, MX|MY, MY|MV
    _bus->beginWrite(); _bus->writeC8D8(0x36, M[_rotation & 3]); _bus->endWrite();
  }

  void writeAddrWindow(int16_t x, int16_t y, uint16_t w, uint16_t h) override {
    if (x != _currentX || w != _currentW) { _currentX = x; _currentW = w; x += _xStart; _bus->writeC8D16D16(0x2A, x, x + w - 1); }
    if (y != _currentY || h != _currentH) { _currentY = y; _currentH = h; y += _yStart; _bus->writeC8D16D16(0x2B, y, y + h - 1); }
    _bus->writeCommand(0x2C);
  }

  void invertDisplay(bool i) override { _bus->sendCommand(i ? 0x21 : 0x20); }
  void displayOn() override {
    _bus->sendCommand(0x11); delay(120);
    if (_en >= 0) { digitalWrite(_en, HIGH); delay(20); }  // ELVDD/ELVSS
    _bus->sendCommand(0x29);
  }
  void displayOff() override {
    _bus->sendCommand(0x28); delay(20);
    if (_en >= 0) digitalWrite(_en, LOW);
    _bus->sendCommand(0x10); delay(120);
  }
  // apaga todo el panel (sueño profundo): orden inverso al encendido
  void apagar() {
    displayOff();
    if (_rst >= 0) digitalWrite(_rst, LOW);
    axp::riel(axp::RIEL_VCI, false); delay(2);
    axp::riel(axp::RIEL_VDDIO, false);
  }
  void brillo(uint8_t b) { _bus->beginWrite(); _bus->writeC8D8(0x51, b); _bus->endWrite(); }

  // Solo si se monta R30: el MCU programa ELVSS por SWIRE (n pulsos, el significado depende de la fuente AMOLED)
  void swire_pulsos(uint8_t n) {
    if (_swire < 0) return;
    for (uint8_t k = 0; k < n; k++) { digitalWrite(_swire, LOW); delayMicroseconds(5); digitalWrite(_swire, HIGH); delayMicroseconds(5); }
  }

protected:
  void tftInit() override {
    if (_rst >= 0) { digitalWrite(_rst, HIGH); delay(10); digitalWrite(_rst, LOW); delay(10); digitalWrite(_rst, HIGH); delay(120); }
    else { _bus->sendCommand(0x01); delay(120); }
    _bus->batchOperation(INIT_PROVEEDOR, sizeof(INIT_PROVEEDOR));
    static const uint8_t ops[] = {
      BEGIN_WRITE,
      WRITE_C8_D8, 0x3A, 0x55,   // RGB565
      WRITE_C8_D8, 0x35, 0x00,   // TE prendido (V-blank)
      WRITE_C8_D8, 0x53, 0x20,   // control de brillo
      WRITE_C8_D8, 0x51, 0x00,   // arranca en negro, se sube cuando ya hay imagen
      END_WRITE};
    _bus->batchOperation(ops, sizeof(ops));
    displayOn();
  }

private:
  int8_t _en, _swire;
};
