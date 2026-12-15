*[English](COMMANDS.md)*

# Ónix

Tu asistente de voz. Vive arriba de tu pantalla, te escucha, abre cosas, manda mensajes,
te dice cuánto uso de Claude te queda y te avisa cuando Claude Code termina.

## Instalar

1. Descomprime esta carpeta en `C:\dev\onix` (no en el Escritorio, OneDrive la hace lenta).
2. Asegúrate de tener Claude Code instalado y con tu sesión iniciada (corre `claude` una vez).
3. Doble clic en **INSTALAR.bat**. Tarda unos minutos la primera vez porque baja los modelos de voz.

Al terminar, Ónix aparece arriba al centro y desde ahí arranca sola cada que prendes la PC.

Ónix es una app de Windows: **Onix.exe**. Está en el escritorio y en el menú Inicio (escribe "Ónix"),
la puedes anclar a la barra de tareas y ahí sale con su nombre e icono. Si ya está abierta, darle clic
abre su ventana al instante.

## Cómo le hablas

- Di **"Ónix"** y tu orden, de corrido o con pausa: *"Ónix, abre YouTube"*
- O **Ctrl + Alt + Espacio** y hablas
- O pasa el mouse por la isla y escríbele
- O desde tu celular con la app de Ónix (abajo cómo)

Cosas que entiende al instante:

| Dices | Hace |
|---|---|
| abre spotify / whatsapp / discord / lo que sea | abre la app (menú Inicio y apps de Microsoft Store) |
| pon el triste de José José | lo reproduce en YouTube |
| pon bohemian rhapsody en spotify | lo busca en Spotify |
| sube todo el volumen / baja el volumen / volumen al 30 / silencia | volumen de Windows |
| pausa / dale play / siguiente canción / anterior | controla lo que esté sonando |
| dale play a mi video · pausa la canción · siguiente video | directo a esa app: el video del navegador o Spotify (no a lo último que sonó) |
| bloquea la pc | bloquea Windows |
| cierra Spotify / mata Discord | cierra esa app (sin pedir permiso) |
| pon el último video de Luisito Comunica | lo reproduce en YouTube |
| abre youtube y busca a Mr Beast | búsqueda en YouTube |
| abre spotify y pon lofi | lo busca en Spotify |
| mándale mensaje a mi mamá que ya voy | WhatsApp, con 3 s para cancelar |
| llama a Rodrigo | abre su chat de WhatsApp |
| abre claude y escríbele que me explique X | lo deja en un chat nuevo de Claude (la app, o claude.ai si no la tienes) |
| abre una sesión nueva en Claude · abre un chat nuevo en Claude y pregúntale... | chat nuevo en la app de Claude (con la pregunta ya escrita) |
| abre una sesión de Claude Code en mi-proyecto y dile que... · abre una tarea nueva en Claude | Claude Code o Cowork en la app de Claude |
| ve a mi pestaña de YouTube · cierra la pestaña de Netflix · qué pestañas tengo | se cambia a esa pestaña de tu navegador (Chrome, Brave, Edge, Firefox) |
| entra a Mercado Libre y búscame audífonos · encuéntrame vuelos a Tepic el 9 · compárame precios · llena este formulario | abre su propio navegador (Brave/Chrome) y lo ves moverse: cursor lila, clics y tecleo. Pregunta antes de pagar, poner contraseñas, borrar o mandar algo. La primera vez inicia sesión ahí en lo que uses, se queda guardada |

