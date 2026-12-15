# Ónix

<p>
  <img src="docs/img/onix-pin-portada.jpg" width="24%" alt="El Ónix Pin con sus dos ojos en la pantalla redonda">
  <img src="docs/img/onix-pin-arriba.jpg" width="24%" alt="El Ónix Pin visto desde arriba, con la corona y el botón de grabar">
  <img src="docs/img/onix-pin-circuito.jpg" width="24%" alt="El circuito del Pin armado a mano">
  <img src="docs/img/placa-base-v1.png" width="24%" alt="La placa base v1 del Pin en KiCad">
</p>

Ónix es un asistente de voz personal que vive arriba de tu pantalla, en una isla con una gomita que te escucha. Le dices «Ónix» y tu orden, y lo común (abrir apps, música, volumen, recordatorios, WhatsApp) lo hace al instante en tu compu, sin gastar nada; lo que hay que pensar se lo pasa a Claude con acceso a tu compu, y lo sensible te lo pregunta antes. Además tiene una nube propia que te contesta cuando tu compu está apagada, una app para el cel y un wearable, el Ónix Pin, que graba tus clases y te deja hablarle sin sacar el teléfono. Es un proyecto abierto para que cualquier estudiante arme el suyo gratis.

## Qué hace

- **Le hablas o le escribes.** Dices «Ónix» y tu orden, usas un atajo de teclado o le escribes en la isla. La palabra de activación y la transcripción (Vosk y Whisper) corren en tu compu, el audio no sale de ahí.
- **Lo de todos los días sin gastar Claude.** Abrir apps y páginas, YouTube y Spotify, volumen, brillo, ventanas, No molestar, timers, alarmas, recordatorios, el clima y el tipo de cambio.
- **Lo demás con Claude.** Un agente con acceso a tu compu que busca en internet, usa tus archivos y la terminal, arma documentos en Word y recuerda la plática. Lo inofensivo lo hace directo; instalar, borrar, tocar llaves o dinero te sale con **Permitir / Negar**.
- **Clases y juntas.** «Graba la clase» graba tu micro y lo que suena en la compu, lo transcribe en tu compu y te deja el resumen, los pendientes y las fechas en un Word.
- **Escuela y correo.** Tus entregas de Canvas (con el enlace del calendario), Gmail y Google Calendar, y mandar correos desde tu Gmail.
- **WhatsApp.** Mandar mensajes y audios; en Windows, además, leer lo que te llegó sin abrir la app y decirte qué chats no has contestado.
- **Tu navegador.** Con la extensión, abre páginas, busca, llena formularios y compara precios en tu ventana mientras lo ves.
- **Claude Code en la isla.** Te avisa cuando una sesión termina o te necesita, te deja aprobar permisos desde el cel y enseña cuánto uso de tu plan te queda.
- **Tu día.** Gastos y horas por proyecto en Excel, modo enfoque, rutinas, memoria («acuérdate de que...»), dictado y un corrector que respeta cómo escribes.
- **App del cel.** Chat con tu Ónix, avisos con sus botones, alarmas que suenan de verdad (Pushover o ntfy), tus grabaciones con sus notas y los archivos que le pides «al cel».
- **Ónix Pin.** Un pin con pantalla redonda, corona y botón de grabar: graba clases, mantienes la corona para hablarle y enseña carátulas con la hora, el clima o tu siguiente entrega.

La lista completa de órdenes está en [LEEME.md](LEEME.md).

## Cómo está armado

Son cuatro partes. Solo la primera es obligatoria.

1. **Tu compu** (Windows o Mac). Corre `app.py`: la isla, el oído, Whisper, las herramientas y el cerebro.
2. **Tu nube** (un servidor Ubuntu tuyo, puede ser gratis en Oracle Cloud). Sirve la app del cel, guarda tus avisos y contesta cuando ninguna compu está prendida. Sale a internet con tu propio dominio por un túnel de Cloudflare, sin abrir puertos, y para entrar desde fuera pide tu contraseña y el código de tu app autenticadora.
3. **La app del cel.** Una página web instalable (PWA) que sirve tu propia nube en `https://onix.tu-dominio.com`. No pasa por ninguna tienda de apps ni hay que instalar nada más en el cel.
4. **El Ónix Pin.** Un ESP32-S3 con pantalla, micrófono y corona. Le habla a tu compu por el Wi-Fi de tu casa y, si está apagada, a tu nube por un túnel WireGuard.

