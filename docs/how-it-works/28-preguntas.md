*[Español](../como-funciona/28-preguntas.md)*

# Questions and answers

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, with the counts up to date and with every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". The questions that talked about Telegram or about things that are no longer in the code were removed.*

First, the hard questions that someone who knows networks, operating systems, security and embedded systems would ask. Each answer comes from the current code and also says what's missing. After that come the questions about how each thing works.

> Rule for answering live: if it's not in the code, don't say it. "It's not done" or "it's a plan" is a valid answer; making up a mechanism that doesn't exist is not.

## How secure is the portal and how do the sessions work?

There are two different sessions and it helps to keep them apart: the portal's (accounts) and each Ónix's (the app).

- **Authentication in the portal.** Password with scrypt (`n=2^17`, `r=8`, `p=1`, 32 bytes, its own salt per account), a check against leaked passwords in Have I Been Pwned with k-anonymity (the 5-character prefix of the SHA-1 is what goes out), a 6-digit code by email stored as HMAC, and optional TOTP (RFC 6238) with 10 backup codes. With Google: OAuth 2.0 with code and `state` saved in the database.

- **The portal session.** A random 32-byte token (`secrets.token_urlsafe(32)`) in the `onix_portal` cookie (`HttpOnly`, `Secure`, `SameSite=Lax`, `Path=/`). It expires after 30 days without use and never goes past 90 from when it was created. It's stored in the `sesiones` table of `cuentas.db` as is, not as a hash: whoever reads that database (it's `0600`, owned by root) could use the open sessions. Storing the SHA-256 of the token would be the right change.

- **From the account to its Ónix (authorization).** The portal doesn't pass passwords: it signs `correo|vence|azar` with HMAC-SHA256 and the secret of THAT customer, it expires in 300 s, and the Ónix checks the signature, the expiry and that it hasn't been used (`sesion_del_portal_ok`). On your Ónix, on top of that, only your emails get through (`dueno_correos`). Limit: the list of signatures already used lives in memory; if the server restarts within those 5 minutes, a copied link could work again.

- **The app session (**`onix_panel`**).** It's an HMAC of the panel password: all sessions have the same value, it lasts 180 days (`Max-Age=15552000`) and the only way to close them all is to change that password. There's no per-device logout.

- **CSRF.** In the app, each POST needs `X-Onix: 1` and the `Origin` to match the `Host` (`_misma_pagina`). In the portal there's no anti-CSRF token: what stops a POST from another page is `SameSite=Lax` (the browser doesn't send the cookie on a cross-site POST).

- **Brute force.** 8 bad passwords per IP in 15 minutes get a 429; each account is blocked for 1, 5 and 15 minutes at the 5th, 8th and 10th error. Both counters live in memory: a restart wipes them.

- **Enumeration.** Sign-up and «Olvidé mi contraseña» ("I forgot my password") answer the same whether the account exists or not, and with an email that doesn't exist a fake hash is computed so it takes the same time.

## Why HTTP without TLS between the Pin and the PC?

Because the Pin talks to an IP on your local network, and there's no certificate that a public authority will sign for a private IP. The options were our own certificate with its key burned into the Pin, or letting mbedTLS skip checking the certificate, which is the same as not having one. On top of that, TLS on the ESP32 needs about 40 KB of RAM per connection. HTTP stayed and the damage was limited:

- What's exposed: anyone on the same Wi-Fi can see the house token (`X-Onix-Token`) and the PCM audio of what you say to the Pin. WPA2 encrypts the air against whoever doesn't have the Wi-Fi password, not against the others who are connected.

- What can be done with that token: only `/pin/*`. The routes that give orders to the PC (`/cel/*`) also require coming from the same PC or from Tailscale (`_de_confianza`), precisely because the token travels in the clear.

- Brute force: the token is compared with `hmac.compare_digest`, each bad attempt takes 1 s and 5 of them in 10 minutes block that IP for 30 minutes.

- Away from home the Pin doesn't use plain HTTP to the internet: it goes through WireGuard and inside the tunnel it uses another key that only works from its IP 10.77.0.X.