### Que Ónix maneje TU navegador (una vez)
1. En Brave abre `brave://extensions` (en Chrome `chrome://extensions`) y prende **Modo de desarrollador** (arriba a la derecha).
2. **Cargar descomprimida** → elige la carpeta `C:\dev\onix\extension`.
3. Listo: Ónix abre lo que le pidas en una pestaña de la ventana que ya tienes abierta, con tus sesiones (si no hay navegador abierto, lo abre). Mientras da clics sale arriba el aviso de que "Ónix" está depurando el navegador, es normal y se quita solo a los 20 s.
Sin la extensión, Ónix usa una ventana suya aparte.
| corrige las faltas de ortografía · corrige el mensaje · ponle acentos · ponle comas | corrige lo que tienes escrito donde está tu cursor (WhatsApp, un correo, un chat) y lo deja ahí, con tus palabras y tu estilo (ver *Corrector* abajo) |
| mejora lo que escribí · traduce el mensaje al inglés · "hazlo más formal" | igual, pero lo mejora, lo traduce o le cambia el tono |
| graba la clase (de IoT) · graba la junta con Rodrigo … ya terminó la clase | graba el micro y lo que suena en la PC; al acabar te deja el resumen en Word (ver *Clases y juntas*) |
| copia el texto de aquí · copia el texto de esta imagen · saca el texto de la pantalla | lee el texto (recorte, imagen copiada o ventana) y te lo deja copiado |
| modo estudio (50 min) · pon un pomodoro · modo examen por dos horas · ya terminé de estudiar | modo enfoque (ver abajo) |
| gasté 120 en el Oxxo · ¿cuánto llevo gastado esta semana? · ¿cuánto gasté este mes en comida? · borra el último gasto | tus gastos en un Excel |
| ¿cuántas horas le metí a mi-proyecto esta semana? · ¿en qué se me fue el tiempo hoy? · estoy trabajando en lo de la chamba … ya terminé de trabajar | tus horas por proyecto |
| ¿quién me escribió que no he contestado? · pon a Rodrigo en mis importantes | chats que no has abierto y correos sin leer, tus importantes y profes primero |
| abre Claude Code en mi-proyecto (y dile que...) | Claude Code en una terminal en ese proyecto |
| escribe hola cómo estás · escribe donde estoy que ya voy | lo teclea donde tengas el cursor |
| busca el precio del dólar | Google |
| mándame captura (al cel) | te manda foto de tu pantalla |
| abre gmail / netflix / chatgpt / mercado libre | la página, si no es una app de tu PC |
| abre gmail en Brave · abre la página del SAT | en ese navegador · directo a la página oficial |
| abre una nueva ventana de Brave / una nueva pestaña | eso mismo |
| busca recetas de pozole (en Brave) | Google en una pestaña nueva |
| abre la carpeta de mi-app · abre el pdf de la tarea | tus carpetas y archivos, sin buscar en internet |
| abre el último video de Willyrex | YouTube, el más nuevo |
| recuérdame en 20 minutos sacar la ropa · recuérdame mañana a las 9 llamar al doctor | recordatorio (suena, te lo dice y si no estás te llega a la app) |
| pon un timer de 10 · despiértame a las 7 | timer o alarma; suena hasta que dices *ya*, *para* o *pospón* (sin decir "Ónix") |
| pon una alarma en 10 minutos en mi teléfono · recuérdame en mi cel mañana a las 9 pagar la luz | te llega al celular; las alarmas suenan como alarma con Pushover o ntfy (abajo) e insisten hasta que le das "Ya" (un "Ya" calla todas) |
| qué recordatorios tengo · cancela el timer · pospónla 5 minutos | tus pendientes |
| vamos a trabajar · vamos a estudiar · ya terminé | tus rutinas (las armas en Ajustes > Rutinas) |
| cómo está el clima · va a llover mañana · clima en Monterrey | el clima (Querétaro si no dices ciudad) |
| dame el resumen del día · buenos días | clima, pendientes de hoy y cómo vas de Claude |
| qué canción es esta · dale like · pon aleatorio · repite esta canción | Spotify (o te dice qué suena en YouTube) |
| agrega tusa a la cola · pon la playlist lofi · pon mis me gusta | Spotify |
| sube el brillo · brillo al 40 | brillo de la pantalla (laptop y monitores externos) |
| activa no molestar · quita no molestar | el No molestar de Windows |
| cambia el audio a los audífonos · pon las bocinas | por dónde sale el sonido |
| minimiza todo · restaura las ventanas | eso mismo |
| suspende la pc | la duerme (con 3 s para cancelar; desde la app te pregunta) |
| mándale un audio a mamá diciendo que ya voy | audio de WhatsApp con la voz de Ónix |
| mándale un audio a mamá | te graba y lo manda (termina cuando te callas 2 s) |
| reproduce Tusa · tócame algo de Bad Bunny | Spotify si lo conectaste, si no YouTube |
| dile a mamá que ya voy · mándale a Rodrigo hola | WhatsApp, igual que "mándale mensaje" |
| dónde está mi cel · haz sonar mi cel | lo hace sonar aunque esté en silencio (con Pushover) |
| a cómo está el dólar · cuánto son 50 dólares · convierte 1000 pesos | tipo de cambio y conversiones |
| acuérdate de que los martes tengo clase a las 9 · qué sabes de mí · olvida lo de la clase | su memoria (abajo) |
| pon Chrome a la izquierda · maximiza esto · pásalo al otro monitor | acomoda ventanas |
| tengo correos nuevos · qué tengo mañana · qué sigue | Gmail y Google Calendar (abajo cómo conectarlos) |
| qué me llegó · qué me llegó de WhatsApp | tus notificaciones de Windows |
| qué pdfs tengo en el escritorio · qué fotos hay en descargas | te los lista (en la app con botones para mandártelos) |
| dile a Claude en mi-proyecto que revise los logs | Claude Code trabaja en ese proyecto de `C:\dev` y te avisa cuando acaba |
| qué me dijo Rodrigo · qué me dijeron · contéstale que ahorita voy | WhatsApp sin abrirlo (de las notificaciones de Windows) |
| abre lo que me mandó Rosa · resuelve la tarea que me mandaron · mándame a mi cel el archivo que me mandó Jaime | el archivo de WhatsApp (ya descargado); "resuélvelo" lo hace Opus con tu formato del Tec |
| Ónix, dicta | escribe todo lo que hables donde está tu cursor hasta que digas *ya*; *punto y aparte*, *borra eso*, *mándalo* |
| explícame esto · resume esta página · léeme esto · tradúceme esto | con lo que tienes seleccionado (o lo que ve en tu pantalla) |
| qué copié hace rato · pega lo que copié antes · pega el link que copié | historial del portapapeles (solo en memoria; lo que marcan los administradores de contraseñas no entra) |
| qué tengo que entregar (esta semana / mañana) | tus entregas del Tec en Canvas |
| abre la terminal en mi-proyecto · copia la ruta de esta carpeta | terminal en el proyecto · la ruta del Explorador al portapapeles |
| copia la ruta del pdf de la tarea · copia la ruta de la carpeta de mi-app | lo busca y deja su ruta en tu portapapeles |
| mándale un correo a mi profe Padilla diciendo que no voy a poder ir | correo desde tu Gmail (busca su dirección en tus correos; 3 s para cancelar) |

