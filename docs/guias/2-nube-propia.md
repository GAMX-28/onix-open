*[English](../guides/2-own-cloud.md)*

# 2. Tu nube propia

La nube es un servidor Ubuntu que es tuyo. No es obligatoria, pero sin ella no hay app del cel ni respuestas con la compu apagada. Lo que hace:

- Sirve la app del cel (la PWA) y guarda tus avisos, permisos, alarmas y los archivos que le pides «al cel».
- Corre su propia Ónix (`nube_onix.py`), que contesta la app cuando ninguna de tus compus está prendida.
- Lleva la lista de tus compus y decide cuál atiende (la primera prendida, en el orden que escojas en la app).
- Recibe al Pin por un túnel WireGuard cuando tu compu está apagada o estás fuera de casa.

Cómo sale a internet: el servidor abre un túnel hacia Cloudflare y tu app queda en `https://onix.tu-dominio.com`. El túnel sale de tu servidor, así que no se abre ningún puerto, y ni tu cel ni tus compus tienen que instalar nada extra. Para entrar desde internet se pide tu contraseña y el código de 6 dígitos de tu app autenticadora.

**Cuánto cuesta:**

| Qué | Costo |
| --- | --- |
| El servidor en Oracle Cloud, con una máquina «Always Free» | $0 (en otro VPS, lo que cobre tu proveedor) |
| Tu dominio | unos 10 USD al año (unos 200 MXN), según el dominio |
| La cuenta de Cloudflare y el túnel | gratis |
| Claude | aparte: tu plan o tu API key, igual que en la compu |

Los pasos de abajo asumen Ubuntu 24.04 con el usuario `ubuntu`, que es lo que da Oracle. En otro proveedor cambia `ubuntu` por tu usuario.

## Paso 1: tu llave SSH

Con ella entras al servidor sin contraseña. Si ya tienes una en `~/.ssh/id_ed25519.pub`, sáltate esto.

En la Mac o en Linux:

```bash
cd ~
ssh-keygen -t ed25519 -C "onix-nube"
cat ~/.ssh/id_ed25519.pub
```

En Windows, en PowerShell:

```powershell
cd $HOME
ssh-keygen -t ed25519 -C "onix-nube"
Get-Content $HOME\.ssh\id_ed25519.pub
```

Copia la línea que empieza con `ssh-ed25519`: es la parte pública y es la que le das a Oracle. La privada (`id_ed25519`, sin `.pub`) nunca sale de tu compu.

## Paso 2: tu dominio

Tu app va a vivir en una dirección tuya, por ejemplo `onix.tu-dominio.com`. Para eso necesitas un dominio en una cuenta de Cloudflare.

1. Crea una cuenta gratis en https://dash.cloudflare.com.
2. Compra un dominio. Lo más directo es comprarlo ahí mismo (**Domain Registration › Register Domains**), y así ya queda en tu cuenta. Si lo compras en otro lado, también sirve.
3. Si lo compraste en otro lado, agrégalo a Cloudflare: **Add a domain**, escribe tu dominio y escoge el plan **Free**. Cloudflare te da dos *nameservers*: entra a donde compraste el dominio y cambia los suyos por esos dos.
4. Espera a que Cloudflare diga que tu dominio está **Active**. Puede tardar de unos minutos a unas horas.

Escoge un subdominio para Ónix, por ejemplo `onix.tu-dominio.com`. No crees el registro DNS a mano: el paso 6 lo hace solo.

## Paso 3: crea la máquina en Oracle Cloud

1. Crea tu cuenta en https://cloud.oracle.com. Oracle te pide una tarjeta para verificar la cuenta. Escoge bien tu región: es donde van a vivir tus máquinas.
2. Ve a **Compute › Instances › Create instance**.
3. **Image:** Canonical Ubuntu 24.04.
4. **Shape:** Ampere › `VM.Standard.A1.Flex`, con 2 OCPU y 12 GB de memoria. Revisa que diga **Always Free-eligible**.
5. **Networking:** deja la red que te propone, con subred pública y **Assign a public IPv4 address**.
6. **Add SSH keys:** «Paste public keys» y pega la línea del paso 1.
7. **Create**. En unos minutos sale su **Public IP address**: esa es `IP-publica-de-tu-nube` en esta guía.

Prueba que entras:

```bash
cd ~
ssh ubuntu@IP-publica-de-tu-nube
```

Cosas que conviene saber de Oracle:

