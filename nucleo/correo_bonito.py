"""Correos con presentación: lo que escribe Ónix (párrafos, «## secciones», listas, **negritas** y tablas con |) en un
HTML que se ve bien en Gmail, Outlook y el cel, con el encabezado y la firma de tu marca.

Todo va en tablas y estilos en línea, que es lo único que respetan todos los lectores de correo; nada de imágenes de
fuera ni letras que se bajan (Gmail las bloquea). Todo el texto se escapa antes de entrar al HTML: lo que escribió
Claude a partir de un correo de fuera nunca se vuelve código.
"""
import html as _h
import re

# las marcas que ya se conocen; cualquier otro nombre sale con el mismo diseño y un azul oscuro neutro
MARCAS = {
    "gamz": {"nombre": "GAMZ", "razon": "GAMZ", "color": "#1C2F53", "claro": "#EEF1F6",
             "lema": "Software, bots y automatizaciones a la medida"},
}
LETRA = "'Helvetica Neue', Helvetica, Arial, sans-serif"


def marca(nombre):
    n = str(nombre or "").strip()
    base = MARCAS.get(re.sub(r"[^a-z]", "", n.lower())[:4]) or MARCAS.get(n.lower())
    if base:
        return dict(base)
    return {"nombre": n or "Ónix", "razon": n, "color": "#23324A", "claro": "#EFF1F4", "lema": ""}


def _en_linea(t):
    """Escapa y luego pone las **negritas**."""
    t = _h.escape(t, quote=False)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)


