*[English](../how-it-works/11-la-nube.md)*

# Ónix en la nube

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Desde noviembre el portal corre sin root, los servidores del dueño escuchan solo en su red privada y la app tiene sesiones por dispositivo.*

El servidor es una máquina virtual de Oracle Cloud con Ubuntu. Todo lo de Ónix corre ahí como servicios de systemd que arrancan solos con la máquina y se reinician si se caen (`Restart=always`, 3 a 5 s de espera). Las horas que cuentan «lo de hoy» se sacan con la zona `America/Mexico_City` (`_medianoche` en `nube/servidor.py`), no con la del servidor, para que «hoy» empiece a la misma hora que en tu cel.

La regla de diseño es: **ningún puerto TCP del servidor se abre hacia internet**. Lo HTTP escucha en 127.0.0.1 o en la IP de Tailscale de la nube: desde noviembre lo decide `nube/escuchar.py`, y `ONIX_ESCUCHAR=todas` regresa al 0.0.0.0 de antes si algo deja de llegar. Hay dos caminos de entrada y los dos terminan en 127.0.0.1:

- **Tailscale** (lo del dueño: su panel, su app, el escritorio remoto). El https lo pone Tailscale Serve con el certificado del nombre `.ts.net` de la máquina. Solo lo alcanza quien está en su red de Tailscale.

- **Cloudflare Tunnel** (lo público: `onixpin.com` y la app de cada cliente en `<slug>.onixpin.com`). `cloudflared` abre la conexión **de adentro hacia afuera** hacia Cloudflare, así que no hace falta abrir el 443. El TLS lo termina Cloudflare en su borde: de ahí al servidor viaja por el túnel y de `cloudflared` al servicio va en http por la interfaz de loopback.

Lo único que escucha directo hacia afuera es el UDP 51820 del WireGuard del Pin (`nube/instalar_wireguard.sh`), porque el Pin no puede correr Tailscale.

## Los servicios

| Servicio (systemd) | Qué corre | Usuario y carpeta | Escucha en |
| --- | --- | --- | --- |
| `onix-nube` | `servidor.py`: la app del cel, el panel, latidos, eventos, túnel, conector MCP, descargas | `onix` (de sistema, sin shell) en `/opt/onix-nube` | 8780 (http; el firewall solo deja Tailscale) |
| `onix` | `nube_onix.py`: tu misma Ónix sin isla ni micrófono (`ONIX_NUBE=1`) | `ubuntu` en `~/onix` | puente 8766, biblioteca 8768 |
| `onix-walkie` | `nube/walkie_hub.py`: el conmutador de notas de voz, uno por servidor | `ubuntu` | 127.0.0.1:8770 |
| `onix-pantalla`, `onix-escritorio`, `onix-chrome` | Xvfb `:99` a 1920x1080x24 con `-nolisten tcp`, XFCE y el Chromium con la extensión de Ónix (`chrome_nube.sh`) | `ubuntu` | nada hacia afuera |
| `onix-vnc`, `onix-novnc` | x11vnc con `-localhost` y websockify para el escritorio en el navegador | `ubuntu` | 5900 solo local; 6080 en la IP de Tailscale |
| xrdp | Escritorio remoto de Windows hacia el mismo XFCE | sistema | 3389 en la IP de Tailscale |
| `onix-sincro` | Syncthing para tus carpetas entre PC y nube (`onix-admin sincro-instalar`) | `ubuntu` | GUI en 127.0.0.1:8384 |
| `onix-portal` | `nube/portal.py`: la página pública, cuentas, Google y los cobros | el usuario `onix-portal`, sin privilegios; las altas y bajas se las pide a `nube/portal_ayudante.py`, que corre como root | 127.0.0.1:8700 |
| `cloudflared` | El túnel de Cloudflare (paquete oficial de `pkg.cloudflare.com`); lee `/etc/cloudflared/config.yml` | sistema | nada: solo conexiones salientes |
| `onix-servidor@<slug>`, `onix-asistente@<slug>` | Lo mismo que `onix-nube` y `onix`, una pareja por cliente | `onix-<slug>` en `/home/onix-<slug>/onix` | 127.0.0.1:9000, 9010, 9020... |

