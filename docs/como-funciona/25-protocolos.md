*[English](../how-it-works/25-protocolos.md)*

# Protocolos, puertos y puentes

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Se quitaron los renglones que hablaban de Telegram.*

Esta parte es el mapa de cómo se conecta todo en Ónix. Las secciones de la PC, la nube, la app y el Pin explican cada pieza por dentro; aquí está cada enlace entre piezas, con su protocolo, su puerto, su llave, qué viaja, cuánto espera y qué pasa si falla. Todo sale del código: si un número está aquí, está en el archivo que se cita.

Tres reglas explican casi todo el mapa:

- **El único puerto que recibe conexiones desde internet es UDP 51820 (WireGuard).** Lo público (onixpin.com, el portal y las apps de los clientes) entra por Cloudflare Tunnel: `cloudflared` abre la conexión desde el servidor hacia Cloudflare y entrega a 127.0.0.1. Tu app, tu panel, el puente y el Walkie se alcanzan por Tailscale o solo desde adentro del servidor.

- **El que no puede recibir, pregunta.** El Pin, la PC de un cliente y el Walkie no esperan a que alguien les abra conexión: hacen una petición que se queda esperando (long polling) y la nube contesta en cuanto hay algo.

- **Una sola API por pieza.** El puente HTTP del puerto 8766 (`nucleo/pin.py`) atiende al Pin (`/pin/*`), a la app (`/cel/*`) y a la nube, en la PC y en el servidor, con el mismo código.

## La tabla maestra, parte 1: quién habla con quién y con qué llave

Una fila por enlace. El número de la izquierda es el mismo en la parte 2. «La nube» es el servidor de Oracle; en él corren `nube/servidor.py` (8780), el puente de la Ónix de respaldo (8766), la biblioteca de grabaciones (8768), el Walkie (8770) y el portal (8700).

| # | De → A | Transporte / protocolo | Puerto | Autenticación |
| --- | --- | --- | --- | --- |
| 1 | Pin → PC (buscarla) | UDP broadcast, «ONIX?» | 8769 (el Pin sale de 48769) | Ninguna: solo revela el puerto y el nombre. La PC contesta solo a IPs privadas que no son de Tailscale (`_de_la_red`) |
| 2 | Pin → PC (todo lo demás) | HTTP/1.1 sin TLS, en tu Wi-Fi | TCP 8766 | `X-Onix-Token` (token de la casa). Audio e imágenes con `?t=` en la URL. 5 tokens malos en 10 min: 30 min fuera (429) |
| 3 | Pin → nube | WireGuard (X25519) y adentro HTTP a 10.77.0.1 | UDP 51820; adentro TCP 8766 | La llave privada del Pin (WireGuard) y la llave del túnel de ESE Pin, válida solo desde su IP 10.77.0.X. Solo `/pin/*` |
| 4 | PC → Pin (firmware) | HTTP, lo pide el Pin | 8766 (`/pin/firmware.bin`) | `X-Onix-Token`; el binario se revisa con su tamaño y su SHA-256 |
| 5 | PC → nube (latido y eventos) | HTTP por Tailscale (el dueño) o HTTPS (clientes) | 8780 (el dueño), 443 o puerto+443 (clientes) | `Authorization: Bearer` con el token de la nube. Por http solo a una IP de Tailscale (`nube_segura.py`) |
| 6 | Nube → PC (lo que pide la app) | HTTP por Tailscale a la IP que llegó en el latido | TCP 8766 | `X-Onix-Token` y `Bearer` de la app; la PC solo acepta `/cel/*` desde 100.64.0.0/10 o la misma PC |
| 7 | PC de cliente ↔ nube (túnel) | HTTP(S) long polling de la PC hacia su nube | el de su app; en la nube, relevo en 127.0.0.2 y 127.0.0.3 | `Bearer` con el token de su nube |
| 8 | PC → nube (grabaciones y pendientes, el dueño) | SSH y SCP por Tailscale | 22 | Llave SSH de la PC (`BatchMode=yes`: nunca pide contraseña) |
| 9 | PC ↔ nube (archivos) | Syncthing (TLS propio) por Tailscale | TCP 22000 solo en la IP de Tailscale de la nube | ID de equipo de Syncthing; API local en 127.0.0.1:8384 con su clave |
| 10 | Mac → nube (relevo) | HTTP por Tailscale | 8780 | `Bearer` con el token de la nube, igual que la PC |
| 11 | Mac o PC de cliente → nube (una grabación) | HTTP o HTTPS, `POST /api/grabaciones/subir` | 8780 o el https del cliente | `Bearer`; adentro el servidor la pasa al puente con el mismo token |
| 12 | App → nube | HTTPS por Tailscale (`tailscale serve`) o, para clientes mudados al dominio, por Cloudflare Tunnel | 8443 (el dueño, a 8780); clientes:puerto+443 o su subdominio de onixpin.com | Galleta `onix_panel` (HttpOnly, SameSite=Lax, Secure en https). Cada POST trae `X-Onix: 1` y el mismo Origin |
| 13 | App de iPhone → portal | HTTPS en un WKWebView (Capacitor) | 9143 (a 8700) o el dominio | Galleta `onix_portal` (30 días que se renuevan, tope 90). Face ID solo tapa la pantalla, no viaja |
| 14 | Portal → app de su Ónix | Redirección 303 a `/entrar?sesion=` | el https de esa Ónix | Sesión firmada con HMAC-SHA256 y el secreto de ESE cliente; vence en 300 s y sirve una vez |
| 15 | Nube → portal (correo y contraseña) | HTTP `POST /api/entrar`, `GET /api/redes` | la URL del portal | El portal revisa scrypt, código por correo y 2FA; manda la IP original en `CF-Connecting-IP` |
| 16 | Portal ↔ Google | OAuth 2.0 con código (`response_type=code`) | 443 | Client ID y secreto de GAMZ; `state` guardado en la base. En iPhone, además, el pase atado a la app (tipo PKCE) |
| 17 | Portal → Gmail | SMTP sobre SSL (`smtplib.SMTP_SSL`) | 465 | Cuenta de Gmail con contraseña de app |
| 18 | Portal → Have I Been Pwned | HTTPS, k-anonymity | 443 | Ninguna: solo viajan los 5 primeros caracteres del SHA-1 |
| 19 | Ónix → Claude | Claude Agent SDK (`ClaudeSDKClient`), que por dentro llama a Anthropic por HTTPS | 443 | `CLAUDE_CODE_OAUTH_TOKEN` (tu plan) o `ANTHROPIC_API_KEY` (la API) |
| 20 | Ónix → transcripción | PC: faster-whisper local. Nube: HTTPS multipart a Groq | 443 (Groq) | `Bearer` con la llave de Groq (solo en la nube) |
| 22 | Ónix → tu cel (avisos) | HTTPS: ntfy, Pushover y Web Push (VAPID) por la nube | 443 | ntfy: tema al azar. Pushover: usuario y token. Web Push: llaves VAPID de la nube |
| 23 | Ónix ↔ Walkie | HTTP a la nube; la nube a 127.0.0.1:8770 | 8780 o https; 8770 interno | `Bearer` a la nube; `X-Walkie-Cuenta` y `X-Walkie-Llave` al conmutador |
| 24 | PC de cliente → nube (actualizaciones) | HTTP(S) `/descargar/hay` y el zip | el de su nube | Ninguna: el zip solo trae código (nada de nadie) |
| 25 | Claude Code y MCP → Ónix | HTTP local (hooks); JSON-RPC de MCP por HTTP | 127.0.0.1:8765; `/mcp/clave` y `/api/mcp` | Hooks: solo la misma PC. claude.ai: la clave en la URL. Tu PC: `Bearer` |
| 26 | App → Pin (conectarlo) | HTTP a la red propia del Pin | 192.168.4.1:80 | Red Onix-XXXX con 10 letras al azar que salen en su pantalla; CORS solo para la página de la app; huella de la llave |
| 27 | PC → Gmail y Calendar (de Ónix) | IMAP (lectura) y la dirección secreta iCal | 993 y 443 | Contraseña de app en el Administrador de credenciales de Windows; la URL iCal es el secreto |
| 28 | Ónix → la voz (`nucleo/tts.py`) | HTTPS: Azure Speech si hay clave, si no las voces de Edge (`edge_tts`) | 443 | Azure: clave y región en la config. Edge: ninguna |
| 29 | Visitante → onixpin.com (y portal y apps de clientes) | HTTPS al borde de Cloudflare; de `cloudflared` al portal, HTTP en 127.0.0.1 | 443 afuera; 8700 (portal) y el puerto de cada cliente adentro | La página y los dos formularios: ninguna. El resto del portal: galleta `onix_portal`. CORS solo para `/api/invitacion` y `/api/comentario` |
| 30 | Ónix → Spotify | HTTPS a `api.spotify.com/v1`. En la compu, además, la app de Spotify local (sin red de Ónix) | 443 | el dueño: OAuth con PKCE desde la PC. Clientes: token corto que da el portal (`/api/conexion/token`). Solo buscar: `client_credentials` de la app de GAMZ |
| 31 | PC, Mac o nube → nube (lo compartido) | HTTP o HTTPS, `GET` y `POST /api/compartido` | 8780 o el https del cliente | `Bearer` con el token de la nube |
| 32 | Isla (página) ↔ Python | QWebChannel de Qt dentro del mismo proceso | ninguno: no es red | Ninguna: la página es un archivo local (`ui/index.html`) y solo ve el objeto `puente` |

