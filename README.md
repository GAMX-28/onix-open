*[Español](README.es.md)*

# Ónix

<p>
  <img src="docs/img/onix-pin-portada.jpg" width="24%" alt="The Ónix Pin with its two eyes on the round screen">
  <img src="docs/img/onix-pin-arriba.jpg" width="24%" alt="The Ónix Pin seen from above, with the crown and the record button">
  <img src="docs/img/onix-pin-circuito.jpg" width="24%" alt="The Pin circuit, wired by hand">
  <img src="docs/img/placa-base-v1.png" width="24%" alt="The Pin base board v1 in KiCad">
</p>

Ónix is a personal voice assistant that lives at the top of your screen, in an island with a little jelly blob (the gomita) that listens to you. You say «Ónix» and what you want, and the everyday stuff (opening apps, music, volume, reminders, WhatsApp) runs right away on your computer without spending anything. Whatever needs thinking goes to Claude with access to your computer, and anything sensitive asks you first. It also has its own cloud server that answers when your computer is off, a phone app, and a wearable, the Ónix Pin, that records your classes and lets you talk to it without taking out your phone. It's an open project so any student can build their own for free.

> **Ónix speaks Spanish.** Voice commands, the island and the phone app are in Spanish. Recordings can be transcribed in other languages (`idioma_grabaciones` in [settings](docs/guides/5-settings.md)).

## What it does

- **You talk or type to it.** Say «Ónix» and your command, use a keyboard shortcut, or type in the island. The wake word and the transcription (Vosk and Whisper) run on your computer, the audio never leaves it.
- **The everyday stuff without using Claude.** Opening apps and websites, YouTube and Spotify, volume, brightness, windows, Do Not Disturb, timers, alarms, reminders, the weather and the exchange rate.
- **Everything else with Claude.** An agent with access to your computer that searches the web, uses your files and the terminal, makes Word documents and remembers the conversation. Harmless things it just does; installing, deleting, touching keys or money shows you **Permitir / Negar** (Allow / Deny).
- **Classes and meetings.** «Graba la clase» ("record the class") records your mic and whatever plays on the computer, transcribes it on your computer and leaves you the summary, the to-dos and the dates in a Word file.
- **School and email.** Your Canvas assignments (with the calendar link), Gmail and Google Calendar, and sending emails from your Gmail.
- **WhatsApp.** Sending messages and voice notes; on Windows it can also read what you got without opening the app and tell you which chats you haven't answered.
- **Your browser.** With the extension, it opens pages, searches, fills in forms and compares prices in your window while you watch.
- **Claude Code in the island.** It tells you when a session finishes or needs you, lets you approve permissions from your phone and shows how much of your plan you have left.
- **Your day.** Expenses and hours per project in Excel, focus mode, routines, memory («acuérdate de que...», "remember that..."), dictation and a spell checker that respects how you write.
- **Phone app.** Chat with your Ónix, notifications with buttons, alarms that actually ring (Pushover or ntfy), your recordings with their notes, and the files you ask it to send «al cel» (to your phone).
- **Ónix Pin.** A pin with a round screen, a crown and a record button: it records classes, you hold the crown to talk to it, and it shows watch faces with the time, the weather or your next assignment.

The full list of commands is in [COMMANDS.md](COMMANDS.md). The write-up of the Pin with photos, measurements and known limitations is in [docs/project-report.md](docs/project-report.md).

## How it's built

There are four parts. Only the first one is required.

1. **Your computer** (Windows or Mac). It runs `app.py`: the island, the listening, Whisper, the tools and the brain.
2. **Your cloud** (an Ubuntu server of your own, it can be free on Oracle Cloud). It serves the phone app, keeps your notifications and answers when no computer is on. It goes out to the internet on your own domain through a Cloudflare tunnel, with no open ports, and to log in from outside it asks for your password and the code from your authenticator app.
3. **The phone app.** An installable web page (PWA) served by your own cloud at `https://onix.tu-dominio.com`. It doesn't go through any app store and you don't install anything else on your phone.
4. **The Ónix Pin.** An ESP32-S3 with a screen, a microphone and a crown. It talks to your computer over your home Wi-Fi and, if the computer is off, to your cloud through a WireGuard tunnel.

```mermaid
flowchart LR
  Cel["Phone app (PWA)"] -- "HTTPS (Cloudflare tunnel)" --> Nube["Your cloud (Ubuntu)"]
  Compu["Your computer (Windows or Mac)"] -- "HTTPS (Cloudflare tunnel)" --> Nube
  Pin["Ónix Pin (ESP32-S3)"] -- "Home Wi-Fi" --> Compu
  Pin -. "WireGuard, with the computer off" .-> Nube
  Compu -- "Claude Agent SDK" --> Claude["Claude"]
  Nube -- "Claude Agent SDK" --> Claude
```

## What you need