Todo lo demás (*"organiza mis descargas por tipo"*, *"hazme la tarea de ética en Word"*, *"qué programas
están gastando más RAM"*) lo resuelve Claude con acceso a tu PC.

## Permisos

Ónix hace al instante lo inofensivo: abrir apps y páginas, música, volumen, mandar WhatsApp, leer archivos, buscar en
internet, armar prompts, abrir Claude Code, y crear o editar documentos en `Documentos\Onix` y en tus
proyectos de `C:\dev`.

Para lo sensible te sale **Permitir / Negar** en la isla (y botones en la app si mandaste la orden desde
ahí o no estás en la PC): comandos que cambian tu sistema, instalar o desinstalar, archivos fuera de esas
carpetas, archivos con llaves o contraseñas (`.env`, `.pem`, etc.) y
cualquier cosa de dinero. Si no contestas en 5 minutos se toma como "no".

La regla vive en `nucleo/permisos.py` y funciona al revés de una lista negra: solo pasa sin preguntar lo
que se sabe inofensivo, todo lo que no reconoce pregunta. Ónix no puede editar sus propios archivos, tus
ajustes de Claude Code ni carpetas `.git` sin tu permiso.

Cambia de color según lo que hace: morado en reposo, azul cuando te escucha, verde cuando algo salió
bien, amarillo cuando Claude Code te necesita, rojo si algo falló. Te sigue con la mirada, y si le das
clic se aplasta.

## Cómo piensa

Lo común (hora, volumen, música, pausa, abrir apps, YouTube, WhatsApp) lo hace al instante sin usar
Claude. Todo lo demás lo resuelve un Claude que se queda prendido todo el tiempo con tu sesión de Claude
Code: recuerda la plática ("mándaselo a mi mamá", "súbele más"), busca en internet (clima, noticias,
precios), usa la terminal y tus archivos, y contesta hablando desde la primera frase.

**Tareas con Opus**: resolver tareas y armar documentos lo hace un agente aparte con Opus (Ajustes > General >
Tareas y trabajos largos: Sonnet u Opus), con tu formato del Tec (`estilo_tareas` en config.json). Lo de todos los
días va con Haiku.

**Dos velocidades** (Ajustes > General > Cerebro): en *Automático* las órdenes cortas van con Haiku (rápido y
gasta poco de tu plan) y lo que hay que pensar (documentos, código, "analiza", "organiza"...) con Sonnet. Si le
contestas "sí" o "hazlo" justo después de algo pesado, sigue con Sonnet. *Rápido* es siempre Haiku y *Potente*
siempre Sonnet.

**Aprende tus frases**: cuando le dices algo que no conocía y Claude lo resuelve con un comando simple (abrir
una app o página, música, YouTube, brillo, no molestar, clima...), lo apunta; la siguiente vez que digas lo mismo lo hace al instante sin Claude.
Viven en `%USERPROFILE%\.onix\aprendidas.json`; bórralo para que las olvide.

**Memoria**: *"acuérdate de que..."* lo guarda en `%USERPROFILE%\.onix\memoria.md` (una cosa por línea, lo
puedes editar a mano). El cerebro lo tiene presente siempre, sin recitarlo.

**Archivos**: para encontrar tus archivos usa el índice de Windows (el mismo de la búsqueda del menú Inicio),
así que es instantáneo; si el índice no está, busca carpeta por carpeta como antes.

**Menos "Ónix" falsos**: si en una plática alguien dice algo que suena a "Ónix" y lo que sigue son una o dos
palabras sin sentido, lo ignora en vez de mandarlo a Claude. Whisper además conoce los nombres de tus
proyectos y contactos, así los escribe bien.

## Velocidad

Los comandos directos (volumen, música, abrir, YouTube, WhatsApp, hora) salen en menos de un segundo
desde que te callas. Lo que pasa por Claude empieza a sonar en 1.5 a 2 segundos. En `onix.log` quedan
los tiempos de cada paso (Whisper, Claude, voz) por si algo se siente lento.

Con tarjeta NVIDIA, el instalador baja las librerías de GPU solo y Whisper transcribe en décimas de segundo.

## Scripts

- **Onix.exe**: la app. Doble clic para abrirla (o su ventana, si ya está abierta)
- **REINICIAR.bat**: cierra y abre Ónix, para aplicar cambios de config sin reiniciar la PC
- **ACTUALIZAR.bat**: después de descomprimir una versión nueva encima, instala lo que falte y reinicia
- **DIAGNOSTICO.bat**: muestra si lee tu cuenta de Claude y las últimas líneas del log

## Configurar

**config.json**
- `nombre` y `palabras_activacion`: si le cambias el nombre, pon también cómo lo podría escuchar mal
- `habla`: `callado` (no dice nada, todo queda escrito en la isla), `breve` (default: solo te dice lo que le
  preguntas, en una frase; lo demás queda escrito con botón de copiar) o `platicador` (dice todo). También en
  Ajustes > General o por voz: *"habla menos"*, *"habla más"*, *"cállate un rato"*, *"modo breve"*
- `voz`: `es-MX-JorgeNeural` o `es-MX-DaliaNeural` (voces de Microsoft, necesitan internet)
- `modelo`: el cerebro para lo que hay que pensar, `sonnet` (default) u `opus`; `modelo_rapido` el de órdenes cortas (`haiku`)
- `cerebro`: `auto` (default), `rapido` o `potente` (lo mismo que en Ajustes > General)
- `modelo_tareas`: el que hace documentos y trabajos largos, `sonnet` (default) u `opus`
- `modelo_whisper`: `auto` usa large-v3-turbo si tienes NVIDIA y small si no; puedes forzar `base`, `small`, `medium`
- `followup_automatico`: `true` para que, después de contestarte, abra el micro unos segundos y puedas seguir sin repetir su nombre (tipo Meta glasses)
- `segundos_followup`: cuántos segundos deja abierto ese micro (6)
- `interrumpir_hablando`: `true` para poder callarlo diciendo su nombre mientras habla; `false` para que no escuche mientras habla
- `silencio_fin`: segundos de silencio para dar tu orden por terminada (0.55); súbelo si te corta al hablar pausado
- `apps`: atajos propios, nombre → programa o link

**contactos.json** — nombre como se lo vas a decir → número con lada, sin + ni espacios
(México: `52` + 10 dígitos, ej. `524421234567`).

Después de cambiar algo: doble clic en **REINICIAR.bat**.

## Controlarla desde el celular (la app)

Abre la app de Ónix (tu nube, agregada a la pantalla de inicio del iPhone) y escríbele o háblale en la pestaña
Ónix. Lo que te manda Ónix sin que se lo pidas llega a **Inicio** y como notificación del teléfono:

- **Permisos**: «¿Te parece si…?» con **Permitir** y **Negar**, arriba en Inicio y en el chat.
- **Alarmas sonando**: una tarjeta con **Ya** y **10 min más** mientras suenan.
- **Te mandé**: los archivos, capturas, PDFs y audios que le pides «al cel» (se borran a los 7 días).
- **Avisos**: resúmenes, entregas, recados, Claude Code, con sus botones (Actualizar, Aprobar plan…).

Cada mañana (7:30 por defecto, se cambia en Ajustes > Rutinas) te llega tu resumen del día. Si la PC
estaba apagada, llega en cuanto la prendes.

Si no has tocado la PC en 3 minutos, los avisos de Claude Code también te llegan a la app.

**Permisos de Claude Code desde el cel**: si una sesión de Claude Code te pide permiso y llevas 2 min sin
tocar la PC (Ajustes > General, también 5 min o nunca), te llega a la app con **Permitir** y **Negar**.
Si vuelves a la PC antes de contestar, te pregunta ahí como siempre. Las sesiones que ya estaban abiertas
antes de actualizar hay que cerrarlas y abrirlas para que lo tomen.
Para que funcione estando fuera, la PC tiene que estar prendida: Configuración → Sistema →
Inicio/apagado → que no se suspenda cuando está conectada.

## Alarmas que suenan de verdad en tu celular

Los avisos de la app son notificaciones normales. Para que una alarma suene como alarma:

**iPhone: Pushover** (30 días gratis, luego 5 USD una sola vez). Suena aunque tengas el cel en silencio o en
No molestar y repite cada 30 s hasta que le das *Acknowledge*.
1. Instala Pushover y crea tu cuenta; tu *User Key* sale arriba en la app.
2. En pushover.net/apps/build crea una app "Ónix" y copia su *API Token*.
3. Pégalos en Ajustes > Cuenta > Alarmas en tu celular, o en la app (Ajustes › Avisos).
4. En Settings de Pushover prende **Critical Alerts**.
5. **Probar alarma** y le das *Acknowledge*: queda conectado.

**Android: ntfy** (gratis). Instala ntfy, toca **+** y suscríbete a tu tema (Ajustes > Cuenta). En
los ajustes de ntfy prende **Seguir sonando en prioridad máxima**. **Probar alarma** y le das **Ya**.

Un "Ya" (en el cel, en la app, en la isla o diciéndolo) calla todas las alarmas que estén sonando.

## Gmail y Google Calendar

Solo lectura, sin crear nada en Google Cloud (Ajustes > Cuenta > Gmail y Calendar):
- **Mandar correos**: con la misma contraseña de app. *"Mándale un correo a mi profe Padilla diciendo que..."*: busca su
  dirección en tus correos (de quién te escribe y a quién le escribes) y se la aprende. Va tal cual lo dijiste
  (o redactado por Claude si le pides "redáctale un correo...").
- **Gmail**: necesitas la verificación en dos pasos prendida. Ve a myaccount.google.com/apppasswords, crea una
  contraseña de app llamada "Ónix" y pégala en Ajustes junto con tu correo. Se guarda en el Administrador de
  credenciales de Windows, no en `config.json`. Ónix ve cuántos correos sin leer tienes y de quién, sin
  marcarlos como leídos.
- **Calendar**: en Google Calendar (en la compu) > Configuración > tu calendario > *Integrar el calendario* >
  copia la **Dirección secreta en formato iCal** y pégala en Ajustes. No la compartas: con ella se ve tu
  calendario.

Con eso el resumen de la mañana también trae tus eventos del día y tus correos sin leer.

## Gastar menos de tu plan

- Lo que el micro levanta de una plática o la tele y no suena a orden ("ahora, what's up?", "soy tu papá") ya no
  se manda a Claude: la isla dice "No te entendí". Si estabas platicando con Ónix hace menos de 2 min, sí pasa
  ("el segundo", "sí, hazlo"). Se apaga con `"filtrar_ruido": false` en config.json.
- Te avisa en la isla y en la app cuando tu uso de Claude llega a 80, 90 y 95% de la semana, o a 90% de la
  sesión de 5 h, con cuándo se reinicia (`"avisos_uso": false` para apagarlo).
- Qué tanto habla (Ajustes > General o *"habla menos / habla más"*): en **Breve** solo te dice lo que le preguntas
  ("qué…", "cómo…", "explícame esto") y nada más la primera frase; la respuesta completa se queda en la isla con
  botón de **Copiar**. Lo que le pides hacer no lo dice, solo lo hace. **Callado** no dice nada; **Platicador**, todo.

## Todo lo de Ónix en Escritorio\Ónix

| Qué | Dónde |
|---|---|
| Lo que le mandas desde la app | Escritorio\Ónix |
| Clases y juntas grabadas | Escritorio\Ónix\Clases y juntas\<fecha> - <título>\ (Resumen.docx, Transcripción.txt, Audio.ogg) |
| Textos que copió de la pantalla | Escritorio\Ónix\Textos copiados\<fecha>.txt |
| Gastos | Escritorio\Ónix\Gastos.xlsx (hoja Gastos y hoja Resumen del mes por categoría) |
| Horas por proyecto y sesiones de enfoque | Escritorio\Ónix\Horas.xlsx (Por día, Por semana, Enfoque) |

### Clases y juntas
*"Ónix, graba la clase de IoT"* graba tu micro (lo que se dice en el salón, o tú en la llamada) y lo que suena en
tu PC (Zoom, Teams, Meet). En la isla sale un puntito rojo con el tiempo; se para sola a las 4 h. Con *"ya terminó
la clase"* la transcribe en tu PC con Whisper (no gasta Claude; con tu tarjeta NVIDIA va rapidísimo, en CPU tarda
unos minutos por hora), Haiku saca el resumen, puntos clave, pendientes y fechas con tu estilo, y te deja el Word
en la app. También desde el celular: «graba la clase». Si grabas una junta, avísale a la otra persona.