- Si al crearla dice **Out of capacity**, no hay máquinas ARM libres en ese momento. Intenta más tarde o en otro «availability domain».
- La cuenta empieza con una prueba de 30 días. Al acabarse, Oracle borra todo lo que no es Always Free: si escogiste otra forma de máquina, la pierdes. El disco de arranque sí es Always Free y se queda.
- Oracle puede recuperar una máquina Always Free que vea casi sin uso durante varios días. Si te preocupa, puedes pasar la cuenta a «Pay As You Go»: lo Always Free sigue sin costo y Oracle hace una autorización temporal a tu tarjeta.
- Reserva la IP pública para que no cambie (la usan tus scripts por SSH y el Pin): **Networking › IP Management › Reserved public IPs**, y luego asígnala a la tarjeta de red de tu máquina.

### Los puertos

Oracle tiene un firewall afuera de la máquina (la «Security List») que de fábrica solo deja pasar SSH (TCP 22). Así déjalo: la app y tus compus entran por el túnel de Cloudflare, que sale de tu servidor y no necesita puertos abiertos. No abras el 80, el 443, el 8780 ni ningún otro.

Lo único, y solo si vas a tener un Pin, es el túnel del Pin:

1. **Networking › Virtual cloud networks** › la red de tu máquina › **Security Lists** › «Default Security List».
2. **Add Ingress Rules**: Source CIDR `0.0.0.0/0`, IP Protocol `UDP`, Destination Port Range `51820`.

## Paso 4: instala el servidor

Entra a tu nube y baja el código en `~/onix`:

```bash
cd ~
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/GAMX-28/onix-open.git ~/onix
ZONA_HORARIA=America/Mexico_City bash ~/onix/nube/instalar_servidor.sh
```

Cambia `America/Mexico_City` por tu zona si vives en otro lado (por ejemplo `America/Bogota` o `Europe/Madrid`). `instalar_servidor.sh` hace esto:

1. Instala Python, `iptables-persistent` y las actualizaciones de seguridad automáticas.
2. Pone la hora del servidor en tu zona.
3. Crea el usuario `onix` y el servicio `onix-nube` en `/opt/onix-nube`: el servidor de la app y del panel, con la app ya copiada. Escucha solo por dentro, en `127.0.0.1:8780`; a internet sale en el paso 6.

Las claves de tu nube quedan en `/opt/onix-nube/nube.json`: `token` (con el que tus compus le hablan) y `clave_panel` (la contraseña de tu app). No se imprimen; las lees así:

```bash
cd ~
sudo cat /opt/onix-nube/nube.json
```

## Paso 5: Claude en la nube

La Ónix de la nube también piensa con Claude. Tienes dos caminos:

**A. Iniciar sesión en el servidor.** Instala Claude Code y entra con tu cuenta. Como el servidor no tiene navegador, cuando te pida entrar copia el enlace (tecla `c`), ábrelo en tu compu y, si te enseña un código, pégalo en la terminal.

```bash
cd ~
curl -fsSL https://claude.ai/install.sh | bash
~/.local/bin/claude
```

Al terminar escribe `/exit`.

**B. Pegar un token desde la app.** En tu compu corre `claude setup-token`, autoriza en el navegador y copia el texto que empieza con `sk-ant-oat01-`. Luego, ya con la app abierta ([guía 3](3-app-del-cel.md)), pégalo en **Ajustes › Tu cuenta de Claude**. Ahí mismo puedes poner una API key en lugar del token. El token dura un año.

Aunque escojas el camino B, instala Claude Code en el servidor (el primer bloque de arriba, sin iniciar sesión): algunas tareas de la nube lo llaman directo.

Luego instala Ónix como servicio:

```bash
cd ~/onix
bash nube/instalar_onix_nube.sh
```

Esto crea su entorno en `~/onix/.venv`, instala las librerías de la nube (`nube/requirements-nube.lock`), la conecta con el panel (`~/onix/nube_conexion.json`) y deja corriendo el servicio `onix`. Al final enseña las últimas líneas de su log.

## Paso 6: ábrela a internet con Cloudflare

Con tu dominio ya **Active** en Cloudflare (paso 2), en la nube:

```bash
cd ~/onix
bash nube/publicar_cloudflare.sh onix.tu-dominio.com
```

Lo que hace:

1. Instala `cloudflared` (del repositorio oficial de Cloudflare) y `qrencode`.
2. Te enseña un enlace: ábrelo en tu compu, entra a Cloudflare y escoge tu dominio. Con eso autorizas el túnel en tu cuenta.
3. Crea el túnel `onix`, apunta `onix.tu-dominio.com` a él (si ya había un registro con ese nombre, lo reemplaza) y lo deja como servicio (`cloudflared`). El túnel manda lo que llega a esa dirección a `127.0.0.1:8780`.
4. Guarda la dirección en `/opt/onix-nube/nube.json` como `url_publica` y reinicia el panel.

Al final revisa solo que `https://onix.tu-dominio.com` conteste. Si te dice que todavía no abre, espera un par de minutos: el DNS tarda. Se puede volver a correr; lo que ya está no se repite.

## Paso 7: activa tu app autenticadora

Desde internet, la contraseña sola no basta: también va el código de 6 dígitos de una app autenticadora (Google Authenticator, 1Password, Authy o la que uses). **Hasta que lo actives, desde internet no se puede entrar.**

```bash
cd ~
sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube
```

En la terminal sale un QR: escanéalo con tu app autenticadora. Si el QR no se ve bien en tu terminal, agrega la cuenta a mano con la clave que sale abajo. Esa clave queda en `nube.json` como `totp_secreto`: no se la pases a nadie.

- Si pierdes tu cel o cambias de app, vuelve a correr `activar`: se crea una clave nueva y la vieja deja de servir. Reinicia `onix-nube` después. Si ya hiciste el paso 10.4, corre estos comandos con tu usuario `dueno` (el usuario `ubuntu` ya no puede usar `sudo` para eso).
- Para quitarlo: `sudo -u onix python3 /opt/onix-nube/totp.py quitar && sudo systemctl restart onix-nube`. Sin él, desde internet ya no se entra.

## Paso 8: dile a tus compus dónde está tu nube

Tu compu se conecta con tu app por `https://onix.tu-dominio.com` (paso 9). Aparte, los scripts de `nube/` y algunas partes de Ónix (subir grabaciones, el puente del Pin) entran a tu servidor por SSH, y para eso necesitan su **IP pública**. La leen en este orden:

1. La variable `ONIX_NUBE_HOST`, si la pusiste.
2. El archivo `nube_host` en la carpeta `.onix` de tu usuario: una sola línea con la IP. Es lo más cómodo, porque se queda guardado.

En la Mac o Linux:

```bash
cd ~
mkdir -p ~/.onix
echo "IP-publica-de-tu-nube" > ~/.onix/nube_host
```

En Windows, en PowerShell:

```powershell
cd $HOME
New-Item -ItemType Directory -Force "$HOME\.onix" | Out-Null
Set-Content -NoNewline -Path "$HOME\.onix\nube_host" -Value "IP-publica-de-tu-nube"
```

Con quién entran por SSH:

- Los `.command` de la Mac entran como `dueno@<tu nube>`. Para usar otro usuario, ponle `SERVIDOR=usuario@host` antes del comando, por ejemplo `SERVIDOR=otro-usuario@IP-publica-de-tu-nube bash nube/PRENDER_TOR.command`. Antes del paso 10.1 todavía no existe `dueno`, así que ahí usa `SERVIDOR=ubuntu@...`.
- Los `.bat` de Windows entran como `ubuntu@` o `dueno@` según lo que hace cada uno, con la dirección de `nube_host`.
- Ónix (grabaciones y archivos por SSH) entra como `ubuntu@<tu nube>`. Para cambiarlo, la variable `ONIX_NUBE_SSH=usuario@host`.

## Paso 9: conecta tu compu con tu nube

1. Abre `https://onix.tu-dominio.com` en tu cel o en tu compu y entra con tu `clave_panel` y el código de tu app autenticadora ([guía 3](3-app-del-cel.md)).
2. En la app, **Ajustes › Tus compus › Agregar compu**. Te da un código de 6 números, que sirve una vez y dura 15 minutos, y el comando ya armado.
3. En tu compu, en Ónix: **Ajustes › Cuenta** (si no está conectada, es lo primero que sale) o **Ajustes › General › Mi nube**. Pon la dirección sin `https://` (`onix.tu-dominio.com`), el código y dale **Conectar con mi nube**. Ónix se reinicia sola.

O con un comando. En Windows:

```powershell
cd C:\dev\onix
.\VINCULAR_COMPU.bat https://onix.tu-dominio.com 123456
```

En la Mac:

```bash
cd ~/dev/onix
bash VINCULAR_COMPU.command https://onix.tu-dominio.com 123456
```

`vincular.py` guarda la dirección y el token de tu nube en `nube_conexion.json` (solo tu usuario lo puede leer), baja los ajustes que no son de una compu (avisos, Pushover, tu nombre, la llave del Pin) y reinicia Ónix. Nada de eso se enseña en pantalla. Tu compu no necesita nada más: habla con tu nube por HTTPS. Para más compus, repite con un código nuevo; en **Ajustes › Tus compus** escoges en qué orden atienden.

## Paso 10: asegúrala

### 10.1 Tu usuario administrador y `onix-admin`

`seguridad_paso1.sh` crea un usuario administrador aparte, `dueno`, que entra con tu misma llave SSH y que Ónix no puede usar. También instala `onix-admin` (lo poquito que el usuario de Ónix sí puede hacer como administrador: reiniciar sus servicios, poner el panel nuevo, el firewall) y `onix-seguridad`. Todavía no le quita nada a nadie.

```bash
cd ~/onix
mkdir -p /tmp/onix-seguridad && chmod 700 /tmp/onix-seguridad
cp nube/onix-admin nube/onix-seguridad nube/seguridad_paso1.sh /tmp/onix-seguridad/
bash /tmp/onix-seguridad/seguridad_paso1.sh
```

Desde Windows hace lo mismo `nube\SEGURIDAD_PASO1.bat` (usa la IP de `nube_host`, paso 8).

Prueba desde tu compu que tu usuario nuevo entra:

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo -n /usr/local/sbin/onix-seguridad estado"
```

### 10.2 El endurecido y el firewall

En la nube:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin endurecer
sudo /usr/local/sbin/onix-admin firewall
```

- `endurecer`: actualizaciones de seguridad automáticas, `fail2ban` para quien adivina claves de SSH y el servicio del panel con lo justo.
- `firewall`: cierra todo lo que entra por internet salvo SSH y el túnel del Pin (UDP 51820). El túnel de Cloudflare sale de tu servidor, así que sigue funcionando. Si no lo confirmas en 10 minutos, se quita solo, por si te quedaste fuera.

Confírmalo desde una conexión **nueva** (abre otra terminal en tu compu):

```bash
cd ~
ssh ubuntu@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-admin firewall-confirmar"
```

Si esa conexión no entra, no confirmes: espera los 10 minutos y se regresa solo. Para ver qué escucha y dónde: `sudo /usr/local/sbin/onix-admin puertos`.

### 10.3 Opcionales que necesitan administrador

Hazlos antes del paso 10.4, porque después el usuario `ubuntu` ya no puede instalar cosas:

- **El túnel del Pin (WireGuard):** `bash ~/onix/nube/instalar_wireguard.sh`. Crea la interfaz `wg-pin` (10.77.0.1, UDP 51820), su llave (que no se imprime) y sus reglas de firewall. Si la IP pública no sale bien: `ONIX_WG_IP=IP-publica-de-tu-nube bash ~/onix/nube/instalar_wireguard.sh`. Recuerda abrir el UDP 51820 en Oracle (paso 3).
- **El Walkie y Mensajes:** `bash ~/onix/nube/instalar_walkie.sh`, que deja el servicio `onix-walkie` escuchando solo en `127.0.0.1`.

### 10.4 Quitarle a Ónix el poder de administrador

Con esto, el usuario `ubuntu` (con el que corre Ónix) ya solo puede usar `onix-admin`. Si no lo confirmas en 15 minutos, se regresa solo.

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-seguridad cerrar 15"
```

Prueba que la app y tus compus siguen funcionando y confírmalo:

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo /usr/local/sbin/onix-seguridad confirmar"
```

Si después necesitas correr un instalador como `ubuntu`, `sudo /usr/local/sbin/onix-seguridad abrir 30` (con `dueno`) regresa los permisos 30 minutos y luego se cierra solo. En Windows están `nube\SEGURIDAD_CERRAR.bat`, `SEGURIDAD_CONFIRMAR.bat` y `SEGURIDAD_ABRIR.bat`.

## Actualizar tu nube

**Desde la nube, con git** (sirve desde cualquier compu):

```bash
cd ~/onix
git pull
.venv/bin/pip install -q --require-hashes -r nube/requirements-nube.lock || .venv/bin/pip install -q -r nube/requirements-nube.txt
sudo /usr/local/sbin/onix-admin panel
sudo /usr/local/sbin/onix-admin reiniciar onix
```

