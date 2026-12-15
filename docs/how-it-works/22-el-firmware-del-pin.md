*[Español](../como-funciona/22-el-firmware-del-pin.md)*

# The Pin firmware

It is a PlatformIO project: Arduino on top of ESP-IDF for the ESP32-S3, version **0.9.10** (`VERSION_PIN`). The platform is pinned to pioarduino 53.03.13, which brings Arduino core **3.1.3** (with the "stable" version Arduino_GFX no longer compiles). The same code compiles for five environments; what changes is the pins, the screen, the microphone and the partition table.

| Environment | Board | Screen | Microphone | Flash / partitions |
| --- | --- | --- | --- | --- |
| onix-proto | Breadboard: ESP32-S3 N16R8, KY-040 knob | 1.3" SH1106 OLED, 128 × 64 over I2C | Analog MAX4466 on GPIO 1 (ADC) | 16 MB, default_16MB.csv |
| onix-proto-nuevo | The same one, with the new parts | Round GC9A01 240 × 240 (PROTO_REDONDA) | INMP441 over I2S (PROTO_INMP441) | 16 MB |
| onix-fase1 | DevKitC-1 N8R8 with modules | Round GC9A01 240 × 240 | INMP441 over I2S | 8 MB, default_8MB.csv |
| onix-zero | The hand-built Pin: Waveshare ESP32-S3-Zero (ESP32-S3FH4R2), EC11 encoder, battery with a TP4056, no speaker | Round GC9A01 240 × 240 | INMP441 over I2S | 4 MB, particiones_zero.csv (a single app: it is updated over cable) |
| onix-m69 | The M6.9 board of the final Pin | Round AMOLED 390 × 390 (AUO, W022 driver) | 4 IM73D122 in PDM | 8 MB |

All of them have `-DBOARD_HAS_PSRAM`. Memory runs in `qio_opi`, except on the Zero, which uses `qio_qspi` because its flash and its 2 MB of PSRAM are 4-line. The tunnel comes in with `TUNEL_NUBE=1`, `CONFIG_WIREGUARD_MAX_PEERS=1` and `CONFIG_WIREGUARD_MAX_SRC_IPS=2` (a single peer, your cloud). The prototype sends Serial out through the UART (CH343) and not through USB-CDC (`ARDUINO_USB_CDC_ON_BOOT=0`) because that is the port used for uploading and for the monitor. The Zero only has the chip's own USB, so its Serial does go through USB-CDC.

| Library | Version | What for |
| --- | --- | --- |
| Arduino_GFX | 1.6.0 | The in-memory canvas and the GC9A01, ST7789 and custom W022 drivers |
| ESP32-audioI2S | 3.1.0 | Downloading and decoding MP3 over HTTP and WAV from LittleFS, I2S output to the speaker |
| ArduinoJson | 7.4.2 | Reading the state and building the events |
| JPEGDEC | 1.8.4 | Decoding Ónix's screens to RGB565 |
| U8g2 | 2.35.30 | Fallback fonts and the OLED |
| libsodium | 1.10021.9 | Curve25519 for the Pin's keys (it goes before WireGuard, which needs it) |
| esp_wireguard | 0.4.8 | The tunnel (Noise_IKpsk2_25519_ChaChaPoly_BLAKE2s) as an lwIP interface |

## The files

| File | Lines | What it has |
| --- | --- | --- |
| src/main.cpp | 3,815 | The whole Pin: screen, eyes, microphone, knob, network, faces, menus, alarm clock, long recording, OTA and the PC-cloud switch |
| include/tunel.h | 294 | WireGuard: the Pin's X25519 keys in NVS «onix_wg», checking what comes in, bringing the tunnel up and down |
| include/conectar.h | 662 | Finding the PC (UDP, gateway, sweep), connect mode: its own network, DNS, web server, CORS, the QR and the two sequences |
| include/portal.h | 151 | The «Conectar un Pin» ("Connect a Pin") page in PROGMEM (it is generated from docs/pin-portal.html with herramientas/portal_h.py) |
| include/huella.h | 162 | Its own SHA-256, the short fingerprint, the network password and «¿esta página es mi app?» ("is this page my app?"). No Arduino: it is tested on the PC |
| include/letras.h | 19,468 (generated) | IBM Plex Sans and Mono with 8-bit edges in eight sets, from `herramientas/letras_pin.py` |
| include/digitos.h | 2,578 (generated) | The digits 0-9 and ":" with 8-bit alpha, in three sizes per screen (240 and 390), from `herramientas/digitos_pin.py` |
| include/firma.h | 45 | The Ed25519 signature of the firmware that arrives over Wi-Fi (`firma_valida()`) |
| include/firma_pc.h | 83 | HMAC-signed requests between the Pin and your PC, and the check of what the PC answers |
| include/configuracion.h | 179 | The **Configuración** (Settings) app on the knob |
| include/pines.h | 229 | Which GPIOs each board uses, and its switches |
| include/axp2101.h | 118 | The M6.9's PMIC: rails, charging, power button |
| include/panel_w022.h | 91 | The driver for the AUO X120BLN02 AMOLED |
| include/config_local.h | - | Wi-Fi, IP and token for the original prototype. It is not shared; since v0.5 the Pin connects from the app |

## What changed from 0.7.4 to 0.9.0

From October 25 to November 20 the firmware went through seven versions. The protocol with Ónix is still `X-Onix-Version: 6`; what changed is how each request is authorized, that there is now a battery, and the whole interface.

| Version | What changed |
| --- | --- |
| 0.7.5 | Only installs signed firmware: `include/firma.h` uses Ed25519 to check what the PC that compiles it signed |
| 0.7.6 | Does not reinstall the firmware it already has. Configuración adds «Conectado a» ("Connected to"), which says which computer it is talking to |
| 0.7.7 | Signs its requests and checks your PC's answers (`include/firma_pc.h`). Measures the battery (`medir_bateria()`) |
| 0.7.8 | Battery with more margin, tired eyes on low battery, critical battery and a charging screen |
| 0.7.9 and 0.8.0 | The knob goes into and scrolls through the lists of assignments, calendar and to-dos (`carat_con_lista()`); after reading a task you go back to the list |
| 0.9.0 | The interface like a watch dial, no games (`include/juegos.h` was deleted), and the `onix-zero` environment for the hand-built Pin |

## What changed from 0.9.0 to 0.9.10

From November 21 to 27, with the hand-built Pin finally in hand, ten versions came out. The protocol is still `X-Onix-Version: 6`. Almost all of it comes from testing the real board and connecting it to any Wi-Fi.

