"""Proyectos de archivos: le das una carpeta de Google Drive (o subes los archivos desde el cel) y le dices qué
hacer con ellos: editar un video, revisar tomas, sacar fotos, llenar un documento. Ónix baja todo a la compu que
trabaja (tu PC, si no tu Mac; nunca la nube, que es chica para videos), lo hace con su agente de fondo (Claude con
ffmpeg y faster-whisper) y te avisa con el link del resultado.

Cómo va:
1. crear: con link de Drive lista la carpeta (con tu Google conectado; si es pública, sin cuenta) y baja todo con
   progreso, reanudando si se corta. Con subida desde el cel, los archivos llegan por pedazos de 8 MB (pedazo).
2. Los .zip se descomprimen solos y de cada video se saca una foto para la tarjeta.
3. trabajar: el agente trabaja DENTRO de la carpeta y deja salida/resultado.json (archivo final, tabla de tomas,
   notas). Ónix sube el archivo final a tu Drive (a la misma carpeta si se puede) y lo comparte con link solo si
   tus instrucciones lo piden.

Vive en ~/.onix/proyectos.json de la compu que trabaja. La app lo ve por tu nube (pin.py › proyectos).
"""
import base64
import importlib.util
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "proyectos.json"
PEDAZO = 8 * 1048576                  # lo que sube la app en cada pedazo
_candado = threading.RLock()
_hilos = {}                           # id -> hilo de descarga
_cerebro_de_pedazos = [None]          # el cerebro (lo pone atender) para arrancar al llegar el último pedazo
_herr_cache = [0.0, None]             # (cuándo, herramientas()): se revisa cada 5 min
API = "https://www.googleapis.com/drive/v3"
SUBIR = "https://www.googleapis.com/upload/drive/v3/files"
_VIDEO = re.compile(r"\.(mp4|mov|m4v|mkv|webm|avi|mts)$", re.I)
_COMPARTIR = re.compile(r"cualquiera con el (enlace|link)|comp[aá]rt[ea]lo|comp[aá]rtelo|compartir|link p[uú]blico|"
                        r"anyone with the link|dame el link|p[aá]same el link", re.I)
_NO_COMPARTIR = re.compile(r"\b(no|sin|nunca|ni)\b[^.\n]{0,30}$", re.I)


def quiere_compartir(instrucciones):
    """¿Pidió el link público? «compártelo con link» sí; «no lo compartas», «es privado», «sin link público» no."""
    t = instrucciones or ""
    if re.search(r"privad[oa]|solo para m[ií]|nadie m[aá]s", t, re.I):
        return False
    for m in _COMPARTIR.finditer(t):
        if not _NO_COMPARTIR.search(t[max(0, m.start() - 40):m.start()]):
            return True
    return False


# lo que pide «Editar video» (el formulario corto de la app) -> lo que se le pide al agente
OPCIONES_VIDEO = {
    "unir": "Une los videos en un solo video, en el orden que tenga más sentido (por nombre o por lo que se dice).",
    "silencios": "Quita los tiempos muertos y los silencios largos (más de 1.2 s) sin cortar ninguna frase a la mitad.",
    "errores": "Transcribe y quita las partes donde se equivocan o repiten, quedándote con la mejor toma de cada cosa.",
    "subtitulos": "Ponle subtítulos quemados abajo al centro (de la transcripción de faster-whisper), letra blanca con borde negro.",
    "portada": "Ponle una portada de 4 s al inicio con el título del proyecto, y un cierre de 2 s.",
    "audio": "Normaliza el audio de todo con loudnorm=I=-16:TP=-1.5:LRA=11 para que todo suene igual.",
    "hd": "Sácalo en 1080p a 30 fps, H.264 (-crf 20 -preset veryfast) con audio AAC a 160k.",
    "vertical": "Sácalo además en vertical 1080x1920 (para reels) siguiendo la cara con el comando vertical del "
                "ayudante, con subtítulos estilo reels.",
    "limpiar": "Limpia el audio de la voz (ruido, retumbo, eses filosas) con audio_pro del ayudante.",
    "subs_estilo": "Ponle subtítulos con estilo (palabra que se dice resaltada, como TikTok) con subtitulos --estilo reels "
                   "(o clasico si es horizontal) y quémalos; revisa que nombres y términos estén bien escritos.",
    "color": "Corrige el color con el look natural (y el mismo en todos los clips); no toques capturas de pantalla.",
    "estabilizar": "Estabiliza los clips grabados a mano que tiemblen (estabilizar del ayudante).",
    "musica": "Ponle música de fondo baja que se baje sola cuando hablan (musica del ayudante), solo con una canción "
              "que esté en la carpeta del proyecto; si no hay, no pongas música y dilo.",
    "transiciones": "Une con transiciones suaves de 0.4 s (unir --transicion 0.4) en lugar de cortes secos.",
    "miniatura": "Haz una miniatura 1280x720 con el título (miniatura del ayudante).",
    "exp_youtube": "Exporta para YouTube (exportar youtube: 1080p, -14 LUFS).",
    "exp_reels": "Exporta para Reels/TikTok (exportar reels: 1080x1920, -14 LUFS).",
    "exp_whatsapp": "Exporta una versión para WhatsApp de menos de 16 MB (exportar whatsapp).",
    "exp_clase": "Exporta para la escuela/Drive (exportar clase: 1080p a 30 fps, -16 LUFS).",
}


# ------------------------------------------------------------------ guardar
def _leer():
    try:
        d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        log.error("Proyectos: no pude leer %s (%s); lo aparto", ARCHIVO.name, e)
        try:
            os.replace(ARCHIVO, ARCHIVO.with_name(f"proyectos.corrupto-{int(time.time())}.json"))
        except OSError:
            pass
        return {}


def _escribir(d):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARCHIVO)


def _get(pid):
    with _candado:
        return _leer().get(pid)


def _poner(pid, **cambios):
    with _candado:
        d = _leer()
        p = d.get(pid)
        if p is None:
            return None
        p.update(cambios)
        p["t"] = time.time()
        _escribir(d)
        return p


def _carpeta_base():
    try:
        from nucleo import acciones as A
        return A.carpeta_onix("Proyectos")
    except Exception:
        c = Path.home() / "Desktop" / "Ónix" / "Proyectos"
        c.mkdir(parents=True, exist_ok=True)
        return c


def _nombre_seguro(t, maximo=80):
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(t or "")).strip(" .")
    return re.sub(r"\s+", " ", t)[:maximo] or "Proyecto"


def _dentro(base, ruta):
    try:
        Path(ruta).resolve().relative_to(Path(base).resolve())
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------ herramientas
def _buscar_ffmpeg():
    """ffmpeg aunque Ónix arranque con un PATH corto (la Mac por launchd no ve Homebrew; winget lo deja en Links).
    Si lo encuentra fuera del PATH, lo agrega al PATH de Ónix para que el agente también lo vea."""
    ya = shutil.which("ffmpeg")
    if ya:
        return ya
    for d in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"),
              r"C:\ffmpeg\bin", r"C:\Program Files\ffmpeg\bin"):
        exe = Path(d) / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        if exe.exists():
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            return str(exe)
    return None


def _revisar_herramientas():
    ffmpeg = _buscar_ffmpeg()
    py = _python()
    if Path(py).resolve() == Path(sys.executable or "").resolve():
        whisper = importlib.util.find_spec("faster_whisper") is not None
    else:                                       # el Python que usa el agente (el de .venv), no el del .exe
        try:
            whisper = subprocess.run([py, "-c", "import faster_whisper"], capture_output=True, timeout=60,
                                     **_sin_ventana()).returncode == 0
        except Exception:
            whisper = False
    faltan = [x for x, ok in (("ffmpeg", ffmpeg), ("faster-whisper", whisper)) if not ok]
    pro = herramientas_pro()                    # lo que dejó INSTALAR_VIDEO completo (vacío si nunca se corrió)
    # sin nombres de archivos ni comandos: la app enseña un botón «Instalar» (1 dic 2026; antes decía «corre
    # INSTALAR_VIDEO.bat una vez», en un recuadro amarillo hasta arriba de Proyectos)
    r = {"ffmpeg": bool(ffmpeg), "whisper": whisper, "faltan": faltan, "pro": pro, "avanzada": bool(pro),
         "aviso": "Para editar videos en esta compu faltan unas herramientas." if faltan else ""}
    _herr_cache[:] = [time.time(), r]
    return r


_herr_revisando = threading.Lock()
_instalacion = {"estado": "", "desde": 0.0}
_instalar_candado = threading.Lock()   # dos toques a «Instalar» a la vez lanzaban dos instaladores (1 dic 2026)


