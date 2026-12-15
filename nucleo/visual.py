"""Lo que Ónix te enseña en vez de decírtelo: una explicación dibujada o una gráfica con tus datos.

Dos cosas, las dos quedan como una página en Escritorio/Ónix/Visuales y se abren solas:
- visual(titulo, cuerpo): Claude escribe el cuerpo (HTML, SVG y JavaScript suyo) y aquí se le pone la hoja de Ónix.
- grafica(titulo, tipo, etiquetas, series): barras o líneas dibujadas aquí mismo, con los números exactos.

La página no puede hablar con internet (ni cargar ni mandar nada): lo que Claude vio en tu pantalla pudo traer
texto de alguien más, y una página que él escriba con eso no debe poder sacar nada de tu compu. Por eso lo que
escribe Claude va dentro de un marco cerrado (sin red, sin ventanas nuevas, sin poder cambiar de página).
"""
import html
import re
import time

from nucleo import acciones as A

CARPETA = "Visuales"
MAX_CUERPO = 400_000
MAX_PUNTOS = 60
MAX_SERIES = 6

# Sin red: ni imágenes, ni letras, ni scripts de fuera, ni formularios. Lo de adentro sí corre.
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; "
       "font-src data:; media-src data:; form-action 'none'; base-uri 'none'")

# Obsidiana, con el tema del sistema. Los colores de las series: latón, jade, pizarra, palo de rosa, piedra, barro.
ESTILO = """
:root { --fondo:#E9EAE5; --hoja:#F4F5F1; --campo:#DADCD6; --linea:rgba(23,27,25,.14); --tinta:#171B19;
  --tinta-2:rgba(23,27,25,.80); --tinta-3:#5C605D; --acento:#7E561A;
  --s1:#8A6220; --s2:#386652; --s3:#3A5F79; --s4:#764D5C; --s5:#5C605D; --s6:#8C4A38; color-scheme: light; }
@media (prefers-color-scheme: dark) { :root { --fondo:#0F1211; --hoja:#151918; --campo:#232826;
  --linea:rgba(230,231,226,.12); --tinta:#E6E7E2; --tinta-2:rgba(230,231,226,.78); --tinta-3:#999A97; --acento:#D9A04A;
  --s1:#D9A04A; --s2:#97BBAA; --s3:#98B6CB; --s4:#C9A6B2; --s5:#999A97; --s6:#D48E78; color-scheme: dark; } }
* { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--fondo); color: var(--tinta);
  font: 17px/1.55 "IBM Plex Sans", -apple-system, "Segoe UI", system-ui, sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 56px 24px 72px; }
h1 { font-size: 34px; line-height: 1.15; font-weight: 600; letter-spacing: -.01em; margin: 0 0 28px; text-wrap: balance; }
h2 { font-size: 21px; font-weight: 600; margin: 40px 0 10px; }
h3 { font-size: 17px; font-weight: 600; margin: 28px 0 6px; }
p, li { color: var(--tinta-2); max-width: 68ch; }
a { color: inherit; }
svg { max-width: 100%; height: auto; display: block; }
svg text { font-family: inherit; fill: var(--tinta); }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 10px 12px 10px 0; border-bottom: 1px solid var(--linea); }
th { font-weight: 600; color: var(--tinta-3); font-size: 15px; }
button, select, input { font: inherit; color: var(--tinta); }
button { min-height: 44px; padding: 0 18px; border-radius: 12px; border: 1px solid var(--linea); background: var(--campo); cursor: pointer; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid var(--acento); outline-offset: 2px; }
input[type=range] { width: 100%; accent-color: var(--acento); }
code { font-family: "IBM Plex Mono", ui-monospace, monospace; font-size: .92em; }
.nota { color: var(--tinta-3); font-size: 15px; }
.pie { max-width: none; margin-top: 56px; padding-top: 16px; border-top: 1px solid var(--linea); color: var(--tinta-3); font-size: 14px; }
.leyenda { display: flex; flex-wrap: wrap; gap: 6px 20px; margin: 0 0 14px; padding: 0; list-style: none; font-size: 15px; }
.leyenda li { display: flex; align-items: center; gap: 8px; color: var(--tinta-2); }
.leyenda i { width: 12px; height: 12px; border-radius: 3px; display: block; }
.lectura { min-height: 26px; margin: 12px 0 0; color: var(--tinta-2); font-variant-numeric: tabular-nums; }
.diag { overflow-x: auto; margin: 8px 0 28px; }
.diagrama { min-width: 680px; }
.d-caja { fill: var(--hoja); stroke: var(--linea); stroke-width: 1; }
.d-t { font-size: 16px; font-weight: 600; text-anchor: middle; }
.d-s { font-size: 13.5px; text-anchor: middle; fill: var(--tinta-3); }
.d-fl { stroke: var(--tinta-3); stroke-width: 1.6; fill: none; }
.d-punt { stroke-dasharray: 5 5; }
.d-letrero { fill: var(--fondo); }
ol, ul { padding-left: 22px; } li { margin: 6px 0; } li b, p b { color: var(--tinta); font-weight: 600; }
.g-eje { stroke: var(--linea); stroke-width: 1; }
.g-num { fill: var(--tinta-3); font-size: 13px; }
.g-val { font-size: 13px; font-weight: 600; }
.g-toca { fill: transparent; cursor: default; }
.g-toca:hover, .g-toca:focus { fill: var(--linea); outline: none; }
@media (max-width: 560px) { main { padding: 32px 16px 56px; } h1 { font-size: 27px; } }
"""

