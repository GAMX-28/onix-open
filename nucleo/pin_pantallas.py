"""Las pantallas del Ónix Pin, dibujadas aquí en la PC con letra de verdad (IBM Plex Sans, con acentos) y medidas
para la pantalla redonda: cada renglón cabe en el ancho que tiene el círculo a esa altura, el bloque queda centrado
de arriba a abajo y todo usa la misma escala, colores e íconos. El Pin solo enseña el JPEG.

Lo que cambia cada segundo (la cuenta de un timer, el tiempo de una grabación) lo dibuja el Pin encima, con los
mismos números de Plex que genera herramientas/digitos_pin.py, para que corra aunque se vaya el Wi-Fi.

Medidas en "u": 1 u = 1 px en la pantalla de 240 (Fase 1); en la de 390 (M6.9) todo crece 1.625 veces.
"""
import math
import re
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
try:                                   # números del mismo ancho; sin libraqm (la Mac) Pillow no deja pedirlo
    from PIL import features as _feat
    _TNUM = ["tnum"] if _feat.check("raqm") else None
except Exception:
    _TNUM = None

SS = 3                                    # se dibuja al triple y se reduce: orillas suaves en todo

NEGRO = (0, 0, 0)
TINTA = (243, 243, 246)                   # casi blanco (el blanco puro brilla de más en OLED/AMOLED)
TENUE = (142, 142, 150)                   # el gris de las etiquetas, como el secundario de iOS
LAVANDA = (184, 161, 255)              # el acento: sigue al color de los ojos que escojas (acento())
LAVANDA_OSC = (64, 54, 104)


def acento(rgb):
    """Pone el color de los ojos como acento de todas las carátulas (títulos, anillos, íconos). True si cambió."""
    global LAVANDA, LAVANDA_OSC
    rgb = tuple(int(x) for x in rgb)[:3]
    if rgb == LAVANDA:
        return False
    LAVANDA = rgb
    LAVANDA_OSC = tuple(round(x * 0.36) for x in rgb)
    return True
LINEA = (38, 38, 44)                      # pistas de los anillos y rayas: apenas se ven, no compiten
RAYA = (58, 58, 66)
ARENA = (216, 195, 155)
SOL = (244, 196, 104)
NUBE = (196, 200, 212)
ROJO = (255, 104, 104)
VERDE = (126, 214, 164)

# el anillo de la cuenta (timer / enfoque): el Pin dibuja el avance exactamente encima de esta pista
ANILLO_MARGEN, ANILLO_GROSOR = 12, 7       # en u
CUENTA_TAM = 46                            # tamaño de los números de la cuenta (u), Plex Sans Light

_RAIZ = Path(__file__).resolve().parent.parent
_PESOS = {"light": "Light", "regular": "Regular", "medium": "Medium", "semibold": "SemiBold", "bold": "Bold"}
# Inter (la de los textos de iOS más parecida que es libre) para todo; Inter Display, más cerrada y fina, para los
# números grandes. «plex» se queda solo para medir la cuenta: el Pin dibuja esos números con IBM Plex (digitos.h)
_INTER = {"light": "Inter-Light", "regular": "Inter-Regular", "medium": "Inter-Medium", "semibold": "Inter-SemiBold",
          "bold": "Inter-Bold", "display": "InterDisplay-Light", "display_regular": "InterDisplay-Regular",
          "display_fino": "InterDisplay-ExtraLight"}
_RESPALDO = {"light": "segoeuil.ttf", "regular": "segoeui.ttf", "medium": "seguisb.ttf", "semibold": "seguisb.ttf",
             "bold": "segoeuib.ttf"}
_cache_fuentes = {}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def ruta_fuente(peso="regular"):
    if peso.startswith("plex_"):
        p = _RAIZ / "marca" / "fuentes" / f"IBMPlexSans-{_PESOS[peso[5:]]}.ttf"
        if p.exists():
            return str(p)
        peso = peso[5:]
    if peso in _INTER:
        p = _RAIZ / "marca" / "fuentes" / f"{_INTER[peso]}.ttf"
        if p.exists():
            return str(p)
        peso = {"display": "light", "display_regular": "regular", "display_fino": "light"}.get(peso, peso)
    p = _RAIZ / "marca" / "fuentes" / f"IBMPlexSans-{_PESOS[peso]}.ttf"
    if p.exists():
        return str(p)
    for cand in (Path("C:/Windows/Fonts") / _RESPALDO[peso], Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")):
        if cand.exists():
            return str(cand)
    return None


def fuente(peso, px):
    clave = (peso, int(px))
    if clave not in _cache_fuentes:
        r = ruta_fuente(peso)
        _cache_fuentes[clave] = ImageFont.truetype(r, int(px)) if r else ImageFont.load_default()
    return _cache_fuentes[clave]


class Lienzo:
    """Un cuadro de la pantalla. Todas las medidas que recibe están en u y ya se escalan solas."""

    def __init__(self, lado):
        self.L = lado
        self.u = lado / 240.0
        self.S = lado * SS
        self.k = self.u * SS                     # u -> px del lienzo grande
        self.im = Image.new("RGB", (self.S, self.S), NEGRO)
        self.d = ImageDraw.Draw(self.im)
        self.cx = self.cy = self.S / 2

    def f(self, peso, tam):
        return fuente(peso, round(tam * self.k))

    def px(self, v):
        return v * self.k

    # ---- medidas de letra
    @staticmethod
    def cap(f):
        b = f.getbbox("H")
        return b[3] - b[1]

    @staticmethod
    def ancho(texto, f):
        return f.getlength(texto)

    def cuerda(self, y, margen=14):
        """Ancho útil del círculo a la altura y (px del lienzo grande), menos un margen de cada lado."""
        r = self.S / 2
        d = abs(y - r)
        if d >= r:
            return 0
        return max(0.0, 2 * math.sqrt(r * r - d * d) - 2 * self.px(margen))

    def recortar(self, texto, f, maximo):
        if self.ancho(texto, f) <= maximo:
            return texto
        while len(texto) > 1 and self.ancho(texto.rstrip() + "…", f) > maximo:
            texto = texto[:-1]
        return texto.rstrip(" ,.;:-") + "…"

    def partir(self, texto, f, anchos):
        """Parte en renglones; anchos(i) = ancho máximo del renglón i. Regresa la lista de renglones."""
        palabras = str(texto).replace("\n", " \n ").split(" ")
        lineas, linea = [], ""
        for p in palabras:
            if p == "\n":
                if linea:
                    lineas.append(linea)
                linea = ""
                continue
            if not p:
                continue
            prueba = f"{linea} {p}" if linea else p
            if self.ancho(prueba, f) <= anchos(len(lineas)) or not linea:
                linea = prueba
            else:
                lineas.append(linea)
                linea = p
        if linea:
            lineas.append(linea)
        return lineas

    # ---- dibujo
    def texto_centrado(self, texto, f, base, color, x=None):
        x = self.cx if x is None else x
        self.d.text((x, base), texto, font=f, fill=color, anchor="ms")

    def valor_centrado(self, texto, f, base, color):
        """Centrado por la tinta (no por el avance): los números grandes quedan exactos al centro."""
        # «21°»: ni el número solo al centro (todo se veía cargado a la derecha) ni todo junto (el número quedaba a la
        # izquierda): a medio camino, que es como se ve parejo a la vista
        self.d.text((self.x_colgado(texto, f), base), texto, font=f, fill=color, anchor="ls")

    def x_colgado(self, texto, f, cx=None):
        """Dónde empieza un número grande para que se vea al centro. Con «34%» o «24°» todo junto centrado se veía
        cargado a la izquierda (el % pesa mucho) y con el número solo, a la derecha: el número va casi al centro y el
        signo cuelga, como en los relojes (30 % del signo hacia la izquierda)."""
        cx = self.cx if cx is None else cx
        b = f.getbbox(texto, anchor="ls")
        if len(texto) > 1 and texto[-1] in "%°":
            n = f.getbbox(texto[:-1], anchor="ls")
            k = 0.25 if texto[-1] == "°" else 0.35    # a medio camino: con el número exacto al centro se veía a la derecha y todo junto, a la izquierda
            return cx - (n[0] + n[2]) / 2 - k * (b[2] - n[2])
        return cx - (b[0] + b[2]) / 2

    def puntos_pagina(self, n, actual):
        if n <= 1:
            return
        sep, r = self.px(9), self.px(2.3)
        y = self.S - self.px(19)
        x0 = self.cx - (n - 1) * sep / 2
        for i in range(n):
            x = x0 + i * sep
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=LAVANDA if i == actual else LINEA)

    def anillo(self, radio_u_margen, grosor_u, color, desde=0.0, hasta=1.0):
        """Arco desde arriba en el sentido del reloj. desde/hasta en fracción de vuelta."""
        m = self.px(radio_u_margen)
        g = self.px(grosor_u)
        caja = (m, m, self.S - m, self.S - m)
        if hasta - desde >= 0.999:
            self.d.ellipse(caja, outline=color, width=round(g))
            return
        a0, a1 = -90 + 360 * desde, -90 + 360 * hasta
        self.d.arc(caja, a0, a1, fill=color, width=round(g))
        r = self.S / 2 - m - g / 2                       # puntas redondas
        for a in (a0, a1):
            x = self.cx + r * math.cos(math.radians(a))
            y = self.cy + r * math.sin(math.radians(a))
            self.d.ellipse((x - g / 2, y - g / 2, x + g / 2, y + g / 2), fill=color)

    def final(self):
        im = self.im.resize((self.L, self.L), Image.LANCZOS)
        # lo de afuera del círculo, negro puro (la pantalla es redonda; así el JPEG no ensucia la orilla)
        mascara = Image.new("L", (self.S, self.S), 0)
        ImageDraw.Draw(mascara).ellipse((0, 0, self.S - 1, self.S - 1), fill=255)
        mascara = mascara.resize((self.L, self.L), Image.LANCZOS)
        fondo = Image.new("RGB", (self.L, self.L), NEGRO)
        return Image.composite(im, fondo, mascara)


