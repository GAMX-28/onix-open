"""Uso restante de tu plan de Claude (sesión de 5 h y semana).

Usa el mismo token con el que Claude Code inició sesión en tu PC
(%USERPROFILE%\\.claude\\.credentials.json) y el endpoint que usa el propio
Claude Code para /usage. No es una API documentada: si Anthropic la cambia,
el panel solo muestra "—" y todo lo demás sigue funcionando.
"""
import json
import math
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://api.anthropic.com/api/oauth/usage"
import logging
import os

log = logging.getLogger("onix")
CREDENCIALES = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")) / ".credentials.json"
CACHE = Path.home() / ".onix" / "uso.json"


def leer_cache():
    """El último uso que sí leímos, guardado en disco. Para mostrarlo al instante al arrancar."""
    try:
        d = json.loads(CACHE.read_text(encoding="utf-8"))
    except Exception:
        return None
    return al_dia(d)


def al_dia(d):
    """Una ventana (5 h o semana) cuya hora de reinicio ya pasó va en 0: antes la isla seguía con el % de antes
    hasta la siguiente consulta."""
    if not isinstance(d, dict):
        return d
    ahora = time.time()
    for k in ("sesion", "semana", "modelo"):
        b = d.get(k)
        if isinstance(b, dict) and b.get("reinicia") and float(b["reinicia"]) < ahora - 30:
            d[k] = {**b, "usado": 0, "reinicia": None}
    return d


def guardar_cache(datos):
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(datos), encoding="utf-8")
    except Exception:
        pass


def _token():
    try:
        datos = json.loads(CREDENCIALES.read_text(encoding="utf-8"))
        return datos["claudeAiOauth"]["accessToken"]
    except Exception:
        pass
    import sys
    if sys.platform == "darwin":              # en la Mac Claude Code lo guarda en el Llavero, no en un archivo
        try:
            import subprocess
            r = subprocess.run(["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0 and r.stdout.strip():
                return json.loads(r.stdout.strip())["claudeAiOauth"]["accessToken"]
        except Exception:
            pass
    return None


def hay_sesion():
    """¿Hay sesión de Claude Code en esta compu? (sin leer el token). En la Mac vive en el Llavero."""
    if CREDENCIALES.exists():
        return True
    import sys
    if sys.platform == "darwin":
        try:
            import subprocess
            r = subprocess.run(["security", "find-generic-password", "-s", "Claude Code-credentials"],
                               capture_output=True, timeout=10)      # sin -w: solo dice si está, no la saca
            return r.returncode == 0
        except Exception:
            pass
    return False


def _bloque(b):
    if not isinstance(b, dict) or b.get("utilization") is None:
        return None
    reinicio = None
    if b.get("resets_at"):
        try:
            reinicio = datetime.fromisoformat(b["resets_at"].replace("Z", "+00:00"))
        except ValueError:
            pass
    ts = reinicio.astimezone(timezone.utc).timestamp() if reinicio else None
    # Anthropic manda la hora con segundos (…:09:59) y en su página la redondea hacia arriba (1:10 p.m.); la isla
    # cortaba los segundos y decía 1:09. Se sube al minuto cerrado aquí, para la isla, la app y el Pin a la vez
    if ts:
        ts = math.ceil(ts / 60) * 60
    return {"usado": round(float(b["utilization"])), "reinicia": ts}


def leer_uso():
    """Regresa {'sesion': {...}|None, 'semana': {...}|None, 'error': str|None}."""
    token = _token()
    if not token:
        return {"sesion": None, "semana": None, "error": "Inicia sesión en Claude Code"}
    req = urllib.request.Request(
        URL,
        headers={
            "Authorization": f"Bearer {token}",
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "onix/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code != 429:                       # el 429 es normal (Anthropic limita la consulta): no ensucia el log
            log.warning("Uso de Claude: HTTP %s %s", e.code, e.read()[:200])
        if e.code == 429:
            try:
                espera = int(e.headers.get("Retry-After") or 60)
            except ValueError:
                espera = 60
            espera = max(30, min(espera, 900))
            return {"sesion": None, "semana": None, "error": f"Límite de consultas, reintento en {espera} s",
                    "reintentar": espera}
        if e.code == 401:
            return {"sesion": None, "semana": None, "error": "Abre Claude Code para refrescar tu sesión"}
        return {"sesion": None, "semana": None, "error": f"Sin datos ({e.code})"}
    except Exception as e:
        log.warning("Uso de Claude: %s", e)
        return {"sesion": None, "semana": None, "error": "Sin conexión"}
    # límite semanal por modelo (seven_day_fable, seven_day_opus, ...): toma el más usado
    modelo, etiqueta = None, None
    for clave, valor in datos.items():
        if clave.startswith("seven_day_") and clave not in ("seven_day_oauth_apps",):
            bloque = _bloque(valor)
            if bloque and (modelo is None or bloque["usado"] > modelo["usado"]):
                modelo, etiqueta = bloque, clave.removeprefix("seven_day_").replace("_", " ").title()
    resultado = {
        "sesion": _bloque(datos.get("five_hour")),
        "semana": _bloque(datos.get("seven_day")),
        "modelo": modelo,
        "modelo_nombre": etiqueta,
        "error": None,
    }
    resultado["t"] = time.time()           # de cuándo es el dato (la isla avisa si ya está viejo)
    guardar_cache(resultado)  # para mostrarlo al instante la próxima vez
    return resultado


def resumen_para_ti():
    """«¿Cómo va mi uso de Claude?» sin preguntarle a Claude: lo mismo que enseña la carátula, en segunda persona."""
    from nucleo.al_cel import cuando, duracion
    datos = leer_cache() or {}
    if not datos:
        return "Todavía no tengo tu uso de Claude, se actualiza solo cada pocos minutos"
    partes = []
    for clave, titulo in (("sesion", "de tu sesión de 5 horas"), ("semana", "de la semana")):
        b = datos.get(clave)
        if b:
            t = f"{b['usado']}% {titulo}"
            if b.get("reinicia"):
                t += f", se reinicia {cuando(b['reinicia'])}"
            partes.append(t)
    if not partes:
        return "Todavía no tengo tu uso de Claude, se actualiza solo cada pocos minutos"
    texto = "Llevas " + "; y ".join(partes)
    try:
        edad = time.time() - CACHE.stat().st_mtime
        if edad > 300:
            texto += f" (dato de hace {duracion(edad)})"
    except (OSError, NameError):
        pass
    return texto