## La tabla maestra, parte 2: qué viaja, cuánto espera y qué pasa si falla

| # | Qué viaja (formato) | Tiempo de espera / reintento | Plan B si falla |
| --- | --- | --- | --- |
| 1 | «ONIX?» y de regreso `{"onix":1,"puerto":8766,"nombre"}` | 2 intentos de 1.5 s (`descubrir_udp`) | La puerta de enlace con `/pin/hola` (800 ms) y luego toda la red /24 de 8 en 8, 300 ms por tanda (`descubrir_barrido`) |
| 2 | Voz: PCM 16 bit, 16 kHz, mono, crudo. `/pin/estado`: JSON. Respuestas: MP3 y JPEG. Grabación larga: trozos de 10 s | Voz 30 s; `/pin/estado?v=N` espera hasta 20 s (el Pin corta a 25 s); evento 3 a 6 s | Antes de esperar, `pc_responde()` prueba el puerto en 800 ms. Si no, busca la PC (cada 20 s). 3 fallos: al túnel. 401 o 429: espera 20 s, 40 s... hasta 15 min |
| 3 | Lo mismo que en 2, cifrado. Solo lo que va a 10.77.0.1 entra al túnel; lo demás sigue por tu Wi-Fi | Saludo hasta 8 s (`tunel_subir(8000)`); keepalive cada 25 s | Cada 60 s revisa si tu PC volvió; cada 5 min la busca por UDP. Sin túnel arriba, `base()` queda vacía y no sale nada |
| 4 | `{id, sha256, n}` en `/pin/estado`; luego el binario | 20 s por petición | Si el tamaño o el SHA-256 no cuadran, `Update.abort()` y sigue el firmware de antes. Con tu PC apagada no hay firmware (vive en la PC) |
| 6 | Lo que pidió la app: JSON (ajustes, firma, pantalla, actualizar) | 12 a 15 s | `{"pc": false}` y la app lo dice. Los cambios se encolan (`claves_cel.encolar`) y la PC los toma al prender |
| 7 | La petición de la app, con su cuerpo en base64, y la respuesta igual | La PC pregunta con espera de 25 s (corta a 40 s); la nube espera la respuesta hasta 170 s | Si falla, la PC reintenta en 5 s. Lo de la app se guarda para `/api/pendientes_pc` (cada 30 s) |
| 8 | Grabaciones en tar.gz; un guion de Python por la entrada estándar de `ssh ... python3 -` | ConnectTimeout 10 s; scp hasta 1,800 s. Cada 20 min y al terminar cada grabación; pendientes cada 5 min | La siguiente vuelta. A mano: `nube\SUBIR_GRABACIONES.bat` |
| 9 | Tus carpetas (Escritorio, Documentos, C:\dev, Ónix). Nunca .env, llaves ni config.json | Lo maneja Syncthing | Conflictos: quedan las dos versiones (`sync-conflict`); lo borrado, 30 días en `.stversions` |
| 10 | `GET /api/pc` y luego el latido con `relevo: True` o como `segunda` | `/api/pc` 5 s; latido cada 15 s. Si tu PC no late en 45 s, la Mac atiende. Su IP de Tailscale se busca cada 30 s si no la tiene | Sin respuesta de `/api/pc` se queda como estaba. Cuando tu PC regresa, la Mac se hace a un lado |
| 11 | tar.gz de una sola carpeta (`application/gzip`), hasta 600 MB | 900 s del lado de la Mac; 300 s del servidor al puente | Si no se guardó, se puede subir a mano: `python -m nucleo.nube_grabaciones "fecha"` |
| 12 | `app.html` (~1 MB, ~400 KB en gzip, con ETag) y JSON con gzip arriba de 1,400 bytes | Según la ruta: `/app/orden` 70 s, `/app/sincro` 240 s, ajustes 30 s, inicio 25 s | 401: la app recarga y vuelve a pedir entrar. Con tu PC apagada, los ajustes salen de la copia que guardó la nube (`pc=false`) |
| 13 | Las páginas del portal (HTML) | Lo que tarde el portal; la pantalla de arranque dura 900 ms | Sin conexión, Capacitor enseña `error.html` (`errorPath`) |
| 14 | `correo\|vence\|azar\|firma` en base64 en la URL | Vence en 300 s | «Ese link ya no sirve. Entra otra vez.» |
| 15 | JSON `{correo, clave, para}`; contesta `{url}` o un error | 20 s; `/api/redes` 4 s y se guarda 10 min | «El portal no contesta. Inténtalo en un momento.» (502) |
| 16 | `code` por `refresh_token` y `access_token`; luego `userinfo` | 20 s | Si Google no regresa bien: «No se pudo», a intentar otra vez o usar correo y contraseña. El pase de la app sin su secreto: «Ese paso ya venció» |
| 17 | Códigos de verificación y enlaces de «olvidé mi contraseña» | 20 s | El error se enseña en la página; hay tope de correos por hora |
| 18 | El prefijo de 5 caracteres; regresan los sufijos que coinciden (con `Add-Padding`) | 4 s | Si no contesta, la contraseña pasa (solo quedan las otras reglas) |
| 19 | Tu mensaje, las herramientas de Ónix (MCP en proceso) y la respuesta en streaming | Conectar 90 s, `transformar` 45 s, `redactar` 300 s, `preguntar` 600 s | Sin créditos o llave mala: unas horas con tu plan y un aviso, una vez (`_se_acabaron_creditos`) |
| 20 | WAV 16 kHz mono armado en memoria; regresa el texto | Groq 15 s | Whisper del servidor (`beam_size=1`). En la PC: GPU `large-v3-turbo` float16 o CPU `small` int8 |
| 22 | Título, texto, id; botones «Ya» y «10 min más» | ntfy y Pushover 10 s; Web Push 12 s, TTL 1,800 s; las respuestas de ntfy por un flujo de hasta 70 s | ntfy reintenta con espera de 2 s que se duplica hasta 60 s. Pushover repite cada 30 s hasta que lo atiendes |
| 23 | WAV de hasta 65 s (el conmutador lo pasa a MP3); `bandeja?desde=T&espera=20` | Bandeja: espera 20 s (tope 25 en el conmutador), corta a 40 s. Mandar: 60 s | Si falla, otra vez en 30 s. Los MP3 se borran 10 min después de oírlos o a las 24 h |
| 24 | `{"actualizacion": versión}` y el zip | Cada media hora; `/descargar/hay` 15 s, el zip 600 s | Si el zip llega con otra versión, se borra: «La actualización llegó incompleta» |
| 25 | JSON de los hooks; JSON-RPC 2.0 de MCP (protocolo 2025-06-18) | Hooks: el puerto se intenta 60 veces cada 0.5 s al arrancar | El conector solo contesta POST (sin SSE): un GET recibe 405 |
| 26 | `/hola` (llave pública), `/redes`, `POST /nube` con tu Wi-Fi, el código y lo público del túnel | El modo conectar dura hasta 10 min; el código, 15 | Si la huella no coincide, no le pases tu Wi-Fi. Con tu PC prendida, «no era mi Pin» suelta la llave |
| 27 | Cuántos correos sin leer y de quién (sin marcarlos); tu agenda en iCal | Lo que tarde Google | Solo lectura: si falla, Ónix no lo enseña |
| 28 | El texto; regresa MP3 mono a 24 kHz | Azure 12 s; Edge 8 s (si falla, no se intenta en 30 min) | Piper en la misma máquina, sin internet (el modelo se baja una vez de Hugging Face). Si nada sale, en la PC habla la voz de Windows |
| 29 | `index.html` (~77 KB) y sus imágenes de `/web/<archivo>`; los formularios mandan `application/x-www-form-urlencoded` y reciben JSON `{ok, error}` | Cuerpo leído hasta 20,000 bytes. Invitación: 5 por hora por IP. Comentario: 8 por hora por IP (cada formulario con su propia lista) | 429 con «Intenta de nuevo más tarde». Si el servidor o `cloudflared` se caen, onixpin.com no contesta: no hay copia en otro lado |
| 30 | Búsqueda con `limit=10` y luego `PUT /me/player/play` con la URI; la portada para la tarjeta | API 12 s; esperar a que Spotify aparezca como dispositivo, hasta 12 s; en Windows revisar que ya suena, ~6 s | 403 o `PREMIUM_REQUIRED`: abre la canción y te pide darle play. Sin cuenta conectada: la abre en la app local o te manda el link |
| 31 | `{clave, valor}`; hoy, qué aviso de uso de Claude ya salió | 4 s en el aviso de uso (5 s por defecto) | Si la nube no contesta, regresa `None` y la compu manda el aviso: puede llegar dos veces, nunca cero |
| 32 | JSON en texto: de Python a la página con `runJavaScript("window.recibir(...)")`; de la página a Python con `puente.desde_js(...)` | Inmediato; la página reintenta encontrar el canal 50 veces cada 100 ms al cargar | Si Qt no trae `qwebchannel.js`, Ónix inyecta el suyo desde `ui/`. Sin canal, la isla se ve pero sus botones no hacen nada |

