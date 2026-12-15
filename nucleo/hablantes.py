"""Quién habla en una grabación, en tu PC y gratis (pyannote community-1), y reconocer voces que ya conoces.

Es opcional porque pesa (unos 2 GB con PyTorch): se instala con un botón en Ajustes > Extras > Quién habla, que
baja todo lo necesario (PyTorch con CUDA si tienes NVIDIA, pyannote y el modelo de voces). Necesita un
token de Hugging Face de solo lectura y aceptar una vez las condiciones del modelo; el token se guarda en el
Administrador de credenciales de Windows (en la Mac, en el Llavero), no en archivos. Sin esto, Ónix etiqueta como antes: "Tú" o "Llamada" en
llamadas, y nada en persona.

Voces conocidas: cuando le pones nombre a alguien en una grabación ("Persona 2" es "Profe Ramírez"), se guarda la
huella de su voz (un vector de números, no el audio) en ~/.onix/voces.json, y en las siguientes grabaciones se le
pone su nombre solo si la voz se parece lo suficiente.
"""
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

log = logging.getLogger("onix")
MODELO = "pyannote/speaker-diarization-community-1"
CREDENCIAL = "Onix/huggingface"
VOCES = Path.home() / ".onix" / "voces.json"
OLVIDADAS = Path.home() / ".onix" / "voces_olvidadas.json"   # nombres que borraste, para que la otra máquina no los regrese
ARCHIVO_TOKEN = Path.home() / ".onix" / "huggingface.key"     # solo en Linux (la nube); en Windows va al Administrador de credenciales
PARECIDO = 0.62            # coseno mínimo para decir que es la misma persona
_pipeline = None
_candado = threading.Lock()
instalando = {"activo": False, "texto": "", "ok": None, "cpu": False}


# ------------------------------------------------------------------ token (Administrador de credenciales)
def guardar_token(token):
    token = (token or "").strip()
    if not token.startswith("hf_"):
        raise ValueError("El token de Hugging Face empieza con hf_")
    _TOKEN.update(t=0.0, v=None)                 # la próxima lectura ya trae el nuevo
    if sys.platform == "darwin":
        from . import llavero as LL
        if LL.guardar(CREDENCIAL, "huggingface", token):
            try:
                ARCHIVO_TOKEN.unlink()
            except OSError:
                pass
            return
    if sys.platform != "win32":                  # en la nube (Linux): un archivo que solo tu usuario puede leer
        ARCHIVO_TOKEN.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO_TOKEN.write_text(token, encoding="utf-8")
        ARCHIVO_TOKEN.chmod(0o600)
        return
    import win32cred
    win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": CREDENCIAL, "UserName": "huggingface",
                         "CredentialBlob": token, "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)


_TOKEN = {"t": 0.0, "v": None}


def leer_token():
    """El token de Hugging Face, o None. Se queda en memoria unos minutos: leerlo del Llavero de la Mac eran dos
    programas (~300 ms) y se pedía desde la isla, que se trababa (3 tirones el 26 nov). Al cambiarlo con
    guardar_token se lee de nuevo al momento."""
    vida = 600 if _TOKEN["v"] else 60
    if time.time() - _TOKEN["t"] < vida:
        return _TOKEN["v"]
    v = _leer_token_ya()
    _TOKEN.update(t=time.time(), v=v)
    return v


def _leer_token_ya():
    if sys.platform != "win32":
        if sys.platform == "darwin":
            from . import llavero as LL
            t = LL.leer_secreto(CREDENCIAL)
            if t:
                return t
        try:
            t = ARCHIVO_TOKEN.read_text(encoding="utf-8").strip() or None
            if t and sys.platform == "darwin":       # el de antes (archivo): se pasa al Llavero una vez
                try:
                    guardar_token(t)
                except Exception:
                    pass
            return t
        except OSError:
            import os
            return os.environ.get("HF_TOKEN") or None     # clientes: el de GAMZ (nube/clientes.py lo pone)
    try:
        import win32cred
        b = win32cred.CredRead(CREDENCIAL, win32cred.CRED_TYPE_GENERIC).get("CredentialBlob") or b""
        return b.decode("utf-16-le") if isinstance(b, bytes) else str(b)
    except Exception:
        return None


