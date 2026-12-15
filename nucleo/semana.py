"""Planear la semana: aparta bloques para tus entregas de Canvas en los huecos libres de tu calendario.

Toma la dificultad y las horas que ya calcula escuela.py (con los 2 días de colchón), mira lo que tienes en
Google Calendar y reparte las horas en bloques de 1 a 2 h en tus horarios para estudiar (Ajustes > Semana).
Te los manda a la app con un botón por bloque para agregarlo a tu calendario (abre Google Calendar con todo
lleno, nada más le das Guardar) y un .ics con todos para agregarlos de golpe. Si una semana viene pesada, o algo
ya no cabe antes de su fecha, te lo dice.

Corre solo el domingo en la noche (7 pm por default) y cuando le pides "planéame la semana".
Sin Claude: no gasta créditos.
"""
import logging
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("onix")
_DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def conf(cfg):
    c = {"activo": True, "entre_semana": "16:00-22:00", "fin_de_semana": "10:00-14:00,16:00-20:00",
         "max_horas_dia": 4, "bloque_max": 2, "dia": 6, "hora": "19:00", "pesada": 15}
    c.update(cfg.get("plan_semana") or {})
    for k, defecto in (("max_horas_dia", 4.0), ("bloque_max", 2.0), ("pesada", 15.0), ("dia", 6)):
        try:
            c[k] = type(defecto)(float(str(c[k]).replace(",", ".")))
        except (TypeError, ValueError):
            c[k] = defecto
    return c


def _ventanas(texto, dia):
    salida = []
    for trozo in str(texto or "").split(","):
        if "-" not in trozo:
            continue
        a, b = trozo.strip().split("-", 1)
        try:
            ha, ma = (int(x) for x in a.strip().split(":")[:2])
            hb, mb = (int(x) for x in b.strip().split(":")[:2])
        except ValueError:
            continue
        salida.append((dia.replace(hour=ha, minute=ma, second=0, microsecond=0),
                       dia.replace(hour=hb, minute=mb, second=0, microsecond=0)))
    return salida


def _ocupado(cfg, desde, hasta):
    from . import google as G
    if not G.calendario_conectado(cfg):
        return []
    try:
        evs = G.eventos(cfg, desde, hasta)
    except Exception as e:
        log.warning("Plan de la semana, calendario: %s", e)
        return []
    salida = []
    for e in evs:
        if e["todo_el_dia"]:
            continue                                  # "Cumpleaños de X" todo el día no te quita la tarde
        ini = e["inicio"] - timedelta(minutes=15)      # 15 min de margen para llegar o salir
        fin = (e["fin"] or e["inicio"] + timedelta(hours=1)) + timedelta(minutes=15)
        salida.append((ini, fin))
    return salida


def _restar(ventana, ocupados):
    """Quita lo ocupado de una ventana: [(ini, fin)] libres."""
    libres = [ventana]
    for oi, of in ocupados:
        nuevas = []
        for li, lf in libres:
            if of <= li or oi >= lf:
                nuevas.append((li, lf))
                continue
            if oi > li:
                nuevas.append((li, oi))
            if of < lf:
                nuevas.append((of, lf))
        libres = nuevas
    return [(a, b) for a, b in libres if (b - a) >= timedelta(minutes=45)]


def planear(cfg, dias=7, ahora=None):
    """{"bloques": [{"inicio", "fin", "titulo", "curso", "url", "entrega"}], "faltan": [(entrega, horas)],
        "horas": total, "pesada": bool}."""
    from . import escuela as ES
    c = conf(cfg)
    ahora = ahora or datetime.now().astimezone()
    inicio = (ahora + timedelta(minutes=30)).replace(second=0, microsecond=0)
    inicio = inicio.replace(minute=0 if inicio.minute < 30 else 30)
    fin_semana = (ahora + timedelta(days=dias)).replace(hour=23, minute=59)
    planes = [p for p in ES.planes(cfg, dias + 14) if p["lista"] > inicio]
    planes.sort(key=lambda p: p["lista"])
    hasta = max([p["lista"] for p in planes] + [fin_semana])
    ocupados = _ocupado(cfg, inicio, hasta)
    # huecos libres día por día
    huecos, d = [], inicio.replace(hour=0, minute=0)
    while d <= hasta:
        texto = c["fin_de_semana"] if d.weekday() >= 5 else c["entre_semana"]
        for v in _ventanas(texto, d):
            v = (max(v[0], inicio), v[1])
            if v[1] > v[0]:
                huecos += _restar(v, ocupados)
        d += timedelta(days=1)
    usado_dia = {}
    bloques, faltan = [], []
    for p in planes:
        e = p["entrega"]
        falta = float(p["horas"])
        for i in range(len(huecos)):
            while falta > 0.25:
                hi, hf = huecos[i]
                if hi >= p["lista"]:
                    break
                dia = hi.date()
                cupo = c["max_horas_dia"] - usado_dia.get(dia, 0)
                fin_hueco = min(hf, p["lista"])
                largo = min(falta, c["bloque_max"], cupo, (fin_hueco - hi).total_seconds() / 3600)
                largo = int(largo * 2) / 2                      # a la media hora, sin pasarse del hueco
                if largo < 1 and not (largo >= 0.5 and falta <= largo + 0.01):
                    break
                bf = hi + timedelta(hours=largo)
                bloques.append({"inicio": hi, "fin": bf, "titulo": ES.titulo_limpio(e["titulo"]), "curso": e["curso"],
                                "url": e.get("url", ""), "entrega": e, "nivel": p["nivel"]})
                usado_dia[dia] = usado_dia.get(dia, 0) + largo
                falta -= largo
                huecos[i] = (bf + timedelta(minutes=15), hf)    # descanso entre bloques
            if falta <= 0.25 or huecos[i][0] >= p["lista"]:
                if falta <= 0.25:
                    break
        if falta > 0.25:
            faltan.append((e, falta))
    bloques.sort(key=lambda b: b["inicio"])
    en_semana = [b for b in bloques if b["inicio"] <= fin_semana]
    horas = sum((b["fin"] - b["inicio"]).total_seconds() / 3600 for b in en_semana)
    return {"bloques": en_semana, "faltan": faltan, "horas": horas, "pesada": horas >= c["pesada"] or bool(faltan),
            "conectado": bool(ocupados) or bool((cfg.get("calendario") or {}).get("ical"))}