## Las rutas HTTP de cada servidor

Los tres servidores son `ThreadingHTTPServer` de la librería estándar de Python: un hilo por conexión, sin framework. Cada manejador decide por método y ruta; la autenticación se revisa adentro de cada rama, no en una capa aparte.

**El portal (**`nube/portal.py`**, puerto 8700, escucha en 127.0.0.1)** Es lo único que está en internet con nombre propio: Cloudflare Tunnel le manda onixpin.com a `http://127.0.0.1:8700` (`clientes.py`, `escribir_tunel()`). Por Tailscale se llega con `tailscale serve` en el 9143.

| Método y ruta | Qué hace | Quién puede | Respuesta |
| --- | --- | --- | --- |
| `GET /` | Sin sesión, sin query y sin «OnixApp» en el User-Agent: la página de onixpin.com. Con sesión: 303 a su Ónix. La app de iPhone o un `?para=`: la pantalla de entrar | Cualquiera | 200 HTML o 303 |
| `GET /inicio`, `GET /web` | La página aunque tengas sesión abierta | Cualquiera | 200 HTML |
| `GET /web/<archivo>` | Fuentes e imágenes de `nube/web/`. El nombre debe cumplir `[a-z0-9][a-z0-9._-]{0,80}`, sin `..`, y la extensión estar en `WEB_TIPOS` (.html .ttf .woff2 .svg .png .webp .jpg .ico .webmanifest) | Cualquiera | 200, o 404 «no». Caché de 7 días (`max-age=604800`) salvo el HTML (`no-cache`) |
| `POST /api/invitacion` | Pedir invitación: `nombre`, `correo`, `uso` (escuela, trabajo, negocio, personal, otro), `nota` o `mensaje` (hasta 500), y el campo escondido `sitio` | Cualquiera; 5 por hora por IP | 200 `{ok:true}`; 400 si falta nombre o el correo no pasa `CORREO_OK`; 429 |
| `POST /api/comentario` | Caja de comentarios: `texto` o `comentario` (3 a 2,000 caracteres), `nombre` (80) y `correo` opcional | Cualquiera; 8 por hora por IP | 200, 400 o 429 |
| `GET/POST /entrar`, `/registro`, `/verificar`, `/dos-pasos`, `/olvide`, `/restablecer`, `/cuenta/*` | Cuentas: scrypt, código por correo, TOTP, recuperar contraseña | Con `_frenado()` (8 fallos por IP en 15 min) y el freno por cuenta | HTML; 303 a su Ónix con `/entrar?sesion=` firmada |
| `GET /google`, `/google/vuelta`, `/apple`, `/continuar` | OAuth de Google; el pase de un solo uso de la app de iPhone | `state` guardado en la base; el pase pide el secreto `v` | 303 |
| `GET /conectar/google\|spotify`, `/spotify/vuelta` | Que un cliente le dé permiso a su Ónix de leer Google o Spotify | Spotify solo a los slugs de `secretos/spotify.json` (`spotify_permitido`) | HTML |
| `GET /api/conexion/token\|estado\|quitar` | La Ónix de un cliente pide un token corto (1 h) de Google o Spotify | El token del relevo del cliente, en la query (`?token=`) | JSON; 401 sin token |
| `GET /salud` | ¿Vive? | Cualquiera | `{ok:true}` |

