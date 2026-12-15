"""Ónix para muchos clientes en un mismo servidor (la nube de GAMZ). Se corre en el servidor, con sudo:

    sudo python3 clientes.py preparar --dominio onix.tu-dominio.com      una vez: paquetes, Caddy, entorno compartido
    sudo python3 clientes.py preparar --tailscale                  o, sin abrir nada a internet: cada cliente entra por
                                                                   Tailscale (compartes este servidor con su cuenta) y
                                                                   su app abre con https de Tailscale (tailscale serve)
    sudo python3 clientes.py preparar --cloudflare --dominio onix.tu-dominio.com
                                                                   o público sin abrir puertos: Cloudflare Tunnel saca
                                                                   ana.onix.tu-dominio.com y el portal (onix.tu-dominio.com) por un
                                                                   túnel que sale del servidor (antes: cloudflared tunnel
                                                                   login y cloudflared tunnel create onix)
    sudo python3 clientes.py mudar --dominio onixpin.com           de Tailscale a tu dominio (Cloudflare Tunnel): el portal y
                                                                   la app de cada cliente que ya existía salen a internet;
                                                                   tu Ónix (el dueño) se queda en Tailscale
    sudo python3 clientes.py portal                                el portal de cuentas (registro, entrar, Google, Apple):
                                                                   su servicio y el secreto con el que firma la entrada a
                                                                   cada cliente
    sudo python3 clientes.py alta ana                              un cliente nuevo: ana.onix.tu-dominio.com
    sudo python3 clientes.py lista                                 quiénes hay, sus puertos y si están corriendo
    sudo python3 clientes.py actualizar                            el código nuevo (/opt/onix/codigo) a todos
    sudo python3 clientes.py baja ana [--borrar-datos]             lo apaga (y con --borrar-datos, borra todo)
    sudo python3 clientes.py solicitudes                           quién pidió invitación en onixpin.com
    sudo python3 clientes.py invitar ana@gmail.com                 la deja crear su cuenta y le manda un correo
    sudo python3 clientes.py comentarios                           lo que dejaron en la caja de comentarios

Cada cliente es su propio usuario de Linux (onix-ana) con su carpeta, su config, sus grabaciones y sus claves:
uno no puede leer lo del otro. Corren dos servicios por cliente (onix-servidor@ana: la app del cel y el conector
de Claude; onix-asistente@ana: el cerebro) y Caddy les pone https en su subdominio (ana.onix.tu-dominio.com).

Lo compartido vive en /opt/onix: el código (codigo/), el entorno de Python (venv/), el instalador de PC
(descargas/) y las llaves de GAMZ (secretos/, solo root): anthropic.key (si el cliente no pone la suya) y
groq.key (transcribir rápido). Nada de esto se imprime.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path("/opt/onix")
CODIGO = BASE / "codigo"
VENV = BASE / "venv"
SECRETOS = BASE / "secretos"
REGISTRO = BASE / "clientes.json"
CADDY_CLIENTES = Path("/etc/caddy/clientes")
CLOUDFLARED = Path("/etc/cloudflared/config.yml")
PORTAL_PUERTO = 8700
PORTAL_USUARIO = "onix-portal"
PORTAL_DATOS = BASE / "portal"   # cuentas.db del portal (carpeta de onix-portal: SQLite escribe su diario ahí)
# lo de secretos/ que el portal lee (nada más: lo demás sigue solo para root)
SECRETOS_PORTAL = ("correo.json", "google.json", "apple.json", "invitados.json", "spotify.json", "pimienta",
                   "mercadopago.json")
# la unidad de antes (root), por si el portal sin root no arranca: se regresa sola
PORTAL_ROOT = """[Unit]
Description=Onix: el portal de cuentas (como root, la de antes)
After=network-online.target
Wants=network-online.target

[Service]
User=root
WorkingDirectory=/opt/onix/codigo/nube
Environment=ONIX_PORTAL_PUERTO=8700
ExecStart=/opt/onix/venv/bin/python /opt/onix/codigo/nube/portal.py
Restart=always
RestartSec=3
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
LockPersonality=yes
RestrictRealtime=yes

[Install]
WantedBy=multi-user.target
"""
PANEL_PUERTO = 8780              # la Ónix de Alex (/opt/onix-nube): por Tailscale y, en modo Cloudflare, por su dominio
PRIMER_PUERTO = 9000            # cada cliente usa 4 seguidos: app (+0), puente (+1), grabaciones (+2), navegador (+3)
NO_COPIAR = ["config.json", "nube_conexion.json", "nube/nube.json", "puertos.env", "secretos.env", "*.log", "*.db",
             "*.db-*", "contactos.json", "memoria*.json", "platica*.json", "groq.key", ".venv", "__pycache__",
             "app_cel/node_modules", "Onix.exe", "nube/subidas", "nube/ajustes_cel.json", "nube/descargas",
             "huggingface.key", "gmail_clave", "venice.key"]

SERVICIOS = {
    "onix-servidor@.service": """[Unit]
Description=Onix de %i: app del cel y conector de Claude
After=network-online.target
Wants=network-online.target

[Service]
User=onix-%i
WorkingDirectory=/home/onix-%i/onix/nube
EnvironmentFile=/home/onix-%i/onix/puertos.env
EnvironmentFile=-/home/onix-%i/onix/secretos.env
ExecStart=/opt/onix/venv/bin/python /home/onix-%i/onix/nube/servidor.py
Restart=always
RestartSec=3
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/home/onix-%i
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
""",
    # el portal (público, onixpin.com) ya no es root: su propio usuario, sin capacidades, el disco de solo lectura
    # salvo su carpeta. Lo único de root (alta y baja de una Ónix) se lo pide a onix-portal-ayudante.
    "onix-portal.service": """[Unit]
Description=Onix: el portal de cuentas (registro, entrar, Google, Apple), sin root
After=network-online.target onix-portal-ayudante.service
Wants=network-online.target onix-portal-ayudante.service

[Service]
User=onix-portal
Group=onix-portal
WorkingDirectory=/opt/onix/codigo/nube
Environment=ONIX_PORTAL_PUERTO=8700
ExecStart=/opt/onix/venv/bin/python /opt/onix/codigo/nube/portal.py
Restart=always
RestartSec=3
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/opt/onix/portal
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
ProtectProc=invisible
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
SystemCallArchitectures=native
SystemCallFilter=@system-service
SystemCallErrorNumber=EPERM
CapabilityBoundingSet=
AmbientCapabilities=

[Install]
WantedBy=multi-user.target
""",
    "onix-portal-ayudante.service": """[Unit]
Description=Onix: el ayudante de root del portal (solo alta y baja de una Onix, por un socket del grupo onix-portal)
After=network-online.target

[Service]
User=root
Group=onix-portal
RuntimeDirectory=onix-portal-ayudante
RuntimeDirectoryMode=0750
WorkingDirectory=/opt/onix/codigo/nube
ExecStart=/opt/onix/venv/bin/python /opt/onix/codigo/nube/portal_ayudante.py
Restart=always
RestartSec=3
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
LockPersonality=yes
RestrictRealtime=yes

[Install]
WantedBy=multi-user.target
""",
    "onix-asistente@.service": """[Unit]
Description=Onix de %i: el asistente
After=network-online.target onix-servidor@%i.service
Wants=network-online.target

[Service]
User=onix-%i
WorkingDirectory=/home/onix-%i/onix
Environment=HOME=/home/onix-%i
Environment=PATH=/opt/onix/venv/bin:/usr/local/bin:/usr/bin:/bin
EnvironmentFile=/home/onix-%i/onix/puertos.env
EnvironmentFile=-/home/onix-%i/onix/secretos.env
ExecStart=/opt/onix/venv/bin/python /home/onix-%i/onix/nube_onix.py
Restart=always
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/home/onix-%i
PrivateTmp=yes

