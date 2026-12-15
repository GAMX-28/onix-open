*[Español](../como-funciona/24-hardware.md)*

# The hardware

There are three Pins. The breadboard prototype, which is where everything gets tested. The Pin built by hand with a tiny board (the ESP32-S3-Zero), which is new in 0.9.0. And the M6.9L board of the final Pin, which is routed but can't be sent to manufacturing yet. The Phase 1 GPIOs are the same as on the M6.9 wherever possible, so the firmware changes as little as possible.

## The prototype (breadboard)

Everything runs at 3.3 V. The + rail is the board's 3V3 and the − rail is GND; only the amplifier runs at 5 V. The new parts (round screen, INMP441 and amplifier) use pins that don't clash with the OLED or the MAX4466, so you can test them one at a time with the `onix-proto-nuevo` environment or with the switches in `pines.h` (`PROTO_REDONDA`, `PROTO_INMP441`, `PROTO_BOCINA`). It's in `CONEXIONES-PROTO.md`.

| Part | Part's pin | Goes to |
| --- | --- | --- |
| OLED 1.3" SH1106 (I2C 0x3C or 0x3D) | SDA / SCK / GND / VDD | GPIO 8 / GPIO 9 / − rail / + rail |
| KY-040 knob | CLK / DT / SW / + / GND | GPIO 4 / GPIO 5 / GPIO 6 / + rail / − rail |
| MAX4466 microphone | OUT / VCC / GND | GPIO 1 (ADC1 channel 0) / + rail / − rail |
| Record button | Its two legs | GPIO 38 and GND |
| Mute switch (optional) | Middle leg / outer leg | GPIO 2 / GND (to GND is mute) |
| GC9A01 round screen | SCL / SDA / CS / DC / RST / BLK | GPIO 12 / 11 / 10 / 13 / 14 / 21, VCC to 3V3 |
| INMP441 microphone | SCK / WS / SD / L/R | GPIO 15 / 16 / 17 / GND (required), VDD to 3V3 |
| MAX98357A amplifier | BCLK / LRC / DIN / SD / VIN | GPIO 39 / 40 / 41 / 42 / 5V; then `voz_en_pc` set to false |

If the OLED looks shifted by 2 pixels or has garbage on one side, it's an SSD1306: `OLED_SSD1306 1` in pines.h.

**The battery** (since firmware 0.7.7, with the `onix-proto-nuevo` environment). A 3.7 V, 400 mAh cell with a TP4056 USB-C charger with protection: the battery to B+ and B− on the charger, OUT+ to the board's 5V pin and OUT− to GND. So the Pin knows how much charge is left, two 3 kΩ resistors in series between OUT+ and GND, with the middle point to GPIO 1, which is free when you use the INMP441. Nothing breaks without the resistors: Configuración (Settings) says «sin medidor» ("no gauge").

## The Pin built by hand (ESP32-S3-Zero)

It's the small Pin: a Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, with 4 MB of flash and 2 MB of PSRAM), the GC9A01 round screen, the INMP441 microphone, a bare EC11 encoder as the crown, a button to record and the battery with its TP4056. No speaker. It's compiled with the `onix-zero` environment; the pins are in the `PROTO_ZERO` block of `include/pines.h` and the diagram is in `CONEXIONES-ZERO.md`. Everything is soldered to the two edges of the board, to the pins marked GP1 to GP13, TX and RX; the pads underneath are not used.

| On the Zero | Goes to | Notes |
| --- | --- | --- |
| 3V3 | Screen VCC and microphone VDD | Both are powered from here |
| GND | GND of everything | Screen, microphone, encoder, button, divider and TP4056 |
| 5V | The middle leg of the slide switch | That switch turns the Pin on and off |
| GP1 | The junction of the two 100 kΩ resistors | Measures the battery (`BAT_ADC_GPIO`) |
| GP2 | Free | A mute switch to GND can go here |
| GP3 | One leg of the record button | The other one to GND (`PIN_GRABAR`) |
| GP4, GP5 | Encoder legs A and B | Three-leg side; the middle one to GND |
| GP6 | The encoder button | Two-leg side; the other one to GND (`PIN_HABLAR`) |
| GP7, GP8, GP9 | Microphone SCK, WS and SD | Its L/R goes to GND |
| GP10, GP11, GP12, GP13 | Screen CS, SDA, SCL and DC | |
| RX, TX | Screen RST and BLK | BLK only if the screen has that pin |

- **The encoder needs no resistors**: the chip provides its own. On the Zero the two rotation legs are swapped in `pines.h` (0.9.2), so it turns the right way without resoldering; if another encoder turns backwards, you change it in Configuración › Invertir perilla (Settings › Invert knob).
- **The battery** goes through the TP4056: OUT− to the Zero's GND and OUT+ to one outer leg of the slide switch, with the middle leg to the 5V pin. The divider is two 100 kΩ resistors, one from the middle leg of the switch to GP1 and one from GP1 to GND; a 100 nF capacitor between GP1 and GND makes the reading steadier. It charges through the TP4056's USB-C, not the Zero's.
- **Before plugging the Zero's USB into the computer, turn the switch off**, so the battery stays disconnected. With the USB plugged in, the Pin runs on power from the computer.
- **With BLK connected** the Pin lowers the brightness at night and turns off the backlight when it sleeps.
- **What changes in the firmware because it has 2 MB of PSRAM**: up to 15 s of voice at a time (`VOZ_MAX_SEG`) and the long recording in 5 s chunks (`TROZO_SEG`). The board's LED (`PIN_LED_RGB`, GPIO 21) lights up while it records.
- **It updates by cable.** With 4 MB the firmware doesn't fit twice, so `particiones_zero.csv` has a single app partition and there's no update over Wi-Fi. With the switch off, plug in the Zero's USB and run `bash SUBIR_AL_PIN.command`, which recognizes the board by its flash size. If the computer doesn't see it: hold BOOT, plug in the cable and let go.

