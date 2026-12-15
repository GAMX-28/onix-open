*[Español](../como-funciona/04-la-gomita.md)*

# The gomita and the Claude Code sessions

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

The gomita (the little jelly blob in the island) shows up to 4 Claude Code sessions (the most recent ones) with their project, their status and how long they have been going. The statuses come from the hooks: `UserPromptSubmit` and `PostToolUse` = working (coral), a permission or question `Notification` = needs you (yellow), `Stop` = done (green), `SessionEnd` = removed. A session with no signals for more than 3 hours is deleted by itself. On the page side, `estadoClaude()` turns a «trabajando» ("working") session with no signals for 12 min, and a «te necesita» ("needs you") session older than 30 min, down to «en pausa» ("paused").

## The × to remove a session

Up to 5.22 you could only remove sessions that had already finished, and a paused one stayed in the list. Since 5.23 you can remove all of them except two: the one that is working and the one that left something running.

1. `pintarClaude()` in `ui/index.html` draws the `.x` button when the session has an `id` and its status on the page is neither «trabajando» nor «fondo» ("background": it answered and left a command or a subagent running). Those two get an empty `span` so the row does not shift.

2. When you tap it, the row plays the exit animation (`.sale`), after 180 ms the page removes it from its list and redraws, and it sends `{"tipo": "sesion_quitar", "id": ...}` over the channel.

3. `Puente.desde_js` calls `Cerebro.quitar_sesion(sid)`. Python checks it again even though the page already filters it: it does nothing if the status is «en segundo plano» ("in the background"), or if it is «trabajando» and gave signals less than 12 minutes ago (`SESION_SIN_ACTIVIDAD`, the same value the island uses to draw it as paused). If it passes, with `_candado_sesiones` it takes it out of `sesiones` and writes it down in `_cerradas` with the time.

4. If the session was waiting for you, `_soltar_permisos_claude(sid)` removes its permission card along with it. Then `_mandar_sesiones()` sends the correct list back to the page.

5. So it does not come back by itself: `revisar_sesiones_claude()` (which reads the history every minute) skips a closed session if its last activity is not more than 5 s newer than when you closed it. If that session starts working again, the next hook takes it out of `_cerradas` and it shows up again.

**Why not those two?** A session that is working or has something running is live information: if you remove it, the next `PostToolUse` brings it back within seconds. A paused one, a finished one or one that is waiting for you does not change until you write to it or answer it, so removing it only cleans up. One that says working but has gone 12 minutes without signals counts as paused. Test: `tests/test_quitar_sesion.py`.

## Cards under the answer

When a command brings back data with a shape (your schedule, the song, the weather, the dollar rate), the island shows it as a card in `#tarjeta`, under the text of the answer. There is no new code to draw the content: it reuses the code that already built the Pin's screens.

1. In `_procesar_real`, after each action: if `acc.get("tipo")` is in `_CON_TARJETA` (`agenda`, `entregas`, `recordatorio`, `spotify`, `spotify_reproducir`, `correo`, `clima`, `dolar`), it runs `_pin_resultado(acc, r, _IslaPantalla(self.puente))` on another thread so it does not slow down the answer.

2. `_pin_resultado` builds the same data as for the Pin (Google Calendar events, Canvas assignments, pending items, unread emails, the Open-Meteo forecast, the exchange rate) and calls `pin.mostrar(...)`. With `_IslaPantalla`, the album cover goes as the Spotify `https://` URL; for the Pin it is downloaded and saved in `~/.onix/pin/portadas`.

3. `_IslaPantalla.mostrar` drops anything that is not `lista`, `musica`, `dato` or `clima`, removes `segundos` (that is for the Pin) and sends `{"tipo": "tarjeta", "tipo_tj": ..., ...}` over the channel.

4. On the page, `case "tarjeta"` calls `tarjeta(m)`: the list with the time on the left (if the line starts with `HH:MM` or «Todo el día», "All day"), the music card with a 48 px cover and previous, pause and next buttons, and a big data point with its label (for the weather: degrees, city, high and low). All the text goes through `esc()` before going into the HTML, and the cover is only used if it starts with `https://`.

5. The music buttons send `{"tipo": "medios", "que": "anterior" | "pausa" | "siguiente"}`. `Puente.desde_js` only accepts those three values and tries the Spotify API first (`spotify.control`); if there is no account or it fails, `acciones.medios` (on Windows the media key, `VK_MEDIA_*`; on the Mac, AppleScript to Spotify or Music).