# Lo que no entra aunque Claude lo escriba: etiquetas que cargan o brincan a otro lado.
_FUERA = re.compile(r"<\s*/?\s*(meta|base|link|iframe|frame|object|embed|form)\b[^>]*>", re.I)
_URL = re.compile(r"""(\b(?:href|src|action|formaction|poster|xlink:href)\s*=\s*)(["'])\s*(?:https?:|//|ftp:|file:)[^"']*\2""", re.I)


def limpiar(cuerpo):
    """El cuerpo que escribió Claude sin lo que podría sacar algo de la compu o llevarte a otra página."""
    c = str(cuerpo or "")[:MAX_CUERPO]
    c = re.sub(r"(?is)^\s*<!doctype[^>]*>", "", c)
    c = re.sub(r"(?is)</?\s*(html|head|body)\b[^>]*>", "", c)
    c = re.sub(r"(?is)<title\b.*?</title\s*>", "", c)
    c = _FUERA.sub("", c)
    return _URL.sub(r"\1\2#\2", c)


def sin_titulo_repetido(cuerpo, titulo):
    """La hoja ya pone el título: si el cuerpo arranca con el mismo encabezado (o casi), se quita."""
    m = re.match(r"(?is)\s*<h[12]\b[^>]*>(.*?)</h[12]\s*>", cuerpo)
    if not m:
        return cuerpo
    suyo = A.normal(re.sub(r"<[^>]+>", "", m.group(1)))
    mio = A.normal(titulo or "")
    return cuerpo[m.end():] if suyo and mio and (suyo.startswith(mio) or mio.startswith(suyo)) else cuerpo


def _cabeza(t, csp):
    return ("<!doctype html>\n<html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{csp}\">"
            f"<title>{t}</title><style>{ESTILO}</style></head>")


# Dentro del marco: sin margen (lo pone la hoja de afuera) y avisando su alto para que no salga una barra adentro.
# sin barra propia (el alto lo pone la hoja de afuera; la barra salía blanca a media página) y sin márgenes que se escapen
_ADENTRO = ("<style>html{overflow-y:hidden}body{background:transparent}main{padding:0;max-width:none;display:flow-root}"
            "main>:first-child{margin-top:0}main>:last-child{margin-bottom:0}</style>")
_ALTO = ("<script>(function(){var d=document.documentElement,f=function(){parent.postMessage({onixAlto:"
         "Math.ceil(document.querySelector('main').getBoundingClientRect().bottom+scrollY)+2},'*')};new ResizeObserver(f).observe(document.querySelector('main'));addEventListener('load',f);"
         "f();})();</script>")
