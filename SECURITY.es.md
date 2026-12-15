*[English](SECURITY.md)*

# Seguridad

Ónix tiene acceso a tu compu, a tus mensajes y a tus cuentas, así que una falla de seguridad aquí sí importa. Si encontraste una, gracias por avisar en privado.

## Cómo reportar una vulnerabilidad

**No abras un issue público.** Repórtala en privado desde GitHub:

1. Entra a la pestaña **Security** del repo.
2. Toca **Report a vulnerability** (o entra directo a https://github.com/GAMX-28/onix-open/security/advisories/new).
3. Cuenta:
   - Qué parte es: la app de escritorio, la nube (`nube/`), la app del cel, la extensión, el firmware del Pin o los scripts de instalación.
   - La versión: `VERSION` en `app.py`, o `VERSION_PIN` en `pin/firmware/src/main.cpp`.
   - Los pasos para reproducirla y qué puede hacer alguien con ella.
   - Si es posible, una prueba o un ejemplo chico. **Nunca mandes tokens, llaves ni datos reales**, ni tuyos ni de nadie.

Es un proyecto chico y se mantiene en tiempo libre: la respuesta puede tardar unos días. Mientras se arregla, no publiques los detalles. Cuando salga el arreglo, se da crédito a quien lo reportó, si quiere.

Cosas que sí cuentan como vulnerabilidad, por ejemplo:

- Que Ónix haga algo sensible (borrar, instalar, mandar, pagar, leer llaves) **sin** la tarjeta de Permitir / Negar, incluido si lo logra un texto de una página, un correo o un archivo («prompt injection»).
- Entrar a la app o al panel de una nube sin la contraseña, o leer datos de otra cuenta.
- Que el servidor de la nube quede escuchando hacia internet cuando no debe.
- Que alguien en tu Wi-Fi pueda hacerse pasar por tu compu ante el Pin, o cargarle un firmware sin firma por la red.
- Que una llave, token o contraseña termine en un log, en la app o en git.

## Lo que nunca se sube a git

Estos archivos traen tus llaves, tus tokens o tus datos. **Nunca se commitean**, ni en un fork, ni en una rama de prueba, ni «nada más un ratito»:

| Archivo | Qué trae |
| --- | --- |
| `config.json` | Tus ajustes y claves: tu API key de Claude, Pushover, Azure, el token del Pin |
| `.env` | Variables con secretos |
| `*.key` (y `*.pem`) | Llaves privadas, por ejemplo la que firma el firmware del Pin |
| `pin/firmware/include/llave_firma.h` | La llave pública de firma de tu compu. Cada compu tiene la suya |
| `pin/firmware/include/config_local.h` | Tu Wi-Fi, su contraseña y el token del Pin |

Tampoco `contactos.json`, `nube_conexion.json` (la dirección y el token de tu nube) ni `nube/nube.json`.

Todos ya están en `.gitignore`. No los saques de ahí, y agrega tus archivos con `git add <rutas>`, nunca con `git add -A` ni `git add .`.

Prende el hook que revisa cada commit antes de que salga:

```bash
cd ~/dev/onix
git config core.hooksPath herramientas/git-hooks
```

Para revisar toda la historia de tu fork:

```bash
cd ~/dev/onix
python3 herramientas/buscar_secretos.py --historia
```

## Si se te subió un secreto

Borrarlo del repo no basta: una vez publicado, cuéntalo como filtrado y cámbialo.

- **API key de Claude:** bórrala en https://console.anthropic.com/settings/keys y crea otra.
- **Token de `claude setup-token`:** trátalo como una contraseña filtrada: genera uno nuevo y reemplázalo donde lo pusiste.
- **Contraseña de tu app (`clave_panel`):** en tu nube, con tu usuario `dueno`, bórrala de `nube.json` y reinicia el panel; se crea una nueva al arrancar. La lees después con `sudo cat /opt/onix-nube/nube.json`.

```bash
cd ~
ssh dueno@IP-publica-de-tu-nube "sudo python3 -c \"import json; p='/opt/onix-nube/nube.json'; d=json.load(open(p)); d.pop('clave_panel', None); json.dump(d, open(p, 'w'), indent=2)\" && sudo systemctl restart onix-nube"
```

- **La clave de tu app autenticadora (`totp_secreto`):** en tu nube, con tu usuario `dueno`, `sudo -u onix python3 /opt/onix-nube/totp.py activar && sudo systemctl restart onix-nube`, y escanea el QR nuevo. La clave vieja deja de servir.
- **Contraseña de app de Gmail:** revócala en https://myaccount.google.com/apppasswords y crea otra.
- **Tu Wi-Fi o el token del Pin (`config_local.h`):** cambia la contraseña de tu Wi-Fi. Para el token, borra `"token"` dentro de `"pin"` en tu `config.json`, reinicia Ónix y vuelve a conectar el Pin desde la app con un código nuevo: al conectarlo, tu compu crea un token nuevo.
