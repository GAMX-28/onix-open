# Prototipo en protoboard: cómo conectarlo

Piezas: ESP32-S3 N16R8, OLED 1.3" I2C (SH1106), micrófono MAX4466, encoder KY-040. Más abajo están las piezas nuevas (pantalla redonda, INMP441 y MAX98357A). Sin el amplificador, Ónix contesta por las bocinas de la PC (`"voz_en_pc": true` en config.json).

En PlatformIO se compila y se sube con el entorno **onix-proto** (lo de siempre) u **onix-proto-nuevo** (con las piezas nuevas), por el puerto **COM** (UART) de la placa.

## Antes de conectar
- Desconecta el USB cada vez que muevas un cable.
- Todo va a **3V3**, nada a 5V.
- Riel − = GND de la placa. Riel + = 3V3 de la placa.

## OLED 1.3"
| OLED | ESP32-S3 |
|---|---|
| VDD | 3V3 (riel +) |
| GND | GND (riel −) |
| SCK | GPIO 9 |
| SDA | GPIO 8 |

## Corona: encoder KY-040
| KY-040 | ESP32-S3 |
|---|---|
| CLK | GPIO 4 |
| DT | GPIO 5 |
| SW | GPIO 6 (apretar la perilla = hablar) |
| + | 3V3 (riel +) |
| GND | GND (riel −) |

## Micrófono MAX4466
| MAX4466 | ESP32-S3 |
|---|---|
| OUT | GPIO 1 (fila de abajo de la placa) |
| VCC | 3V3 (riel +) |
| GND | GND (riel −) |

El tornillito de atrás es la ganancia. Empieza a la mitad.

## Opcionales
- Switch de mute: la pata de en medio a GPIO 2 y una orilla a GND.
- Botón de grabar: GPIO 38 y GND.

## Piezas nuevas (pantalla redonda, INMP441 y MAX98357A)
Se suben con el entorno **onix-proto-nuevo**. Si todavía no conectas alguna, en `include/pines.h` pon en 0 su interruptor (`PROTO_REDONDA`, `PROTO_INMP441`, `PROTO_BOCINA`) o súbelas de una en una. Los pines nuevos no chocan con la OLED ni con el MAX4466, así que puedes dejarlos conectados mientras pruebas.

### Pantalla redonda GC9A01 (1.28", 240x240)
| Pantalla | ESP32-S3 |
|---|---|
| VCC | 3V3 (riel +) |
| GND | GND (riel −) |
| SCL | GPIO 12 |
| SDA | GPIO 11 |
| CS | GPIO 10 |
| DC | GPIO 13 |
| RST (o RES) | GPIO 14 |
| BLK (si trae) | GPIO 21 |

Si se ve de cabeza: perilla › Configuración › Voltear.

### Micrófono INMP441
| INMP441 | ESP32-S3 |
|---|---|
| VDD | 3V3 (riel +) |
| GND | GND (riel −) |
| L/R | GND (riel −) |
| SCK | GPIO 15 |
| WS | GPIO 16 |
| SD | GPIO 17 |

El L/R a GND es obligatorio: si se queda suelto, el micrófono a veces no manda nada.

### Amplificador MAX98357A y bocina
| MAX98357A | ESP32-S3 |
|---|---|
| VIN | 5V (pin 5V de la placa, con el USB conectado) |
| GND | GND (riel −) |
| BCLK | GPIO 39 |
| LRC | GPIO 40 |
| DIN | GPIO 41 |
| SD | GPIO 42 |
| GAIN | sin conectar |

La bocina va a los tornillitos verdes (+ y −). Si suena muy bajito, sube el volumen con la perilla; si truena, baja `VOL_MAX` en `include/pines.h`.

Cuando ya suene, en Ónix (PC) cambia "Voz en la PC" a apagado (`voz_en_pc` en false), para que conteste el Pin y no tus bocinas.

### Batería
Todavía no. Primero hay que cambiar la R3 del TP4056 por la de 3 kΩ (viene para 1 A y la batería es de 400 mAh), y la conexión al ESP32 se arma después con cuidado: si la batería y el USB alimentan la placa al mismo tiempo, se puede dañar algo.

## Cómo se usa
- **Hablar:** aprieta la perilla y mantenla mientras hablas, suéltala para mandar. El BOOT de la placa hace lo mismo.
- **Girar la perilla:** pasa las carátulas.
- **Reiniciar:** toque, toque y mantener la perilla apretada.

## Qué cambia respecto a la placa final
- La OLED es de un color y más chica, así que el Pin dibuja igual que en la redonda y la OLED enseña la franja de en medio, que es donde están los ojos. Los textos chiquitos casi no se leen, los ojos y los números sí.
- Si la imagen se ve corrida 2 pixeles o con una raya de basura a un lado, tu OLED es SSD1306: cambia `OLED_SSD1306` a 1 en include/pines.h y vuelve a subir.

## Batería (firmware 0.7.7, entorno onix-proto-nuevo)
Batería LFT 752035 (3.7 V, 400 mAh) con el cargador USB-C (TP4056 con protección):
| De | A |
|---|---|
| Batería + / − | B+ / B− del cargador |
| OUT+ del cargador | 5V de la ESP32 |
| OUT− del cargador | GND |

Para que el Pin sepa cuánta batería le queda: dos resistencias de 3 kΩ (las que dicen 302) en serie entre OUT+ y GND,
y el punto de en medio a **GPIO 1** (queda libre al usar el INMP441). Sale en Configuración › Batería y en la app; abajo
de 10 % Ónix te avisa. Sin las resistencias no pasa nada: dice «no la mido».

Mute (switch de 3 pines): la de en medio a GPIO 2 y una orilla a GND. Grabar (push): GPIO 38 y GND.
