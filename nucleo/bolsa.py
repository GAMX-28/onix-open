"""Precio de acciones de la bolsa para la carátula del Pin, de fuentes públicas sin cuenta.

Yahoo Finance (precio y cambio contra el cierre anterior) y, de respaldo, Stooq (solo el precio). Se guarda 5 min.
Los símbolos van como en Yahoo: AAPL, NVDA, TSLA, VOO, y las de la BMV con .MX (WALMEX.MX, CEMEXCPO.MX).
"""
import csv
import io
import json
import logging
import time
import urllib.parse
import urllib.request

log = logging.getLogger("onix")
_cache = {}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Onix/1.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("utf-8", "replace")


def _yahoo(sim):
    d = json.loads(_get("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(sim)
                        + "?range=5d&interval=1d"))
    m = d["chart"]["result"][0]["meta"]
    precio = float(m["regularMarketPrice"])
    antes = m.get("chartPreviousClose") or m.get("previousClose")
    cambio = (precio / float(antes) - 1) * 100 if antes else None
    return {"precio": precio, "cambio": cambio, "moneda": m.get("currency", "USD")}


def _stooq(sim):
    s = sim.lower()
    s = s[:-3] + ".mx" if s.endswith(".mx") else (s if "." in s else s + ".us")
    filas = list(csv.DictReader(io.StringIO(_get(f"https://stooq.com/q/l/?s={s}&f=sd2t2ohlcv&h&e=csv"))))
    precio = float(filas[0]["Close"])
    return {"precio": precio, "cambio": None, "moneda": "MXN" if s.endswith(".mx") else "USD"}


def precio(sim):
    sim = sim.strip().upper()
    c = _cache.get(sim)
    if c and time.time() - c[0] < 300:
        return c[1]
    for fuente in (_yahoo, _stooq):
        try:
            r = fuente(sim)
            _cache[sim] = (time.time(), r)
            return r
        except Exception as e:
            log.debug("Acción %s (%s): %s", sim, fuente.__name__, e)
    return None


def simbolos(texto):
    """'aapl, nvda  walmex.mx' -> ['AAPL', 'NVDA', 'WALMEX.MX']"""
    return [s for s in (x.strip().upper() for x in str(texto or "").replace(";", ",").replace(" ", ",").split(",")) if s][:12]
