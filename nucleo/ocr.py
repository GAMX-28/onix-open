"""Copiar el texto de lo que ves: una diapositiva, una foto que te mandaron, un error en una imagen, un PDF
escaneado. Usa el lector de texto (OCR) que ya trae Windows: corre en tu PC y no gasta Claude.

- recorte(): abre el recorte de Windows (Win+Shift+S), tú marcas el pedazo y Ónix lee lo que trae.
- de_portapapeles(): si lo que copiaste es una imagen, la lee.
- de_ventana(): lee la ventana que tienes al frente.

Si el OCR de Windows no está (le falta el idioma), Ónix lo intenta con Claude (Haiku, con la imagen) y te dice.
Cada texto también queda en Escritorio\\Ónix\\Textos copiados\\<fecha>.txt.
"""
import asyncio
import io
import logging
import sys
import time
from datetime import datetime

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"


# ---------------------------------------------------------------- el OCR de Windows
def _motor():
    from winrt.windows.media.ocr import OcrEngine
    motor = OcrEngine.try_create_from_user_profile_languages()
    if motor is None:
        from winrt.windows.globalization import Language
        for idioma in ("es-MX", "es-ES", "es", "en-US"):
            try:
                motor = OcrEngine.try_create_from_language(Language(idioma))
            except Exception:
                motor = None
            if motor:
                break
    if motor is None:
        raise RuntimeError("Windows no tiene el lector de texto en español instalado")
    return motor


async def _mapa_directo(img):
    """SoftwareBitmap con los pixeles tal cual (como lo hace winocr)."""
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.storage.streams import DataWriter
    escritor = DataWriter()
    escritor.write_bytes(img.convert("RGBA").tobytes("raw", "BGRA"))
    return SoftwareBitmap.create_copy_from_buffer(escritor.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                  img.width, img.height)


async def _mapa_png(img):
    """SoftwareBitmap decodificando un PNG (otro camino, por si el primero falla)."""
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    buf = io.BytesIO()
    img.save(buf, "PNG")
    flujo = InMemoryRandomAccessStream()
    escritor = DataWriter(flujo)
    escritor.write_bytes(buf.getvalue())
    await escritor.store_async()
    await escritor.flush_async()
    escritor.detach_stream()
    flujo.seek(0)
    decodificador = await BitmapDecoder.create_async(flujo)
    return await decodificador.get_software_bitmap_async()


async def _reconocer(img):
    motor = _motor()
    try:
        mapa = await _mapa_directo(img)
    except Exception as e:
        log.debug("OCR directo: %s; pruebo con PNG", e)
        mapa = await _mapa_png(img)
    resultado = await motor.recognize_async(mapa)
    return "\n".join(linea.text for linea in resultado.lines)


def _preparar(imagen):
    """Imagen lista para el OCR: la agranda si es chiquita (lee mejor) y la achica si se pasa del máximo."""
    from PIL import Image
    img = imagen.convert("RGB")
    lado = max(img.size)
    if lado < 900:
        f = min(3.0, 1600 / max(1, lado))
        img = img.resize((int(img.width * f), int(img.height * f)), Image.LANCZOS)
    elif lado > 4000:                                 # el OCR de Windows aguanta hasta ~10000
        f = 4000 / lado
        img = img.resize((int(img.width * f), int(img.height * f)), Image.LANCZOS)
    return img


def leer_imagen(imagen):
    """Texto de una imagen de PIL con el OCR de Windows. RuntimeError si no se puede."""
    if not ES_WINDOWS:
        raise RuntimeError("El lector de texto es de Windows")
    img = _preparar(imagen)
    bucle = asyncio.new_event_loop()
    try:
        return bucle.run_until_complete(asyncio.wait_for(_reconocer(img), 20)).strip()
    except ImportError as e:
        raise RuntimeError(f"Falta el lector de texto de Windows ({e}); actualiza Ónix") from e
    finally:
        bucle.close()


# ---------------------------------------------------------------- de dónde sale la imagen
def _imagen_del_portapapeles():
    from PIL import Image, ImageGrab
    try:
        x = ImageGrab.grabclipboard()
    except Exception:
        return None
    if isinstance(x, Image.Image):
        return x
    if isinstance(x, list):                           # copiaste un archivo de imagen en el Explorador
        for ruta in x:
            if str(ruta).lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")):
                try:
                    return Image.open(ruta)
                except Exception:
                    continue
    return None


def _secuencia():
    try:
        import ctypes
        return ctypes.windll.user32.GetClipboardSequenceNumber()
    except Exception:
        return 0


def recorte(espera=40):
    """Abre el recorte de Windows y espera a que marques algo. La imagen, o None si no recortaste nada."""
    from nucleo import acciones as A
    antes = _secuencia()
    A.combinacion([0x5B, 0x10, 0x53])                 # Win+Shift+S
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(0.3)
        if _secuencia() != antes:
            time.sleep(0.25)
            img = _imagen_del_portapapeles()
            if img is not None:
                return img
            antes = _secuencia()
    return None


def de_ventana(hwnd=None):
    """Foto de la ventana que tienes al frente (sin Ónix)."""
    import ctypes
    from ctypes import wintypes
    from PIL import ImageGrab
    from nucleo import pantalla as PA
    PA.volver_a_tu_ventana()
    hwnd = hwnd or PA._al_frente_hwnd()
    r = wintypes.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    if r.right - r.left < 20 or r.bottom - r.top < 20:
        return None
    return ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)


def guardar(texto, de_donde=""):
    """Lo agrega al archivo del día en Escritorio\\Ónix\\Textos copiados."""
    from nucleo import acciones as A
    try:
        ruta = A.carpeta_onix("Textos copiados") / f"{datetime.now():%Y-%m-%d}.txt"
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(f"--- {datetime.now():%H:%M}{' · ' + de_donde if de_donde else ''}\n{texto.strip()}\n\n")
        return ruta
    except OSError as e:
        log.warning("No pude guardar el texto copiado: %s", e)
        return None
