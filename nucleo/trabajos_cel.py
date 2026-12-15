"""Cómo va cada grabación que subiste desde la app (o el Atajo): en qué etapa está y qué porcentaje lleva.

El servidor de la nube crea el trabajo cuando le llega el audio y lo guarda en su tabla «compartido»
(clave trabajo:<id>). Quien procese la grabación (tu PC si está prendida, si no la nube) va reportando aquí las etapas,
y la app las lee para pintar la barra. Reportar nunca frena el proceso: va en un hilo aparte y si falla no pasa nada.

Etapas y su parte de la barra: subiendo 0-30 (la mide la app), transcribiendo 30-75, voces 75-80, resumiendo 80-92,
guardando 92-99, listo 100. Si algo truena: error (con el porqué) y se puede reintentar desde la app.
"""
import logging
import queue
import re
import threading
import time

log = logging.getLogger("onix")

ETAPAS = {"recibido": 30, "transcribiendo": 30, "voces": 75, "resumiendo": 80, "guardando": 92, "listo": 100}
_cola = queue.Queue()
_ultimo = {}                 # id -> (etapa, pct) lo último que se mandó, para no mandar de más
_hilo = None


def valido(tid):
    return bool(re.fullmatch(r"[a-f0-9]{8,24}", str(tid or "")))


def sigo(tid, etapa, pct=None):
    """Repite la etapa en la que va un trabajo aunque no haya cambiado: es el «sigo vivo» de una etapa larga."""
    _ultimo.pop(tid, None)
    reportar(tid, etapa, pct)


def reportar(tid, etapa, pct=None, **extra):
    """Pone la etapa de un trabajo. pct de 0 a 100; si no se da, el inicio de esa etapa."""
    global _hilo
    if not valido(tid):
        return
    pct = ETAPAS.get(etapa, 0) if pct is None else max(0, min(100, int(pct)))
    antes = _ultimo.get(tid)
    if antes and antes[0] == etapa and abs(antes[1] - pct) < 3 and etapa not in ("listo", "error"):
        return                                   # casi lo mismo que ya se mandó
    _ultimo[tid] = (etapa, pct)
    _cola.put((tid, {"id": tid, "etapa": etapa, "pct": pct, "t": time.time(), **extra}))
    if _hilo is None or not _hilo.is_alive():
        _hilo = threading.Thread(target=_mandar, daemon=True, name="trabajos-cel")
        _hilo.start()


def _mandar():
    from . import eventos as EV
    while True:
        try:
            tid, valor = _cola.get(timeout=60)
        except queue.Empty:
            return
        previo = {}
        try:
            previo = EV.compartido("trabajo:" + tid, espera=4) or {}
        except Exception:
            pass
        nuevo = {**(previo if isinstance(previo, dict) else {}), **valor}
        if EV.compartido("trabajo:" + tid, nuevo, espera=6) is None:
            log.debug("Trabajo %s: no pude avisar la etapa %s", tid, valor.get("etapa"))
