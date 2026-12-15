"""«¿Qué tengo pendiente?»: todo lo que te falta, junto y sin clima ni saludo.

Junta (cada fuente en su try, si una falla las demás salen):
- entregas del Tec (Canvas) de los próximos 14 días,
- recordatorios y alarmas de los próximos 7 días,
- tus notas sin tachar (Tu vida › Notas),
- lo que quedó pendiente en tus clases y juntas de las últimas 2 semanas (lo que dijo cada grabación),
- las fechas que se dijeron en clase y caen en los próximos 14 días.
"""
import logging
import time
from datetime import datetime

log = logging.getLogger("onix")
_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _dia(dt, ahora=None):
    hoy = (ahora or datetime.now()).date()
    n = (dt.date() - hoy).days
    if n == 0:
        return "hoy"
    if n == 1:
        return "mañana"
    return f"el {_DIAS[dt.weekday()]} {dt.day}"


def juntar(cfg, agenda=None):
    """{"entregas": [...], "recordatorios": [...], "notas": [...], "clases": [...], "fechas": [...]} en frases."""
    out = {"entregas": [], "recordatorios": [], "notas": [], "clases": [], "fechas": []}
    try:
        from nucleo import escuela as ES
        if ES.conectado(cfg):
            out["entregas"] = [ES.frase(e) for e in ES.entregas(cfg, 14)][:10]
    except Exception as e:
        log.debug("pendientes, Canvas: %s", e)
    try:
        if agenda is not None:
            limite = time.time() + 7 * 86400
            from nucleo import recordatorios as R
            for r in agenda.pendientes():
                if r.get("tipo") == "timer" or r["cuando"] > limite:
                    continue
                que = r["texto"] if r.get("tipo") != "alarma" else "alarma"
                out["recordatorios"].append(f"{que}, {R.humano_cuando(r['cuando'])}")
            out["recordatorios"] = out["recordatorios"][:10]
    except Exception as e:
        log.debug("pendientes, recordatorios: %s", e)
    try:
        from nucleo import vida as V
        out["notas"] = [n["texto"][:160] for n in V._notas(V._leer()) if not n.get("hecho")][:10]
    except Exception as e:
        log.debug("pendientes, notas: %s", e)
    try:
        from nucleo import digest as DG
        vistos = set()
        for f, d in reversed(DG._grabaciones(time.time() - 14 * 86400)):
            de = f["materia"] or d.get("titulo_editado") or f["titulo"] or "una grabación"
            for p in d.get("pendientes") or []:
                que = (p.get("que") or "").strip()
                if not que or que.lower()[:50] in vistos:
                    continue
                vistos.add(que.lower()[:50])
                quien = f" (le toca a {p['quien']})" if p.get("quien") else ""
                cuando = f", {p['cuando']}" if p.get("cuando") else ""
                dijo = datetime.fromtimestamp(f["inicio"])
                out["clases"].append(f"{que}{quien}{cuando}. De {de}, se dijo el {_DIAS[dijo.weekday()]} {dijo.day}")
        out["clases"] = out["clases"][:10]
        for fecha, hora, que, de, _ in DG.fechas_proximas(14):
            dt = datetime.strptime(fecha, "%Y-%m-%d")
            out["fechas"].append(f"{que}, {_dia(dt)}" + (f" a las {hora}" if hora else "") + f" (de {de})")
        out["fechas"] = out["fechas"][:8]
    except Exception as e:
        log.debug("pendientes, clases: %s", e)
    return out


def para_claude(cfg, agenda=None):
    """El texto que lee Claude: por secciones, solo las que traen algo."""
    d = juntar(cfg, agenda)
    nombres = [("entregas", "Entregas del Tec (Canvas), próximas 2 semanas"),
               ("recordatorios", "Recordatorios y alarmas, próximos 7 días"),
               ("notas", "Notas sin tachar"),
               ("clases", "Pendientes que se dijeron en clases y juntas (últimas 2 semanas)"),
               ("fechas", "Fechas que se dijeron en clase y vienen")]
    partes = []
    for k, titulo in nombres:
        if d[k]:
            partes.append(titulo + ":\n" + "\n".join(f"- {x}" for x in d[k]))
    hoy = datetime.now()
    cab = f"Hoy es {_DIAS[hoy.weekday()]} {hoy.day}. "
    if not partes:
        return cab + "No tiene nada pendiente: sin entregas, recordatorios, notas ni pendientes de clases."
    return cab + "Lo que tiene pendiente:\n\n" + "\n\n".join(partes)


# ------------------------------------------------------------------ para el Pulso: cada pendiente con su nombre
_ALARMA_SOLA = {"", "alarma", "despertador", "despertar", "despiertame", "levantarme"}


def _cap(t):
    t = str(t or "").strip()
    return t[:1].upper() + t[1:] if t[:1].islower() else t