`servidor.py` solo usa la librería estándar de Python (`ThreadingHTTPServer`, `sqlite3`, `hmac`, `gzip`). Se escogió así para que el mismo archivo corra en tu PC para probar y en el servidor sin instalar nada, y para que actualizarlo sea copiar un archivo. Corre como el usuario `onix`, que no es el de Ónix (`ubuntu`): si alguien rompiera la app del cel, no tiene acceso a tus grabaciones ni a la config de Ónix.

Ese «no puede» se cuida también al revés. `ubuntu` no es administrador: solo puede correr `/usr/local/sbin/onix-admin` con `sudo -n` (`/etc/sudoers.d/onix-admin`). Ese script es de root y cada acción es fija: `reiniciar <servicio>` (solo de una lista de nueve), `reiniciar-luego` (con `systemd-run --on-active=2`, para que Ónix alcance a contestar antes de reiniciarse), `panel` (copia `servidor.py`, `panel.html`, `app.html`, el widget, `mcp_onix.py` y los avisos al panel), `panel-regresar`, `actualizar`, `sincro-instalar` y `estado`. No recibe rutas ni comandos, y lee los archivos **como ubuntu** (`runuser -u ubuntu -- cat`) para que un enlace simbólico hacia algo de root no se pueda copiar.

## Puertos: Tailscale Serve y Cloudflare Tunnel

Tailscale Serve recibe https en un puerto del nombre `.ts.net` del servidor y lo pasa por http a un puerto local. El certificado lo saca Tailscale para el nombre de la máquina (en la consola de Tailscale hay que tener prendidos MagicDNS y «HTTPS Certificates»; `clientes.py preparar --tailscale` lo revisa con `tailscale status --self --json`). Como Tailscale da **un solo nombre por máquina** y no subdominios, cada servicio va en su propio puerto con una regla fija: **el puerto https es el interno + 443**. Cloudflare, en cambio, sí da un nombre por servicio, así que ahí todo va en el 443 y se distingue por el `Host`. `clientes.json` guarda en `modo` cuál de los dos usan los clientes; con `clientes.py mudar --dominio onixpin.com` pasaron de Tailscale a Cloudflare. La Ónix del dueño se queda en Tailscale.

| Entrada | Va a | Qué es |
| --- | --- | --- |
| `.ts.net`:8443 | 8780 (`onix-nube`) | El panel y la app del dueño. `SUBIR_A_NUBE.command` lo publica con `tailscale serve --bg --https=8443`. |
| `onixpin.com` (443) | 127.0.0.1:8700 (`onix-portal`) | La página pública y el portal de cuentas, por el túnel. |
| `<slug>.onixpin.com`(443) | 127.0.0.1:9000, 9010... | La app de cada cliente, por el túnel. Una regla `ingress` por cliente; lo que no coincide con ningún nombre recibe `http_status:404`. |
| `.ts.net`:9143, 9443, 9453... | 8700, 9000, 9010... | Lo mismo en modo Tailscale (el de antes de mudar): portal en 8700 + 443 y cada cliente en su puerto + 443. |
| (sin https) | 8780 por la IP de Tailscale | Las compus del dueño (latido, eventos, túnel) y `nube_onix.py` le hablan directo por http. Va cifrado igual, por el túnel de WireGuard de Tailscale, y `nube_segura.abrir` se niega a mandar el token por http a una IP que no sea de Tailscale (100.64.0.0/10 o `fd7a:115c:a1e0::/48`) o de la misma máquina. |

Un detalle que ya tumbó todo una vez: `onix-admin panel` corre `tailscale serve reset` al actualizar el panel, y eso borra **todas** las publicaciones de Tailscale. Por eso `SUBIR_A_NUBE.command`, justo después, vuelve a poner la del 8443 y corre `clientes.py servir`, que en modo Tailscale republica el portal y la app de cada cliente. En modo Cloudflare `servir` no hace nada: el túnel no depende de `tailscale serve`.

La galleta de sesión lleva `Secure` solo si la petición llegó por https: `servidor.py` lo sabe porque Tailscale Serve agrega `X-Forwarded-Proto: https` (o `Tailscale-Funnel-Request`, o `CF-Connecting-IP` si viene de Cloudflare). Por http directo a 8780 no lleva `Secure`, porque el navegador la tiraría.

