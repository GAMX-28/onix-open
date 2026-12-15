#pragma once
// Pines de cada placa. La Fase 1 usa los mismos GPIO que la placa M6.9 donde se puede, para que el código no cambie.

#if defined(PLACA_M69)
  // ---- Ónix Pin M6.9 (tabla de GPIO del esquemático M6.9)
  #define AUD_BCLK    9
  #define AUD_LRC     10
  #define AUD_DOUT    11
  #define AMP_SD      12      // MAX98357A: alto = prendido
  #define MIC_PDM     1       // 4 micrófonos IM73D122 en PDM
  #define MIC_CLK     6       // PDM_CLK_3V3 (pasa por el buffer U6)
  #define MIC_DATA    7       // PDM_DATA_A (MK1 + MK2); el bus B (MK3 + MK4) va en GPIO8
  #define MIC_WS      -1
  #define LCD_CS      13
  #define LCD_MOSI    14
  #define LCD_SCK     15
  #define LCD_DC      16
  #define LCD_RST     17
  #define LCD_TE      18
  #define LCD_SWIRE   21      // pasa por U16 a 1.8 V; solo llega al panel si se monta R30
  #define AMOLED_EN   48      // enable de la fuente ELVDD/ELVSS (TP16 en EVT)
  #define LCD_BL      -1      // AMOLED: no tiene luz de fondo
  #define LCD_W       390
  #define LCD_H       390
  #define ENC_SDA     43      // MT6701 (corona), dirección 0x06
  #define ENC_SCL     44
  #define ENC_MT6701  1
  #define PMU_SDA     4       // AXP2101, dirección 0x34
  #define PMU_SCL     5
  #define PMU_IRQ     1       // el botón de la corona entra por el AXP (PWRON) y avisa por IRQ
  #define PIN_MUTE    2       // MUTE_SENSE: alto = micrófonos apagados por el switch
  #define MUTE_NIVEL  HIGH
  #define PIN_HABLAR  0       // BOOT (en la placa final se habla con la corona, ver leer_boton())
  #define EMMC_CLK    38      // eMMC por SDMMC de 4 bits: las grabaciones largas (modo Plaud)
  #define EMMC_CMD    39
  #define EMMC_D0     40
  #define EMMC_D1     41
  #define EMMC_D2     42
  #define EMMC_D3     47
#elif defined(PLACA_PROTO) && defined(PROTO_ZERO) && PROTO_ZERO
  // ---- El Pin armado a mano: Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, 4 MB de flash y 2 MB de PSRAM), pantalla
  // redonda GC9A01, micrófono INMP441, encoder EC11 suelto (sin plaquita) y batería con TP4056. Sin bocina.
  // Todo se suelda a las dos orillas de la placa (GP1 a GP13, TX y RX); los pads de abajo no se usan.
  // Ver CONEXIONES-ZERO.md.
  #define AUD_BCLK    39      // no hay amplificador: son pads de abajo, sin soldar
  #define AUD_LRC     40
  #define AUD_DOUT    41
  #define AMP_SD      42
  #define MIC_PDM     0
  #define MIC_ANALOG  0
  #define BAT_ADC_GPIO 1      // GP1: mitad del divisor de la batería (dos de 100 kΩ), ADC1 canal 0
  #define BAT_FACTOR  2.0f
  #define PIN_MUTE    2       // GP2: switch deslizable a GND = mute (si no lo pones, no pasa nada)
  #define MUTE_NIVEL  LOW
  #define PIN_GRABAR  3       // GP3: botón aparte a GND, un toque empieza o marca la grabación larga
  #define ENC_KY040   1       // la corona: encoder EC11 (A y B a GND por su pata de en medio, con el pull-up del chip)
  // van cruzadas a propósito: armado como dice CONEXIONES-ZERO.md, la perilla giraba al revés
  #define ENC_CLK     5       // GP5: una orilla del lado de tres patas del encoder
  #define ENC_DT      4       // GP4: la otra orilla
  #define PIN_HABLAR  6       // GP6: el botón del encoder (su otra pata a GND)
  #define PIN_HABLAR2 0       // el BOOT de la placa también sirve
  #define MIC_CLK     7       // GP7: SCK del INMP441
  #define MIC_WS      8       // GP8: WS del INMP441
  #define MIC_DATA    9       // GP9: SD del INMP441 (su L/R va a GND)
  #define LCD_OLED    0
  #define LCD_CS      10      // GP10
  #define LCD_MOSI    11      // GP11: SDA de la pantalla
  #define LCD_SCK     12      // GP12: SCL de la pantalla
  #define LCD_DC      13      // GP13
  #define LCD_RST     44      // el pad RX de la placa
  #define LCD_BL      43      // el pad TX: BLK de la pantalla (si la tuya no trae ese pin, no pasa nada)
  #define LCD_TE      -1
  #define LCD_SWIRE   -1
  #define AMOLED_EN   -1
  #define LCD_W       240
  #define LCD_H       240
  #define ENC_MT6701  0
  #define PMU_IRQ     -1
  #define PIN_LED_RGB 21      // el LED de la placa: prende mientras graba
  #define VOL_MAX     13
  #define TIENE_BOCINA 0
  #define MANOS_LIBRES 1      // oye todo el tiempo: «Ónix, ...» sin apretar nada
  #define VOZ_MAX_SEG 15      // con 2 MB de PSRAM: hasta 15 s por vez (en la de 8 MB son 30)
  #define TROZO_SEG   5       // y la grabación larga se guarda en pedazos de 5 s (en la de 8 MB, de 10)
