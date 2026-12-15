*[Español](CONEXIONES-ZERO.md)*

# Wiring for the hand-built Pin (ESP32-S3-Zero)

The small Pin: a Waveshare ESP32-S3-Zero, the GC9A01 round display, the INMP441 microphone, a loose EC11 encoder as
the crown, a button to record and the battery with its TP4056. No speaker.

It builds with the `onix-zero` environment and the pins are in `include/pines.h` (block `PROTO_ZERO`).
Everything gets soldered to the two edges of the board, to the pins marked GP1 to GP13, TX and RX. The pads on the
bottom are not used.

![How each part connects to the ESP32-S3-Zero](../../docs/img/conexiones-pin.png)

## Pin by pin

| On the Zero | Goes to | Notes |
| :-- | :-- | :-- |
| 3V3 | display VCC and microphone VDD | both are powered from here |
| GND | GND of everything | display, microphone, encoder, button, divider and TP4056 |
| 5V | the middle leg of the slide switch | see «The battery» |
| GP1 | the joint between the two 100 kΩ resistors | measures the battery |
| GP2 | free | a mute switch to GND can go here later |
| GP3 | one leg of the record button | the other leg to GND |
| GP4 | encoder leg A | three-leg side, one edge |
| GP5 | encoder leg B | three-leg side, the other edge |
| GP6 | one leg of the encoder button | two-leg side; the other one to GND |
| GP7 | microphone SCK | |
| GP8 | microphone WS | |
| GP9 | microphone SD | |
| GP10 | display CS | |
| GP11 | display SDA | |
| GP12 | display SCL | |
| GP13 | display DC | |
| RX | display RST | |
| TX | display BLK | only if your display has that pin; if not, it stays free |

## Each part

**GC9A01 display:** VCC to 3V3, GND to GND, SCL to GP12, SDA to GP11, DC to GP13, CS to GP10, RST to RX and BLK to TX.
With BLK connected the Pin lowers the brightness at night and turns the light off when it sleeps.

**INMP441 microphone:** VDD to 3V3, GND to GND, L/R to GND, SCK to GP7, WS to GP8 and SD to GP9.
The little hole of the microphone faces out of the case.

**EC11 encoder (the crown):** on the three-leg side, the middle one to GND, one edge to GP4 and the other to GP5.
On the two-leg side, one to GP6 and the other to GND. It needs no resistors: the chip uses its own.
If the watch faces go the wrong way when you turn it, you change that on the Pin: Configuración (Settings),
Invertir perilla (Invert knob).

**Record button:** one leg to GP3 and the other to GND. One tap starts recording or marks the moment.
The second button you bought stays as a spare: the board's BOOT button already works for talking.

## The battery

1. Battery: red to B+ on the TP4056 and black to B−.
2. OUT− on the TP4056 to GND on the Zero.
3. OUT+ on the TP4056 to one edge of the slide switch, and the middle leg of the switch to the 5V pin on the Zero.
   That switch turns the Pin on and off.
4. The divider to measure the battery: from the middle leg of the switch a 100 kΩ resistor to GP1,
   and from GP1 another 100 kΩ to GND. If you have a 100 nF capacitor, put it between GP1 and GND: the reading is
   steadier.

The battery charges through the TP4056's USB-C, not through the Zero's.

**Before you plug the Zero's USB into the computer, turn the switch off.** That way the battery stays separate and
the computer doesn't push current where it shouldn't. With the Zero's USB plugged in, the Pin runs on power from the
computer.

## Flashing the firmware

With the switch off, plug the Zero's USB into the Mac and run `bash pin/SUBIR_AL_PIN.command` from the repo folder.
The script recognizes the board on its own by its memory. If the Mac doesn't see it, hold down BOOT on the board,
plug in the cable and let go: that puts it in flashing mode.

This board has 4 MB of memory and the firmware doesn't fit twice, so it updates over the cable and not over Wi-Fi.

The Wi-Fi and Ónix's address come from `include/config_local.h` (it doesn't get pushed to GitHub). The chip only
sees 2.4 GHz networks.

## Measurements for the case

| Part | Measurements |
| :-- | :-- |
| ESP32-S3-Zero | 23.5 × 18 mm, plus what the USB-C sticks out |
| 1.28" GC9A01 display | the round glass is about 32.4 mm; the visible part, 30 mm. Measure the little board on yours, it changes by manufacturer |
| 752035 battery | 35 × 20 × 7.5 mm |
| TP4056 with USB-C | about 28 × 17 mm |
| INMP441 | small round board, about 14 mm |
| EC11 encoder | 12 × 12 mm body, 6 mm shaft |
| Button | 6 × 6 mm |
