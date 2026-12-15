*[Español](../guias/4-pin.md)*

# 4. The Ónix Pin

The Pin is a remote control for Ónix that you wear: a round screen with Ónix's eyes, a crown you turn and press, a record button and a microphone. It doesn't think on its own. It sends your voice and your clicks to your computer over your home Wi-Fi; the computer understands, does what you asked and sends the screen back already drawn. If your computer is off or you're out, it goes to your cloud through a WireGuard tunnel.

What it does:

- **Recording classes.** One tap on the record button starts a long recording and another tap marks the moment. It gets transcribed and summarized like any Ónix recording.
- **Talking to it.** You hold the crown, talk, and the answer shows up on the screen.
- **Watch faces.** You turn the crown to go between the time, the weather, your next assignment and whatever else you choose in the app.
- **Eyes.** They blink, look to the sides and change when it's listening to you, thinking or falling asleep.

This version (the hand-built one) has no speaker: it answers on the screen and the voice comes out of your computer. The battery lasts about 2.5 hours per charge with the 500 mAh battery.

## Parts

| Part | Model | How many |
| --- | --- | --- |
| Microcontroller | Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, 4 MB of flash, 2 MB of PSRAM) | 1 |
| Screen | GC9A01 round 1.28", 240 × 240, SPI | 1 |
| Microphone | INMP441, I2S | 1 |
| Crown | EC11 encoder with button | 1 |
| Record button | 6 × 6 mm push button | 1 |
| Battery | 1S 500 mAh LiPo, with its protection circuit (the 752035 is 35 × 20 × 7.5 mm) | 1 |
| Charger | TP4056 module with USB-C | 1 |
| Power | 3-pin slide switch | 1 |
| Battery sensing | 100 kΩ resistors | 2 |
| Optional | 100 nF capacitor (steadier battery reading) | 1 |
| Optional | Another slide switch to mute the microphone | 1 |

Plus thin wires, solder and a bit of hot glue to fit everything in the case.

