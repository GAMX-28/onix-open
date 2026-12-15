"""Tus pedidos en camino, leídos de tu Gmail (solo lectura, con la misma contraseña de app de Ónix).

Viene APAGADO: se prende en Ajustes > Extras. Cada 30 min busca correos de tiendas y paqueterías (Amazon, Mercado Libre, Shein, Liverpool, DHL, Estafeta,
FedEx, 99minutos...; los de remitentes que no conoce los ignora) y saca en qué va cada pedido: confirmado, enviado, en camino, llega hoy, entregado o con
problema. Te avisa en la app cuando cambia, y si algo lleva 3 días sin moverse. Sin Claude: no gasta créditos.
"""
import email
import json
import logging
import re
import time
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "pedidos.json"

TIENDAS = {   # parte del correo del remitente -> nombre
    "amazon": "Amazon", "mercadolibre": "Mercado Libre", "mercadolivre": "Mercado Libre", "shein": "Shein",
    "liverpool": "Liverpool", "coppel": "Coppel", "walmart": "Walmart", "bodegaaurrera": "Bodega Aurrera",
    "sears": "Sears", "palaciodehierro": "Palacio de Hierro", "aliexpress": "AliExpress", "temu": "Temu",
    "sanborns": "Sanborns", "costco": "Costco", "homedepot": "Home Depot", "elektra": "Elektra", "cyberpuerta": "Cyberpuerta",
    "ddtech": "DDTech", "apple": "Apple", "samsung": "Samsung", "nike": "Nike", "adidas": "Adidas", "zara": "Zara",
    "shopify": "Tienda en línea", "dhl": "DHL", "estafeta": "Estafeta", "fedex": "FedEx", "ups.com": "UPS",
    "99minutos": "99 Minutos", "paquetexpress": "Paquetexpress", "redpack": "Redpack", "jtexpress": "J&T",
    "imile": "iMile", "correosdemexico": "Correos de México", "sendex": "Sendex", "envia.com": "Envia",
    "skydropx": "Skydropx", "uber": None, "rappi": None, "didi": None,    # comida: no
}
# (estado, prioridad, patrón) en asunto o texto; el de mayor prioridad que aparezca gana
ESTADOS = [
    ("Entregado", 6, r"\b(entregad[oa]s?|fue entregado|se entreg[oó]|delivered|ya lleg[oó]|recibiste tu)"),
    ("Problema", 5, r"\b(retras|demora|no pudimos entregar|intento de entrega|devuel|cancelad|problema con tu|"
                    r"incidencia|delayed|unable to deliver|reprogramad)"),
    ("Llega hoy", 4, r"\b(llega hoy|llegar[aá] hoy|en reparto|en ruta de entrega|out for delivery|arriving today|"
                     r"sale a reparto|hoy te lo entregamos|est[aá] por llegar)"),
    ("En camino", 3, r"\b(en camino|en tr[aá]nsito|in transit|va en camino|lleg[oó] a|centro de distribuci[oó]n|"
                     r"est[aá] viajando)"),
    ("Enviado", 2, r"\b(enviad[oa]|sali[oó]|despachad|shipped|ya va|preparamos tu env[ií]o|gu[ií]a de rastreo|"
                   r"tracking number|n[uú]mero de rastreo|fue enviado)"),
    ("Confirmado", 1, r"\b(confirmaci[oó]n de (tu )?(pedido|compra)|pedido (realizado|confirmado|recibido)|"
                      r"gracias por tu (compra|pedido)|order confirm|compra confirmada|recibimos tu (pedido|compra))"),
]
_LLEGA = re.compile(r"\b(?:llega(?:r[aá])?|entrega(?:remos)?(?: estimada)?|arriving|lleg[aá] entre)\s*(?:el|:)?\s*"
                    r"((?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|hoy|ma[nñ]ana)?[\s,]*\d{1,2}"
                    r"(?:\s*(?:de|y el|al|-)\s*\d{1,2})?\s*(?:de\s+)?[a-záéíóú]{3,10}\.?)", re.I)
_NUMERO = [re.compile(r"\b(\d{3}-\d{7}-\d{7})\b"),                                    # Amazon
           re.compile(r"(?:pedido|orden|order|compra|venta)\s*(?:n[uú]m(?:ero)?\.?|no\.?|#)?\s*:?\s*#?\s*"
                      r"([A-Z0-9][A-Z0-9-]{5,24})\b", re.I),
           re.compile(r"#\s?(\d{8,16})\b")]
_RASTREO = re.compile(r"(?:gu[ií]a|rastreo|tracking)(?:\s*(?:n[uú]mero|number|no\.?|#))?\s*:?\s*([A-Z0-9]{8,30})\b", re.I)


def _cargar():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except Exception:
        return {"pedidos": {}, "vistos": [], "iniciado": False}