```mermaid
flowchart LR
  Cel["App del cel (PWA)"] -- "HTTPS (túnel de Cloudflare)" --> Nube["Tu nube (Ubuntu)"]
  Compu["Tu compu (Windows o Mac)"] -- "HTTPS (túnel de Cloudflare)" --> Nube
  Pin["Ónix Pin (ESP32-S3)"] -- "Wi-Fi de tu casa" --> Compu
  Pin -. "WireGuard, con la compu apagada" .-> Nube
  Compu -- "Claude Agent SDK" --> Claude["Claude"]
  Nube -- "Claude Agent SDK" --> Claude
```

## Lo que necesitas

- **Una compu con Windows 10/11 o macOS.** En Linux no hay instalador de escritorio; Linux es para la nube.
- **Claude.** El cerebro de Ónix corre sobre Claude con el Claude Agent SDK, y hay dos formas de conectarlo:
  - **Tu cuenta de Claude.** Instalas Claude Code, corres `claude` una vez e inicias sesión. Ónix piensa con tu plan (Pro o Max; el plan gratis no incluye Claude Code) y no te cobra nada aparte.
  - **Tu propia API key.** La creas en https://console.anthropic.com/settings/keys y la pegas en Ajustes. Se cobra por uso.
- **Internet** para las voces de Microsoft y para Claude. Lo directo (abrir apps, volumen, música) no gasta nada de tu plan.
- **Para la nube (opcional):**
  - Un servidor Ubuntu. En Oracle Cloud puede ser gratis.
  - Un dominio tuyo, unos 10 USD al año (unos 200 MXN). Puedes comprarlo en Cloudflare o en cualquier otro lado.
  - Una cuenta gratis de Cloudflare, donde vive tu dominio y el túnel.
  - Una app autenticadora en tu cel (Google Authenticator, 1Password, Authy o la que uses) para el segundo paso al entrar.
  - No necesitas Tailscale ni instalar nada extra en tu cel o tu compu.
- **Para el Pin (opcional):** sus piezas, unos cuantos módulos que se consiguen en cualquier tienda de electrónica.

## Arranque rápido

