# Ónix Pin: a wearable that records my classes and talks to my own AI assistant

<p>
  <img src="img/onix-pin-portada.jpg" width="32%" alt="The Ónix Pin with its eyes on the round screen">
  <img src="img/onix-pin-arriba.jpg" width="32%" alt="The Ónix Pin from above, crown and record button">
  <img src="img/onix-pin-lado.jpg" width="32%" alt="The Ónix Pin from the side">
</p>

## Overview

I'm a computer science student at Tec de Monterrey in Querétaro, Mexico. I kept losing half of what my professors said in class, so I built a small pin I can wear that records the whole class with one button. When the class ends, my computer transcribes it and an AI writes the summary, the to-dos and the dates into a Word file.

The Pin is part of Ónix, a personal voice assistant I've been building for about ten months. Ónix runs on my computer (Windows or Mac), has its own cloud server for when the computer is off, and a phone app. The Pin is the part I wear: if I hold the crown and talk, the question goes to Ónix and the answer shows on the round screen, without taking out my phone.

What the Pin does:

- **Records classes.** One tap on the record button starts a long recording, another tap marks the moment so the summary gives it priority, holding it 2 seconds stops it.
- **Talks to the assistant.** Hold the crown, talk, let go. The answer appears on the screen.
- **Watch faces.** Turning the crown switches between the time, the weather, your next assignment and anything else you pick in the app.
- **Eyes.** Two eyes on the screen blink, look around and change when it's listening, thinking or sleeping.

Ónix won first place at Expo Ingenierías (December 2026) at Tec de Monterrey, representing the Computer Science Department. Everything is open: firmware, wiring, case, a KiCad base board and the whole software stack.

## Hardware

### Parts (hand-built version)

| Part | Model | Qty |
| --- | --- | --- |
| Microcontroller | Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, 4 MB flash, 2 MB PSRAM) | 1 |
| Display | GC9A01 round 1.28", 240 × 240, SPI | 1 |
| Microphone | INMP441, I2S | 1 |
| Crown | EC11 rotary encoder with push button | 1 |
| Record button | 6 × 6 mm push button | 1 |
| Battery | 1S LiPo 500 mAh with its protection circuit (752035, 35 × 20 × 7.5 mm) | 1 |
| Charger | TP4056 module with USB-C | 1 |
| Power | 3-pin slide switch | 1 |
| Battery sense | 100 kΩ resistors | 2 |
| Optional | 100 nF capacitor (steadier battery reading) | 1 |
| Optional | Second slide switch to mute the mic in hardware | 1 |

Plus thin wire, solder and a bit of hot glue to fit everything in the case. The case is printed in PETG on my own printer.

### Real build

<p>
  <img src="img/onix-pin-circuito.jpg" width="49%" alt="The hand-wired circuit inside the case">
  <img src="img/onix-pin-circuito-angulo.jpg" width="49%" alt="The hand-wired circuit from another angle">
</p>

### Wiring

Everything is soldered to the two edges of the Zero (GP1 to GP13, TX and RX). The pads underneath are not used.

![How each part connects to the ESP32-S3-Zero](img/conexiones-pin.png)

| On the Zero | Goes to |
| --- | --- |
| 3V3 | Display VCC and mic VDD |
| GND | Every GND: display, mic, encoder, button, divider and TP4056 |
| 5V | Middle pin of the power switch |
| GP1 | Junction of the two 100 kΩ resistors (battery voltage) |
| GP2 | Free; optional mute switch to GND |
| GP3 | Record button (other leg to GND) |
| GP4, GP5 | Encoder A and B (middle pin of that side to GND) |
| GP6 | Encoder push button (other leg to GND) |
| GP7, GP8, GP9 | Mic SCK, WS, SD (mic L/R to GND) |
| GP10, GP11, GP12, GP13 | Display CS, SDA, SCL, DC |
| RX, TX | Display RST and BLK |

The battery goes to the TP4056 (B+/B−), TP4056 OUT− to GND, OUT+ through the slide switch to the Zero's 5V pin. The battery charges through the TP4056's USB-C, not the Zero's. The full wiring is in [`pin/firmware/WIRING.md`](../pin/firmware/WIRING.md).

