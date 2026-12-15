*[Español](../como-funciona/21-el-puente-del-pin.md)*

# The Pin bridge

The Pin does not think: it records, draws and sends clicks. Everything else is done by Ónix on the PC (or in the cloud) inside `nucleo/pin.py` (4,694 lines in 5.77), in the `PuentePin` class: a `ThreadingHTTPServer` on port **8766** (`pin.puerto` in config.json or `ONIX_PUENTE_PUERTO`). The same server handles the Pin's `/pin/*` routes and the `/cel/*` routes of the app and the Shortcut, so the same brain, the same tools and the same Whisper work for the PC, the Pin and the phone. Ónix prefers it this way because the ESP32-S3 has two cores and between 2 and 8 MB of PSRAM depending on the board: that is enough for audio, network and screen, not for a voice model or for drawing text with real fonts.

*The Pin only opens a server of its own (port 80 and DNS 53) while it is in «Conectar» ("Connect") mode, on its Onix-XXXX network with the IP 192.168.4.1. The rest of the time it is always the one asking: that way you do not have to open anything on the Pin or on the router, and it works the same behind any Wi-Fi.*

## How the Pin finds Ónix

The Pin stores the PC's IP and port in NVS (`guardar_pc()` in main.cpp). If that IP stops answering (the router gave the PC a different one, or you changed networks), `descubrir_pc()` in `conectar.h` looks for it in this order, from cheapest to most expensive:

| Step | What it does | How long it waits | Why |
| --- | --- | --- | --- |
| 1. UDP broadcast | `descubrir_udp()`: opens local port 48769, sends the text `ONIX?` (5 bytes, no JSON) to the network's broadcast address, port **8769**. It does this twice | 1.5 s per try (3 s in total) | A single packet asks the whole network and whichever PC it is answers, without knowing its IP |
| 2. Gateway | `hola()` to the router's IP: `GET /pin/hola` on the bridge port | 800 ms to connect + 400 ms | With the laptop's hotspot, Ónix lives right on the gateway |
| 3. Network sweep | `descubrir_barrido()`: the whole /24, 8 at a time, with non-blocking lwIP sockets and `select()`; the ones that open port 8766 get asked `/pin/hola` | 300 ms per group of 8 (32 groups) | In case Windows blocks UDP. Eight connections at once make sweeping 254 IPs take seconds and not minutes |

**The packet and the answer.** The PC listens in `_bucle_descubrir()` (a thread with a UDP socket on 0.0.0.0:8769, `SO_REUSEADDR`). It reads up to 64 bytes and only answers if exactly `ONIX?` arrives and if whoever asks is on your network (`_de_la_red()`: a private IP or the same machine, never the Tailscale range or the tunnel). The answer is a tiny JSON, sent straight to the IP and port that asked: `{"onix": 1, "puerto": 8766, "nombre": "Ónix"}`. The Pin accepts any packet that has `"onix": 1`, takes the IP of whoever sent it and the port from the JSON. `GET /pin/hola` is the only Pin route that does not ask for a token: it answers `{"onix": 1}` and nothing else, so nobody learns anything by asking.

In the cloud `_bucle_descubrir()` does not even start (`ONIX_NUBE`): there is no home network to search there. The PC also does not answer if whoever asks comes from outside your Wi-Fi.

## Who it talks to: your PC first, the cloud if not

The decision lives in `tarea_red()` (main.cpp) and in `base()`, which builds the address for each request. There are two destinations and one rule: **your PC first**, because it is on your Wi-Fi (milliseconds of latency), it has your graphics card for Whisper and it has your files. The cloud is the backup when the PC does not answer or when you are away from home.

| Situation | base() returns | Token it sends (tok()) |
| --- | --- | --- |
| With your PC | `http://<IP de tu PC>:8766`: since 0.9.8, always the address it found (`host_onix()`), also on the backup hotspot. Before, on a network with that name it kept talking to the router even if Ónix was on another IP | Nothing in plain text since 0.7.7: every request is signed with the Pin's key (below, "Signed requests") |
| In the cloud with the tunnel up | `http://10.77.0.1:8766` | That Pin's tunnel key (`tunel.token`) |
| In the cloud with the tunnel down | Empty string: nothing goes out | - |
| Paused (401 or 429) | Empty string until the pause is over | - |

`base()` returning empty is on purpose: that way no task (the voice, an image, a chunk of a recording) can send something to 10.77.0.1 over unencrypted Wi-Fi while the tunnel is not up.

