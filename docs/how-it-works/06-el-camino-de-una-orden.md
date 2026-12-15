*[Español](../como-funciona/06-el-camino-de-una-orden.md)*

# The path of a command

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

A command first goes through local rules that cost nothing, and it only reaches Claude if none of them understands it. This is the path of «Ónix, pon un timer de 5 minutos» ("Ónix, set a 5-minute timer") said into the PC's mic:

**From the microphone to the action**

1. Vosk hears: Whisper confirms in parallel
2. Cut: VAD and noise floor
3. Whisper: large-v3-turbo on the graphics card
4. Fast brain: `cerebro.py` and learned phrases
5. Jarvis: only if it did not understand
6. Action: and it answers

*Commands from the Pin, from the app and the ones typed in the island come in at step 4 through the same door: `Cerebro.a_la_orden(texto, origen)`.*

1. **It hears its name** (`nucleo/voz.py`, 1,115 lines). `sounddevice.RawInputStream` delivers blocks of 480 samples (30 ms at 16 kHz, 16-bit PCM, mono) to a `queue.Queue`. Vosk listens all the time, with no internet, for «Ónix», and as soon as it hears it, it starts recording without waiting for you to finish. Since Vosk thinks it hears «Ónix» every so often (the TV, people talking), `_confirmar_en_paralelo()` passes that chunk to Whisper on another thread while the recording keeps going: if Whisper did not write the name, Ónix does not turn on or change the island. If Whisper cannot answer within 6 s, it does not turn on either (`_Confirmacion.esperar`). It is turned off with `confirmar_nombre: false`.

2. **It knows when you stop talking** (`_grabar_orden`). WebRTC VAD (aggressiveness 2) decides whether each block is voice. It cuts after 0.8 s of silence on short commands and 1.4 s if you have already been talking for more than 4 s (a purchase, a trip). A block that the VAD marks as voice but does not reach 20 % of the loudest thing you have said counts as silence: it is music or a fan. Also, a block only counts as voice if the VAD says yes and its RMS level is over 1.3 times the noise floor, which is the 20th percentile of the last 100 blocks (about 3 s), with a minimum of 60. If you do not start talking within 5 s, it is canceled. Limit: 20 s (45 s in dictation). If the command was left half-done («...a las 3:15 con», «y además»: "...at 3:15 with", "and also"), it keeps listening and joins the pieces.

3. **It transcribes.** faster-whisper with `large-v3-turbo` on the NVIDIA card (CUDA, float16) in a few tenths of a second. Without NVIDIA, `small` on CPU with int8 (that is how it runs on the Mac); in the cloud, Groq.

4. **It gets in line.** `a_la_orden()` creates one thread per command and `_procesar_real` takes the `Cerebro.ocupado` lock: commands are handled one at a time. Two exceptions: «cancela» ("cancel") while it is working is handled without waiting for the lock, and if you say «y además...» ("and also...") within 2 minutes of a command that Claude is still working on, it interrupts Jarvis and redoes both together.

5. **It corrects and filters.** `corregir_oido()` fixes words that Whisper often mishears. If it does not sound like a command (`parece_orden`), it is English from a video (`_parece_ingles`) or it was not directed at Ónix (`dirigido_a_onix`), it is thrown away without spending Claude.

6. **Fast patterns** (`nucleo/cerebro.py`, `entender_rapido`). Hundreds of regular expressions recognize the common stuff: opening apps, volume, music, WhatsApp, timers, weather, expenses, assignments. The 5-minute timer is handled here, with `recordatorios.entender()`, in milliseconds and with no internet.

7. **Learned phrases.** If Claude handled that same phrase before with a single simple action, it was saved in `~/.onix/aprendidas.json` and now it goes straight through.

8. **If nothing understood it, it goes to Jarvis** (`_con_jarvis`). Claude thinks up the answer and uses Ónix's tools to act.

9. **It runs it** (`_ejecutar` and `nucleo/acciones.py`). Each action is a dictionary like `{"tipo": "timer", "segundos": 300}` that `_ejecutar` turns into the right function.