_RECIBE = ("<script>addEventListener('message',function(e){var m=document.getElementById('marco');"
           "if(e.source===m.contentWindow&&e.data&&e.data.onixAlto>0)m.style.height=Math.min(e.data.onixAlto,60000)+'px';});"
           "</script>")


def pagina(titulo, cuerpo, pie="", aislado=False):
    """La hoja completa. aislado=True para lo que escribió Claude: va en un marco que no puede salir a internet, ni
    abrir otra ventana, ni llevarse la página a otro lado, aunque el script lo intente."""
    t = html.escape((titulo or "Ónix").strip())
    hecho = time.strftime("%d/%m/%Y %H:%M")
    extra = f"{html.escape(pie)}. " if pie else ""
    cola = f"<p class=\"pie\">{extra}Hecho por Ónix el {hecho}.</p></main>"
    if not aislado:
        return f"{_cabeza(t, CSP)}<body><main><h1>{t}</h1>\n{cuerpo}\n{cola}</body></html>"
    adentro = f"{_cabeza(t, CSP)}{_ADENTRO}<body><main>{cuerpo}</main>{_ALTO}</body></html>"
    marco = (f"<iframe id=\"marco\" title=\"{t}\" sandbox=\"allow-scripts\" "
             f"srcdoc=\"{html.escape(adentro, quote=True)}\"></iframe>")
    return (f"{_cabeza(t, CSP)}<style>#marco{{width:100%;height:70vh;border:0;display:block}}</style>"
            f"<body><main><h1>{t}</h1>\n{marco}\n{cola}{_RECIBE}</body></html>")


def guardar(titulo, documento):
    carpeta = A.carpeta_onix(CARPETA)
    ruta = carpeta / f"{A.nombre_archivo(titulo or 'Visual')} {time.strftime('%Y-%m-%d %H%M%S')}.html"
    ruta.write_text(documento, encoding="utf-8")
    return ruta


# ------------------------------------------------------------------ diagrama de cajas y flechas
CAJA_ALTO, CAJA_HUECO_X, CAJA_HUECO_Y, DIAG_ANCHO = 76, 84, 72, 820
MAX_CAJAS = 24


def _renglones(texto, ancho_px, px_letra):
    """Parte el texto para que quepa en la caja (dos renglones cuando mucho; lo que sobra, la caja se ensancha antes)."""
    caben = max(int(ancho_px / px_letra), 6)
    palabras, lineas, actual = str(texto or "").split(), [], ""
    for w in palabras:
        if actual and len(actual) + 1 + len(w) > caben:
            lineas.append(actual)
            actual = w
        else:
            actual = f"{actual} {w}".strip()
    if actual:
        lineas.append(actual)
    return lineas[:3]


def _borde(caja, hacia):
    """El punto del borde de la caja por donde sale la recta hacia otro punto."""
    cx, cy, w, h = caja["cx"], caja["cy"], caja["w"] / 2, caja["h"] / 2
    dx, dy = hacia[0] - cx, hacia[1] - cy
    if not dx and not dy:
        return cx, cy
    k = min(w / abs(dx) if dx else 9e9, h / abs(dy) if dy else 9e9)
    return cx + dx * k, cy + dy * k


