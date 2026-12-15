*[English](../how-it-works/06-el-camino-de-una-orden.md)*

# El camino de una orden

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Una orden pasa primero por reglas locales que no gastan nada, y solo si ninguna la entiende llega a Claude. Este es el recorrido de «Ónix, pon un timer de 5 minutos» dicho al micro de la PC:

**Del micrófono a la acción**

1. Vosk oye: Whisper confirma en paralelo
2. Corta: VAD y piso de ruido
3. Whisper: large-v3-turbo en la tarjeta de video
4. Cerebro rápido: `cerebro.py` y frases aprendidas
5. Jarvis: solo si no lo entendió
6. Acción: y contesta

*Las órdenes del Pin, de la app y las escritas en la isla entran en el paso 4 por la misma puerta: `Cerebro.a_la_orden(texto, origen)`.*

1. **Oye su nombre** (`nucleo/voz.py`, 1,115 líneas). `sounddevice.RawInputStream` entrega bloques de 480 muestras (30 ms a 16 kHz, PCM de 16 bits, mono) a una `queue.Queue`. Vosk escucha todo el tiempo, sin internet, buscando «Ónix», y en cuanto lo oye empieza a grabar sin esperar a que acabes. Como Vosk cree oír «Ónix» a cada rato (la tele, gente platicando), `_confirmar_en_paralelo()` le pasa ese pedazo a Whisper en otro hilo mientras la grabación sigue: si Whisper no escribió el nombre, Ónix no se prende ni cambia la isla. Si Whisper no alcanza a contestar en 6 s, tampoco se prende (`_Confirmacion.esperar`). Se apaga con `confirmar_nombre: false`.

2. **Sabe cuándo te callas** (`_grabar_orden`). WebRTC VAD (agresividad 2) decide si cada bloque es voz. Corta con 0.8 s de silencio en órdenes cortas y 1.4 s si ya llevas más de 4 s hablando (una compra, un viaje). Un bloque que el VAD marca como voz pero no llega al 20 % de lo más fuerte que has dicho cuenta como silencio: es música o un ventilador. Además, un bloque solo cuenta como voz si el VAD dice que sí y su nivel RMS pasa 1.3 veces el piso de ruido, que es el percentil 20 de los últimos 100 bloques (unos 3 s), con mínimo de 60. Si no empiezas a hablar en 5 s, se cancela. Tope: 20 s (45 s en dictado). Si la orden quedó a medias («...a las 3:15 con», «y además»), sigue escuchando y la junta.

3. **Transcribe.** faster-whisper con `large-v3-turbo` en la NVIDIA (CUDA, float16) en unas décimas de segundo. Sin NVIDIA, `small` en CPU con int8 (así corre en la Mac); en la nube, Groq.

4. **Entra a la cola.** `a_la_orden()` crea un hilo por orden y `_procesar_real` toma el candado `Cerebro.ocupado`: las órdenes se atienden una por una. Dos excepciones: «cancela» mientras trabaja se atiende sin esperar el candado, y si dices «y además...» en los 2 minutos siguientes a una orden que Claude sigue haciendo, interrumpe a Jarvis y rehace las dos juntas.

5. **Corrige y filtra.** `corregir_oido()` arregla palabras que Whisper suele oír mal. Si no suena a orden (`parece_orden`), es inglés de un video (`_parece_ingles`) o no iba dirigido a Ónix (`dirigido_a_onix`), se tira sin gastar Claude.

6. **Patrones rápidos** (`nucleo/cerebro.py`, `entender_rapido`). Cientos de expresiones regulares reconocen lo común: abrir apps, volumen, música, WhatsApp, timers, clima, gastos, entregas. El timer de 5 minutos se resuelve aquí, con `recordatorios.entender()`, en milisegundos y sin internet.

7. **Frases aprendidas.** Si antes Claude resolvió esa misma frase con una sola acción simple, quedó en `~/.onix/aprendidas.json` y ahora va directo.

8. **Si nada la entendió, va a Jarvis** (`_con_jarvis`). Claude piensa la respuesta y usa herramientas de Ónix para actuar.

9. **Ejecuta** (`_ejecutar` y `nucleo/acciones.py`). Cada acción es un diccionario como `{"tipo": "timer", "segundos": 300}` que `_ejecutar` convierte en la función que toca.