[Install]
WantedBy=multi-user.target
""",
}


def sh(*cmd, revisar=True, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if revisar and r.returncode != 0:
        raise SystemExit(f"Falló {' '.join(cmd[:3])}: {(r.stderr or r.stdout).strip()[:400]}")
    return r


def ruta_dns(host, sobrescribir=False):
    """El CNAME de host → túnel «onix» en Cloudflare. Antes se corría con revisar=False y sin decir nada: si fallaba
    (sin cert.pem a la mano, sin HOME en el servicio que lo corre), la Ónix quedaba creada pero su dirección no existía
    («Safari can't find the server», le pasó a Valeria). Ahora la credencial va explícita y un fallo se dice."""
    cert = Path("/root/.cloudflared/cert.pem")
    cmd = ["cloudflared", "tunnel"] + (["--origincert", str(cert)] if cert.exists() else []) + ["route", "dns"]
    cmd += (["--overwrite-dns"] if sobrescribir else []) + ["onix", host]
    r = sh(*cmd, revisar=False)
    salida = ((r.stderr or "") + (r.stdout or "")).strip()
    if r.returncode != 0 and "already" not in salida.lower():
        print(f"Aviso: no pude crear la dirección {host} en Cloudflare: {salida[-300:]}", file=sys.stderr)
        return False
    return True


def registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"dominio": "", "clientes": {}}


def guardar_registro(r):
    escribir_privado(REGISTRO, json.dumps(r, ensure_ascii=False, indent=2))
    REGISTRO.chmod(0o600)
    _para_el_portal(REGISTRO)


def _gid(nombre):
    try:
        return __import__("grp").getgrnam(nombre).gr_gid
    except KeyError:
        return None


