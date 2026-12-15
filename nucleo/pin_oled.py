"""Pantallas para el prototipo del Pin con OLED de 128x64 (un color).

Antes se dibujaban con IBM Plex a 12 px sin suavizado y se veía chueco (Plex no está hecha para pixeles). Ahora van con
la Helvetica de pixeles de X11 (marca/fuentes/pixel), la misma familia de las letras u8g2 con las que el Pin dibuja sus
propias pantallas, así todo se ve de la misma mano. Una sola retícula para todas:

  · arriba, una barra de 11 px: el título en negritas a la izquierda y, si hay más páginas, «1/3» a la derecha,
    con una raya de 1 px abajo
  · abajo, el contenido en Helvetica de 10 (3 renglones de 13 px) o un número grande centrado

Se dibuja a 116x56 (lo que se ve en la OLED) y se agranda al doble a 240x240, porque el Pin siempre recibe ese
tamaño y lo vuelve a reducir a la mitad: cada pixel cae exacto.
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import pin_pantallas as PP

W, H = 116, 56            # lo que se ve en la OLED (le deja 6 y 4 pixeles de orilla)
BARRA = 14                # donde empieza el contenido (la barra: el título y una raya en y=13)
RENGLON = 13              # alto de cada renglón de texto
_DIR = Path(__file__).resolve().parent.parent / "marca" / "fuentes" / "pixel"
_fuentes = {}


def _f(nombre):
    """helvR08 · helvB08 · helvR10 · helvB10 · helvR12 · helvB12 · helvB14 · helvR18 · helvB18 · helvR24"""
    if nombre not in _fuentes:
        try:
            _fuentes[nombre] = ImageFont.load(str(_DIR / f"{nombre}.pil"))
        except Exception:
            r = PP.ruta_fuente("regular")
            tam = int(re.sub(r"\D", "", nombre) or 10) + 3
            _fuentes[nombre] = ImageFont.truetype(r, tam) if r else ImageFont.load_default()
    return _fuentes[nombre]


def _nuevo():
    im = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(im)
    d.fontmode = "1"
    return im, d


def _ancho(texto, f):
    return f.getlength(texto) if hasattr(f, "getlength") else f.getbbox(texto)[2]


def _tinta(texto, f):
    """La caja de lo que de verdad se pinta (las letras de pixeles traen la celda completa en getbbox)."""
    im = Image.new("1", (int(_ancho(texto, f)) + 4, 64), 0)
    ImageDraw.Draw(im).text((0, 0), texto, font=f, fill=1)
    return im.getbbox() or (0, 0, 0, 0)


def _recortar(texto, f, maximo=W):
    texto = " ".join(str(texto or "").split())
    if _ancho(texto, f) <= maximo:
        return texto
    while texto and _ancho(texto + "...", f) > maximo:
        texto = texto[:-1]
    return texto.rstrip(" ,.;:") + "..."


def _partir(texto, f, maximo=W):
    """El texto en renglones que caben a lo ancho (las palabras larguísimas se cortan)."""
    renglones = []
    for parrafo in str(texto or "").split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = f"{actual} {palabra}".strip()
            if _ancho(prueba, f) <= maximo:
                actual = prueba
                continue
            if actual:
                renglones.append(actual)
            while _ancho(palabra, f) > maximo:
                k = len(palabra)
                while k > 1 and _ancho(palabra[:k], f) > maximo:
                    k -= 1
                renglones.append(palabra[:k])
                palabra = palabra[k:]
            actual = palabra
        if actual:
            renglones.append(actual)
    return renglones


def _texto(d, xy, texto, f, ancla="la"):
    x, y = xy
    if ancla[0] == "m":
        x -= _ancho(texto, f) / 2
    elif ancla[0] == "r":
        x -= _ancho(texto, f)
    d.text((round(x), round(y)), texto, font=f, fill=1)


def _barra(d, titulo, pagina=None):
    """La barra de arriba: título en negritas a la izquierda, «2/3» a la derecha y una raya de 1 px."""
    fb, fr = _f("helvB08"), _f("helvR08")
    der = f"{pagina[0] + 1}/{pagina[1]}" if pagina and pagina[1] > 1 else ""
    libre = W - (_ancho(der, fr) + 6 if der else 0)
    _texto(d, (0, 0), _recortar(titulo, fb, libre), fb)      # completo: con el acento de «Ónix» arriba
    if der:
        _texto(d, (W, 0), der, fr, "ra")
    d.line((0, 13, W - 1, 13), fill=1)


def _a_pin(im, lado=240):
    """De 116x56 a la imagen de 240x240 que espera el Pin (al doble, centrada)."""
    grande = im.convert("L").resize((W * 2, H * 2), Image.NEAREST)
    fondo = Image.new("RGB", (lado, lado), (0, 0, 0))
    fondo.paste(Image.merge("RGB", (grande, grande, grande)), ((lado - W * 2) // 2, (lado - H * 2) // 2))
    return fondo


def _paginas_texto(titulo, cuerpo, primero=""):
    """Un texto largo: la barra con el título y 3 renglones por página. «primero» (quién manda un aviso) va en
    negritas en el primer renglón."""
    fr, fb = _f("helvR10"), _f("helvB10")
    renglones = ([("b", _recortar(primero, fb))] if primero else []) + _partir(cuerpo, fr)
    por = (H - BARRA) // RENGLON if titulo else H // RENGLON
    grupos = [renglones[i:i + por] for i in range(0, max(1, len(renglones)), por)][:8] or [[]]
    salida = []
    for k, g in enumerate(grupos):
        im, d = _nuevo()
        y = BARRA - 2 if titulo else max(0, (H - len(g) * RENGLON) // 2 - 2)
        if titulo:
            _barra(d, titulo, (k, len(grupos)))
        for r in g:
            if isinstance(r, tuple):
                _texto(d, (0, y), r[1], fb)
            else:
                _texto(d, (0, y), r, fr)
            y += RENGLON
        salida.append(im)
    return salida


def _paginas_lista(titulo, items):
    """Una lista en una pantalla de 128x64: si todo cabe en renglones de una línea (nombre a la izquierda, detalle
    chiquito a la derecha), van 3 por página. Si no (nombres largos con su fecha), uno por página, como una tarjeta:
    el nombre en negritas hasta en 2 renglones y su detalle abajo. Nunca se corta un nombre a la mitad."""
    fr, fb, fc = _f("helvR10"), _f("helvB10"), _f("helvR08")
    caben_en_uno = all(_ancho(t, fr) + (_ancho(det, fc) + 8 if det else 0) <= W for t, det in items)
    salida = []
    if caben_en_uno:
        grupos = [items[i:i + 3] for i in range(0, max(1, len(items)), 3)][:8] or [[]]
        for k, g in enumerate(grupos):
            im, d = _nuevo()
            _barra(d, titulo or "", (k, len(grupos)))
            y = BARRA - 2
            for t, det in g:
                if det:
                    _texto(d, (W, y + 3), det, fc, "ra")
                _texto(d, (0, y), t, fr)
                y += RENGLON
            salida.append(im)
        return salida
    for k, (t, det) in enumerate(items[:8] or [("", "")]):
        im, d = _nuevo()
        _barra(d, titulo or "", (k, len(items[:8])))
        renglones = _partir(t, fb)
        if len(renglones) > 2:
            renglones = [renglones[0], _recortar(" ".join(renglones[1:]), fb)]
        alto = len(renglones) * RENGLON + (12 if det else 0)
        y = BARRA - 2 + max(0, (H - BARRA - alto) // 2)
        for r in renglones:
            _texto(d, (0, y), r, fb)
            y += RENGLON
        if det:
            _texto(d, (0, y + 1), _recortar(det, fc), fc)
        salida.append(im)
    return salida


def _numero(titulo, valor, etiqueta, barra=None):
    """Un dato grande: la barra con qué es, el número centrado con la letra más grande que quepa y abajo su
    contexto. Con barra (el uso de Claude), una línea que se llena en vez del anillo."""
    valor = str(valor)
    fe = _f("helvR08")
    arriba = BARRA if titulo else 0
    debajo = (5 if barra is not None else 0) + (10 if etiqueta else 0)
    for n in ("helvR24", "helvR18", "helvB14", "helvB12"):
        fv = _f(n)
        t = _tinta(valor, fv)
        if t[2] - t[0] <= W and (t[3] - t[1]) + debajo + 3 <= H - arriba:
            break
    im, d = _nuevo()
    if titulo:
        _barra(d, titulo)
    alto_v = t[3] - t[1]
    y_tinta = arriba + max(0, (H - arriba - alto_v - (debajo + 3 if debajo else 0)) // 2)
    x = (W - (t[2] - t[0])) // 2 - t[0]
    d.text((x, y_tinta - t[1]), valor, font=fv, fill=1)
    y = y_tinta + alto_v + 3
    if barra is not None:
        d.rectangle((0, y, W - 1, y + 2), outline=1)
        d.rectangle((0, y, round((W - 1) * max(0.0, min(1.0, barra))), y + 2), fill=1)
        y += 5
    if etiqueta:
        te = _tinta(etiqueta, fe)
        _texto(d, (W / 2, y - te[1]), _recortar(etiqueta, fe), fe, "ma")
    return [im]


def _clima(ciudad, temp, descripcion, maxi, mini, lluvia, lluvia_txt=None):
    """El clima en dos columnas: la temperatura grande a la izquierda; a la derecha cómo está, la máxima y mínima
    y la lluvia si va a llover."""
    im, d = _nuevo()
    _barra(d, ciudad or "Clima")
    fv, fr, fc = _f("helvR24"), _f("helvR08"), _f("helvR08")
    t = f"{round(temp)}°"
    caja = _tinta(t, fv)
    y0 = BARRA + (H - BARRA - (caja[3] - caja[1])) // 2 - caja[1]
    _texto(d, (-caja[0], y0), t, fv)
    x = caja[2] - caja[0] + 8
    lineas = []
    if descripcion:
        lineas.append((_recortar(descripcion[:1].upper() + descripcion[1:], fr, W - x), fr))
    if maxi is not None and mini is not None:
        lineas.append((f"{round(maxi)}° / {round(mini)}°", fc))
    frase = lluvia_txt if lluvia_txt is not None else (f"Lluvia hoy {round(lluvia)}%" if lluvia is not None and lluvia >= 30 else "")
    if frase:
        lineas.append((_recortar(frase, fc, W - x), fc))
    y = BARRA - 2 + max(0, (H - BARRA - sum(13 if f is fr else 11 for _, f in lineas)) // 2)
    for texto, f in lineas:
        _texto(d, (x, y), texto, f)
        y += 13 if f is fr else 11
    return [im]


def _musica(nombre, artistas, sonando):
    """La canción: barra con «Sonando» o «En pausa», el nombre en negritas (hasta 2 renglones) y el artista."""
    im, d = _nuevo()
    _barra(d, "Sonando" if sonando else "En pausa")
    fb, fc = _f("helvB10"), _f("helvR08")
    renglones = _partir(nombre or "Sin título", fb)
    if len(renglones) > 2:
        renglones = [renglones[0], _recortar(" ".join(renglones[1:]), fb)]
    y = BARRA - 2
    for r in renglones:
        _texto(d, (0, y), r, fb)
        y += RENGLON
    if artistas:
        _texto(d, (0, y + 1), _recortar(artistas, fc), fc)
    # el ícono de reproducir o pausa, a la derecha de la barra
    cx, cy = W - 4, 4
    return [im]


def pintar(tipo, datos, lado=240):
    """Las páginas (240x240, listas para el Pin) o None si este tipo se queda con el dibujo normal."""
    g = datos.get
    if tipo == "progreso":
        m = re.search(r"-?\d+(?:[.,]\d+)?", str(g("valor", 0) or 0))
        pct = max(0.0, min(100.0, float(m.group(0).replace(",", ".")) if m else 0.0))
        etiqueta = g("etiqueta", "")
        if g("valor2") not in (None, ""):
            etiqueta = f"{g('titulo2') or 'Semana'} {g('valor2')}%"
        ims = _numero(g("titulo", ""), f"{pct:.0f}%", etiqueta, barra=pct / 100)
    elif tipo == "dato":
        ims = _numero(g("titulo", ""), g("valor", ""), g("etiqueta", ""))
    elif tipo == "clima":
        ims = _clima(g("ciudad", ""), g("temp", 0) or 0, g("descripcion", ""), g("maxi"), g("mini"), g("lluvia"), g("lluvia_txt"))
    elif tipo == "lista":
        items = []
        for x in (g("items") or [])[:24]:
            t, det = (x, "") if isinstance(x, str) else (str(x[0]), str(x[1] or "") if len(x) > 1 else "")
            items.append((t, det))
        ims = _paginas_lista(g("titulo", ""), items)
    elif tipo == "tabla":
        items = [(str(f[0]), str(f[1]) if len(f) > 1 else "") for f in (g("filas") or [])[:24]]
        ims = _paginas_lista(g("titulo", ""), items)
    elif tipo == "notificacion":
        quien, cuerpo = g("titulo", ""), g("texto", "")
        ims = _paginas_texto(g("app", "") or "Aviso", cuerpo, primero=quien)
    elif tipo == "texto":
        ims = _paginas_texto(g("titulo", ""), g("texto", ""))
    elif tipo == "musica":
        ims = _musica(g("titulo", ""), g("texto", ""), g("sonando", True))
    else:
        return None                                         # hora, timer, grabación: el dibujo normal
    return [_a_pin(im, lado) for im in ims]
