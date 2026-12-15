"""Audios por WhatsApp: con la voz de Ónix (le dictas el texto) o con tu propia voz (te graba).

El audio se hace .ogg con Opus (el formato de las notas de voz de WhatsApp), se pega en el chat como archivo
y se envía con Enter, igual que si lo arrastraras tú.
"""
import asyncio
import ctypes
import logging
import sys
import time
from pathlib import Path

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
CARPETA = Path.home() / ".onix" / "audios"


def _nuevo(nombre):
    CARPETA.mkdir(parents=True, exist_ok=True)
    for viejo in sorted(CARPETA.glob("*.ogg"))[:-10]:          # solo guarda los últimos
        try:
            viejo.unlink()
        except OSError:
            pass
    return CARPETA / f"{nombre}-{time.strftime('%Y%m%d-%H%M%S')}.ogg"


def _abrir_ogg(ruta):
    import av
    out = av.open(str(ruta), "w", format="ogg")
    try:
        st = out.add_stream("libopus", rate=48000, layout="mono")
    except TypeError:
        st = out.add_stream("libopus", rate=48000)
        st.layout = "mono"
    st.bit_rate = 32000
    return out, st


def _escribir(out, st, frames):
    import av
    remuestreo = av.AudioResampler(format="s16", layout="mono", rate=48000)
    for frame in frames:
        for f in remuestreo.resample(frame):
            for p in st.encode(f):
                out.mux(p)
    for f in remuestreo.resample(None) or []:
        for p in st.encode(f):
            out.mux(p)
    for p in st.encode(None):
        out.mux(p)
    out.close()


def pcm_a_ogg(audio_int16, tasa=16000, nombre="mi-voz"):
    """Lo que grabó el micrófono (numpy int16 mono) a .ogg Opus."""
    import av
    import numpy as np
    ruta = _nuevo(nombre)
    out, st = _abrir_ogg(ruta)
    datos = np.asarray(audio_int16, dtype=np.int16)

    def trozos():
        paso = tasa // 5
        for i in range(0, len(datos), paso):
            f = av.AudioFrame.from_ndarray(datos[i:i + paso].reshape(1, -1), format="s16", layout="mono")
            f.sample_rate = tasa
            f.pts = None
            yield f

    _escribir(out, st, trozos())
    return ruta


def archivo_a_ogg(origen, nombre="onix"):
    """Cualquier audio (el mp3 de la voz de Ónix) a .ogg Opus."""
    import av
    ruta = _nuevo(nombre)
    entrada = av.open(str(origen))
    try:
        out, st = _abrir_ogg(ruta)

        def frames():
            for f in entrada.decode(audio=0):
                f.pts = None
                yield f

        _escribir(out, st, frames())
    finally:
        entrada.close()
    return ruta


def voz_de_onix(texto, voz="es-MX-JorgeNeural", velocidad="+0%", cfg=None):
    """Texto -> .ogg con la voz de Ónix (Azure, Edge o Piper: ver nucleo/tts.py)."""
    from . import tts as TTS
    mp3 = _nuevo("tts").with_suffix(".mp3")
    TTS.a_archivo(texto, mp3, voz, velocidad, cfg)
    try:
        return archivo_a_ogg(mp3, "onix")
    finally:
        try:
            mp3.unlink()
        except OSError:
            pass


def _copiar_archivo(ruta):
    """Pone el archivo en el portapapeles como si le hubieras dado Copiar en el Explorador (CF_HDROP)."""
    from ctypes import wintypes
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.RegisterClipboardFormatW.restype = ctypes.c_uint
    rutas = (str(Path(ruta).resolve()) + "\0").encode("utf-16-le") + b"\0\0"
    cabecera = (20).to_bytes(4, "little") + bytes(8) + bytes(4) + (1).to_bytes(4, "little")   # DROPFILES, fWide=1
    datos = cabecera + rutas
    for _ in range(10):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("No pude abrir el portapapeles")
    try:
        user32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0042, len(datos))
        ctypes.memmove(k32.GlobalLock(h), datos, len(datos))
        k32.GlobalUnlock(h)
        user32.SetClipboardData(15, h)                                     # CF_HDROP
        efecto = (1).to_bytes(4, "little")                                 # DROPEFFECT_COPY
        h2 = k32.GlobalAlloc(0x0042, 4)
        ctypes.memmove(k32.GlobalLock(h2), efecto, 4)
        k32.GlobalUnlock(h2)
        user32.SetClipboardData(user32.RegisterClipboardFormatW("Preferred DropEffect"), h2)
    finally:
        user32.CloseClipboard()
    _ = wintypes


def mandar(contacto, ruta):
    """Abre el chat del contacto, pega el audio y lo envía."""
    from nucleo import acciones as A
    encontrado = A.buscar_contacto(contacto)
    if not encontrado:
        return f"No tengo a {contacto} en tus contactos, agrégalo en Ajustes > Cuenta"
    nombre, numero = encontrado
    if not ES_WINDOWS:
        return f"(mandaría {Path(ruta).name} a {nombre})"
    antes = None
    try:
        antes = A._texto_portapapeles()
    except Exception:
        pass
    A._abrir_chat(numero)
    if not A._esperar_whatsapp(12):
        return f"No pude abrir el chat de {nombre}; el audio quedó en {ruta}"
    time.sleep(3.0)                                  # que cargue el chat y el cuadro de texto
    if "whatsapp" not in A.titulo_ventana_activa().lower():
        return f"WhatsApp se fue al fondo y no lo mandé; el audio quedó en {ruta}"
    _copiar_archivo(ruta)
    A.atajo("pegar")
    time.sleep(2.2)                                  # la vista previa del archivo
    if "whatsapp" not in A.titulo_ventana_activa().lower():
        return f"No pude confirmar que WhatsApp tomó el audio; quedó en {ruta}"
    A.tecla(0x0D)
    time.sleep(0.5)
    if antes:
        A.copiar(antes)
    return f"Audio enviado a {nombre}"
