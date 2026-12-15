"""El Word y el PDF de las notas de una grabación, armados como dice su plantilla: el orden de los bloques, cuáles van,
cómo se ve (cuaderno, limpio, profesional, colores), el color y cómo van los títulos (numerados, en mayúsculas...).

Lo usan Mandar al cel, Exportar y el Word que se guarda solo al terminar una grabación.
"""
import html as H
import re
import logging
from pathlib import Path

log = logging.getLogger("onix")

COLORES = {"morado": ("#5B40C4", "#EEE9FF"), "azul": ("#2F6FDB", "#E6EEFC"), "verde": ("#1F7A5A", "#E3F5EC"),
           "rojo": ("#C0392B", "#FBE7E4"), "naranja": ("#C2551B", "#FDEDE2"), "negro": ("#222222", "#EEEEEE")}
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre"]


def _plantilla(datos, plantilla=None):
    if isinstance(plantilla, dict):
        return plantilla
    from . import notas as NT
    try:
        return NT.plantillas().get((datos or {}).get("plantilla") or "") or {}
    except Exception:
        return {}


def contenido(datos, transcripcion, plantilla=None):
    """[(titulo, tipo, cosas)] en el orden de la plantilla, solo los bloques prendidos y que traen algo.
    tipo: parrafos [str] | vinetas [(negritas, texto)] | arbol [(nivel, texto)] | preguntas [dict] | tarjetas [(f, r)]"""
    from . import notas as NT
    p = _plantilla(datos, plantilla)
    d = datos or {}
    secciones = {str(s.get("titulo", "")).strip().lower(): s for s in d.get("secciones") or [] if isinstance(s, dict)}
    usadas, out = set(), []
    for b in NT.bloques_de(p) if p else NT.bloques_de({"estudio": True}):
        if not b.get("on", True):
            continue
        t = b["tipo"]
        if t == "resumen" and d.get("resumen"):
            out.append(("Resumen", "parrafos", [x.strip() for x in str(d["resumen"]).split("\n\n") if x.strip()]))
        elif t == "seccion":
            s = secciones.get(b["titulo"].strip().lower())
            if s and s.get("renglones"):
                usadas.add(b["titulo"].strip().lower())
                out.append((s.get("titulo") or b["titulo"], "vinetas", [("", r.get("texto", "")) for r in s["renglones"] if isinstance(r, dict)]))
        elif t == "puntos" and d.get("puntos"):
            out.append(("Puntos clave", "vinetas", [(x.get("tema", ""), x.get("detalle", "")) for x in d["puntos"] if isinstance(x, dict)]))
        elif t == "capitulos" and d.get("capitulos"):
            out.append(("Capítulos", "vinetas", [(NT.mmss(c.get("en", 0)), c.get("titulo", "")) for c in d["capitulos"] if isinstance(c, dict)]))
        elif t == "pendientes" and d.get("pendientes"):
            out.append(("Pendientes", "vinetas", [(x.get("que", ""), " · ".join(y for y in (x.get("quien"), x.get("cuando")) if y))
                                                  for x in d["pendientes"] if isinstance(x, dict)]))
        elif t == "fechas" and d.get("fechas"):
            out.append(("Fechas", "vinetas", [(x.get("que", ""), " ".join(y for y in (x.get("fecha") or x.get("cuando"), x.get("hora")) if y)
                                               + (" (" + (x.get("aviso") or NT.dia_no_cuadra(x.get("cuando"), x.get("fecha") or "")) + ")"
                                                  if (x.get("aviso") or NT.dia_no_cuadra(x.get("cuando"), x.get("fecha") or "")) else ""))
                                              for x in d["fechas"] if isinstance(x, dict)]))
        elif t == "mapa" and (d.get("mapa") or {}).get("ramas"):
            filas = [(0, d["mapa"].get("tema") or "Mapa")]

            def rama(n, nivel):
                filas.append((nivel, n.get("nombre", "")))
                for h in n.get("hijos") or []:
                    rama(h, nivel + 1)
            for r in d["mapa"]["ramas"]:
                rama(r, 1)
            out.append(("Mapa", "arbol", filas))
        elif t == "estudio":
            if d.get("preguntas"):
                out.append(("Preguntas de repaso", "preguntas", [q for q in d["preguntas"] if isinstance(q, dict)]))
            if d.get("tarjetas"):
                out.append(("Tarjetas", "tarjetas", [(x.get("frente", ""), x.get("reverso", "")) for x in d["tarjetas"] if isinstance(x, dict)]))
        elif t == "dudas" and d.get("dudas"):
            out.append(("Quedó en el aire", "vinetas", [("", str(x)) for x in d["dudas"] if x]))
        elif t == "transcripcion" and transcripcion:
            out.append(("Transcripción", "transcripcion", [l for l in transcripcion.splitlines() if l.strip()]))
    # secciones que vinieron en las notas pero ya no están en la plantilla: igual van, antes de la transcripción
    extra = [(s.get("titulo", ""), "vinetas", [("", r.get("texto", "")) for r in s.get("renglones") or [] if isinstance(r, dict)])
             for k, s in secciones.items() if k not in usadas and s.get("renglones")
             and not any(b.get("tipo") == "seccion" and not b.get("on", True) and b["titulo"].strip().lower() == k for b in NT.bloques_de(p))]
    if extra:
        i = next((j for j, x in enumerate(out) if x[1] == "transcripcion"), len(out))
        out[i:i] = extra
    return out, p


