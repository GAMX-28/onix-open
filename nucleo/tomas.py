"""Juntar tomas: una clase que se cortó y quedó en varios audios o videos se vuelve una sola grabación.

Lo usa Claude con la herramienta juntar_audios (por la app o la voz): le pasa los archivos (o un .zip o una
carpeta, por ejemplo lo que bajó de Drive), en orden, y aquí se decodifica cada uno a 16 kHz mono, se pegan y se manda
como una grabación normal (transcripción, notas). Funciona igual en la PC, la Mac y la nube (PyAV o ffmpeg).
"""
import io
import logging
import re
import shutil
import tempfile
import unicodedata
import wave
import zipfile
from pathlib import Path

log = logging.getLogger("onix")
EXT = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".oga", ".opus", ".flac", ".caf", ".amr", ".webm", ".aiff", ".aif",
       ".wma", ".mp4", ".mov", ".m4v", ".3gp"}


def _llano(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _natural(p):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", _llano(Path(p).name))]


def _expandir(rutas, tmp):
    """Rutas (archivos, carpetas o .zip) -> lista de audios. Las carpetas y los zip, en orden natural de nombre."""
    out = []
    for r in rutas:
        p = Path(str(r).strip().strip('"')).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"No encontré «{p.name or r}»")
        if p.is_file() and p.suffix.lower() == ".zip":
            destino = Path(tmp) / f"zip{len(out)}"
            with zipfile.ZipFile(p) as z:
                z.extractall(destino)
            p = destino
        if p.is_dir():
            hay = [x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in EXT and not x.name.startswith("._")]
            out += sorted(hay, key=_natural)
        elif p.suffix.lower() in EXT:
            out.append(p)
    return out


def ordenar(archivos, primero=""):
    """primero: palabras separadas por coma que van al principio, en ese orden («Soriana» o «Soriana, 2, 3»)."""
    lista = list(archivos)
    claves = [_llano(k).strip() for k in str(primero or "").split(",") if k.strip()]
    adelante = []
    for k in claves:
        for a in lista:
            if a not in adelante and k in _llano(a.name):
                adelante.append(a)
                break
    return adelante + [a for a in lista if a not in adelante]


def juntar(rutas, primero="", nombre="", procesar=None):
    """Junta las tomas. procesar(datos_wav, nombre) -> texto (la grabación); sin él, guarda el .wav y regresa su ruta.
    Regresa el texto para contestarle al usuario."""
    import numpy as np
    from nucleo import voz as V
    tmp = tempfile.mkdtemp(prefix="onix_tomas_")
    try:
        archivos = ordenar(_expandir(rutas if isinstance(rutas, (list, tuple)) else [rutas], tmp), primero)
        if len(archivos) < 2:
            return f"Necesito al menos dos audios para juntar (encontré {len(archivos)})."
        if len(archivos) > 30:
            return "Son demasiados archivos (más de 30). Pásame solo las tomas de la clase."
        trozos, minutos = [], []
        for a in archivos:
            x = V.decodificar_audio(a, 16000)
            if x.size:
                trozos.append(x)
                minutos.append(f"{a.name} ({x.size / 16000 / 60:.1f} min)")
        if len(trozos) < 2:
            return "Casi todos los archivos venían vacíos o no se pudieron leer."
        audio = np.concatenate(trozos)
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
        if not nombre:                                 # el nombre que más se repite («Tec de Monterrey 3, 4, 5» -> ese)
            from collections import Counter
            bases = Counter(re.sub(r"[\s_-]*\d+$", "", a.stem).strip() for a in archivos)
            nombre = bases.most_common(1)[0][0] or "Grabación"
        nombre = nombre[:70] + f" ({len(archivos)} tomas)"
        total = audio.size / 16000 / 60
        log.info("Tomas: junté %d archivos, %.1f min", len(archivos), total)
        orden = "\n".join(f"{i + 1}. {m}" for i, m in enumerate(minutos))
        if procesar:
            r = procesar(buf.getvalue(), nombre)
            return f"Junté {len(archivos)} tomas en una sola grabación de {total:.0f} min, en este orden:\n{orden}\n\n{r}"
        salida = Path.home() / "Desktop" / "Ónix" / (re.sub(r'[\\/:*?"<>|]', "", nombre) + ".wav")
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_bytes(buf.getvalue())
        return f"Junté {len(archivos)} tomas ({total:.0f} min) en {salida}, en este orden:\n{orden}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