def _guardar(d):
    d["vistos"] = d.get("vistos", [])[-1500:]
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _tienda(remitente, asunto):
    nombre, direccion = parseaddr(remitente or "")
    hay = f"{direccion} {nombre}".lower().replace(" ", "")
    for clave, t in TIENDAS.items():
        if clave in hay:
            return t, True
    return (nombre or direccion.split("@")[-1]), False


def _texto(msg):
    """El texto del correo (plain, o el html sin etiquetas)."""
    import html as H
    plano, html_ = "", ""
    for parte in msg.walk():
        tipo = parte.get_content_type()
        if parte.get_content_maintype() == "multipart":
            continue
        try:
            datos = parte.get_payload(decode=True) or b""
            t = datos.decode(parte.get_content_charset() or "utf-8", errors="replace")
        except Exception:
            continue
        if tipo == "text/plain" and not plano:
            plano = t
        elif tipo == "text/html" and not html_:
            html_ = t
    if not plano and html_:
        h = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html_)
        plano = H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?i)<br\s*/?>|</p>|</tr>|</div>", "\n", h)))
    return re.sub(r"[ \t\r]+", " ", plano)[:20000]


def _estado(texto):
    mejor = None
    for nombre, prio, pat in ESTADOS:
        if re.search(pat, texto, re.I) and (mejor is None or prio > mejor[1]):
            mejor = (nombre, prio)
    return mejor


def _numero(texto):
    for r in _NUMERO:
        m = r.search(texto)
        if m and any(ch.isdigit() for ch in m.group(1)):
            return m.group(1).upper()
    return ""


def _clave(tienda, numero, asunto):
    if numero:
        return f"{tienda}:{numero}"
    limpio = re.sub(r"(?i)\b(tu|su|el|la|pedido|paquete|env[ií]o|compra|ya|fue|est[aá]|va|en camino|enviado|entregado|"
                    r"llega hoy|confirmaci[oó]n|de|del)\b", " ", asunto)
    return f"{tienda}:{' '.join(limpio.lower().split())[:40]}"


def _todo_el_correo(m):
    carpeta = '"[Gmail]/All Mail"'
    try:
        _, carpetas = m.list()
        for linea in carpetas or []:
            l = linea.decode("utf-8", "replace") if isinstance(linea, bytes) else str(linea)
            if "\\All" in l:
                carpeta = l.split(' "/" ')[-1].strip()
                break
    except Exception:
        pass
    return carpeta


