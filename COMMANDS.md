*[Español](LEEME.md)*

# Ónix

Your voice assistant. It lives at the top of your screen, listens to you, opens things, sends messages,
tells you how much Claude usage you have left and lets you know when Claude Code finishes.

## Install

1. Unzip this folder to `C:\dev\onix` (not on the Desktop, OneDrive makes it slow).
2. Make sure you have Claude Code installed and logged in (run `claude` once).
3. Double-click **INSTALAR.bat**. It takes a few minutes the first time because it downloads the voice models.

When it's done, Ónix shows up at the top center and from then on it starts on its own every time you turn on the PC.

Ónix is a Windows app: **Onix.exe**. It's on the desktop and in the Start menu (type "Ónix"),
you can pin it to the taskbar and it shows up there with its name and icon. If it's already open, clicking it
opens its window right away.

## How you talk to it

- Say **"Ónix"** and your command, all at once or with a pause: *"Ónix, abre YouTube"* ("Ónix, open YouTube")
- Or **Ctrl + Alt + Espacio** (Ctrl + Alt + Space) and talk
- Or hover the mouse over the island (the floating bar at the top of the screen) and type to it
- Or from your phone with the Ónix app (how, below)

Things it understands right away:

| You say | In English | What it does |
|---|---|---|
| abre spotify / whatsapp / discord / lo que sea | open spotify / whatsapp / discord / whatever | opens the app (Start menu and Microsoft Store apps) |
| pon el triste de José José | play "El Triste" by José José | plays it on YouTube |
| pon bohemian rhapsody en spotify | play bohemian rhapsody on spotify | searches for it on Spotify |
| sube todo el volumen / baja el volumen / volumen al 30 / silencia | turn the volume all the way up / turn the volume down / volume to 30 / mute | Windows volume |
| pausa / dale play / siguiente canción / anterior | pause / hit play / next song / previous | controls whatever is playing |
| dale play a mi video · pausa la canción · siguiente video | play my video · pause the song · next video | straight to that app: the browser video or Spotify (not whatever played last) |
| bloquea la pc | lock the pc | locks Windows |
| cierra Spotify / mata Discord | close Spotify / kill Discord | closes that app (without asking for permission) |
| pon el último video de Luisito Comunica | play Luisito Comunica's latest video | plays it on YouTube |
| abre youtube y busca a Mr Beast | open youtube and search for Mr Beast | YouTube search |
| abre spotify y pon lofi | open spotify and play lofi | searches for it on Spotify |
| mándale mensaje a mi mamá que ya voy | message my mom that I'm on my way | WhatsApp, with 3 s to cancel |
| llama a Rodrigo | call Rodrigo | opens his WhatsApp chat |
| abre claude y escríbele que me explique X | open claude and tell it to explain X to me | leaves it in a new Claude chat (the app, or claude.ai if you don't have it) |
| abre una sesión nueva en Claude · abre un chat nuevo en Claude y pregúntale... | open a new session in Claude · open a new chat in Claude and ask it... | new chat in the Claude app (with the question already typed) |
| abre una sesión de Claude Code en mi-proyecto y dile que... · abre una tarea nueva en Claude | open a Claude Code session in my-project and tell it to... · open a new task in Claude | Claude Code or Cowork in the Claude app |
| ve a mi pestaña de YouTube · cierra la pestaña de Netflix · qué pestañas tengo | go to my YouTube tab · close the Netflix tab · what tabs do I have | switches to that tab in your browser (Chrome, Brave, Edge, Firefox) |
| entra a Mercado Libre y búscame audífonos · encuéntrame vuelos a Tepic el 9 · compárame precios · llena este formulario | go to Mercado Libre and find me headphones · find me flights to Tepic on the 9th · compare prices for me · fill out this form | opens its own browser (Brave/Chrome) and you watch it move: lilac cursor, clicks and typing. It asks before paying, entering passwords, deleting or sending something. The first time, log in there to whatever you use, it stays saved |

### Let Ónix drive YOUR browser (one time)
1. In Brave open `brave://extensions` (in Chrome `chrome://extensions`) and turn on **Modo de desarrollador** (Developer mode) (top right).
2. **Cargar descomprimida** (Load unpacked) → pick the folder `C:\dev\onix\extension`.
3. Done: Ónix opens what you ask for in a tab of the window you already have open, with your sessions (if no browser is open, it opens one). While it clicks, a notice shows up at the top saying "Ónix" is debugging the browser, that's normal and it goes away on its own after 20 s.
Without the extension, Ónix uses a separate window of its own.

| You say | In English | What it does |
|---|---|---|
| corrige las faltas de ortografía · corrige el mensaje · ponle acentos · ponle comas | fix the spelling mistakes · fix the message · add accents · add commas | fixes what you have written where your cursor is (WhatsApp, an email, a chat) and leaves it there, with your words and your style (see *Corrector* (the spelling fixer) below) |
| mejora lo que escribí · traduce el mensaje al inglés · "hazlo más formal" | improve what I wrote · translate the message to English · "make it more formal" | same, but it improves it, translates it or changes the tone |
| graba la clase (de IoT) · graba la junta con Rodrigo … ya terminó la clase | record the (IoT) class · record the meeting with Rodrigo … class is over | records the mic and whatever plays on the PC; when it's over it leaves you the summary in Word (see *Classes and meetings*) |
| copia el texto de aquí · copia el texto de esta imagen · saca el texto de la pantalla | copy the text from here · copy the text from this image · get the text off the screen | reads the text (screen snip, copied image or window) and leaves it copied for you |
| modo estudio (50 min) · pon un pomodoro · modo examen por dos horas · ya terminé de estudiar | study mode (50 min) · start a pomodoro · exam mode for two hours · I'm done studying | focus mode (see below) |
| gasté 120 en el Oxxo · ¿cuánto llevo gastado esta semana? · ¿cuánto gasté este mes en comida? · borra el último gasto | I spent 120 at Oxxo · how much have I spent this week? · how much did I spend on food this month? · delete the last expense | your expenses in an Excel file |
| ¿cuántas horas le metí a mi-proyecto esta semana? · ¿en qué se me fue el tiempo hoy? · estoy trabajando en lo de la chamba … ya terminé de trabajar | how many hours did I put into my-project this week? · where did my time go today? · I'm working on the job stuff … I'm done working | your hours per project |
| ¿quién me escribió que no he contestado? · pon a Rodrigo en mis importantes | who wrote to me that I haven't answered? · add Rodrigo to my important people | chats you haven't opened and unread emails, your important people and teachers first |
| abre Claude Code en mi-proyecto (y dile que...) | open Claude Code in my-project (and tell it to...) | Claude Code in a terminal in that project |
| escribe hola cómo estás · escribe donde estoy que ya voy | type hi how are you · type, where I am, that I'm on my way | types it wherever your cursor is |
| busca el precio del dólar | look up the price of the dollar | Google |
| mándame captura (al cel) | send me a screenshot (to my phone) | sends you a picture of your screen |
| abre gmail / netflix / chatgpt / mercado libre | open gmail / netflix / chatgpt / mercado libre | the website, if it's not an app on your PC |
| abre gmail en Brave · abre la página del SAT | open gmail in Brave · open the SAT website | in that browser · straight to the official website |
| abre una nueva ventana de Brave / una nueva pestaña | open a new Brave window / a new tab | exactly that |
| busca recetas de pozole (en Brave) | search for pozole recipes (in Brave) | Google in a new tab |
| abre la carpeta de mi-app · abre el pdf de la tarea | open the my-app folder · open the homework pdf | your folders and files, without searching the internet |
| abre el último video de Willyrex | open Willyrex's latest video | YouTube, the newest one |
| recuérdame en 20 minutos sacar la ropa · recuérdame mañana a las 9 llamar al doctor | remind me in 20 minutes to take out the laundry · remind me tomorrow at 9 to call the doctor | reminder (it rings, tells you, and if you're not there it goes to the app) |
| pon un timer de 10 · despiértame a las 7 | set a 10 timer · wake me up at 7 | timer or alarm; it rings until you say *ya* ("done"), *para* ("stop") or *pospón* ("snooze") (without saying "Ónix") |
| pon una alarma en 10 minutos en mi teléfono · recuérdame en mi cel mañana a las 9 pagar la luz | set an alarm in 10 minutes on my phone · remind me on my phone tomorrow at 9 to pay the electric bill | it goes to your phone; alarms ring like a real alarm with Pushover or ntfy (below) and keep going until you tap "Ya" (one "Ya" silences all of them) |
| qué recordatorios tengo · cancela el timer · pospónla 5 minutos | what reminders do I have · cancel the timer · snooze it 5 minutes | your to-dos |
| vamos a trabajar · vamos a estudiar · ya terminé | let's work · let's study · I'm done | your routines (you set them up in Ajustes > Rutinas (Settings > Routines)) |
| cómo está el clima · va a llover mañana · clima en Monterrey | what's the weather like · is it going to rain tomorrow · weather in Monterrey | the weather (Querétaro if you don't say a city) |
| dame el resumen del día · buenos días | give me the daily summary · good morning | weather, today's to-dos and how you're doing on Claude |
| qué canción es esta · dale like · pon aleatorio · repite esta canción | what song is this · like it · turn on shuffle · repeat this song | Spotify (or it tells you what's playing on YouTube) |
| agrega tusa a la cola · pon la playlist lofi · pon mis me gusta | add tusa to the queue · play the lofi playlist · play my liked songs | Spotify |
| sube el brillo · brillo al 40 | turn up the brightness · brightness to 40 | screen brightness (laptop and external monitors) |
| activa no molestar · quita no molestar | turn on do not disturb · turn off do not disturb | Windows Do not disturb |
| cambia el audio a los audífonos · pon las bocinas | switch the audio to the headphones · use the speakers | where the sound comes out |
| minimiza todo · restaura las ventanas | minimize everything · restore the windows | exactly that |
| suspende la pc | put the pc to sleep | puts it to sleep (with 3 s to cancel; from the app it asks you) |
| mándale un audio a mamá diciendo que ya voy | send mom a voice message saying I'm on my way | WhatsApp voice message in Ónix's voice |
| mándale un audio a mamá | send mom a voice message | records you and sends it (it ends when you're quiet for 2 s) |
| reproduce Tusa · tócame algo de Bad Bunny | play Tusa · play me something by Bad Bunny | Spotify if you connected it, if not YouTube |
| dile a mamá que ya voy · mándale a Rodrigo hola | tell mom I'm on my way · send Rodrigo hi | WhatsApp, same as "mándale mensaje" |
| dónde está mi cel · haz sonar mi cel | where's my phone · make my phone ring | makes it ring even if it's on silent (with Pushover) |
| a cómo está el dólar · cuánto son 50 dólares · convierte 1000 pesos | what's the dollar at · how much is 50 dollars · convert 1000 pesos | exchange rate and conversions |
| acuérdate de que los martes tengo clase a las 9 · qué sabes de mí · olvida lo de la clase | remember that on Tuesdays I have class at 9 · what do you know about me · forget the class thing | its memory (below) |
| pon Chrome a la izquierda · maximiza esto · pásalo al otro monitor | put Chrome on the left · maximize this · move it to the other monitor | arranges windows |
| tengo correos nuevos · qué tengo mañana · qué sigue | do I have new emails · what do I have tomorrow · what's next | Gmail and Google Calendar (how to connect them, below) |
| qué me llegó · qué me llegó de WhatsApp | what came in · what came in from WhatsApp | your Windows notifications |
| qué pdfs tengo en el escritorio · qué fotos hay en descargas | what pdfs do I have on the desktop · what photos are in downloads | lists them for you (in the app with buttons to send them to yourself) |
| dile a Claude en mi-proyecto que revise los logs | tell Claude in my-project to check the logs | Claude Code works in that project in `C:\dev` and lets you know when it's done |
| qué me dijo Rodrigo · qué me dijeron · contéstale que ahorita voy | what did Rodrigo tell me · what did they tell me · reply that I'll be right there | WhatsApp without opening it (from the Windows notifications) |
| abre lo que me mandó Rosa · resuelve la tarea que me mandaron · mándame a mi cel el archivo que me mandó Jaime | open what Rosa sent me · solve the homework they sent me · send to my phone the file Jaime sent me | the WhatsApp file (already downloaded); "resuélvelo" ("solve it") is done by Opus with your Tec format (Tec de Monterrey, the university) |
| Ónix, dicta | Ónix, dictate | types everything you say wherever your cursor is until you say *ya*; *punto y aparte* ("new paragraph"), *borra eso* ("delete that"), *mándalo* ("send it") |
| explícame esto · resume esta página · léeme esto · tradúceme esto | explain this to me · summarize this page · read this to me · translate this for me | with what you have selected (or what it sees on your screen) |
| qué copié hace rato · pega lo que copié antes · pega el link que copié | what did I copy a while ago · paste what I copied before · paste the link I copied | clipboard history (only in memory; what password managers mark doesn't go in) |
| qué tengo que entregar (esta semana / mañana) | what do I have to turn in (this week / tomorrow) | your Tec assignments in Canvas |
| abre la terminal en mi-proyecto · copia la ruta de esta carpeta | open the terminal in my-project · copy the path of this folder | terminal in the project · the Explorer path to the clipboard |
| copia la ruta del pdf de la tarea · copia la ruta de la carpeta de mi-app | copy the path of the homework pdf · copy the path of the my-app folder | finds it and leaves its path in your clipboard |
| mándale un correo a mi profe Padilla diciendo que no voy a poder ir | send an email to my teacher Padilla saying I won't be able to go | email from your Gmail (it looks up the address in your emails; 3 s to cancel) |

Everything else (*"organiza mis descargas por tipo"* ("sort my downloads by type"), *"hazme la tarea de ética en Word"*
("do my ethics homework in Word"), *"qué programas están gastando más RAM"* ("which programs are using the most RAM"))
gets handled by Claude with access to your PC.

## Permissions

Ónix does the harmless stuff right away: opening apps and websites, music, volume, sending WhatsApp messages, reading
files, searching the internet, putting together prompts, opening Claude Code, and creating or editing documents in
`Documentos\Onix` (Documents\Onix) and in your projects in `C:\dev`.

For sensitive stuff you get **Permitir / Negar** (Allow / Deny) on the island (and buttons in the app if you sent the
command from there or you're not at the PC): commands that change your system, installing or uninstalling, files
outside those folders, files with keys or passwords (`.env`, `.pem`, etc.) and
anything involving money. If you don't answer in 5 minutes it counts as "no".

The rule lives in `nucleo/permisos.py` and works the opposite way from a blocklist: only what is known to be harmless
goes through without asking, everything it doesn't recognize asks. Ónix can't edit its own files, your Claude Code
settings or `.git` folders without your permission.

It changes color depending on what it's doing: purple at rest, blue when it's listening to you, green when something
went well, yellow when Claude Code needs you, red if something failed. It follows you with its eyes, and if you
click it, it squishes.

## How it thinks

The common stuff (time, volume, music, pause, opening apps, YouTube, WhatsApp) it does right away without using
Claude. Everything else gets handled by a Claude that stays on the whole time with your Claude Code session: it
remembers the conversation ("mándaselo a mi mamá" ("send it to my mom"), "súbele más" ("turn it up more")), searches the
internet (weather, news, prices), uses the terminal and your files, and answers out loud from the first sentence.

**Homework with Opus**: solving homework and putting together documents is done by a separate agent with Opus
(Ajustes > General > Tareas y trabajos largos (Settings > General > Homework and long jobs): Sonnet or Opus), with
your Tec format (`estilo_tareas` in config.json). Everyday stuff goes with Haiku.

**Two speeds** (Ajustes > General > Cerebro (Brain)): in *Automático* (Automatic) short commands go with Haiku (fast
and uses little of your plan) and what needs thinking (documents, code, "analiza" ("analyze"), "organiza"
("organize")...) with Sonnet. If you answer "sí" ("yes") or "hazlo" ("do it") right after something heavy, it stays
with Sonnet. *Rápido* (Fast) is always Haiku and *Potente* (Strong) always Sonnet.

**It learns your phrases**: when you tell it something it didn't know and Claude solves it with a simple command
(opening an app or website, music, YouTube, brightness, do not disturb, weather...), it writes it down; the next
time you say the same thing it does it right away without Claude.
They live in `%USERPROFILE%\.onix\aprendidas.json`; delete it to make it forget them.

**Memory**: *"acuérdate de que..."* ("remember that...") saves it in `%USERPROFILE%\.onix\memoria.md` (one thing per
line, you can edit it by hand). The brain always keeps it in mind, without reciting it.

**Files**: to find your files it uses the Windows index (the same one the Start menu search uses),
so it's instant; if the index isn't there, it searches folder by folder like before.

**Fewer false "Ónix"**: if someone in a conversation says something that sounds like "Ónix" and what follows is one
or two words that make no sense, it ignores it instead of sending it to Claude. Whisper also knows the names of your
projects and contacts, so it spells them right.

## Speed

Direct commands (volume, music, open, YouTube, WhatsApp, time) go out in less than a second
after you stop talking. What goes through Claude starts sounding in 1.5 to 2 seconds. `onix.log` keeps
the times for each step (Whisper, Claude, voice) in case something feels slow.

With an NVIDIA card, the installer downloads the GPU libraries on its own and Whisper transcribes in tenths of a second.

## Scripts

- **Onix.exe**: the app. Double-click to open it (or its window, if it's already open)
- **REINICIAR.bat**: closes and opens Ónix, to apply config changes without restarting the PC
- **ACTUALIZAR.bat**: after you unzip a new version on top, it installs whatever is missing and restarts
- **DIAGNOSTICO.bat**: shows whether it can read your Claude account and the last lines of the log

## Configuration

**config.json**
- `nombre` and `palabras_activacion`: if you change its name, also put how it might mishear it
- `habla`: `callado` ("quiet": it says nothing, everything stays written on the island), `breve` ("brief", the default:
  it only tells you what you ask, in one sentence; the rest stays written with a copy button) or `platicador`
  ("chatty": it says everything). Also in Ajustes > General or by voice: *"habla menos"* ("talk less"), *"habla más"*
  ("talk more"), *"cállate un rato"* ("be quiet for a while"), *"modo breve"* ("brief mode")
- `voz`: `es-MX-JorgeNeural` or `es-MX-DaliaNeural` (Microsoft voices, they need internet)
- `modelo`: the brain for what needs thinking, `sonnet` (default) or `opus`; `modelo_rapido` the one for short commands (`haiku`)
- `cerebro`: `auto` (default), `rapido` or `potente` (same as in Ajustes > General)
- `modelo_tareas`: the one that makes documents and long jobs, `sonnet` (default) or `opus`
- `modelo_whisper`: `auto` uses large-v3-turbo if you have NVIDIA and small if not; you can force `base`, `small`, `medium`
- `followup_automatico`: `true` so that, after it answers you, it opens the mic for a few seconds and you can keep going without repeating its name (like Meta glasses)
- `segundos_followup`: how many seconds it leaves that mic open (6)
- `interrumpir_hablando`: `true` so you can cut it off by saying its name while it talks; `false` so it doesn't listen while it talks
- `silencio_fin`: seconds of silence before it takes your command as finished (0.55); raise it if it cuts you off when you talk slowly
- `apps`: your own shortcuts, name → program or link

**contactos.json**: the name the way you'll say it → number with country and area code, no + or spaces
(Mexico: `52` + 10 digits, e.g. `524421234567`).

After changing something: double-click **REINICIAR.bat**.

## Controlling it from your phone (the app)

Open the Ónix app (your cloud, added to the iPhone home screen) and type or talk to it in the Ónix
tab. What Ónix sends you without you asking for it shows up in **Inicio** (Home) and as a phone notification:

- **Permisos** (Permissions): «¿Te parece si…?» ("Is it OK if…?") with **Permitir** and **Negar**, at the top of Inicio and in the chat.
- **Alarmas sonando** (Alarms ringing): a card with **Ya** ("Done") and **10 min más** ("10 more min") while they ring.
- **Te mandé** ("I sent you"): the files, screenshots, PDFs and voice messages you ask for «al cel» ("to the phone") (they get deleted after 7 days).
- **Avisos** (Notices): summaries, assignments, messages, Claude Code, with their buttons (Actualizar (Update), Aprobar plan (Approve plan)…).

Every morning (7:30 by default, you change it in Ajustes > Rutinas) you get your daily summary. If the PC
was off, it arrives as soon as you turn it on.

If you haven't touched the PC in 3 minutes, the Claude Code notices also go to the app.

**Claude Code permissions from the phone**: if a Claude Code session asks you for permission and you've gone 2 min
without touching the PC (Ajustes > General, also 5 min or never), it goes to the app with **Permitir** and **Negar**.
If you come back to the PC before answering, it asks you there like always. Sessions that were already open
before updating have to be closed and opened again to pick it up.
For it to work while you're out, the PC has to be on: Configuración → Sistema →
Inicio/apagado (Windows Settings → System → Power & sleep) → set it so it doesn't sleep when it's plugged in.

## Alarms that really ring on your phone

The app's notices are normal notifications. For an alarm to ring like an alarm:

**iPhone: Pushover** (30 days free, then 5 USD one time). It rings even if your phone is on silent or on
Do Not Disturb and repeats every 30 s until you tap *Acknowledge*.
1. Install Pushover and create your account; your *User Key* shows at the top of the app.
2. At pushover.net/apps/build create an app called "Ónix" and copy its *API Token*.
3. Paste them in Ajustes > Cuenta > Alarmas en tu celular (Settings > Account > Alarms on your phone), or in the app (Ajustes › Avisos (Settings › Notices)).
4. In Pushover's Settings turn on **Critical Alerts**.
5. **Probar alarma** (Test alarm) and tap *Acknowledge*: it's connected.

**Android: ntfy** (free). Install ntfy, tap **+** and subscribe to your topic (Ajustes > Cuenta). In
ntfy's settings turn on **Seguir sonando en prioridad máxima** (keep ringing on max priority). **Probar alarma** and tap **Ya**.

One "Ya" (on the phone, in the app, on the island or by saying it) silences every alarm that's ringing.

## Gmail and Google Calendar

Read only, without creating anything in Google Cloud (Ajustes > Cuenta > Gmail y Calendar):
- **Sending emails**: with the same app password. *"Mándale un correo a mi profe Padilla diciendo que..."* ("Send an
  email to my teacher Padilla saying that..."): it looks up their address in your emails (who writes to you and who
  you write to) and learns it. It goes exactly as you said it (or written by Claude if you ask "redáctale un
  correo..." ("write them an email...")).
- **Gmail**: you need 2-step verification turned on. Go to myaccount.google.com/apppasswords, create an
  app password called "Ónix" and paste it in Ajustes together with your email. It's saved in the Windows Credential
  Manager, not in `config.json`. Ónix sees how many unread emails you have and from whom, without
  marking them as read.
- **Calendar**: in Google Calendar (on the computer) > Configuración (Settings) > your calendar > *Integrar el
  calendario* (Integrate calendar) > copy the **Dirección secreta en formato iCal** (Secret address in iCal format)
  and paste it in Ajustes. Don't share it: anyone with it can see your calendar.

With that, the morning summary also brings your events for the day and your unread emails.

## Using less of your plan

- What the mic picks up from a conversation or the TV that doesn't sound like a command ("ahora, what's up?", "soy tu
  papá" ("I'm your dad")) no longer gets sent to Claude: the island says "No te entendí" ("I didn't get that"). If you
  were talking with Ónix less than 2 min ago, it does go through ("el segundo" ("the second one"), "sí, hazlo" ("yes,
  do it")). You turn it off with `"filtrar_ruido": false` in config.json.
- It warns you on the island and in the app when your Claude usage hits 80, 90 and 95% of the week, or 90% of the
  5 h session, with when it resets (`"avisos_uso": false` to turn it off).
- How much it talks (Ajustes > General or *"habla menos / habla más"*): in **Breve** (Brief) it only tells you what
  you ask ("qué…" ("what…"), "cómo…" ("how…"), "explícame esto" ("explain this")) and only the first sentence; the full
  answer stays on the island with a **Copiar** (Copy) button. What you ask it to do, it doesn't say, it just does it.
  **Callado** (Quiet) says nothing; **Platicador** (Chatty), everything.

## Everything from Ónix in Escritorio\Ónix (Desktop\Ónix)

| What | Where |
|---|---|
| What you send it from the app | Escritorio\Ónix |
| Recorded classes and meetings | Escritorio\Ónix\Clases y juntas\<fecha> - <título>\ (Resumen.docx, Transcripción.txt, Audio.ogg) |
| Text it copied from the screen | Escritorio\Ónix\Textos copiados\<fecha>.txt |
| Expenses | Escritorio\Ónix\Gastos.xlsx (the Gastos (Expenses) sheet and the Resumen del mes por categoría (Monthly summary by category) sheet) |
| Hours per project and focus sessions | Escritorio\Ónix\Horas.xlsx (Por día, Por semana, Enfoque (By day, By week, Focus)) |

### Classes and meetings
*"Ónix, graba la clase de IoT"* ("Ónix, record the IoT class") records your mic (what's said in the classroom, or you
on the call) and whatever plays on your PC (Zoom, Teams, Meet). A little red dot with the time shows up on the island;
it stops on its own at 4 h. With *"ya terminó la clase"* ("class is over") it transcribes it on your PC with Whisper
(it doesn't use Claude; with your NVIDIA card it's really fast, on CPU it takes a few minutes per hour), Haiku pulls
out the summary, key points, to-dos and dates in your style, and leaves you the Word file in the app. Also from the
phone: «graba la clase». If you record a meeting, tell the other person.

### Copying text from the screen
*"Copia el texto de aquí"* ("copy the text from here") opens the Windows snipping tool: you mark the piece and it
leaves you the text copied. *"De esta imagen"* ("from this image") reads the image you copied; *"de la pantalla"*
("from the screen"), the window in front. It uses the Windows text reader (free); if your Windows doesn't have it,
Haiku reads it and lets you know. From the app: send it the photo with *copia el texto*.

### Focus mode
*"Modo estudio"* ("study mode") (50 min if you don't say how long; *pomodoro* is 25): turns on Do Not Disturb, what
comes in doesn't show on the island and it tells you at the end along with what you have due soon in Canvas. If you
go to YouTube, TikTok, Instagram, Netflix, X... it warns you once and after 20 s it closes that tab. *"Déjame usar
YouTube"* ("let me use YouTube") unblocks it for that session. The list is in config.json (`enfoque_bloquear`).

### Expenses
*"Gasté 120 en el Oxxo"* ("I spent 120 at Oxxo"), *"pagué 200 de Uber"* ("I paid 200 for Uber"), *"me gasté mil
doscientos en el súper"* ("I spent twelve hundred at the supermarket"): it writes it down with its category (comida
(food), súper (groceries), transporte (transport), escuela (school), casa (home), suscripciones (subscriptions), salud
(health), ropa (clothes), salidas (going out), negocio (business)). You can fix the Excel by hand and Ónix takes it into
account. If you have it open, it writes it down separately and moves it over when you close it. From the app:
write to it the same way.

### Hours per project
They get counted on their own while you use the PC: VS Code or Cursor (the open folder), the terminal (or the Claude
Code session that had activity) and any window with the name of one of your projects in C:\dev. For what isn't code:
*"estoy trabajando en lo de la chamba"* ("I'm working on the job stuff") ... *"ya terminé de trabajar"* ("I'm done
working"). It only saves times, not what you see. You turn it off in Ajustes > General.

### What you haven't answered
WhatsApp removes the notification when you open that chat, so Ónix sees which chats have unopened messages, and in
Gmail the unread emails in your main inbox (no automated emails). First your important people, then your
teachers (@tec.mx) and then everything else. From the app: *"¿quién me escribió?"* ("who wrote to me?").

## Tec (Canvas)

The Tec doesn't let you create tokens, so it works with the **Feed del calendario** (Calendar feed): in Canvas go to
Calendario (Calendar) and at the bottom right click **Feed del calendario**, copy the link and paste it in Ajustes >
Cuenta > Tec (Canvas). It brings your assignments with their due date and updates on its own (Ónix rereads it every
half hour). With that:
- *"qué tengo que entregar"* ("what do I have to turn in") tells you them, and from the app it sends them to you with their link.
- The morning summary brings today's and tomorrow's.
- It warns you on the island and in the app one day before each assignment is due. The feed doesn't say whether you
  already turned it in, so the notice comes anyway.

None of this uses Claude or spends your plan.

## Only my voice

Ajustes > General > **Registrar mi voz** (Register my voice): it asks you for 5 sentences on the island (do it in a
quiet place). Then turn on **Solo mi voz** (Only my voice) and Ónix ignores commands from other voices even if they
say something that sounds like "Ónix". It runs on your PC with the Vosk speaker model (13 MB), without Claude. If one
day it doesn't recognize you (a cold, a different microphone), register it again. `onix.log` keeps how similar each
voice was to yours.

## Windows notifications

Ajustes > General > Notificaciones de Windows (Windows notifications). What reaches Windows from the apps you pick
(WhatsApp, Discord, Outlook, Teams...) shows up on the island and you can ask it *"qué me llegó"* ("what came in"). If
you turn on *Reenviarlas al cel* (Forward them to the phone), when you've gone 5 min without touching the PC they go
to your phone. Ónix only reads the list of notifications that Windows already keeps on your PC; it doesn't get into
your apps.

## Routines

Ajustes > Rutinas. Each routine has:
- **Frases** (Phrases) that trigger it: *"vamos a trabajar"* ("let's work"), *"a chambear"* ("time to work"). You say
  *"Ónix, vamos a trabajar"* and it runs it.
- **Pasos** (Steps), one per line, written the way you'd say them to Ónix (or from the **Agregar paso** (Add step)
  menu): *activa no molestar* (turn on do not disturb), *abre Visual Studio Code* (open Visual Studio Code), *pon la
  playlist lofi en spotify* (play the lofi playlist on spotify), *volumen al 30* (volume to 30). Anything that isn't a
  direct command gets done by the brain.
- **Correr sola** (Run on its own): a time and the days (L a V (Mon to Fri), diario (daily)...). If the PC was off at
  that time, it doesn't run it later.
- **Probar** (Test) runs it right away.

## Claude Code on the island

Claude Code has its own color, coral, separate from Ónix's:
- While a session is working, a coral glow runs around the edge of the island and you see the project and how long it's been going.
- One little dot per session: coral working, yellow if it needs you, green for a few seconds when it finishes.
- If the island is hidden, the notch turns coral (or yellow if Claude is waiting for you).
- Priority: yellow (Claude needs you) > blue (Ónix working) > coral.
- When Ónix opens it checks right away which sessions were already working (it reads the Claude Code history),
  and then every minute. If you stop one with Esc or close the terminal, the coral turns off on its own.

## Corrector

*"Corrige mis faltas de ortografía"* ("fix my spelling mistakes") fixes words stuck together or split apart
("Creesque" → "Crees que", "aveces", "osea", "nose"), letters and accents (also tú/tu, qué/que, sé/se depending on the
meaning), the ¿ ¡, missing commas, capital letters, and splits into paragraphs only if the text is long and changes
topic. It leaves it the way you like it: your words, slang and abbreviations (wey, neta, q, xq, ntp) stay, inside a
paragraph the ideas go with commas and the period at the end, and a short message that didn't have a final period
doesn't get one. No semicolons, em dashes or AI tone.
Ónix checks what comes back: if it changed words or removed something, it asks again, and if it keeps doing it, it
leaves your text as it was. It goes with Sonnet (it places commas and punctuation marks better); in Ajustes > General >
Corrector you change it to Haiku if you want it to use less. Translating and "mejóralo" ("improve it") stay with Haiku.

## Good to know

- The wake word and the transcription run on your PC, the audio doesn't leave it. What isn't
  a direct command does get sent to Claude to understand it.
- Understanding unusual commands and Claude Code tasks use up your plan's limits, same as using it
  normally. The direct commands in the table don't use anything.
- The usage (5 h session and weekly) comes in on its own: Claude Code passes it to its status bar on every
  answer and Ónix takes it from there (if you already had a status bar, it keeps looking the same), and also from
  what Claude answers Ónix. If there's none of that, it checks it like `/usage` does, but Anthropic limits
  that check. Poking the slime asks for it right away. If the data is more than 8 min old the island tells you how old it is.
- To like songs on Spotify, if you connected it before 3.29, hit Conectar (Connect) again (it's a new permission).
- WhatsApp calls: it opens the chat and you hit the button, WhatsApp desktop doesn't let other programs start
  calls.
- If you click the island (Permitir, typing to it), whatever Ónix types or pastes afterwards goes to the window where
  you were, not to Ónix's.
- If Ónix closes because of an error, it opens again on its own and lets you know in the app (if it crashes 3 times in
  30 s it stays closed). *"¿por qué te cerraste?"* ("why did you close?") tells you what happened.
- The island always stays on top of everything; it only moves aside when you have a video or a game in full
  screen in front.
- Long answers can be read in full on the island (no markdown), with their small sources below: click them
  and they open in your browser.
- If something doesn't work, check `onix.log` in this folder.

## Removing it

Right-click its icon → Salir (Quit), then double-click **QUITAR.bat** and delete the folder.