### Copiar texto de la pantalla
*"Copia el texto de aquí"* abre el recorte de Windows: marcas el pedazo y te deja el texto copiado. *"De esta
imagen"* lee la imagen que copiaste; *"de la pantalla"*, la ventana de enfrente. Usa el lector de texto de Windows
(gratis); si a tu Windows le falta, lo lee Haiku y te avisa. Desde la app: mándale la foto con *copia el texto*.

### Modo enfoque
*"Modo estudio"* (50 min si no dices cuánto; *pomodoro* son 25): prende No molestar, lo que te llega no sale en la
isla y te lo dice al final junto con lo que entregas pronto en Canvas. Si te vas a YouTube, TikTok, Instagram,
Netflix, X... te avisa una vez y a los 20 s cierra esa pestaña. *"Déjame usar YouTube"* lo libera esa sesión. La
lista está en config.json (`enfoque_bloquear`).

### Gastos
*"Gasté 120 en el Oxxo"*, *"pagué 200 de Uber"*, *"me gasté mil doscientos en el súper"*: lo apunta con su categoría
(comida, súper, transporte, escuela, casa, suscripciones, salud, ropa, salidas, negocio). Puedes corregir el Excel a
mano y Ónix lo toma en cuenta. Si lo tienes abierto, lo apunta aparte y lo pasa cuando lo cierras. Desde la app:
escríbele igual.

