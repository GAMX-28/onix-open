# HTTPS para el .onion de tu nube (HARICA «SSL DV Onion»)

**Estado al 3 de diciembre de 2026:** el certificado de HARICA ya se emitió y se instaló en el servidor (pasos 1 a 3
hechos). **Vence el 20 de junio de 2027: hay que renovarlo hacia el 30 de mayo de 2027** (paso 7). Falta el paso 4,
servir HTTPS en el .onion (Caddy en 127.0.0.1:8783 y los permisos de `/etc/onix`), y de ahí en adelante: el panel
con el origen nuevo (paso 5) y la prueba en un iPhone (paso 6).

Lo de abajo es la guía como se escribió el 2 de diciembre, antes de correrla. Cada punto lleva una marca:

- **[Verificado]**: está en la fuente citada o se probó en un sandbox Linux (Ubuntu 24.04).
- **[Inferido]**: sale de las fuentes o del código, pero nadie lo ha probado.
- **[Sin probar en equipo]**: falta probarlo en tu servidor o en un iPhone.

Las marcas son del 2 de diciembre, cuando nada de esto se había corrido contra tu servidor (los pasos 1 a 3 ya se corrieron el 3; sus marcas no se han actualizado una por una). `CSR_ONION.command` se probó completo en un sandbox, con un .onion falso, un `ssh` falso y una CA de prueba: preparar, generar el CSR con nonce, instalar, volver a correr, `estado`, `limpiar` y los errores (nonce malo, llave de otro tipo, certificado de otra llave, archivo sin intermedio, archivo con llave privada).

El script vive en el repo: `nube/CSR_ONION.command` (los CSR que baja quedan en `nube/csr_onion/`, que git ignora).

---

## Antes de pagar

- **Para qué sirve.** Safari no trata `http://….onion` como contexto seguro, así que sin certificado no hay service worker, Web Push, passkeys ni cookies `Secure`. Con un certificado público, Safari debería tratarlo como cualquier sitio https. [Inferido, de la investigación anterior; que todo jale en el iPhone: Sin probar en equipo]
- **Quién lo emite.** Para .onion solo emiten HARICA (DV) y DigiCert (EV). ACME para .onion ya es el RFC 9799, pero según Tor ninguna CA lo usa todavía (dato de octubre de 2025). [Verificado: Tor Project, página de certificados]
- **Producto.** «SSL DV Onion»: un .onion v3, con hasta 10 subdominios. [Verificado: guía DV de HARICA]
- **Métodos para onion.** HARICA ofrece dos: «Onion CSR» (para DV Onion y Wildcard Onion) y «Agreed-Upon Change to Website» (solo DV Onion). Correo y DNS TXT no aplican. [Verificado: guía DV de HARICA]
- **Por qué Onion CSR.** Tu servicio usa `authorized_clients`: sin llave nadie puede ni leer el descriptor. HARICA no podría bajar un archivo de tu sitio. Con Onion CSR no hace falta que se conecte [Inferido, por cómo funciona el método], y las BR excluyen los nombres onion de la revisión CAA [Verificado: BR 2.3.1, 4.2.2.1].
- **Precio.** La guía de onion no lo dice. La página de certificados de servidor dice «Starting from €36 / year» para toda la categoría. El «4.5€ per year» del anuncio de 2021 era una promoción que acabó en agosto de 2021. El precio real lo ves al pagar, después de validar. [Verificado]
- **Tiempo de emisión.** HARICA no lo publica. [Verificado: no viene en sus páginas] Un DV suele salir rápido después de validar. [Inferido]
- **Vigencia.** Desde el 15 de marzo de 2026, el máximo son 200 días. Desde el 15 de marzo de 2027, 100 días. Si compras varios años, HARICA te va dando certificados nuevos sin costo extra. [Verificado: BR 2.3.1, 1.2.2 y 4.2.1; guía de HARICA] Cada certificado nuevo seguramente pide validar otra vez con un nonce nuevo, porque el reuso de la validación tiene el mismo tope. [Inferido]
- **Tu .onion se vuelve público.** Apple exige que todo certificado TLS público traiga SCT de registros de Certificate Transparency. Sin eso, Safari corta la conexión. [Verificado: política CT de Apple] Por eso tu .onion va a quedar listado para siempre en los buscadores de CT, como crt.sh. [Inferido] Con `authorized_clients` nadie sin llave puede abrirlo, así que el daño es poco, pero la dirección deja de ser secreta. No le quites la autorización de clientes al servicio.
- **HARICA sabe quién lo pidió.** Tus datos de CertManager tienen que coincidir «letter-by-letter» con una identificación oficial. [Verificado: guía DV] En tu caso, ponlos tal cual vienen en tu pasaporte.
- **OCSP.** Si el certificado trae una URL de OCSP y el servidor HTTPS hace «stapling», tu servidor le pregunta a HARICA por ese certificado desde su IP real, por HTTP sin cifrar. Eso liga la IP de Oracle con tu .onion. [Inferido] La configuración del paso 4 lo apaga, y `instalar` te avisa si el certificado trae OCSP.

