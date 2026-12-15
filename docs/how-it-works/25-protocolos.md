*[Español](../como-funciona/25-protocolos.md)*

# Protocols, ports and bridges

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, with the counts up to date and with every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". The rows that talked about Telegram were removed.*

This part is the map of how everything in Ónix connects. The sections on the PC, the cloud, the app and the Pin explain each piece from the inside; here is each link between pieces, with its protocol, its port, its key, what travels, how long it waits and what happens if it fails. Everything comes from the code: if a number is here, it's in the file that's cited.

Three rules explain almost the whole map:

- **The only port that accepts connections from the internet is UDP 51820 (WireGuard).** The public stuff (onixpin.com, the portal and the customers' apps) comes in through Cloudflare Tunnel: `cloudflared` opens the connection from the server to Cloudflare and delivers to 127.0.0.1. Your app, your panel, the bridge and the Walkie are reached through Tailscale or only from inside the server.

- **Whoever can't receive, asks.** The Pin, a customer's PC and the Walkie don't wait for someone to open a connection to them: they make a request that stays waiting (long polling) and the cloud answers as soon as there's something.

- **One API per piece.** The HTTP bridge on port 8766 (`nucleo/pin.py`) serves the Pin (`/pin/*`), the app (`/cel/*`) and the cloud, on the PC and on the server, with the same code.

## The master table, part 1: who talks to whom and with what key

One row per link. The number on the left is the same in part 2. "The cloud" is the Oracle server; on it run `nube/servidor.py` (8780), the bridge of the backup Ónix (8766), the recordings library (8768), the Walkie (8770) and the portal (8700).

| # | From → To | Transport / protocol | Port | Authentication |
| --- | --- | --- | --- | --- |
| 1 | Pin → PC (finding it) | UDP broadcast, «ONIX?» | 8769 (the Pin sends from 48769) | None: it only reveals the port and the name. The PC only answers private IPs that are not Tailscale's (`_de_la_red`) |
| 2 | Pin → PC (everything else) | HTTP/1.1 without TLS, on your Wi-Fi | TCP 8766 | `X-Onix-Token` (house token). Audio and images with `?t=` in the URL. 5 bad tokens in 10 min: 30 min locked out (429) |
| 3 | Pin → cloud | WireGuard (X25519) and inside it HTTP to 10.77.0.1 | UDP 51820; inside, TCP 8766 | The Pin's private key (WireGuard) and the tunnel key of THAT Pin, valid only from its IP 10.77.0.X. Only `/pin/*` |
| 4 | PC → Pin (firmware) | HTTP, the Pin requests it | 8766 (`/pin/firmware.bin`) | `X-Onix-Token`; the binary is checked with its size and its SHA-256 |
| 5 | PC → cloud (heartbeat and events) | HTTP over Tailscale (the owner) or HTTPS (customers) | 8780 (the owner), 443 or port+443 (customers) | `Authorization: Bearer` with the cloud token. Over http only to a Tailscale IP (`nube_segura.py`) |
| 6 | Cloud → PC (what the app asks for) | HTTP over Tailscale to the IP that came in the heartbeat | TCP 8766 | `X-Onix-Token` and the app's `Bearer`; the PC only accepts `/cel/*` from 100.64.0.0/10 or the same PC |
| 7 | Customer's PC ↔ cloud (tunnel) | HTTP(S) long polling from the PC to its cloud | the one for its app; on the cloud, a relay on 127.0.0.2 and 127.0.0.3 | `Bearer` with its cloud's token |
| 8 | PC → cloud (recordings and pending items, the owner) | SSH and SCP over Tailscale | 22 | The PC's SSH key (`BatchMode=yes`: it never asks for a password) |
| 9 | PC ↔ cloud (files) | Syncthing (its own TLS) over Tailscale | TCP 22000 only on the cloud's Tailscale IP | Syncthing device ID; local API on 127.0.0.1:8384 with its key |
| 10 | Mac → cloud (taking over) | HTTP over Tailscale | 8780 | `Bearer` with the cloud token, same as the PC |
| 11 | Mac or customer's PC → cloud (a recording) | HTTP or HTTPS, `POST /api/grabaciones/subir` | 8780 or the customer's https | `Bearer`; inside, the server hands it to the bridge with the same token |
| 12 | App → cloud | HTTPS over Tailscale (`tailscale serve`) or, for customers moved to the domain, through Cloudflare Tunnel | 8443 (the owner, to 8780); customers: port+443 or their onixpin.com subdomain | `onix_panel` cookie (HttpOnly, SameSite=Lax, Secure on https). Every POST carries `X-Onix: 1` and the same Origin |
| 13 | iPhone app → portal | HTTPS in a WKWebView (Capacitor) | 9143 (to 8700) or the domain | `onix_portal` cookie (30 days that renew, 90 at most). Face ID only covers the screen, it doesn't travel |
| 14 | Portal → the app of its Ónix | 303 redirect to `/entrar?sesion=` | the https of that Ónix | Session signed with HMAC-SHA256 and the secret of THAT customer; expires in 300 s and works once |
| 15 | Cloud → portal (email and password) | HTTP `POST /api/entrar`, `GET /api/redes` | the portal URL | The portal checks scrypt, the email code and 2FA; it sends the original IP in `CF-Connecting-IP` |
| 16 | Portal ↔ Google | OAuth 2.0 with code (`response_type=code`) | 443 | GAMZ's client ID and secret; `state` saved in the database. On iPhone, also, the pass tied to the app (PKCE-style) |
| 17 | Portal → Gmail | SMTP over SSL (`smtplib.SMTP_SSL`) | 465 | Gmail account with an app password |
| 18 | Portal → Have I Been Pwned | HTTPS, k-anonymity | 443 | None: only the first 5 characters of the SHA-1 travel |
| 19 | Ónix → Claude | Claude Agent SDK (`ClaudeSDKClient`), which inside calls Anthropic over HTTPS | 443 | `CLAUDE_CODE_OAUTH_TOKEN` (your plan) or `ANTHROPIC_API_KEY` (the API) |
| 20 | Ónix → transcription | PC: local faster-whisper. Cloud: HTTPS multipart to Groq | 443 (Groq) | `Bearer` with the Groq key (only on the cloud) |
| 22 | Ónix → your phone (notifications) | HTTPS: ntfy, Pushover and Web Push (VAPID) through the cloud | 443 | ntfy: random topic. Pushover: user and token. Web Push: the cloud's VAPID keys |
| 23 | Ónix ↔ Walkie | HTTP to the cloud; the cloud to 127.0.0.1:8770 | 8780 or https; 8770 internal | `Bearer` to the cloud; `X-Walkie-Cuenta` and `X-Walkie-Llave` to the switchboard |
| 24 | Customer's PC → cloud (updates) | HTTP(S) `/descargar/hay` and the zip | its cloud's | None: the zip only carries code (nothing that belongs to anyone) |
| 25 | Claude Code and MCP → Ónix | Local HTTP (hooks); MCP JSON-RPC over HTTP | 127.0.0.1:8765; `/mcp/clave` and `/api/mcp` | Hooks: only the same PC. claude.ai: the key in the URL. Your PC: `Bearer` |
| 26 | App → Pin (connecting it) | HTTP to the Pin's own network | 192.168.4.1:80 | Network Onix-XXXX with 10 random letters that show on its screen; CORS only for the app's page; key fingerprint |
| 27 | PC → Gmail and Calendar (Ónix's) | IMAP (reading) and the secret iCal address | 993 and 443 | App password in the Windows Credential Manager; the iCal URL is the secret |
| 28 | Ónix → the voice (`nucleo/tts.py`) | HTTPS: Azure Speech if there's a key, otherwise the Edge voices (`edge_tts`) | 443 | Azure: key and region in the config. Edge: none |
| 29 | Visitor → onixpin.com (and the portal and customers' apps) | HTTPS to the Cloudflare edge; from `cloudflared` to the portal, HTTP on 127.0.0.1 | 443 outside; 8700 (portal) and each customer's port inside | The page and the two forms: none. The rest of the portal: `onix_portal` cookie. CORS only for `/api/invitacion` and `/api/comentario` |
| 30 | Ónix → Spotify | HTTPS to `api.spotify.com/v1`. On the computer, also, the local Spotify app (no network traffic from Ónix) | 443 | The owner: OAuth with PKCE from the PC. Customers: a short token from the portal (`/api/conexion/token`). Search only: `client_credentials` of the GAMZ app |
| 31 | PC, Mac or cloud → cloud (the shared stuff) | HTTP or HTTPS, `GET` and `POST /api/compartido` | 8780 or the customer's https | `Bearer` with the cloud token |
| 32 | Island (page) ↔ Python | Qt's QWebChannel inside the same process | none: it's not a network | None: the page is a local file (`ui/index.html`) and only sees the `puente` object |

## The master table, part 2: what travels, how long it waits and what happens if it fails

| # | What travels (format) | Timeout / retry | Plan B if it fails |
| --- | --- | --- | --- |
| 1 | «ONIX?» and back `{"onix":1,"puerto":8766,"nombre"}` | 2 tries of 1.5 s (`descubrir_udp`) | The gateway with `/pin/hola` (800 ms) and then the whole /24 network 8 at a time, 300 ms per batch (`descubrir_barrido`) |
| 2 | Voice: raw PCM, 16 bit, 16 kHz, mono. `/pin/estado`: JSON. Replies: MP3 and JPEG. Long recording: 10 s chunks | Voice 30 s; `/pin/estado?v=N` waits up to 20 s (the Pin cuts off at 25 s); event 3 to 6 s | Before waiting, `pc_responde()` tests the port in 800 ms. If not, it looks for the PC (every 20 s). 3 failures: to the tunnel. 401 or 429: waits 20 s, 40 s... up to 15 min |
| 3 | The same as in 2, encrypted. Only what goes to 10.77.0.1 enters the tunnel; the rest keeps going over your Wi-Fi | Handshake up to 8 s (`tunel_subir(8000)`); keepalive every 25 s | Every 60 s it checks whether your PC came back; every 5 min it looks for it over UDP. With no tunnel up, `base()` stays empty and nothing goes out |
| 4 | `{id, sha256, n}` in `/pin/estado`; then the binary | 20 s per request | If the size or the SHA-256 doesn't match, `Update.abort()` and the previous firmware keeps running. With your PC off there's no firmware (it lives on the PC) |
| 6 | What the app asked for: JSON (settings, signature, screen, update) | 12 to 15 s | `{"pc": false}` and the app says so. Changes are queued (`claves_cel.encolar`) and the PC picks them up when it turns on |
| 7 | The app's request, with its body in base64, and the response the same way | The PC asks with a 25 s wait (cuts off at 40 s); the cloud waits for the response up to 170 s | If it fails, the PC retries in 5 s. What the app sent is saved for `/api/pendientes_pc` (every 30 s) |
| 8 | Recordings in tar.gz; a Python script through the standard input of `ssh ... python3 -` | ConnectTimeout 10 s; scp up to 1,800 s. Every 20 min and when each recording finishes; pending items every 5 min | The next round. By hand: `nube\SUBIR_GRABACIONES.bat` |
| 9 | Your folders (Escritorio (Desktop), Documentos (Documents), C:\dev, Ónix). Never .env, keys or config.json | Syncthing handles it | Conflicts: both versions stay (`sync-conflict`); deleted files, 30 days in `.stversions` |
| 10 | `GET /api/pc` and then the heartbeat with `relevo: True` or as `segunda` | `/api/pc` 5 s; heartbeat every 15 s. If your PC sends no heartbeat in 45 s, the Mac takes over. Its Tailscale IP is looked up every 30 s if it doesn't have it | With no answer from `/api/pc` it stays as it was. When your PC comes back, the Mac steps aside |
| 11 | tar.gz of a single folder (`application/gzip`), up to 600 MB | 900 s on the Mac side; 300 s from the server to the bridge | If it didn't get saved, you can upload it by hand: `python -m nucleo.nube_grabaciones "fecha"` |
| 12 | `app.html` (~1 MB, ~400 KB in gzip, with ETag) and JSON with gzip above 1,400 bytes | Depends on the route: `/app/orden` 70 s, `/app/sincro` 240 s, settings 30 s, Inicio (Home) 25 s | 401: the app reloads and asks you to log in again. With your PC off, the settings come from the copy the cloud saved (`pc=false`) |
| 13 | The portal's pages (HTML) | However long the portal takes; the splash screen lasts 900 ms | With no connection, Capacitor shows `error.html` (`errorPath`) |
| 14 | `correo\|vence\|azar\|firma` in base64 in the URL | Expires in 300 s | «Ese link ya no sirve. Entra otra vez.» ("That link doesn't work anymore. Log in again.") |
| 15 | JSON `{correo, clave, para}`; it answers `{url}` or an error | 20 s; `/api/redes` 4 s and kept for 10 min | «El portal no contesta. Inténtalo en un momento.» ("The portal isn't answering. Try again in a moment.") (502) |
| 16 | `code` for `refresh_token` and `access_token`; then `userinfo` | 20 s | If Google doesn't come back properly: «No se pudo» ("It didn't work"), try again or use email and password. The app's pass without its secret: «Ese paso ya venció» ("That step already expired") |
| 17 | Verification codes and «olvidé mi contraseña» ("I forgot my password") links | 20 s | The error is shown on the page; there's a cap on emails per hour |
| 18 | The 5-character prefix; the matching suffixes come back (with `Add-Padding`) | 4 s | If it doesn't answer, the password is accepted (only the other rules apply) |
| 19 | Your message, Ónix's tools (in-process MCP) and the streaming response | Connect 90 s, `transformar` 45 s, `redactar` 300 s, `preguntar` 600 s | Out of credits or a bad key: a few hours on your plan and a notice, once (`_se_acabaron_creditos`) |
| 20 | 16 kHz mono WAV built in memory; the text comes back | Groq 15 s | The server's Whisper (`beam_size=1`). On the PC: GPU `large-v3-turbo` float16 or CPU `small` int8 |
| 22 | Title, text, id; buttons «Ya» ("Done") and «10 min más» ("10 more min") | ntfy and Pushover 10 s; Web Push 12 s, TTL 1,800 s; ntfy replies over a stream of up to 70 s | ntfy retries with a 2 s wait that doubles up to 60 s. Pushover repeats every 30 s until you deal with it |
| 23 | WAV of up to 65 s (the switchboard turns it into MP3); `bandeja?desde=T&espera=20` | Inbox: waits 20 s (25 at most on the switchboard), cuts off at 40 s. Sending: 60 s | If it fails, again in 30 s. The MP3s are deleted 10 min after being heard or at 24 h |
| 24 | `{"actualizacion": versión}` and the zip | Every half hour; `/descargar/hay` 15 s, the zip 600 s | If the zip arrives with a different version, it's deleted: «La actualización llegó incompleta» ("The update arrived incomplete") |
| 25 | Hook JSON; MCP JSON-RPC 2.0 (protocol 2025-06-18) | Hooks: the port is tried 60 times every 0.5 s at startup | The connector only answers POST (no SSE): a GET gets 405 |
| 26 | `/hola` (public key), `/redes`, `POST /nube` with your Wi-Fi, the code and the public part of the tunnel | Connect mode lasts up to 10 min; the code, 15 | If the fingerprint doesn't match, don't give it your Wi-Fi. With your PC on, «no era mi Pin» ("it wasn't my Pin") drops the key |
| 27 | How many unread emails and from whom (without marking them); your calendar in iCal | However long Google takes | Read only: if it fails, Ónix doesn't show it |
| 28 | The text; mono MP3 at 24 kHz comes back | Azure 12 s; Edge 8 s (if it fails, it's not tried again for 30 min) | Piper on the same machine, no internet (the model is downloaded once from Hugging Face). If nothing comes out, on the PC the Windows voice speaks |
| 29 | `index.html` (~77 KB) and its images from `/web/<archivo>`; the forms send `application/x-www-form-urlencoded` and get back JSON `{ok, error}` | Body read up to 20,000 bytes. Invitation: 5 per hour per IP. Comment: 8 per hour per IP (each form with its own list) | 429 with «Intenta de nuevo más tarde» ("Try again later"). If the server or `cloudflared` go down, onixpin.com doesn't answer: there's no copy anywhere else |
| 30 | Search with `limit=10` and then `PUT /me/player/play` with the URI; the cover art for the card | API 12 s; waiting for Spotify to show up as a device, up to 12 s; on Windows, checking that it's already playing, ~6 s | 403 or `PREMIUM_REQUIRED`: it opens the song and asks you to hit play. With no account connected: it opens it in the local app or sends you the link |
| 31 | `{clave, valor}`; today, which Claude usage notice already went out | 4 s on the usage notice (5 s by default) | If the cloud doesn't answer, it returns `None` and the computer sends the notice: it can arrive twice, never zero times |
| 32 | JSON as text: from Python to the page with `runJavaScript("window.recibir(...)")`; from the page to Python with `puente.desde_js(...)` | Immediate; the page retries finding the channel 50 times every 100 ms on load | If Qt doesn't ship `qwebchannel.js`, Ónix injects its own from `ui/`. Without a channel, the island shows up but its buttons do nothing |

## The HTTP routes of each server

The three servers are `ThreadingHTTPServer` from Python's standard library: one thread per connection, no framework. Each handler decides by method and route; authentication is checked inside each branch, not in a separate layer.

**The portal (**`nube/portal.py`**, port 8700, listens on 127.0.0.1)** It's the only thing on the internet with its own name: Cloudflare Tunnel sends onixpin.com to `http://127.0.0.1:8700` (`clientes.py`, `escribir_tunel()`). Through Tailscale you reach it with `tailscale serve` on 9143.

| Method and route | What it does | Who can | Response |
| --- | --- | --- | --- |
| `GET /` | No session, no query and no «OnixApp» in the User-Agent: the onixpin.com page. With a session: 303 to their Ónix. The iPhone app or a `?para=`: the login screen | Anyone | 200 HTML or 303 |
| `GET /inicio`, `GET /web` | The page even if you have a session open | Anyone | 200 HTML |
| `GET /web/<archivo>` | Fonts and images from `nube/web/`. The name must match `[a-z0-9][a-z0-9._-]{0,80}`, without `..`, and the extension must be in `WEB_TIPOS` (.html .ttf .woff2 .svg .png .webp .jpg .ico .webmanifest) | Anyone | 200, or 404 «no». 7-day cache (`max-age=604800`) except the HTML (`no-cache`) |
| `POST /api/invitacion` | Request an invitation: `nombre`, `correo`, `uso` (escuela, trabajo, negocio, personal, otro: school, work, business, personal, other), `nota` or `mensaje` (up to 500), and the hidden field `sitio` | Anyone; 5 per hour per IP | 200 `{ok:true}`; 400 if the name is missing or the email doesn't pass `CORREO_OK`; 429 |
| `POST /api/comentario` | Comment box: `texto` or `comentario` (3 to 2,000 characters), `nombre` (80) and an optional `correo` | Anyone; 8 per hour per IP | 200, 400 or 429 |
| `GET/POST /entrar`, `/registro`, `/verificar`, `/dos-pasos`, `/olvide`, `/restablecer`, `/cuenta/*` | Accounts: scrypt, email code, TOTP, password recovery | With `_frenado()` (8 failures per IP in 15 min) and the per-account limit | HTML; 303 to their Ónix with a signed `/entrar?sesion=` |
| `GET /google`, `/google/vuelta`, `/apple`, `/continuar` | Google OAuth; the single-use pass of the iPhone app | `state` saved in the database; the pass needs the secret `v` | 303 |
| `GET /conectar/google\|spotify`, `/spotify/vuelta` | For a customer to give their Ónix permission to read Google or Spotify | Spotify only for the slugs in `secretos/spotify.json` (`spotify_permitido`) | HTML |
| `GET /api/conexion/token\|estado\|quitar` | A customer's Ónix asks for a short token (1 h) for Google or Spotify | The customer's relay token, in the query (`?token=`) | JSON; 401 without a token |
| `GET /salud` | Is it alive? | Anyone | `{ok:true}` |

Headers of the public page: `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: no-referrer`. The CSP allows inline JavaScript because the page carries its code inside; what it blocks is loading code from another domain or sending data to one. The portal pages carry `Cache-Control: no-store` and `X-Frame-Options: DENY`.

**Your cloud (**`nube/servidor.py`**, port 8780)**

| Routes | Who can | What for |
| --- | --- | --- |
| `GET /salud`, `GET/POST /entrar`, `/descargar/*`, `/sw.js`, icons and manifest | Anyone who reaches the port | Logging in, the installer and the update (code only), the service worker |
| `GET /`, `/app/*`, `/api/datos`, the library ones | `onix_panel` cookie. POSTs also need `X-Onix: 1` and an Origin equal to the Host (`_misma_pagina`) | The app and the panel |
| `/api/latido`, `/api/eventos`, `/api/compartido`, `/api/pc`, `/api/tunel/*`, `/api/foto_pc`, `/api/pendientes_pc`, `/api/grabaciones/subir`, `/api/push`, `/api/pin/wg`, `/api/walkie/*`, `/api/mcp` | `Authorization: Bearer` with the cloud token (`_token_ok`) | The computers and the cloud's Ónix |
| `POST /mcp/<clave>` | The key in the route, compared with `hmac.compare_digest`; if it fails, 1 s and 404 | The claude.ai connector |
| `GET /api/widget` | `X-Widget` header with its own key (read only) | The Scriptable widget |
| `POST /pin/alta` (5.33) | No session: a Pin with the code from the app that carries the name of your cloud. 8 tries per IP every 10 min | So a Pin with internet can join the tunnel without the phone as a messenger (`alta_por_codigo` in the bridge). Firmware 0.9.10 doesn't use it yet |

On the owner's cloud this server listens on all interfaces (empty `ONIX_HOST` = `0.0.0.0`); what keeps it off the internet is the firewall: Oracle's rules and the iptables rule that accepts everything coming in through `tailscale0` (`instalar_servidor.sh`). On customers' clouds, `ONIX_HOST=127.0.0.1`.

**The bridge (**`nucleo/pin.py`**, TCP 8766 and UDP 8769)**

| Routes | Who can | Notes |
| --- | --- | --- |
| `GET /pin/hola` | Anyone on the network | It only answers `{"onix":1}`: it's there so the Pin can find your PC |
| `POST /pin/vincular` | A new Pin with the 6-digit code from the app | Before it has a token; 5 tries per code, 15 min |
| `/pin/*` (estado = state, voz = voice, evento = event, grabación = recording, audio, imagen = image, firmware, walkie, app) | `X-Onix-Token` from your Wi-Fi, or the tunnel key of THAT Pin from ITS IP 10.77.0.X | Audio, images and walkie accept the token in `?t=` because the Pin's player doesn't send headers |
| `/cel/*` | The app's `Bearer` or the house token, and on top of that the IP must be loopback or Tailscale (`_de_confianza`) | Never from 10.77.0.0/24. Otherwise, 403 «Eso solo entra por Tailscale» ("That only comes in through Tailscale") |
| UDP 8769 | Anyone who sends «ONIX?» | Answers `{"onix":1,"puerto":8766,"nombre"}` only to private IPs that are not Tailscale's |

The bridge listens on `0.0.0.0` by default (the Pin talks to it over your Wi-Fi); on a customer's cloud, `ONIX_PUENTE_HOST=127.0.0.1` and a second listener only on 10.77.0.1 for the tunnel. Five bad tokens in 10 minutes lock that address out for 30 minutes (429 with `Retry-After`), and each bad attempt takes 1 s.

## The island and Python: QWebChannel

The island is a local page (`ui/index.html`) inside a PySide6 `QWebEngineView`. There's no network in between: Qt exposes a Python object to the page. In `app.py`, `QWebChannel.registerObject("puente", cerebro.puente)`; the page does `new QWebChannel(qt.webChannelTransport, ...)` and keeps `c.objects.puente`. The two sides send each other a single JSON text with a `tipo` field.

1. **From the page to Python.** `mandar(o)` calls the slot `Puente.desde_js(str)` (`@Slot(str)`). That slot runs on the Qt thread, so anything that can take a while (music buttons, updating) gets handed to a `threading.Thread` so the window doesn't freeze.

2. **From Python to the page.** Any thread calls `Puente.enviar(**datos)`, which emits the `a_js` signal. Since the signal is connected to a method of the window, Qt delivers it on the interface thread and that's where `runJavaScript("window.recibir && window.recibir(...)")` runs. That way no Ónix thread touches the window directly.

3. **If the channel doesn't arrive.** The page tries to find `qt.webChannelTransport` 50 times every 100 ms. On Windows and Mac, if PySide6 doesn't load its `qwebchannel.js`, Ónix injects the one from `ui/` with a `QWebEngineScript` when the document is created, and after 6 s it writes in the log whether the page sees the channel.

| Message | Direction | Fields | What happens |
| --- | --- | --- | --- |
| `tarjeta` | Python → page | `tipo_tj`: `lista` (`items`), `musica` (`titulo`, `texto`, `portada`), `dato` (`valor`, `etiqueta`), `clima` (`temp`, `maxi`, `mini`, `ciudad`, `descripcion`) | `tarjeta(m)` draws it below the answer. It clears itself when the island switches to listening, following, hearing or thinking (another command) |
| `medios` | page → Python | `que`: `anterior`, `pausa` or `siguiente` | The music card's buttons. On another thread: first `spotify.control(que)` (the API) and, if that didn't work, the system media keys (`A.medios`) |
| `color` | page → Python | `color`: `lila`, `orquidea`, `chicle` or `perla` | `Cerebro.cambiar_color` ignores any other value, saves `color_isla` in config.json and calls `aplicar_apariencia()` |
| `apariencia` | Python → page | `tema`, `tamano`, `mostrar`, `color` | `ponerColor()` changes the idle color; an old color goes through `COLOR_VIEJO` |
| Others from the page | page → Python | `orden`, `permiso`, `escuchar`, `cancelar`, `alarma`, `sesion_quitar`, `walkie`, `actualizar`, `mover`, `link`, `listo` and others | Each one is a branch of the `if` in `desde_js`. A link only opens if it starts with `http://` or `https://` |

Where a card comes from: after each action of the fast brain, if its type is in `_CON_TARJETA` (`agenda`, `entregas`, `recordatorio`, `spotify`, `spotify_reproducir`, `correo`, `clima`, `dolar`), `_pin_resultado(acc, r, _IslaPantalla(puente))` runs on another thread. It's the same function that builds the Pin's screens; `_IslaPantalla.mostrar()` only lets `lista`, `musica`, `dato` and `clima` through, drops the display seconds and discards a cover that isn't `https://`. The page runs every text through `esc()` (it escapes `&`, `<`, `>`, double quotes and, since October 25, the single quote, because the cover goes inside `url('...')` in a `style` attribute) before putting it into the HTML.

## Why it's like this: the network decisions and what was ruled out

### A single port that accepts connections from the internet: WireGuard

### Cloudflare Tunnel for the public stuff (onixpin.com)

The page, the portal and the customers' apps have to open in any browser, without Tailscale. Instead of opening 443 on Oracle and putting up a proxy with a certificate, `clientes.py mudar --dominio onixpin.com` installs `cloudflared` (from Cloudflare's repository, signed), writes `/etc/cloudflared/config.yml` with one rule per name (the domain goes to `http://127.0.0.1:8700`, each `slug.onixpin.com` to that customer's port, and anything that doesn't match gets `http_status:404`) and registers the names in Cloudflare's DNS with `cloudflared tunnel route dns`. The browser negotiates TLS with Cloudflare; from `cloudflared` to the portal it's HTTP inside the same machine. What that means, said plainly: Cloudflare sees the traffic in the clear (it terminates the TLS), and if `cloudflared` or the server go down, onixpin.com doesn't answer. Your own Ónix (the owner's) is not published: it stays on Tailscale.

Since everything public arrives from 127.0.0.1, the real IP is taken carefully (the portal's `_ip()`): `X-Forwarded-For` is only read if the connection comes from the same machine, and from it the LAST value, the one the proxy put there; the first one can be written by anybody. Before, the first one was taken, and by changing it on every try you could get around the per-IP limit.

### The onixpin.com forms: limits without a captcha

`POST /api/invitacion` and `POST /api/comentario` don't need an account, so the code puts four limits in place: a hidden field (`sitio`) that a person doesn't see and a bot fills in (if it has something in it, the answer is `{ok:true}` and nothing is saved, so the bot doesn't learn); a cap per IP in an in-memory list of the last hour (5 invitations or 8 comments, counting both things together); the body is read up to 20,000 bytes and each field is trimmed; and the invitation is saved with the email as the primary key, so asking again only updates it and doesn't send another notice. Each new invitation and each comment send an email to `avisos_a()` (whatever `secretos/correo.json` says, or hola@onixpin.com) on a separate thread, so the person who filled in the form doesn't have to wait.

What there isn't: a captcha, content review or a global cap. The per-IP list lives in memory and is wiped when the portal restarts, and someone with many IPs can fill up the table or the notice inbox. CORS isn't a limit against bots (a script doesn't send Origin): it only decides which pages from another domain can READ the response. The onixpin.com page calls the same address (`fetch(f.dataset.api)` with a relative path), so it doesn't need it; it exists for a version of the page made in Webflow.

### Spotify: the API to search, the local app to play

### Tailscale instead of opening ports

### Long polling instead of WebSockets or MQTT

### Customers ask instead of receiving

With the owner's PC, the cloud opens a connection over Tailscale to its port 8766. With a customer that's not possible: their PC joins Tailscale with the shared server, and that access "only works from the PC to the server, not the other way around" (`nucleo/tunel_pc.py`). That's why their PC keeps asking `/api/tunel/esperar` nonstop, and on the cloud a relay listens on 127.0.0.2 (127.0.0.3 for their other computer) with their bridge's port: for the rest of the code, that is "your PC's IP". Whatever is sent there gets queued, the PC picks it up, does it with its own bridge and sends the response back to `/api/tunel/respuesta`. Nothing new is left open: the PC was already going out to its cloud with its heartbeat. The same thing happens with changes from the app: a customer's PC fetches them with `/api/foto_pc` and `/api/pendientes_pc` every 30 s (`claves_cel.traer_http`).

### WireGuard on the ESP32 and not TLS

### HTTP to upload recordings from the Mac, not ssh or rsync

Sync over ssh (`nube_grabaciones.sincronizar`) only runs on Windows and only on the PC that has the server's SSH key (`EV.nube_por_ssh()`: the owner's, the one that uses port 8780). The Mac and customers' PCs don't have it and must not have it: with their token they can only do what the API allows. That's why `subir_http()` sends the folder as tar.gz over the same connection as the heartbeat, with the same `Bearer`, and the cloud checks that the whole package lives inside a single folder with that name before extracting it (`recibir_http`, `_extraer_seguro`).

### A single HTTP bridge on the PC for the Pin, the app and the cloud

Port 8766 is the only one the PC opens to the outside. A single handler decides by route and by origin: `/pin/*` with the house token from your Wi-Fi (or the tunnel key on the cloud), `/cel/*` only from Tailscale or the same PC (the Pin's token travels unencrypted over the Wi-Fi and someone in a hotel could copy it), and what comes through the tunnel never gets the app's powers (`_ok_token`, `_ok_tunel`). A single place counts the wrong tokens and blocks. And since the cloud runs the same `pin.py` with `ONIX_NUBE`, the Pin talks to your PC the same way it talks to your cloud.

### Bearer tokens for machines, cookies for the browser

### Why the iPhone opens Google in Safari

Google doesn't let you sign in with your Google account from inside an app's browser (`nube/portal.py`: «Google no deja entrar desde adentro de una app», "Google doesn't let you sign in from inside an app"). The app opens Google with the Browser plugin (Safari on top of the app) and, when it's done, the portal sends it back with `onix://entrar`. The problem is that the cookie set in Safari is no use to the app, and that another app could register `onix://`. The solution copies the idea of PKCE: before opening Safari the app saves a random 32-byte secret and sends only its SHA-256 (`cc`); the portal creates a single-use pass that lasts 2 minutes (`/continuar?t=`), and only accepts it if it comes with the secret (`v`) whose SHA-256 is that `cc`. Whoever steals the `onix://` doesn't have the secret.

## Four end-to-end walkthroughs

### a) You talk to the Pin with your PC off

1. The Pin's network task (`tarea_red`) tests your PC with `pc_responde()`: a TCP connect to 8766 that gives up after 800 ms. It doesn't answer, so the Pin looks for it: UDP 8769, the gateway and the /24 network. This repeats every 20 s.

2. On the third failure, if the tunnel can be used, `tunel_subir(8000)` opens WireGuard: handshake over UDP 51820 to your cloud's public IP, with the Pin's private key. From then on `base()` is `http://10.77.0.1:8766` and `tok()` is the tunnel key. A keepalive goes out every 25 s.

3. You hold the crown and talk. The Pin collects 16-bit PCM at 16 kHz and `enviar_voz()` does `POST /pin/voz` with `X-Onix-Token`, `X-Onix-Rssi` and `X-Onix-Viendo` (it waits up to 30 s).

4. On the cloud, iptables lets the packet through because it's TCP 8766 to 10.77.0.1. The bridge sees it came through the tunnel (`_del_tunel`) and `_ok_tunel` checks: that it's `/pin/*`, that the Pin's cloud is turned on in Ajustes (Settings) and that the key is THAT Pin's, coming from ITS IP.

5. `recibir_voz()` transcribes with `transcribir_sin_oido()`: Groq over HTTPS (15 s) and, if that fails, the server's Whisper.

6. The command goes into `a_la_orden()`. If the fast brain doesn't understand it, Jarvis asks Claude (Agent SDK, HTTPS). If it's something that can only be done on your PC (opening an app, your screen), it's kept as a pending task and Ónix asks you about it when you turn the PC on.

7. The answer becomes MP3 (`nucleo/tts.py`: Azure, Edge or Piper) and the bridge's state changes: `audio=/pin/audio/ID.mp3`, eyes and text, and `v` goes up.

8. The Pin's long request (`GET /pin/estado?v=N`) returns at that moment. The Pin downloads the MP3 with `?t=` through the tunnel and plays it.

9. Every 60 s the Pin tests your PC again. As soon as it answers, `salir_de_la_nube()` and everything goes back to your Wi-Fi.

### b) You open the iPhone app from scratch until you see Inicio

1. iOS opens the app: a 900 ms splash screen and a WKWebView that loads `server.url`, the portal (`https://` the server's .ts.net domain, port 9143; `tailscale serve` passes it to 127.0.0.1:8700). The WebView adds `OnixApp` to the User-Agent and can only navigate to that name (`allowNavigation`).

2. `bloqueo.js` covers the screen and asks for Face ID (`NativeBiometric.verifyIdentity`, with the phone's passcode as a backup) if you left the app or more than a minute went by. This is local: nothing travels.

3. `GET /` to the portal with the `onix_portal` cookie. If the session is valid, `entrada_a_su_app()` signs `correo|vence|azar` with HMAC-SHA256 and the secret of your Ónix (it expires in 300 s) and answers 303 to `https://tu-ónix/entrar?sesion=...`. If there's no session, you log in with email and password (scrypt, email code, 2FA) or with Google.

4. Your Ónix's server checks the signature, that it hasn't expired, that it hasn't been used and that the email is yours (`sesion_del_portal_ok`). It answers 303 to `/` with `Set-Cookie: onix_panel=...` (180 days, HttpOnly, SameSite=Lax, Secure).

5. `GET /` returns `app.html` in gzip with its ETag. The second time, the WebView sends `If-None-Match` and gets 304: it opens it from its cache.

6. Inicio asks at the same time for `/app/latidos` (fast, from SQLite), `/api/datos?dias=7` (events and heartbeats), `/api/lista` (the last recording, to the library on 8768) and `POST /app/inicio` (timers and alarms, to the bridge). Each part is drawn as it arrives; if any of them answers 401, the app reloads and asks you to log in again.

### c) You record a class on the Mac and it shows up in Grabaciones on the phone

1. Ónix on the Mac records, transcribes with its Whisper and makes the notes with Claude. The folder ends up in `~/Desktop/Ónix/Clases y juntas/<nombre>`.

2. Since the Mac isn't Windows with SSH, `nucleo/grabadora.py` calls `NG.subir_http(destino)`.

3. `subir_http()` builds in memory a tar.gz with all the files in the folder (no links or hidden files), all under `<nombre>/`.

4. `POST /api/grabaciones/subir?nombre=...` to your cloud, with `Bearer` and `Content-Type: application/gzip`, through `NS.abrir` (http only to the Tailscale IP), with up to 900 s.

5. `nube/servidor.py` checks the token and the size (up to 600 MB) and forwards it to `127.0.0.1:8766/cel/grabaciones/subir` with the same `Bearer` (300 s).

6. The cloud's bridge only accepts it with `ONIX_NUBE` and as the app (`_es_app`). `recibir_http()` checks that the package is a single folder with that name, extracts it and `BI.sincronizar()` puts it in the library.

7. On the phone, Grabaciones (Recordings) asks for `/api/lista` and it's already there. On the owner's PC it arrives later, with the SSH sync round (every 20 min).

### d) A Walkie message from your Pin to a friend's Pin

1. On your Pin you turn to the Walkie card (Ónix drew it) and click: `GET /pin/app?id=walkie`. You pick your friend and `_walkie_hablarle()` sets aside the next thing you say for them, for 60 s.

2. You hold the knob and talk: `POST /pin/voz` with PCM. The bridge sees that someone is set aside and, instead of giving it to Ónix, calls `walkie_mandar()`: anything under half a second is thrown away, the volume goes up and it's built as a 16 kHz mono WAV, up to 65 s.

3. `POST /api/walkie/mandar?para=ID` to your cloud with `Bearer` (60 s). `servidor.py` passes it to the switchboard on 127.0.0.1:8770 with your Ónix's `X-Walkie-Cuenta` and `X-Walkie-Llave`. The switchboard checks that you're friends, converts it to MP3 (PyAV, libmp3lame) and wakes up whoever is waiting.

4. Your friend's Ónix (their PC or their cloud) had `GET /api/walkie/bandeja?desde=T&espera=20` open. The response arrives at that instant.

5. `_walkie_al_dia()` puts the note in `estado.walkie.pendientes` and redraws the card. The long request of your friend's Pin (`/pin/estado`) returns with the new card.

6. Your friend clicks «Oír a...» ("Listen to..."): their Pin downloads `/pin/walkie/audio/ID.mp3?t=...`; their bridge asks their cloud for it (`/api/walkie/audio/ID.mp3`), turns up the volume, keeps it for an hour in case the connection drops and delivers it. Then `POST /api/walkie/oido`.

7. The switchboard deletes the MP3 10 min after it's heard (or at 24 h if nobody heard it). Both Ónix have to live on the same server: there's one switchboard per server.

### e) Someone asks for an invitation on onixpin.com

1. Their browser resolves onixpin.com in Cloudflare's DNS and opens HTTPS with Cloudflare. Cloudflare passes it through the tunnel that `cloudflared` already had open from the server, and `cloudflared` delivers it to `127.0.0.1:8700`.

2. `GET /` with no cookie, no query and no «OnixApp»: the portal returns `nube/web/index.html` with its CSP. The images come from `/web/<archivo>` with a one-week cache.

3. They fill in «Pedir invitación» ("Request an invitation"). The page's JavaScript does `fetch("/api/invitacion", {method: "POST"})` with the form as `application/x-www-form-urlencoded` (same address: no CORS involved).

4. The portal takes the IP from the last `X-Forwarded-For`, and checks the hidden field, the cap of 5 per hour, the name and the email. It saves the row in `solicitudes` (SQLite, `cuentas.db`) and, if it's new, sends the notice over SMTP on another thread. It answers `{"ok": true}` and the page shows that it went through.

5. On the server, `clientes.py solicitudes` lists it and `invitar <correo>` adds it to `secretos/invitados.json` and sends them an email (`--sin-correo` if you'll tell them yourself). Only an invited email can create its Ónix (`invitado()` in `crear_onix`): each new account is a Linux user and two services.

### f) You ask for a song, ask what's playing and the card shows up in the island

2. With an account connected: search in the Web API (12 s), `_mejor_pista()`, and on the computer `tocar_cancion(uri, titulo)` puts it on in the local app; if it doesn't play, Spotify Connect. It answers «Poniendo...» ("Playing..."). Without an account: the portal's search-only token gives the URI, it plays the same way in the local app and it answers «Ya suena...» ("It's playing now..."), or it sends you the link.

4. The `a_js` signal crosses over to the Qt thread and `runJavaScript` calls `window.recibir`; `tarjeta(m)` draws the cover and the three buttons.

5. You tap «siguiente» ("next"): the page sends `{tipo: "medios", que: "siguiente"}` through the QWebChannel; Python does it on another thread with the Spotify API or, if there's no account, with the media key. The next time you say «Ónix», the card clears.

## Where each secret lives

No values: what kind of key exists, who creates it, where it's stored and how it's changed. The config paths are named only in general terms; no key is printed in the logs.

| Secret | Who generates it | Where it's stored | How it's rotated |
| --- | --- | --- | --- |
| House token (`X-Onix-Token`) | The PC when the first Pin is connected (`secrets.token_urlsafe(24)`) | The PC's local config; the Pin's NVS (`onix_red`); the iPhone Atajo (Shortcut) | `nube\CAMBIAR_TOKEN.bat`: changes the PC and the firmware at the same time; then reconnect the Pin |
| The Pin's WireGuard private key | The Pin, once (X25519, hardware randomness) | The Pin's NVS (`onix_wg`); it never leaves. The cloud only has the public one | Remove the Pin (`pin_wg.py quitar` or «no era mi Pin») and connect it again |
| Each Pin's tunnel key | The cloud when it registers the Pin | The Pin's NVS; the cloud only keeps its SHA-256 | Same: remove it and connect it again with a code |
| The server's WireGuard private key | `instalar_wireguard.sh` | `/etc/wireguard`, root only | I didn't find rotation in the code |
| Cloud token (`Bearer`) | `servidor.py` the first time (or `clientes.py alta`) | On the server: `nube.json` (600). On the PC: `nube_conexion.json`, only your user. It arrives with the 6-digit code | I didn't find a command to rotate it |
| Panel password and `onix_panel` cookie | `servidor.py` or `clientes.py` | `nube.json`; the cookie is its HMAC | Changing the password closes all sessions |
| MCP connector key and widget key | `servidor.py` | `nube.json` | MCP: a button in the app (`/app/conector`). Widget: `NUEVA_CLAVE_WIDGET.bat` |
| VAPID keys (Web Push) | The cloud, the first time | `nube.json` | I didn't find rotation |
| Walkie account (id and key) | The switchboard (`/registrar`) | Each Ónix's `nube.json` | I didn't find rotation |
| Passwords, 2FA and backup codes | The portal | `cuentas.db` (root only): scrypt N=2^17; codes with a "pepper" in the server's secrets folder | The person, in Tu cuenta (Your account); old hashes get their N raised at login |
| Google (OAuth client and refresh tokens) | Google Cloud; Google at sign-in | Client: the server's secrets folder (root only). Refresh: `cuentas.db` | When the account is deleted, it's revoked at Google |
| The portal's Gmail (app password) and where notices go (`avisos_a`) | The owner, in Google | `secretos/correo.json` (root only); if it has no `avisos_a`, notices go to hola@onixpin.com | In Google, then replace the file |
| Spotify | The owner in the Spotify dashboard; Spotify when connecting | PC: `~/.onix/spotify.json` (PKCE, no secret). Portal: `secretos/spotify.json` (client id and secret, and who can connect); each customer's refresh token in `conexiones` | Disconnect from the app; the secret, in the Spotify dashboard |
| Claude (plan token or API key) | Anthropic | The PC's local config; on the cloud, its config (it arrives over SSH with `LLAVE_API_A_NUBE.bat`); customers: GAMZ's `anthropic.key` | Paste another one in the app or run the .bat again |
| Groq key | Groq | `groq.key` next to the cloud's config; customers: GAMZ's | Replace the file |
| Ónix's Gmail (IMAP), Pushover and Azure Speech | Google; Pushover; Azure | Gmail: Windows keychain (`Onix/gmail`). Pushover, Azure and the ntfy topic: local config | From the app or Ajustes |
| Syncthing | Syncthing (device keys) and Ónix (the key for its page) | Syncthing config on each computer | When pairing again |
| The PC's SSH key to the server | The owner | Their user on the PC (only the owner's PC) | Outside Ónix |
| GitHub token (the cloud) | The owner sets it from the app | `~/.git-credentials` on the cloud; it never goes back to the app | Set it again from the app |
| The iPhone's PKCE-style secret | The app, 32 random bytes per attempt | The WebView's `localStorage` until it comes back | It's used once and deleted |
| Face ID | iOS | Nothing is stored: only flags in Preferences (`onix_bloqueo`, `onix_visto`) | Doesn't apply |
