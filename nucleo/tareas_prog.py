"""Tareas automáticas: cosas que Ónix hace solo a una hora («cada lunes a las 8 revisa mis entregas del Tec y dime qué
falta», «todos los días a las 9 pm dime cuánto gasté», «el 1 de cada mes recuérdame la renta y dime si me alcanza»).

- Se guardan en ~/.onix/tareas_prog.json y se juntan con tu nube (como Tu vida): las ven igual tu PC, tu Mac, la nube
  y la app. Cada tarea lleva su hora de cambio: si cambió en dos lados, gana la más nueva.
- Las corre UNA sola compu: la que suena tus alarmas (la que atiende, o la nube con todas apagadas), y además cada
  vez se aparta en la nube («tp:<id>:<fecha hora>») para que nunca salga dos veces aunque dos compus se crucen.
- Corren como una orden normal de Ónix con origen «programada»: si para cumplirla hace falta algo con efecto
  (mandar un WhatsApp o correo, llamar, comprar, correr comandos), NUNCA se hace solo: te llega la tarjeta de permiso.
- Topes para cuidar tu API: MAX_TAREAS por usuario y MAX_DIA ejecuciones al día (contando «Probar ahora»).
- Si la compu estaba apagada a la hora, la corre en cuanto prende si no han pasado más de VENTANA_MIN minutos.
"""
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "tareas_prog.json"
CLAVE_NUBE = "tareas:v1"
MAX_TAREAS = 20
MAX_DIA = 30
VENTANA_MIN = 120
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
FRECUENCIAS = ("diario", "laborables", "semanal", "mensual")
_candado = threading.RLock()
EJECUTOR = None            # (la pone app.py) función(tarea, prueba) -> texto de lo que contestó Ónix

# Plantillas: un toque y queda (el usuario solo escoge hora/días si quiere). «orden» es lo que se le pide a Ónix.
PLANTILLAS = [
    {"id": "entregas", "icono": "escuela", "nombre": "Entregas de la semana",
     "orden": "Revisa mis entregas y tareas de la escuela de esta semana y dime cuáles me faltan, con su fecha.",
     "frecuencia": "semanal", "dias": [0], "hora": "08:00"},
    {"id": "gastos", "icono": "dinero", "nombre": "¿Cuánto gasté hoy?",
     "orden": "Dime cuánto gasté hoy, en qué categorías, y cómo voy contra mi presupuesto del mes.",
     "frecuencia": "diario", "hora": "21:00"},
    {"id": "renta", "icono": "casa", "nombre": "Pagar la renta",
     "orden": "Recuérdame pagar la renta y dime si me alcanza con lo que me queda este mes.",
     "frecuencia": "mensual", "dia_mes": 1, "hora": "09:00"},
    {"id": "correos", "icono": "correo", "nombre": "Correos importantes",
     "orden": "Revisa mis correos sin leer y dime solo los importantes (de personas, no promociones), en una lista corta.",
     "frecuencia": "laborables", "hora": "09:00"},
    {"id": "semana", "icono": "agenda", "nombre": "Plan de la semana",
     "orden": "Arma mi plan de la semana con mi agenda, mis pendientes y mis fechas importantes, corto.",
     "frecuencia": "semanal", "dias": [6], "hora": "19:00"},
    {"id": "cumples", "icono": "fecha", "nombre": "Cumpleaños de la semana",
     "orden": "Dime los cumpleaños y fechas importantes de esta semana y sugiéreme qué hacer para cada una.",
     "frecuencia": "semanal", "dias": [0], "hora": "09:00"},
    {"id": "clima", "icono": "clima", "nombre": "Clima de mañana",
     "orden": "Dime cómo va a estar el clima mañana y si necesito suéter o paraguas.",
     "frecuencia": "diario", "hora": "20:00"},
    {"id": "grabaciones", "icono": "grabacion", "nombre": "Repaso de mis clases",
     "orden": "Resume lo más importante de mis grabaciones de esta semana y las fechas que se dijeron.",
     "frecuencia": "semanal", "dias": [4], "hora": "18:00"},
    {"id": "gym", "icono": "gym", "nombre": "¿Hoy toca gym?",
     "orden": "Dime qué rutina de gym me toca hoy y con qué peso empezar según lo último que registré.",
     "frecuencia": "laborables", "hora": "07:00"},
]

