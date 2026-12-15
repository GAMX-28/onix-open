*[English](../how-it-works/08-los-modulos.md)*

# Los módulos de nucleo/

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

Cada archivo de `nucleo/` es una habilidad: 116 módulos (más un `__init__.py` vacío), 52,730 líneas en la 5.77. La mayoría corre sin Claude; los que lo usan lo dicen en la tercera columna. Esta tabla trae 83; los otros 33, que entraron después de la 4.16, están con su archivo en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Entre paréntesis, las líneas de cada archivo hoy.

## Por tema

| Archivo | Qué hace | ¿Usa Claude? |
| --- | --- | --- |
| cerebro.py (1,038) | Entiende la orden con patrones rápidos (`entender_rapido`), frases aprendidas y, si no, le pregunta a Claude qué acciones tocan | Solo si no la entiende solo |
| jarvis.py (3,988) | El Claude prendido todo el tiempo, con las herramientas de Ónix | Sí |
| acciones.py (1,702) | Todo lo que Ónix sabe hacer en tu compu: apps, páginas, YouTube, WhatsApp, teclas multimedia, volumen, archivos; tocar una canción en la app de Spotify sin la API | No |
| permisos.py (582) | Qué necesita tu permiso. Es una lista de lo permitido: lo que no reconoce, pregunta | No |
| voz.py (1,164) | El oído: Vosk con Whisper confirmando en paralelo, WebRTC VAD, Whisper, dictado y «solo mi voz» | No |
| tts.py (252) | La voz: Azure con tu clave, Edge si no hay, Piper o la del sistema sin internet, y caché de frases | No |
| mac.py (577) | Lo de Windows en la Mac: osascript, open, pmset, pbcopy, screencapture, afplay, say, ioreg; candado, Dock, Spaces; qué suena en Spotify o Música | No |
| eventos.py (520) | Eventos en SQLite, el latido, el relevo de la Mac, `pedir` y `compartido` con la nube | No |
| nube_segura.py (149) | Que ninguna llave salga sin cifrar: por http solo a IPs de Tailscale, y revisa desde qué IP sale la conexión antes de mandar un byte | No |
| pin.py (4,694) | El puente del Pin y de la app (`/pin/*`, `/cel/*`): carátulas, Walkie, conectar, túnel, OTA, segunda compu, grabaciones que llegan | No |
| pin_nube.py (882) | El lado de la nube del túnel WireGuard: alta de llaves con código, huella, revocar; por el túnel solo `/pin/*` | No |
| pin_pantallas.py (1,141), pin_oled.py (290) | Las pantallas del Pin dibujadas en la compu como JPEG: la redonda (IBM Plex) y la OLED de 128×64 del prototipo | No |
| walkie_pc.py (302) | Las notas del Walkie en la isla, solo en la compu que estás usando | No |
| tunel_pc.py (336) | El túnel PC-nube de los clientes: la PC pregunta «¿hay algo para mí?»; relevos 127.0.0.2 (pc) y 127.0.0.3 (segunda) | No |
| claves_cel.py (642) | Claves que se escriben desde la app y nunca regresan, `traer_http` y los tokens cortos de las conexiones de un toque del portal (`conexion_token`) | No |
| ajustes_cel.py (1,153) | Ajustes desde la app (lista blanca), alarmas por día y cambios que esperan a la PC | No |
| sincro.py (800) | Tu PC y tu nube como una sola: Syncthing por Tailscale y encargos que esperan a tu PC | No |
| desde_nube.py (392) | Git y actualizar desde la app, con candado de claves | No |
| actualizar.py (214) | Lee la versión del zip, lo baja de tu nube y lo instala con `aplicar_actualizacion.py` | No |
| control_pc.py (797) | Tu compu desde el cel y para usar la compu: fotos de la pantalla, clics, teclas, pegar texto, zoom en resolución real. En la Mac, teclas y mouse con CoreGraphics (5.70) | No |
| vigilante.py (284) | Levanta a Ónix si se traba o se cierra (solo Windows) | No |
| mcp_onix.py (220) | Ónix como conector MCP para Claude de escritorio, Claude Code y claude.ai | No (lo usa Claude desde afuera) |
| grabadora.py (1,092) | Graba clases y juntas (micro + WASAPI loopback), quita ruido, transcribe en el idioma en que se habló (español, inglés o alemán) y arma el Word; sube a la nube | Haiku para el resumen |
| nube_grabaciones.py (635) | Grabaciones, voces, plantillas y borrados entre PC y nube (SSH); `subir_http`/`recibir_http` | No |
| notas.py (1,098) | Las notas de una grabación en una llamada: resumen, capítulos, mapa, pendientes, preguntas, fuentes por minuto | Haiku, una sola llamada |
| biblioteca.py (953), biblioteca_web.py (475) | Tus grabaciones con búsqueda (SQLite FTS5) y su página en 127.0.0.1:8768 | Solo si tocas «Responder con IA» |
| hablantes.py (506) | Quién habla en una grabación (pyannote community-1, opcional, unos 2 GB con PyTorch) y voces conocidas por similitud coseno ≥ 0.62 | No |
| hoja_notas.py (541), mapa_dibujo.py (128) | El Word y el PDF de las notas; el mapa mental como imagen | No |
| estudio.py, repaso_espaciado.py, digest.py | Preguntas tipo examen, el repaso de lo que fallaste y «Tu día en clases» | Una vez por grabación |
| trabajos_cel.py (64) | La barra de progreso de cada audio que subes desde la app | No |
| celular.py (281) | Alarmas que suenan de verdad en el cel (ntfy y Pushover) | No |
| recordatorios.py (677) | Recordatorios, timers y alarmas sin Claude, en `~/.onix/recordatorios.json`. Desde la 5.21, la alarma insistente y el nombre de la alarma | No |
| escuela.py (472), semana.py (209) | Entregas de Canvas por el feed .ics; bloques en los huecos de tu Google Calendar | No |
| google.py (503) | Gmail por IMAP y Calendar por iCal (solo lectura); con «Conectar Google», las APIs de Gmail y Calendar (solo lectura); mandar correo por SMTP con la contraseña de app | No |
| navegador.py (587), pestanas.py (229) | Tu navegador con la extensión (puerto 8767). Sin ella, en tu PC y tu Mac la tarea web pasa a usar la compu (5.77); la ventana propia con Playwright queda solo para la nube. Pestañas con UI Automation | Lo dirige Jarvis |
| gdocs.py, office.py, firmar.py | Google Docs en vivo; Word y Excel abiertos (COM); tu firma en PDF o Word | El texto lo escribe Claude |
| pantalla.py (692), ocr.py (175) | Capturas, pegar donde está tu cursor, la ventana activa, la isla siempre arriba, estilo de Windows 11; OCR de Windows | Solo si Windows no puede leer |
| redaccion.py (161) | Reglas del corrector y su revisión local | Haiku para corregir |
| spotify.py (501) | Spotify con tu cuenta (login PKCE), `_mejor_pista` y la búsqueda con la llave de la app | No |
| medios.py, audio.py, controles.py | Play, pausa y siguiente a la app que toca; volumen y salida de audio; brillo, no molestar, suspender | No |
| notificaciones.py, sin_contestar.py | Notificaciones de Windows; chats y correos sin contestar | No |
| whatsapp.py, wa_audio.py, wa_web.py | WhatsApp: mensajes, archivos y audios con la voz de Ónix; WhatsApp Web en la nube | No |
| portapapeles.py, memoria.py, platica.py | Historial de lo copiado (en memoria); `~/.onix/memoria.md`; la bitácora de la plática | No |
| gastos.py, horas.py, enfoque.py | Gastos por voz en Gastos.xlsx; horas por proyecto según la ventana; modo estudio | No |
| rutinas.py, compras.py, pedidos.py, precios.py | Una frase, varias acciones; compras, pedidos y avisos de precio | No (la compra la guía Jarvis) |
| gamz.py | Prospectos de GAMZ | Solo los borradores de GAMZ |
| clima.py, dinero.py, bolsa.py | Clima (Open-Meteo), dólar y acciones de fuentes públicas | No |
| uso.py, claude_sesiones.py, claude_cel.py | Cuánto llevas de tu plan; qué sesiones de Claude Code trabajan; Claude Code desde el cel | Lo que le pidas desde el cel |
| huella.py, sistema.py, respaldo.py | Solo tu voz; CPU, RAM, disco y GPU; el aviso semanal de GitHub | No |
| inicio.py, rutas.py, modulos.py, perfil.py | Accesos directos, dónde viven los archivos, qué módulos están prendidos y tu perfil | No |
| ajustes.py (2,402) | La ventana de Ajustes en la compu | No |
