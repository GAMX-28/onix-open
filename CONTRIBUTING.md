*[Español](CONTRIBUTING.es.md)*

# How to contribute

Thanks for wanting to get your hands on Ónix. Here's how to set up your environment, run the tests and how code is written in this repo, so your change gets in without going back and forth.

## Before you start

- For something big (a new screen, a module, changing how it talks to the cloud), first open an issue and say what you want to do. Small, clear stuff, just send it.
- Fix things inside the architecture that already exists. No rewriting just because.
- If something "doesn't work", read `onix.log` first: a lot of times it's not the code.
- Check [docs/FALLAS_Y_ARREGLOS.md](docs/FALLAS_Y_ARREGLOS.md) (bugs and fixes) before fixing something: it may have happened already.

## Your environment

Install Ónix the way [guide 1](docs/guides/1-computer.md) says. Then add pytest to the Ónix environment and turn on the hook that checks that no key sneaks into your commits.

On the Mac or Linux:

```bash
cd ~/dev/onix
.venv/bin/python -m pip install pytest
git config core.hooksPath herramientas/git-hooks
```

On Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -m pip install pytest
git config core.hooksPath herramientas/git-hooks
```

The hook runs `herramientas/buscar_secretos.py --staged` before every commit. It never prints the value, only the file and the line. If it flags something that is test data, put `secreto-ok` on that same line.

## Tests

```bash
cd ~/dev/onix
.venv/bin/python -m pytest -q -p no:cacheprovider tests
```

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests
```

What you need to know:

- **The tests don't touch your data.** `tests/conftest.py` sets `ONIX_DATOS_PRUEBAS` to a temporary folder before importing anything, so `config.json`, `onix.log` and the rest of your real Ónix don't get touched. Don't remove that.
- **There are a few failures from the environment** (tests that need a private network, root or a portal). Run the suite before and after your change and compare: your change must not add any. If a test fails in the full suite but passes on its own, it's an ordering thing and it's not yours.
- **Never `pkill -f pytest`**: it kills your terminal. If something hung, find its PID and kill that.
- **Never two pytest runs at the same time.**
- **Every bug you fix gets its test** in `tests/`, one that fails without the fix and passes with it.
- **One file per bug or topic**, with a name that reads like a sentence of what it protects: `test_la_lluvia_que_ya_paso_no_cuenta.py` ("rain that already passed doesn't count"). At the top, a docstring with the real case.
- **Data built inside the test**: never the real network or anyone's config. Sync with events or barriers, not with `sleep`.
- **Visual stuff gets checked by looking at it**: a screenshot or a render, and you look at it before sending the change.

## How code is written

### Names

- In Spanish, the way it's said in Mexico: `hacer_accion`, `buscar_ciudad`, `volver_a_tu_ventana`, `MAX_PASOS`.
- No accents or ñ in identifiers or in file names: `pestanas.py`, `tamano`, `caratula`.
- One module per topic, one word, in `nucleo/`: `clima.py`, `pantalla.py`, `mac.py`.
- Our own modules imported with an alias of 1 to 3 capital letters: `from nucleo import clima as CL`.
- Constants in CAPITALS at the top of the module; private stuff with an underscore: `_cache`, `_variantes`.
- `config.json` keys in Spanish, in snake_case and saying what they do: `pasos_compu`, `avisar_al_cel_si_no_estoy_min`.

### Comments

- Everything in Spanish.
- The comment says why, not what: the real case that caused it and what was tried before.
- If you change a decision, leave the date and what it was before.
- A constant gets its reason on the right: `MAX_PASOS = 150  # una PCB completa son más de 100 pasos; con 60 se cortaba`.
- A short docstring at the top of each module and of each function that isn't obvious: what it returns and when.

### Structure