# ------------------------------------------------------------------ íconos (línea, mismo trazo en todos)
def icono(lz, nombre, cx, cy, tam, color=None):
    """Dibuja un ícono de línea centrado en (cx, cy) px del lienzo grande. tam en u (alto de la caja)."""
    color = color or LAVANDA
    d = lz.d
    s = lz.px(tam)
    w = max(2, round(lz.px(1.7) * tam / 20))
    h = s / 2

    def L(*pts):
        d.line([(cx + a * h, cy + b * h) for a, b in pts], fill=color, width=w, joint="curve")
        for a, b in (pts[0], pts[-1]):
            x, y = cx + a * h, cy + b * h
            d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    def C(x, y, r, rel=True, fill=None):
        d.ellipse((cx + (x - r) * h, cy + (y - r) * h, cx + (x + r) * h, cy + (y + r) * h),
                  outline=None if fill else color, width=w, fill=fill)

    def A(x, y, r, a0, a1):
        d.arc((cx + (x - r) * h, cy + (y - r) * h, cx + (x + r) * h, cy + (y + r) * h), a0, a1, fill=color, width=w)

    def R(x0, y0, x1, y1, radio=0.18):
        d.rounded_rectangle((cx + x0 * h, cy + y0 * h, cx + x1 * h, cy + y1 * h), radius=radio * h, outline=color,
                            width=w)

    def nube(dy=0.0, c=color):
        d.ellipse((cx - 0.62 * h, cy + (-0.18 + dy) * h, cx - 0.02 * h, cy + (0.42 + dy) * h), fill=c)
        d.ellipse((cx - 0.30 * h, cy + (-0.50 + dy) * h, cx + 0.38 * h, cy + (0.18 + dy) * h), fill=c)
        d.ellipse((cx + 0.10 * h, cy + (-0.16 + dy) * h, cx + 0.72 * h, cy + (0.42 + dy) * h), fill=c)
        d.rectangle((cx - 0.32 * h, cy + (0.12 + dy) * h, cx + 0.42 * h, cy + (0.42 + dy) * h), fill=c)

    n = nombre
    if n == "reloj":
        C(0, 0, 0.8); L((0, -0.42), (0, 0), (0.3, 0.2))
    elif n == "campana":
        A(0, -0.12, 0.52, 180, 360)
        L((-0.52, -0.12), (-0.52, 0.32), (-0.7, 0.5), (0.7, 0.5), (0.52, 0.32), (0.52, -0.12))
        L((-0.16, 0.72), (0.16, 0.72)); L((0, -0.64), (0, -0.78))
    elif n == "calendario":
        R(-0.75, -0.6, 0.75, 0.75); L((-0.75, -0.2), (0.75, -0.2)); L((-0.38, -0.82), (-0.38, -0.5))
        L((0.38, -0.82), (0.38, -0.5))
    elif n == "check":
        C(0, 0, 0.8); L((-0.36, 0.02), (-0.1, 0.28), (0.4, -0.24))
    elif n == "chat":
        R(-0.8, -0.62, 0.8, 0.42, 0.3); L((-0.38, 0.42), (-0.5, 0.78), (0.0, 0.42))
    elif n == "musica":
        L((-0.25, 0.5), (-0.25, -0.62), (0.62, -0.78), (0.62, 0.36))
        C(-0.5, 0.52, 0.25, fill=color); C(0.37, 0.38, 0.25, fill=color)
    elif n == "dinero":
        C(0, 0, 0.8); L((0.28, -0.3), (0.0, -0.4), (-0.28, -0.26), (-0.22, -0.04), (0.22, 0.06), (0.28, 0.3),
                        (0.0, 0.4), (-0.3, 0.3)); L((0, -0.58), (0, -0.4)); L((0, 0.4), (0, 0.58))
    elif n == "escuela":
        L((-0.9, -0.2), (0, -0.62), (0.9, -0.2), (0, 0.22), (-0.9, -0.2))
        L((-0.5, 0.0), (-0.5, 0.42), (0, 0.66), (0.5, 0.42), (0.5, 0.0)); L((0.9, -0.2), (0.9, 0.4))
    elif n == "correo":
        R(-0.82, -0.56, 0.82, 0.56, 0.12); L((-0.72, -0.44), (0, 0.1), (0.72, -0.44))
    elif n == "paquete":
        L((-0.76, -0.38), (0, -0.76), (0.76, -0.38), (0.76, 0.42), (0, 0.8), (-0.76, 0.42), (-0.76, -0.38))
        L((-0.76, -0.38), (0, 0.0), (0.76, -0.38)); L((0, 0.0), (0, 0.8))
    elif n == "micro":
        R(-0.3, -0.82, 0.3, 0.22, 0.3); A(0, -0.05, 0.56, 0, 180); L((0, 0.52), (0, 0.8))
    elif n == "foco":                       # modo enfoque / estudio: una mira
        C(0, 0, 0.78); C(0, 0, 0.38); C(0, 0, 0.08, fill=color)
    elif n == "grafica":
        L((-0.8, 0.7), (-0.8, -0.75)); L((-0.8, 0.7), (0.8, 0.7)); L((-0.5, 0.3), (-0.1, -0.1), (0.2, 0.15), (0.7, -0.45))
    elif n == "ubicacion":
        A(0, -0.22, 0.52, 150, 390); L((-0.45, 0.04), (0, 0.78), (0.45, 0.04)); C(0, -0.22, 0.17)
    elif n == "alerta":
        L((0, -0.78), (0.82, 0.66), (-0.82, 0.66), (0, -0.78)); L((0, -0.22), (0, 0.18)); C(0, 0.42, 0.05, fill=color)
    elif n == "onix":                       # los dos ojos del Pin
        C(-0.38, 0, 0.24, fill=color); C(0.38, 0, 0.24, fill=color)
    # clima (a color)
    elif n == "sol":
        r1, r2 = 0.62, 0.9
        d.ellipse((cx - 0.4 * h, cy - 0.4 * h, cx + 0.4 * h, cy + 0.4 * h), fill=SOL)
        for k in range(8):
            a = math.radians(k * 45)
            d.line((cx + r1 * h * math.cos(a), cy + r1 * h * math.sin(a), cx + r2 * h * math.cos(a),
                    cy + r2 * h * math.sin(a)), fill=SOL, width=w)
    elif n == "luna":                                     # la media luna pesa abajo a la izquierda: se recorre para
        mx, my = cx + 0.1 * h, cy - 0.1 * h               # que a la vista quede al centro
        d.ellipse((mx - 0.62 * h, my - 0.62 * h, mx + 0.62 * h, my + 0.62 * h), fill=ARENA)
        d.ellipse((mx - 0.3 * h, my - 0.86 * h, mx + 0.86 * h, my + 0.3 * h), fill=NEGRO)
    elif n in ("nube", "lluvia", "tormenta", "nieve", "niebla", "sol_nube"):
        if n == "sol_nube":
            d.ellipse((cx - 0.05 * h, cy - 0.85 * h, cx + 0.75 * h, cy - 0.05 * h), fill=SOL)
        nube(-0.12 if n != "nube" else 0.05, NUBE)
        if n == "lluvia":
            for x in (-0.36, 0.0, 0.36):
                d.line((cx + x * h, cy + 0.48 * h, cx + (x - 0.1) * h, cy + 0.78 * h), fill=(98, 194, 255), width=w)
        elif n == "tormenta":
            d.polygon([(cx + 0.08 * h, cy + 0.36 * h), (cx - 0.2 * h, cy + 0.66 * h), (cx + 0.02 * h, cy + 0.66 * h),
                       (cx - 0.1 * h, cy + 0.95 * h), (cx + 0.26 * h, cy + 0.55 * h), (cx + 0.04 * h, cy + 0.55 * h)],
                      fill=SOL)
        elif n == "nieve":
            for x in (-0.32, 0.0, 0.32):
                d.ellipse((cx + (x - 0.06) * h, cy + 0.6 * h, cx + (x + 0.06) * h, cy + 0.72 * h), fill=TINTA)
        elif n == "niebla":
            for i, y in enumerate((0.52, 0.72)):
                d.line((cx - (0.6 - i * 0.15) * h, cy + y * h, cx + (0.6 - i * 0.15) * h, cy + y * h), fill=NUBE, width=w)
    else:
        C(0, 0, 0.3, fill=color)