## La herramienta oficial (la usa el script)

[Verificado: código leído en el commit `353861e` del 19 de marzo de 2024 y probado en sandbox con una llave en el formato de Tor]

- Repo: `github.com/HARICA-official/onion-csr`. Licencia GPL-3.0-or-later, en Ruby.
- Requisitos según el README: Ruby (`ruby`, `ruby-dev`), la gema `ffi` y `gcc` (`build-essential`). Compila `libed25519.so` desde el submódulo `orlp/ed25519` (commit `7fa6712`).
- Uso: `./onion-csr.rb -n NONCE [-d HS_DIR]`. `-d` vale `/var/lib/tor/hidden_service` si no lo pones. El ejemplo del README: `sudo -u debian-tor ./onion-csr.rb -n 736F…6365 -d /var/lib/tor/other_hidden_service`.
- Lee `hostname`, `hs_ed25519_secret_key` y `hs_ed25519_public_key`, brinca los 32 bytes de encabezado (`== ed25519v1-secret: type0 ==`) y firma con los 64 bytes de la llave expandida tal como la guarda Tor. No necesita la semilla. El `ed25519_sign` de orlp usa justo esa forma: el escalar en los primeros 32 bytes y el prefijo en los otros 32.
- El nonce va en hex. Su ejemplo, `4841524943413C336F6E696F6E73`, es «HARICA<3onions». Si le pasas algo que no es hex no se queja y arma bytes equivocados (`pack('H*')`). Por eso el script valida el nonce.
- Saca un CSR en PEM. Trae el sujeto vacío, la llave pública ed25519 del .onion, el atributo `caSigningNonce` (2.23.140.41) con tu nonce, el `applicantSigningNonce` (2.23.140.42) con 10 bytes al azar y el SAN `DNS:<tu .onion>`. Va firmado con ed25519. OpenSSL 3 verifica esa firma bien.
- Carga `./ed25519.rb` y `./libed25519.so` desde la carpeta actual, así que hay que correrla parado en su carpeta. El script usa `env -C`.
- El nonce de la CA vale máximo 30 días desde que se crea. [Verificado: BR, apéndice B]

**Lo que el script hace distinto del README:**

- Usa `ruby-ffi` de apt en vez de `gem install ffi`. Es un paquete firmado de Ubuntu y no hay que compilar la gema. En 24.04 es la versión 1.16.3. [Verificado: apt]
- Fija el repo y el submódulo a esos commits y revisa el sha256 de los dos `.rb`, que son los que tocan la llave.
- Baja y compila todo como tu usuario en una carpeta temporal que se borra al terminar. Solo la firma corre como `debian-tor`, con `runuser`.
- `limpiar` quita `ruby`, `ruby-ffi`, `gcc` y `libc6-dev`, solo si los instaló el script.

## Paso 1: pedir el certificado y mandar tu CSR

Orden según la guía de HARICA [Verificado; los nombres exactos de los botones no]:

1. En CertManager, ve a *Server Certificates*, luego *Start here*. Agrega tu .onion, elige *SSL DV Onion* y la vigencia.
2. En *Submit request*, elige mandar tu propio CSR. No uses el que genera el navegador: ese te deja la llave en un archivo protegido con contraseña en tu Mac, fuera del servidor.

Corre esto. Prepara el servidor, crea la llave TLS y te enseña el CSR 1:

```bash
cd ~/dev/onix
chmod +x CSR_ONION.command
bash nube/CSR_ONION.command
```

