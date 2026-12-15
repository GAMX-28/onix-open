"""Historial del portapapeles: lo último que copiaste, para "¿qué copié hace rato?" y "pega el link que copié".

Vive solo en la memoria de Ónix (no se guarda en disco) y respeta lo que piden los administradores de
contraseñas: lo que marcan como "no guardar en el historial" (Bitwarden, 1Password, KeePass...) no entra.
Lo que Ónix mismo pone en el portapapeles (al pegar o corregir) tampoco.
"""
import ctypes
import logging
import re
import sys
import threading
import time
from collections import deque

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
PROPIOS = deque(maxlen=12)          # lo que copió Ónix (acciones.copiar lo anota)
_URL = re.compile(r"https?://\S+|www\.\S+", re.I)
_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_NUMERO = re.compile(r"^[\d\s+()\-.]{7,}$")


def _excluido():
    """¿El que copió pidió que no se guarde (contraseñas)?"""
    u = ctypes.windll.user32
    for nombre in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                   "Clipboard Viewer Ignore"):
        fmt = u.RegisterClipboardFormatW(nombre)
        if fmt and u.IsClipboardFormatAvailable(fmt):
            return True
    return False


class Historial(threading.Thread):
    def __init__(self, maximo=40):
        super().__init__(daemon=True, name="portapapeles")
        self.items = deque(maxlen=maximo)      # (t, texto), el más nuevo al final

    def run(self):
        if sys.platform == "darwin":
            return self._run_mac()
        if not ES_WINDOWS:
            return
        from nucleo import acciones as A
        u = ctypes.windll.user32
        ultimo = u.GetClipboardSequenceNumber()
        while True:
            time.sleep(0.6)
            try:
                n = u.GetClipboardSequenceNumber()
                if n == ultimo:
                    continue
                ultimo = n
                if not u.IsClipboardFormatAvailable(13) or _excluido():       # CF_UNICODETEXT
                    continue
                texto = A._texto_portapapeles()
                if not texto or not texto.strip() or texto in PROPIOS or "⁣onix⁣" in texto:
                    continue
                texto = texto[:20000]
                if self.items and self.items[-1][1] == texto:
                    continue
                self.items.append((time.time(), texto))
            except Exception as e:
                log.debug("Portapapeles: %s", e)
                time.sleep(2)

    def _run_mac(self):
        """En la Mac: el contador de cambios del portapapeles (NSPasteboard); los administradores de contraseñas
        marcan lo suyo como «concealed» y eso no entra."""
        try:
            from AppKit import NSPasteboard
        except Exception as e:
            log.info("Historial del portapapeles en la Mac: %s", e)
            return
        from nucleo import acciones as A
        pb = NSPasteboard.generalPasteboard()
        ultimo = pb.changeCount()
        while True:
            time.sleep(0.8)
            try:
                n = pb.changeCount()
                if n == ultimo:
                    continue
                ultimo = n
                tipos = [str(t) for t in (pb.types() or [])]
                if any("concealed" in t.lower() or "transient" in t.lower() for t in tipos):
                    continue
                texto = A._texto_portapapeles()
                if not texto or not texto.strip() or texto in PROPIOS or "⁣onix⁣" in texto:
                    continue
                texto = texto[:20000]
                if self.items and self.items[-1][1] == texto:
                    continue
                self.items.append((time.time(), texto))
            except Exception as e:
                log.debug("Portapapeles: %s", e)
                time.sleep(2)

    # ------------------------------------------------------------ consultas
    def lista(self):
        """Lo más nuevo primero."""
        return list(reversed(self.items))

    def buscar(self, cual=""):
        """cual: "" o un número (1 = lo último que copiaste, 2 = lo de antes...), "link", "correo", "numero",
        o un pedazo del texto. Regresa el texto o None."""
        items = self.lista()
        if not items:
            return None
        c = (cual or "").strip().lower()
        if not c:
            return items[0][1]
        if c.isdigit():
            i = int(c) - 1
            return items[i][1] if 0 <= i < len(items) else None
        tipos = {"link": _URL, "liga": _URL, "url": _URL, "enlace": _URL, "pagina": _URL, "correo": _CORREO,
                 "mail": _CORREO, "email": _CORREO, "numero": _NUMERO, "telefono": _NUMERO}
        for clave, patron in tipos.items():
            if clave in c:
                for _, t in items:
                    m = patron.search(t.strip())
                    if m:
                        return m.group(0) if patron is not _NUMERO else t.strip()
                return None
        for _, t in items:
            if c in t.lower():
                return t
        return None


def corto(texto, n=70):
    t = " ".join((texto or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def resumen(hist, cuantos=5):
    items = hist.lista()[:cuantos] if hist else []
    if not items:
        return "No tengo nada copiado desde que abrí"
    from nucleo import whatsapp as WA
    partes = [f"{i + 1}: {corto(t, 60)} ({WA.hace(ts)})" for i, (ts, t) in enumerate(items)]
    return "Lo último que copiaste: " + "; ".join(partes)
