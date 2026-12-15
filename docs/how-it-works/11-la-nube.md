*[Español](../como-funciona/11-la-nube.md)*

# Ónix in the cloud

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". Since November the portal runs without root, the owner's servers listen only on their private network and the app has sessions per device.*

The server is an Oracle Cloud virtual machine with Ubuntu. Everything in Ónix runs there as systemd services that start on their own with the machine and restart if they crash (`Restart=always`, 3 to 5 s wait). The hours that count "today's stuff" are taken from the `America/Mexico_City` time zone (`_medianoche` in `nube/servidor.py`), not from the server's, so "today" starts at the same time as on your phone.

The design rule is: **no TCP port on the server is opened to the internet**. HTTP listens on 127.0.0.1 or on the cloud's Tailscale IP: since November `nube/escuchar.py` decides this, and `ONIX_ESCUCHAR=todas` goes back to the old 0.0.0.0 if something stops getting through. There are two ways in, and both end at 127.0.0.1:

- **Tailscale** (the owner's stuff: his panel, his app, the remote desktop). HTTPS is handled by Tailscale Serve with the certificate for the machine's `.ts.net` name. Only someone on his Tailscale network can reach it.

- **Cloudflare Tunnel** (the public stuff: `onixpin.com` and each customer's app at `<slug>.onixpin.com`). `cloudflared` opens the connection **from the inside out** to Cloudflare, so there is no need to open 443. Cloudflare terminates TLS at its edge: from there to the server it travels through the tunnel, and from `cloudflared` to the service it goes over http on the loopback interface.

The only thing that listens directly to the outside is UDP 51820 for the Pin's WireGuard (`nube/instalar_wireguard.sh`), because the Pin cannot run Tailscale.

## The services

| Service (systemd) | What it runs | User and folder | Listens on |
| --- | --- | --- | --- |
| `onix-nube` | `servidor.py`: the phone app, the panel, heartbeats, events, tunnel, MCP connector, downloads | `onix` (system user, no shell) in `/opt/onix-nube` | 8780 (http; the firewall only lets Tailscale in) |
| `onix` | `nube_onix.py`: your same Ónix without the island or microphone (`ONIX_NUBE=1`) | `ubuntu` in `~/onix` | bridge 8766, library 8768 |
| `onix-walkie` | `nube/walkie_hub.py`: the voice note switchboard, one per server | `ubuntu` | 127.0.0.1:8770 |
| `onix-pantalla`, `onix-escritorio`, `onix-chrome` | Xvfb `:99` at 1920x1080x24 with `-nolisten tcp`, XFCE and Chromium with the Ónix extension (`chrome_nube.sh`) | `ubuntu` | nothing to the outside |
| `onix-vnc`, `onix-novnc` | x11vnc with `-localhost` and websockify for the desktop in the browser | `ubuntu` | 5900 local only; 6080 on the Tailscale IP |
| xrdp | Windows Remote Desktop into the same XFCE | system | 3389 on the Tailscale IP |
| `onix-sincro` | Syncthing for your folders between PC and cloud (`onix-admin sincro-instalar`) | `ubuntu` | GUI on 127.0.0.1:8384 |
| `onix-portal` | `nube/portal.py`: the public page, accounts, Google and billing | the `onix-portal` user, unprivileged; it asks `nube/portal_ayudante.py`, which runs as root, to create and remove customers | 127.0.0.1:8700 |
| `cloudflared` | The Cloudflare tunnel (official package from `pkg.cloudflare.com`); reads `/etc/cloudflared/config.yml` | system | nothing: outgoing connections only |
| `onix-servidor@<slug>`, `onix-asistente@<slug>` | The same as `onix-nube` and `onix`, one pair per customer | `onix-<slug>` in `/home/onix-<slug>/onix` | 127.0.0.1:9000, 9010, 9020... |

`servidor.py` only uses the Python standard library (`ThreadingHTTPServer`, `sqlite3`, `hmac`, `gzip`). It was chosen this way so the same file runs on your PC for testing and on the server without installing anything, and so updating it is just copying a file. It runs as the `onix` user, which is not the Ónix user (`ubuntu`): if someone broke into the phone app, they would have no access to your recordings or to the Ónix config.

That "cannot" is also protected the other way around. `ubuntu` is not an administrator: it can only run `/usr/local/sbin/onix-admin` with `sudo -n` (`/etc/sudoers.d/onix-admin`). That script belongs to root and every action is fixed: `reiniciar <servicio>` (only from a list of nine), `reiniciar-luego` (with `systemd-run --on-active=2`, so Ónix has time to answer before it restarts), `panel` (copies `servidor.py`, `panel.html`, `app.html`, the widget, `mcp_onix.py` and the notices to the panel), `panel-regresar`, `actualizar`, `sincro-instalar` and `estado`. It does not take paths or commands, and it reads the files **as ubuntu** (`runuser -u ubuntu -- cat`) so a symbolic link to something owned by root cannot be copied.

## Ports: Tailscale Serve and Cloudflare Tunnel

Tailscale Serve receives https on a port of the server's `.ts.net` name and passes it over http to a local port. Tailscale gets the certificate for the machine's name (in the Tailscale console you need MagicDNS and "HTTPS Certificates" turned on; `clientes.py preparar --tailscale` checks it with `tailscale status --self --json`). Since Tailscale gives **only one name per machine** and no subdomains, each service goes on its own port with a fixed rule: **the https port is the internal one + 443**. Cloudflare, on the other hand, does give one name per service, so there everything goes on 443 and is told apart by the `Host`. `clientes.json` stores in `modo` which of the two the customers use; with `clientes.py mudar --dominio onixpin.com` they moved from Tailscale to Cloudflare. The owner's Ónix stays on Tailscale.

| Entry | Goes to | What it is |
| --- | --- | --- |
| `.ts.net`:8443 | 8780 (`onix-nube`) | The owner's panel and app. `SUBIR_A_NUBE.command` publishes it with `tailscale serve --bg --https=8443`. |
| `onixpin.com` (443) | 127.0.0.1:8700 (`onix-portal`) | The public page and the accounts portal, through the tunnel. |
| `<slug>.onixpin.com`(443) | 127.0.0.1:9000, 9010... | Each customer's app, through the tunnel. One `ingress` rule per customer; anything that does not match a name gets `http_status:404`. |
| `.ts.net`:9143, 9443, 9453... | 8700, 9000, 9010... | The same in Tailscale mode (the one before the move): portal on 8700 + 443 and each customer on its port + 443. |
| (no https) | 8780 on the Tailscale IP | The owner's computers (heartbeat, events, tunnel) and `nube_onix.py` talk to it directly over http. It is still encrypted, through Tailscale's WireGuard tunnel, and `nube_segura.abrir` refuses to send the token over http to an IP that is not a Tailscale one (100.64.0.0/10 or `fd7a:115c:a1e0::/48`) or the same machine. |

A detail that already took everything down once: `onix-admin panel` runs `tailscale serve reset` when it updates the panel, and that deletes **all** Tailscale publications. That is why `SUBIR_A_NUBE.command`, right after, puts the 8443 one back and runs `clientes.py servir`, which in Tailscale mode republishes the portal and each customer's app. In Cloudflare mode `servir` does nothing: the tunnel does not depend on `tailscale serve`.

The session cookie gets `Secure` only if the request came in over https: `servidor.py` knows this because Tailscale Serve adds `X-Forwarded-Proto: https` (or `Tailscale-Funnel-Request`, or `CF-Connecting-IP` if it comes from Cloudflare). Over plain http straight to 8780 it does not get `Secure`, because the browser would drop it.

TLS is terminated by Tailscale Serve (the owner's stuff) or by Cloudflare's edge (the public stuff). servidor.py passes what the app asks for to the bridge (`/app/*` → `/cel/*`) and the Walkie stuff to the switchboard. The portal only talks to each customer app with a signed session; they never share a database.

## What is stored and where

Each thing lives with the user that needs it and with the tightest permissions it can handle. The owner's stuff is in `/opt/onix-nube` and `~ubuntu`; what the customers share is in `/opt/onix`; each customer's stuff is in their home folder.

| Path | What it has | Permissions |
| --- | --- | --- |
| `/opt/onix-nube/nube.json` | `token` (your computers' token, it goes in `Authorization: Bearer`), `clave_panel`, `clave_widget`, `clave_mcp`, `puerto`; with the portal also `portal_url`, `portal_secreto`, `slug`, `entrar_con_clave` and `dueno_correos`. It is created on its own with keys from `secrets.token_urlsafe(18)`. | 600, locked again on every start |
| `/opt/onix-nube/nube.db` | SQLite with three tables: `eventos` (16 columns, index by time), `latidos` (one row per device: `dispositivo`, `t`, the JSON) and `compartido` (key/value that both PC and cloud read: notices already sent, `mcp_pc`, the progress of each recording as `trabajo:<id>`). | owned by the onix user |
| `/opt/onix-nube/subidas/` | The audio you upload from the app, with its `<id>.json` (name and type). It is deleted after 2 days: this is what lets you «Reintentar» ("Retry") without uploading again. | onix |
| `/opt/onix-nube/ajustes_cel.json` | The last copy of your settings that your PC answered with, to show them while the PC is off. | onix |
| `~/.onix/pendientes_pc.json`(onix's) | What you changed in the app and your PC has not picked up yet (`/api/pendientes_pc`). | onix |
| `~ubuntu/onix/` | The code and config of the cloud Ónix. Its recordings are in `~/Desktop/Ónix/Clases y juntas`. | ubuntu |
| `/opt/onix/codigo`, `venv`, `descargas` | What all customers share: the code, a single Python environment, `OnixSetup.exe` and `onix-actualizacion.zip`. | root |
| `/opt/onix/clientes.json` | The registry: domain, mode, each customer (port, host, sign-up date, `llave_gamz`, `portal_secreto`) and the `dueno` entry. | 600, root |
| `/opt/onix/cuentas.db` | The portal accounts (see "The accounts"). | 600, root |
| The server's secrets folder | The GAMZ keys, outgoing mail, Google, Apple, Spotify, Mercado Pago, the guest list and the "pepper" for the codes. They never travel through chat and are never printed. | 700, root only |
| `/etc/cloudflared/config.yml` | The tunnel: its id, the credentials file (in `/root/.cloudflared`) and the `ingress` rules (name → local port). `clientes.py` rewrites it on every sign-up, removal or move. | 600, root |
| `/home/onix-<slug>/onix/` | Everything for one customer: their `nube/nube.json`, `config.json`, `puertos.env`, `secretos.env`, recordings and databases. | home in 700 |

Heartbeats are stored with `INSERT OR REPLACE`: only the last one from each device matters. If a heartbeat is over 50,000 characters it is not cut in half (a cut JSON used to break Inicio (Home)): the fields over 4,000 are dropped and the rest is stored (`guardar_latido`). Events go in with `INSERT OR IGNORE` by their `id` (a UUID the PC sets), so sending the same batch twice does not duplicate anything; that is why the PC can retry without worry.

## The heartbeat

It is sent by `Subidor` in `nucleo/eventos.py`, a thread that lives on each computer. Every command Ónix handles is first saved in `eventos.db` with `enviado = 0`, and the same thread uploads them in batches of 200 to `POST /api/eventos`; they are marked as sent only when the cloud answers. Without internet they pile up and get uploaded later. The heartbeat goes through the same thread:

1. The thread wakes up every 10 s, or sooner if an event was recorded (`_avisar`, a `threading.Event`). The first round runs right away, so the app sees the computer as soon as Ónix starts.

2. If it is time (`siguiente_latido`), it builds the body: `dispositivo` (`pc`, `segunda` or `nube`), `equipo` (`platform.node()`), `ts_ip` and the extras: whether the Pin is nearby, its signal and the Claude usage. The extras come from another thread with a 5 s limit (`_extras`): if something with the Pin gets stuck, the heartbeat goes out without it. Before, it used to get stuck and the cloud thought the PC was off.

3. The Tailscale IP is looked up again every 10 minutes, or **every 30 s if it was not found** (Tailscale off for a while). On Windows with `tailscale ip -4`; on the Mac with `nucleo/mac.py`; otherwise, any 100.64-127.x IP on the machine.

4. `POST /api/latido` with the token, timeout 8 s. After the heartbeat, the next one is due in 15 s (since the thread wakes up every 10 s, in practice it goes out every 15 to 20 s). If it fails, the next try is in 30 s.

5. The cloud stores it and answers `{"ok": true, "ahora": ...}`. `GET /api/pc` says `en_linea` if the last `pc` heartbeat is less than 60 s old, and the same for `segunda`, with its IP, machine name and whether it has the Pin nearby.

**The stand-in (the Mac).** The Mac runs Ónix as the LaunchAgent `mx.gamz.onix` and starts the thread with `relevo=True`. Before sending a heartbeat it asks `/api/pc` (`_me_toca`): if nobody has sent a heartbeat as `pc` in 45 s, it is its turn and it sends heartbeats as `pc` with `"relevo": true` (the app shows «Mac atendiendo» ("Mac answering"), not «PC en línea» ("PC online")). If the last `pc` heartbeat was its own (with 2 s of tolerance), it keeps going. If it came from another computer, it steps aside and sends heartbeats as `segunda` every 15 s, so the app sees it and you can pick its screen. The time of its last heartbeat is saved in `~/.onix/relevo.json`: before, when Ónix restarted, the Mac did not recognize its own heartbeat and took about 45 s to start answering again.

**Who answers.** `nube_onix.py` asks `/api/pc` at `http://127.0.0.1:8780` (it caches it for 5 s) and only serves the app and the Pin if your PC is not online. If it cannot ask, **it assumes your PC is on**: it is better not to answer for a moment than to answer you twice. Whatever needs your PC (the `SOLO_PC` list: opening apps, volume, screenshot, WhatsApp with files, Claude Code, etc.) is written down, and when you turn the PC on it asks you whether to do it (`nucleo/sincro.py`).

**If the cloud goes down.** If the cloud does not answer for 15 minutes in a row (`AVISAR_TRAS`) and the PC does have internet (it opens a socket to port 443 of Cloudflare's or Google's public DNS), you get a notice in the app once; when it comes back, another one with how many minutes it was out. Checking internet first keeps it from warning you about the cloud when what went down was your Wi-Fi.

## How it understands your voice and how it thinks over there

The server has no graphics card, so `transcribir_sin_oido` (`nucleo/voz.py`) sends the audio to Groq: it builds a WAV in memory (mono, 16-bit PCM, 16 kHz, `TASA = 16000`) and uploads it as `multipart/form-data` to `/openai/v1/audio/transcriptions` with `whisper-large-v3-turbo`, `language=es` and `temperature=0`, timeout 15 s. The key comes from `GROQ_API_KEY` (customers get it in their `secretos.env`) or from `groq.key`. If Groq fails, it falls back to local Whisper on CPU with `beam_size=1`: slower, but it never stops hearing.

Claude runs the same as on your PC, with two differences. In the cloud, `Bash`, `BashOutput`, `KillShell` and `WebFetch` are taken away from it (`disallowed_tools` in `nucleo/jarvis.py`): there is no human watching the terminal there, and the server has other customers' stuff. It browses with the Chromium on the cloud desktop, with your saved sessions; if a page asks you to sign in, solve a captcha or pay, it sends you the link to the desktop (port 6080, only through Tailscale) so you do it yourself.

## Recordings that arrive over HTTP

There are two ways for a recording to show up in the app. The owner's PC (Windows with an SSH key to the server, `nube_por_ssh()`) syncs folders over SSH (`nube_grabaciones.sincronizar`). The Mac and customers' PCs do not have that key, and they are not going to get it: with SSH you can do anything. They upload each recording, already processed, over HTTPS with the same token as the heartbeat.

1. `nucleo/grabadora.py` finishes a recording (transcript, notes, Word). If it came from a job in the app and you are on Windows with SSH, it calls `sincronizar`; if not, `subir_http(destino)`. If it did not come from the app, on Windows with SSH it only wakes up the sync (`NG.ya()`), and on everything else it uploads in a separate thread.

2. `subir_http` (`nucleo/nube_grabaciones.py`) packs the whole folder into a `tar.gz` in memory, with the folder as the root and without hidden files or symbolic links.

3. `POST /api/grabaciones/subir?nombre=<carpeta>` with `Authorization: Bearer <token>` and `Content-Type: application/gzip`, timeout 900 s, through `nube_segura.abrir`.

4. `servidor.py` checks the token (compared with `hmac.compare_digest`), rejects anything over 600 MB with 413 and forwards it to the bridge's `/cel/grabaciones/subir`, with the name cut to 200 characters and a 300 s wait.

5. In `nucleo/pin.py` that route only exists with `ONIX_NUBE` and if the request carries the cloud token (`_es_app`); on your PC it answers 403. It calls `recibir_http`.

6. `recibir_http` does not accept names that start with a dot or an underscore, checks that **every** member of the tar lives inside that folder, and `_extraer_seguro` checks again that no resolved path goes outside the root and that there are no links. That way a hand-made package cannot write outside `Clases y juntas`.

7. `biblioteca.sincronizar()` indexes it and it shows up in Grabaciones (Recordings).

Recordings you upload **from the app** go the other way: `POST /app/grabacion` saves the audio in `subidas/<id>` (12 hex characters, `secrets.token_hex(6)`), answers right away with the id, and in a thread passes it to the bridge (`/cel/grabacion`, 600 s). The progress lives in `compartido` as `trabajo:<id>` (stage and percentage), written by whoever processes it. The app asks for it at `/app/trabajos` (the ones from the last 12 h). If one has gone 20 minutes without moving and has not finished, it is marked with the error «Se atoró» ("It got stuck"); it can be retried while the audio is still in `subidas/`.

## How it serves the app without making it heavy

`app.html` weighs about 885 KB (884,667 bytes in the current version). `_pagina` reads it once, computes its ETag (the first 24 characters of the SHA-256) and keeps a gzip level 6 copy; it only reads it again if its `mtime` changes. When you open the app, the phone sends `If-None-Match` and if it did not change it gets an empty 304 and opens it from its cache. It goes with `Cache-Control: no-cache` (keep it, but always ask) instead of `no-store`, which downloaded the whole thing on every open.

JSON responses over 1,400 bytes go in gzip level 5 if the phone accepts it. If a value comes with `NaN` or infinity (it happened with a heartbeat), it is replaced with `null` (`_sin_nan`): Python's JSON lets it through but the iPhone cannot read it, and Inicio would not load. Every request that takes more than 2 s goes into the log with its path (except the ones that wait on purpose: the command, the Walkie inbox and the tunnel).