- Logic in `nucleo/<tema>.py`, the desktop app in `app.py`, the island in `ui/`, the phone in `app_cel/`, the cloud in `nube/`.
- A function does one thing; if it grows, pull out private helpers in the same module.
- Heavy or single-platform imports go inside the function that uses them.
- Everything for Windows has its path on the Mac (`sys.platform == "darwin"`) and the other way around.
- No Qt outside the Qt thread; network, disk and subprocesses never on the window thread (they freeze the island).
- Lines up to about 120 columns. No type hints. f-strings, never `.format`. Money with `Decimal`, never float.
- What Ónix can do without Claude (opening apps, Canvas, the clipboard) goes direct, without spending anything.

### Errors and logs

- `log = logging.getLogger("onix")` and messages in Spanish with the area at the start: `log.warning("Pin: no pude preparar la voz: %s", e)`.
- `info` for what happened, `warning` for what failed and recovers, `exception` only when the traceback is useful.
- An error never brings Ónix down: it goes to the log and gets a clear answer. No silent `except: pass` in the important stuff.
- In anything that moves money, when in doubt nothing gets done.
- Never keys, tokens or passwords in the log or in git. A new password goes to the Mac Keychain or the Windows Credential Manager, like the Gmail one.
- Retries with waits; never a loop that fills the log or hammers an API.

### Text the person sees

- Mexican Spanish, using «tú» (informal "you"), short and with no technical terms: no paths, commands or internal names.
- What Ónix says out loud: one sentence, the important part first.
- **In interface text (the island, the app, the page, the emails), Ónix never talks in first person**: «Ónix te avisa» ("Ónix lets you know"), not «te aviso» ("I'll let you know").
- **Text is never cut off with «…»**: no ellipsis and no line-clamp. If it doesn't fit, it wraps to the next line or gets paginated.
- No emojis. Latin quotes «». Nothing that sounds like an ad or like AI.
- Tell the truth: never «listo» ("done") if it isn't.

### Design

Before touching any screen in `app_cel/` read [docs/DESIGN.md](docs/DESIGN.md) in full, including the `<onix_aesthetics>` block at the end.

- **Only IBM Plex**: Sans for everything, Sans Condensed for big numbers and Mono only for the status line.
- **Obsidiana palette**: colors and type come from the tokens in `app_cel/src/marca.css`. Never a loose hex.
- **Nothing purple**, except the gomita (the little jelly blob in the island).
- Nothing decorative: no gradients, no glass, no identical cards in a row.
- Buttons 44 pt or bigger, that look like buttons. Things on the same row are the same size.

## Bugs

Every new bug you find and fix goes in [docs/FALLAS_Y_ARREGLOS.md](docs/FALLAS_Y_ARREGLOS.md), in its section, in the style of the ones already there: a title in the words of whoever saw it, and below it **Causa** (Cause), **Arreglo (versión)** (Fix (version)) and what to do if it happens to someone.

## Commits and pull requests

- **Small and in Spanish**, one per change that makes sense on its own, with the tests green.
- **The title says what changes for the person**, not the technical stuff: `6.16: un «sí» o un «no» ya no desaparece del chat` (a "yes" or a "no" no longer disappears from the chat). Without a version, the area first: `Pin: ...`, `Nube: ...`, `Fallas: ...`.
- **Below, in bullets**, the details and which test covers it.
- **If what Ónix does changes**, bump `VERSION` in `app.py` (6.15 → 6.16) in the same commit. If the firmware changes, bump `VERSION_PIN` in `pin/firmware/src/main.cpp`.
- **Add only your files** with `git add <rutas>`. Never `git add -A` or `git add .`: a running Ónix folder has `config.json`, backups and stray Mac files.
- No force-push and no rewriting history that's already published.

To send your change: fork, make a branch with your change and open a pull request against `main`. Say what changes for whoever uses Ónix, how you tested it and what you couldn't test.

## What never goes in a commit

`config.json`, `contactos.json`, `nube_conexion.json`, `.env`, `*.key`, `*.pem`, `pin/firmware/include/config_local.h` and `pin/firmware/include/llave_firma.h`. Also no personal data (real names, emails, phone numbers, IPs, server addresses) in code, tests, docs or commits. More in [SECURITY.md](SECURITY.md).
