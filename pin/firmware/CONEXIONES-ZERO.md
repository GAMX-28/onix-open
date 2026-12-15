*[English](WIRING.md)*

# Conexiones del Pin armado a mano (ESP32-S3-Zero)

El Pin chico: una Waveshare ESP32-S3-Zero, la pantalla redonda GC9A01, el micrófono INMP441, un encoder EC11
suelto como corona, un botón para grabar y la batería con su TP4056. Sin bocina.

Se compila con el entorno `onix-zero` y los pines están en `include/pines.h` (bloque `PROTO_ZERO`).
Todo se suelda a las dos orillas de la placa, a los pines marcados GP1 a GP13, TX y RX. Los pads de abajo no se usan.

![Cómo se conecta cada pieza a la ESP32-S3-Zero](../../docs/img/conexiones-pin.png)

## Pin por pin

| En la Zero | Va a | Notas |
| :-- | :-- | :-- |
| 3V3 | VCC de la pantalla y VDD del micrófono | los dos se alimentan de aquí |
| GND | GND de todo | pantalla, micrófono, encoder, botón, divisor y TP4056 |
| 5V | la pata de en medio del switch deslizable | ver «La batería» |
| GP1 | la unión de las dos resistencias de 100 kΩ | mide la batería |
| GP2 | libre | aquí puede ir después un switch de mute a GND |
| GP3 | una pata del botón de grabar | la otra pata a GND |
| GP4 | pata A del encoder | lado de tres patas, una orilla |
| GP5 | pata B del encoder | lado de tres patas, la otra orilla |
| GP6 | una pata del botón del encoder | lado de dos patas; la otra a GND |
| GP7 | SCK del micrófono | |
| GP8 | WS del micrófono | |
| GP9 | SD del micrófono | |
| GP10 | CS de la pantalla | |
| GP11 | SDA de la pantalla | |
| GP12 | SCL de la pantalla | |
| GP13 | DC de la pantalla | |
| RX | RST de la pantalla | |
| TX | BLK de la pantalla | solo si la pantalla trae ese pin; si no, se queda libre |

## Cada pieza

**Pantalla GC9A01:** VCC a 3V3, GND a GND, SCL a GP12, SDA a GP11, DC a GP13, CS a GP10, RST a RX y BLK a TX.
Con BLK conectado el Pin baja el brillo de noche y apaga la luz al dormir.

**Micrófono INMP441:** VDD a 3V3, GND a GND, L/R a GND, SCK a GP7, WS a GP8 y SD a GP9.
El agujerito del micrófono va hacia afuera de la caja.

**Encoder EC11 (la corona):** del lado de tres patas, la de en medio a GND, una orilla a GP4 y la otra a GP5.
Del lado de dos patas, una a GP6 y la otra a GND. No lleva resistencias: el chip pone las suyas.
Si al girar las carátulas pasan al revés, se cambia en el Pin: Configuración, Invertir perilla.

**Botón de grabar:** una pata a GP3 y la otra a GND. Un toque empieza a grabar o marca el momento.
El segundo botón que compraste queda de repuesto: el botón BOOT de la placa ya sirve para hablar.

## La batería

1. Batería: rojo a B+ del TP4056 y negro a B−.
2. OUT− del TP4056 a GND de la Zero.
3. OUT+ del TP4056 a una orilla del switch deslizable, y la pata de en medio del switch al pin 5V de la Zero.
   Ese switch prende y apaga el Pin.
4. El divisor para medir la batería: de la pata de en medio del switch una resistencia de 100 kΩ a GP1,
   y de GP1 otra de 100 kΩ a GND. Si tienes un capacitor de 100 nF, ponlo entre GP1 y GND: la lectura sale más firme.

La batería se carga por el USB-C del TP4056, no por el de la Zero.

**Antes de conectar el USB de la Zero a la compu, apaga el switch.** Así la batería queda separada y la compu
no le mete corriente por donde no debe. Con el USB de la Zero conectado, el Pin se alimenta de la compu.

## Subirle el firmware

Con el switch apagado, conecta el USB de la Zero a la Mac y corre `bash pin/SUBIR_AL_PIN.command` desde la carpeta del repo.
El script reconoce la placa sola por su memoria. Si la Mac no la ve, mantén apretado BOOT en la placa,
conecta el cable y suelta: así entra en modo de carga.

Esta placa trae 4 MB de memoria y el firmware no cabe dos veces, así que se actualiza por cable y no por Wi-Fi.

El Wi-Fi y la dirección de Ónix salen de `include/config_local.h` (no se sube a GitHub). El chip solo ve redes de 2.4 GHz.

## Medidas para la caja

| Pieza | Medidas |
| :-- | :-- |
| ESP32-S3-Zero | 23.5 × 18 mm, más lo que sobresale el USB-C |
| Pantalla GC9A01 de 1.28" | el vidrio redondo mide unos 32.4 mm; la parte que se ve, 30 mm. Mide la plaquita de la tuya, cambia según el fabricante |
| Batería 752035 | 35 × 20 × 7.5 mm |
| TP4056 con USB-C | unos 28 × 17 mm |
| INMP441 | plaquita redonda de unos 14 mm |
| Encoder EC11 | cuerpo de 12 × 12 mm, eje de 6 mm |
| Botón | 6 × 6 mm |