def icono_clima(codigo, es_noche=False):
    c = int(codigo or 0)
    if c in (0, 1):
        return "luna" if es_noche else "sol"
    if c == 2:
        return "nube" if es_noche else "sol_nube"
    if c == 3:
        return "nube"
    if c in (45, 48):
        return "niebla"
    if c in (71, 73, 75, 77, 85, 86):
        return "nieve"
    if c >= 95:
        return "tormenta"
    if c >= 51:
        return "lluvia"
    return "nube"


# ------------------------------------------------------------------ armar un bloque centrado
class Bloque:
    """Elementos uno abajo de otro. Cada uno: ("texto", renglones, fuente, color, interlineado) o
    ("icono", nombre, tam_u, color) o ("raya",) o ("valor", texto, fuente, color) o ("espacio", u)."""

    def __init__(self, lz):
        self.lz = lz
        self.cosas = []

    def add(self, *cosa, antes=0):
        self.cosas.append((antes, cosa))

    def _alto(self, cosa):
        lz = self.lz
        t = cosa[0]
        if t == "texto":
            _, lineas, f, _, inter = cosa
            return lz.cap(f) + (len(lineas) - 1) * f.size * inter
        if t == "valor":
            b = cosa[2].getbbox(cosa[1], anchor="ls")
            return -b[1]                                          # de la parte de arriba de la tinta a la base
        if t == "icono":
            return lz.px(cosa[2])
        if t == "raya":
            return lz.px(1)
        if t == "espacio":
            return lz.px(cosa[1])
        return 0

    def alto(self):
        return sum(self.lz.px(a) + self._alto(c) for a, c in self.cosas)

    def posiciones(self, centro=None, ancla=None):
        """[(y_arriba, cosa)] con el bloque centrado de arriba a abajo en el círculo. Con ancla (el índice de una
        cosa, casi siempre el número grande), esa cosa queda justo al centro y lo demás se acomoda arriba y abajo:
        así el dato principal cae en medio del círculo aunque arriba lleve ícono y título y abajo nada."""
        lz = self.lz
        y = (lz.cy if centro is None else centro) - self.alto() / 2
        if ancla is not None:
            antes = sum(lz.px(a) + self._alto(c) for a, c in self.cosas[:ancla]) + lz.px(self.cosas[ancla][0])
            y = (lz.cy if centro is None else centro) - self._alto(self.cosas[ancla][1]) / 2 - antes
        salida = []
        for a, c in self.cosas:
            y += lz.px(a)
            salida.append((y, c))
            y += self._alto(c)
        return salida

    def dibujar(self, centro=None, ancla=None):
        lz = self.lz
        for y, c in self.posiciones(centro, ancla):
            t = c[0]
            if t == "texto":
                _, lineas, f, color, inter = c
                base = y + lz.cap(f)
                for i, ln in enumerate(lineas):
                    lz.texto_centrado(ln, f, base + i * f.size * inter, color)
            elif t == "valor":
                b = c[2].getbbox(c[1], anchor="ls")
                lz.valor_centrado(c[1], c[2], y - b[1], c[3])
            elif t == "icono":
                icono(lz, c[1], lz.cx, y + lz.px(c[2]) / 2, c[2], c[3] if len(c) > 3 else LAVANDA)
            elif t == "raya":
                m = lz.px(11)
                lz.d.line((lz.cx - m, y, lz.cx + m, y), fill=RAYA, width=max(1, round(lz.px(1))))

    def renglones_que_caben(self, texto, f, inter, idx_y=None, max_lineas=6):
        """Parte un texto con el ancho del círculo a la altura de cada renglón. Hace dos pasadas: primero calcula
        dónde queda el bloque y luego parte con la cuerda real de cada renglón."""
        lz = self.lz
        return lz.partir(texto, f, lambda i: lz.cuerda(lz.cy) * 0.86)[:max_lineas]


def _ajustar_parrafo(lz, bloque, idx, texto, f, inter, max_lineas, margen=16):
    """Re-parte el párrafo idx del bloque con la cuerda real de cada renglón (2 pasadas, hasta que no cambie)."""
    for _ in range(3):
        y0 = None
        for k, (y, c) in enumerate(bloque.posiciones()):
            if k == idx:
                y0 = y
        cap = lz.cap(f)

        def ancho(i):
            arriba = y0 + i * f.size * inter
            abajo = arriba + cap + f.size * 0.22
            return min(lz.cuerda(arriba, margen), lz.cuerda(abajo, margen), lz.px(200))
        lineas = lz.partir(texto, f, ancho)
        if len(lineas) > max_lineas:
            lineas = lineas[:max_lineas]
            lineas[-1] = lz.recortar(lineas[-1] + " …", f, ancho(max_lineas - 1))
        a, c = bloque.cosas[idx]
        nuevo = (a, ("texto", lineas, f, c[3], inter))
        if bloque.cosas[idx] == nuevo:
            break
        bloque.cosas[idx] = nuevo
    return bloque.cosas[idx][1][1]


