*[Español](../como-funciona/05-onix-en-la-mac.md)*

# Ónix on the Mac

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". The «segunda» ("second") and «relevo» ("stand-in") rule in this chapter is today the default rule in `nucleo/compus.py`, which allows more than two computers: see "How it all fits together".*

The Mac runs the same `app.py` with the same `nucleo/`; there is no separate version. What the system APIs do on Windows, on the Mac is done by `nucleo/mac.py` (577 lines) with what macOS already comes with: `osascript`, `open`, `pmset`, `pbcopy`/`pbpaste`, `screencapture`, `afplay`, `say`, `ioreg`, `defaults` and `ifconfig`, plus AppKit through PyObjC for the window. Each function returns something useful, or None/False if macOS did not allow it, and writes it to the log (`osa()` runs `osascript -e` with a 10 s limit and returns None if the exit code is not 0).

| mac.py function | What it does and with what |
| --- | --- |
| `nivel`, `fijar`, `cambiar`, `silenciar` | The volume with `get volume settings` / `set volume output volume`. If the output has no volume control in macOS (monitor speakers over HDMI), it moves the `sound volume` of Spotify or Music: that way the Pin's knob still works |
| `medios`, `que_suena`, `sonando_ahora` | Play/pause, next and previous through AppleScript to Spotify or Music (whichever is open). `sonando_ahora` reads the state, title, artist and, in Spotify, `artwork url` (only if it is `https://`): the Pin's music card shows up on the Mac without connecting the account |
| `apps_instaladas`, `buscar_app`, `abrir_app`, `cerrar_app` | Goes through `/Applications`, `/System/Applications`, their `Utilities` and `~/Applications` (5 min cache), with Spanish names for Apple's apps; it searches by exact name, whole word, prefix or a typo (`difflib` ≥ 0.82). Closing is `quit` through AppleScript and it never closes Finder or Ónix |
| `teclear`, `combinacion` | System Events: `keystroke` and `key code`. The «Ctrl» of a Windows shortcut is translated to Cmd. Using the computer no longer goes through here: it goes through CoreGraphics (below) |
| `ventana_de_trabajo`, `primera_ventana_tuya`, `activar_app`, `onix_al_frente` | Since 5.71, for using the computer: the window of another app you have in front (Quartz, `CGWindowListCopyWindowInfo`, without the island, the menu bar or the Dock), bringing an app to the front (`NSRunningApplication`, with `open -b` as a fallback) and knowing whether Ónix ended up in front because you clicked the island |
| `navegador_predeterminado` | Reads `LSHandlers` with `defaults read` to know which app opens `https` |
| `ip_tailscale` | `tailscale ip -4` from the .app, from Homebrew in `/opt/homebrew/bin` or in `/usr/local/bin`; if not, `ifconfig` looking for an `inet 100.x` with the second octet between 64 and 127 (the 100.64.0.0/10 range) |
| `segundos_inactivo`, `bloquear`, `suspender`, `apagar` | `HIDIdleTime` from `ioreg` (nanoseconds); Ctrl+Cmd+Q or `pmset displaysleepnow`; `pmset sleepnow` 1 s later; `shut down` or `restart` from System Events |
| `captura`, `decir`, `reproducir` | `screencapture -x` (and `-m` for only the main screen) to a temporary PNG that gets deleted; `say` with Paulina, Juan, Mónica or Jorge if they exist; `afplay` |
| `tomar_candado`, `sin_icono_en_el_dock`, `isla_en_todos_los_escritorios` | `flock` on `~/.onix/onix.lock`; `Accessory` policy; the island window with `CanJoinAllSpaces \| FullScreenAuxiliary`, level `NSStatusWindowLevel`, not hiding when you switch apps, `setOpaque_(False)`, `clearColor` background and no shadow |

## Using the computer on the Mac (5.70 to 5.73)