Pega en HARICA el bloque «1) CSR del certificado» (también queda en `csr/onion-tls.csr`). La llave se queda en `/etc/onix/onion-tls/onion-tls.key`, con dueño `root:ubuntu` y permisos `0640` (no puede ser `0600` si el usuario `ubuntu` la tiene que leer). Si al final te pregunta por el nonce, dale Enter: todavía no lo tienes.

## Paso 2: validar con «Onion CSR»

En *Validate domain* elige «Onion CSR». La guía solo dice «Create a validation "Onion CSR" for the selected onion address and submit it». No dice dónde aparece el nonce ni en qué formato. [Verificado] Lo normal es que salga en esa misma pantalla. [Inferido]

```bash
cd ~/dev/onix
bash nube/CSR_ONION.command PEGA_AQUI_EL_NONCE
```

Pega en HARICA el bloque «2) CSR de validación». Ya queda copiado en tu portapapeles y en `csr/onion-validacion.csr`.

- Antes de enseñarte el CSR, el script revisa la firma ed25519, que traiga la llave pública de tu .onion, el nombre exacto y tu nonce byte por byte.
- Acepta el nonce con espacios, con `:` o con `0x` al inicio. Si no es hex con un número par de caracteres, se niega. No lo conviertas a mano: pregúntale a HARICA.
- Haz la validación en cuanto te den el nonce: las BR le dan máximo 30 días de vida. [Verificado: BR]

## Paso 3: pagar, bajar e instalar el certificado

Después de validar: *Continue to get your certificate*, revisas los datos, facturación, pagas y lo bajas «in different formats». [Verificado: guía] Baja el formato que traiga la cadena completa, probablemente «PEM bundle» o PKCS#7. [Inferido: la guía no nombra los formatos]

```bash
cd ~/dev/onix
bash nube/CSR_ONION.command instalar ~/Downloads/EL_ARCHIVO_DE_HARICA
```

Lo que hace `instalar`:

- Acepta PEM, PKCS#7 (`.p7b`, en PEM o DER) o un `.cer` en DER. Se niega si el archivo trae una llave privada.
- Busca el certificado que corresponde a tu llave TLS y arma la cadena con los intermedios, sin las raíces autofirmadas. Si viene un certificado cruzado, lo deja.
- Verifica la cadena contra las raíces del sistema con `-purpose sslserver` y el nombre exacto de tu .onion.
- Lo instala de forma atómica en `/etc/onix/onion-tls/onion-tls.fullchain.pem` (más `.crt` y `.chain.pem`) y respalda el anterior.
- Te avisa si el certificado trae OCSP. Si existe `onix-onion-tls.service`, lo reinicia.

Las raíces de HARICA para TLS (HARICA TLS ECC Root CA 2021 y HARICA TLS RSA Root CA 2021) vienen en iOS 26. [Verificado: lista de raíces de Apple para iOS 26]

## Paso 4: servir HTTPS en el .onion

```
iPhone (Orbot, VPN) -> red Tor -> tu servidor: tor -> 127.0.0.1:8783 (TLS) -> 127.0.0.1:8780 (panel)
```

El puerto 80 del .onion sigue yendo directo al panel: lo usan la Mac y la PC por SOCKS. El iPhone entra por el 443. Antes de elegir puerto, revisa que el `8783` esté libre con `sudo ss -ltnp | grep 8783`. El 8443 ya lo usa `tailscale serve`.

### Las tres opciones

| | A: dentro del panel (Python `ssl`) | **B: Caddy aparte (la recomendada)** | C: stunnel |
|---|---|---|---|
| Qué instala | Nada | `caddy` por apt (24.04 trae la 2.6.2) [Verificado] | `stunnel4` por apt (5.72 en 24.04) [Verificado] |
| HTTP/2 hacia el iPhone | No. Además, el panel responde HTTP/1.0 (no define `protocol_version`), así que cada petición abre una conexión TLS nueva sobre Tor [Inferido del código] | Sí: una sola conexión multiplexada [Verificado en sandbox: ALPN `h2`] | No |
| ¿El panel sabe que es https? | Hay que forzar `X-Forwarded-Proto: https` en el código (el fragmento de abajo está probado) | Sí: Caddy manda `X-Forwarded-Proto: https`, deja el `Host` igual y descarta los `X-Forwarded-*` que mande el cliente [Verificado: docs y sandbox] | No: el panel lo ve como http, sin cookie `__Host-` ni enlaces https, a menos que cambies código |
| OCSP desde tu IP | No hace stapling [Inferido] | Se apaga con `ocsp_stapling off` [Verificado: docs] | Desde la 5.71 «OCSP stapling is always available in the server mode» [Verificado: NEWS]. Probablemente consulta a HARICA desde tu IP [Inferido] |
| Llave | La lee el panel (`ubuntu`) | Caddy corre como `ubuntu`, con la misma llave y los mismos permisos | Corre con su usuario o como root: hay que darle acceso |
| Renovar | Reiniciar el panel | `instalar` reinicia `onix-onion-tls` solo | Reiniciar a mano |
| Contras | TLS dentro del proceso del panel; `http.server` es muy básico | Un servicio más que actualizar; la 2.6.2 de Ubuntu es de 2022 (con parches de Ubuntu) | Lo de arriba |

