"""Google Docs en vivo: Ónix abre un documento nuevo en TU navegador (tu cuenta de Google) y lo va escribiendo
sección por sección mientras lo ves. Sin API ni proyecto de Google Cloud: usa la extensión de Ónix.

Cada sección llega como HTML (títulos, negritas, listas, tablas, la imagen del logo) y se pega con formato
al final del documento. Tu portapapeles se guarda antes y se regresa después.
"""
import base64
import logging
import os
import re
import sys
import time
from pathlib import Path

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"


# ------------------------------------------------------------------ logo del Tec
def logo_tec():
    """Busca el logo del Tec que dejó en las carpetas de Ónix (Escritorio\\Ónix, Documentos\\Onix, la carpeta de Ónix)."""
    try:
        from . import acciones as A
        carpetas = [Path(A.carpetas_usuario()["Escritorio"]) / "Ónix", A.carpeta_documentos()]
    except Exception:
        carpetas = []
    try:
        from . import rutas
        carpetas += [rutas.DATOS, rutas.RECURSOS]
    except Exception:
        pass
    # primero: la imagen que dejó en Escritorio\Ónix\Tareas (se llame como se llame)
    for c in carpetas[:1]:
        try:
            imgs = [p for p in (Path(c) / "Tareas").iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
            if imgs:
                return sorted(imgs, key=lambda p: (("logo" not in p.stem.lower()) + ("tec" not in p.stem.lower()), p.name))[0]
        except Exception:
            pass
    vistos = []
    for c in carpetas:
        try:
            for p in Path(c).rglob("*"):
                if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") and p.stat().st_size < 3_000_000:
                    n = p.stem.lower()
                    if "logo" in n and ("tec" in n or "itesm" in n or "monterrey" in n):
                        return p
                    if "tec" in n or "itesm" in n:
                        vistos.append(p)
        except Exception:
            continue
    return vistos[0] if vistos else None


def img_logo(ancho_px=220):
    p = logo_tec()
    if not p:
        return ""
    tipo = "png" if p.suffix.lower() == ".png" else "jpeg"
    datos = base64.b64encode(p.read_bytes()).decode()
    return f'<p style="text-align:center"><img src="data:image/{tipo};base64,{datos}" width="{ancho_px}"></p>'


# ------------------------------------------------------------------ portapapeles con formato (Windows)
def _cf_html(fragmento):
    """El formato "HTML Format" de Windows: un encabezado con las posiciones en bytes del fragmento."""
    inicio = "<html><body><!--StartFragment-->"
    fin = "<!--EndFragment--></body></html>"
    plantilla = ("Version:0.9\r\nStartHTML:{0:010d}\r\nEndHTML:{1:010d}\r\n"
                 "StartFragment:{2:010d}\r\nEndFragment:{3:010d}\r\n")
    vacio = plantilla.format(0, 0, 0, 0)
    cuerpo = (inicio + fragmento + fin).encode("utf-8")
    sh = len(vacio.encode())
    sf = sh + len(inicio.encode())
    ef = sf + len(fragmento.encode("utf-8"))
    eh = sh + len(cuerpo)
    return plantilla.format(sh, eh, sf, ef).encode() + cuerpo


def _texto_plano(html):
    t = re.sub(r"<(br|/p|/h\d|/li|/tr)[^>]*>", "\n", html, flags=re.I)
    return re.sub(r"<[^>]+>", "", t)


def copiar_html(html):
    """Pone el HTML en el portapapeles (con formato y como texto). Regresa lo que había antes (texto)."""
    if not ES_WINDOWS:
        raise RuntimeError("solo en Windows")
    import win32clipboard as W
    antes = None
    for _ in range(10):
        try:
            W.OpenClipboard()
            break
        except Exception:
            time.sleep(0.1)
    try:
        try:
            antes = W.GetClipboardData(W.CF_UNICODETEXT)
        except Exception:
            antes = None
        W.EmptyClipboard()
        W.SetClipboardData(W.RegisterClipboardFormat("HTML Format"), _cf_html(html))
        W.SetClipboardData(W.CF_UNICODETEXT, _texto_plano(html))
    finally:
        W.CloseClipboard()
    return antes


def regresar_portapapeles(texto):
    if not ES_WINDOWS or texto is None:
        return
    import win32clipboard as W
    try:
        W.OpenClipboard()
        W.EmptyClipboard()
        W.SetClipboardData(W.CF_UNICODETEXT, texto)
    except Exception:
        pass
    finally:
        try:
            W.CloseClipboard()
        except Exception:
            pass


# ------------------------------------------------------------------ una sola letra en todo el documento
# Formato de entregable académico (APA 7 de estudiante): la misma fuente y tamaño en todo, títulos solo en negritas
# (no más grandes ni de otra letra), interlineado amplio y texto en negro. Así no "brinca" la letra entre secciones.
FUENTE, TAMANO, INTERLINEA = "Arial", "12pt", "1.5"
_BASE = f"font-family:{FUENTE};font-size:{TAMANO};color:#000000;line-height:{INTERLINEA};"
_NIVEL = {"1": "text-align:center;font-weight:bold;",
          "2": "text-align:center;font-weight:bold;",                   # cada parte: centrada, como APA nivel 1
          "3": "text-align:left;font-weight:bold;"}                      # subparte: a la izquierda (APA nivel 2)


def normalizar(html):
    """Quita fuentes, tamaños y colores que traiga el HTML, y pasa los títulos a párrafos en negritas con la misma
    letra (si se pegan como <h1>/<h2>, Google Docs les pone su estilo de Título con otra fuente y otro tamaño)."""
    h = re.sub(r"(?i)\s*(font-family|font-size|font|color|background(?:-color)?|line-height)\s*:[^;\"']*;?", "", html or "")
    h = re.sub(r"(?i)\sstyle=([\"'])\s*\1", "", h)
    h = re.sub(r"(?is)</?font[^>]*>", "", h)

    def titulo(m):
        nivel = m.group(1) if m.group(1) in _NIVEL else "3"
        return f'<p style="{_BASE}{_NIVEL[nivel]}margin:12pt 0 6pt 0;"><b>{m.group(2).strip()}</b></p>'
    h = re.sub(r"(?is)<h([1-6])[^>]*>(.*?)</h\1>", lambda m: titulo(m) if m.group(1) in "123" else titulo(m), h)

    def con_base(m):
        tag, resto = m.group(1), m.group(2) or ""
        if _BASE in resto:
            return m.group(0)
        if "style=" in resto.lower():
            resto = re.sub(r'(?i)style=(["\'])', lambda q: f"style={q.group(1)}{_BASE}", resto, count=1)
        else:
            resto += f' style="{_BASE}"'
        return f"<{tag}{resto}>"
    h = re.sub(r"(?i)<(p|li|td|th|span)(\s[^>]*)?>", con_base, h)
    return f'<div style="{_BASE}">{h}</div>'


# ------------------------------------------------------------------ el documento
class DocVivo:
    def __init__(self):
        self.url = None
        self._tam = None          # cuánto pesa el documento guardado (su PDF), para saber si de verdad se pegó
        self._vacio = None
        self._n = 0

    async def _tamano(self):
        """Lo que pesa el documento ya guardado en Google (lo exporta a PDF y mide). None si no se pudo."""
        from .navegador import NAV
        try:
            r = await NAV.hacer("docs_pdf")
            return len((r or {}).get("b64", "")) or None
        except Exception as e:
            log.info("Docs: no pude medir el documento (%s)", e)
            return None

    async def nuevo(self, titulo):
        from .navegador import NAV
        r = await NAV.hacer("docs_nuevo", texto=titulo)
        self.url = NAV.url
        self._tam = self._vacio = None
        self._n = 0
        return r

    async def _confirmar(self):
        """Después de pegar: espera a que Google lo guarde y revisa que el documento creció."""
        import asyncio
        for _ in range(4):
            await asyncio.sleep(2)
            t = await self._tamano()
            if t is None:
                continue
            if self._tam is None or t > self._tam + 300:
                self._tam = t
                return True
        return False

    async def revisar(self):
        t = await self._tamano()
        if t is None:
            return "No pude revisar el documento (¿sin internet o la pestaña cerrada?). No digas que quedó."
        if self._vacio is not None and t <= self._vacio + 300:
            return "El documento está VACÍO en Google: nada se guardó. Dile la verdad y vuelve a escribir las secciones."
        return f"El documento sí tiene contenido guardado ({t // 1365} KB). Link: {self.url}"

    async def agregar(self, html, logo=False):
        """Pega una sección al final del documento, con formato."""
        from .navegador import NAV
        import asyncio
        html = normalizar(html)
        if logo:                                    # la portada: logo arriba, todo centrado y sola en su hoja
            html = img_logo() + html + '<p style="page-break-before:always;"></p>'

        if self._tam is None:                       # cuánto pesa antes de la primera sección (vacío)
            self._tam = self._vacio = await self._tamano()
        antes = await asyncio.to_thread(copiar_html, html)
        try:
            await NAV.hacer("docs_pegar")
        finally:
            await asyncio.sleep(0.6)
            await asyncio.to_thread(regresar_portapapeles, antes)
        self._n += 1
        # se revisa la primera sección y luego cada tercera (revisar todas haría lento el documento)
        if self._n == 1 or self._n % 3 == 0:
            if not await self._confirmar():
                log.warning("Docs: la sección %d no se guardó", self._n)
                return ("NO se guardó la sección: el documento no cambió en Google (¿se cortó el internet o la pestaña "
                        "no estaba al frente?). No sigas ni digas que quedó: díselo y pregúntale si lo reintentas.")
        return "Sección agregada"

    async def pdf(self, nombre=""):
        """Lo exporta a PDF con su sesión de Google y lo guarda en Documentos\\Onix. Regresa (ruta, link del doc)."""
        from .navegador import NAV
        r = await NAV.hacer("docs_pdf")
        self.url = r.get("url") or self.url
        try:
            from . import acciones as A
            carpeta = Path(A.carpeta_documentos())
        except Exception:
            carpeta = Path.home() / "Documents" / "Onix"
        carpeta.mkdir(parents=True, exist_ok=True)
        limpio = re.sub(r'[\\/:*?"<>|]+', " ", nombre or "documento").strip()[:90] or "documento"
        ruta = carpeta / f"{limpio}.pdf"
        ruta.write_bytes(base64.b64decode(r["b64"]))
        return str(ruta), self.url


DOC = DocVivo()
