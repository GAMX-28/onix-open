"""Tus compus: cuantas quieras (la PC, la Mac mini, la MacBook...), todas con el mismo Ónix y una sola nube.

Cada instalación tiene un id estable (~/.onix/compu.json) y cada 15 s le dice a la nube quién es y qué puede hacer
(POST /api/compu). La nube guarda la lista y decide quién atiende: la primera prendida según el orden que pongas en la
app (App › Tus compus); si no tocas nada, tu PC con Windows primero y luego las Macs por antigüedad, como antes. La
que atiende late como «pc» (así la app del cel, el Pin y el Atajo le llegan a ella sin cambiar nada) y es la única
que suena las alarmas. Las demás quedan de relevo, en ese orden. Con todas apagadas, la nube, como siempre.

Agregar una compu: App › Tus compus › Agregar compu da un código de 6 números (10 min, un solo uso). En la compu
nueva: bash VINCULAR_COMPU.command <dirección> <código> (Mac) o VINCULAR_COMPU.bat (Windows). La nube le da su
dirección, su token y tus ajustes que no son de esta compu (avisos, Pushover, tu nombre, la llave del Pin...), por
https o por Tailscale; nunca pasan por el chat ni por un log. Ver docs/compus.md.
"""
import json
import logging
import os
import platform
import re
import secrets
import shutil
import sys
import time
import unicodedata
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "compu.json"

# lo de tu config.json que es tuyo y no de una compu: lo que una compu nueva baja al vincularse. Lo de la compu
# (posición de la isla, tamaño, micrófono, segunda_compu) no viaja.
COMPARTIBLES = ("usuario", "nombre", "voz", "velocidad_voz", "habla", "hablar", "tono", "escuela", "negocio", "ciudad",
                "modulos", "pushover", "ntfy", "push_web", "canvas", "bland", "importantes", "modelo_resumenes",
                "modelo_rapido", "modelo_corregir", "grabaciones_en", "avisos_uso", "resumen_manana")
_PIN_COMPARTIBLE = ("token", "puerto", "activo")         # el resto del Pin (su IP, el Wi-Fi) es de cada compu
_NUBE_COMPARTIBLE = ("url", "token", "escritorio_remoto")

_cache_cap = {"t": 0.0, "d": {}}


def mi_compu():
    """{"id", "alta"}: quién soy, igual entre reinicios (un id nuevo solo si se borra ~/.onix/compu.json)."""
    try:
        d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        if isinstance(d, dict) and re.fullmatch(r"[a-f0-9]{10}", str(d.get("id") or "")):
            return d
    except (OSError, ValueError):
        pass
    d = {"id": secrets.token_hex(5), "alta": time.time()}
    try:
        ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO.write_text(json.dumps(d), encoding="utf-8")
    except OSError as e:
        log.warning("Compus: no pude guardar mi id (%s)", e)
    return d


def sistema():
    return "mac" if sys.platform == "darwin" else "windows" if sys.platform == "win32" else "linux"


def capacidades():
    """Qué puede hacer esta compu (para decidir quién graba, quién edita videos...). Se revisa cada 10 min."""
    if time.time() - _cache_cap["t"] < 600 and _cache_cap["d"]:
        return _cache_cap["d"]
    import importlib.util
    d = {"ffmpeg": bool(shutil.which("ffmpeg")),
         "whisper": importlib.util.find_spec("faster_whisper") is not None,
         "gpu": bool(shutil.which("nvidia-smi")) or (sys.platform == "darwin" and platform.machine() == "arm64")}
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        d["whatsapp"] = bool(local) and (Path(local) / "WhatsApp").exists() or bool(shutil.which("WhatsApp"))
    elif sys.platform == "darwin":
        d["whatsapp"] = Path("/Applications/WhatsApp.app").exists()
    _cache_cap.update(t=time.time(), d=d)
    return d


def registro(extra=None, version=""):
    """Lo que va en cada latido de /api/compu."""
    from nucleo import eventos as EV
    yo = mi_compu()
    extra = dict(extra or {})
    return {"id": yo["id"], "alta": yo.get("alta"), "equipo": EV.nombre_equipo(), "sistema": sistema(),
            "version": version or extra.get("version") or "", "capacidades": capacidades(),
            **{k: extra[k] for k in ("ts_ip", "pin_cerca", "pin_rssi", "pin_visto", "uso") if k in extra}}


def ajustes_para_compartir(cfg):
    """De tu config.json, lo que una compu nueva debe tener igual. Vacío si no hay nada."""
    cfg = cfg or {}
    d = {k: cfg[k] for k in COMPARTIBLES if k in cfg and cfg[k] not in (None, "", {}, [])}
    pin = {k: (cfg.get("pin") or {}).get(k) for k in _PIN_COMPARTIBLE if (cfg.get("pin") or {}).get(k) not in (None, "")}
    if pin.get("token"):
        d["pin"] = pin
    nube = {k: (cfg.get("nube") or {}).get(k) for k in _NUBE_COMPARTIBLE if (cfg.get("nube") or {}).get(k)}
    if nube.get("url") and nube.get("token"):
        d["nube"] = nube
    return d


def aplicar_ajustes(cfg, ajustes):
    """Junta los ajustes compartidos en el config de esta compu. Lo que ya tiene esta compu de lo suyo se respeta;
    los de avisos y llaves se completan (dict con dict) sin borrar nada. Regresa la lista de lo que cambió."""
    cambios = []
    for k, v in (ajustes or {}).items():
        if k not in COMPARTIBLES and k not in ("pin", "nube"):
            continue                                  # una nube rara no mete otras llaves al config
        actual = cfg.get(k)
        if isinstance(v, dict):
            nuevo = {**(actual if isinstance(actual, dict) else {}), **v}
        else:
            nuevo = v if actual in (None, "", [], {}) else actual
        if nuevo != actual:
            cfg[k] = nuevo
            cambios.append(k)
    return cambios


