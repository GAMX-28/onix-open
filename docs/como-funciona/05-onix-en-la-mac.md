*[English](../how-it-works/05-onix-en-la-mac.md)*

# Ónix en la Mac

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». La regla de «segunda» y «relevo» de este capítulo es hoy la regla por omisión de `nucleo/compus.py`, que deja tener más de dos compus: ver «Cómo encaja todo».*

La Mac corre el mismo `app.py` con el mismo `nucleo/`; no hay una versión aparte. Lo que en Windows hacen las APIs del sistema, en la Mac lo hace `nucleo/mac.py` (577 líneas) con lo que ya trae macOS: `osascript`, `open`, `pmset`, `pbcopy`/`pbpaste`, `screencapture`, `afplay`, `say`, `ioreg`, `defaults` e `ifconfig`, más AppKit por PyObjC para la ventana. Cada función regresa algo útil, o None/False si macOS no dejó, y lo apunta en el log (`osa()` corre `osascript -e` con 10 s de tope y regresa None si el código de salida no es 0).

| Función de mac.py | Qué hace y con qué |
| --- | --- |
| `nivel`, `fijar`, `cambiar`, `silenciar` | El volumen con `get volume settings` / `set volume output volume`. Si la salida no tiene volumen en macOS (bocinas del monitor por HDMI), mueve el `sound volume` de Spotify o Música: así la perilla del Pin sigue sirviendo |
| `medios`, `que_suena`, `sonando_ahora` | Play/pausa, siguiente y anterior por AppleScript a Spotify o Música (la que esté abierta). `sonando_ahora` lee estado, título, artista y, en Spotify, `artwork url` (solo si es `https://`): la tarjeta de música del Pin sale en la Mac sin conectar la cuenta |
| `apps_instaladas`, `buscar_app`, `abrir_app`, `cerrar_app` | Recorre `/Applications`, `/System/Applications`, sus `Utilities` y `~/Applications` (caché de 5 min), con nombres en español para las de Apple; busca exacto, palabra completa, prefijo o un error de dedo (`difflib` ≥ 0.82). Cerrar es `quit` por AppleScript y nunca cierra Finder ni a Ónix |
| `teclear`, `combinacion` | System Events: `keystroke` y `key code`. El «Ctrl» de un atajo de Windows se traduce a Cmd. Usar la compu ya no pasa por aquí: va con CoreGraphics (abajo) |
| `ventana_de_trabajo`, `primera_ventana_tuya`, `activar_app`, `onix_al_frente` | Desde la 5.71, para usar la compu: la ventana de otra app que tienes al frente (Quartz, `CGWindowListCopyWindowInfo`, sin la isla, la barra de menús ni el Dock), traer una app al frente (`NSRunningApplication`, con `open -b` de respaldo) y saber si Ónix quedó al frente porque le diste clic a la isla |
| `navegador_predeterminado` | Lee `LSHandlers` con `defaults read` para saber cuál abre `https` |
| `ip_tailscale` | `tailscale ip -4` del .app, de Homebrew en `/opt/homebrew/bin` o en `/usr/local/bin`; si no, `ifconfig` buscando una `inet 100.x` con el segundo octeto entre 64 y 127 (el rango 100.64.0.0/10) |
| `segundos_inactivo`, `bloquear`, `suspender`, `apagar` | `HIDIdleTime` de `ioreg` (nanosegundos); Ctrl+Cmd+Q o `pmset displaysleepnow`; `pmset sleepnow` 1 s después; `shut down` o `restart` de System Events |
| `captura`, `decir`, `reproducir` | `screencapture -x` (y `-m` solo la principal) a un PNG temporal que se borra; `say` con Paulina, Juan, Mónica o Jorge si existen; `afplay` |
| `tomar_candado`, `sin_icono_en_el_dock`, `isla_en_todos_los_escritorios` | `flock` en `~/.onix/onix.lock`; política `Accessory`; la ventana de la isla con `CanJoinAllSpaces \| FullScreenAuxiliary`, nivel `NSStatusWindowLevel`, sin ocultarse al cambiar de app, `setOpaque_(False)`, fondo `clearColor` y sin sombra |

## Usar la compu en la Mac (5.70 a 5.73)

