*[Español](../como-funciona/27-reglas.md)*

# Rules that are never broken

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, with the counts up to date and with every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

These rules are in the code, not only in Claude's instructions: even if the model gets something wrong, the code doesn't let it through.

- **Permissions by allowlist** (`nucleo/permisos.py`). Only what's known to be harmless goes through without asking: opening things, music, volume, reading, searching, sending WhatsApp messages, writing in its own folders. Anything sensitive asks Permitir / Negar (Allow / Deny): deleting, writing outside those folders, closing system processes, changing the registry or the system, sending data out, and money. If the check fails, it asks. No answer in 5 minutes means «no».

- **Secrets.** Files with keys (.env, .pem...) only with permission. The Gmail password, the Hugging Face token and the passwords for new accounts go to the Windows Credential Manager, never to config.json. Files with keys are moved between devices only through Taildrop (Tailscale), never by chat or email: no script uploads them (SUBIR_A_NUBE, SUBIR_A_CLIENTES, SUBIR_A_GITHUB and `clientes.py` exclude them and stop if one slips in) and the portal keeps its own in /opt/onix/secretos, root only.

- **No TCP port open to the internet.** The only thing that accepts connections from outside is WireGuard's UDP 51820 (it doesn't answer a single packet without the key of a registered Pin). The public stuff (onixpin.com, the portal and the customers' apps) comes in through Cloudflare Tunnel, which `cloudflared` opens from the server. Your app, your panel, the desktop, SSH, the Walkie and the relays of the PC-cloud tunnel can only be reached from inside or through Tailscale. Careful: on your cloud, `servidor.py` and the bridge listen on all interfaces; what closes them off is the firewall (Oracle and iptables), not the address they listen on.

- **Invitation only.** A new account only creates its Ónix if its email is in `secretos/invitados.json` (`invitado()`): each Ónix is a Linux user, two services and, if it's lent, GAMZ's Claude key. Asking for an invitation on onixpin.com doesn't give access to anything: it only leaves a row and a notice.

- **No personal email in the code or on the pages.** The pages show hola@onixpin.com (`CONTACTO`); where the notices go is read from `secretos/correo.json` (`avisos_a()`).

- **Tokens never on screen.** The Pin's token, the cloud's token and the MCP key are not shown on any page and are not sent by chat: `vincular.py` saves it without printing it, the app writes keys that never come back (`claves_cel.py`), the installer gets it in a file that only your user can read.

- **No key leaves unencrypted.** Over http only to a Tailscale IP, and `nube_segura.py` checks which IP the connection goes out from before sending a single byte; if Tailscale is off, it stops right there. The Pin doesn't send anything to 10.77.0.1 if the tunnel isn't up.

- **A Pin only joins the tunnel with a code** from the app, and the cloud doesn't register Pins or change keys without a code. The fingerprint is compared by eye; if it doesn't match, the key is revoked forever.

- **Each customer in their own Linux user**, with their folder at 700 and their services without new privileges: one can't read the other's stuff, and the Walkie only gives notes to whoever sent them or whoever they're for.

- **The portal never passes passwords** to the customers' Ónix: it signs a 5-minute session that works once. Passwords are stored with scrypt (N = 2^17, r = 8, p = 1), checked against the leaked ones in Have I Been Pwned without sending the password (only the first 5 characters of its SHA-1), and the email codes are stored as HMAC, never in the clear. Eight failures in 15 minutes block that IP, and each account blocks itself after the fifth error in a row (1, 5 and 15 minutes). Neither sign-up nor «Olvidé mi contraseña» ("I forgot my password") say whether an email already has an account.

- **Face ID every time.** The iPhone app keeps the session, but every time it goes to the background or is closed it asks for Face ID when you come back, with no grace minute, and in the app switcher it only shows the eyes. Deleting the account asks for the password (or Google) again and never deletes the owner's Ónix.

- **Money.** Ónix gets a purchase as far as the payment screen and lets you know. It never saves cards, never types them and never clicks pay.


- **Ónix doesn't edit itself**, or your Claude Code settings, or .git folders, without your permission. Updating itself is the exception, and only with your button: it copies the zip on top without touching config.json, contactos.json or nube_conexion.json.

- **Nothing made up.** To sign up for things it only uses your details from Ajustes › Compras › Tus datos (Settings › Purchases › Your details); if one is missing, it asks you.

- **Your voice stays on your PC.** The name (Vosk), the confirmation and the transcription (Whisper) run locally. Only what isn't a direct command is sent to Claude. On the cloud, the audio goes to Groq only to be transcribed.

- **The bridge only answers with a token.** Every call to port 8766 carries X-Onix-Token and only works inside your network, or with the tunnel key from that Pin's IP. The two exceptions: `/pin/hola`, which only answers `{"onix":1}`, and `/pin/vincular`, which asks for the 6-digit code from the app.

- **Only one computer answers at a time.** Your PC if it has a heartbeat; if not, your other computer; if none, the cloud. That way you never get two answers.
