# El hardware

Hay tres Pin. El prototipo en protoboard, que es donde se prueba todo. El Pin armado a mano con una placa chiquita (la ESP32-S3-Zero), que es nuevo en la 0.9.0. Y la placa M6.9L del Pin final, que está ruteada pero todavía no se puede mandar a hacer. Los GPIO de la Fase 1 son los mismos de la M6.9 donde se puede, para que el firmware cambie lo mínimo.

## El prototipo (protoboard)

Todo va a 3.3 V. El riel + es el 3V3 de la placa y el riel − es GND; solo el amplificador va a 5 V. Las piezas nuevas (pantalla redonda, INMP441 y amplificador) usan pines que no chocan con la OLED ni con el MAX4466, así que se prueban de una en una con el entorno `onix-proto-nuevo` o con los interruptores de `pines.h` (`PROTO_REDONDA`, `PROTO_INMP441`, `PROTO_BOCINA`). Está en `CONEXIONES-PROTO.md`.

|: 28 28 44
| Pieza | Pin de la pieza | Va a |
| OLED 1.3" SH1106 (I2C 0x3C o 0x3D) | SDA / SCK / GND / VDD | GPIO 8 / GPIO 9 / riel − / riel + |
| Perilla KY-040 | CLK / DT / SW / + / GND | GPIO 4 / GPIO 5 / GPIO 6 / riel + / riel − |
| Micrófono MAX4466 | OUT / VCC / GND | GPIO 1 (ADC1 canal 0) / riel + / riel − |
| Botón de grabar | Sus dos patas | GPIO 38 y GND |
| Switch de mute (opcional) | Pata de en medio / orilla | GPIO 2 / GND (a GND es mute) |
| Pantalla redonda GC9A01 | SCL / SDA / CS / DC / RST / BLK | GPIO 12 / 11 / 10 / 13 / 14 / 21, VCC a 3V3 |
| Micrófono INMP441 | SCK / WS / SD / L/R | GPIO 15 / 16 / 17 / GND (obligatorio), VDD a 3V3 |
| Amplificador MAX98357A | BCLK / LRC / DIN / SD / VIN | GPIO 39 / 40 / 41 / 42 / 5V; luego `voz_en_pc` en false |

Si la OLED se ve corrida 2 pixeles o con basura a un lado es una SSD1306: `OLED_SSD1306 1` en pines.h.

**La batería** (desde el firmware 0.7.7, con el entorno `onix-proto-nuevo`). Una celda de 3.7 V y 400 mAh con un cargador USB-C TP4056 con protección: la batería a B+ y B− del cargador, OUT+ al pin 5V de la placa y OUT− a GND. Para que el Pin sepa cuánta le queda, dos resistencias de 3 kΩ en serie entre OUT+ y GND, con el punto de en medio a GPIO 1, que queda libre al usar el INMP441. Sin las resistencias no pasa nada: Configuración dice «sin medidor».

## El Pin armado a mano (ESP32-S3-Zero)

Es el Pin chico: una Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, con 4 MB de flash y 2 MB de PSRAM), la pantalla redonda GC9A01, el micrófono INMP441, un encoder EC11 suelto como corona, un botón para grabar y la batería con su TP4056. Sin bocina. Se compila con el entorno `onix-zero`; los pines están en el bloque `PROTO_ZERO` de `include/pines.h` y el diagrama en `CONEXIONES-ZERO.md`. Todo se suelda a las dos orillas de la placa, a los pines marcados GP1 a GP13, TX y RX; los pads de abajo no se usan.

|: 16 42 42
| En la Zero | Va a | Notas |
| 3V3 | VCC de la pantalla y VDD del micrófono | Los dos se alimentan de aquí |
| GND | GND de todo | Pantalla, micrófono, encoder, botón, divisor y TP4056 |
| 5V | La pata de en medio del switch deslizable | Ese switch prende y apaga el Pin |
| GP1 | La unión de las dos resistencias de 100 kΩ | Mide la batería (`BAT_ADC_GPIO`) |
| GP2 | Libre | Aquí puede ir un switch de mute a GND |
| GP3 | Una pata del botón de grabar | La otra a GND (`PIN_GRABAR`) |
| GP4, GP5 | Patas A y B del encoder | Lado de tres patas; la de en medio a GND |
| GP6 | El botón del encoder | Lado de dos patas; la otra a GND (`PIN_HABLAR`) |
| GP7, GP8, GP9 | SCK, WS y SD del micrófono | Su L/R va a GND |
| GP10, GP11, GP12, GP13 | CS, SDA, SCL y DC de la pantalla | |
| RX, TX | RST y BLK de la pantalla | BLK solo si la pantalla trae ese pin |

- **El encoder no lleva resistencias**: el chip pone las suyas. En la Zero las dos patas del giro van cruzadas en `pines.h` (0.9.2), así que gira para el lado correcto sin resoldar; si otro encoder gira al revés, se cambia en Configuración › Invertir perilla.
- **La batería** va por el TP4056: OUT− a GND de la Zero y OUT+ a una orilla del switch deslizable, con la pata de en medio al pin 5V. El divisor son dos resistencias de 100 kΩ, de la pata de en medio del switch a GP1 y de GP1 a GND; un capacitor de 100 nF entre GP1 y GND deja la lectura más firme. Se carga por el USB-C del TP4056, no por el de la Zero.
- **Antes de conectar el USB de la Zero a la compu se apaga el switch**, para que la batería quede separada. Con el USB conectado, el Pin se alimenta de la compu.
- **Con BLK conectado** el Pin baja el brillo de noche y apaga la luz al dormir.
- **Lo que cambia en el firmware por tener 2 MB de PSRAM**: hasta 15 s de voz por vez (`VOZ_MAX_SEG`) y la grabación larga en pedazos de 5 s (`TROZO_SEG`). El LED de la placa (`PIN_LED_RGB`, GPIO 21) prende mientras graba.
- **Se actualiza por cable.** Con 4 MB el firmware no cabe dos veces, así que `particiones_zero.csv` trae una sola partición de app y no hay actualización por Wi-Fi. Con el switch apagado se conecta el USB de la Zero y se corre `bash SUBIR_AL_PIN.command`, que reconoce la placa por el tamaño de su flash. Si la compu no la ve: mantener BOOT, conectar el cable y soltar.