There are two ways to build it: by hand, soldering each module with wires (that's how the Pin in the photos is made), or with the base board v1, which puts everything on one PCB.

## Option A: built by hand

![How each part connects to the ESP32-S3-Zero](../img/conexiones-pin.png)

Everything is soldered to the two edges of the Zero, to pins GP1 to GP13, TX and RX. The pads on the bottom aren't used. The details are in [`pin/firmware/WIRING.md`](../../pin/firmware/WIRING.md); here's the summary:

| On the Zero | Goes to |
| --- | --- |
| 3V3 | Screen VCC and microphone VDD |
| GND | GND of everything: screen, microphone, encoder, button, divider and TP4056 |
| 5V | The middle pin of the power switch |
| GP1 | The junction of the two 100 kΩ resistors (measures the battery) |
| GP2 | Free; if you want mute, a switch to GND |
| GP3 | One leg of the record button (the other to GND) |
| GP4 | Encoder pin A (three-pin side, one edge) |
| GP5 | Encoder pin B (the other edge) |
| GP6 | One leg of the encoder button (two-pin side; the other to GND) |
| GP7 | Microphone SCK |
| GP8 | Microphone WS |
| GP9 | Microphone SD |
| GP10 | Screen CS |
| GP11 | Screen SDA |
| GP12 | Screen SCL |
| GP13 | Screen DC |
| RX | Screen RST |
| TX | Screen BLK, if yours has that pin |

Details that matter:

- **Microphone:** its L/R goes to GND, and the little hole faces out of the case.
- **Encoder:** the middle pin on the three-pin side goes to GND. It doesn't need resistors, the chip uses its own. If the watch faces go the wrong way when you turn it, you change that on the Pin: **Configuración › Invertir perilla** (Settings › Invert knob).
- **Screen:** with BLK connected, the Pin lowers the brightness at night and turns off the light when it sleeps. Put it in holding it by the board, without pushing on the glass or bending the ribbon.

The battery:

1. Battery to the TP4056: red to B+ and black to B−.
2. OUT− of the TP4056 to GND on the Zero.
3. OUT+ of the TP4056 to one outer pin of the switch, and the middle pin of the switch to the 5V pin on the Zero. That switch turns the Pin on and off.
4. The divider: from the middle pin of the switch, one 100 kΩ resistor to GP1, and from GP1 another 100 kΩ one to GND. If you have the 100 nF capacitor, it goes between GP1 and GND.

The battery charges through the TP4056's USB-C, not the Zero's. **Before connecting the Zero's USB to your computer, turn off the switch**: that way the battery stays disconnected and the computer doesn't push current where it shouldn't.

## Option B: the base board v1

`pin/placa-base-v1/` is a 2-layer PCB, 54 × 38 mm, that brings together what the hand-built Pin has on wires: the Zero goes on top on two pin headers, the screen and the microphone on their connectors, and the crown, the record button, the mute, the power switch and the USB-C charging (with its TP4056 and its LEDs) right on the board. The pins are the same as in the firmware, so the code doesn't change.

**This board hasn't been manufactured or tested yet.** It passes KiCad's DRC with no copper errors, but the routing is automatic. If you send it out to be made, check these first:

1. **The Zero** goes on two 9-pin headers 15.24 mm apart. Measure yours.
2. **The screen** connects with wires to J3, in the order 3V3, GND, SCL, SDA, RST, DC, CS, BLK. The common 7-pin module doesn't have BLK and comes in a different order: follow the silkscreen, don't wire it straight across.
3. **The battery** has to have its protection circuit. The TP4056 on the board charges at 400 mA (R3 = 3 kΩ).
4. Give the routing a check by hand in KiCad (7 or newer).

To order it, upload `pin/placa-base-v1/fabricacion/Onix-Pin-base-v1-gerbers.zip` to your PCB maker (PCBWay, JLCPCB or whichever you use) as a 2-layer board. If you want it assembled, also upload the parts list (`Onix-Pin-BOM.csv`) and the positions (`Onix-Pin-centroid.csv`). The schematic is in `Onix-Pin-base-v1-esquematico.pdf`.

## The case

The files are in `pin/caja/`. Print it in PETG, with the front on the bed and without supports.

| File | What it is |
| --- | --- |
| `onix_zero_casco.stl` | The shell, with the front and the screen window |
| `onix_zero_tapa.stl` | The flat back cover |
| `onix_zero_tapa_alta_12mm.stl`, `..._16mm.stl` | Taller covers, if what's inside sticks out past the shell |
| `onix_zero_grapas_*.stl` | Clips that cover the USB-C gap and keep the cover closed (one per cover type) |
| `onix_zero_perilla.stl`, `onix_zero_perilla_larga.stl` | The crown knob |
| `onix_zero_tecla_grabar*.stl` | The record key, in several lengths so the click feels right |
| `onix_zero_prueba_frente.stl` | Just the front, to test that your screen fits before printing everything |
| `*.3mf` | The same parts already arranged on print plates |

The measurements of each part (screen, Zero, battery, charger) are at the top of `caja_zero.py`. If any of them doesn't match yours (GC9A01 screens vary by manufacturer), change it there and generate the case again:

```bash
cd ~/dev/onix/pin/caja
python3 -m pip install numpy trimesh manifold3d
python3 caja_zero.py salida
```

At the end the script checks on its own that each part fits without touching the case or the other parts.

## The firmware

The firmware is in `pin/firmware/` and is built with PlatformIO. For the hand-built Pin (and the base board v1) the environment is `onix-zero`.

### 1. PlatformIO

The easiest way is VS Code with the **PlatformIO IDE** extension. If you prefer the terminal, on the Mac:

```bash
cd ~
brew install platformio
```

On Windows, with the Python 3.12 that Ónix already installed:

```powershell
cd $HOME
py -3.12 -m pip install --user platformio
```


### 2. `config_local.h`

The firmware needs `include/config_local.h` to build. Copy the example. On the Mac:

```bash
cd ~/dev/onix/pin/firmware
cp include/config_local.ejemplo.h include/config_local.h
```

On Windows:

```powershell
cd C:\dev\onix\pin\firmware
Copy-Item include\config_local.ejemplo.h include\config_local.h
```

If you're going to connect the Pin from the app (the usual way, below), you can leave it as it comes: what you connect from the app is saved in the Pin's memory and wins over this file. If you want to connect it by hand, fill it in:

| Value | What goes there |
| --- | --- |
| `WIFI_SSID`, `WIFI_PASS` | Your Wi-Fi. The chip only sees 2.4 GHz networks |
| `ONIX_HOST` | Your computer's IP on your network |
| `ONIX_PUERTO` | `8766` |
| `ONIX_TOKEN` | The Pin token: in Ónix, **Ajustes › Extras › Ónix Pin › Token** (Settings › Extras › Ónix Pin › Token) |

**`config_local.h` never gets pushed to git**: it has your Wi-Fi and your token. It's already in `.gitignore`; don't take it out of there.

### 3. The signing key (`llave_firma.h`)

The firmware can accept updates over Wi-Fi only if they're signed by your computer. The private key lives on your computer (`~/.onix/firma_pin.key`, it gets created on its own) and its public part is written to `include/llave_firma.h`. Ónix does this on its own every time it builds the firmware; to do it by hand, from your Ónix folder:

On the Mac:

```bash
cd ~/dev/onix
.venv/bin/python -c "from nucleo import firma as F; F.poner_encabezado_pin('pin/firmware')"
```

On Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -c "from nucleo import firma as F; F.poner_encabezado_pin('pin/firmware')"
```

Each computer has its own key: **`llave_firma.h` doesn't get pushed to git** and the private key never leaves your computer. The Zero has 4 MB and the firmware doesn't fit twice, so it's updated by cable and not over Wi-Fi; without `llave_firma.h` it builds anyway, with a warning.

### 4. Flashing it

With the power switch **off**, connect the Zero's USB-C to your computer:

On the Mac the easiest way is the script, which detects the board on its own:

```bash
cd ~/dev/onix/pin
bash SUBIR_AL_PIN.command
```

To see what the Pin says over the cable (useful for checking problems):

```bash
cd ~/dev/onix/pin
bash VER_PIN.command
```

Or by hand with PlatformIO:

```bash
cd ~/dev/onix/pin/firmware
pio run -e onix-zero -t upload
pio device monitor -b 115200
```

On Windows:

```powershell
cd C:\dev\onix\pin\firmware
py -3.12 -m platformio run -e onix-zero -t upload
py -3.12 -m platformio device monitor -b 115200
```

(In VS Code it's the same with the PlatformIO buttons: choose the `onix-zero` environment and click **Upload**.)

The first time takes a while because it downloads the libraries. If your computer doesn't see the board, hold down the BOOT button on the Zero, plug in the cable and let go: that puts it in flashing mode. In the monitor, when it starts, the Pin says its version, its IP, which Ónix it connected to and whether it has a tunnel to your cloud.

Ónix already looks for the firmware in `pin/firmware` in the repo. If you have it in another folder, put it in `config.json`, inside `"pin"`: `"firmware_dir": "/ruta/a/tu/firmware"`. On the Zero it's still flashed by cable.

## Connecting it to your Wi-Fi and your Ónix

### Before you start

1. In Ónix, on your computer: **Ajustes › Extras › Ónix Pin**, turn on the bridge and restart Ónix. The Pin's address and token show up right there.
2. On Windows, let the Pin through the firewall (in PowerShell as administrator):

```powershell
cd $HOME
New-NetFirewallRule -DisplayName "Onix Pin" -Direction Inbound -Protocol TCP -LocalPort 8766 -Action Allow -Profile Private
New-NetFirewallRule -DisplayName "Onix Pin descubrir" -Direction Inbound -Protocol UDP -LocalPort 8769 -Action Allow -Profile Private
```

   Port 8766 is the Pin bridge and 8769 is where your computer answers when the Pin asks on the network where Ónix is. Your Wi-Fi network has to be marked as private in Windows.

3. For the Pin to reach your cloud with the computer off, install the tunnel on your cloud and open UDP 51820 on Oracle ([guide 2, step 3 and step 10.3](2-own-cloud.md#103-optional-extras-that-need-admin)).

### Connect

1. In the app: the **Pin** tab › **Conectar un Pin** (Connect a Pin). A 6-digit code shows up that lasts 15 minutes.
2. On the Pin: hold the crown and the record button for 3 seconds. The Pin turns on its own Wi-Fi network, `Onix-XXXX`, with a new password every time and a QR code on the screen. (It also goes into this mode on its own if it has no Wi-Fi saved, or from **Configuración › Conectar a otro Wi-Fi** (Settings › Connect to another Wi-Fi).)
3. On your phone: scan the QR code with the camera, or join `Onix-XXXX` with the password on the screen. The Pin's page opens on its own. If your phone joins that network without asking for a password, it's not your Pin's network.
4. On that page: choose your Wi-Fi (only 2.4 GHz networks show up), type the password and the code, and tap **Conectar** (Connect).
5. The Pin connects to your Wi-Fi, finds your computer, sends it the code and gets its token. It blinks twice and turns off its network.
6. The Pin's screen shows its **huella** (fingerprint, 16 letters and numbers) for a few minutes, and the app asks you whether it's the same one your computer received. If it doesn't match, your computer drops that key: someone on your Wi-Fi pretended to be your computer.

Connect it with your computer on and on the same Wi-Fi: that way your computer also registers it in your cloud's tunnel, and from then on the Pin reaches your cloud even if your computer is off. The firmware has another way to connect it with the computer off (the app talks directly to the Pin and passes it the tunnel details), but that way only accepts the app opened over Tailscale with your cloud's IP (`http://100.x.y.z:8780`), not through your domain; if you don't use Tailscale, connect it with the computer on.

The Pin saves up to 5 networks. To change Wi-Fi later, repeat from step 2; if the Pin is already yours, the code is optional.

### Pin settings

In Ónix, **Ajustes › Extras › Ónix Pin**: notifications on the Pin, when it goes back to the eyes, when it goes to sleep, the time and the weather next to the eyes, and night mode. The watch faces and their order are chosen in the app, in the **Pin** tab.

If you lose a Pin, remove its tunnel on your cloud:

```bash
cd ~/onix
bash nube/instalar_wireguard.sh lista
bash nube/instalar_wireguard.sh quitar Onix-XXXX
```
