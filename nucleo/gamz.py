"""Modo GAMZ: tus prospectos y clientes, seguimientos y cotizaciones.

- Prospectos en ~/.onix/gamz.json: nombre, negocio, contacto, etapa (prospecto, contactado, cotizado,
  negociando, cliente, perdido), qué servicio, monto, notas y cuándo darle seguimiento.
- Cada mañana entre semana (10 am) te dice a quién te toca darle seguimiento, con un botón para que Ónix te
  haga el borrador con tu estilo. El borrador te lo enseña y solo lo manda cuando tú le digas.
- Cotizaciones en Word (y PDF si tienes Word) con folio GAMZ-AAAA-NNN, en Escritorio\\Ónix\\GAMZ\\Cotizaciones,
  con la marca: GAMZ, azul marino #1C2F53, el mosaico sin letras, sin RFC ni ciudad.
"""
import json
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "gamz.json"
ETAPAS = ["prospecto", "contactado", "cotizado", "negociando", "cliente", "perdido"]
MARINO = "1C2F53"
RAZON = "GAMZ"


def _cargar():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except Exception:
        return {"prospectos": [], "folio": 0}


def _guardar(d):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def _n(t):
    import unicodedata
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").split())


def _fecha(t):
    """'2026-10-08', 'mañana', 'en 3 días', 'el lunes' -> 'AAAA-MM-DD' (o '' si no se entiende)."""
    t = _n(t)
    if not t:
        return ""
    hoy = date.today()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", t):
        return t
    if t in ("hoy",):
        return hoy.isoformat()
    if t in ("manana",):
        return (hoy + timedelta(days=1)).isoformat()
    m = re.search(r"en (\d+) (dia|semana)", t)
    if m:
        return (hoy + timedelta(days=int(m.group(1)) * (7 if m.group(2) == "semana" else 1))).isoformat()
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
    for i, d in enumerate(dias):
        if d in t:
            delta = (i - hoy.weekday()) % 7 or 7
            return (hoy + timedelta(days=delta)).isoformat()
    m = re.match(r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?$", t)
    if m:
        a = int(m.group(3) or hoy.year)
        a = a + 2000 if a < 100 else a
        try:
            return date(a, int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return ""
    return ""


def buscar(clave):
    d = _cargar()
    c = _n(clave)
    for p in d["prospectos"]:
        if p["id"] == clave or c and (c == _n(p["nombre"]) or c == _n(p.get("negocio"))):
            return p
    for p in d["prospectos"]:
        if c and (c in _n(p["nombre"]) or c in _n(p.get("negocio"))):
            return p
    return None


def agregar(nombre, negocio="", contacto="", servicio="", etapa="prospecto", proximo="", nota="", monto=None):
    d = _cargar()
    hoy = date.today().isoformat()
    p = {"id": uuid.uuid4().hex[:6], "nombre": nombre.strip(), "negocio": negocio.strip(), "contacto": contacto.strip(),
         "servicio": servicio.strip(), "etapa": etapa if etapa in ETAPAS else "prospecto", "monto": monto,
         "creado": hoy, "ultimo": hoy if etapa != "prospecto" else "", "proximo": _fecha(proximo) or
         (date.today() + timedelta(days=3)).isoformat(), "notas": [f"{hoy}: {nota}"] if nota else []}
    d["prospectos"].append(p)
    _guardar(d)
    return p


def actualizar(clave, **cambios):
    d = _cargar()
    p = next((x for x in d["prospectos"] if x["id"] == (buscar(clave) or {}).get("id")), None)
    if not p:
        return None
    hoy = date.today().isoformat()
    for k in ("nombre", "negocio", "contacto", "servicio"):
        if cambios.get(k):
            p[k] = cambios[k].strip()
    if cambios.get("etapa") in ETAPAS:
        p["etapa"] = cambios["etapa"]
    if cambios.get("monto") not in (None, ""):
        p["monto"] = cambios["monto"]
    if cambios.get("contactado"):
        p["ultimo"] = hoy
        if not cambios.get("proximo"):
            p["proximo"] = (date.today() + timedelta(days=4)).isoformat()
        if p["etapa"] == "prospecto":
            p["etapa"] = "contactado"
    if cambios.get("proximo"):
        p["proximo"] = _fecha(cambios["proximo"]) or p.get("proximo", "")
    if cambios.get("nota"):
        p["notas"] = (p.get("notas") or [])[-30:] + [f"{hoy}: {cambios['nota'].strip()}"]
    _guardar(d)
    return p


def lista(etapa=""):
    ps = _cargar()["prospectos"]
    if etapa:
        ps = [p for p in ps if p["etapa"] == etapa]
    orden = {e: i for i, e in enumerate(ETAPAS)}
    return sorted(ps, key=lambda p: (orden.get(p["etapa"], 9), p.get("proximo") or "9999"))


def toca_hoy():
    hoy = date.today().isoformat()
    return [p for p in lista() if p["etapa"] not in ("cliente", "perdido") and p.get("proximo") and p["proximo"] <= hoy]


def frase(p):
    neg = f" ({p['negocio']})" if p.get("negocio") else ""
    serv = f", {p['servicio']}" if p.get("servicio") else ""
    monto = f", ${float(p['monto']):,.0f}" if p.get("monto") not in (None, "") else ""
    ult = f", último contacto {p['ultimo']}" if p.get("ultimo") else ", sin contactar"
    prox = f", seguimiento {p['proximo']}" if p.get("proximo") and p["etapa"] not in ("cliente", "perdido") else ""
    return f"{p['nombre']}{neg}: {p['etapa']}{serv}{monto}{ult}{prox}"


def detalle(p):
    notas = "\n".join(p.get("notas") or []) or "sin notas"
    return f"{frase(p)}\nContacto: {p.get('contacto') or 'no lo tengo'}\nNotas:\n{notas}"


def tg_lista():
    from html import escape as E
    ps = lista()
    if not ps:
        return "<b>GAMZ</b>\nNo tienes prospectos. Dime <i>agrega a Juan de la taquería como prospecto para un bot de WhatsApp</i>."
    lineas = ["<b>GAMZ · prospectos y clientes</b>"]
    actual = None
    for p in ps[:30]:
        if p["etapa"] != actual:
            actual = p["etapa"]
            lineas.append(f"\n<b>{actual.capitalize()}</b>")
        extra = f" · {E(p['servicio'])}" if p.get("servicio") else ""
        prox = f" · seguimiento {p['proximo'][8:]}/{p['proximo'][5:7]}" if p.get("proximo") and actual not in ("cliente", "perdido") else ""
        lineas.append(f"• {E(p['nombre'])}{' (' + E(p['negocio']) + ')' if p.get('negocio') else ''}{extra}{prox}")
    return "\n".join(lineas)


def seguimiento_app(ps):
    from html import escape as E
    lineas = ["<b>Seguimientos de hoy</b>"]
    for p in ps[:10]:
        ult = f"último contacto {p['ultimo']}" if p.get("ultimo") else "no le has escrito"
        lineas.append(f"• <b>{E(p['nombre'])}</b>{' (' + E(p['negocio']) + ')' if p.get('negocio') else ''} · {p['etapa']}, {ult}")
        if p.get("notas"):
            lineas.append(f"   <i>{E(p['notas'][-1][:100])}</i>")
    lineas.append("\nToca uno y te hago el borrador; no lo mando hasta que me digas.")
    botones = [[(f"Borrador para {p['nombre']}"[:40], f"ext:gamz:borrador:{p['id']}"),
                ("Mañana", f"ext:gamz:posponer:{p['id']}")] for p in ps[:8]]
    return "\n".join(lineas), botones


# ------------------------------------------------------------------ cotización
def logo_documentos():
    """El logo para documentos (marca/gamz-razon-social.png junto a Ónix, o en Escritorio\\Ónix\\GAMZ)."""
    try:
        from . import rutas
        candidatos = [rutas.DATOS / "marca" / "gamz-razon-social.png", rutas.RECURSOS / "marca" / "gamz-razon-social.png"]
    except Exception:
        candidatos = []
    try:
        from . import acciones as A
        candidatos.append(A.carpeta_onix("GAMZ") / "gamz-razon-social.png")
    except Exception:
        pass
    return next((p for p in candidatos if p.exists()), None)


def _celda_color(celda, hexa):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tcPr = celda._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hexa)
    tcPr.append(sh)


def _sin_bordes(tabla):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tblPr = tabla._tbl.tblPr
    bordes = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{lado}")
        b.set(qn("w:val"), "nil")
        bordes.append(b)
    tblPr.append(bordes)


def _anchos(tabla, anchos):
    """Fija el ancho de cada columna (Word y LibreOffice ignoran el de la celda si la tabla se autoajusta)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    tabla.autofit = False
    grid = tabla._tbl.tblGrid
    for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
        if i < len(anchos):
            gc.set(qn("w:w"), str(int(anchos[i].twips)))
    tblPr = tabla._tbl.tblPr
    lay = OxmlElement("w:tblLayout")
    lay.set(qn("w:type"), "fixed")
    tblPr.append(lay)
    for fila in tabla.rows:
        for i, c in enumerate(fila.cells):
            if i < len(anchos):
                c.width = anchos[i]


def _sin_margen_celdas(tabla):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    mar = OxmlElement("w:tblCellMar")
    for lado in ("left", "right"):
        m = OxmlElement(f"w:{lado}")
        m.set(qn("w:w"), "0")
        m.set(qn("w:type"), "dxa")
        mar.append(m)
    tabla._tbl.tblPr.append(mar)


def _al_margen(tabla, dxa=108):
    """Mete la tabla lo que mide el relleno de sus celdas para que su borde quede parejo con el margen."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    ind = OxmlElement("w:tblInd")
    ind.set(qn("w:w"), str(dxa))
    ind.set(qn("w:type"), "dxa")
    tabla._tbl.tblPr.append(ind)


def _linea_abajo(parrafo, hexa, grosor=8):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    pPr = parrafo._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    b = OxmlElement("w:bottom")
    b.set(qn("w:val"), "single")
    b.set(qn("w:sz"), str(grosor))
    b.set(qn("w:space"), "1")
    b.set(qn("w:color"), hexa)
    bdr.append(b)
    pPr.append(bdr)


def _pesos(v):
    return f"${v:,.2f}"


def cotizacion(cliente, conceptos, notas="", vigencia_dias=15, anticipo=50, iva="mas_iva", carpeta=None):
    """conceptos = [{"concepto", "detalle", "cantidad", "precio"}]. Regresa (ruta_docx, ruta_pdf o None, folio, total)."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    d = _cargar()
    d["folio"] = int(d.get("folio") or 0) + 1
    folio = f"GAMZ-{date.today().year}-{d['folio']:03d}"
    _guardar(d)
    p = buscar(cliente) if isinstance(cliente, str) else None
    nombre_cliente = (p["nombre"] + (f" · {p['negocio']}" if p.get("negocio") else "")) if p else str(cliente)

    marino = RGBColor.from_string(MARINO)
    gris = RGBColor(0x5A, 0x60, 0x6B)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.59), Cm(27.94)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(2)
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(10.5)
    estilo.paragraph_format.space_after = Pt(2)
    estilo.paragraph_format.line_spacing = 1.1

    # encabezado: logo a la izquierda y a qué te dedicas a la derecha, en la misma línea y parejos con los márgenes
    cab = doc.add_table(rows=1, cols=2)
    _sin_bordes(cab)
    _sin_margen_celdas(cab)
    _anchos(cab, [Cm(9.2), Cm(21.59 - 2 * 2.2 - 9.2)])
    izq, der = cab.rows[0].cells
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    izq.vertical_alignment = der.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    logo = logo_documentos()
    q = izq.paragraphs[0]
    q.paragraph_format.space_after = Pt(0)
    if logo:
        q.add_run().add_picture(str(logo), width=Cm(8.6))
    else:
        r = q.add_run(RAZON)
        r.bold, r.font.size, r.font.color.rgb = True, Pt(13), marino
    t = der.paragraphs[0]
    t.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    t.paragraph_format.space_after = Pt(0)
    r = t.add_run("Desarrollo de software, bots y automatizaciones")
    r.font.size, r.font.color.rgb = Pt(9), gris
    linea = doc.add_paragraph()
    linea.paragraph_format.space_before = Pt(8)
    linea.paragraph_format.space_after = Pt(0)
    _linea_abajo(linea, MARINO)

    doc.add_paragraph()
    tt = doc.add_paragraph()
    r = tt.add_run("Cotización")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(20), marino
    hoy = date.today()
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]
    datos = doc.add_table(rows=3, cols=2)
    _sin_bordes(datos)
    _sin_margen_celdas(datos)
    filas = [("Folio", folio), ("Fecha", f"{hoy.day} de {meses[hoy.month - 1]} de {hoy.year}"), ("Para", nombre_cliente)]
    _anchos(datos, [Cm(2.2), Cm(14.9)])
    for i, (k, v) in enumerate(filas):
        a, b = datos.rows[i].cells
        ra = a.paragraphs[0].add_run(k)
        ra.font.color.rgb, ra.font.size = gris, Pt(9.5)
        rb = b.paragraphs[0].add_run(v)
        rb.bold = i == 2
        for c in (a, b):
            c.paragraphs[0].paragraph_format.space_after = Pt(3)

    doc.add_paragraph()
    tabla = doc.add_table(rows=1, cols=4)
    tabla.style = "Table Grid"
    _al_margen(tabla)
    anchos = [Cm(9.79), Cm(1.6), Cm(2.9), Cm(2.9)]          # 17.19 cm de ancho útil menos la sangría
    for i, h in enumerate(["Concepto", "Cant.", "Precio", "Importe"]):
        c = tabla.rows[0].cells[i]
        c.width = anchos[i]
        _celda_color(c, MARINO)
        run = c.paragraphs[0].add_run(h)
        run.bold, run.font.color.rgb, run.font.size = True, RGBColor(0xFF, 0xFF, 0xFF), Pt(10)
        c.paragraphs[0].paragraph_format.space_before = Pt(3)
        c.paragraphs[0].paragraph_format.space_after = Pt(3)
        if i:
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    subtotal = 0.0
    for x in conceptos:
        cant = float(x.get("cantidad") or 1)
        precio = float(str(x.get("precio") or 0).replace("$", "").replace(",", ""))
        imp = cant * precio
        subtotal += imp
        fila = tabla.add_row().cells
        for i, w in enumerate(anchos):
            fila[i].width = w
        r = fila[0].paragraphs[0].add_run(str(x.get("concepto") or ""))
        r.bold = True
        if x.get("detalle"):
            q = fila[0].add_paragraph()
            rd = q.add_run(str(x["detalle"]))
            rd.font.size, rd.font.color.rgb = Pt(9), gris
        for c in fila:
            c.paragraphs[0].paragraph_format.space_before = Pt(3)
            c.paragraphs[-1].paragraph_format.space_after = Pt(3)
        for i, v in ((1, f"{cant:g}"), (2, _pesos(precio)), (3, _pesos(imp))):
            fila[i].paragraphs[0].add_run(v)
            fila[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _anchos(tabla, anchos)
    iva_monto = subtotal * 0.16 if iva == "mas_iva" else 0.0
    total = subtotal + iva_monto
    tot = doc.add_table(rows=0, cols=2)
    _sin_bordes(tot)
    _al_margen(tot)
    lineas_tot = [("Subtotal", subtotal)] + ([("IVA 16%", iva_monto)] if iva == "mas_iva" else []) + [("Total", total)]
    for k, v in lineas_tot:
        a, b = tot.add_row().cells
        ra = a.paragraphs[0].add_run(k)
        rb = b.paragraphs[0].add_run(_pesos(v))
        a.paragraphs[0].alignment = b.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for c in (a, b):
            c.paragraphs[0].paragraph_format.space_before = Pt(5 if k == "Total" else 3)
            c.paragraphs[0].paragraph_format.space_after = Pt(0)
        if k == "Total":
            ra.bold = rb.bold = True
            rb.font.color.rgb = marino
            rb.font.size = Pt(12)
    _anchos(tot, [Cm(14.29), Cm(2.9)])
    if iva == "incluido":
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rq = q.add_run("Precios con IVA incluido")
        rq.font.size, rq.font.color.rgb = Pt(9), gris

    doc.add_paragraph()
    h = doc.add_paragraph()
    rh = h.add_run("Condiciones")
    rh.bold, rh.font.color.rgb = True, marino
    condiciones = [f"Esta cotización es válida por {vigencia_dias} días a partir de la fecha."]
    if anticipo:
        condiciones.append(f"Se pide {anticipo}% de anticipo para empezar y el resto al entregar.")
    if iva == "mas_iva":
        condiciones.append("Los precios son más IVA.")
    condiciones += [c.strip() for c in re.split(r"\n+", notas or "") if c.strip()]
    for c in condiciones:
        q = doc.add_paragraph(c, style="List Bullet")
        q.paragraph_format.space_after = Pt(2)

    from . import acciones as A
    destino = Path(carpeta) if carpeta else A.carpeta_onix("GAMZ", "Cotizaciones")
    destino.mkdir(parents=True, exist_ok=True)
    base = A.nombre_archivo(f"{folio} {nombre_cliente}", 80)
    docx = destino / f"{base}.docx"
    doc.save(docx)
    pdf = _a_pdf(docx)
    if p:
        actualizar(p["id"], etapa="cotizado" if p["etapa"] in ("prospecto", "contactado") else None,
                   monto=round(total, 2), nota=f"Cotización {folio} por {_pesos(total)}")
    return str(docx), (str(pdf) if pdf else None), folio, total


def _a_pdf(docx):
    """Con Word (si lo tienes) lo guarda también en PDF. None si no se pudo."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        try:
            d = word.Documents.Open(str(docx), ReadOnly=True)
            pdf = Path(docx).with_suffix(".pdf")
            d.ExportAsFixedFormat(str(pdf), 17)
            d.Close(False)
            return pdf
        finally:
            word.Quit()
    except Exception as e:
        log.info("Cotización sin PDF (Word): %s", e)
        return None