def instalando():
    return _instalacion.get("estado") == "instalando"


def instalar_herramientas():
    """App › Proyectos › Instalar: corre INSTALAR_VIDEO en segundo plano, sin ventana (ffmpeg, faster-whisper, OpenCV,
    fuentes, limpieza de voz, caras). Se puede seguir usando Ónix mientras. Regresa el estado."""
    with _instalar_candado:                  # revisar y marcar «instalando» de un jalón: un solo instalador
        if instalando():
            return dict(_instalacion)
        raiz = Path(__file__).resolve().parent.parent
        if sys.platform == "win32":
            cmd = ["cmd", "/c", str(raiz / "INSTALAR_VIDEO.bat")]
        else:
            cmd = ["bash", str(raiz / "INSTALAR_VIDEO.command")]
        registro = Path.home() / ".onix" / "video" / "instalar.log"
        salida = None
        try:
            registro.parent.mkdir(parents=True, exist_ok=True)
            salida = open(registro, "w", encoding="utf-8", errors="replace")
            # stdin vacío: el «pause» del .bat termina solo y nunca se queda esperando una tecla
            proc = subprocess.Popen(cmd, cwd=str(raiz), stdin=subprocess.DEVNULL, stdout=salida,
                                    stderr=subprocess.STDOUT, **_sin_ventana())
        except Exception as e:
            log.warning("Instalar herramientas de video: %s", e)
            if salida:
                salida.close()               # si no, el registro se quedaba abierto
            _instalacion.update(estado="fallo", desde=time.time())
            return dict(_instalacion)
        _instalacion.update(estado="instalando", desde=time.time())
    log.info("Instalando las herramientas de video en segundo plano (registro en %s)", registro)

    def esperar():
        try:
            codigo = proc.wait(timeout=3600)
        except Exception:
            codigo = -1
        finally:
            salida.close()
        _instalacion.update(estado="listo" if codigo == 0 else "fallo", desde=time.time())
        _herr_cache[:] = [0, _herr_cache[1]]          # que la siguiente lista vuelva a revisar
        log.info("Herramientas de video: %s (código %s)", _instalacion["estado"], codigo)
    threading.Thread(target=esperar, daemon=True, name="instalar-video").start()
    return dict(_instalacion)



def herramientas(esperar=False):
    """Lo que hace falta para editar videos en esta compu. faltan = lista de lo que no está.

    Revisar faster-whisper tarda (importarlo en otro Python, hasta 60 s): se hace en segundo plano y aquí se sirve lo
    último que se supo, para que la lista de la app no se quede esperando. esperar=True lo revisa ya (al trabajar)."""
    if esperar:
        return _revisar_herramientas()
    if time.time() - _herr_cache[0] >= 300 and _herr_revisando.acquire(blocking=False):
        def f():
            try:
                _revisar_herramientas()
            except Exception as e:
                log.debug("herramientas: %s", e)
            finally:
                _herr_revisando.release()
        threading.Thread(target=f, daemon=True, name="proyectos-herr").start()
    r = _herr_cache[1] or {"ffmpeg": True, "whisper": True, "faltan": [], "aviso": "", "revisando": True,
                           "avanzada": True}
    # «No se pudieron instalar» se quedaba hasta reiniciar Ónix aunque ya estuvieran: si una revisión de después del
    # fallo encuentra todo (lo de editar y la edición avanzada), se quita
    with _instalar_candado:
        if (_instalacion.get("estado") == "fallo" and _herr_cache[1] and _herr_cache[0] > _instalacion.get("desde", 0)
                and not _herr_cache[1].get("faltan") and _herr_cache[1].get("avanzada")):
            _instalacion.update(estado="", desde=time.time())
    return {**r, "instalando": instalando(), "instalacion": _instalacion.get("estado", "")}


