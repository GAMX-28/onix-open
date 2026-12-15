*[Español](../como-funciona/03-onix-en-la-pc.md)*

# Ónix on the PC: startup

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

Everything starts in `app.py` (7,103 lines, `VERSION = "5.77"`). It is a desktop app made with PySide6 (Qt for Python): a borderless window that floats above everything, the "island" or "gomita" (the gomita is the little jelly blob in the island), and inside it a web page (`ui/index.html`, 2,446 lines) that draws the slime, the text, the cards and the buttons.

## Onix.exe, the launcher (lanzador/onix.c)

On Windows, what opens is not `pythonw.exe` directly but `Onix.exe`, 248 lines of C compiled with `lanzador/construir.sh`. It exists for two reasons: so the taskbar and Task Manager say "Ónix" with its icon and not "Python", and so a click on the icon responds instantly even if Ónix is already open.

1. **Is it already open?** `OpenMutexW` looks for the named mutex that Ónix creates when it opens. If it exists and this is not a Windows startup launch (`--inicio`), it does `SetEvent("Onix_mostrar_menu")` so the open Ónix shows its settings, and it exits. It does not load Python, which is why it is instant.

2. **It splits into two processes.** The first one sets `ONIX_T0` (the time of the click, to measure startup) and `ONIX_HIJO=1`, and creates a child with empty console handles (`STARTF_USESTDHANDLES`): a .bat that opened it with its output going to a file kept that file locked, and the next update would no longer start.

3. **The child loads Python inside its own process:** it reads `.venv\pyvenv.cfg`, does `LoadLibraryExW` on `python3XY.dll` and calls `Py_Main` with `app.py`, setting `__PYVENV_LAUNCHER__` so it uses the libraries in `.venv`. If something is not where it should be, it falls back to the usual startup with `pythonw.exe app.py`.

4. **The parent stays as a watchdog.** It waits for the child with `WaitForSingleObject`. Exit code 0: you closed it or it restarted by itself, so the parent leaves. Any other code: it waits 4 s and opens it again with `--reiniciar` and `ONIX_REVIVIDO=1`. If it crashes 3 times in a row, each in under 30 s, it gives up so it does not get into a loop.

## What app.py does, in order

1. **Before loading Qt**, at module level: `_tomar_candado()` creates the mutex (error 183 = it already exists). With `--reiniciar` it retries 24 times every 0.25 s (about 6 s), waiting for the previous one to release the lock. If it does not get it, `_pedir_menu_al_abierto()` sends the event (or, to an old Ónix, a POST to 8765) and exits with 0. On the Mac the lock is `mac.tomar_candado()` with the same 24 × 0.25 s.

2. `_migrar_config()` moves config.json up to `config_version` 10, removing old default values, and `CFG` ends up as `config.defaults.json` with `config.json` on top.

3. The log: `RotatingFileHandler` on `onix.log`, 2 MB per file and 2 backups, so it never goes over about 6 MB.

4. `main()` creates the `QApplication` (which does not quit when the last window closes), the `Cerebro`, the thread that waits for the menu event (`_escuchar_menu`) and a 10 s `QTimer` that writes `~/.onix/latido_pc.json` (`vigilante.latido`). That heartbeat runs on the Qt thread on purpose: if the island freezes, the heartbeat stops and the watchdog notices. On the Mac, before creating the `QApplication`, it asks for a buffer with an alpha channel (`QQuickWindow.setDefaultAlphaBuffer(True)`, `setAlphaBufferSize(8)`): without it, the semi-transparent edges of the island got mixed with black.

5. `vigilante.lanzar()` opens a separate process that checks every 15 s: if the heartbeat has been stopped for 180 s, or the heartbeat to the cloud has been stuck for 300 s while Ónix is alive, it closes and reopens Ónix with REINICIAR.bat; if Ónix disappears and nobody reopens it within 90 s, it opens it itself. It gives 120 s of grace when the PC wakes up, and at most 3 restarts per hour.

6. **It opens the hooks port** (`ServidorHooks` on `127.0.0.1:8765`) with the 60 × 0.5 s wait explained below.

7. A thread fixes the shortcuts and refreshes the list of apps; `Escritorio\Ónix` (Desktop\Ónix) is created; if you opened it yourself from the icon, the Ajustes (Settings) window shows up before the island (the island takes longer because it loads Chromium).

8. The `Isla` is shown. On the Mac also: no icon in the Dock, and on all desktops (chapter [Ónix on the Mac](05-onix-en-la-mac.md)).

9. `Cerebro.iniciar_servicios()` starts on another thread, so the window shows up without waiting: Jarvis (and 15 s after it is ready, the quick editor for correcting and translating), the ear and the voice, the Pin bridge, the heartbeat to the cloud and the keyboard shortcut.

10. When the page sends `{"tipo": "listo"}`, `al_arrancar()` sends the appearance and turns on the loops in the table below. If the page does not connect to Python within 25 s (`_arranque_de_respaldo`), it starts all of that anyway: before, the alarms and whatever came from the app stayed waiting for an island that never loaded.