`usar_compu` (`nucleo/computadora.py`) is Claude's computer use: the `claude-sonnet-5-5` model with the `computer_toolset_20260801` tool asks for an action (a screenshot, a click, typing, a key, scroll, zoom), Ónix does it with the real mouse and keyboard and sends back the new screenshot, until it is done. It already worked on Windows; since November 27 the Mac does the same. It is what the KiCad demo does.

| Piece | On the Mac |
| --- | --- |
| Keys and shortcuts | `control_pc.teclas_mac()` with CoreGraphics (`CGEventCreateKeyboardEvent` and the modifier flags), the same as the mouse. «cmd» is Command and «ctrl» is Control, with no translating from Windows. Only punctuation marks go through System Events, which knows where they are on your keyboard (`_mac_puntuacion`). Before, everything went through `osascript`: about 200 ms per key and, without the Automation permission, it failed without saying anything |
| Mouse | Click with modifiers (shift+click, cmd+click), middle click, pressing and releasing the button to drag (`boton_mac`) and sideways scroll (`rueda_lado_mac`) |
| The screenshot | `pantalla._captura_mac()` takes the screen where your front window is (`mac.ventana_de_trabajo()` and `pantalla.monitor_de_caja()`) as a reduced JPEG (`control_pc._foto_mac`, with `screencapture -t jpg`); if there is no window, the main screen. Zoom uses that same screen at full resolution. The coordinates Claude asks for are pixels of the screenshot and get converted to points on the real screen, Retina included |
| The island in the way | If you clicked the island or Permitir (Allow), Ónix ends up in front (`mac.onix_al_frente()`). Before typing or pasting, `pantalla.volver_a_tu_ventana()` goes back to your app (`mac.activar_app()`), and `pegar_texto` pastes with cmd+V and gives you your clipboard back |
| Permissions | Screen Recording to see (`CGPreflightScreenCaptureAccess`) and Accessibility to move the mouse and type (`AXIsProcessTrusted`). If one is missing, it says so before starting (`_permisos_listos`) |
| How long it can go | 150 steps (`MAX_PASOS`; `pasos_compu` in config.json, from 10 to 400). Only the last 3 screenshots travel in full (`_recortar_imagenes`) and the older part goes in the API cache (`_marcar_cache`): each step pays full price only for what is new |

## How it gets installed: INSTALAR_MAC.command

A bash script (double-click or `bash INSTALAR_MAC.command`) with `set -e`. You can run it as many times as you want: whatever is already there, it leaves alone. Before that you have to send the PC's `config.json` and `contactos.json` to the Mac over Tailscale; they land in Downloads.

1. **Python 3.12 from Homebrew.** It looks for it in `/opt/homebrew/bin` (Apple Silicon), `/usr/local/bin` (Intel) or in the PATH. If it is not there, `brew install python@3.12 portaudio ffmpeg`; without Homebrew it stops and tells you to install it. PortAudio is what `sounddevice` uses for the microphone, and ffmpeg decodes the audio.