def herramientas_pro():
    """Lo que dejó INSTALAR_VIDEO (nucleo/video/instalar.py escribe ~/.onix/video/instalado.json): codificador
    (NVIDIA/Apple/CPU), vid.stab, RNNoise, OpenCV, PySceneDetect, fuentes, LUTs y modelos de Whisper. {} si no se
    ha corrido. Solo lee un archivo: no bloquea."""
    try:
        from nucleo.video import herramientas_video as HV
        d = json.loads((HV.RECURSOS / "instalado.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


# ------------------------------------------------------------------ Google Drive
def id_de_link(link):
    """('folder' | 'file' | None, id) de un link de Drive."""
    t = str(link or "").strip()
    m = re.search(r"/folders/([\w-]{10,})", t)
    if m:
        return "folder", m.group(1)
    m = re.search(r"/(?:file|document|spreadsheets|presentation)/d/([\w-]{10,})", t)
    if m:
        return "file", m.group(1)
    m = re.search(r"[?&]id=([\w-]{10,})", t)
    if m:
        return None, m.group(1)
    if re.fullmatch(r"[\w-]{20,}", t):
        return None, t
    return None, None


def _token():
    try:
        from nucleo import claves_cel as CC
        return CC.conexion_token("google")
    except Exception:
        return None


def permiso_drive(token=None):
    """¿El Google conectado ya trae permiso de Drive? None si no hay Google conectado."""
    token = token or _token()
    if not token:
        return None
    try:
        with urllib.request.urlopen("https://oauth2.googleapis.com/tokeninfo?access_token=" + urllib.parse.quote(token),
                                    timeout=10) as r:
            alcance = (json.loads(r.read() or b"{}") or {}).get("scope", "")
    except Exception:
        return None
    return "auth/drive.readonly" in alcance or re.search(r"auth/drive(\s|$)", alcance) is not None


def _api(url, token, metodo="GET", datos=None, cabeza=None, espera=30):
    h = {"Authorization": "Bearer " + token, **(cabeza or {})}
    if isinstance(datos, (dict, list)):
        datos, h["Content-Type"] = json.dumps(datos).encode("utf-8"), "application/json"
    req = urllib.request.Request(url, data=datos, method=metodo, headers=h)
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.loads(r.read() or b"{}")


def listar_drive(tipo, did, token=None, profundidad=0):
    """[{id, nombre, tam, mime, ruta}] de una carpeta (con subcarpetas, hasta 3 niveles) o de un archivo."""
    if token:
        if tipo != "folder":
            f = _api(f"{API}/files/{did}?fields=id,name,mimeType,size&supportsAllDrives=true", token)
            if f.get("mimeType") != "application/vnd.google-apps.folder":
                return [{"id": f["id"], "nombre": f["name"], "tam": int(f.get("size") or 0), "mime": f.get("mimeType", ""),
                         "ruta": f["name"]}]
        salida, pagina = [], None
        while True:
            q = {"q": f"'{did}' in parents and trashed=false", "pageSize": 1000, "supportsAllDrives": "true",
                 "includeItemsFromAllDrives": "true", "fields": "nextPageToken,files(id,name,mimeType,size)"}
            if pagina:
                q["pageToken"] = pagina
            r = _api(f"{API}/files?" + urllib.parse.urlencode(q), token)
            for f in r.get("files") or []:
                if f.get("mimeType") == "application/vnd.google-apps.folder":
                    if profundidad < 3:
                        for x in listar_drive("folder", f["id"], token, profundidad + 1):
                            x["ruta"] = f"{_nombre_seguro(f['name'])}/{x['ruta']}"
                            salida.append(x)
                    continue
                salida.append({"id": f["id"], "nombre": f["name"], "tam": int(f.get("size") or 0),
                               "mime": f.get("mimeType", ""), "ruta": _nombre_seguro(f["name"], 120)})
            pagina = r.get("nextPageToken")
            if not pagina:
                return salida
    # sin cuenta: la vista pública de la carpeta (solo si es «cualquiera con el enlace»)
    if tipo == "file":
        return [{"id": did, "nombre": did, "tam": 0, "mime": "", "ruta": did}]
    url = f"https://drive.google.com/embeddedfolderview?id={did}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
        html = r.read().decode("utf-8", "ignore")
    salida = []
    for fid, nombre in re.findall(r'href="https://drive\.google\.com/file/d/([\w-]+)/[^"]*"[^>]*>.*?'
                                  r'class="flip-entry-title">([^<]+)<', html, re.S):
        import html as H
        n = H.unescape(nombre).strip()
        salida.append({"id": fid, "nombre": n, "tam": 0, "mime": "", "ruta": _nombre_seguro(n, 120)})
    if not salida and "flip-entry" not in html:
        raise PermissionError("privada")
    return salida


def _bajar(archivo, destino, token, al_avanzar):
    """Baja un archivo de Drive a destino, reanudando lo que ya estaba en destino.part."""
    parte = destino.with_name(destino.name + ".part")
    ya = parte.stat().st_size if parte.exists() else 0
    if archivo.get("mime", "").startswith("application/vnd.google-apps."):
        return "doc"                                    # un Google Doc/Sheet: el agente lo abre por su link
    if token:
        url = f"{API}/files/{archivo['id']}?alt=media&supportsAllDrives=true"
        h = {"Authorization": "Bearer " + token}
    else:
        url = f"https://drive.usercontent.google.com/download?id={archivo['id']}&export=download&confirm=t"
        h = {"User-Agent": "Mozilla/5.0"}
    if ya:
        h["Range"] = f"bytes={ya}-"
    req = urllib.request.Request(url, headers=h)
    try:
        r = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416:                               # ya estaba completo
            os.replace(parte, destino)
            return "ok"
        raise
    with r:
        if ya and r.status != 206:                       # el servidor no reanuda: desde cero
            ya = 0
        if not token and "text/html" in (r.headers.get("Content-Type") or ""):
            raise PermissionError("privada")
        largo = r.headers.get("Content-Length")
        espera = ya + int(largo) if largo and largo.isdigit() else (archivo.get("tam") or 0)
        with open(parte, "ab" if ya else "wb") as f:
            while True:
                b = r.read(1048576)
                if not b:
                    break
                f.write(b)
                ya += len(b)
                al_avanzar(ya, espera)
    if espera and ya < espera:                         # se cortó sin error (la conexión se cerró): se reintenta
        raise ConnectionError(f"llegaron {ya} de {espera} bytes")   # con Range, desde donde se quedó
    os.replace(parte, destino)
    return "ok"


def _subir_drive(ruta, token, carpeta=None, compartir=False):
    """Subida reanudable a Drive (pedazos de 8 MB). Regresa (id, link)."""
    ruta = Path(ruta)
    tam = ruta.stat().st_size
    meta = {"name": ruta.name}
    if carpeta:
        meta["parents"] = [carpeta]
    mime = "video/mp4" if ruta.suffix.lower() == ".mp4" else "application/octet-stream"

    def empezar(m):
        req = urllib.request.Request(f"{SUBIR}?uploadType=resumable&supportsAllDrives=true", method="POST",
                                     data=json.dumps(m).encode("utf-8"),
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                                              "X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(tam)})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.headers["Location"]
    try:
        sesion = empezar(meta)
    except urllib.error.HTTPError as e:
        if not carpeta or e.code not in (403, 404):
            raise
        meta.pop("parents", None)                       # sin permiso en esa carpeta: a la raíz de tu Drive
        sesion = empezar(meta)
    hecho, resultado = 0, None
    with open(ruta, "rb") as f:
        while hecho < tam:
            f.seek(hecho)
            b = f.read(PEDAZO)
            fin = hecho + len(b) - 1
            for intento in range(5):
                try:
                    req = urllib.request.Request(sesion, data=b, method="PUT", headers={
                        "Content-Length": str(len(b)), "Content-Range": f"bytes {hecho}-{fin}/{tam}"})
                    with urllib.request.urlopen(req, timeout=120) as r:
                        resultado = json.loads(r.read() or b"{}")
                    hecho = tam
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 308:                    # pedazo recibido, sigue
                        rango = e.headers.get("Range") or ""
                        hecho = int(rango.rsplit("-", 1)[-1]) + 1 if rango else hecho + len(b)
                        break
                    if e.code < 500 or intento == 4:
                        raise
                except (urllib.error.URLError, TimeoutError, ConnectionError):
                    if intento == 4:
                        raise
                time.sleep(2 * (intento + 1))
    fid = (resultado or {}).get("id")
    if not fid:
        raise RuntimeError("Drive no regresó el archivo")
    if compartir:
        _api(f"{API}/files/{fid}/permissions?supportsAllDrives=true", token, "POST", {"role": "reader", "type": "anyone"})
    info = _api(f"{API}/files/{fid}?fields=webViewLink&supportsAllDrives=true", token)
    return fid, info.get("webViewLink") or f"https://drive.google.com/file/d/{fid}/view"


# ------------------------------------------------------------------ crear y bajar
def _resumen(p, detalle=False):
    archivos = p.get("archivos") or []
    hechos = sum(1 for a in archivos if a.get("hecho"))
    total_b = sum(a.get("tam") or 0 for a in archivos)
    hechos_b = sum((a.get("tam") or 0) if a.get("hecho") else (a.get("bajado") or 0) for a in archivos)
    r = {k: p.get(k) for k in ("id", "nombre", "origen", "link", "estado", "etapa", "error", "creado", "t", "resultado",
                               "instrucciones", "historial", "permiso_drive")}
    # avance por archivo (cada uno cuenta igual; el que va bajando, en su fracción). Por bytes salía 142% cuando
    # una carpeta pública no dice cuánto pesa cada archivo hasta bajarlo
    avance = 0.0
    for a in archivos:
        if a.get("hecho"):
            avance += 1
        elif a.get("tam"):
            avance += min(1.0, (a.get("bajado") or 0) / a["tam"])
    pct = min(100, round(100 * avance / len(archivos))) if archivos else 0
    if total_b and all(a.get("tam") for a in archivos):
        pct = min(100, round(100 * hechos_b / total_b))
    r.update(hechos=hechos, total=len(archivos), bytes=hechos_b, bytes_total=total_b, pct=pct,
             herramientas=herramientas())
    vistas = []
    for nombre in (p.get("vistas") or [])[:(12 if detalle else 4)]:
        f = Path(p["carpeta"]) / ".vistas" / nombre
        try:
            vistas.append({"nombre": nombre.rsplit(".", 1)[0], "img": "data:image/jpeg;base64," +
                           base64.b64encode(f.read_bytes()).decode()})
        except OSError:
            pass
    r["vistas"] = vistas
    r["versiones"] = [{"n": v.get("n"), "t": v.get("t"), "resumen": v.get("resumen"), "clase": v.get("clase"),
                       "previa": bool(v.get("previa")), "final": bool(v.get("final"))} for v in (p.get("versiones") or [])]
    if detalle and p.get("estado") == "trabajando":
        r["revision"] = _revision(p)
    if detalle:
        r["archivos"] = [{"nombre": a["ruta"], "tam": a.get("tam") or 0, "hecho": bool(a.get("hecho")),
                          "bajado": a.get("bajado") or 0, "doc": bool(a.get("doc"))} for a in archivos]
        r["carpeta"] = p.get("carpeta")
    return r


def crear(nombre="", link="", instrucciones="", archivos=None, fotos=None, empezar=True, cerebro=None):
    """Un proyecto nuevo. link: carpeta o archivo de Drive. archivos: [{nombre, tam}] si los vas a subir del cel.
    fotos: [{nombre, datos (base64)}] de referencia. empezar: al tener todo, ponerse a trabajar solo."""
    tipo, did = id_de_link(link) if link else (None, None)
    if link and not did:
        return {"ok": False, "error": "Ese link no parece de Google Drive. Cópialo con «Compartir › Copiar vínculo»."}
    if not link and not archivos:
        return {"ok": False, "error": "Pega un link de Drive o escoge archivos para subir"}
    pid = secrets.token_hex(5)
    nombre = _nombre_seguro(nombre or (Path(archivos[0]["nombre"]).stem if archivos else "") or
                            time.strftime("Proyecto %d-%m %H.%M"))
    carpeta = _carpeta_base() / nombre
    if carpeta.exists() and any(carpeta.iterdir()):
        carpeta = _carpeta_base() / f"{nombre} ({pid[:4]})"
    carpeta.mkdir(parents=True, exist_ok=True)
    for i, f in enumerate(fotos or []):
        try:
            datos = base64.b64decode(str(f.get("datos") or "").split(",", 1)[-1])
            if datos and len(datos) < 15 * 1048576:
                (carpeta / "referencias").mkdir(exist_ok=True)
                (carpeta / "referencias" / _nombre_seguro(f.get("nombre") or f"foto{i + 1}.jpg")).write_bytes(datos)
        except (ValueError, OSError):
            pass
    lista, usados = [], set()
    for a in archivos or []:
        ruta = _nombre_seguro(Path(str(a.get("nombre") or "archivo")).name, 120)
        base, ext, n = Path(ruta).stem, Path(ruta).suffix, 2
        while ruta.lower() in usados:               # dos IMG_0001.MOV del cel: el segundo es «IMG_0001 (2).MOV»
            ruta, n = f"{base} ({n}){ext}", n + 1
        usados.add(ruta.lower())
        lista.append({"id": "", "nombre": ruta, "ruta": ruta, "tam": int(a.get("tam") or 0), "hecho": False,
                      "pedazos": []})
    p = {"id": pid, "nombre": nombre, "origen": "drive" if link else "subida", "link": link, "drive_tipo": tipo,
         "drive_id": did, "instrucciones": str(instrucciones or "").strip()[:20000], "carpeta": str(carpeta),
         "estado": "listando" if link else "subiendo", "etapa": "Viendo qué hay en la carpeta" if link else
         "Esperando tus archivos", "archivos": lista, "creado": time.time(), "t": time.time(), "empezar": bool(empezar),
         "historial": [], "vistas": []}
    with _candado:
        d = _leer()
        d[pid] = p
        _escribir(d)
    log.info("Proyecto %s «%s»: %s", pid, nombre, "de Drive" if link else f"{len(lista)} archivos del cel")
    if link:
        _arrancar_bajada(pid, cerebro)
    return {"ok": True, "proyecto": _resumen(p), "pedazo": PEDAZO, "nombres": [a["ruta"] for a in lista]}


def _arrancar_bajada(pid, cerebro=None):
    h = _hilos.get(pid)
    if h and h.is_alive():
        return
    h = threading.Thread(target=_bajar_todo, args=(pid, cerebro), daemon=True, name=f"proyecto-{pid}")
    _hilos[pid] = h
    h.start()


def _bajar_todo(pid, cerebro=None):
    p = _get(pid)
    if not p:
        return
    token = _token()
    try:
        if not p.get("archivos") or p.get("estado") == "listando":
            try:
                lista = listar_drive(p.get("drive_tipo"), p["drive_id"], token)
            except PermissionError:
                lista = None
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 404) and token:
                    try:                                  # quizá es pública aunque tu Google no tenga permiso de Drive
                        lista = listar_drive(p.get("drive_tipo"), p["drive_id"], None)
                    except Exception:
                        lista = None
                    if lista is not None:
                        token = None
                else:
                    raise
            if lista is None:
                falta = permiso_drive(token) is False if token else True
                _poner(pid, estado="error", etapa="", permiso_drive=False if falta else None,
                       error=("Tu Google conectado no tiene permiso de Drive: toca «Reconectar Google para Drive»."
                              if token and falta else
                              "No puedo abrir esa carpeta. Conecta Google en Ajustes, o compártela como «cualquiera con "
                              "el enlace»."))
                return
            if not lista:
                _poner(pid, estado="error", etapa="", error="La carpeta está vacía")
                return
            _poner(pid, archivos=[{**a, "hecho": False, "bajado": 0} for a in lista], estado="descargando",
                   publico=not token, etapa=f"Bajando {len(lista)} archivos")
        p = _get(pid)
        carpeta = Path(p["carpeta"])
        if p.get("publico"):
            token = None
        for i, a in enumerate(p["archivos"]):
            if a.get("hecho"):
                continue
            destino = carpeta / a["ruta"]
            if not _dentro(carpeta, destino):
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            ultimo = [0.0]

            def avance(n, total=0, i=i):
                if time.time() - ultimo[0] > 1.5:
                    ultimo[0] = time.time()
                    with _candado:
                        d = _leer()
                        if pid in d:
                            x = d[pid]["archivos"][i]
                            if total and not x.get("tam"):     # carpeta pública: Drive no dice el tamaño hasta bajarlo
                                x["tam"] = total
                            x["bajado"] = n
                            d[pid]["etapa"] = f"Bajando {d[pid]['archivos'][i]['ruta']}"
                            d[pid]["t"] = time.time()
                            _escribir(d)
            for intento in range(4):
                try:
                    que = _bajar(a, destino, token, avance)
                    break
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                    if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403) and token and intento == 0:
                        token = _token()             # el token corto se venció: otro
                        continue
                    if intento == 3:
                        raise
                    log.info("Proyecto %s: se cortó %s (%s), reintento", pid, a["ruta"], e.__class__.__name__)
                    time.sleep(3 * (intento + 1))
            with _candado:
                d = _leer()
                if pid not in d:
                    return
                x = d[pid]["archivos"][i]
                x["hecho"], x["doc"] = True, que == "doc"
                if que == "ok" and not x.get("tam"):
                    x["tam"] = destino.stat().st_size
                x["bajado"] = x.get("tam") or 0
                _escribir(d)
        _listo_archivos(pid, cerebro)
    except Exception as e:
        log.exception("Proyecto %s: %s", pid, e)
        _poner(pid, estado="error", etapa="", error=f"Se cortó la bajada ({e.__class__.__name__}). Toca Reintentar y sigue "
                                                    "donde se quedó.")


def _listo_archivos(pid, cerebro=None):
    """Todo llegó: descomprime zips, saca fotos de los videos y, si se pidió, se pone a trabajar."""
    p = _get(pid)
    carpeta = Path(p["carpeta"])
    _poner(pid, estado="preparando", etapa="Preparando los archivos")
    for z in list(carpeta.rglob("*.zip")):
        destino = z.with_suffix("")
        if destino.exists():
            continue
        try:
            # contra zips bomba: se cuentan los bytes que de verdad salen (no lo que dice el zip), con tope total
            # (20 GB o la mitad del disco libre), de proporción (200:1) y de cuántos archivos
            libre = shutil.disk_usage(carpeta).free
            tope = min(20 * 1024 ** 3, libre // 2)
            tope = min(tope, max(z.stat().st_size * 200, 50 * 1048576))
            escritos = 0
            with zipfile.ZipFile(z) as zf:
                miembros = zf.infolist()
                if len(miembros) > 5000:
                    raise ValueError("demasiados archivos")
                for m in miembros:
                    sale = destino / m.filename
                    if not _dentro(destino, sale) or m.filename.startswith("__MACOSX"):
                        continue
                    if m.is_dir():
                        sale.mkdir(parents=True, exist_ok=True)
                        continue
                    sale.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(m) as src, open(sale, "wb") as dst:
                        while True:
                            b = src.read(1048576)
                            if not b:
                                break
                            escritos += len(b)
                            if escritos > tope:
                                raise ValueError("descomprimido demasiado grande")
                            dst.write(b)
            log.info("Proyecto %s: descomprimí %s", pid, z.name)
        except zipfile.BadZipFile:
            log.info("Proyecto %s: %s no es un zip bueno", pid, z.name)
        except ValueError as e:
            log.warning("Proyecto %s: no descomprimí %s (%s)", pid, z.name, e)
            shutil.rmtree(destino, ignore_errors=True)
            _poner(pid, aviso=f"No descomprimí {z.name}: se veía sospechoso ({e}).")
    _vistas(pid)
    p = _poner(pid, estado="listo_archivos", etapa="Todo listo para trabajar")
    if p.get("empezar") and p.get("instrucciones"):
        trabajar(pid, cerebro=cerebro)


def _vistas(pid):
    """Una foto chiquita de cada video (a 1/3 de su duración) para la tarjeta."""
    p = _get(pid)
    if not _buscar_ffmpeg():
        return
    carpeta = Path(p["carpeta"])
    vistas = carpeta / ".vistas"
    vistas.mkdir(exist_ok=True)
    nombres = []
    videos = sorted(x for x in carpeta.rglob("*") if _VIDEO.search(x.name) and ".vistas" not in x.parts
                    and "salida" not in x.relative_to(carpeta).parts[:1])
    for v in videos[:24]:
        sale = vistas / (v.stem[:60] + ".jpg")
        if not sale.exists():
            try:
                dur = _duracion(v)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(max(0.5, dur / 3)), "-i", str(v),
                                "-frames:v", "1", "-vf", "scale=320:-2", "-q:v", "6", str(sale)],
                               timeout=60, capture_output=True, **_sin_ventana())
            except Exception as e:
                log.debug("vista de %s: %s", v.name, e)
        if sale.exists():
            nombres.append(sale.name)
    _poner(pid, vistas=nombres)


