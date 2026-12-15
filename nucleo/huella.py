"""Que Ónix solo te haga caso a ti: tu huella de voz.

Usa el modelo de hablante de Vosk (vosk-model-spk, ~13 MB, corre en tu PC): de cada orden saca un vector de
cómo suena la voz y lo compara con el tuyo, que se registra una vez en Ajustes > General diciendo unas frases.
Si la voz no se parece a la tuya, la orden se ignora. Nada sale de tu PC y no usa Claude.
"""
import json
import logging
import math
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

from nucleo import rutas

log = logging.getLogger("onix")
MODELO = rutas.RECURSOS / "modelos" / "vosk-spk"
ARCHIVO = Path.home() / ".onix" / "huella_voz.json"
URL = "https://alphacephei.com/vosk/models/vosk-model-spk-0.4.zip"
FRASES = ["Ónix, abre YouTube y pon música", "Ónix, ¿qué tengo que entregar esta semana?",
          "Ónix, mándale mensaje a mi mamá que ya voy", "Ónix, pon un timer de diez minutos",
          "Ónix, ¿cómo va a estar el clima mañana?"]
_spk = {"modelo": None}


def descargar():
    """Baja el modelo de hablante si no está. True si quedó."""
    if MODELO.exists():
        return True
    destino = MODELO.parent
    destino.mkdir(parents=True, exist_ok=True)
    zip_ = destino / "vosk-spk.zip"
    try:
        log.info("Bajando el modelo de hablante de Vosk…")
        urllib.request.urlretrieve(URL, zip_)
        with zipfile.ZipFile(zip_) as z:
            raiz = z.namelist()[0].split("/")[0]
            z.extractall(destino)
        (destino / raiz).rename(MODELO)
        return True
    except Exception as e:
        log.warning("No pude bajar el modelo de hablante: %s", e)
        shutil.rmtree(destino / "vosk-model-spk-0.4", ignore_errors=True)
        return False
    finally:
        try:
            zip_.unlink()
        except OSError:
            pass


def _modelo_spk():
    if _spk["modelo"] is None:
        from vosk import SpkModel
        _spk["modelo"] = SpkModel(str(MODELO))
    return _spk["modelo"]


def vector(modelo_vosk, audio_int16, tasa=16000):
    """(vector de la voz, cuántos cuadros de voz tuvo) o (None, 0)."""
    from vosk import KaldiRecognizer
    rec = KaldiRecognizer(modelo_vosk, tasa, _modelo_spk())
    rec.AcceptWaveform(audio_int16.tobytes())
    res = json.loads(rec.FinalResult())
    return res.get("spk"), int(res.get("spk_frames", 0) or 0)


def _norma(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def coseno(a, b):
    a, b = _norma(a), _norma(b)
    return sum(x * y for x, y in zip(a, b))


def guardar(vectores):
    """Guarda tu huella (el promedio) y calcula qué tan parecida tiene que ser una voz para ser tú."""
    vs = [_norma(v) for v in vectores if v]
    if len(vs) < 3:
        raise ValueError("pocas muestras")
    centro = _norma([sum(col) / len(vs) for col in zip(*vs)])
    # qué tanto se parece cada muestra a las demás (sin ella): así se sabe el rango de "tú"
    propias = []
    for i, v in enumerate(vs):
        resto = [w for j, w in enumerate(vs) if j != i]
        c = _norma([sum(col) / len(resto) for col in zip(*resto)])
        propias.append(coseno(v, c))
    media = sum(propias) / len(propias)
    desv = math.sqrt(sum((p - media) ** 2 for p in propias) / len(propias))
    umbral = max(0.15, min(min(propias) - 0.08, media - 2.5 * desv, 0.75))
    datos = {"vector": centro, "umbral": round(umbral, 3), "muestras": len(vs),
             "propias": [round(p, 3) for p in propias], "t": time.time()}
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(datos), encoding="utf-8")
    log.info("Huella de voz guardada: %d muestras, parecido entre ellas %.2f±%.2f, umbral %.2f",
             len(vs), media, desv, umbral)
    return datos


def cargar():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except Exception:
        return None


def registrada():
    return ARCHIVO.exists()
