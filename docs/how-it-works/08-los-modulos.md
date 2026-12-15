*[Español](../como-funciona/08-los-modulos.md)*

# The modules in nucleo/

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

Each file in `nucleo/` is a skill: 116 modules (plus an empty `__init__.py`), 52,730 lines in 5.77. Most of them run without Claude; the ones that use it say so in the third column. This table has 83; the other 33, which came in after 4.16, are listed with their file in "From 4.16 to 5.24" and "From 5.25 to 5.77". In parentheses, the lines of each file today.

## By topic

| File | What it does | Uses Claude? |
| --- | --- | --- |
| cerebro.py (1,038) | Understands the command with fast patterns (`entender_rapido`), learned phrases and, if not, asks Claude which actions to run | Only if it cannot understand it on its own |
| jarvis.py (3,988) | The Claude that is on all the time, with Ónix's tools | Yes |
| acciones.py (1,702) | Everything Ónix knows how to do on your computer: apps, pages, YouTube, WhatsApp, media keys, volume, files; playing a song in the Spotify app without the API | No |
| permisos.py (582) | What needs your permission. It is a list of what is allowed: whatever it does not recognize, it asks about | No |
| voz.py (1,164) | The ear: Vosk with Whisper confirming in parallel, WebRTC VAD, Whisper, dictation and «solo mi voz» ("only my voice") | No |
| tts.py (252) | The voice: Azure with your key, Edge if there is none, Piper or the system voice with no internet, and a phrase cache | No |
| mac.py (577) | The Windows stuff on the Mac: osascript, open, pmset, pbcopy, screencapture, afplay, say, ioreg; lock, Dock, Spaces; what is playing in Spotify or Music | No |
| eventos.py (520) | Events in SQLite, the heartbeat, the Mac's stand-in logic, `pedir` and `compartido` with the cloud | No |
| nube_segura.py (149) | Makes sure no key goes out unencrypted: over http only to Tailscale IPs, and it checks which IP the connection goes out from before sending a single byte | No |
| pin.py (4,694) | The Pin and app bridge (`/pin/*`, `/cel/*`): faces, Walkie, connecting, tunnel, OTA, second computer, incoming recordings | No |
| pin_nube.py (882) | The cloud side of the WireGuard tunnel: registering keys with a code, fingerprint, revoking; through the tunnel only `/pin/*` | No |
| pin_pantallas.py (1,141), pin_oled.py (290) | The Pin's screens drawn on the computer as JPEG: the round one (IBM Plex) and the prototype's 128×64 OLED | No |
| walkie_pc.py (302) | The Walkie notes in the island, only on the computer you are using | No |
| tunel_pc.py (336) | The customers' PC-cloud tunnel: the PC asks «¿hay algo para mí?» ("anything for me?"); relays 127.0.0.2 (pc) and 127.0.0.3 (segunda) | No |
| claves_cel.py (642) | Keys that are typed in from the app and never come back, `traer_http` and the short tokens for the portal's one-tap connections (`conexion_token`) | No |
| ajustes_cel.py (1,153) | Settings from the app (allowlist), alarms by day and changes that wait for the PC | No |
| sincro.py (800) | Your PC and your cloud as one: Syncthing over Tailscale and errands that wait for your PC | No |
| desde_nube.py (392) | Git and updating from the app, with a key lock | No |
| actualizar.py (214) | Reads the version of the zip, downloads it from your cloud and installs it with `aplicar_actualizacion.py` | No |
| control_pc.py (797) | Your computer from the phone and for using the computer: screenshots, clicks, keys, pasting text, zoom at real resolution. On the Mac, keys and mouse with CoreGraphics (5.70) | No |
| vigilante.py (284) | Brings Ónix back if it freezes or closes (Windows only) | No |
| mcp_onix.py (220) | Ónix as an MCP connector for Claude desktop, Claude Code and claude.ai | No (Claude uses it from outside) |
| grabadora.py (1,092) | Records classes and meetings (mic + WASAPI loopback), removes noise, transcribes in the language that was spoken (Spanish, English or German) and builds the Word file; uploads to the cloud | Haiku for the summary |
| nube_grabaciones.py (635) | Recordings, voices, templates and deletions between PC and cloud (SSH); `subir_http`/`recibir_http` | No |
| notas.py (1,098) | A recording's notes in one call: summary, chapters, map, to-dos, questions, sources by minute | Haiku, a single call |
| biblioteca.py (953), biblioteca_web.py (475) | Your recordings with search (SQLite FTS5) and their page on 127.0.0.1:8768 | Only if you tap «Responder con IA» ("Answer with AI") |
| hablantes.py (506) | Who is talking in a recording (pyannote community-1, optional, about 2 GB with PyTorch) and known voices by cosine similarity ≥ 0.62 | No |
| hoja_notas.py (541), mapa_dibujo.py (128) | The Word and PDF of the notes; the mind map as an image | No |
| estudio.py, repaso_espaciado.py, digest.py | Exam-style questions, review of what you got wrong, and «Tu día en clases» ("Your day in class") | Once per recording |
| trabajos_cel.py (64) | The progress bar for each audio file you upload from the app | No |
| celular.py (281) | Alarms that really ring on the phone (ntfy and Pushover) | No |
| recordatorios.py (677) | Reminders, timers and alarms without Claude, in `~/.onix/recordatorios.json`. Since 5.21, the insistent alarm and the alarm's name | No |
| escuela.py (472), semana.py (209) | Canvas assignments through the .ics feed; blocks in the gaps of your Google Calendar | No |
| google.py (503) | Gmail over IMAP and Calendar over iCal (read only); with «Conectar Google» ("Connect Google"), the Gmail and Calendar APIs (read only); sending email over SMTP with the app password | No |
| navegador.py (587), pestanas.py (229) | Your browser with the extension (port 8767). Without it, on your PC and your Mac the web task switches to using the computer (5.77); the separate Playwright window is only for the cloud. Tabs with UI Automation | Jarvis drives it |
| gdocs.py, office.py, firmar.py | Live Google Docs; open Word and Excel files (COM); your signature in PDF or Word | Claude writes the text |
| pantalla.py (692), ocr.py (175) | Screenshots, pasting where your cursor is, the active window, the island always on top, Windows 11 style; Windows OCR | Only if Windows cannot read it |
| redaccion.py (161) | The proofreader's rules and its local check | Haiku for correcting |
| spotify.py (501) | Spotify with your account (PKCE login), `_mejor_pista` and searching with the app key | No |
| medios.py, audio.py, controles.py | Play, pause and next to the app that is playing; volume and audio output; brightness, do not disturb, sleep | No |
| notificaciones.py, sin_contestar.py | Windows notifications; chats and emails you have not answered | No |
| whatsapp.py, wa_audio.py, wa_web.py | WhatsApp: messages, files and voice notes with Ónix's voice; WhatsApp Web in the cloud | No |
| portapapeles.py, memoria.py, platica.py | History of what you copied (in memory); `~/.onix/memoria.md`; the conversation log | No |
| gastos.py, horas.py, enfoque.py | Expenses by voice in Gastos.xlsx; hours per project based on the window; study mode | No |
| rutinas.py, compras.py, pedidos.py, precios.py | One phrase, several actions; purchases, orders and price alerts | No (Jarvis guides the purchase) |
| gamz.py | GAMZ prospects | Only the GAMZ drafts |
| clima.py, dinero.py, bolsa.py | Weather (Open-Meteo), dollar rate and stocks from public sources | No |
| uso.py, claude_sesiones.py, claude_cel.py | How much of your plan you have used; which Claude Code sessions are working; Claude Code from the phone | Whatever you ask it from the phone |
| huella.py, sistema.py, respaldo.py | Only your voice; CPU, RAM, disk and GPU; the weekly GitHub notice | No |
| inicio.py, rutas.py, modulos.py, perfil.py | Shortcuts, where the files live, which modules are on, and your profile | No |
| ajustes.py (2,402) | The Ajustes (Settings) window on the computer | No |