2. **The environment** `.venv` and the libraries from `requirements.txt` with two changes made with `grep` and `sed` on a temporary file: without `piper-tts` (it is tried separately and, if it fails, with no internet the Mac's own voice speaks) and with `vosk>=0.3.42`, because 0.3.45 only ships wheels for Windows and Linux. `pyobjc-framework-Cocoa` is added to talk to AppKit.

3. **The Spanish Vosk model** (`vosk-model-small-es-0.42`, about 40 MB) to `modelos/vosk-es`, only once.

4. `preparar_mac.py` moves `config.json`, `contactos.json` and `nube_conexion.json` from `~/Downloads` to the Ónix folder, only if they are not already there. Before moving them it checks that they are valid JSON without printing them (your keys are in there) and leaves them with `600` permissions (only your user). Without `nube_conexion.json` the Mac cannot be the stand-in: the app only works with the PC on.

5. `preparar.py` downloads the Whisper model the first time.

6. `instalar_hooks.py` puts the Claude Code hooks in `~/.claude/settings.json`, same as on Windows.

7. **The LaunchAgent**: it writes `~/Library/LaunchAgents/mx.gamz.onix.plist` and loads it with `launchctl bootout` (in case there was an old one) and `launchctl bootstrap gui/<uid>`.

## The mx.gamz.onix LaunchAgent

launchd is the macOS system that starts and watches processes. A LaunchAgent runs inside your session (with access to the screen, the microphone and your user), unlike a LaunchDaemon, which runs as root and with no screen. Ónix needs the island, so it has to be an Agent. On the Mac, launchd does what Onix.exe and `vigilante.py` do together on Windows (`vigilante.lanzar()` does nothing outside Windows).

| plist key | Value | Why |
| --- | --- | --- |
| `ProgramArguments` | `.venv/bin/python app.py --inicio` | The environment's Python, without opening the menu (like the Windows startup launch) |
| `WorkingDirectory` | The Ónix folder | `rutas.DATOS` is that folder: config.json and onix.log live there |
| `RunAtLoad` | true | Starts when you log in and when it is loaded with bootstrap |
| `KeepAlive` | `SuccessfulExit = false` | Reopens it only if it exited with a code other than 0. Exiting with 0 (Salir, "Quit", in the menu) leaves it closed |
| `ThrottleInterval` | 20 | launchd does not relaunch it more often than every 20 s: an error at startup does not turn into a loop that eats the CPU |
| `ProcessType` | Interactive | Tells macOS it is an app you interact with: it does not slow it down to save energy |
| `EnvironmentVariables` PATH | Homebrew first | launchd gives a minimal PATH; without this it does not find ffmpeg |
| `StandardOutPath`, `StandardErrorPath` | `~/.onix/onix-mac.out` | Whatever crashes before onix.log exists (an import that fails) ends up there |

Restarting: `REINICIAR_MAC.command` checks with `launchctl print gui/<uid>/mx.gamz.onix` that it is loaded and does `launchctl kickstart -k`, which kills the instance and starts it again. From the app or by voice, `reiniciar_app()` detects that it is running under launchd (`XPC_SERVICE_NAME == "mx.gamz.onix"`) and does not open another Ónix: it just exits with code 75 and launchd brings it back up. Before, it opened the new one itself, launchd killed both when the old one closed and, since it exited with 0, it did not bring anything back (October 19: «lo reinicio y ya no sale», "I restart it and it doesn't come back").

Logs: `onix.log` in the Ónix folder (the same as on Windows) and `~/.onix/onix-mac.out` for the raw output of the process. On the Mac, the island's JavaScript errors also go to onix.log, even the info-level ones, because that is where the island not loading got debugged.

## What runs and what does not on macOS

| Piece | Windows | Mac |
| --- | --- | --- |
| A single Ónix | A named mutex | `flock(LOCK_EX \| LOCK_NB)` on `~/.onix/onix.lock`; it is released by itself if the process dies |
| The island | `WindowStaysOnTopHint` + `_mantener_arriba` every 1.5 s | Level `NSStatusWindowLevel`, on all desktops and on top of full-screen apps (`CanJoinAllSpaces \| FullScreenAuxiliary`), `setHidesOnDeactivate_(False)` (a Qt Tool window hid itself when you switched apps), non-opaque window with no shadow, a buffer with an alpha channel and the `Accessory` policy: no icon in the Dock |
| The channel with the page | `qwebchannel.js` injected | Same: with newer PySide6 the Qt one did not load and the island did not open |
| Hearing «Ónix» | Vosk + WebRTC VAD | Same (Vosk 0.3.42 or newer, not 0.3.45) |
| Whisper | `large-v3-turbo` on CUDA, float16 | `small` on CPU, int8, with all cores: there is no CUDA and `hay_gpu()` returns False |
| The voice | Azure or Edge (`tts.py`); with no internet, SAPI; plays with MCI | Azure or Edge; with no internet, `say` (Paulina, Juan, Mónica or Jorge); plays with `afplay`, and gets cut off by killing the process |
| Recording a live class | Mic + whatever is playing (WASAPI loopback) | No: `grabar()` answers «Eso es en tu PC» ("That's on your PC"). macOS does not come with a loopback output like WASAPI. It does process recordings from the Pin and the app |
| Global shortcuts | `keyboard`: the listen one, Ctrl+Alt+O, Ctrl+Alt+M | Yes since 4.44: talk, Ctrl+Option+O and Ctrl+Option+M with `NSEvent.addGlobalMonitorForEventsMatchingMask`, registered on the main thread (it asks for Input Monitoring and Accessibility) |
| Hours per project, notifications, automatic MCP connector | Yes | No (all three check `sys.platform == "win32"`) |
| How long since you last touched the computer | `GetLastInputInfo` | `ioreg -c IOHIDSystem`, `HIDIdleTime` in nanoseconds |
| Screenshots and typing | Windows APIs | `screencapture`; for using the computer, the screen of the front window as JPEG (5.71) and keys with CoreGraphics (5.70). The rest of the typing (`teclear`, `combinacion`) still goes through `osascript` and System Events |
| Playing a song without the Spotify account | Opens the URI and checks with the system media controls (SMTC) that it is playing | AppleScript `play track` to the Spotify app |
| Pin bridge | Whenever the Pin is active; it carries the WireGuard tunnel | Only if config.json has the Pin active with its token; it never touches the tunnel |
| Heartbeat | «pc»; warns if the cloud has been down for 15 min; weekly GitHub notice | Stand-in: «segunda» or «pc» with `relevo: true`; none of those notices |
| Recordings to the cloud | SSH, both ways, every 20 min | HTTP, one way, one at a time (`subir_http`) |
| Watchdog | Onix.exe + `vigilante.py` | launchd, which only reopens it if it closes with an error; since 5.68 also `vigilante.py`, which brings it back with `launchctl kickstart` if it freezes |

**macOS permissions.** The first time, the Mac asks for the Microphone (to hear you). In System Settings › Privacy & Security you have to give Python **Accessibility** (typing, shortcuts, locking with Ctrl+Cmd+Q) and **Screen Recording** (the screenshots Claude sees). **Automation** is asked for by itself when it controls Spotify, Music or Terminal. Without Accessibility, `bloquear()` falls back to `pmset displaysleepnow`: it turns off the screen, which locks if you require a password on wake.

## «Segunda» and «relevo»

`SEGUNDA_COMPU = bool(CFG.get("segunda_compu", sys.platform == "darwin"))`: a Mac is «segunda» ("second") unless its config.json says `"segunda_compu": false`. Being second changes two things in `iniciar_servicios()`: the Pin only runs if it already has a token (the Mac never makes one up), and the heartbeat starts with `eventos.arrancar(..., relevo=True)`.

The stand-in logic lives in `Subidor._me_toca()`. Each time it is time for a heartbeat, the Mac asks for `GET /api/pc` (5 s limit):

1. If nobody has sent a heartbeat as «pc» (`hace` is None) or the last one was more than 45 s ago, **it is its turn**: it sends `{"dispositivo": "pc", "relevo": true, "ts_ip": ..., "equipo": ...}`. The app sees `relevo` and shows «Mac atendiendo» ("Mac answering") instead of «PC en línea» ("PC online") (`pantallas.jsx`).

2. If there was a «pc» heartbeat in the last 45 s, it checks whether it was its own: it is its turn only if that last heartbeat is not more than 2 s newer than the one it sent (`ultimo <= self._mi_latido + 2`).

3. If it is not its turn, it sends its heartbeat as `"segunda"` with its Tailscale IP, so the app shows it in App › Tu PC (Your PC) and knows whether the Pin is talking to it.

4. If `/api/pc` does not answer, it stays as it was (`self._atiendo`): without knowing, it does not switch roles.

**Why 45 s:** the cloud considers a computer off after 60 s. With 45, the Mac steps in before the cloud sees the gap, and the app does not go through a stretch of «no hay nadie» ("nobody is there"). **Why** `~/.onix/relevo.json` **is saved:** when Ónix restarted on the Mac, the last «pc» heartbeat the cloud had was from the same Mac; without remembering when it sent it, the Mac mistook it for the PC's and took about 45 s to start answering again. **When the PC comes back** it sends heartbeats as «pc»; the Mac sees a heartbeat newer than its own and steps aside on the next round (15 to 20 s). The PC never gives way, because it has no stand-in mode.

## The Tailscale IP every 30 s

The cloud reaches the computer that is answering through the Tailscale IP that comes in its heartbeat (`ts_ip`). The Mac gets it with `mac.ip_tailscale()`: first `tailscale ip -4` (from the Tailscale app or from Homebrew) and, if not, it looks in `ifconfig` for a `100.x` inside 100.64.0.0/10. If it finds it, it checks again every 10 min; **if it did not find it, every 30 s**. Before it was always 10 min: if Ónix started before Tailscale (that happens at login), the Mac sent heartbeats with no IP for ten minutes and the cloud answered «No le llego a tu compu. Revisa que esté prendida y con Tailscale.» ("I can't reach your computer. Check that it's on and has Tailscale.") (`PuentePin.en_la_pc`). Now the log shows «Relevo: mi IP de Tailscale es...» ("Stand-in: my Tailscale IP is..."). Careful: the 30 s apply when the Mac sends heartbeats as «pc». While it sends them as «segunda», `Subidor.run` refreshes the IP every 10 min whether it found it or not; as soon as it becomes the stand-in, it looks for it again on the first round if it did not have it.

On the cloud side, `_pc_por_tailscale()` throws out any `ts_ip` that is not a Tailscale one (it never sends the token to another network) and before using it tries `socket.create_connection((ip, 8766), timeout=2)`: if the firewall blocks it, the connection would hang and the iPhone would get tired of waiting.

## How the PC and the Mac share without fighting

| Resource | Who | Why this way |
| --- | --- | --- |
| Sending heartbeats as «pc» | One at a time | The stand-in logic above |
| The Pin's WireGuard tunnel | Only the PC | `_bucle_nube_pc` and registering keys in the cloud do not run if `self.segunda` |
| Pin bridge (:8766) | Both, with the same token | The Pin talks to whichever one answers; if your PC does not answer, it looks on the Wi-Fi and finds the Mac |
| Recordings | PC: syncs both ways. Mac: only uploads its own | A single owner of the sync; the Mac cannot delete or overwrite anything |
| The Walkie in the island | The computer you touched in the last 10 min | `walkie_pc.py`: with both on, it does not ring twice |
| Cloud-down and GitHub notices | Only the PC | Otherwise they would arrive twice |
| Updating | Each one separately | App › Ajustes › Tu PC › Actualizar (Settings › Your PC › Update) sends `compu: "segunda"` for the Mac |

## A recording from the Mac reaches Grabaciones

When the Mac is answering, it is the one that processes the Pin's recordings and the ones you upload from the app (Whisper, notes with Haiku, Word). The folder stays on the Mac in `~/Desktop/Ónix/Clases y juntas/<nombre>`, but the app reads Grabaciones (Recordings) from the cloud. This is how it gets there:

**From the folder on the Mac to Grabaciones in the app**

1. Recorder: on the Mac, notes and Word
2. subir_http: tar.gz in memory, with Bearer and a 900 s limit
3. servidor.py: `/api/grabaciones/subir`, up to 600 MB
4. pin.py: `/cel/grabaciones/subir` on the same machine
5. recibir_http: checks and extracts without leaving its folder
6. List: `biblioteca.sincronizar()`

*All over HTTP: the Mac does not use SSH. The server forwards to the bridge of the cloud's Ónix, which is the one that writes to disk.*

1. `Grabadora._procesar_adentro` finishes and decides: `if sys.platform == "win32" and EV.nube_por_ssh()` → `sincronizar()`; otherwise, `subir_http(destino)`. The `win32` is needed: `nube_por_ssh()` says yes when the cloud uses port 8780 (the owner's), and the Mac talks to that same cloud. If the recording came from the app (it has `trabajo`), it is uploaded on the same thread in the «guardando» ("saving") stage (96 %), so the app's bar only says «listo» ("done") when it is already in the cloud. If it came from the Pin, it is uploaded on a separate thread after the Word file is sent to you in the app.

2. `nube_grabaciones.subir_http(carpeta, espera=900)` gets `(url, token)` from `eventos.destino()` (or from config.json if it runs on its own). It builds a tar.gz in memory (`io.BytesIO`, `tarfile` mode `w:gz`) with the files in order, without symbolic links or files that start with a dot, all under `<nombre>/`. It does `POST {url}/api/grabaciones/subir?nombre=<nombre>` with `Authorization: Bearer <token>` and `Content-Type: application/gzip`, through `nube_segura.abrir` and with a 900 s limit.

3. `servidor.py` checks the token with `hmac.compare_digest` (constant time), requires a `Content-Length` between 1 and 600,000,000 (otherwise 413), reads the body and forwards it with `_reenviar()` to that Ónix's bridge (`PUENTE`, 127.0.0.1:8766 or the customer's port) at `/cel/grabaciones/subir?nombre=` (cut to 200 letters), with `Authorization: Bearer` and the cloud token, 300 s limit.

4. **The bridge in** `pin.py` (running in `nube_onix.py`) only accepts it if `ONIX_NUBE` is set and the request has the cloud token (`_es_app`); otherwise, 403. It comes from 127.0.0.1, which counts as trusted. The bridge cuts off any body bigger than 16000 × 2 × 4 × 3600 + 1024 bytes (about 461 MB, the limit meant for 4 h of audio): that is the real limit, not the server's 600 MB.

5. `recibir_http(paquete, nombre)` uses `os.path.basename` of the name and rejects names that start with `.` or `_`. It writes the package to a `TemporaryDirectory`, checks that ALL the members live inside `<nombre>/` and then `_extraer_seguro()` checks each one again: its resolved path must stay inside the recordings folder and it cannot be a symbolic or hard link. A single odd member and nothing gets written: «paquete raro» ("weird package"), 400. This closes the classic tar attack (`../../` or a link that points outside).

6. `biblioteca.sincronizar()` adds it to the index (SQLite FTS5) and it shows up in Grabaciones right away. It answers `{"ok": true}` and the Mac logs «Grabación a la nube: <nombre> subida (N KB)» ("Recording to the cloud: <nombre> uploaded (N KB)").

If one did not go out, you upload it by hand from the Ónix folder on the Mac: `.venv/bin/python -m nucleo.nube_grabaciones "2026-10-23"` uploads all the ones that start like that (with no argument, today's).

## Why HTTP and not ssh or rsync?

- **No need to give the Mac another key.** `sincronizar()` uses `ssh` and `scp` with `BatchMode=yes` against the server's user, with the key that lives on the PC. Over HTTP the Mac uses the same token and the same `nube_segura` it already uses for its heartbeat: nothing new to store or revoke.

- **A single owner of the sync.** `sincronizar()` goes both ways: it uploads, downloads, sends deletions to the trash on the other side, matches voices and templates, and the newest version wins. With two computers doing that at the same time there would be two "owners" fighting. The Mac only needs to push a finished recording, and that cannot delete or overwrite anything.

- `nube_grabaciones.py` **is made for Windows** in that part: `SHGetFolderPathW` for the Desktop (it respects OneDrive), `CREATE_NO_WINDOW`, and `arrancar()` exits if it is not `win32`.

- **All or nothing.** A POST with the full package is checked whole before the first file is written. With rsync the app could see a half-copied folder while it is being copied.

- **It is the same path the customers' PCs use,** which by design do not get into their cloud over SSH: they only have their token and speak HTTP.