# ------------------------------------------------------------------ instalar
def instalado():
    try:
        import importlib
        import importlib.util
        importlib.invalidate_caches()                  # para ver lo que se acaba de instalar sin reiniciar
        return importlib.util.find_spec("pyannote.audio") is not None and importlib.util.find_spec("torch") is not None
    except Exception:
        return False


def disponible(cfg):
    return bool((cfg.get("hablantes") or {}).get("activo", True)) and instalado() and bool(leer_token())


_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0


def _cuda_de_nvidia():
    """La versión de CUDA que aguanta tu driver de NVIDIA (12.8 -> (12, 8)), o None si no hay NVIDIA."""
    try:
        r = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=15, creationflags=_SIN_VENTANA)
        import re
        m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", r.stdout or "")
        return (int(m.group(1)), int(m.group(2))) if m else None
    except Exception:
        return None


_INDICES = ["cu126", "cu128", "cu129", "cu130", "cu131", "cu132", "cu133", "cu134"]


def _etiqueta_python():
    """cp312, cp313... del Python de Ónix (para escoger la rueda de PyTorch que le queda)."""
    try:
        r = subprocess.run([_python(), "-c", "import sys;print(f'cp{sys.version_info[0]}{sys.version_info[1]}')"],
                           capture_output=True, text=True, timeout=60, creationflags=_SIN_VENTANA)
        return (r.stdout or "").strip() or None
    except Exception:
        return None


def _versiones_en(indice, paquete, etiqueta):
    """Versiones de un paquete en un índice de PyTorch con rueda para Windows y tu Python: {"2.11.0", ...}."""
    import re
    import urllib.parse
    import urllib.request
    try:
        req = urllib.request.Request(f"https://download.pytorch.org/whl/{indice}/{paquete}/",
                                     headers={"User-Agent": "Onix"})
        with urllib.request.urlopen(req, timeout=30) as r:
            pagina = urllib.parse.unquote(r.read().decode("utf-8", "replace"))
    except Exception as e:
        log.debug("Índice %s/%s: %s", indice, paquete, e)
        return set()
    patron = rf"{paquete}-(\d+\.\d+\.\d+)\+{indice}-{etiqueta}-{etiqueta}-win_amd64\.whl"
    return set(re.findall(patron, pagina))


def _mejor_cuda(etiqueta, cuda):
    """(versión, índice) de la versión más nueva de torch + torchaudio con CUDA que aguanta tu driver, o (None, None)."""
    def tupla(v):
        return tuple(int(x) for x in v.split("."))
    mejor = (None, None)
    for ind in _INDICES:
        if cuda < (int(ind[2:4]), int(ind[4:])):
            continue
        comunes = _versiones_en(ind, "torch", etiqueta) & _versiones_en(ind, "torchaudio", etiqueta)
        if comunes:
            v = max(comunes, key=tupla)
            if mejor[0] is None or tupla(v) >= tupla(mejor[0]):
                mejor = (v, ind)
    return mejor


def _plan_torch():
    """Qué PyTorch instalar: (versión o None, URL del índice o None, frase de dónde va a correr)."""
    cuda = _cuda_de_nvidia()
    if not cuda:
        return None, None, "en el procesador (no vi tarjeta NVIDIA)"
    etiqueta = _etiqueta_python()
    v, ind = _mejor_cuda(etiqueta, cuda) if etiqueta else (None, None)
    log.info("Quién habla: driver con CUDA %s.%s, Python %s, PyTorch con CUDA: %s %s", cuda[0], cuda[1], etiqueta, v, ind)
    if not v:
        return None, None, "en el procesador (actualiza el driver de NVIDIA para que use la tarjeta)"
    return v, f"https://download.pytorch.org/whl/{ind}", "con tu tarjeta NVIDIA"