**Recomendación: B.** Por Tor cada viaje de ida y vuelta cuesta caro, y HTTP/2 con una sola conexión TLS ahorra muchos. Además, el panel no se toca para el TLS. A sirve para una prueba rápida sin instalar nada. C no se recomienda.

### B paso a paso (Caddy dedicado, solo en 127.0.0.1)

Va aparte del `caddy.service` del paquete. Ese, recién instalado, sirve `:80` a todo el mundo con la página de bienvenida [Verificado: Caddyfile por defecto de Ubuntu 24.04], así que el bloque lo apaga si no lo usan los clientes. Si `apt-cache policy caddy` no da candidato (22.04), instala Caddy con su repo oficial (caddyserver.com/docs/install) y sigue igual. [Inferido]

Esta configuración se probó en sandbox con Caddy 2.6.2 como usuario `ubuntu` [Verificado]: el certificado verifica, sale ALPN `h2`, el panel recibe `X-Forwarded-Proto: https`, `Host` = tu .onion, y el `X-Forwarded-For` falso se reemplaza por `127.0.0.1`. La unidad de systemd y su endurecimiento no se probaron (el sandbox no tiene systemd). [Sin probar en equipo]

```bash
cd ~/dev/onix
ssh alex@100.64.0.10 'bash -s' <<'EOF'
set -euo pipefail
ONION=$(sudo cat /var/lib/tor/onix/hostname)
sudo test -s /etc/onix/onion-tls/onion-tls.fullchain.pem || { echo "Primero instala el certificado (paso 3)"; exit 1; }
command -v caddy >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq caddy </dev/null
if ! sudo grep -qs 'clientes' /etc/caddy/Caddyfile; then sudo systemctl disable --now caddy 2>/dev/null || true; fi
sudo tee /etc/onix/onion-tls/Caddyfile >/dev/null <<CADDY
# HTTPS del .onion de Ónix (PLAN.md, opción B). Lo levanta onix-onion-tls.service como ubuntu.
{
	admin off
	auto_https off
	ocsp_stapling off
	servers {
		protocols h1 h2
	}
}

https://$ONION:8783 {
	bind 127.0.0.1
	tls /etc/onix/onion-tls/onion-tls.fullchain.pem /etc/onix/onion-tls/onion-tls.key
	reverse_proxy 127.0.0.1:8780
}
CADDY
sudo chown root:ubuntu /etc/onix/onion-tls/Caddyfile
sudo chmod 0640 /etc/onix/onion-tls/Caddyfile
sudo tee /etc/systemd/system/onix-onion-tls.service >/dev/null <<'UNIDAD'
[Unit]
Description=HTTPS del .onion de Onix (Caddy en 127.0.0.1:8783)
After=network.target

[Service]
User=ubuntu
Group=ubuntu
StateDirectory=onix-onion-tls
Environment=HOME=/var/lib/onix-onion-tls XDG_DATA_HOME=/var/lib/onix-onion-tls XDG_CONFIG_HOME=/var/lib/onix-onion-tls
ExecStart=/usr/bin/caddy run --config /etc/onix/onion-tls/Caddyfile --adapter caddyfile
Restart=on-failure
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX

[Install]
WantedBy=multi-user.target
UNIDAD
sudo caddy validate --config /etc/onix/onion-tls/Caddyfile --adapter caddyfile >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable onix-onion-tls
sudo systemctl restart onix-onion-tls
sudo systemctl --no-pager status onix-onion-tls | head -5
EOF
```

- `protocols h1 h2` evita que Caddy abra UDP para HTTP/3, que por Orbot no pasa de todos modos.
- `admin off` evita otro puerto local. Por eso los cambios se aplican con `restart`, no con `reload`.

