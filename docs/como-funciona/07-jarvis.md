*[English](../how-it-works/07-jarvis.md)*

# Jarvis, el cerebro con Claude

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

`nucleo/jarvis.py` (3,988 líneas) es un solo Claude que se queda prendido. Usa el Claude Agent SDK (`ClaudeSDKClient`), recuerda la plática y contesta en streaming: la isla y la voz empiezan con la primera frase.

## Con tu plan o con la API

`_entorno()` decide con qué paga cada sesión. Sin nada en Ajustes usa tu sesión de Claude Code (tu plan). Con una API key (`api_key` en Ajustes › Tu cuenta de Claude) usa la API para platicar y para los trabajos largos (con `api_key_en_tareas: false` esos se quedan con tu plan). Si lo que pones empieza con `sk-ant-oat` es el token de tu Claude Pro/Max (`claude setup-token`): es tu plan, no la API, y va en `CLAUDE_CODE_OAUTH_TOKEN`. Si se acaban los créditos o la llave falla, regresa a tu plan 6 horas y te avisa en la app, no más de una vez cada 12 horas. Los trabajos largos van con esfuerzo medio (`esfuerzo_tareas`): casi igual de buenos y bastante más baratos.

## Cómo se arma (_opciones)

- **Instrucciones** (`SISTEMA`): quién eres, tus contactos, tus proyectos, tu memoria (memoria.md), el tono que escogiste (`TONOS`: respetuoso, casual o de compas) y un pedazo de la plática reciente.

- **Herramientas de Ónix**: 106 definidas con `@tool` (`pin_mostrar` solo se agrega con el Pin activo), filtradas por los módulos que tengas prendidos (`modulos.herramienta_permitida`) y montadas como un servidor MCP interno llamado `onix` (`create_sdk_mcp_server`), más las de Claude Code: terminal, archivos y búsqueda web. En la nube además se quitan `Bash`, `BashOutput`, `KillShell`, `KillBash` y `WebFetch`.

- **Permisos**: ninguna herramienta va en `allowed_tools` a propósito, porque lo que está ahí se aprueba solo. Todas pasan por `_permitir()`, que le pregunta a `nucleo/permisos.py`. Lo sensible sale como Permitir / Negar en la isla o en la app.

- **Fuera** (`disallowed_tools`): `Task`, `Agent`, `NotebookEdit`, `TodoWrite`, `AskUserQuestion`. Cada subagente es otro Claude gastando, y sus descripciones se mandaban en cada mensaje.

- **Modelo** (`_modelo_para(texto)`): Haiku si la orden tiene 40 palabras o menos y no cae en `_PESADO` (analiza, redacta, código, formulario, examen, compras de varios pasos); si no, el pesado (`modelo`, Sonnet). Un «sí» o «hazlo» de 4 palabras o menos en los 2 minutos siguientes a algo pesado sigue con el pesado. Las tareas del Tec y los documentos largos van con `modelo_tareas` (Opus).

## Las herramientas, por grupo

| Grupo | Herramientas |
| --- | --- |
| Apps y web | abrir_app, cerrar_app, abrir_url, navegar, pestana, ventana, teclas, buscar_vuelos |
| Música y video | youtube_reproducir, youtube_buscar, spotify_reproducir, spotify_buscar, spotify_control, medios, medios_app, volumen, salida_audio |
| Mensajes | whatsapp_mensaje, whatsapp_llamar, whatsapp_audio, whatsapp_leer, whatsapp_archivo, correo, correo_mandar, mensaje_al_celular, enviar_archivo |
| Tu pantalla y texto | captura_pantalla, ver_pantalla, control_pc, escribir_texto, escribir_en_cursor, editar_texto_activo, copiar_portapapeles, portapapeles_historial, copiar_texto_pantalla |
| Office, Google y firmas | office_leer, word_escribir, word_reemplazar, excel_escribir, google_docs, firmar_documento |
| Claude | claude_chat, claude_app, claude_code, claude_en_proyecto, claude_code_pedido, tarea_en_segundo_plano, terminal_proyecto, uso_claude |
| Agenda y escuela | recordatorio_crear, recordatorios_listar, recordatorio_cancelar, agenda, tareas_tec, entregas_tec, plan_semana, estudiar, grabar_clase, grabaciones |
| Tu PC | brillo, no_molestar, minimizar_ventanas, bloquear_pc, suspender_pc, apagar_pc, buscar_archivo, notificaciones, modo_enfoque, pc_y_nube |
| Datos tuyos | memoria, platica_buscar, mis_datos, contrasena, gastos, horas_proyectos, sin_contestar |
| Dinero y compras | dolar, compra, pedidos, precio y gamz |
| Otros | clima, rutina, buscar_celular, pin_mostrar (solo si el Pin está activo) |
| Agregadas después de la 4.16 | usar_compu, en_tu_compu, compus, mostrar_visual, grafica, convertir_video, correo_buscar, llamada_telefono, juntar_audios, proyecto_archivos, pendientes, modo_ausente, pulso, tareas_automaticas, vida, repartidor (5.41) |