Encabezados de la página pública: `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` y `Referrer-Policy: no-referrer`. La CSP permite JavaScript en línea porque la página trae su código adentro; lo que corta es cargar código o mandar datos a otro dominio. Las páginas del portal llevan `Cache-Control: no-store` y `X-Frame-Options: DENY`.

**Tu nube (**`nube/servidor.py`**, puerto 8780)**

| Rutas | Quién puede | Para qué |
| --- | --- | --- |
| `GET /salud`, `GET/POST /entrar`, `/descargar/*`, `/sw.js`, íconos y manifiesto | Cualquiera que llegue al puerto | Entrar, el instalador y la actualización (solo código), el service worker |
| `GET /`, `/app/*`, `/api/datos`, las de la biblioteca | Galleta `onix_panel`. Los POST además piden `X-Onix: 1` y Origin igual al Host (`_misma_pagina`) | La app y el panel |
| `/api/latido`, `/api/eventos`, `/api/compartido`, `/api/pc`, `/api/tunel/*`, `/api/foto_pc`, `/api/pendientes_pc`, `/api/grabaciones/subir`, `/api/push`, `/api/pin/wg`, `/api/walkie/*`, `/api/mcp` | `Authorization: Bearer` con el token de la nube (`_token_ok`) | Las compus y la Ónix de la nube |
| `POST /mcp/<clave>` | La clave en la ruta, comparada con `hmac.compare_digest`; si falla, 1 s y 404 | El conector de claude.ai |
| `GET /api/widget` | Encabezado `X-Widget` con su propia clave (solo lee) | El widget de Scriptable |
| `POST /pin/alta` (5.33) | Sin sesión: un Pin con el código de la app que lleva el nombre de tu nube. 8 intentos por IP cada 10 min | Que un Pin con internet entre al túnel sin el cel de mensajero (`alta_por_codigo` en el puente). El firmware 0.9.10 todavía no la usa |

En la nube del dueño este servidor escucha en todas las interfaces (`ONIX_HOST` vacío = `0.0.0.0`); lo que lo deja fuera de internet es el firewall: las reglas de Oracle y la regla de iptables que acepta todo lo que llega por `tailscale0` (`instalar_servidor.sh`). En los clientes, `ONIX_HOST=127.0.0.1`.

**El puente (**`nucleo/pin.py`**, TCP 8766 y UDP 8769)**

| Rutas | Quién puede | Notas |
| --- | --- | --- |
| `GET /pin/hola` | Cualquiera en la red | Solo contesta `{"onix":1}`: sirve para que el Pin encuentre a tu PC |
| `POST /pin/vincular` | Un Pin nuevo con el código de 6 números de la app | Antes de tener token; 5 intentos por código, 15 min |
| `/pin/*` (estado, voz, evento, grabación, audio, imagen, firmware, walkie, app) | `X-Onix-Token` desde tu Wi-Fi, o la llave del túnel de ESE Pin desde SU IP 10.77.0.X | Audio, imágenes y walkie aceptan el token en `?t=` porque el reproductor del Pin no manda encabezados |
| `/cel/*` | `Bearer` de la app o el token de la casa, y además la IP debe ser loopback o Tailscale (`_de_confianza`) | Nunca desde 10.77.0.0/24. Si no, 403 «Eso solo entra por Tailscale» |
| UDP 8769 | Cualquiera que mande «ONIX?» | Contesta `{"onix":1,"puerto":8766,"nombre"}` solo a IPs privadas que no son de Tailscale |