### Que Tor mande el 443 a Caddy

Agrega `HiddenServicePort 443 127.0.0.1:8783` justo debajo del `HiddenServiceDir` de `onix`. Las líneas `HiddenServicePort` tienen que ir después de su `HiddenServiceDir`. [Verificado en sandbox: el `sed` deja el orden bien] El bloque respalda el `torrc`, no repite la línea si ya está y verifica la configuración antes de reiniciar.

```bash
cd ~/dev/onix
ssh alex@100.64.0.10 'bash -s' <<'EOF'
set -euo pipefail
if ! sudo grep -q '^HiddenServicePort 443 ' /etc/tor/torrc; then
  sudo cp -p /etc/tor/torrc "/etc/tor/torrc.antes-https-$(date +%Y%m%d%H%M%S)"
  sudo sed -i '\#^HiddenServiceDir /var/lib/tor/onix/$#a HiddenServicePort 443 127.0.0.1:8783' /etc/tor/torrc
fi
sudo grep -n -A3 '^HiddenServiceDir /var/lib/tor/onix/' /etc/tor/torrc
sudo tor --verify-config -f /etc/tor/torrc >/dev/null
sudo systemctl restart tor
EOF
```

### Probar en el servidor, sin Tor

`curl` se niega a resolver `.onion` aunque le pongas `--resolve` («Not resolving .onion address (RFC 7686)»). [Verificado en sandbox, curl 8.5] Por eso la prueba va con `openssl s_client`. Si todo está bien, sale `{"ok": true}` de `/salud` y no hay error de verificación.

```bash
cd ~/dev/onix
ssh alex@100.64.0.10 'bash -s' <<'EOF'
ONION=$(sudo cat /var/lib/tor/onix/hostname)
printf 'GET /salud HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n' "$ONION" \
  | openssl s_client -quiet -connect 127.0.0.1:8783 -servername "$ONION" -verify_hostname "$ONION" \
      -verify_return_error -CAfile /etc/ssl/certs/ca-certificates.crt 2>&1 | tail -3
EOF
```

### A (alternativa sin instalar nada): HTTPS dentro de `nube/servidor.py`

Probado en sandbox con un manejador de prueba [Verificado]: el certificado verifica, `X-Forwarded-Proto` queda en `https` aunque el cliente mande otra cosa, se borran los `X-Forwarded-For` falsos y un cliente que abre la conexión y nunca hace el handshake no frena a los demás. No se probó dentro de tu `servidor.py` real. [Sin probar en equipo] Va junto a `_ServidorLimitado`, y la llamada `_https_onion()` va en `main()` antes de `srv.serve_forever()`:

```python
import ssl

ONION_CERT = "/etc/onix/onion-tls/onion-tls.fullchain.pem"
ONION_LLAVE = "/etc/onix/onion-tls/onion-tls.key"


class _ServidorTLS(_ServidorLimitado):
    """El mismo panel con HTTPS, solo para el .onion (Tor manda aquí el 443). El handshake va en el hilo de cada
    conexión, no en el que acepta: un cliente colgado no frena a los demás."""
    def __init__(self, direccion, manejador, certificado, llave, **k):
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        self.ctx.set_alpn_protocols(["http/1.1"])
        self.ctx.load_cert_chain(certificado, llave)
        super().__init__(direccion, manejador, **k)

    def get_request(self):
        s, a = self.socket.accept()
        return self.ctx.wrap_socket(s, server_side=True, do_handshake_on_connect=False), a

    def finish_request(self, request, client_address):
        request.settimeout(20)
        try:
            request.do_handshake()
        except (OSError, ValueError):
            return
        super().finish_request(request, client_address)


class ManejadorOnion(Manejador):
    def parse_request(self):
        ok = super().parse_request()
        if ok:   # por aquí todo es https; lo que mande el cliente en estos encabezados no vale
            for h in ("X-Forwarded-Proto", "X-Forwarded-For", "X-Forwarded-Host", "Tailscale-Funnel-Request",
                      "CF-Connecting-IP"):
                del self.headers[h]
            self.headers["X-Forwarded-Proto"] = "https"
        return ok


def _https_onion():
    if not (os.path.exists(ONION_CERT) and os.access(ONION_LLAVE, os.R_OK)):
        return None
    srv = _ServidorTLS(("127.0.0.1", 8783), ManejadorOnion, ONION_CERT, ONION_LLAVE, maximo=100)
    threading.Thread(target=srv.serve_forever, daemon=True, name="https-onion").start()
    log.info("HTTPS del .onion en 127.0.0.1:8783")
    return srv
```

