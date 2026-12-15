"""Ónix para Claude de escritorio y Claude Code (MCP por stdio).

Claude lo arranca solo (lo registra instalar_mcp.py). Presentarse y decir qué herramientas tiene lo contesta aquí
mismo, al instante (así Claude nunca dice «Ónix no se pudo conectar» aunque tu nube tarde, Tailscale apenas esté
prendiendo o Ónix se esté reiniciando). Solo cuando usas una herramienta se la pasa a tu nube de Ónix (/api/mcp,
con el token de nube_conexion.json), y si no contesta a la primera lo vuelve a intentar. Así funciona igual con tu
PC prendida o no. Solo usa la librería estándar.

No escribe NADA en la salida que no sea la respuesta (Claude lee la salida como el canal de mensajes).
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
try:
    from nucleo import mcp_onix as LOCAL           # solo librería estándar: presentarse y la lista de herramientas
except Exception:
    LOCAL = None
try:
    from nucleo import nube_segura as NS           # por http solo por Tailscale (si no está, por http no sale nada)
except Exception:
    NS = None


def _abrir(req, timeout):
    """Como urlopen, pero la llave de tu nube por http solo sale por Tailscale (nucleo/nube_segura.py)."""
    if NS is not None:
        return NS.abrir(req, timeout=timeout)
    if not req.full_url.startswith("https://"):
        raise RuntimeError("Sin nucleo/nube_segura.py no le mando la llave de tu nube por http")
    return urllib.request.urlopen(req, timeout=timeout)


def _destino():
    """(url, token) de tu nube: config.json > nube, o nube_conexion.json (igual que nucleo/eventos.py)."""
    for nombre, saca in (("config.json", lambda d: d.get("nube") or {}), ("nube_conexion.json", lambda d: d)):
        try:
            d = saca(json.loads((AQUI / nombre).read_text(encoding="utf-8-sig")))
        except (OSError, ValueError):
            continue
        if d.get("url") and d.get("token"):
            return d["url"].rstrip("/"), d["token"]
    return None, None


def _error(mid, texto):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": texto}}


def pasar(mensaje, url, token):
    """Una petición (o una lista): lo que no es usar una herramienta se contesta aquí; lo demás va a tu nube."""
    if isinstance(mensaje, list):
        r = [x for x in (pasar(m, url, token) for m in mensaje) if x is not None]
        return r or None
    if LOCAL is not None and isinstance(mensaje, dict) and mensaje.get("method") != "tools/call":
        try:
            return LOCAL.manejar(mensaje, None, "Ónix")
        except Exception:
            pass                                   # algo raro: que lo conteste la nube
    return _a_la_nube(mensaje, url, token)


def _a_la_nube(mensaje, url, token):
    if not url:
        mids = [m.get("id") for m in (mensaje if isinstance(mensaje, list) else [mensaje]) if isinstance(m, dict)]
        r = [_error(m, "Esta PC no está conectada a tu nube de Ónix") for m in mids if m is not None]
        return r[0] if len(r) == 1 else (r or None)
    req = urllib.request.Request(url + "/api/mcp", data=json.dumps(mensaje).encode("utf-8"),
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    ultimo = None
    for intento in range(3):                       # Tailscale prendiendo o Ónix reiniciándose: unos segundos más
        try:
            with _abrir(req, 180) as r:
                if r.status == 202:
                    return None
                return json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            ultimo = e
            break                                  # contestó con error: reintentar no lo arregla
        except Exception as e:
            ultimo = e
            time.sleep(3 * (intento + 1))
    mid = mensaje.get("id") if isinstance(mensaje, dict) else None
    if mid is None:
        return None
    return _error(mid, _por_que_no_llego(ultimo))


def _por_que_no_llego(error):
    """Lo que se le dice a Claude cuando la nube no contesta. Si esta compu le habla por Tor, el motivo que dio Tor
    («no encontró la dirección de tu nube», «no está prendido»): antes decía «revisa Tailscale» aunque fuera por Tor."""
    try:
        from nucleo import nube_segura as NS
        if isinstance(error, NS.TorApagado):
            return f"No pude llegar a tu nube de Ónix por Tor: {error}. Revisa que Ónix esté abierto en esta compu."
    except Exception:
        pass
    return f"No pude llegar a tu nube de Ónix ({error.__class__.__name__}). Revisa que Tailscale esté prendido."


def main():
    url, token = _destino()
    entrada = sys.stdin.buffer
    salida = sys.stdout.buffer
    for linea in entrada:
        linea = linea.strip()
        if not linea:
            continue
        try:
            mensaje = json.loads(linea)
        except ValueError:
            respuesta = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON mal formado"}}
        else:
            respuesta = pasar(mensaje, url, token)
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=False).encode("utf-8") + b"\n")
            salida.flush()


if __name__ == "__main__":
    main()
