*[English](../how-it-works/01-como-encaja.md)*

# Cómo encaja todo

Ónix no vive en una sola compu. Son cinco piezas que se hablan entre sí: tus compus (la PC con Windows, la Mac y las que agregues), la nube, la app del cel, el Ónix Pin y Claude. Este capítulo dice quién le habla a quién; los demás entran a cada pieza.

- **Tus compus** corren el mismo `app.py` con el mismo `nucleo/`: la isla en la pantalla, el oído, Whisper y las herramientas.
- **La nube** es un servidor con Linux. Ahí corren `nube/servidor.py` (tu app y el registro de tus compus), `nube_onix.py` (la Ónix sin isla, que atiende si no hay compu prendida) y `nube/portal.py` (las cuentas de onixpin.com, los cobros y la página pública).
- **La app del cel** es una página hecha con React (`app_cel/src/`) que también va dentro de la app de iPhone (`app_ios/`, Capacitor).
- **El Ónix Pin** graba, dibuja y manda clics. Lo demás lo hace la compu o la nube.
- **Claude** entra por el Claude Agent SDK, y solo cuando el cerebro rápido no entendió la orden.

El código de Python son unas 76,000 líneas: `app.py` (7,103), `nucleo/` (117 módulos, 52,730, más 1,074 de `nucleo/video/`) y `nube/` (33 archivos, 15,304). La app del cel son unas 15,600 líneas de JSX, JS y CSS en `app_cel/src/`, y el firmware del Pin 3,815 líneas en `src/main.cpp` más sus `include/`. Las cuentas son de `wc -l` sobre la versión 5.77 de Ónix (rama `main`) y la 0.9.10 del Pin, al 27 de noviembre de 2026.

*Las flechas salen de quien abre la conexión. Nadie le abre conexión al Pin: él pregunta. Claude entra solo si el cerebro rápido no entendió la orden.*

## Quién habla con quién

| De → a | Cómo | Para qué |
| --- | --- | --- |
| Compu → nube | `POST /api/compu` cada 15 s, más `/api/latido` y `/api/eventos`, con el token de la nube (`nucleo/eventos.py`, `nucleo/compus.py`) | Decir que está prendida y qué puede hacer, y saber si le toca atender |
| App → nube | https a `nube/servidor.py`, rutas `/app/*`, con una sesión por dispositivo (`nube/seguridad_app.py`) | Todo lo de la app |
| Nube → la compu que atiende | Las rutas `/cel/*` del puente (`nucleo/pin.py`, puerto 8766). Si no le llega directo, por el túnel en el que la compu pregunta (`nucleo/tunel_pc.py`) | Lo que pides en la app y solo vive en la compu: pantalla, ajustes, firma |
| Nube → cel | Web Push desde `servidor.py`; los avisos los arma `nucleo/al_cel.py` | Avisos, permisos con botones y alarmas |
| Pin → compu | HTTP en tu Wi-Fi a `/pin/*` (puerto 8766), cada petición firmada con HMAC. La encuentra con un paquete UDP al 8769 | Voz, carátulas, botones, firmware |
| Pin → nube | WireGuard por UDP 51820; adentro solo llega a `/pin/*` | Cuando no hay compu en tu Wi-Fi |
| Claude Code → compu | HTTP local en 127.0.0.1:8765 | Hooks, permisos y barra de estado |
| Compu o nube → Claude | Claude Agent SDK | Lo que el cerebro rápido no entendió |

Ya no hay Telegram. Desde principios de noviembre todo lo que Ónix te manda llega a la app: `nucleo/telegram.py` y `nube/telegram_relevo.py` se borraron y su lugar lo tomó `nucleo/al_cel.py`.

## La regla de quién contesta

Antes era «la PC y, si no late, la Mac». Ahora puedes tener las compus que quieras y la nube decide (`docs/compus.md`):