`onix-admin panel` copia la app y el panel nuevos a `/opt/onix-nube` y reinicia el panel. Si en la actualización cambió `nube/onix-admin`, ponlo desde tu compu con `dueno`, nunca copiándolo de la carpeta de la nube (esa carpeta la puede tocar Ónix):

```bash
cd ~/dev/onix
scp nube/onix-admin dueno@IP-publica-de-tu-nube:/tmp/onix-admin.nuevo
ssh dueno@IP-publica-de-tu-nube "bash -n /tmp/onix-admin.nuevo && sudo install -m 0755 -o root -g root /tmp/onix-admin.nuevo /usr/local/sbin/onix-admin; rm -f /tmp/onix-admin.nuevo"
```

**Desde Windows** (empaqueta tu carpeta `onix` sin tus claves ni tu `config.json`, la sube, pone el `onix-admin` nuevo, reinicia y vuelve a poner el firewall; el log de la nube queda en `nube\onix-nube.log`):

```powershell
cd C:\dev\onix
.\nube\SUBIR_A_NUBE.bat
```

Escoge una forma y quédate con ella: si mezclas `git pull` en el servidor con el script que sube un paquete, git se va a quejar de archivos cambiados.

## Revisar que todo jale

En la nube:

```bash
cd ~/onix
sudo /usr/local/sbin/onix-admin estado
systemctl is-active cloudflared
curl -fsS http://127.0.0.1:8780/salud
tail -n 50 ~/onix/onix.log
```

Y desde cualquier lado, `https://onix.tu-dominio.com/salud` tiene que contestar `{"ok": true}`. El panel con lo que mandan tus compus está en `https://onix.tu-dominio.com/panel`, con la misma contraseña y código.

Si algo no jala, revisa la [guía 6](6-problemas.md).

## Opcional: Tailscale

No hace falta para nada: la app, tus compus y el Pin funcionan sin él. Sirve si además quieres una red privada entre tus aparatos. Para instalarlo en la nube, vuelve a correr el instalador con `CON_TAILSCALE=1` (te enseña un enlace para unir el servidor a tu cuenta de Tailscale):

```bash
cd ~
CON_TAILSCALE=1 ZONA_HORARIA=America/Mexico_City bash ~/onix/nube/instalar_servidor.sh
```

Lo que te da, si también lo tienes en tu cel y tus compus:

- Por Tailscale, la app pide solo tu contraseña, sin el código de la app autenticadora.
- `sudo /usr/local/sbin/onix-admin panel` publica además la app dentro de tu red de Tailscale, en `https://onix-nube.TU-RED.ts.net:8443` (en la consola de Tailscale prende **MagicDNS** y **HTTPS Certificates**).
- Puedes dejar SSH solo por Tailscale: `sudo /usr/local/sbin/onix-admin firewall ssh-tailscale` (y confírmalo igual que en el paso 10.2).
- Puedes conectar un Pin con tu compu apagada, abriendo la app en el cel por `http://IP-de-tailscale-de-tu-nube:8780` (la IP sale con `tailscale ip -4` en la nube; [guía 4](4-pin.md#conectar)).
- `CONECTAR_PC_Y_NUBE.bat` (Windows) mantiene las mismas carpetas en tu PC y tu nube (Escritorio, Documentos, `C:\dev` y lo de Ónix) con Syncthing, directo por Tailscale. Las claves no se copian. Se maneja después en la app, en **Ajustes › Tu PC y tu nube**.

## Opcional: Tor (desde la Mac)

Le da a tu nube una dirección `.onion` además de la de siempre, y tu Mac le habla a tu nube por Tor. Solo entra quien tiene una llave: la de tu Mac se hace en tu Mac y a la nube solo viaja la parte pública. Lo que llega por el `.onion` solo pasa con el token de tus compus; nada de entrar con contraseña ni conectar un Pin por ahí.

```bash
cd ~/dev/onix
bash nube/PRENDER_TOR.command
brew install tor
bash TOR_MAC.command prender
```

Para regresar a la ruta normal: `bash TOR_MAC.command apagar`. Para ver cómo está: `bash TOR_MAC.command estado`. Lo que cubre por ahora es el camino de tu Mac a tu nube: el cel, el Pin y Windows siguen por la ruta normal. Los detalles están en [docs/TOR.md](../TOR.md).