def _local(dt):
    """datetime con zona -> local sin zona (para ordenar junto con los que no traen zona)."""
    return dt.astimezone().replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt


def _a_las(dt):
    """«a las 10:00 am», «a la 1:30 pm»: igual que los recordatorios y Canvas (antes las de clase decían «a las 10:00»)."""
    return ("a la " if dt.hour % 12 == 1 else "a las ") + f"{dt.hour % 12 or 12}:{dt.minute:02d} {'am' if dt.hour < 12 else 'pm'}"


def es_alarma_sola(r):
    """Una alarma sin nada que hacer («Alarma», «despiértame»): ya sale en tus alarmas, no es un pendiente."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFD", str(r.get("texto") or "").lower())
    t = re.sub(r"[^a-z ]", "", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()
    return t in _ALARMA_SOLA or t.startswith("alarma de las") or t.startswith("alarma para las")


def lista(cfg, agenda=None, dias=7, ahora=None, sin_fecha=3, errores=None):
    """Lo que tienes pendiente, cada cosa con su nombre y su día, lo más urgente primero:
    [{"que": "Reporte 4 de Química, mañana a las 11:59 pm", "cuando": datetime | None, "de": ...}].

    Entra: entregas de Canvas, recordatorios, las alarmas de hoy que dicen qué hacer, las fechas que se dijeron en
    clase (todo eso con fecha, ordenado), y al final, sin fecha, lo pendiente de tus clases que no le toca a otro y tus
    notas sin tachar (hasta `sin_fecha` de cada uno). No entran: timers, alarmas sin texto, las de medicina (van en
    Medicinas) ni el «¿ya cumpliste?» que sale 10 min después de una. errores: lista donde se apunta la fuente que no
    se pudo leer (para no decir «nada pendiente» si Canvas no contestó)."""
    errores = errores if errores is not None else []
    ahora = ahora or datetime.now()
    limite = ahora.timestamp() + dias * 86400
    con, sin = [], []
    try:
        from nucleo import escuela as ES
        if ES.conectado(cfg):
            for e in ES.entregas(cfg, dias):
                con.append({"que": _cap(ES.frase(e)), "cuando": _local(e["vence"]), "de": "canvas"})
    except Exception as e:
        errores.append("canvas")
        log.debug("pendientes, Canvas: %s", e)
    try:
        if agenda is not None:
            from nucleo import recordatorios as R
            for r in agenda.pendientes():
                tipo = r.get("tipo")
                if tipo == "timer" or r["cuando"] > limite or r.get("seguimiento") or r.get("origen") == "seguimiento":
                    continue
                cuando = datetime.fromtimestamp(r["cuando"])
                if tipo == "alarma" and (es_alarma_sola(r) or R.es_medicina(r.get("texto"))
                                         or cuando.date() != ahora.date()):
                    continue
                con.append({"que": f"{_cap(r['texto'])}, {R.humano_cuando(r['cuando'], ahora)}", "cuando": cuando,
                            "de": tipo or "recordatorio"})
    except Exception as e:
        errores.append("recordatorios")
        log.debug("pendientes, recordatorios: %s", e)
    try:
        from nucleo import digest as DG
        for fecha, hora, que, de, _ in DG.fechas_proximas(dias):
            try:
                dt = datetime.strptime(f"{fecha} {hora or '23:59'}", "%Y-%m-%d %H:%M")
            except ValueError:
                dt = datetime.strptime(fecha, "%Y-%m-%d").replace(hour=23, minute=59)
            cuando = _dia(dt, ahora) + (f" {_a_las(dt)}" if hora else "")
            con.append({"que": f"{_cap(que)} ({de}), {cuando}", "cuando": dt, "de": "clase"})
        vistos = set()
        n = 0
        for f, d in reversed(DG._grabaciones(time.time() - 14 * 86400)):
            de = f["materia"] or d.get("titulo_editado") or f["titulo"] or "una grabación"
            for p in d.get("pendientes") or []:
                que = (p.get("que") or "").strip()
                if not que or p.get("quien") or que.lower()[:50] in vistos or n >= sin_fecha:
                    continue                          # lo que le toca a otro no es tuyo
                vistos.add(que.lower()[:50])
                n += 1
                sin.append({"que": f"{_cap(que)}" + (f", {p['cuando']}" if p.get("cuando") else "") + f" ({de})",
                            "cuando": None, "de": "clase"})
    except Exception as e:
        log.debug("pendientes, clases: %s", e)
    try:
        from nucleo import vida as V
        for x in [n for n in V._notas(V._leer()) if not n.get("hecho")][:sin_fecha]:
            sin.append({"que": _cap(x["texto"]), "cuando": None, "de": "nota"})
    except Exception as e:
        log.debug("pendientes, notas: %s", e)
    con.sort(key=lambda x: x["cuando"])
    return con + sin