| Version | What changed |
| --- | --- |
| 0.9.1 | The INMP441 microphone gets the same fourth-order 250 Hz high-pass the analog one already had, and x4 gain instead of x8. In the first test it was getting almost pure low end (the bass of the music in the room, breathing up close), it clipped up to 32% of the audio and the Pin thought there was always voice |
| 0.9.2 | The small Pin's knob: on the Zero the rotation pins are swapped in `pines.h` (no resoldering), the EC11 is half-step (2 changes per click) and it now knows that at the first detent, and turning always goes to the next face: a list (tasks, calendar, to-dos, assignments) opens with a click |
| 0.9.3 | No more little dots on the right edge when you turn the knob |
| 0.9.4 | Timer, Alarma (Alarm) and Configuración centered on the screen |
| 0.9.5 | Recording no longer stops by itself at 40 or 60 s. On the Zero the memory for recording is 896 KB and each 5 s chunk weighs 160 KB; only the network task uploaded them, and between one and the next it waits up to 20 s for Ónix. Now the fast task uploads each chunk as soon as it is saved and, if memory really does fill up (no network), it warns «Memoria llena: guardé lo grabado» ("Memory full: I saved what was recorded") |
| 0.9.6 | Networks with a username and password (WPA2-Enterprise with PEAP), like the one at school: the Pin's page and `/nube` accept `cuenta`, which is saved with the network (`wifi_entrar()`). It does not check the server certificate |
| 0.9.7 | The eye color you pick in the app is now the one that shows up (the app numbers Lavanda (Lavender) 0 to Blanco (White) 5 and the firmware had them backwards), and the fingerprint goes away from the screen as soon as you say «Sí, dice lo mismo» ("Yes, it says the same") |
| 0.9.8 | On a network with the same name as the backup hotspot it no longer assumes Ónix is on the gateway: `host_onix()` always returns the address it found. The laptop's hotspot still works because the search asks the gateway whether it really is Ónix |
| 0.9.9 | The QR to join the Pin's network, the optional code if the Pin is already yours, and up to 5 saved networks (`MAX_REDES`, 3 before) |
| 0.9.10 | The iPhone can now join the Pin's network («No se puede conectar a la red», "Unable to join the network"). It is below, in "Connecting from the app" |

## Tasks and cores

The ESP32-S3 has two cores. ESP-IDF's Wi-Fi and lwIP live on core 0, and Arduino's `loop()` runs on core 1. Ónix splits the work like this: **core 1 only draws and reads buttons**, and everything that waits on the network goes to 0. If a request takes 25 s, the screen keeps going at 30 frames per second.

| Task | Core | Priority | Stack | What it does |
| --- | --- | --- | --- | --- |
| loop() | 1 | 1 (Arduino) | - | Knob, button, deciding what is shown, drawing, `audio.loop()` (the MP3 decoder) and, with an I2S or PDM microphone, `leer_mic()` |
| tarea_mic | 0 | 3 | 4 KB | Only with the MAX4466: reads the ADC through DMA, filters and hands the samples out. It has the highest priority so it does not lose samples |
| tarea_escribir | 0 | 2 | 6 KB | Writes the full chunks of a long recording to LittleFS or eMMC |
| tarea_red | 0 | 1 | 12 KB | /pin/estado long polling, PC-cloud switch, tunnel, uploading chunks, OTA. The big stack is because of the state JSON and WireGuard |
| tarea_volumen_pc | 0 | 1 | 6 KB | The quick stuff: queued events, app lists, clicks, sending your voice and hands-free, the PC's volume |
| tarea_conectar | 0 | 1 | 8 KB | Only in connect mode: DNS and web server for the Onix-XXXX network |
| intento / nube_intento | 0 | 1 | 8 / 10 KB | One pairing attempt with the PC or through the tunnel, kept separate so the page keeps answering |

The voice goes through `tarea_volumen_pc` and not `tarea_red` because that one sits for up to 20 s waiting for the state: before, your question waited for it to finish. `loop()` wakes it up with `xTaskNotifyGive()` as soon as there is something to send, and it sleeps in `ulTaskNotifyTake()` with a 1 s limit. Shared data is protected with two mutexes: `candado` (eyes, screen, faces, events) and `tunel_mtx` (the tunnel config and the public key). The chunks of a recording go through the `cola_trozos` queue (2 slots of `Trozo`: pointer, length, number and id).

| Buffer | Size | Where |
| --- | --- | --- |
| `buf_voz`: your voice when you talk to it | 30 s × 16,000 × 2 = 960,000 bytes (15 s on the Zero, `VOZ_MAX_SEG`) | PSRAM |
| `buf_libre`: one hands-free phrase | 6 s = 192,000 bytes | PSRAM |
| `vad_previo`: the half second before | 8,000 samples = 16,000 bytes | Internal RAM |
| `trozos[0`], `trozos[1`]: long recording | 10 s each = 320,000 bytes (5 s on the Zero, `TROZO_SEG`) | PSRAM |
| `img_fb`: the decoded image | 240 × 240 × 2 = 115,200 bytes (390: 304,200) | PSRAM |
| Each downloaded JPEG (pages and faces) | Up to 400,000 bytes | PSRAM |
| The I2S channel for the microphone and speaker | Whatever the driver asks for | Internal RAM, forced |

The I2S part has a catch: on the S3, PSRAM comes before internal RAM in the memory list and the I2S driver creates its channel there, but DMA requires internal RAM («user context not in internal RAM») and the Pin rebooted in a loop. `i2s_en_ram_interna()` grabs all the free PSRAM for a moment (up to 64 blocks), creates the microphone and the speaker, and lets it go.

## Audio: capture

Everything goes to Ónix in the same format, no matter the board: **signed 16-bit PCM, 16 kHz, mono, little endian, no WAV header** (`TASA = 16000`). It is what Whisper eats without converting and it weighs 32 KB per second, which is nothing on Wi-Fi.

| Board | How it reads | DMA and cushion | From raw to 16 bits |
| --- | --- | --- | --- |
| Prototype (MAX4466) | Continuous ADC1 (`adc_continuous`) on GPIO 1, 12 dB attenuation, TYPE2 format | 65,536-byte buffer (about 16,000 results, ~1 s), 1,024-byte frames; reads with a 50 ms limit | 12 bits, the slow average is removed (24.8 fixed point), high-pass and ×16 |
| INMP441 (Phase 1, new proto and Zero) | Standard Philips I2S on I2S1, left slot (L/R to GND), MCLK ×256 | 8 descriptors × 512 frames = 4,096 samples (~256 ms) | 24 bits left-aligned in 32. Since 0.9.1 it goes through the same fourth-order 250 Hz high-pass as the MAX4466 and ends up in 16 bits with x4 gain (x8 before, which clipped with a voice up close) |
| M6.9 (4 × IM73D122) | I2S PDM RX on I2S0 (on the S3, PDM only works there), CLK GPIO 6, data GPIO 7 | 8 × 512, the same | The peripheral already delivers 16 bits |

With an I2S microphone, `leer_mic()` empties the DMA from `loop()` without waiting (up to 8 reads of 1 KB per round). With the analog one there is a task of its own because the continuous ADC does block.

**The MAX4466 filter.** On the breadboard the OLED pulls current in pulses about 92 times per second, and that gets into the microphone as a 92 and 184 Hz hum. `tarea_mic` runs each sample through a 4th-order Butterworth high-pass at 250 Hz (two cascaded biquads with fixed coefficients for 16 kHz): the hum drops about 35 dB and the voice stays. Also, while it is listening to you, the OLED lowers its contrast to the minimum (`0x02`): less brightness, less hum.