def _cabe(lz, bloque, margen=10):
    """True si todo el bloque queda adentro del círculo (con margen) y no choca con los puntos de página."""
    for y, c in bloque.posiciones():
        if c[0] != "texto":
            continue
        _, lineas, f, _, inter = c
        for i, ln in enumerate(lineas):
            arriba = y + i * f.size * inter
            abajo = arriba + lz.cap(f) + f.size * 0.22
            w = lz.ancho(ln, f)
            if w > min(lz.cuerda(arriba, margen), lz.cuerda(abajo, margen)) + 1:
                return False
    p = bloque.posiciones()
    return bool(p) and p[0][0] > lz.px(30) and (p[-1][0] + bloque._alto(p[-1][1])) < lz.S - lz.px(32)


# ------------------------------------------------------------------ pantallas








def _ojitos(lz, cy, tam=9, color=None):
    """La marca: dos ojos, como el ícono de la app. tam = diámetro de cada ojo en u."""
    r = lz.px(tam) / 2
    sep = lz.px(tam * 1.55)
    for k in (-1, 1):
        x = lz.cx + k * sep / 2
        lz.d.ellipse((x - r, cy - r, x + r, cy + r), fill=color or TINTA)


def _etiqueta(lz, texto_, y_base, color=None, tam=13, peso="medium"):
    """Lo que dice qué es (arriba del número): chiquita, gris, nunca en mayúsculas."""
    f = lz.f(peso, tam)
    lz.texto_centrado(lz.recortar(texto_, f, lz.cuerda(y_base - lz.cap(f), 26)), f, y_base, color or TENUE)
    return f


def _grande(lz, valor, ancho_max_u=176, tams=(64, 56, 48, 40, 34, 28), peso="display"):
    for tam in tams:
        f = lz.f(peso, tam)
        if lz.ancho(str(valor), f) <= lz.px(ancho_max_u):
            return f
    return f


def _pildora(lz, texto_, y_centro, color, fondo):
    """Un dato chiquito en cápsula (el cambio del dólar, «En pausa»)."""
    f = lz.f("semibold", 12.5)
    w = lz.ancho(texto_, f) + lz.px(16)
    h = lz.px(22)
    lz.d.rounded_rectangle((lz.cx - w / 2, y_centro - h / 2, lz.cx + w / 2, y_centro + h / 2), radius=h / 2, fill=fondo)
    lz.d.text((lz.cx, y_centro), texto_, font=f, fill=color, anchor="mm")


