*[Español](../como-funciona/01-como-encaja.md)*

# How it all fits together

Ónix does not live on a single computer. It is five pieces that talk to each other: your computers (the Windows PC, the Mac and any others you add), the cloud, the phone app, the Ónix Pin and Claude. This chapter says who talks to whom; the other chapters go inside each piece.

- **Your computers** run the same `app.py` with the same `nucleo/`: the island on the screen (the floating bar at the top of the screen), the ear, Whisper and the tools.
- **The cloud** is a Linux server. That is where `nube/servidor.py` (your app and the list of your computers), `nube_onix.py` (the Ónix without an island, which answers when no computer is on) and `nube/portal.py` (the onixpin.com accounts, the billing and the public page) run.
- **The phone app** is a page made with React (`app_cel/src/`) that also goes inside the iPhone app (`app_ios/`, Capacitor).
- **The Ónix Pin** records, draws and sends clicks. Everything else is done by the computer or the cloud.
- **Claude** comes in through the Claude Agent SDK, and only when the fast brain did not understand the command.

The Python code is about 76,000 lines: `app.py` (7,103), `nucleo/` (117 modules, 52,730, plus 1,074 in `nucleo/video/`) and `nube/` (33 files, 15,304). The phone app is about 15,600 lines of JSX, JS and CSS in `app_cel/src/`, and the Pin firmware is 3,815 lines in `src/main.cpp` plus its `include/`. The counts come from `wc -l` on Ónix version 5.77 (branch `main`) and Pin 0.9.10, as of November 27, 2026.

*The arrows start at whoever opens the connection. Nobody opens a connection to the Pin: it asks. Claude only comes in if the fast brain did not understand the command.*

## Who talks to whom

| From → to | How | What for |
| --- | --- | --- |
| Computer → cloud | `POST /api/compu` every 15 s, plus `/api/latido` and `/api/eventos`, with the cloud token (`nucleo/eventos.py`, `nucleo/compus.py`) | Say that it is on and what it can do, and find out if it is its turn to answer |
| App → cloud | https to `nube/servidor.py`, routes `/app/*`, with one session per device (`nube/seguridad_app.py`) | Everything in the app |
| Cloud → the computer that answers | The `/cel/*` routes of the bridge (`nucleo/pin.py`, port 8766). If it cannot reach it directly, through the tunnel where the computer asks (`nucleo/tunel_pc.py`) | What you ask for in the app that only lives on the computer: screen, settings, signature |
| Cloud → phone | Web Push from `servidor.py`; the notices are built by `nucleo/al_cel.py` | Notices, permission requests with buttons, and alarms |
| Pin → computer | HTTP on your Wi-Fi to `/pin/*` (port 8766), each request signed with HMAC. It finds the computer with a UDP packet to 8769 | Voice, faces, buttons, firmware |
| Pin → cloud | WireGuard over UDP 51820; inside, it only reaches `/pin/*` | When there is no computer on your Wi-Fi |
| Claude Code → computer | Local HTTP on 127.0.0.1:8765 | Hooks, permissions and status bar |
| Computer or cloud → Claude | Claude Agent SDK | What the fast brain did not understand |

There is no Telegram anymore. Since early November everything Ónix sends you arrives in the app: `nucleo/telegram.py` and `nube/telegram_relevo.py` were deleted and `nucleo/al_cel.py` took their place.

## The rule for who answers

It used to be "the PC, and if it has no heartbeat, the Mac". Now you can have as many computers as you want and the cloud decides (`docs/compus.md`):

1. Each install has a stable id in `~/.onix/compu.json`. Every 15 s it sends the cloud `POST /api/compu` with its name, system, version, whether the Pin is nearby and what it can do (ffmpeg, Whisper, graphics card, WhatsApp). The cloud keeps them in the `compus` table, up to 20.
2. The first computer that is on (one that sent a heartbeat less than 45 s ago) answers, in the order you set in App › Tus compus (Your computers). The ones you did not put in order go like before: Windows first, then oldest first. The response from `/api/compu` tells each one whether it is its turn.
3. The one that answers sends its heartbeat as «pc». That is why the app, the Pin and the Atajo (the iPhone Shortcut) reach it without knowing it changed, and it is the only one that rings alarms and reminders (`Subidor.puede_sonar`).
4. The others send their heartbeat as «segunda» ("second") and stay as backup, in that order.
5. With all of them off, `nube_onix.py` answers, and the Pin comes in through WireGuard.

| Situation | Who answers | The app and the Pin |
| --- | --- | --- |
| Several computers on | The first one in your order | They reach that one; in App › Tus compus you can see the others |
| The first one turns off | The next one that is on, once the first one has gone 45 s without a heartbeat | Same as before, with the one that took its place |
| All off | `nube_onix.py` | The app talks to the cloud; the Pin, through the tunnel |
| A computer with an old cloud | The old rule | If `/api/compu` answers 404, the computer keeps the usual heartbeat |

You add a new computer from App › Tus compus › Agregar compu (Add computer), which gives you a 6-digit code (10 minutes, single use). On the new computer you run `VINCULAR_COMPU.command` (Mac) or `VINCULAR_COMPU.bat` (Windows) with the address and the code, and the cloud gives it its token and the settings that are not specific to that computer.

## How up to date each chapter is

This document was written with version 4.16 (October 25, 2026) and checked on November 20 against the code of Ónix 5.20 and Pin 0.9.0. On November 21, the changes from 5.21 to 5.24 were added; they are in "From 4.16 to 5.24". On November 27, the changes from 5.25 to 5.77 and from Pin 0.9.1 to 0.9.10 were added; they are in "From 5.25 to 5.77". That day the counts and the chapters those changes touch were also brought up to date. Not all chapters were checked the same way, and it is good to know that before you trust a number.

| Chapters | How they were checked |
| --- | --- |
| How it all fits together, From 4.16 to 5.24, The phone, Claude Code and MCP | Written again with the 5.20 code, and the 5.21 to 5.24 part with the 5.24 code |
| From 5.25 to 5.77, and the part about using the computer in "Ónix on the Mac" and "Jarvis" | Written on November 27 with the 5.77 code and the commit messages of each version |
| The Pin bridge, The Pin firmware, The Pin's own faces, The hardware | Checked line by line against firmware 0.9.0, `nucleo/pin.py`, `nucleo/pin_pantallas.py` and the CONEXIONES files in the repo. On November 27 they got the firmware 0.9.1 to 0.9.10 changes (connect mode, networks, QR) and the new faces from the `pin-joya` branch |
| The rest | Text from 4.16. Everything about Telegram was removed, along with anything that named files or functions that no longer exist; the line counts were taken again; every file, function, constant or path name that is left was searched for in the 5.20 code and is there. The times, limits and steps in those chapters were not measured again one by one |

Each chapter in the last row says so under its title. What changed after 4.16 that those chapters do not cover yet is collected in the next two chapters.