11. After 30 s it builds the Ajustes window hidden (only with the island closed; if it is open, it retries every 8 s), and after 40 s it calls `gc.freeze()`: the objects loaded at startup are left out of the garbage collector passes, which used to freeze the window for about 140 ms every so often.

## The port wait: 60 × 0.5 s

`main()` tries to open `ThreadingHTTPServer(("127.0.0.1", 8765))` up to 60 times with 0.5 s between tries: up to 30 s. The comment in the code says why: on a restart, the previous Ónix can take a while to close (Whisper releasing memory, threads finishing) and meanwhile the port is still taken. Before, it did not wait: one single try and, if it failed, it gave up.

On the Mac that was serious. The LaunchAgent brings Ónix back up as soon as it exits with a code other than 0, and a restart requested from the app exits with 75. The new Ónix starts right away, found the port taken, wrote «Puerto ocupado; otro Ónix debe estar abierto» ("Port busy; another Ónix must be open") and exited with 0. With 0, launchd understands that it ended fine and does not open it again (`KeepAlive` with `SuccessfulExit = false`): Ónix stayed off until you logged in again. With the wait, the new one holds on until the old one releases the port.

On the Mac there is also a TCP reason. `BaseHTTPRequestHandler` closes each connection after answering, so the one that closes first is Ónix, and every connection it handled (Claude Code hooks and status bar) stays in TIME_WAIT on Ónix's side for about 30 s after it closed. Without `SO_REUSEADDR`, macOS and Linux do not allow a `bind` to that port while any connection is still in TIME_WAIT, even if the old process is already dead: the new Ónix used up its 30 s, gave up, and you were left with a "Python" in the Dock and no island.

That is why today `allow_reuse_address = sys.platform != "win32"`: the option is on on the Mac and on Linux and off on Windows. On macOS and Linux `SO_REUSEADDR` only allows reusing the port with old connections in TIME_WAIT; it does not let two sockets listen at the same time on the same address and port (that would be `SO_REUSEPORT`, which is not used), so it still works to tell whether another Ónix is already running. On Windows the same option does let a second process open the port on top of the first one, which is why it is off there. If after 60 tries it is still taken, it logs it and exits with `os._exit(0)`: without that, the process stayed alive because of its threads and on the Mac a "Python" stayed in the Dock.

**An Ónix stuck while closing (Mac only, launchd startup).** On try 13 (about 6 s), if the startup has `--inicio`, `_quitar_onix_trabado(8765)` asks who is listening with `lsof -nP -t -iTCP:8765 -sTCP:LISTEN`, checks with `ps -o command=` that the command line has `app.py` or "onix" in it (if it is another program, it does not touch it), sends it `SIGTERM`, checks 10 times every 0.3 s with `os.kill(pid, 0)` and, if it is still alive after 3 s, `SIGKILL`. The limitation: it identifies the process by its command line and not by the PID saved in `~/.onix/onix.lock`; some other program with "onix" in its path that was listening on 8765 would also get closed.

## Threads, timers and queues

Ónix is a single process with many `daemon` threads (they die with it) and one rule: anything that touches the window runs on the Qt thread, and from other threads it is requested with signals (`Signal`) that Qt delivers on its own thread. That is why closing Ónix from another thread uses `puente.pedir_salir`: `QApplication.quit()` called from outside got stuck (on October 16, frozen for 3 minutes), and if it has not closed within 4 s, `os._exit`.

| Thread or timer | How often | What it does |
| --- | --- | --- |
| `Isla._cursor` (QTimer) | 30 ms | Tells the page where the mouse is (only if it moved), so the gomita's eyes follow it |
| `Isla._mantener_arriba` (QTimer) | 1.5 s, Windows only | `SetWindowPos(HWND_TOPMOST)` without activating the island; it does not do it if there is a full-screen video or game in front |
| `Isla._revisar_latido` (QTimer) and the `vigia-isla` thread | 100 ms and 50 ms | If the Qt thread falls behind by more than 120 ms it logs it; if it goes over 220 ms, the lookout writes down that thread's stack and what the others were doing (at most 15 times per startup) |
| `vigilante.latido` (QTimer) | 10 s | Writes `latido_pc.json` and leaves the thread dump in case it freezes |
| `onix-nube` (`eventos.Subidor`) | Wakes up every 10 s; beats every 15 s | Heartbeat, uploads events 200 at a time, stand-in (relevo) |
| One command = one thread (`_procesar`) | Per command | They line up on the `Cerebro.ocupado` lock |
| `Oido` (`voz.py`) | 30 ms blocks | The microphone into a `queue.Queue`; Vosk, VAD and Whisper |
| `_bucle_sesiones_claude` | 60 s | Reads the Claude Code history in case the hooks missed something |
| `_vigilar_actualizaciones` | 60 s; the cloud every 30 min | Is there a new `onix-actualizacion.zip`? Does your cloud have a new version? |
| `_vigilar_suspension` | 20 s | If more than 90 s went by between rounds, the PC was asleep: it reconnects Jarvis |
| `_bucle_uso` | 5 min (15 if you are away) | Your plan usage; never more often than every 3 min; on a 429 it waits 4 to 10 min |
| `_bucle_canvas` | 15 min | Assignments from the Tec (Tec de Monterrey) due tomorrow |
| `_bucle_rutinas`, `_bucle_extras` | 30 s and 60 s | Routines at their time, the week's plan, orders, prices, GAMZ |
| `grabaciones-nube`, `pendientes-cel` | 20 min and 5 min | Only on the owner's PC: recordings over SSH and changes from the app |