- What's missing: there's no Secure Boot. Since 0.7.5 the firmware the Pin downloads from the PC is signed with Ed25519 (`include/firma.h`), so a fake PC on your network can't load its own onto it anymore, but anyone holding the Pin with a USB cable can load whatever they want.

## Why Tailscale and not open ports?

Opening 8780 or 8766 to the internet would force TLS, strong authentication and brute-force limits on every service, and even then anyone could scan them. Tailscale (WireGuard inside) makes a private network with only your devices: each one authenticates with its key, the traffic is encrypted end to end and nothing is opened on Oracle; the only rule is to accept what comes in through `tailscale0`. The cost: you depend on Tailscale's coordination service for your devices to find each other, and a customer without Tailscale can't get in. That's why the customer side moved to Cloudflare Tunnel and Tailscale stayed for the owner. The Pin can't run Tailscale, and that's why it has its own WireGuard.

## How is spam avoided on onixpin.com?

With simple limits, no captcha: a hidden field (`sitio`) that, if it comes filled in, gets an «ok» answer and nothing is saved; a cap per IP over the last hour (5 invitations or 8 comments, each form with its own list); the body is read up to 20,000 bytes and each field is trimmed (comment 2,000, note 500, name 80); the email is validated with a regular expression and the invitation uses the email as its primary key (asking twice doesn't duplicate it or send another notice). The IP comes from the last `X-Forwarded-For`, which `cloudflared` sets.

The honest part: the cap lives in memory and is wiped on restart; someone with many IPs can fill up the tables and the notice inbox (each comment sends an email); there's no content review or global cap. Comments store the IP of whoever writes them. CORS doesn't stop bots: it only decides which pages from another domain can read the response (onixpin.com and the Webflow ones). Asking for an invitation doesn't give access to anything: creating an Ónix requires the owner to add the email with `clientes.py invitar`.

## Why the standard library and not Flask, FastAPI or Django?

The three servers (bridge, cloud and portal) are `ThreadingHTTPServer` with `BaseHTTPRequestHandler`; the database is SQLite; email, `smtplib`. That way the cloud server runs without installing dependencies and the PC doesn't load another framework. The cost is that things a framework gives you ready-made are done by hand here: routing is a chain of `if`s, there's no authentication middleware (each branch checks it), there's no limit on threads or header size beyond the library's own, and bodies are limited one by one (`Content-Length` against a maximum on each route).

## What happens if someone steals the portal database?

- Passwords: scrypt with salt; cracking them costs about 128 MB and a good amount of time per attempt.

- Email codes and backup codes: HMAC with a "pepper" that lives outside the database, in the secrets folder.

- Sessions: the tokens are stored as is; with the database they can be used until they expire. This is the weakest part.

- Google: each customer's refresh tokens are in the database unencrypted; with the OAuth client secret (in the secrets folder) they would work to read whatever that permission allows.

- Forms: names, emails and IPs of whoever asked for an invitation or left a comment.

## How do you keep one customer from reading another's stuff?

With the operating system, not with Ónix's code: each customer is their own Linux user (`onix-<slug>`) with their folder at 700 and their two services (`onix-servidor@slug`, `onix-asistente@slug`) running as that user. Their ports listen on 127.0.0.1 and only Cloudflare Tunnel or `tailscale serve` reach them. Each one gets their own copy of the code in their folder (`rsync` from `/opt/onix/codigo`); what's shared is the Python environment (`/opt/onix/venv`) and the portal. What isn't isolated: CPU, memory and disk are shared by everyone (there are no quotas in the code), and root sees everything.

## Why an iPhone app if the web one already worked?

Because from Safari there's no Face ID, you can't cover the screen in the app switcher, vibration doesn't exist (iOS ignores `navigator.vibrate`), the status bar doesn't change color and the icon doesn't follow dark mode. The app in `app_ios/` is a Capacitor 8 shell that opens the same portal (`server.url`), so the web app and the native app are the same code: a change in `app_cel/` reaches both with SUBIR_A_NUBE, without compiling in Xcode. The only native parts are what the web can't do: `SceneDelegate.swift` (the curtain with the eyes), the plugins (Face ID, vibration, keyboard, status bar, splash screen, Preferences) and the `Info.plist` with the permissions.

## Why does Google open in Safari and how do I get back to the app?

Google blocks its sign-in inside WebViews (the disallowed_useragent error), so the app opens it with the Browser plugin (SFSafariViewController). The problem: the cookie that gets set there isn't the app's. That's why the way back is signed, like PKCE: before leaving, the app saves a random verifier in localStorage and sends only its SHA-256 in base64url; Google goes back to the portal, the portal creates a 2-minute token tied to that hash and opens `onix://`; the app receives it and calls `/continuar?t=...&v=...` with the verifier. Only the app that started the sign-in has the verifier, so a token stolen from the link doesn't work on its own.

## Why does it hardly vibrate anymore?

Before, it vibrated on every `pointerdown` over any button, even when sliding your finger down the list. iOS only vibrates on switches, pickers and long gestures, so `nativa.js` now listens for `click` (which doesn't fire if you drag) and only on switches, segmented controls that change option and whatever is marked with `data-vibra`. The long-press menu gives a light tap, and Face ID a success one.

## What's missing for TestFlight and the App Store?

- The Apple Developer account ($99 USD a year): without it the app is signed for free and stops opening after 7 days.

- Sign in with Apple: rule 4.8 requires it if there's Google. The portal already shows it as soon as `/api/redes` says it's configured.

- Face ID tied to the keychain and notifications through APNs, which also need the account.

- Icon, screenshots and privacy policy for the listing; `ITSAppUsesNonExemptEncryption` is already set to false so it doesn't ask for encryption paperwork.

## How do I close a Claude Code session in the gomita?

Finished sessions (in green) have an × on the right; when you tap it, the session slides away and the gomita (the little jelly blob in the island) sends `sesion_quitar` to Ónix, which calls `Cerebro.quitar_sesion(sid)` and takes it out of the list, which gets redrawn. The ones still working don't have an ×, so as not to hide something that can still ask you for permission.

## Why does a customer's PC "ask" instead of the cloud talking to it?

Because the cloud can't reach it. In the owner's install, cloud and PC are on the same Tailscale network and the cloud talks to the IP the PC sends in its heartbeat. A customer shares the server from their own Tailscale account (or comes in through Cloudflare): that only works from their PC to the server. `tunel_pc.py` lets the PC open the connection and the cloud delivers what the app asked for through it; on the cloud's side, 127.0.0.2 behaves as "the PC's IP" so nothing else has to change. Same for the settings (`traer_http`): the PC pulls them.

## Why Python and not PowerShell to update?

Because on a customer's PC with McAfee, PowerShell running a script downloaded from the internet got blocked and the update never started. Ónix's Python is already installed and it's the same one that runs Ónix, so there's nothing new an antivirus has to trust. `aplicar_actualizacion.ps1` is still there for compatibility, but the usual path is the .py.

## How does the Walkie work end to end?

On the cloud there's a switchboard (`walkie_hub.py`) that doesn't know who anyone is: only accounts with a name and eye color, 8-letter invitations, friendships and messages. Each Ónix registers once from its own server and saves its key. To add someone: Inicio › Walkie › Agregar (Home › Walkie › Add) gives you a code (QR or link) that lasts 24 h and works once; the other person pastes it and you both become friends. Sending: on the phone you hold the button and it goes when you let go (`/app/walkie/mandar`); on the Pin you pick who in the Walkie face and hold the knob. Receiving: the bridge's `_bucle_walkie` waits on `bandeja?espera=20`, and as soon as there's something the face says so and the Pin can play it through its speaker. The MP3 is deleted 10 minutes after it's heard (or at 24 h). What's missing is for the Pin to do it by itself, without going through the face (`docs/walkie-pin-firmware.md`).

## How does the Pin know whether to talk to my PC or to the cloud?

First it looks for your PC on the network (`/pin/hola`, UDP 8769); if it answers in less than a second, it talks to it. If not, it searches the network again (in case the IP changed) and on the third failure it brings up the WireGuard tunnel and switches to the cloud with the same API, using the tunnel key as the token. Once on the cloud, every minute it asks for the PC again and goes back to it as soon as it has a heartbeat («Tu PC volvió: regreso con ella» ("Your PC is back: going back to it") in the serial output). A 403 from the cloud means you turned off «Usar la nube si mi PC está apagada» ("Use the cloud if my PC is off") and the Pin closes the tunnel. None of this uses Funnel or HTTPS: the tunnel is the only path, and it only lets traffic through to the Pin's bridge.

## What is the Pin's fingerprint and why do I compare it?

It's 16 letters and numbers in four groups (`A1B2 C3D4 E5F6 0718`): the first 8 bytes of the SHA-256 of the Pin's public key. The Pin (`huella.h`), the app (`huella.js`) and Ónix (`pin_nube.huella_corta`) calculate it the same way. If someone made a fake network with the Pin's name, or pretended to be your PC on your Wi-Fi while you were connecting it, their fingerprint won't match the one on the screen: you say no, your PC drops that key and your cloud puts it on the revoked list. Nobody can make another key with the same fingerprint.

## What does the Pin's tunnel protect, and what doesn't it?

- **Someone on the internet** looking for open ports on your cloud sees nothing: there are no open TCP ports and WireGuard doesn't answer a single packet unless it carries the key of a registered Pin.

- **Someone on the same Wi-Fi as your Pin** (a café, school) only sees encrypted packets going to your cloud's IP.

- **Someone with your house key** (copied from a stolen Pin, or by watching the traffic between the Pin and your PC, which isn't encrypted) can't put their own key into your cloud: your PC only hands out the tunnel details to the peer bound with the code, and the cloud doesn't register anything without a code.

- **Someone who copies the tunnel key** can't do anything with it: it only works from that Pin's IP inside the tunnel, and for that they need the Pin's private key, which never leaves it.

- **If your Pin gets stolen**: its memory isn't encrypted, so it carries its private key, the tunnel key, your Wi-Fi networks and, if you connected it with your PC on, your house key. With that they can talk to your Ónix as if they were the Pin until you remove it (`QUITAR_PIN_NUBE.bat`). They can't use the app, or get into anything else on your cloud, or into your Tailscale, or add another Pin. Remove it, run `CAMBIAR_TOKEN.bat` and change your Wi-Fi.

- **What it doesn't cover**: someone with your phone unlocked and the app open, or with root access to your cloud. And a fine detail: if the tunnel drops in the middle of a request, that request could go out unencrypted to 10.77.0.1 (an address that doesn't exist on the internet); the Pin checks that the tunnel is up before each one, and even if it did go out, the tunnel key is no use to anyone without the Pin's key.

## How does the Pin connect at the Tec?

The Wi-Fi at the Tec (Tec de Monterrey) asks for your student ID and password (WPA2-Enterprise) and isolates devices. Since 0.9.6 the Pin does join that network (on its page you type your student ID as the username; it doesn't check the server's certificate), but even inside it can't talk to your laptop, because the network doesn't let two devices see each other. There it can talk to your cloud through the tunnel, if that network lets WireGuard's UDP 51820 out (it hasn't been tested at the Tec). The other two ways out still work. The usual one: the laptop makes its own network (Configuración › Red e Internet › Zona con cobertura inalámbrica móvil (Settings › Network & Internet › Mobile hotspot), on 2.4 GHz) and the Pin has it saved as one of its 5 networks (Configuración › Conectar a otro Wi-Fi (Settings › Connect to another Wi-Fi) to add it); when it turns on it tries its networks in order, and on that one it looks for Ónix with UDP 8769, without you entering the IP. The new one: if the laptop isn't there, the Pin connects to the phone's hotspot and switches to your cloud through the tunnel by itself, and Ónix answers from there. The PC's firewall already lets 8766 and 8769 through on private networks (the installer sets that up); on a public Wi-Fi that port stays closed on purpose.

## Why couldn't the iPhone join the Pin's network?

It said «No se puede conectar a la red» ("Unable to join the network") with `Onix-XXXX`. The Pin has a single antenna for its own network and for your Wi-Fi, and with connect mode on it kept looking for your old Wi-Fi: the network task (up to 20 s per saved network) and the core's automatic retry, which starts over every time it doesn't find the network. Each search moved the antenna to another channel and the Pin's network moved with it. It happened mostly when the Pin couldn't find your Wi-Fi, which is exactly when you want to connect it. In 0.9.10 the retry is turned off, the network task exits when the Pin enters connect mode, the Pin's network stays on a channel from 1 to 11 and it doesn't scan again while the phone is joining.

## How does Ónix use the computer, and why does it now work the same on the Mac?

With the Claude API's computer use: it sends the task and a screenshot, Claude answers with an action (a click on a given pixel, type this, press cmd+S) and Ónix does it with the real mouse and keyboard, takes another screenshot and repeats, until it's done or up to 150 steps. On Windows it was already fast; on the Mac the keys went through AppleScript (about 200 ms each, and «ctrl» turned into «cmd») and the screenshot was always the main screen. Since 5.70 the keys go through CoreGraphics, same as the mouse, and since 5.71 the screenshot is of the screen where the app you're working in is, as a reduced JPEG. So a long task doesn't get expensive, only the last 3 screenshots travel in full and the older ones go in the API's cache (5.72). Sensitive things (sending, paying, deleting, posting) ask for permission in the island, and it never types passwords.

## Why doesn't it open a separate browser anymore?

Without the extension, Ónix used to open its own Chromium window with Playwright: without your sessions, slow to open, and confusing. Since 5.77, on your PC and your Mac that window no longer exists: if the extension doesn't answer, the web task is done by using the computer in your usual browser, and at the end it tells you to turn on the extension, which is much faster. The cloud, which has no screen, keeps its own window.

## Why does Whisper confirm the name if Vosk already heard it?

Vosk is small and fast, and for that same reason it makes mistakes: the TV, a song or someone chatting sound like «Ónix» to it several times a day, and every time the island turned blue and sometimes sent noise to Claude. Now, as soon as Vosk thinks it heard the name, Ónix keeps recording as usual but on another thread it passes that chunk to Whisper (`_confirmar_en_paralelo`); since Whisper takes a few tenths of a second, it almost always answers before you finish talking. If Whisper didn't write the name, the island doesn't turn on or change, and the log gets «Vosk creyó oír el nombre y Whisper no» ("Vosk thought it heard the name and Whisper didn't"). You turn it off with `confirmar_nombre: false`.

## How do I lend my Claude key to a customer?

Each customer thinks with their own Claude: in the welcome screens they enter their Pro token (`claude setup-token`) or their API key, and that never goes back to the app. If you want GAMZ to pay for them (a beta, a friend), `clientes.py llave ana --prestar` puts the `ANTHROPIC_API_KEY` from `/opt/onix/secretos/anthropic.key` in their `secretos.env` and restarts their assistant; `--quitar` takes it away. The Groq key (for transcribing) is one that GAMZ does provide to everyone. `clientes.json` remembers who you lent it to (`llave_gamz`) so `actualizar` doesn't take it away.

## How do my PC and my cloud end up working as one?

`nucleo/sincro.py` connects the two with Syncthing, directly from your PC to your cloud over Tailscale: Escritorio (Desktop), Documentos (Documents), C:\dev and the Ónix stuff (Descargas (Downloads) and Imágenes (Pictures) if you turn them on in the app) show up on the other side in seconds. Keys aren't copied (.env, keys, config.json): each computer has its own. If something changed on both sides at once, both versions are kept (sync-conflict) and the app lets you know; deleted stuff is kept for 30 days in a hidden trash folder. Pending tasks: what you ask Ónix for with the PC off and can only be done there (opening an app, your screen) gets written down, and when you turn the PC on it asks you whether to do it. With that, `nucleo/desde_nube.py` lets you manage your projects from the app (Inicio › PC y nube (Home › PC and cloud)): see what has changes, push to GitHub, pull what's new and update the cloud's Ónix without your PC, with the same lock that doesn't upload files with keys. You connect it once with `CONECTAR_PC_Y_NUBE.bat`.

## How are my recordings backed up to Google Drive?

From the cloud, every 6 hours, with rclone (`nube/respaldo_drive.py`, run by `RESPALDO_DRIVE.bat`). The permission it asks for is `drive.file`: it only sees and touches the files it uploaded itself, not the rest of your Drive. The token is created in a temporary folder on your PC, travels to the cloud over SSH and is deleted from your PC; it never shows on screen. rclone is downloaded from its official site and checked against its list of SHA-256 sums before it's used. `estado` says when the last backup was and how big it is; `ahora` runs one right away. With that, the recordings on the PC can be deleted so gigabytes don't pile up.

## How do you install it on the Mac?

`INSTALAR_MAC.command`: Python 3.12 from Homebrew (with portaudio and ffmpeg), the environment, the libraries, the Vosk model, Whisper on CPU (`preparar_mac.py`) and having it start by itself at login. Before that, you send the Mac your config.json and contactos.json from your PC through Taildrop: they land in Descargas and the installer puts them in place; without config.json Ónix starts, but without your keys. The first time, macOS asks for microphone, accessibility, screen recording and automation permissions (`nucleo/mac.py`). It starts as the second computer; to make it the main one, `segunda_compu: false` in its config.json. `REINICIAR_MAC.command` restarts it, and `SUBIR_A_NUBE.command` and `SUBIR_A_CLIENTES.command` upload from there.

## Why did we pick the ESP32-S3 N16R8?

Because it's the only cheap chip that has everything the Pin needs in a single part:

| What the Pin needs | What the ESP32-S3 N16R8 gives |
| --- | --- |
| Talking to the PC without the phone | Built-in Wi-Fi and Bluetooth. An nRF52 only has Bluetooth and a Raspberry Pi Pico has no radio |
| The animation not freezing while it records | Two cores at 240 MHz: one for the microphone and the network, the other for the screen and the knob |
| The final Pin's round color screen | 8 MB of PSRAM (the "R8"). The full 390 × 390 color image takes about 300 KB and the internal RAM isn't enough; the tunnel encryption and HTTPS go there too |
| Updating over Wi-Fi without cables | 16 MB of flash (the "N16"): two copies of the firmware fit, plus fonts and images |
| The four digital microphones | Direct I2S/PDM input, no extra chips |
| A battery that lasts | Low-power modes; asleep it uses very little |
| Easy to build with and easy to get | It costs a few dollars and has a huge community (PlatformIO, Arduino, ESP-IDF) |

The other options didn't work: something with Linux (Raspberry Pi Zero) runs the battery down in no time and takes a while to boot, and a smaller chip (ESP32-C3) has a single core and no RAM for the screen.

## Why was Ónix so slow?

Every command was recorded for the full 12 seconds. You switched to the DJI microphone, which has more background noise, and Ónix kept the noise floor of the previous mic: it only lowered or raised it a tiny bit, so everything sounded like voice to it. Now the floor is measured again on its own every few seconds and anything well below your voice counts as silence. Commands went down from 12 s to between 2 and 4 s.

## How does the follow-up work and why does it turn yellow?

- The mic opens by itself only when Ónix asked you something (its answer ends in «?») or told you «Dime» ("Tell me"). After a normal answer it doesn't open anymore, because it used to turn on when it shouldn't and heard anything. It waits half a second after talking so it doesn't hear the end of its own voice.

- If in the follow-up it hears something loose that isn't a command («gracias» ("thanks"), «y» ("and"), noise), it stays quiet and doesn't send it to Claude. Real short answers («sí» ("yes"), «no», «el segundo» ("the second one"), «dale» ("go ahead")) do go through.

- If it asks you a question, it always says it out loud, even in brief mode, and when it finishes it opens the mic. In quiet mode it opens the mic without talking.

- While it waits, the slime turns yellow (the siguiendo, "following", state), the island says «Te escucho» ("I'm listening") and the Pin shows its listening eyes. Blue is for when you say «Ónix».

## How does it search for flights?

Before, Ónix went into Aeroméxico and clicked around, but its calendar doesn't let you type the date and it failed. Now the `buscar_vuelos` tool: turns the cities into airports (`AEROPUERTOS`: Nayarit is PVR, the Riviera Nayarit airport; Tepic is TPQ), builds a Google Flights link with the search already done (origin, destination, outbound and return), in pesos and in Spanish, opens it in your browser with the extension, reads the results and tells you the cheapest option with time and price; if you named an airline, the best one from that airline. If you don't say where you're leaving from, it uses your usual city, without asking you.

## And if I want the whole trip, not just the flight?

«Ármame un viaje» ("Put a trip together for me") or «armámelo por Aeroméxico» ("put it together through Aeroméxico") is flight plus hotel, and that's done on Aeroméxico Vacations (aeromexicovacations.com), which is where it had already worked: Claude fills in Vuelo + Hotel (Flight + Hotel) with origin, destination, dates and people, searches, picks a hotel and moves forward step by step until right before paying. «Búscame vuelos» ("Find me flights") is just the flight and goes through Google Flights. Since a trip is a booking, it runs on Sonnet, same as purchases and forms. Haiku got lost in so many steps and ended up telling you to do it yourself.

## Why does it ask me for permission in the browser?

For safety, any button that could pay, buy, delete, publish or send something in your name asks Permitir / Negar (Allow / Deny) (`_BOTON_SENSIBLE`). Form submit buttons too, because there's no way to know what they send. Searching is harmless, so «Buscar vuelo», «Buscar hoteles» or «Ver disponibilidad» ("Search flight", "Search hotels", "See availability") now go through without asking (`_BUSCAR`).

## Why does the Pin's microphone pick up a hum and misunderstand?

The OLED draws current in pulses about 92 times per second, and that gets into the analog microphone through the ground wires. What was done: a 4th-order high-pass filter at 250 Hz in the firmware, the screen almost turns off while it's listening to you, and the voice threshold is relative to the room's noise. What helps when building it: short, tight wires, the gain screw at about three quarters, the mic's ground straight to the board's GND pin and a 100 µF capacitor on the power supply. The real fix is the INMP441, digital (I2S), which already arrived and the firmware already supports; in the final Pin the microphones are digital.

## Is the final Pin's screen better than the prototype's?

Much better. The prototype's is a 128 × 64 monochrome OLED (and now the 240 × 240 color round GC9A01, to test the faces as they'll look). The final one is a 390 × 390 round AMOLED: true blacks (an off pixel uses no power), much more resolution and the Pin's round shape. It connects over QSPI, so it also draws faster.

