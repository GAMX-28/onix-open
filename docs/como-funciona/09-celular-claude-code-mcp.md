*[English](../how-it-works/09-celular-claude-code-mcp.md)*

# El celular, Claude Code y MCP

El control remoto de Ónix es la app del cel. Lo que escribes en su chat entra por `Cerebro.a_la_orden(texto, origen)`, la misma puerta que tu voz, y lo que Ónix te manda llega a la app por `nucleo/al_cel.py`. Antes ese papel lo hacía un bot de Telegram, que se quitó a principios de noviembre.

## Lo que Ónix te manda (nucleo/al_cel.py)

- **Avisos.** Cada mensaje queda en la lista de avisos de Inicio y llega como notificación del teléfono por Web Push desde tu nube. Se guardan los últimos 40 (`_MAX`) en `~/.onix/avisos_app.json`.
- **Botones.** Si el aviso trae botones (Permitir, Actualizar, Ver), salen en la app y el toque regresa a la compu que lo creó.
- **Permisos.** `permiso(pid, descripcion)` saca la pregunta en Inicio y en el chat con Permitir y Negar.
- **Archivos, capturas y audios** (`mandar_archivo`, `mandar_foto`, `mandar_voz`) van al buzón de la app, en tu nube, y se borran solos a los 7 días. Los ejecutables no se mandan (`_EJECUTABLES`).
- El resto de Ónix le habla con los mismos nombres que usaba antes (`mandar`, `mandar_archivo`, `permiso`), así que quien avisa algo no sabe ni necesita saber cómo llega.

## Alarmas que suenan en el cel (nucleo/celular.py)

Los avisos de la app son notificaciones normales. Para que suene como alarma, Ónix usa Pushover en iPhone o ntfy en Android: publica en un tema privado tuyo, de nombre largo al azar, y los botones «Ya» y «10 min más» le contestan por otro tema que Ónix escucha solo mientras hay una alarma pendiente. Un «Ya» en cualquier lado llama a `atender_aviso()`, que calla todo: compu, celular y Pin.

Desde la 5.21 hay alarmas insistentes. Si al ponerla dices «sí o sí», «a fuerza» o «asegura que me despierte», suena en la compu, el Pin y el cel aunque estés junto a la compu, aguanta 15 minutos en vez de 2 y al cel le insiste cada minuto hasta que le des «Ya».

## Claude Code avisa a Ónix

Tres scripts chiquitos conectan Claude Code con Ónix por 127.0.0.1:8765, en la PC y en la Mac. Los instala `instalar_hooks.py` en `~/.claude/settings.json` con respaldo y sin tocar tus otros hooks; si ya tenías una barra de estado, la guarda en `~/.onix/statusline_original.json` y la sigue mostrando.

| Script | Hooks de Claude Code | Qué hace |
| --- | --- | --- |
| hook_onix.py | Stop, Notification, UserPromptSubmit, PostToolUse, SessionEnd | Le pasa el evento a Ónix: coral mientras trabaja, amarillo si te necesita, verde al terminar |
| permiso_onix.py | PermissionRequest | Si estás en la compu no hace nada y Claude Code pregunta como siempre. Si no estás, Ónix manda la petición a la app con Permitir y Negar y aquí se espera tu respuesta |
| statusline_onix.py | La barra de estado, en cada respuesta | Le pasa a Ónix tu uso del plan (`rate_limits` de 5 h y 7 días) |

Si Ónix está cerrado, los tres salen en silencio: nunca frenan a Claude Code. Si no estás en la compu (más de 3 minutos sin tocarla, `avisar_al_cel_si_no_estoy_min`), los «terminó» y «te necesita» llegan a la app.

### Lo que cambió en la 5.20

- **El aviso de permiso se quita solo.** Antes se quedaba en la isla hasta media hora si contestabas en la terminal y no llegaba otro aviso de esa sesión. Ahora, en cuanto Claude Code suelta el hook (aprobaste, negaste, le pediste otra cosa o diste Esc), el aviso se quita de la isla y de la app. Un plan nuevo de la misma sesión quita el aviso del plan anterior, y una sesión parada esperando que le escribas suelta los que tuviera.
- **«Quitar aviso».** La tarjeta de un permiso de Claude Code trae ese botón: se va de la isla sin contestar y la pregunta sigue en la terminal. El título de la tarjeta es «Falta tu permiso».
- **«Terminó» solo cuando terminó.** El hook Stop llega cuando Claude Code acaba su respuesta, aunque haya dejado un comando o un subagente en segundo plano que lo va a despertar. Ónix lee esas tareas del hook, la isla dice «en segundo plano» y «terminó» sale cuando ya no queda nada corriendo.
- **El plan, en un aviso.** Un plan de Claude Code llega a la app completo en un solo aviso con sus botones, y tocar la notificación abre la app en ese aviso.

### Lo que cambió en la 5.23

- **Quitar una sesión en pausa.** En la isla, la × sale en todas las sesiones menos la que está trabajando y la que dejó algo corriendo. Si la sesión estaba esperando un permiso, su tarjeta se va con ella. El detalle está en «La gomita y las sesiones de Claude Code».

## Ónix como conector de Claude (MCP)

`instalar_mcp.py` deja a Ónix como conector en Claude de escritorio y en Claude Code de tu compu: desde cualquier chat de Claude le puedes pedir algo a Ónix. No toca tus otros conectores y antes de escribir hace un respaldo. Para claude.ai la nube expone `/mcp/<clave>`: la clave va en la dirección del conector y se cambia desde la app (Ajustes › Conectar con Claude); la vieja deja de servir al momento.