Con A, la línea de Tor (`HiddenServicePort 443 127.0.0.1:8783`) y la prueba con `openssl s_client` quedan igual, y para renovar hay que reiniciar el panel. Para mejorar la velocidad por Tor convendría que el panel hable HTTP/1.1 con keep-alive, pero eso es otro cambio que hay que probar aparte. [Inferido]

## Paso 5: lo que cambia en el panel con el origen nuevo

`https://<tu .onion>` es otro origen para Safari, igual que lo son el de Cloudflare y el de Tailscale. Lo que sigue sale de leer `nube/servidor.py` en la copia del 1 de diciembre (5.86). [Inferido del código, salvo donde se indica]

1. **`url_publica()` puede mandarte fuera del onion.** Si `nube.json` trae `url_publica` (la dirección de onixpin.com), la regresa para cualquier origen. Los enlaces que arma con ella (descargas, instalar, códigos, y seguramente la URL de las notificaciones) apuntarían a Cloudflare desde la app del .onion. Al tocarlos sales de Tor y ligas las dos identidades. El arreglo: si el `Host` termina en `.onion`, regresar `https://` + `Host`.
2. **HTTPS y cookies.** El panel detecta https por `X-Forwarded-Proto: https`. Con B llega solo [Verificado en sandbox]; con A lo pone el fragmento de arriba. Así usa la cookie `__Host-onix_panel` con `Secure`. Las cookies son por origen: en la app del .onion vuelves a iniciar sesión. En iOS, la web app de la pantalla de inicio tiene su propio almacenamiento, aparte de Safari, así que el login hay que hacerlo ya dentro de la app instalada. [Inferido]
3. **Revisión de origen.** `_misma_pagina()` compara `Origin` con `Host`, y eso funciona porque Caddy deja el `Host` igual. [Verificado: docs de Caddy y sandbox]
4. **Freno de contraseñas por IP.** Todo lo que entra por Tor llega como `127.0.0.1` (Caddy pone `X-Forwarded-For: 127.0.0.1`), así que todos los usuarios del .onion comparten el mismo contador de intentos fallidos. Solo pueden llegar quienes tienen llave de cliente, así que el riesgo es bajo.
5. **Entrar.** El panel revisa correo y contraseña con el portal desde el servidor, y eso no sale del onion. Evita cualquier flujo que mande al navegador a onixpin.com: entrar con Google o Apple, o enlaces en correos. Usa contraseña con código por correo, o passkey (abajo).
6. **Passkeys.** El RP ID tiene que ser tu .onion. `onion` está en la sección ICANN de la Public Suffix List, así que `<56 letras>.onion` cuenta como dominio registrable y debería ser un RP ID válido. [Verificado: PSL; que WebKit lo acepte: Sin probar en equipo] Las passkeys de onixpin.com no sirven ahí. La lógica de passkeys vive en el portal y espera orígenes de onixpin.com, así que hay que aceptar `https://<onion>` con su propio RP ID y registrar una passkey nueva. No uses «Related Origin Requests» (`/.well-known/webauthn` en onixpin.com con el .onion en la lista): ligaría en público las dos direcciones.
7. **Manifest, service worker y CSP.** Si el manifest o la CSP traen el dominio de Cloudflare escrito completo, cámbialo por rutas relativas (`/`) o `'self'`.
8. **Walkie y WebSocket.** `wss://<onion>/…` pasa por Caddy sin configurar nada más [Verificado: docs de Caddy]. Por Orbot solo pasa TCP, así que nada de WebRTC.

### Web Push desde el .onion

- En iOS, el push web funciona desde la 16.4, solo en web apps agregadas a la pantalla de inicio, con Push API, Notifications y service worker. El servidor tiene que poder hablar con `*.push.apple.com`. [Verificado en la investigación anterior: blog de WebKit]
- La suscripción es por origen: la app del .onion se suscribe de nuevo. Las llaves VAPID del servidor no cambian. [Inferido]
- El aviso llega por APNs, no por Tor. Tu servidor manda el POST a Apple desde su IP real. Si Apple sabe de qué origen es cada suscripción (y seguramente sí), puede ligar «el .onion X lo sirve la IP Y». [Inferido] Para cortar eso, manda los pushes por el SOCKS de Tor. Que Apple acepte pushes desde salidas de Tor: [Sin probar en equipo]
- El texto del aviso, sin contenido («Tienes algo nuevo en Ónix»), y la URL al tocarlo, la del .onion (ver el punto 1).
- Ninguna fuente confirma que el push de iOS funcione desde un origen `https://*.onion`. [Sin probar en equipo] Es la prueba más importante del paso 6.