def _mezcla(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _arco_degradado(lz, margen_u, grosor_u, a0, a1, c0, c1, pasos=48):
    """Un arco (en grados de PIL: 0 = a las 3, crece hacia abajo) que pasa de un color a otro, con puntas redondas."""
    m, g = lz.px(margen_u), lz.px(grosor_u)
    caja = (m, m, lz.S - m, lz.S - m)
    r = lz.S / 2 - m - g / 2
    for i in range(pasos):
        t0, t1 = i / pasos, (i + 1) / pasos
        lz.d.arc(caja, a0 + (a1 - a0) * t0, a0 + (a1 - a0) * t1 + 0.6, fill=_mezcla(c0, c1, (t0 + t1) / 2), width=round(g))
    for a, c in ((a0, c0), (a1, c1)):
        x, y = lz.cx + r * math.cos(math.radians(a)), lz.cy + r * math.sin(math.radians(a))
        lz.d.ellipse((x - g / 2, y - g / 2, x + g / 2, y + g / 2), fill=c)
    return r


def _marcas_reloj(lz, margen_u=7, color_hora=None, color_min=None, solo_horas=False):
    """Las 60 rayitas del borde, como un reloj: las de las horas más largas y claras (solo_horas: nada más esas 12,
    más limpio)."""
    R = lz.S / 2 - lz.px(margen_u)
    for k in range(0, 60, 5 if solo_horas else 1):
        a = math.radians(k * 6 - 90)
        larga = k % 5 == 0
        l = lz.px(9 if larga else 4.5)
        w = max(1, round(lz.px(2.2 if larga else 1.3)))
        x0, y0 = lz.cx + R * math.cos(a), lz.cy + R * math.sin(a)
        x1, y1 = lz.cx + (R - l) * math.cos(a), lz.cy + (R - l) * math.sin(a)
        lz.d.line((x0, y0, x1, y1), fill=(color_hora or (92, 92, 100)) if larga else (color_min or (52, 52, 58)), width=w)


def texto(lado, titulo="", cuerpo="", icono_=None):
    """Lo que contesta Ónix (o cualquier texto). Si es de Ónix, arriba van sus ojos en vez de su nombre. Si no cabe
    en una pantalla, se va en varias (la corona las pasa)."""
    de_onix = (titulo or "").strip().lower() in ("ónix", "onix", "")
    paginas = []
    for tam in (18, 17, 16, 15):
        lz = Lienzo(lado)
        ft, fc = lz.f("semibold", 15), lz.f("regular", tam)
        inter = 1.32
        b = Bloque(lz)
        if icono_ and not de_onix:
            b.add("icono", icono_, 18)
        if titulo and not de_onix:
            b.add("texto", [lz.recortar(titulo, ft, lz.cuerda(lz.cy) * 0.8)], ft, TENUE, 1.3, antes=10 if icono_ else 0)
        elif titulo or not icono_:
            b.add("espacio", 8)
        b.add("texto", [], fc, TINTA, inter, antes=14)
        idx = len(b.cosas) - 1
        _ajustar_parrafo(lz, b, idx, cuerpo, fc, inter, max_lineas=60, margen=18)
        if _cabe(lz, b):
            pos = b.posiciones()
            if de_onix:
                _ojitos(lz, pos[0][0] + lz.px(4))
            b.dibujar()
            return [lz.final()]
    tam = 16
    lz0 = Lienzo(lado)
    fc0 = lz0.f("regular", tam)
    todas = lz0.partir(cuerpo, fc0, lambda i: lz0.cuerda(lz0.cy) * 0.74)
    i, pag = 0, 0
    while i < len(todas) and pag < 6:
        lz = Lienzo(lado)
        ft, fc = lz.f("semibold", 15), lz.f("regular", tam)
        b = Bloque(lz)
        primera = pag == 0
        if primera and icono_ and not de_onix:
            b.add("icono", icono_, 18)
        if primera and titulo and not de_onix:
            b.add("texto", [lz.recortar(titulo, ft, lz.cuerda(lz.cy) * 0.8)], ft, TENUE, 1.3, antes=10 if icono_ else 0)
        elif primera:
            b.add("espacio", 8)
        n = 4 if primera else 6
        b.add("texto", todas[i:i + n], fc, TINTA, 1.32, antes=14 if primera else 0)
        while n > 1 and not _cabe(lz, b):
            n -= 1
            b.cosas[-1] = (b.cosas[-1][0], ("texto", todas[i:i + n], fc, TINTA, 1.32))
        paginas.append((lz, b, primera))
        i += n
        pag += 1
    salida = []
    for k, (lz, b, primera) in enumerate(paginas):
        centro = lz.cy - lz.px(4) if len(paginas) > 1 else None
        if primera and de_onix:
            _ojitos(lz, b.posiciones(centro)[0][0] + lz.px(4))
        b.dibujar(centro)
        lz.puntos_pagina(len(paginas), k)
        salida.append(lz.final())
    return salida


def lista(lado, titulo="", items=(), icono_=None):
    """Renglones centrados: el título chiquito y gris arriba, cada renglón en blanco con su detalle gris abajo y una
    raya finita entre uno y otro. items: "texto" o ("texto", "detalle")."""
    items = [(x, "") if isinstance(x, str) else (str(x[0]), str(x[1] or "")) for x in items][:24]
    con_detalle = any(det for _, det in items)
    por_pag = 3 if con_detalle else 4
    n_pag = max(1, math.ceil(len(items) / por_pag))
    base, extra = divmod(len(items), n_pag)
    grupos, i = [], 0
    for k in range(n_pag):
        n = base + (1 if k < extra else 0)
        grupos.append(items[i:i + n])
        i += n
    salida = []
    for k, grupo in enumerate(grupos):
        lz = Lienzo(lado)
        ft, fi, fd = lz.f("medium", 13), lz.f("medium", 16.5), lz.f("regular", 13)
        b = Bloque(lz)
        if titulo:
            t = titulo if len(grupos) == 1 else f"{titulo}  {k + 1}/{len(grupos)}"
            b.add("texto", [t], ft, TENUE, 1.3)
        for j, (t, det) in enumerate(grupo):
            if j:
                b.add("raya", antes=10)
            b.add("texto", [t], fi, TINTA, 1.3, antes=10 if j else (14 if titulo else 0))
            if det:
                b.add("texto", [det], fd, TENUE, 1.3, antes=5)
        centro = lz.cy - (lz.px(4) if len(grupos) > 1 else 0)
        for _ in range(2):
            for idx, (y, c) in enumerate(b.posiciones(centro)):
                if c[0] != "texto":
                    continue
                f = c[2]
                abajo = y + lz.cap(f) + f.size * 0.22
                ancho = min(lz.cuerda(y, 18), lz.cuerda(abajo, 18))
                original = c[1][0].rstrip("…")
                b.cosas[idx] = (b.cosas[idx][0], ("texto", [lz.recortar(original, f, ancho)], f, c[3], c[4]))
        b.dibujar(centro)
        lz.puntos_pagina(len(grupos), k)
        salida.append(lz.final())
    return salida


def dato(lado, titulo="", valor="", etiqueta="", icono_=None):
    """Un dato grande: arriba qué es, al centro el valor con la letra fina, abajo el contexto. Si el contexto es un
    cambio («+0.4 %», «-1.2 %»), va en cápsula verde o roja."""
    lz = Lienzo(lado)
    valor = str(valor)
    fv = _grande(lz, valor, 172, (60, 54, 48, 42, 36, 30))
    b = Bloque(lz)
    if icono_:
        b.add("icono", icono_, 18)
    if titulo:
        fl = lz.f("medium", 14)
        b.add("texto", [lz.recortar(titulo, fl, lz.cuerda(lz.cy) * 0.78)], fl, TENUE, 1.3, antes=10 if icono_ else 0)
    b.add("valor", valor, fv, TINTA, antes=14 if (titulo or icono_) else 0)
    cambio = re.match(r"^\s*([+\-−])\s*\d", etiqueta or "")
    if etiqueta and not cambio:
        fe = lz.f("regular", 14)
        b.add("texto", [lz.recortar(etiqueta, fe, lz.cuerda(lz.cy + lz.px(50), 18))], fe, TENUE, 1.3, antes=14)
    elif cambio:
        b.add("espacio", 22, antes=14)
    iv = next(i for i, (_, c) in enumerate(b.cosas) if c[0] == "valor")
    pos = b.posiciones(ancla=iv)
    b.dibujar(ancla=iv)
    if cambio:
        sube = cambio.group(1) == "+"
        _pildora(lz, etiqueta.strip(), pos[-1][0] + lz.px(11), VERDE if sube else ROJO,
                 (22, 52, 38) if sube else (64, 26, 30))
    return [lz.final()]


def progreso(lado, titulo="", pct=0, etiqueta="", pct2=None, titulo2="", pct3=None, titulo3=""):
    """Anillos como los de Actividad: el de afuera es el dato principal (la sesión de Claude) y, si hay, uno de
    adentro para el segundo (la semana). Al centro el porcentaje grande."""
    def num(v):
        m = re.search(r"-?\d+(?:[.,]\d+)?", str(v or 0))
        return max(0.0, min(100.0, float(m.group(0).replace(",", ".")) if m else 0.0))
    pct = num(pct)
    lz = Lienzo(lado)

    def color(p, base):
        return ROJO if p >= 90 else SOL if p >= 75 else base
    G = 11 if pct3 is not None else 13 if pct2 is not None else 11
    lz.anillo(10, G, (34, 30, 48))
    if pct > 0:
        c = color(pct, LAVANDA)
        _anillo_suave(lz, 10, G, _mezcla(c, (110, 90, 210), 0.45) if c == LAVANDA else c, c, pct / 100)
    if pct2 is not None:
        p2 = num(pct2)
        lz.anillo(10 + G + 4, G, (22, 36, 44))
        if p2 > 0:
            c2 = color(p2, (118, 214, 232))
            _anillo_suave(lz, 10 + G + 4, G, _mezcla(c2, (40, 140, 190), 0.5) if c2 == (118, 214, 232) else c2, c2, p2 / 100)
    if pct3 is not None:                               # el tercero, adentro: el límite de la semana por modelo
        p3 = num(pct3)
        lz.anillo(10 + 2 * (G + 4), G, (22, 42, 30))
        if p3 > 0:
            c3 = color(p3, (134, 226, 150))
            _anillo_suave(lz, 10 + 2 * (G + 4), G, _mezcla(c3, (40, 150, 80), 0.5) if c3 == (134, 226, 150) else c3, c3, p3 / 100)
    b = Bloque(lz)
    fl = lz.f("medium", 12.5)
    if titulo:
        b.add("texto", [lz.recortar(titulo, fl, lz.px(88 if pct3 is not None else 104 if pct2 is not None else 120))], fl, TENUE, 1.3)
    b.add("valor", f"{pct:.0f}%", lz.f("display", 36 if pct3 is not None else 44 if pct2 is not None else 52), TINTA,
          antes=8 if titulo else 0)
    if pct2 is not None:
        fe = lz.f("medium", 12 if pct3 is not None else 12.5)
        b.add("texto", [f"{titulo2 or 'Semana'} {num(pct2):.0f}%"], fe, (118, 214, 232), 1.3, antes=8)
        if pct3 is not None:
            b.add("texto", [lz.recortar(f"{titulo3 or 'Modelo'} {num(pct3):.0f}%", fe, lz.px(96))], fe, (134, 226, 150), 1.3, antes=5)
    elif etiqueta:
        fe = lz.f("regular", 12.5)
        b.add("texto", [lz.recortar(etiqueta, fe, lz.px(118))], fe, LAVANDA, 1.3, antes=10)
    b.dibujar(ancla=next(i for i, (_, c) in enumerate(b.cosas) if c[0] == "valor"))
    return [lz.final()]


def _anillo_suave(lz, margen_u, grosor_u, c0, c1, fraccion):
    """El avance de un anillo desde arriba, que se aclara hacia la punta (como los de Actividad)."""
    _arco_degradado(lz, margen_u, grosor_u, -90, -90 + 360 * max(0.01, fraccion), c0, c1, pasos=max(8, int(72 * fraccion)))


def clima(lado, ciudad="", temp=0, codigo=0, maxi=None, mini=None, lluvia=None, descripcion="", noche=None,
          lluvia_txt=None):
    """El clima como en el reloj: el ícono arriba, la temperatura grande justo al centro, cómo está abajo y, por la
    orilla de abajo, un arco de la mínima a la máxima del día (de azul a naranja) con un punto donde va ahorita.
    La ciudad sale al darle clic (era lo que empujaba todo hacia arriba)."""
    lz = Lienzo(lado)
    if noche is None:
        noche = not 7 <= datetime.now().hour < 19
    fv = lz.f("display", 60)
    t = f"{round(temp)}°"
    # «24°» completo centrado por lo que se ve (con el número solo al centro, el ° lo cargaba a la derecha)
    alto_n = -fv.getbbox(t[:-1], anchor="ls")[1]
    base = lz.cy + alto_n / 2 + lz.px(4)
    lz.d.text((lz.x_colgado(t, fv), base), t, font=fv, fill=TINTA, anchor="ls")   # el número al centro, el ° cuelga
    nombre_ic = icono_clima(codigo, noche)
    color_ic = {"sol": (255, 194, 74), "luna": (238, 234, 214), "lluvia": (214, 216, 226), "tormenta": (255, 194, 74),
                "nieve": (220, 236, 255), "sol_nube": (255, 214, 130)}.get(nombre_ic, (214, 216, 226))
    y_ic = base - alto_n - lz.px(24)
    icono(lz, nombre_ic, lz.cx, y_ic, 24, color_ic)
    if ciudad:                                        # arriba: dónde (antes se veía vacío)
        fc = lz.f("medium", 12.5)
        yc = y_ic - lz.px(12 + 10)
        lz.texto_centrado(lz.recortar(ciudad, fc, lz.cuerda(yc - lz.cap(fc), 34)), fc, yc, TENUE)
    y = base + lz.px(22)
    if descripcion:
        fd = lz.f("medium", 14)
        d = descripcion[0].upper() + descripcion[1:]
        lz.texto_centrado(lz.recortar(d, fd, lz.cuerda(y, 40)), fd, y + lz.cap(fd), TINTA)
        y += lz.cap(fd) + lz.px(8)
    # la lluvia dice cuándo («Lluvia desde las 4 pm»); el porcentaje pelón del día solo si no llegó la frase
    frase = lluvia_txt if lluvia_txt is not None else (f"Lluvia hoy {round(lluvia)}%" if lluvia is not None and lluvia >= 30 else "")
    if frase:
        fl = lz.f("medium", 12.5)
        lz.texto_centrado(lz.recortar(frase, fl, lz.cuerda(y + lz.cap(fl), 34)), fl, y + lz.cap(fl), (126, 178, 255))
    if maxi is not None and mini is not None and maxi > mini:
        frio, calor = (90, 160, 255), (255, 170, 80)
        a0, a1 = 145, 35                       # el arco de abajo, de izquierda a derecha (pasando por las 6)
        m, g = lz.px(9), lz.px(6)
        caja = (m, m, lz.S - m, lz.S - m)
        r = lz.S / 2 - m - g / 2
        pasos = 48
        for i in range(pasos):
            t0, t1 = i / pasos, (i + 1) / pasos
            ang0, ang1 = a0 - (a0 - a1) * t0, a0 - (a0 - a1) * t1
            lz.d.arc(caja, ang1 - 0.6, ang0, fill=_mezcla(frio, calor, (t0 + t1) / 2), width=round(g))
        for a, c in ((a0, frio), (a1, calor)):
            x, yy = lz.cx + r * math.cos(math.radians(a)), lz.cy + r * math.sin(math.radians(a))
            lz.d.ellipse((x - g / 2, yy - g / 2, x + g / 2, yy + g / 2), fill=c)
        f = max(0.0, min(1.0, (temp - mini) / (maxi - mini)))
        a = math.radians(a0 - (a0 - a1) * f)
        x, yy = lz.cx + r * math.cos(a), lz.cy + r * math.sin(a)
        for rr, c in ((g * 0.95, NEGRO), (g * 0.62, TINTA)):
            lz.d.ellipse((x - rr, yy - rr, x + rr, yy + rr), fill=c)
        fm = lz.f("medium", 12)
        for v, a in ((mini, a0 + 12), (maxi, a1 - 12)):   # la mínima y la máxima, por dentro, en la punta de cada lado
            ar = math.radians(a)
            rt = r - lz.px(15)
            lz.d.text((lz.cx + rt * math.cos(ar), lz.cy + rt * math.sin(ar)), f"{round(v)}°", font=fm, fill=TENUE, anchor="mm")
    return [lz.final()]

def hora(lado, cuando=None):
    cuando = cuando or datetime.now()
    lz = Lienzo(lado)
    _marcas_reloj(lz)
    b = Bloque(lz)
    fd = lz.f("medium", 14)
    b.add("texto", [f"{DIAS[cuando.weekday()].capitalize()} {cuando.day}"], fd, TENUE, 1.3)
    b.add("valor", cuando.strftime("%I:%M").lstrip("0"), lz.f("display", 64), TINTA, antes=14)
    b.add("texto", ["a.m." if cuando.hour < 12 else "p.m."], lz.f("medium", 14), LAVANDA, 1.3, antes=12)
    b.dibujar(ancla=next(i for i, (_, c) in enumerate(b.cosas) if c[0] == "valor"))
    return [lz.final()]


def musica(lado, nombre="", artistas="", sonando=True, portada=None):
    """La portada grande y redonda con su color de fondo (como Ahora suena), el nombre y quién canta."""
    lz = Lienzo(lado)
    diam = 92
    fondo_color = None
    im_portada = None
    if portada is not None:
        try:
            from PIL import ImageOps, ImageFilter, ImageStat
            im_portada = portada if isinstance(portada, Image.Image) else Image.open(portada)
            im_portada = im_portada.convert("RGB")
            prom = ImageStat.Stat(im_portada.resize((16, 16))).mean
            fondo_color = tuple(int(c) for c in prom)
            # el resplandor: un círculo del color de la portada, borroso y oscuro, centrado (parejo de los dos lados)
            luz = Image.new("RGB", (lz.S, lz.S), NEGRO)
            rr = lz.S * 0.34
            ImageDraw.Draw(luz).ellipse((lz.cx - rr, lz.cy - rr - lz.px(18), lz.cx + rr, lz.cy + rr - lz.px(18)),
                                         fill=tuple(int(c * 0.45) for c in prom))
            luz = luz.filter(ImageFilter.GaussianBlur(lz.S / 10))
            lz.im.paste(luz, (0, 0))
        except Exception:
            im_portada = None
    b = Bloque(lz)
    b.add("espacio", diam)
    fn, fa = lz.f("semibold", 17), lz.f("regular", 14)
    b.add("texto", [nombre], fn, TINTA, 1.3, antes=14)
    _ajustar_parrafo(lz, b, 1, nombre, fn, 1.3, max_lineas=2, margen=22)
    if artistas:
        b.add("texto", [lz.recortar(artistas, fa, lz.cuerda(lz.cy + lz.px(60), 24))], fa, (196, 196, 204) if im_portada else TENUE, 1.3, antes=6)
    if not sonando:
        b.add("espacio", 20, antes=10)
    pos = b.posiciones()
    y_arriba = pos[0][0]
    r = lz.px(diam) / 2
    caja = (int(lz.cx - r), int(y_arriba), int(lz.cx + r), int(y_arriba + 2 * r))
    if im_portada is not None:
        from PIL import ImageOps
        im = ImageOps.fit(im_portada, (caja[2] - caja[0], caja[3] - caja[1]))
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, im.size[0] - 1, im.size[1] - 1), radius=im.size[0] * 0.14, fill=255)
        lz.im.paste(im, caja[:2], m)
    else:
        lz.d.rounded_rectangle(caja, radius=(caja[2] - caja[0]) * 0.14, fill=(30, 27, 40))
        icono(lz, "musica", lz.cx, y_arriba + r, 36, LAVANDA)
    b.dibujar()
    if not sonando:
        _pildora(lz, "En pausa", pos[-1][0] + lz.px(10), TINTA, (44, 44, 52))
    return [lz.final()]