`usar_compu` (`nucleo/computadora.py`) es el computer use de Claude: el modelo `claude-sonnet-5-5` con la herramienta `computer_toolset_20260801` pide una acción (una captura, un clic, escribir, una tecla, scroll, zoom), Ónix la hace con el mouse y el teclado de verdad y le regresa la foto nueva, hasta terminar. En Windows ya funcionaba; desde el 27 de noviembre la Mac hace lo mismo. Es lo que hace la demo de KiCad.

| Pieza | En la Mac |
| --- | --- |
| Teclas y atajos | `control_pc.teclas_mac()` con CoreGraphics (`CGEventCreateKeyboardEvent` y las banderas de los modificadores), igual que el mouse. «cmd» es Command y «ctrl» es Control, sin traducir de Windows. Solo los signos de puntuación van por System Events, que sabe dónde quedan en tu teclado (`_mac_puntuacion`). Antes todo iba por `osascript`: unos 200 ms por tecla y, sin el permiso de Automatización, fallaba sin avisar |
| Mouse | Clic con modificadores (shift+clic, cmd+clic), clic medio, el botón abajo y arriba para arrastrar (`boton_mac`) y scroll de lado (`rueda_lado_mac`) |
| La foto | `pantalla._captura_mac()` toma la pantalla de la ventana que tienes al frente (`mac.ventana_de_trabajo()` y `pantalla.monitor_de_caja()`) en JPEG reducido (`control_pc._foto_mac`, con `screencapture -t jpg`); si no hay ventana, la principal. El zoom usa esa misma pantalla a resolución completa. Las coordenadas que pide Claude son pixeles de la foto y se pasan a puntos de la pantalla real, también con Retina |
| La isla de por medio | Si le diste clic a la isla o a Permitir, Ónix queda al frente (`mac.onix_al_frente()`). Antes de teclear o pegar, `pantalla.volver_a_tu_ventana()` regresa a tu app (`mac.activar_app()`), y `pegar_texto` pega con cmd+V y te devuelve tu portapapeles |
| Permisos | Grabación de pantalla para ver (`CGPreflightScreenCaptureAccess`) y Accesibilidad para mover el mouse y teclear (`AXIsProcessTrusted`). Si falta uno, lo dice antes de empezar (`_permisos_listos`) |
| Cuánto aguanta | 150 pasos (`MAX_PASOS`; `pasos_compu` en config.json, de 10 a 400). Solo las últimas 3 capturas viajan completas (`_recortar_imagenes`) y lo de atrás va en el caché de la API (`_marcar_cache`): cada paso paga completo solo lo nuevo |

## Cómo se instala: INSTALAR_MAC.command

Un script de bash (doble clic o `bash INSTALAR_MAC.command`) con `set -e`. Se puede correr las veces que quieras: lo que ya está, lo deja. Antes hay que pasarle a la Mac, por Tailscale, el `config.json` y el `contactos.json` de la PC; caen en Descargas.

1. **Python 3.12 de Homebrew.** Lo busca en `/opt/homebrew/bin` (Apple Silicon), `/usr/local/bin` (Intel) o en el PATH. Si no está, `brew install python@3.12 portaudio ffmpeg`; sin Homebrew se detiene y te dice que lo instales. PortAudio es lo que usa `sounddevice` para el micrófono y ffmpeg decodifica los audios.

2. **El entorno** `.venv` y las librerías de `requirements.txt` con dos cambios hechos con `grep` y `sed` a un archivo temporal: sin `piper-tts` (se intenta aparte y si falla, sin internet habla la voz de la Mac) y con `vosk>=0.3.42`, porque la 0.3.45 solo trae ruedas para Windows y Linux. Se agrega `pyobjc-framework-Cocoa` para hablarle a AppKit.

3. **El modelo de Vosk en español** (`vosk-model-small-es-0.42`, unos 40 MB) a `modelos/vosk-es`, una sola vez.

4. `preparar_mac.py` mueve de `~/Downloads` a la carpeta de Ónix `config.json`, `contactos.json` y `nube_conexion.json`, solo si aquí no están. Antes de moverlos revisa que sean JSON válido sin imprimirlos (ahí van tus claves) y los deja con permisos `600` (solo tu usuario). Sin `nube_conexion.json` la Mac no puede hacer relevo: la app solo funciona con la PC prendida.

5. `preparar.py` baja el modelo de Whisper la primera vez.