### Quick connection, step by step

1. Before each `/pin/estado`, if it is not in the cloud, `pc_responde()` opens a TCP connection to the bridge port with an **800 ms** limit and closes it. That way it knows in under a second if someone is there, instead of waiting the 25 s of the long polling.

2. If nobody answers and it has not searched in the last 20 s, it runs `descubrir_pc()`. If it finds the PC on a different IP, it saves it in NVS and on the next round it asks for the state.

3. If it does not find it, it counts a failure (`fallos++`), waits 1.5 s and starts over. **On the third failure** it brings up the tunnel (`tunel_subir(8000)`: up to 8 s for the WireGuard handshake) and goes into the cloud.

4. If your PC does answer but rejects the token three times in a row (`rechazos >= 3`, 401), it also goes to the cloud and does not try the PC again for **30 min** (`pc_no_antes`), so it does not jump between the two every minute.

5. Once in the cloud, **every 60 s** it tries `pc_responde()` again; if the PC answers, it brings the tunnel down and goes back to it (`salir_de_la_nube()`: the tunnel drains battery). Every 5 min it also asks over UDP, in case the PC is on that same network with another IP.

6. If the cloud stops answering three times and the PC does answer, it goes back to the PC. If the tunnel went down, it brings it up again with a 5 s wait.

A Pin that you connected while the PC was off has no home token (`con_pc = false`): it only talks to the cloud. Every 15 s it tries to bring up the tunnel until it gets in.

### If the PC turns off in the middle of a conversation

- If you already sent your voice and the PC turns off before answering, the `POST /pin/voz` fails (30 s limit) and the Pin shows sad eyes with «Sin conexión con Ónix» ("No connection to Ónix"). That phrase is not retried: the audio lives in `buf_voz` and gets overwritten the next time you talk.

- The `/pin/estado` long polling gets cut (connection refused right away, or the 25 s limit). After three failures the Pin is already in the cloud, usually within seconds thanks to `pc_responde()`.

- What it had queued is not lost: the recording events (`eventos_cola`, up to 40) are retried in order until they get a 200, and the chunks of a long recording stay in the Pin's memory and get uploaded to whoever is answering, the PC or the cloud.

- The "busy" eyes have a time limit on Ónix's side (`OJOS_TOPE`: listening 25 s, thinking 240 s, speaking 180 s). If something gets stuck halfway, `_ojos_vencidos()` puts the eyes back at rest and the Pin lets the faces back in.

- Alarms keep ringing: the Pin keeps them in NVS with their time in epoch and gets the time from NTP (`pool.ntp.org`, `time.google.com`) or from the last time Ónix told it.

## The Pin's HTTP routes

