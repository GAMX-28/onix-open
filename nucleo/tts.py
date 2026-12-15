"""Texto a voz para todo Ónix: la PC, el Pin, los audios de la app y WhatsApp y las muestras de la app.

Prueba en este orden y regresa el primero que salga:
1. Azure Speech, si pusiste tu clave (Ajustes › Voz). Son las mismas voces de siempre (Jorge, Dalia, Álvaro) por la
   vía oficial de Microsoft; gratis hasta 500 mil letras al mes.
2. Las voces de Edge (las mismas, gratis y sin cuenta). Microsoft cambió su token el 10 de octubre de 2026 (403) y
   edge-tts 7.3.1 (13 oct) lo arregló. Si vuelven a fallar se dejan de intentar 30 minutos para que cada frase no
   espere a que fallen.
3. Piper: corre en esta misma máquina, sin internet ni cuentas, por si las dos de arriba fallan. Suena distinto:
   Dalia con una voz de mujer de México (la mejor de Piper), Jorge con la de hombre de México y Álvaro con una de
   hombre de España. La primera vez baja el modelo (60 a 110 MB) de Hugging Face.
Si ninguno sale, lanza RuntimeError y cada quien usa lo suyo (en la PC, la voz de Windows).

Todo sale en MP3 mono a 24 kHz, igual que salía con Edge, para que el Pin lo toque igual.
"""
import io
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path
from xml.sax.saxutils import escape

log = logging.getLogger("onix")

# Solo si Azure y Edge fallan. Jorge se queda mexicano (es_MX-ald, la única de hombre de México; suena peor) y
# Álvaro con un hombre de España. "modelo#M": el hablante M de un modelo de varios.
PIPER = {"es-MX-JorgeNeural": "es_MX-ald-medium", "es-MX-DaliaNeural": "es_MX-claude-high",
         "es-ES-AlvaroNeural": "es_ES-sharvard-medium#M"}
ETIQUETA_PIPER = "piper4"            # cambia si cambian los modelos de arriba: así no se usan audios viejos guardados
CARPETA_PIPER = Path.home() / ".onix" / "voces_piper"
BASE_PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
PAUSA_EDGE = 30 * 60

_edge_roto_hasta = 0.0
_azure_mala = ""                     # la clave que Azure rechazó (para no insistir con la misma)
_voces = {}
_candados = {}
_candado = threading.Lock()


def _azure_cfg(cfg):
    a = (cfg or {}).get("azure_voz") or {}
    clave = str(a.get("clave") or "").strip()
    region = re.sub(r"[^a-z0-9]", "", str(a.get("region") or "eastus").lower()) or "eastus"
    return clave, region


def familia(cfg=None):
    """Qué voz va a sonar: "ms" (Jorge/Dalia de Microsoft, por Azure o Edge) o "piper". Para las cachés de frases."""
    clave, _ = _azure_cfg(cfg)
    if clave and clave != _azure_mala:
        return "ms"
    return "ms" if time.time() >= _edge_roto_hasta else "piper"