6. `instalar_hooks.py` pone los hooks de Claude Code en `~/.claude/settings.json`, igual que en Windows.

7. **El LaunchAgent**: escribe `~/Library/LaunchAgents/mx.gamz.onix.plist` y lo carga con `launchctl bootout` (por si había uno viejo) y `launchctl bootstrap gui/<uid>`.

## El LaunchAgent mx.gamz.onix

launchd es el sistema de macOS que arranca y vigila procesos. Un LaunchAgent corre dentro de tu sesión (con acceso a la pantalla, al micrófono y a tu usuario), a diferencia de un LaunchDaemon, que corre como root y sin pantalla. Ónix necesita la isla, así que tiene que ser Agent. En la Mac, launchd hace lo que en Windows hacen Onix.exe y `vigilante.py` juntos (`vigilante.lanzar()` no hace nada fuera de Windows).

| Llave del plist | Valor | Por qué |
| --- | --- | --- |
| `ProgramArguments` | `.venv/bin/python app.py --inicio` | El Python del entorno, sin abrir el menú (como el arranque con Windows) |
| `WorkingDirectory` | La carpeta de Ónix | `rutas.DATOS` es esa carpeta: ahí viven config.json y onix.log |
| `RunAtLoad` | true | Arranca al iniciar sesión y al cargarlo con bootstrap |
| `KeepAlive` | `SuccessfulExit = false` | Lo vuelve a abrir solo si salió con un código distinto de 0. Salir con 0 (Salir del menú) lo deja cerrado |
| `ThrottleInterval` | 20 | launchd no lo relanza más seguido que cada 20 s: un error al arrancar no se vuelve un ciclo que se coma la CPU |
| `ProcessType` | Interactive | Le dice a macOS que es una app con la que interactúas: no la frena para ahorrar energía |
| `EnvironmentVariables` PATH | Homebrew primero | launchd da un PATH mínimo; sin esto no encuentra ffmpeg |
| `StandardOutPath`, `StandardErrorPath` | `~/.onix/onix-mac.out` | Lo que truene antes de que exista onix.log (un import que falla) queda ahí |

Reiniciar: `REINICIAR_MAC.command` revisa con `launchctl print gui/<uid>/mx.gamz.onix` que esté cargado y hace `launchctl kickstart -k`, que mata la instancia y la arranca de nuevo. Desde la app o por voz, `reiniciar_app()` detecta que corre bajo launchd (`XPC_SERVICE_NAME == "mx.gamz.onix"`) y no abre otro Ónix: solo sale con el código 75 y launchd lo levanta. Antes abría el nuevo él mismo, launchd mataba a los dos al cerrarse el viejo y, como salía con 0, ya no levantaba nada (19 de octubre: «lo reinicio y ya no sale»).

Logs: `onix.log` en la carpeta de Ónix (lo mismo que en Windows) y `~/.onix/onix-mac.out` para la salida cruda del proceso. En la Mac, los errores de JavaScript de la isla también van a onix.log, incluso los de nivel info, porque ahí fue donde se depuró que la isla no cargaba.

## Qué corre y qué no en macOS