Everything is HTTP/1.1 on the Pin side (Arduino's `HTTPClient`) against a Python `BaseHTTPRequestHandler`, which answers in HTTP/1.0 and closes every connection: **there is no keep-alive**. The Pin also opens a new connection on every call (`h.end()` when it is done). It stays this way because there are few requests (one long one every 20 s) and a connection that gets reopened always reaches the right IP after a switch from the PC to the cloud.

| Route | Body / parameters | Answer | Pin timeout |
| --- | --- | --- | --- |
| GET /pin/hola | Nothing. No token | `{"onix": 1}` | 800 ms + 400 |
| GET /pin/estado?v=N | N = the last version it saw (-1 at startup) | JSON with the whole state (table below) | 25 s |
| POST /pin/voz | Raw PCM, `application/octet-stream`. Up to 30 s (960,000 bytes); 15 s on the Zero | `{"texto": lo que oyó Whisper}` (what Whisper heard) | 30 s |
| POST /pin/evento | JSON: `{"tipo": ...}` (events table) | `{"ok": true}`; volumen_pc brings `pct`; timer brings the command | 6 s (volume 3 s) |
| GET /pin/app?id=X | The face you clicked on | `{"titulo", "items": [renglones]}` (title and rows) | 5 s |
| GET /pin/imagen/ID.jpg | Signature in the headers (or in `?t=`) | Baseline JPEG, up to 400,000 bytes | 15 s |
| GET /pin/audio/ID.mp3?t=FIRMA | The signature goes in the URL: the MP3 player does not send headers | audio/mpeg | as long as it lasts |
| GET /pin/walkie/audio/ID.mp3 | Same as the audio | The voice note the PC downloaded from the cloud | as long as it lasts |
| GET /pin/sonido/alarma.wav | Nothing | The alarm clock WAV, saved once in LittleFS | 15 s |
| POST /pin/grabacion/trozo?id=X&n=N | A 10 s PCM file (320,000 bytes); 5 s on the Zero | `{"ok": true}` | 30 s |
| POST /pin/grabacion/fin?id=X&n=TOTAL&nombre=... | Nothing (the name goes in the URL, encoded with %XX) | `{"texto"}` | 30 s |
| POST /pin/vincular | `{codigo, id, modelo, version, wg_pub}`. No token, max. 2 KB | `{ok, token, puerto, nombre, usuario, nube?, nube_pendiente?}` | 12 s |
| POST /pin/nube | `{id, wg_pub}` with the home token, max. 2 KB | `{ok, nube}` or pendiente / reintenta / quitado / sin_alta / apagado (pending / retry / removed / not registered / off) | 12 s |
| GET /pin/firmware.bin?id=X | The id that came in `actualizar` | The full .bin (404 if the id is wrong or 10 min have passed) | 20 s + 15 s with no data |

### Headers

| Header | Sent with | What for |
| --- | --- | --- |
| `X-Onix-Pin`, `X-Onix-Ts`, `X-Onix-Nonce`, `X-Onix-Firma` | Every request on your Wi-Fi except hola and vincular | The request signed with the Pin's key (below). The PC's answer brings `X-Onix-Firma-R` |
| `X-Onix-Token` | Through the tunnel, and with a PC that does not sign yet | The tunnel key or, for 10 min, the home token. In the header and not in the URL, so it does not end up in logs |
| `X-Onix-Bat`, `X-Onix-Carga` | estado | The battery percentage and whether it is charging, when the board measures it |
| `X-Onix-Rssi` | estado, voz, evento, app, trozos | The Wi-Fi signal in dBm. It shows up in the heartbeat as `pin_rssi` and on the dashboard |
| `X-Onix-Pantalla` | estado | The screen side (240 or 390): Ónix draws the JPEGs at that size |
| `X-Onix-Oled: 1` | estado (only the prototype with the OLED) | Tells it to draw with `pin_oled.py` at 116 × 56 instead of the round one |
| `X-Onix-Version: 6` | estado | Protocol version. With 4 or more, faces, the dial and the countdown arrive; with less, the timer goes as a screen |
| `X-Onix-Placa` | estado | The PlatformIO environment (`onix-proto`, `onix-proto-nuevo`, `onix-zero`, `onix-fase1`, `onix-m69`): which .bin it gets |
| `X-Onix-Compilado` | estado | The firmware's `__DATE__ __TIME__`: if the PC's .bin is newer (by more than 120 s), there is an update |
| `X-Onix-Viendo` | voz | The face or screen you had in front of you (`ojos`, `clima`, `pantalla:ID`...) so that «¿y mañana?» ("and tomorrow?") makes sense |
| `X-Onix-Despertar: 1` | voz (hands-free) | Tells it to count the phrase only if it starts with «Ónix» |

### Tokens, errors and retries

`_ok_token()` compares the token with `hmac.compare_digest` (constant time). Each bad token costs a 1 s wait (`time.sleep(1)`) and **5 bad ones in 10 minutes block that IP for 30 minutes** (`_bloqueados`, 429 with `Retry-After`). On the other side, the Pin does not keep trying blindly: with a 401 or a 429 it pauses and waits 20 s, 40 s, 80 s... up to 15 min (`pausa_hasta`), because five tries in a row with an old key would leave it blocked for half an hour, and away from home that would not fix itself.

| Code | Who gives it | What the Pin does |
| --- | --- | --- |
| 200 | All good | Sets failures, rejections and pauses back to zero |
| 401 | Wrong token or tunnel key, bad pairing code | Growing pause. With the PC it counts a rejection; in the cloud it marks the tunnel as bad so it asks for it again when it gets back home |
| 403 | Through the tunnel: the Pin's cloud is turned off in **Ajustes** (Settings), or it asked for something that is not `/pin/*`. On the PC: `/cel/*` from outside Tailscale | In the cloud it saves `nube = false` and closes the tunnel |
| 404 | A route or id that does not exist (an expired firmware, a deleted image) | Counts as a failure |
| 413 | A body with more than 4 hours of audio | - |
| 429 | IP blocked for bad tokens | Growing pause |
| No answer | PC off, IP changed | Failure; on the third one it looks for the PC or goes to the cloud |

### Signed requests (since firmware 0.7.7)

Up to 0.7.6 every Pin request carried the home token in plain text (`X-Onix-Token`, HTTP on your Wi-Fi): whoever copied it could send voice commands to Ónix, and someone pretending to be your PC got to keep it. Since 0.7.7 the token does not travel anymore. On the Pin side this lives in `include/firma_pc.h` and on the Ónix side in `nucleo/pin_firma.py`.

- **The Pin's key.** `HMAC-SHA256(token de la casa, "onix-pin:" + id del Pin)` (the home token, and "onix-pin:" plus the Pin's id). Both sides compute it and it never travels. It only works for `/pin/*`: it does not open `/cel/*` even if someone got it out of the Pin.

