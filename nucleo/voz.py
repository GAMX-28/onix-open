"""Oído (palabra de activación + transcripción) y voz de Ónix.

Velocidad:
- En cuanto Vosk oye "Ónix" empieza a grabar la orden, sin esperar a que termines la frase.
- Un detector de voz (WebRTC VAD) corta a ~0.5 s de silencio sin cortarte a media palabra.
- Whisper usa tu tarjeta NVIDIA si hay (modelo large-v3-turbo, más preciso y en décimas de segundo);
  si no, CPU con el modelo small.
- La voz prepara la siguiente frase mientras dice la actual y guarda las frases cortas para
  que suenen al instante la próxima vez.
"""
import asyncio
import difflib
import hashlib
import json
import logging
import os
import queue
import re
import site
import sys
import threading
import time
from pathlib import Path

import numpy as np

from .acciones import normal

_INGLES_VOZ = {"the", "and", "you", "that", "this", "with", "for", "are", "was", "have", "not", "what", "just", "like",
               "your", "they", "get", "got", "can", "it's", "i'm", "we're", "don't", "yeah", "okay", "there", "here", "some",
               "come", "need", "going", "right", "now", "know", "think", "about", "them", "from", "want", "would", "guys"}
_ESPANOL_VOZ = {"el", "la", "los", "las", "de", "que", "y", "en", "un", "una", "por", "para", "con", "pon", "abre", "dime",
                "me", "te", "se", "mi", "tu", "del", "al", "como", "que", "cuanto", "hoy", "manana", "ahorita", "oye", "esta"}


def parece_ingles(texto):
    """Claramente inglés (un video, un juego, una plática de fondo): no te estás dirigiendo a Ónix."""
    palabras = re.findall(r"[a-zA-ZáéíóúñÁÉÍÓÚÑ']+", (texto or "").lower())
    if len(palabras) < 3:
        return False
    ingles = sum(p in _INGLES_VOZ for p in palabras) / len(palabras)
    espanol = sum(normal(p) in _ESPANOL_VOZ for p in palabras) / len(palabras)
    return ingles >= 0.2 and espanol < 0.15
from . import rutas
from . import tts as TTS
if sys.platform == "darwin":
    from . import mac as MAC

log = logging.getLogger("onix")


def _para_decir(texto):
    """Lo que no se dice en voz alta: las fuentes con sus links, los links y el markdown."""
    t = re.split(r"\n\s*(?:\*\*)?(?:fuentes|sources)(?:\*\*)?\s*:", texto or "", maxsplit=1, flags=re.I)[0]
    t = re.sub(r"\[([^\]]+)\]\((?:https?://|www\.)[^)\s]*\)", r"\1", t)
    t = re.sub(r"(?:https?://|www\.)\S+", "", t)
    t = re.sub(r"\*\*|__|`|^#+\s*", "", t, flags=re.M)
    return t.strip()
AQUI = rutas.RECURSOS
TASA = 16000
BLOQUE = 480  # 30 ms, el tamaño que usa el detector de voz

# ================================================================ Whisper

_whisper = None
DISPOSITIVO = "?"
_whisper_lock = threading.Lock()


def _preparar_cuda():
    """En Windows, las DLL de CUDA instaladas por pip viven en site-packages/nvidia/*/bin."""
    if sys.platform != "win32":
        return
    rutas = list(site.getsitepackages()) + [site.getusersitepackages(), str(Path(sys.prefix) / "Lib" / "site-packages")]
    for sp in rutas:
        base = Path(sp) / "nvidia"
        if not base.exists():
            continue
        for bin_dir in base.glob("*/bin"):
            try:
                os.add_dll_directory(str(bin_dir))
            except OSError:
                pass
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


def hay_gpu():
    try:
        _preparar_cuda()
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def segmento_falso(s):
    """Con silencio o ruido Whisper inventa texto: lo repite en bucle (comprime mucho) o no está seguro de que
    haya voz. Esos pedazos se tiran."""
    return (getattr(s, "compression_ratio", 0) > 2.4
            or (getattr(s, "no_speech_prob", 0) > 0.6 and getattr(s, "avg_logprob", 0) < -0.8))


def quitar_bucles(texto):
    """'papá, papá, papá, papá…' (la misma palabra 5+ veces seguidas o casi puras repeticiones) no es algo que
    hayas dicho: es Whisper repitiendo las pistas de nombres. Se tira todo."""
    palabras = re.findall(r"\w+", texto.lower())
    racha = 1
    for a, b in zip(palabras, palabras[1:]):
        racha = racha + 1 if a == b else 1
        if racha >= 5:
            return ""
    if len(palabras) > 12 and len(set(palabras)) / len(palabras) < 0.3:
        return ""
    return texto


def decodificar_audio(ruta, tasa=16000):
    """Cualquier audio (una nota de voz .ogg, un .m4a del iPhone) a numpy float32 mono de 16 kHz, para Whisper.

    Lo hacemos aquí y no con el decode_audio de faster-whisper porque ese le pasa a PyAV una opción
    (metadata_errors) que las versiones nuevas de PyAV ya no aceptan."""
    try:
        import av
    except ImportError:
        return _decodificar_ffmpeg(ruta, tasa)
    trozos = []
    try:
        contenedor = av.open(str(ruta))
    except Exception:
        return _decodificar_ffmpeg(ruta, tasa)
    with contenedor:
        remuestreo = av.AudioResampler(format="s16", layout="mono", rate=tasa)
        for frame in contenedor.decode(audio=0):
            frame.pts = None
            for f in remuestreo.resample(frame):
                trozos.append(f.to_ndarray().reshape(-1))
        for f in remuestreo.resample(None) or []:
            trozos.append(f.to_ndarray().reshape(-1))
    if not trozos:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(trozos).astype(np.float32) / 32768.0


def _decodificar_ffmpeg(ruta, tasa=16000):
    """Lo mismo con el programa ffmpeg (en el servidor de la nube no hay PyAV)."""
    import subprocess
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(ruta), "-f", "s16le", "-ac", "1",
                        "-ar", str(tasa), "-"], capture_output=True, timeout=1800,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("ffmpeg: " + r.stderr.decode(errors="ignore")[-200:])
    return np.frombuffer(r.stdout, dtype="<i2").astype(np.float32) / 32768.0


