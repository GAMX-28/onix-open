"""El dólar al instante, sin pasar por Claude: tipo de cambio USD/MXN de fuentes públicas sin cuenta.

open.er-api.com (se actualiza diario) y, de respaldo, frankfurter.app (Banco Central Europeo). Se guarda 30 min.
"""
import json
import logging
import time
import urllib.request

log = logging.getLogger("onix")
_cache = {"t": 0.0, "valor": None, "fuente": ""}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Onix/1.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


def tipo_de_cambio():
    """Pesos por dólar (float) o None."""
    if _cache["valor"] and time.time() - _cache["t"] < 1800:
        return _cache["valor"]
    for url, sacar, fuente in (
            ("https://open.er-api.com/v6/latest/USD", lambda d: d["rates"]["MXN"], "open.er-api"),
            ("https://api.frankfurter.app/latest?from=USD&to=MXN", lambda d: d["rates"]["MXN"], "BCE")):
        try:
            v = float(sacar(_get(url)))
            _cache.update(t=time.time(), valor=v, fuente=fuente)
            return v
        except Exception as e:
            log.debug("Dólar (%s): %s", fuente, e)
    return None


def _cantidad(texto):
    t = str(texto).replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def resumen(cantidad=None, de="usd"):
    v = tipo_de_cambio()
    if not v:
        return "No pude ver el dólar ahorita, revisa tu internet"
    if cantidad is None:
        return f"El dólar está en {v:.2f} pesos"
    n = _cantidad(cantidad)
    if n is None:
        return f"El dólar está en {v:.2f} pesos"
    if de == "usd":
        return f"{n:,.2f} dólares son {n * v:,.2f} pesos (a {v:.2f})"
    return f"{n:,.2f} pesos son {n / v:,.2f} dólares (a {v:.2f})"


# ---- varias monedas (la carátula del Pin): cuántos pesos vale cada una
MONEDAS = {  # código: (nombre, símbolo)
    "USD": ("Dólar", "US$"), "EUR": ("Euro", "€"), "GBP": ("Libra", "£"), "JPY": ("Yen", "¥"),
    "CNY": ("Yuan", "¥"), "CHF": ("Franco suizo", "CHF"), "CAD": ("Dólar canadiense", "C$"),
    "AUD": ("Dólar australiano", "A$"),
}
_cache_mx = {"t": 0.0, "tasas": None}


def tipos(monedas=("USD", "EUR")):
    """{código: pesos por unidad} de las monedas pedidas (se guarda 30 min). Las que no salgan no vienen."""
    if not _cache_mx["tasas"] or time.time() - _cache_mx["t"] > 1800:
        for url, sacar, fuente in (
                ("https://open.er-api.com/v6/latest/MXN", lambda d: d["rates"], "open.er-api"),
                ("https://api.frankfurter.app/latest?from=MXN", lambda d: dict(d["rates"], MXN=1.0), "BCE")):
            try:
                tasas = {k: float(v) for k, v in sacar(_get(url)).items()}
                _cache_mx.update(t=time.time(), tasas=tasas)
                break
            except Exception as e:
                log.debug("Monedas (%s): %s", fuente, e)
    tasas = _cache_mx["tasas"] or {}
    return {m: 1 / tasas[m] for m in monedas if tasas.get(m)}