|: 34 66
| Pieza | Medidas para la caja |
| ESP32-S3-Zero | 23.5 × 18 mm, más lo que sobresale el USB-C |
| Pantalla GC9A01 de 1.28" | El vidrio redondo mide unos 32.4 mm y la parte que se ve, 30 mm |
| Batería 752035 | 35 × 20 × 7.5 mm |
| TP4056 con USB-C | Unos 28 × 17 mm |
| INMP441 | Plaquita redonda de unos 14 mm |
| Encoder EC11 | Cuerpo de 12 × 12 mm, eje de 6 mm |
| Botón | 6 × 6 mm |

## La placa M6.9L (Pin final)

6 capas, 165 piezas, 3,933 pistas y 340 vías; el DRC sale en 0 errores. Las piezas principales:

|: 22 78
| Función | Pieza |
| Procesador | ESP32-S3R8 (8 MB de PSRAM) + flash Macronix MX25L6433F (8 MB) + cristal de 40 MHz |
| Memoria para grabaciones | eMMC SanDisk SDINBDG4 de 16 GB, por SDMMC de 4 bits |
| Pantalla | AMOLED redonda 1.2" 390 × 390 (DisplayModule DM-OLED12-667, panel AUO X120BLN02, driver W022), conector Hirose BM28B0.6-24DS |
| Micrófonos | 4 Infineon IM73D122 digitales (PDM), en dos buses de dos |
| Audio | Amplificador MAX98357A + bocina de 8 Ω y 0.7 W |
| Corona | Encoder magnético MT6701 + botón Panasonic EVQ-P7A01P (entra por el PWRON del AXP) |
| Energía | AXP2101 (carga, batería, encendido) + batería Grepow de 430 mAh |
| USB | USB-C GCT USB4500 con protecciones TI TPD4EUSB30 y TPD1S514 |
| Antena | Johanson 2450AT18B0100001E |

|: 32 18 32 18
| Señal | GPIO | Señal | GPIO |
| Bocina BCLK / LRC / DOUT / SD | 9 / 10 / 11 / 12 | AMOLED CS / MOSI / SCK / DC | 13 / 14 / 15 / 16 |
| PDM CLK / DATA A (MK1+MK2) | 6 / 7 (bus B en 8) | AMOLED RST / TE / SWIRE / EN | 17 / 18 / 21 / 48 |
| Corona MT6701 SDA / SCL | 43 / 44 | AXP2101 SDA / SCL / IRQ | 4 / 5 / 1 |
| eMMC CLK / CMD / D0-D3 | 38 / 39 / 40, 41, 42, 47 | Mute (alto es apagado) / BOOT | 2 / 0 |

SWIRE solo llega al panel si se monta R30 (pasa por el buffer U16 a 1.8 V). Los buffers U14 a U16 bajan las señales del panel a 1.8 V.

## El cuerpo del Pin final (renders del CAD)

**Son renders, no fotos: la M6.9 no se ha fabricado.** Salen de los STL del diseño M6.9 (casco, tapa, botón de silencio y deslizador de mute; `Onix-M6.9-caja-STL.zip`). Medido en el STL, el casco ocupa 41.3 × 36.0 × 13.8 mm. Lo que se ve en la pantalla son unos ojos pintados para ilustrar, no una captura del firmware.

[[imagenes imagenes/cad/m69_tres_cuartos.png, imagenes/cad/m69_frente.png, imagenes/cad/m69_lado.png | 132 | Render del CAD M6.9, vista 3/4 ; De frente: 41 × 36 mm ; De lado: el grosor del casco]]

## Lo que falta para mandarla a hacer

Esta lista es la del 25 de octubre. En el repo no hay nada posterior que la cambie.

1. Chip de fuente de la AMOLED (ELVDD/ELVSS con SWIRE) y el pinout del conector J2: lo tiene que decir DisplayModule, que además avisó que el panel AUO del diseño está agotado. Su equivalente no trae QSPI: o se piden muestras y se cambia la interfaz de la pantalla en la placa, o se busca otro panel con QSPI.
2. AXP2101: X-Powers no lo vende suelto; recomendaron el módulo TG28-ESP (LCSC C55650172), que hay que revisar si cabe y si trae el mismo OTP antes de cambiar el footprint.
3. Batería Grepow: ya confirmaron que el orden de pines está bien (Pin 1 es BAT+, Pin 2 es NTC, Pin 3 es GND, JST-SH de 3 pines a 1.0 mm). Un PCM de 2 A tarda unos 55 días, así que la idea es pedir muestras con el PCM estándar ya y el de 2 A en paralelo. Falta el UN38.3. Antes de cerrar la placa hay que revisar en KiCad que el pin 1 del footprint sea BAT+.
4. Con 1, 2 y 3: rutear las 2 conexiones que faltan en J2 (PANEL_SWIRE y LCD_CS_1V8), DRC en 0 y revisar la vista 3D.
5. Ya con la placa en la mano: confirmar con `axp::volcar()` el OTP real del AXP2101 y qué bits son apretar y soltar (el firmware lo tiene aislado en `axp2101.h`), y el voltaje final de carga cuando Grepow confirme la celda.

>! Mientras falten esos datos: no fabricar.