## Paso 6: el iPhone

1. **Orbot** (App Store). La versión actual es la 1.14.2, con Tor 0.4.9.17. [Verificado en la investigación anterior: CHANGELOG] En modo VPN manda el DNS al DNSPort de Tor con `AutomapHostsOnResolve` y el TCP al SOCKS, así que Safari y las web apps deberían poder abrir el .onion. Rechaza todo lo que no sea TCP y vive con un tope de 50 MiB de memoria. [Verificado en el código de Orbot por la investigación anterior; Sin probar en equipo]
2. **Llave de cliente para el iPhone.** Tu servicio pide llave. Orbot acepta llaves v3 escaneando un QR con una URL `http://<onion>/?key=<llave>`: toma la llave del parámetro `key` o de la contraseña de la URL. [Verificado: `Orbot/AuthViewController.swift`, orbot-apple commit `51e65b6`] El bloque de abajo hace lo mismo que `PRENDER_TOR.command` sin tocar la llave de la Mac: crea la llave en el servidor con el venv de Ónix, deja la pública en `authorized_clients/iphone.auth`, reinicia tor y te enseña el QR. La llave privada solo viaja por SSH y queda en el QR. Necesitas `brew install qrencode` una vez. [Sin probar en equipo]

```bash
cd ~/dev/onix
salida=$(ssh alex@100.64.0.10 'bash -s' <<'EOF'
set -e
claves=$(/home/ubuntu/onix/.venv/bin/python - <<'PY'
import base64
from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
k = X25519PrivateKey.generate()
b32 = lambda x: base64.b32encode(x).decode().rstrip("=")
print(b32(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)),
      b32(k.private_bytes(S.Encoding.Raw, S.PrivateFormat.Raw, S.NoEncryption())))
PY
)
printf 'descriptor:x25519:%s\n' "${claves% *}" | sudo tee /var/lib/tor/onix/authorized_clients/iphone.auth >/dev/null
sudo chown debian-tor:debian-tor /var/lib/tor/onix/authorized_clients/iphone.auth
sudo chmod 600 /var/lib/tor/onix/authorized_clients/iphone.auth
sudo systemctl restart tor
echo "$(sudo cat /var/lib/tor/onix/hostname) ${claves#* }"
EOF
)
qrencode -t ansiutf8 "http://${salida% *}/?key=${salida#* }"
unset salida
```

   En Orbot, abre la sección de autenticación de servicios onion, toca agregar y escanea el QR. También puedes escribir a mano la dirección y la llave. Después borra la pantalla (`clear`): ese QR es una llave.
3. **Safari.** Con la VPN de Orbot prendida, abre `https://<tu .onion>/` con la dirección completa y el `https://`. Tiene que cargar con candado y sin aviso.
4. **Revisa los permisos con el Inspector Web.** En el iPhone: Ajustes > Apps > Safari > Avanzado > Inspector web. En la Mac: Safari > Desarrollo > tu iPhone > la página. En la consola:
   ```js
   [isSecureContext, 'serviceWorker' in navigator, 'PushManager' in window, typeof PublicKeyCredential]
   ```
   Lo esperado: `[true, true, true, "function"]`. Con `http://` saldría `false` en el primero.
5. **Instálala.** Compartir > Agregar a inicio. Ábrela desde el ícono, inicia sesión, prende las notificaciones, mándate un push de prueba y toca el aviso: tiene que abrir el .onion, no onixpin.com. Registra una passkey y prueba entrar con Face ID.
6. **Si el .onion no abre en Safari con Orbot.** Pruébalo en Onion Browser (usa Orbot o su propio Tor) para saber si la falla es de Safari o de la VPN, o del servicio. Revisa en Orbot que la llave esté bien. [Inferido]

