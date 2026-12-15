*[Español](../como-funciona/17-muchos-clientes.md)*

# Many customers on one server

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77".*

`nube/clientes.py` (1,192 lines) turns a server into the GAMZ cloud: one complete Ónix per customer, each one isolated from the others. It is run with sudo:

```bash
sudo python3 clientes.py preparar --tailscale                 # without opening anything to the internet
sudo python3 clientes.py preparar --cloudflare --dominio ...  # public without opening ports (Cloudflare Tunnel)
sudo python3 clientes.py preparar --dominio ...               # with Caddy and ports 80 and 443 open
sudo python3 clientes.py mudar --dominio onixpin.com          # from Tailscale to Cloudflare, with the existing customers
sudo python3 clientes.py portal                               # the portal and each customer's secret
sudo python3 clientes.py alta ana [--con-mi-llave]            # a new customer
sudo python3 clientes.py lista | actualizar | servir
sudo python3 clientes.py llave ana --prestar | --quitar
sudo python3 clientes.py baja ana [--borrar-datos]
sudo python3 clientes.py solicitudes | comentarios            # what came in from onixpin.com
sudo python3 clientes.py invitar <correo> [--sin-correo]
```

| Mode | How the customer gets in | What «alta» (add a customer) does |
| --- | --- | --- |
| Cloudflare (today, `onixpin.com`) | `https://ana.onixpin.com`; the portal at `https://onixpin.com`. The tunnel goes out from the server, opens no ports and the customer installs nothing. | Adds its rule to `/etc/cloudflared/config.yml` (`escribir_tunel`), restarts `cloudflared` and runs `cloudflared tunnel route dns onix ana.onixpin.com` |
| Tailscale (before) | You share the server with their Tailscale account; their app opens at `https://<servidor>.ts.net:9443`. | `tailscale serve --bg --https=<puerto+443> http://127.0.0.1:<puerto>` |
| Caddy | `https://ana.<dominio>` with an automatic certificate; you have to open 80 and 443. | A file in `/etc/caddy/clientes/<slug>.caddy` with `reverse_proxy` and `systemctl reload caddy` |

All three exist because the plan changed. Tailscale did not open anything, but each customer had to install Tailscale and accept the shared server. Cloudflare Tunnel gives the same "no open ports" with a normal internet address. Caddy stays in case someday it is wanted with open ports. `mudar` makes the switch with the customers that already exist: it saves the Tailscale name in `dominio_tailscale`, changes `modo` and `dominio`, rewrites `url_publica` and `portal_url` in each customer's `nube.json`, writes the tunnel's `config.yml`, creates the DNS records with `--overwrite-dns` and restarts everything. It needs `cloudflared tunnel login` (it opens the browser to pick the domain) and `cloudflared tunnel create onix` to have been done first, once and by hand.

## What «alta» does

1. It validates the slug (`^[a-z][a-z0-9-]{1,20}[a-z0-9]$`: 3 to 22, lowercase, no accents) and looks for the first free port from 9000 **in steps of 10**. It uses four: app (+0), bridge (+1), recordings (+2), browser (+3); the other six are kept in reserve.

2. It creates the `onix-<slug>` user with `/usr/sbin/nologin` and its home folder in 700: one customer cannot read another's stuff.

3. It copies the code from `/opt/onix/codigo` with `rsync -a --delete` without anything belonging to anyone (`NO_COPIAR`: `config.json`, `contactos.json`, `nube_conexion.json`, `nube/nube.json`, `puertos.env`, `secretos.env`, databases, logs, memories, chats, keys, `nube/subidas`, `nube/descargas`, `nube/ajustes_cel.json`...).

4. It makes its `nube/nube.json` with random keys (24-byte token, panel password of 9, widget and MCP of 18), `url_publica`, a 32-byte `portal_secreto`, `portal_url` and `slug`; its `nube_conexion.json` pointing to its own server on 127.0.0.1; and a `config.json` from `config.defaults.json` with the welcome still pending and the bridge on its port +1.

5. `puertos.env`: `ONIX_NUBE=1`, the four ports, `ONIX_HOST=127.0.0.1`, `ONIX_PUENTE_HOST=127.0.0.1`, its own `ONIX_BIBLIOTECA_LLAVE` and the shared `ONIX_DESCARGAS`.

6. `secretos.env` (`poner_secretos`): always GAMZ's `GROQ_API_KEY` (transcription) and `HF_TOKEN` (the models that separate who is speaking, read only), if they exist; GAMZ's `ANTHROPIC_API_KEY` **only** with `--con-mi-llave`. Otherwise, it thinks with the customer's own Claude (their token or their API key, set in the app).

7. It publishes it according to the mode (in Cloudflare it first writes it into `clientes.json`, because `escribir_tunel` builds the rules from there) and turns on `onix-servidor@<slug>` and `onix-asistente@<slug>` (`enable --now`).

8. It writes it into `clientes.json` (port, host, date, `llave_gamz`, `portal_secreto`). If the portal created it (`--portal`) it does not print a password: they sign in with their account. If not, it prints their address and password only once.

> Watch the cost: with `prestar_llave` set to true (the default value in `invitados.json`), the portal creates the Ónix instances with `--con-mi-llave` (`crear_onix`), so **every invited person who signs up thinks with GAMZ's Claude key** until someone runs `clientes.py llave <slug> --quitar` or the customer puts in their own. The invitation is what caps that spending while there is no billing or quotas.

The `onix-servidor@.service` and `onix-asistente@.service` units are systemd templates (`%i` is the slug). They run as `onix-%i` with `NoNewPrivileges=yes`, `ProtectSystem=strict` (the whole disk read-only), `ReadWritePaths=/home/onix-%i` and `PrivateTmp=yes`, and they read `puertos.env` and `secretos.env` with `EnvironmentFile`. The assistant starts after its server. They all use the same `/opt/onix/venv`: a single `pip install` for everyone.

**actualizar** installs `requirements-nube.txt`, and for each customer copies the code (without touching their data), writes their secrets again (the GAMZ key only if you lent it to them) and restarts their two services, one by one with 2 s between each, so the server does not go down. At the end it republishes with `servir` and restarts the portal. **baja** turns off the services and removes the publication; with `--borrar-datos` it asks you to type the slug and runs `userdel --remove`. Without that flag their data stays in their home folder.

From the Mac it is uploaded with `nube/SUBIR_A_CLIENTES.command`: `git ls-files -co --exclude-standard` (what Git knows plus the new files that are not ignored, without asking GitHub), it removes by regex `config.json`, `contactos.json`, `nube_conexion.json`, `nube/nube.json`, `*.key` and `*.env`, and keeps only what still exists on disk (bash's `-e "$f"` test, file by file): Git keeps listing a deleted file as long as the deletion is not committed, and with a file like that the `tar` failed. It packs it with `COPYFILE_DISABLE=1` and `--no-xattrs --no-mac-metadata` (without the macOS `._*` junk), uploads it with `scp`, and on the server unpacks it into `/opt/onix/codigo` and runs `actualizar`.