def _titulo(t, n, modo):
    if modo == "numerados" and t != "Transcripción":
        return f"{n}. {t}"
    if modo == "mayusculas":
        return t.upper()
    return t


# ------------------------------------------------------------------ PDF
def _con_id(html, i):
    """Le pone id al primer elemento de un pedazo de HTML."""
    return re.sub(r"^<(\w+)", lambda m: f"<{m.group(1)} id='{i}'", html, count=1)


def pdf(ruta, titulo, cuando, datos, transcripcion, plantilla=None):
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    bloques, p = contenido(datos, transcripcion, plantilla)
    estilo, modo = p.get("estilo") or "cuaderno", p.get("titulos") or "normal"
    fuerte, suave = COLORES.get(p.get("color") or "morado", COLORES["morado"])
    e = H.escape
    meta = f"{cuando.day} de {_MESES[cuando.month - 1]} de {cuando.year}, {cuando:%H:%M}"
    if (datos or {}).get("materia"):
        meta += " · " + datos["materia"]
    partes = [f"<h1>{e(titulo)}</h1><p class='meta'>{e(meta)}</p>"]
    import tempfile
    carpeta_img = Path(tempfile.mkdtemp(prefix="onix-pdf-"))
    n, alto_img = 0, {}
    for k, (t, tipo, cosas) in enumerate(bloques):
        n += tipo != "transcripcion"
        partes.append(f"<h2 id='h{k}'>{e(_titulo(t, n, modo))}</h2>")
        ya = len(partes)
        if tipo == "arbol":                          # el mapa dibujado como en la app; si no se puede, en lista
            img = _img_mapa(datos, carpeta_img, 486 if estilo == "cuaderno" else 492)
            if img:
                partes.append(img)
                alto_img[f"h{k}"] = float(re.search(r"height='([\d.]+)'", img).group(1))
                continue
        if tipo == "parrafos":
            partes += [f"<p>{e(x)}</p>" for x in cosas]
        elif tipo == "vinetas":
            partes.append("<ul>" + "".join(f"<li>{'<b>' + e(a) + '</b>' + (': ' if b else '') if a else ''}{e(b)}</li>" for a, b in cosas) + "</ul>")
        elif tipo == "arbol":
            partes += [f"<p class='a{min(nv, 3)}'>{'' if nv == 0 else '• '}{'<b>' + e(x) + '</b>' if nv <= 1 else e(x)}</p>" for nv, x in cosas]
        elif tipo == "preguntas":
            for i, q in enumerate(cosas, 1):
                ops = "".join(f"<p class='op'>{'abcdef'[j]}) {e(o)}</p>" for j, o in enumerate(q.get("opciones") or []))
                partes.append(f"<p class='q'><b>{i}. {e(q.get('pregunta', ''))}</b></p>{ops}")
            partes.append("<p class='resp'>Respuestas: " + ", ".join(f"{i}) {'abcdef'[q.get('correcta', 0)] if q.get('correcta', 0) < 6 else '?'}" for i, q in enumerate(cosas, 1)) + "</p>")
        elif tipo == "tarjetas":
            partes.append("<ul>" + "".join(f"<li><b>{e(a)}</b>: {e(b)}</li>" for a, b in cosas) + "</ul>")
        elif tipo == "transcripcion":
            partes += [f"<p class='tr'>{e(x)}</p>" for x in cosas]
        if len(partes) > ya:                           # el primer pedazo de cada parte, para saber si quedó con su título
            partes[ya] = _con_id(partes[ya], f"c{k}")
    fam = "serif" if estilo == "profesional" else "sans-serif"
    if estilo == "cuaderno":
        # todo en múltiplos del renglón: así cada línea de texto cae justo sobre su raya, en todas las páginas
        css = (f"body{{font-family:{fam};font-size:10.5pt;line-height:{L}pt;color:#1d1d24}} p,ul,li{{margin:0;padding:0}}"
               f"ul{{margin-left:14pt}} h1{{font-size:20pt;line-height:{2 * L}pt;margin:0;color:#1d1d24}}"
               f".meta{{color:#6b6b78;font-size:9pt;line-height:{L}pt;margin:0}}"
               f"h2{{font-size:13pt;line-height:{L}pt;margin:{L}pt 0 0 0;color:{fuerte};"
               f"{'text-decoration:underline;' if modo == 'subrayados' else ''}}}"
               f".tr{{font-size:9pt;color:#444}} .a0{{font-size:11pt}} .a1{{margin-left:10pt}} .a2{{margin-left:26pt}}"
               f" .a3{{margin-left:42pt;color:#555}} .q{{margin-top:{L}pt}} .op{{margin-left:14pt}} .resp{{margin-top:{L}pt;color:#555}}")
    else:
        css = (f"body{{font-family:{fam};font-size:10.5pt;line-height:1.45;color:#1d1d24}}"
               f"h1{{font-size:20pt;margin:0 0 2pt;color:{'#1d1d24' if estilo != 'colores' else fuerte}}}"
               f".meta{{color:#6b6b78;font-size:9pt;margin:0 0 8pt}}"
               f"h2{{font-size:13pt;margin:14pt 0 4pt;color:{fuerte if estilo != 'limpio' else '#1d1d24'};"
               f"{'text-decoration:underline;' if modo == 'subrayados' else ''}"
               f"{'background-color:' + suave + ';padding:2pt 4pt;' if estilo == 'colores' else ''}}}"
               "li{margin:0 0 3pt} p{margin:0 0 5pt} .tr{font-size:8.5pt;color:#444;margin:0 0 1pt}"
               ".a0{font-size:12pt;margin:0 0 3pt} .a1{margin:4pt 0 1pt 10pt} .a2{margin:0 0 1pt 26pt} .a3{margin:0 0 1pt 42pt;color:#555}"
               ".q{margin:8pt 0 2pt} .op{margin:0 0 1pt 14pt} .resp{margin-top:8pt;color:#555;font-size:9pt}"
               + ("p{text-align:justify}" if estilo == "profesional" else ""))
    hoja = fitz.paper_rect("letter")
    izq = 72 if estilo == "cuaderno" else 60
    abajo = ARRIBA + int((hoja.height - 54 - ARRIBA) // L) * L      # el área de texto cierra en un renglón exacto
    # +6: si el área mide renglones exactos, MuPDF se confunde al llenar la hoja justo al borde y deja de paginar
    # (se comía el mapa, el repaso y la transcripción a partir de la tercera hoja)
    zona = fitz.Rect(izq, ARRIBA, hoja.width - 54, abajo + 6)
    car = p.get("caratula") or {}
    archivo = fitz.Archive(str(carpeta_img))

    def armar(css_extra=""):
        """Arma el PDF y dice dónde quedó cada título (para no dejar uno solito al final de una hoja)."""
        import io
        buf, donde, pagina = io.BytesIO(), {}, [0]
        escritor = fitz.DocumentWriter(buf)
        if car.get("on"):                             # la carátula va primero, en su propia hoja
            _portada(fitz, escritor, hoja, car, titulo, cuando, datos, p)
        story = fitz.Story(html="".join(partes), user_css=css + css_extra, archive=archivo)

        def ver(pos):
            if pos.open_close & 1 and pos.id and pos.id not in donde and pos.id[:1] in "hc":
                donde[pos.id] = (pagina[0], fitz.Rect(pos.rect))
        mas = True
        while mas:
            dev = escritor.begin_page(hoja)
            mas, lleno = story.place(zona)
            try:
                story.element_positions(ver)
            except Exception:
                pass
            story.draw(dev)
            escritor.end_page()
            pagina[0] += 1
            if not mas and lleno[3] > zona.y1 + 1:
                log.warning("PDF de notas: el texto se salió de la hoja (%.0f > %.0f)", lleno[3], zona.y1)
        escritor.close()
        return buf, donde

    buf, donde = armar()
    # cada título se queda con lo suyo: si su parte empieza en la otra hoja, o abajo del título no caben ni tres
    # renglones, el título se pasa a la siguiente hoja junto con su parte
    renglon = L if estilo == "cuaderno" else 15
    empujar, movidos = "", set()
    for _ in range(12):
        solos = []
        for i, (pg, r) in donde.items():
            if i[0] != "h" or i in movidos:
                continue
            c = donde.get("c" + i[1:])
            # el mapa es una imagen: si no cabe completo abajo del título, MuPDF lo manda a la otra hoja
            cabe = alto_img.get(i, 3 * renglon) + (L if estilo == "cuaderno" else 6)
            if (c and c[0] != pg) or r.y1 + cabe > zona.y1:
                solos.append((i, r))
        if not solos:
            break
        for i, r in solos[:1]:                         # de uno en uno: mover uno recorre a los demás
            falta = zona.y1 - r.y0 + (L if estilo == "cuaderno" else 14)
            if estilo == "cuaderno":
                falta = L * (int(falta // L) + 1)
            empujar += f"#{i}{{margin-top:{falta:.1f}pt}}"
            movidos.add(i)
        buf, donde = armar(empujar)
    try:
        import shutil
        shutil.rmtree(carpeta_img, ignore_errors=True)
    except Exception:
        pass
    doc = fitz.open("pdf", buf.getvalue())
    for i, pag in enumerate(doc):                     # el fondo de cada estilo, debajo del texto
        if i == 0 and car.get("on"):
            _fondo_portada(fitz, pag, hoja, car, p)
            continue
        if estilo == "cuaderno":
            _renglones(fitz, pag, hoja, izq, desde=ARRIBA + 3 * L if i == (1 if car.get("on") else 0) else ARRIBA,
                       rayas=p.get("renglones", True) is not False)
        elif estilo == "profesional":
            pag.draw_rect(fitz.Rect(0, 0, hoja.width, 10), color=None, fill=_rgb(fuerte), overlay=False)
        elif estilo == "colores":
            pag.draw_rect(fitz.Rect(0, 0, 18, hoja.height), color=None, fill=_rgb(suave), overlay=False)
    doc.save(str(ruta), garbage=3, deflate=True)
    doc.close()


def _img_mapa(datos, carpeta, ancho_max):
    """<img> del mapa mental dibujado (alto en renglones exactos para que el texto de abajo siga en su raya)."""
    import math
    try:
        from . import mapa_dibujo as MD
        tam = MD.png((datos or {}).get("mapa"), carpeta / "mapa.png")
    except Exception as e:
        log.warning("Mapa en el PDF: %s, va en lista", e)
        return None
    if not tam:
        return None
    w, h = tam
    k = min(1.0, ancho_max / w, 560 / h)               # nunca más alto que una hoja, o no cabría en ninguna
    alto = math.ceil(h * k / L) * L
    return f"<p><img src='mapa.png' width='{alto * w / h:.1f}' height='{alto:.1f}'/></p>"


L, ARRIBA = 16, 72          # el renglón del cuaderno y dónde empieza el texto (en puntos)
_BASE = 12.4                 # dónde cae la raya dentro de cada renglón: justo debajo de las letras


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _renglones(fitz, pag, hoja, izq, desde=ARRIBA, rayas=True):
    """Hoja de cuaderno: rayas azules cada renglón (alineadas con el texto) y el margen rojo. Cada dibujo se va hasta
    atrás, por eso el papel se pone al último."""
    if rayas:
        pag.draw_line((izq - 12, 0), (izq - 12, hoja.height), color=(0.90, 0.55, 0.55), width=0.8, overlay=False)
    y = desde + _BASE
    while rayas and y < hoja.height - 30:
        pag.draw_line((0, y), (hoja.width, y), color=(0.74, 0.80, 0.92), width=0.5, overlay=False)
        y += L
    pag.draw_rect(pag.rect, color=None, fill=(0.985, 0.973, 0.945), overlay=False)


def _info_portada(car, titulo, cuando, datos, p):
    from . import notas as NT
    yo = NT.caratula_datos()
    return {"escuela": yo.get("escuela"), "carrera": yo.get("carrera"),
            "materia": (datos or {}).get("materia") or p.get("nombre") or "",
            "titulo": car.get("titulo") or titulo, "nombre": yo.get("nombre"), "matricula": yo.get("matricula"),
            "grupo": yo.get("grupo"), "profesor": car.get("profesor"),
            "fecha": f"{cuando.day} de {_MESES[cuando.month - 1]} de {cuando.year}"}


def _portada(fitz, escritor, hoja, car, titulo, cuando, datos, p):
    """La carátula, organizada como se entrega en la escuela: escuela y carrera arriba, la materia y el tema al
    centro, y abajo quién la hizo, su matrícula, el profe y la fecha."""
    e = H.escape
    i = _info_portada(car, titulo, cuando, datos, p)
    fuerte, suave = COLORES.get(car.get("color") or p.get("color") or "morado", COLORES["morado"])
    est = car.get("estilo") or "cuaderno"
    arriba = "".join(f"<p class='{c}'>{e(i[k])}</p>" for k, c in (("escuela", "esc"), ("carrera", "car")) if i.get(k))
    medio = (f"<p class='mat'>{e(i['materia'])}</p>" if i.get("materia") else "") + f"<p class='tit'>{e(i['titulo'])}</p>"
    datos_yo = [("Alumno", i.get("nombre")), ("Matrícula", i.get("matricula")), ("Grupo", i.get("grupo")),
                ("Profesor", i.get("profesor")), ("Fecha", i.get("fecha"))]
    abajo = "".join(f"<p class='dato'><span class='et'>{k}:</span> {e(v)}</p>" for k, v in datos_yo if v)
    alinea = "left" if est == "moderna" else "center"
    if est == "cuaderno":           # también sobre los renglones
        css = (f"body{{font-family:sans-serif;color:#1d1d24;text-align:center;line-height:{L}pt}} p{{margin:0}}"
               f".esc{{font-size:15pt;font-weight:bold;line-height:{2 * L}pt}} .car{{font-size:11pt;color:#555}}"
               f".mat{{font-size:13pt;color:{fuerte};margin-top:{8 * L}pt;font-weight:bold}}"
               f".tit{{font-size:22pt;font-weight:bold;line-height:{2 * L}pt;margin-top:{L}pt}}"
               f".dato{{font-size:11pt;margin-top:0}} .yo{{margin-top:{9 * L}pt}} .et{{color:#6b6b78}}")
        zona = fitz.Rect(90, ARRIBA + L, hoja.width - 60, hoja.height - 60)
        html = arriba + medio + "<div class='yo'>" + abajo + "</div>"
    else:
        css = (f"body{{font-family:{'serif' if est == 'clasica' else 'sans-serif'};color:#1d1d24;text-align:{alinea}}} p{{margin:0}}"
               f".esc{{font-size:17pt;font-weight:bold;margin-bottom:4pt;color:{fuerte if est == 'clasica' else '#1d1d24'}}}"
               f".car{{font-size:11.5pt;color:#555}} .mat{{font-size:14pt;color:{fuerte};margin-top:{190 if est == 'moderna' else 150}pt;font-weight:bold}}"
               f".tit{{font-size:26pt;font-weight:bold;margin-top:10pt;line-height:1.2}}"
               f".dato{{font-size:11.5pt;margin:0 0 5pt}} .yo{{margin-top:170pt}} .et{{color:#6b6b78}}")
        zona = fitz.Rect(150, 90, hoja.width - 60, hoja.height - 70) if est == "moderna" else fitz.Rect(90, 110, hoja.width - 90, hoja.height - 100)
        html = arriba + medio + "<div class='yo'>" + abajo + "</div>"
    st = fitz.Story(html=html, user_css=css)
    dev = escritor.begin_page(hoja)
    st.place(zona)
    st.draw(dev)
    escritor.end_page()


def _fondo_portada(fitz, pag, hoja, car, p):
    fuerte, suave = COLORES.get(car.get("color") or p.get("color") or "morado", COLORES["morado"])
    est = car.get("estilo") or "cuaderno"
    if est == "cuaderno":
        pag.draw_rect(fitz.Rect(0, 0, hoja.width, 14), color=None, fill=_rgb(fuerte), overlay=False)
        _renglones(fitz, pag, hoja, 72, rayas=p.get("renglones", True) is not False)
    elif est == "moderna":                        # una franja de color a la izquierda
        pag.draw_rect(fitz.Rect(0, 0, 118, hoja.height), color=None, fill=_rgb(fuerte), overlay=False)
        pag.draw_rect(fitz.Rect(118, 0, 126, hoja.height), color=None, fill=_rgb(suave), overlay=False)
    else:                                         # clásica: marco doble del color
        pag.draw_rect(fitz.Rect(44, 44, hoja.width - 44, hoja.height - 44), color=_rgb(fuerte), width=2.2, overlay=False)
        pag.draw_rect(fitz.Rect(52, 52, hoja.width - 52, hoja.height - 52), color=_rgb(fuerte), width=0.7, overlay=False)


# ------------------------------------------------------------------ Word
def word(ruta, titulo, cuando, duracion, datos, transcripcion, nombre="", plantilla=None):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    bloques, p = contenido(datos, transcripcion, plantilla)
    estilo, modo = p.get("estilo") or "cuaderno", p.get("titulos") or "normal"
    fuerte, suave = COLORES.get(p.get("color") or "morado", COLORES["morado"])
    rgb = lambda h: RGBColor(int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))
    letra = "Georgia" if estilo == "profesional" else "Calibri"
    doc = Document()
    doc.styles["Normal"].font.name = letra
    doc.styles["Normal"].font.size = Pt(11)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Pt(612), Pt(792)
    if estilo == "cuaderno":
        # hoja de cuaderno también en Word: cada renglón mide exacto 16 pt y las rayas van detrás, alineadas
        from docx.enum.text import WD_LINE_SPACING
        sec.top_margin, sec.left_margin, sec.right_margin, sec.bottom_margin = Pt(ARRIBA), Pt(72), Pt(54), Pt(40)
        for nombre_estilo in ("Normal", "List Bullet", "List Bullet 2", "List Bullet 3"):
            try:
                f = doc.styles[nombre_estilo].paragraph_format
                f.line_spacing_rule, f.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(L)
                f.space_before, f.space_after = Pt(0), Pt(0)
            except KeyError:
                pass
        if p.get("renglones", True) is not False:
            _fondo_word(doc, sec)
    car = p.get("caratula") or {}
    if car.get("on"):                                  # la carátula en su propia hoja
        from docx.enum.text import WD_BREAK
        i = _info_portada(car, titulo, cuando, datos, p)
        cf = COLORES.get(car.get("color") or p.get("color") or "morado", COLORES["morado"])[0]

        def renglon(texto, tam, negritas=False, color="#1d1d24", antes=0, centro=True):
            par = doc.add_paragraph()
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER if centro else WD_ALIGN_PARAGRAPH.LEFT
            par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(antes), Pt(0 if estilo == "cuaderno" else 2)
            if estilo == "cuaderno":                     # las letras grandes ocupan dos renglones
                par.paragraph_format.line_spacing = Pt(2 * L if tam > 13 else L)
            run = par.add_run(texto)
            run.bold, run.font.size, run.font.name = negritas, Pt(tam), letra
            run.font.color.rgb = rgb(color)
            return par
        if i.get("escuela"):
            renglon(i["escuela"], 17, True, cf if car.get("estilo") == "clasica" else "#1d1d24")
        if i.get("carrera"):
            renglon(i["carrera"], 11.5, color="#555555")
        if i.get("materia"):
            renglon(i["materia"], 14, True, cf, antes=9 * L)
        renglon(i["titulo"], 26, True, antes=0 if i.get("materia") else 9 * L)
        primero = True
        for k, v in (("Alumno", i.get("nombre")), ("Matrícula", i.get("matricula")), ("Grupo", i.get("grupo")),
                     ("Profesor", i.get("profesor")), ("Fecha", i.get("fecha"))):
            if v:
                renglon(f"{k}: {v}", 11.5, antes=9 * L if primero else 0)
                primero = False
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    t = doc.add_paragraph()
    if estilo == "cuaderno":
        t.paragraph_format.line_spacing = Pt(2 * L)
    r = t.add_run(titulo)
    r.bold, r.font.size, r.font.name = True, Pt(22), letra
    r.font.color.rgb = rgb(fuerte if estilo == "colores" else "#1d1d24")
    linea = f"Grabado el {cuando.day} de {_MESES[cuando.month - 1]} de {cuando.year}, {cuando:%H:%M} · {int((duracion or 0) // 60)} min"
    if nombre and nombre.lower() not in titulo.lower():
        linea += f" · {nombre}"
    if (datos or {}).get("materia"):
        linea += " · " + datos["materia"]
    m = doc.add_paragraph().add_run(linea)
    m.italic, m.font.size = True, Pt(9.5)
    m.font.color.rgb = rgb("#6b6b78")

    def encabezado(texto):
        par = doc.add_paragraph()
        par.paragraph_format.space_before, par.paragraph_format.space_after = (Pt(L), Pt(0)) if estilo == "cuaderno" else (Pt(14), Pt(4))
        par.paragraph_format.keep_with_next = True       # un título nunca se queda solo al final de la hoja
        run = par.add_run(texto)
        run.bold, run.font.size, run.font.name = True, Pt(14), letra
        run.font.color.rgb = rgb("#1d1d24" if estilo == "limpio" else fuerte)
        run.underline = modo == "subrayados"
        if estilo == "colores":                       # como resaltado con marcatextos
            sombra = OxmlElement("w:shd")
            sombra.set(qn("w:val"), "clear")
            sombra.set(qn("w:color"), "auto")
            sombra.set(qn("w:fill"), suave[1:])
            par._p.get_or_add_pPr().append(sombra)
        if estilo in ("limpio", "profesional"):        # una rayita abajo del título
            borde = OxmlElement("w:pBdr")
            abajo = OxmlElement("w:bottom")
            for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "2"), ("w:color", (fuerte if estilo == "profesional" else "#cccccc")[1:])):
                abajo.set(qn(k), v)
            borde.append(abajo)
            par._p.get_or_add_pPr().append(borde)

    n = 0
    for tit, tipo, cosas in bloques:
        n += tipo != "transcripcion"
        encabezado(_titulo(tit, n, modo))
        if tipo == "parrafos":
            for x in cosas:
                par = doc.add_paragraph(x)
                if estilo == "profesional":
                    par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        elif tipo in ("vinetas", "tarjetas"):
            for a, b in cosas:
                par = doc.add_paragraph(style="List Bullet")
                if a:
                    par.add_run(a).bold = True
                    if b:
                        par.add_run(f": {b}")
                else:
                    par.add_run(b)
        elif tipo == "arbol":
            hecho = False
            try:                                         # el mapa dibujado, como en la app
                import tempfile
                from docx.shared import Inches
                from . import mapa_dibujo as MD
                with tempfile.TemporaryDirectory() as tmp:
                    tam = MD.png((datos or {}).get("mapa"), Path(tmp) / "mapa.png")
                    if tam:
                        par = doc.add_paragraph()
                        if estilo == "cuaderno":         # que la imagen no se recorte con el renglón exacto
                            from docx.enum.text import WD_LINE_SPACING
                            par.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                        par.add_run().add_picture(str(Path(tmp) / "mapa.png"), width=Inches(min(6.3, tam[0] / 72)))
                        hecho = True
            except Exception as e:
                log.warning("Mapa en el Word: %s, va en lista", e)
            for nv, x in ([] if hecho else cosas):
                if nv == 0:
                    doc.add_paragraph().add_run(x).bold = True
                    continue
                par = doc.add_paragraph(style="List Bullet" if nv == 1 else "List Bullet 2" if nv == 2 else "List Bullet 3")
                run = par.add_run(x)
                run.bold = nv == 1
        elif tipo == "preguntas":
            for i, q in enumerate(cosas, 1):
                doc.add_paragraph().add_run(f"{i}. {q.get('pregunta', '')}").bold = True
                for j, o in enumerate(q.get("opciones") or []):
                    par = doc.add_paragraph(f"{'abcdef'[j]}) {o}")
                    par.paragraph_format.left_indent = Pt(18)
            res = doc.add_paragraph().add_run("Respuestas: " + ", ".join(
                f"{i}) {'abcdef'[q.get('correcta', 0)] if q.get('correcta', 0) < 6 else '?'}" for i, q in enumerate(cosas, 1)))
            res.font.size = Pt(9.5)
        elif tipo == "transcripcion":
            for x in cosas:
                par = doc.add_paragraph(x)
                if estilo != "cuaderno":
                    par.paragraph_format.space_after = Pt(2)
                for run in par.runs:
                    run.font.size = Pt(9.5)
    if not bloques:
        doc.add_paragraph("No se pudieron hacer las notas; abajo va la transcripción completa.")
        for x in (transcripcion or "").splitlines():
            doc.add_paragraph(x)
    doc.save(str(ruta))