El TLS lo termina Tailscale Serve (lo del dueño) o el borde de Cloudflare (lo público). servidor.py le pasa al puente lo que pide la app (`/app/*` → `/cel/*`) y al conmutador lo del Walkie. El portal solo le habla a cada app de cliente con una sesión firmada; nunca comparten base.

## Qué se guarda y dónde

Cada cosa vive con el usuario que la necesita y con los permisos más cerrados que aguanta. Lo del dueño está en `/opt/onix-nube` y `~ubuntu`; lo compartido por los clientes en `/opt/onix`; lo de cada cliente en su casa.

| Ruta | Qué tiene | Permisos |
| --- | --- | --- |
| `/opt/onix-nube/nube.json` | `token` (el de tus compus, va en `Authorization: Bearer`), `clave_panel`, `clave_widget`, `clave_mcp`, `puerto`; con portal también `portal_url`, `portal_secreto`, `slug`, `entrar_con_clave` y `dueno_correos`. Se crea solo con claves de `secrets.token_urlsafe(18)`. | 600, se vuelve a cerrar en cada arranque |
| `/opt/onix-nube/nube.db` | SQLite con tres tablas: `eventos` (16 columnas, índice por hora), `latidos` (una fila por aparato: `dispositivo`, `t`, el JSON) y `compartido` (clave/valor que leen PC y nube: avisos ya mandados, `mcp_pc`, el avance de cada grabación como `trabajo:<id>`). | del usuario onix |
| `/opt/onix-nube/subidas/` | El audio que subes desde la app, con su `<id>.json` (nombre y tipo). Se borra a los 2 días: es lo que permite «Reintentar» sin volver a subir. | onix |
| `/opt/onix-nube/ajustes_cel.json` | La última copia de tus ajustes que contestó tu PC, para enseñarlos con la PC apagada. | onix |
| `~/.onix/pendientes_pc.json`(de onix) | Lo que cambiaste en la app y tu PC no ha recogido (`/api/pendientes_pc`). | onix |
| `~ubuntu/onix/` | El código y la config de la Ónix de la nube. Sus grabaciones en `~/Desktop/Ónix/Clases y juntas`. | ubuntu |
| `/opt/onix/codigo`, `venv`, `descargas` | Lo compartido por todos los clientes: el código, un solo entorno de Python, `OnixSetup.exe` y `onix-actualizacion.zip`. | root |
| `/opt/onix/clientes.json` | El registro: dominio, modo, cada cliente (puerto, host, alta, `llave_gamz`, `portal_secreto`) y la entrada `dueno`. | 600, root |
| `/opt/onix/cuentas.db` | Las cuentas del portal (ver «Las cuentas»). | 600, root |
| La carpeta de secretos del servidor | Las llaves de GAMZ, el correo saliente, Google, Apple, Spotify, Mercado Pago, la lista de invitados y la «pimienta» de los códigos. Nunca viajan por chat ni se imprimen. | 700, solo root |
| `/etc/cloudflared/config.yml` | El túnel: su id, el archivo de credenciales (en `/root/.cloudflared`) y las reglas `ingress` (nombre → puerto local). Lo reescribe `clientes.py` en cada alta, baja o mudanza. | 600, root |
| `/home/onix-<slug>/onix/` | Todo lo de un cliente: su `nube/nube.json`, `config.json`, `puertos.env`, `secretos.env`, grabaciones y bases. | casa en 700 |

Los latidos se guardan con `INSERT OR REPLACE`: solo importa el último de cada aparato. Si un latido pesa más de 50,000 caracteres no se corta a la mitad (un JSON cortado tumbaba Inicio): se tiran los campos que pasan de 4,000 y se guarda el resto (`guardar_latido`). Los eventos entran con `INSERT OR IGNORE` por su `id` (un UUID que pone la PC), así que mandar el mismo lote dos veces no duplica nada; por eso la PC puede reintentar sin miedo.

## El latido