def svg_diagrama(diagrama):
    """Cajas en filas y flechas entre ellas, acomodadas aquí para que nada se encime ni se salga.
    diagrama: {filas: [[{id, titulo, detalle}]], flechas: [{de, a, texto, punteada}]}."""
    filas = [[n for n in (f or []) if isinstance(n, dict) and str(n.get("titulo") or "").strip()][:6]
             for f in (diagrama or {}).get("filas") or []]
    filas = [f for f in filas if f][:8]
    if not filas or sum(len(f) for f in filas) > MAX_CAJAS:
        raise ValueError("El diagrama necesita de 1 a 24 cajas, acomodadas en filas")
    cajas, y, alto_total = {}, 8, 0
    partes_cajas = []
    for f in filas:
        n = len(f)
        w = min((DIAG_ANCHO - CAJA_HUECO_X * (n - 1)) / n, 300)
        x0 = (DIAG_ANCHO - (w * n + CAJA_HUECO_X * (n - 1))) / 2
        listas = [(_renglones(c.get("titulo"), w - 24, 8.6)[:2], _renglones(c.get("detalle"), w - 24, 7.2)[:3]) for c in f]
        h = max(CAJA_ALTO, max(26 + 20 * len(t) + 18 * len(d) for t, d in listas))
        for i, (c, (tit, det)) in enumerate(zip(f, listas)):
            x = x0 + i * (w + CAJA_HUECO_X)
            ident = str(c.get("id") or c.get("titulo")).strip()
            cajas[ident] = {"cx": x + w / 2, "cy": y + h / 2, "w": w, "h": h}
            ty = y + h / 2 - (20 * len(tit) + 18 * len(det)) / 2 + 15
            t = [f'<rect class="d-caja" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12"/>']
            for r in tit:
                t.append(f'<text class="d-t" x="{x + w / 2:.1f}" y="{ty:.1f}">{html.escape(r)}</text>')
                ty += 20
            for r in det:
                t.append(f'<text class="d-s" x="{x + w / 2:.1f}" y="{ty:.1f}">{html.escape(r)}</text>')
                ty += 18
            partes_cajas.append("".join(t))
        y += h + CAJA_HUECO_Y
    alto_total = y - CAJA_HUECO_Y + 8
    lineas, letreros = [], []
    for fl in ((diagrama or {}).get("flechas") or [])[:40]:
        a, b = cajas.get(str(fl.get("de") or "").strip()), cajas.get(str(fl.get("a") or "").strip())
        if not a or not b or a is b:
            continue
        x1, y1 = _borde(a, (b["cx"], b["cy"]))
        x2, y2 = _borde(b, (a["cx"], a["cy"]))
        largo = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** .5 or 1
        x2, y2 = x2 - (x2 - x1) / largo * 3, y2 - (y2 - y1) / largo * 3          # la punta no toca la caja
        clase = "d-fl d-punt" if fl.get("punteada") else "d-fl"
        lineas.append(f'<line class="{clase}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" marker-end="url(#d-punta)"/>')
        texto = str(fl.get("texto") or "").strip()[:28]
        if texto:
            mx, my, ancho = (x1 + x2) / 2, (y1 + y2) / 2, len(texto) * 6.6 + 14
            if abs(y2 - y1) < 12:                          # flecha acostada: el letrero va arriba, sin taparla
                letreros.append(f'<text class="d-s" x="{mx:.1f}" y="{my - 9:.1f}">{html.escape(texto)}</text>')
                continue
            letreros.append(f'<rect class="d-letrero" x="{mx - ancho / 2:.1f}" y="{my - 11:.1f}" width="{ancho:.1f}" height="22" rx="6"/>'
                            f'<text class="d-s" x="{mx:.1f}" y="{my + 4.5:.1f}">{html.escape(texto)}</text>')
    return (f'<div class="diag"><svg class="diagrama" viewBox="0 0 {DIAG_ANCHO} {alto_total:.0f}" role="img" aria-label="Diagrama">'
            '<defs><marker id="d-punta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M1 1.5 9 5 1 8.5" fill="none" stroke="context-stroke" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></marker></defs>'
            + "".join(lineas) + "".join(partes_cajas) + "".join(letreros) + "</svg></div>")


def visual(titulo, cuerpo="", diagrama=None):
    """Guarda la explicación dibujada y regresa su ruta. Con diagrama, las cajas y flechas las acomoda Ónix y van
    donde el cuerpo diga <!--diagrama--> (o arriba de todo)."""
    limpio = sin_titulo_repetido(limpiar(cuerpo), titulo)
    if diagrama:
        dibujo = svg_diagrama(diagrama)
        limpio = limpio.replace("<!--diagrama-->", dibujo, 1) if "<!--diagrama-->" in limpio else dibujo + "\n" + limpio
    if not re.sub(r"(?s)<[^>]+>|\s+", "", limpio) and "<svg" not in limpio.lower():
        raise ValueError("El visual llegó vacío")
    return guardar(titulo, pagina(titulo, limpio, aislado=True))


