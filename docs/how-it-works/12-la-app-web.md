*[Español](../como-funciona/12-la-app-web.md)*

# The phone app (web)

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". In November the app changed its colors and font and got new screens (Tu vida, Proyectos, Tus compus, Seguridad: Your life, Projects, Your computers, Security).*

The app is React 18 with Vite 5 and Motion 11, in `app_cel/src` (27 files, about 9,200 lines). With `vite-plugin-singlefile` and a huge `assetsInlineLimit`, it compiles to **a single file** (`dist/index.html`) with the JavaScript, the CSS, the fonts and the images inside; that file is copied to `nube/app.html` and `servidor.py` serves it at `/`.

Why a single file: `servidor.py` has no routes for static files and does not want any, `onix-admin panel` updates the app by copying one file, and the ETag of a single file solves caching without versions in the file names. To test on the PC there is `falso.py`, a server with sample data on 8790; `vite.config.js` sends it `/api`, `/app` and `/panel`.

## How it talks to the server

Everything goes through `api(ruta, cuerpo, tipo)` in `base.js`: `fetch` with `credentials: "same-origin"` (it sends the cookie) and `cache: "no-store"`. If there is a body it is a POST with `X-Onix: 1` and JSON (or whatever type it is told, for audio and files). A 401 reloads the page, which is how you land on the sign-in screen; any other error comes out as the `error` text from the JSON.

| Family | Who answers | Examples |
| --- | --- | --- |
| `/app/*` | `servidor.py`, and it forwards almost everything to the Ónix bridge as `/cel/*`, with `Authorization: Bearer <token de la nube>` (the cloud token) and a timeout per route. | `/app/orden` → `/cel/texto` (70 s), `/app/ajustes` (30 s), `/app/pantalla` (25 s), `/app/sincro` (240 s), `/app/archivo` (180 s), `/app/pin/*`, `/app/walkie/*` |
| `/api/*` for recordings | The Ónix library on 127.0.0.1:8768, with `X-Onix-Llave` (each customer has their own). | `lista`, `grabacion/<id>`, `buscar`, `audio`, `exportar`, `preguntar`, `rehacer` (300 s), `papelera` |
| `/api/*` for the panel | `servidor.py` itself, from `nube.db`. | `/api/datos?dias=7` (1 to 90), `/app/latidos`, `/app/trabajos`, `/app/conector` |
| `/app/walkie/*` | The switchboard on 8770, with this Ónix's `X-Walkie-Cuenta` and `X-Walkie-Llave`. | `amigos`, `bandeja` (waits up to 40 s), `mandar`, `oido` |

**The session.** The cookie is `onix_panel` and its value is `HMAC-SHA256(clave_panel, "onix-panel-v1")` (`galleta_valida`): there is no sessions table, and changing the panel password closes all of them at once. It goes with `HttpOnly` (JavaScript cannot read it), `SameSite=Lax`, `Max-Age=15552000` (180 days) and `Secure` when it came in over https. `Authorization: Basic` with the password is also accepted. Ten wrong passwords in 10 minutes from one IP slow down that IP (and each error takes 1 s): it is limited per address so someone else cannot lock you out.

**Changes only from the app.** Every POST to `/app/*` also requires the `Origin` to be the same host (`_misma_pagina`) and the `X-Onix: 1` header. A foreign page that tries to use your cookie cannot set its own header without the browser asking first (CORS), and `servidor.py` never answers that permission. Passwords (`/app/clave`) go in and never come back; only the server can set the `_reauth` field.

| Limit | Value | Why |
| --- | --- | --- |
| Body of `/app/*` | 600 MB | A two-hour class in m4a fits with room to spare. |
| `/app/archivo` | 50 MB | Photos and documents from the + in the chat. |
| `/app/pantalla` | 64 KB | «Pegar» ("Paste") can bring a long text copied on the phone. |
| `/app/inicio` | 4 KB | They are only tiny commands. |
| `/app/pin/codigo` | 512 B | The code and the mode; the rest is dropped. |
| Walkie from the PC | 6 MB | One minute of audio. |

## The screens

Five tabs at the bottom (Inicio, Grabaciones, Pin, Ónix, Ajustes: Home, Recordings, Pin, Ónix, Settings) and the screens that get pushed on top. It always opens on Inicio.