# ------------------------------------------------------------------ para tu calendario
def _fecha_cal(d):
    return d.strftime("%Y%m%dT%H%M%S")


def liga_google(b):
    detalle = f"Bloque para {b['titulo']}" + (f" de {b['curso']}" if b["curso"] else "") + \
              f", vence {b['entrega']['vence']:%d/%m %H:%M}."
    if b["url"]:
        detalle += f"\n{b['url']}"
    q = {"action": "TEMPLATE", "text": f"Hacer: {b['titulo']}"[:120],
         "dates": f"{_fecha_cal(b['inicio'])}/{_fecha_cal(b['fin'])}", "details": detalle,
         "ctz": str(getattr(b["inicio"].tzinfo, "key", "") or "America/Mexico_City")}
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def ics(bloques, ruta):
    """Un .ics con todos los bloques (en el cel se abre y los agrega)."""
    import uuid
    def esc(t):
        return str(t).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")
    lineas = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Onix//Plan de la semana//ES", "CALSCALE:GREGORIAN"]
    for b in bloques:
        lineas += ["BEGIN:VEVENT", f"UID:{uuid.uuid4()}@onix",
                   f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
                   f"DTSTART:{b['inicio'].astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
                   f"DTEND:{b['fin'].astimezone(timezone.utc):%Y%m%dT%H%M%SZ}",
                   f"SUMMARY:{esc('Hacer: ' + b['titulo'])}",
                   f"DESCRIPTION:{esc((b['curso'] + ' · ' if b['curso'] else '') + 'vence ' + b['entrega']['vence'].strftime('%d/%m %H:%M'))}",
                   "BEGIN:VALARM", "TRIGGER:-PT15M", "ACTION:DISPLAY", "DESCRIPTION:Bloque de estudio", "END:VALARM",
                   "END:VEVENT"]
    lineas.append("END:VCALENDAR")
    Path(ruta).write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8")
    return ruta


def _hora(d):
    return d.strftime("%I:%M").lstrip("0") + (" am" if d.hour < 12 else " pm")


def para_app(plan):
    """(html, botones) para la app: un botón por bloque (abre Google Calendar)."""
    from html import escape as E
    bl = plan["bloques"]
    if not bl and not plan["faltan"]:
        return "<b>Tu semana</b>\nNo tienes entregas de Canvas que planear en estos días.", []
    lineas = [f"<b>Tu semana</b> · {plan['horas']:g} h de trabajo"]
    if plan["pesada"]:
        lineas.append("Viene pesada, conviene adelantar desde hoy." if not plan["faltan"]
                      else "Viene pesada: no todo cabe en tus horarios antes de la fecha.")
    dia_actual = None
    for b in bl:
        d = b["inicio"].date()
        if d != dia_actual:
            dia_actual = d
            lineas.append(f"\n<b>{_DIAS[b['inicio'].weekday()]} {b['inicio'].day}</b>")
        curso = f" · <i>{E(b['curso'])}</i>" if b["curso"] else ""
        lineas.append(f"• {_hora(b['inicio'])} a {_hora(b['fin'])}: {E(b['titulo'])}{curso}")
    for e, h in plan["faltan"]:
        lineas.append(f"\nNo me cupieron {h:g} h de <b>{E(e['titulo'])}</b> antes de tenerla lista; "
                      f"vence {E(e['vence'].strftime('%d/%m %I:%M %p').lower())}. Mueve algo o dale en otro horario.")
    if not plan.get("conectado"):
        lineas.append("\nNo tengo tu calendario conectado, así que no sé qué horas tienes ocupadas (Ajustes > Cuenta).")
    if bl:
        lineas.append("\nToca un bloque para agregarlo a Google Calendar, o abre el .ics para agregarlos todos.")
    botones = [[(f"{_DIAS[b['inicio'].weekday()]} {_hora(b['inicio'])} · {b['titulo']}"[:60], liga_google(b))]
               for b in bl[:12]]
    return "\n".join(lineas), botones
