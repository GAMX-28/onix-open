*[Español](SECURITY.es.md)*

# Security

Ónix has access to your computer, your messages and your accounts, so a security bug here really matters. If you found one, thanks for telling me privately.

## How to report a vulnerability

**Don't open a public issue.** Report it privately from GitHub:

1. Go to the repo's **Security** tab.
2. Tap **Report a vulnerability** (or go straight to https://github.com/GAMX-28/onix-open/security/advisories/new).
3. Tell me:
   - Which part it is: the desktop app, the cloud (`nube/`), the phone app, the extension, the Pin firmware or the install scripts.
   - The version: `VERSION` in `app.py`, or `VERSION_PIN` in `pin/firmware/src/main.cpp`.
   - The steps to reproduce it and what someone can do with it.
   - If possible, a test or a small example. **Never send tokens, keys or real data**, not yours and not anyone else's.

It's a small project and I maintain it in my free time: the answer can take a few days. While it gets fixed, don't publish the details. When the fix comes out, whoever reported it gets credit, if they want.

Things that do count as a vulnerability, for example:

- Ónix doing something sensitive (deleting, installing, sending, paying, reading keys) **without** the Permitir / Negar (Allow / Deny) card, including if it gets triggered by text from a web page, an email or a file ("prompt injection").
- Getting into the app or the panel of a cloud without the password, or reading data from another account.
- The cloud server ending up listening to the internet when it shouldn't.
- Someone on your Wi-Fi being able to pretend to be your computer to the Pin, or loading an unsigned firmware onto it over the network.
- A key, token or password ending up in a log, in the app or in git.

## What never goes into git

These files have your keys, your tokens or your data. **They never get committed**, not in a fork, not in a test branch, not "just for a little bit":

| File | What it has |
| --- | --- |
| `config.json` | Your settings and keys: your Claude API key, Pushover, Azure, the Pin token |
| `.env` | Variables with secrets |
| `*.key` (and `*.pem`) | Private keys, for example the one that signs the Pin firmware |
| `pin/firmware/include/llave_firma.h` | Your computer's public signing key. Each computer has its own |
| `pin/firmware/include/config_local.h` | Your Wi-Fi, its password and the Pin token |

Also not `contactos.json`, `nube_conexion.json` (the address and token of your cloud) or `nube/nube.json`.

They're all in `.gitignore` already. Don't take them out of there, and add your files with `git add <rutas>`, never with `git add -A` or `git add .`.

Turn on the hook that checks every commit before it goes out:

```bash
cd ~/dev/onix
git config core.hooksPath herramientas/git-hooks
```

To check the whole history of your fork:

```bash
cd ~/dev/onix
python3 herramientas/buscar_secretos.py --historia
```

## If a secret got pushed

Deleting it from the repo is not enough: once it's published, count it as leaked and change it.

- **Claude API key:** delete it at https://console.anthropic.com/settings/keys and create another one.
- **`claude setup-token` token:** treat it like a leaked password: generate a new one and replace it wherever you put it.
- **Your app password (`clave_panel`):** on your cloud, with your `dueno` user, delete it from `nube.json` and restart the panel; a new one gets created when it starts. You read it afterwards with `sudo cat /opt/onix-nube/nube.json`.

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo python3 -c \"import json; p='/opt/onix-nube/nube.json'; d=json.load(open(p)); d.pop('clave_panel', None); json.dump(d, open(p, 'w'), indent=2)\" && sudo systemctl restart onix-nube"
```

- **The key for your authenticator app (`totp_secreto`):** on your cloud, with your `dueno` user, `sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube`, and scan the new QR. The old key stops working.
- **Gmail app password:** revoke it at https://myaccount.google.com/apppasswords and create another one.
- **Your Wi-Fi or the Pin token (`config_local.h`):** change your Wi-Fi password. For the token, delete `"token"` inside `"pin"` in your `config.json`, restart Ónix and connect the Pin again from the app with a new code: when you connect it, your computer creates a new token.
