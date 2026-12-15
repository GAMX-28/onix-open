*[Español](../guias/6-problemas.md)*

# 6. Troubleshooting

First of all, read the log. Almost everything that fails leaves a line there.

## Where to see what happened

`onix.log` lives in your Ónix folder. To see only the recent warnings and errors, on the Mac:

```bash
cd ~/dev/onix
grep -a -E " (WARNING|ERROR) " onix.log | tail -50
```

On Windows:

```powershell
cd C:\dev\onix
Select-String -Path onix.log -Pattern " (WARNING|ERROR) " | Select-Object -Last 50
```

Other places:

- **Windows:** `DIAGNOSTICO.bat` tells you whether Ónix can read your Claude Code session and shows the last lines of the log. The install output is in `instalacion.log` and `instalacion_error.txt`.
- **Mac:** what Ónix writes before it opens its log ends up in `~/.onix/onix-mac.out`.
- **Cloud:** `~/onix/onix.log`, and `sudo /usr/local/sbin/onix-admin estado` to see which services are up. From Windows, `nube\LOG_NUBE.bat`.
- **By voice:** if Ónix closed because of an error, it opens again on its own and tells you in the app (if it crashes 3 times in 30 seconds, it stays closed). «¿Por qué te cerraste?» ("Why did you close?") tells you what happened.

## Installation

**«No se pudo instalar Python 3.12» ("Couldn't install Python 3.12") (Windows).** Install it from python.org (version 3.12, with "Add to PATH" checked) and run `INSTALAR.bat` again.

**«No se pudieron instalar las librerías» ("Couldn't install the libraries").** It's almost always the internet or an antivirus. Run the installer again: whatever is already done, it leaves alone.

**«Falta Homebrew» ("Homebrew is missing") (Mac).** Install it from https://brew.sh and run `bash INSTALAR_MAC.command` again.

**The voice model didn't download.** Ónix tries again when it opens. If it still doesn't hear you say «Ónix», check that the `modelos/vosk-es` folder exists and run the installer again.

**A module is missing (`No module named ...`).** Install it in Ónix's environment and restart. For example, for `fitz` (the mind maps in Word use it):

```bash
cd ~/dev/onix
.venv/bin/pip install pymupdf
bash REINICIAR_MAC.command
```

## Claude

