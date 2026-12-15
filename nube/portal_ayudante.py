"""El ayudante de root del portal: lo único que el portal (que ya corre como el usuario onix-portal, sin privilegios)
necesita de root es dar de alta y de baja la Ónix de una cuenta (nube/clientes.py alta/baja: crea el usuario de Linux,
sus servicios y su dirección). Este proceso corre como root, escucha en un socket UNIX que solo el grupo onix-portal
puede abrir, y acepta exactamente estas operaciones:

    {"op": "alta", "slug": "ana", "prestar": true}     clientes.py alta ana [--con-mi-llave] --portal
    {"op": "baja", "slug": "ana"}                      clientes.py baja ana --borrar-datos   (pide confirmar el nombre)
    {"op": "direccion", "slug": "ana", "nueva": "ana-lopez"}   clientes.py direccion ana ana-lopez (su subdominio)
    {"op": "hola"}                                     para revisar que está vivo

Reglas: el slug pasa por la misma regla de clientes.py (minúsculas, 3 a 22) y además: alta solo si no existe, baja solo
si existe y nunca la Ónix de Alex («dueno»). Nunca hay shell: clientes.py se llama con una lista de argumentos fija.
Solo contesta a quien se conecta con el usuario onix-portal (o root), lo revisa con SO_PEERCRED. Tope de altas y bajas
por hora (si alguien se metiera al portal no podría dar de baja a todos de golpe). Cada operación queda en el log.

    python3 portal_ayudante.py            (lo deja corriendo el servicio onix-portal-ayudante)
"""
import json
import logging
import os
import pwd
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

BASE = Path(os.environ.get("ONIX_BASE") or "/opt/onix")
REGISTRO = BASE / "clientes.json"
CLIENTES_PY = Path(os.environ.get("ONIX_CLIENTES_PY") or Path(__file__).resolve().parent / "clientes.py")
SOCKET = Path(os.environ.get("ONIX_AYUDANTE_SOCKET") or "/run/onix-portal-ayudante/ayudante.sock")
USUARIO = os.environ.get("ONIX_PORTAL_USUARIO") or "onix-portal"
SLUG = re.compile(r"[a-z][a-z0-9-]{1,20}[a-z0-9]")
TOPES = {"alta": (20, 3600), "baja": (5, 3600), "direccion": (10, 3600)}     # cuántas por ventana de segundos
ESPERA = {"alta": 600, "baja": 900, "direccion": 120}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("onix-portal-ayudante")
_candado = threading.Lock()                          # una operación a la vez
_hechas = {"alta": [], "baja": [], "direccion": []}


def _uids_permitidos():
    uids = {0}
    try:
        uids.add(pwd.getpwnam(USUARIO).pw_uid)
    except KeyError:
        pass
    extra = os.environ.get("ONIX_AYUDANTE_UIDS")       # solo para pruebas
    if extra:
        uids |= {int(x) for x in extra.split(",") if x.strip().isdigit()}
    return uids


def _registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"clientes": {}}


def _tope(op):
    n, ventana = TOPES[op]
    ahora = time.time()
    _hechas[op] = [t for t in _hechas[op] if ahora - t < ventana]
    return len(_hechas[op]) >= n