| Pieza | Windows | Mac |
| --- | --- | --- |
| Una sola Ónix | Un mutex con nombre | `flock(LOCK_EX \| LOCK_NB)` sobre `~/.onix/onix.lock`; se suelta solo si el proceso muere |
| La isla | `WindowStaysOnTopHint` + `_mantener_arriba` cada 1.5 s | Nivel `NSStatusWindowLevel`, en todos los escritorios y encima de apps en pantalla completa (`CanJoinAllSpaces \| FullScreenAuxiliary`), `setHidesOnDeactivate_(False)` (una ventana Tool de Qt se escondía al cambiar de app), ventana no opaca y sin sombra, búfer con canal alfa y política `Accessory`: sin ícono en el Dock |
| El canal con la página | `qwebchannel.js` inyectado | Igual: con PySide6 nuevo el de Qt no cargaba y la isla no abría |
| Oír «Ónix» | Vosk + WebRTC VAD | Igual (Vosk 0.3.42 o más, no 0.3.45) |
| Whisper | `large-v3-turbo` en CUDA, float16 | `small` en CPU, int8, con todos los núcleos: no hay CUDA y `hay_gpu()` da False |
| La voz | Azure o Edge (`tts.py`); sin internet SAPI; suena con MCI | Azure o Edge; sin internet `say` (Paulina, Juan, Mónica o Jorge); suena con `afplay`, y se corta matando el proceso |
| Grabar una clase en vivo | Micro + lo que suena (WASAPI loopback) | No: `grabar()` contesta «Eso es en tu PC». macOS no trae una salida de loopback como WASAPI. Sí procesa grabaciones del Pin y de la app |
| Atajos globales | `keyboard`: el de escuchar, Ctrl+Alt+O, Ctrl+Alt+M | Desde la 4.44 sí: hablar, Ctrl+Option+O y Ctrl+Option+M con `NSEvent.addGlobalMonitorForEventsMatchingMask`, registrados en el hilo principal (pide Monitoreo de entrada y Accesibilidad) |
| Horas por proyecto, notificaciones, conector MCP automático | Sí | No (los tres preguntan `sys.platform == "win32"`) |
| Cuánto llevas sin tocar la compu | `GetLastInputInfo` | `ioreg -c IOHIDSystem`, `HIDIdleTime` en nanosegundos |
| Capturas y teclear | APIs de Windows | `screencapture`; para usar la compu, la pantalla de la ventana al frente en JPEG (5.71) y las teclas con CoreGraphics (5.70). Lo demás que teclea (`teclear`, `combinacion`) sigue con `osascript` y System Events |
| Poner una canción sin la cuenta de Spotify | Abre el URI y revisa con los controles de medios del sistema (SMTC) que suene | AppleScript `play track` a la app de Spotify |
| Puente del Pin | Siempre que el Pin esté activo; lleva el túnel WireGuard | Solo si config.json trae el Pin activo con su token; nunca toca el túnel |
| Latido | «pc»; avisa si la nube lleva 15 min caída; aviso semanal de GitHub | Relevo: «segunda» o «pc» con `relevo: true`; sin esos avisos |
| Grabaciones a la nube | SSH, de ida y vuelta, cada 20 min | HTTP, de ida, una por una (`subir_http`) |
| Vigilante | Onix.exe + `vigilante.py` | launchd, que solo lo reabre si se cierra con error; desde la 5.68 también `vigilante.py`, que lo levanta con `launchctl kickstart` si se traba |

**Permisos de macOS.** La primera vez la Mac pregunta por el Micrófono (para oírte). En Ajustes del Sistema › Privacidad y seguridad hay que darle a Python **Accesibilidad** (teclear, atajos, bloquear con Ctrl+Cmd+Q) y **Grabación de pantalla** (las capturas que ve Claude). **Automatización** se pide sola al controlar Spotify, Música o Terminal. Sin Accesibilidad, `bloquear()` cae a `pmset displaysleepnow`: apaga la pantalla, que se bloquea si pides contraseña al despertar.

## «Segunda» y «relevo»

`SEGUNDA_COMPU = bool(CFG.get("segunda_compu", sys.platform == "darwin"))`: una Mac es segunda salvo que su config.json diga `"segunda_compu": false`. Ser segunda cambia dos cosas en `iniciar_servicios()`: el Pin solo si ya trae token (la Mac nunca inventa uno), y el latido arranca con `eventos.arrancar(..., relevo=True)`.

El relevo vive en `Subidor._me_toca()`. Cada vez que toca latir, la Mac pide `GET /api/pc` (5 s de tope):

1. Si nadie ha latido como «pc» (`hace` es None) o el último fue hace más de 45 s, **le toca**: manda `{"dispositivo": "pc", "relevo": true, "ts_ip": ..., "equipo": ...}`. La app ve `relevo` y enseña «Mac atendiendo» en vez de «PC en línea» (`pantallas.jsx`).

2. Si hubo un latido de «pc» en los últimos 45 s, revisa si fue el suyo: le toca solo si ese último latido no es más de 2 s más nuevo que el que ella mandó (`ultimo <= self._mi_latido + 2`).

3. Si no le toca, late como `"segunda"` con su IP de Tailscale, para que la app la enseñe en App › Tu PC y sepa si el Pin le está hablando a ella.

4. Si `/api/pc` no contesta, se queda como estaba (`self._atiendo`): sin saber, no cambia de papel.

