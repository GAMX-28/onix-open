"""Cuánto gasta cada Ónix en la API de Claude (en dólares), por turno.

Cada respuesta del Agent SDK trae su costo (total_cost_usd). Se anota en uso_api.jsonl junto a config.json, una
línea por turno, y de ahí salen:
- el mes de esta Ónix (del_mes), que la compu de un cliente manda en su latido (gasto_usd_mes);
- «clientes.py uso» en el servidor de Alex: lo que gastó cada cliente (su nube y sus compus) este mes y el pasado.
Solo se anota cuando piensa con una API key (la de GAMZ o una propia): con un plan de Claude el número no es dinero.
"""
import json
import os
import threading
import time

from nucleo import rutas

ARCHIVO = "uso_api.jsonl"
_candado = threading.Lock()
_cache = {"mes": None, "usd": 0.0, "t": 0}


def anotar(msg, de="platica"):
    """msg: el ResultMessage del SDK. Guarda {t, usd, de, modelo?} si hubo costo y se usa la API."""
    try:
        usd = float(getattr(msg, "total_cost_usd", None) or 0)
    except (TypeError, ValueError):
        return
    if usd <= 0 or not os.environ.get("ANTHROPIC_API_KEY"):
        return
    linea = {"t": int(time.time()), "usd": round(usd, 6), "de": str(de)[:30]}
    try:
        with _candado, open(rutas.dato(ARCHIVO), "a", encoding="utf-8") as f:
            f.write(json.dumps(linea) + "\n")
        _cache["t"] = 0
    except OSError:
        pass


def _por_mes(ruta):
    meses = {}
    try:
        with open(ruta, encoding="utf-8") as f:
            for l in f:
                try:
                    d = json.loads(l)
                    mes = time.strftime("%Y-%m", time.localtime(int(d["t"])))
                    meses[mes] = meses.get(mes, 0.0) + float(d["usd"])
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return meses


def del_mes(ruta=None):
    """Dólares gastados este mes (de esta Ónix). Se recalcula cuando hay algo nuevo, y cuando mucho cada minuto."""
    ruta = ruta or rutas.dato(ARCHIVO)
    mes = time.strftime("%Y-%m")
    if _cache["mes"] == mes and time.time() - _cache["t"] < 60:
        return _cache["usd"]
    usd = round(_por_mes(ruta).get(mes, 0.0), 4)
    _cache.update(mes=mes, usd=usd, t=time.time())
    return usd


def resumen(ruta):
    """{mes: usd} de un archivo cualquiera (clientes.py lo usa con el de cada cliente)."""
    return {m: round(v, 4) for m, v in _por_mes(ruta).items()}