#elif defined(PLACA_PROTO)
  // ---- Prototipo en protoboard: ESP32-S3 N16R8 + KY-040 (ver CONEXIONES-PROTO.md).
  // Las piezas nuevas se prenden de una en una con estos tres interruptores (1 = la tienes conectada).
  // Pines elegidos para que la pantalla OLED y el MAX4466 puedan seguir conectados mientras pruebas lo nuevo.
  #ifndef PROTO_REDONDA
    #define PROTO_REDONDA 0   // 1 = pantalla redonda GC9A01 a color (240x240) en vez de la OLED
  #endif
  #ifndef PROTO_INMP441
    #define PROTO_INMP441 0   // 1 = micrófono INMP441 (I2S, sin zumbido) en vez del MAX4466
  #endif
  #ifndef PROTO_BOCINA
    #define PROTO_BOCINA 0    // 1 = amplificador MAX98357A + bocina: el Pin habla él solo
  #endif
  #define AUD_BCLK    39      // amplificador MAX98357A: fila de abajo
  #define AUD_LRC     40
  #define AUD_DOUT    41
  #define AMP_SD      42      // alto = prendido
  #define MIC_PDM     0
  #if PROTO_INMP441
    #define BAT_ADC_GPIO 1    // libre sin el MAX4466: divisor de la batería (dos de 3 kΩ), ADC1 canal 0
    #define BAT_FACTOR  2.0f
    #define MIC_ANALOG 0
    #define MIC_CLK   15      // SCK del INMP441
    #define MIC_WS    16      // WS del INMP441
    #define MIC_DATA  17      // SD del INMP441 (su L/R va a GND)
  #else
    #define MIC_ANALOG  1     // MAX4466: salida analógica a un pin del ADC1
    #define MIC_ADC_GPIO 1    // GPIO1 = ADC1 canal 0
    #define MIC_CLK     -1
    #define MIC_WS      -1
    #define MIC_DATA    -1
  #endif
  #if PROTO_REDONDA
    #define LCD_OLED    0
    #define LCD_CS      10
    #define LCD_MOSI    11    // SDA de la pantalla
    #define LCD_SCK     12    // SCL de la pantalla
    #define LCD_DC      13
    #define LCD_RST     14
    #define LCD_BL      21    // BLK (si tu pantalla no trae ese pin, no pasa nada: se queda prendida)
  #else
    #define LCD_OLED    1     // OLED 1.3" 128x64 (SH1106) por I2C
    #define OLED_SSD1306 0    // pon 1 si tu OLED es SSD1306 (se ve corrida o con basura a un lado)
    #define OLED_GIRAR  1     // 1 = la OLED va de cabeza en la protoboard (pines abajo); 0 = derecha
    #define OLED_SDA    8
    #define OLED_SCL    9
    #define LCD_CS      -1
    #define LCD_MOSI    -1
    #define LCD_SCK     -1
    #define LCD_DC      -1
    #define LCD_RST     -1
    #define LCD_BL      -1
  #endif
  #define LCD_TE      -1
  #define LCD_SWIRE   -1
  #define AMOLED_EN   -1
  #define LCD_W       240     // la redonda es 240x240; para la OLED se dibuja igual y se encoge
  #define LCD_H       240
  #define ENC_KY040   1       // corona = encoder KY-040
  #define ENC_CLK     4
  #define ENC_DT      5
  #define ENC_MT6701  0
  #define PMU_IRQ     -1
  #define PIN_MUTE    2       // switch a GND = mute (opcional)
  #define MUTE_NIVEL  LOW
  #define PIN_HABLAR  6       // botón del KY-040 (SW): mantenlo apretado mientras hablas
  #define PIN_HABLAR2 0       // el BOOT de la placa también sirve
  #define PIN_GRABAR  38      // botón aparte (opcional): un toque empieza o para la grabación larga
  #define VOL_MAX     13      // tope para una bocina chica (de 0 a 21)
  #define TIENE_BOCINA PROTO_BOCINA
  #define MANOS_LIBRES 1      // oye todo el tiempo: «Ónix, ...» sin apretar nada (el botón sigue funcionando igual)
