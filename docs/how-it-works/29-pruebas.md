*[Español](../como-funciona/29-pruebas.md)*

# Tests to run

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, with the counts up to date and with every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". The tests for things that no longer exist were removed; the Pin ones were adjusted to 0.9.0.*

Do them in this order before showing the prototype or giving Ónix to someone. Each one says what has to happen; if it doesn't happen, the last table says where to look.

## Before you start

| Test | What has to happen |
| --- | --- |
| Restart Ónix with the new changes | The island shows up at the top with the color and size you chose, and onix.log has no errors at startup |
| Leave the new firmware compiled and don't touch the Pin for a minute | The Pin shows «Actualizando» ("Updating") with the marks around the edge, restarts, and /pin/estado has the new build |
| Press the microphone wires in tight and set the screw at three quarters | When you talk to it, the serial monitor shows the level going well above the noise |
| Set the voice mode to brief | Ónix answers in one sentence and the rest stays written |
| Open the browser with the Ónix extension | Ónix opens tabs in your window, not in a separate one. Without the extension (since 5.77) it does the task by using the computer in your browser and tells you to turn the extension on: slower, but it never opens a separate window |
| Run the tests (`pytest`) in the project folder | Your config.json and your onix.log don't change: the tests save to a temporary folder (`ONIX_DATOS_PRUEBAS`, since 5.74) |
| Put on the TV with people talking for 5 minutes | The island doesn't turn blue by itself |
| On Windows, the sound input is Wireless Mic Rx | Not the DJI Hands-Free (that one sounds bad and Ónix can't hear) |
| Have a 1 or 2 MB PDF with an easy name on the desktop | It reaches the phone in seconds, not in a minute |

## The Pin

| Test | What has to happen |
| --- | --- |
| Hold the knob and say «checa mis pendientes de la tarea» ("check my homework to-dos") | It stops listening about 1.2 s after you go quiet; the PC answers and the text shows up on the Pin |
| Look at the home screen | The time above the eyes and the temperature with its little drawing below, with the smooth fonts (on the round one) |
| Configuración › Centrar pantalla (Settings › Center screen) | Turning moves the image; it stays that way after restarting |
| Set a 0:30 timer with the knob | It says Timer puesto ("Timer set"), the countdown shows up around the eyes, it rings on the PC and a click turns it off |
| Set an alarm with the knob and, in Timers y alarmas (Timers and alarms), click twice | It shows up, then Cancelé... ("Canceled...") appears and it's no longer in the list |
| Go into Entregas (Assignments) and pick one | A list with no duplicates; the detail has the title, date and a short summary; Ónix reads it out |
| Turn to Walkie and click it | Your friends show up (or «Agrega a tus amigos en la app», "Add your friends in the app"); pick one, hold the knob and talk: the other person gets it |
| Ask someone to send you a voice note | The face says Walkie (1) with their name; click and it plays through the speaker |
| Turn off the PC (or disconnect it from the Wi-Fi) and wait | The serial shows «me paso a tu nube por el túnel cifrado» ("switching to your cloud through the encrypted tunnel") in less than 10 s; a command to the Pin is answered by the cloud |
| Turn the PC back on | In less than a minute: «Tu PC volvió: regreso con ella» ("Your PC is back: going back to it") |
| Look at the Uso de Claude (Claude usage) face and click it | The current session with its marks around the edge, and the week; inside, when each one goes back to 0 |
| With Spotify playing, click Música (Music) | Cover art in the circle; Siguiente, Anterior and Pausa (Next, Previous and Pause) work; Volumen de la PC (PC volume) goes up and down |
| Hold the knob and talk to it | While it's listening, the whole edge lights up amber |
| Turn the knob while Ónix is talking | The marks around the edge follow the volume and the number shows up below |
| Open a long list and Configuración | The selected item is in the middle, bigger and brighter; nothing gets cut off with an ellipsis |
| Go into Configuración | The brightness changes instantly; Ojos and Color (Eyes and Color) change the little face; Nube (Cloud) says sí ("yes") or conectada ("connected"); Wi-Fi and IP are visible |
| Leave it alone for the Dormir (Sleep) time | Brightness at minimum, two little lines and the time; a click or a turn wakes it up without losing your place |
| Hold the knob and the record button for 3 s | The QR shows up with the password below it. Scan it with the iPhone camera: it joins Onix-XXXX without typing anything and the Pin's page opens (if it joins without a password through Ajustes (the iPhone's Settings), it's not your Pin) |
| On the Pin's page, change Wi-Fi without entering a code | If the Pin is already yours, it says «Wi-Fi guardado» ("Wi-Fi saved") and restarts already connected; a new Pin does ask for the code |
| On the iPhone, join the Pin's network with the Pin far from your saved Wi-Fi | It joins on the first try; «No se puede conectar a la red» ("Unable to join the network") doesn't show up anymore (0.9.10) |
| Look at the Lo último (Latest) face and at a list with a long line | Lo último has what you asked it; in the list the first item is big, nothing gets cut off and no letters overlap |

