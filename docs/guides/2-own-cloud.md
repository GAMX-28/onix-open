*[Español](../guias/2-nube-propia.md)*

# 2. Your own cloud

The cloud is an Ubuntu server that's yours. It's not required, but without it there's no phone app and no answers with your computer off. What it does:

- Serves the phone app (the PWA) and keeps your notifications, permissions, alarms and the files you ask it to send «al cel» (to your phone).
- Runs its own Ónix (`nube_onix.py`), which answers the app when none of your computers is on.
- Keeps the list of your computers and decides which one answers (the first one that's on, in the order you choose in the app).
- Takes in the Pin through a WireGuard tunnel when your computer is off or you're away from home.

How it reaches the internet: the server opens a tunnel to Cloudflare and your app ends up at `https://onix.tu-dominio.com`. The tunnel goes out from your server, so no port gets opened, and neither your phone nor your computers have to install anything extra. To get in from the internet it asks for your password and the 6-digit code from your authenticator app.

**What it costs:**

| What | Cost |
| --- | --- |
| The server on Oracle Cloud, with an "Always Free" machine | $0 (on another VPS, whatever your provider charges) |
| Your domain | about 10 USD a year (about 200 MXN), depending on the domain |
| The Cloudflare account and the tunnel | free |
| Claude | separate: your plan or your API key, same as on the computer |

The steps below assume Ubuntu 24.04 with the `ubuntu` user, which is what Oracle gives you. On another provider, change `ubuntu` to your user.

## Step 1: your SSH key

With it you log in to the server without a password. If you already have one at `~/.ssh/id_ed25519.pub`, skip this.

On the Mac or on Linux:

```bash
cd ~
ssh-keygen -t ed25519 -C "onix-nube"
cat ~/.ssh/id_ed25519.pub
```

On Windows, in PowerShell:

```powershell
cd $HOME
ssh-keygen -t ed25519 -C "onix-nube"
Get-Content $HOME\.ssh\id_ed25519.pub
```

Copy the line that starts with `ssh-ed25519`: that's the public part and it's the one you give to Oracle. The private one (`id_ed25519`, without `.pub`) never leaves your computer.

## Step 2: your domain

Your app is going to live at an address of your own, for example `onix.tu-dominio.com`. For that you need a domain in a Cloudflare account.

1. Create a free account at https://dash.cloudflare.com.
2. Buy a domain. The most direct way is to buy it right there (**Domain Registration › Register Domains**), so it's already in your account. If you buy it somewhere else, that works too.
3. If you bought it somewhere else, add it to Cloudflare: **Add a domain**, type your domain and choose the **Free** plan. Cloudflare gives you two *nameservers*: go to where you bought the domain and replace theirs with those two.
4. Wait until Cloudflare says your domain is **Active**. It can take from a few minutes to a few hours.

Pick a subdomain for Ónix, for example `onix.tu-dominio.com`. Don't create the DNS record by hand: step 6 does it for you.

## Step 3: create the machine on Oracle Cloud

1. Create your account at https://cloud.oracle.com. Oracle asks for a card to verify the account. Choose your region carefully: it's where your machines are going to live.
2. Go to **Compute › Instances › Create instance**.
3. **Image:** Canonical Ubuntu 24.04.
4. **Shape:** Ampere › `VM.Standard.A1.Flex`, with 2 OCPUs and 12 GB of memory. Check that it says **Always Free-eligible**.
5. **Networking:** leave the network it suggests, with a public subnet and **Assign a public IPv4 address**.
6. **Add SSH keys:** "Paste public keys" and paste the line from step 1.
7. **Create**. In a few minutes its **Public IP address** shows up: that's `IP-publica-de-tu-nube` in this guide.

Test that you can log in:

```bash
cd ~
ssh ubuntu@IP-publica-de-tu-nube
```

Things worth knowing about Oracle:

- If it says **Out of capacity** when you create it, there are no free ARM machines at that moment. Try later or in another "availability domain".
- The account starts with a 30-day trial. When it ends, Oracle deletes everything that isn't Always Free: if you picked another machine shape, you lose it. The boot disk is Always Free and stays.
- Oracle can reclaim an Always Free machine that it sees almost unused for several days. If that worries you, you can switch the account to "Pay As You Go": the Always Free things stay free and Oracle makes a temporary authorization on your card.
- Reserve the public IP so it doesn't change (your scripts use it over SSH, and so does the Pin): **Networking › IP Management › Reserved public IPs**, and then assign it to your machine's network card.

### The ports

Oracle has a firewall outside the machine (the "Security List") that out of the box only lets SSH through (TCP 22). Leave it that way: the app and your computers come in through the Cloudflare tunnel, which goes out from your server and doesn't need open ports. Don't open 80, 443, 8780 or any other.

The only exception, and only if you're going to have a Pin, is the Pin tunnel:

1. **Networking › Virtual cloud networks** › your machine's network › **Security Lists** › "Default Security List".
2. **Add Ingress Rules**: Source CIDR `0.0.0.0/0`, IP Protocol `UDP`, Destination Port Range `51820`.

## Step 4: install the server

Log in to your cloud and download the code to `~/onix`:

```bash
cd ~
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/GAMX-28/onix-open.git ~/onix
ZONA_HORARIA=America/Mexico_City bash ~/onix/nube/instalar_servidor.sh
```

Change `America/Mexico_City` to your time zone if you live somewhere else (for example `America/Bogota` or `Europe/Madrid`). `instalar_servidor.sh` does this:

1. Installs Python, `iptables-persistent` and automatic security updates.
2. Sets the server's clock to your time zone.
3. Creates the `onix` user and the `onix-nube` service in `/opt/onix-nube`: the server for the app and the panel, with the app already copied. It only listens internally, on `127.0.0.1:8780`; it goes out to the internet in step 6.

Your cloud's secrets end up in `/opt/onix-nube/nube.json`: `token` (the one your computers use to talk to it) and `clave_panel` (your app's password). They aren't printed; you read them like this:

```bash
cd ~
sudo cat /opt/onix-nube/nube.json
```

## Step 5: Claude in the cloud

The cloud's Ónix also thinks with Claude. You have two ways to do it:

**A. Log in on the server.** Install Claude Code and log in with your account. Since the server has no browser, when it asks you to log in, copy the link (the `c` key), open it on your computer and, if it shows you a code, paste it into the terminal.

```bash
cd ~
curl -fsSL https://claude.ai/install.sh | bash
~/.local/bin/claude
```

When it's done, type `/exit`.

**B. Paste a token from the app.** On your computer run `claude setup-token`, authorize it in the browser and copy the text that starts with `sk-ant-oat01-`. Then, once you have the app open ([guide 3](3-phone-app.md)), paste it into **Ajustes › Tu cuenta de Claude** (Settings › Your Claude account). In that same place you can put an API key instead of the token. The token lasts a year.

Even if you choose way B, install Claude Code on the server (the first block above, without logging in): some cloud tasks call it directly.

Then install Ónix as a service:

```bash
cd ~/onix
bash nube/instalar_onix_nube.sh
```

This creates its environment in `~/onix/.venv`, installs the cloud libraries (`nube/requirements-nube.lock`), connects it to the panel (`~/onix/nube_conexion.json`) and leaves the `onix` service running. At the end it shows the last lines of its log.

## Step 6: open it to the internet with Cloudflare

With your domain already **Active** on Cloudflare (step 2), on the cloud:

```bash
cd ~/onix
bash nube/publicar_cloudflare.sh onix.tu-dominio.com
```

What it does:

1. Installs `cloudflared` (from Cloudflare's official repository) and `qrencode`.
2. Shows you a link: open it on your computer, log in to Cloudflare and choose your domain. That authorizes the tunnel in your account.
3. Creates the `onix` tunnel, points `onix.tu-dominio.com` to it (if there was already a record with that name, it replaces it) and sets it up as a service (`cloudflared`). The tunnel sends whatever arrives at that address to `127.0.0.1:8780`.
4. Saves the address in `/opt/onix-nube/nube.json` as `url_publica` and restarts the panel.

At the end it checks on its own that `https://onix.tu-dominio.com` answers. If it tells you it doesn't open yet, wait a couple of minutes: DNS takes a while. You can run it again; what's already done isn't repeated.

## Step 7: turn on your authenticator app

From the internet, the password alone isn't enough: you also need the 6-digit code from an authenticator app (Google Authenticator, 1Password, Authy or whichever you use). **Until you turn it on, nobody can get in from the internet.**

```bash
cd ~
sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube
```

A QR code shows up in the terminal: scan it with your authenticator app. If the QR doesn't look right in your terminal, add the account by hand with the key shown below it. That key is saved in `nube.json` as `totp_secreto`: don't give it to anyone.

- If you lose your phone or switch apps, run `activar` again: a new key is created and the old one stops working. Restart `onix-nube` afterwards. If you already did step 10.4, run these commands as your `dueno` user (Spanish for "owner"; the `ubuntu` user can't use `sudo` for that anymore).
- To turn it off: `sudo -u onix python3 /opt/onix-nube/totp.py quitar && sudo systemctl restart onix-nube`. Without it, nobody can get in from the internet anymore.

## Step 8: tell your computers where your cloud is

Your computer connects to your app through `https://onix.tu-dominio.com` (step 9). Separately, the scripts in `nube/` and some parts of Ónix (uploading recordings, the Pin bridge) log in to your server over SSH, and for that they need its **public IP**. They read it in this order:

1. The `ONIX_NUBE_HOST` variable, if you set it.
2. The `nube_host` file in your user's `.onix` folder: a single line with the IP. It's the easiest, because it stays saved.

On the Mac or Linux:

```bash
cd ~
mkdir -p ~/.onix
echo "IP-publica-de-tu-nube" > ~/.onix/nube_host
```

On Windows, in PowerShell:

```powershell
cd $HOME
New-Item -ItemType Directory -Force "$HOME\.onix" | Out-Null
Set-Content -NoNewline -Path "$HOME\.onix\nube_host" -Value "IP-publica-de-tu-nube"
```

Which user they log in as over SSH:

- The Mac `.command` scripts log in as `dueno@<tu nube>`. To use another user, put `SERVIDOR=usuario@host` before the command, for example `SERVIDOR=otro-usuario@IP-publica-de-tu-nube bash nube/PRENDER_TOR.command`. Before step 10.1, `dueno` doesn't exist yet, so at that point use `SERVIDOR=ubuntu@...`.
- The Windows `.bat` scripts log in as `ubuntu@` or `dueno@` depending on what each one does, with the address from `nube_host`.
- Ónix (recordings and files over SSH) logs in as `ubuntu@<tu nube>`. To change it, use the variable `ONIX_NUBE_SSH=usuario@host`.

## Step 9: connect your computer to your cloud

1. Open `https://onix.tu-dominio.com` on your phone or on your computer and log in with your `clave_panel` and the code from your authenticator app ([guide 3](3-phone-app.md)).
2. In the app, **Ajustes › Tus compus › Agregar compu** (Settings › Your computers › Add computer). It gives you a 6-digit code, which works once and lasts 15 minutes, and the command already put together.
3. On your computer, in Ónix: **Ajustes › Cuenta** (Settings › Account) (if it isn't connected, it's the first thing that shows up) or **Ajustes › General › Mi nube** (Settings › General › My cloud). Enter the address without `https://` (`onix.tu-dominio.com`), the code, and click **Conectar con mi nube** (Connect to my cloud). Ónix restarts on its own.

Or with a command. On Windows:

```powershell
cd C:\dev\onix
.\VINCULAR_COMPU.bat https://onix.tu-dominio.com 123456
```

On the Mac:

```bash
cd ~/dev/onix
bash VINCULAR_COMPU.command https://onix.tu-dominio.com 123456
```

`vincular.py` saves your cloud's address and token in `nube_conexion.json` (only your user can read it), downloads the settings that aren't tied to one computer (notifications, Pushover, your name, the Pin key) and restarts Ónix. None of that is shown on screen. Your computer doesn't need anything else: it talks to your cloud over HTTPS. For more computers, repeat with a new code; in **Ajustes › Tus compus** you choose the order they answer in.

## Step 10: secure it

### 10.1 Your admin user and `onix-admin`

`seguridad_paso1.sh` creates a separate admin user, `dueno`, that logs in with your same SSH key and that Ónix can't use. It also installs `onix-admin` (the little that Ónix's user is allowed to do as admin: restart its services, put in the new panel, the firewall) and `onix-seguridad`. It doesn't take anything away from anyone yet.

```bash
cd ~/onix
mkdir -p /tmp/onix-seguridad && chmod 700 /tmp/onix-seguridad
cp nube/onix-admin nube/onix-seguridad nube/seguridad_paso1.sh /tmp/onix-seguridad/
bash /tmp/onix-seguridad/seguridad_paso1.sh
```

From Windows, `nube\SEGURIDAD_PASO1.bat` does the same thing (it uses the IP from `nube_host`, step 8).

Test from your computer that your new user can log in:

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo -n /usr/local/sbin/onix-seguridad estado"
```

### 10.2 Hardening and the firewall

On the cloud:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin endurecer
sudo /usr/local/sbin/onix-admin firewall
```

- `endurecer`: automatic security updates, `fail2ban` for anyone guessing SSH passwords, and the panel service with only what it needs.
- `firewall`: closes everything that comes in from the internet except SSH and the Pin tunnel (UDP 51820). The Cloudflare tunnel goes out from your server, so it keeps working. If you don't confirm it within 10 minutes, it removes itself, in case you locked yourself out.

Confirm it from a **new** connection (open another terminal on your computer):

```bash
cd ~
ssh ubuntu@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-admin firewall-confirmar"
```

If that connection doesn't get in, don't confirm: wait the 10 minutes and it goes back on its own. To see what's listening and where: `sudo /usr/local/sbin/onix-admin puertos`.

### 10.3 Optional extras that need admin

Do these before step 10.4, because after that the `ubuntu` user can't install things anymore:

- **The Pin tunnel (WireGuard):** `bash ~/onix/nube/instalar_wireguard.sh`. It creates the `wg-pin` interface (10.77.0.1, UDP 51820), its key (which isn't printed) and its firewall rules. If the public IP doesn't come out right: `ONIX_WG_IP=IP-publica-de-tu-nube bash ~/onix/nube/instalar_wireguard.sh`. Remember to open UDP 51820 on Oracle (step 3).
- **The Walkie and Mensajes (Messages):** `bash ~/onix/nube/instalar_walkie.sh`, which leaves the `onix-walkie` service listening only on `127.0.0.1`.

### 10.4 Taking admin power away from Ónix

With this, the `ubuntu` user (the one Ónix runs as) can only use `onix-admin`. If you don't confirm it within 15 minutes, it goes back on its own.

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-seguridad cerrar 15"
```

Test that the app and your computers still work, and confirm it:

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-seguridad confirmar"
```

If you later need to run an installer as `ubuntu`, `sudo /usr/local/sbin/onix-seguridad abrir 30` (as `dueno`) gives the permissions back for 30 minutes and then closes again on its own. On Windows there are `nube\SEGURIDAD_CERRAR.bat`, `SEGURIDAD_CONFIRMAR.bat` and `SEGURIDAD_ABRIR.bat`.

## Updating your cloud

**From the cloud, with git** (works from any computer):

```bash
cd ~/onix
git pull
.venv/bin/pip install -q --require-hashes -r nube/requirements-nube.lock || .venv/bin/pip install -q -r nube/requirements-nube.txt
sudo /usr/local/sbin/onix-admin panel
sudo /usr/local/sbin/onix-admin reiniciar onix
```

`onix-admin panel` copies the new app and panel to `/opt/onix-nube` and restarts the panel. If `nube/onix-admin` changed in the update, install it from your computer as `dueno`, never by copying it from the cloud's folder (Ónix can touch that folder):

```bash
cd ~/dev/onix
scp nube/onix-admin dueno@IP-publica-de-tu-nube:/tmp/onix-admin.nuevo
ssh dueno@IP-publica-de-tu-nube "bash -n /tmp/onix-admin.nuevo && sudo install -m 0755 -o root -g root /tmp/onix-admin.nuevo /usr/local/sbin/onix-admin; rm -f /tmp/onix-admin.nuevo"
```

**From Windows** (it packages your `onix` folder without your keys or your `config.json`, uploads it, installs the new `onix-admin`, restarts and puts the firewall back; the cloud log ends up in `nube\onix-nube.log`):

```powershell
cd C:\dev\onix
.\nube\SUBIR_A_NUBE.bat
```

Pick one way and stick with it: if you mix `git pull` on the server with the script that uploads a package, git will complain about changed files.

## Checking that everything works

On the cloud:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin estado
systemctl is-active cloudflared
curl -fsS http://127.0.0.1:8780/salud
tail -n 50 ~/onix/onix.log
```

And from anywhere, `https://onix.tu-dominio.com/salud` has to answer `{"ok": true}`. The panel with what your computers send is at `https://onix.tu-dominio.com/panel`, with the same password and code.

If something doesn't work, check [guide 6](6-troubleshooting.md).

## Optional: Tailscale

You don't need it for anything: the app, your computers and the Pin work without it. It's useful if you also want a private network between your devices. To install it on the cloud, run the installer again with `CON_TAILSCALE=1` (it shows you a link to join the server to your Tailscale account):

```bash
cd ~
CON_TAILSCALE=1 ZONA_HORARIA=America/Mexico_City bash ~/onix/nube/instalar_servidor.sh
```

What it gives you, if you also have it on your phone and your computers:

- Over Tailscale, the app only asks for your password, without the authenticator app code.
- `sudo /usr/local/sbin/onix-admin panel` also publishes the app inside your Tailscale network, at `https://onix-nube.TU-RED.ts.net:8443` (in the Tailscale console turn on **MagicDNS** and **HTTPS Certificates**).
- You can leave SSH only over Tailscale: `sudo /usr/local/sbin/onix-admin firewall ssh-tailscale` (and confirm it the same way as in step 10.2).
- You can connect a Pin with your computer off, by opening the app on your phone at `http://IP-de-tailscale-de-tu-nube:8780` (you get the IP with `tailscale ip -4` on the cloud; [guide 4](4-pin.md#connect)).
- `CONECTAR_PC_Y_NUBE.bat` (Windows) keeps the same folders on your PC and your cloud (Desktop, Documents, `C:\dev` and the Ónix files) with Syncthing, directly over Tailscale. Keys aren't copied. You manage it afterwards in the app, in **Ajustes › Tu PC y tu nube** (Settings › Your PC and your cloud).

## Optional: Tor (from the Mac)

It gives your cloud a `.onion` address on top of the usual one, and your Mac talks to your cloud over Tor. Only someone with a key gets in: your Mac's key is made on your Mac and only the public part travels to the cloud. Whatever comes in through the `.onion` only gets through with your computers' token; no logging in with a password or connecting a Pin that way.

```bash
cd ~/dev/onix
bash nube/PRENDER_TOR.command
brew install tor
bash TOR_MAC.command prender
```

To go back to the normal route: `bash TOR_MAC.command apagar`. To see how it's doing: `bash TOR_MAC.command estado`. For now it covers the path from your Mac to your cloud: the phone, the Pin and Windows keep using the normal route. The details are in [docs/TOR.md](../TOR.md).