- **Every request is signed.** `autorizar()` sends `X-Onix-Pin`, `X-Onix-Ts` (unix time), `X-Onix-Nonce` (8 random bytes) and `X-Onix-Firma`, which is the HMAC of the method, the path with its query, the time, the nonce and the SHA-256 of the body. The PC rejects bad signatures, times that are more than 5 min off (except the first `/pin/estado`, when the Pin does not know the time yet) and repeated nonces: a copied request cannot be sent again.

- **The answers too.** The PC answers with `X-Onix-Firma-R`, the HMAC of "R", the nonce and the SHA-256 of the body. The Pin checks it on `/pin/estado`, which is where the commands come from (`respuesta_firmada()`), and as soon as it has seen a good one (`pc_firma`) it no longer accepts unsigned answers.

- **Audio and images.** The player cannot set headers, so the signature goes in the address: `query_firmada()` builds `?t=s1.<pin>.<ts>.<nonce>.<firma>`, signed like a GET of the path without the query.

- **No going back.** When the PC sees a good signature it leaves the mark `~/.onix/pin_firma` and no longer accepts the home token on `/pin/*` over your Wi-Fi. With a PC that does not sign yet, the Pin sends the token in plain text for only 10 minutes (`legado_hasta`).

- **Nothing changes through the tunnel:** there it already goes encrypted with WireGuard and with that Pin's tunnel key (`usar_firma()` returns false with `en_nube` and `tunel_activo`).

## /pin/estado inside: long polling with a version

The Pin does not get anything pushed to it: it asks, and Ónix holds the answer until something changes. `PuentePin.estado` is a dictionary protected by a `threading.Condition` (`self.cambio`) and a counter, `self.v`. Each `_poner(**cambios)` updates the dictionary, adds 1 to `v` and calls `notify_all()`.

1. The Pin asks for `/pin/estado?v=N` with the last version it saw.

2. If `N == puente.v`, the thread for that request sleeps in `cambio.wait()` for up to **20 s** (5 s if the eyes are on an expression with a time limit, to check it does not get stuck).

3. As soon as something changes (Ónix thinks, answers, a new face arrives, an alarm goes off), it wakes up and answers with the whole state and the new version. If nothing changed in 20 s, it answers with the same thing.

4. The Pin waits up to 25 s (`setTimeout(25000)`): 5 s of cushion over the server's 20 so that an answer already on its way never gets cut.

5. It applies everything and asks again right away with the new version. At rest that is 3 requests per minute; when something happens, the latency is the network's, not an interval's.

Long polling was chosen over WebSocket or MQTT because it is normal HTTP: it goes through the same port, the same token and the same tunnel check as everything else, the `ThreadingHTTPServer` already handles it with one thread per request, and if the connection drops there is no session to rebuild.

