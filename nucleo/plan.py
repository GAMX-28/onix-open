"""El plan de esta Ónix (solo clientes de GAMZ): si puede pensar y cuánto lleva de lo que incluye su plan este mes.

- En la nube del cliente: le pregunta a su portal (/api/plan, firmado con el secreto que comparten) y le manda lo que
  lleva gastado este mes (su nube más sus compus). Lo guarda en plan.json y lo vuelve a preguntar cada 10 minutos.
- En sus compus: la nube se lo manda en la respuesta de cada latido (eventos.py lo guarda con poner()).
- La Ónix de Alex (no es cliente) nunca tiene plan ni tope.

Si el portal no contesta, se usa lo último guardado (hasta 3 días) y si no hay nada, deja pensar: un portal caído
no apaga la Ónix de nadie.
"""
import hmac
import json
import logging
import os
import sqlite3
import threading
import time
import urllib.parse
import urllib.request

from nucleo import gasto_claude as GC
from nucleo import llave_gamz as LG
from nucleo import rutas

log = logging.getLogger("onix")
ARCHIVO = "plan.json"
CADA = 600                 # cada cuánto se le vuelve a preguntar al portal
VIGENCIA = 3 * 86400       # lo guardado sirve hasta 3 días si el portal no contesta
PORTAL_LOCAL = "http://127.0.0.1:8700"
_cache = {"t": 0.0, "v": None}
_candado = threading.Lock()
_preguntando = threading.Event()


def _en_nube():
    return bool(os.environ.get("ONIX_NUBE"))


def _portal():
    try:
        d = json.loads((rutas.DATOS / "nube" / "nube.json").read_text(encoding="utf-8"))
        if d.get("portal_url") and d.get("slug") and d.get("portal_secreto"):
            return d["portal_url"].rstrip("/"), d["slug"], d["portal_secreto"]
    except (OSError, ValueError):
        pass
    return None


def gasto_compus():
    """Lo que mandaron las compus en su último latido de este mes (gasto_usd_mes)."""
    t = time.localtime()
    inicio_mes = time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))
    total = 0.0
    try:
        with sqlite3.connect(str(rutas.DATOS / "nube" / "nube.db"), timeout=5) as db:
            for disp, cuando, texto in db.execute("SELECT * FROM latidos").fetchall():
                if disp in ("pc", "segunda") and float(cuando or 0) >= inicio_mes:
                    total += float((json.loads(texto) or {}).get("gasto_usd_mes") or 0)
    except Exception:
        pass
    return round(total, 4)


def compus_conectadas():
    """Cuántas compus tiene conectadas esta Ónix (sin las que quitó): para enseñarlo en Tu cuenta."""
    try:
        with sqlite3.connect(str(rutas.DATOS / "nube" / "nube.db"), timeout=5) as db:
            ids = [r[0] for r in db.execute("SELECT id FROM compus").fetchall()]
            r = db.execute("SELECT valor FROM compartido WHERE clave = 'compus_conf'").fetchone()
        quitadas = (json.loads(r[0]) or {}).get("quitadas") or {} if r else {}
        return sum(1 for i in ids if i not in quitadas)
    except Exception:
        return None


def dispositivos_abiertos():
    """En cuántos dispositivos tiene la app abierta (confirmados, sesiones vivas): para enseñarlo en Tu cuenta."""
    try:
        with sqlite3.connect(str(rutas.DATOS / "nube" / "nube.db"), timeout=5) as db:
            ahora = time.time()
            filas = db.execute("SELECT sid, disp FROM sesiones_app WHERE vence > ? AND COALESCE(ultima, creada) >= ? "
                               "AND COALESCE(pendiente, 0) = 0", (ahora, ahora - 14 * 86400)).fetchall()
        return len({d or ("sid:" + (s or "")) for s, d in filas})
    except Exception:
        return None


def gasto_total():
    return round(GC.del_mes() + (gasto_compus() if _en_nube() else 0.0), 4)


def _preguntar_portal(gasto):
    """POST /api/plan firmado. Primero por dentro (127.0.0.1, sin Cloudflare) y luego por la dirección pública."""
    p = _portal()
    if not p:
        return None
    url, slug, sec = p
    u = urllib.parse.urlparse(url)
    caminos = [(url, None)]
    if u.scheme == "https" and (u.hostname or "") not in ("127.0.0.1", "localhost") and not u.port:
        caminos.insert(0, (PORTAL_LOCAL, u.hostname))
    cuerpo = json.dumps({"gasto_usd": gasto, "compus": compus_conectadas(),
                         "dispositivos": dispositivos_abiertos()}).encode()
    for base, host in caminos:
        ts = str(int(time.time()))
        h = {"Content-Type": "application/json", "User-Agent": "OnixNube/1 (+https://onixpin.com)",
             "X-Onix-Slug": slug, "X-Onix-Ts": ts,
             "X-Onix-Firma": hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest()}
        if host:
            h["Host"], h["X-Forwarded-Proto"] = host, "https"
        try:
            req = urllib.request.Request(base + "/api/plan", cuerpo, h, method="POST")
            with urllib.request.urlopen(req, timeout=8) as r:
                d = json.loads(r.read() or b"{}")
            if isinstance(d, dict) and d.get("ok") and d.get("estado"):
                return d
        except Exception as e:
            log.info("Plan, portal por %s: %s", "dentro" if host else "fuera", e.__class__.__name__)
    return None