### Horas por proyecto
Se cuentan solas mientras usas la PC: VS Code o Cursor (la carpeta abierta), la terminal (o la sesión de Claude Code
que se movió) y cualquier ventana con el nombre de un proyecto tuyo de C:\dev. Para lo que no es código: *"estoy
trabajando en lo de la chamba"* ... *"ya terminé de trabajar"*. Solo guarda tiempos, no lo que ves. Se apaga en
Ajustes > General.

### Lo que no has contestado
WhatsApp quita la notificación cuando abres ese chat, así que Ónix ve qué chats tienen mensajes sin abrir, y en
Gmail los correos sin leer de tu bandeja principal (sin avisos automáticos). Primero tus importantes, luego tus
profes (@tec.mx) y luego lo demás. Desde la app: *"¿quién me escribió?"*.

## Tec (Canvas)

El Tec no deja crear tokens, así que va con el **Feed del calendario**: en Canvas entra a Calendario y abajo a la
derecha dale **Feed del calendario**, copia el link y pégalo en Ajustes > Cuenta > Tec (Canvas). Trae tus entregas con
su fecha y se actualiza solo (Ónix lo relee cada media hora). Con eso:
- *"qué tengo que entregar"* te las dice, y desde la app te las manda con su link.
- El resumen de la mañana trae las de hoy y mañana.
- Te avisa en la isla y en la app un día antes de cada entrega. El feed no dice si ya la entregaste, así que el
  aviso llega igual.