| Field | What it has |
| --- | --- |
| `v` | The state version |
| `ojos`, `texto` | The expression (reposo, escuchando, pensando, hablando, feliz, triste, alerta, dormido: rest, listening, thinking, speaking, happy, sad, alert, asleep) and one line of text |
| `audio` | Path of an MP3 the Pin has to play (`/pin/audio/ID.mp3` or a Walkie note) |
| `pantalla` | `{id, tipo, titulo, texto, items, valor, etiqueta, paginas: [URLs JPEG], imagen?, segundos, cuenta?}`. `segundos` is the time left: the Pin does not know the PC's time |
| `tarjetas` | `[{id, url, dig}`] already in order, up to 16. `dig` says which numbers the Pin draws on top: hora, cuenta or grab (time, countdown or recording) |
| `cuenta` | The running timer: `{id, total, quedan}` with two decimals |
| `esfera` | `{volver, dormir, hora, noche, noche_desde, noche_hasta, noche_activa, clima: {t, i}, contesta}`. If you picked your face in the app, also `arriba` and `abajo` (`{k, s?}`), `aro` (`{k, f?}`), `ojos` (0 to 4) and `color` (0 to 5). `volver` goes out as `max(15, pin.volver)`, 20 s by default |
| `alarmas` | Up to 8: `{id, t (epoch), texto, fondo}`. The Pin saves them in NVS and downloads each background once |
| `callar`, `buscar`, `conectar` | One-time ids: you turned off the alarm somewhere else (90 s), «¿dónde está mi Pin?» ("where is my Pin?") (60 s), turn on the Pin's own network to connect (sent once) |
| `actualizar` | `{id, sha256, n, firma}`: there is new firmware (sent once, valid for 120 s) |
| `grabar`, `grabando` | Command to start or stop a recording on the Pin (valid for 10 min); seconds Ónix has been recording |
| `nube`, `nube_ep`, `nube_srv` | Whether the Pin can use the tunnel; where your cloud is (IP:port) and the first 8 characters of its public key |
| `ahora`, `offset` | The PC's time in epoch and its difference from UTC, in case NTP does not answer |

## When you talk to the Pin

1. The Pin sends the PCM to `POST /pin/voz`. `recibir_voz()` reads it as little endian `int16`; anything under 0.4 s is thrown away.

2. It saves the last 5 recordings as WAV in `audios_pin` (to check the microphone) and measures the peak in dBFS (99th percentile) for the dashboard.

3. `_subir_volumen()` removes the fixed offset and raises everything evenly until the 99.5th percentile reaches 12,000, with a cap of ×10: the prototype's microphone comes in quiet.

4. If it has `X-Onix-Despertar: 1` it goes to `_voz_libre()` (hands-free, below). If you were listening to a Walkie note, that press only cuts it off. If you picked someone in the Walkie less than 60 s ago, it gets sent to that person and not to Ónix.

5. It is transcribed by the same ear the PC uses (`oido.transcribir()`, Whisper on your graphics card) or, in the cloud, by `transcribir_sin_oido()` (Groq). One or two loose letters are taken as noise.

6. It goes into `a_la_orden(texto, "voz")` like any other command, and `ultimo_uso` marks that it came from the Pin. If you had a face in front of you, «En la pantalla del Pin le estoy enseñando...» ("On the Pin's screen I am showing...") is added to the conversation.

7. While the Pin is in use (**90 s**, `en_uso()`), `_envolver()` redirects three paths: the «feliz» (happy) state with Jarvis's final text and the app's `decir()` become a screen, and the voice becomes an MP3 for the Pin (`_hablar()`: Edge TTS, the same voice as on the PC). In «poco» ("a little") it only says the first sentence; in silent mode or at night, it is only shown as text. With `voz_en_pc` (the prototype with no speaker) the PC talks and the Pin moves its eyes.

### Hands-free, on Ónix's side

The Pin sends any phrase that sounds like voice; Ónix decides in two steps.

1. **Filter with Vosk** (`_quiza_nombre()`). Outside an open conversation, before spending Whisper, the PCM goes through a `KaldiRecognizer` at 16 kHz with the Vosk model that is already loaded for the PC's microphone. Vosk does not have the word «Ónix» and approximates it, so here something close is accepted (`_es_nombre()` not strict). If even then it does not show up, the phrase is thrown away without transcribing. On any error, or without Vosk (the cloud), or with `pin_filtro_vosk: false`, it lets the phrase through. The reason is cost: the Pin sends any noise shaped like voice, and each Whisper pass was tying up the graphics card for nothing.

2. **Whisper and strict mode.** `_voz_libre()` transcribes and looks for the name exactly: with the PC's ear, `voz._es_nombre(estricto=True)` accepts the names you set up plus `onix`, `onyx`, `onics` and `onis`; in the cloud, a regular expression with `onix`, `onyx`, `onics` and `oniks`. It only counts if it shows up **in the first 3 words** (in the middle of a sentence it is other people talking) and if what follows does not sound like English (a video in the background).

Saying only «Ónix» opens an 8 s window to talk without repeating the name; after a command the window is 10 s (`ventana_hasta`). Inside the window the Vosk filter is not applied.

## The screens are drawn on the PC