def notificacion(lado, app="", titulo="", cuerpo=""):
    """Como las del reloj: de qué app (con su puntito), quién o qué en blanco, y el mensaje en gris."""
    lz = Lienzo(lado)
    b = Bloque(lz)
    fa, ft, fc = lz.f("semibold", 12.5), lz.f("semibold", 17), lz.f("regular", 15)
    if app:
        b.add("espacio", lz.cap(fa) / lz.k)            # el nombre de la app se dibuja aparte, junto con su punto
    if titulo:
        b.add("texto", [titulo], ft, TINTA, 1.3, antes=10 if app else 0)
        _ajustar_parrafo(lz, b, len(b.cosas) - 1, titulo, ft, 1.3, max_lineas=2)
    if cuerpo:
        b.add("texto", [cuerpo], fc, (196, 196, 204), 1.34, antes=8)
        _ajustar_parrafo(lz, b, len(b.cosas) - 1, cuerpo, fc, 1.34, max_lineas=4)
        while not _cabe(lz, b) and len(b.cosas[-1][1][1]) > 1:
            lineas = b.cosas[-1][1][1][:-1]
            lineas[-1] = lz.recortar(lineas[-1] + " …", fc, lz.cuerda(lz.cy, 22))
            b.cosas[-1] = (b.cosas[-1][0], ("texto", lineas, fc, (196, 196, 204), 1.34))
    pos = b.posiciones()
    b.dibujar()
    if app:                                            # el puntito de color y el nombre, centrados como un solo bloque
        f = fa
        nombre_app = lz.recortar(app, fa, lz.px(110))
        w = lz.ancho(nombre_app, f)
        rr, sep = lz.px(3.5), lz.px(6)
        x0 = lz.cx - (2 * rr + sep + w) / 2
        y = pos[0][0] + lz.cap(f) / 2
        lz.d.text((x0 + 2 * rr + sep, pos[0][0] + lz.cap(f)), nombre_app, font=f, fill=TENUE, anchor="ls")
        x = x0 + rr
        colores = {"whatsapp": (80, 210, 120), "gmail": (240, 100, 90), "correo": (240, 100, 90),
                   "canvas": (240, 90, 80), "spotify": (80, 210, 120)}
        c = next((v for k, v in colores.items() if k in app.lower()), LAVANDA)
        lz.d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=c)
    return [lz.final()]