# ------------------------------------------------------------------ gráfica
def _num(v):
    if isinstance(v, bool):
        raise ValueError
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if s.count(",") and s.count("."):
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif s.count(","):
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    return float(s)


def _bonito(n):
    """1234567.5 -> «1,234,567.5», 12.0 -> «12»."""
    if float(n).is_integer():
        return f"{n:,.0f}"
    return f"{n:,.2f}".rstrip("0").rstrip(".")               # el número como venía, sin redondearlo a entero


def _pasos(tope):
    """Un tope redondo y cuatro rayas: 0, ¼, ½, ¾ y el tope."""
    if tope <= 0:
        return 1.0
    base = 10 ** (len(str(int(tope))) - 1) if tope >= 1 else 10 ** -2
    for m in (1, 2, 2.5, 4, 5, 8, 10):
        if m * base >= tope:
            return m * base
    return 10 * base


def preparar(etiquetas, series):
    """Valida y deja los datos listos: (etiquetas, [(nombre, [valores])]). Truena con un mensaje claro."""
    etiquetas = [str(e).strip() for e in (etiquetas or [])][:MAX_PUNTOS]
    if not etiquetas:
        raise ValueError("Faltan las etiquetas (los nombres de cada barra o punto)")
    listas = []
    for i, s in enumerate((series or [])[:MAX_SERIES]):
        nombre = str((s or {}).get("nombre") or "").strip() or f"Serie {i + 1}"
        crudos = list((s or {}).get("valores") or [])[:MAX_PUNTOS]
        if len(crudos) != len(etiquetas):
            raise ValueError(f"«{nombre}» trae {len(crudos)} valores y hay {len(etiquetas)} etiquetas")
        try:
            listas.append((nombre, [_num(v) for v in crudos]))
        except ValueError:
            raise ValueError(f"«{nombre}» trae algo que no es número") from None
    if not listas:
        raise ValueError("Faltan los valores")
    return etiquetas, listas


