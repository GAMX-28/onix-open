*[Español](../guias/1-compu.md)*

# 1. Ónix on your computer

This guide installs Ónix on Windows or on a Mac. There is no installer for desktop Linux: Linux is where the cloud runs ([guide 2](2-own-cloud.md)).

What you'll have at the end: the island at the top of your screen, which starts on its own when you log in, listens to you when you say «Ónix» and thinks with your Claude account.

## 1. Connect your Claude

Ónix's brain runs on Claude with the Claude Agent SDK. You connect it in one of these ways.

### With your Claude account (the usual way)

Ónix thinks with your Claude plan (Pro or Max) and doesn't charge you anything extra. First install Claude Code.

On the Mac, in Terminal:

```bash
cd ~
curl -fsSL https://claude.ai/install.sh | bash
```

On Windows, in PowerShell:

```powershell
cd $HOME
irm https://claude.ai/install.ps1 | iex
```

Close the terminal, open it again and run `claude`. Choose "Claude account with subscription", log in with your account in the browser that opens and authorize it. To exit, type `/exit`.

```bash
cd ~
claude
```

With that, Ónix uses that session to think and to show you in the island how much of your plan you have left.

### With your own API key

If you'd rather pay per use, create a key at https://console.anthropic.com/settings/keys (it starts with `sk-ant-api`) and paste it into Ónix: **Ajustes › Cuenta › Claude › API key** (Settings › Account › Claude › API key). You can also put it straight into `config.json` as `"api_key"` ([guide 5](5-settings.md)), or from the phone app in **Ajustes › Tu cuenta de Claude** (Settings › Your Claude account).

How it behaves with a key:

- With the key set, the chat, tasks and summaries go through the API. If the credits run out or the key doesn't work, Ónix goes back to your Claude Code session on its own for a few hours and lets you know.
- With `"api_key_en_tareas": false` in `config.json`, long jobs (documents, tasks with Opus) stay on your plan and only the rest goes through the API.
- That same field also accepts the token you get from `claude setup-token` (it starts with `sk-ant-oat`): in that case Ónix treats it as your plan, not as the API.

Even if you use a key, if you logged in to Claude Code the island still shows your plan usage.

## 2. Download the code

Put Ónix in a folder called `onix`. On Windows use `C:\dev\onix`: on the Desktop or in a OneDrive folder it gets slow. The cloud scripts package the folder by its name, so don't rename it.

On Windows, if you don't have git:

```powershell
cd $HOME
winget install --id Git.Git -e
```

Then, in a new PowerShell window:

```powershell
cd $HOME
New-Item -ItemType Directory -Force C:\dev | Out-Null
git clone https://github.com/GAMX-28/onix-open.git C:\dev\onix
```

On the Mac:

```bash
cd ~
mkdir -p ~/dev
git clone https://github.com/GAMX-28/onix-open.git ~/dev/onix
```

If you'd rather download the ZIP from GitHub, unzip it and rename the folder (it comes out as `onix-main`) to `onix`.

## 3. Install

### Windows

Double-click `INSTALAR.bat`, or from PowerShell:

```powershell
cd C:\dev\onix
.\INSTALAR.bat
```

What it does, in order, without asking you anything:

1. Installs Python 3.12 with winget if you don't have it.
2. Creates its environment in `.venv` and installs the libraries with exact versions (`requirements.lock`, with hashes; if that doesn't work on your computer, `requirements.txt`).
3. Downloads the Spanish voice model it uses to hear «Ónix» (Vosk, about 40 MB) to `modelos\vosk-es`.
4. Sets up Whisper (see below).
5. Installs the Claude Code notifications (hooks and status line in `%USERPROFILE%\.claude\settings.json`; it makes a dated backup first).
6. Connects Ónix as a connector (MCP) for Claude desktop and Claude Code.
7. Puts a shortcut in Startup so it starts on its own when you log in, and opens it.

What happens is written to `instalacion.log`; if something fails, the reason is in `instalacion_error.txt`. The first time takes a few minutes because of the downloads.

### Mac

You need Homebrew (https://brew.sh). Then:

```bash
cd ~/dev/onix
bash INSTALAR_MAC.command
```

You can also double-click it in Finder. What it does:

1. Installs Python 3.12, `portaudio` and `ffmpeg` with Homebrew if they're missing.
2. Creates `.venv` and installs the libraries (plus `pyobjc` for the Mac). It tries to install Piper, the offline voice; if it can't, it uses the Mac's voice.
3. Downloads the Spanish voice model (Vosk) and sets up Whisper.
4. If there's a `config.json`, `contactos.json` or `nube_conexion.json` in your Downloads folder (for example, ones you bring from another computer of yours), it moves them to the Ónix folder with permissions for your user only. If there aren't any, nothing happens.
5. Installs the Claude Code notifications.
6. Sets Ónix up as a service of your session (`~/Library/LaunchAgents/mx.gamz.onix.plist`): it starts when you log in and comes back up if it closes because of an error.
7. Builds `~/Applications/Ónix.app`, so the Dock and the permission prompts say "Ónix" and not "Python".

You can run it as many times as you want: whatever is already there, it leaves alone.

**If the Mac is your only computer or your main one:** out of the box a Mac starts as the "other computer" (a backup of a PC). Turn that off in **Ajustes › General › Esta es mi otra compu** (Settings › General › This is my other computer), or put `"segunda_compu": false` in `config.json`, and restart Ónix.

## 4. Voice models and Whisper

All of this downloads on its own during the install. It's set up by `preparar.py`, which you can run again whenever you want:

| What | What for | Size |
| --- | --- | --- |
| Vosk `vosk-model-small-es-0.42` | Hearing the word «Ónix» | about 40 MB |
| Whisper `large-v3-turbo` | Transcribing what you say, if you have an NVIDIA card | Whisper downloads it the first time |
| Whisper `small` | The same, on the processor (without NVIDIA, and on the Mac) | Whisper downloads it the first time |
| NVIDIA GPU libraries | So Whisper uses your card | about 1 GB, only with NVIDIA |
| Speaker model | «Solo mi voz» ("Only my voice") | 13 MB |

To force a different Whisper model, put `"modelo_whisper"` in `config.json` (`base`, `small` or `medium`) and run the setup again.

On Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe preparar.py
```

On the Mac:

```bash
cd ~/dev/onix
.venv/bin/python preparar.py
```

The voice it answers you with is Microsoft's (Dalia or Jorge) and needs internet. If you add an Azure Speech key, it uses that one ([guide 5](5-settings.md)); without internet, it uses Piper.

## 5. First start

When it finishes, the island shows up at the top center. To talk to it:

- Say **«Ónix»** and your command, in one go or with a pause: «Ónix, abre YouTube» ("Ónix, open YouTube").
- Or use the shortcut: on Windows **Ctrl + Alt + Space** (also **F13** and **Ctrl + Alt + Shift + J**, in case the Claude app grabs the first one before Ónix does); on the Mac **Control + Option + Space** or **F13**.
- Or move the mouse over the island and type to it.

Other shortcuts: **Ctrl + Alt + O** (on the Mac, Control + Option + O) opens Ajustes (Settings), **Ctrl + Alt + M** marks a moment in the recording and **Ctrl + Alt + I** brings the island to the front. Ajustes also opens from the Ónix icon (next to the clock on Windows, in the menu bar on the Mac).

The gomita (the little jelly blob in the island) changes color: purple when idle, blue when it's listening to you, green when something went well, yellow when Claude Code needs you and red if something failed. Sensitive things (installing, deleting, files outside your folders, keys or money) show you **Permitir / Negar** (Allow / Deny); if you don't answer within 5 minutes, it counts as a "no".

For Ónix to send a WhatsApp to someone by name, fill in `contactos.json` ([guide 5](5-settings.md)).

## 6. Mac permissions

The first time, macOS asks you for permissions. Give them to "Ónix" (or to "Python", if `Ónix.app` didn't get built) in **System Settings › Privacy & Security**:

| Permission | What for |
| --- | --- |
| Microphone | Hearing you. macOS asks for it only the first time |
| Accessibility | Typing, clicking and using your computer when you ask it to |
| Screen & System Audio Recording | Seeing your screen («explícame esto» ("explain this to me"), «copia el texto de aquí» ("copy the text from here")) |
| Input Monitoring | The global keyboard shortcuts |
| Automation › System Events | Some keys with punctuation (`cmd+,`, `cmd++`) |

macOS closes Ónix when you give it Screen Recording. Open it again:

```bash
cd ~/dev/onix
bash REINICIAR_MAC.command
```

If your keyboard doesn't have F13, you can use Karabiner-Elements to send another key (for example Print Screen) as F13.

## 7. The browser extension

With the extension, Ónix opens what you ask for in your own window, with your sessions, and clicks and types while you watch. Without it, web tasks are done by moving the mouse in your browser, which is slower.

1. In Chrome open `chrome://extensions` (in Brave `brave://extensions`, in Edge `edge://extensions`).
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `extension` folder inside your Ónix folder.

The extension only talks to Ónix on your own computer (`127.0.0.1`). While it's clicking, a notice at the top says that "Ónix" is debugging the browser; that's normal and it goes away on its own. Before paying, entering passwords, deleting or sending something, it asks you.

## 8. Connect it to your cloud (optional)

If you set up your cloud ([guide 2](2-own-cloud.md)), your computer connects to it over HTTPS, with your address (`https://onix.tu-dominio.com`) and a code from the app. There's nothing else to install: no VPN, no Tailscale. The steps are in [guide 2, step 9](2-own-cloud.md#step-9-connect-your-computer-to-your-cloud).

## 9. Optional extras

- **`INSTALAR_VIDEO.bat` / `INSTALAR_VIDEO.command`:** the tools for editing video (ffmpeg, OpenCV and others).
- **`CONSTRUIR_EXE.bat`:** builds `Onix.exe` with PyInstaller, so on Windows it shows up with its own name and icon.
- **`INSTALAR_ENCIMA.bat`:** puts the island on top of everything, even on top of what other apps keep always visible. Windows asks you for permission once.
- **Ónix Lite (`lite/`):** just the island with your Claude usage and your Claude Code sessions, no microphone and no cloud. You install it with `lite/INSTALAR_LITE.bat` or `lite/INSTALAR_LITE.command`.

## 10. Updating

On Windows (`ACTUALIZAR.bat` installs whatever is missing, sets up Whisper and the notifications again, and restarts Ónix):

```powershell
cd C:\dev\onix
git pull
.\ACTUALIZAR.bat
```

On the Mac (you can run the installer over the existing install, and it restarts Ónix at the end):

```bash
cd ~/dev/onix
git pull
bash INSTALAR_MAC.command
```

If you only changed something in `config.json`, restarting is enough: `REINICIAR.bat` on Windows or `bash REINICIAR_MAC.command` on the Mac.

## 11. Uninstalling

On Windows, right-click the icon › **Cerrar Ónix** (Close Ónix), and then:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe instalar_mcp.py --quitar
.\QUITAR.bat
```

`QUITAR.bat` closes Ónix and removes its Claude Code notifications (your other hooks stay), the automatic startup and its shortcuts. If you used `INSTALAR_ENCIMA.bat`, also run `QUITAR_ENCIMA.bat`. Then delete the folder.

On the Mac:

```bash
cd ~/dev/onix
launchctl bootout gui/$(id -u)/mx.gamz.onix
rm -f ~/Library/LaunchAgents/mx.gamz.onix.plist
.venv/bin/python instalar_hooks.py --quitar
.venv/bin/python instalar_mcp.py --quitar
rm -rf ~/Applications/Ónix.app
```

Then delete the `~/dev/onix` folder. Your memory, the learned phrases and other data live in your user's `.onix` folder (`%USERPROFILE%\.onix` on Windows, `~/.onix` on the Mac); delete it too if you don't want to leave anything behind.