def _para_el_portal(ruta):
    """root:onix-portal 640 (el portal lo lee, nadie más) si ya existe ese grupo; si no, se queda 600 de root."""
    gid = _gid(PORTAL_USUARIO)
    if gid is None or os.geteuid() != 0:
        return
    try:
        fd = os.open(ruta, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return
    try:
        os.fchown(fd, 0, gid)
        os.fchmod(fd, 0o640)
    finally:
        os.close(fd)

def escribir_privado(ruta, texto):
    """Escribe con permisos 600 desde el primer instante (antes se creaba 644 y luego chmod: alguien en el servidor
    podía leerlo justo en medio) y lo cambia de un jalón con os.replace."""
    ruta = Path(ruta)
    tmp = ruta.with_name(ruta.name + ".tmp")
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(tmp, ruta)



def escribir(ruta, texto, dueno=None, modo=0o600):
    """Escribe como root sin seguir symlinks. Antes, en la carpeta de un cliente, bastaba con que él cambiara
    secretos.env o nube.json por un symlink a /etc/... para que el siguiente `actualizar` le diera ese archivo
    (chown incluido): escalada a root. Ahora: la carpeta no puede pasar por un symlink, el archivo se crea nuevo
    (O_EXCL | O_NOFOLLOW) con su modo desde el inicio, el dueño se pone sobre el descriptor y se cambia de un jalón
    con os.replace, que reemplaza el symlink mismo y nunca escribe a donde apunta."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    padre = os.path.abspath(ruta.parent)
    if os.path.realpath(padre) != padre:
        raise SystemExit(f"No escribo en {ruta}: la carpeta pasa por un enlace simbólico")
    tmp = os.path.join(padre, f".{ruta.name}.{secrets.token_hex(6)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), modo)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if dueno:
                os.fchown(f.fileno(), __import__("pwd").getpwnam(dueno).pw_uid, __import__("grp").getgrnam(dueno).gr_gid)
            os.fchmod(f.fileno(), modo)
            f.write(texto)
        os.replace(tmp, ruta)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def slug_valido(s):
    if not re.fullmatch(r"[a-z][a-z0-9-]{1,20}[a-z0-9]", s or ""):
        raise SystemExit("El nombre va en minúsculas, sin espacios ni acentos (3 a 22 letras, números o guiones): ana, "
                         "dr-lopez, gamz2")
    return s


def copiar_codigo(destino, dueno):
    excluir = sum((["--exclude", x] for x in NO_COPIAR), [])
    sh("rsync", "-a", "--delete", *excluir, f"{CODIGO}/", f"{destino}/")
    sh("chown", "-R", f"{dueno}:{dueno}", str(destino))


# ------------------------------------------------------------------ comandos
def _host_tailscale():
    """El nombre de este servidor en Tailscale (servidor.tu-red.ts.net), para el https de tailscale serve."""
    r = sh("tailscale", "status", "--self", "--json", revisar=False)
    try:
        nombre = (json.loads(r.stdout).get("Self") or {}).get("DNSName", "").rstrip(".")
    except ValueError:
        nombre = ""
    if not nombre.endswith(".ts.net"):
        raise SystemExit("No encontré el nombre de este servidor en Tailscale. Prende MagicDNS en tailscale.com/admin/dns")
    return nombre


def preparar(a):
    if os.geteuid() != 0:
        raise SystemExit("Córrelo con sudo")
    if not a.dominio and not a.tailscale:
        raise SystemExit("Falta --dominio (p. ej. onix.tu-dominio.com) o --tailscale (sin abrir nada a internet).")
    print("== Paquetes")
    sh("apt-get", "update", "-qq")
    paquetes = ["python3-venv", "python3-pip", "rsync", "fonts-dejavu-core", "ffmpeg"] + ([] if (a.tailscale or a.cloudflare) else ["caddy"])
    sh("apt-get", "install", "-y", "-qq", *paquetes, env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
    for d in (CODIGO, BASE / "descargas"):
        d.mkdir(parents=True, exist_ok=True)
    SECRETOS.mkdir(parents=True, exist_ok=True)
    SECRETOS.chmod(0o700)
    if not (CODIGO / "nube_onix.py").exists():
        raise SystemExit(f"Primero sube el código a {CODIGO} con nube\\SUBIR_A_CLIENTES.bat (desde tu PC) y vuelve a correr esto.")
    print("== Entorno de Python compartido")
    if not VENV.exists():
        sh(sys.executable, "-m", "venv", str(VENV))
    sh(str(VENV / "bin/pip"), "install", "-q", "--upgrade", "pip")
    instalar_librerias()
    print("== Servicios")
    for nombre, texto in SERVICIOS.items():
        escribir(Path("/etc/systemd/system") / nombre, texto, modo=0o644)
    sh("systemctl", "daemon-reload")
    if a.tailscale:
        r = registro()
        r["modo"], r["dominio"] = "tailscale", _host_tailscale()
        guardar_registro(r)
        print(f"\nListo (modo Tailscale: nada abierto a internet). Las apps de tus clientes van a abrir en\n"
              f"    https://{r['dominio']}:PUERTO\n"
              f"Revisa que en tailscale.com/admin/dns estén prendidos MagicDNS y «HTTPS Certificates».\n"
              f"Da de alta clientes con:  sudo python3 {Path(__file__).name} alta ana")
        return
    if a.cloudflare:
        r = registro()
        r["modo"], r["dominio"] = "cloudflare", a.dominio.strip().lower()
        guardar_registro(r)
        instalar_cloudflared()
        escribir_tunel()
        print(f"\nListo (modo Cloudflare: nada abierto a internet, el túnel sale del servidor). Las apps van a abrir en\n"
              f"    https://ana.{r['dominio']}   y el portal en https://{r['dominio']}\n"
              f"Ahora:  sudo python3 {Path(__file__).name} portal   y luego  alta ana")
        return
    print("== Caddy (https automático por subdominio)")
    CADDY_CLIENTES.mkdir(parents=True, exist_ok=True)
    caddyfile = Path("/etc/caddy/Caddyfile")
    linea = f"import {CADDY_CLIENTES}/*.caddy"
    actual = caddyfile.read_text(encoding="utf-8") if caddyfile.exists() else ""
    if linea not in actual:
        escribir(caddyfile, actual.rstrip() + f"\n\n# Ónix: un archivo por cliente (nube/clientes.py)\n{linea}\n", modo=0o644)
    sh("systemctl", "enable", "--now", "caddy")
    r = registro()
    r["dominio"] = a.dominio.strip().lower()
    guardar_registro(r)
    print(f"\nListo. Abre los puertos 80 y 443 del servidor (en Oracle: Security List) y da de alta clientes con:\n"
          f"    sudo python3 {Path(__file__).name} alta ana")


def alta(a):
    slug = slug_valido(a.nombre)
    r = registro()
    if not r.get("dominio"):
        raise SystemExit("Primero: sudo python3 clientes.py preparar --dominio onix.tu-dominio.com")
    if slug in r["clientes"]:
        raise SystemExit(f"{slug} ya existe")
    usados = {c["puerto"] for c in r["clientes"].values()}
    puerto = next(p for p in range(PRIMER_PUERTO, 65000, 10) if p not in usados)
    usuario, casa = f"onix-{slug}", Path(f"/home/onix-{slug}")
    por_tailscale = r.get("modo") == "tailscale"
    por_cloudflare = r.get("modo") == "cloudflare"
    puerto_https = puerto + 443                            # 9000 -> 9443: con Tailscale cada cliente en su puerto
    host = f"{r['dominio']}:{puerto_https}" if por_tailscale else f"{slug}.{dominio_clientes(r)}"
    portal_secreto = secrets.token_urlsafe(32)             # con esto el portal firma la entrada a ESTE cliente
    portal_url = f"https://{r['dominio']}" if (por_cloudflare or r.get("portal")) else ""
    print(f"== {usuario} ({host}, puertos {puerto}-{puerto + 2})")
    sh("useradd", "--create-home", "--home-dir", str(casa), "--shell", "/usr/sbin/nologin", usuario)
    casa.chmod(0o700)
    onix = casa / "onix"
    copiar_codigo(onix, usuario)

    token, clave_panel = secrets.token_urlsafe(24), secrets.token_urlsafe(9)
    escribir(onix / "nube/nube.json", json.dumps({
        "token": token, "clave_panel": clave_panel, "clave_widget": secrets.token_urlsafe(18),
        "clave_mcp": secrets.token_urlsafe(18), "puerto": puerto, "url_publica": f"https://{host}",
        "portal_secreto": portal_secreto, "portal_url": portal_url, "slug": slug}, indent=2), usuario)
    escribir(onix / "nube_conexion.json", json.dumps({"url": f"http://127.0.0.1:{puerto}",
                                                      "url_local": f"http://127.0.0.1:{puerto}", "token": token}), usuario)
    cfg = json.loads((onix / "config.defaults.json").read_text(encoding="utf-8"))
    cfg.update({"config_version": cfg.get("config_version", 10), "bienvenida_hecha": False, "modulos": {},
                "pin": {**(cfg.get("pin") or {}), "activo": True, "puerto": puerto + 1},   # el puente de la app
                "nube": {"escritorio_remoto": ""}})
    escribir(onix / "config.json", json.dumps(cfg, ensure_ascii=False, indent=2), usuario)
    escribir(onix / "puertos.env", f"ONIX_NUBE=1\nONIX_PUERTO={puerto}\nONIX_PUENTE_PUERTO={puerto + 1}\n"
                                   f"ONIX_BIBLIOTECA_PUERTO={puerto + 2}\nONIX_NAVEGADOR_PUERTO={puerto + 3}\nONIX_PUENTE_HOST=127.0.0.1\n"
                                   f"ONIX_HOST=127.0.0.1\nONIX_BIBLIOTECA_LLAVE={secrets.token_urlsafe(24)}\n"
                                   f"ONIX_DESCARGAS={BASE / 'descargas'}\n", usuario)
    poner_secretos(slug, True)                             # piensa con la llave de Alex (se ve el uso real de cada quien)

    if por_tailscale:                                      # https de Tailscale: solo lo ve quien tenga el servidor compartido
        sh("tailscale", "serve", "--bg", f"--https={puerto_https}", f"http://127.0.0.1:{puerto}")
    elif por_cloudflare:                                   # su subdominio por el túnel de Cloudflare
        r["clientes"][slug] = {"puerto": puerto, "host": host}
        guardar_registro(r)
        escribir_tunel()
        ruta_dns(host)
    else:
        escribir(CADDY_CLIENTES / f"{slug}.caddy", f"{host} {{\n\treverse_proxy 127.0.0.1:{puerto}\n}}\n", modo=0o644)
        sh("systemctl", "reload", "caddy")
    for s in ("onix-servidor", "onix-asistente"):
        sh("systemctl", "enable", "--now", f"{s}@{slug}")
    r = registro()
    r["clientes"][slug] = {"puerto": puerto, "host": host, "alta": time.strftime("%Y-%m-%d"),
                           "llave_gamz": True, "portal_secreto": portal_secreto,
                           "direccion": slug, "elegida": bool(getattr(a, "elegida", False)), "cambios": 0}
    guardar_registro(r)
    if getattr(a, "portal", False):                        # lo creó el portal: entra con su cuenta, sin clave
        print(f"Listo: https://{host}")
        return
    print(f"\nListo. Pásale al cliente (una sola vez, por un canal privado):\n"
          f"    Su app:   https://{host}\n    Su clave: {clave_panel}\n"
          + (f"O que se registre en {portal_url} y entra con su cuenta.\n" if portal_url else "")
          + "La primera vez que entre le sale la bienvenida para dejarlo a su medida.")


def poner_secretos(slug, con_llave=True):
    """Lo que el cliente usa de GAMZ. Groq (transcribir) siempre, y la llave de Claude de Alex (secretos/anthropic.key)
    para todo lo que piensa: así se ve el uso real de cada quien. Desde el 7 nov 2026 es para todos (antes solo si se
    la prestabas); con «clientes.py llave ana --quitar» ese cliente queda sin ella y piensa con su propio Claude."""
    # huggingface.key: separar quién habla en sus grabaciones sin que el cliente saque un token (solo lectura de modelos)
    # venice.key: el modo privado y sin filtros (la PC le pide a su nube y la nube a Venice; la llave no sale de aquí)
    archivos = [("groq.key", "GROQ_API_KEY"), ("huggingface.key", "HF_TOKEN"), ("venice.key", "ONIX_VENICE_LLAVE")]
    if con_llave:
        # una llave por cliente (secretos/anthropic-ana.key) si la hay: en la Console se ve el uso de cada quien y se
        # puede apagar una sola; si no, la compartida (anthropic.key)
        propia = f"anthropic-{slug}.key"
        cual = propia if (SECRETOS / propia).exists() and (SECRETOS / propia).read_text(encoding="utf-8").strip() else "anthropic.key"
        archivos += [(cual, "ANTHROPIC_API_KEY"), (cual, "ONIX_LLAVE_GAMZ")]
    secretos = []
    for archivo, var in archivos:
        f = SECRETOS / archivo
        if f.exists() and f.read_text(encoding="utf-8").strip():
            secretos.append(f"{var}={f.read_text(encoding='utf-8').strip()}")
    escribir(Path(f"/home/onix-{slug}/onix/secretos.env"), "\n".join(secretos) + "\n", f"onix-{slug}")


def llave(a):
    """clientes.py llave ana --prestar | --quitar | --propia
    --propia: una llave de la Console solo para este cliente (se teclea sin eco; nunca por la línea de comandos ni en
    un chat). Así en la Console ves su uso aparte y la puedes apagar sin tocar a los demás."""
    slug = slug_valido(a.nombre)
    r = registro()
    if slug not in r["clientes"]:
        raise SystemExit(f"No existe {slug}")
    if getattr(a, "propia", False):
        import getpass
        k = getpass.getpass(f"Llave de la API para {slug} (empieza con sk-ant-api): ").strip()
        if not k.startswith("sk-ant-api"):
            raise SystemExit("Esa no es una llave de la API de Anthropic.")
        escribir(SECRETOS / f"anthropic-{slug}.key", k + "\n")
        a.prestar = True
    r["clientes"][slug]["llave_gamz"] = bool(a.prestar)
    r["clientes"][slug]["sin_llave_gamz"] = not a.prestar   # solo un --quitar explícito la quita
    guardar_registro(r)
    poner_secretos(slug, bool(a.prestar))
    for s in ("onix-asistente", "onix-servidor"):
        sh("systemctl", "restart", f"{s}@{slug}", revisar=False)
    print(f"{slug}: " + ("usa su propia llave de la API de tu Console" if getattr(a, "propia", False)
                        else "usa TU llave de Claude (se cobra a ti)" if a.prestar
                        else "ya no usa tu llave de Claude: piensa con su propia cuenta"))


def lista(a):
    r = registro()
    if not r["clientes"]:
        print("Sin clientes todavía")
    for slug, c in sorted(r["clientes"].items()):
        estados = [sh("systemctl", "is-active", f"{s}@{slug}", revisar=False).stdout.strip()
                   for s in ("onix-servidor", "onix-asistente")]
        print(f"{slug:<22} {c['host']:<36} {c['puerto']}  app:{estados[0]}  asistente:{estados[1]}  desde {c['alta']}")


def uso(a=None):
    """Cuánto lleva cada cliente en la API de Claude (dólares): su nube (uso_api.jsonl) y sus compus (lo que mandan
    en su latido), este mes y el pasado. Es lo que anota cada Ónix; la cuenta exacta la da la Console."""
    import sqlite3
    sys.path.insert(0, str(CODIGO))
    from nucleo import gasto_claude as GC
    r = registro()
    este = time.strftime("%Y-%m")
    t = time.localtime()
    pasado = time.strftime("%Y-%m", time.localtime(time.mktime((t.tm_year, t.tm_mon - 1, 1, 12, 0, 0, 0, 0, -1))))
    print(f"{'cliente':<16}{'nube ' + este:>14}{'compus ahora':>14}{'nube ' + pasado:>14}   llave")
    total = 0.0
    for slug, c in sorted(r["clientes"].items()):
        casa = Path(f"/home/onix-{slug}/onix")
        meses = GC.resumen(casa / "uso_api.jsonl")
        compus = 0.0
        try:
            with sqlite3.connect(str(casa / "nube" / "nube.db"), timeout=5) as db:
                for (texto,) in db.execute("SELECT datos FROM latidos").fetchall():
                    d = json.loads(texto)
                    if d.get("dispositivo") in ("pc", "segunda"):
                        compus += float(d.get("gasto_usd_mes") or 0)
        except Exception:
            pass
        llave_txt = "ninguna (su cuenta)" if c.get("sin_llave_gamz") else \
            "propia" if (SECRETOS / f"anthropic-{slug}.key").exists() else "la compartida"
        total += meses.get(este, 0.0) + compus
        print(f"{slug:<16}{meses.get(este, 0.0):>13.2f}${compus:>13.2f}${meses.get(pasado, 0.0):>13.2f}$   {llave_txt}")
    print(f"{'total este mes':<16}{total:>13.2f}$")


def servir(a=None):
    """Vuelve a publicar por Tailscale (https) la app de cada cliente. Hace falta después de un «tailscale serve reset»
    (lo hace onix-admin panel al actualizar la nube de Alex): sin esto las apps de los clientes dejaban de abrir."""
    r = registro()
    # La app de Alex (el panel de /opt/onix-nube en el 8780): el reset también la borra y el .bat de Windows no la
    # volvía a poner (la app del iPhone quedaba sin abrir)
    if Path("/opt/onix-nube/servidor.py").exists():
        sh("tailscale", "serve", "--bg", "--https=8443", "http://127.0.0.1:8780", revisar=False)
        print("Tu app publicada por Tailscale en el puerto 8443")
    # Cada cliente sigue publicado por Tailscale aunque ya estemos en Cloudflare: los que se dieron de alta antes
    # tienen guardada su dirección .ts.net:9xxx y sin esto se quedaban sin nube (le pasó a Rodrigo: no actualizaba)
    if r.get("clientes"):
        for slug, c in sorted(r["clientes"].items()):
            puerto = int(c["puerto"])
            sh("tailscale", "serve", "--bg", f"--https={puerto + 443}", f"http://127.0.0.1:{puerto}", revisar=False)
            print(f"{slug}: publicada en https://{c['host']}")
    # El portal también va por Tailscale aunque los clientes ya estén en Cloudflare: la app del iPhone de Alex entra
    # por ahí (https://<servidor>.ts.net:9143). Antes, con modo Cloudflare, aquí se salía antes de tiempo y el
    # «tailscale serve reset» de onix-admin panel dejaba esa app sin poder abrir.
    if r.get("portal") or r.get("modo") != "tailscale":
        sh("tailscale", "serve", "--bg", f"--https={PORTAL_PUERTO + 443}", f"http://127.0.0.1:{PORTAL_PUERTO}", revisar=False)
        print(f"Portal publicado por Tailscale en el puerto {PORTAL_PUERTO + 443}")


def instalar_librerias():
    """Las librerías del entorno compartido con versión exacta y hash (nube/requirements-nube.lock): una versión
    maliciosa recién publicada o un archivo cambiado no entran. Si el lock no aplica (otra arquitectura sin ese
    archivo), las versiones fijas de requirements-nube.txt, sin hash."""
    lock = CODIGO / "nube/requirements-nube.lock"
    if lock.exists():
        try:
            sh(str(VENV / "bin/pip"), "install", "-q", "--require-hashes", "-r", str(lock))
            return
        except (subprocess.CalledProcessError, SystemExit) as e:
            print(f"  (el lock con hash no aplicó: {e}; uso las versiones fijas)")
    sh(str(VENV / "bin/pip"), "install", "-q", "-r", str(CODIGO / "nube/requirements-nube.txt"))


def actualizar(a):
    """El código de /opt/onix/codigo a cada cliente (sin tocar sus datos) y los reinicia uno por uno."""
    r = registro()
    instalar_librerias()
    # las unidades de los clientes, por si cambiaron con el código (el servidor del cliente lee secretos.env desde
    # 4.80: da la llave de GAMZ a sus compus)
    cambio_unidad = False
    for nombre in ("onix-servidor@.service", "onix-asistente@.service"):
        ruta = Path("/etc/systemd/system") / nombre
        if not ruta.exists() or ruta.read_text(encoding="utf-8") != SERVICIOS[nombre]:
            escribir(ruta, SERVICIOS[nombre], modo=0o644)
            cambio_unidad = True
    if cambio_unidad:
        sh("systemctl", "daemon-reload")
    for slug in sorted(r["clientes"]):
        copiar_codigo(Path(f"/home/onix-{slug}/onix"), f"onix-{slug}")
        poner_secretos(slug, not r["clientes"][slug].get("sin_llave_gamz"))   # tu llave para todos, menos a quien se la quitaste
        for s in ("onix-servidor", "onix-asistente"):
            sh("systemctl", "restart", f"{s}@{slug}", revisar=False)
        print(f"{slug}: actualizado")
        time.sleep(2)
    servir()
    publicar_dueno()
    if r.get("portal"):
        asegurar_portal()                       # el portal sin root (con su ayudante), si todavía no
        sh("systemctl", "restart", "onix-portal", revisar=False)


def publicar_dueno():
    """Modo Cloudflare: la app de Alex también abre en <su-slug>.<dominio> (p. ej. alex.onixpin.com) por el túnel,
    que llega a 127.0.0.1:8780. Así entra «normal» por onixpin.com aunque no traiga Tailscale; su panel, SSH y lo
    demás de la nube siguen solo por Tailscale. Se hace una vez (el DNS) y se deja anotado en clientes.json."""
    r = registro()
    d = r.get("dueno") or {}
    if r.get("modo") != "cloudflare" or not d.get("slug") or not Path("/opt/onix-nube/servidor.py").exists():
        return
    if not d.get("host_publico"):
        d["host_publico"] = f"{slug_valido(d['slug'])}.{r['dominio']}"
        r["dueno"] = d
        guardar_registro(r)
        ruta_dns(d["host_publico"])
        escribir_tunel()                         # (reinicia el túnel: solo la primera vez)
        print(f"Tu app también en https://{d['host_publico']}")


def instalar_cloudflared():
    """cloudflared (el túnel de Cloudflare) desde su repositorio oficial, como servicio."""
    if shutil.which("cloudflared"):
        return
    print("== cloudflared")
    sh("bash", "-c", "mkdir -p --mode=0755 /usr/share/keyrings && curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg "
       "| tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null")
    escribir(Path("/etc/apt/sources.list.d/cloudflared.list"),
             "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main\n", modo=0o644)
    sh("apt-get", "update", "-qq")
    sh("apt-get", "install", "-y", "-qq", "cloudflared", env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})


def dominio_clientes(r):
    """Dónde viven las apps de los clientes. Por ahora el mismo onixpin.com («ana.onixpin.com»). Si algún día se pone
    «dominio_clientes» en clientes.json (p. ej. un dominio aparte, en la Public Suffix List), las apps nuevas y las que
    cambien de dirección se van ahí y el portal se queda solo en onixpin.com (ver docs/seguridad/subdominios.md)."""
    return r.get("dominio_clientes") or r["dominio"]


VIEJA_DIAS = 30


def _ocupadas_registro(r, menos=None):
    """Todas las direcciones (etiqueta antes del dominio) que ya son de alguien o que alguien tuvo: no se repiten nunca."""
    vistas = set(r.get("retiradas") or [])
    for slug, c in (r.get("clientes") or {}).items():
        if slug == menos:
            continue
        vistas.add(slug)
        vistas.add(str(c.get("host", "")).split(".")[0])
        vistas |= {v.get("d") for v in c.get("viejas") or [] if v.get("d")}
    d = r.get("dueno") or {}
    vistas |= {d.get("slug"), str(d.get("host_publico", "")).split(".")[0]}
    return {v for v in vistas if v}


def direccion(a):
    """Le cambia su dirección a un cliente: ana.onixpin.com -> ana-lopez.onixpin.com. La primera vez que la escoge
    (le había tocado la sugerida) es libre; después, una sola vez. La vieja manda a la nueva 30 días (el portal hace la
    redirección) y luego queda apartada para siempre. Su usuario de Linux, sus servicios y sus datos no cambian."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import direcciones as DI
    slug, nueva = slug_valido(a.nombre), a.nueva
    m = DI.motivo(nueva)
    if m:
        raise SystemExit(f"Esa dirección no: {m}")
    r = registro()
    c = (r.get("clientes") or {}).get(slug)
    if not c:
        raise SystemExit(f"No existe {slug}")
    if r.get("modo") == "tailscale":
        raise SystemExit("Con Tailscale los clientes no tienen subdominio")
    actual = str(c.get("host", "")).split(".")[0]
    if nueva == actual:
        print(f"{slug}: ya es {nueva}")
        return
    ocupadas = _ocupadas_registro(r, menos=slug) | {v.get("d") for v in c.get("viejas") or []}
    if nueva in ocupadas or DI.esqueleto(nueva) in {DI.esqueleto(x) for x in ocupadas if x != actual}:
        raise SystemExit("Esa dirección ya no está libre")
    if c.get("elegida") and int(c.get("cambios") or 0) >= 1:
        raise SystemExit("Ya la cambió una vez")
    if c.get("elegida"):
        c["cambios"] = int(c.get("cambios") or 0) + 1
    c["elegida"] = True
    c.setdefault("viejas", []).append({"d": actual, "hasta": int(time.time() + VIEJA_DIAS * 86400)})
    c["host"] = f"{nueva}.{dominio_clientes(r)}"
    c["direccion"] = nueva
    r["clientes"][slug] = c
    guardar_registro(r)
    nube_json = Path(f"/home/onix-{slug}/onix/nube/nube.json")
    try:
        cfg = json.loads(nube_json.read_text(encoding="utf-8"))
        cfg["url_publica"] = f"https://{c['host']}"
        escribir(nube_json, json.dumps(cfg, indent=2), f"onix-{slug}")
    except (OSError, ValueError) as e:
        print(f"Aviso: no pude poner la dirección nueva en su nube.json ({e.__class__.__name__})")
    if r.get("modo") == "cloudflare":
        escribir_tunel()
        ruta_dns(c["host"])
    else:
        escribir(CADDY_CLIENTES / f"{slug}.caddy", f"{c['host']} {{\n\treverse_proxy 127.0.0.1:{c['puerto']}\n}}\n", modo=0o644)
        sh("systemctl", "reload", "caddy", revisar=False)
    sh("systemctl", "restart", f"onix-servidor@{slug}", revisar=False)
    print(f"{slug}: ahora en https://{c['host']} (la de antes manda ahí {VIEJA_DIAS} días)")


def escribir_tunel():
    """/etc/cloudflared/config.yml con una entrada por cliente y el portal; reinicia el túnel. Necesita que ya exista el
    túnel «onix» (cloudflared tunnel login + cloudflared tunnel create onix, una vez, a mano: pide entrar al navegador)."""
    r = registro()
    if r.get("modo") != "cloudflare":
        return
    cred = sorted(Path("/root/.cloudflared").glob("*.json")) if Path("/root/.cloudflared").exists() else []
    if not cred:
        print("Falta el túnel: corre  cloudflared tunnel login  y luego  cloudflared tunnel create onix  (una vez) y vuelve a correr esto.")
        return
    try:
        tid = json.loads(cred[-1].read_text()).get("TunnelID") or cred[-1].stem
    except ValueError:
        tid = cred[-1].stem
    lineas = [f"tunnel: {tid}", f"credentials-file: {cred[-1]}", "ingress:",
              f"  - hostname: {r['dominio']}", f"    service: http://127.0.0.1:{PORTAL_PUERTO}"]
    for slug, c in sorted(r["clientes"].items()):
        lineas += [f"  - hostname: {c['host']}", f"    service: http://127.0.0.1:{c['puerto']}",
                   "    originRequest:", "      noTLSVerify: true"]
    ahora = time.time()
    for slug, c in sorted(r["clientes"].items()):         # la dirección de antes: 30 días al portal, que redirige
        for v in c.get("viejas") or []:
            if v.get("d") and v.get("hasta", 0) > ahora:
                lineas += [f"  - hostname: {v['d']}.{dominio_clientes(r)}", f"    service: http://127.0.0.1:{PORTAL_PUERTO}"]
    d = r.get("dueno") or {}
    if d.get("host_publico"):                    # la app de Alex también por su dominio (lo demás, solo Tailscale)
        lineas += [f"  - hostname: {d['host_publico']}", f"    service: http://127.0.0.1:{PANEL_PUERTO}"]
    lineas += ["  - service: http_status:404"]
    escribir(CLOUDFLARED, "\n".join(lineas) + "\n", modo=0o600)
    if not Path("/etc/systemd/system/cloudflared.service").exists():
        sh("cloudflared", "--config", str(CLOUDFLARED), "service", "install", revisar=False)
        ruta_dns(r["dominio"])
    sh("systemctl", "enable", "--now", "cloudflared", revisar=False)
    sh("systemctl", "restart", "cloudflared", revisar=False)


def portal(a):
    """El portal de cuentas: su servicio, y a cada cliente que ya existía le pone su secreto del portal (en su nube.json
    y en clientes.json) para que pueda entrar con su cuenta."""
    if os.geteuid() != 0:
        raise SystemExit("Córrelo con sudo")
    r = registro()
    if not r.get("dominio"):
        raise SystemExit("Primero: preparar")
    r["portal"] = True
    url = f"https://{r['dominio']}" if r.get("modo") != "tailscale" else f"https://{r['dominio']}:{PORTAL_PUERTO + 443}"
    for slug, c in r["clientes"].items():
        if not c.get("portal_secreto"):
            c["portal_secreto"] = secrets.token_urlsafe(32)
        ruta = Path(f"/home/onix-{slug}/onix/nube/nube.json")
        try:
            nj = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            print(f"{slug}: no encontré su nube.json")
            continue
        nj.update(portal_secreto=c["portal_secreto"], portal_url=url, slug=slug)
        escribir(ruta, json.dumps(nj, indent=2), f"onix-{slug}")
        sh("systemctl", "restart", f"onix-servidor@{slug}", revisar=False)
        print(f"{slug}: listo para entrar con cuenta")
    guardar_registro(r)
    asegurar_portal()
    if r.get("modo") == "tailscale":
        sh("tailscale", "serve", "--bg", f"--https={PORTAL_PUERTO + 443}", f"http://127.0.0.1:{PORTAL_PUERTO}", revisar=False)
    else:
        escribir_tunel()
    print(f"Portal en {url}. Para unir un cliente que ya existía a su correo:\n"
          f"    sudo /opt/onix/venv/bin/python {CODIGO}/nube/portal.py vincular ana correo@x.com")


def _portal_contesta(espera=25):
    """¿El portal y su ayudante contestan? (después de reiniciarlos)."""
    import urllib.error
    import urllib.request
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import portal_ayudante as AY
    fin = time.time() + espera
    while time.time() < fin:
        try:
            ayudante = AY.pedir({"op": "hola"}, espera=5).get("ok")
        except OSError:
            ayudante = False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORTAL_PUERTO}/", timeout=5) as resp:
                web = resp.status < 500
        except urllib.error.HTTPError as e:
            web = e.code < 500
        except OSError:
            web = False
        if ayudante and web:
            return True
        time.sleep(2)
    return False