El puente escucha en `0.0.0.0` por defecto (el Pin le habla por tu Wi-Fi); en la nube de un cliente, `ONIX_PUENTE_HOST=127.0.0.1` y un segundo oído solo en 10.77.0.1 para el túnel. Cinco tokens malos en 10 minutos dejan a esa dirección 30 minutos fuera (429 con `Retry-After`), y cada intento malo tarda 1 s.

## La isla y Python: QWebChannel

La isla es una página local (`ui/index.html`) dentro de un `QWebEngineView` de PySide6. No hay red de por medio: Qt expone un objeto de Python a la página. En `app.py`, `QWebChannel.registerObject("puente", cerebro.puente)`; la página hace `new QWebChannel(qt.webChannelTransport, ...)` y guarda `c.objects.puente`. Los dos lados se mandan un solo texto JSON con un campo `tipo`.

1. **De la página a Python.** `mandar(o)` llama al slot `Puente.desde_js(str)` (`@Slot(str)`). Ese slot corre en el hilo de Qt, así que todo lo que puede tardar (botones de música, actualizar) lo manda a un `threading.Thread` para no trabar la ventana.

2. **De Python a la página.** Cualquier hilo llama `Puente.enviar(**datos)`, que emite la señal `a_js`. Como la señal está conectada a un método de la ventana, Qt la entrega en el hilo de la interfaz y ahí se corre `runJavaScript("window.recibir && window.recibir(...)")`. Así ningún hilo de Ónix toca la ventana directo.

3. **Si el canal no llega.** La página intenta encontrar `qt.webChannelTransport` 50 veces cada 100 ms. En Windows y Mac, si PySide6 no carga su `qwebchannel.js`, Ónix inyecta el de `ui/` con un `QWebEngineScript` al crear el documento, y a los 6 s escribe en el log si la página ve el canal.

| Mensaje | Sentido | Campos | Qué pasa |
| --- | --- | --- | --- |
| `tarjeta` | Python → página | `tipo_tj`: `lista` (`items`), `musica` (`titulo`, `texto`, `portada`), `dato` (`valor`, `etiqueta`), `clima` (`temp`, `maxi`, `mini`, `ciudad`, `descripcion`) | `tarjeta(m)` la dibuja debajo de la respuesta. Se borra sola cuando la isla pasa a escuchando, siguiendo, oyendo o pensando (otra orden) |
| `medios` | página → Python | `que`: `anterior`, `pausa` o `siguiente` | Los botones de la tarjeta de música. En otro hilo: primero `spotify.control(que)` (la API) y, si no se pudo, las teclas de medios del sistema (`A.medios`) |
| `color` | página → Python | `color`: `lila`, `orquidea`, `chicle` o `perla` | `Cerebro.cambiar_color` ignora cualquier otro valor, guarda `color_isla` en config.json y llama `aplicar_apariencia()` |
| `apariencia` | Python → página | `tema`, `tamano`, `mostrar`, `color` | `ponerColor()` cambia el color de reposo; un color viejo pasa por `COLOR_VIEJO` |
| Otros de la página | página → Python | `orden`, `permiso`, `escuchar`, `cancelar`, `alarma`, `sesion_quitar`, `walkie`, `actualizar`, `mover`, `link`, `listo` y otros | Cada uno es una rama del `if` de `desde_js`. Un link solo se abre si empieza con `http://` o `https://` |

De dónde sale una tarjeta: después de cada acción del cerebro rápido, si su tipo está en `_CON_TARJETA` (`agenda`, `entregas`, `recordatorio`, `spotify`, `spotify_reproducir`, `correo`, `clima`, `dolar`), `_pin_resultado(acc, r, _IslaPantalla(puente))` corre en otro hilo. Es la misma función que arma las pantallas del Pin; `_IslaPantalla.mostrar()` solo deja pasar `lista`, `musica`, `dato` y `clima`, quita los segundos de pantalla y descarta una portada que no sea `https://`. La página pasa cada texto por `esc()` (escapa `&`, `<`, `>`, comillas dobles y, desde el 25 de octubre, la comilla simple, porque la portada va dentro de `url('...')` en un atributo `style`) antes de meterlo al HTML.

## Por qué así: las decisiones de red y lo que se descartó

### Un solo puerto que recibe desde internet: WireGuard

### Cloudflare Tunnel para lo público (onixpin.com)

La página, el portal y las apps de los clientes tienen que abrir en cualquier navegador, sin Tailscale. En vez de abrir el 443 en Oracle y poner un proxy con certificado, `clientes.py mudar --dominio onixpin.com` instala `cloudflared` (del repositorio de Cloudflare, firmado), escribe `/etc/cloudflared/config.yml` con una regla por nombre (el dominio va a `http://127.0.0.1:8700`, cada `slug.onixpin.com` al puerto de ese cliente, y lo que no coincide recibe `http_status:404`) y registra los nombres en el DNS de Cloudflare con `cloudflared tunnel route dns`. El navegador negocia TLS con Cloudflare; de `cloudflared` al portal es HTTP dentro de la misma máquina. Lo que eso implica, dicho claro: Cloudflare ve el tráfico en claro (termina el TLS), y si `cloudflared` o el servidor se caen, onixpin.com no contesta. Tu propia Ónix (la del dueño) no se publica: se queda en Tailscale.

Como todo lo público llega desde 127.0.0.1, la IP real se toma con cuidado (`_ip()` del portal): solo si la conexión viene de la misma máquina se lee `X-Forwarded-For`, y de ahí el ÚLTIMO valor, el que puso el proxy; el primero lo escribe quien sea. Antes se tomaba el primero y cambiándolo en cada intento uno se brincaba el freno por IP.

### Los formularios de onixpin.com: freno sin captcha