6. The card deletes itself when another command starts: when the status `escuchando`, `siguiendo`, `oyendo` or `pensando` arrives, the page calls `tarjeta(null)`.

After «pon X» ("play X"), the music card comes out by two paths. If the answer starts with «Ya suena» ("Now playing") or «Poniendo» ("Putting on"), `_pin_resultado` waits 1.5 s and asks `spotify.actual()` (the API) what is playing: with a connected account it brings back the real name, artists and cover. With no account, `actual()` returns None and the card is built from what the search found (`«Ya suena <canción> de <artistas>»`), with no cover. This second path was added on October 25: before, the card almost never showed up after «pon X».

## The gomita's color

The island's panel has four color dots (`#colores`, a `radiogroup`): lila (lilac), orquídea (orchid), chicle (bubblegum) and perla (pearl). When you tap one, `ponerColor(c)` changes `COLORES.idle` and the CSS variable `--acento` right away (without waiting for Python) and sends `{"tipo": "color", "color": c}`. `Cerebro.cambiar_color` only accepts it if it is in `COLORES_GOMITA`, saves it as `color_isla` in config.json and calls `aplicar_apariencia()`, which sends it back to the page. The same setting is in the Ajustes (Settings) window (`nucleo/ajustes.py`) and in the app (`ajustes_cel.py` validates it with `_uno_de(...)`; `app_cel/src/ajustes.jsx` shows it).

| Color | Light, mid and shadow | Note |
| --- | --- | --- |
| lila (default) | `#efe9ff`, `#b39ffb`, `#6f56d9` | Same as `COLORES.idle`, the usual resting color |
| orquídea | `#f8e8ff`, `#d493f3`, `#9a4fc4` | New |
| chicle | `#ffe8f5`, `#f491cc`, `#c9508f` | Replaces «rosa» ("pink", `COLOR_VIEJO`) |
| perla | `#ffffff`, `#e7e2ef`, `#a29bb2` | Almost white; the gray for «dormida» ("asleep") is darker (`#8b8a92`) |

**Why the palette changed.** The old ones (menta, rosa, durazno, grafito: mint, pink, peach, graphite) got mixed up with the gomita's status colors: blue when listening, yellow when it asks something, green when it finishes, red if it failed, orange for an alert and gray when asleep. If the resting color is already mint green, «listo» ("ready") does not stand out. The four new ones are lilacs, pinks or almost white. So old configurations do not break, `COLOR_VIEJO` (in `app.py` and in `ui/index.html`) translates rosa → chicle, and menta, durazno and grafito → lila; `ajustes_cel.py` does the same when reading. The transition between status colors is interpolated in OKLab so going from lilac to blue does not pass through gray.

## The usage ring and the notice that does not repeat

In the island's bar, `#anilloMini` is a 19 px SVG with two rings: on the outside the 5-hour session (`r=8.8`, 1.7 stroke) and on the inside the week (`r=4.7`, 1.5 stroke at 75 % opacity). `pintarUso` sets `stroke-dasharray` to the percentage of the circumference `2πr` and the color by usage. In a corner, the closed gomita carries the big ring (`#anillo`, viewBox of 64, radii 28.5 and 22) and a third ring for Claude Code (`r=34.5`).

`_avisos_uso` sends a notice to the island and the phone app when crossing 80, 90 and 95 % of the week or 90 % of the session, once per window. Each computer writes down what it already notified in `~/.onix/avisos_uso.json` (anything older than 14 days is deleted), but the PC, the Mac and the cloud read the same usage from the same plan, and the phone notice arrived two or three times. Now:

1. The key is `uso:{k}:{max(nuevos)}:{reinicia // 3600}`: `k` is `semana` or `sesion`, then the highest threshold just crossed, and the time (in Unix hours) when that window resets, which identifies the window.

2. Before sending, `EV.compartido(clave, espera=4)` does `GET /api/compartido?clave=...` to the cloud with the Bearer. If there is already a value, another device sent the notice: it does not send.

3. If there is none, `EV.compartido(clave, 1, espera=4)` writes it down (`POST /api/compartido`, the `compartido` table in `nube.db`, `INSERT OR REPLACE`) and sends the message.

**Limits.** It is "read, then write" in two requests, not an atomic operation: if two devices cross the threshold within the same couple of seconds, both can read empty and both send the notice. And if the cloud does not answer within 4 s, `compartido` returns None and the computer sends the notice anyway: a double notice was preferred over none. The notice on the island does not go through this: each computer shows it on its own screen.