# ------------------------------------------------------------------ las demás compus
def _n(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def lista():
    """Las compus que conoce tu nube (prendidas primero, en el orden de quién atiende). [] sin nube."""
    from nucleo import eventos as EV
    d = EV.pedir("/api/pc", espera=5)
    if not isinstance(d, dict):
        return []
    return [c for c in (d.get("compus") or []) if isinstance(c, dict)]


def buscar(nombre, compus):
    """La compu que más se parece a lo que dijiste («la Mac mini», «la MacBook», «la PC»). None si no hay."""
    q = _n(nombre)
    for quitar in ("mi ", "la ", "el ", "tu ", "compu ", "computadora "):
        q = q.removeprefix(quitar) if q.startswith(quitar) else q
    if not q:
        return None
    for c in compus:
        if _n(c.get("nombre")) == q or c.get("id") == nombre:
            return c
    for c in compus:
        nom = _n(c.get("nombre"))
        if q in nom or (nom and nom in q):
            return c
    if q in ("pc", "windows"):
        return next((c for c in compus if c.get("sistema") == "windows"), None)
    if q == "mac":
        return next((c for c in compus if c.get("sistema") == "mac"), None)
    return None


def describir(compus):
    """Para el chat: «Mac mini (atiende ahorita), PC (apagada)...»."""
    if not compus:
        return "No tengo compus registradas todavía (se registran solas al actualizar Ónix en cada una)."
    partes = []
    for c in compus:
        estado = "atiende ahorita" if c.get("atiende") else ("prendida" if c.get("en_linea") else "apagada")
        partes.append(f"{c.get('nombre') or 'Compu'} ({estado})")
    return "Tus compus: " + ", ".join(partes) + "."


def mandar_orden(compu, texto, token, puerto=8766, desde="nube", espera=58, fuera=False):
    """Le pasa una orden a otra compu por Tailscale, con la llave de la casa (la misma del Pin). (ok, respuesta)."""
    import urllib.request
    from nucleo import nube_segura as NS
    from nucleo.pin import _de_confianza
    ip = compu.get("ts_ip") or compu.get("ip")
    if not ip or not _de_confianza(ip):
        return False, f"No le llego a {compu.get('nombre') or 'esa compu'} por Tailscale."
    req = urllib.request.Request(f"http://{ip}:{puerto}/cel/texto", method="POST",
                                 data=json.dumps({"texto": texto, "desde": desde, "fuera": bool(fuera)}).encode("utf-8"),
                                 headers={"X-Onix-Token": token or "", "Content-Type": "application/json"})
    try:
        with NS.abrir(req, timeout=espera) as r:
            return True, r.read().decode("utf-8", "ignore")
    except Exception as e:
        return False, f"{compu.get('nombre') or 'Esa compu'} no contestó ({e.__class__.__name__})."


def actualizar_con_git(raiz):
    """La Mac (o cualquier compu que corre Ónix desde su carpeta de GitHub): baja la versión nueva con git. Solo si no
    tienes cambios a medio hacer en los archivos de Ónix (si los hay, no los pisa y te lo dice). (ok, texto)."""
    import subprocess
    raiz = Path(raiz)
    if not (raiz / ".git").exists():
        return False, "Esta compu no tiene Ónix desde GitHub; actualízala con su instalador"

    def git(*a, espera=120):
        return subprocess.run(["git", *a], cwd=str(raiz), capture_output=True, text=True, timeout=espera)
    try:
        if git("fetch", "--quiet", "origin").returncode != 0:
            return False, "No pude bajar la versión nueva (¿internet o permiso de GitHub?)"
        cambios = [x for x in git("status", "--porcelain", "--untracked-files=no").stdout.splitlines() if x.strip()]
        if cambios:
            return False, f"Hay {len(cambios)} archivos de Ónix cambiados en esta compu; no los piso. Revísalos primero"
        rama = (git("rev-parse", "--abbrev-ref", "origin/HEAD").stdout.strip() or "origin/main")
        if git("merge", "--ff-only", rama).returncode != 0:
            return False, "La versión de esta compu se separó de la de GitHub; actualízala a mano"
    except Exception as e:
        return False, f"No pude actualizar ({e.__class__.__name__})"
    req = raiz / "requirements.txt"
    venv = raiz / ".venv" / "bin" / "python"
    if req.exists() and venv.exists() and sys.platform == "darwin":
        try:                                           # lo nuevo que pida (sin tocar lo que ya está)
            filtro = [x.split("#")[0].strip() for x in req.read_text(encoding="utf-8").splitlines()]
            filtro = [x for x in filtro if x and not x.lower().startswith(("piper-tts", "vosk", "-"))]
            subprocess.run([str(venv), "-m", "pip", "install", "-q", *filtro], cwd=str(raiz), capture_output=True,
                           timeout=900)
        except Exception as e:
            log.info("Actualizar: pip (%s)", e)
    return True, "Listo, ya tiene la última versión; se reinicia"


def nube_con_lista():
    """¿La nube de esta compu ya lleva la lista de compus (contestó /api/compu)? Entonces el túnel va con mi id."""
    from nucleo import eventos as EV
    s = EV._subidor
    return bool(s and s.registro)