def _limpio(d):
    tope = d.get("tope_usd")
    try:
        tope = float(tope) if tope is not None else None
    except (TypeError, ValueError):
        tope = None
    return {"estado": str(d.get("estado") or "")[:20], "plan": str(d.get("plan") or "")[:20],
            "nombre": str(d.get("nombre") or "")[:40], "tope_usd": tope, "limitada": bool(d.get("limitada")),
            "texto": str(d.get("texto") or "")[:200], "cuenta_url": str(d.get("cuenta_url") or "")[:200],
            "compus": int(d["compus"]) if str(d.get("compus") or "").isdigit() else None,
            "dispositivos": int(d["dispositivos"]) if str(d.get("dispositivos") or "").isdigit() else None,
            "gasto_usd": float(d.get("gasto_usd") or 0), "t": time.time()}


def poner(d):
    """Guarda el plan (del portal en la nube, o el que la nube le mandó a esta compu en su latido)."""
    if not isinstance(d, dict) or not d.get("estado"):
        return
    v = _limpio(d)
    with _candado:
        _cache.update(t=time.time(), v=v)
        try:
            rutas.dato(ARCHIVO).write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def guardado():
    """Lo último que se supo (memoria o plan.json), si tiene menos de 3 días. Sin red."""
    v = _cache.get("v")
    if not v:
        try:
            v = json.loads(rutas.dato(ARCHIVO).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            v = None
    if isinstance(v, dict) and time.time() - float(v.get("t") or 0) < VIGENCIA:
        return v
    return None


def refrescar():
    """Le pregunta al portal (solo en la nube). True si contestó."""
    gasto = gasto_total()
    d = _preguntar_portal(gasto)
    if d:
        poner({**d, "gasto_usd": gasto})
        return True
    _cache["t"] = time.time() - CADA + 120       # no contestó: vuelve a intentar en 2 minutos, no en cada pregunta
    return False


def _refrescar_en_fondo():
    if _preguntando.is_set():
        return
    _preguntando.set()

    def correr():
        try:
            refrescar()
        finally:
            _preguntando.clear()
    threading.Thread(target=correr, daemon=True, name="plan").start()


def estado():
    """El plan de esta Ónix o None (no es de un cliente, o nunca se ha sabido: entonces no se limita nada)."""
    if not LG.es_cliente():
        return None
    if _en_nube() and time.time() - _cache["t"] > CADA:
        if guardado() is None and not _cache["t"]:
            refrescar()                           # la primera vez sí se espera (8 s cuando mucho)
        else:
            _refrescar_en_fondo()
    return guardado()


def para_compus():
    """Lo que la nube le manda a sus compus en la respuesta del latido (sin red: lo guardado)."""
    try:
        if not LG.es_cliente():
            return None
        v = guardado()
        if _en_nube() and (not v or time.time() - float(v.get("t") or 0) > CADA):
            _refrescar_en_fondo()
        return v
    except Exception:
        return None


def bloqueo(pesado=True):
    """El texto para el usuario si ahorita no puede pensar, o None. pesado=False (resúmenes de clases, notas): solo se
    frena si no tiene plan; pesado=True (platicar, tareas, proyectos): también si ya usó lo que incluye su plan."""
    try:
        v = estado()
    except Exception as e:
        log.warning("Plan: %s", e)
        return None
    if not v:
        return None
    donde = v.get("cuenta_url") or "onixpin.com/cuenta"
    if v.get("limitada"):
        return (f"Tu Ónix no tiene un plan activo, así que no puedo pensar. Todo lo tuyo sigue guardado. Escoge tu plan "
                f"en {donde} y en cuanto se confirme el pago sigo.")
    tope = v.get("tope_usd")
    if pesado and tope:
        gasto = max(gasto_total(), float(v.get("gasto_usd") or 0))
        if gasto >= float(tope):
            extra = "" if v.get("plan") == "pro" or v.get("estado") in ("cortesia", "libre") else \
                f" Si lo necesitas antes, cambia a Pro en {donde}; el cambio es al momento."
            return ("Ya usaste lo que incluye tu plan este mes. Lo ligero sigue (los resúmenes de clases y tus notas); "
                    "lo demás vuelve el día 1." + extra)
    return None
