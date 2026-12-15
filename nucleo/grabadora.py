"""Grabar y resumir clases y juntas: "Ónix, graba la clase de IoT" ... "Ónix, ya terminó la clase".

Mientras graba:
- Tu micrófono (lo que se dice en el salón, o tú en la llamada), tomado del mismo micro con el que Ónix te oye.
- Lo que suena en tu PC (Zoom, Teams, Meet, un video), con el "loopback" de Windows (PyAudioWPatch).
- En la isla sale un puntito rojo con el tiempo. Se para sola a las 4 h.

Al terminar (todo en segundo plano):
1. Junta las dos pistas y las transcribe en tu PC con Whisper (no gasta Claude).
2. Haiku saca el resumen, los puntos clave con su término en negritas, pendientes y fechas, con tu estilo.
3. Guarda todo en Escritorio\\Ónix\\Clases y juntas\\<fecha> - <título>\\: Resumen.docx (formato limpio, títulos
   negros), Transcripción.txt y el audio (.ogg, chiquito).
4. Te avisa en la isla y te deja el Word en la app.

Si no se puede usar el audio de la PC, graba solo el micro y te lo dice.
"""
import json
import logging
import os
import queue
import re
import shutil
import sys
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

log = logging.getLogger("onix")


def _error_corto(e):
    """El error en palabras para la app (el detalle técnico se queda en el log)."""
    t = str(e or "")
    if "CUDA" in t or "cublas" in t.lower() or "out of memory" in t.lower():
        return "La tarjeta de video no pudo con la transcripción"
    if "Claude" in t or "jarvis" in t.lower() or "timeout" in t.lower():
        return "Claude no contestó a tiempo para hacer las notas"
    if "Invalid data" in t or "decod" in t.lower() or "av." in t:
        return "No pude abrir el audio, puede que el archivo esté dañado"
    return "Algo falló procesando la grabación"
TASA = 16000
TEMP = Path.home() / ".onix" / "grabando"

SISTEMA_RESUMEN = """Eres quien le toma los apuntes a «USUARIO_LARGO» a partir de la transcripción automática de una clase o una
junta. La transcripción puede traer errores de Whisper: entiende por contexto, no inventes nada que no se haya dicho.

La transcripción puede venir en inglés o en alemán: tus apuntes van siempre en español, y un término técnico se queda
en su idioma original cuando así se usa.

Escribe en español de México, natural, como lo escribiría él: dentro de un párrafo las ideas van con comas y el punto
al final del párrafo, nada de punto y coma, guiones largos ni frases de relleno, que no suene a IA.

Respondes SOLO con un JSON válido, sin texto antes ni después, con esta forma:
{"titulo": "corto y concreto, p. ej. «Protocolos MQTT y CoAP» (sin la palabra clase ni la fecha)",
 "tipo": "clase" | "junta" | "otro",
 "resumen": "2 a 4 párrafos separados por \\n\\n con lo importante",
 "puntos": [{"tema": "término o idea en 1-5 palabras", "detalle": "una o dos frases"}],
 "pendientes": [{"que": "tarea, entrega o acuerdo", "cuando": "fecha u hora si se dijo, si no vacío"}],
 "fechas": [{"que": "examen, entrega, junta...", "cuando": "lo que se dijo"}],
 "dudas": ["algo que quedó sin resolver o que no se entendió en la grabación"],
 "preguntas": [{"pregunta": "tipo examen, máximo 250 caracteres", "opciones": ["4 opciones de máximo 90 caracteres"],
                "correcta": 0, "explicacion": "por qué, máximo 180 caracteres"}],
 "repaso": "unas 400 palabras para escucharse camino a la escuela: lo importante explicado en orden, con ejemplos cortos, y
            al final las 3 cosas que no se pueden olvidar; solo párrafos, sin listas ni símbolos"}
Listas vacías si no hay. Máximo 12 puntos. Si es clase, 8 preguntas de repaso (cambia la posición de la correcta) y el
repaso; si es junta u otra cosa, preguntas vacías y repaso vacío."""