## Why did the Pin's screen freeze?

On a breadboard, a slightly loose I2C wire or a current spike leaves the OLED not answering. The firmware checks every 3 seconds whether the screen answers: if not, it restarts the I2C bus and writes «La OLED dejó de contestar» ("The OLED stopped answering"). Every 10 seconds it resends the image even if it hasn't changed. If it keeps happening, it's the wires (VCC, GND, SDA on GPIO 8, SCL on GPIO 9).

## How do my recordings get to the app and how do I know how far along they are?

By themselves (`nucleo/nube_grabaciones.py`): when each summary finishes and every 20 minutes, your PC compares its recordings with the cloud's; the new ones go up, the ones that were summarized there come down, the newest one wins and deleted ones go to the trash on the other side. The names of the voices travel as fingerprints (numbers), never the audio. An audio file you upload from the app (or the Clase a Ónix ("Class to Ónix") Shortcut) shows up in «Hoy» ("Today") with a real progress bar: uploading 0–30 %, transcribing 30–75 %, separating voices 75–80 %, summarizing 80–92 %, saving 92–99 %. It's processed by your PC (pyannote on the graphics card) or by the cloud if the PC is off (`trabajos_cel.py` reports the stage, the app asks `/app/trabajos` every 3 s). If it crashes, the row says why and has Reintentar (Retry); the audio is kept for two days.

