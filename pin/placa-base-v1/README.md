*[Español](LEEME.md)*

# Ónix Pin base board v1

It puts on a single 2-layer PCB (54 × 38 mm) everything the hand-built Pin has soldered with wires: the Waveshare
ESP32-S3-Zero, the GC9A01 round display, the INMP441 microphone, the EC11 crown, the record button, the mute switch
and USB-C battery charging with a TP4056.

![Top side](../../docs/img/placa-base-v1.png)

| File | What it is |
| --- | --- |
| `onix-pin-base.kicad_pro` | The project, open it with KiCad 7 or newer |
| `Onix-Pin-base-v1-esquematico.pdf` | The schematic |
| `fabricacion/Onix-Pin-base-v1-gerbers.zip` | Gerbers and drill files, what you upload to PCBWay or JLCPCB |
| `fabricacion/Onix-Pin-BOM.csv` | Parts list |
| `fabricacion/Onix-Pin-centroid.csv` | Positions, in case you order it assembled |
| `OnixPin.pretty/` | The footprint for the ESP32-S3-Zero |

The pins follow the firmware (`pin/firmware/include/pines.h`, block `PROTO_ZERO`), so you don't need to change any code.

## Before you send it to be made

This version has not been made or tested yet. It passes the KiCad DRC with no copper errors, but check it.

1. **The Zero** goes on two 9-pin strips 15.24 mm apart: 5V, GND, 3V3 and GP1 to GP6 on one side, TX, RX and GP13 to
   GP7 on the other, starting from the USB side. Measure yours before you order the board.
2. **The display** connects with wires to J3, which goes in the order 3V3, GND, SCL, SDA, RST, DC, CS, BLK. The
   common 7-pin module (VCC, GND, SCL, SDA, DC, CS, RST) has no BLK and the order is different, so follow the
   silkscreen.
3. **The battery** has to come with its own protection. The TP4056 charges at 400 mA with R3 = 3 kΩ.
4. The routing is automatic (autorouted). It's a good idea to look it over by hand before ordering it.