def _python():
    """El Python de Ónix para que el agente corra scripts (pythonw no enseña nada; el .exe empaquetado no es Python)."""
    raiz = Path(__file__).resolve().parent.parent
    for c in (raiz / ".venv" / "Scripts" / "python.exe", raiz / ".venv" / "bin" / "python"):
        if c.exists():
            return str(c)
    exe = sys.executable or ""
    if getattr(sys, "frozen", False) or not exe:
        return "python"
    return re.sub(r"pythonw(\.exe)?$", lambda m: "python" + (m.group(1) or ""), exe)


def _sin_ventana():
    return {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def _duracion(v):
    if not shutil.which("ffprobe"):
        return 3.0
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(v)],
                       capture_output=True, text=True, timeout=30, **_sin_ventana())
    try:
        return float(r.stdout.strip() or 3)
    except ValueError:
        return 3.0


# ------------------------------------------------------------------ subir del cel por pedazos
def pedazo(pid, nombre, i, datos):
    """Un pedazo (PEDAZO bytes) de un archivo que viene del cel. Se puede mandar en cualquier orden y repetir: lo
    que ya llegó se marca y la app pregunta qué le falta (faltan) para reanudar."""
    with _candado:
        d = _leer()
        p = d.get(pid)
        if not p:
            return {"ok": False, "error": "Ese proyecto ya no existe"}
        a = next((x for x in p["archivos"] if x["ruta"] == _nombre_seguro(Path(nombre).name, 120)), None)
        if not a:
            return {"ok": False, "error": "Ese archivo no es de este proyecto"}
        if a.get("hecho"):                              # ya estaba completo (la app lo mandó otra vez al reanudar)
            return {"ok": True, "completo": True, "todos": all(y.get("hecho") for y in p["archivos"])}
        carpeta = Path(p["carpeta"])
    destino = carpeta / a["ruta"]
    parte = destino.with_name(destino.name + ".part")
    total = a.get("tam") or 0
    n = max(1, -(-total // PEDAZO))
    if not (0 <= i < n) or len(datos) > PEDAZO or (i < n - 1 and len(datos) != PEDAZO):
        return {"ok": False, "error": "Pedazo raro"}
    with _candado:
        modo = "r+b" if parte.exists() else "wb"
        with open(parte, modo) as f:
            f.seek(i * PEDAZO)
            f.write(datos)
        d = _leer()
        x = next(x for x in d[pid]["archivos"] if x["ruta"] == a["ruta"])
        x["pedazos"] = sorted(set(x.get("pedazos") or []) | {i})
        x["bajado"] = min(total, len(x["pedazos"]) * PEDAZO)
        completo = len(x["pedazos"]) == n
        if completo:
            os.replace(parte, destino)
            x["hecho"], x["bajado"] = True, total
        todos = all(y.get("hecho") for y in d[pid]["archivos"])
        d[pid]["etapa"] = "Ya llegó todo" if todos else f"Recibiendo {x['ruta']}"
        d[pid]["t"] = time.time()
        arrancar = todos and d[pid].get("estado") == "subiendo"
        if arrancar:                                   # no espera el «subidos» de la app: el iPhone puede dormirla
            d[pid]["estado"] = "preparando"            # justo después del último pedazo
        _escribir(d)
    if arrancar:
        threading.Thread(target=_listo_archivos, args=(pid, _cerebro_de_pedazos[0]), daemon=True).start()
    return {"ok": True, "completo": completo, "todos": todos}


def faltan(pid):
    """Qué pedazos le faltan a cada archivo (para reanudar una subida que se cortó)."""
    p = _get(pid)
    if not p:
        return {"ok": False, "error": "Ese proyecto ya no existe"}
    salida = {}
    for a in p["archivos"]:
        n = max(1, -(-(a.get("tam") or 0) // PEDAZO))
        salida[a["ruta"]] = [] if a.get("hecho") else [i for i in range(n) if i not in set(a.get("pedazos") or [])]
    return {"ok": True, "faltan": salida, "pedazo": PEDAZO}


# ------------------------------------------------------------------ trabajar
def _manual():
    """El manual de edición (nucleo/video/recetas.md) con la ruta del ayudante puesta."""
    from nucleo.video import herramientas_video as HV
    hv = Path(HV.__file__).resolve()
    try:
        texto = (hv.parent / "recetas.md").read_text(encoding="utf-8")
    except OSError:
        texto = "Ayudante de edición: python HV -h"
    return texto.replace("{HV}", f'"{_python()}" "{hv}"').replace("python HV", "HV")


def _guia(p, carpeta):
    archivos = [a for a in p["archivos"]]
    lineas = []
    for a in archivos:
        if a.get("doc"):
            lineas.append(f"- {a['ruta']} (Google Doc/Sheet en Drive: https://docs.google.com/open?id={a['id']})")
        else:
            lineas.append(f"- {a['ruta']} ({(a.get('tam') or 0) / 1048576:.1f} MB)")
    zips = [z.with_suffix("").name for z in carpeta.rglob("*.zip")]
    h = herramientas(esperar=not _herr_cache[1])     # (al trabajar sí se espera la revisión)
    py = _python()
    ayuda = f'"{py}" "{Path(__file__).resolve()}"'
    return f"""Estás trabajando en un proyecto de archivos de {p['nombre']}. Tu carpeta de trabajo es esta: {carpeta}
Ahí ya están los archivos (bajados de su Drive o subidos desde su cel):
{chr(10).join(lineas)}
{('Los zip ya están descomprimidos en carpetas con su mismo nombre: ' + ', '.join(zips)) if zips else ''}
{('Fotos de referencia que mandó: referencias/') if (carpeta / 'referencias').exists() else ''}

Herramientas: ffmpeg {'sí está' if h['ffmpeg'] else 'NO está (dile que en App › Proyectos le dé Instalar)'}; faster-whisper
{'sí está' if h['whisper'] else 'NO está (dile que en App › Proyectos le dé Instalar)'}. Python: {py}
{'' if h.get('pro') else 'Aún no instala la edición avanzada (App › Proyectos › Instalar): puede faltar algo opcional; el ayudante usa alternativas.'}
No tienes internet ni puedes instalar nada: todo lo que hay está instalado ya. Si el usuario pide herramientas o rutas
de SU compu (otra carpeta, un zip en su escritorio), lo que necesitas ya está aquí: usa esta carpeta y no busques
afuera, salvo que el archivo no esté.

{_manual()}
Además:
- Guarda las transcripciones en salida/transcripciones/ y lo intermedio en salida/tmp/ (para no repetir trabajo si
  algo falla); fotos o capturas que pida en salida/fotos/ en JPG (o lo que pida).
- Si el usuario pidió parámetros exactos (crf, fps, códec, LUFS, duración de cortinillas), esos mandan sobre el manual.

NO TERMINES mientras algo siga corriendo: un render largo (más de unos minutos) lánzalo en segundo plano escribiendo
su salida a un log, y luego revisa en primer plano cada minuto (sleep 60 y mira el log o ffprobe) hasta que acabe;
cuando terminas tu turno, todo lo que dejaste corriendo se mata. Solo cuando el archivo final exista y lo hayas
revisado, escribe el resultado.
Al terminar escribe salida/resultado.json (UTF-8) así:
{{"archivo_final": "salida/<el video o archivo principal>", "resumen": "2-4 frases de qué hiciste",
 "tomas": [{{"video": "...", "problema": "...", "toma": "1", "ok": true, "detalle": "min 0:42 dijo 0110 y debía ser 0111"}}],
 "regrabar": ["lo que hay que volver a grabar, si algo"], "otros": ["salida/fotos", "..."]}}
(tomas y regrabar solo si aplica). NO subas el archivo final a Drive ni lo compartas tú: Ónix lo sube solo al
terminar, a la carpeta del proyecto en su Drive{', y lo comparte con link porque lo pidió' if quiere_compartir(p.get('instrucciones')) else ''},
y pone el link en salida/resultado.json por ti.
Si te pide llenar un Google Doc: lee el doc con {ayuda} doc_texto <id_del_doc> y aplica cambios con
{ayuda} doc_cambios <id_del_doc> cambios.json (cambios.json = lista de requests de documents.batchUpdate; para
imágenes sube primero cada una con {ayuda} subir <ruta> --compartir y usa insertInlineImage con el link directo que
imprime). Si eso falla, no lo intentes por otro lado: anótalo en resultado.json para que el usuario lo haga. No toques lo que pidió no tocar.
"""


def trabajar(pid, instrucciones="", cerebro=None):
    """Lanza al agente de fondo en la carpeta del proyecto. instrucciones extra = «pedir cambios»."""
    p = _get(pid)
    if not p:
        return {"ok": False, "error": "Ese proyecto ya no existe"}
    if p.get("estado") == "trabajando":
        return {"ok": False, "error": "Ya estoy trabajando en ese"}
    if not p.get("archivos"):
        return {"ok": False, "error": "Este proyecto no tiene archivos: toca Reintentar para ver la carpeta otra vez"}
    if not all(a.get("hecho") for a in p["archivos"]):
        return {"ok": False, "error": "Todavía no llegan todos los archivos"}
    extra = str(instrucciones or "").strip()
    texto = p.get("instrucciones") or ""
    marcas = ("\n(Los tiempos entre corchetes, como [1:23], son del VIDEO FINAL que entregaste, el archivo_final de "
              "salida/resultado.json, no de los videos originales: ubica ese momento ahí.)"
              if re.search(r"\[\d+:\d{2}\]", extra) else "")
    if extra and texto:
        texto = (f"{texto}\n\nYA HICISTE ESTO ANTES (lo de salida/ es tu trabajo anterior: úsalo y no empieces de cero). "
                 f"AHORA PIDE ESTOS CAMBIOS:\n{extra}{marcas}")
    elif extra:
        texto = extra + marcas
    if not texto:
        return {"ok": False, "error": "Dime qué quieres que haga con los archivos"}
    jarvis = getattr(cerebro, "jarvis", None) if cerebro else None
    if not jarvis or not hasattr(jarvis, "trabajo_en_proyecto"):
        return {"ok": False, "error": "El cerebro de Ónix no está listo en esta compu, intenta en un minuto"}
    carpeta = Path(p["carpeta"])
    (carpeta / "salida").mkdir(exist_ok=True)
    if extra and p.get("resultado") and not extra.startswith("Sigue donde te quedaste"):
        _guardar_version(pid)                           # lo de ahora queda como v1, v2… antes de cambiarlo
        p = _get(pid)
    hist = (p.get("historial") or []) + ([{"t": time.time(), "pedido": extra}] if extra else [])
    _poner(pid, estado="trabajando", etapa="Ónix está trabajando (esto tarda: transcribe, revisa y edita)", error=None,
           historial=hist[-20:], inicio_trabajo=time.time())
    instr = _guia(p, carpeta) + "\n\nLO QUE PIDE (hazlo completo y de corrido, sin preguntar):\n" + texto
    jarvis.trabajo_en_proyecto(str(carpeta), instr, f"Proyecto {p['nombre']}", "cel", ajeno=True,
                               al_terminar=lambda r: threading.Thread(target=_al_terminar, args=(pid, r, cerebro),
                                                                      daemon=True).start())
    return {"ok": True, "texto": "Va, ya me puse a trabajar. Te aviso cuando quede."}


def subir_resultado(pid):
    """Sube a Drive el archivo final que ya está (cuando no se pudo al terminar: Google sin permiso de Drive)."""
    p = _get(pid)
    res = dict((p or {}).get("resultado") or {})
    if not p or not res.get("archivo_final"):
        return {"ok": False, "error": "Este proyecto todavía no tiene archivo final"}
    ruta = Path(p["carpeta"]) / res["archivo_final"]
    if not ruta.is_file():
        return {"ok": False, "error": "No encuentro el archivo final en la carpeta del proyecto"}
    token = _token()
    if not token or permiso_drive(token) is False:
        _poner(pid, permiso_drive=False)
        return {"ok": False, "error": "Primero conecta Google con permiso de Drive (el botón de arriba) y regresa"}
    try:
        fid, link = _subir_drive(ruta, token, p.get("drive_id") if p.get("drive_tipo") == "folder" else None,
                                 compartir=quiere_compartir(p.get("instrucciones")))
    except Exception as e:
        log.warning("Proyecto %s: no pude subirlo a Drive: %s", pid, e)
        return {"ok": False, "error": "No pude subirlo a tu Drive, intenta otra vez en un momento"}
    res.update(drive_id=fid, link=link, compartido=quiere_compartir(p.get("instrucciones")))
    res.pop("error_drive", None)
    try:
        (Path(p["carpeta"]) / "salida" / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                                                     encoding="utf-8")
    except OSError:
        pass
    _poner(pid, resultado=res, permiso_drive=None)
    return {"ok": True, "texto": "Listo, ya está en tu Drive", "link": link}


def editar_video(pid, opciones, nota="", cerebro=None):
    """El formulario corto «Editar video»: unir, silencios, subtítulos, portada, audio, 1080p..."""
    pedidos = [OPCIONES_VIDEO[o] for o in opciones or [] if o in OPCIONES_VIDEO]
    if not pedidos and not nota:
        return {"ok": False, "error": "Escoge al menos una cosa"}
    texto = ("Edita los videos de esta carpeta en un video final (salida/final.mp4):\n- " + "\n- ".join(pedidos) +
             (f"\nAdemás: {nota}" if nota else ""))
    p = _get(pid)
    if p and p.get("resultado"):
        return trabajar(pid, texto, cerebro)
    _poner(pid, instrucciones=texto if not (p or {}).get("instrucciones") else p["instrucciones"] + "\n\n" + texto)
    return trabajar(pid, cerebro=cerebro)


# ------------------------------------------------------------------ ver el resultado en la app
_AUDIO = re.compile(r"\.(m4a|mp3|wav|aac|ogg|opus|flac)$", re.I)
_IMAGEN = re.compile(r"\.(jpe?g|png|gif|webp|heic)$", re.I)
_TIPOS = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm", ".mkv": "video/x-matroska",
          ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".aac": "audio/aac", ".ogg": "audio/ogg",
          ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp",
          ".pdf": "application/pdf"}


def tipo_de(ruta):
    return _TIPOS.get(Path(ruta).suffix.lower(), "application/octet-stream")


def _clase_de(ruta):
    n = Path(str(ruta or "")).name
    return ("video" if _VIDEO.search(n) else "audio" if _AUDIO.search(n) else "imagen" if _IMAGEN.search(n)
            else "pdf" if n.lower().endswith(".pdf") else "archivo")


def _codec_h264():
    """El codificador para la vista previa: el del ayudante de video (NVIDIA / Apple) si está; si no, libx264."""
    try:
        from nucleo.video import herramientas_video as HV
        return HV.codificador()
    except Exception:
        return "libx264"


def vista_previa(ruta, destino):
    """Para el cel: MP4 H.264 hasta 720p, ~2.5 Mbps, AAC 128k y +faststart (se puede adelantar sin bajarlo todo), más
    un póster JPG. Un audio sale como m4a. Regresa {"previa": Path|None, "poster": Path|None}."""
    ruta, destino = Path(ruta), Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    clase = _clase_de(ruta)
    salida = {"previa": None, "poster": None}
    if not _buscar_ffmpeg() or clase not in ("video", "audio"):
        return salida
    if clase == "audio":
        sale = destino / ".vista_previa.m4a"
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ruta), "-vn", "-c:a", "aac", "-b:a", "128k",
                            "-movflags", "+faststart", str(sale)], capture_output=True, timeout=1800, **_sin_ventana())
        salida["previa"] = sale if r.returncode == 0 and sale.exists() else None
        return salida
    sale = destino / ".vista_previa.mp4"
    vf = "scale='min(1280,iw)':-2:flags=lanczos,format=yuv420p"
    for cod in dict.fromkeys([_codec_h264(), "libx264"]):
        v = (["-c:v", cod, "-b:v", "2500k", "-maxrate", "3000k", "-bufsize", "5000k"] +
             (["-preset", "veryfast", "-profile:v", "high"] if cod == "libx264" else []))
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(ruta), "-map", "0:v:0", "-map", "0:a:0?",
                            "-vf", vf, *v, "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-movflags", "+faststart", str(sale)],
                           capture_output=True, timeout=3600, **_sin_ventana())
        if r.returncode == 0 and sale.exists() and sale.stat().st_size > 0:
            salida["previa"] = sale
            break
        log.info("Vista previa con %s no salió: %s", cod, (r.stderr or b"")[-300:])
    poster = destino / ".poster.jpg"
    try:
        dur = _duracion(ruta)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(min(max(1.0, dur * 0.1), max(0.0, dur - 0.1))),
                        "-i", str(ruta), "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2", "-q:v", "4", str(poster)],
                       capture_output=True, timeout=120, **_sin_ventana())
    except Exception as e:
        log.debug("póster: %s", e)
    salida["poster"] = poster if poster.exists() else None
    return salida