def atender(pedido):
    """Revisa y hace una operación. Regresa {"ok": bool, "error": str}. Sin efectos si algo no cuadra."""
    if not isinstance(pedido, dict):
        return {"ok": False, "error": "pedido raro"}
    op = pedido.get("op")
    if op == "hola":
        return {"ok": True}
    if op not in ("alta", "baja", "direccion"):
        return {"ok": False, "error": "operación no permitida"}
    slug = pedido.get("slug")
    if not isinstance(slug, str) or not SLUG.fullmatch(slug):
        return {"ok": False, "error": "nombre inválido"}
    nueva = pedido.get("nueva")
    if op == "direccion":
        try:
            import direcciones as DI
        except ImportError:
            from nube import direcciones as DI
        if not isinstance(nueva, str) or DI.motivo(nueva):
            return {"ok": False, "error": "dirección inválida"}
    with _candado:
        r = _registro()
        clientes = r.get("clientes") or {}
        if (r.get("dueno") or {}).get("slug") == slug:
            return {"ok": False, "error": "esa Ónix no se toca desde el portal"}
        if op == "alta" and slug in clientes:
            return {"ok": False, "error": "ya existe"}
        if op in ("baja", "direccion") and slug not in clientes:
            return {"ok": False, "error": "no existe"}
        if _tope(op):
            log.warning("Tope de %s por hora alcanzado; no hice %s %s", op, op, slug)
            return {"ok": False, "error": "demasiadas por ahora, intenta más tarde"}
        if op == "direccion":
            args, entrada = [sys.executable, str(CLIENTES_PY), "direccion", slug, nueva], None
        elif op == "alta":
            args = [sys.executable, str(CLIENTES_PY), "alta", slug] + (["--con-mi-llave"] if pedido.get("prestar") is True
                                                                         else []) + (["--elegida"] if pedido.get("elegida") is True
                                                                                     else []) + ["--portal"]
            entrada = None
        else:
            args = [sys.executable, str(CLIENTES_PY), "baja", slug, "--borrar-datos"]
            entrada = slug + "\n"                    # clientes.py pide escribir el nombre para borrar
        _hechas[op].append(time.time())
        log.info("Portal pidió %s de %s", op, slug)
        try:
            p = subprocess.run(args, input=entrada, capture_output=True, text=True, timeout=ESPERA[op])
        except subprocess.TimeoutExpired:
            log.error("%s de %s tardó demasiado", op, slug)
            return {"ok": False, "error": "tardó demasiado"}
        if p.returncode != 0:
            log.error("%s de %s falló: %s", op, slug, (p.stderr or p.stdout)[-600:])
            return {"ok": False, "error": "falló"}
        log.info("%s de %s: listo", op, slug)
        return {"ok": True}


def _quien(conexion):
    try:
        datos = conexion.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", datos)
        return uid
    except OSError:
        return None


def _atender_conexion(conexion):
    with conexion:
        conexion.settimeout(10)
        uid = _quien(conexion)
        if uid not in _uids_permitidos():
            log.warning("Me habló alguien que no es el portal (uid %s): no contesto", uid)
            return
        datos = b""
        try:
            while not datos.endswith(b"\n") and len(datos) < 4096:
                trozo = conexion.recv(1024)
                if not trozo:
                    break
                datos += trozo
        except OSError:
            return
        try:
            pedido = json.loads(datos.decode("utf-8") or "null")
        except (ValueError, UnicodeDecodeError):
            pedido = None
        conexion.settimeout(None)
        resp = atender(pedido)
        try:
            conexion.sendall((json.dumps(resp) + "\n").encode())
        except OSError:
            pass


def servir(ruta=SOCKET):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    try:
        ruta.unlink()
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    viejo = os.umask(0o117)                          # el socket nace 660 (root y el grupo del portal)
    try:
        s.bind(str(ruta))
    finally:
        os.umask(viejo)
    os.chmod(ruta, 0o660)
    s.listen(8)
    log.info("Ayudante del portal escuchando en %s", ruta)
    while True:
        c, _ = s.accept()
        threading.Thread(target=_atender_conexion, args=(c,), daemon=True).start()


def pedir(pedido, ruta=SOCKET, espera=1000):
    """Del lado del portal: manda un pedido y regresa la respuesta ({"ok", "error"})."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(espera)
    try:
        s.connect(str(ruta))
        s.sendall((json.dumps(pedido) + "\n").encode())
        datos = b""
        try:
            while not datos.endswith(b"\n"):
                trozo = s.recv(4096)
                if not trozo:
                    break
                datos += trozo
        except ConnectionResetError:                 # no le contestó (no es el portal): sin respuesta
            datos = b""
    finally:
        s.close()
    try:
        r = json.loads(datos.decode("utf-8") or "null")
    except (ValueError, UnicodeDecodeError):
        r = None
    return r if isinstance(r, dict) else {"ok": False, "error": "el ayudante no contestó"}


if __name__ == "__main__":
    if os.geteuid() != 0 and not os.environ.get("ONIX_AYUDANTE_PRUEBA"):
        raise SystemExit("Córrelo como root (lo deja corriendo el servicio onix-portal-ayudante)")
    servir()