def _bloques(texto):
    """Parte el texto en bloques: ("p", líneas), ("h", texto), ("ul", [renglones]), ("tabla", [[celdas]])."""
    lineas = str(texto or "").replace("\r", "").split("\n")
    out, i = [], 0
    while i < len(lineas):
        l = lineas[i].rstrip()
        if not l.strip():
            i += 1
            continue
        if re.match(r"^\s*#{1,3}\s+", l):
            out.append(("h", re.sub(r"^\s*#{1,3}\s+", "", l).strip()))
            i += 1
            continue
        if re.match(r"^\s*[-*•]\s+", l):
            items = []
            while i < len(lineas) and re.match(r"^\s*[-*•]\s+", lineas[i]):
                items.append(re.sub(r"^\s*[-*•]\s+", "", lineas[i]).strip())
                i += 1
            out.append(("ul", items))
            continue
        if l.count("|") >= 1 and i + 1 < len(lineas) and lineas[i + 1].count("|") >= 1:
            filas = []
            while i < len(lineas) and lineas[i].count("|") >= 1:
                celdas = [c.strip() for c in lineas[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in celdas if c):   # la línea de ---|--- de markdown
                    filas.append(celdas)
                i += 1
            out.append(("tabla", filas))
            continue
        parrafo = []
        while i < len(lineas) and lineas[i].strip() and not re.match(r"^\s*(#{1,3}\s|[-*•]\s)", lineas[i]) \
                and not (lineas[i].count("|") >= 1 and i + 1 < len(lineas) and lineas[i + 1].count("|") >= 1):
            parrafo.append(lineas[i].strip())
            i += 1
        out.append(("p", parrafo))
    return out


def texto_plano(texto):
    """La versión sin HTML (para quien no lo ve): sin asteriscos ni gatos."""
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", str(texto or ""))
    t = re.sub(r"(?m)^\s*#{1,3}\s+", "", t)
    t = re.sub(r"(?m)^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$\n?", "", t)
    t = re.sub(r"(?m)^\s*\|(.*)\|\s*$", lambda m: "   ".join(c.strip() for c in m.group(1).split("|")), t)
    return t.strip()


def html(texto, m, quien=""):
    """El correo completo. m: lo que regresa marca(). quien: a nombre de quién contesta Ónix."""
    color, claro = m["color"], m["claro"]
    cuerpo = []
    for tipo, x in _bloques(texto):
        if tipo == "h":
            cuerpo.append(f'<tr><td style="padding:22px 0 6px;font:600 15px/1.4 {LETRA};color:{color};">'
                          f'{_en_linea(x)}</td></tr>')
        elif tipo == "p":
            cuerpo.append(f'<tr><td style="padding:0 0 14px;font:400 15px/1.6 {LETRA};color:#24272C;">'
                          f'{"<br>".join(_en_linea(l) for l in x)}</td></tr>')
        elif tipo == "ul":
            items = "".join(f'<tr><td style="width:18px;vertical-align:top;padding:0 0 8px;font:400 15px/1.6 {LETRA};'
                            f'color:{color};">&#8211;</td><td style="padding:0 0 8px;font:400 15px/1.6 {LETRA};'
                            f'color:#24272C;">{_en_linea(it)}</td></tr>' for it in x)
            cuerpo.append(f'<tr><td style="padding:0 0 10px;"><table role="presentation" cellpadding="0" '
                          f'cellspacing="0" border="0" width="100%">{items}</table></td></tr>')
        elif tipo == "tabla" and x:
            cab, *filas = x
            ancho = max(len(f) for f in x)
            th = "".join(f'<td style="padding:10px 12px;font:600 13px/1.4 {LETRA};color:#FFFFFF;background:{color};'
                         f'{"text-align:right;" if j == ancho - 1 and j else ""}">{_en_linea(c)}</td>'
                         for j, c in enumerate(cab + [""] * (ancho - len(cab))))
            trs = ""
            for k, f in enumerate(filas):
                f = f + [""] * (ancho - len(f))
                fondo = claro if k % 2 else "#FFFFFF"
                ultima = k == len(filas) - 1 and re.search(r"total", " ".join(f).lower())
                peso = 600 if ultima else 400
                trs += "<tr>" + "".join(
                    f'<td style="padding:10px 12px;font:{peso} 14px/1.45 {LETRA};color:#24272C;background:{fondo};'
                    f'border-top:1px solid #E3E6EA;{"text-align:right;white-space:nowrap;" if j == ancho - 1 and j else ""}">'
                    f'{_en_linea(c)}</td>' for j, c in enumerate(f)) + "</tr>"
            cuerpo.append(f'<tr><td style="padding:4px 0 18px;"><table role="presentation" cellpadding="0" '
                          f'cellspacing="0" border="0" width="100%" style="border-collapse:collapse;border:1px solid '
                          f'#E3E6EA;"><tr>{th}</tr>{trs}</table></td></tr>')
    nombre = _h.escape(m["nombre"])
    razon = _h.escape(m.get("razon") or "")
    lema = _h.escape(m.get("lema") or "")
    yo = _h.escape(quien or "")
    primero = _h.escape((quien or "").split()[0]) if quien else "Él"
    firma = (f'<tr><td style="padding:18px 0 0;border-top:1px solid #E3E6EA;font:400 13px/1.55 {LETRA};color:#5B616B;">'
             f'<strong style="color:#24272C;">Ónix</strong>, asistente de {yo or "la persona a quien escribiste"}'
             f'{f" en {razon}" if razon and razon != nombre else ""}'.rstrip(".") + f'.<br>{primero} revisa este correo en cuanto '
             f'regrese.</td></tr>')
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><title>{nombre}</title></head>
<body style="margin:0;padding:0;background:#F3F4F6;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background:#F3F4F6;">
<tr><td align="center" style="padding:28px 12px;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" style="width:100%;max-width:600px;
background:#FFFFFF;border:1px solid #E3E6EA;">
<tr><td style="background:{color};padding:22px 32px;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%"><tr>
<td style="font:600 20px/1 {LETRA};letter-spacing:6px;color:#FFFFFF;">{nombre}</td>
<td align="right" style="font:400 12px/1.4 {LETRA};color:#C9D1DE;">{lema}</td>
</tr></table></td></tr>
<tr><td style="padding:30px 32px 28px;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%">
{"".join(cuerpo)}
{firma}
</table></td></tr>
<tr><td style="background:{claro};padding:14px 32px;font:400 11px/1.5 {LETRA};color:#6B717B;">
{razon or nombre}</td></tr>
</table></td></tr></table></body></html>"""
