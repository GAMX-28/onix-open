*[Español](LEEME.md)*

# Ónix Lite

The Ónix island (the floating bar at the top of the screen), with the same gomita (the little jelly blob in the
island), the same animations and the same glass, but only with the Claude stuff: your plan's usage and how your
Claude Code sessions are going. It's for people who don't need all of Ónix: it doesn't ask for an account, doesn't use
the cloud, doesn't listen or talk, and doesn't load Whisper or the brain.

## What it does

- **Claude usage.** The 5-hour session and the week: the rings around the gomita and, when you open the island, the
  percentage and what time they reset.
- **Claude Code sessions.** Which ones are working, which ones finished, which ones are paused and which ones are
  waiting for you, with how long they've been going. Each one has its own × to remove it from the list (it comes back
  on its own if it works again). The one that's working can't be removed. The icon menu has «Quitar las sesiones que
  ya acabaron» ("Remove the sessions that already finished").
- **Permissions.** When Claude Code asks for permission, the island opens with Permitir (Allow) and Negar (Deny). The
  question also shows up in the terminal and the first answer wins. «Quitar aviso» ("Dismiss notice") hides the card
  and leaves the question in the terminal. Questions with options get answered in the terminal: the island only
  lets you know.
- **Alerts.** When a session finishes or is waiting for you, the gomita changes color, the bar says so and it plays a
  sound, like in Ónix.

From the Ónix island, these are left out: the «Escribe una orden» ("Type a command") box, the answer, reminders,
notes and the Walkie.

## What it doesn't do

- It doesn't save or send what you tell Claude or your code. From the Claude Code history it only reads the end of
  each file, to know if the session is working, finished or paused, and it keeps the folder name. What a permission
  asks for (the command or the file) is shown on its card and is not saved.
- It doesn't send anything to any server: the hooks talk to the island over `127.0.0.1` and it stays there. The only
  connection to the internet is the usage check with Anthropic, and only if you turn it on (below).
- It doesn't read your Claude token, unless you turn that check on.

## Install

It needs Python 3.9 or newer and Claude Code already installed.

- **Mac:** double-click `lite/INSTALAR_LITE.command` (or `bash lite/INSTALAR_LITE.command` in the Terminal).
- **Windows:** double-click `lite\INSTALAR_LITE.bat`.

The installer sets up a separate Python in `lite/.venv` with the island's Qt (a few hundred MB), puts the hooks in
`~/.claude/settings.json` (first it makes a dated backup next to the file) and opens the island. If Ónix is already
installed in the folder, it uses its Python and doesn't download anything. Claude Code sessions that were already
open pick up the hooks when you close them and open them again.

After that you open it with `ABRIR_LITE` and remove it with `QUITAR_LITE` (it puts `settings.json` back the way it
was, with your old status bar). It doesn't open on its own when you turn on the computer: that's not there yet.

## How heavy it is

The island is a page inside Qt's browser, same as in Ónix: in a test with no screen, the full Lite used about 300 MB
of memory. What you save compared to Ónix is everything else: the microphone, Whisper, the brain, the cloud and its
alerts.

## Where the usage comes from

Claude Code passes the plan usage to its status bar every time it answers (that's what is documented, and only on
Pro, Max and Ultra plans). Lite hooks into that with `barra_lite.py`, so the number shows up as soon as Claude Code
answers something in a session opened after installing. If you already had a status bar, it keeps looking the same.

If you want the number even when Claude Code isn't working, turn on **Preguntarle el uso a Anthropic** (Ask Anthropic
for the usage) in the icon menu. That one does use the token Claude Code logged in with on this computer (on the Mac
it's in the Keychain and the Mac will ask you if you allow it) and a check that Anthropic doesn't document: if they
change it, the usage stops coming from there and everything else stays the same. It comes turned off.

## The menus

- **The island's three dots:** move it somewhere else, the gomita's color, the background (glass or black) and the
  usage stripes.
- **The Ónix icon** in the menu bar (Mac) or next to the clock (Windows): remove the sessions that already finished,
  the usage check and quit.

Settings are saved in `~/.onix-lite/config.json` and the log in `~/.onix-lite/lite.log`. If another program is using
port 8775, change `puerto` there and run the installer again.

## With Ónix on the same computer

You can have both: Lite uses a different port (8775; Ónix uses 8765) and its own hooks, and it doesn't touch Ónix's.
Both islands show up at the top center, so move the Lite one from its three dots.

## Giving it to someone

`python lite/empaquetar.py` leaves `OnixLite-<versión>.zip` in Downloads with only what Lite needs (no config, keys or
anything of yours). Whoever gets it unzips it and runs the installer. Heads up: it does include Ónix code, the island
code (`ui/index.html`, the window and the `nucleo/` modules it uses).

## For anyone who touches the code

- `ventana.py`: takes the three island window classes (Isla, VidrioMac and VidrioWin) out of `app.py` and loads them
  without the rest of Ónix. There's no other island to maintain: if the Ónix one changes, the Lite one changes. A test
  warns you if the island starts needing something from `app.py` that Lite doesn't give it.
- `cerebro.py`: answers the page with the same messages as the Ónix Cerebro (the brain), only with the Claude stuff,
  and hides what Lite doesn't have. `ui/index.html` is not touched.
- `estado.py`: the rules (sessions, permissions, usage), with no window. They're the same as in `app.py`; if one
  changes there, you have to change it here.
- `servidor.py`: listens to the hooks on `127.0.0.1`. `hook_lite.py`, `permiso_lite.py` and `barra_lite.py` are what
  Claude Code runs.
- Tests: `tests/test_lite_*.py`. The one that really opens the island with no screen runs separately:
  `ONIX_LITE_PRUEBA_ISLA=1 python -m pytest tests/test_lite_isla.py -k pagina_de_onix`.