Nada de esto usa Claude ni gasta de tu plan.

## Solo mi voz

Ajustes > General > **Registrar mi voz**: te pide 5 frases en la isla (hazlo en un lugar callado). Luego prende
**Solo mi voz** y Ónix ignora órdenes de otras voces aunque digan algo que suene a "Ónix". Corre en tu PC con el
modelo de hablante de Vosk (13 MB), sin Claude. Si un día no te reconoce (gripa, otro micrófono), regístrala otra
vez. En `onix.log` queda qué tan parecida fue cada voz a la tuya.

## Notificaciones de Windows

Ajustes > General > Notificaciones de Windows. Lo que te llega a Windows de las apps que elijas (WhatsApp,
Discord, Outlook, Teams...) aparece en la isla y le puedes preguntar *"qué me llegó"*. Si prendes *Reenviarlas
al cel*, cuando llevas 5 min sin tocar la PC te llegan al cel. Ónix solo lee la lista de notificaciones
que Windows ya guarda en tu PC; no entra a tus apps.

## Rutinas

Ajustes > Rutinas. Cada rutina tiene:
- **Frases** que la activan: *"vamos a trabajar"*, *"a chambear"*. Dices *"Ónix, vamos a trabajar"* y la corre.
- **Pasos**, uno por línea, escritos como se los dirías a Ónix (o del menú **Agregar paso**): *activa no
  molestar*, *abre Visual Studio Code*, *pon la playlist lofi en spotify*, *volumen al 30*. Lo que no sea
  un comando directo lo hace el cerebro.