## The app, the cloud and a customer

| Test | What has to happen |
| --- | --- |
| Log out and log in with email and password from the customer's app | The login screen sends it to the portal (`/api/entrar`) and you're back inside without going through the portal by hand |
| Type the wrong password 8 times | «Demasiados intentos, espera unos minutos» ("Too many attempts, wait a few minutes") |
| Ajustes › Agregar tu PC (Settings › Add your PC), download the installer on a clean PC | The file is called OnixSetup_<6 digits>_<hex>.exe; when it finishes, Ónix opens by itself already connected, without asking for an address or a code |
| Inicio › Tu PC (Home › Your PC) | You see your screen; tapping clicks; Acercar (Zoom in) shows it sharp; with two computers on it asks you which one |
| Turn off Tailscale on your PC and look at onix.log | «se cerró antes de mandar nada» ("closed before sending anything") (SalidaInsegura): no key went out over your Wi-Fi |

## The iPhone app and your account

| Test | What has to happen |
| --- | --- |
| Open the Ónix app on the iPhone | The splash screen with the eyes shows up, then the login screen or, if you already logged in, Face ID |
| Log in with Google from the app | Safari opens, you pick your account, it goes back to the app by itself (onix://) and you're in |
| Create an account with a new email | A 6-digit code arrives; after 5 wrong tries it stops working and you have to ask for another one |
| Turn on two-step verification | The link opens the iPhone's Contraseñas (Passwords) app; when you log in again it asks for the 6-digit code |
| Use a backup code | It gets you in once; the same code doesn't work a second time |
| Close the app (swipe up) and open it | You're still logged in, but it asks for Face ID first |
| Go to another app for a few seconds and come back | It asks for Face ID again; in the app switcher you only see the eyes |
| Pull down on Inicio | It reloads without any «Actualizado» ("Updated") or check mark |
| Flip a switch and tap any button | The switch vibrates softly; the button doesn't vibrate |
| Inicio › Tu PC, scroll down to Teclado (Keyboard) | Three rows of four keys, all complete, none cut off |
| Record something on the Mac and wait for it to be processed | It shows up in Grabaciones (Recordings) on the phone without touching the PC |
| Set a 2-minute timer from the app and lock the phone on silent | It rings full screen like a Reloj (Clock) alarm, with Detener (Stop) |
| Remove that timer before it rings | It doesn't ring on the iPhone anymore |
| In the gomita (the little jelly blob in the island), a Claude Code session that's finished or paused | It has its × on the right and when you tap it, it slides away; the one still working and the one that left something running don't have an × |
| Open a recording in the app with a three-line title and scroll the transcript | The top bar grows with the title, the tabs stay below it and no text peeks through between the two |
| Record a couple of minutes in English with Idioma de la transcripción (Transcription language) set to Automático (Automatic) | The transcript comes out in English and the summary in Spanish |

## onixpin.com and the public portal

The `curl` ones are run from any computer with internet. Where it says "the table", check it on the server with `sudo python3 /opt/onix/codigo/nube/clientes.py solicitudes` (or `comentarios`).

| Test | What has to happen |
| --- | --- |
| Open onixpin.com in a private window | The Ónix page shows up, not the login screen |
| Open it with your portal session open | It sends you straight to your Ónix (303); `/inicio` shows the page even if you have a session |
| Open it from the iPhone app | The login screen shows up (the User-Agent carries «OnixApp») |
| `curl -sI https://onixpin.com/inicio` | It has `Content-Security-Policy` with `default-src 'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff` and `Cache-Control: no-cache` |
| Fill in «Pedir invitación» ("Request an invitation") with one of your emails | The page says it went through; it shows up in the table and the notice arrives at `avisos_a` (or at hola@onixpin.com) |
| Ask again with the same email and a different note | It answers ok, the row is updated and a second notice does NOT arrive |
| Ask with `correo=hola` | 400 «Revisa tu correo.» ("Check your email."); with no name: «Escribe tu nombre.» ("Write your name.") |
| Six invitations in a row from the same network | The sixth: 429 «Ya enviaste varias solicitudes...» ("You already sent several requests..."). Careful: the cap is per IP and it's wiped if you restart the portal |
| `curl -s -X POST -d "sitio=x&nombre=Robot&correo=r@ejemplo.com" https://onixpin.com/api/invitacion` | `{"ok": true}`, but it does NOT show up in the table (the hidden field gave it away) |
| A two-letter comment; then a normal one without an email | The first: 400 «Escribe tu comentario.» ("Write your comment."); the second: ok, it shows up in `comentarios` and the notice arrives |
| The same with `Origin: https://onixpin.com` | 204 with `Access-Control-Allow-Origin: https://onixpin.com`, `Access-Control-Allow-Methods: POST` and `Vary: Origin` |
| Sign up with an email that isn't invited | «Por ahora Ónix es solo con invitación...» ("For now Ónix is invitation only...") and no Ónix gets created |
| Stop `cloudflared` for a moment (`systemctl stop cloudflared`) and start it again | While it's stopped, onixpin.com gives a Cloudflare error; when you start it, it comes back without touching anything else |

## The island: cards and color

| Test | What has to happen |
| --- | --- |
| Tap anterior, pausa and siguiente (previous, pause and next) on that card | Spotify obeys; with no account connected, the media keys do it |
| Say «Ónix» again | As soon as it turns blue (escuchando, "listening"), the card from before disappears |
| In the panel, tap the orquídea (orchid) dot | The gomita changes instantly, the dot stays marked and config.json says `"color_isla": "orquidea"` |
| Open Ajustes › Apariencia (Settings › Appearance) and the app in Ajustes › Tu PC (Settings › Your PC) | Both show orquídea |
| Restart Ónix | It's still orquídea |
| Say «pon una alarma a las 7, asegura que me despierte sí o sí» ("set an alarm for 7, make sure it wakes me up no matter what") | It answers that it will insist on the computer, the Pin and your phone, and the alarm is called «Alarma de las 7:00 am» ("7:00 am alarm"), not the sentence |
| Say «pon una alarma a las 7» ("set an alarm for 7") again | There's still only one alarm at 7 |
| With the gomita on chicle (bubblegum), say «Ónix» | Listening is still blue and when it finishes it goes back to chicle: no idle color gets confused with a state |
| Close Ónix, put `"color_isla": "menta"` in config.json by hand and open it | It comes out lila (lilac) (`COLOR_VIEJO`); with `"rosa"` it comes out chicle |
| Look at onix.log 6 s after opening | «Isla canal: ...» ("Island channel: ...") with `py` as `object`: the page has the QWebChannel |

## Spotify on the computer

| Test | What has to happen |
| --- | --- |
| The same with Spotify open and another song paused | It switches to the one you asked for and hits play |
| On the Mac, the first time | macOS asks for permission for Ónix to control Spotify (AppleScript); with permission it plays right away |
| With an account connected (Premium): «pon ...» ("put on ...") | «Poniendo...» ("Playing...") and it plays on this computer, not on another device |
| With an account connected, without Premium | It opens the song for you and asks you to hit play |
| On a computer with no Spotify and no account: «reproduce ...» ("play ...") | It goes to YouTube |
| Look at onix.log after asking for a song | No «Spotify /search 403» |

## The demo on the PC

| Test | What has to happen |
| --- | --- |
| Before: on the Mac, Ajustes del Sistema › Privacidad y seguridad › Accesibilidad and Grabación de pantalla (System Settings › Privacy & Security › Accessibility and Screen Recording) with Ónix switched on, and the API key in Ajustes | Computer use says which permission is missing before it starts; without the API key it answers that it needs it |
| «Ónix, hazme una PCB en KiCad de un parpadeador con un 555» ("Ónix, make me a PCB in KiCad for a 555 blinker") | It opens KiCad if it's not open and the island keeps telling you what it's doing: it sees the screen where KiCad is (also on the other monitor), the one-letter keys (A, W, M) work and it doesn't stop halfway (up to 150 steps) |
| «Ónix, ¿qué tengo que entregar esta semana?» ("Ónix, what do I have to turn in this week?") | It answers out loud and on the Pin; then you go into Entregas with the knob |
| Ask it something that makes it ask you something back | It tells you the question, the slime turns yellow and you answer without saying Ónix |
| Finish with the Pin: Walkie, a timer and Configuración | It looks like a complete device |

## What you wouldn't do live

| What | Why |
| --- | --- |
| Buying or booking the flight | Ónix stays on the Google Flights results; inside the airline's site, their calendars fail |
| Sending a WhatsApp message to someone else | If you show it, send one to yourself |
| Anything with payments | Ónix stops before paying, on purpose |
| Updating Ónix in the middle of the demo | It closes and takes one or two minutes to come back |

## If something fails during the demo

| If this happens | Check |
| --- | --- |
| The Pin doesn't understand you | Listen to its recordings in audios_pin; if it's just hum, press the mic wires in tight |
| The Pin doesn't connect | Same network, Ónix open, port 8766 (and UDP 8769) allowed in the firewall; what the serial says |
| The Pin went to the cloud even though the PC is on | The PC changed IP or the bridge doesn't answer in less than a second; within a minute it comes back by itself |
| The screen freezes or flickers | Loose SDA and SCK wires |
| The knob turns the wrong way | Configuración › Invertir perilla (Settings › Invert knob) (on the small Pin it's not needed anymore since 0.9.2) |
| The iPhone doesn't join the Pin's network | Make sure the Pin has 0.9.10; if not, upload it by cable with `SUBIR_AL_PIN.command`. Meanwhile, scan the QR again or type the password by hand |
| Computer use doesn't see or doesn't type on the Mac | Accesibilidad and Grabación de pantalla for Ónix (or for Python) in Ajustes del Sistema; then restart Ónix |
| The web is slow or it does it with computer use | Ónix's extension isn't connected: turn it on in `chrome://extensions` |
| Ónix feels slow | onix.log has how long each step took; if the audio says 12 s, check the input mic |
| Ónix doesn't hear you on the PC | Make sure Windows has Wireless Mic Rx, not the DJI Hands-Free |
| The app doesn't open | Tailscale on in the phone (or the Cloudflare tunnel up); /salud answers ok |
| Google Flights opens empty | Type the search by hand on the page and keep going |
| A file doesn't reach the phone | Check the internet; Ónix retries 3 times and tells you if it couldn't |