**«Todavía no conectas tu Claude» ("You haven't connected your Claude yet").** The cloud tells you this when it has nothing to think with. Log in with `claude` on the server or paste your token or your API key into the app, in **Ajustes › Tu cuenta de Claude** (Settings › Your Claude account) ([guide 2, step 5](2-own-cloud.md#step-5-claude-in-the-cloud)).

**«No encontré Claude Code instalado» ("I couldn't find Claude Code installed").** Install Claude Code ([guide 1](1-computer.md#1-connect-your-claude)) and open a new terminal.

**Claude usage doesn't update in the island.** The log shows `HTTP 401 ... token has expired` or `403 ... OAuth authentication is currently not allowed for this organization`. Your Claude Code session expired, or you logged in with an organization account (your school's, for example) that doesn't allow it. Log in again with your personal account:

```bash
cd ~
claude
```

Inside, type `/login`, log in with your account and then `/exit`.

**The API credits ran out or the key doesn't work.** Ónix goes back to your Claude Code session on its own for a few hours and lets you know once. Check in the Console that the key exists and has credit.

## Voice and shortcuts

**The shortcut opens Claude instead of Ónix (Windows).** Ctrl + Alt + Space is also the shortcut for the Claude desktop app, and the app grabs it first. Use **F13** or **Ctrl + Alt + Shift + J**, which Ónix also listens for, or change `atajo` in `config.json`. If your keyboard has a macro key, program it to send one of those two.

**No shortcut works on the Mac.** Turn on Ónix in **Privacy & Security › Input Monitoring** and in **Accessibility**, and restart Ónix. The log should show `Atajo en la Mac: f13` (Shortcut on the Mac: f13).

**It cuts you off when you talk slowly.** Raise `silencio_fin` in `config.json` (for example to `1.0`).

**It reacts to people talking in the room or to the TV.** In **Ajustes › General** (Settings › General), use **Registrar mi voz** (Record my voice) (5 phrases, in a quiet place) and then turn on **Solo mi voz** (Only my voice). Leave `filtrar_ruido` at `true`: what doesn't sound like a command isn't sent to Claude and the island says «No te entendí» ("I didn't understand you").

**It doesn't talk.** Check `habla` (with `callado` it says nothing) and your internet: the Microsoft voices need it. Without internet it uses Piper, if it could be installed.

## Mac

**Ónix can't see your screen.** The log says `sin permiso de grabación de pantalla` (no screen recording permission). Turn on Ónix in **Privacy & Security › Screen & System Audio Recording**. macOS closes it when you give it the permission; open it again with `bash REINICIAR_MAC.command`.

**Keystrokes don't get through when it uses your computer.** Turn on Ónix in **Accessibility**. If only shortcuts with punctuation like `cmd+,` fail, also turn on **Automation › Ónix › System Events**.

**After you give it a permission, Ónix doesn't open again.** Run `bash REINICIAR_MAC.command` or double-click `Ónix.app` in `~/Applications`. If `Ónix.app` stopped working (for example, after updating Python with Homebrew), that same script rebuilds it or goes back to starting with Python.

**The alarms didn't ring because the Mac went to sleep.** While Ónix is open, the Mac doesn't go to sleep on its own (the screen does turn off). A MacBook with the lid closed goes to sleep anyway: for that case, leave another computer or your cloud as backup.

## Browser

**Ónix uses your computer instead of the browser and the web is slow.** The log shows `Navegador: esperando la extensión en 127.0.0.1:8767` (Browser: waiting for the extension on 127.0.0.1:8767) and never `Extensión de Ónix conectada` (Ónix extension connected). The extension is off, removed or in another browser profile: in `chrome://extensions` check that "Ónix" is turned on, or load it again from the `extension` folder ([guide 1](1-computer.md#7-the-browser-extension)).

**«Para navegar por ti necesito Chrome o Brave instalado» ("To browse for you I need Chrome or Brave installed").** There's no Chrome, Brave or Edge on your computer. Install one.

## Spotify

**It doesn't search for songs.** The log says `Spotify /search 403: Insufficient client scope`. In Ajustes, disconnect Spotify and connect it again so it asks for the new permissions.

## Phone app and cloud

**The app doesn't open.** Check in this order: that the address is yours (`https://onix.tu-dominio.com`); that your domain says **Active** on Cloudflare; and on the cloud, that the panel and the tunnel are up:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin estado
systemctl is-active cloudflared
curl -fsS http://127.0.0.1:8780/salud
```

If `curl` answers but the address doesn't open, the problem is the tunnel: run `bash ~/onix/nube/publicar_cloudflare.sh onix.tu-dominio.com` again (what's already done isn't repeated). If Cloudflare shows its 502 or 1033 error page, the tunnel exists but doesn't reach the panel, or `cloudflared` is off: `sudo systemctl restart cloudflared onix-nube`. If you already did step 10.4 of guide 2, run whatever needs `sudo` (except `onix-admin`) logged in as `dueno`, or give the permissions back for a while with `sudo /usr/local/sbin/onix-seguridad abrir 30` from `dueno`.

**The tunnel is set up but `https://onix.tu-dominio.com` still doesn't open.** DNS takes a while: wait a few minutes and try again. If you just changed your domain's *nameservers*, it can take a few hours until Cloudflare marks it as **Active**. Meanwhile, check that the subdomain doesn't have another DNS record written by hand in Cloudflare: the script replaces it, but if you added it afterwards, delete it and run the script again.

**«Para entrar desde internet activa primero tu app autenticadora» ("To log in from the internet, turn on your authenticator app first").** From the internet your cloud asks for a password and a code, and you haven't turned on the code yet. On the cloud:

```bash
cd ~
sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube
```

If you already took admin power away from Ónix (guide 2, step 10.4), run that logged in as `dueno`. Scan the QR code with your authenticator app and log in again ([guide 2, step 7](2-own-cloud.md#step-7-turn-on-your-authenticator-app)).

**«Ese código no es o ya venció» ("That code is wrong or expired").** Type the code that shows in your app at that moment (it changes every 30 seconds, and each code works only once). If it never works, check your phone's time: it has to be set to automatic (on iPhone, **Settings › General › Date & Time › Set Automatically**; on Android, in **Date & time**). If the server's time were also wrong, `timedatectl` on the cloud tells you whether it's synced. If you lost your app or changed phones, run `totp.py activar` again and scan the new QR code.

**The app shows «Error 502» right after updating the cloud.** If `curl -fsS http://127.0.0.1:8780/salud` on the cloud answers fine, it's almost always that the cloud's `onix-admin` is old and didn't copy the new panel files. Install it the way [guide 2](2-own-cloud.md#updating-your-cloud) says and run `sudo /usr/local/sbin/onix-admin panel`. If a panel update went wrong, `sudo /usr/local/sbin/onix-admin panel-regresar` brings back the previous one.

**The app says your computer is off and it's actually on.** Check that that computer is connected (in Ónix, **Ajustes › General › Mi nube** (Settings › General › My cloud) says «Conectada a» ("Connected to") and your address) and restart it. A computer that woke up on its own (Windows maintenance, Power Nap on the Mac) doesn't count as on until someone uses it or it has been awake for 10 minutes; on Windows, `powercfg /waketimers` tells you what wakes it up.

**Your computer doesn't connect with the code.** The code works once and lasts 15 minutes: ask for another one in the app (**Ajustes › Tus compus › Agregar compu** (Settings › Your computers › Add computer)). In Ónix's Ajustes the address goes without `https://` (`onix.tu-dominio.com`); in `VINCULAR_COMPU` you can put the full one. Check that that address opens in your computer's browser.

**You got locked out of SSH after setting up the firewall.** If you didn't confirm it, wait 10 minutes: it removes itself. Same with `onix-seguridad cerrar`: without confirming, after 15 minutes it goes back to how it was.

**Oracle deleted your machine.** It happens when the free trial ends if the machine wasn't Always Free, or if Oracle saw it unused for several days. The boot disk is Always Free and stays, with everything on it. Create a `VM.Standard.A1.Flex` machine with 2 OCPUs and 12 GB that boots from that disk: **Create instance › Change image › Boot volumes** and pick yours. If Oracle says **Out of capacity**, `bash nube/REVIVIR_EN_ORACLE.command` (from the Mac, with `oci-cli` and your Oracle API key in `~/.oci/config`) asks for it again every 90 seconds until it gets one. If the public IP changed, update `~/.onix/nube_host` on your computers and run `bash ~/onix/nube/instalar_wireguard.sh` again for the Pin. The Cloudflare tunnel and the `.onion` come back on their own, because their keys live on the disk, and your app stays at the same address.

**«Tor no está prendido en esta compu» ("Tor isn't running on this computer").** This only applies if your cloud goes through `.onion`. Install Tor (`brew install tor`) and check with `bash TOR_MAC.command estado`. To go back to the normal route: `bash TOR_MAC.command apagar`.

## Pin

**The Pin can't find your computer.** Check that the bridge is on (**Ajustes › Extras › Ónix Pin** (Settings › Extras › Ónix Pin), and restart Ónix), that your computer and the Pin are on the same 2.4 GHz network and, on Windows, that the firewall lets TCP 8766 and UDP 8769 through on private networks ([guide 4](4-pin.md#before-you-start)).

**The iPhone says "Unable to join the network" with `Onix-XXXX`.** With old firmware, the Pin kept looking for your previous Wi-Fi while its own network was on, and the network jumped between channels. Flash firmware 0.9.10 or newer to it by cable.

**The screen has colored stripes or a white blotch.** The GC9A01 broke from pressure (the glass or its ribbon). Test it outside the case; if it's still the same, replace it. When you put it in, hold it by the board, without pushing on the glass or bending the ribbon.

**The watch faces go the wrong way when you turn the crown.** On the Pin: **Configuración › Invertir perilla** (Settings › Invert knob).

**The crown doesn't change the Mac's volume.** The log says `macOS no me dijo el volumen` (macOS didn't tell me the volume). If the sound goes out through a monitor (HDMI or DisplayPort), macOS has no volume control for that output. Use speakers or headphones connected to the Mac, or turn up the volume on the monitor.

**«Ónix Pin: apagado aquí (en tu config.json no viene el Pin activo con su token)» ("Ónix Pin: off here (your config.json doesn't have the Pin turned on with its token)").** Your `config.json` lost the Pin. Turn the bridge on again in Ajustes and connect the Pin again from the app with a new code.

## Warnings that aren't failures

- `Isla: la ventana se trabó 150-500 ms` (Island: the window froze for 150-500 ms) about 30 seconds after starting: that's the Ajustes window getting built. It happens once per start.
- `Pin: el firmware no compiló` (Pin: the firmware didn't build) followed by `firmware compilado` (firmware built) a minute later: Ónix built it while the code was halfway through an edit.
- `Puente: token equivocado ... sin X-Onix-Token` (Bridge: wrong token ... no X-Onix-Token): something on your network touched the Pin port without a key (a Pin with old firmware or a scanner). It gets rejected.
- `Pin: no pude abrir el puerto ... Address already in use` (Pin: couldn't open the port ...): two copies of Ónix were opening at the same time; the second one closes on its own.

If you found a problem that isn't here, open an issue on GitHub with the log lines (without tokens or your personal data) and what you were doing.