- **Correr sola**: una hora y los días (L a V, diario...). Si la PC estaba apagada a esa hora, no la corre
  después.
- **Probar** la corre al momento.

## Claude Code en la isla

Claude Code tiene su propio color, coral, aparte de los de Ónix:
- Mientras una sesión trabaja, un brillo coral recorre el borde de la isla y ves el proyecto y cuánto lleva.
- Un puntito por sesión: coral trabajando, amarillo si te necesita, verde unos segundos cuando termina.
- Si está escondida, el notch se pone coral (o amarillo si Claude te espera).
- Prioridad: amarillo (Claude te necesita) > azul (Ónix trabajando) > coral.
- Al abrir Ónix revisa al instante qué sesiones ya estaban trabajando (lee el historial de Claude Code),
  y luego cada minuto. Si paras una con Esc o cierras la terminal, el coral se apaga solo.

## Corrector

*"Corrige mis faltas de ortografía"* arregla palabras pegadas o separadas ("Creesque" → "Crees que", "aveces",
"osea", "nose"), letras y acentos (también tú/tu, qué/que, sé/se según el sentido), los ¿ ¡, las comas que faltan,
las mayúsculas, y separa en párrafos solo si el texto es largo y cambia de tema. Lo deja como te gusta: tus palabras,
modismos y abreviaturas (wey, neta, q, xq, ntp) se quedan, dentro del párrafo las ideas van con comas y el punto al
final, y un mensaje corto que no traía punto final no se lo pone. Nada de punto y coma, guiones largos ni tono de IA.
Ónix revisa lo que regresa: si cambió palabras o quitó algo, lo pide otra vez, y si insiste deja tu texto como estaba.
Va con Sonnet (pone mejor las comas y los signos); en Ajustes > General > Corrector lo cambias a Haiku si quieres
que gaste menos. Traducir y "mejóralo" siguen con Haiku.