def _abrir_whisper(WhisperModel, nombre, **kw):
    """El modelo desde el disco, sin preguntarle a internet: faster-whisper revisaba Hugging Face en cada arranque
    (una petición en el log cada vez) y con el Wi-Fi malo (una expo, un café) el oído tardaba en estar listo. Si
    todavía no está bajado, lo baja como siempre."""
    try:
        return WhisperModel(nombre, local_files_only=True, **kw)
    except TypeError:                                    # una versión vieja de faster-whisper sin ese parámetro
        return WhisperModel(nombre, **kw)
    except Exception as e:
        log.info("Whisper %s no está bajado todavía (%s): lo bajo", nombre, e)
        return WhisperModel(nombre, **kw)


def cargar_whisper(cfg):
    """Carga Whisper una sola vez (GPU si se puede). Regresa el modelo."""
    global _whisper, DISPOSITIVO
    with _whisper_lock:
        if _whisper is not None:
            return _whisper
        from faster_whisper import WhisperModel
        elegido = cfg.get("modelo_whisper", "auto")
        if os.environ.get("ONIX_NUBE"):                # en el servidor (sin GPU) va el que mejor sale en tiempo
            elegido = cfg.get("modelo_whisper_nube") or os.environ.get("ONIX_WHISPER") or "auto"
        t0 = time.time()
        if hay_gpu():
            try:
                nombre = "large-v3-turbo" if elegido == "auto" else elegido
                modelo = _abrir_whisper(WhisperModel, nombre, device="cuda", compute_type="float16")
                list(modelo.transcribe(np.zeros(TASA, dtype=np.float32), language="es")[0])
                _whisper = modelo
                DISPOSITIVO = f"GPU ({nombre})"
                log.info("Whisper %s en GPU (%.1f s para cargar)", nombre, time.time() - t0)
                return _whisper
            except Exception as e:
                log.warning("Whisper no pudo usar la GPU, uso CPU: %s", e)
        nombre = "small" if elegido == "auto" else elegido
        # Antes usaba TODOS los núcleos: cada vez que transcribía (y el oído lo hace cada pocos segundos con cualquier
        # ruido) la compu se quedaba sin un núcleo libre para dibujar la isla y la gomita daba tirones. Se dejan
        # libres al menos dos (en el servidor de la nube no hay pantalla: ahí sí todos).
        n = os.cpu_count() or 4
        hilos = n if os.environ.get("ONIX_NUBE") else max(2, min(6, n - 2))
        _whisper = _abrir_whisper(WhisperModel, nombre, device="cpu", compute_type="int8", cpu_threads=hilos)
        DISPOSITIVO = f"CPU ({nombre})"
        log.info("Whisper %s en CPU con %s hilos (%.1f s para cargar)", nombre, hilos, time.time() - t0)
        return _whisper


# ================================================================ Whisper en la nube (Groq) con respaldo local
def _llave_groq():
    llave = os.environ.get("GROQ_API_KEY", "").strip()
    if not llave:
        try:
            llave = (rutas.DATOS / "groq.key").read_text(encoding="utf-8").strip()
        except OSError:
            llave = ""
    return llave