#else
  // ---- Fase 1: ESP32-S3 DevKitC-1 N8R8 + módulos (ver CONEXIONES.md)
  #define AUD_BCLK    9
  #define AUD_LRC     10
  #define AUD_DOUT    11
  #define AMP_SD      12      // pin SD del módulo MAX98357A
  #define MIC_PDM     0       // INMP441 es I2S normal
  #define MIC_CLK     6       // SCK del INMP441
  #define MIC_WS      8       // WS del INMP441
  #define MIC_DATA    7       // SD del INMP441 (L/R a GND)
  #define LCD_CS      13
  #define LCD_MOSI    14
  #define LCD_SCK     15
  #define LCD_DC      16
  #define LCD_RST     17
  #define LCD_TE      -1
  #define LCD_SWIRE   -1
  #define AMOLED_EN   -1
  #define LCD_BL      21
  #define LCD_W       240
  #define LCD_H       240
  #define ENC_SDA     4       // AS5600 (corona de prueba), dirección 0x36
  #define ENC_SCL     5
  #define ENC_MT6701  0
  #define PMU_IRQ     -1
  #define PIN_MUTE    2       // switch a GND = mute
  #define MUTE_NIVEL  LOW
  #define PIN_HABLAR  0       // botón BOOT de la DevKit: mantenlo apretado mientras hablas
#endif

// valores por defecto para las placas que no los cambian
#ifndef MIC_ANALOG
  #define MIC_ANALOG 0
#endif
#ifndef ENC_KY040
  #define ENC_KY040 0
#endif
#ifndef LCD_OLED
  #define LCD_OLED 0
#endif
#ifndef LCD_ST7789
  #define LCD_ST7789 0
#endif
#ifndef PIN_HABLAR2
  #define PIN_HABLAR2 -1
#endif
#ifndef PIN_GRABAR
  #define PIN_GRABAR -1
#endif
#ifndef BAT_ADC_GPIO
  #define BAT_ADC_GPIO -1
  #define BAT_FACTOR 2.0f
#endif
#ifndef MANOS_LIBRES
  #define MANOS_LIBRES 0
#endif
#ifndef TIENE_BOCINA
  #define TIENE_BOCINA 1
#endif
#ifndef VOL_MAX
  #define VOL_MAX 21
#endif
#ifndef PROTO_ZERO
  #define PROTO_ZERO 0
#endif
#ifndef VOZ_MAX_SEG
  #define VOZ_MAX_SEG 30
#endif
#ifndef TROZO_SEG
  #define TROZO_SEG 10
#endif
#if !defined(PIN_LED_RGB) && defined(PLACA_PROTO) && defined(RGB_BUILTIN)
  #define PIN_LED_RGB RGB_BUILTIN
#endif