`POST /api/invitacion` y `POST /api/comentario` no piden cuenta, así que el código pone cuatro frenos: un campo escondido (`sitio`) que una persona no ve y un robot llena (si trae algo, se contesta `{ok:true}` y no se guarda nada, para que el robot no aprenda); un tope por IP en una lista en memoria de la última hora (5 invitaciones u 8 comentarios, contando las dos cosas juntas); el cuerpo se lee hasta 20,000 bytes y cada campo se recorta; y la invitación se guarda con el correo como llave primaria, así que pedirla otra vez solo la actualiza y no manda otro aviso. Cada invitación nueva y cada comentario mandan un correo a `avisos_a()` (lo que diga `secretos/correo.json`, o hola@onixpin.com) en un hilo aparte, para no hacer esperar a quien llenó el formulario.

Lo que no hay: captcha, revisión del contenido ni un tope global. La lista por IP vive en memoria y se borra al reiniciar el portal, y alguien con muchas IPs puede llenar la tabla o el buzón de avisos. CORS no es un freno contra robots (un script no manda Origin): solo decide qué páginas de otro dominio pueden LEER la respuesta. La página de onixpin.com llama a la misma dirección (`fetch(f.dataset.api)` con ruta relativa), así que no lo necesita; existe para una versión de la página hecha en Webflow.

### Spotify: la API para buscar, la app local para tocar

### Tailscale en vez de abrir puertos

### Long polling en vez de WebSockets o MQTT

### Los clientes preguntan en vez de recibir

Con la PC del dueño, la nube le abre conexión por Tailscale a su puerto 8766. Con un cliente no se puede: su PC entra a Tailscale con el servidor compartido, y ese acceso «solo funciona de la PC hacia el servidor, no al revés» (`nucleo/tunel_pc.py`). Por eso su PC pregunta sin parar a `/api/tunel/esperar` y en la nube un relevo escucha en 127.0.0.2 (127.0.0.3 para su otra compu) con el puerto de su puente: para el resto del código, esa es «la IP de tu PC». Lo que se le manda ahí se forma, la PC lo recoge, lo hace con su propio puente y regresa la respuesta a `/api/tunel/respuesta`. Nada nuevo queda abierto: la PC ya salía hacia su nube con su latido. Lo mismo pasa con los cambios de la app: la PC de un cliente los trae con `/api/foto_pc` y `/api/pendientes_pc` cada 30 s (`claves_cel.traer_http`).

### WireGuard en el ESP32 y no TLS

### HTTP para subir grabaciones desde la Mac, no ssh ni rsync

La sincronización por ssh (`nube_grabaciones.sincronizar`) solo corre en Windows y solo en la PC que tiene la llave SSH del servidor (`EV.nube_por_ssh()`: la del dueño, la que usa el puerto 8780). La Mac y las PCs de clientes no la tienen y no deben tenerla: con su token solo pueden hacer lo que permite la API. Por eso `subir_http()` manda la carpeta como tar.gz por la misma conexión que el latido, con el mismo `Bearer`, y la nube revisa que todo el paquete viva dentro de una sola carpeta con ese nombre antes de extraerlo (`recibir_http`, `_extraer_seguro`).

### Un solo puente HTTP en la PC para el Pin, la app y la nube

El puerto 8766 es el único que la PC abre hacia afuera. Un solo manejador decide por ruta y por origen: `/pin/*` con el token de la casa desde tu Wi-Fi (o la llave del túnel en la nube), `/cel/*` solo desde Tailscale o la misma PC (el token del Pin viaja sin cifrar por el Wi-Fi y alguien en un hotel lo podría copiar), y lo que llega del túnel nunca tiene los poderes de la app (`_ok_token`, `_ok_tunel`). Un solo lugar cuenta los tokens equivocados y bloquea. Y como la nube corre el mismo `pin.py` con `ONIX_NUBE`, el Pin le habla igual a tu PC que a tu nube.

### Tokens Bearer para las máquinas, galletas para el navegador

### Por qué el iPhone abre Google en Safari

Google no deja entrar con su cuenta desde adentro del navegador de una app (`nube/portal.py`: «Google no deja entrar desde adentro de una app»). La app abre Google con el plugin Browser (Safari encima de la app) y, al terminar, el portal la regresa con `onix://entrar`. El problema es que la galleta que se puso en Safari no le sirve a la app, y que otra app podría registrar `onix://`. La solución copia la idea de PKCE: antes de abrir Safari la app guarda un secreto al azar de 32 bytes y manda solo su SHA-256 (`cc`); el portal crea un pase de 2 minutos y de un solo uso (`/continuar?t=`), y solo lo acepta si llega con el secreto (`v`) cuyo SHA-256 es ese `cc`. Quien se robe el `onix://` no tiene el secreto.

## Cuatro recorridos de punta a punta

### a) Le hablas al Pin con tu PC apagada

1. La tarea de red del Pin (`tarea_red`) prueba tu PC con `pc_responde()`: un connect TCP al 8766 que se rinde a los 800 ms. No contesta, así que la busca: UDP 8769, la puerta de enlace y la red /24. Esto se repite cada 20 s.

2. Al tercer fallo, si el túnel se puede usar, `tunel_subir(8000)` abre WireGuard: saludo por UDP 51820 a la IP pública de tu nube, con la llave privada del Pin. Desde ahí `base()` es `http://10.77.0.1:8766` y `tok()` es la llave del túnel. Cada 25 s sale un keepalive.

3. Mantienes la corona y hablas. El Pin junta PCM de 16 bits a 16 kHz y `enviar_voz()` hace `POST /pin/voz` con `X-Onix-Token`, `X-Onix-Rssi` y `X-Onix-Viendo` (espera hasta 30 s).

4. En la nube, iptables deja pasar el paquete porque es TCP 8766 a 10.77.0.1. El puente ve que llegó por el túnel (`_del_tunel`) y `_ok_tunel` revisa: que sea `/pin/*`, que la nube del Pin esté prendida en Ajustes y que la llave sea la de ESE Pin desde SU IP.

5. `recibir_voz()` transcribe con `transcribir_sin_oido()`: Groq por HTTPS (15 s) y, si falla, el Whisper del servidor.

6. La orden entra a `a_la_orden()`. Si el cerebro rápido no la entiende, Jarvis le pregunta a Claude (Agent SDK, HTTPS). Si es algo que solo se hace en tu PC (abrir una app, tu pantalla), queda como encargo y te pregunta al prenderla.