10. **It answers and writes it down.** `estado()` changes the slime's face and the Pin's eyes; `decir()` speaks with Azure (Edge if there is no key, Piper or the system voice with no internet, `nucleo/tts.py`). `_procesar` leaves the event in `eventos.db` (SQLite) with the origin, the route (fast, Jarvis or ignored), model, tools, milliseconds and, if it came from the Pin, seconds of audio, level and Wi-Fi signal; the `onix-nube` thread uploads it later.

## Spotify: with the API and without it

«Pon X» ("Play X") ends up in `Cerebro.spotify_reproducir(busqueda)` (`nucleo/spotify.py`, 490 lines, and `nucleo/acciones.py`). There are three paths and they are tried in this order:

1. **With your account connected** (OAuth login with PKCE, `code_challenge_method=S256`, redirect to `http://127.0.0.1:8765/spotify`; the `refresh_token` is kept in `~/.onix/spotify.json`). `reproducir()` cleans up «la canción de...» ("the song by..."), does `GET /v1/search?type=track&limit=10` and picks with `_mejor_pista()`. If it runs on a computer (`self.local`, which means "there is no `ONIX_NUBE`") and that computer has the Spotify app, it first plays it there with `tocar_cancion()` (path 3). If it did not play, it looks for a device with `GET /me/player/devices` (the active one, if not one of type Computer; if there is none, it opens Spotify and waits up to 12 s) and sends `PUT /me/player/play` with the URI.

2. **With no account, with the GAMZ app key** (`buscar_link()`, token from `claves_cel.conexion_token("spotify_app")`, only for searching, with `market=MX`): it finds the exact track and, on a computer, plays it with `tocar_cancion()`; in the cloud it answers with the link.

3. `acciones.tocar_cancion(uri, titulo)`**, without the API.** First, `spotify_instalado()` checks whether the app is there (on the Mac `id of application "Spotify"`; on Windows the `HKEY_CLASSES_ROOT\spotify` key or `%APPDATA%\Spotify\Spotify.exe`) and keeps the answer for 10 min. On the Mac: `tell application "Spotify" to play track "<uri>"` with a 15 s limit. On Windows: it opens the URI and checks 12 times every 0.5 s (about 6 s) with `medios.sesiones()`, which reads the sessions of the system media controls (SMTC, `winrt` package), whether there is a Spotify one with that same title. If it is playing, done; if it is paused, it sends it play. If it did not show up within 6 s, it answers «Te abrí X en Spotify, dale play» ("I opened X in Spotify for you, hit play").

`_mejor_pista(pistas, busqueda)`**.** Spotify does not always put the song you asked for first. `_plano()` makes everything lowercase, removes accents (NFD without marks) and keeps only `a-z0-9ñ`. For each track a tuple is built and the biggest one wins: first, whether ALL the words of the name (without what comes after a parenthesis or a dash, like «- Remastered») are in what you asked for; then how many words of the name and of the artists match the search; and last, Spotify's order (`-i`), to break ties.

**Why there is a path without the API.** In February 2026 Spotify changed the rules for apps in development mode (according to Spotify: up to 5 users, the app owner must have Premium, and searches return at most 10 results, which is why the code asks for `limit=10`). `GET /me` no longer sends them the plan (`product`), which is why `revisar_cuenta()` does not guess whether you are Premium and only finds out at the first `PUT /me/player/play` (403 or `PREMIUM_REQUIRED`). If `/search` returns 403, Ónix opens the search in the app and tells you to add your email in User Management. Also, `market=from_token` was removed from the search with your account: without the `user-read-private` permission (which is not in `PERMISOS`) it returned 403. Playing the song in the computer's app avoids depending on all of that.

**Limits.** On Windows, the check compares the exact title (ignoring case): a version with another name is not recognized and stays at «te la abrí» ("I opened it for you"). If the song is paused, play is sent and it is taken as good without checking again. The AppleScript on the Mac needs the Automation permission the first time.