# Costo aproximado por vez (pesos), según el cerebro que use Ónix para órdenes normales. Solo si pagas por API;
# con tu plan de Claude no se cobra aparte (sale de tu límite semanal).
_COSTO_VEZ = {"haiku": 0.15, "sonnet": 0.6, "opus": 2.5}


# ------------------------------------------------------------------ guardar
def _vacio():
    return {"tareas": {}, "hechas": {}, "cuenta": {}}


def _leer():
    try:
        d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError
    except FileNotFoundError:
        return _vacio()
    except Exception as e:
        log.warning("Tareas automáticas: archivo raro (%s), lo aparto", e)
        try:
            os.replace(ARCHIVO, ARCHIVO.with_name(f"tareas_prog.corrupto-{int(time.time())}.json"))
        except OSError:
            pass
        return _vacio()
    for k in ("tareas", "hechas", "cuenta"):
        if not isinstance(d.get(k), dict):
            d[k] = {}
    return d


def _escribir(d):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARCHIVO)


def _vivas(d):
    return {k: v for k, v in (d.get("tareas") or {}).items() if isinstance(v, dict) and not v.get("borrado")}


# ------------------------------------------------------------------ junto con la nube
def sincronizar():
    """Junta con la nube por tarea: gana la más nueva (también los borrados). Sube solo si aquí había algo nuevo."""
    from nucleo import eventos as EV
    url, token = EV.destino()
    if not url or not token:
        return False
    r = EV.pedir("/api/compartido?clave=" + CLAVE_NUBE, espera=8)
    if not isinstance(r, dict):
        return False
    remoto = r.get("valor") if isinstance(r.get("valor"), dict) else {}
    with _candado:
        d = _leer()
        local = d["tareas"]
        junto = {}
        for k in set(local) | set(remoto):
            x, y = local.get(k), remoto.get(k)
            if not isinstance(y, dict):
                y = None
            junto[k] = x if (y is None or (x is not None and x.get("t", 0) >= y.get("t", 0))) else y
        limite = time.time() - 60 * 86400                # lo borrado hace más de 60 días ya no se recuerda
        junto = {k: v for k, v in junto.items() if not (v.get("borrado") and v.get("t", 0) < limite)}
        cambio_local = json.dumps(junto, sort_keys=True) != json.dumps(local, sort_keys=True)
        cambio_remoto = json.dumps(junto, sort_keys=True) != json.dumps(remoto, sort_keys=True)
        if cambio_local:
            d["tareas"] = junto
            _escribir(d)
    if cambio_remoto:
        EV.compartido(CLAVE_NUBE, junto, espera=8)
    return True


def _sincronizar_luego():
    def f():
        try:
            sincronizar()
        except Exception as e:
            log.debug("Tareas automáticas, nube: %s", e)
    threading.Thread(target=f, daemon=True, name="tareas-nube").start()


# ------------------------------------------------------------------ cuándo
def _hora(h):
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*", str(h or ""))
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2) or 0)
    return (hh, mm) if hh < 24 and mm < 60 else None