**Por qué 45 s:** la nube da por apagada una compu a los 60 s. Con 45 la Mac entra antes de que la nube vea el hueco, y la app no pasa por un rato de «no hay nadie». **Por qué se guarda** `~/.onix/relevo.json`**:** al reiniciar Ónix en la Mac, el último latido «pc» que tenía la nube era el de la misma Mac; sin recordar cuándo lo mandó, lo confundía con el de la PC y tardaba unos 45 s en volver a atender. **Cuando la PC regresa** late como «pc»; la Mac ve un latido más nuevo que el suyo y se hace a un lado en la siguiente vuelta (15 a 20 s). La PC nunca cede, porque no tiene relevo.

## La IP de Tailscale cada 30 s

La nube le llega a la compu que atiende por la IP de Tailscale que viene en su latido (`ts_ip`). La Mac la saca con `mac.ip_tailscale()`: primero `tailscale ip -4` (de la app de Tailscale o de Homebrew) y, si no, busca en `ifconfig` una `100.x` dentro de 100.64.0.0/10. Si la encuentra, la vuelve a revisar cada 10 min; **si no la encontró, cada 30 s**. Antes eran 10 min siempre: si Ónix arrancaba antes que Tailscale (al iniciar sesión pasa), la Mac latía sin IP diez minutos y la nube contestaba «No le llego a tu compu. Revisa que esté prendida y con Tailscale.» (`PuentePin.en_la_pc`). Ahora queda en el log «Relevo: mi IP de Tailscale es...». Ojo: los 30 s aplican cuando la Mac late como «pc». Mientras late como «segunda», `Subidor.run` refresca la IP cada 10 min sin importar si la encontró; en cuanto le toca el relevo, la vuelve a buscar en la primera vuelta si no la tenía.

Del lado de la nube, `_pc_por_tailscale()` descarta cualquier `ts_ip` que no sea de Tailscale (nunca le manda el token a otra red) y antes de usarla prueba `socket.create_connection((ip, 8766), timeout=2)`: si el firewall la tapa, la conexión se quedaría colgada y el iPhone se cansaría de esperar.

## Cómo se reparten la PC y la Mac sin pelearse

| Recurso | Quién | Por qué así |
| --- | --- | --- |
| Latir como «pc» | Una a la vez | El relevo de arriba |
| Túnel WireGuard del Pin | Solo la PC | `_bucle_nube_pc` y dar de alta llaves en la nube no corren si `self.segunda` |
| Puente del Pin (:8766) | Las dos, con el mismo token | El Pin le habla a la que le conteste; si tu PC no contesta, la busca en el Wi-Fi y encuentra a la Mac |
| Grabaciones | PC: sincroniza de ida y vuelta. Mac: solo sube las suyas | Un solo dueño de la sincronización; la Mac no puede borrar ni pisar nada |
| El Walkie en la isla | La compu que tocaste en los últimos 10 min | `walkie_pc.py`: con las dos prendidas no te suena doble |
| Avisos de nube caída y de GitHub | Solo la PC | Si no, llegarían dos veces |
| Actualizar | Cada una aparte | App › Ajustes › Tu PC › Actualizar manda `compu: "segunda"` para la Mac |

## Una grabación de la Mac llega a Grabaciones

Cuando la Mac atiende, procesa ella las grabaciones del Pin y las que subes desde la app (Whisper, notas con Haiku, Word). La carpeta queda en `~/Desktop/Ónix/Clases y juntas/<nombre>` de la Mac, pero la app lee Grabaciones de la nube. Así llega:

**De la carpeta en la Mac a Grabaciones en la app**

1. Grabadora: en la Mac, notas y Word
2. subir_http: tar.gz en memoria, con Bearer y 900 s de tope
3. servidor.py: `/api/grabaciones/subir`, hasta 600 MB
4. pin.py: `/cel/grabaciones/subir` en la misma máquina
5. recibir_http: revisa y extrae sin salirse de su carpeta
6. Lista: `biblioteca.sincronizar()`

*Todo por HTTP: la Mac no usa SSH. El servidor reenvía al puente de la Ónix de la nube, que es quien escribe en disco.*

