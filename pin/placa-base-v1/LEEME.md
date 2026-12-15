*[English](README.md)*

# Placa base v1 del Ónix Pin

Junta en una sola PCB de 2 capas (54 × 38 mm) todo lo que el Pin armado a mano lleva soldado con cables: la
Waveshare ESP32-S3-Zero, la pantalla redonda GC9A01, el micrófono INMP441, la corona EC11, el botón de grabar, el
switch de mute y la carga de la batería por USB-C con un TP4056.

![Cara de arriba](../../docs/img/placa-base-v1.png)

| Archivo | Qué es |
| --- | --- |
| `onix-pin-base.kicad_pro` | El proyecto, ábrelo con KiCad 7 o más nuevo |
| `Onix-Pin-base-v1-esquematico.pdf` | El esquemático |
| `fabricacion/Onix-Pin-base-v1-gerbers.zip` | Gerbers y barrenos, lo que se sube a PCBWay o JLCPCB |
| `fabricacion/Onix-Pin-BOM.csv` | Lista de piezas |
| `fabricacion/Onix-Pin-centroid.csv` | Posiciones, por si la pides ensamblada |
| `OnixPin.pretty/` | La huella de la ESP32-S3-Zero |

Los pines siguen el firmware (`pin/firmware/include/pines.h`, bloque `PROTO_ZERO`), así que no hay que cambiar código.

## Antes de mandarla a fabricar

Esta versión todavía no se ha fabricado ni probado. Pasa el DRC de KiCad sin errores de cobre, pero revísala.

1. **La Zero** va en dos tiras de 9 pines separadas 15.24 mm: 5V, GND, 3V3 y GP1 a GP6 de un lado, TX, RX y GP13 a
   GP7 del otro, empezando del lado del USB. Mide la tuya antes de pedir la placa.
2. **La pantalla** se conecta con cables a J3, que va en el orden 3V3, GND, SCL, SDA, RST, DC, CS, BLK. El módulo
   común de 7 pines (VCC, GND, SCL, SDA, DC, CS, RST) no trae BLK y el orden es otro, así que sigue la serigrafía.
3. **La batería** tiene que traer su protección. El TP4056 carga a 400 mA con R3 = 3 kΩ.
4. El ruteo es automático. Conviene darle una revisada a mano antes de pedirla.