- `pin_pantallas.py` (1,142 lines on the `pin-joya` branch) draws with Pillow and IBM Plex Sans at three times the size (`SS = 3`) and scales down: smooth edges without asking anything of the ESP32. Each row is measured against the width of the circle at its height. Measurements are in "u": 1 u = 1 px on the 240 screen; on the 390 one everything grows 1.625 times.

- `_guardar_imagen()` saves **baseline JPEG, quality 90, no chroma subsampling** (`subsampling=0`): the Pin's decoder does not read progressive JPEG, and with 4:2:0 colored letters came out smudged.

- A long screen comes out in several pages (up to 8) and the knob turns them. A face can bring up to 4 images in a row («Lo último» ("Latest"), up to 2).

- `pin_oled.py` (290 lines) makes the version for the prototype with the OLED: 116 × 56 pixels at 1 bit, no anti-aliasing. It no longer uses Plex at 12 px (Plex is not made for pixels and looked crooked): it loads X11's bitmap Helvetica fonts in .pil format (`helvR08` to `helvR24`, from `marca/fuentes/pixel`), the same family as the firmware's u8g2 fonts; if they are missing, it falls back to Plex. A single grid: a title bar in `helvB08` with "1/3" on the right and a line at y = 13, and below it 3 rows of 13 px in `helvR10` or a big number (it tries `helvR24`, `helvR18`, `helvB14`, `helvB12` until one fits). Then it scales it up 2x with `Image.NEAREST` and centers it in 240 × 240, so that when the Pin halves it every pixel lands exactly. `PuentePin._pintar()` picks which one to use based on `X-Onix-Oled`.

- **Color now only changes the eyes.** Before, `PP.acento(rgb)` painted titles, rings and icons with the eye color from the app (`cara_color`). With the dial faces `acento()` no longer changes anything and `_poner_acento()` is kept with no effect: everything else stays in bone and grays.


- **The PC's island reuses these screens.** In app.py, `_IslaPantalla` pretends to be the Pin: `_pin_resultado(acc, r, _IslaPantalla(...))` builds the same data (list, music, value, weather) and, instead of a JPEG, sends `tipo="tarjeta"` to the island, which draws it in HTML. Only for the actions in `_CON_TARJETA` (calendar, assignments, reminder, Spotify, email, weather, dollar).

- If the screen size the Pin reports changes, `refrescar()` redraws everything that is showing.

- What changes every second (the timer countdown, the time, the recording time) does not travel as an image: the Pin draws it on top with the Plex digits in `digitos.h`, so it keeps running even if the Wi-Fi goes away.

## Ónix's faces, like a watch dial

