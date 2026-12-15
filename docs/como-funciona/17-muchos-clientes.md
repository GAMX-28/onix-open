*[English](../how-it-works/17-muchos-clientes.md)*

# Muchos clientes en un servidor

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77».*

`nube/clientes.py` (1,192 líneas) convierte un servidor en la nube de GAMZ: una Ónix completa por cliente, cada una aislada de las demás. Se corre con sudo:

```bash
sudo python3 clientes.py preparar --tailscale                 # sin abrir nada a internet
sudo python3 clientes.py preparar --cloudflare --dominio ...  # público sin abrir puertos (Cloudflare Tunnel)
sudo python3 clientes.py preparar --dominio ...               # con Caddy y los puertos 80 y 443 abiertos
sudo python3 clientes.py mudar --dominio onixpin.com          # de Tailscale a Cloudflare, con los que ya hay
sudo python3 clientes.py portal                               # el portal y el secreto de cada cliente
sudo python3 clientes.py alta ana [--con-mi-llave]            # un cliente nuevo
sudo python3 clientes.py lista | actualizar | servir
sudo python3 clientes.py llave ana --prestar | --quitar
sudo python3 clientes.py baja ana [--borrar-datos]
sudo python3 clientes.py solicitudes | comentarios            # lo que llegó de onixpin.com
sudo python3 clientes.py invitar <correo> [--sin-correo]
```

| Modo | Cómo entra el cliente | Qué hace «alta» |
| --- | --- | --- |
| Cloudflare (hoy, `onixpin.com`) | `https://ana.onixpin.com`; el portal en `https://onixpin.com`. El túnel sale del servidor, no abre puertos y el cliente no instala nada. | Agrega su regla a `/etc/cloudflared/config.yml` (`escribir_tunel`), reinicia `cloudflared` y corre `cloudflared tunnel route dns onix ana.onixpin.com` |
| Tailscale (antes) | Compartes el servidor con su cuenta de Tailscale; su app abre en `https://<servidor>.ts.net:9443`. | `tailscale serve --bg --https=<puerto+443> http://127.0.0.1:<puerto>` |
| Caddy | `https://ana.<dominio>` con certificado automático; hay que abrir 80 y 443. | Un archivo en `/etc/caddy/clientes/<slug>.caddy` con `reverse_proxy` y `systemctl reload caddy` |

Los tres existen porque el plan cambió. Tailscale no abría nada, pero cada cliente tenía que instalar Tailscale y aceptar el servidor compartido. Cloudflare Tunnel da lo mismo de «ningún puerto abierto» con una dirección normal de internet. Caddy queda por si algún día se quiere con puertos abiertos. `mudar` hace el cambio con los clientes que ya existen: guarda el nombre de Tailscale en `dominio_tailscale`, cambia `modo` y `dominio`, reescribe `url_publica` y `portal_url` en el `nube.json` de cada cliente, escribe el `config.yml` del túnel, crea los DNS con `--overwrite-dns` y reinicia todo. Pide que antes existan, una vez y a mano, `cloudflared tunnel login` (abre el navegador para escoger el dominio) y `cloudflared tunnel create onix`.

## Qué hace «alta»

1. Valida el slug (`^[a-z][a-z0-9-]{1,20}[a-z0-9]$`: 3 a 22, minúsculas, sin acentos) y busca el primer puerto libre desde 9000 **de 10 en 10**. Usa cuatro: app (+0), puente (+1), grabaciones (+2), navegador (+3); los otros seis quedan de reserva.

2. Crea el usuario `onix-<slug>` con `/usr/sbin/nologin` y su casa en 700: uno no puede leer lo del otro.

3. Copia el código de `/opt/onix/codigo` con `rsync -a --delete` sin nada de nadie (`NO_COPIAR`: `config.json`, `contactos.json`, `nube_conexion.json`, `nube/nube.json`, `puertos.env`, `secretos.env`, bases, logs, memorias, pláticas, llaves, `nube/subidas`, `nube/descargas`, `nube/ajustes_cel.json`...).