def _indice_torch():
    """Compatibilidad: (índice o None, frase)."""
    v, ind, donde = _plan_torch()
    return ind, donde


def _torch_info():
    """{"torch": "2.9.0+cpu", "cuda": "12.8" | None, "audio": "2.9.0"} del Python de Ónix, o {} si no hay torch."""
    codigo = ("import json\ntry:\n import torch, torchaudio\n print(json.dumps({'torch': torch.__version__, "
              "'cuda': torch.version.cuda, 'audio': torchaudio.__version__}))\nexcept Exception:\n print('{}')")
    try:
        r = subprocess.run([_python(), "-c", codigo], capture_output=True, text=True, timeout=300,
                           creationflags=_SIN_VENTANA)
        return json.loads((r.stdout or "{}").strip().splitlines()[-1])
    except Exception:
        return {}


def _python():
    try:
        from . import acciones as A
        return A.python_onix() or sys.executable
    except Exception:
        return sys.executable


_PRUEBA = """
import os, sys, json
r = {"torch": None, "gpu": False, "modelo": None}
try:
    import torch
    r["torch"] = torch.__version__
    r["gpu"] = bool(torch.cuda.is_available())
    import pyannote.audio
except Exception as e:
    r["error"] = str(e)[:300]
    print(json.dumps(r)); sys.exit(0)
token = os.environ.get("ONIX_HF")
if token:
    try:
        from pyannote.audio import Pipeline
        try:
            p = Pipeline.from_pretrained(sys.argv[1], token=token)
        except TypeError:
            p = Pipeline.from_pretrained(sys.argv[1], use_auth_token=token)
        r["modelo"] = p is not None
    except Exception as e:
        r["modelo"] = False
        r["modelo_error"] = str(e)[:300]
print(json.dumps(r))
"""


def revisar(al_terminar=None):
    """Prueba en otro proceso que todo cargue y baja el modelo de voces (necesita el token). Deja el resultado en
    instalando["texto"]."""
    def correr():
        instalando.update(activo=True, ok=None, texto="Revisando que todo cargue y bajando el modelo de voces")
        token = leer_token()
        env = dict(__import__("os").environ, ONIX_HF=token or "")
        try:
            r = subprocess.run([_python(), "-c", _PRUEBA, MODELO], capture_output=True, text=True, timeout=1800,
                               env=env, creationflags=_SIN_VENTANA)
            datos = json.loads((r.stdout or "").strip().splitlines()[-1])
        except Exception as e:
            log.warning("Quién habla, revisar: %s", e)
            datos = {"error": str(e)}
        if datos.get("error"):
            instalando.update(ok=False, texto=f"Se instaló pero no carga: {datos['error'][:160]}")
        elif not token:
            instalando.update(ok=True, texto="Instalado. Falta tu token de Hugging Face (paso 3 de abajo).")
        elif datos.get("modelo") and not datos.get("gpu") and _cuda_de_nvidia() and not instalando.get("intento_cuda"):
            instalando.update(ok=True, cpu=True, texto="Funciona, pero en el procesador. Dale «Usar mi NVIDIA» para "
                                                       "que use tu tarjeta (más rápido).")
        elif datos.get("modelo"):
            donde = "con tu tarjeta NVIDIA" if datos.get("gpu") else (
                "en el procesador (más lento, pero funciona; para usar tu NVIDIA actualiza su driver en "
                "nvidia.com/drivers y dale Revisar)" if _cuda_de_nvidia() else "en el procesador (más lento, pero funciona)")
            instalando.update(ok=True, cpu=False,
                              texto=f"Todo listo, separa voces {donde}. Reinicia Ónix una vez para que lo use.")
        else:
            err = (datos.get("modelo_error") or "").lower()
            if "401" in err or "invalid" in err or "unauthorized" in err:
                txt = "Hugging Face no aceptó tu token. Crea uno nuevo de tipo Read y pégalo otra vez."
            elif "403" in err or "gated" in err or "accept" in err or "restricted" in err:
                txt = "Falta aceptar las condiciones del modelo de voces (paso 2 de abajo). Ya que lo hagas, pega el token otra vez."
            else:
                txt = "No pude bajar el modelo de voces, revisa tu internet y dale Revisar."
            instalando.update(ok=False, texto=txt)
        log.info("Quién habla, revisión: %s", {k: v for k, v in datos.items() if k != "modelo_error"} | (
            {"modelo_error": datos.get("modelo_error", "")[:120]} if datos.get("modelo_error") else {}))
        instalando["activo"] = False
        if al_terminar:
            try:
                al_terminar(instalando["ok"], instalando["texto"])
            except Exception:
                pass
    if instalando["activo"]:
        return "Ya estoy en eso"
    threading.Thread(target=correr, daemon=True).start()
    return "Revisando"