| Screen | What it has | Where it gets the data |
| --- | --- | --- |
| Inicio | A card with how everything is doing (PC, other computer, Pin, cloud: the eyes are the status), round shortcuts that slide sideways like Control Center, what is coming up (timers, alarms, reminders), commands per day and your plan usage. | `/app/latidos` (fast, on open), `/api/datos?dias=7`, `/api/lista`, `/app/inicio`. Each part is drawn as soon as it arrives; what is coming up is saved in `localStorage` so it shows instantly. |
| Grabaciones | By day, the + to upload an audio, the search that also asks your classes, the ones being processed with their progress, and Reintentar (Retry). | `/api/lista`, `/api/buscar`, `/api/preguntar`, `/app/trabajos` |
| Recording detail | Segments Resumen, Transcripción, Mapa, Repaso and Pendientes (Summary, Transcript, Map, Review and To-dos). Each paragraph and key point carries its **sources**: buttons with the minute where it was said, which open the quote (who, from which minute to which, the text) with Oír and Mandar (Listen and Send). A floating player that highlights the line being played, templates, versions, Word, PDF, Markdown, SRT and Anki. | `/api/grabacion/<id>` and the other library routes; the files are downloaded when the menu opens so the iOS share sheet comes up on the same tap. |
| Pin | Its signal, who it talks to, Conectar un Pin (Connect a Pin), Encontrar (Find), Walkie, Carátulas (Faces), screen and night mode, firmware. | `/api/datos`, `/app/pin/*`, `/app/caratulas` |
| Ónix | The chat: you type, or send a recording or a file with the +. The eyes think while it answers. | `/app/orden` with `desde: "app"`, `/app/archivo`, `/app/grabacion` |
| Ajustes | Your card at the top and groups: Ónix Pin, Alarmas, Avisos, Cuentas (Gmail y Calendar, Canvas, Spotify), Personal, Tus módulos, Conectar (Claude, Tu PC y tu nube, escritorios), Esta app (Alarms, Notices, Accounts (Gmail and Calendar, Canvas, Spotify), Personal, Your modules, Connect (Claude, Your PC and your cloud, desktops), This app). Each row opens a subpage (`PaginaAjuste`). | `/app/ajustes` (from your PC or the copy), `/app/clave`, `/app/push/*` |
| Tu PC remoto (Your remote PC) | Your screen almost live, a tap is a click, pointer mode, zoom, quick keys in a grid of five, paste. | `/app/pantalla` with `compu pc` or `segunda` and `ancho: 1024` |
| Walkie | Contacts with their color, add with QR or code, the chat with a press-and-hold button. | `/app/walkie/*`, long-poll of `bandeja` with `espera=20` |
| Análisis (Analytics) | Like Screen Time: a Hoy, 7 días, 30 días (Today, 7 days, 30 days) selector, a big number, columns per day, channels, commands. | `/api/datos?dias=1\|7\|30` |

**The color of the gomita (the little jelly blob in the island) from the phone.** Ajustes › La isla (Settings › The island) has `ColorGomita` (`app_cel/src/ajustes.jsx`): a `radiogroup` with four swatches, lila `#b39ffb` (lilac), orquídea `#d493f3` (orchid), chicle `#f491cc` (bubblegum) and perla `#e7e2ef` (pearl). Tapping one sends `color_isla` through `/app/ajustes`; on the PC, `nucleo/ajustes_cel.py` validates it with `_uno_de("lila", "orquidea", "chicle", "perla")` (any other value raises `ValueError` and is not saved). The old palette (menta, rosa, durazno, grafito: mint, pink, peach, graphite) was changed because it got mixed up with the gomita's status colors (blue listening, yellow asking, green done, red failed, orange alert, gray asleep). An old value saved in `config.json` is read as chicle if it was rosa, and as lila in any other case.

## Navigation: stacks per tab

`main.jsx` has five tabs and a **stack of screens per tab**, like `UINavigationController`. Each stack is mounted the first time you visit it and after that it is only hidden with `visibility: hidden`: when you come back to a tab it is still where you left it, with its scroll.

- **Pushing a screen** (`Empujada`): a single layer with a `prog` value (1 off to the right, 0 in place) and a shade that darkens the one underneath up to 28%. Going in and going out with the button use **Web Animations** (`element.animate` on `transform` and `opacity`): 420 ms with `cubic-bezier(.32,.72,0,1)` going in and 300 ms going out. Those animations are run by the browser's compositor, not the JavaScript thread; before, it was a Motion spring calculated frame by frame in JS and, since the new screen loads its data when it opens, on the iPhone it stuttered halfway in.

