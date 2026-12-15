"""El mapa mental de una grabación dibujado como en la app (cajas de colores y líneas curvas), en PNG, para ponerlo en
el Word y el PDF en lugar de una lista. Lo dibuja PyMuPDF, sin navegador.
"""
import logging
from pathlib import Path

log = logging.getLogger("onix")

COLORES = [("#5B40C4", "#EEE9FF"), ("#1F7A5A", "#E3F5EC"), ("#C2551B", "#FDEDE2"), ("#2F6FDB", "#E6EEFC"),
           ("#B5306B", "#FBE6EF"), ("#7A6A12", "#F6F1D6"), ("#0E7C86", "#E0F4F5")]
_LETRAS = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
           "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"]
_NEGRITAS = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"]
TAM, ALTO_LINEA = 10.5, 13.5


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _letra(fitz, lista):
    for r in lista:
        if Path(r).exists():
            return r
    return None


def _renglones(texto, n):
    out, r = [], ""
    for p in str(texto or "").split():
        if len((r + " " + p).strip()) > n and r:
            out.append(r)
            r = p
        else:
            r = (r + " " + p).strip()
    if r:
        out.append(r)
    return out or [""]


def png(mapa, ruta, ancho_max=1400):
    """Dibuja el mapa en ruta (PNG). Regresa (ancho, alto) en puntos o None si no hay mapa."""
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    if not (mapa or {}).get("ramas"):
        return None
    normal, negra = _letra(fitz, _LETRAS), _letra(fitz, _NEGRITAS)
    f_normal = fitz.Font(fontfile=normal) if normal else fitz.Font("helv")
    f_negra = fitz.Font(fontfile=negra) if negra else fitz.Font("hebo")

    def caja(nombre, maxl, nivel):
        ls = _renglones(nombre, maxl)
        f = f_negra if nivel <= 1 else f_normal
        t = TAM + (1.5 if nivel == 0 else 0)
        w = max(f.text_length(l, fontsize=t) for l in ls) + 22
        return {"ls": ls, "w": max(48, w), "h": len(ls) * ALTO_LINEA + (16 if nivel == 0 else 11), "t": t}

    COL, FILA = 34, 9

    def medir(n, nivel, color):
        c = caja(n.get("nombre", ""), 16 if nivel == 0 else 18 if nivel == 1 else 24, nivel)
        hijos = [medir(h, nivel + 1, i % len(COLORES) if nivel == 0 else color) for i, h in enumerate(n.get("hijos") or [])]
        alto_h = sum(h["alto"] for h in hijos) + max(0, len(hijos) - 1) * FILA
        return {**c, "nivel": nivel, "color": color, "hijos": hijos, "alto": max(c["h"], alto_h)}
    arbol = medir({"nombre": mapa.get("tema") or "Tema", "hijos": mapa["ramas"]}, 0, 0)
    anchos = {}

    def col(n):
        anchos[n["nivel"]] = max(anchos.get(n["nivel"], 0), n["w"])
        for h in n["hijos"]:
            col(h)
    col(arbol)
    xs, x = {}, 0
    for nv in sorted(anchos):
        xs[nv] = x
        x += anchos[nv] + COL
    nodos, lineas = [], []

    def poner(n, y0):
        x = xs[n["nivel"]]
        y = y0 + (n["alto"] - n["h"]) / 2
        if n["hijos"]:
            yy = y0 + (n["alto"] - (sum(h["alto"] for h in n["hijos"]) + (len(n["hijos"]) - 1) * FILA)) / 2
            centros = []
            for h in n["hijos"]:
                centros.append(poner(h, yy))
                yy += h["alto"] + FILA
            y = (centros[0] + centros[-1]) / 2 - n["h"] / 2
            for h, c in zip(n["hijos"], centros):
                lineas.append((x + n["w"], y + n["h"] / 2, xs[h["nivel"]], c, h["color"], h["nivel"]))
        nodos.append((n, x, y))
        return y + n["h"] / 2
    poner(arbol, 0)
    P = 12
    ancho, alto = x - COL + 2 * P, arbol["alto"] + 2 * P
    doc = fitz.open()
    pag = doc.new_page(width=ancho, height=alto)
    pag.draw_rect(pag.rect, color=None, fill=(1, 1, 1))
    for x1, y1, x2, y2, c, nv in lineas:
        mx = (x1 + x2) / 2
        pag.draw_bezier((x1 + P, y1 + P), (mx + P, y1 + P), (mx + P, y2 + P), (x2 + P, y2 + P),
                        color=_rgb(COLORES[c][0]), width=1.6 if nv == 1 else 1.1, stroke_opacity=0.85 if nv == 1 else 0.55)
    for n, x, y in nodos:
        fuerte, suave = COLORES[n["color"]]
        r = fitz.Rect(x + P, y + P, x + P + n["w"], y + P + n["h"])
        raiz, rama = n["nivel"] == 0, n["nivel"] == 1
        fondo = _rgb("#1d1b24") if raiz else _rgb(suave) if rama else (1, 1, 1)
        borde = _rgb("#1d1b24") if raiz else _rgb(fuerte)
        try:
            pag.draw_rect(r, color=borde, fill=fondo, width=1.4 if rama else 1, radius=0.22 if raiz else 0.28)
        except TypeError:                                       # PyMuPDF viejo, sin esquinas redondas
            pag.draw_rect(r, color=borde, fill=fondo, width=1.4 if rama else 1)
        f = f_negra if n["nivel"] <= 1 else f_normal
        tinta = (1, 1, 1) if raiz else _rgb(fuerte) if rama else _rgb("#2a2833")
        y_t = r.y0 + (r.height - len(n["ls"]) * ALTO_LINEA) / 2 + ALTO_LINEA * 0.78
        for l in n["ls"]:
            w = f.text_length(l, fontsize=n["t"])
            tw = fitz.TextWriter(pag.rect)
            tw.append((r.x0 + (r.width - w) / 2, y_t), l, font=f, fontsize=n["t"])
            tw.write_text(pag, color=tinta)
            y_t += ALTO_LINEA
    zoom = min(3, ancho_max / ancho) if ancho > 0 else 2
    pag.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).save(str(ruta))
    doc.close()
    return ancho, alto