Since November the faces Ónix draws and what the Pin draws are the same dial: black background (`NEGRO`, the panel's black blends into the bezel), bone text (`TINTA`, `#EDE8DF`), two warm grays (`TENUE` and `LINEA`) and almost no color. `AMBAR` shows how far along you are, `ROJO` only warns (recording, an error, almost at the limit) and `VERDE` marks a state that is going well. The constants are the same in `pin_pantallas.py` and in `main.cpp`.

- **Only IBM Plex** (`_ARCHIVO`): Sans 400 and 600 for reading, Sans Condensed 600 for the big numbers (`display`) and Mono for the status line: «Grabando» ("Recording"), the unit, the day's change (`_estado()`).

- **The edge.** `ORILLA_MARCAS = 120` thin ticks with a 7 u margin, 6 u long and 1.3 u wide (`ORILLA_MARGEN`, `ORILLA_LARGO`, `ORILLA_ANCHO`), the same measurements `preparar_anillo()` uses in the firmware. Ónix paints the ticks for things that do not change every second; the ticks for a timer are lit by the Pin on top.

- **Claude usage** (`progreso()`): one ring of ticks per value, from the outside in (the session, the week and, if there is one, the model), in amber up to where you are and in red from 90%. Each inner ring sits 11 u further in, one unit shorter and with 24 fewer ticks.

- **Weather** (`clima()`): the line drawing on top, the big temperature in the center and, along the bottom edge, a 32-tick thermometer that goes from the day's low to its high, with the tick for right now drawn longer.

- **Time** (`hora_fondo()` and `_marcas_reloj()`): Ónix leaves the 12 hour dots unlit; the Pin puts in the numbers, lights up on the edge the minutes that have gone by in the hour, and puts a dot where the hour hand would be.

- **No accent color.** `acento()` no longer changes anything: the color you pick only changes the eyes.

- **Nothing overlapping or cut off** (November 27, `pin-joya` branch). In lists (assignments, calendar, notifications, Walkie) the first item goes in front: big, in Sans 600, with its short detail in Mono below it, and the rest smaller in compact rows. `lista()` checks that each row fits whole (`entero()`) and whatever does not fit goes to the next page, at most 3 per page; if a single row is too long, it gets smaller instead of being cut. Paragraphs are split into even lines, with no single word left alone at the end (`_equilibrar()`, from 2 to 6 lines, in `_ajustar_parrafo()`). In `tabla()` the font shrinks until the name and the number no longer touch ("Bitcoin1,712,300") and, if they still do not fit, the change column is removed. Weather uses the short name of the city if the full one does not fit, and what is below it no longer runs into the low and the high. In `musica()` the cover fills the face, with a veil that darkens toward the bottom and the song name and artist on top; with no cover, only the text. In a message (`notificacion()`), the name of whoever is writing to you is bigger.

*Time · Weather · Claude usage, two rings · Claude usage, three rings · Timer · Recording · List · Music · Table · What Ónix answers*

*Renders of `nucleo/pin_pantallas.py` in a simulator of the 240 × 240 screen. List, Music, Table, Weather and What Ónix answers are from the November 27 code (`pin-joya` branch). The numbers for the time, the timer and the recording are drawn on top by the Pin.*

## The faces and their order

`TARJETAS` in pin.py is the full list, in the suggested order: first the ones of the moment (`DEL_MOMENTO`: timer, recording and music, which only show up when they apply), then time, latest, weather, calendar, assignments, notifications, walkie, Claude usage and currencies, and at the end email, to-dos and actions. `DEFECTO_TARJETAS` says which ones are on out of the box: the ones of the moment plus time, latest, weather, calendar, assignments, notifications, walkie, claude and currencies. `orden_y_elegidas()` combines that with what you picked in the app (`pin.tarjetas`, `pin.orden`): a new face you had never seen (`NUEVAS`: walkie and, since 5.34, latest) shows up turned on and in its place even if you already have your own order, and `conocidas` keeps it from coming back if you turn it off.

`_tarjetero()` goes around every 3 s, only while the Pin is nearby (it talked in the last 75 s). A new answer for «Lo último» wakes it up right away (5.36), and saving faces in the app wakes up the Pin, which before only found out on its next round (5.32). Each face is checked at its own pace (`CADA`: time 30 s, latest 60 s, music 20 s, notifications and to-dos 60 s, walkie 2 min, calendar, Claude, email and actions 5 min, weather and assignments 15 min, currencies 30 min). The data comes from `Cerebro._tarjeta_pin()`. A face is only redrawn if its key changed (type, data, side and OLED, in JSON), and the URL carries the SHA-1 of that key: the Pin only downloads the URLs it does not have (`leer_tarjetas()` reuses the rest), so turning the knob is instant. When you click a face, `app_de()` returns the list and `elegir()` does what the row says. After Ónix's faces come the Pin's four own faces.

### Your eyes face

In the app (**Pin › Tu carátula**, Pin › Your face) you pick what goes around the eyes. It is saved in config as `cara_arriba`, `cara_abajo`, `cara_aro`, `cara_ojos` and `cara_color`, and `_cara()` adds it to `esfera` in every state. The Pin knows nothing about the calendar or Claude, so anything that is text reaches it already written.

| Place | Options (`CARA_*` in pin.py) | What the Pin gets |
| --- | --- | --- |
| Top | time, date, what's next, nothing | `{k: "hora"}` or `{k: "texto", s: "Sáb 25"}` |
| Bottom | weather, what's next, date, Claude usage, time, nothing | The same; "hora" (time) at the bottom is drawn with `DIG_CHICO` |
| Ring | no ring, Claude usage (session), how much of the day has gone by | `{k: "claude", f: 0.37}` or `{k: "dia"}`: the Pin works out the fraction of the day with its local time |
| Eyes / color | 5 shapes, 6 colors (bone by default, mint, amber, sky, pink and lavender) | Indexes; the Pin saves them in NVS as `srv_ojos` and `srv_color` |

`_texto_cara()` keeps each text for 60 s (the Pin asks often). With nothing picked in the app, `_cara()` returns empty and the Pin does what it did before: the time if you turned it on, and the weather. **Who wins:** a change in the app beats the Pin's **Configuración** (Settings), but only at the moment it changes: the Pin compares against the last thing it got (`cara_antes`, `srv_ojos`, `srv_color`) and only then overwrites `aj.hora`, `aj.clima`, `aj.ojos` or `aj.color`. If you then change it on the Pin, it stays that way. The Claude usage ring is amber and turns red at 90% or more; the day ring is light gray; and if a timer is running, the ring is the timer's. When faces are saved from the cloud, `_compus_con_pin()` now sends them to all the computers (the Mac and the PC), not just the first one.

## The Walkie face, on Ónix's side

The Pin knows nothing about the Walkie: the bridge does everything. `_bucle_walkie()` long polls the cloud's switchboard (`bandeja?desde=T&espera=20`, 40 s limit) and every time a note arrives, `_carátula_walkie()` says «Walkie (2)» with who sent it and how long it is. When you click it, `_lista_walkie()` first shows the ones you have not heard («Oír a Ana (12 s)», "Listen to Ana (12 s)": click, the bridge puts its URL in `audio`, the Pin plays it with speaking eyes and it gets marked as heard) and then «Hablarle a...» ("Talk to..."). When you pick that, the screen says «Mantén la perilla y habla» ("Hold the knob and talk") with alert eyes (not listening eyes: that expression blocks the menu), and the next thing you record within **60 s** (`_walkie_para`) is sent to that person (`walkie_mandar()`: the PCM gets its volume raised, becomes a WAV with a 65 s cap and is sent to `mandar?para=`). With no friends, the face sends you to the app: **Inicio › Walkie** (Home › Walkie).

## What only lives on your PC: en_la_pc()

Some things only exist on your PC: your settings, your signature, the Pin firmware, your faces. When the app asks the cloud for them, the cloud's bridge does not make them up: `en_la_pc(metodo, ruta, datos)` asks your PC for them.

1. On the PC it returns `None` and the route is handled right there.

2. In the cloud, `_pc_por_tailscale()` asks the server (`/api/pc`, with the cloud token) whether your PC sent a heartbeat recently and what its Tailscale IP is. If that IP is not in 100.64.0.0/10 it does not use it: the home token never leaves Tailscale.

3. It tries a TCP connection to that IP with a 2 s limit (if the Windows firewall blocks it, the connection would hang and the iPhone would give up waiting). If it cannot reach it but the PC is asking through the PC-cloud tunnel (`tunel_pc`), it uses that relay and remembers for 5 min that going direct does not work.

4. If there is no IP and no relay, it answers `{"pc": false, "error": "No le llego a tu compu. Revisa que esté prendida y con Tailscale."}` ("I can't reach your computer. Check that it is on and running Tailscale."). The app shows it as is. That message names the two real causes: the PC is off, or Tailscale is down on it.

5. If it does reach it, `_a_la_pc()` sends the request with the home token and, for `/cel/*`, also the app's key (`Authorization: Bearer`), with a 12 s limit. If the PC crashes halfway: `{"pc": false, "error": "Tu PC no contestó (...)"}` ("Your PC did not answer (...)").

For Pin things (finding it, connecting it to another Wi-Fi, updating it), `_a_quien_tiene_el_pin()` first tries the computer that has it nearby according to its heartbeat (`pin_cerca`), then the others. That way it works the same with the Mac.

### The Mac as a second computer

On the Mac `SEGUNDA_COMPU` comes out true (app.py) and `pin.segunda = True`. It serves the Pin the same way (it answers the UDP, gives the state, transcribes), but **it does not touch the tunnel**: it does not start `_bucle_nube_pc()`, and `vincular_pin()` does not register the Pin's key in the cloud. That way there are never two computers fighting over the WireGuard registration. The app sees it as «Tu otra compu» ("Your other computer") because the cloud lists it in `_compus()` with its own heartbeat.

### How a Pin reaches the cloud with your PC off

On the cloud side nothing changes for the Pin: it is the same `pin.py` running with `ONIX_NUBE`. `_tunel_en_la_nube()` opens a second listener on 10.77.0.1:8766 (if the main bridge only listens on 127.0.0.1) as soon as the wg-pin interface exists, and retries every minute if it does not exist yet. Everything that comes in there goes through `_ok_tunel()` instead of `_ok_token()`: only `/pin/*` (checked with a regular expression, no `..` or `//`), only with the Pin's cloud turned on in Ajustes, and only with the tunnel key of **that** Pin from **its** IP. `cerca()` in the cloud only counts what came in through the tunnel.