def _rel(carpeta, x):
    return str(Path(x).relative_to(carpeta)).replace("\\", "/")


def _guardar_version(pid):
    """Antes de pedir cambios: el resultado de ahora queda como v1, v2… en salida/versiones/ (para cambiar entre
    versiones en la app). El archivo final se copia (no se mueve: el agente lo usa de base para los cambios)."""
    p = _get(pid)
    res = (p or {}).get("resultado") or {}
    if not p or not res.get("archivo_final"):
        return
    carpeta = Path(p["carpeta"])
    final = carpeta / res["archivo_final"]
    if not _dentro(carpeta, final) or not final.is_file():
        return
    versiones = list(p.get("versiones") or [])
    n = (max((v.get("n", 0) for v in versiones), default=0)) + 1
    dest = carpeta / "salida" / "versiones" / f"v{n}"
    try:
        dest.mkdir(parents=True, exist_ok=True)
        copia = dest / final.name
        if final.stat().st_size > shutil.disk_usage(dest).free * 0.6:
            copia = None                          # sin espacio para otra copia: solo la vista previa
        else:
            shutil.copy2(final, copia)
        v = {"n": n, "t": time.time(), "resumen": (res.get("resumen") or "")[:600],
             "final": _rel(carpeta, copia) if copia else None, "clase": res.get("clase")}
        for k in ("previa", "poster"):
            x = carpeta / str(res.get(k) or "")
            if res.get(k) and _dentro(carpeta, x) and x.is_file():
                shutil.copy2(x, dest / x.name)
                v[k] = _rel(carpeta, dest / x.name)
        versiones.append(v)
        _poner(pid, versiones=versiones[-12:])
    except OSError as e:
        log.warning("Proyecto %s: no guardé la versión anterior (%s)", pid, e)