Para probar desde la Mac antes del iPhone, con el tor de Ónix prendido (`bash TOR_MAC.command prender`, SOCKS en `127.0.0.1:9057`): `curl --socks5-hostname 127.0.0.1:9057 https://<tu .onion>/salud`. Por SOCKS `curl` sí acepta .onion. [Inferido; si curl de macOS no conoce la raíz de HARICA, el error lo va a decir]

## Paso 7: renovar

- **El de ahora vence el 20 de junio de 2027.** Renovarlo hacia el 30 de mayo de 2027, tres semanas antes.
- Renueva cada 200 días o menos. Desde el 15 de marzo de 2027, cada 100 días o menos. [Verificado: BR] `bash nube/CSR_ONION.command estado` avisa cuando faltan menos de 3 semanas.
- Cada vuelta: pides el certificado en HARICA (o el siguiente de tu plan de varios años), corres `bash nube/CSR_ONION.command` y `bash nube/CSR_ONION.command <NONCE>`, y al final `bash nube/CSR_ONION.command instalar <archivo>`. Con B, Caddy se reinicia solo.
- La llave TLS se reusa en cada renovación. Para cambiarla, en el servidor muévela a un lado (`sudo mv /etc/onix/onion-tls/onion-tls.key /etc/onix/onion-tls/onion-tls.key.vieja`) y vuelve a correr el script: crea una nueva y un CSR nuevo, que tendrás que mandar a HARICA.

## Pendientes y riesgos

- **Primera prueba en un iPhone real:** que Safari con Orbot abra el `https://…onion`, y que funcionen el push, el service worker, el micrófono y la passkey.
- **Servir HTTPS en el .onion (paso 4):** el certificado ya está instalado, pero el .onion todavía no contesta por https.
- **En HARICA:** dónde y en qué formato sale el nonce, cuánto cuesta el SSL DV Onion y en qué formatos se baja el certificado (ya se hizo el 3 de diciembre: falta anotar aquí cómo salió).
- **Cambios del panel del paso 5:** `url_publica`, passkeys con RP ID del .onion y la URL de las notificaciones.
- **Datos que se vuelven públicos o quedan registrados:** el .onion en Certificate Transparency y tu nombre en HARICA.
- **Push:** Apple puede ligar el .onion con la IP del servidor si los pushes no salen por Tor.
- **Versión de Ubuntu del servidor:** si es 22.04, Caddy no viene en apt y va con su repo oficial. [Inferido]

## Fuentes

- HARICA, herramienta oficial: https://github.com/HARICA-official/onion-csr (README, `onion-csr.rb`, `ed25519.rb`, `Dockerfile`; commit 353861e)
- HARICA, guía DV (tipos, métodos para onion, pasos): https://www.harica.gr/en/guides/domain-validated-dv-ssl-tls-certificate-request
- HARICA, anuncio de 2021 de los certificados onion: https://www.harica.gr/en/posts/post-3209 y https://news.harica.gr/tags/onion/
- HARICA, certificados de servidor («Starting from €36 / year»): https://www.harica.gr/en/server-certificates
- CA/Browser Forum, Baseline Requirements 2.3.1 (4-oct-2026; apéndice B, 4.2.1, 4.2.2.1, 1.2.2): https://cabforum.org/working-groups/server/baseline-requirements/requirements/
- Tor Project, certificados para onion: https://onionservices.torproject.org/apps/base/certificates/ y https://onionservices.torproject.org/apps/web/onionspray/guides/certificates/
- Apple, política de Certificate Transparency: https://support.apple.com/en-us/103214
- Apple, raíces en iOS 26: https://support.apple.com/en-eg/126047
- Public Suffix List (`onion`, sección ICANN): https://github.com/publicsuffix/list
- Caddy, opciones globales (`auto_https`, `ocsp_stapling`, `admin`, `protocols`): https://caddyserver.com/docs/caddyfile/options
- Caddy, `reverse_proxy` (Host, X-Forwarded-*, WebSocket): https://caddyserver.com/docs/caddyfile/directives/reverse_proxy
- stunnel, NEWS (OCSP stapling en modo servidor, 5.71): https://www.stunnel.org/NEWS.html
- Orbot iOS (llaves v3, QR): https://github.com/guardianproject/orbot-apple (README y `Orbot/AuthViewController.swift`, commit 51e65b6)
- Investigación anterior de este proyecto (Orbot, Web Push, contexto seguro): `reports/Ónix sobre Tor y servicios onion.md`