## Bueno saber

- La palabra de activación y la transcripción corren en tu PC, el audio no sale de ahí. Lo que no es
  un comando directo sí se manda a Claude para entenderlo.
- Entender órdenes raras y las tareas de Claude Code gastan de los límites de tu plan, igual que usarlo
  normal. Los comandos directos de la tabla no gastan nada.
- El uso (sesión de 5 h y semanal) llega solo: Claude Code se lo pasa a su barra de estado en cada
  respuesta y Ónix lo toma de ahí (si ya tenías barra de estado, se sigue viendo igual), y también de lo
  que Claude le contesta a Ónix. Si no hay nada de eso, lo consulta como el `/usage`, pero Anthropic limita
  esa consulta. Picarle al slime lo pide al momento. Si el dato tiene más de 8 min la isla te dice de cuándo es.
- Para dar like en Spotify, si lo conectaste antes de la 3.29, dale Conectar otra vez (es un permiso nuevo).
- Llamadas de WhatsApp: te abre el chat y tú le das al botón, WhatsApp de escritorio no deja llamar
  desde fuera.
- Si le das clic a la isla (Permitir, escribirle), lo que Ónix teclee o pegue después va a la ventana donde
  estabas, no a la de Ónix.
- Si Ónix se cierra por un error, se vuelve a abrir sola y te avisa en la app (si truena 3 veces en
  30 s se queda cerrada). *"¿por qué te cerraste?"* te dice qué pasó.
- La isla siempre queda hasta arriba de todo; solo se hace a un lado cuando tienes un video o juego en pantalla
  completa al frente.
- Las respuestas largas se leen completas en la isla (sin markdown), con sus fuentes chiquitas abajo: dales clic
  y se abren en tu navegador.
- Si algo no jala, revisa `onix.log` en esta carpeta.

## Quitarla

Clic derecho en su icono → Salir, luego doble clic en **QUITAR.bat** y borra la carpeta.