10. **Contesta y lo apunta.** `estado()` cambia la cara del slime y los ojos del Pin; `decir()` habla con Azure (Edge si no hay clave, Piper o la voz del sistema sin internet, `nucleo/tts.py`). `_procesar` deja el evento en `eventos.db` (SQLite) con origen, vía (rápido, Jarvis o ignorado), modelo, herramientas, milisegundos y, si vino del Pin, segundos de audio, nivel y señal de Wi-Fi; el hilo `onix-nube` lo sube después.

## Spotify: con la API y sin ella

«Pon X» termina en `Cerebro.spotify_reproducir(busqueda)` (`nucleo/spotify.py`, 490 líneas, y `nucleo/acciones.py`). Hay tres caminos y se prueban en este orden:

1. **Con tu cuenta conectada** (login OAuth con PKCE, `code_challenge_method=S256`, regreso a `http://127.0.0.1:8765/spotify`; el `refresh_token` queda en `~/.onix/spotify.json`). `reproducir()` limpia «la canción de...», hace `GET /v1/search?type=track&limit=10` y escoge con `_mejor_pista()`. Si corre en una compu (`self.local`, que es «no hay `ONIX_NUBE`») y esa compu tiene la app de Spotify, primero la pone ahí con `tocar_cancion()` (paso 3). Si no sonó, busca un dispositivo con `GET /me/player/devices` (el activo, si no uno tipo Computer; si no hay, abre Spotify y espera hasta 12 s) y manda `PUT /me/player/play` con el URI.

2. **Sin cuenta, con la llave de la app de GAMZ** (`buscar_link()`, token de `claves_cel.conexion_token("spotify_app")`, solo para buscar, con `market=MX`): encuentra la pista exacta y, en una compu, la toca con `tocar_cancion()`; en la nube contesta con el link.

3. `acciones.tocar_cancion(uri, titulo)`**, sin la API.** Antes, `spotify_instalado()` revisa si hay app (en la Mac `id of application "Spotify"`; en Windows la clave `HKEY_CLASSES_ROOT\spotify` o `%APPDATA%\Spotify\Spotify.exe`) y guarda la respuesta 10 min. En la Mac: `tell application "Spotify" to play track "<uri>"` con 15 s de tope. En Windows: abre el URI y revisa 12 veces cada 0.5 s (unos 6 s) con `medios.sesiones()`, que lee las sesiones de los controles de medios del sistema (SMTC, paquete `winrt`), si hay una de Spotify con ese mismo título. Si está sonando, listo; si está en pausa, le manda play. Si en 6 s no apareció, contesta «Te abrí X en Spotify, dale play».

`_mejor_pista(pistas, busqueda)`**.** Spotify no siempre pone primero la canción que pediste. `_plano()` pasa todo a minúsculas, quita acentos (NFD sin marcas) y deja solo `a-z0-9ñ`. Para cada pista se arma una tupla y gana la mayor: primero si TODAS las palabras del nombre (sin lo que va después de un paréntesis o un guion, como «- Remastered») están en lo que pediste; luego cuántas palabras del nombre y de los artistas coinciden con la búsqueda; al final, el orden de Spotify (`-i`), para desempatar.

**Por qué hay un camino sin la API.** Spotify cambió en febrero de 2026 las reglas de las apps en modo desarrollo (según Spotify: hasta 5 usuarios, el dueño de la app con Premium y búsquedas de 10 resultados como máximo, por eso el código pide `limit=10`). `GET /me` ya no les manda el plan (`product`), por eso `revisar_cuenta()` no adivina si eres Premium y lo sabe hasta el primer `PUT /me/player/play` (403 o `PREMIUM_REQUIRED`). Si `/search` da 403, Ónix abre la búsqueda en la app y te dice que agregues tu correo en User Management. Además se quitó `market=from_token` de la búsqueda con tu cuenta: sin el permiso `user-read-private` (que no está en `PERMISOS`) daba 403. Tocar la canción en la app de la compu evita depender de todo eso.

**Límites.** En Windows, la revisión compara el título exacto (sin mayúsculas): una versión con otro nombre no se reconoce y se queda en «te la abrí». Si la canción está en pausa, se manda play y se da por buena sin volver a revisar. El AppleScript de la Mac necesita el permiso de Automatización la primera vez.