7. La respuesta se vuelve MP3 (`nucleo/tts.py`: Azure, Edge o Piper) y el estado del puente cambia: `audio=/pin/audio/ID.mp3`, ojos y texto, y sube `v`.

8. La consulta larga del Pin (`GET /pin/estado?v=N`) regresa en ese momento. El Pin baja el MP3 con `?t=` por el túnel y lo reproduce.

9. Cada 60 s el Pin vuelve a probar tu PC. En cuanto contesta, `salir_de_la_nube()` y todo vuelve a tu Wi-Fi.

### b) Abres la app de iPhone desde cero hasta ver Inicio

1. iOS abre la app: pantalla de arranque de 900 ms y un WKWebView que carga `server.url`, el portal (`https://` el dominio .ts.net del servidor, puerto 9143; `tailscale serve` lo pasa a 127.0.0.1:8700). El WebView agrega `OnixApp` al User-Agent y solo puede navegar a ese nombre (`allowNavigation`).

2. `bloqueo.js` tapa la pantalla y pide Face ID (`NativeBiometric.verifyIdentity`, con el código del cel de respaldo) si saliste de la app o pasó más de un minuto. Esto es local: no viaja nada.

3. `GET /` al portal con la galleta `onix_portal`. Si la sesión sirve, `entrada_a_su_app()` firma `correo|vence|azar` con HMAC-SHA256 y el secreto de tu Ónix (vence en 300 s) y contesta 303 a `https://tu-ónix/entrar?sesion=...`. Si no hay sesión, entras con correo y contraseña (scrypt, código por correo, 2FA) o con Google.

4. El servidor de tu Ónix revisa la firma, que no haya vencido, que no se haya usado y que el correo sea tuyo (`sesion_del_portal_ok`). Contesta 303 a `/` con `Set-Cookie: onix_panel=...` (180 días, HttpOnly, SameSite=Lax, Secure).

5. `GET /` regresa `app.html` en gzip con su ETag. La segunda vez el WebView manda `If-None-Match` y recibe 304: la abre de su memoria.

6. Inicio pide a la vez `/app/latidos` (rápido, de SQLite), `/api/datos?dias=7` (eventos y latidos), `/api/lista` (la última grabación, a la biblioteca en 8768) y `POST /app/inicio` (timers y alarmas, al puente). Cada parte se pinta al llegar; si alguna contesta 401, la app recarga y vuelve a pedir entrar.

### c) Grabas una clase en la Mac y aparece en Grabaciones del cel

1. Ónix en la Mac graba, transcribe con su Whisper y hace las notas con Claude. La carpeta queda en `~/Desktop/Ónix/Clases y juntas/<nombre>`.

2. Como la Mac no es Windows con SSH, `nucleo/grabadora.py` llama `NG.subir_http(destino)`.

3. `subir_http()` arma en memoria un tar.gz con todos los archivos de la carpeta (sin enlaces ni ocultos), todos bajo `<nombre>/`.

4. `POST /api/grabaciones/subir?nombre=...` a tu nube, con `Bearer` y `Content-Type: application/gzip`, por `NS.abrir` (http solo a la IP de Tailscale), con hasta 900 s.

5. `nube/servidor.py` revisa el token y el tamaño (hasta 600 MB) y lo reenvía a `127.0.0.1:8766/cel/grabaciones/subir` con el mismo `Bearer` (300 s).

6. El puente de la nube solo lo acepta con `ONIX_NUBE` y como app (`_es_app`). `recibir_http()` revisa que el paquete sea una sola carpeta con ese nombre, la extrae y `BI.sincronizar()` la mete a la biblioteca.

7. En el cel, Grabaciones pide `/api/lista` y ya sale. En la PC del dueño llega después, con la vuelta de sincronización por SSH (cada 20 min).

### d) Un Walkie de tu Pin al Pin de un amigo

1. En tu Pin giras hasta la tarjeta Walkie (la dibujó Ónix) y das clic: `GET /pin/app?id=walkie`. Escoges a tu amigo y `_walkie_hablarle()` aparta lo siguiente que digas para él durante 60 s.

2. Mantienes la perilla y hablas: `POST /pin/voz` con PCM. El puente ve que hay alguien apartado y en vez de dárselo a Ónix llama `walkie_mandar()`: menos de medio segundo se tira, sube el volumen y lo arma como WAV 16 kHz mono, hasta 65 s.

3. `POST /api/walkie/mandar?para=ID` a tu nube con `Bearer` (60 s). `servidor.py` lo pasa al conmutador en 127.0.0.1:8770 con `X-Walkie-Cuenta` y `X-Walkie-Llave` de tu Ónix. El conmutador revisa que sean amigos, lo convierte a MP3 (PyAV, libmp3lame) y despierta a quien espera.

4. La Ónix de tu amigo (su PC o su nube) tenía abierta `GET /api/walkie/bandeja?desde=T&espera=20`. La respuesta llega en ese instante.

5. `_walkie_al_dia()` pone la nota en `estado.walkie.pendientes` y redibuja la tarjeta. La consulta larga del Pin de tu amigo (`/pin/estado`) regresa con la tarjeta nueva.

6. Tu amigo da clic en «Oír a...»: su Pin baja `/pin/walkie/audio/ID.mp3?t=...`; su puente lo pide a su nube (`/api/walkie/audio/ID.mp3`), le sube el volumen, lo guarda una hora por si se corta y lo entrega. Luego `POST /api/walkie/oido`.

7. El conmutador borra el MP3 10 min después de oído (o a las 24 h si nadie lo oyó). Los dos Ónix tienen que vivir en el mismo servidor: el conmutador es uno por servidor.

### e) Alguien pide invitación en onixpin.com

1. Su navegador resuelve onixpin.com en el DNS de Cloudflare y abre HTTPS con Cloudflare. Cloudflare lo pasa por el túnel que `cloudflared` ya tenía abierto desde el servidor, y `cloudflared` lo entrega a `127.0.0.1:8700`.

2. `GET /` sin galleta, sin query y sin «OnixApp»: el portal regresa `nube/web/index.html` con su CSP. Las imágenes salen de `/web/<archivo>` con caché de una semana.

3. Llena «Pedir invitación». El JavaScript de la página hace `fetch("/api/invitacion", {method: "POST"})` con el formulario en `application/x-www-form-urlencoded` (misma dirección: no hay CORS de por medio).