def _toca_dia(t, dia):
    f = t.get("frecuencia")
    if f == "diario":
        return True
    if f == "laborables":
        return dia.weekday() < 5
    if f == "semanal":
        return dia.weekday() in (t.get("dias") or [0])
    if f == "mensual":
        dm = t.get("dia_mes") or 1
        if dm == "ultimo":
            return (dia + timedelta(days=1)).day == 1
        ultimo = ((dia.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
        return dia.day == min(int(dm), ultimo)              # el 31 en un mes de 30: el 30
    return False


def _momento(t, dia):
    h = _hora(t.get("hora")) or (9, 0)
    return datetime(dia.year, dia.month, dia.day, h[0], h[1])


def proxima(t, ahora=None):
    """La siguiente vez que toca (datetime local), o None si está pausada."""
    if not t.get("activa", True):
        return None
    ahora = ahora or datetime.now()
    for n in range(0, 400):
        dia = (ahora + timedelta(days=n)).date()
        if _toca_dia(t, dia):
            m = _momento(t, dia)
            if m > ahora:
                return m
    return None


def slot_pendiente(t, ahora=None, hechas=None):
    """La vez que tocaba y todavía no se corre (de hoy o de ayer, dentro de la ventana), o None."""
    if not t.get("activa", True):
        return None
    ahora = ahora or datetime.now()
    for n in (0, 1):
        dia = (ahora - timedelta(days=n)).date()
        if not _toca_dia(t, dia):
            continue
        m = _momento(t, dia)
        if m <= ahora and (ahora - m) <= timedelta(minutes=VENTANA_MIN):
            if float(t.get("creada", 0) or 0) > m.timestamp():     # recién creada: no corre la de hace rato
                continue
            clave = f"{t['id']}@{m:%Y-%m-%d %H:%M}"
            if hechas is not None and clave in hechas:
                continue
            return m
    return None


def frase_cuando(t):
    h = _hora(t.get("hora")) or (9, 0)
    hora = f"{h[0] % 12 or 12}:{h[1]:02d} {'am' if h[0] < 12 else 'pm'}"
    f = t.get("frecuencia")
    if f == "diario":
        return f"Todos los días a las {hora}"
    if f == "laborables":
        return f"De lunes a viernes a las {hora}"
    if f == "semanal":
        ds = sorted(t.get("dias") or [0])
        nombres = ", ".join(DIAS[i] for i in ds if 0 <= i < 7)
        return f"Cada {nombres} a las {hora}"
    if f == "mensual":
        dm = t.get("dia_mes") or 1
        return f"El {'último día' if dm == 'ultimo' else dm} de cada mes a las {hora}"
    return hora


def veces_al_mes(t):
    f = t.get("frecuencia")
    return {"diario": 30, "laborables": 22, "mensual": 1}.get(f, 4.3 * len(t.get("dias") or [0]))


def costo(t, modelo="haiku"):
    """(pesos por vez, pesos al mes) aproximados si se paga por API."""
    m = "opus" if "opus" in str(modelo) else "sonnet" if "sonnet" in str(modelo) else "haiku"
    vez = _COSTO_VEZ[m]
    return round(vez, 2), round(vez * veces_al_mes(t), 1)


# ------------------------------------------------------------------ crear, cambiar, quitar
def _limpia(t):
    """Normaliza y valida. Lanza ValueError con el problema en palabras."""
    nombre = str(t.get("nombre") or "").strip()[:60]
    orden = str(t.get("orden") or "").strip()[:600]
    if not orden:
        raise ValueError("¿Qué quieres que haga? Escríbelo o escoge una plantilla")
    if not nombre:
        nombre = orden[:40]
    f = t.get("frecuencia") or "diario"
    if f not in FRECUENCIAS:
        raise ValueError("Frecuencia rara")
    h = _hora(t.get("hora") or "09:00")
    if not h:
        raise ValueError("Hora rara: usa algo como 08:30")
    out = {"nombre": nombre, "orden": orden, "frecuencia": f, "hora": f"{h[0]:02d}:{h[1]:02d}",
           "activa": bool(t.get("activa", True)), "icono": str(t.get("icono") or "")[:20],
           "plantilla": str(t.get("plantilla") or "")[:20]}
    if f == "semanal":
        dias = [int(x) for x in (t.get("dias") or [0]) if str(x).lstrip("-").isdigit() and 0 <= int(x) <= 6]
        out["dias"] = sorted(set(dias)) or [0]
    if f == "mensual":
        dm = t.get("dia_mes") or 1
        out["dia_mes"] = "ultimo" if dm == "ultimo" else max(1, min(31, int(dm)))
    return out


def crear(datos):
    with _candado:
        d = _leer()
        if len(_vivas(d)) >= MAX_TAREAS:
            raise ValueError(f"Ya tienes {MAX_TAREAS} tareas automáticas; borra una para agregar otra")
        t = _limpia(datos)
        tid = secrets.token_hex(4)
        t.update(id=tid, creada=time.time(), t=time.time())
        d["tareas"][tid] = t
        _escribir(d)
    _sincronizar_luego()
    return t


def de_plantilla(pid, cambios=None):
    p = next((x for x in PLANTILLAS if x["id"] == pid), None)
    if not p:
        raise ValueError("No conozco esa plantilla")
    datos = {**{k: v for k, v in p.items() if k != "id"}, "plantilla": p["id"], **(cambios or {})}
    return crear(datos)


def editar(tid, cambios):
    with _candado:
        d = _leer()
        t = _vivas(d).get(tid)
        if not t:
            raise ValueError("Esa tarea ya no existe")
        nueva = _limpia({**t, **{k: v for k, v in (cambios or {}).items() if k != "id"}})
        nueva.update(id=tid, creada=t.get("creada", time.time()), t=time.time())
        d["tareas"][tid] = nueva
        _escribir(d)
    _sincronizar_luego()
    return nueva


def pausar(tid, pausa=True):
    return editar(tid, {"activa": not pausa})


def borrar(tid):
    with _candado:
        d = _leer()
        if tid not in _vivas(d):
            return False
        d["tareas"][tid] = {"id": tid, "borrado": True, "t": time.time()}
        _escribir(d)
    _sincronizar_luego()
    return True


def lista():
    return sorted(_vivas(_leer()).values(), key=lambda t: (not t.get("activa", True), proxima(t) or datetime.max))


# ------------------------------------------------------------------ correr
def _cuenta_hoy(d):
    return int((d.get("cuenta") or {}).get(date.today().isoformat(), 0))


def _sumar(d):
    hoy = date.today().isoformat()
    d["cuenta"] = {hoy: _cuenta_hoy(d) + 1}


def _apartar(clave):
    """En la nube: la primera compu que aparta esta vez la corre; la otra no. Sin nube: True (la corre esta)."""
    try:
        from nucleo import eventos as EV
        url, token = EV.destino()
        if not url or not token:
            return True
        if EV.compartido(clave, espera=4):
            return False
        EV.compartido(clave, int(time.time()), espera=4)
        return True
    except Exception as e:
        log.debug("Tareas automáticas, apartar: %s", e)
        return True


def _correr(t, prueba=False):
    if EJECUTOR is None:
        log.info("Tareas automáticas: «%s» tocaba pero no hay quién la corra", t.get("nombre"))
        return None
    try:
        r = EJECUTOR({**t, "frase": frase_cuando(t)}, prueba)
        log.info("Tarea automática «%s» lista%s", t.get("nombre"), " (prueba)" if prueba else "")
        return r
    except Exception as e:
        log.warning("Tarea automática «%s»: %s", t.get("nombre"), e)
        return None


def revisar(ahora=None, en_hilo=True):
    """Corre lo que toque ahora (solo en la compu que suena). Regresa cuántas lanzó."""
    ahora = ahora or datetime.now()
    lanzar = []
    with _candado:
        d = _leer()
        for t in _vivas(d).values():
            m = slot_pendiente(t, ahora, d["hechas"])
            if not m:
                continue
            clave = f"{t['id']}@{m:%Y-%m-%d %H:%M}"
            d["hechas"][clave] = time.time()               # aquí no se vuelve a intentar, salga o no
            if _cuenta_hoy(d) >= MAX_DIA:
                log.warning("Tareas automáticas: ya van %d hoy, «%s» se salta (tope diario)", MAX_DIA, t.get("nombre"))
                continue
            if not _apartar("tp:" + clave):
                continue                                    # ya la corrió otra compu
            _sumar(d)
            lanzar.append(dict(t))
        corte = time.time() - 3 * 86400                     # las marcas viejas ya no sirven
        d["hechas"] = {k: v for k, v in d["hechas"].items() if v >= corte}
        _escribir(d)
    for t in lanzar:
        if en_hilo:
            threading.Thread(target=_correr, args=(t,), daemon=True, name="tarea-prog").start()
        else:
            _correr(t)
    return len(lanzar)


def probar(tid, en_hilo=True):
    """«Probar ahora»: la corre ya (cuenta para el tope del día)."""
    with _candado:
        d = _leer()
        t = _vivas(d).get(tid)
        if not t:
            return {"ok": False, "error": "Esa tarea ya no existe"}
        if _cuenta_hoy(d) >= MAX_DIA:
            return {"ok": False, "error": f"Ya van {MAX_DIA} hoy: mañana puedes probarla otra vez"}
        _sumar(d)
        _escribir(d)
    if en_hilo:
        threading.Thread(target=_correr, args=(dict(t), True), daemon=True, name="tarea-prueba").start()
        return {"ok": True, "texto": "Va, ya la estoy haciendo. Te llega como aviso en un momento."}
    return {"ok": True, "texto": _correr(dict(t), True) or "Listo"}


# ------------------------------------------------------------------ para la app y para Claude
def _para_mostrar(t, modelo):
    p = proxima(t)
    vez, mes = costo(t, modelo)
    return {**t, "cuando": frase_cuando(t), "proxima": p.timestamp() if p else None,
            "costo_vez": vez, "costo_mes": mes}


def para_app(modelo="haiku"):
    d = _leer()
    pls = [{**pl, "costo_vez": costo(pl, modelo)[0], "costo_mes": costo(pl, modelo)[1]} for pl in PLANTILLAS]
    return {"tareas": [_para_mostrar(t, modelo) for t in lista()], "plantillas": pls, "dias": DIAS,
            "max": MAX_TAREAS, "max_dia": MAX_DIA, "hoy": _cuenta_hoy(d)}


def accion_app(datos, modelo="haiku"):
    a = str((datos or {}).get("accion") or "")
    try:
        if a == "crear":
            if datos.get("plantilla"):
                de_plantilla(str(datos["plantilla"]), {k: datos[k] for k in ("hora", "dias", "dia_mes", "frecuencia")
                                                       if k in datos})
            else:
                crear(datos)
            texto = "Va, quedó"
        elif a == "editar":
            editar(str(datos.get("id") or ""), {k: datos[k] for k in ("nombre", "orden", "frecuencia", "hora", "dias",
                                                                       "dia_mes") if k in datos})
            texto = "Listo"
        elif a in ("pausar", "reanudar"):
            pausar(str(datos.get("id") or ""), a == "pausar")
            texto = "En pausa" if a == "pausar" else "Va, ya corre otra vez"
        elif a == "borrar":
            texto = "Borrada" if borrar(str(datos.get("id") or "")) else "Ya no estaba"
        elif a == "probar":
            r = probar(str(datos.get("id") or ""))
            if not r.get("ok"):
                return {"ok": False, "error": r.get("error"), **para_app(modelo)}
            texto = r["texto"]
        elif a:
            return {"ok": False, "error": "No conozco esa acción"}
        else:
            texto = ""
    except ValueError as e:
        return {"ok": False, "error": str(e), **para_app(modelo)}
    return {"ok": True, "texto": texto, **para_app(modelo)}


def para_claude():
    ts = lista()
    if not ts:
        return "No tiene tareas automáticas."
    return "\n".join(f"- [{t['id']}] {t['nombre']}: {frase_cuando(t)}{'' if t.get('activa', True) else ' (en pausa)'}"
                     f" · «{t['orden'][:80]}»" for t in ts)