1. `Grabadora._procesar_adentro` termina y decide: `if sys.platform == "win32" and EV.nube_por_ssh()` → `sincronizar()`; si no, `subir_http(destino)`. El `win32` es necesario: `nube_por_ssh()` dice que sí cuando la nube usa el puerto 8780 (la del dueño), y la Mac habla con esa misma nube. Si la grabación vino de la app (trae `trabajo`), se sube en el mismo hilo en la etapa «guardando» (96 %), así la barra de la app solo dice «listo» cuando ya está en la nube. Si vino del Pin, se sube en un hilo aparte después de mandarte el Word a la app.

2. `nube_grabaciones.subir_http(carpeta, espera=900)` saca `(url, token)` de `eventos.destino()` (o de config.json si corre suelto). Arma un tar.gz en memoria (`io.BytesIO`, `tarfile` modo `w:gz`) con los archivos en orden, sin enlaces simbólicos ni archivos que empiecen con punto, todo bajo `<nombre>/`. Hace `POST {url}/api/grabaciones/subir?nombre=<nombre>` con `Authorization: Bearer <token>` y `Content-Type: application/gzip`, por `nube_segura.abrir` y con 900 s de tope.

3. `servidor.py` revisa el token con `hmac.compare_digest` (tiempo constante), pide `Content-Length` entre 1 y 600,000,000 (si no, 413), lee el cuerpo y lo reenvía con `_reenviar()` al puente de esa Ónix (`PUENTE`, 127.0.0.1:8766 o el puerto del cliente) en `/cel/grabaciones/subir?nombre=` (cortado a 200 letras), con `Authorization: Bearer` y el token de la nube, 300 s de tope.

4. **El puente de** `pin.py` (corriendo en `nube_onix.py`) lo acepta solo si `ONIX_NUBE` está puesto y la petición trae el token de la nube (`_es_app`); si no, 403. Viene de 127.0.0.1, que cuenta como de confianza. El puente corta cualquier cuerpo de más de 16000 × 2 × 4 × 3600 + 1024 bytes (unos 461 MB, el tope pensado para 4 h de audio): ese es el límite real, no los 600 MB del servidor.

5. `recibir_http(paquete, nombre)` usa `os.path.basename` del nombre y rechaza los que empiezan con `.` o `_`. Escribe el paquete en un `TemporaryDirectory`, revisa que TODOS los miembros vivan dentro de `<nombre>/` y luego `_extraer_seguro()` vuelve a revisar cada uno: su ruta resuelta debe quedar dentro de la carpeta de grabaciones y no puede ser enlace simbólico ni duro. Un solo miembro raro y no se escribe nada: «paquete raro», 400. Esto cierra el ataque clásico de tar (`../../` o un enlace que apunta afuera).

6. `biblioteca.sincronizar()` la mete al índice (SQLite FTS5) y ya sale en Grabaciones. Contesta `{"ok": true}` y la Mac apunta «Grabación a la nube: <nombre> subida (N KB)».

Si una no salió, se sube a mano desde la carpeta de Ónix en la Mac: `.venv/bin/python -m nucleo.nube_grabaciones "2026-10-23"` sube todas las que empiezan así (sin argumento, las de hoy).

## ¿Por qué HTTP y no ssh o rsync?

- **No hay que darle otra llave a la Mac.** `sincronizar()` usa `ssh` y `scp` con `BatchMode=yes` contra el usuario del servidor, con la llave que vive en la PC. Por HTTP la Mac usa el mismo token y el mismo `nube_segura` que ya usa para latir: nada nuevo que guardar ni que revocar.

- **Un solo dueño de la sincronización.** `sincronizar()` es de ida y vuelta: sube, baja, manda borrados a la papelera del otro lado, empareja voces y plantillas y gana la versión más nueva. Con dos compus haciendo eso a la vez habría dos «dueños» peleándose. La Mac solo necesita empujar una grabación terminada, y eso no puede borrar ni pisar nada.

- `nube_grabaciones.py` **está hecho para Windows** en esa parte: `SHGetFolderPathW` para el Escritorio (respeta OneDrive), `CREATE_NO_WINDOW`, y `arrancar()` sale si no es `win32`.

- **Todo o nada.** Un POST con el paquete completo se revisa entero antes de escribir el primer archivo. Con rsync la app podría ver una carpeta a medias mientras se copia.

- **Es el mismo camino que usan las PCs de los clientes,** que por diseño no entran por SSH a su nube: solo tienen su token y hablan HTTP.
