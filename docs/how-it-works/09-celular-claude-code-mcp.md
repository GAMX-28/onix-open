*[Español](../como-funciona/09-celular-claude-code-mcp.md)*

# The phone, Claude Code and MCP

Ónix's remote control is the phone app. What you type in its chat comes in through `Cerebro.a_la_orden(texto, origen)`, the same door as your voice, and what Ónix sends you reaches the app through `nucleo/al_cel.py`. Before, a Telegram bot did that job; it was removed in early November.

## What Ónix sends you (nucleo/al_cel.py)

- **Notices.** Each message stays in the notices list on Inicio (Home) and arrives as a phone notification through Web Push from your cloud. The last 40 (`_MAX`) are kept in `~/.onix/avisos_app.json`.
- **Buttons.** If the notice has buttons (Permitir, Actualizar, Ver: Allow, Update, View), they show up in the app and the tap goes back to the computer that created it.
- **Permissions.** `permiso(pid, descripcion)` puts the question on Inicio and in the chat with Permitir and Negar (Allow and Deny).
- **Files, screenshots and audio** (`mandar_archivo`, `mandar_foto`, `mandar_voz`) go to the app's inbox, on your cloud, and delete themselves after 7 days. Executables are not sent (`_EJECUTABLES`).
- The rest of Ónix talks to it with the same names it used before (`mandar`, `mandar_archivo`, `permiso`), so whoever sends a notice does not know, and does not need to know, how it gets there.

## Alarms that ring on the phone (nucleo/celular.py)

The app's notices are normal notifications. To make it ring like an alarm, Ónix uses Pushover on iPhone or ntfy on Android: it publishes to a private topic of yours, with a long random name, and the «Ya» ("Done") and «10 min más» ("10 more min") buttons answer it through another topic that Ónix only listens to while there is a pending alarm. A «Ya» anywhere calls `atender_aviso()`, which silences everything: computer, phone and Pin.

Since 5.21 there are insistent alarms. If when you set it you say «sí o sí», «a fuerza» or «asegura que me despierte» ("no matter what", "I really have to" or "make sure I wake up"), it rings on the computer, the Pin and the phone even if you are right at the computer, lasts 15 minutes instead of 2, and keeps nagging the phone every minute until you hit «Ya».

## Claude Code tells Ónix

Three tiny scripts connect Claude Code with Ónix through 127.0.0.1:8765, on the PC and on the Mac. `instalar_hooks.py` installs them in `~/.claude/settings.json` with a backup and without touching your other hooks; if you already had a status bar, it saves it in `~/.onix/statusline_original.json` and keeps showing it.

| Script | Claude Code hooks | What it does |
| --- | --- | --- |
| hook_onix.py | Stop, Notification, UserPromptSubmit, PostToolUse, SessionEnd | Passes the event to Ónix: coral while it works, yellow if it needs you, green when it finishes |
| permiso_onix.py | PermissionRequest | If you are at the computer it does nothing and Claude Code asks as usual. If you are not, Ónix sends the request to the app with Permitir and Negar, and this script waits here for your answer |
| statusline_onix.py | The status bar, on every answer | Passes your plan usage to Ónix (the 5 h and 7 day `rate_limits`) |

If Ónix is closed, all three exit quietly: they never hold up Claude Code. If you are not at the computer (more than 3 minutes without touching it, `avisar_al_cel_si_no_estoy_min`), the «terminó» ("done") and «te necesita» ("needs you") notices go to the app.

### What changed in 5.20

- **The permission notice goes away by itself.** Before, it stayed on the island for up to half an hour if you answered in the terminal and no other notice came from that session. Now, as soon as Claude Code releases the hook (you approved, denied, asked it for something else or hit Esc), the notice is removed from the island and the app. A new plan from the same session removes the notice of the previous plan, and a session that stopped waiting for you to write releases any it had.
- **«Quitar aviso» ("Dismiss notice").** The card for a Claude Code permission has that button: it leaves the island without answering and the question stays in the terminal. The card's title is «Falta tu permiso» ("Your permission is needed").
- **«Terminó» only when it is done.** The Stop hook arrives when Claude Code finishes its answer, even if it left a command or a subagent in the background that is going to wake it up. Ónix reads those tasks from the hook, the island says «en segundo plano» ("in the background") and «terminó» shows up when nothing is left running.
- **The plan, in one notice.** A Claude Code plan arrives in the app complete in a single notice with its buttons, and tapping the notification opens the app on that notice.

### What changed in 5.23

- **Removing a paused session.** In the island, the × shows on every session except the one that is working and the one that left something running. If the session was waiting for a permission, its card goes away with it. The details are in "The gomita and the Claude Code sessions".

## Ónix as a Claude connector (MCP)

`instalar_mcp.py` sets Ónix up as a connector in Claude desktop and in Claude Code on your computer: from any Claude chat you can ask Ónix for something. It does not touch your other connectors and it makes a backup before writing. For claude.ai the cloud exposes `/mcp/<clave>`: the key goes in the connector's address and you change it from the app (Ajustes › Conectar con Claude, Settings › Connect with Claude); the old one stops working right away.
