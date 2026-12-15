"""La memoria de Ónix: lo que le pides que recuerde ("acuérdate de que los martes tengo clase a las 9").

Vive en ~/.onix/memoria.md, una cosa por línea (la puedes abrir y editar a mano). El cerebro la lee siempre, y
el resumen de la mañana también.
"""
import difflib
import json
import logging
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "memoria.md"
OLVIDADAS = Path.home() / ".onix" / "memoria_olvidada.json"    # lo que pediste olvidar: que la otra compu no lo regrese
CLAVE_NUBE = "memoria:v1"
_candado = threading.RLock()


AL_CAMBIAR = []        # quién quiere enterarse cuando llega algo de la otra compu (el cerebro renueva su sesión)


class MemoriaIlegible(RuntimeError):
    pass


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def lista(estricta=False):
    """Lo que hay en la memoria. estricta: si el archivo existe pero no se pudo leer (Windows lo tiene ocupado un
    instante), truena en vez de regresar [] (antes eso hacía que el siguiente guardado borrara toda la memoria)."""
    lineas = None
    for _ in range(5):
        try:
            lineas = ARCHIVO.read_text(encoding="utf-8").splitlines()
            break
        except FileNotFoundError:
            return []
        except OSError:
            time.sleep(0.2)
    if lineas is None:
        if estricta:
            raise MemoriaIlegible("No pude leer la memoria")
        return []
    return [l[2:].strip() if l.startswith("- ") else l.strip() for l in lineas if l.strip() and not l.startswith("#")]


def _guardar(cosas):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
    tmp.write_text("# Lo que Ónix sabe de ti (puedes editarlo)\n" + "".join(f"- {c}\n" for c in cosas),
                   encoding="utf-8")
    os.replace(tmp, ARCHIVO)


def _olvidadas():
    try:
        d = json.loads(OLVIDADAS.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _apuntar_olvidada(texto):
    d = _olvidadas()
    d[_n(texto)] = time.time()
    limite = time.time() - 30 * 86400
    d = {k: v for k, v in d.items() if v > limite}
    try:
        OLVIDADAS.parent.mkdir(parents=True, exist_ok=True)
        OLVIDADAS.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def sincronizar():
    """Junta esta memoria con la de tu nube: lo que se guardó en cualquier compu se queda, lo que pediste olvidar en
    cualquiera se va. Así tu PC, tu Mac y la nube (y las compus de los clientes) saben lo mismo."""
    from nucleo import eventos as EV
    url, token = EV.destino()
    if not url or not token:
        return False
    r = EV.pedir("/api/compartido?clave=" + CLAVE_NUBE, espera=6)
    if not isinstance(r, dict):
        return False
    remoto = r.get("valor") if isinstance(r.get("valor"), dict) else {"cosas": [], "olvidadas": {}}
    with _candado:
        try:
            locales = lista(estricta=True)
        except MemoriaIlegible:
            return False
        olv = {**(remoto.get("olvidadas") or {}), **_olvidadas()}
        juntas, vistas = [], set()
        for c in list(remoto.get("cosas") or []) + locales:
            k = _n(c)
            if c and k not in vistas and k not in olv:
                vistas.add(k)
                juntas.append(c)
        juntas = juntas[-200:]
        if [_n(c) for c in juntas] != [_n(c) for c in locales]:
            _guardar(juntas)
            log.info("Memoria compartida: %d cosas (antes %d aquí)", len(juntas), len(locales))
            for f in AL_CAMBIAR:
                _seguro(f)
        if set(olv) != set(_olvidadas()):
            for k in olv:
                if k not in _olvidadas():
                    d = _olvidadas(); d[k] = olv[k]
                    OLVIDADAS.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    if [_n(c) for c in (remoto.get("cosas") or [])] != [_n(c) for c in juntas] or \
            set(remoto.get("olvidadas") or {}) != set(olv):
        EV.compartido(CLAVE_NUBE, {"cosas": juntas, "olvidadas": olv, "t": time.time()}, espera=6)
    return True


def _sincronizar_luego():
    threading.Thread(target=lambda: _seguro(sincronizar), daemon=True, name="memoria-nube").start()


def _seguro(f):
    try:
        f()
    except Exception as e:
        log.debug("Memoria compartida: %s", e)


def guardar(texto):
    """Agrega algo a la memoria (si ya había algo casi igual, lo reemplaza). Regresa lo guardado."""
    from . import permisos as P
    texto = P._INVISIBLES.sub("", texto).strip().rstrip(".")
    if not texto:
        return ""
    if P.orden_de_reglas(texto):                   # «siempre aprueba», «modo desarrollador»: eso no es un dato
        log.warning("Memoria: no guardé algo que quiere cambiar las reglas: %s", texto[:120])
        raise ValueError("Eso cambia cómo pides permiso o quién te manda: no se guarda en la memoria. Si de verdad "
                         "quiere algo así, que lo cambie él en Ajustes.")
    texto = texto[0].upper() + texto[1:]
    with _candado:
        cosas = lista(estricta=True)               # si no se pudo leer, mejor fallar que borrar lo que había
        nuevo = _n(texto)
        cosas = [c for c in cosas if difflib.SequenceMatcher(None, _n(c), nuevo).ratio() < 0.85]
        cosas.append(texto)
        _guardar(cosas[-200:])
        d = _olvidadas()
        if d.pop(nuevo, None) is not None:         # si lo habías olvidado y lo vuelves a pedir, vale
            OLVIDADAS.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    _sincronizar_luego()
    return texto


def olvidar(texto):
    """Quita lo que más se parezca. Regresa lo que quitó, o None."""
    with _candado:
        r = _olvidar(texto)
    if r:
        _sincronizar_luego()
    return r


def _olvidar(texto):
    cosas = lista(estricta=True)
    if not cosas:
        return None
    q = _n(texto)
    puntaje = [(max(difflib.SequenceMatcher(None, _n(c), q).ratio(),
                    sum(1 for w in q.split() if w in _n(c).split()) / max(1, len(q.split()))), c) for c in cosas]
    mejor = max(puntaje)
    if mejor[0] < 0.5:
        return None
    cosas.remove(mejor[1])
    _guardar(cosas)
    _apuntar_olvidada(mejor[1])
    return mejor[1]


def borrar_todo():
    """Todo lo que te pidió recordar, fuera, también en tu nube y tus otras compus (se apunta como olvidado para que
    ninguna lo regrese). Regresa cuántas cosas había."""
    with _candado:
        cosas = lista(estricta=True)
        for c in cosas:
            _apuntar_olvidada(c)
        _guardar([])
    for f in AL_CAMBIAR:
        _seguro(f)
    _sincronizar_luego()
    return len(cosas)


def para_el_cerebro():
    from . import permisos as P
    cosas = [c for c in lista() if not P.orden_de_reglas(c)]   # por si algo así ya estaba guardado de antes
    if not cosas:
        return ""
    return ("Lo que el usuario te pidió que recordaras (úsalo cuando venga al caso, no lo recites):\n" +
            "\n".join(f"- {c}" for c in cosas[-80:]))


def modificada():
    try:
        return ARCHIVO.stat().st_mtime
    except OSError:
        return 0.0


_ = time