4. Le hace su `nube/nube.json` con claves al azar (token de 24 bytes, clave del panel de 9, widget y MCP de 18), `url_publica`, `portal_secreto` de 32, `portal_url` y `slug`; su `nube_conexion.json` apuntando a su propio servidor en 127.0.0.1; y un `config.json` desde `config.defaults.json` con la bienvenida pendiente y el puente en su puerto +1.

5. `puertos.env`: `ONIX_NUBE=1`, los cuatro puertos, `ONIX_HOST=127.0.0.1`, `ONIX_PUENTE_HOST=127.0.0.1`, una `ONIX_BIBLIOTECA_LLAVE` propia y `ONIX_DESCARGAS` compartido.

6. `secretos.env` (`poner_secretos`): siempre `GROQ_API_KEY` de GAMZ (transcribir) y `HF_TOKEN` (los modelos que separan quién habla, solo lectura), si existen; `ANTHROPIC_API_KEY` de GAMZ **solo** con `--con-mi-llave`. Si no, piensa con el Claude del cliente (su token o su API key, puesta en la app).

7. Lo publica según el modo (en Cloudflare primero lo anota en `clientes.json`, porque `escribir_tunel` arma las reglas desde ahí) y prende `onix-servidor@<slug>` y `onix-asistente@<slug>` (`enable --now`).

8. Lo anota en `clientes.json` (puerto, host, fecha, `llave_gamz`, `portal_secreto`). Si lo creó el portal (`--portal`) no imprime clave: entra con su cuenta. Si no, imprime su dirección y clave una sola vez.

> Ojo con el costo: con `prestar_llave` en verdadero (el valor por defecto de `invitados.json`) el portal crea las Ónix con `--con-mi-llave` (`crear_onix`), así que **cada invitado que se registra piensa con la llave de Claude de GAMZ** hasta que alguien corra `clientes.py llave <slug> --quitar` o el cliente ponga la suya. La invitación es lo que acota ese gasto mientras no haya cobro ni cuotas.

Las unidades `onix-servidor@.service` y `onix-asistente@.service` son plantillas de systemd (`%i` es el slug). Corren como `onix-%i` con `NoNewPrivileges=yes`, `ProtectSystem=strict` (todo el disco de solo lectura), `ReadWritePaths=/home/onix-%i` y `PrivateTmp=yes`, y leen `puertos.env` y `secretos.env` con `EnvironmentFile`. El asistente arranca después de su servidor. Todos usan el mismo `/opt/onix/venv`: un solo `pip install` para todos.

**actualizar** instala `requirements-nube.txt`, y por cada cliente copia el código (sin tocar sus datos), vuelve a escribir sus secretos (la llave de GAMZ solo si se la prestaste) y reinicia sus dos servicios, uno por uno con 2 s entre cada uno para no tumbar el servidor. Al final republica con `servir` y reinicia el portal. **baja** apaga los servicios y quita la publicación; con `--borrar-datos` pide escribir el slug y corre `userdel --remove`. Sin esa bandera sus datos se quedan en su casa.

Desde la Mac se sube con `nube/SUBIR_A_CLIENTES.command`: `git ls-files -co --exclude-standard` (lo que Git conoce más lo nuevo que no está ignorado, sin preguntar a GitHub), quita por regex `config.json`, `contactos.json`, `nube_conexion.json`, `nube/nube.json`, `*.key` y `*.env`, y se queda solo con lo que todavía existe en disco (la prueba `-e "$f"` de bash, archivo por archivo): Git sigue listando un archivo borrado mientras el borrado no se confirma, y con un archivo así el `tar` fallaba. Lo empaca con `COPYFILE_DISABLE=1` y `--no-xattrs --no-mac-metadata` (sin la basura `._*` de macOS), lo sube por `scp` y en el servidor lo desempaca en `/opt/onix/codigo` y corre `actualizar`.
