*[Español](../como-funciona/20-instalador.md)*

# The custom installer

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

`instalador/onix.iss` (Inno Setup) builds `OnixSetup.exe` from a clean copy of the code: it installs into `%LOCALAPPDATA%\Onix` with `PrivilegesRequired=lowest` (without asking for administrator), runs `instalar.ps1` (Python 3.12 with winget if it is missing, the environment, the libraries, the Vosk model, Whisper, the Claude Code hooks and the MCP connector), asks once to open TCP 8766 (the bridge, for the Pin) and UDP 8769 ("where is Ónix?") in the firewall, only on private and domain profiles, and leaves Ónix starting with Windows. If you say no to the firewall, the Pin still finds it, but it takes longer.

The trick is in the file name. A signed installer cannot be modified per customer without breaking the signature, but its name can be changed when it is downloaded:

1. In the app, «Agregar tu PC» ("Add your PC") calls `POST /app/vincular` with `{"instalador": true}`. The server makes a 6-digit code (`secrets.randbelow`) that lasts **one hour** with the installer (15 minutes if you only ask for the code) and works once. It answers with the code as `482 913`, the address and `/descargar/OnixSetup_<código>_<dirección en hex>.exe`.

2. A `GET` of that route (regex `OnixSetup_\d{6}_[0-9a-f]{6,200}\.exe`) sends the same usual `OnixSetup.exe` with `Content-Disposition: attachment; filename="<ese nombre>"`.

3. During install, `CurStepChanged` in `onix.iss` reads its own name, decodes the hex and leaves `conectar_pendiente.json`.

4. `instalar.ps1` sees it (if there is no `nube_conexion.json` yet), runs `vincular.py <dirección> <código>` and deletes it.

5. The PC sends `POST /vincular` with the code. `_vincular` only accepts 6 digits, takes it out of the dictionary (single use) and checks that it has not expired. If it is good it answers `{"ok": true, "url", "token"}` and that is saved in `nube_conexion.json`, readable only by your user. The token never shows up on screen.

Against guessers: 8 wrong codes in 10 minutes block that IP, each error takes 1 s, and if 30 errors from any IP pile up in those 10 minutes, **all live codes are thrown away**: with a million combinations and few attempts you cannot sweep the space. A plain `OnixSetup.exe` asks for the address and the code like before.