**Level and background noise.** `medir()` averages the absolute value every 320 samples (20 ms). The level is smoothed (factor 0.3, about 100 ms) and the background noise is the room's **average** (it goes up 0.02 and down 0.05 per frame), frozen while it is recording you. Before, it was the minimum, and with high gain normal noise already looked like voice.

### Hands-free on the Pin: the VAD

With `MANOS_LIBRES` (on in the prototype, **Configuración › Manos libres**, Settings › Hands-free), every sample goes through `vad()` while you are not talking to it with the button, there is no mute, there is no long recording and you are not inside an app:

1. It always keeps the last half second in a ring buffer (`vad_previo`), so it does not cut off the "Ó" of Ónix.

2. Every 20 ms it computes the level. Its background noise goes down fast (0.05) and up very slowly (0.004): a steady noise stops triggering it.

3. It starts collecting when the level goes over **4 times the background noise and at least 2,000** for 4 frames in a row (80 ms). It copies the half second from before to the start of `buf_libre`.

4. It keeps going while there is voice (2.5 times the noise and at least 1,200). It cuts after **0.7 s of silence** or at **6 s**.

5. It only sends it if there was at least 0.4 s of voice after the start (not a bump, not an endless noise). It notes which face you had in front of you.

6. It rests 0.5 s, or 3 s if it was a 6 s noise, and `tarea_volumen_pc` sends it to `/pin/voz` with `X-Onix-Despertar: 1`. Ónix decides whether it started with «Ónix».

### Talking to it with the knob (prototype)

When you press, the Pin is already recording (in case you want to talk), but quietly: until **550 ms** (`CLIC_MS`) it does not know if it is a click or a hold, because a normal KY-040 click lasts 300 to 450 ms. After that it shows listening eyes. Once it is listening, letting go does not cut it (the button bounces): it stops after **1.2 s of silence** (counted after the first 2 s), with another press or at **15 s**. "Voice" is a level above 1.7 times the background noise, above the noise plus 12 and above 40% of the loudest you spoke: with the TV on, comparing only against the noise from before meant it never cut. A click on the eyes also opens listening without holding anything. If it recorded more than half a second, it sends it; if not, it goes back to rest. The buffer holds 30 s (`MAX_SEG`; 15 s on the Zero).

## Audio: what plays

- Ónix's voice arrives as a path in `audio`. `loop()` builds the address with `query_firmada()` and calls `audio.connecttohost()`: ESP32-audioI2S downloads the MP3 over HTTP, decodes it and outputs it over I2S to the MAX98357A (I2S0, or I2S1 on the M6.9 because PDM takes 0). The signature goes in the URL because that library does not send headers.

- Walkie notes take the same path with `/pin/walkie/audio/ID.mp3`. As soon as the Pin downloads an audio, the bridge removes it from the state so the Pin does not play it again on every round.

