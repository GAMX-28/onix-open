# Fase 1: cómo conectar los módulos a la ESP32-S3 DevKitC-1 (N8R8)

Todo va a 3.3 V, salvo el amplificador, que va a 5 V para que suene más fuerte. Las tierras van todas juntas.

| Módulo | Pin del módulo | GPIO de la DevKit |
|---|---|---|
| Amplificador MAX98357A | BCLK | 9 |
| | LRC | 10 |
| | DIN | 11 |
| | SD | 12 |
| | VIN / GND | 5V / GND |
| Bocina 8 Ω | + / − | salida del MAX98357A |
| Micrófono INMP441 | SCK | 6 |
| | WS | 8 |
| | SD | 7 |
| | L/R | GND |
| | VDD / GND | 3V3 / GND |
| Pantalla redonda GC9A01 (240×240) | SCL (SCK) | 15 |
| | SDA (MOSI) | 14 |
| | CS | 13 |
| | DC | 16 |
| | RST | 17 |
| | BLK (luz) | 21 |
| | VCC / GND | 3V3 / GND |
| Encoder magnético AS5600 (corona) | SDA | 4 |
| | SCL | 5 |
| | VCC / GND | 3V3 / GND |
| Switch de mute | una pata | 2 |
| | la otra | GND |
| Botón para hablar | ya viene en la DevKit | BOOT (GPIO 0) |

Son los mismos GPIO que usa la placa M6.9, así que el firmware cambia lo mínimo al pasar a la placa final.