# ------------------------------------------------------------------ 1. Azure
def _azure(texto, voz, velocidad, cfg):
    global _azure_mala
    clave, region = _azure_cfg(cfg)
    if not clave or clave == _azure_mala:
        return None
    lengua = voz[:5] if re.match(r"^[a-z]{2}-[A-Z]{2}-", voz) else "es-MX"
    ssml = (f"<speak version='1.0' xml:lang='{lengua}' xmlns='http://www.w3.org/2001/10/synthesis'>"
            f"<voice name='{escape(voz)}'><prosody rate='{escape(velocidad or '+0%')}'>{escape(texto)}</prosody>"
            "</voice></speak>")
    req = urllib.request.Request(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
                                 data=ssml.encode("utf-8"), method="POST",
                                 headers={"Ocp-Apim-Subscription-Key": clave, "Content-Type": "application/ssml+xml",
                                          "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
                                          "User-Agent": "Onix"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            datos = r.read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            _azure_mala = clave
            log.warning("Azure Speech rechazó la clave o la región (%s). Revísalas en Ajustes › Voz", e.code)
        else:
            log.warning("Azure Speech: %s", e.code)
        return None
    except Exception as e:
        log.warning("Azure Speech: %s", e.__class__.__name__)
        return None
    return datos if len(datos) > 500 else None


# ------------------------------------------------------------------ 2. Edge
def _edge(texto, voz, velocidad):
    global _edge_roto_hasta
    if time.time() < _edge_roto_hasta:
        return None
    try:
        import asyncio
        import edge_tts
    except ImportError:
        return None
    buf = io.BytesIO()

    async def hacer():
        async for trozo in edge_tts.Communicate(texto, voz, rate=velocidad or "+0%").stream():
            if trozo["type"] == "audio":
                buf.write(trozo["data"])
    try:
        asyncio.run(asyncio.wait_for(hacer(), timeout=8))
    except Exception as e:
        if "403" in str(e):
            _edge_roto_hasta = time.time() + PAUSA_EDGE
            log.warning("Voces de Edge: Microsoft las rechaza (403); uso otra voz y lo vuelvo a intentar en 30 min")
        else:
            log.info("Voces de Edge: %s", str(e)[:120])
        return None
    datos = buf.getvalue()
    return datos if len(datos) > 500 else None


# ------------------------------------------------------------------ 3. Piper
def _bajar(nombre):
    """El modelo de Piper (onnx + json) en ~/.onix/voces_piper; lo baja la primera vez."""
    lengua, quien, calidad = nombre.split("-")
    rel = f"{lengua.split('_')[0]}/{lengua}/{quien}/{calidad}/{nombre}"
    CARPETA_PIPER.mkdir(parents=True, exist_ok=True)
    onnx = CARPETA_PIPER / f"{nombre}.onnx"
    for ruta, url in ((onnx.with_suffix(".onnx.json"), BASE_PIPER + rel + ".onnx.json"), (onnx, BASE_PIPER + rel + ".onnx")):
        if ruta.exists() and ruta.stat().st_size > 1000:
            continue
        log.info("Voz Piper: bajando %s", ruta.name)
        parcial = ruta.with_name(ruta.name + ".part")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Onix"}), timeout=60) as r, \
                open(parcial, "wb") as f:
            while True:
                trozo = r.read(1 << 16)
                if not trozo:
                    break
                f.write(trozo)
        os.replace(parcial, ruta)
    return onnx


def _voz_piper(voz):
    nombre = (PIPER.get(voz) or "").split("#")[0] or ("es_MX-claude-high" if re.search(r"(Dalia|Renata|Larissa|Nuria|Beatriz|Candela|"
                                                                    r"Carlota|Marina|Elvira|Female)", voz or "")
                                else "es_MX-ald-medium")
    if nombre in _voces:
        return _voces[nombre], _candados[nombre]
    # si otro hilo está bajando el modelo no se espera (pueden ser minutos): esta frase sale con otra voz
    if not _candado.acquire(timeout=0.3):
        raise RuntimeError("todavía estoy bajando la voz de Piper")
    try:
        if nombre not in _voces:
            from piper import PiperVoice
            v = PiperVoice.load(str(_bajar(nombre)))
            _candados[nombre] = threading.Lock()      # primero el candado: quien vea la voz ya lo encuentra
            _voces[nombre] = v
        return _voces[nombre], _candados[nombre]
    finally:
        _candado.release()


def _piper(texto, voz, velocidad):
    try:
        v, candado = _voz_piper(voz)
        from piper import SynthesisConfig
        hablante = _hablante(v, (PIPER.get(voz) or "").partition("#")[2])
    except Exception as e:
        log.warning("Voz Piper no está lista: %s", str(e)[:160])
        return None
    m = re.match(r"^([+-]?\d+)%$", str(velocidad or "+0%").strip())
    rapidez = 1 + (int(m.group(1)) if m else 0) / 100
    wav = io.BytesIO()
    try:
        with candado, wave.open(wav, "wb") as w:
            v.synthesize_wav(texto, w, syn_config=SynthesisConfig(speaker_id=hablante,
                                                                  length_scale=1 / max(0.5, min(2.0, rapidez))))
        return wav_a_mp3(wav.getvalue())
    except Exception as e:
        log.warning("Voz Piper: %s", str(e)[:160])
        return None


def _hablante(v, quien):
    """El número del hablante en un modelo de varios (por su nombre, p. ej. "M"); None si el modelo es de uno."""
    mapa = getattr(getattr(v, "config", None), "speaker_id_map", None) or {}
    if not mapa or not quien:
        return None
    for k, n in mapa.items():
        if str(k).lower() == quien.lower() or str(k).lower().startswith(quien.lower()):
            return int(n)
    return int(sorted(mapa.values())[0])


def wav_a_mp3(datos_wav):
    """WAV (lo que sale de Piper) a MP3 mono 24 kHz 48 kbps, el mismo formato que Edge y Azure."""
    import av
    sal = io.BytesIO()
    with av.open(io.BytesIO(datos_wav), "r") as ent, av.open(sal, "w", format="mp3", options={"id3v2_version": "0", "write_xing": "0"}) as out:
        st = out.add_stream("libmp3lame", rate=24000)
        st.layout = "mono"
        st.bit_rate = 48000
        rem = av.AudioResampler(format="s16p", layout="mono", rate=24000)
        for frame in ent.decode(audio=0):
            for f in rem.resample(frame):
                for p in st.encode(f):
                    out.mux(p)
        for f in rem.resample(None) or []:
            for p in st.encode(f):
                out.mux(p)
        for p in st.encode(None):
            out.mux(p)
    return sal.getvalue()


# ------------------------------------------------------------------ lo que usa todo Ónix
def mp3(texto, voz="es-MX-DaliaNeural", velocidad="+0%", cfg=None):
    """Regresa (bytes del MP3, motor). RuntimeError si no salió con ninguno."""
    texto = (texto or "").strip()
    if not texto:
        raise RuntimeError("no hay texto")
    for motor, hacer in (("azure", lambda: _azure(texto, voz, velocidad, cfg)), ("edge", lambda: _edge(texto, voz, velocidad)),
                         ("piper", lambda: _piper(texto, voz, velocidad))):
        datos = hacer()
        if datos:
            return datos, motor
    raise RuntimeError("ninguna voz salió (Azure sin clave, Edge rechazado y Piper sin modelo)")


def a_archivo(texto, ruta, voz="es-MX-DaliaNeural", velocidad="+0%", cfg=None):
    """Lo mismo pero directo a un archivo (se escribe completo o no se escribe). Regresa el motor."""
    datos, motor = mp3(texto, voz, velocidad, cfg)
    ruta = Path(ruta)
    tmp = ruta.with_name(f"{ruta.name}.{time.time_ns()}.part")
    tmp.write_bytes(datos)
    os.replace(tmp, ruta)
    return motor


def preparar(voz="es-MX-DaliaNeural", cfg=None):
    """Al arrancar: si no hay clave de Azure, deja bajado el modelo de Piper de tu voz (en segundo plano) para que
    la primera respuesta no espere a la descarga."""
    if _azure_cfg(cfg)[0]:
        return

    def bajar():
        try:
            _voz_piper(voz)
        except Exception as e:
            log.info("Voz Piper (preparar): %s", str(e)[:160])
    threading.Thread(target=bajar, daemon=True, name="piper-preparar").start()