## The classes in app.py

| Class | What it does |
| --- | --- |
| Isla | The floating window (`FramelessWindowHint \| WindowStaysOnTopHint \| Tool \| NoDropShadowWindowHint`, transparent background, shown without stealing focus; no shadow because on the Mac the shadow followed the rings and drew black lines). Inside, a `QWebEngineView` with `ui/index.html`. It sits in one of 8 positions (`colocar`) and is cut to the shape of the panel with `setMask` (`_enmascarar`) so clicks go through to whatever is underneath. When it closes, the panel shrinks first (0.34 s) and the mask follows after 400 ms. |
| Puente | Connects the page with Python through QWebChannel (the object is registered as `puente`). `enviar(**datos)` emits the `a_js` signal with a JSON; `desde_js(mensaje)` receives what you tap, with a `tipo`: `orden`, `permiso`, `cancelar`, `alarma`, `sesion_quitar`, `color`, `medios`, `mover`, `link`, `walkie`, `actualizar`, `listo` and others |
| _IslaPantalla | Plays the role of the Pin for the island: it has the same `mostrar(tipo, **datos)` method as the Pin bridge, but it only lets `lista`, `musica`, `dato` and `clima` through and sends them to the page as `{"tipo": "tarjeta", "tipo_tj": ...}`. Loose text does not go through, because the answer already says it. |
| Cerebro | The center: it connects the ear, the actions, Jarvis, the schedule, the Pin, the recorder and the notices. One method for each thing it knows how to do. |
| ServidorHooks | `BaseHTTPRequestHandler` on 127.0.0.1:8765. `POST /` receives hooks, `POST /permiso` waits for your answer, `GET /spotify` finishes the Spotify login. `_de_claude_code()` requires Host 127.0.0.1 or localhost, `Content-Type: application/json`, no `Origin`, and coming from 127.0.0.1: a web page cannot send JSON without asking for permission first (CORS) or pretend to be 127.0.0.1 (DNS rebinding). Everything else gets a 403. |

## The Cerebro methods that matter most

- `a_la_orden(texto, origen)`: the entry point for EVERY command, whether it comes from your voice, the Pin, the app or is typed in the island. Before queuing the command it checks three things: «reiníciate» ("restart yourself"), a «sí/no» ("yes/no") to a pending permission, and «cancela» ("cancel") while it is working (that is handled right away, without waiting for the lock).

- `_procesar()` and `_procesar_real()`: decide whether the command can be handled on its own or goes to Jarvis, and leave the event for the panel. `_ejecutar()` runs the actions.

- `_con_jarvis()`: passes the command to the brain with Claude and keeps sending out what it answers (island, voice, Pin, app).

- `decir()` and `estado()`: when to speak depending on the mode (callado, breve, platicador: quiet, brief, chatty) and what face the slime makes (and the Pin's eyes).

- `_sono()`, `callar_alarma()`, `atender_aviso()`: a timer or alarm that rings, and turning it off everywhere.

- `hook()`, `_mandar_sesiones()`, `quitar_sesion()`: the Claude Code sessions in the gomita.

- `_tarjeta_pin()`, `_lista_pin()`, `_clima_ojos_pin()`: what reaches the Pin. `_pin_resultado(acc, r, pin)` draws the result of a command on the Pin and, with `pin=_IslaPantalla`, the same result as a card in the island.

- `spotify_reproducir()`: first the API with your account; with no account, the exact song in the Spotify app on that computer (below, "Spotify without the API").

- `color_gomita()`, `cambiar_color()`, `aplicar_apariencia()`: theme, size, when it shows, and the gomita's color.

- `_bucle_uso()`, `uso_al_dia()`, `_avisos_uso()`: how much Claude you have used, and the notices at 80, 90 and 95 % of the week and at 90 % of the 5-hour session.

- `actualizar_ahora()`, `_avisar_que_volvi()`, `reiniciar_app()`: updating and restarting (different on Windows and on the Mac).

- `_estado_nube()`: the extras that go in the heartbeat (version, whether the Pin is nearby and its signal, plan usage). `Subidor._extras` asks for it with a 5 s limit on another thread: if it gets stuck, the heartbeat goes out without it, because without a heartbeat the cloud thinks the PC is off.