- While it plays, the knob is the volume (0 to `VOL_MAX`: 21 on the M6.9, 13 on the prototype's small speaker).

- The start and stop beeps (0.2 s, 660 and 990 Hz) and the «¿dónde está mi Pin?» ("where is my Pin?") sound (1.4 s, G-B-D) are generated by the Pin itself as 16 kHz WAVs in LittleFS the first time. In silent mode and at night no beeps play.

- The alarm clock plays `/alarma.wav` from LittleFS in a loop: it starts at volume 6 and goes up 1 every 4 s up to 19. When you are looking for the Pin it starts at 10 and goes up every 1.5 s. It goes quiet by itself after 10 min (finding the Pin: 90 s).

- Without a speaker (`TIENE_BOCINA 0`: the Zero and the prototype without an amplifier), the Pin does not even try to download the MP3.

## Long recording in 10 s chunks

It is the Plaud mode: the Pin records on its own, even if the Wi-Fi goes away, and uploads when it can.

1. It starts with the record button, by holding the crown 2.5 s on the M6.9, or with «graba la clase» ("record the class") (`grabar` in the state). The id is the current epoch (or `m` + 6 random hex digits if there is no time).

2. Every sample also goes to `trozo`. When it fills 160,000 samples (10 s), `guardar_trozo()` sends it to the queue and keeps going in the other buffer: the microphone never waits for the memory.

3. `tarea_escribir` saves it as `/grab/<id>_<n>.pcm.tmp` and renames it when done: a power cut never leaves a half-written chunk. If another chunk no longer fits (the size of one plus 48 KB; since 0.9.5, before the margin was two chunks), it marks `sin_espacio`, the recording closes and the Pin warns «Memoria llena: guardé lo grabado».

4. When it stops, it writes `/grab/<id>.fin` with the total number of chunks and the name.

5. `subir_grabaciones()` uploads **one file per round**. Since 0.9.5 it is mostly run by `tarea_volumen_pc`, the fast voice task, as soon as a chunk is saved; before, only `tarea_red` ran it, and between rounds that task waits up to 20 s for Ónix, so on the Zero the memory filled up at 40 or 60 s. It uploads the oldest .pcm to `/pin/grabacion/trozo` (streaming from the file), and only deletes it after a 200. When there are no chunks left, it sends `/pin/grabacion/fin`.

6. `recibir_trozo()` saves each chunk in `~/.onix/pin/grab/<id>/NNNNN.pcm` (the id is checked with a regular expression). `terminar_grabacion()` joins them in order into a 16 kHz WAV, notes in the log if chunks are missing, adds the marks you made and hands it to the recorder: Whisper, summary and Word.

The chunks go to LittleFS on the flash (on the prototype not much fits) or to the 16 GB eMMC on the M6.9 (4-bit `SD_MMC`, it formats itself the first time).

## The tunnel to the cloud (tunel.h): WireGuard

When your PC does not answer, the Pin talks to your cloud through a WireGuard tunnel. It is the only way: before there was a backup over direct HTTPS, but the Arduino core and the audio library **did not check the certificate**, so the home token reached whoever answered at that address. Adding the trusted roots and checking them on every request (including the MP3 player) was not possible with those libraries. WireGuard solves both ends with fixed keys: the Pin knows your cloud's public key and your cloud knows the Pin's. There are no certificates, no authority and no domain name to spoof.

| Piece | What it is like |
| --- | --- |
| The Pin's keys | X25519 (Curve25519). `tunel_llaves()`: 32 bytes from `esp_fill_random()` with the radio on (so the hardware randomness is good), "clamping" the same as `wg genkey`, the public key with libsodium's `crypto_scalarmult_curve25519_base`. They are made once and stay in NVS |
| Where they live | NVS «onix_wg»: `priv` and `pub` in base64 (44 characters). The private key **never leaves**: it is not sent or printed, and it is wiped from RAM with `sodium_memzero` as soon as the library has it |
| libsodium randomness | libsodium looks for /dev/urandom, which the ESP32 does not have: it aborted and the Pin rebooted in a loop. `randombytes_set_implementation()` gives it `esp_random()` |
| Endpoint | Your cloud's public IP and UDP **51820**. Numeric IPv4 only (no DNS: `host_tunel_ok()` rejects 0.x, 127.x, multicast and 10.77.x) |
| Addresses | Network 10.77.0.0/24. The cloud is 10.77.0.1; each Pin gets one from 10.77.0.2 to 10.77.0.254 |
| Routes | The Pin's interface has a /24 mask, and the single peer only allows 10.77.0.1/32 (`esp_wireguard_add_allowed_ip`). The tunnel is **never the default route**: the time, your PC and the internet keep going over the Wi-Fi |
| MTU | 1420 in the cloud (`MTU = 1420` in instalar_wireguard.sh). On the Pin it is not set: it keeps the library's (`WIREGUARDIF_MTU`, 1420). 1420 = Ethernet's 1500 minus 80 for IPv6, UDP and WireGuard |
| Keepalive | **25 s** (`TUNEL_KEEPALIVE`): an empty packet every 25 s so the NAT on the modem wherever you are does not close the UDP hole |
| Local port | Random (`listen_port = 0`): the Pin always initiates |
| Preshared key | None (`preshared_key = nullptr`) |

The only thing that goes into the Pin's WireGuard interface is traffic headed to 10.77.0.1. It goes out as encrypted UDP over the same Wi-Fi.

### The handshake

1. `tunel_subir(espera_ms)` reads the private key from NVS, builds `wireguard_config_t` with the server's public key, the Pin's IP, the endpoint and the keepalive, and calls `esp_wireguard_init()` once and `esp_wireguard_connect()` (up to 20 tries of 100 ms if it answers `ESP_ERR_RETRY`). All of it under the lwIP lock (`LOCK_TCPIP_CORE`): Arduino 3 checks that nobody calls lwIP in the middle of something else.

2. The library sends the Noise IK "handshake initiation": the Pin already knows the server's static key, so in a single round trip both sides prove who they are and derive the session keys (ChaCha20-Poly1305, BLAKE2s).

3. The cloud only answers if the Pin's public key is registered as a wg-pin peer. To any other key it answers nothing: to a scanner, UDP port 51820 looks closed.

4. The Pin waits up to 8 s (5 s on a retry), checking every 200 ms `esp_wireguard_peer_is_up()` and that the interface is up.

5. The session keys renew themselves every 2 min (`REKEY_AFTER_TIME` = 120 s) and are thrown away after 3 min without renewing.

### How the cloud knows it is your Pin

There are two locks in a chain. The first is WireGuard: the root helper `/usr/local/sbin/onix-wg-pin` writes each Pin as `[Peer] PublicKey = ... AllowedIPs = 10.77.0.X/32`, so a packet with source IP 10.77.0.5 can only come from whoever has that Pin's private key. The second is HTTP: `Tunel.autorizar(ip, token)` looks up the Pin by its tunnel IP and compares the SHA-256 of the tunnel key (`token_sha` in `~/.onix/wg_pines.json`; the key itself is not stored) with `hmac.compare_digest`. Another Pin's key, from another IP, does not work.

The cloud's firewall (iptables in raw, mangle and filter, plus ip6tables) lets in through wg-pin **only TCP to 10.77.0.1:8766**, does not forward anything from or to the Pins (not to the internet, not to Tailscale, not between them), nobody from another interface reaches 10.77.0.0/24, and it does not turn on `ip_forward`. If it cannot save the rules so they survive reboots, the installer stops.

### What it protects and what it does not

| Protects | Does not protect |
| --- | --- |
| What goes between the Pin and the cloud: encrypted and authenticated end to end | What goes between the Pin and your PC on your Wi-Fi: it is unencrypted HTTP, with the home token visible to someone on your same network |
| Someone pretending to be your cloud: they would need its private key, which lives in /etc/wireguard and only root can read | A stolen Pin: it has its key. It is removed with `instalar_wireguard.sh quitar Onix-XXXX` or QUITAR_PIN_NUBE.bat and its key ends up in «revocados» ("revoked") |
| A Pin getting into something else on the cloud: it only reaches port 8766 and only `/pin/*`, never `/cel/*` or the app | Availability: if your cloud or its public IP goes down, the Pin has nowhere to go |
| Another Pin using your tunnel key: each key only works from its own IP | The MP3 through the tunnel goes with the token in the URL, but inside the encrypted tunnel |

That is why `_ok_token()` does not let the Pin's token command anything through `/cel/*` unless it comes from Tailscale or the same machine: in a hotel someone could copy it off the Wi-Fi, but with it they can only do what the Pin does.

### When the cloud changes

In every state the PC sends `nube_ep` (IP:port) and `nube_srv` (8 characters of the server's key). If they do not match what is saved, the Pin marks the tunnel as bad (`tunel_mal` in NVS) and asks your PC for it again with `POST /pin/nube`. The PC answers according to `EnLaPC.para_el_pin()`: `ok` with the new info; `pendiente` or `reintenta` (pending or retry: the cloud does not have it yet), and the Pin asks again in 1, 2, 4... up to 32 min without forgetting anything; `quitado` (removed: its key is revoked), and only then does it delete the tunnel info, keeping its keys; `sin_alta` (not registered) if that key was never tied to a code. With the home token you cannot slip in another key: the PC only answers for the (name, key) pair that was tied when pairing.

## Connecting from the app (conectar.h, portal.h, huella.h)

The Pin goes into connect mode if it has no saved Wi-Fi, if you hold the crown and the record button for 3 s, if you choose **Configuración › Conectar a otro Wi-Fi** (Settings › Connect to another Wi-Fi), or if the app asks for it (`conectar` in the state). `tarea_red` and `tarea_volumen_pc` stay still and `tarea_conectar` sets this up:

- First it lets go of your old Wi-Fi (0.9.10): it turns off the core's automatic reconnect (`WiFi.setAutoReconnect(false)`), waits 800 ms for the network task to leave `conectar_wifi()` (it does that on its own when it sees `modo_conectar`) and disconnects.

- It switches to `WIFI_AP_STA` with no power saving (`WiFi.setSleep(false)`: with power saving the Pin's network lost beacons), scans the 2.4 GHz networks (up to 20, no repeats, from strongest to weakest, marking the ones that ask for an account) and puts its network on the **channel of the strongest one**, almost always your home's: that way the phone does not drop off when the Pin jumps to it. If that channel is not between 1 and 11, it uses 6: an iPhone in Mexico does not use 12 and 13.

- It turns on the `Onix-XXXX` network (the last 4 hex digits of the AP's MAC) with **WPA2 and a new password every time**: 10 letters from `abcdefghjkmnpqrstuvwxyz` (no i, l or o, which are easy to confuse), taken from 64 bytes of radio randomness using only the bytes below 230 so that the 23 letters come out evenly (`clave_ap()`). It shows on the screen.

- **The QR** (0.9.9, `qr_red()` and `dibujar_qr()`): while it waits, the screen shows a QR with `WIFI:T:WPA;S:<red>;P:<contraseña>;;` and the password below it. The phone's camera joins the network without typing anything and the portal opens by itself. It is built by ESP-IDF's `qrcode` component, which the core already includes (`esp_qrcode_generate`); if it were missing, the firmware would still compile, with no QR (`__has_include`).

- IP 192.168.4.1 /24, a DNS on port 53 that answers that IP for any name, and a `WebServer` on 80. The addresses iOS, Android and Windows use to check for internet (`/hotspot-detect.html`, `/generate_204`, `/connecttest.txt`...) redirect with a 302 to the page: that is why the iPhone opens the captive portal by itself.

- If it is not connected within 10 min (`CONECTAR_MAX_MS`), it restarts as it was. A click on the crown cancels; holding it 1.2 s exits and restarts.

> **Why the iPhone said «No se puede conectar a la red» (fixed in 0.9.10).** The Pin has a single antenna for its own network and for your Wi-Fi. With connect mode on, it kept looking for your old Wi-Fi: the network task's `conectar_wifi()` (up to 20 s per saved network) and the core's automatic reconnect, which starts over every time it does not find the network. Every search moved the antenna to another channel and the `Onix-XXXX` network moved with it, so the iPhone never managed to join. It happened mostly when the Pin could not find your Wi-Fi, which is exactly when you want to connect it. The automatic reconnect is only turned on while it tries the network you picked (`cx_entrar_wifi()`).

| Pin route (192.168.4.1) | What it does |
| --- | --- |
| GET / | The `portal.h` page (PROGMEM, about 9 KB): you pick the network, the password, the username if the network asks for it, and the code |
| GET /hola | `{onix_pin: 1, id, version, nube, vinculado}`. `vinculado` says whether the Pin already has its key with your PC: then the page does not ask for the code (0.9.9). To your cloud's app (not to the Pin's page) it also gives `wg_pub`, and from then on the screen shows the fingerprint |
| GET /redes | The scanned networks, in JSON, with `cuenta: true` on school or office ones. Since 0.9.10 it only rescans if the list is empty or more than 3 min old: every scan moves the antenna, and the phone that was joining dropped off |
| POST /conectar | With your PC: `{ssid, clave, cuenta, codigo}`. The code is optional if the Pin is already yours (`sin_codigo`); a new Pin always asks for it. It starts `tarea_intento` |
| POST /nube | With your PC off: `{ssid, clave, cuenta, codigo, nube: {endpoint, server_pub, ip}}`. It answers with its `wg_pub` again |
| POST /cerrar_red | The app already has everything: the Pin turns off its network in 2.5 s and your phone goes back to its Wi-Fi |
| GET /estado | `{estado, detalle}`: esperando, probando, buscando, vinculando, esperando_nube, listo, wifi_mal, sin_pc, codigo_mal, sin_nube (waiting, trying, searching, pairing, waiting for the cloud, ready, bad Wi-Fi, no PC, bad code, no cloud) |

**CORS.** The phone app opens over http on your Tailscale and talks to the Pin from the browser, so the Pin sends `Access-Control-Allow-Origin` to only two kinds of origin: its own page (`http://192.168.4.1`) or one that is `http://` + an IP in 100.64.0.0/10 or a short name with no dots (MagicDNS), with or without a port (`origen_de_tu_nube()`). No https, domains, users or IPv6. It answers the preflight with `Access-Control-Allow-Private-Network: true` (Chrome asks for it to talk to a private IP) and, as soon as a page sends it your Wi-Fi, only that same page can continue. An https page could not talk to the Pin anyway, since it is http.

**The fingerprint** (`huella_corta()`): the first 8 bytes of the SHA-256 of the 32 bytes of the public key, in hex in groups of 4, "A1B2 C3D4 E5F6 0718". It is the same calculation in the firmware (its own SHA-256 in huella.h, so it can be tested on the PC), in Python (`pin_nube.huella_corta()`) and in the app (`huella.js`). 64 bits are enough for you to compare by eye: nobody can make another key with the same fingerprint on purpose.

### With your PC on

1. App › Pin › Conectar un Pin. The PC generates a 6-digit code with `secrets.randbelow(10**6)`. It lasts 15 min, works once and dies after 5 bad tries. Asking for another one cancels the previous one.

2. You put the Pin in connect mode. With the phone's camera you scan the QR on its screen (or join `Onix-XXXX` with the password shown below it); iOS opens the page.

3. You pick your Wi-Fi, enter its password (and your username if it is a school or office network) and the code, and tap **Conectar** ("Connect") (`POST /conectar`). If the Pin is already yours and you are only changing Wi-Fi, the code is optional: the Pin joins, saves the network, looks for your PC and saves its address (`guardar_pc()`) and says «Wi-Fi guardado» ("Wi-Fi saved"); if that computer lost the Pin's key, the code registers it again. From then on the screen shows the Pin's fingerprint.

4. `tarea_intento`: it joins your Wi-Fi (15 s limit) with its own network still on, looks for the PC (`descubrir_pc()`) and sends it `POST /pin/vincular` with `{codigo, id, modelo, version, wg_pub}` (only the public key).

5. The PC only accepts this from your Wi-Fi (`_de_la_red()`) and checks the code in constant time; each bad code costs 1 s. If it is good, it answers with the bridge token (if there was none, it creates it with `secrets.token_urlsafe(24)`), the port, your name and `nube_pendiente`: it ties the (name, key) pair in `~/.onix/pin/nube.json` and registers it in your cloud in the background (`POST /api/pin/wg` over Tailscale), without making the Pin wait.

6. The Pin saves the network (up to 5, the good one in front), the IP, the port and the token in NVS. It turns off its network so your phone goes back to its Wi-Fi, and leaves the fingerprint on the screen for 3 min or until a click.

7. The app asks `/app/pin/vinculo` every 2.5 s. When it says «listo» ("ready"), it shows the fingerprint of the key that reached your PC. If it is not the one on the screen, `/app/pin/rechazar`: your PC drops that key and revokes it in your cloud forever (someone on your Wi-Fi pretended to be your PC).

8. The Pin restarts already connected and later picks up its tunnel info with `POST /pin/nube`.

### With your PC off (the app as the messenger)

1. The app asks your cloud for the code (`/app/pin/codigo` with `modo: nube`, or with no mode if your PC does not answer). `Tunel.nueva_sesion()` gives the code, reserves a free IP and returns the public part: `{endpoint, server_pub, ip}`. The app saves it in case iOS reloads it.

2. On the phone you join `Onix-XXXX` and go back to the app without closing it. Every 2.5 s the app tries `GET http://192.168.4.1/hola`: when it answers, the app saves the Pin's `wg_pub` and `id` and shows you its fingerprint.

3. You compare it with the Pin's screen. If it does not match, that network was fake and the app passes it nothing, not even your Wi-Fi.

4. Once confirmed, the app sends `POST /nube` with your Wi-Fi, the code and the public tunnel info. The Pin checks everything (`tunel_de_json()`: base64 of 32 bytes, IP from 10.77.0.2 to .254, numeric endpoint) and answers with its key again; if it is not the same, the app stops.

5. `tarea_nube_intento`: the Pin joins your Wi-Fi and goes to «esperando_nube». The app sees that in `/estado` and sends `/cerrar_red`: the Pin turns off its network (or on its own after 90 s) and your phone goes back to the internet.

6. The app sends `/app/pin/registrar` with `{codigo, wg_pub, id}`. The cloud checks the code and registers the key as a peer with the reserved IP, **pending and with no tunnel key**.

7. Meanwhile, the Pin tries to bring up the tunnel every 6 s. As soon as the cloud has its key, the handshake goes through and the Pin sends `POST /pin/vincular` through the tunnel to 10.77.0.1. `vincular_sesion()` checks that it comes from the reserved IP, with the same id and the same key, and checks the code. It gives the Pin **only its tunnel key** (`secrets.token_urlsafe(32)`; its SHA-256 is what gets stored), never the home token. The code dies.

8. The Pin saves everything in «onix_wg» and restarts. That Pin only talks to your cloud until you connect it once with your PC on. If it does not succeed within 12 min, it goes back to what it had before (`tunel_cargar()`).

## Updating the firmware over Wi-Fi

The computer that has the Pin compiles and serves; the Pin downloads, verifies and writes to the other half of the flash. There is no firmware in the cloud: it asks the computer that has the Pin.

1. Every 20 s, `_bucle_auto_fw()` checks whether the Pin's code (`src/`, `include/`, platformio.ini) is newer than its `.pio/build/<placa>/firmware.bin`. If it is, it runs `pio run -e <placa>` (20 min limit) once per change: if it does not compile, it does not loop. The board comes from `X-Onix-Placa`.

2. There is a new one if the .bin is more than 120 s newer than `X-Onix-Compilado`. With `pin.actualizar_solo` (on by default) it is sent by itself once the Pin has gone **1 minute without use** and is not recording; the same .bin, only once. Also from the app: **Pin › Actualizar** (Pin › Update).

3. `actualizar_pin()` checks that the .bin is bigger than 100 KB and starts with **0xE9** (the magic byte of an ESP32 image), keeps it in memory with a random id, signs it with that computer's Ed25519 key (`~/.onix/firma_pin.key`; its public key goes inside the firmware, in `include/llave_firma.h`) and puts `actualizar: {id, sha256, n, firma}` in the state.

4. The Pin sees it. If that SHA-256 is the one of the partition that is already running, it does not install it again; if the request has no signature, it does not either («Sin firma. Sigue el de antes», "No signature. Keeping the old one"). If it passes both checks, it goes to the «Actualizando» ("Updating") screen (the edge with the percentage and «No lo apagues», "Do not turn it off") and downloads `/pin/firmware.bin?id=...` (valid for 10 min). It only continues if the size is exactly `n` and `Update.begin(n)` accepts it.

5. It reads in 4 KB blocks, computing the SHA-256 with mbedTLS as it goes and writing with `Update.write()`. If 15 s pass with no data, it gives up.

6. At the end it compares the SHA-256 with the one the PC gave and checks the signature over the size and that SHA-256 (`firma_valida()`). Only if both pass does `Update.end(true)` mark the new partition for the next boot, and the Pin restarts in 1.5 s. If not, `Update.abort()`: «No se pudo. Sigue el de antes» ("It didn't work. Keeping the old one").

| Partition | 8 MB (Phase 1, M6.9) | 16 MB (prototype) |
| --- | --- | --- |
| nvs | 0x9000, 20 KB | 0x9000, 20 KB |
| otadata | 0xE000, 8 KB (which app boots) | same |
| app0 (ota_0) | 0x10000, 3.2 MB | 0x10000, 6.25 MB |
| app1 (ota_1) | 0x340000, 3.2 MB | 0x650000, 6.25 MB |
| spiffs (LittleFS) | 0x670000, 1.5 MB | 0xC90000, 3.4 MB |
| coredump | 64 KB at the end | 64 KB at the end |

The Zero comes with 4 MB and the firmware does not fit twice: `particiones_zero.csv` leaves a 20 KB nvs, an 8 KB otadata, a single 3 MB app at 0x10000, an 896 KB spiffs for the recordings and a 64 KB coredump. Firmware 0.9.10 takes up 2.23 MB (2,339,488 bytes) of those 3 MB. That is why that board is updated over cable, with `SUBIR_AL_PIN.command`, which recognizes which Pin it is by its flash size (4 MB: `onix-zero`; 16 MB: `onix-proto-nuevo`). With `bash SUBIR_AL_PIN.command limpio` it first erases what is saved on the Pin (the old Wi-Fi and what you picked in Configuración).

**Rollback.** With two app partitions, the old firmware stays whole while the new one is written to the other partition: a power cut halfway does not break anything. Core 3.1.3 comes with `CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE`, but `initArduino()` marks the app as good as soon as it boots (`verifyOta()` always says yes and the firmware does not change that). In other words: if the new image does not even boot, the bootloader goes back to the previous one; if it boots and crashes later, it stays with the new one and you have to upload another one over cable. The SHA-256 is what keeps a truncated .bin from being installed.

## The interface: a watch dial

In 0.9.0 everything the Pin draws was redone around a single idea: it is a watch dial. Black background, bone text, two warm grays and a single color that points something out. It is the app's night palette (Vitrina), and the constants are together in `main.cpp`:

| Constant | Color | What for |
| --- | --- | --- |
| `NEGRO` | 0 (the panel's black) | The background: it blends into the bezel, with no visible edge |
| `TINTA` | `#EDE8DF`, bone | What you read, the numbers and the default eyes |
| `TENUE` | `#A69E93` | Labels, the status line, the menu neighbors |
| `LINEA` | `#3A332E` | The unlit ticks on the edge and the little lines |
| `AMBAR` | `#D9A04A` | The only color: «te escucho» ("I'm listening"), how much Claude you have used, the little bar of a notice, the battery below 20% |
| `ROJO` | `#F2665E` | Only warns: recording, usage of 90% or more, battery below 10%, an error while updating |
| `GRIS` | `#5E5B56` | Asleep and mute |

### The edge: 120 ticks

Progress is no longer shown with a thick ring but with 120 thin ticks on the edge (`ORILLA_MARCAS`), with a 7 u margin, 6 u long and 1.3 u wide, where 1 u is 1 px on the 240 screen.

- `preparar_anillo()` runs once: it goes through the screen's pixels and saves in PSRAM, for each pixel that falls in the band, its position, the tick number it belongs to and how much the tick covers it (`PixAnillo`). That way the ticks come out with smooth edges without computing anything on each frame.

- `dibujar_anillo(fraccion, color)` lights the ticks from 0 up to the one it should, starting at the top and going clockwise. With 0.999 or more it lights them all.

- `orilla(fraccion, color, pista)` is the usual one: all the ticks unlit in `LINEA` and, on top, the ones you have completed.

| Who uses the edge | How |
| --- | --- |
| Listening | The whole edge in amber |
| A timer | What is left, in bone; it blinks during the last 10 s |
| Your face with a ring | Claude usage in amber (red from 90%) or how much of the day has gone by, in light gray |
| The time face | The minutes of this hour and a dot where the hour hand would be |
| Volume, of the Pin or of the PC | The volume fraction and the number below |
| Charging | For the first 4.5 s after plugging in, how much charge the battery has |
| Holding the crown, restarting | How much is left of the 6 s to turn off (with a tick at 2.5 s) or of the 5 s to restart |
| Updating | The percentage downloaded |
| The alarm that is ringing | The whole edge, pulsing |

On the prototype's OLED the edge does not fit in the strip you can see: `dibujar_anillo()` paints a little bar at the bottom.

### Letters and numbers

Only IBM Plex, generated from the brand's TTF files with two scripts that write a `.h` with 8 bits of alpha per pixel:

- `herramientas/letras_pin.py` writes `include/letras.h` with eight sets (`JUEGOS`): Plex Sans 400 and 600 at 12 and 15 px, Plex Sans 600 at 18 and 22 px, and Plex Mono 500 at 12 and 19 px. It includes ASCII, accents, ñ, "¿", "¡" and the degree sign. It is generated for both screens: the sizes are those of the 240 one, and on the 390 one they grow in proportion.

- `herramientas/digitos_pin.py` writes `include/digitos.h`: the digits and ":" in three sizes per screen. `DIG_GRANDE` (56 u) and `DIG_MEDIO` (27 u) are in Plex Sans Condensed 600, and `DIG_CHICO` (13 u), which is for the status line, in Plex Mono. Each set stores `abajo`, how far the curves of the 0 or the 8 go below the baseline, to center the number by what you actually see.

- Plex Mono is only used for the status line (the battery, notices, «Marcado 12:34» ("Marked 12:34"), the live value of a face) and for things you copy letter by letter: the password of the Pin's network and the fingerprint.

- `letras_para()` swaps each u8g2 font the old code asks for with its Plex set; `linea()` only falls back to u8g2 if there is no equivalent.

### Nothing gets cut with an ellipsis

- `linea_suave()` centers a line in the width the circle has at that height (`cuerda_renglon()`). If it does not fit, it goes down to the next size (`letra_menor()`); if it still does not fit, `dibujar_desvanecido()` fades the text out over the last 22 px toward the edge.

- `parrafo()` splits a long text into as many lines as needed (up to 4), each one with the width of the circle at its height, and returns how many came out so what goes below can be placed.

- One exception remains: without smooth fonts (the OLED), `linea()` still uses u8g2 and there it does cut with three dots.

### Menus, with no pill

`dibujar_menu()` draws the lists of Ónix and Configuración. The selected item is the one in the middle: you can tell by where it is, by its size (`LT_GRANDE_B`) and because it is the brightest. If it is long it takes up to three lines. The neighbors are smaller and fade toward the edge (`color_entre()` from `TENUE` to `LINEA`), the list slides when you turn, and a 44° arc on the right edge shows where you are. In Configuración the value goes in a small line below the name: `cf_fila()` returns «nombre» ("name"), a line break and «valor» ("value").

### The rest

- **Own faces** (`dibujar_nativa()`): one well-placed word and, if something is running, its value on top in Plex Mono (what is left on the timer, the next alarm, «2 puestos» ("2 set")). No little drawings.

- **Notices** (`dibujar_aviso()`): the status line below the eyes, up to two lines, no box. The progress bar is 72 px long and amber.

- **The weather in the eyes** (`dibujar_icono_clima()`): sun, moon, cloud, rain and drop, in line art, in one color.

- **The eyes:** five shapes (`OJOS_NOMBRE`: clásicos, píldora, brillitos, robot, grandes, that is classic, pill, sparkles, robot, big) and six colors (`COLOR_NOMBRE`: hueso, the default bone, then menta, ámbar, cielo, rosa, lavanda, that is mint, amber, sky, pink, lavender). The color only changes the eyes (`color_ojos()`).

- **Texts with no first person:** «Tu Pin está aquí» ("Your Pin is here"), «Sin acceso a tu Wi-Fi» ("No access to your Wi-Fi").

*The eyes with time and weather · Listening · Thinking · A running timer · Claude usage on the edge · Charging · Low battery · Asleep · Mute · Recording · A list · Settings · A notice · Volume · Updating*

*Renders of firmware 0.9.0 in a simulator of the 240 × 240 round screen.*

## The screen

Everything is drawn on an in-memory canvas (`Arduino_Canvas`, RGB565) the size of the screen and sent whole with `flush()`: **30 frames per second** (every 33 ms), 5 when asleep. Without a canvas, the eyes flickered because they were erased and redrawn straight on the panel.

- **Ónix's screens:** `bajar()` brings the JPEG into PSRAM (`h.getSize()` first, nothing without a Content-Length or over 400 KB) and `JPEGDEC` decodes it to little endian RGB565 onto `img_fb`, centered. For a screen with several pages, the first one is shown as soon as it arrives and the rest come after.

- **What the Pin draws on top** (`dibujar_encima()` and `dibujar_tarjeta()`): the time and the countdown with the Plex digits, the timer ticks, the red recording dot, the tiny weather, the notices and the volume. The ticks use the same measurements as `pin_pantallas.py`, so they land exactly on the ones the PC drew.

- **Smooth fonts** (`letras.h`): `linea()` uses 8-bit IBM Plex whenever there is a set equivalent to the u8g2 font it is asked for (above, "Letters and numbers").

- **Round (GC9A01)**: SPI at 40 MHz; on the prototype with 20 cm wires, at 20 MHz because the signal arrived dirty. `LienzoCorrido` shifts the image a few pixels (**Configuración › Centrar pantalla**, Settings › Center screen, NVS `aj_cx3`, `aj_cy3`, 3 and 2 by default) because the glass does not sit exactly over the center of the pixels; the shift is done in memory and the panel always gets the full frame from (0,0), because sending it cropped came out skewed diagonally.

- **OLED (prototype)**: `OledOut` halves the 240 canvas taking the middle strip, lights a pixel if any of the source pixels is over a certain brightness, flips it if it is upside down and only sends over I2C (200 kHz) if something changed. Every 3 s it checks whether the OLED answers; if not, it resets the bus. Every 10 s it resends the image even if it has not changed.

- **AMOLED (M6.9)**: `Panel_W022` over 4-wire SPI. Power-up in AUO's order: VDDIO 1.8 V (BLDO2) → VCI 3.3 V (ALDO4) → reset → `SLPOUT` → 120 ms → ELVDD/ELVSS (`AMOLED_EN`, GPIO 48) → `DISPON`. RGB565 (`COLMOD 0x55`), TE on V-blank, brightness through DCS command 0x51, and it starts black: the eyes are drawn first and then the brightness goes up, with no flash. `INIT_PROVEEDOR` is empty until DisplayModule sends its code.

## The knob and the buttons

| Gesture | Prototype and Zero (KY-040 or EC11) | M6.9 (crown through the AXP2101) |
| --- | --- | --- |
| Turn | Interrupt on CLK and DT with a 16-state quadrature table. It adapts by itself to encoders with 4 or 2 changes per click: since 0.9.2 it knows it is half-step (like the EC11) at the first detent and does not lose that click; before, it took three. A step backwards less than 80 ms after the previous one is bounce. It is checked every 30 ms | MT6701 over I2C (0x06), 14-bit angle mapped to 4,096: a click every 15° (24 per turn). Phase 1: AS5600 (0x36), 12 bits |
| Release | Counts after **120 ms** in a row without pressing: the button bounces | The AXP reports it by IRQ (press and release edges) |
| Click | Under **550 ms**: enter, choose or close | Under **600 ms**: one tap listens, another one sends |
| Hold | Over 550 ms: it listens to you. Inside an app, 0.9 s exits | Release between 2.5 and 6 s: record or stop the class |
| Turn off | - | 6 s: turns off (`axp::apagar()`). 10 s: the AXP cuts power in hardware even if the program is frozen |
| Restart | Tap, tap (less than 800 ms apart) and hold 5 s, only from the eyes | Tap, tap and hold 5 s; the edge fills up |
| Record button (GPIO 38; GPIO 3 on the Zero) | A tap of 30 to 700 ms: starts or marks the moment. While recording, holding 2 s stops it. When not recording, holding does nothing (so it does not start by itself in your pocket) | - |
| Crown + record 3 s | Connect mode | - |

When it is asleep, the first turn or click only wakes it up. Inside an app, after 30 s without touching it, it exits by itself. With **Configuración › Invertir perilla** (Settings › Invert knob) the direction flips.

## Power (AXP2101, M6.9 only)

The first thing that runs in `setup()` is `axp::iniciar()` over `Wire1` at 400 kHz (address 0x34), before anything else, to leave the rails in a known state. The generic AXP2101 comes from the factory with DCDC1 to 4, ALDO1, ALDO3, BLDO1 and CPUSLDO on; the M6.9 only uses some of them:

| Register / rail | Value | Why |
| --- | --- | --- |
| DCDC1 | 3.3 V, the only DCDC on | The system. DCDC2 to 4 get their UVP removed before they are turned off so they do not take everything down at boot |
| ALDO2 | 1.8 V | Microphones (it goes through the mute switch) |
| ALDO3 | 3.3 V | The crown (MT6701) |
| ALDO4, BLDO2 | 3.3 V and 1.8 V, off until the panel asks for them | The AMOLED's VCI and VDDIO, in AUO's order |
| USB limit (0x16) | 500 mA | What any USB 2.0 port gives |
| Charging (0x62, 0x64) | 300 mA, up to 4.20 V | The cell is high voltage (4.35 V) but it stays at 4.20 until Grepow confirms it |
| NTC (0x50, 0x54, 0x55) | The pack's 10 kΩ | So it does not charge outside the safe temperature range |
| Button (0x27) | Long 2.5 s, off 10 s, on 1 s | The long press is "record"; the 10 s are the forced shutdown |
| Interrupts (0x41) | Short, long, press and release | With the edges the Pin measures by itself how long you hold it |

`apagar_pin()` stops the recording (what was recorded stays), turns off the amplifier and the screen, and writes bit 0 of register 0x10: everything turns off, and it keeps charging if it is plugged in. On Phase 1, without an AXP, it uses deep sleep and wakes up with the button. On the prototype and the Zero, it also sends the panel to sleep (`displayOff()`) and keeps its backlight off by holding the pin during sleep: before, the floating pin turned it back on.

## The battery on the prototype and the Zero

Without an AXP2101, the battery is measured with a divider of two equal resistors into an ADC pin (`BAT_ADC_GPIO`, GPIO 1; `BAT_FACTOR` 2.0). `medir_bateria()` does it, since 0.7.7:

1. Every 20 s it takes 16 readings with `analogReadMilliVolts()` and averages them. If the result falls outside 2.8 to 4.6 V or the readings jump around by more than 250 mV, there is no battery to measure (`bat_pct = -1`) and Configuración says «sin medidor» ("no meter").

2. It smooths the value (70% of the old one, 30% of the new one) and gets the percentage from an 11-point table: 3.30 V is 0%, 3.70 V is 25%, 3.80 V is 50%, 4.00 V is 80% and 4.18 V is 100%.

3. The prototype does not have the charger's signal, so «cargando» ("charging") comes from the trend: it compares against 2 minutes ago and turns it on if the voltage went up more than 25 mV (or more than 8 mV once above 4.17 V); it turns it off if it went down more than 15 mV.

4. When it drops below 10% it sends the `bateria` event once and Ónix lets you know. The percentage also travels in every state (`X-Onix-Bat`, `X-Onix-Carga`).

On the screen (`dibujar_pila()`), the battery is not shown all the time: it shows for 4 s on wake, stays fixed in amber below 20% and blinks in red below 10%. At 20% or less the eyes look tired (the eyelid does not go past 0.62). At 5% or less, `pila_grande()` covers the eyes for 2 s every minute with «Batería baja» ("Low battery"). Charging has no drawing: it says «Cargando 64%» ("Charging 64%") in Plex Mono.

## Asleep, like an always-on display

If the eyes are at rest, nothing is playing, there is no Ónix screen, you are not on a face, you are not recording, and the **Configuración › Dormir** (Settings › Sleep) time has passed (60 s by default; at night, 15 s), the Pin goes to sleep: two little gray lines and the time remain, and the canvas is drawn at 5 frames per second. The brightness of the round screen and the AMOLED goes like this: awake 0xC0 (at night 0x60), asleep 0x40 (at night 0x0C). Night comes from the Pin's own clock, so it works with the PC off. A face goes back to the eyes after `volver` seconds without touching it. Ónix sends that value as `max(15, pin.volver)` (20 s by default; with less than 15 s it went back too fast), the firmware uses 8 s if it never got it, and **Configuración › A los ojos** (Settings › Back to the eyes) (5, 10, 30, 60 or 300 s) beats both. When a timer or an alarm goes off, the screen says so, and a click turns it off on the PC, on the phone and on the Pin.

## What the Pin stores (NVS)

Three namespaces in the nvs partition. They survive restarts and uploading new firmware over Wi-Fi (OTA does not touch nvs).

| Namespace | Keys | What it is |
| --- | --- | --- |
| onix_red | `n`, `s0..s4`, `p0..p4`, `u0..u4`, `host`, `puerto`, `token` | Up to 5 Wi-Fi networks (the last one that worked first) with the username for school or office ones, your PC's IP and port, and the home token |
| onix_wg | `priv`, `pub`, `host`, `puerto`, `srv`, `ip`, `tok`, `on`, `onix`, `mal` | The Pin's keys, your cloud's public info, its IP and tunnel key, **Configuración › Nube** (Settings › Cloud), what Ónix said and whether it has to ask for it again |
| onix | `alarmas`, `offset` | Your upcoming alarms in JSON and the difference from UTC |
| onix | `aj_brillo`, `aj_volver`, `aj_dormir`, `aj_hora`, `aj_clima`, `aj_noche`, `aj_resp`, `aj_invertir`, `aj_mute`, `aj_ojos`, `aj_color`, `aj_cx3`, `aj_cy3`, `aj_voltear`, `aj_manos` | What you set in Configuración. It beats whatever Ónix says |
| onix | `srv_ojos`, `srv_color` | The last eye shape and color the app sent, to know when they changed |

In LittleFS (the spiffs partition) live the alarm clock sound, the background for each alarm (`/al-<id>.jpg`; the ones no longer used get deleted), the beeps and, on the prototype, the `/grab` folder for long recordings.