def _fondo_word(doc, sec):
    """Las rayas del cuaderno como imagen detrás del texto (en el encabezado, así sale en todas las hojas)."""
    import io
    from PIL import Image, ImageDraw
    from docx.shared import Pt
    k = 2                                             # 2 px por punto: se ve fino al imprimir y pesa poco
    img = Image.new("RGB", (612 * k, 792 * k), (251, 248, 241))
    d = ImageDraw.Draw(img)
    y = ARRIBA + 12.8                                 # Word pone la base de la letra a ~80 % del renglón exacto
    while y < 792 - 30:
        d.line((0, y * k, 612 * k, y * k), fill=(189, 204, 235), width=1)
        y += L
    d.line(((72 - 12) * k, 0, (72 - 12) * k, 792 * k), fill=(230, 140, 140), width=2)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    par = sec.header.paragraphs[0] if sec.header.paragraphs else sec.header.add_paragraph()
    run = par.add_run()
    run.add_picture(buf, width=Pt(612), height=Pt(792))
    # de imagen en línea a imagen anclada a la hoja, detrás del texto
    from docx.oxml import parse_xml
    inline = run._r.xpath(".//wp:inline")[0]
    grafico = inline.xpath("./a:graphic")[0]
    ext = inline.xpath("./wp:extent")[0]
    anc = parse_xml(
        '<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="0" behindDoc="1" locked="1" '
        'layoutInCell="1" allowOverlap="1"><wp:simplePos x="0" y="0"/>'
        '<wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>'
        '<wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{ext.get("cx")}" cy="{ext.get("cy")}"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
        '<wp:wrapNone/><wp:docPr id="1001" name="Renglones"/><wp:cNvGraphicFramePr/></wp:anchor>')
    anc.append(grafico)
    inline.getparent().replace(inline, anc)
