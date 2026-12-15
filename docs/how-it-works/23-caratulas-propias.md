*[Español](../como-funciona/23-caratulas-propias.md)*

# The Pin's own faces

The home screen is the eyes, by default with the time on top and the weather below (with Tu carátula (Your face), whatever you choose and an optional ring). Turning the knob you go through the carousel: first the faces that Ónix sends, in the order set in the app, and at the end the four faces of the Pin itself (`NATIVAS = 4`). A click goes in; holding goes out and takes you back to the face you came in from (`app_origen`), not to the eyes. In 0.9.0 the games were removed: `include/juegos.h` no longer exists.

| Face | Where it comes from | When you click it |
| --- | --- | --- |
| Timer (if one is running), Grabación (Recording), Música (Music) | Ónix, only while they apply | Música: next, previous, pause and PC volume (each step is 2%; turning fast, 3 at a time) |
| Hora, Clima, Agenda, Entregas, Notificaciones (Time, Weather, Calendar, Assignments, Notifications) | Ónix, the ones you picked in the app | The full list; clicking a row shows its detail, and when you close it you go back to the list, on the same row |
| Walkie | Ónix (the cloud switchboard) | The voice notes you have not heard and who to talk to |
| Uso de Claude, Monedas (Claude usage, Currencies) | Ónix | Session and week with when they reset to zero; how much each currency you picked is worth |
| Correo, Pendientes, Acciones (Mail, To-dos, Stocks) | Ónix, off by default | Unread and from whom; upcoming reminders; price and change of the day |
| Timer | Pin (`app_timer`) | You turn the minutes (steps from 1 to 120, `TIMER_PASOS`), click, turn the seconds 5 at a time, click and it starts |
| Alarma (Alarm) | Pin (`app_alarma`) | You turn the hour, click, turn the minutes 5 at a time, click and it is set |
| Timers y alarmas (Timers and alarms) | Pin and Ónix (`avisos`) | The ones you have set; a click asks for another one to cancel («Clic otra vez para cancelar», "Click again to cancel") |
| Configuración (Settings) | Pin (`app_config`) | The 22 rows below |

*Timer, with one running · Alarm, with one set · Timers and alarms · Settings · Setting a timer · Setting an alarm · Canceling asks for another click · The value under the name · Picking the eyes · Restart*

*Renders of firmware 0.9.0 in a simulator of the 240 × 240 screen.*

## How it is built

- `AppModo` says which face you are in internally: `APP_NADA`, `APP_LISTA`, `APP_TIMER`, `APP_ALARMA` or `APP_CONFIG`.
- `abrir_app()`, `clic_app()`, `salir_app()` and `paso_corona()` hand the click and the turn to the right one. If you do not touch it for 30 s, it exits on its own.
- `dibujar_nativa()` draws the face from the outside: its name in `LT_TITULO_B` and, if something is running, the live value on top in Plex Mono. For Timer it is the time left, for Alarma the time of the next one, and for Timers y alarmas how many there are («Nada puesto», «1 puesto», «2 puestos»: "Nothing set", "1 set", "2 set").
- Ónix's lists arrive through `/pin/app` and are saved in `cache_apps`: the second time they show up instantly and get updated in the background. The cancel lists are always requested fresh, so a timer that already rang does not show up.
- **Lists open with a click** (0.7.9, 0.8.0 and 0.9.2). On the faces that have a list behind them (`carat_con_lista()`: tasks, calendar, to-dos and assignments), turning goes to the next face, like on the others; a click opens the list, the knob scrolls through it, and when you go past the last row you move on to the next face. Up to 0.9.1 turning went into the list and you had to scroll through all of it to reach the next face. When you pick a row, Ónix shows its detail and the Pin saves where you came from (`regresar_lista`, `regresar_idx`, 3 minutes) to take you back to that row when you close it.
- Timer and Alarma do not talk to Claude: the Pin sends `{"tipo": "timer", "min": 1, "seg": 30}` or `{"tipo": "alarma_nueva", "h": 7, "m": 0}` and the bridge turns it into a command that Ónix solves with its local patterns.
- Picking a row sends `{"tipo": "elegir", "app", "i"}`; closing a screen sends `{"tipo": "cerrar", "id"}` and, if it was the timer or alarm that is ringing, Ónix turns it off.
- Setting the time or the duration uses `numeros_campos()`: the two fields with big numbers, the one you are changing bright and with a little line under it, and the other one dimmed. No blinking.

## Settings, row by row

It is a list of rows (`FilaConfig` in `include/configuracion.h`). What you change here is saved on the Pin and wins over whatever Ónix says in Ajustes (Settings). Turning scrolls through the list or changes the value you are editing; a click turns something on, off or goes into editing, and another click saves.

| Row | What it does |
| --- | --- |
| Salir (Exit) | Goes back to the carousel |
| Ojos, Color de los ojos (Eyes, Eye color) | Five shapes and six colors; as you turn you see how they look, in big |
| Brillo (Brightness) | From 1 to 10; you see it right away |
| Manos libres (Hands-free) | Listen all the time and answer to «Ónix» without pressing anything |
| Respuestas en pantalla (Answers on screen) | Lives in Ónix: the Pin tells it with a `config` event |
| Hora, Clima, Modo noche (Time, Weather, Night mode) | What goes above and below the eyes, and whether it lowers the brightness at night |
| Volver a los ojos (Back to the eyes) | 5, 10, 30, 60 or 300 s (`VOLVER_OPC`) |
| Dormir (Sleep) | 1, 5 or 10 minutes, or never (`DORMIR_OPC`) |
| Voltear pantalla, Invertir perilla (Flip screen, Reverse knob) | For however the Pin ended up assembled |
| Centrar pantalla (Center screen) | Shifts the image up to 12 px sideways and up and down, with a ring and a cross as a guide |
| Switch de mute (Mute switch) | Normal, reversed or no switch |
| Wi-Fi, IP | Display only: the signal in dBm and the Pin's address |
| Conectado a (Connected to) | Which computer it talks to, or «tu nube» ("your cloud") through the tunnel; «nadie» ("nobody") if it has gone a minute without answering |
| Batería (Battery) | The percentage, or «sin medidor» ("no gauge") |
| Nube (Cloud) | The tunnel to your cloud: yes, no, connected, not connected or not included |
| Conectar a otro Wi-Fi, Reiniciar el Pin (Connect to another Wi-Fi, Restart the Pin) | They ask for a second click within 4 s to confirm |