def _groq(audio_int16, llave, modelo="whisper-large-v3-turbo"):
    """Manda el audio (PCM 16 kHz) a Groq y regresa el texto. Truena si algo falla (para usar el respaldo)."""
    import io
    import uuid
    import wave
    import urllib.request
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(TASA)
        w.writeframes(np.asarray(audio_int16, dtype="<i2").tobytes())
    limite = uuid.uuid4().hex
    partes = []
    for k, v in (("model", modelo), ("language", "es"), ("response_format", "json"), ("temperature", "0")):
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="voz.wav"\r\n'
                  f"Content-Type: audio/wav\r\n\r\n".encode() + buf.getvalue() + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    req = urllib.request.Request("https://api.groq.com/openai/v1/audio/transcriptions", data=b"".join(partes),
                                 method="POST", headers={"Authorization": f"Bearer {llave}",
                                                         "Content-Type": f"multipart/form-data; boundary={limite}",
                                                         "User-Agent": "onix/1"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return (json.loads(r.read()).get("text") or "").strip()


def transcribir_sin_oido(audio_int16, cfg):
    """Para cuando no hay micrófono de la PC (Ónix en la nube): Groq si hay llave, si no o si falla, Whisper aquí."""
    t0 = time.time()
    llave = _llave_groq() if os.environ.get("ONIX_NUBE") else ""
    if llave:
        try:
            texto = _groq(audio_int16, llave)
            log.info("Whisper (Groq) %.2f s: %s", time.time() - t0, texto[:80])
            return texto
        except Exception as e:
            log.warning("Groq no pudo (%s): uso Whisper del servidor", e)
            t0 = time.time()
    audio = np.asarray(audio_int16).astype(np.float32) / 32768.0
    seg, _ = cargar_whisper(cfg).transcribe(audio, language="es", beam_size=1)
    texto = " ".join(s.text for s in seg).strip()
    log.info("Whisper (%s) %.2f s: %s", DISPOSITIVO, time.time() - t0, texto[:80])
    return texto


# ================================================================ Oído

_COLGADAS = {"y", "o", "con", "de", "del", "para", "por", "que", "a", "al", "en", "el", "la", "los", "las", "un", "una",
             "pero", "ademas", "tambien", "mas", "sin", "como", "cuando", "donde", "porque", "e", "u", "mi", "mis",
             "tu", "su", "le", "les", "me", "te", "se", "este", "esta", "ese", "esa", "entre", "hasta", "desde"}


def _limpiar_orden(texto, nombres):
    """Quita los "ónix" repetidos que se cuelan en la orden y el "Gracias." que Whisper inventa con silencio."""
    palabras = (texto or "").split()
    limpias = [p for p in palabras if normal(p.strip(" ,.!?¡¿")) not in nombres]
    t = " ".join(limpias).strip(" ,.")
    if len(t.split()) > 2:
        t = re.sub(r"[\s,.]*(gracias|muchas gracias)[.!]*$", "", t, flags=re.I).strip(" ,.")
    return t


def _a_medias(texto):
    """La orden quedó colgada: termina en "..." o en una palabra que pide algo después ("con", "y", "para")."""
    t = (texto or "").strip()
    if not t or len(t.split()) < 2:
        return False
    if t.endswith(("...", "…")):
        return True
    ultima = normal(t.rstrip(" ,.!?¡¿").split()[-1])
    return ultima in _COLGADAS or t.endswith(",")

class _MicrofonoMudo(Exception):
    """El micrófono dejó de mandar audio: hay que cerrarlo y abrirlo otra vez."""


class Oido(threading.Thread):
    """Escucha siempre. Cuando oye el nombre, graba la orden y la transcribe."""

    def __init__(self, cfg, al_estado, a_la_orden, palabras_extra=(), al_nivel=None, al_interrumpir=None, al_parar=None):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.al_estado = al_estado
        self.a_la_orden = a_la_orden
        self.al_interrumpir = al_interrumpir or (lambda: None)
        self.al_parar = al_parar or self.al_interrumpir
        self.nombres_lista = [cfg["nombre"], *cfg.get("palabras_activacion", [])]
        # cómo suele escribir Vosk "Ónix" (no lo tiene en su vocabulario y lo aproxima)
        self.nombres = {normal(p) for p in self.nombres_lista} | {"onix", "onyx", "onis", "unix", "onics", "onex",
                                                                 "onice", "onixs", "honix", "ponix", "nixon", "onixon", "monix"}
        self.parar = {normal(p) for p in ("para", "cancela", "cancelar", "detente", "alto", "stop",
                                          "callate", "olvidalo", "dejalo", "ya estuvo")}
        self.cola = queue.Queue()
        self.pausado = False
        self.silenciado = False  # mientras Ónix habla
        self.forzar = threading.Event()
        self.abortar = threading.Event()   # "Detener": corta la grabación a media
        self.escuchando_ahora = False
        self.piso_ruido = 300.0
        self._niveles = []                 # volumen de los últimos ~3 s, para saber cuánto ruido hay
        self.palabras_extra = palabras_extra
        self.al_nivel = al_nivel or (lambda n: None)
        # 0.8 s de silencio para cortar: con menos te cortaba cuando pausabas a pensar a media orden
        self.silencio_fin = max(0.8, float(cfg.get("silencio_fin", 0.8)))
        self.interrumpir_hablando = cfg.get("interrumpir_hablando", True)
        self.followup_seg = float(cfg.get("segundos_followup", 6))
        self._modo_followup = False
        self.alarma_sonando = False        # mientras suena una alarma: "ya", "para" o "pospón" sin decir el nombre
        self.al_alarma = None              # al_alarma("parar" | "posponer")
        self._pedido_grabar = None         # (evento, resultado, max_seg, silencio): grabar un audio largo (WhatsApp)
        self._pedido_dictado = None        # (al_texto, al_fin, max_min, espera): modo dictado
        self.vocabulario = []              # nombres de tus proyectos: pista para que Whisper los oiga bien
        self.sin_nombre = False            # la última orden llegó por "Ónix" pero Whisper no oyó el nombre
        self.grabadora = None              # grabadora.put mientras grabas una clase o junta
        try:
            import webrtcvad
            self.vad = webrtcvad.Vad(int(cfg.get("vad_agresividad", 2)))
        except Exception as e:
            log.warning("Sin detector de voz WebRTC (%s), uso volumen", e)
            self.vad = None

    def whisper(self):
        return cargar_whisper(self.cfg)

    def transcribir(self, audio_int16, pista=None):
        """pista: lo que Whisper debe tomar como contexto. Sin pista: la de órdenes (nombres de apps, proyectos y
        contactos); en el dictado, lo último que dictaste (así sigue la frase con buena puntuación)."""
        audio = audio_int16.astype(np.float32) / 32768.0
        if pista is None:
            pista = (f"{self.cfg['nombre']}, abre Gmail, Instagram, YouTube, WhatsApp, Spotify, Claude, Claude Code, "
                     f"Visual Studio Code. Pon una alarma, un timer, dale play, pausa, sube el volumen, mándale mensaje a. ")
            if self.vocabulario:
                pista += ", ".join(self.vocabulario) + ". "
            pista += ", ".join(self.palabras_extra)
        t0 = time.time()
        segmentos, _ = self.whisper().transcribe(
            audio, language="es", beam_size=1, temperature=0, initial_prompt=pista,
            condition_on_previous_text=False, without_timestamps=True)
        crudo = " ".join(s.text for s in segmentos if not segmento_falso(s)).strip()
        texto = quitar_bucles(crudo)
        try:                                          # modo privado: lo que oyó no queda en el log
            from nucleo import privado as _pv
            _pv.anotar(texto)
        except Exception:
            pass
        log.info("Whisper %.2f s (%.1f s de audio): %s", time.time() - t0, len(audio) / TASA, texto[:200])
        if crudo and not texto:
            log.info("Whisper inventó texto con ruido (lo ignoro): %s", crudo[:80])
        return texto

    # ------------------------------------------------------------ audio
    def _callback(self, datos, frames, tiempo, estado):
        b = bytes(datos)
        self.cola.put(b)
        self._t_audio = time.monotonic()
        self._bloques = getattr(self, "_bloques", 0) + 1
        if self._bloques % 400 == 0:       # de vez en cuando: ¿el oído sí está atendiendo lo que llega?
            self._vigilar_atasco()
        g = self.grabadora                 # grabando una clase: el mismo micro va también a la grabación
        if g is not None:
            g(b)

    @staticmethod
    def _rms(bloque):
        a = np.frombuffer(bloque, dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(a * a))) if a.size else 0.0

    def _hay_voz(self, bloque, nivel):
        umbral = max(450.0, self.piso_ruido * 2.5)
        if self.vad is not None and len(bloque) == BLOQUE * 2:
            try:
                return self.vad.is_speech(bloque, TASA) and nivel > self.piso_ruido * 1.3
            except Exception:
                pass
        return nivel > umbral

    def _es_nombre(self, texto, estricto=False):
        """¿Dijeron «Ónix»? Vosk no tiene la palabra y la aproxima: ahí vale el parecido (para oírte bien). Con
        estricto=True (lo que Whisper transcribió para confirmar) solo cuentan el nombre tal cual y sus escrituras
        de siempre, en las primeras palabras: así un video o un juego de fondo ya no lo despiertan."""
        palabras = normal(texto).replace(",", " ").replace(".", " ").split()
        if estricto:
            exactos = {normal(p) for p in self.nombres_lista} | {"onix", "onyx", "onics", "onis"}
            cab = palabras[:4] + [a + b for a, b in zip(palabras[:4], palabras[1:5]) if len(a) <= 3]
            return any(p.strip("!?¡¿") in exactos for p in cab)
        # cada palabra y cada par junto: Vosk a veces lo parte ("o nix", "on ix")
        candidatos = palabras + [a + b for a, b in zip(palabras, palabras[1:]) if len(a) <= 3]
        for palabra in candidatos:
            if palabra in self.nombres:
                return True
            if len(palabra) >= 4 and difflib.get_close_matches(palabra, self.nombres, n=1, cutoff=0.78):
                return True
        return False

    def _es_parar(self, texto):
        t = normal(texto)
        if t in self.parar:
            return True
        for p in t.split():
            if p in self.parar or p.startswith("cancel"):   # cancela, cancelar, cancelador... como lo oiga Whisper
                return True
        return False

    def _orden_de_alarma(self, texto):
        """Con la alarma sonando no hace falta decir el nombre: "ya", "apágala", "para" o "pospón"."""
        palabras = normal(texto).split()
        if any(p.startswith(("pospon", "aplaza", "posterg")) for p in palabras) or "minutos mas" in " ".join(palabras):
            return "posponer"
        if self._es_parar(texto) or any(p in ("ya", "basta", "apagala", "apaga", "despierto", "desperte", "listo",
                                              "silencio", "callate", "okay", "ok") for p in palabras):
            return "parar"
        return None

    def _despues_del_nombre(self, texto):
        """Quita el nombre y lo que venga antes, solo si está al principio ("oye Ónix, pon..."). Si "Ónix" sale más
        adelante ("mándame el PDF de demo Ónix") es parte de la orden y se deja la frase completa."""
        palabras = texto.split()
        for i, p in enumerate(palabras[:3]):
            limpia = normal(p)
            if limpia in self.nombres or difflib.get_close_matches(limpia, self.nombres, n=1, cutoff=0.8):
                return " ".join(palabras[i + 1:]).strip(" ,.!?¡¿")
        return texto.strip(" ,.!?¡¿")

    def grabar_libre(self, max_seg=90, silencio=2.2, espera=7):
        """Graba un mensaje largo (un audio de WhatsApp) hasta que te calles ~2 s. numpy int16 o None."""
        import threading as _t
        evento, resultado = _t.Event(), {}
        self._pedido_grabar = (evento, resultado, max_seg, silencio, espera)
        self.forzar.set()
        evento.wait(max_seg + espera + 15)
        return resultado.get("audio")

    def _grabar_orden(self, prefijo=None, max_seg=20, espera_inicio=5, silencio_fin=None, conf=None):
        """Graba hasta que te calles. prefijo: audio que ya se tenía (lo dicho con el nombre).
        Órdenes cortas cortan con ~0.8 s de silencio; si ya llevas hablando más de 4 s (una orden larga, como una
        compra o un viaje) espera 1.4 s, para no cortarte cuando pausas a pensar. Tope: 20 s."""
        silencio_fin = silencio_fin or self.silencio_fin
        largo = max(silencio_fin, 1.4)
        hablando = 0.0
        trozos = list(prefijo or [])
        hablo, silencio, inicio = bool(prefijo), 0.0, time.time()
        pico = max((self._rms(b) for b in trozos[-40:]), default=0.0)   # lo más fuerte que has dicho
        prendida = conf is None                # con confirmación pendiente, la isla no se mueve todavía
        while True:
            if self.abortar.is_set():
                self.al_nivel(0)
                return None
            if not prendida and conf.listo.is_set():
                if not conf.ok:
                    return None                # Whisper no oyó «Ónix»: se corta sin haberse prendido
                prendida = True
                self.al_estado("oyendo", None)
            try:
                bloque = self.cola.get(timeout=0.2)
            except queue.Empty:
                continue
            trozos.append(bloque)
            nivel = self._rms(bloque)
            if prendida:
                self.al_nivel(round(min(1.0, nivel / 3000), 2))
            voz = self._hay_voz(bloque, nivel)
            if voz and pico > 0 and nivel < pico * 0.2:
                voz = False                    # ruido de fondo parejo (música, ventilador): no es tu voz
            if voz:
                hablo, silencio = True, 0.0
                pico = max(pico, nivel)
                hablando += len(bloque) / 2 / TASA
            else:
                silencio += len(bloque) / 2 / TASA
            if not hablo and time.time() - inicio > espera_inicio:
                self.al_nivel(0)
                return None
            if hablo and silencio >= (largo if hablando > 4 else silencio_fin):
                break
            if time.time() - inicio > max_seg:
                break
        self.al_nivel(0)
        return np.frombuffer(b"".join(trozos), dtype=np.int16)

    class _Confirmacion:
        def __init__(self):
            self.listo, self.ok = threading.Event(), True

        def esperar(self, seg=6.0):
            if not self.listo.wait(seg):               # Whisper no alcanzó a revisar: antes se prendía de todos modos
                log.info("No alcancé a confirmar el nombre a tiempo: no me prendo")
                return False
            return self.ok

    def _confirmar_en_paralelo(self, bloques):
        c = self._Confirmacion()

        def trabajo():
            try:
                c.ok = self._confirmar_nombre(bloques)
            finally:
                c.listo.set()
        threading.Thread(target=trabajo, daemon=True).start()
        return c

    def _confirmar_nombre(self, bloques):
        """Vosk cree oír «Ónix» a cada rato (la tele, gente platicando, música). Antes de prenderse, Whisper revisa
        ese mismo pedazo de audio: si ahí no dice el nombre, no se activa ni cambia la isla."""
        if not bloques or self.cfg.get("confirmar_nombre") is False:
            return True
        try:
            audio = np.frombuffer(b"".join(bloques), dtype=np.int16)
            texto = self.transcribir(audio, pista="Conversación en español.")
        except Exception as e:
            log.warning("No pude confirmar el nombre: %s", e)
            return True
        if self._es_nombre(texto, estricto=True) and not parece_ingles(self._despues_del_nombre(texto)):
            return True
        log.info("Vosk creyó oír el nombre y Whisper no (no me prendo): %s", texto[:80] or "(nada)")
        return False

    def _sacar_cola(self):
        bloques = []
        while True:
            try:
                bloques.append(self.cola.get_nowait())
            except queue.Empty:
                return bloques

    def _vaciar(self):
        while not self.cola.empty():
            try:
                self.cola.get_nowait()
            except queue.Empty:
                break

    # ------------------------------------------------------------ dictado
    _FIN_DICTADO = {"ya", "listo", "ya termine", "termine", "termina", "fin", "para", "alto", "ya esta", "es todo",
                    "fin del dictado", "termina el dictado", "deja de dictar", "para de dictar", "ya no", "ya acabe"}

    def dictar(self, al_texto, al_fin, max_min=15, espera=25):
        """Escucha sin que digas "Ónix" y va mandando cada frase a al_texto(texto) hasta que digas "ya" (o te
        quedes callado `espera` s). al_texto puede regresar "fin" para terminar. Al acabar: al_fin(palabras, motivo)."""
        self._pedido_dictado = (al_texto, al_fin, max_min, espera)
        self.forzar.set()

    def _es_fin_dictado(self, texto):
        t = normal(texto)
        if self._es_nombre(texto):
            t = normal(self._despues_del_nombre(texto))
        return t in self._FIN_DICTADO

    def _dictado(self, al_texto, al_fin, max_min, espera):
        self.escuchando_ahora = True
        self.abortar.clear()
        fin_t, palabras, previo, motivo = time.time() + max_min * 60, 0, "", "silencio"
        time.sleep(0.4)                       # que la isla termine de decir "te escucho" antes de pintar
        try:
            while time.time() < fin_t:
                self.al_estado("oyendo", "Dictando… di «ya» para terminar")
                audio = self._grabar_orden(max_seg=45, espera_inicio=espera,
                                           silencio_fin=max(1.0, self.silencio_fin + 0.35))
                if self.abortar.is_set():
                    motivo = "cancelado"
                    break
                if audio is None:
                    break
                self.al_estado("pensando", "Dictando…")
                texto = self.transcribir(audio, pista=previo[-220:] or "Dictado en español, con puntuación.")
                texto = texto.strip()
                if not texto:
                    continue
                if self._es_fin_dictado(texto):
                    motivo = "ya"
                    break
                r = al_texto(texto)
                if r == "fin":
                    motivo = "mandado"
                    break
                if r == "comando":           # "punto y aparte", "borra eso": no es texto
                    continue
                previo = (previo + " " + texto)[-500:]
                palabras += len(texto.split())
            else:
                motivo = "tiempo"
        finally:
            self.escuchando_ahora = False
            self.abortar.clear()
            try:
                al_fin(palabras, motivo)
            except Exception as e:
                log.warning("Fin del dictado: %s", e)

    def escuchar_followup(self):
        """Abre el micrófono por unos segundos para que sigas sin repetir el nombre (tipo Meta glasses)."""
        self._modo_followup = True
        self.forzar.set()

    def cancelar_escucha(self):
        """Corta lo que esté grabando (segundo clic en Hablar). True si había algo que cortar."""
        if self.escuchando_ahora:
            self.abortar.set()
            return True
        return False

    def _atender(self, prefijo=None, espera=5.0, followup=False, conf=None):
        """Se activó. Si la orden viene pegada al nombre la toma de ahí; si no, espera a que hables.
        followup: Ónix te hizo una pregunta o acaba de contestar; se pone amarillo mientras espera."""
        self.abortar.clear()
        self.escuchando_ahora = True
        self._siguiendo = followup
        try:
            self._atender_adentro(prefijo, espera, conf)
        finally:
            self.escuchando_ahora = False
            self._siguiendo = False             # que la siguiente orden (del Pin, por ejemplo) no cuente como follow-up
            if self.abortar.is_set():
                self.abortar.clear()
                self._vaciar()
                self.al_estado("idle", None)

    def _empezar_verificacion(self, audio):
        """"Solo mi voz": en paralelo con Whisper revisa si la voz se parece a la tuya. Regresa una función que da
        True (eres tú), False (no eres tú) o None (no se puede saber: apagado, sin huella o muy poquita voz)."""
        if not self.cfg.get("solo_mi_voz") or audio is None or not getattr(self, "_vosk", None):
            return lambda: None
        from nucleo import huella as H
        datos = H.cargar()
        if not datos or not H.MODELO.exists():
            return lambda: None
        res = {}

        def trabajo():
            try:
                v, cuadros = H.vector(self._vosk, audio)
                if not v or cuadros < 80:                 # menos de ~1 s de voz: no alcanza para saber
                    return
                res["sim"] = H.coseno(v, datos["vector"])
            except Exception as e:
                log.warning("Huella de voz: %s", e)
        hilo = threading.Thread(target=trabajo, daemon=True)
        hilo.start()

        def resultado():
            hilo.join(4)
            if "sim" not in res:
                return None
            umbral = float(self.cfg.get("umbral_voz") or datos.get("umbral", 0.3))
            log.info("Voz: parecido %.2f con la tuya (umbral %.2f)", res["sim"], umbral)
            return res["sim"] >= umbral
        return resultado

    def _atender_adentro(self, prefijo, espera, conf=None):
        orden = ""
        self.sin_nombre = False
        verificar = lambda: None                   # noqa: E731
        if prefijo:
            if conf is None:
                self.al_estado("oyendo", None)
            audio = self._grabar_orden(prefijo=prefijo, conf=conf)
            if self.abortar.is_set():
                return
            if conf is not None and not conf.esperar():
                return                             # no era para Ónix: ni se prendió, se queda como estaba
            if audio is not None:
                verificar = self._empezar_verificacion(audio)
                self.al_estado("pensando", None)
                texto = self.transcribir(audio)
                # ¿de verdad dijiste "Ónix"? Si Whisper no oyó nada o no oyó el nombre, Vosk se confundió (un video,
                # alguien platicando): lo que se grabe después tampoco cuenta como que le hablaste a Ónix
                self.sin_nombre = not self._es_nombre(texto, estricto=True)
                palabras = texto.split()
                al_principio = any(self._es_nombre(p, estricto=True) for p in palabras[:3])
                if self.sin_nombre and conf is None:
                    # Vosk creyó oír «Ónix» pero Whisper no lo oyó por ningún lado (la tele, plática, ruido): ni se
                    # prende ni se queda escuchando. Antes con 1 a 3 palabras sí lo tomaba y se activaba por todo.
                    log.info("No me hablaban (Whisper no oyó «Ónix»): %s", texto[:80] or "(nada)")
                    self.al_estado("idle", None)
                    return
                if len(palabras) >= 4 and not al_principio:
                    # Vosk creyó oír «Ónix» pero Whisper oyó plática sin el nombre al principio (la tele, un video):
                    # no es para Ónix. Antes esa plática se volvía orden y hasta le contestaba.
                    log.info("No me hablaban (no dijeron «Ónix» al principio): %s", texto[:80])
                    self.al_estado("idle", None)
                    return
                orden = self._despues_del_nombre(texto)
        if len(orden) < 3:
            if getattr(self, "_siguiendo", False):
                log.info("Follow-up: micro abierto %.0f s", espera)
            self.al_estado("siguiendo" if getattr(self, "_siguiendo", False) else "escuchando", None)
            if not prefijo:
                self._vaciar()                     # que no grabe la cola de tu propio "Ónix" y se apague
            audio = self._grabar_orden(espera_inicio=espera)
            if self.abortar.is_set():
                return
            if audio is None:
                self.al_estado("idle", None)
                return
            verificar = self._empezar_verificacion(audio)
            self.al_estado("pensando", None)
            texto = self.transcribir(audio)
            orden = self._despues_del_nombre(texto) if self._es_nombre(texto) else texto.strip(" ,.!?¡¿")
            if len(orden) < 3 and not getattr(self, "_siguiendo", False) and not self.abortar.is_set():
                # oyó un pedacito ("y", tu mismo "Ónix"): una oportunidad más, todavía esperando tu orden
                self.al_estado("escuchando", None)
                otra = self._grabar_orden(espera_inicio=5.0)
                if otra is not None and not self.abortar.is_set():
                    self.al_estado("pensando", None)
                    texto = self.transcribir(otra)
                    orden = self._despues_del_nombre(texto) if self._es_nombre(texto) else texto.strip(" ,.!?¡¿")
        if self.abortar.is_set():
            return
        if len(orden) < 2:
            # en el follow-up lo normal es que no digas nada (o Whisper oiga "y"): que no tape la respuesta
            self.al_estado("idle", None if getattr(self, "_siguiendo", False) else "No te entendí")
            return
        orden = _limpiar_orden(orden, self.nombres)
        # ¿te quedaste a media frase pensando? ("...a las 3:15 con", "y además"): sigue escuchando y lo junta
        for _ in range(2):
            if not _a_medias(orden) or self.abortar.is_set():
                break
            log.info("Orden a medias, sigo escuchando: %s", orden[-60:])
            self.al_estado("escuchando", None)
            mas = self._grabar_orden(espera_inicio=4.0)
            if mas is None or self.abortar.is_set():
                break
            self.al_estado("pensando", None)
            resto = self.transcribir(mas).strip(" ,.!?¡¿")
            if not resto:
                break
            orden = f"{orden.rstrip(' .…')} {resto}"
        if self.abortar.is_set():
            return
        if verificar() is False:
            log.info("No es tu voz, no le hago caso: %s", orden[:80])
            self.al_estado("idle", "No reconocí tu voz")
            return
        self.a_la_orden(orden, "voz")

    def mic_mudo(self, ahora=None, limite=10.0):
        """El micrófono lleva más de 10 s sin mandar nada. En reposo manda un bloque varias veces por segundo, así
        que eso es que el sistema le cortó el audio (la compu durmió, cambió el dispositivo de entrada, se ahogó
        con otra tarea pesada). Pasó: Ónix seguía prendido pero no oía su nombre, y solo reiniciarlo lo arreglaba."""
        return (ahora if ahora is not None else time.monotonic()) - getattr(self, "_t_audio", 0.0) > limite

    def _vigilar_atasco(self, limite=2000):          # 2000 bloques de 30 ms: un minuto
        """Si se juntan muchos bloques sin atender, el oído está trabado en algo: se apunta en dónde (una vez por
        atasco) para poder arreglarlo, y se tira lo viejo para que no se coma la memoria."""
        n = self.cola.qsize()
        if n <= limite:
            self._atasco_dicho = False
            return False
        if not getattr(self, "_atasco_dicho", False):
            self._atasco_dicho = True
            import sys
            import traceback
            cuadro = sys._current_frames().get(self.ident)
            donde = " > ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_stack(cuadro)[-6:]) if cuadro else "?"
            log.warning("Oído: %d bloques sin atender, está trabado en %s", n, donde)
        while self.cola.qsize() > limite:
            try:
                self.cola.get_nowait()
            except queue.Empty:
                break
        return True

    def run(self):
        while True:
            try:
                self._run()
                return
            except _MicrofonoMudo:
                log.warning("Oído: el micrófono dejó de mandar audio, lo abro otra vez")
                time.sleep(2)
            except Exception as e:
                log.exception("Oído: %s", e)
                self.al_estado("triste", "No pude usar el micrófono, revisa onix.log")
                return

    def _run(self):
        import sounddevice as sd
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        modelo = Model(str(AQUI / "modelos" / "vosk-es"))
        self._vosk = modelo                  # también para la huella de voz ("solo mi voz")
        rec = KaldiRecognizer(modelo, TASA)
        # precarga de Whisper unos segundos después: importarlo traba un ratito a todo Python y, justo al arrancar, la
        # gomita aparecía a tirones. Si le hablas antes, se carga en ese momento como siempre.
        threading.Thread(target=lambda: (time.sleep(6), self.whisper()), daemon=True).start()

        self._t_audio = time.monotonic()
        with sd.RawInputStream(samplerate=TASA, blocksize=BLOQUE, dtype="int16", channels=1, callback=self._callback):
            log.info("Oído listo")
            enunciado = []
            while True:
                if self.forzar.is_set() and getattr(self, "_pedido_dictado", None):
                    self.forzar.clear()
                    pedido, self._pedido_dictado = self._pedido_dictado, None
                    self._vaciar()
                    enunciado = []
                    try:
                        self._dictado(*pedido)
                    finally:
                        rec.Reset()
                        self._vaciar()
                    continue
                if self.forzar.is_set() and self._pedido_grabar:
                    self.forzar.clear()
                    evento, resultado, max_seg, silencio, espera = self._pedido_grabar
                    self._pedido_grabar = None
                    self._vaciar()
                    enunciado = []
                    self.escuchando_ahora = True
                    self.abortar.clear()
                    try:
                        audio = self._grabar_orden(max_seg=max_seg, espera_inicio=espera, silencio_fin=silencio)
                        resultado["audio"] = None if self.abortar.is_set() else audio
                    finally:
                        self.escuchando_ahora = False
                        self.abortar.clear()
                        evento.set()
                        rec.Reset()
                        self._vaciar()
                    continue
                if self.forzar.is_set():
                    self.forzar.clear()
                    self._vaciar()
                    enunciado = []
                    rec.Reset()
                    fu = self._modo_followup
                    self._modo_followup = False
                    self._atender(espera=self.followup_seg if fu else 5.0, followup=fu)
                    continue
                try:
                    bloque = self.cola.get(timeout=0.3)
                except queue.Empty:
                    if self.mic_mudo():
                        raise _MicrofonoMudo()
                    continue
                if self.pausado:
                    enunciado = []
                    continue
                if self.silenciado:
                    # Ónix está hablando: escuchamos por si dices su nombre (para seguir) o "para/cancela" (para callarlo y ya)
                    if self.interrumpir_hablando:
                        fin = rec.AcceptWaveform(bloque)
                        t = json.loads(rec.Result() if fin else rec.PartialResult()).get("text" if fin else "partial", "")
                        if t and self._es_parar(t):
                            self.al_parar()            # calla y se queda quieto, sin ponerse a escuchar
                            rec.Reset()
                            self._vaciar()
                        elif t and self._es_nombre(t):
                            self.al_interrumpir()      # calla a Ónix y te escucha enseguida
                            rec.Reset()
                            self._vaciar()
                            self._atender()
                        elif fin:
                            rec.Reset()
                    enunciado = []
                    continue
                nivel = self._rms(bloque)
                # El piso de ruido sale de lo más bajito de los últimos ~3 s. Antes solo bajaba o subía poquito,
                # y si cambiabas a un micro con más ruido (el DJI) se quedaba abajo: todo parecía voz y cada
                # orden se grababa los 12 s completos.
                self._niveles.append(nivel)
                if len(self._niveles) > 100:
                    del self._niveles[:len(self._niveles) - 100]
                if len(self._niveles) >= 20 and len(self._niveles) % 5 == 0:
                    self.piso_ruido = max(60.0, float(np.percentile(self._niveles, 20)))
                enunciado.append(bloque)
                if len(enunciado) > 500:  # ~15 s
                    enunciado = enunciado[-500:]
                final = rec.AcceptWaveform(bloque)
                texto = json.loads(rec.Result() if final else rec.PartialResult()).get("text" if final else "partial", "")
                if final and texto and not self._es_nombre(texto) and any(
                        difflib.SequenceMatcher(None, w, "onix").ratio() >= 0.5 for w in normal(texto).split()):
                    log.info("Vosk oyó algo parecido al nombre (no lo tomé): %s", texto[:60])   # para afinar
                if texto and self.alarma_sonando and self.al_alarma:
                    accion = self._orden_de_alarma(texto)
                    if accion:
                        self.alarma_sonando = False
                        self.al_alarma(accion)
                        enunciado = []
                        rec.Reset()
                        self._vaciar()
                        continue
                if texto and self._es_nombre(texto):
                    # oyó el nombre. ¿Ya venía la orden pegada, o solo te dijo el nombre?
                    resto = self._despues_del_nombre(texto)
                    prefijo = enunciado[-100:] if len(resto) >= 3 else None
                    lo_dicho = enunciado[-100:]
                    enunciado = []
                    # Graba desde ya y, al mismo tiempo, Whisper revisa si de verdad dijeron «Ónix». La isla se prende
                    # hasta que lo confirma (si no, ni se mueve) y no se pierde nada de lo que sigues diciendo.
                    self._atender(lo_dicho, espera=7.0, conf=self._confirmar_en_paralelo(lo_dicho))
                    rec.Reset()
                    self._vaciar()
                elif final:
                    enunciado = []


# ================================================================ Voz

FRASES_COMUNES = ["Listo", "Va", "Dime", "Ok, no le muevo", "No te entendí", "No te entendí, ¿me lo repites?"]


class Voz:
    """Lee en voz alta. Voces neuronales de Microsoft (necesitan internet); sin internet, la de Windows.

    Dos hilos: uno prepara el audio de cada frase y otro lo reproduce, así la siguiente frase ya está
    lista cuando termina la actual. Las frases cortas se guardan para sonar al instante la próxima vez.
    """

    def __init__(self, oido=None, cfg=None, al_terminar=None):
        cfg = cfg if cfg is not None else {}
        self.cfg = cfg                       # el mismo dict de Ónix: la clave de Azure se ve aquí en cuanto la pones
        self.oido = oido
        self.al_terminar = al_terminar or (lambda: None)
        self.voz = cfg.get("voz", "es-MX-DaliaNeural")
        self.velocidad = cfg.get("velocidad_voz", "+8%")
        self.carpeta = Path.home() / ".onix" / "voz"
        self.cache = self.carpeta / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self.textos = queue.Queue()
        self.audios = queue.Queue()
        self.pendientes = 0
        self._lock = threading.Lock()
        self.detener_flag = threading.Event()
        self.mudo = False
        self.activo = True        # si está en False, Ónix escucha pero no habla
        self.alias_actual = None

    def start(self):
        threading.Thread(target=self._sintetizar, daemon=True).start()
        threading.Thread(target=self._reproducir_cola, daemon=True).start()
        threading.Thread(target=self._precalentar, daemon=True).start()
        TTS.preparar(self.voz, self.cfg)

    def decir(self, texto, forzar=False):
        """forzar=True: lo dice aunque Ónix esté en mudo (le hiciste una pregunta)."""
        texto = _para_decir(texto)
        if not texto or self.mudo or not (self.activo or forzar):
            return
        self.detener_flag.clear()
        with self._lock:
            self.pendientes += 1
            if self.oido:
                self.oido.silenciado = True
        self.textos.put(texto)

    def detener(self):
        """Calla a Ónix ahora mismo y descarta lo que iba a decir (para interrumpirlo al hablarle)."""
        self.mudo = True
        self.detener_flag.set()
        for q in (self.textos, self.audios):
            while True:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
        if self.alias_actual:
            try:
                if sys.platform == "darwin":                 # en la Mac es el proceso de afplay / say
                    self.alias_actual.terminate()
                else:
                    import ctypes
                    ctypes.windll.winmm.mciSendStringW(f"stop {self.alias_actual}", None, 0, 0)
            except Exception:
                pass
        with self._lock:
            self.pendientes = 0
            if self.oido:
                self.oido.silenciado = False

    def reanudar(self):
        """Vuelve a permitir que hable (al empezar una orden nueva)."""
        self.mudo = False
        self.detener_flag.clear()

    # ------------------------------------------------------------ síntesis
    def _ruta_cache(self, texto, familia=None):
        # las de Microsoft (por Azure o Edge) suenan igual y comparten caché; las de Piper van aparte
        otra = "" if (familia or TTS.familia(self.cfg)) == "ms" else "|" + TTS.ETIQUETA_PIPER
        clave = hashlib.sha1(f"{self.voz}|{self.velocidad}|{texto}{otra}".encode("utf-8")).hexdigest()[:20]
        return self.cache / f"{clave}.mp3"

    async def _edge(self, texto, ruta):
        import edge_tts
        if ruta.exists():  # otro hilo ya lo dejó en el cache
            return
        tmp = ruta.with_suffix(f".{time.time_ns()}.part")  # único, para que dos síntesis no choquen
        with open(tmp, "wb") as f:
            async for trozo in edge_tts.Communicate(texto, self.voz, rate=self.velocidad).stream():
                if trozo["type"] == "audio":
                    f.write(trozo["data"])
        if tmp.stat().st_size == 0:
            tmp.unlink()
            raise RuntimeError("audio vacío")
        try:
            tmp.replace(ruta)
        except OSError:
            if not ruta.exists():  # otro hilo ganó la carrera; úsalo
                raise
            try:
                tmp.unlink()
            except OSError:
                pass

    def _preparar(self, bucle, texto):
        """Regresa (ruta, borrar_despues) o (None, None) si no se pudo."""
        corta = len(texto) <= 80
        ruta = self._ruta_cache(texto) if corta else self.carpeta / f"{time.time_ns()}.mp3"
        if corta and ruta.exists():
            return ruta, False
        t0 = time.time()
        if not corta:
            motor = TTS.a_archivo(texto, ruta, self.voz, self.velocidad, self.cfg)
        else:                                  # se guarda con la voz que de veras salió (no la que se esperaba)
            datos, motor = TTS.mp3(texto, self.voz, self.velocidad, self.cfg)
            ruta = self._ruta_cache(texto, "piper" if motor == "piper" else "ms")
            tmp = ruta.with_suffix(f".{time.time_ns()}.part")
            tmp.write_bytes(datos)
            os.replace(tmp, ruta)
        log.info("Voz lista en %.2f s (%s): %s", time.time() - t0, motor, texto[:40])
        return ruta, not corta

    def _sintetizar(self):
        bucle = asyncio.new_event_loop()
        while True:
            texto = self.textos.get()
            if self.detener_flag.is_set():
                continue
            # a veces Microsoft rechaza una sola petición (403) o tarda: se reintenta antes de cambiar de voz,
            # para que Ónix no suene de repente con otra
            ruta = None
            for intento in range(3):
                try:
                    ruta, borrar = self._preparar(bucle, texto)
                    break
                except Exception as e:
                    log.warning("Voz neuronal falló (intento %d): %s", intento + 1, str(e)[:120])
                    if self.detener_flag.is_set():
                        break
                    time.sleep(0.4 * (intento + 1))
            if self.detener_flag.is_set():
                continue
            if ruta:
                self.audios.put(("mp3", ruta, borrar))
            else:
                log.warning("Sin voz neuronal, uso la de Windows")
                self.audios.put(("windows", texto, False))

    def _precalentar(self):
        bucle = asyncio.new_event_loop()
        for frase in FRASES_COMUNES:
            try:
                if not self._ruta_cache(frase).exists():
                    self._preparar(bucle, frase)
            except Exception:
                return  # sin internet, no insiste

    # ------------------------------------------------------------ reproducción
    def _reproducir_cola(self):
        try:
            import comtypes
            comtypes.CoInitialize()
        except Exception:
            pass
        while True:
            tipo, dato, borrar = self.audios.get()
            salta = self.detener_flag.is_set()
            try:
                if not salta:
                    if tipo == "mp3":
                        self._mci(dato)
                    else:
                        self._windows(dato)
            except Exception as e:
                log.warning("Voz: %s", e)
            finally:
                if borrar:
                    try:
                        Path(dato).unlink()
                    except OSError:
                        pass
                with self._lock:
                    self.pendientes = max(0, self.pendientes - 1)
                    if self.pendientes == 0 and not self.detener_flag.is_set():
                        threading.Timer(0.25, self._soltar_micro).start()

    def _soltar_micro(self):
        with self._lock:
            if self.pendientes != 0:
                return
            if self.oido:
                self.oido.silenciado = False
        if not self.mudo:
            self.al_terminar()  # terminó de hablar; app decide si abre el micro para un follow-up

    def _mci(self, ruta):
        if sys.platform == "darwin":
            return self._en_la_mac(lambda: MAC.reproducir(ruta))
        import ctypes
        winmm = ctypes.windll.winmm
        alias = f"onix{time.time_ns() % 1000000}"
        buf = ctypes.create_unicode_buffer(256)
        if winmm.mciSendStringW(f'open "{ruta}" type mpegvideo alias {alias}', buf, 255, 0):
            raise RuntimeError("no pude abrir el audio")
        self.alias_actual = alias
        try:
            winmm.mciSendStringW(f"play {alias}", buf, 255, 0)  # sin 'wait', para poder cortarlo
            while not self.detener_flag.is_set():
                winmm.mciSendStringW(f"status {alias} mode", buf, 255, 0)
                if buf.value != "playing":
                    break
                time.sleep(0.04)
        finally:
            winmm.mciSendStringW(f"stop {alias}", None, 0, 0)
            winmm.mciSendStringW(f"close {alias}", None, 0, 0)
            self.alias_actual = None

    def _en_la_mac(self, arrancar):
        """Reproduce con un proceso de la Mac (afplay o say) y lo corta si le hablas encima."""
        proc = arrancar()
        self.alias_actual = proc
        try:
            while proc.poll() is None:
                if self.detener_flag.is_set():
                    proc.terminate()
                    break
                time.sleep(0.04)
        finally:
            self.alias_actual = None

    def _windows(self, texto):
        if sys.platform == "darwin":                         # sin internet: la voz de la Mac (Paulina)
            return self._en_la_mac(lambda: MAC.decir(texto))
        self._windows_sapi(texto)

    @staticmethod
    def _windows_sapi(texto):
        # respaldo sin internet: primero una voz de hombre en español de México (Raúl), que es la que más se parece
        # a la de siempre; esas viven en las voces «OneCore» de Windows, que SAPI no lista solo
        try:
            import comtypes.client as cc
            cat = cc.CreateObject("SAPI.SpObjectTokenCategory")
            cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
            fichas = cat.EnumerateTokens()
            voces = [fichas.Item(i) for i in range(fichas.Count)]
            nombre = lambda t: (t.GetDescription() or "").lower()
            elegida = next((t for pref in ("raul", "raúl", "jorge", "pablo") for t in voces if pref in nombre(t)), None)
            if elegida is not None:
                voz = cc.CreateObject("SAPI.SpVoice")
                voz.Voice = elegida
                voz.Rate = 1
                voz.Speak(texto)
                return
        except Exception as e:
            log.info("Voz de respaldo OneCore: %s", e)
        import pyttsx3
        motor = pyttsx3.init()
        for v in motor.getProperty("voices"):
            ident = (v.id + " " + v.name).lower()
            if "es-mx" in ident or "sabina" in ident or "spanish" in ident or "español" in ident:
                motor.setProperty("voice", v.id)
                break
        motor.setProperty("rate", 185)
        motor.say(texto)
        motor.runAndWait()
        motor.stop()