## How does it understand classes better?

- It removes noise before transcribing (`quitar_ruido`): it measures the steady noise of each minute in the quiet parts and subtracts it gently, and it removes what's below 80 Hz. It's only for Whisper: the audio that gets saved isn't touched.

- It learns the words of each subject (`aprender_vocabulario`): it collects the topics from the map and the key points in `~/.onix/vocabulario.json` and gives them to Whisper as a hint in the next class of that subject.

## How do the note templates and the sources work?

A template says how the notes for a recording are made. There are 16 built in plus yours (`~/.onix/plantillas.json`); `NT.elegir` picks in this order: the one you asked for, a word you said while recording, the subject on your calendar at that time, the recording's name, and if nothing fits, Haiku reads the first 4 minutes. The template AI only builds templates: it has no tools, and from what it returns only the fields of a template are taken. Each paragraph of the summary, key point and to-do carries the minute it came from: the transcript reaches Claude in numbered lines of 15 s and Ónix turns the numbers into seconds (`_fuentes`); a number that doesn't exist is discarded.

## How does it send WhatsApp messages?

On your PC, with WhatsApp desktop: it brings the window to the front (`_traer_whatsapp`) before typing and again before Enter. On the cloud, with WhatsApp Web in its own Chromium tab (`wa_web.py`); the session is started once by scanning the QR from the cloud's desktop. If you ask it for something with the name of a place in another city, it uses it as is without asking you.