Lo manda `Subidor` en `nucleo/eventos.py`, un hilo que vive en cada compu. Cada orden que atiende Ónix se guarda primero en `eventos.db` con `enviado = 0` y el mismo hilo la sube en lotes de 200 a `POST /api/eventos`; solo cuando la nube contesta se marcan como enviadas. Sin internet se acumulan y suben después. El latido va por el mismo hilo:

1. El hilo despierta cada 10 s, o antes si se registró un evento (`_avisar`, un `threading.Event`). La primera vuelta va de inmediato, para que la app vea a la compu en cuanto arranca Ónix.

2. Si ya toca (`siguiente_latido`), arma el cuerpo: `dispositivo` (`pc`, `segunda` o `nube`), `equipo` (`platform.node()`), `ts_ip` y los extras: Pin cerca, su señal y el uso de Claude. Los extras salen de otro hilo con 5 s de límite (`_extras`): si algo del Pin se atora, el latido sale sin eso. Antes se atoraba y la nube creía que la PC estaba apagada.

3. La IP de Tailscale se vuelve a buscar cada 10 minutos, o **cada 30 s si no la encontró** (Tailscale apagado un rato). En Windows con `tailscale ip -4`; en la Mac con `nucleo/mac.py`; si no, cualquier IP 100.64-127.x de la máquina.

4. `POST /api/latido` con el token, timeout 8 s. Después del latido el siguiente toca en 15 s (como el hilo despierta cada 10 s, en la práctica sale cada 15 a 20 s). Si falla, el siguiente intento va en 30 s.

5. La nube lo guarda y contesta `{"ok": true, "ahora": ...}`. `GET /api/pc` dice `en_linea` si el último latido de `pc` tiene menos de 60 s, y lo mismo para `segunda`, con su IP, equipo y si tiene el Pin cerca.

**El relevo (la Mac).** La Mac corre Ónix como LaunchAgent `mx.gamz.onix` y arranca el hilo con `relevo=True`. Antes de latir pregunta `/api/pc` (`_me_toca`): si nadie ha latido como `pc` en 45 s, le toca y late como `pc` con `"relevo": true` (la app enseña «Mac atendiendo», no «PC en línea»). Si el último latido de `pc` fue el suyo (con 2 s de tolerancia) sigue ella. Si fue de otra compu, se hace a un lado y late como `segunda` cada 15 s, para que la app la vea y puedas escoger su pantalla. La hora de su último latido se guarda en `~/.onix/relevo.json`: antes, al reiniciar Ónix, la Mac no reconocía su propio latido y tardaba unos 45 s en volver a atender.

**Quién contesta.** `nube_onix.py` pregunta `/api/pc` a `http://127.0.0.1:8780` (lo guarda 5 s) y solo atiende la app y el Pin si tu PC no está en línea. Si no puede preguntar, **asume que tu PC sí está**: es mejor no contestar un momento que contestarte dos veces. Lo que necesita tu PC (la lista `SOLO_PC`: abrir apps, volumen, captura, WhatsApp con archivos, Claude Code, etc.) se queda apuntado y al prenderla te pregunta si lo hace (`nucleo/sincro.py`).

**Si la nube se cae.** Si la nube no contesta 15 minutos seguidos (`AVISAR_TRAS`) y la PC sí tiene internet (abre un socket al 443 de los DNS públicos de Cloudflare o de Google), te llega un aviso a la app una vez; cuando regresa, otro con cuántos minutos estuvo fuera. Revisar internet antes evita que te avise de la nube cuando lo que se cayó fue tu Wi-Fi.

## Cómo entiende tu voz y cómo piensa allá

El servidor no tiene tarjeta de video, así que `transcribir_sin_oido` (`nucleo/voz.py`) manda el audio a Groq: arma un WAV en memoria (mono, PCM 16 bit, 16 kHz, `TASA = 16000`) y lo sube como `multipart/form-data` a `/openai/v1/audio/transcriptions` con `whisper-large-v3-turbo`, `language=es` y `temperature=0`, timeout 15 s. La llave sale de `GROQ_API_KEY` (los clientes la reciben en su `secretos.env`) o de `groq.key`. Si Groq falla, cae a Whisper local en CPU con `beam_size=1`: más lento, pero nunca se queda sin oír.