- **Swipe to go back**: here JS is in charge, because the finger is in charge. Only if the finger starts less than 18 px from the left edge and is not on something that drags sideways (segments, chips, the signature); it decides the direction in the first 8 px. If you let go past a third of the width, it finishes leaving in 0.2 s; if not, it comes back with a spring (damping 30, stiffness 400). While you swipe, vertical scroll is blocked with a non-passive `touchmove`, because iOS let the page bounce and you could see it "slide down a tiny bit".

- **Tapping the active tab**: if there are screens on top, it goes back to the root; if you are already at the root and scrolled down, it scrolls to the top; if you are already at the top, it reloads (like pulling). A double tap does not open the same screen twice: only the same key is blocked for 600 ms.

- **Refreshing on its own**: a `tick` that goes up when you come back to the app (if you were away more than 1.5 s), when the network comes back, on `pageshow` and every 60 s with the app on screen. When coming back from another app a repaint is forced with `translateZ(0)` because iOS sometimes left the view blank until you touched something.

- **Typing**: when a box gets focus, `body.escribiendo` is set and the tab bar hides (with the keyboard open it was left floating, cut off). `teclado.js` measures how much the keyboard covers, puts `--kb` on `<html>` and scrolls the list so the box is always visible.

## The components in ui.jsx

`ui.jsx` (527 lines) has the pieces that every screen uses. Each one copies an iOS behavior with concrete numbers, because "it feels native" depends on those numbers.

| Component | How it works |
| --- | --- |
| `Pantalla` | The top bar has three states depending on scroll: **0** transparent (up to 6 px), **1** already solid because the large title passes underneath (6 to 44 px) and **2** with the small title centered (more than 44 px). Without a large title it goes from 0 to 2 at 4 px. That is how it copies the iOS large title without measuring anything. Pull to refresh: on the iPhone it uses the native bounce (negative `scrollTop`) and only draws the eyes in the gap; in other browsers it moves the list with the finger, the first 14 px do not count and after that it gets stiff like a rubber band: `120 × (1 - e^(-(dy - 14) / 150))`. It reloads when you pass 64 px and stays visible at least 0.7 s, so it does not look like it did nothing. |
| `Hoja` | The sheet that comes up from the bottom, with `createPortal` straight to `<body>` so it never gets trapped in a scrolling list. Spring of 32/340. It closes by pulling the little bar (more than 90 px or 600 px/s) or by pulling any part if what is inside is already scrolled to the top (more than 110 px, or fast: more than 40 px at 0.6 px/ms). It decides in the first 8 px whether the finger is going vertical or horizontal, so it does not close when you swipe a row of chips. |
| `Fila` | A `<button>` with icon, title, subtitle, value on the right and chevron. The lines between rows are a 0.5 px `::after` that starts at 16 px (54 with an icon), like in Settings. |
| `Ojos` and `Cara` | Two `rect` with full radius. They blink every 4.2 to 5.7 s (130 ms closed at 12% height); while thinking they blink every 2.6 to 3.5 s and look side to side with looping CSS. With "Reduce Motion" they do not move: they only pulse in opacity. `Cara` without `real` is just the eyes; with `real` it draws the Pin's body. |
| `ProveedorAviso` | A floating notice: it lasts `1800 + 50 × letras` ms (letras = letters), between 3.8 and 7 s. You dismiss it by tapping it or pulling it up (24 px or 300 px/s), like a notification. |
| `Interruptor` | The knob as two ends with different springs: the front one fast (900/38) and the back one slow with bounce (330/17), so it stretches and lands with a "boing". When you press, it already peeks 7 px toward where it is going; you can drag it; if you slide your finger off before letting go, it goes back. |

## The design system: marca.css

Since November `marca.css` (362 lines) goes at the very end and wins over `app.css`, `ios.css` and `vida.css`. The app's colors and font come from there and are not written by hand; what rules is `docs/DESIGN.md`.

- **IBM Plex in three roles:** Sans for everything, Sans Condensed for the big numbers and Mono only in the Pin status.

- **Almost no color:** a single accent, which shows up on the little mark of the active tab and when Ónix is listening. The main button has no color.

- **Lists in rows with a thin line**, buttons of 44 pt or more and nothing cut off with an ellipsis.

- `ios.css` (511 lines) is still underneath, with the sizes and movements copied from iOS: the floating tab bar, the animation curve and the segmented controls.
