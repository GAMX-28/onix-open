"""Lo que salió de tus clases y juntas, juntado para la app sin gastar Claude (lee los datos.json que ya hay).

- En el resumen de la mañana: las fechas que se dijeron en clase y caen en los próximos días («Examen parcial de
  IoT, martes 9:00, lo dijo el profe el lunes»).
- En la noche (21:30 por defecto, resumen_noche en la config): qué grabaste hoy, de cada una el arranque del
  resumen y lo que quedó pendiente, y lo que viene mañana. Si hoy no grabaste nada, no manda nada.
"""
import html
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _grabaciones(desde, hasta=None):
    from . import biblioteca as BI
    out = []
    for f in BI.lista():
        if f["inicio"] < desde:
            break                                   # vienen de la más nueva a la más vieja
        if hasta and f["inicio"] >= hasta:
            continue
        try:
            datos = json.loads((Path(f["carpeta"]) / "datos.json").read_text(encoding="utf-8"))
        except Exception:
            datos = {}
        out.append((f, datos))
    return out


def _cuando(fecha, hora=""):
    d = datetime.strptime(fecha, "%Y-%m-%d").date()
    hoy = datetime.now().date()
    n = (d - hoy).days
    dia = "hoy" if n == 0 else "mañana" if n == 1 else f"el {_DIAS[d.weekday()]} {d.day}"
    return dia + (f" a las {hora}" if hora else "")


def fechas_proximas(dias=7, desde_hace=45):
    """[(fecha, hora, que, de dónde)] de lo que se dijo en tus grabaciones de las últimas semanas y cae pronto."""
    hoy = datetime.now().date()
    limite = hoy + timedelta(days=dias)
    vistas, out = set(), []
    for f, d in _grabaciones(time.time() - desde_hace * 86400):
        for x in d.get("fechas") or []:
            fecha = x.get("fecha") or ""
            try:
                dia = datetime.strptime(fecha, "%Y-%m-%d").date()
            except ValueError:
                continue
            if not hoy <= dia <= limite:
                continue
            clave = (fecha, (x.get("que") or "").lower()[:40])
            if clave in vistas:                     # lo mismo dicho en dos clases: una vez
                continue
            vistas.add(clave)
            de = f["materia"] or d.get("titulo_editado") or f["titulo"] or "una grabación"
            out.append((fecha, x.get("hora") or "", x.get("que") or "", de, f["inicio"]))
    out.sort(key=lambda t: (t[0], t[1] or "99"))
    return out


def para_la_manana(dias=7):
    """Bloque HTML para el resumen de la mañana (o None si no hay nada)."""
    fs = fechas_proximas(dias)
    if not fs:
        return None
    filas = []
    for fecha, hora, que, de, cuando in fs[:8]:
        dijo = datetime.fromtimestamp(cuando)
        filas.append(f"• {html.escape(que)}, {_cuando(fecha, hora)} "
                     f"<i>({html.escape(de)}, se dijo el {_DIAS[dijo.weekday()]})</i>")
    return "<b>De tus clases</b>\n" + "\n".join(filas)


def de_la_noche():
    """El repaso de lo que grabaste hoy, en HTML para la app (None si hoy no hubo grabaciones)."""
    inicio = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    hoy = list(reversed(_grabaciones(inicio)))
    if not hoy:
        return None
    partes = [f"<b>Tu día en clases</b> · {len(hoy)} {'grabaciones' if len(hoy) != 1 else 'grabación'}"]
    for f, d in hoy:
        titulo = d.get("titulo_editado") or f["titulo"] or "Grabación"
        cab = f"<b>{html.escape(titulo)}</b>" + (f" · {html.escape(f['materia'])}" if f["materia"] else "") + \
              f" · {round((f['duracion'] or 0) / 60)} min"
        res = (d.get("resumen") or "").split("\n\n")[0]
        if len(res) > 380:
            res = res[:380].rsplit(" ", 1)[0] + "…"
        bloque = [cab]
        if res:
            bloque.append(html.escape(res))
        pend = [p.get("que", "") + (f" ({p['cuando']})" if p.get("cuando") else "") for p in d.get("pendientes") or []]
        if pend:
            bloque.append("Pendientes:\n" + "\n".join(f"• {html.escape(p)}" for p in pend[:5]))
        marcas = d.get("marcas") or []
        if marcas:
            bloque.append(f"Marcaste {len(marcas)} momento{'s' if len(marcas) != 1 else ''}: " +
                          "; ".join(html.escape(m.get("que", "")[:80]) for m in marcas[:3]))
        partes.append("\n".join(bloque))
    manana = [x for x in fechas_proximas(2) if x[0] == (datetime.now().date() + timedelta(days=1)).isoformat()]
    if manana:
        partes.append("<b>Mañana</b>\n" + "\n".join(f"• {html.escape(q)}{' a las ' + h if h else ''}"
                                                   for _, h, q, _, _ in manana[:5]))
    tarjetas = sum(len(d.get("tarjetas") or []) for _, d in hoy)
    if tarjetas:
        partes.append(f"Tienes {tarjetas} tarjetas nuevas para repasar en Grabaciones. "
                      "Dime «mándame un quiz de hoy» y te lo paso aquí.")
    return "\n\n".join(partes)


def toca_noche(cfg):
    """True si ya es hora del resumen de la noche y no se ha mandado hoy."""
    conf = cfg.get("resumen_noche") or {}
    if not conf.get("activo", True):
        return False
    try:
        h, m = (int(x) for x in str(conf.get("hora", "21:30")).split(":")[:2])
    except ValueError:
        h, m = 21, 30
    ahora = time.localtime()
    minutos = ahora.tm_hour * 60 + ahora.tm_min
    marca = Path.home() / ".onix" / "resumen_noche.txt"
    ya = marca.read_text().strip() if marca.exists() else ""
    return ya != time.strftime("%Y-%m-%d") and h * 60 + m <= minutos < 24 * 60


def ya_mande_noche():
    marca = Path.home() / ".onix" / "resumen_noche.txt"
    marca.parent.mkdir(parents=True, exist_ok=True)
    marca.write_text(time.strftime("%Y-%m-%d"))