def instalar(al_terminar=None):
    """Instala todo lo que necesita (PyTorch con CUDA si tu NVIDIA lo aguanta, pyannote y sus dependencias) con el
    Python de Ónix, en segundo plano, y luego prueba que cargue y baja el modelo. Va dejando en qué va en
    instalando["texto"] para que Ajustes lo enseñe."""
    if instalando["activo"]:
        return "Ya se está instalando"

    def correr():
        import re
        t0 = time.time()
        instalando.update(activo=True, ok=None, texto="Preparando la instalación", intento_cuda=True, cpu=False)
        instalando["texto"] = "Viendo qué versión de PyTorch le queda a tu tarjeta"
        version, indice, donde = _plan_torch()
        cmd = [_python(), "-m", "pip", "install", "--disable-pip-version-check", "--progress-bar", "off",
               "pyannote.audio>=4"]
        if version:                       # la misma versión con CUDA (+cuXXX) le gana a la de PyPI (solo procesador)
            cmd += [f"torch=={version}", f"torchaudio=={version}", "--extra-index-url", indice]
        else:
            cmd += ["torch>=2.8", "torchaudio>=2.8"]
        log.info("Quién habla: instalando %s (%s)", "con " + indice if indice else "sin CUDA", donde)
        ultimas = []
        try:
            pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                  errors="replace", creationflags=_SIN_VENTANA)
            for linea in pr.stdout:
                linea = linea.strip()
                if not linea:
                    continue
                ultimas = (ultimas + [linea])[-8:]
                min_ = int((time.time() - t0) // 60)
                reloj = f" ({min_} min)" if min_ else ""
                m = re.match(r"(?:Downloading|Collecting)\s+(\S+?)(?:-\d|\s|$|[<>=!])", linea)
                if m:
                    paquete = m.group(1).split("/")[-1]
                    pesado = paquete.lower().startswith(("torch-", "torch")) and "audio" not in paquete.lower() \
                        and "codec" not in paquete.lower() and "metric" not in paquete.lower()
                    tam = re.search(r"\(([\d.]+) ([kMG]B)\)", linea)
                    peso = ""
                    if tam:
                        n, u = float(tam.group(1)), tam.group(2)
                        peso = f" ({n / 1000:.1f} GB)" if u == "MB" and n >= 1000 else f" ({tam.group(1)} {u})"
                    instalando["texto"] = f"Bajando {'PyTorch ' + donde if pesado else paquete}{peso}{reloj}"
                elif linea.startswith("Installing collected packages"):
                    instalando["texto"] = f"Instalando los paquetes, ya casi{reloj}"
            codigo = pr.wait()
            if codigo != 0:
                err = next((x for x in reversed(ultimas) if "error" in x.lower()), ultimas[-1] if ultimas else "error de pip")
                log.warning("Quién habla: pip falló: %s", " | ".join(ultimas))
                if "WinError 5" in err or "Access is denied" in err or "Acceso denegado" in err:
                    err = "Windows no dejó cambiar un archivo que Ónix está usando. Reinicia Ónix y dale Instalar otra vez"
                raise RuntimeError(err[:200])
            log.info("Quién habla: pip terminó en %.0f min", (time.time() - t0) / 60)
            if version:                          # si quedó el PyTorch sin CUDA (de antes o de PyPI), cambiarlo por el bueno
                info = _torch_info()
                if info.get("torch") and not info.get("cuda"):
                    instalando["texto"] = f"Cambiando PyTorch por la versión {donde} (unos 2.5 GB)"
                    log.info("Quién habla: torch %s sin CUDA, pongo %s de %s", info["torch"], version, indice)
                    r = subprocess.run([_python(), "-m", "pip", "install", "--disable-pip-version-check",
                                        "--force-reinstall", "--no-deps", f"torch=={version}", f"torchaudio=={version}",
                                        "--index-url", indice],
                                       capture_output=True, text=True, timeout=7200, creationflags=_SIN_VENTANA)
                    if r.returncode != 0:
                        log.warning("Quién habla: no pude cambiar torch: %s", (r.stdout + r.stderr)[-400:])
                        raise RuntimeError("no pude poner PyTorch con CUDA, revisa tu internet y dale otra vez")
        except Exception as e:
            log.warning("Instalar pyannote: %s", e)
            instalando.update(activo=False, ok=False, texto=f"No se pudo instalar: {e}")
            if al_terminar:
                try:
                    al_terminar(False, instalando["texto"])
                except Exception:
                    pass
            return
        instalando["activo"] = False
        revisar(al_terminar)
    threading.Thread(target=correr, daemon=True).start()
    return "Instalando en segundo plano; te aviso cuando quede"


# ------------------------------------------------------------------ separar
def _cargar():
    global _pipeline
    with _candado:
        if _pipeline is None:
            import torch
            from pyannote.audio import Pipeline
            token = leer_token()
            try:
                _pipeline = Pipeline.from_pretrained(MODELO, token=token)
            except TypeError:                                       # pyannote 3.x se llamaba distinto
                _pipeline = Pipeline.from_pretrained(MODELO, use_auth_token=token)
            if _pipeline is None:
                raise RuntimeError("No pude bajar el modelo: acepta sus condiciones en huggingface.co/" + MODELO)
            if torch.cuda.is_available():
                _pipeline.to(torch.device("cuda"))
            else:                                               # en la nube: los 4 núcleos del procesador
                torch.set_num_threads(max(1, (os.cpu_count() or 4)))
        return _pipeline


def separar(audio, tasa=16000, minimo=None, maximo=None):
    """[(inicio, fin, etiqueta)] y {etiqueta: huella} de un audio mono float32."""
    import torch
    p = _cargar()
    entrada = {"waveform": torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None, :], "sample_rate": tasa}
    extra = {k: v for k, v in (("min_speakers", minimo), ("max_speakers", maximo)) if v}
    salida = p(entrada, **extra)
    # ojo: una anotación vacía (nadie habló) cuenta como False, por eso se compara con None y no con "or"
    anot = next((x for x in (getattr(salida, "exclusive_speaker_diarization", None),
                             getattr(salida, "speaker_diarization", None)) if x is not None), salida)
    turnos = [(float(t.start), float(t.end), str(e)) for t, _, e in anot.itertracks(yield_label=True)]
    huellas = {}
    emb = getattr(salida, "speaker_embeddings", None)
    if emb is not None:
        try:
            sd = getattr(salida, "speaker_diarization", None)
            etiquetas = list((sd if sd is not None else anot).labels())
            for i, e in enumerate(etiquetas):
                if i < len(emb) and np.all(np.isfinite(emb[i])):
                    huellas[e] = np.asarray(emb[i], dtype=np.float32)
        except Exception as x:
            log.debug("huellas: %s", x)
    return turnos, huellas