1. Instala Claude Code e inicia sesión con `claude` ([guía 1](docs/guias/1-compu.md#1-conecta-tu-claude)).
2. Baja el repo en `C:\dev\onix` (Windows) o `~/dev/onix` (Mac) y corre `INSTALAR.bat` o `INSTALAR_MAC.command` ([guía 1](docs/guias/1-compu.md)).
3. Si quieres la app del cel y que te conteste con la compu apagada, monta tu nube con tu dominio ([guía 2](docs/guias/2-nube-propia.md)).
4. Abre `https://onix.tu-dominio.com` en tu cel, entra y agrégala a la pantalla de inicio ([guía 3](docs/guias/3-app-del-cel.md)).
5. Si te animas, arma el Pin ([guía 4](docs/guias/4-pin.md)).

## Guías

| Guía | De qué trata |
| --- | --- |
| [1. Tu compu](docs/guias/1-compu.md) | Instalar en Windows y Mac, conectar tu Claude, modelos de voz, permisos de la Mac, la extensión, actualizar y quitar |
| [2. Tu nube propia](docs/guias/2-nube-propia.md) | Tu dominio, un servidor gratis en Oracle Cloud, abrirlo con Cloudflare, tu app autenticadora, asegurarlo y conectarlo con tu compu |
| [3. La app del cel](docs/guias/3-app-del-cel.md) | Abrirla en iPhone o Android, agregarla a inicio y qué puedes hacer ahí |
| [4. El Ónix Pin](docs/guias/4-pin.md) | Piezas, armarlo a mano o con la placa base, imprimir la caja, cargarle el firmware y conectarlo |
| [5. Configuración](docs/guias/5-configuracion.md) | Las llaves de `config.json` que sí vas a tocar y los servicios opcionales |
| [6. Problemas comunes](docs/guias/6-problemas.md) | Lo que suele fallar y cómo arreglarlo |

Para ver cómo está hecho por dentro, lee [docs/como-funciona/](docs/como-funciona/). Si quieres ayudar, lee [CONTRIBUTING.md](CONTRIBUTING.md); para reportar una falla de seguridad, [SECURITY.md](SECURITY.md).

## Estructura del repo

| Carpeta o archivo | Qué hay |
| --- | --- |
| `app.py` | La app de escritorio: la isla, el oído, la voz y el arranque de todo |
| `nucleo/` | La lógica, un módulo por tema (`clima.py`, `permisos.py`, `jarvis.py`, `pin.py`...) |
| `ui/` | La isla y la ventana de la biblioteca (HTML que corre dentro de Qt) |
| `nube/` | El servidor de tu nube, sus instaladores y los scripts para subirle código |
| `nube_onix.py` | Ónix en la nube: la que contesta cuando tus compus están apagadas |
| `app_cel/` | El código de la app del cel (React + Vite); se compila a `nube/app.html` |
| `app_ios/` | La misma app envuelta para iPhone con Capacitor (opcional, necesita Xcode) |
| `extension/` | La extensión de Chrome, Brave y Edge para que Ónix maneje tu navegador |
| `lite/` | Ónix Lite: solo la isla con tu uso de Claude y tus sesiones de Claude Code |
| `lentes/` | Una app de iPhone para hablarle a Ónix desde unos lentes con micrófono y cámara |
| `pin/firmware/` | El firmware del Pin (PlatformIO, C++) |
| `pin/caja/` | La caja del Pin para imprimir (STL, 3MF y los scripts que la generan) |
| `pin/placa-base-v1/` | La placa base del Pin en KiCad, con sus Gerbers en `fabricacion/` |
| `tests/` | Las pruebas (`python -m pytest tests`) |
| `herramientas/` | Utilidades: buscar secretos antes de un commit, fijar dependencias, hooks de git |
| `docs/` | Las guías, diseño, estilo de código, fallas conocidas y [cómo funciona cada parte](docs/como-funciona/) |
| `INSTALAR.bat`, `INSTALAR_MAC.command` | Los instaladores de escritorio |
| `config.defaults.json` | Los valores de fábrica; lo tuyo va en `config.json` (no se sube a git) |

## Licencia

El software va con licencia AGPL-3.0 (archivo [`LICENSE`](LICENSE)). El hardware que está en `pin/` (la placa base, el esquemático, los Gerbers y la caja) va con CC BY-SA 4.0 ([`pin/LICENCIA.md`](pin/LICENCIA.md)).

## In English

Ónix is a personal voice assistant that lives at the top of your screen on Windows or macOS. Simple commands (apps, music, volume, reminders, WhatsApp) run locally without any AI call, and everything else goes to Claude through the Claude Agent SDK, with a permission prompt for anything sensitive. Wake word and speech-to-text run on your computer (Vosk and Whisper).

It also has a self-hosted cloud server (Ubuntu, works on Oracle Cloud's free tier) that answers when your computer is off, published on your own domain through a Cloudflare Tunnel with no open ports and a password plus TOTP login, a phone app served by that server as a PWA, and the Ónix Pin, an ESP32-S3 wearable with a round screen that records lectures.

To use it you need your own Claude account (sign in once with Claude Code) or your own API key. The docs are in Spanish; the commands in each guide work as they are. Software is AGPL-3.0, hardware in `pin/` is CC BY-SA 4.0. Support the project: https://buymeacoffee.com/gamzito

---

Diseñado por **Gael Méndez** · México.

Si Ónix te sirvió y quieres apoyar el proyecto: [invítame un café](https://buymeacoffee.com/gamzito).
