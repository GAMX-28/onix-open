"""Firmar documentos con tu firma: la dibujas una vez en la app (o le mandas una foto con el + del chat) y se guarda solo en
tu PC, en ~/.onix/firma.png. Cuando le pasas un PDF o un Word y le dices «fírmalo», busca dónde dice «Firma» y la
pega ahí (arriba de la línea o en el espacio de al lado), y deja una copia «(firmado)» junto al original.

Es una imagen de tu firma, como si la escanearas. No es una firma electrónica con validez oficial (e.firma del SAT).
"""
import io
import logging
import re
import unicodedata
from pathlib import Path

log = logging.getLogger("onix")
FIRMA = Path.home() / ".onix" / "firma.png"

ALTO_PT = 42        # qué tan alta queda la firma en el PDF (puntos; 72 = 1 pulgada)
ANCHO_MAX_PT = 170


# ------------------------------------------------------------------ tu firma
def hay_firma():
    return FIRMA.exists() and FIRMA.stat().st_size > 200


def guardar_firma(datos):
    """De un PNG dibujado en la app o de una foto en papel blanco: deja solo la tinta, sin fondo, recortada."""
    from PIL import Image, ImageOps
    img = Image.open(io.BytesIO(datos))
    img = ImageOps.exif_transpose(img).convert("RGBA")
    if img.width > 2000 or img.height > 2000:
        img.thumbnail((2000, 2000))
    fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
    gris = Image.alpha_composite(fondo, img).convert("L")
    # tinta = lo oscuro: umbral a partir del brillo del papel (las fotos nunca son blanco puro)
    hist = gris.histogram()
    total = sum(hist)
    acumulado, papel = 0, 255
    for v in range(255, -1, -1):
        acumulado += hist[v]
        if acumulado >= total * 0.5:
            papel = v
            break
    corte = max(40, papel - 60)
    alfa = gris.point(lambda v: 255 if v < corte - 25 else 0 if v > corte else int((corte - v) * 255 / 25))
    caja = alfa.getbbox()
    if not caja or (caja[2] - caja[0]) < 20:
        raise ValueError("No se ve ninguna firma en la imagen")
    tinta = Image.new("RGBA", img.size, (20, 28, 70, 255))       # azul de pluma
    tinta.putalpha(alfa)
    tinta = tinta.crop((max(0, caja[0] - 6), max(0, caja[1] - 6), min(img.width, caja[2] + 6), min(img.height, caja[3] + 6)))
    FIRMA.parent.mkdir(parents=True, exist_ok=True)
    tinta.save(FIRMA, "PNG")
    return FIRMA


def firma_png():
    return FIRMA.read_bytes() if hay_firma() else None