4. El portal toma la IP del último `X-Forwarded-For`, revisa el campo escondido, el tope de 5 por hora, el nombre y el correo. Guarda la fila en `solicitudes` (SQLite, `cuentas.db`) y, si es nueva, manda el aviso por SMTP en otro hilo. Contesta `{"ok": true}` y la página enseña que llegó.

5. En el servidor, `clientes.py solicitudes` la lista e `invitar <correo>` la agrega a `secretos/invitados.json` y le manda un correo (`--sin-correo` para avisarle tú). Solo un correo invitado puede crear su Ónix (`invitado()` en `crear_onix`): cada cuenta nueva es un usuario de Linux y dos servicios.

### f) Pides una canción, preguntas qué suena y sale la tarjeta en la isla

2. Con cuenta conectada: búsqueda en la Web API (12 s), `_mejor_pista()`, y en la compu `tocar_cancion(uri, titulo)` la pone en la app local; si no suena, Spotify Connect. Contesta «Poniendo...». Sin cuenta: el token de solo buscar del portal da la URI, se toca igual en la app local y contesta «Ya suena...», o te manda el link.

4. La señal `a_js` cruza al hilo de Qt y `runJavaScript` llama `window.recibir`; `tarjeta(m)` dibuja la carátula y los tres botones.

5. Tocas «siguiente»: la página manda `{tipo: "medios", que: "siguiente"}` por el QWebChannel; Python lo hace en otro hilo con la API de Spotify o, si no hay cuenta, con la tecla de medios. La próxima vez que digas «Ónix», la tarjeta se borra.

## Dónde vive cada secreto

Sin valores: qué tipo de llave existe, quién la crea, dónde se guarda y cómo se cambia. Las rutas de configuración se nombran en general; ninguna llave se imprime en los logs.

| Secreto | Quién lo genera | Dónde se guarda | Cómo se rota |
| --- | --- | --- | --- |
| Token de la casa (`X-Onix-Token`) | La PC al conectar el primer Pin (`secrets.token_urlsafe(24)`) | Config local de la PC; NVS del Pin (`onix_red`); el Atajo del iPhone | `nube\CAMBIAR_TOKEN.bat`: cambia PC y firmware a la vez; luego reconectar el Pin |
| Llave privada WireGuard del Pin | El Pin, una vez (X25519, azar del hardware) | NVS del Pin (`onix_wg`); nunca sale. La nube solo tiene la pública | Quitar el Pin (`pin_wg.py quitar` o «no era mi Pin») y conectarlo otra vez |
| Llave del túnel de cada Pin | La nube al darlo de alta | NVS del Pin; la nube guarda solo su SHA-256 | Igual: quitarlo y conectarlo de nuevo con un código |
| Llave privada WireGuard del servidor | `instalar_wireguard.sh` | `/etc/wireguard`, solo root | No encontré rotación en el código |
| Token de la nube (`Bearer`) | `servidor.py` la primera vez (o `clientes.py alta`) | En el servidor: `nube.json` (600). En la PC: `nube_conexion.json`, solo tu usuario. Llega con el código de 6 números | No encontré un comando para rotarlo |
| Contraseña del panel y galleta `onix_panel` | `servidor.py` o `clientes.py` | `nube.json`; la galleta es su HMAC | Cambiar la contraseña cierra todas las sesiones |
| Clave del conector MCP y clave del widget | `servidor.py` | `nube.json` | MCP: botón en la app (`/app/conector`). Widget: `NUEVA_CLAVE_WIDGET.bat` |
| Llaves VAPID (Web Push) | La nube la primera vez | `nube.json` | No encontré rotación |
| Cuenta del Walkie (id y llave) | El conmutador (`/registrar`) | `nube.json` de cada Ónix | No encontré rotación |
| Contraseñas, 2FA y códigos de respaldo | El portal | `cuentas.db` (solo root): scrypt N=2^17; códigos con una «pimienta» en la carpeta de secretos del servidor | La persona en Tu cuenta; los hashes viejos se suben de N al entrar |
| Google (cliente OAuth y refresh tokens) | Google Cloud; Google al entrar | Cliente: carpeta de secretos del servidor (solo root). Refresh: `cuentas.db` | Al eliminar la cuenta se revoca en Google |
| Gmail del portal (contraseña de app) y a dónde llegan los avisos (`avisos_a`) | El dueño, en Google | `secretos/correo.json` (solo root); si no trae `avisos_a`, los avisos van a hola@onixpin.com | En Google y reemplazar el archivo |
| Spotify | el dueño en el panel de Spotify; Spotify al conectar | PC: `~/.onix/spotify.json` (PKCE, sin secreto). Portal: `secretos/spotify.json` (client id y secreto, y quién puede conectar); refresh de cada cliente en `conexiones` | Desconectar desde la app; el secreto, en el panel de Spotify |
| Claude (token del plan o llave de la API) | Anthropic | Config local de la PC; en la nube su config (llega por SSH con `LLAVE_API_A_NUBE.bat`); clientes: `anthropic.key` de GAMZ | Pegar otra en la app o correr el .bat otra vez |
| Llave de Groq | Groq | `groq.key` junto a la config de la nube; clientes: la de GAMZ | Reemplazar el archivo |
| Gmail de Ónix (IMAP), Pushover y Azure Speech | Google; Pushover; Azure | Gmail: llavero de Windows (`Onix/gmail`). Pushover, Azure y el tema de ntfy: config local | Desde la app o los Ajustes |
| Syncthing | Syncthing (llaves de equipo) y Ónix (clave de su página) | Config de Syncthing en cada compu | Al volver a emparejar |
| Llave SSH de la PC al servidor | el dueño | Su usuario en la PC (solo la PC del dueño) | Fuera de Ónix |
| Token de GitHub (la nube) | el dueño lo pone desde la app | `~/.git-credentials` en la nube; nunca regresa a la app | Ponerlo otra vez desde la app |
| Secreto tipo PKCE del iPhone | La app, 32 bytes al azar por intento | `localStorage` del WebView hasta que regresa | Se usa una vez y se borra |
| Face ID | iOS | Nada se guarda: solo banderas en Preferences (`onix_bloqueo`, `onix_visto`) | No aplica |