def _coseno(a, b):
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


def voces():
    try:
        return json.loads(VOCES.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _escribir(ruta, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos), encoding="utf-8")
    os.replace(tmp, ruta)


def recordar_voz(nombre, huella):
    """Guarda (o promedia) la huella de la voz de alguien con su nombre. "t" es cuándo cambió, para sincronizar."""
    if huella is None or not nombre.strip():
        return
    v = voces()
    h = np.asarray(huella, dtype=np.float32)
    if nombre in v:
        n = v[nombre].get("n", 1)
        h = (np.asarray(v[nombre]["huella"], dtype=np.float32) * n + h) / (n + 1)
        v[nombre] = {"huella": h.tolist(), "n": n + 1, "t": time.time()}
    else:
        v[nombre] = {"huella": h.tolist(), "n": 1, "t": time.time()}
    _escribir(VOCES, v)


def olvidar_voz(nombre):
    v = voces()
    if v.pop(nombre, None) is not None:
        _escribir(VOCES, v)
        try:
            o = json.loads(OLVIDADAS.read_text(encoding="utf-8"))
        except Exception:
            o = {}
        o[nombre] = time.time()
        _escribir(OLVIDADAS, o)
        return True
    return False


def poner(segmentos, audio, mic=None, sis=None, tasa=16000):
    """Le pone hablante a cada frase. Regresa {etiqueta en la grabación: huella} para guardarlas con la grabación.

    Persona 1, 2... en el orden en que hablan. Si una voz se parece a una que ya conoces, va con su nombre. Si hubo
    audio de la PC, la voz que se oye sobre todo en tu micro es "Tú"."""
    turnos, huellas = separar(audio, tasa)
    if not turnos:
        return {}
    # cada frase: la persona que más se traslapa con ella
    for s in segmentos:
        mejor, cuanto = None, 0.0
        for a, b, e in turnos:
            t = min(b, s["fin"]) - max(a, s["inicio"])
            if t > cuanto:
                mejor, cuanto = e, t
        if mejor is not None:
            s["_e"] = mejor
    orden = []
    for s in segmentos:
        if s.get("_e") and s["_e"] not in orden:
            orden.append(s["_e"])
    nombres = {e: f"Persona {i + 1}" for i, e in enumerate(orden)}
    # "Tú": con audio de la PC, la voz que domina tu micro
    if mic is not None and sis is not None and len(sis) and float(np.max(np.abs(sis))) > 0.01:
        puntos = {}
        for a, b, e in turnos:
            i, j = int(a * tasa), int(b * tasa)
            m = float(np.sqrt(np.mean(np.square(mic[i:j])))) if j > i else 0
            p = float(np.sqrt(np.mean(np.square(sis[i:j])))) if j > i else 0
            puntos[e] = puntos.get(e, 0) + (b - a) * (1 if m > p * 1.4 else -1)
        if puntos:
            yo = max(puntos, key=puntos.get)
            if puntos[yo] > 0:
                nombres[yo] = "Tú"
    # voces conocidas
    conocidas = voces()
    usados = set(nombres.values())
    for e, h in huellas.items():
        if e not in nombres or nombres[e] == "Tú":
            continue
        mejor, valor = None, PARECIDO
        for nombre, d in conocidas.items():
            c = _coseno(h, d["huella"])
            if c > valor and nombre not in usados:
                mejor, valor = nombre, c
        if mejor:
            usados.add(mejor)
            nombres[e] = mejor
    k = 0                                               # numera solo a los que no tienen nombre, sin huecos
    for e in orden:
        if nombres[e].startswith("Persona "):
            k += 1
            nombres[e] = f"Persona {k}"
    for s in segmentos:
        e = s.pop("_e", None)
        if e:
            s["hablante"] = nombres.get(e, e)
    return {nombres[e]: h.tolist() for e, h in huellas.items() if e in nombres}