def ruta_de(pid, v="previa", version=None):
    """El archivo que pide la app (previa, final o poster; de la versión actual o de una anterior), solo si está
    dentro de la carpeta del proyecto. (Path, tipo) o (None, None)."""
    p = _get(pid)
    if not p or v not in ("previa", "final", "poster"):
        return None, None
    carpeta = Path(p["carpeta"])
    if version not in (None, "", "actual"):
        try:
            n = int(version)
        except (TypeError, ValueError):
            return None, None
        datos = next((x for x in p.get("versiones") or [] if x.get("n") == n), None) or {}
    else:
        datos = {**(p.get("resultado") or {})}
        datos["final"] = datos.get("archivo_final")
    rel = datos.get(v)
    if not rel and v == "previa" and _clase_de(datos.get("final")) in ("imagen", "pdf"):
        rel = datos.get("final")                  # una imagen o un PDF se ve tal cual
    if not rel:
        return None, None
    ruta = carpeta / rel
    if not _dentro(carpeta, ruta) or not ruta.is_file():
        return None, None
    return ruta, tipo_de(ruta)


def info_de(pid, v="previa", version=None):
    ruta, tipo = ruta_de(pid, v, version)
    if not ruta:
        return {"ok": False, "error": "Ese archivo ya no está en la compu"}
    return {"ok": True, "tam": ruta.stat().st_size, "tipo": tipo, "nombre": ruta.name}