def _rms_activo(x):
    """Volumen de las partes con sonido (para emparejar el micro con el audio de la PC)."""
    if x.size == 0:
        return 0.0
    bloques = x[: len(x) // 1600 * 1600].reshape(-1, 1600)
    if not len(bloques):
        return float(np.sqrt(np.mean(x ** 2)))
    r = np.sqrt(np.mean(bloques ** 2, axis=1))
    activos = r[r > max(1e-3, np.percentile(r, 60) * 0.5)]
    return float(np.mean(activos)) if activos.size else 0.0


PARCIAL = "transcripcion_parcial.json"
PARCIAL_CADA = 20          # segundos entre guardadas de lo que va transcrito


IDIOMAS = ("es", "en", "de")        # los que Ónix sabe transcribir tal cual se hablaron
NOMBRE_IDIOMA = {"es": "español", "en": "inglés", "de": "alemán"}


def detectar_idioma(modelo, audio, permitidos=IDIOMAS, tasa=TASA):
    """En qué idioma se habló la grabación. Antes Whisper iba forzado a español y una clase en inglés salía traducida a
    medias. Oye hasta cinco ventanas de 30 s repartidas en el audio (no solo el arranque, que suele ser ruido o saludos
    en otro idioma), suma lo que Whisper cree en cada una y se queda con el más votado de los permitidos."""
    largo = len(audio)
    ventana = 30 * tasa
    if largo < 2 * tasa:
        return permitidos[0]
    n = max(1, min(5, largo // ventana))
    votos = {}
    for i in range(n):
        ini = int((largo - ventana) * (i + 0.5) / n) if largo > ventana else 0
        try:
            _l, _p, todos = modelo.detect_language(audio=audio[ini:ini + ventana], vad_filter=True)
        except Exception as e:
            log.debug("Grabadora: no pude detectar el idioma de una ventana: %s", e)
            continue
        for lengua, prob in todos or ():
            if lengua in permitidos:
                votos[lengua] = votos.get(lengua, 0.0) + float(prob)
    return max(votos, key=votos.get) if votos else permitidos[0]


def idioma_de(cfg, modelo, audio, carpeta=None):
    """El idioma con el que se transcribe: el que fijaste en Ajustes o, en automático, el detectado. Se apunta en la
    carpeta para que una transcripción que sigue después de un reinicio no cambie de idioma a la mitad."""
    fijo = str(cfg.get("idioma_grabaciones", "auto") or "auto").lower()
    if fijo in IDIOMAS:
        return fijo
    nota = Path(carpeta) / "idioma.txt" if carpeta else None
    try:
        if nota and nota.read_text(encoding="utf-8").strip() in IDIOMAS:
            return nota.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    idioma = detectar_idioma(modelo, audio)
    try:
        if nota:
            nota.write_text(idioma, encoding="utf-8")
    except OSError:
        pass
    return idioma


def latir(grabadora, trabajo, ultima, cada=300, reportar=None, dormir=time.sleep):
    """Mientras se procesa una grabación de la app, cada 5 minutos se repite a la nube en qué etapa va. Separar las
    voces de una clase de dos horas y media tarda más de una hora sin avisar nada, y la nube, al no saber de ella
    en 15 minutos, la daba por perdida y la mandaba otra vez: se hacía dos veces y tardaba el doble."""
    if not trabajo:
        return None
    ficha = object()
    grabadora._latido = ficha

    def ciclo():
        while grabadora._latido is ficha and ultima.get("e") not in ("listo", "error"):
            dormir(cada)
            if grabadora._latido is ficha and ultima.get("e") not in ("listo", "error"):
                try:
                    (reportar or __import__("nucleo.trabajos_cel", fromlist=["x"]).sigo)(trabajo, ultima["e"], ultima.get("pct"))
                except Exception as e:
                    log.debug("Grabadora: no pude avisar que sigo: %s", e)
    threading.Thread(target=ciclo, daemon=True, name="grabadora-latido").start()
    return ficha


def notas_de_la_anterior(gid, fila=None):
    """Las notas (título, resumen, capítulos...) de la grabación que se está volviendo a transcribir, o None."""
    try:
        if fila is None:
            from nucleo import biblioteca as BI
            fila = BI._fila(gid)[0]
        datos = json.loads((Path(fila["carpeta"]) / "datos.json").read_text(encoding="utf-8")) if fila else None
    except Exception as e:
        log.debug("Grabadora: no pude leer las notas de la anterior: %s", e)
        return None
    if not isinstance(datos, dict) or not (datos.get("resumen") or datos.get("titulo")):
        return None
    for k in ("fotos", "sin_notas", "sin_notas_motivo"):          # lo que es de esa carpeta, no de las notas
        datos.pop(k, None)
    datos["notas_de_antes"] = True
    return datos


def datos_de_otra_vez(carpeta, trabajo, pedir=None):
    """Lo que trae un trabajo de «Volver a transcribir» (la fecha original de la grabación, su plantilla, de dónde
    venía y a cuál reemplaza). Viaja en el trabajo de la nube, no en la petición; se apunta en la carpeta para que un
    reinicio a media transcripción no lo pierda. {} si es una grabación normal."""
    nota = Path(carpeta) / "otra_vez.json"
    try:
        return json.loads(nota.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    if not trabajo:
        return {}
    try:
        if pedir is None:
            from nucleo import eventos as EV
            pedir = lambda clave: EV.compartido(clave, espera=6)    # noqa: E731
        v = pedir("trabajo:" + str(trabajo)) or {}
    except Exception as e:
        log.debug("Grabadora: no pude leer el trabajo %s: %s", trabajo, e)
        return {}
    if not isinstance(v, dict) or not v.get("otra_vez"):
        return {}
    otra = {k: v[k] for k in ("reemplaza", "inicio_original", "plantilla_original", "origen_original") if v.get(k)}
    try:
        nota.write_text(json.dumps(otra), encoding="utf-8")
    except OSError:
        pass
    return otra


def guardar_parcial(carpeta, duracion, segmentos, hasta):
    """Lo transcrito hasta ahora, para seguir ahí si Ónix se reinicia. Se escribe aparte y se cambia de un jalón."""
    ruta = Path(carpeta) / PARCIAL
    try:
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps({"duracion": round(float(duracion), 2), "hasta": round(float(hasta), 2),
                                   "segmentos": segmentos}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, ruta)
    except OSError as e:
        log.debug("Grabadora: no pude guardar el avance de la transcripción: %s", e)


def leer_parcial(carpeta, duracion):
    """(segmentos, hasta) de una transcripción que se quedó a medias con ESTE audio; ([], 0.0) si no hay o no sirve."""
    try:
        d = json.loads((Path(carpeta) / PARCIAL).read_text(encoding="utf-8"))
        segmentos, hasta = d["segmentos"], float(d["hasta"])
        if abs(float(d["duracion"]) - float(duracion)) > 1 or not 0 < hasta <= duracion + 1 or not isinstance(segmentos, list):
            return [], 0.0
        if any(not isinstance(x, dict) or "texto" not in x or float(x["fin"]) > hasta + 1 for x in segmentos):
            return [], 0.0
        return segmentos, min(hasta, float(duracion))
    except (OSError, ValueError, KeyError, TypeError):
        return [], 0.0


def mezclar(mic, sis, objetivo=0.08):
    """Junta las dos pistas a volumen parejo. La que viene casi en silencio no se suma (no mete ruido)."""
    n = max([len(p) for p in (mic, sis) if p is not None] or [0])
    salida = np.zeros(n, dtype=np.float32)
    for pista in (mic, sis):
        if pista is None or not len(pista):
            continue
        v = _rms_activo(pista)
        if v < 2e-3:
            continue
        g = min(8.0, objetivo / v)
        salida[: len(pista)] += pista * g
    pico = float(np.max(np.abs(salida))) if n else 0.0
    if pico > 0.98:
        salida *= 0.98 / pico
    return salida


def _mmss(seg):
    seg = int(seg)
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _json_de(texto):
    texto = (texto or "").strip()
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto)
    try:
        return json.loads(texto)
    except Exception:
        m = re.search(r"\{.*\}", texto, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                pass
    return None


class Grabadora:
    def __init__(self, cerebro):
        self.c = cerebro
        self.activa = None
        self._parar = threading.Event()
        self._hilos = []
        try:
            from nucleo import nube_grabaciones as NG
            NG.arrancar()                                   # tus grabaciones iguales en la PC y en la nube
        except Exception as e:
            log.warning("Grabaciones a la nube: %s", e)
        t = threading.Timer(90, self.reintentar)           # lo que se quedó sin resumir (un error, se apagó la PC)
        t.daemon = True
        t.start()

    def reintentar(self):
        """Resume otra vez las grabaciones que se quedaron en ~/.onix/grabando. Cada una se intenta una vez:
        si vuelve a fallar se marca con no_se_pudo.txt y ya no se toca (el audio sigue ahí)."""
        try:
            carpetas = sorted(d for d in TEMP.iterdir() if d.is_dir()) if TEMP.exists() else []
        except OSError:
            return
        for d in carpetas:
            if self.activa and Path(self.activa["carpeta"]) == d:
                continue
            mic = d / "mic.wav"
            if not mic.exists() or time.time() - mic.stat().st_mtime < 300:
                continue
            try:
                marca = d / "no_se_pudo.txt"
                if marca.exists() and int(marca.read_text(encoding="utf-8").split()[0]) >= 3:
                    continue                                 # ya se intentó 3 veces: no darle vueltas
            except (OSError, ValueError, IndexError):
                pass
            m = re.search(r"(\d{8}-\d{6})", d.name)
            try:
                inicio = datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").timestamp() if m else mic.stat().st_mtime
            except ValueError:
                inicio = mic.stat().st_mtime
            if d.name.startswith("cel-") and self._mandar_fuera(d):
                continue
            log.info("Grabadora: vuelvo a resumir %s", d.name)
            self._procesar({"carpeta": d, "inicio": inicio, "nombre": ""}, "cel")

    def _mandar_fuera(self, d):
        """En tu PC: una grabación del cel o de Drive que se quedó a medias (se apagó la PC) ya no se resume aquí, se
        manda a la nube para que la haga tu Mac o la nube. True si se fue (su carpeta queda en grabando_enviadas)."""
        try:
            if os.environ.get("ONIX_NUBE") or sys.platform != "win32" or \
                    str(self.c.cfg.get("grabaciones_en") or "mac").lower() == "pc":
                return False
            from nucleo import nube_grabaciones as NG
            nombre = ""
            try:
                nombre = (d / "nombre.txt").read_text(encoding="utf-8").strip()
            except OSError:
                pass
            if not NG.mandar_a_resumir((d / "mic.wav").read_bytes(), "audio/wav", nombre or "Grabación"):
                return False
            enviadas = TEMP.parent / "grabando_enviadas"
            enviadas.mkdir(parents=True, exist_ok=True)
            d.rename(enviadas / d.name)
            log.info("Grabadora: %s se fue a resumir a la nube", d.name)
            return True
        except Exception as e:
            log.warning("Grabadora: no pude mandar %s a la nube: %s", d.name, e)
            return False

    # ------------------------------------------------------------ empezar
    def empezar(self, nombre="", origen="voz"):
        if self.activa:
            return f"Ya estoy grabando desde hace {int((time.time() - self.activa['inicio']) // 60)} min"
        carpeta = TEMP / datetime.now().strftime("%Y%m%d-%H%M%S")
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = (nombre or "").strip()
        self._parar.clear()
        self.activa = {"inicio": time.time(), "nombre": nombre, "carpeta": carpeta, "origen": origen,
                       "sistema": None, "mic_propio": False}
        self._cola_mic = queue.Queue()
        self._hilos = [threading.Thread(target=self._escribir_mic, daemon=True),
                       threading.Thread(target=self._grabar_sistema, daemon=True)]
        oido = getattr(self.c, "oido", None)
        if oido is not None:
            oido.grabadora = self._cola_mic.put             # mismo micro con el que Ónix te oye
        else:
            self._hilos.append(threading.Thread(target=self._mic_propio, daemon=True))
            self.activa["mic_propio"] = True
        for h in self._hilos:
            h.start()
        maximo = float(self.c.cfg.get("grabar_max_horas", 4)) * 3600
        self._limite = threading.Timer(maximo, lambda: self.activa and self.terminar("auto"))
        self._limite.daemon = True
        self._limite.start()
        self.c.puente.enviar(tipo="grabando", desde=self.activa["inicio"], nombre=nombre)
        log.info("Grabando %s", nombre or "(sin nombre)")
        que = f"la {nombre}" if re.match(r"(?:clase|junta|reuni)", nombre.lower()) else (nombre or "")
        return f"Grabando{' ' + que if que else ''}. Cuando acabe dime «ya terminó la clase»"

    # ------------------------------------------------------------ fotos del pizarrón
    def foto(self, ruta, texto_ocr=""):
        """Una foto que mandas mientras grabas (pizarrón, diapositiva): se guarda con el segundo en que llegó y su
        texto entra a las notas como una marca."""
        if not self.activa:
            return None
        en = max(0.0, time.time() - self.activa["inicio"])
        d = Path(self.activa["carpeta"]) / "fotos"
        d.mkdir(parents=True, exist_ok=True)
        destino = d / f"{int(en):06d}.jpg"
        try:                                        # sin datos ocultos (ubicación, cel, hora): solo la imagen
            from PIL import Image, ImageOps
            with Image.open(ruta) as img:
                limpia = ImageOps.exif_transpose(img).convert("RGB")
                limpia.save(destino, "JPEG", quality=88)
            Path(ruta).unlink(missing_ok=True)
        except Exception as e:
            log.warning("Foto de clase sin limpiar: %s", e)
            shutil.move(str(ruta), destino)
        nota = "foto del pizarrón" + (": " + " ".join(texto_ocr.split())[:300] if texto_ocr.strip() else "")
        guardar_marca(self.activa["carpeta"], en, nota, "foto")
        return f"Guardé la foto en tu grabación, en el {_mmss(en)}"

    # ------------------------------------------------------------ marcas
    def marcar(self, nota="", origen="voz"):
        """«Marca esto»: guarda el segundo en que vas para que el resumen le dé prioridad a ese momento."""
        if not self.activa:
            return None
        en = max(0.0, time.time() - self.activa["inicio"] - 3)     # 3 s antes: lo dices justo después de oírlo
        guardar_marca(self.activa["carpeta"], en, nota, origen)
        return f"Marcado en el {_mmss(en)}" + (f": {nota}" if nota else "")

    # ------------------------------------------------------------ pistas
    def _escribir_mic(self):
        ruta = self.activa["carpeta"] / "mic.wav"
        with wave.open(str(ruta), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(TASA)
            while not self._parar.is_set() or not self._cola_mic.empty():
                try:
                    w.writeframes(self._cola_mic.get(timeout=0.5))
                except queue.Empty:
                    continue

    def _mic_propio(self):
        """Si la voz de Ónix está apagada, abre el micro él mismo."""
        try:
            import sounddevice as sd
            with sd.RawInputStream(samplerate=TASA, blocksize=1600, dtype="int16", channels=1,
                                   callback=lambda d, f, t, s: self._cola_mic.put(bytes(d))):
                self._parar.wait()
        except Exception as e:
            log.warning("Grabadora, micro: %s", e)

    def _dispositivo_loopback(self, p, pa):
        try:
            return p.get_default_wasapi_loopback()
        except Exception:
            pass
        wasapi = p.get_host_api_info_by_type(pa.paWASAPI)
        bocina = p.get_device_info_by_index(wasapi["defaultOutputDevice"])
        if bocina.get("isLoopbackDevice"):
            return bocina
        for lb in p.get_loopback_device_info_generator():
            if bocina["name"] in lb["name"]:
                return lb
        return None

    def _grabar_sistema(self):
        """Lo que suena en la PC. WASAPI no manda nada cuando hay silencio: esos huecos se rellenan con ceros
        según el reloj, para que la pista quede alineada con la del micro."""
        a = self.activa
        try:
            import pyaudiowpatch as pa
        except ImportError:
            a["sistema"] = "sin PyAudioWPatch"
            log.warning("Grabadora: sin PyAudioWPatch, solo grabo el micro")
            return
        p = pa.PyAudio()
        cola = queue.Queue()
        flujo = None
        try:
            dev = self._dispositivo_loopback(p, pa)
            if not dev:
                a["sistema"] = "sin loopback"
                return
            tasa, canales = int(dev["defaultSampleRate"]), max(1, int(dev["maxInputChannels"]))

            def cb(datos, n, info, estado):
                cola.put((time.time(), datos, n))
                return (None, pa.paContinue)

            flujo = p.open(format=pa.paInt16, channels=canales, rate=tasa, input=True,
                           input_device_index=dev["index"], frames_per_buffer=tasa // 10, stream_callback=cb)
            a["sistema"] = dev.get("name", "PC")
            log.info("Grabadora: audio de la PC de %s (%d Hz, %d canales)", a["sistema"], tasa, canales)
            escritos = 0
            with wave.open(str(a["carpeta"] / "sistema.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(tasa)

                def ceros(n):
                    while n > 0:
                        k = min(n, tasa)
                        w.writeframes(b"\x00\x00" * k)
                        n -= k

                while not self._parar.is_set():
                    try:
                        t, datos, n = cola.get(timeout=0.5)
                    except queue.Empty:
                        debe = int((time.time() - a["inicio"] - 0.4) * tasa)
                        if debe > escritos:
                            ceros(debe - escritos)
                            escritos = debe
                        continue
                    empieza = int((t - a["inicio"]) * tasa) - n
                    if empieza > escritos + tasa // 5:
                        ceros(empieza - escritos)
                        escritos = empieza
                    x = np.frombuffer(datos, dtype=np.int16)
                    if canales > 1:
                        x = x[: len(x) // canales * canales].reshape(-1, canales).mean(axis=1).astype(np.int16)
                    w.writeframes(x.tobytes())
                    escritos += len(x)
        except Exception as e:
            a["sistema"] = f"error: {e}"
            log.warning("Grabadora, audio de la PC: %s", e)
        finally:
            try:
                if flujo:
                    flujo.stop_stream()
                    flujo.close()
            except Exception:
                pass
            p.terminate()

    # ------------------------------------------------------------ terminar
    def terminar(self, origen="voz"):
        a = self.activa
        if not a:
            return "No estaba grabando"
        self.activa = None
        oido = getattr(self.c, "oido", None)
        if oido is not None:
            oido.grabadora = None
        self._parar.set()
        try:
            self._limite.cancel()
        except Exception:
            pass
        for h in self._hilos:
            h.join(timeout=5)
        a["fin"] = time.time()
        minutos = max(1, int(round((a["fin"] - a["inicio"]) / 60)))
        self.c.puente.enviar(tipo="grabando", desde=None)
        sistema_ok = a.get("sistema") and not str(a["sistema"]).startswith(("sin ", "error"))
        self.c.tarea_inicio("Resumen de tu grabación")
        threading.Thread(target=self._procesar, args=(a, origen), daemon=True).start()
        extra = "" if sistema_ok else " (solo del micro: no pude grabar el audio de la PC)"
        return f"Listo, grabé {minutos} min{extra}. Te aviso cuando tenga el resumen"

    # ------------------------------------------------------------ procesar
    def _procesar(self, a, origen):
        titulo_tarea = "Tu grabación"
        try:
            resultado = self._procesar_adentro(a, origen)
        except Exception as e:
            log.exception("Grabadora: %s", e)
            try:
                from nucleo import trabajos_cel as TC
                TC.reportar(a.get("trabajo"), "error", 0, error=_error_corto(e), etapa_fallo=getattr(self, "_etapa", ""))
            except Exception:
                pass
            marca = Path(a["carpeta"]) / "no_se_pudo.txt"
            try:
                intentos = int((marca.read_text(encoding="utf-8").split()[0:1] or ["0"])[0]) + 1 if marca.exists() else 1
            except (OSError, ValueError):
                intentos = 1
            try:
                marca.write_text(f"{intentos} {e}", encoding="utf-8")
            except OSError:
                pass
            # el detalle técnico va al log; a ti solo lo que importa
            if intentos < 3:
                resultado = ("No pude hacer el resumen de tu grabación. El audio está a salvo y lo vuelvo a "
                             "intentar la próxima vez que arranque Ónix.")
            else:
                resultado = ("Ya intenté 3 veces el resumen de tu grabación y no sale. El audio está a salvo en tu PC, "
                             "en .onix\\grabando; avísale a Claude para revisarlo.")
        if a.get("origen") == "pin":                          # la grabaste en el Pin: ahí mismo te avisa que ya quedó
            try:
                pin = getattr(self.c, "pin", None)
                if pin:
                    pin.mostrar("texto", titulo="Grabación", texto=str(resultado)[:300], segundos=15)
            except Exception as e:
                log.debug("Grabadora, avisar en el Pin: %s", e)
        self.c.tarea_fin(titulo_tarea, resultado, origen)

    def _procesar_adentro(self, a, origen):
        from nucleo import acciones as A
        from nucleo import notas as NT
        from nucleo import trabajos_cel as TC
        from nucleo import voz as V
        carpeta = a["carpeta"]
        if not a.get("trabajo") and (Path(carpeta) / "trabajo.txt").exists():   # reintento tras reiniciar Ónix
            try:
                a["trabajo"] = (Path(carpeta) / "trabajo.txt").read_text(encoding="utf-8").strip()
            except OSError:
                pass

        otra = datos_de_otra_vez(carpeta, a.get("trabajo"))    # «Volver a transcribir»: su fecha, plantilla y origen
        if otra.get("inicio_original"):
            a["inicio"] = float(otra["inicio_original"])
        if otra.get("plantilla_original") and not a.get("plantilla"):
            a["plantilla"] = otra["plantilla_original"]

        ultima = {"e": "transcribiendo", "pct": 30}

        def etapa(e, pct=None, **k):                  # para la barra de la app (si la grabación vino de ahí)
            self._etapa = e
            ultima.update(e=e, pct=pct)
            TC.reportar(a.get("trabajo"), e, pct, **k)
        latir(self, a.get("trabajo"), ultima)
        etapa("transcribiendo", 30)
        # no el decode_audio de faster-whisper: le pasa a PyAV metadata_errors y las versiones nuevas ya no lo aceptan
        mic = V.decodificar_audio(carpeta / "mic.wav", TASA) if (carpeta / "mic.wav").exists() else None
        sis = None
        if (carpeta / "sistema.wav").exists() and (carpeta / "sistema.wav").stat().st_size > 10_000:
            sis = V.decodificar_audio(carpeta / "sistema.wav", TASA)
        audio = mezclar(mic if mic is not None else np.zeros(0, np.float32), sis)
        duracion = len(audio) / TASA
        if duracion < 5 or float(np.max(np.abs(audio))) < 1e-3:
            shutil.rmtree(carpeta, ignore_errors=True)       # vacía: no hay nada que guardar ni reintentar
            etapa("error", 0, error="El audio salió vacío, sin sonido", reintentar=False)
            return "La grabación salió vacía (sin sonido); revisa tu micrófono"

        # 1) transcribir (en tu PC)
        # Sin poner a Ónix en «trabajando»: resumir una grabación es trabajo de fondo. Antes la isla y los ojos del Pin
        # se quedaban pensando los minutos que tardaba, como si te estuviera atendiendo a ti. El avance se ve en
        # Grabaciones de la app (su barra) y en la isla como «1 trabajo en curso»; al terminar, avisa.
        modelo = V.cargar_whisper(self.c.cfg)
        gpu = V.DISPOSITIVO.startswith("GPU")
        materia = materia_de(self.c.cfg, a["inicio"], a.get("nombre", ""))
        vocabulario = vocabulario_de(self.c.cfg, a.get("nombre", ""), materia)
        para_whisper = audio
        if self.c.cfg.get("limpiar_ruido", True):           # el original se guarda tal cual; esto es solo para Whisper
            try:
                para_whisper = quitar_ruido(audio, TASA)
            except Exception as e:
                log.warning("Grabadora: no pude quitar el ruido (%s), transcribo el audio tal cual", e)
        corregir = self.c.cfg.get("corregir_transcripcion", True)
        from nucleo import pulir as PU
        # Si Ónix se reinició a media transcripción (una actualización, un corte), sigue donde iba: antes una clase de
        # hora y media volvía a empezar de cero con cada reinicio y parecía que no acababa nunca.
        segmentos, desde = leer_parcial(carpeta, duracion)
        avance = int(desde / max(1, duracion) * 100)
        t0 = time.time()
        if desde:
            log.info("Grabadora: sigo la transcripción desde el minuto %d (%d segmentos ya hechos)", desde // 60, len(segmentos))
        resto = para_whisper[int(desde * TASA):]
        segmentos_w = ()
        # La transcripción va en el idioma en que se habló (español, inglés o alemán); el resumen sale en español.
        idioma = idioma_de(self.c.cfg, modelo, para_whisper, carpeta)
        log.info("Grabadora: la transcribo en %s", NOMBRE_IDIOMA.get(idioma, idioma))
        # la pista en español («Clase. ...») jalaba a Whisper a escribir en español: en otro idioma van solo los términos
        pista = ((a.get("nombre") or "Clase") + ". " + vocabulario).strip() if idioma == "es" else vocabulario.strip()
        if len(resto) >= TASA * 2:
            segmentos_w, _info = modelo.transcribe(
                resto, language=idioma, task="transcribe", beam_size=5 if gpu else 2, vad_filter=True,
                condition_on_previous_text=False, word_timestamps=corregir,   # cada palabra con qué tan seguro estaba
                initial_prompt=pista or None)
        guardado = time.time()
        for s in segmentos_w:
            fin = float(s.end) + desde
            if not V.segmento_falso(s):
                texto = V.quitar_bucles(s.text.strip())
                if texto:
                    segmentos.append({"inicio": round(float(s.start) + desde, 2), "fin": round(fin, 2), "texto": texto,
                                      "dudas": PU.dudosas_de(s) if corregir else []})
            if time.time() - guardado >= PARCIAL_CADA:
                guardar_parcial(carpeta, duracion, segmentos, fin)
                guardado = time.time()
            pct = int(fin / max(1, duracion) * 100)
            if pct >= avance + 10:
                avance = pct
                log.debug("Grabadora: transcribiendo, %d%%", pct)
            etapa("transcribiendo", 30 + min(100, pct) * 0.45)
        guardar_parcial(carpeta, duracion, segmentos, duracion)      # completa: si falla lo que sigue, esto ya no se repite
        log.info("Grabadora: %d min transcritos en %.0f s (%s, %s)", (duracion - desde) // 60, time.time() - t0,
                 V.DISPOSITIVO, "desde cero" if not desde else f"seguí desde el minuto {int(desde // 60)}")
        original = PU.sin_dudas(segmentos)          # como la oyó Whisper: para «Ver original» y «Pulir otra vez»
        if corregir:
            n = PU.por_vocabulario(segmentos, vocabulario)
            log.info("Grabadora: %d palabras dudosas, %d corregidas con el vocabulario de la materia",
                     sum(len(x.get("dudas") or []) for x in segmentos) + n, n)
        huellas = {}
        from nucleo import hablantes as HB
        etapa("voces", 75)
        if segmentos and HB.disponible(self.c.cfg):
            t1 = time.time()
            try:
                huellas = HB.poner(segmentos, audio, mic, sis)
                log.info("Grabadora: %d voces separadas en %.0f s", len(huellas), time.time() - t1)
            except Exception as e:
                log.warning("Separar quién habla: %s", e)
                poner_hablantes(segmentos, mic, sis)
        else:
            poner_hablantes(segmentos, mic, sis)
        del mic, sis
        transcripcion = "\n".join(f"[{_mmss(x['inicio'])}]{' ' + x['hablante'] + ':' if x.get('hablante') else ''} "
                                  f"{x['texto']}" for x in segmentos)
        if not transcripcion.strip():
            transcripcion = "(Whisper no entendió nada en la grabación)"

        # 2) todas las notas en UNA llamada barata (resumen, capítulos, mapas, preguntas, tarjetas, repaso)
        #    la plantilla: la que pediste, o la de tu materia, o la que dijiste al empezar, o la que escoja la IA
        datos, porque = None, "La pediste tú"
        plantilla = a.get("plantilla")
        if not plantilla:
            plantilla, porque = NT.elegir(a.get("nombre", ""), materia, segmentos, self.c.jarvis,
                                          self.c.cfg.get("plantilla_con_ia", True))
        marcas = leer_marcas(carpeta)
        etapa("resumiendo", 80)
        if segmentos and self.c.jarvis and sum(len(x["texto"].split()) for x in segmentos) >= 8:   # si no se dijo nada, ni le pregunta
            dudas = PU.para_claude(segmentos, NT.renglones(segmentos)) if corregir else ""
            datos, plantilla = NT.generar(self.c.jarvis, segmentos, duracion, a.get("nombre", ""), plantilla,
                                          self.c.cfg.get("modelo_resumenes", "haiku"), marcas=marcas,
                                          cuando=a["inicio"], dudas=dudas)
            if datos and datos.get("_correcciones"):
                n = PU.aplicar(segmentos, datos.pop("_correcciones"), NT.renglones(segmentos))
                log.info("Grabadora: %d correcciones de Claude en la transcripción", n)
        if isinstance(datos, dict):
            datos.pop("_correcciones", None)
        if not datos and otra.get("reemplaza") and segmentos:
            # «Volver a transcribir» y las notas nuevas no salieron: se queda con las que ya tenía (son del mismo
            # audio, sus minutos siguen valiendo) en vez de quedar como «Grabación» sin nada
            datos = notas_de_la_anterior(otra["reemplaza"])
            if datos:
                log.warning("Grabadora: las notas nuevas no salieron, se queda con las de la anterior")
        segmentos = PU.sin_dudas(segmentos)
        transcripcion = "\n".join(f"[{_mmss(x['inicio'])}]{' ' + x['hablante'] + ':' if x.get('hablante') else ''} "
                                  f"{x['texto']}" for x in segmentos) or transcripcion

        if isinstance(datos, dict) and datos.get("pendientes") and not datos.get("notas_de_antes"):
            try:                                      # los pendientes de la junta, a la ficha de su proyecto (si existe)
                from nucleo import vida as V
                n = V.desde_grabacion(a.get("nombre", "") or datos.get("titulo", ""), datos)
                if n:
                    log.info("Grabadora: %d pendientes a la ficha del proyecto", n)
            except Exception as e:
                log.debug("vida: %s", e)
        # 3) guardar en Escritorio\Ónix\Clases y juntas (todo en formatos abiertos: tu carpeta es la fuente)
        cuando = datetime.fromtimestamp(a["inicio"])
        titulo = (datos or {}).get("titulo") or a.get("nombre") or "Grabación"
        etapa("guardando", 92, titulo=titulo)
        destino = A.carpeta_onix("Clases y juntas") / A.nombre_archivo(f"{cuando:%Y-%m-%d %H.%M} - {titulo}", 90)
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "Transcripción.txt").write_text(transcripcion, encoding="utf-8")
        (destino / "segmentos.json").write_text(json.dumps(segmentos, ensure_ascii=False), encoding="utf-8")
        if [x["texto"] for x in original] != [x["texto"] for x in segmentos]:
            for o, x in zip(original, segmentos):     # con quién habla, igual que la corregida
                if x.get("hablante"):
                    o["hablante"] = x["hablante"]
            (destino / "segmentos_whisper.json").write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")
        else:                                         # al volver a transcribir en la misma carpeta: que no quede la de antes
            (destino / "segmentos_whisper.json").unlink(missing_ok=True)
        if huellas:                                   # para reconocer esas voces la próxima vez que les pongas nombre
            (destino / "voces.json").write_text(json.dumps(huellas), encoding="utf-8")
        nombre_audio = guardar_audio(audio, destino / "Audio")
        fotos = []
        if (carpeta / "fotos").is_dir():                # las fotos del pizarrón que mandaste mientras grababa
            (destino / "Fotos").mkdir(exist_ok=True)
            for f in sorted((carpeta / "fotos").iterdir()):
                try:
                    shutil.copy2(f, destino / "Fotos" / f.name)
                    fotos.append({"en": int(f.stem) if f.stem.isdigit() else 0, "archivo": f.name})
                except OSError as e:
                    log.warning("Foto de la grabación: %s", e)
        del audio
        meta = {"grabada_como": a.get("nombre", ""), "plantilla": plantilla, "plantilla_porque": porque,
                "marcas_tuyas": marcas, "fotos": fotos, "inicio": a["inicio"],
                "duracion": round(duracion, 1), "audio": nombre_audio,
                "materia": materia,
                "origen": otra.get("origen_original") or (
                    "pin" if str(carpeta.name).startswith("pin-") else "iphone" if str(carpeta.name).startswith("cel-") else "pc")}
        (destino / "datos.json").write_text(json.dumps({**(datos or {}), **meta}, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        try:
            aprender_vocabulario(materia, datos)               # la próxima clase de esta materia sale mejor escrita
        except Exception as e:
            log.debug("vocabulario: %s", e)
        docx = destino / "Resumen.docx"
        hacer_word(docx, titulo, cuando, duracion, datos, transcripcion, a.get("nombre", ""))
        shutil.rmtree(carpeta, ignore_errors=True)
        try:
            from nucleo import biblioteca as BI
            BI.indexar(destino)
        except Exception as e:
            log.warning("Biblioteca: %s", e)

        # 4) que ya se vea en la app del cel (en la PC: copiarla a la nube ahora, no en un rato) y luego avisar
        gid = None
        try:
            from nucleo import biblioteca as BI
            gid = BI._id(destino)
        except Exception:
            pass
        if a.get("trabajo"):
            try:
                from nucleo import nube_grabaciones as NG
                from nucleo import eventos as EV
                if not os.environ.get("ONIX_NUBE"):
                    etapa("guardando", 96, titulo=titulo)
                    subio = False
                    if sys.platform == "win32" and EV.nube_por_ssh():
                        subio = NG.sincronizar(avisar=lambda *_: None) is not None
                    if not subio:                           # la Mac, las PCs de clientes, o el SSH falló: por HTTPS
                        subio = NG.subir_http(destino)
                    if not subio:
                        log.warning("Grabación: no pude subirla a la nube, la vuelvo a intentar en el siguiente repaso")
            except Exception as e:
                log.warning("Grabación a la nube: %s", e)
        # por qué no hay notas: no se dijo nada que resumir, o Claude no contestó
        poco = sum(len(x["texto"].split()) for x in segmentos) < 8
        sin_motivo = "" if datos else ("sin_voz" if poco else "claude")
        etapa("listo", 100, titulo=titulo, gid=gid, duracion=round(duracion, 1), inicio=a["inicio"], notas=bool(datos),
              sin_notas=sin_motivo, **({"reemplaza": otra["reemplaza"]} if otra.get("reemplaza") else {}))
        if datos:
            corto = (datos.get("resumen") or "").split("\n\n")[0][:900]
            pend = [p.get("que", "") + (f" ({p['cuando']})" if p.get("cuando") else "") for p in (datos.get("pendientes") or [])][:5]
            texto = f"{titulo}\n\n{corto}" + ("\n\nPendientes:\n" + "\n".join(f"- {p}" for p in pend) if pend else "")
            self.c.puente.enviar(tipo="estado", valor="feliz", texto=texto)
        if self.c.cel and self.c.cel.mi_chat:
            nota = f"{titulo}, {int(duracion // 60)} min"
            if datos and datos.get("pendientes"):
                nota += "\nPendientes: " + "; ".join(p.get("que", "") for p in datos["pendientes"][:4])
            nota += "\nMapa, tarjetas y transcripción en Grabaciones de la app."
            self.c.cel.mandar_archivo(docx, nota)
            con_dia = [f for f in (datos or {}).get("fechas") or [] if f.get("fecha")]
            if con_dia:                                   # las fechas que se dijeron, listas para tu calendario
                try:
                    from nucleo import biblioteca as BI
                    ics = destino / "Fechas.ics"
                    ics.write_text(BI.calendario_ics({"id": re.sub(r"\W+", "", destino.name)[:30], "titulo": titulo,
                                                      "materia": materia, "datos": datos}), encoding="utf-8")
                    lista = "\n".join(f"- {f['que']}: {f['fecha']}{' ' + f['hora'] if f.get('hora') else ''}" for f in con_dia[:6])
                    self.c.cel.mandar_archivo(ics, f"Se dijeron estas fechas, abre el archivo para pasarlas a tu calendario:\n{lista}")
                except Exception as e:
                    log.warning("Fechas al calendario: %s", e)
        try:
            from nucleo import nube_grabaciones as NG
            NG.ya()                                         # que salga en la app del cel sin esperar
            from nucleo import eventos as EV
            if not a.get("trabajo") and not os.environ.get("ONIX_NUBE") and not (sys.platform == "win32" and EV.nube_por_ssh()):
                threading.Thread(target=NG.subir_http, args=(destino,), daemon=True).start()
        except Exception:
            pass
        sin = "" if datos else (" (sin notas: casi no se oye nada que resumir)" if sin_motivo == "sin_voz"
                                else " (sin notas: Claude no contestó, va la transcripción)")
        log.info("Grabadora: guardado en %s (%s)", destino, nombre_audio)
        return f"Listo{sin}, quedó en Grabaciones: {titulo}"


VOCABULARIO = Path.home() / ".onix" / "vocabulario.json"


def _leer_vocabulario():
    try:
        return json.loads(VOCABULARIO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def vocabulario_de(cfg, nombre="", materia=""):
    """Palabras para que Whisper las escriba bien: las tuyas (Ajustes), las de todas las clases y las de esta
    materia, que salen de cómo se llama la grabación o de tu calendario a esa hora (~/.onix/vocabulario.json)."""
    palabras = list(cfg.get("vocabulario") or [])
    extra = _leer_vocabulario()
    palabras += extra.get("_todas", [])
    n = f"{nombre} {materia}".lower()
    for m, lista in extra.items():
        if m != "_todas" and m.lower() in n:
            palabras += lista if isinstance(lista, list) else []
    vistos = []
    for p in palabras:
        if p and p not in vistos:
            vistos.append(p)
    return ", ".join(vistos[:60])


def aprender_vocabulario(materia, datos, maximo=60):
    """Junta los términos de cada clase (temas del mapa y puntos clave) en el vocabulario de su materia. Así Whisper
    aprende "sustitución trigonométrica" o "ESP32" de tus propias clases, sin que se lo escribas."""
    materia = (materia or "").strip()
    if not materia or not isinstance(datos, dict):
        return
    nuevos = []
    mapa = datos.get("mapa") or {}
    def hijos(nodo):
        for h in (nodo.get("ramas") or nodo.get("hijos") or []):
            if isinstance(h, dict):
                yield h.get("nombre") or h.get("tema") or ""
                yield from hijos(h)
    nuevos.append(mapa.get("tema") or "")
    nuevos += list(hijos(mapa))
    nuevos += [p.get("tema", "") for p in (datos.get("puntos") or []) if isinstance(p, dict)]
    limpios = []
    for t in nuevos:
        t = re.sub(r"\s+", " ", str(t)).strip(" .,:;")
        if 3 <= len(t) <= 40 and len(t.split()) <= 4 and not re.fullmatch(r"[\d\s.,:/-]+", t):
            limpios.append(t)
    if not limpios:
        return
    voc = _leer_vocabulario()
    lista = [x for x in (voc.get(materia) or []) if x not in limpios]
    voc[materia] = (limpios + lista)[:maximo]               # lo más reciente primero
    VOCABULARIO.parent.mkdir(parents=True, exist_ok=True)
    VOCABULARIO.write_text(json.dumps(voc, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Vocabulario de %s: %d palabras", materia, len(voc[materia]))


def quitar_ruido(audio, tasa=16000, bloque_seg=60):
    """Limpia el ruido parejo (ventilador, aire, zumbido) antes de transcribir: resta espectral suave con el ruido
    medido en las partes más calladas de cada minuto, y quita lo que está debajo de 80 Hz. Sin librerías extra."""
    x = np.asarray(audio, dtype=np.float32)
    if x.size < tasa:
        return x
    n_fft, salto = 512, 256
    ventana = np.hanning(n_fft).astype(np.float32)
    corte = int(80 * n_fft / tasa)                       # los bins de abajo de 80 Hz
    salida = np.zeros_like(x)
    pesos = np.zeros_like(x)
    paso = bloque_seg * tasa
    for ini in range(0, x.size, paso):
        trozo = x[max(0, ini - n_fft): min(x.size, ini + paso + n_fft)]
        base = max(0, ini - n_fft)
        if trozo.size < n_fft:
            salida[base:base + trozo.size] += trozo
            pesos[base:base + trozo.size] += 1
            continue
        nf = 1 + (trozo.size - n_fft) // salto
        idx = np.arange(n_fft)[None, :] + salto * np.arange(nf)[:, None]
        cuadros = trozo[idx] * ventana
        esp = np.fft.rfft(cuadros, axis=1)
        mag = np.abs(esp)
        ruido = np.percentile(mag, 15, axis=0)            # el piso de cada frecuencia en este minuto
        ganancia = np.clip(1.0 - 1.6 * ruido / (mag + 1e-9), 0.18, 1.0)
        ganancia[:, :corte] = 0.05
        limpio = np.fft.irfft(esp * ganancia, n=n_fft, axis=1).astype(np.float32) * ventana
        for k in range(nf):                               # se vuelve a armar traslapando los cuadros
            a = base + k * salto
            salida[a:a + n_fft] += limpio[k]
            pesos[a:a + n_fft] += ventana ** 2
    pesos[pesos < 1e-6] = 1.0
    y = salida / pesos
    pico = float(np.max(np.abs(y))) or 1.0
    return (y * min(1.0, 0.95 / pico)).astype(np.float32)


def poner_hablantes(segmentos, mic, sis):
    """Sin modelos extra: si hubo audio de la PC (una llamada o clase en línea), cada frase es tuya si se oyó más en
    tu micro, o de la llamada si se oyó más en la PC. En persona (solo micro) no se etiqueta."""
    if sis is None or mic is None or not len(sis) or float(np.max(np.abs(sis))) < 0.01:
        return
    def rms(x):
        return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0
    for s in segmentos:
        a, b = int(s["inicio"] * TASA), int(s["fin"] * TASA)
        m, p = rms(mic[a:b]), rms(sis[a:b])
        if m < 1e-4 and p < 1e-4:
            continue
        s["hablante"] = "Tú" if m > p * 1.4 else "Llamada"


def guardar_marca(carpeta, en, nota="", origen=""):
    ruta = Path(carpeta) / "marcas.json"
    marcas = leer_marcas(carpeta)
    marcas.append({"en": round(float(en), 1), "nota": (nota or "").strip()[:200], "de": origen})
    ruta.write_text(json.dumps(marcas, ensure_ascii=False), encoding="utf-8")


def leer_marcas(carpeta):
    try:
        m = json.loads((Path(carpeta) / "marcas.json").read_text(encoding="utf-8"))
        return [x for x in m if isinstance(x, dict) and isinstance(x.get("en"), (int, float))]
    except Exception:
        return []


def materia_de(cfg, inicio, nombre=""):
    """La materia: lo que dijiste al grabar ("la clase de IoT") o la clase que tenías en tu calendario a esa hora."""
    m = re.search(r"(?:clase|materia|junta|reuni[oó]n)\s+(?:de|del|con)\s+(.+)", nombre or "", re.I)
    if m:
        return m.group(1).strip()[:60]
    try:
        from datetime import timedelta
        from nucleo import google as G
        if G.calendario_conectado(cfg):
            ini = datetime.fromtimestamp(inicio).astimezone()
            for e in G.eventos(cfg, ini - timedelta(minutes=20), ini + timedelta(minutes=20)):
                if not e["todo_el_dia"] and e["inicio"] <= ini + timedelta(minutes=20) and (e["fin"] or ini) >= ini:
                    return e["titulo"][:60]
    except Exception as e:
        log.debug("materia por calendario: %s", e)
    return ""


def guardar_audio(audio, base):
    """El audio en .ogg (Opus, ~15 MB por hora); si no se puede, .m4a; y si no, .wav. Regresa el nombre."""
    import av
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    for ext, codec, opciones in ((".ogg", "libopus", {"b": "32000"}), (".m4a", "aac", {"b": "48000"})):
        ruta = base.with_suffix(ext)
        try:
            with av.open(str(ruta), "w") as cont:
                st = cont.add_stream(codec, rate=TASA if codec != "aac" else TASA)
                try:
                    st.layout = "mono"
                except Exception:
                    pass
                try:
                    st.bit_rate = int(opciones["b"])
                except Exception:
                    pass
                paso = TASA * 10
                for i in range(0, len(pcm), paso):
                    trozo = pcm[i:i + paso].reshape(1, -1)
                    marco = av.AudioFrame.from_ndarray(trozo, format="s16", layout="mono")
                    marco.sample_rate = TASA
                    for paquete in st.encode(marco):
                        cont.mux(paquete)
                for paquete in st.encode(None):
                    cont.mux(paquete)
            if ruta.stat().st_size > 1000:
                return ruta.name
        except Exception as e:
            log.debug("Audio %s: %s", ext, e)
        try:
            ruta.unlink()
        except OSError:
            pass
    ruta = base.with_suffix(".wav")
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TASA)
        w.writeframes(pcm.tobytes())
    return ruta.name


def hacer_word(ruta, titulo, cuando, duracion, datos, transcripcion, nombre=""):
    """Resumen.docx con el orden, el look y los títulos de su plantilla (si algo falla, el de siempre)."""
    if datos:
        try:
            from . import hoja_notas as HN
            return HN.word(ruta, titulo, cuando, duracion, datos, transcripcion, nombre)
        except Exception as e:
            log.warning("Word con plantilla: %s, va el de siempre", e)
    from docx import Document
    from docx.shared import Pt, RGBColor
    doc = Document()
    estilos = doc.styles
    estilos["Normal"].font.name = "Calibri"
    estilos["Normal"].font.size = Pt(11)
    for nombre_estilo in ("Title", "Heading 1", "Heading 2"):
        try:
            e = estilos[nombre_estilo]
            e.font.color.rgb = RGBColor(0, 0, 0)
            e.font.name = "Calibri"
            e.font.bold = True
        except KeyError:
            pass
    t = doc.add_paragraph()                      # título sin la línea azul del estilo "Title"
    r = t.add_run(titulo)
    r.bold = True
    r.font.size = Pt(22)
    r.font.color.rgb = RGBColor(0, 0, 0)
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]
    linea = f"Grabado el {cuando.day} de {meses[cuando.month - 1]} de {cuando.year}, {cuando:%H:%M} · {int(duracion // 60)} min"
    if nombre and nombre.lower() not in titulo.lower():
        linea += f" · {nombre}"
    p = doc.add_paragraph(linea)
    p.runs[0].italic = True

    def viñetas(titulo_seccion, items):
        if not items:
            return
        doc.add_heading(titulo_seccion, 1)
        for termino, detalle in items:
            par = doc.add_paragraph(style="List Bullet")
            if termino:
                par.add_run(termino).bold = True
                if detalle:
                    par.add_run(f": {detalle}")
            else:
                par.add_run(detalle)

    if datos:
        if datos.get("resumen"):
            doc.add_heading("Resumen", 1)
            for parrafo in str(datos["resumen"]).split("\n\n"):
                if parrafo.strip():
                    doc.add_paragraph(parrafo.strip())
        viñetas("Puntos clave", [(x.get("tema", ""), x.get("detalle", "")) for x in datos.get("puntos") or []
                                 if isinstance(x, dict)])
        for sec in datos.get("secciones") or []:                 # las secciones propias de la plantilla
            if isinstance(sec, dict) and sec.get("renglones"):
                viñetas(sec.get("titulo", ""), [("", r.get("texto", "")) for r in sec["renglones"] if isinstance(r, dict)])
        viñetas("Pendientes", [(x.get("que", ""), x.get("cuando", "")) for x in datos.get("pendientes") or []
                               if isinstance(x, dict)])
        viñetas("Fechas", [(x.get("que", ""), x.get("cuando", "")) for x in datos.get("fechas") or []
                           if isinstance(x, dict)])
        viñetas("Dudas o cosas por revisar", [("", str(x)) for x in datos.get("dudas") or [] if x])
    else:
        doc.add_paragraph("No se pudo hacer el resumen con Claude; abajo va la transcripción completa.")
    doc.add_heading("Transcripción", 1)
    for renglon in transcripcion.splitlines():
        par = doc.add_paragraph(renglon)
        par.paragraph_format.space_after = Pt(2)
    doc.save(str(ruta))