def borrar_firma():
    try:
        FIRMA.unlink()
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ dónde va
def _norm(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_ETIQUETA = re.compile(r"\bfirma\b|\bfirmas\b|\bsignature\b|\bfirmado\s+por\b|\bnombre\s+y\s+firma\b")


def _es_etiqueta(linea):
    """«Firma», «Firma del arrendatario», «Nombre y firma:», «_____ Firma»: sí. «al firmar este contrato…»: no."""
    n = _norm(linea).strip()
    if not _ETIQUETA.search(n):
        return False
    sin_rayas = re.sub(r"[_\.\-]{3,}", "", n).strip()
    return len(sin_rayas) <= 60


def _elegir(lugares, donde, todas):
    """Filtra por lo que dijiste («donde dice arrendatario», «en la última hoja»)."""
    if not lugares:
        return []
    d = _norm(donde)
    if todas or re.search(r"\btodas?\b|\btodos\b|cada", d):
        return lugares
    if re.search(r"ultima\s+(?:hoja|pagina)|al\s+final", d):
        ultima = max(x["pagina"] for x in lugares)
        lugares = [x for x in lugares if x["pagina"] == ultima]
        d = ""
    palabras = [w for w in re.findall(r"[a-z0-9ñ]{3,}", d) if w not in
                {"donde", "dice", "firma", "firmalo", "firmala", "fírmalo", "abajo", "hoja", "pagina", "ultima", "linea", "que",
                 "del", "las", "los", "esta", "este", "aqui", "parte"}]
    if palabras:
        hallados = [x for x in lugares if all(w in _norm(x["texto"]) for w in palabras)]
        if hallados:
            return hallados
        hallados = [x for x in lugares if any(w in _norm(x["texto"]) for w in palabras)]
        if hallados:
            return hallados
    return lugares if len(lugares) == 1 else []


# ------------------------------------------------------------------ PDF (PyMuPDF)
def _lugares_pdf(doc):
    out = []
    for n, page in enumerate(doc):
        dic = page.get_text("dict")
        lineas = []
        for b in dic.get("blocks", []):
            for l in b.get("lines", []):
                texto = "".join(s["text"] for s in l.get("spans", []))
                if texto.strip():
                    lineas.append((texto, l["bbox"]))
        rayas = [d for d in page.get_drawings() for it in d.get("items", []) if it[0] == "l"
                 and abs(it[1].y - it[2].y) < 1.5 and abs(it[2].x - it[1].x) > 60] if lineas else []
        lineas_h = []
        for d in rayas:
            for it in d["items"]:
                if it[0] == "l" and abs(it[1].y - it[2].y) < 1.5:
                    lineas_h.append((min(it[1].x, it[2].x), it[1].y, max(it[1].x, it[2].x)))
        for i, (texto, (x0, y0, x1, y1)) in enumerate(lineas):
            if not _es_etiqueta(texto):
                continue
            out.append({"pagina": n, "texto": texto.strip(), "caja": (x0, y0, x1, y1),
                        "lugar": _lugar_pdf(texto, (x0, y0, x1, y1), lineas, lineas_h, page.rect)})
    return out


def _lugar_pdf(texto, caja, lineas, lineas_h, hoja):
    """El rectángulo donde cabe la firma: arriba de una línea, sobre unos ____, o al lado de «Firma:»."""
    x0, y0, x1, y1 = caja
    cx = (x0 + x1) / 2
    # 1) una línea dibujada justo arriba de la etiqueta (lo más común en contratos y formatos)
    for lx0, ly, lx1 in lineas_h:
        if y0 - 30 <= ly <= y0 + 2 and lx0 - 10 <= cx <= lx1 + 10:
            w = min(ANCHO_MAX_PT, lx1 - lx0)
            mid = (lx0 + lx1) / 2
            return (mid - w / 2, ly - ALTO_PT, mid + w / 2, ly + 4)
    # 2) «Firma: ________» en el mismo renglón
    m = re.search(r"_{4,}", texto)
    if m:
        frac0, frac1 = m.start() / max(1, len(texto)), m.end() / max(1, len(texto))
        a, b = x0 + (x1 - x0) * frac0, x0 + (x1 - x0) * frac1
        w = min(ANCHO_MAX_PT, b - a)
        return (a, y1 - ALTO_PT + 2, a + w, y1 + 2)
    # 3) un renglón de ____ arriba
    for t, (a0, b0, a1, b1) in lineas:
        if re.fullmatch(r"\s*_{6,}\s*", t) and y0 - 30 <= b1 <= y0 + 2 and a0 - 10 <= cx <= a1 + 10:
            w = min(ANCHO_MAX_PT, a1 - a0)
            mid = (a0 + a1) / 2
            return (mid - w / 2, b1 - ALTO_PT, mid + w / 2, b1)
    # 4) «Firma:» y espacio libre a la derecha
    if texto.rstrip().endswith(":"):
        libre = not any(b0 < y1 and b1 > y0 and a0 > x1 + 2 for _, (a0, b0, a1, b1) in lineas)
        if libre and x1 + 40 < hoja.x1:
            return (x1 + 6, y1 - ALTO_PT + 4, min(hoja.x1 - 20, x1 + 6 + ANCHO_MAX_PT), y1 + 4)
    # 5) arriba de la etiqueta, centrada
    w = ANCHO_MAX_PT
    return (cx - w / 2, y0 - ALTO_PT - 2, cx + w / 2, y0 - 2)


def _firmar_pdf(ruta, donde, todas, salida):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz   # PyMuPDF viejo
    doc = fitz.open(str(ruta))
    lugares = _lugares_pdf(doc)
    elegidos = _elegir(lugares, donde, todas)
    if not elegidos and re.search(r"abajo|final|derecha", _norm(donde)):   # «fírmalo abajo a la derecha»
        page = doc[-1]
        r = page.rect
        elegidos = [{"pagina": len(doc) - 1, "texto": "abajo a la derecha",
                     "lugar": (r.x1 - 72 - ANCHO_MAX_PT, r.y1 - 72 - ALTO_PT, r.x1 - 72, r.y1 - 72)}]
    if not elegidos:
        doc.close()
        return None, lugares
    png = str(FIRMA)
    for x in elegidos:
        doc[x["pagina"]].insert_image(fitz.Rect(*x["lugar"]), filename=png, keep_proportion=True, overlay=True)
    doc.save(str(salida), garbage=3, deflate=True)
    doc.close()
    return elegidos, lugares


# ------------------------------------------------------------------ Word
def _parrafos_docx(doc):
    for i, p in enumerate(doc.paragraphs):
        yield p, f"p{i}"
    for t, tabla in enumerate(doc.tables):
        for f, fila in enumerate(tabla.rows):
            for c, celda in enumerate(fila.cells):
                for i, p in enumerate(celda.paragraphs):
                    yield p, f"t{t}-{f}-{c}-{i}"


def _firmar_docx(ruta, donde, todas, salida):
    from docx import Document
    from docx.shared import Pt
    doc = Document(str(ruta))
    lugares = [{"pagina": 0, "texto": p.text.strip(), "p": p, "id": k} for p, k in _parrafos_docx(doc) if _es_etiqueta(p.text)]
    elegidos = _elegir(lugares, donde, todas)
    if not elegidos:
        return None, lugares
    for x in elegidos:
        p = x["p"]
        if re.search(r"_{4,}", p.text):                      # «Firma: ______»: la firma va en lugar de las rayas
            for run in p.runs:
                if re.search(r"_{4,}", run.text):
                    run.text = re.sub(r"_{4,}", "", run.text, count=1)
                    run.add_picture(str(FIRMA), height=Pt(ALTO_PT))
                    break
            else:
                p.add_run().add_picture(str(FIRMA), height=Pt(ALTO_PT))
        elif p.text.rstrip().endswith(":"):
            p.add_run(" ").add_picture(str(FIRMA), height=Pt(ALTO_PT))
        else:                                                # «Firma» debajo de una línea: la firma arriba
            nuevo = p.insert_paragraph_before()
            nuevo.alignment = p.alignment
            nuevo.add_run().add_picture(str(FIRMA), height=Pt(ALTO_PT))
    doc.save(str(salida))
    return elegidos, lugares


# ------------------------------------------------------------------ lo que usa Ónix
def firmar(ruta, donde="", todas=False):
    """(ruta del firmado, texto para decirte). Si hay varios lugares y no dijiste cuál, te pregunta."""
    ruta = Path(ruta)
    if not hay_firma():
        return None, ("Todavía no tengo tu firma. Dibújala en la app (Ajustes, Tu firma) o mándame con el + del chat una "
                      "foto de tu firma en una hoja blanca con el texto «esta es mi firma».")
    if not ruta.exists():
        return None, f"No encontré el archivo {ruta.name}"
    ext = ruta.suffix.lower()
    if ext not in (".pdf", ".docx"):
        return None, "Puedo firmar PDF y Word (.docx). Si es foto o escaneo, pásalo a PDF primero."
    salida = ruta.with_name(f"{ruta.stem} (firmado){ext}")
    n = 2
    while salida.exists():
        salida = ruta.with_name(f"{ruta.stem} (firmado {n}){ext}")
        n += 1
    try:
        elegidos, lugares = (_firmar_pdf if ext == ".pdf" else _firmar_docx)(ruta, donde, todas, salida)
    except ImportError:
        return None, "Me falta instalar PyMuPDF en tu PC para firmar PDFs: corre ACTUALIZAR.bat"
    if not elegidos:
        if not lugares:
            return None, ("No encontré dónde dice «Firma» en el documento. Dime dónde, por ejemplo «fírmalo abajo a la "
                          "derecha de la última hoja».")
        opciones = "; ".join(f"«{x['texto'][:50]}»" + (f" (hoja {x['pagina'] + 1})" if ext == ".pdf" else "")
                             for x in lugares[:6])
        return None, (f"Hay {len(lugares)} lugares para firmar: {opciones}. ¿En cuál? Dime por ejemplo «fírmalo donde "
                      f"dice {_palabra_clave(lugares[0]['texto'])}» o «fírmalo en todas».")
    donde_txt = ", ".join(f"«{x['texto'][:40]}»" for x in elegidos[:4])
    log.info("Firmé %s en %d lugar(es)", ruta.name, len(elegidos))
    return salida, f"Listo, lo firmé en {donde_txt}. Quedó como {salida.name}"


def _palabra_clave(texto):
    ws = [w for w in re.findall(r"[a-záéíóúñ]{4,}", texto.lower()) if w not in ("firma", "nombre", "firmas")]
    return ws[-1] if ws else "firma"