def revisar(cfg, dias=21):
    """Lee los correos nuevos de pedidos. Regresa [(pedido, estado_anterior)] de los que cambiaron."""
    from . import google as G
    datos = _cargar()
    vistos = set(datos.get("vistos", []))
    pedidos = datos.setdefault("pedidos", {})
    m, _ = G._imap(cfg)
    cambios = []
    try:
        m.select(_todo_el_correo(m), readonly=True)
        quien = " OR ".join(f"from:{k}" for k, v in TIENDAS.items() if v)
        consulta = (f"newer_than:{dias}d ({quien} OR subject:(pedido OR envio OR enviado OR entregado OR paquete OR "
                    f"camino OR order OR shipped OR rastreo)) -category:promotions")        # solo ASCII: IMAP no acepta acentos aquí
        _, res = m.search(None, "X-GM-RAW", f'"{consulta}"')
        ids = (res[0] or b"").split()[-120:]
        for i in ids:
            _, partes = m.fetch(i, "(X-GM-MSGID BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            cab = next((p for p in partes if isinstance(p, tuple)), None)
            if not cab:
                continue
            gid = re.search(rb"X-GM-MSGID (\d+)", cab[0])
            gid = gid.group(1).decode() if gid else i.decode()
            if gid in vistos:
                continue
            vistos.add(gid)
            msg = email.message_from_bytes(cab[1])
            asunto = G._dec(msg.get("Subject"))
            tienda, conocida = _tienda(G._dec(msg.get("From")), asunto)
            if tienda is None or not conocida:
                continue
            _, cuerpo = m.fetch(i, "(BODY.PEEK[])")
            crudo = next((p[1] for p in cuerpo if isinstance(p, tuple)), b"")
            if len(crudo) > 3_000_000:
                crudo = crudo[:3_000_000]
            texto = _texto(email.message_from_bytes(crudo))
            todo = f"{asunto}\n{texto[:6000]}"
            est = _estado(asunto) or _estado(texto[:3000])
            if not est:
                continue
            try:
                fecha = parsedate_to_datetime(msg.get("Date")).timestamp()
            except Exception:
                fecha = time.time()
            numero = _numero(todo)
            clave = _clave(tienda, numero, asunto)
            p = pedidos.get(clave) or {"tienda": tienda, "numero": numero, "asunto": asunto[:120], "estado": None,
                                       "prio": 0, "actualizado": 0, "primero": fecha, "avisado_quieto": False,
                                       "conocida": True}
            if fecha < p.get("actualizado", 0) and est[1] <= p.get("prio", 0):
                pedidos[clave] = p
                continue
            antes = p.get("estado")
            llega = _LLEGA.search(todo)
            rastreo = _RASTREO.search(todo)
            p.update(estado=est[0], prio=est[1], actualizado=max(fecha, p.get("actualizado", 0)), asunto=asunto[:120],
                     avisado_quieto=False if est[0] != antes else p.get("avisado_quieto", False))
            if llega:
                p["llega"] = " ".join(llega.group(1).split())[:40]
            if rastreo:
                p["rastreo"] = rastreo.group(1)
            pedidos[clave] = p
            if est[0] != antes:
                cambios.append((dict(p, clave=clave), antes))
    finally:
        try:
            m.logout()
        except Exception:
            pass
    ahora = time.time()
    for k in [k for k, p in pedidos.items() if (p["estado"] == "Entregado" and ahora - p["actualizado"] > 4 * 86400)
              or ahora - p["actualizado"] > 45 * 86400]:
        pedidos.pop(k, None)                       # ya llegó hace días o ya es muy viejo
    datos["vistos"] = list(vistos)
    primera = not datos.get("iniciado")
    datos["iniciado"] = True
    datos.setdefault("desde", time.time())
    _guardar(datos)
    return [] if primera else cambios              # la primera vez solo aprende, no te llena de avisos


def quietos(dias=3):
    """Pedidos enviados o en camino que llevan `dias` días sin moverse (los marca para avisar una vez)."""
    datos = _cargar()
    desde = datos.get("desde") or time.time()
    salida = []
    for k, p in datos.get("pedidos", {}).items():
        if not p.get("conocida") or p["actualizado"] < desde:
            continue                               # spam de antes o un correo viejo de cuando empezó a vigilar
        if p["estado"] in ("Enviado", "En camino") and time.time() - p["actualizado"] > dias * 86400 \
                and not p.get("avisado_quieto"):
            p["avisado_quieto"] = True
            salida.append(p)
    if salida:
        _guardar(datos)
    return salida


def activos():
    return sorted([p for p in _cargar().get("pedidos", {}).values() if p.get("conocida") and (
        p["estado"] != "Entregado" or time.time() - p["actualizado"] < 2 * 86400)], key=lambda p: -p["actualizado"])


def _cuando(t):
    d = int((time.time() - t) // 86400)
    return "hoy" if d == 0 else "ayer" if d == 1 else f"hace {d} días"


def frase(p):
    extra = f", llega {p['llega']}" if p.get("llega") and p["estado"] not in ("Entregado",) else ""
    num = f" ({p['numero']})" if p.get("numero") else ""
    return f"{p['tienda']}{num}: {p['estado'].lower()}{extra}, último correo {_cuando(p['actualizado'])}"


def resumen():
    a = activos()
    if not a:
        return "No veo pedidos en camino en tu correo de las últimas 3 semanas"
    return f"Tienes {len(a)} pedido{'s' if len(a) != 1 else ''}: " + "; ".join(frase(p) for p in a[:6])


def tg_lista():
    from html import escape as E
    a = activos()
    if not a:
        return "<b>Tus pedidos</b>\nNo veo pedidos en camino en tu correo de las últimas 3 semanas."
    lineas = ["<b>Tus pedidos</b>"]
    for p in a[:15]:
        lineas.append(f"• <b>{E(p['tienda'])}</b> · {E(p['estado'])}" + (f" · llega {E(p['llega'])}" if p.get("llega") and p["estado"] != "Entregado" else ""))
        lineas.append(f"   {E(p['asunto'][:80])}")
        if p.get("rastreo"):
            lineas.append(f"   Guía: <code>{E(p['rastreo'])}</code>")
    return "\n".join(lineas)


def tg_cambio(p, antes):
    from html import escape as E
    cab = {"Entregado": "Ya llegó tu pedido", "Llega hoy": "Tu pedido llega hoy", "Problema": "Ojo con tu pedido",
           "En camino": "Tu pedido va en camino", "Enviado": "Ya enviaron tu pedido", "Confirmado": "Pedido confirmado"}
    lineas = [f"<b>{cab.get(p['estado'], 'Tu pedido')}</b>", f"{E(p['tienda'])}" + (f" · {E(p['numero'])}" if p.get("numero") else ""),
              E(p["asunto"][:100])]
    if p.get("llega") and p["estado"] != "Entregado":
        lineas.append(f"Llega: {E(p['llega'])}")
    if p.get("rastreo"):
        lineas.append(f"Guía: <code>{E(p['rastreo'])}</code>")
    return "\n".join(lineas)