def cuenta_fondo(lado, arriba="Timer", abajo=""):
    """El fondo de un timer o del modo enfoque: la pista del anillo (el Pin pinta encima el avance y los números)."""
    lz = Lienzo(lado)
    m = metricas_cuenta(lado)
    lz.anillo(ANILLO_MARGEN, ANILLO_GROSOR, (34, 30, 48))
    fa, fb = lz.f("medium", 13.5), lz.f("medium", 13.5)
    alto = m["alto"] * SS
    base_num = m["base"] * SS
    if arriba:
        lz.texto_centrado(lz.recortar(arriba, fa, lz.px(118)), fa, base_num - alto - lz.px(16), TENUE)
    if abajo:
        lz.texto_centrado(lz.recortar(abajo, fb, lz.px(128)), fb, base_num + lz.px(18) + lz.cap(fb), LAVANDA)
    return [lz.final()]


def hora_fondo(lado, fecha="", ampm=""):
    """La carátula de la hora, como un reloj: los números al centro (los pone el Pin, cambian cada minuto), arriba el
    día de la semana en tu color y abajo la fecha; lo mismo de aire arriba que abajo para que se vea centrado. Por la
    orilla, solo las 12 marcas (con las 60 se veía saturado)."""
    lz = Lienzo(lado)
    _marcas_reloj(lz, solo_horas=True, color_hora=(64, 64, 72))
    m = metricas_cuenta(lado)
    alto, base_num = m["alto"] * SS, m["base"] * SS
    if fecha:
        f2 = fecha[:1].upper() + fecha[1:]
        partes = f2.split(" ", 1)                     # «Sábado» | «24 de octubre»
        dia, resto = partes[0], (partes[1] if len(partes) > 1 else "")
        fa = lz.f("semibold", 15)
        lz.texto_centrado(dia, fa, base_num - alto - lz.px(22), LAVANDA)
        if resto:
            fb = lz.f("medium", 14)
            lz.texto_centrado(lz.recortar(resto, fb, lz.cuerda(base_num, 40)), fb, base_num + lz.px(22) + lz.cap(fb), TENUE)
    elif ampm:
        fa = lz.f("medium", 15)
        a = {"am": "a.m.", "pm": "p.m."}.get(ampm.replace(".", "").strip().lower(), ampm)
        lz.texto_centrado(a, fa, base_num + lz.px(20) + lz.cap(fa), LAVANDA)
    return [lz.final()]

def grabacion_fondo(lado, nombre=""):
    """Una grabación en curso: un anillo rojo tenue alrededor, «Grabando» con su punto y abajo qué es. El Pin pone
    encima el tiempo que lleva."""
    lz = Lienzo(lado)
    lz.anillo(ANILLO_MARGEN, 3, (70, 26, 30))
    m = metricas_cuenta(lado)
    fa, fn, fh = lz.f("semibold", 14), lz.f("medium", 13.5), lz.f("regular", 12)
    alto, base_num = m["alto"] * SS, m["base"] * SS
    y = base_num - alto - lz.px(18)
    etiqueta = "Grabando"
    w = lz.ancho(etiqueta, fa)
    r = lz.px(4.5)
    sep = lz.px(8)
    x0 = lz.cx - (w + 2 * r + sep) / 2
    cy = y - lz.cap(fa) / 2
    lz.d.ellipse((x0, cy - r, x0 + 2 * r, cy + r), fill=ROJO)
    lz.texto_centrado(etiqueta, fa, y, TINTA, x=x0 + 2 * r + sep + w / 2)
    y2 = base_num + lz.px(20) + lz.cap(fn)
    if nombre:
        lz.texto_centrado(lz.recortar(nombre, fn, lz.px(136)), fn, y2, LAVANDA)
        y2 += fn.size * 1.45
    lz.texto_centrado("Mantén para parar", fh, y2, TENUE)
    return [lz.final()]


def metricas_cuenta(lado):
    """Dónde van los números y el anillo de la cuenta, para que el fondo y el Pin coincidan al pixel."""
    u = lado / 240.0
    # la misma letra y la misma cuenta que herramientas/digitos_pin.py (con la que el Pin dibuja los números)
    f = fuente("display_regular", round(CUENTA_TAM * u))
    alto = -min(f.getbbox(c, anchor="ls")[1] for c in "0123456789")
    base = round(lado / 2 + alto / 2)
    return {"base": base, "alto": alto, "margen": round(ANILLO_MARGEN * u), "grosor": round(ANILLO_GROSOR * u)}



def despertador_fondo(lado, texto="Alarma"):
    """El fondo del despertador: arriba qué es, abajo cómo pararla. El Pin pone encima la hora y el anillo que late."""
    lz = Lienzo(lado)
    m = metricas_cuenta(lado)
    fa, fh = lz.f("medium", 14), lz.f("regular", 11.5)
    alto = m["alto"] * SS
    base_num = m["base"] * SS
    icono(lz, "campana", lz.cx, base_num - alto - lz.px(48), 16, LAVANDA)
    lz.texto_centrado(lz.recortar(texto or "Alarma", fa, lz.px(124)), fa, base_num - alto - lz.px(17), TINTA)
    y = base_num + lz.px(22) + lz.cap(fh)
    lz.texto_centrado("Toca para posponer", fh, y, TENUE)
    lz.texto_centrado("Mantén para apagar", fh, y + fh.size * 1.35, TENUE)
    return [lz.final()]