def svg_grafica(tipo, etiquetas, listas, unidad=""):
    """Barras o líneas en SVG, con su lectura al pasar el cursor o con el teclado."""
    ancho, alto, izq, der, arriba, abajo = 820, 420, 64, 16, 22, 56
    todos = [v for _, vs in listas for v in vs]
    piso = min(0.0, min(todos))
    tope = _pasos(max(todos) if max(todos) > 0 else 1)
    if piso < 0:
        piso = -_pasos(-piso)
    alto_util, ancho_util = alto - arriba - abajo, ancho - izq - der
    y = lambda v: arriba + alto_util * (1 - (v - piso) / (tope - piso))
    n, k = len(etiquetas), len(listas)
    paso = ancho_util / n
    u = f" {unidad.strip()}" if unidad and unidad.strip() else ""
    partes = [f'<svg viewBox="0 0 {ancho} {alto}" role="img" aria-label="Gráfica de {html.escape(tipo)}">']
    for i in range(5):
        v = piso + (tope - piso) * i / 4
        partes.append(f'<line class="g-eje" x1="{izq}" x2="{ancho - der}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
                      f'<text class="g-num" x="{izq - 10}" y="{y(v) + 4:.1f}" text-anchor="end">{_bonito(v)}</text>')
    cada = max(1, round(n / 12))                       # con muchos puntos, una etiqueta sí y otras no
    for i, e in enumerate(etiquetas):
        if i % cada == 0:
            partes.append(f'<text class="g-num" x="{izq + paso * (i + .5):.1f}" y="{alto - abajo + 22}" '
                          f'text-anchor="middle">{html.escape(e[:18])}</text>')
    if tipo == "lineas":
        for j, (_, vs) in enumerate(listas):
            pts = " ".join(f"{izq + paso * (i + .5):.1f},{y(v):.1f}" for i, v in enumerate(vs))
            partes.append(f'<polyline points="{pts}" fill="none" stroke="var(--s{j + 1})" stroke-width="2.5" '
                          'stroke-linejoin="round" stroke-linecap="round"/>')
            if n <= 24:
                partes += [f'<circle cx="{izq + paso * (i + .5):.1f}" cy="{y(v):.1f}" r="3.5" fill="var(--s{j + 1})"/>'
                           for i, v in enumerate(vs)]
    else:
        grupo = paso * .72
        barra = grupo / k
        for j, (_, vs) in enumerate(listas):
            for i, v in enumerate(vs):
                x = izq + paso * i + (paso - grupo) / 2 + barra * j
                y0, y1 = sorted((y(0), y(v)))
                partes.append(f'<rect x="{x + 1:.1f}" y="{y0:.1f}" width="{max(barra - 2, 1):.1f}" '
                              f'height="{max(y1 - y0, 1):.1f}" rx="3" fill="var(--s{j + 1})"/>')
                if k == 1 and n <= 14:                   # pocas barras: el número va encima, sin pasar el cursor
                    partes.append(f'<text class="g-val" x="{x + barra / 2:.1f}" y="{(y0 - 7) if v >= 0 else (y1 + 16):.1f}" '
                                  f'text-anchor="middle">{_bonito(v)}</text>')
    for i, e in enumerate(etiquetas):                    # una franja por etiqueta: ahí se lee todo lo de ese punto
        dicho = ", ".join(f"{nm} {_bonito(vs[i])}{u}" if k > 1 else f"{_bonito(vs[i])}{u}" for nm, vs in listas)
        partes.append(f'<rect class="g-toca" tabindex="0" x="{izq + paso * i:.1f}" y="{arriba}" width="{paso:.1f}" '
                      f'height="{alto_util}" data-l="{html.escape(e + ": " + dicho, quote=True)}">'
                      f'<title>{html.escape(e + ": " + dicho)}</title></rect>')
    partes.append("</svg>")
    return "".join(partes)


def cuerpo_grafica(tipo, etiquetas, listas, unidad="", nota=""):
    k = len(listas)
    partes = []
    if nota:
        partes.append(f'<p>{html.escape(nota)}</p>')
    if k > 1:
        partes.append('<ul class="leyenda">' + "".join(
            f'<li><i style="background:var(--s{j + 1})"></i>{html.escape(nm)}</li>' for j, (nm, _) in enumerate(listas)) + "</ul>")
    partes.append(svg_grafica(tipo, etiquetas, listas, unidad))
    partes.append('<p class="lectura" id="lectura" aria-live="polite">Pasa el cursor por la gráfica para leer cada valor.</p>')
    cab = "".join(f"<th>{html.escape(nm)}</th>" for nm, _ in listas)
    filas = "".join("<tr><td>" + html.escape(e) + "</td>" + "".join(f"<td>{_bonito(vs[i])}</td>" for _, vs in listas) + "</tr>"
                    for i, e in enumerate(etiquetas))
    partes.append(f'<h2>Los números</h2><table><thead><tr><th></th>{cab}</tr></thead><tbody>{filas}</tbody></table>')
    partes.append("<script>const l=document.getElementById('lectura');document.querySelectorAll('.g-toca').forEach(r=>{"
                  "const v=()=>l.textContent=r.dataset.l;r.addEventListener('mouseenter',v);r.addEventListener('focus',v);"
                  "r.addEventListener('click',v);});</script>")
    return "\n".join(partes)


def grafica(titulo, tipo, etiquetas, series, unidad="", nota=""):
    """Guarda la gráfica y regresa su ruta. tipo: barras o lineas."""
    tipo = "lineas" if A.normal(str(tipo or "")).startswith(("line", "tend")) else "barras"
    etiquetas, listas = preparar(etiquetas, series)
    pie = f"Valores en {unidad.strip()}" if unidad and unidad.strip() else ""
    return guardar(titulo, pagina(titulo, cuerpo_grafica(tipo, etiquetas, listas, unidad, nota), pie))