## Usar la compu y navegar (5.73 y 5.77)

- **Cualquier tarea dentro de un programa va a usar la compu** (`usar_compu`). La descripción de la herramienta lo dice así desde la 5.73: KiCad, Finder o el Explorador, Notas, Word, Excel o cualquier programa, aunque no digas «mira mi pantalla», y si no está abierto lo abre. Recibe una sola cosa, `instruccion`: la tarea completa en una frase con los datos que diste. Es la herramienta de la demo («hazme una PCB en KiCad de un parpadeador con un 555»). Para un solo clic está `control_pc`.

- **Cómo trabaja.** `computadora.hacer()` le manda a la API la tarea, la herramienta `computer_toolset_20260801` y `pedir_permiso`, con el modelo `claude-sonnet-5-5` y tu API key (este camino no usa tu plan). Claude contesta una acción, Ónix la hace (`hacer_accion`), toma la foto nueva y se la regresa, hasta 150 pasos. Antes de mandar, pagar, borrar o publicar usa `pedir_permiso` y sale Permitir en la isla; nunca escribe contraseñas, y se puede cancelar entre un paso y otro.

- **Navegar sin la extensión (5.77).** Las páginas van con `navegar`, que maneja tu navegador con la extensión y es más rápido. Si la extensión no contesta, en tu PC y tu Mac ya no se abre una ventana aparte: `navegador.py` levanta `SinExtension` y la herramienta le contesta a Claude que haga toda la tarea web con `usar_compu` en tu navegador de siempre, sin volver a usar `navegar` en esa orden, y que al final te diga que actives la extensión.

## Trabajos largos

`tarea_en_segundo_plano` abre un segundo agente (otro `ClaudeSDKClient`) con el modelo de tareas, para que el principal te siga contestando. Al acabar te avisa en la isla y, si lo pediste, te manda el resultado a la app del cel.

## Para no gastar de más

- Si Claude resolvió una frase con una sola herramienta simple, `_aprender_de_jarvis()` la guarda y la próxima vez va directo.

- «Ónix», «oye Ónix» u «hola» solos: contesta «Dime» ahí mismo (`_solo_nombre`).

- Errores de dedo: «sigueinte cancion» se corrige con `_sin_dedazos` (`difflib`, palabras de 4 letras o más) y lo resuelve el cerebro rápido.

- **Sesión fresca** cada 12 órdenes o tras una hora sin hablarle, porque cada mensaje reenvía toda la plática. Si se cortó por las 12 órdenes, las instrucciones llevan 20 líneas de la última hora para seguir el hilo; si fue por una hora sin uso (o recién prendido), solo 8 líneas de la última media hora (`_platica_para_sesion`). Lo viejo lo busca con `platica_buscar` si se lo pides.

- Se reconecta sola cuando la PC despierta de suspender (`_vigilar_suspension`): si no, la primera orden tardaba.

- Abrir Canvas, mandar varios archivos y buscar archivos por nombre se resuelven sin Claude.

- El uso de tu plan llega gratis: Claude Code se lo pasa a su barra de estado (`statusline_onix.py`) y el SDK lo trae en cada respuesta (`uso_desde_cli`).