- **A computer with Windows 10/11 or macOS.** There's no desktop installer for Linux; Linux is for the cloud.
- **Claude.** Ónix's brain runs on Claude with the Claude Agent SDK, and there are two ways to connect it:
  - **Your Claude account.** You install Claude Code, run `claude` once and sign in. Ónix thinks with your plan (Pro or Max; the free plan doesn't include Claude Code) and doesn't charge you anything extra.
  - **Your own API key.** You create it at https://console.anthropic.com/settings/keys and paste it in **Ajustes** (Settings). It's billed by usage.
- **Internet** for the Microsoft voices and for Claude. The direct stuff (opening apps, volume, music) doesn't use your plan.
- **For the cloud (optional):**
  - An Ubuntu server. On Oracle Cloud it can be free.
  - A domain of your own, about 10 USD a year. You can buy it on Cloudflare or anywhere else.
  - A free Cloudflare account, where your domain and the tunnel live.
  - An authenticator app on your phone (Google Authenticator, 1Password, Authy or whichever you use) for the second step when you log in.
  - You don't need Tailscale or to install anything extra on your phone or computer.
- **For the Pin (optional):** its parts, a few modules you can find in any electronics store.

## Quick start

1. Install Claude Code and sign in with `claude` ([guide 1](docs/guides/1-computer.md#1-connect-your-claude)).
2. Download the repo to `C:\dev\onix` (Windows) or `~/dev/onix` (Mac) and run `INSTALAR.bat` or `INSTALAR_MAC.command` ([guide 1](docs/guides/1-computer.md)).
3. If you want the phone app and answers with the computer off, set up your cloud with your domain ([guide 2](docs/guides/2-own-cloud.md)).
4. Open `https://onix.tu-dominio.com` on your phone, log in and add it to your home screen ([guide 3](docs/guides/3-phone-app.md)).
5. If you're up for it, build the Pin ([guide 4](docs/guides/4-pin.md)).

## Guides

| Guide | What it covers |
| --- | --- |
| [1. Your computer](docs/guides/1-computer.md) | Installing on Windows and Mac, connecting your Claude, voice models, Mac permissions, the extension, updating and uninstalling |
| [2. Your own cloud](docs/guides/2-own-cloud.md) | Your domain, a free server on Oracle Cloud, opening it with Cloudflare, your authenticator app, securing it and connecting it to your computer |
| [3. The phone app](docs/guides/3-phone-app.md) | Opening it on iPhone or Android, adding it to the home screen and what you can do there |
| [4. The Ónix Pin](docs/guides/4-pin.md) | Parts, building it by hand or with the base board, printing the case, flashing the firmware and connecting it |
| [5. Settings](docs/guides/5-settings.md) | The `config.json` keys you will actually touch and the optional services |
| [6. Troubleshooting](docs/guides/6-troubleshooting.md) | What usually breaks and how to fix it |

To see how it's built inside, read [docs/how-it-works/](docs/how-it-works/). If you want to help, read [CONTRIBUTING.md](CONTRIBUTING.md); to report a security issue, [SECURITY.md](SECURITY.md).

## Repo layout

| Folder or file | What's in it |
| --- | --- |
| `app.py` | The desktop app: the island, the listening, the voice and the startup of everything |
| `nucleo/` | The logic, one module per topic (`clima.py`, `permisos.py`, `jarvis.py`, `pin.py`...) |
| `ui/` | The island and the library window (HTML running inside Qt) |
| `nube/` | Your cloud's server, its installers and the scripts to upload code to it |
| `nube_onix.py` | Ónix in the cloud: the one that answers when your computers are off |
| `app_cel/` | The phone app's code (React + Vite); it builds to `nube/app.html` |
| `app_ios/` | The same app wrapped for iPhone with Capacitor (optional, needs Xcode) |
| `extension/` | The Chrome, Brave and Edge extension so Ónix can drive your browser |
| `lite/` | Ónix Lite: just the island with your Claude usage and your Claude Code sessions |
| `lentes/` | An iPhone app to talk to Ónix from glasses with a mic and a camera |
| `pin/firmware/` | The Pin's firmware (PlatformIO, C++) |
| `pin/caja/` | The Pin's case to print (STL, 3MF and the scripts that generate it) |
| `pin/placa-base-v1/` | The Pin's base board in KiCad, with its Gerbers in `fabricacion/` |
| `tests/` | The tests (`python -m pytest tests`) |
| `herramientas/` | Utilities: scanning for secrets before a commit, pinning dependencies, git hooks |
| `docs/` | The guides, design, code style, known issues and [how each part works](docs/how-it-works/) |
| `INSTALAR.bat`, `INSTALAR_MAC.command` | The desktop installers |
| `config.defaults.json` | The defaults; your own values go in `config.json` (it's not uploaded to git) |

## License

The software is under the AGPL-3.0 license (file [`LICENSE`](LICENSE)). The hardware in `pin/` (the base board, the schematic, the Gerbers and the case) is under CC BY-SA 4.0 ([`pin/LICENSE.md`](pin/LICENSE.md)).

---

Designed by **Gael Méndez** · Mexico.

If Ónix was useful to you and you want to support the project: [buy me a coffee](https://buymeacoffee.com/gamzito).