## How does the iPhone widget work?

Apps added from the browser can't have widgets on iOS, so the widget is made with Scriptable: the code lives in `nube/widget_scriptable.js`, servidor.py serves it from `/api/widget/script` (only with the app session) with the address and the key already filled in, and the widget requests `/api/widget` with its own key (`clave_widget`, header `X-Widget`) that only works to read what it shows. Small: the Pin's little face (lilac eyes if it's nearby), whether your PC is on and the two meters of your plan. Medium: also the last recording and a Hablarle (Talk to it) button (the Shortcut for the owner, the app for a customer).

## How do I choose the Pin's faces from the phone and how do I find it?

In the Pin tab, Carátulas (Faces): the switch turns each one on or off, you drag the three little lines to reorder, you pick currencies and stock symbols, and in «En las caritas» ("On the little faces") you turn on the time and the weather next to the eyes. Each change goes to `/app/caratulas` and the cloud passes it to the bridge of whichever computer is on (or keeps it until you turn one on); on the PC it ends up in config.json (`pin.tarjetas`, `pin.orden`, `pin.monedas`, `pin.acciones`). «Encontrar mi Pin» ("Find my Pin") turns on its screen with «Aquí estoy» ("Here I am") and happy eyes for 45 seconds.

## How do you hide the island?

In Ajustes (Settings), «Mostrar» ("Show") has three modes: Siempre (Always: the bar stays in view and the panel opens when you hover the mouse), Al pasar el mouse (On hover: the bar hides upward and comes down if you leave the cursor still there for about 0.3 s) and Oculto (Hidden: just a little dot; the island comes out when Ónix does something, when you click it or if you leave the cursor still over it). From the app, Ajustes › Tu PC (Settings › Your PC) changes the same thing, plus the size and the color.

## What is Tailscale, and can I use the cloud as a VPN?

Tailscale builds a private network with only your devices (WireGuard inside, each one with a fixed address that starts with 100). Ónix uses it to get into the cloud without leaving ports open and so your PC and the cloud talk over an encrypted path; Taildrop is for moving files with keys between your devices. The Pin can't have Tailscale, that's why it has its own WireGuard tunnel. The cloud is advertised as an exit node: on the phone you pick onix-nube and all your internet traffic goes out encrypted through the server, useful on public Wi-Fi. Customers don't need it anymore: they come in through onixpin.com with Cloudflare Tunnel.

## Why did Ónix's voice change?

Edge's free voices broke on October 10 and Ónix fell back to the old Windows voice. Now the usual voice (Jorge or Dalia) comes from Azure Speech with your key (`azure_voz`, with the guide in the app to get it), Edge if there's no key, and Piper (local, no internet) as a backup. `tts.py` saves the phrases already spoken so it doesn't request them twice, and if a voice fails it stops trying it for 30 minutes. In the app, Voz y respuestas (Voice and replies) lets you hear a sample of each voice before choosing.