def asegurar_portal(a=None):
    """El portal sin root (se puede correr las veces que sea). Crea el usuario onix-portal, le pasa su base de cuentas
    (/opt/onix/portal/cuentas.db), le deja leer solo sus secretos (correo, Google, Apple, Spotify, invitados, la
    pimienta) y clientes.json, instala el ayudante de root y las dos unidades, y revisa que contesten. Si el portal no
    arranca así, regresa la unidad de antes (root) para que tus clientes no se queden sin portal."""
    if os.geteuid() != 0:
        raise SystemExit("Córrelo con sudo")
    r = registro()
    if not r.get("portal"):
        return None
    import pwd
    try:
        u = pwd.getpwnam(PORTAL_USUARIO)
    except KeyError:
        sh("useradd", "--system", "--no-create-home", "--home-dir", "/nonexistent", "--shell", "/usr/sbin/nologin",
           PORTAL_USUARIO)
        u = pwd.getpwnam(PORTAL_USUARIO)
    unidad = Path("/etc/systemd/system/onix-portal.service")
    antes = unidad.read_text(encoding="utf-8") if unidad.exists() else ""
    sin_root = "User=onix-portal" in antes
    # su carpeta y la base (con el portal parado: que nadie escriba mientras se mueve)
    if not PORTAL_DATOS.is_dir():
        sh("systemctl", "stop", "onix-portal", revisar=False)
        PORTAL_DATOS.mkdir(mode=0o700)
        for f in sorted(BASE.glob("cuentas.db*")):
            if f.is_file() and not f.is_symlink():
                os.replace(f, PORTAL_DATOS / f.name)
    os.chown(PORTAL_DATOS, u.pw_uid, u.pw_gid)
    PORTAL_DATOS.chmod(0o700)
    devolver_al_portal()
    # secretos: la carpeta se puede cruzar (710) pero no listar; solo sus archivos son del grupo del portal
    SECRETOS.mkdir(parents=True, exist_ok=True)
    os.chown(SECRETOS, 0, u.pw_gid)
    SECRETOS.chmod(0o710)
    pim = SECRETOS / "pimienta"
    if not pim.exists():                                   # la hace root (el portal ya no puede crear archivos ahí)
        with os.fdopen(os.open(pim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(secrets.token_bytes(32))
    try:                                                   # la llave de Apple, si vivía fuera de secretos/
        llave = Path(json.loads((SECRETOS / "apple.json").read_text(encoding="utf-8")).get("key_path") or "")
        if llave.name and llave.is_file() and llave.parent.resolve() != SECRETOS.resolve():
            copia = SECRETOS / llave.name
            if not copia.exists():
                shutil.copyfile(llave, copia)
            _para_el_portal(copia)
        elif llave.name:
            _para_el_portal(SECRETOS / llave.name)
    except (OSError, ValueError):
        pass
    for n in SECRETOS_PORTAL:
        if (SECRETOS / n).is_file() and not (SECRETOS / n).is_symlink():
            _para_el_portal(SECRETOS / n)
    _para_el_portal(REGISTRO)
    if (BASE / "planes.json").is_file() and not (BASE / "planes.json").is_symlink():
        _para_el_portal(BASE / "planes.json")
    # las dos unidades
    for n in ("onix-portal-ayudante.service", "onix-portal.service"):
        escribir(Path("/etc/systemd/system") / n, SERVICIOS[n], modo=0o644)
    sh("systemctl", "daemon-reload")
    sh("systemctl", "enable", "onix-portal-ayudante", "onix-portal", revisar=False)
    sh("systemctl", "restart", "onix-portal-ayudante", revisar=False)
    sh("systemctl", "restart", "onix-portal", revisar=False)
    if _portal_contesta():
        print("Portal: corre sin root (onix-portal) y su ayudante contesta" + ("" if sin_root else " (recién cambiado)"))
        return True
    print("Portal: sin root no contestó; regreso la unidad de antes (root) para no dejar a tus clientes sin portal. "
          "Revisa: journalctl -u onix-portal -u onix-portal-ayudante -n 80")
    escribir(unidad, PORTAL_ROOT, modo=0o644)
    sh("systemctl", "daemon-reload")
    sh("systemctl", "restart", "onix-portal", revisar=False)
    return False


def mudar(a):
    """De Tailscale a tu dominio por Cloudflare Tunnel, con los clientes que ya existen. Se puede correr otra vez."""
    if os.geteuid() != 0:
        raise SystemExit("Córrelo con sudo")
    dominio = (a.dominio or "").strip().lower().removeprefix("https://").strip("/")
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", dominio):
        raise SystemExit("Pon el dominio así: --dominio onixpin.com")
    instalar_cloudflared()
    cred = sorted(Path("/root/.cloudflared").glob("*.json")) if Path("/root/.cloudflared").exists() else []
    if not Path("/root/.cloudflared/cert.pem").exists() or not cred:
        raise SystemExit("Falta el túnel. Corre, una vez:\n    sudo cloudflared tunnel login        (abre el link que sale y "
                         f"escoge {dominio})\n    sudo cloudflared tunnel create onix\ny luego vuelve a correr esto.")
    r = registro()
    if r.get("modo") == "tailscale":
        r["dominio_tailscale"] = r.get("dominio")          # tu panel sigue ahí (el dueño no se publica)
    r["modo"], r["dominio"] = "cloudflare", dominio
    url = f"https://{dominio}"
    for slug, c in sorted(r["clientes"].items()):
        c["host"] = f"{slug}.{dominio}"
        ruta = Path(f"/home/onix-{slug}/onix/nube/nube.json")
        try:
            nj = json.loads(ruta.read_text(encoding="utf-8"))
            nj.update(url_publica=f"https://{c['host']}", portal_url=url, slug=slug)
            if c.get("portal_secreto"):
                nj["portal_secreto"] = c["portal_secreto"]
            escribir(ruta, json.dumps(nj, indent=2), f"onix-{slug}")
        except (OSError, ValueError) as e:
            print(f"{slug}: no pude cambiar su nube.json ({e})")
    guardar_registro(r)
    panel = Path("/opt/onix-nube/nube.json")                # tu Ónix: ahora le pide los botones al portal nuevo
    if panel.exists():
        try:
            st = panel.stat()
            nj = json.loads(panel.read_text(encoding="utf-8"))
            if nj.get("portal_url"):
                nj["portal_url"] = url
                panel.write_text(json.dumps(nj, indent=2), encoding="utf-8")
                os.chown(panel, st.st_uid, st.st_gid)
                panel.chmod(0o600)
        except (OSError, ValueError) as e:
            print(f"Tu panel: no pude cambiar su portal ({e})")
    escribir_tunel()
    for host in [dominio] + [c["host"] for c in r["clientes"].values()]:
        ruta_dns(host, sobrescribir=True)
    for slug in sorted(r["clientes"]):
        for s in ("onix-servidor", "onix-asistente"):
            sh("systemctl", "restart", f"{s}@{slug}", revisar=False)
    for s in ("onix-portal", "onix-nube"):
        sh("systemctl", "restart", s, revisar=False)
    print(f"\nListo. El portal ya está en {url}")
    for slug, c in sorted(r["clientes"].items()):
        print(f"    {slug}: https://{c['host']}")
    print("Tu Ónix se queda en Tailscale, igual que antes. Mándale a cada cliente su dirección nueva: la de Tailscale ya no la necesita.")


def _retirar(r, slug):
    """Al dar de baja: su nombre, su dirección y las que tuvo no se le dan a nadie más (si no, alguien heredaría links
    viejos, correos o accesos guardados con esa dirección). El registro DNS sigue apuntando a nuestro propio túnel, que
    contesta 404: no queda colgando hacia un servicio ajeno (no hay «subdomain takeover»)."""
    c = (r.get("clientes") or {}).get(slug) or {}
    ret = set(r.get("retiradas") or [])
    ret |= {slug, str(c.get("host", "")).split(".")[0]} | {v.get("d") for v in c.get("viejas") or [] if v.get("d")}
    r["retiradas"] = sorted(x for x in ret if x)


def baja(a):
    slug = slug_valido(a.nombre)
    r = registro()
    if slug not in r["clientes"]:
        raise SystemExit(f"No existe {slug}")
    for s in ("onix-servidor", "onix-asistente"):
        sh("systemctl", "disable", "--now", f"{s}@{slug}", revisar=False)
    if r.get("modo") == "tailscale":
        sh("tailscale", "serve", f"--https={r['clientes'][slug]['puerto'] + 443}", "off", revisar=False)
    elif r.get("modo") == "cloudflare":
        _retirar(r, slug)
        r["clientes"].pop(slug, None)
        guardar_registro(r)
        escribir_tunel()
    else:
        (CADDY_CLIENTES / f"{slug}.caddy").unlink(missing_ok=True)
        sh("systemctl", "reload", "caddy", revisar=False)
    if a.borrar_datos:
        if input(f"Esto borra TODO lo de {slug} (grabaciones, config, claves). Escribe su nombre para seguir: ") != slug:
            raise SystemExit("No borré nada")
        sh("userdel", "--remove", f"onix-{slug}", revisar=False)
    _retirar(r, slug)
    r["clientes"].pop(slug, None)
    guardar_registro(r)
    print(f"{slug}: dado de baja" + (" y borrado" if a.borrar_datos else " (sus datos siguen en /home/onix-" + slug + ")"))


def ruta_cuentas():
    """cuentas.db: en /opt/onix/portal/ con el portal sin root; antes en /opt/onix."""
    return PORTAL_DATOS / "cuentas.db" if PORTAL_DATOS.is_dir() else BASE / "cuentas.db"


def devolver_al_portal():
    """root escribió en la base del portal (invitar, vincular_dueno): que todo siga siendo de onix-portal."""
    try:
        import pwd
        u = pwd.getpwnam(PORTAL_USUARIO)
    except KeyError:
        return
    if not PORTAL_DATOS.is_dir():
        return
    for f in PORTAL_DATOS.iterdir():
        if f.name.startswith("cuentas.db") and not f.is_symlink():
            os.chown(f, u.pw_uid, u.pw_gid)
            f.chmod(0o600)


def _db():
    import atexit
    import sqlite3
    atexit.register(devolver_al_portal)
    c = sqlite3.connect(str(ruta_cuentas()))
    c.execute("CREATE TABLE IF NOT EXISTS solicitudes (correo TEXT PRIMARY KEY, nombre TEXT, uso TEXT, nota TEXT, "
              "ip TEXT, t REAL, invitado REAL)")
    return c


def solicitudes(a):
    with _db() as c:
        filas = c.execute("SELECT correo, nombre, uso, nota, t, invitado FROM solicitudes ORDER BY t DESC").fetchall()
    if not filas:
        print("Nadie ha pedido invitación todavía.")
        return
    for correo, nombre, uso, nota, t, inv in filas:
        cuando = time.strftime("%d/%m %H:%M", time.localtime(t or 0))
        print(f"{'invitado ' if inv else 'pendiente'}  {cuando}  {correo}  ({nombre or '-'}, {uso or '-'})")
        if nota:
            print(f"           {nota}")


def cortesia_a_todos(c, dueno_slug):
    """Cortesía sin fecha a todas las cuentas que ya existen (las de la beta), menos la tuya y las que ya pagan con
    Mercado Pago. Regresa la lista de correos a los que se les puso."""
    puestas = []
    for cid, correo, slug in c.execute("SELECT id, correo, slug FROM cuentas").fetchall():
        if dueno_slug and slug == dueno_slug:
            continue
        f = c.execute("SELECT plan, estado_mp FROM cobros WHERE cuenta = ?", (cid,)).fetchone()
        if f and f[1] == "authorized" and f[0] not in (None, "", "cortesia"):
            continue                                   # ya paga: no se le toca
        if f:
            c.execute("UPDATE cobros SET plan = 'cortesia', pagado_hasta = 0, actualizada = ? WHERE cuenta = ?",
                      (time.time(), cid))
        else:
            c.execute("INSERT INTO cobros (cuenta, plan, pagado_hasta, creada, actualizada) VALUES (?, 'cortesia', 0, ?, ?)",
                      (cid, time.time(), time.time()))
        puestas.append(correo)
    return puestas


def cortesia(a):
    """Una cuenta sin cobro (familia, amigos, quien tú digas): «cortesia correo» o «cortesia correo --quitar».
    «cortesia --todos»: a todas las cuentas que ya existen (las de la beta), antes de prender el cobro."""
    with _db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS cobros (cuenta TEXT PRIMARY KEY, plan TEXT, mp_id TEXT, estado_mp TEXT, "
                  "pagado_hasta REAL, creada REAL, actualizada REAL, correo_pago TEXT, avisado TEXT, gasto_usd REAL, "
                  "gasto_t REAL)")
        if a.todos:
            puestas = cortesia_a_todos(c, (registro().get("dueno") or {}).get("slug") or "")
            for x in puestas:
                print(f"  {x}: cortesía sin fecha")
            print(f"Listo: {len(puestas)} cuentas de la beta siguen sin costo. Las nuevas desde ahora tendrán su prueba.")
            return
        if not a.correo:
            raise SystemExit("Dime el correo, o usa --todos")
    correo = a.correo.strip().lower()
    with _db() as c:
        fila = c.execute("SELECT id FROM cuentas WHERE lower(correo) = ?", (correo,)).fetchone()
        if not fila:
            raise SystemExit(f"No hay ninguna cuenta con {correo}")
        actual = c.execute("SELECT plan FROM cobros WHERE cuenta = ?", (fila[0],)).fetchone()
        if a.quitar:
            if actual and actual[0] == "cortesia":
                c.execute("UPDATE cobros SET plan = '', actualizada = ? WHERE cuenta = ?", (time.time(), fila[0]))
            print(f"{correo}: ya no tiene cortesía")
            return
        if actual:
            c.execute("UPDATE cobros SET plan = 'cortesia', pagado_hasta = 0, actualizada = ? WHERE cuenta = ?",
                      (time.time(), fila[0]))
        else:
            c.execute("INSERT INTO cobros (cuenta, plan, creada, actualizada) VALUES (?, 'cortesia', ?, ?)",
                      (fila[0], time.time(), time.time()))
    print(f"{correo}: cortesía, sin cobro")


def planes(a):
    """Cómo va cada cuenta: plan, estado y lo que lleva gastado este mes. También dice si ya se está cobrando."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import cobros as CB
    aj = CB.ajustes(BASE)
    mp = (SECRETOS / "mercadopago.json").is_file()
    print("Cobrando: " + ("sí" if aj.get("cobrar") else "no (beta)") + ", Mercado Pago: " +
          ("con llaves" if mp else "sin llaves (/opt/onix/secretos/mercadopago.json)"))
    for pid, p in aj["planes"].items():
        print(f"  {p['nombre']}: ${p['precio']} al mes, tope {p['tope_usd']} dólares de Claude")
    dueno = (registro().get("dueno") or {}).get("slug") or ""
    with _db() as c:
        c.row_factory = __import__("sqlite3").Row
        c.execute("CREATE TABLE IF NOT EXISTS cobros (cuenta TEXT PRIMARY KEY, plan TEXT, mp_id TEXT, estado_mp TEXT, "
                  "pagado_hasta REAL, creada REAL, actualizada REAL, correo_pago TEXT, avisado TEXT, gasto_usd REAL, "
                  "gasto_t REAL)")
        cuentas = c.execute("SELECT * FROM cuentas WHERE slug IS NOT NULL ORDER BY creada").fetchall()
        cobros = {r["cuenta"]: dict(r) for r in c.execute("SELECT * FROM cobros").fetchall()}
    print()
    for cu in cuentas:
        f = cobros.get(cu["id"])
        e = CB.estado_de(f, cu["creada"], aj, dueno=bool(dueno and cu["slug"] == dueno))
        gasto = f"{float((f or {}).get('gasto_usd') or 0):.2f}$" if f and f.get("gasto_t") else "-"
        print(f"{cu['correo']:<34}{e['estado']:<11}{(e['nombre'] or '-'):<12}{gasto:>8}   {e['texto']}")


def comentarios(a):
    with _db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS comentarios (id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT, nombre TEXT, "
                  "correo TEXT, ip TEXT, t REAL)")
        filas = c.execute("SELECT t, nombre, correo, texto FROM comentarios ORDER BY t DESC LIMIT 100").fetchall()
    if not filas:
        print("Todavía no hay comentarios.")
        return
    for t, nombre, correo, texto in filas:
        print(f"{time.strftime('%d/%m %H:%M', time.localtime(t or 0))}  {nombre or 'Alguien'}" + (f" <{correo}>" if correo else ""))
        print("    " + (texto or "").replace("\n", "\n    "))
        print()


def invitar(a):
    """Agrega el correo a secretos/invitados.json (el portal lo lee en cada registro) y le avisa por correo."""
    correo = a.correo.strip().lower()
    if not re.fullmatch(r"[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}", correo, re.I):
        raise SystemExit("Ese correo no se ve bien")
    ruta = SECRETOS / "invitados.json"
    try:
        inv = json.loads(ruta.read_text())
    except (OSError, ValueError):
        inv = {"correos": [], "abierto": False, "prestar_llave": True}
    lista = [str(x).strip().lower() for x in inv.get("correos") or []]
    if correo not in lista:
        lista.append(correo)
    inv["correos"] = lista
    escribir(ruta, json.dumps(inv, ensure_ascii=False, indent=2))
    # el portal corre sin root (onix-portal): escribir() lo deja 600 de root y el portal ya no lo podía leer, así que
    # para él nadie estaba invitado. Se le regresa el permiso de lectura (root:onix-portal 640)
    _para_el_portal(ruta)
    with _db() as c:
        c.execute("UPDATE solicitudes SET invitado=? WHERE correo=?", (time.time(), correo))
        fila = c.execute("SELECT nombre FROM solicitudes WHERE correo=?", (correo,)).fetchone()
    print(f"{correo}: ya puede crear su cuenta")
    if a.sin_correo:
        return
    try:
        cfg = json.loads((SECRETOS / "correo.json").read_text())
    except (OSError, ValueError):
        cfg = {}
    import correo_salida as CS
    dominio = registro().get("dominio") or "onixpin.com"
    if not CS.remitente(cfg)[1] or not cfg.get("clave"):
        print("Falta secretos/correo.json con hola@onixpin.com (ver nube/correo_salida.py): avísale tú que ya puede "
              f"entrar a https://{dominio}/registro")
        return
    nombre = ((fila[0] if fila else "") or "").split(" ")[0]
    texto, html = CS.con_marco("Ya tienes tu invitación", [
        f"Hola{(' ' + nombre) if nombre else ''},",
        "Ya puedes crear tu cuenta de Ónix. Entra con este mismo correo.",
        "También puedes entrar con Google o Apple, siempre que sea con este correo."],
        boton=("Crear mi cuenta", f"https://{dominio}/registro"),
        por_que="Te llegó porque pediste invitación a Ónix con este correo.", foto=True)
    if CS.mandar(cfg, correo, "Ya tienes tu invitación a Ónix", texto, html):
        print("Le mandé el correo con el link para registrarse.")
    else:
        print(f"No pude mandarle el correo; avísale tú: https://{dominio}/registro")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Clientes de Ónix en este servidor")
    sub = p.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("preparar"); x.add_argument("--dominio", default=""); x.add_argument("--tailscale", action="store_true")
    x.add_argument("--cloudflare", action="store_true")
    x.set_defaults(f=preparar)
    x = sub.add_parser("alta"); x.add_argument("nombre"); x.add_argument("--con-mi-llave", action="store_true"); x.add_argument("--elegida", action="store_true")
    x.add_argument("--portal", action="store_true", help="lo crea el portal: sin clave, entra con su cuenta"); x.set_defaults(f=alta)
    x = sub.add_parser("portal"); x.set_defaults(f=portal)
    x = sub.add_parser("asegurar-portal"); x.set_defaults(f=asegurar_portal)
    x = sub.add_parser("mudar"); x.add_argument("--dominio", required=True); x.set_defaults(f=mudar)
    x = sub.add_parser("llave"); x.add_argument("nombre"); g = x.add_mutually_exclusive_group(required=True)
    g.add_argument("--prestar", action="store_true"); g.add_argument("--quitar", action="store_true")
    g.add_argument("--propia", action="store_true", help="una llave de la Console solo para este cliente (se teclea sin eco)")
    x.set_defaults(f=llave)
    x = sub.add_parser("lista"); x.set_defaults(f=lista)
    x = sub.add_parser("uso", help="cuánto lleva cada cliente en la API de Claude este mes"); x.set_defaults(f=uso)
    x = sub.add_parser("actualizar"); x.set_defaults(f=actualizar)
    x = sub.add_parser("servir"); x.set_defaults(f=servir)
    x = sub.add_parser("direccion"); x.add_argument("nombre"); x.add_argument("nueva"); x.set_defaults(f=direccion)
    x = sub.add_parser("baja"); x.add_argument("nombre"); x.add_argument("--borrar-datos", action="store_true")
    x.set_defaults(f=baja)
    x = sub.add_parser("solicitudes"); x.set_defaults(f=solicitudes)
    x = sub.add_parser("comentarios"); x.set_defaults(f=comentarios)
    x = sub.add_parser("cortesia", help="una cuenta sin cobro (o --todos: todas las que ya existen)")
    x.add_argument("correo", nargs="?", default=""); x.add_argument("--quitar", action="store_true")
    x.add_argument("--todos", action="store_true")
    x.set_defaults(f=cortesia)
    x = sub.add_parser("planes", help="el plan de cada cuenta y si ya se cobra"); x.set_defaults(f=planes)
    x = sub.add_parser("invitar"); x.add_argument("correo"); x.add_argument("--sin-correo", action="store_true")
    x.set_defaults(f=invitar)
    a = p.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Córrelo con sudo")
    a.f(a)
