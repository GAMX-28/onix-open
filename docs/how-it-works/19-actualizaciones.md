*[Español](../como-funciona/19-actualizaciones.md)*

# The update channel

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

Everything revolves around one number: `VERSION = "5.77"` in `app.py` (the version as of November 27, 2026). New versions travel as `onix-actualizacion.zip` (code only, nothing belonging to anyone) and are installed with a button.

**A new version, from the owner's Mac to a customer's PC**

1. SUBIR_A_CLIENTES: builds the zip with VERSION, without keys, and signs it
2. Their cloud: `/descargar/hay` and the zip
3. The PC downloads: every half hour or when you tap Actualizar
4. Install: `aplicar_actualizacion.py`, outside of Ónix
5. Back: «Ya volví»

| Step | Where | What happens |
| --- | --- | --- |
| Build | `SUBIR_A_CLIENTES.command` | From the same Git list it takes the list for the PCs: without `nube/`, `app_cel/`, `pruebas/`, `instalador/`, `lanzador/`, `docs/`, logs, `SUBIR_A_GITHUB.bat`, `CONSTRUIR_*.bat` or `marca/gamz-*`, everything under `onix/` in the zip. It reads VERSION from `app.py` and leaves it with 644 in `/opt/onix/descargas` (where each customer's cloud serves it from) and, if it exists, in `/opt/onix-nube/descargas` (the owner's). |
| Announce | `/descargar/hay` | Whether there is an installer and the VERSION the zip carries (`_version_zip`: it opens the zip, finds `onix/app.py` and pulls it out with a regex; it is remembered by `mtime`). |
| Download | `nucleo/actualizar.py bajar_de_la_nube` | Windows only. Every half hour (`_vigilar_actualizaciones` runs a round every minute, and on round 1, 31, 61...) and when you tap Actualizar (Update). It compares versions as numbers; it downloads to a `.bajando` file in 1 MB chunks (600 s timeout) and renames it with `os.replace` only if the version inside matches. |
| Notify on the PC | `app.py _vigilar_actualizaciones` | Every minute it checks whether the zip changed. If it has a new version, the island shows the button and the app gets the notice «Hay una versión nueva de Ónix» ("There is a new version of Ónix") (once per version). |
| Install | `actualizar_ahora` → `aplicar_actualizacion.py` | It takes its own `aplicar_actualizacion.py` out of the new zip and runs it outside of Ónix with Ónix's pythonw (not PowerShell: McAfee and other antivirus programs block it). It waits for Ónix to close, copies over without touching `config.json`, `contactos.json`, `nube_conexion.json`, `.venv` or models, runs pip and opens it again. Everything goes into `actualizacion.log`. |
| «Ya volví» ("I'm back") | `app.py _avisar_que_volvi` | Before closing it leaves `actualizando.json`. On open, if the mark is less than 3 hours old, it says «Ya volví, actualizada a la versión X» ("I'm back, updated to version X") or, if it is still the same, that it did not get installed. |

> **Limits of the channel.** Since 4.19 the zip is signed with Ed25519 (`nucleo/firma.py`): `SUBIR_A_CLIENTES` signs it with the key on the owner's Mac, which never goes up to the server, and the PC checks `onix-actualizacion.zip.firma` against the public key it already has installed before opening the zip. If the server sends a zip the owner did not sign, it is not installed. Also, `/descargar/*` does not ask for a token or a cookie: with the customers at `<slug>.onixpin.com`, anyone who knows that address can download the installer and the zip. They do not carry anyone's keys or data (`SUBIR_A_CLIENTES` filters them out), but they do carry all the PC code.

From the app, Ajustes › Actualización de software (Settings › Software Update) shows the version of your cloud, the newest one for your computers, your PC's and your other computer's (they come in the heartbeats), with a button for each one (`/app/actualizar_pc`, with `compu: segunda` for the other one) and the Pin firmware. If everything fails, the guide «Actualizar Ónix en tu PC» ("Update Ónix on your PC") has a one-line command: `/descargar/actualizar.py` is a script the server builds with its own address; it downloads the zip to `%LOCALAPPDATA%`, extracts `aplicar_actualizacion.py` to a temporary folder and runs it with `runpy` using Ónix's Python. `/descargar/actualizar.ps1` does the same for whoever can use PowerShell (with `$ProgressPreference='SilentlyContinue'`, because with the progress bar PowerShell 5 downloads really slowly).