def _revision(p):
    """Mientras trabaja: las últimas fotos de revisión que sacó el agente (chiquitas, para verlas en el cel)."""
    carpeta = Path(p["carpeta"]) / "salida"
    if not carpeta.is_dir():
        return []
    desde = float(p.get("inicio_trabajo") or 0)
    fotos = []
    for x in carpeta.rglob("*.jpg"):
        partes = x.relative_to(carpeta).parts
        if "versiones" in partes or x.name.startswith("."):
            continue
        try:
            m = x.stat().st_mtime
        except OSError:
            continue
        if m >= desde:
            fotos.append((m, x))
    fotos.sort(reverse=True)
    salida = []
    for _, x in fotos[:3]:
        try:
            try:
                import io

                from PIL import Image
                im = Image.open(x)
                im.thumbnail((480, 480))
                buf = io.BytesIO()
                im.convert("RGB").save(buf, "JPEG", quality=70)
                datos = buf.getvalue()
            except ImportError:
                datos = x.read_bytes() if x.stat().st_size < 300 * 1024 else None
            if datos:
                salida.append({"nombre": x.stem[:60], "img": "data:image/jpeg;base64," + base64.b64encode(datos).decode()})
        except Exception:
            continue
    return list(reversed(salida))


def _sin_links(res):
    """El resultado.json lo escribe el agente que trabajó con archivos de otros: el link y el id de Drive no se le
    creen (podía poner «Abrir en Drive» hacia cualquier página). Solo los pone _subir_drive, después de subirlo."""
    res = res if isinstance(res, dict) else {}
    for k in ("link", "drive_id", "compartido"):
        res.pop(k, None)
    return res