Claude corre igual que en tu PC, con dos diferencias. En la nube se le quitan `Bash`, `BashOutput`, `KillShell` y `WebFetch` (`disallowed_tools` en `nucleo/jarvis.py`): ahí no hay un humano viendo la terminal y el servidor tiene cosas de otros clientes. Navega con el Chromium del escritorio de la nube, con tus sesiones guardadas; si una página pide iniciar sesión, captcha o pagar, te manda el link del escritorio (puerto 6080, solo por Tailscale) para que lo hagas tú.

## Grabaciones que llegan por HTTP

Hay dos caminos para que una grabación aparezca en la app. La PC del dueño (Windows con llave SSH al servidor, `nube_por_ssh()`) empareja carpetas por SSH (`nube_grabaciones.sincronizar`). La Mac y las PC de clientes no tienen esa llave, y no se les va a dar: con SSH se puede todo. Ellas suben cada grabación ya procesada por HTTPS con el mismo token del latido.

1. `nucleo/grabadora.py` termina una grabación (transcripción, notas, Word). Si vino de un trabajo de la app y estás en Windows con SSH, llama `sincronizar`; si no, `subir_http(destino)`. Si no vino de la app, en Windows con SSH solo despierta la sincronización (`NG.ya()`) y en lo demás sube en un hilo aparte.

2. `subir_http` (`nucleo/nube_grabaciones.py`) empaca la carpeta completa en un `tar.gz` en memoria, con la carpeta como raíz y sin archivos ocultos ni enlaces simbólicos.

3. `POST /api/grabaciones/subir?nombre=<carpeta>` con `Authorization: Bearer <token>` y `Content-Type: application/gzip`, timeout 900 s, por `nube_segura.abrir`.

4. `servidor.py` revisa el token (comparación con `hmac.compare_digest`), rechaza más de 600 MB con 413 y lo reenvía a `/cel/grabaciones/subir` del puente, con el nombre cortado a 200 caracteres y 300 s de espera.

5. En `nucleo/pin.py` esa ruta solo existe con `ONIX_NUBE` y si la petición trae el token de la nube (`_es_app`); en tu PC contesta 403. Llama `recibir_http`.

6. `recibir_http` no acepta nombres que empiecen con punto o guion bajo, revisa que **cada** miembro del tar viva dentro de esa carpeta, y `_extraer_seguro` vuelve a revisar que ninguna ruta resuelta se salga de la raíz y que no haya enlaces. Así un paquete armado a mano no puede escribir fuera de `Clases y juntas`.

7. `biblioteca.sincronizar()` la indexa y ya sale en Grabaciones.

Las grabaciones que subes **desde la app** van al revés: `POST /app/grabacion` guarda el audio en `subidas/<id>` (12 caracteres hex, `secrets.token_hex(6)`), contesta al instante con el id y en un hilo se lo pasa al puente (`/cel/grabacion`, 600 s). El avance vive en `compartido` como `trabajo:<id>` (etapa y porcentaje), que va escribiendo quien la procese. La app lo pregunta en `/app/trabajos` (las de las últimas 12 h). Si una lleva 20 minutos sin moverse y no terminó, se marca como error «Se atoró»; se puede reintentar mientras el audio siga en `subidas/`.

## Cómo sirve la app sin hacerla pesada

`app.html` pesa unos 885 KB (884,667 bytes en la versión actual). `_pagina` la lee una vez, calcula su ETag (los primeros 24 caracteres del SHA-256) y guarda una copia en gzip nivel 6; solo la vuelve a leer si cambia su `mtime`. Al abrir la app, el cel manda `If-None-Match` y si no cambió recibe un 304 vacío y la abre de su memoria. Va con `Cache-Control: no-cache` (guárdala, pero pregunta siempre) en vez de `no-store`, que la bajaba entera en cada apertura.

Las respuestas JSON de más de 1,400 bytes van en gzip nivel 5 si el cel lo acepta. Si un dato trae `NaN` o infinito (pasaba con un latido), se cambia por `null` (`_sin_nan`): el JSON de Python lo deja pasar pero el iPhone no lo lee e Inicio se quedaba sin cargar. Toda petición que tarda más de 2 s queda en el log con su ruta (menos las que esperan a propósito: la orden, la bandeja del Walkie y el túnel).
