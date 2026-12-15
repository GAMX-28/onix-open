*[Español](../como-funciona/07-jarvis.md)*

# Jarvis, the brain with Claude

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

`nucleo/jarvis.py` (3,988 lines) is a single Claude that stays on. It uses the Claude Agent SDK (`ClaudeSDKClient`), remembers the conversation and answers by streaming: the island and the voice start with the first sentence.

## With your plan or with the API

`_entorno()` decides what each session pays with. With nothing in Ajustes (Settings) it uses your Claude Code session (your plan). With an API key (`api_key` in Ajustes › Tu cuenta de Claude, Settings › Your Claude account) it uses the API for chatting and for long jobs (with `api_key_en_tareas: false` those stay on your plan). If what you enter starts with `sk-ant-oat`, it is the token of your Claude Pro/Max (`claude setup-token`): that is your plan, not the API, and it goes in `CLAUDE_CODE_OAUTH_TOKEN`. If the credits run out or the key fails, it goes back to your plan for 6 hours and lets you know in the app, no more than once every 12 hours. Long jobs run with medium effort (`esfuerzo_tareas`): almost as good and quite a bit cheaper.

## How it is put together (_opciones)

- **Instructions** (`SISTEMA`): who you are, your contacts, your projects, your memory (memoria.md), the tone you picked (`TONOS`: respetuoso, casual or de compas, that is respectful, casual or buddy) and a piece of the recent conversation.

- **Ónix tools**: 106 defined with `@tool` (`pin_mostrar` is only added with the Pin active), filtered by the modules you have turned on (`modulos.herramienta_permitida`) and mounted as an internal MCP server called `onix` (`create_sdk_mcp_server`), plus the Claude Code ones: terminal, files and web search. In the cloud, `Bash`, `BashOutput`, `KillShell`, `KillBash` and `WebFetch` are also removed.

- **Permissions**: no tool goes in `allowed_tools`, on purpose, because whatever is there gets approved automatically. They all go through `_permitir()`, which asks `nucleo/permisos.py`. Sensitive things show up as Permitir / Negar (Allow / Deny) in the island or in the app.

- **Out** (`disallowed_tools`): `Task`, `Agent`, `NotebookEdit`, `TodoWrite`, `AskUserQuestion`. Each subagent is another Claude spending, and their descriptions were sent with every message.

- **Model** (`_modelo_para(texto)`): Haiku if the command has 40 words or fewer and does not fall into `_PESADO` (analyze, draft, code, form, exam, multi-step purchases); otherwise, the heavy one (`modelo`, Sonnet). A «sí» ("yes") or «hazlo» ("do it") of 4 words or fewer within 2 minutes of something heavy stays on the heavy one. Assignments for the Tec (Tec de Monterrey) and long documents go with `modelo_tareas` (Opus).

## The tools, by group

| Group | Tools |
| --- | --- |
| Apps and web | abrir_app, cerrar_app, abrir_url, navegar, pestana, ventana, teclas, buscar_vuelos |
| Music and video | youtube_reproducir, youtube_buscar, spotify_reproducir, spotify_buscar, spotify_control, medios, medios_app, volumen, salida_audio |
| Messages | whatsapp_mensaje, whatsapp_llamar, whatsapp_audio, whatsapp_leer, whatsapp_archivo, correo, correo_mandar, mensaje_al_celular, enviar_archivo |
| Your screen and text | captura_pantalla, ver_pantalla, control_pc, escribir_texto, escribir_en_cursor, editar_texto_activo, copiar_portapapeles, portapapeles_historial, copiar_texto_pantalla |
| Office, Google and signatures | office_leer, word_escribir, word_reemplazar, excel_escribir, google_docs, firmar_documento |
| Claude | claude_chat, claude_app, claude_code, claude_en_proyecto, claude_code_pedido, tarea_en_segundo_plano, terminal_proyecto, uso_claude |
| Schedule and school | recordatorio_crear, recordatorios_listar, recordatorio_cancelar, agenda, tareas_tec, entregas_tec, plan_semana, estudiar, grabar_clase, grabaciones |
| Your PC | brillo, no_molestar, minimizar_ventanas, bloquear_pc, suspender_pc, apagar_pc, buscar_archivo, notificaciones, modo_enfoque, pc_y_nube |
| Your data | memoria, platica_buscar, mis_datos, contrasena, gastos, horas_proyectos, sin_contestar |
| Money and shopping | dolar, compra, pedidos, precio and gamz |
| Other | clima, rutina, buscar_celular, pin_mostrar (only if the Pin is active) |
| Added after 4.16 | usar_compu, en_tu_compu, compus, mostrar_visual, grafica, convertir_video, correo_buscar, llamada_telefono, juntar_audios, proyecto_archivos, pendientes, modo_ausente, pulso, tareas_automaticas, vida, repartidor (5.41) |

## Using the computer and browsing (5.73 and 5.77)

- **Any task inside a program goes to using the computer** (`usar_compu`). The tool's description says it this way since 5.73: KiCad, Finder or File Explorer, Notes, Word, Excel or any program, even if you do not say «mira mi pantalla» ("look at my screen"), and if it is not open it opens it. It takes a single thing, `instruccion`: the whole task in one sentence with the details you gave. It is the tool from the demo («hazme una PCB en KiCad de un parpadeador con un 555», "make me a KiCad PCB for a 555 blinker"). For a single click there is `control_pc`.

- **How it works.** `computadora.hacer()` sends the API the task, the `computer_toolset_20260801` tool and `pedir_permiso`, with the `claude-sonnet-5-5` model and your API key (this path does not use your plan). Claude answers with an action, Ónix does it (`hacer_accion`), takes the new screenshot and sends it back, up to 150 steps. Before sending, paying, deleting or publishing it uses `pedir_permiso` and Permitir (Allow) shows up in the island; it never types passwords, and it can be canceled between one step and the next.

- **Browsing without the extension (5.77).** Pages go through `navegar`, which drives your browser with the extension and is faster. If the extension does not answer, on your PC and your Mac a separate window no longer opens: `navegador.py` raises `SinExtension` and the tool answers Claude to do the whole web task with `usar_compu` in your usual browser, without using `navegar` again for that command, and to tell you at the end to turn on the extension.

## Long jobs

`tarea_en_segundo_plano` opens a second agent (another `ClaudeSDKClient`) with the tasks model, so the main one keeps answering you. When it finishes it lets you know in the island and, if you asked for it, sends the result to the phone app.

## So it does not overspend

- If Claude handled a phrase with a single simple tool, `_aprender_de_jarvis()` saves it and next time it goes straight through.

- «Ónix», «oye Ónix» ("hey Ónix") or «hola» ("hi") on their own: it answers «Dime» ("Tell me") right there (`_solo_nombre`).

- Typos: «sigueinte cancion» (a misspelled "next song") gets corrected with `_sin_dedazos` (`difflib`, words of 4 letters or more) and the fast brain handles it.

- **Fresh session** every 12 commands or after an hour without talking to it, because each message resends the whole conversation. If it was cut because of the 12 commands, the instructions carry 20 lines from the last hour to keep the thread; if it was because of an hour without use (or it was just turned on), only 8 lines from the last half hour (`_platica_para_sesion`). It looks up older stuff with `platica_buscar` if you ask it to.

- It reconnects by itself when the PC wakes up from sleep (`_vigilar_suspension`): otherwise the first command took a long time.

- Opening Canvas, sending several files and searching for files by name are handled without Claude.

- Your plan usage comes for free: Claude Code passes it to its status bar (`statusline_onix.py`) and the SDK brings it with each answer (`uso_desde_cli`).