def _al_terminar(pid, respuesta, cerebro):
    p = _get(pid)
    if not p:
        return
    carpeta = Path(p["carpeta"])
    res = {}
    try:
        res = json.loads((carpeta / "salida" / "resultado.json").read_text(encoding="utf-8")) or {}
    except Exception:
        # terminó sin resultado.json (p. ej. dejó un render en segundo plano y cerró su turno: ese render se muere):
        # no es «listo». Se le pide que siga, hasta 2 veces, antes de avisarte
        n = int(p.get("seguir_auto") or 0)
        if n < 2 and not re.match(r"No pude terminar", respuesta or ""):
            log.info("Proyecto %s: terminó sin resultado.json, le pido que siga (%d)", pid, n + 1)
            _poner(pid, estado="listo_archivos", seguir_auto=n + 1)
            r = trabajar(pid, "Sigue donde te quedaste: tu turno anterior terminó sin salida/resultado.json (si dejaste "
                              "un render en segundo plano, se murió al cerrar tu turno). Revisa qué falta en salida/, "
                              "termínalo esperando en primer plano y no cierres tu turno hasta escribir resultado.json.",
                         cerebro=cerebro)
            if r.get("ok"):
                return
    _poner(pid, seguir_auto=0)
    res = _sin_links(res)
    res.setdefault("resumen", (respuesta or "").strip()[:1500])
    final = res.get("archivo_final")
    ruta = (carpeta / final) if final else None
    if ruta and (not _dentro(carpeta, ruta) or not ruta.is_file()):
        ruta = None
    if ruta is None:                                    # no lo dijo: el video más nuevo de salida/
        candidatos = sorted((x for x in (carpeta / "salida").rglob("*") if _VIDEO.search(x.name) and "tmp" not in x.parts),
                            key=lambda x: x.stat().st_mtime, reverse=True)
        ruta = candidatos[0] if candidatos else None
    if ruta:
        res["archivo_final"] = str(ruta.relative_to(carpeta)).replace("\\", "/")
        res["tam"] = ruta.stat().st_size
        res["duracion"] = round(_duracion(ruta)) if _VIDEO.search(ruta.name) else None
        res["clase"] = _clase_de(ruta)
        _poner(pid, etapa="Preparando la vista para tu cel")
        try:                                            # para verlo en la app sin bajar el original
            vp = vista_previa(ruta, carpeta / "salida")
            for k in ("previa", "poster"):
                res[k] = _rel(carpeta, vp[k]) if vp[k] else None
        except Exception as e:
            log.warning("Proyecto %s: no pude hacer la vista previa (%s)", pid, e)
        token = _token()
        if token and permiso_drive(token) is not False:
            _poner(pid, etapa="Subiendo el resultado a tu Drive")
            try:
                fid, link = _subir_drive(ruta, token, p.get("drive_id") if p.get("drive_tipo") == "folder" else None,
                                         compartir=quiere_compartir(p.get("instrucciones")))
                res.update(drive_id=fid, link=link, compartido=quiere_compartir(p.get("instrucciones")))
            except Exception as e:
                log.warning("Proyecto %s: no pude subirlo a Drive: %s", pid, e)
                res["error_drive"] = "No pude subirlo a tu Drive" + (": reconecta Google para Drive" if
                                                                      isinstance(e, urllib.error.HTTPError) and e.code in (401, 403) else "")
        else:
            res["error_drive"] = "Conecta Google con permiso de Drive para que lo suba solo"
    try:
        (carpeta / "salida" / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    # sin archivo final no es «listo» (antes salía Listo sin video): queda con Reintentar y lo que dijo el agente
    malo = not ruta and (re.match(r"No pude terminar", respuesta or "") or not res.get("tomas"))
    _poner(pid, estado="error" if malo else "listo", etapa="", resultado=res,
           error=(("Terminó sin el video final. " if not ruta else "") + (respuesta or "")[:300]) if malo else None)
    if malo:
        try:
            cel = getattr(cerebro, "cel", None)
            if cel:
                cel.mandar(f"«{p['nombre']}» no terminó el video final. Ábrelo en Proyectos y dale Reintentar o "
                           "Pedir cambios.", directo=True)
        except Exception:
            pass
        return
    texto = f"«{p['nombre']}» quedó" + (f": {res['link']}" if res.get("link") else
                                         f". Está en {ruta}" if ruta else f". {res.get('resumen', '')[:300]}")
    try:
        cel = getattr(cerebro, "cel", None)
        if cel:
            cel.mandar(f"Proyecto listo. {texto}", directo=True)
        if ruta and not res.get("link") and ruta.stat().st_size <= 50 * 1048576:
            from nucleo import celular as CEL
            CEL.subir_buzon(getattr(cerebro, "cfg", None) or _cfg(), ruta, nota=f"Proyecto {p['nombre']}")
    except Exception as e:
        log.debug("aviso del proyecto: %s", e)


def _cfg():
    try:
        from nucleo import acciones as A
        return A.cargar_json("config.json", {})
    except Exception:
        return {}


def al_arrancar(cerebro=None):
    """Al prender Ónix: lo que se estaba bajando sigue solo; lo que se estaba trabajando quedó a medias (el agente
    vive dentro de Ónix) y se marca para Reintentar. También avisa en el log si faltan ffmpeg o faster-whisper."""
    try:
        with _candado:
            d = _leer()
        for pid, p in d.items():
            if p.get("estado") in ("listando", "descargando") and p.get("origen") == "drive":
                _arrancar_bajada(pid, cerebro)
            elif p.get("estado") == "preparando" or (p.get("estado") == "subiendo" and p.get("archivos")
                                                       and all(a.get("hecho") for a in p["archivos"])):
                threading.Thread(target=_listo_archivos, args=(pid, cerebro), daemon=True).start()
            elif p.get("estado") == "trabajando":
                _poner(pid, estado="error", etapa="", error="Ónix se reinició a medio trabajo. Toca Reintentar: lo que "
                                                            "ya hizo está en salida/ y lo aprovecha.")
        h = herramientas()
        if h["faltan"] and d:
            log.warning("Proyectos: %s", h["aviso"])
    except Exception as e:
        log.warning("Proyectos al arrancar: %s", e)


# ------------------------------------------------------------------ lo que pide la app
def lista():
    with _candado:
        d = _leer()
    ps = sorted(d.values(), key=lambda p: -(p.get("t") or 0))
    return [_resumen(p) for p in ps[:20]]


def atender(datos, cerebro=None):
    """App › Proyectos. accion: lista, detalle, crear, faltan, subidos, trabajar, cambios, editar_video, reintentar,
    borrar, herramientas, permiso."""
    accion = str(datos.get("accion") or "lista")
    pid = str(datos.get("id") or "")
    if cerebro is not None:
        _cerebro_de_pedazos[0] = cerebro
    if accion == "lista":
        return {"ok": True, "proyectos": lista(), "herramientas": herramientas(),
                "opciones_video": [{"id": k, "texto": v} for k, v in OPCIONES_VIDEO.items()]}
    if accion == "herramientas":
        return {"ok": True, **herramientas()}
    if accion == "instalar_herramientas":                # App › Proyectos › Instalar (ya no «corre INSTALAR_VIDEO»)
        instalar_herramientas()
        return {"ok": True, **herramientas()}
    if accion == "permiso":
        return {"ok": True, "drive": permiso_drive()}
    if accion == "crear":
        return crear(datos.get("nombre", ""), datos.get("link", ""), datos.get("instrucciones", ""),
                     datos.get("archivos"), datos.get("fotos"), datos.get("empezar", True), cerebro)
    p = _get(pid)
    if not p:
        return {"ok": False, "error": "Ese proyecto ya no existe"}
    if accion == "detalle":
        return {"ok": True, "proyecto": _resumen(p, detalle=True)}
    if accion == "video_info":                          # la nube pregunta cuánto pesa antes de pasarlo por pedazos
        return info_de(pid, str(datos.get("v") or "previa"), datos.get("ver"))
    if accion == "faltan":
        return faltan(pid)
    if accion == "subidos":                             # la app terminó de subir: a trabajar
        if not all(a.get("hecho") for a in p["archivos"]):
            return {**faltan(pid), "ok": False, "error": "Faltan pedazos"}
        if p.get("estado") == "subiendo":               # (si el último pedazo ya lo arrancó, no otra vez)
            _poner(pid, estado="preparando")
            threading.Thread(target=_listo_archivos, args=(pid, cerebro), daemon=True).start()
        return {"ok": True}
    if accion == "trabajar":
        if datos.get("instrucciones") and not p.get("instrucciones"):
            _poner(pid, instrucciones=str(datos["instrucciones"])[:20000])
            return trabajar(pid, cerebro=cerebro)
        return trabajar(pid, datos.get("instrucciones", "") if p.get("resultado") else "", cerebro)
    if accion == "cambios":                             # «Pedir cambios» sobre el resultado
        return trabajar(pid, datos.get("texto", ""), cerebro)
    if accion == "editar_video":
        return editar_video(pid, datos.get("opciones") or [], datos.get("nota", ""), cerebro)
    if accion == "subir_drive":                         # ya conectaste Google con Drive: sube el resultado que ya está
        return subir_resultado(pid)
    if accion == "reintentar":
        archivos = p.get("archivos") or []
        # sin archivos (Drive sin permiso, privada o vacía): otra vez a ver la carpeta, nunca a trabajar con nada
        if p.get("origen") == "drive" and (not archivos or not all(a.get("hecho") for a in archivos)):
            _poner(pid, estado="descargando" if archivos else "listando", error=None, etapa="Reintentando")
            _arrancar_bajada(pid, cerebro)
            return {"ok": True, "texto": "Sigo donde se quedó"}
        if p.get("origen") == "subida" and not all(a.get("hecho") for a in archivos):
            _poner(pid, estado="subiendo", error=None, etapa="Esperando tus archivos")
            return {"ok": True, "texto": "Escoge otra vez los archivos en el cel y sigo donde se quedó"}
        if p.get("estado") in ("subiendo", "preparando"):
            _poner(pid, estado="preparando", error=None)
            threading.Thread(target=_listo_archivos, args=(pid, cerebro), daemon=True).start()
            return {"ok": True, "texto": "Va, preparo los archivos"}
        _poner(pid, estado="listo_archivos", error=None)
        return trabajar(pid, cerebro=cerebro)
    if accion == "borrar":                              # se quita de la lista; tus archivos se quedan en la carpeta
        with _candado:
            d = _leer()
            d.pop(pid, None)
            _escribir(d)
        return {"ok": True, "texto": f"Lo quité de la lista. Los archivos siguen en {p['carpeta']}"}
    return {"ok": False, "error": "No conozco esa acción"}


def para_jarvis(texto=""):
    """«¿Cómo va el proyecto?»: una línea por proyecto reciente."""
    ps = lista()[:5]
    if not ps:
        return "No tienes proyectos de archivos."
    nombres = {"listando": "viendo la carpeta", "descargando": "bajando archivos", "subiendo": "esperando tus archivos",
               "preparando": "preparando", "listo_archivos": "con todo listo para trabajar", "trabajando": "trabajando",
               "listo": "listo", "error": "con un problema"}
    salida = []
    for p in ps:
        linea = f"{p['nombre']}: {nombres.get(p['estado'], p['estado'])}"
        if p["estado"] in ("descargando", "subiendo"):
            linea += f" ({p['hechos']} de {p['total']} archivos, {p['pct']}%)"
        if p.get("error"):
            linea += f". {p['error']}"
        r = p.get("resultado") or {}
        if r.get("link"):
            linea += f". Link: {r['link']}"
        if r.get("regrabar"):
            linea += ". Hay que regrabar: " + "; ".join(r["regrabar"])
        salida.append(linea)
    return "\n".join(salida)


# ------------------------------------------------------------------ ayudantes para el agente (sin imprimir tokens)
def _main(argv):
    """python proyectos.py doc_texto <id> | doc_cambios <id> cambios.json | subir <ruta> [--compartir]"""
    if not argv:
        print(_main.__doc__)
        return 2
    token = _token()
    if not token:
        print("No hay Google conectado en esta compu (Ajustes de la app › Conectar Google)")
        return 1
    que = argv[0]
    try:
        if que == "doc_texto":
            d = _api(f"https://docs.googleapis.com/v1/documents/{argv[1]}", token)
            for bloque in (d.get("body") or {}).get("content") or []:
                par = bloque.get("paragraph")
                if par:
                    texto = "".join((e.get("textRun") or {}).get("content", "") for e in par.get("elements") or [])
                    print(f"[{bloque.get('startIndex', 0)}] {texto}", end="" if texto.endswith("\n") else "\n")
                elif bloque.get("table"):
                    print(f"[{bloque.get('startIndex', 0)}] (tabla de {len(bloque['table'].get('tableRows') or [])} filas)")
            return 0
        if que == "doc_cambios":
            pedidos = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
            r = _api(f"https://docs.googleapis.com/v1/documents/{argv[1]}:batchUpdate", token, "POST", {"requests": pedidos})
            print(f"Listo: {len(r.get('replies') or [])} cambios")
            return 0
        if que == "subir":
            fid, link = _subir_drive(argv[1], token, compartir="--compartir" in argv)
            print(link)
            if "--compartir" in argv:
                print(f"Directo (para insertInlineImage): https://drive.google.com/uc?export=view&id={fid}")
            return 0
    except urllib.error.HTTPError as e:
        print(f"Google contestó {e.code}: {e.read()[:300].decode('utf-8', 'ignore')}")
        return 1
    print(_main.__doc__)
    return 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(_main(sys.argv[1:]))