| Part | Measurements for the case |
| --- | --- |
| ESP32-S3-Zero | 23.5 × 18 mm, plus however much the USB-C sticks out |
| GC9A01 1.28" screen | The round glass is about 32.4 mm and the visible part, 30 mm |
| 752035 battery | 35 × 20 × 7.5 mm |
| TP4056 with USB-C | About 28 × 17 mm |
| INMP441 | Small round board of about 14 mm |
| EC11 encoder | 12 × 12 mm body, 6 mm shaft |
| Button | 6 × 6 mm |

## The M6.9L board (final Pin)

6 layers, 165 parts, 3,933 traces and 340 vias; DRC comes out with 0 errors. The main parts:

| Function | Part |
| --- | --- |
| Processor | ESP32-S3R8 (8 MB of PSRAM) + Macronix MX25L6433F flash (8 MB) + 40 MHz crystal |
| Memory for recordings | SanDisk SDINBDG4 16 GB eMMC, over 4-bit SDMMC |
| Screen | 1.2" round AMOLED 390 × 390 (DisplayModule DM-OLED12-667, AUO X120BLN02 panel, W022 driver), Hirose BM28B0.6-24DS connector |
| Microphones | 4 digital Infineon IM73D122 (PDM), on two buses of two |
| Audio | MAX98357A amplifier + 8 Ω, 0.7 W speaker |
| Crown | MT6701 magnetic encoder + Panasonic EVQ-P7A01P button (goes in through the AXP's PWRON) |
| Power | AXP2101 (charging, battery, power on) + Grepow 430 mAh battery |
| USB | GCT USB4500 USB-C with TI TPD4EUSB30 and TPD1S514 protection |
| Antenna | Johanson 2450AT18B0100001E |

| Signal | GPIO | Signal | GPIO |
| --- | --- | --- | --- |
| Speaker BCLK / LRC / DOUT / SD | 9 / 10 / 11 / 12 | AMOLED CS / MOSI / SCK / DC | 13 / 14 / 15 / 16 |
| PDM CLK / DATA A (MK1+MK2) | 6 / 7 (bus B on 8) | AMOLED RST / TE / SWIRE / EN | 17 / 18 / 21 / 48 |
| Crown MT6701 SDA / SCL | 43 / 44 | AXP2101 SDA / SCL / IRQ | 4 / 5 / 1 |
| eMMC CLK / CMD / D0-D3 | 38 / 39 / 40, 41, 42, 47 | Mute (high is off) / BOOT | 2 / 0 |

SWIRE only reaches the panel if R30 is fitted (it goes through the U16 buffer at 1.8 V). The U14 to U16 buffers bring the panel's signals down to 1.8 V.

## The body of the final Pin (CAD renders)

**These are renders, not photos: the M6.9 has not been manufactured.** They come from the STLs of the M6.9 design (shell, lid, silence button and mute slider; `Onix-M6.9-caja-STL.zip`). Measured in the STL, the shell takes up 41.3 × 36.0 × 13.8 mm. What you see on the screen is a pair of eyes painted in for illustration, not a screenshot of the firmware.

*CAD render of the M6.9, 3/4 view · From the front: 41 × 36 mm · From the side: the thickness of the shell*

## What's missing before it can be sent to manufacturing

This list is the one from October 25. There is nothing later in the repo that changes it.

1. The power chip for the AMOLED (ELVDD/ELVSS with SWIRE) and the pinout of connector J2: DisplayModule has to tell us, and they also warned that the AUO panel in the design is out of stock. Its equivalent doesn't have QSPI: either we ask for samples and change the screen interface on the board, or we look for another panel with QSPI.
2. AXP2101: X-Powers doesn't sell it on its own; they recommended the TG28-ESP module (LCSC C55650172), and before changing the footprint we have to check whether it fits and whether it comes with the same OTP.
3. Grepow battery: they already confirmed the pin order is right (Pin 1 is BAT+, Pin 2 is NTC, Pin 3 is GND, 3-pin JST-SH at 1.0 mm). A 2 A PCM takes about 55 days, so the idea is to order samples with the standard PCM now and the 2 A one in parallel. The UN38.3 is still missing. Before closing the board, check in KiCad that pin 1 of the footprint is BAT+.
4. With 1, 2 and 3 done: route the 2 connections still missing on J2 (PANEL_SWIRE and LCD_CS_1V8), get DRC to 0 and check the 3D view.
5. Once the board is in hand: confirm with `axp::volcar()` the real OTP of the AXP2101 and which bits are press and release (the firmware keeps that isolated in `axp2101.h`), and the final charge voltage once Grepow confirms the cell.

> **Until that data is in: do not manufacture.**