1. Cada instalación tiene un id estable en `~/.onix/compu.json`. Cada 15 s le manda a la nube `POST /api/compu` con su nombre, sistema, versión, si tiene el Pin cerca y qué puede hacer (ffmpeg, Whisper, tarjeta de video, WhatsApp). La nube las guarda en la tabla `compus`, hasta 20.
2. Atiende la primera prendida (la que latió hace menos de 45 s) en el orden que pongas en App › Tus compus. Las que no acomodaste van como antes: Windows primero y luego por antigüedad. La respuesta de `/api/compu` le dice a cada una si le toca.
3. La que atiende late como «pc». Por eso la app, el Pin y el Atajo le llegan sin saber que cambió, y es la única que suena alarmas y recordatorios (`Subidor.puede_sonar`).
4. Las demás laten como «segunda» y quedan de relevo, en ese orden.
5. Con todas apagadas atiende `nube_onix.py`, y el Pin entra por WireGuard.

| Situación | Quién atiende | La app y el Pin |
| --- | --- | --- |
| Varias compus prendidas | La primera en tu orden | Le llegan a esa; en App › Tus compus puedes ver las demás |
| La primera se apaga | La siguiente prendida, cuando la primera lleva 45 s sin latir | Siguen igual, con la que tomó el lugar |
| Todas apagadas | `nube_onix.py` | La app habla con la nube; el Pin, por el túnel |
| Una compu con una nube vieja | La regla de antes | Si `/api/compu` contesta 404, la compu sigue con el latido de siempre |

Una compu nueva se agrega desde App › Tus compus › Agregar compu, que da un código de 6 números (10 minutos, un solo uso). En la compu nueva se corre `VINCULAR_COMPU.command` (Mac) o `VINCULAR_COMPU.bat` (Windows) con la dirección y el código, y la nube le da su token y los ajustes que no son de esa compu.

## Qué tan al día está cada capítulo

Este documento se escribió con la versión 4.16 (25 de octubre de 2026) y se revisó el 20 de noviembre contra el código de la 5.20 de Ónix y la 0.9.0 del Pin. El 21 de noviembre se le agregó lo de la 5.21 a la 5.24, que está en «De la 4.16 a la 5.24». El 27 de noviembre, lo de la 5.25 a la 5.77 y del Pin 0.9.1 a la 0.9.10, que está en «De la 5.25 a la 5.77»; ese día también se pusieron al día los conteos y los capítulos que esos cambios tocan. No todos los capítulos se revisaron igual, y conviene saberlo antes de confiar en un número.

| Capítulos | Cómo se revisaron |
| --- | --- |
| Cómo encaja todo, De la 4.16 a la 5.24, El celular, Claude Code y MCP | Escritos de nuevo con el código de la 5.20, y lo de la 5.21 a la 5.24 con el de la 5.24 |
| De la 5.25 a la 5.77, y lo de usar la compu en «Ónix en la Mac» y «Jarvis» | Escritos el 27 de noviembre con el código de la 5.77 y los mensajes de cada versión |
| El puente del Pin, El firmware del Pin, Las carátulas propias del Pin, El hardware | Revisados renglón por renglón contra el firmware 0.9.0, `nucleo/pin.py`, `nucleo/pin_pantallas.py` y los CONEXIONES del repo. El 27 de noviembre se les agregó lo del firmware 0.9.1 a la 0.9.10 (modo conectar, redes, QR) y las carátulas nuevas de la rama `pin-joya` |
| Los demás | Texto de la 4.16. Se quitó todo lo de Telegram y lo que nombraba archivos o funciones que ya no existen; los conteos de líneas se volvieron a sacar; cada nombre de archivo, función, constante o ruta que queda se buscó en el código de la 5.20 y está ahí. Los tiempos, topes y pasos de esos capítulos no se volvieron a medir uno por uno |

Cada capítulo del último renglón lo dice bajo su título. Lo que cambió después de la 4.16 y esos capítulos todavía no cuentan está junto en los dos capítulos que siguen.