VERDE = (126, 214, 164)


def tabla(lado, titulo="", filas=(), icono_=None, por_pag=3):
    """Renglones de dos o tres columnas (monedas, acciones): a la izquierda qué es, a la derecha cuánto, y si hay,
    cuánto cambió (verde si sube, rojo si baja). filas: (nombre, valor) o (nombre, valor, cambio_en_%)."""
    filas = [tuple(x) + (None,) * (3 - len(x)) for x in filas][:20]
    n_pag = max(1, math.ceil(len(filas) / por_pag))
    base_n, extra = divmod(len(filas), n_pag)         # parejas: 5 van 3 y 2, no 3 y 2 ni 4 y 1
    grupos, i = [], 0
    for k in range(n_pag):
        n = base_n + (1 if k < extra else 0)
        grupos.append(filas[i:i + n])
        i += n
    salida = []
    for k, grupo in enumerate(grupos):
        lz = Lienzo(lado)
        ft, fn, fv, fc = lz.f("medium", 13), lz.f("medium", 15), lz.f("regular", 15.5), lz.f("semibold", 12)
        alto_fila = lz.px(30)
        arriba = (lz.px(20) + lz.px(10) if icono_ else 0) + (lz.cap(ft) + lz.px(14) if titulo else 0)
        total = arriba + alto_fila * max(1, len(grupo))
        y = lz.cy - total / 2 - (lz.px(6) if len(grupos) > 1 else 0)
        if icono_:
            icono(lz, icono_, lz.cx, y + lz.px(10), 18)
            y += lz.px(30)
        if titulo:
            y += lz.cap(ft)
            lz.texto_centrado(lz.recortar(titulo, ft, lz.cuerda(y, 30)), ft, y, TENUE)
            y += lz.px(14)
        con_cambio = any(c is not None for _, _, c in grupo)
        col_cambio = lz.ancho("+10.0%", fc) if con_cambio else 0
        bases = [y + alto_fila * j + alto_fila / 2 + lz.cap(fv) / 2 for j in range(len(grupo))]
        w = min([lz.px(176)] + [min(lz.cuerda(b_ - lz.cap(fv), 24), lz.cuerda(b_, 24)) for b_ in bases])
        x0, x1 = lz.cx - w / 2, lz.cx + w / 2           # mismo ancho en todos: las columnas quedan alineadas
        for j, (nombre, valor, cambio) in enumerate(grupo):
            base = bases[j]
            if j:
                yl = y + alto_fila * j
                lz.d.line((x0, yl, x1, yl), fill=LINEA, width=max(1, round(lz.px(1))))
            xv = x1 - (col_cambio + lz.px(10) if con_cambio else 0)
            vtxt = str(valor)
            lz.d.text((xv, base), vtxt, font=fv, fill=(196, 196, 204), anchor="rs", features=_TNUM)
            libre = xv - lz.ancho(vtxt, fv) - lz.px(10) - x0
            lz.d.text((x0, base), lz.recortar(str(nombre), fn, libre), font=fn, fill=TINTA, anchor="ls")
            if cambio is not None:
                color = VERDE if cambio > 0.005 else ROJO if cambio < -0.005 else TENUE
                signo = "+" if cambio > 0.005 else ""
                lz.d.text((x1, base), f"{signo}{cambio:.1f}%", font=fc, fill=color, anchor="rs")
        lz.puntos_pagina(len(grupos), k)
        salida.append(lz.final())
    return salida




def sonido_despertador(ruta, tasa=16000):
    """Un timbre suave de tres notas (tipo marimba) para el despertador del Pin, en WAV (el Pin lo repite y le va
    subiendo el volumen)."""
    import wave

    import numpy as np
    t_total = 3.2
    n = int(tasa * t_total)
    sal = np.zeros(n, dtype=np.float32)
    notas = [(0.00, 659.25), (0.18, 830.61), (0.36, 987.77), (1.10, 659.25), (1.28, 830.61), (1.46, 987.77)]
    for inicio, f in notas:
        i = int(inicio * tasa)
        t = np.arange(n - i) / tasa
        env = np.exp(-t * 3.2) * np.minimum(1, t / 0.004)
        tono = np.sin(2 * np.pi * f * t) + 0.28 * np.sin(2 * np.pi * 4 * f * t) * np.exp(-t * 9)
        sal[i:] += (tono * env).astype(np.float32)
    sal /= np.max(np.abs(sal)) / 0.7
    datos = (sal * 32767).astype("<i2").tobytes()
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(tasa)
        w.writeframes(datos)
    return ruta


_SOLO_RAYAS = re.compile(r"^[\s\-=_*·•~#.|+]{3,}$")


def limpio(texto):
    """Texto que viene de otros lados (Canvas, correos, notas) listo para una pantalla de 3 cm: sin renglones de puras
    rayas (salían como una página con una línea punteada), sin marcas de Markdown y sin GRITOS (renglones enteros en
    mayúsculas pasan a normal)."""
    if not isinstance(texto, str) or not texto:
        return texto
    salida = []
    for r in texto.replace("\r", "").split("\n"):
        r = r.strip()
        if _SOLO_RAYAS.match(r):
            continue
        r = re.sub(r"^#{1,6}\s*", "", r)                      # títulos de Markdown
        r = re.sub(r"(\*\*|__)(.+?)\1", r"\2", r)           # **negritas**
        letras = [c for c in r if c.isalpha()]
        if len(letras) > 8 and all(c.isupper() for c in letras) and " " in r:
            r = r[:1].upper() + r[1:].lower()
        if r or (salida and salida[-1]):
            salida.append(r)
    return "\n".join(salida).strip()


def pintar(tipo, datos, lado):
    """Las páginas (imágenes lado x lado) de una pantalla. datos: lo mismo que recibe pin.mostrar."""
    datos = {k: (limpio(v) if k in ("titulo", "texto", "etiqueta", "descripcion") else
                 [limpio(x) if isinstance(x, str) else x for x in v] if k == "items" and isinstance(v, list) else v)
             for k, v in datos.items()}
    if isinstance(datos.get("items"), list):
        datos["items"] = [x for x in datos["items"] if x]
    g = datos.get
    if tipo == "lista":
        return lista(lado, g("titulo", ""), g("items") or [], g("icono"))
    if tipo == "dato":
        return dato(lado, g("titulo", ""), g("valor", ""), g("etiqueta", ""), g("icono"))
    if tipo == "progreso":
        return progreso(lado, g("titulo", ""), g("valor", 0), g("etiqueta", ""), g("valor2"), g("titulo2", ""),
                        g("valor3"), g("titulo3", ""))
    if tipo == "clima":
        return clima(lado, g("ciudad", ""), g("temp", 0), g("codigo", 0), g("maxi"), g("mini"), g("lluvia"),
                     g("descripcion", ""), lluvia_txt=g("lluvia_txt"))
    if tipo == "hora":
        return hora(lado)
    if tipo == "musica":
        return musica(lado, g("titulo", ""), g("texto", ""), g("sonando", True), g("portada"))
    if tipo == "notificacion":
        return notificacion(lado, g("app", ""), g("titulo", ""), g("texto", ""))
    if tipo == "tabla":
        return tabla(lado, g("titulo", ""), g("filas") or [], g("icono"))
    if tipo == "hora_fondo":
        return hora_fondo(lado, g("fecha", ""), g("ampm", ""))
    if tipo == "grabacion_fondo":
        return grabacion_fondo(lado, g("nombre", ""))
    if tipo == "cuenta":
        return cuenta_fondo(lado, g("titulo", "Timer"), g("texto", ""))
    return texto(lado, g("titulo", ""), g("texto", ""), g("icono"))