### Base board v1

<p>
  <img src="img/placa-base-v1.png" width="49%" alt="Base board v1, top">
  <img src="img/placa-base-v1-atras.png" width="49%" alt="Base board v1, bottom">
</p>

The hand-wired Pin works, but it's a lot of wires in a small case. The next step is [`pin/placa-base-v1/`](../pin/placa-base-v1/), a 2-layer 54 × 38 mm board in KiCad that puts everything on one PCB: the Zero sits on two pin headers, the display and mic go on connectors, and the crown, record button, mute, power switch and USB-C charging (TP4056 with its LEDs) go straight on the board. It uses the same pins, so the firmware doesn't change. It passes KiCad's DRC with no copper errors. It has not been fabricated yet; that's what I want to order next. Gerbers, BOM and centroid files are in `pin/placa-base-v1/fabricacion/`.

## Software and AI

The Pin does not run AI by itself. It's the part you wear; the thinking happens on my computer, or on my cloud server when the computer is off.

**Recording a class**

1. The Pin records with the INMP441 and sends the audio to the computer in chunks every 10 seconds over home Wi-Fi.
2. If there's no Wi-Fi, the audio stays in the Pin's memory and uploads when the network comes back.
3. On the computer, the audio goes through noise reduction and then Whisper ([faster-whisper](https://github.com/SYSTRAN/faster-whisper)) transcribes it locally. Ónix detects the language spoken (Spanish, English or German) and transcribes in that language. This step doesn't use any paid AI.
4. Claude (Haiku, through the Claude Agent SDK) reads the transcript and writes the summary, the key points, the to-dos and the dates, giving priority to the moments I marked with the button.
5. Everything is saved as a Word file in a folder per class, and it shows up in the phone app with its notes.

**Talking to it**

1. Holding the crown records my voice and sends it to the computer.
2. Ónix transcribes it and decides: simple things (time, weather, reminders, music, opening apps) run directly without AI; anything else goes to a Claude agent that can use tools on my computer.
3. Anything sensitive (installing, deleting, sending money, keys) asks for permission first.
4. The answer comes back to the Pin and shows on the round screen.

**When the computer is off**, the Pin connects to my own cloud server (Ubuntu) through a WireGuard tunnel that runs on the ESP32, and the cloud answers instead.

## Architecture

```mermaid
flowchart LR
  Pin["Ónix Pin (ESP32-S3)"] -- "Home Wi-Fi, audio chunks and events" --> PC["My computer (Windows or Mac)"]
  PC -- "Whisper, local" --> Notes["Transcript"]
  Notes -- "Claude Agent SDK" --> Summary["Summary, to-dos and dates (Word)"]
  Pin -. "WireGuard, computer off" .-> Cloud["My cloud (Ubuntu)"]
  Phone["Phone app (PWA)"] -- "HTTPS, Cloudflare tunnel" --> Cloud
  PC -- "HTTPS, Cloudflare tunnel" --> Cloud
```

The bridge between the Pin and Ónix is `nucleo/pin.py`. How it works inside is explained in [how-it-works/21-el-puente-del-pin.md](how-it-works/21-el-puente-del-pin.md) (the bridge) and [how-it-works/22-el-firmware-del-pin.md](how-it-works/22-el-firmware-del-pin.md) (the firmware).

## Build steps

1. Get the parts from the table above.
2. Solder everything to the edges of the Zero following the wiring table and diagram. Mic L/R goes to GND and the mic hole faces out of the case.
3. Wire the battery through the TP4056 and the slide switch, plus the 100 kΩ divider to GP1.
4. Print the case from `pin/caja/` in PETG, face down, no supports. If a part doesn't fit your modules, change the sizes at the top of `caja_zero.py` and generate it again.
5. Flash the firmware (below), switch off, put everything in the case.
6. Connect the Pin to your Wi-Fi and your Ónix from the app.

The full step by step is in [guide 4: the Ónix Pin](guides/4-pin.md).

## Code and setup

Repo: https://github.com/GAMX-28/onix-open

- Firmware: [`pin/firmware/`](../pin/firmware/), PlatformIO, C++, environment `onix-zero`.
- Bridge on the computer: `nucleo/pin.py`. Recording and summary: `nucleo/grabadora.py`.
- Assistant on the computer: `app.py` and `nucleo/`. Cloud: `nube/` and `nube_onix.py`.
- Case: [`pin/caja/`](../pin/caja/). Base board: [`pin/placa-base-v1/`](../pin/placa-base-v1/).

Flashing the Pin (Mac):

```bash
cd ~/dev/onix/pin/firmware
cp include/config_local.ejemplo.h include/config_local.h
pio run -e onix-zero -t upload
pio device monitor -b 115200
```

On Windows:

```powershell
cd C:\dev\onix\pin\firmware
Copy-Item include\config_local.ejemplo.h include\config_local.h
py -3.12 -m platformio run -e onix-zero -t upload
py -3.12 -m platformio device monitor -b 115200
```

Turn the power switch off before plugging the Zero into the computer. If the computer doesn't see the board, hold BOOT while plugging it in. `config_local.h` has your Wi-Fi and token and is never committed.

To install Ónix on the computer, follow [guide 1](guides/1-computer.md). You need your own Claude account (signed in once with Claude Code) or your own API key.

## Testing and results

Measured on my own Pin and computer:

| What | Result |
| --- | --- |
| Battery life (500 mAh LiPo) | About 2.5 hours per charge |
| Transcription of a 2-hour class | About 45 minutes on my computer |
| Recording without Wi-Fi | Audio stays in the Pin's memory and uploads when Wi-Fi comes back |
| Expo Ingenierías, Tec de Monterrey (Dec 2026) | First place, Computer Science Department |

The software side has its own automated tests (`python -m pytest tests`), including the login of the cloud from outside (password plus authenticator code).

## Known limitations

- **No speaker on this version.** The Pin answers on the screen; the voice comes out of the computer.
- **2.5 hours of battery** is less than a full school day. A long class fits, a whole day doesn't.
- **It needs my computer or my cloud.** There's no AI running on the ESP32 itself; without Wi-Fi it can record, but it can't answer until it reconnects.
- **Transcription speed depends on the computer.** 45 minutes for 2 hours is on my machine; a computer with an NVIDIA GPU is faster, a slow one takes longer.
- **Voice commands are in Spanish.** Recordings can be in Spanish, English or German, but the assistant itself understands Spanish and the summaries come out in Spanish.
- **The base board v1 is not fabricated or tested yet.** The routing is automatic and the schematic uses net labels instead of drawn wires, which makes it hard to read; I'm cleaning it up before ordering.
- **Firmware updates go by cable on the Zero.** It has 4 MB of flash and the firmware doesn't fit twice, so no over-the-air updates on this board.
- **You need Claude** (a Pro or Max plan, or an API key) for the summaries and the assistant.

## Credits and licenses

- Designed and built by Gael Méndez, Mexico.
- Software: AGPL-3.0 ([`LICENSE`](../LICENSE)). Hardware in `pin/` (base board, schematic, Gerbers, case): CC BY-SA 4.0 ([`pin/LICENSE.md`](../pin/LICENSE.md)).
- AI: [Claude](https://www.anthropic.com/claude) through the Claude Agent SDK. Transcription: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) running OpenAI's Whisper models. Wake word: [Vosk](https://alphacephei.com/vosk/).
- Firmware libraries: [Arduino_GFX](https://github.com/moononournation/Arduino_GFX), [ESP32-audioI2S](https://github.com/schreibfaul1/ESP32-audioI2S), [ArduinoJson](https://github.com/bblanchon/ArduinoJson), [JPEGDEC](https://github.com/bitbank2/JPEGDEC), [U8g2](https://github.com/olikraus/U8g2_Arduino), [libsodium](https://github.com/esphome-libs/libsodium) and [WireGuard for ESP32](https://github.com/esphome-libs/wireguard), on [PlatformIO](https://platformio.org/).
- Board designed in [KiCad](https://www.kicad.org/).
- Remote access for the cloud: [Cloudflare Tunnel](https://www.cloudflare.com/products/tunnel/).

If Ónix was useful to you: [buy me a coffee](https://buymeacoffee.com/gamzito).
