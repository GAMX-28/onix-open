"""Convertir un video o un audio con ffmpeg sin que el usuario abra nada: «pásame este video a 720», «hazlo más
ligero», «sácale el audio», «hazme un GIF de los primeros 5 segundos», «córtalo del minuto 1 al 2».

El resultado queda junto al original con lo que cambió en el nombre («Viaje 720p.mp4») y el original no se toca.
Nunca agranda: pedir 1080 de un video de 720 lo deja en 720.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

CALIDADES = {"2160": 2160, "4k": 2160, "1440": 1440, "2k": 1440, "1080": 1080, "720": 720, "480": 480, "360": 360}
VIDEO = {"mp4", "mov", "webm", "mkv"}
AUDIO = {"mp3", "m4a", "wav"}
FORMATOS = VIDEO | AUDIO | {"gif"}
ENTRAN = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".wmv", ".flv", ".mts", ".3gp", ".mpg", ".mpeg",
          ".mp3", ".m4a", ".wav", ".aac", ".ogg", ".opus", ".flac", ".gif"}
MAX_SEG = 3 * 3600


def ffmpeg():
    """La ruta de ffmpeg aunque Ónix haya arrancado con un PATH corto."""
    from nucleo.proyectos import _buscar_ffmpeg
    return _buscar_ffmpeg()


def segundos(t):
    """«90», «1:30», «01:02:03», «1m30s», «2 min» -> segundos. None si viene vacío."""
    if t is None or str(t).strip() == "":
        return None
    s = str(t).strip().lower().replace(",", ".")
    if re.fullmatch(r"\d+(\.\d+)?", s):
        return float(s)
    if re.fullmatch(r"\d+(:\d{1,2}){1,2}(\.\d+)?", s):
        total = 0.0
        for parte in s.split(":"):
            total = total * 60 + float(parte)
        return total
    m = re.fullmatch(r"(?:(\d+)\s*h[a-z]*)?\s*(?:(\d+)\s*m[a-z]*)?\s*(?:(\d+(?:\.\d+)?)\s*s[a-z]*)?", s)
    if m and any(m.groups()):
        return float(m.group(1) or 0) * 3600 + float(m.group(2) or 0) * 60 + float(m.group(3) or 0)
    raise ValueError(f"No entendí el tiempo «{t}». Dímelo como 1:30 o en segundos")


def _alto(calidad):
    c = re.sub(r"[^0-9a-z]", "", str(calidad or "").lower()).rstrip("p")
    if not c:
        return None
    if c not in CALIDADES:
        raise ValueError(f"No conozco la calidad «{calidad}». Sirven 360, 480, 720, 1080, 1440 y 4K")
    return CALIDADES[c]


def salida(origen, formato, alto=None, ligero=False, sin_audio=False, recorte=False):
    """Junto al original, con lo que cambió en el nombre y sin pisar nada que ya exista."""
    marcas = [f"{alto}p" if alto and formato not in AUDIO else "", "ligero" if ligero else "",
              "sin audio" if sin_audio and formato in VIDEO else "", "recorte" if recorte else ""]
    cola = " ".join(m for m in marcas if m)
    base = f"{origen.stem} {cola}".strip()
    destino = origen.with_name(f"{base}.{formato}")
    n = 2
    while destino.exists() or destino == origen:
        destino = origen.with_name(f"{base} {n}.{formato}")
        n += 1
    return destino


def comando(exe, origen, destino, formato, alto=None, ligero=False, sin_audio=False, desde=None, hasta=None):
    """Los argumentos de ffmpeg (sin correrlo), para poder probarlos."""
    c = [exe, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    if desde:
        c += ["-ss", f"{desde:g}"]
    c += ["-i", str(origen)]
    if hasta is not None:
        c += ["-t", f"{max(hasta - (desde or 0), 0.1):g}"]
    if formato in AUDIO:
        c += ["-vn"]
        c += {"mp3": ["-c:a", "libmp3lame", "-q:a", "4" if ligero else "2"],
              "m4a": ["-c:a", "aac", "-b:a", "128k" if ligero else "192k"],
              "wav": ["-c:a", "pcm_s16le"]}[formato]
    elif formato == "gif":
        ancho = min(int((alto or 480) * 16 / 9), 960)
        c += ["-vf", f"fps={10 if ligero else 15},scale='min({ancho},iw)':-2:flags=lanczos,split[a][b];"
                     "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4", "-loop", "0"]
    else:
        filtro = f"scale=-2:'min({alto},ih)'" if alto else "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        c += ["-vf", filtro]
        if formato == "webm":
            c += ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "38" if ligero else "32", "-row-mt", "1"]
        else:
            c += ["-c:v", "libx264", "-preset", "medium", "-crf", "28" if ligero else "22", "-pix_fmt", "yuv420p"]
            if formato in ("mp4", "mov"):
                c += ["-movflags", "+faststart"]
        if sin_audio:
            c += ["-an"]
        else:
            c += ["-c:a", "libopus" if formato == "webm" else "aac", "-b:a", "96k" if ligero else "160k"]
    return c + [str(destino)]


def alto_real(exe, origen):
    """Los renglones que trae el video (1080, 720…), o None si no se pudo saber."""
    probe = Path(exe).with_name("ffprobe" + Path(exe).suffix)
    probe = str(probe) if probe.exists() else shutil.which("ffprobe")
    if not probe:
        return None
    try:
        r = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height",
                            "-of", "csv=p=0", str(origen)], capture_output=True, text=True, timeout=30,
                           **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return None


def _peso(n):
    return f"{n / 1_048_576:.1f} MB" if n >= 1_048_576 else f"{max(n // 1024, 1)} KB"


def convertir(ruta, calidad="", formato="", ligero=False, sin_audio=False, desde=None, hasta=None, correr=None, medir=None):
    """Convierte y regresa (ruta_nueva, frase). Truena con ValueError y un mensaje que se le puede decir tal cual."""
    origen = Path(str(ruta or "")).expanduser()
    if not origen.is_file():
        raise ValueError(f"No encontré {ruta}")
    if origen.suffix.lower() not in ENTRAN:
        raise ValueError(f"{origen.name} no es un video ni un audio que pueda convertir")
    fmt = str(formato or "").lower().strip(". ")
    fmt = {"": "", "audio": "mp3", "video": "mp4", "quicktime": "mov"}.get(fmt, fmt)
    es_audio = origen.suffix.lower() in {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".opus", ".flac"}
    if not fmt:
        fmt = "mp3" if es_audio else "mp4"
    if fmt not in FORMATOS:
        raise ValueError(f"No convierto a «{formato}». Sirven mp4, mov, webm, mkv, gif, mp3, m4a y wav")
    if es_audio and fmt not in AUDIO:
        raise ValueError(f"{origen.name} es puro audio: lo puedo pasar a mp3, m4a o wav")
    alto = _alto(calidad)
    ini, fin = segundos(desde), segundos(hasta)
    if ini is not None and fin is not None and fin <= ini:
        raise ValueError("El final del recorte queda antes que el principio")
    exe = ffmpeg()
    if not exe:
        raise ValueError("Falta ffmpeg en esta compu. Se instala con «brew install ffmpeg» en la Mac o "
                         "«winget install ffmpeg» en Windows")
    aviso = ""
    if alto and fmt in VIDEO:
        real = (medir or alto_real)(exe, origen)
        if real and real <= alto:                          # ya es así de chico o más: no se agranda ni se le pone ese nombre
            aviso = f". Ya venía en {real}p, no lo agrandé"
            alto = None
    destino = salida(origen, fmt, alto, ligero, sin_audio, ini is not None or fin is not None)
    args = comando(exe, origen, destino, fmt, alto, ligero, sin_audio, ini, fin)
    correr = correr or (lambda a: subprocess.run(
        a, capture_output=True, text=True, timeout=MAX_SEG,
        **({"creationflags": 0x08000000} if sys.platform == "win32" else {})))
    try:
        r = correr(args)
    except subprocess.TimeoutExpired:
        destino.unlink(missing_ok=True)
        raise ValueError("Se tardó demasiado y lo paré. Prueba con un pedazo más corto") from None
    if r.returncode != 0 or not destino.exists() or destino.stat().st_size == 0:
        destino.unlink(missing_ok=True)
        ultimo = (r.stderr or "").strip().splitlines()[-1:] or ["ffmpeg no dijo por qué"]
        raise ValueError(f"No se pudo convertir {origen.name}: {ultimo[0][:160]}")
    antes, ahora = origen.stat().st_size, destino.stat().st_size
    return destino, f"Quedó {destino.name} junto al original ({_peso(ahora)}, el original pesa {_peso(antes)}){aviso}"


def hay_ffmpeg():
    return bool(shutil.which("ffmpeg") or ffmpeg())
