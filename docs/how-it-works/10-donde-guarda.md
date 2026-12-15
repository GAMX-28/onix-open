*[Español](../como-funciona/10-donde-guarda.md)*

# Where each thing is stored

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: no Telegram, counts up to date, and every file and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

Ónix only opens servers on the computer itself (127.0.0.1), except for the Pin bridge, which listens on your network so the Pin can find it (on a customer's PC with no Pin, also only on 127.0.0.1). In the cloud, everything that is not WireGuard listens inside the server and is reached through Tailscale or through the Cloudflare tunnel.

| Port | Who listens | What for |
| --- | --- | --- |
| 8765 | app.py (`ServidorHooks`), PC and Mac | Claude Code hooks, permissions and status bar; Spotify login |
| 8766 | nucleo/pin.py | The Pin (`/pin/*`, `X-Onix-Token`) and the app (`/cel/*`, only from Tailscale or the same computer) |
| 8767 | nucleo/navegador.py | The Ónix extension in your Brave or Chrome |
| 8768 | nucleo/biblioteca_web.py | The Grabaciones (Recordings) page |
| 8769 (UDP) | nucleo/pin.py | «ONIX?»: the Pin asks on the network and the computer answers with its port |
| 8770 | nube/walkie_hub.py | The Walkie switchboard, only on 127.0.0.1 |
| 8780 (and 8443 through Tailscale) | nube/servidor.py | Your app, your panel, heartbeats, downloads, PC tunnel and MCP connector |
| 8700 (9143 through Tailscale) | nube/portal.py | GAMZ's accounts portal |
| 9000, 9010, 9020 and so on | each customer's servidor.py | Four in a row per customer: app, bridge, recordings and browser |
| 51820 (UDP) | WireGuard in the cloud | The Pin's tunnel; the only port Oracle lets through from the internet |
| 127.0.0.2 and 127.0.0.3 | nucleo/tunel_pc.py (cloud) | The «tu PC» ("your PC") and «tu otra compu» ("your other computer") relays of the customers' tunnel |

| File or folder | What it has |
| --- | --- |
| config.json (Ónix folder) | Your settings and keys: it is not shared. On a customer's PC the folder is `%LOCALAPPDATA%\Onix`; on the Mac, wherever you put Ónix, with 600 permissions. The tests never touch it: since 5.74 they save to the temporary folder in `ONIX_DATOS_PRUEBAS` (`nucleo/rutas.py`) |
| config.defaults.json | The default values |
| contactos.json | Name and WhatsApp number |
| nube_conexion.json | Your cloud's address and its token. Only your user can read it. On the Mac it is what makes the stand-in possible |
| onix.log | Everything that happens, with times; rotates at 2 MB with 2 backups. The first thing to check |
| eventos.db | The commands and who handled them, until they get uploaded to the cloud |
| actualizacion.log, onix-actualizacion.zip | The last update and the new version waiting |
| ~/.onix/ | Memory, conversation, learned phrases, reminders, voices (`voces.json`: voiceprints, not audio), vocabulary, the app's pending changes, `spotify.json` (the Spotify permission), `avisos_uso.json`, `latido_pc.json`, `congelado.txt` (where each thread was if it froze), `vigilante.log` |
| ~/.onix/pin/ | Images and audio that Ónix prepares for the Pin, album covers (the last 40 are kept) and Walkie MP3s |
| ~/.onix/relevo.json (Mac) | When the Mac sent its last heartbeat as «pc» |
| ~/.onix/onix.lock (Mac) | The lock for a single Ónix (with the PID inside) |
| ~/.onix/onix-mac.out (Mac) | The raw output of the process under launchd |
| ~/Library/LaunchAgents/mx.gamz.onix.plist (Mac) | The LaunchAgent |
| Escritorio/Ónix/ | Clases y juntas (Classes and meetings), Gastos.xlsx, Horas.xlsx, copied text |
| Windows Credential Manager | Gmail app password, Hugging Face token, passwords for accounts that Ónix creates. Never in config.json |
| Cloud: nube/nube.json and ~/.onix/wg.json | Your cloud's token, keys for the panel, the widget and the MCP; the public part of the Pin's tunnel. Only the server's user can read them (600) |
| Cloud: nube.db | Events, `latidos` (one per device: pc, segunda, nube), shared values (for example, which usage notice already went out) and the app's jobs |
| Cloud: /opt/onix/ | The customers' server: shared code, Python environment, installer and downloads, GAMZ secrets (root only) and the portal's cuentas.db |
