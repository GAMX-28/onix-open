"""Tu PC y tu nube como si fueran la misma compu.

Lo que hace:
- Copia tus carpetas entre tu PC y la nube (Escritorio, Documentos, C:\\dev y lo de Ónix; Descargas e Imágenes si
  las prendes en la app). Lo que cambias de un lado aparece del otro en segundos. Usa Syncthing, que va directo
  de tu PC a tu nube por Tailscale: no pasa por ningún servidor de nadie y nada queda abierto a internet.
- Las claves NO se copian (.env, llaves, config.json de Ónix): cada compu tiene las suyas.
- Si algo se cambió en los dos lados a la vez, se quedan las dos versiones (la otra con «sync-conflict» en el
  nombre) y la app te avisa. Lo que se borra se guarda 30 días en una papelera escondida (.stversions).
- Encargos: lo que le pides a Ónix que solo se puede en tu PC (abrir una app, tu pantalla) con la PC apagada, se
  queda apuntado y al prenderla te pregunta si lo hace.

Se conecta una vez desde tu PC con CONECTAR_PC_Y_NUBE.bat. Después Ónix lo prende solo.

Uso por consola (lo usa el .bat; en la nube lo llama la PC por ssh):
    python -m nucleo.sincro conectar          (en tu PC: instala y conecta todo)
    python nucleo/sincro.py instalar-aqui      (en la nube)
    python nucleo/sincro.py emparejar --otro ID --otro-ip IP --carpetas a,b
    python -m nucleo.sincro estado
"""
import hashlib
import io
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

if __package__ in (None, ""):                       # corriendo como script (en la nube, por ssh)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
EN_LA_NUBE = bool(os.environ.get("ONIX_NUBE")) or not ES_WINDOWS
SIN_VENTANA = 0x08000000 if ES_WINDOWS else 0

from nucleo import mi_nube as _mi_nube
NUBE_SSH = _mi_nube.ssh()
NUBE_PY = "~/onix/.venv/bin/python ~/onix/nucleo/sincro.py"
API = os.environ.get("ONIX_SINCRO_API") or "http://127.0.0.1:8384"
PUERTO = 22000

ONIX = Path.home() / ".onix"
ESTADO = ONIX / "sincro.json"                       # de esta compu (no se copia)
ENCARGOS = ONIX / "encargos"
if ES_WINDOWS:
    BASE = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "Onix" / "sincro"
    HOME_ST = BASE / "config"
    BIN = BASE / "syncthing.exe"
else:
    BASE = Path.home() / ".local" / "share" / "onix-sincro"
    HOME_ST = Path.home() / ".config" / "onix-sincro"
    BIN = BASE / "syncthing"

# ---------------------------------------------------------------- qué se copia
COMUNES = [
    "// Lo que no se copia entre tu PC y tu nube. Ónix escribe este archivo y él mismo no se copia.",
    "(?d)desktop.ini", "(?d)Thumbs.db", "(?d).DS_Store", "(?d)~$*", "(?d)*.tmp", "(?d)*.crdownload", "(?d)*.part",
    "// Claves: cada compu tiene las suyas",
    ".env", ".env.*", "*.key", "*.pem", "*.pfx", "*.p12", "id_rsa*", "id_ed25519*", "config_local.h", "*.kdbx",
    "credentials*.json", "secret*.json", "service-account*.json", "service_account*.json", ".npmrc", ".pypirc",
    ".netrc", ".git-credentials",
]
PROYECTOS = COMUNES + [
    "// Lo que se vuelve a generar solo (pesa mucho y no sirve copiarlo)",
    "(?d)node_modules", "(?d).venv", "(?d)venv", "(?d)__pycache__", "(?d)*.pyc", "(?d).pio", "(?d).next",
    "(?d).turbo", "(?d).gradle", "(?d).pytest_cache", "(?d).mypy_cache",
    "// Bases de datos y bitácoras que se usan en vivo",
    "*.log", "*.db", "*.db-*", "*.sqlite", "*.sqlite3",
    "// Ónix: sus claves, modelos y compilados se quedan en cada compu",
    "/onix/config.json", "/onix/contactos.json", "/onix/nube_conexion.json", "/onix/nube/nube.json",
    "/onix/modelos", "/onix/Onix.exe", "/onix/app_cel/dist", "/onix/build", "/onix/dist",
]
_DE_ONIX = ["recordatorios.json", "memoria.md", "repaso.json", "precios.json", "pedidos.json", "gamz.json",
            "caratula.json", "aprendidas.json", "vocabulario.json", "rutinas_corridas.json", "canvas_avisados.json",
            "estudio_avisados.json", "correos.json", "resumen_enviado.txt", "resumen_noche.txt", "huella_voz.json",
            "plantillas.json", "gastos_pendientes.json", "horas.json", "platica.jsonl", "pedidos_avisados.json"]
ONIX_IGNORA = (["// Lo de Ónix que es igual en tu PC y en tu nube (lo demás es de cada compu)"]
               + [f"!/{n}" for n in _DE_ONIX]
               + ["!/plantillas_fotos", "!/plantillas_fotos/**", "!/encargos", "!/encargos/**", "*"])


def _carpetas_usuario():
    try:
        from nucleo import acciones as A
        c = A.carpetas_usuario()
    except Exception:
        c = {}
    return {"Escritorio": c.get("Escritorio") or str(Path.home() / "Desktop"),
            "Documentos": c.get("Documentos") or str(Path.home() / "Documents")}


def carpetas():
    """[{id, nombre, ruta (en ESTA compu), defecto, ignora, nota}]"""
    u = _carpetas_usuario() if ES_WINDOWS else {"Escritorio": str(Path.home() / "Desktop"),
                                                 "Documentos": str(Path.home() / "Documents")}
    dev = "C:\\dev" if ES_WINDOWS else str(Path.home() / "dev")
    return [
        {"id": "onix-escritorio", "nombre": "Escritorio", "ruta": u["Escritorio"], "defecto": True, "ignora": COMUNES},
        {"id": "onix-documentos", "nombre": "Documentos", "ruta": u["Documentos"], "defecto": True, "ignora": COMUNES},
        {"id": "onix-proyectos", "nombre": "Proyectos", "ruta": dev, "defecto": True, "ignora": PROYECTOS,
         "nota": "C:\\dev, con su historial de Git. Sin node_modules, .venv ni claves."},
        {"id": "onix-datos", "nombre": "Lo de Ónix", "ruta": str(ONIX), "defecto": True, "ignora": ONIX_IGNORA,
         "nota": "Recordatorios, lo que le has contado, tu plática, pedidos y plantillas."},
        {"id": "onix-descargas", "nombre": "Descargas", "ruta": str(Path.home() / "Downloads"), "defecto": False,
         "ignora": COMUNES},
        {"id": "onix-imagenes", "nombre": "Imágenes", "ruta": str(Path.home() / "Pictures"), "defecto": False,
         "ignora": COMUNES},
    ]


def carpeta(cid):
    return next((c for c in carpetas() if c["id"] == cid), None)


def estado_local():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _guardar_estado(d):
    ONIX.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def activo():
    return bool(estado_local().get("activo"))


# ---------------------------------------------------------------- Syncthing: bajarlo y prenderlo
def _arq():
    m = platform.machine().lower()
    return {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(m, m)


def _bajar(url, espera=120):
    req = urllib.request.Request(url, headers={"User-Agent": "Onix", "Accept": "application/octet-stream, */*"})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return r.read()


def version_mas_nueva():
    d = json.loads(_bajar("https://api.github.com/repos/syncthing/syncthing/releases/latest", 30))
    return d["tag_name"]


def version_instalada():
    if not BIN.exists():
        return None
    try:
        r = subprocess.run([str(BIN), "--version"], capture_output=True, text=True, timeout=15,
                           creationflags=SIN_VENTANA)
        m = re.search(r"\bv\d+\.\d+\.\d+\S*", r.stdout or "")
        return m.group(0) if m else None
    except Exception:
        return None


def instalar_binario(tag=None):
    """Baja Syncthing de su página oficial en GitHub (la versión tag, o la más nueva), revisa su huella SHA-256
    y lo deja en BASE. Regresa la versión."""
    if tag and version_instalada() == tag:
        return tag
    api = "https://api.github.com/repos/syncthing/syncthing/releases/" + (f"tags/{tag}" if tag else "latest")
    rel = json.loads(_bajar(api, 30))
    tag = rel["tag_name"]
    if version_instalada() == tag:                   # ya está esa: no la vuelve a bajar
        return tag
    sistema, ext = ("windows", ".zip") if ES_WINDOWS else ("linux", ".tar.gz")
    nombre = f"syncthing-{sistema}-{_arq()}-{tag}{ext}"
    urls = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
    if nombre not in urls or "sha256sum.txt.asc" not in urls:
        raise RuntimeError(f"No encontré {nombre} en la página de Syncthing")
    sumas = _bajar(urls["sha256sum.txt.asc"], 30).decode("utf-8", "ignore")
    esperada = next((ln.split()[0] for ln in sumas.splitlines() if ln.strip().endswith(nombre)), None)
    datos = _bajar(urls[nombre], 300)
    if not esperada or hashlib.sha256(datos).hexdigest() != esperada.lower():
        raise RuntimeError("La descarga de Syncthing no coincide con su huella; no la instalé")
    BASE.mkdir(parents=True, exist_ok=True)
    destino = BIN.with_name(BIN.name + ".nuevo")
    if ES_WINDOWS:
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            # el programa está en la carpeta de arriba (adentro hay otros archivos con nombres parecidos)
            miembro = next(n for n in z.namelist() if n.count("/") == 1 and n.endswith("/syncthing.exe"))
            destino.write_bytes(z.read(miembro))
    else:
        with tarfile.open(fileobj=io.BytesIO(datos), mode="r:gz") as t:
            # el programa es syncthing-linux-xxx/syncthing; ojo: también trae etc/freebsd-rc/syncthing (un script)
            miembro = next(m for m in t.getmembers()
                           if m.isfile() and m.name.strip("./").count("/") == 1 and m.name.endswith("/syncthing"))
            destino.write_bytes(t.extractfile(miembro).read())
        destino.chmod(0o755)
    detener()
    for intento in range(10):                        # en Windows el .exe tarda en soltarse
        try:
            os.replace(destino, BIN)
            break
        except PermissionError:
            if intento == 9:
                raise
            time.sleep(1)
    log.info("Syncthing %s instalado en %s", tag, BIN)
    return tag


def _entorno():
    e = dict(os.environ)
    e.update({"STGUIADDRESS": "127.0.0.1:8384", "STNODEFAULTFOLDER": "1", "STNOUPGRADE": "1"})
    return e


_UNIDAD = "onix-sincro.service"


def instalar_servicio_linux():
    """En la nube: Syncthing como servicio de systemd (arranca solo con el servidor)."""
    import getpass
    unidad = f"""[Unit]
Description=Onix: tus archivos entre tu PC y la nube (Syncthing)
After=network-online.target tailscaled.service
Wants=network-online.target

[Service]
User={getpass.getuser()}
Environment=HOME={Path.home()}
Environment=STGUIADDRESS=127.0.0.1:8384
Environment=STNODEFAULTFOLDER=1
Environment=STNOUPGRADE=1
ExecStart={BIN} serve --no-browser --home={HOME_ST}
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
"""
    del unidad   # la escribe onix-admin (nube/onix-admin, la misma de arriba): Ónix no escribe en /etc
    subprocess.run(["sudo", "-n", "/usr/local/sbin/onix-admin", "sincro-instalar"], check=True, capture_output=True)


def corriendo():
    try:
        _llamar("GET", "/rest/system/ping", espera=3)
        return True
    except Exception:
        return False


def prender():
    """Que Syncthing esté corriendo. En tu PC lo arranca escondido (sigue aunque reinicies Ónix); en la nube lo
    maneja systemd."""
    if corriendo():
        return True
    if not BIN.exists():
        return False
    if ES_WINDOWS:
        HOME_ST.mkdir(parents=True, exist_ok=True)
        orden = [str(BIN), "serve", "--no-browser", f"--home={HOME_ST}"]
        with open(BASE / "syncthing.log", "ab") as bitacora:
            try:      # que siga aunque se cierre Ónix (CREATE_BREAKAWAY_FROM_JOB | CREATE_NEW_PROCESS_GROUP)
                subprocess.Popen(orden, env=_entorno(), cwd=str(BASE), stdout=bitacora, stderr=bitacora,
                                 stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA | 0x01000000 | 0x00000200)
            except OSError:
                subprocess.Popen(orden, env=_entorno(), cwd=str(BASE), stdout=bitacora, stderr=bitacora,
                                 stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA | 0x00000200)
    else:
        subprocess.run(["sudo", "-n", "/usr/local/sbin/onix-admin", "reiniciar", "onix-sincro"], capture_output=True)
    for _ in range(150 if not ES_WINDOWS else 60):      # la primera vez en la nube puede tardar (llaves, base)
        if corriendo():
            return True
        time.sleep(1)
    return False


def _por_que_no_arranca():
    """En la nube: lo que dice systemd de Syncthing, para saber por qué no prendió."""
    partes = []
    for orden in (["systemctl", "is-active", _UNIDAD],
                  ["journalctl", "-u", _UNIDAD, "-n", "25", "--no-pager", "-o", "cat"],   # ubuntu está en «adm»
                  ["ss", "-ltn", "sport = :8384"]):
        try:
            r = subprocess.run(orden, capture_output=True, text=True, timeout=15)
            partes.append(f"$ {' '.join(x for x in orden if x != 'sudo')}\n{(r.stdout or r.stderr).strip()}")
        except Exception as e:
            partes.append(f"$ {' '.join(orden)}: {e}")
    try:
        partes.append("config.xml: " + ("sí existe" if (HOME_ST / "config.xml").exists() else "no existe"))
    except OSError:
        pass
    return "\n".join(partes)


def detener():
    try:
        _llamar("POST", "/rest/system/shutdown", espera=5)
    except Exception:
        return
    for _ in range(30):
        if not corriendo():
            break
        time.sleep(0.5)
    time.sleep(2)


# ---------------------------------------------------------------- la API de Syncthing (solo en esta compu)
def _clave_api():
    cfg = HOME_ST / "config.xml"
    raiz = ET.parse(cfg).getroot()
    clave = raiz.findtext("./gui/apikey")
    if not clave:
        raise RuntimeError("Syncthing todavía no tiene clave")
    return clave


def _llamar(metodo, ruta, datos=None, espera=15):
    cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
    req = urllib.request.Request(API + ruta, data=cuerpo, method=metodo,
                                 headers={"X-API-Key": _clave_api(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=espera) as r:
        t = r.read()
    return json.loads(t) if t and t[:1] in (b"{", b"[") else None


def mi_id():
    return _llamar("GET", "/rest/system/status")["myID"]


def _ip_tailscale():
    if os.environ.get("ONIX_SINCRO_IP"):                # para pruebas
        return os.environ["ONIX_SINCRO_IP"]
    exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try:
        r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=8, creationflags=SIN_VENTANA)
        ip = (r.stdout or "").split()[0] if (r.stdout or "").strip() else ""
        return ip if ip.startswith("100.") else None
    except Exception:
        return None


def configurar_opciones(ip):
    """Nada de servidores de Syncthing ni de descubrir equipos: solo tu PC y tu nube, directo por Tailscale.
    En la nube escucha solo en su dirección de Tailscale; en tu PC no escucha (ella marca a la nube), así que
    tu laptop no abre ningún puerto aunque estés en otro Wi-Fi."""
    escucha = [f"tcp://{ip}:{PUERTO}"] if (EN_LA_NUBE and ip) else [f"tcp://127.0.0.1:{PUERTO + 1}"]
    _llamar("PATCH", "/rest/config/options", {
        "listenAddresses": escucha, "globalAnnounceEnabled": False, "localAnnounceEnabled": False,
        "relaysEnabled": False, "natEnabled": False, "urAccepted": -1, "crashReportingEnabled": False,
        "autoUpgradeIntervalH": 0, "startBrowser": False})
    # la página de Syncthing con usuario y contraseña al azar: así ningún otro programa de la compu la maneja
    # (Ónix usa su clave de API, que no necesita esto)
    import secrets
    try:
        _llamar("PATCH", "/rest/config/gui", {"user": "onix", "password": secrets.token_urlsafe(24)})
    except Exception as e:
        log.warning("Syncthing: no pude ponerle contraseña a su página: %s", e)
    time.sleep(1)                                    # su página se reinicia con el cambio: espera a que vuelva
    for _ in range(30):
        if corriendo():
            break
        time.sleep(0.5)
    try:
        _llamar("DELETE", "/rest/config/folders/default")
    except Exception:
        pass


def agregar_equipo(id_, nombre, ip=None):
    d = _llamar("GET", "/rest/config/defaults/device") or {}
    d.update({"deviceID": id_, "name": nombre, "addresses": [f"tcp://{ip}:{PUERTO}"] if ip else ["dynamic"],
              "introducer": False, "autoAcceptFolders": False, "compression": "metadata"})
    _llamar("PUT", f"/rest/config/devices/{id_}", d)


def _tipo(cid, lado):
    """Proyectos (C:\\dev, donde vive el código de Ónix que corre tu PC) va en un solo sentido: la PC manda y la nube
    recibe. Antes iba en los dos: lo que se escribiera en ~/dev de la nube (por ejemplo, una Ónix engañada por un
    correo) llegaba a tu PC y corría en el siguiente reinicio."""
    if cid == "onix-proyectos":
        return "sendonly" if lado == "pc" else "receiveonly"
    return "sendreceive"


def ajustar_tipos():
    """Pone el sentido correcto a las carpetas que ya estaban conectadas (las de antes iban en los dos sentidos)."""
    lado = estado_local().get("lado") or ("nube" if EN_LA_NUBE else "pc")
    try:
        for f in _llamar("GET", "/rest/config/folders") or []:
            tipo = _tipo(f.get("id"), lado)
            if f.get("type") != tipo:
                _llamar("PATCH", f"/rest/config/folders/{f['id']}", {"type": tipo})
                log.info("Sincronizar: %s ahora es %s", f.get("id"), tipo)
    except Exception as e:
        log.warning("Sincronizar, ajustar sentidos: %s", e)


def agregar_carpeta(c, otro, lado=None):
    """Crea la carpeta en pausa, le pone qué no se copia, y luego la arranca (así nunca se copia de más)."""
    lado = lado or estado_local().get("lado") or ("nube" if EN_LA_NUBE else "pc")
    Path(c["ruta"]).mkdir(parents=True, exist_ok=True)
    d = _llamar("GET", "/rest/config/defaults/folder") or {}
    d.update({"id": c["id"], "label": c["nombre"], "path": c["ruta"], "type": _tipo(c["id"], lado), "paused": True,
              "devices": [{"deviceID": mi_id()}, {"deviceID": otro}], "fsWatcherEnabled": True,
              "rescanIntervalS": 3600, "ignorePerms": True,
              "versioning": {"type": "trashcan", "params": {"cleanoutDays": "30"}}})
    _llamar("PUT", f"/rest/config/folders/{c['id']}", d)
    _llamar("POST", f"/rest/db/ignores?folder={c['id']}", {"ignore": c["ignora"]})
    _llamar("PATCH", f"/rest/config/folders/{c['id']}", {"paused": False})


def quitar_carpeta(cid):
    """Deja de copiar esa carpeta. Tus archivos se quedan donde están, en los dos lados."""
    try:
        _llamar("DELETE", f"/rest/config/folders/{cid}")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise


# ---------------------------------------------------------------- conectar (una vez)
def libre_gb():
    return round(shutil.disk_usage(str(Path.home())).free / 1e9, 1)


def instalar_aqui(tag=None):
    """Baja Syncthing, lo prende y lo deja solo para Tailscale. Regresa {id, ip, version, libre_gb}."""
    tag = instalar_binario(tag)
    if not ES_WINDOWS:
        instalar_servicio_linux()
    if not prender():
        if ES_WINDOWS:
            raise RuntimeError(f"Syncthing no arrancó. Revisa {BASE / 'syncthing.log'}")
        raise RuntimeError("Syncthing no arrancó.\n" + _por_que_no_arranca())
    for _ in range(20):                                  # la primera vez tarda en hacer su llave
        try:
            mi_id()
            break
        except Exception:
            time.sleep(1)
    ip = _ip_tailscale()
    if EN_LA_NUBE and not ip:
        raise RuntimeError("No encontré la dirección de Tailscale de la nube")
    configurar_opciones(ip)
    return {"id": mi_id(), "ip": ip, "version": tag, "libre_gb": libre_gb()}


def _apartar_datos():
    """En la nube, antes de copiar por primera vez lo de Ónix: lo que la nube tenía (recordatorios, lo que le
    contaste, la plática…) se guarda en ~/.onix/respaldos, así lo de tu PC llega limpio y nada se pierde. Regresa
    la carpeta del respaldo (o None si no había nada)."""
    respaldo = ONIX / "respaldos" / time.strftime("antes-de-conectar-%Y%m%d-%H%M%S")
    hubo = False
    for n in _DE_ONIX:
        if (ONIX / n).exists():
            respaldo.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ONIX / n), str(respaldo / n))
            hubo = True
    if hubo:
        log.info("Lo de Ónix que tenía la nube quedó en %s", respaldo)
    return str(respaldo) if hubo else None


def emparejar(otro, otro_ip, ids, lado):
    """Conoce a la otra compu y prende estas carpetas. lado: pc o nube.
    En la nube, lo de Ónix que ya tenía se guarda aparte antes de empezar: manda lo de tu PC."""
    ya = set()
    try:
        ya = {f["id"] for f in (_llamar("GET", "/rest/config/folders") or [])}
    except Exception:
        pass
    respaldo = None
    if lado == "nube" and "onix-datos" in ids and "onix-datos" not in ya:   # solo la primera vez (si no, borraría)
        respaldo = _apartar_datos()
    agregar_equipo(otro, "Tu nube" if lado == "pc" else "Tu PC", otro_ip if lado == "pc" else None)
    for cid in ids:
        c = carpeta(cid)
        if c and cid not in ya:
            agregar_carpeta(c, otro, lado)
    _guardar_estado({"activo": True, "lado": lado, "yo": mi_id(), "otro": otro, "otro_ip": otro_ip,
                     "carpetas": list(ids), "desde": time.time()})
    return {"ok": True, "carpetas": list(ids), "respaldo": respaldo}


_SALTAR_TAM = {"node_modules", ".venv", "venv", "__pycache__", ".pio", ".next", ".turbo", ".gradle", "$recycle.bin"}


def tamano(ruta, limite_s=60):
    """Lo que pesa una carpeta en GB, sin lo que no se copia (aproximado, para ver si cabe en la nube)."""
    total, fin = 0, time.time() + limite_s
    for base, dirs, archivos in os.walk(ruta):
        dirs[:] = [d for d in dirs if d.lower() not in _SALTAR_TAM]
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(base, a))
            except OSError:
                pass
        if time.time() > fin:
            break
    return round(total / 1e9, 2)


def _ssh(args, espera=600):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", NUBE_SSH, f"{NUBE_PY} {args}"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=espera,
                       creationflags=SIN_VENTANA)
    salida = (r.stdout or "").strip().splitlines()
    ultima = next((ln for ln in reversed(salida) if ln.startswith("{")), None)
    if r.returncode != 0 or not ultima:
        raise RuntimeError(f"La nube contestó con error: {(r.stderr or r.stdout or '').strip()[-3000:]}")
    return json.loads(ultima)


def conectar(imprimir=print):
    """En tu PC, una vez: instala Syncthing en los dos lados, los presenta y prende las carpetas que caben."""
    imprimir("1/4  Preparando tu PC…")
    pc = instalar_aqui()
    if not pc.get("ip"):
        raise RuntimeError("No encontré la dirección de Tailscale de tu PC. ¿Está abierto Tailscale?")
    imprimir(f"     Listo (Syncthing {pc['version']}).")
    imprimir("2/4  Preparando tu nube…")
    nube = _ssh(f"instalar-aqui --tag {pc['version']}")
    imprimir(f"     Listo. Tu nube tiene {nube['libre_gb']} GB libres.")
    imprimir("3/4  Viendo cuánto pesan tus carpetas…")
    cabe, ids = nube["libre_gb"] * 0.8, []
    for c in carpetas():
        if not c["defecto"]:
            continue
        gb = tamano(c["ruta"])
        if gb <= cabe:
            ids.append(c["id"])
            cabe -= gb
            imprimir(f"     {c['nombre']}: {gb} GB, se copia")
        else:
            imprimir(f"     {c['nombre']}: {gb} GB, NO cabe en tu nube; la dejo fuera (la puedes prender en la app)")
    imprimir("4/4  Conectándolas…")
    r = _ssh(f"emparejar --otro {pc['id']} --otro-ip {pc['ip']} --carpetas={','.join(ids)}")
    emparejar(nube["id"], nube["ip"], ids, "pc")
    if r.get("respaldo"):
        imprimir(f"     Lo de Ónix que tu nube ya tenía quedó guardado en {r['respaldo']} (ahí sigue si lo ocupas).")
    imprimir("")
    imprimir("Listo. Tu PC y tu nube ya se copian solas. La primera vez tarda según lo que pese.")
    imprimir("Lo ves en la app: Ajustes › Tu PC y tu nube.")
    return {"pc": pc, "nube": nube, "carpetas": ids}


# ---------------------------------------------------------------- cómo va (para la app y para Ónix)
def _conflictos(rutas, limite=20, limite_s=3.0):
    hallados, fin = [], time.time() + limite_s
    for raiz in rutas:
        for base, dirs, archivos in os.walk(raiz):
            dirs[:] = [d for d in dirs if d.lower() not in _SALTAR_TAM and d not in (".git", ".stversions")]
            for a in archivos:
                if ".sync-conflict-" in a:
                    hallados.append(os.path.join(base, a))
                    if len(hallados) >= limite:
                        return hallados
            if time.time() > fin:
                return hallados
    return hallados


def estado():
    """{activo, corriendo, conectado, carpetas:[{id, nombre, on, estado, falta_mb, gb, errores, nota}],
    conflictos:[...], al_dia}"""
    e = estado_local()
    out = {"activo": bool(e.get("activo")), "lado": e.get("lado"), "corriendo": False, "conectado": False,
           "carpetas": [], "conflictos": [], "al_dia": False}
    if not out["activo"]:
        out["carpetas"] = [{"id": c["id"], "nombre": c["nombre"], "on": False, "nota": c.get("nota", "")}
                           for c in carpetas()]
        return out
    out["corriendo"] = corriendo()
    configuradas = {}
    if out["corriendo"]:
        try:
            con = (_llamar("GET", "/rest/system/connections") or {}).get("connections", {})
            out["conectado"] = bool((con.get(e.get("otro")) or {}).get("connected"))
            configuradas = {f["id"]: f for f in (_llamar("GET", "/rest/config/folders") or [])}
        except Exception as ex:
            log.debug("sincro estado: %s", ex)
    al_dia = out["corriendo"]
    for c in carpetas():
        f = {"id": c["id"], "nombre": c["nombre"], "on": c["id"] in configuradas, "nota": c.get("nota", "")}
        if f["on"]:
            try:
                s = _llamar("GET", f"/rest/db/status?folder={c['id']}") or {}
                otro = _llamar("GET", f"/rest/db/completion?folder={c['id']}&device={e.get('otro')}") or {}
                f["estado"] = s.get("state") or "?"
                f["gb"] = round((s.get("globalBytes") or 0) / 1e9, 2)
                f["falta_mb"] = round(((s.get("needBytes") or 0) + (otro.get("needBytes") or 0)) / 1e6, 1)
                f["errores"] = int(s.get("errors") or 0) + int(s.get("pullErrors") or 0)
                if f["falta_mb"] > 0 or f["estado"] not in ("idle",) or f["errores"]:
                    al_dia = False
            except Exception as ex:
                f["estado"] = "?"
                al_dia = False
                log.debug("sincro %s: %s", c["id"], ex)
        out["carpetas"].append(f)
    out["al_dia"] = al_dia and out["conectado"]
    out["conflictos"] = _conflictos([c["ruta"] for c in carpetas() if c["id"] in configuradas])
    return out


def conectado(espera=0):
    """¿Esta compu ya está hablando con la otra? Espera hasta `espera` segundos a que se conecten."""
    otro = estado_local().get("otro")
    fin = time.time() + espera
    while True:
        try:
            c = ((_llamar("GET", "/rest/system/connections", espera=5) or {}).get("connections") or {}).get(otro) or {}
            if c.get("connected"):
                return True
        except Exception:
            pass
        if time.time() >= fin:
            return False
        time.sleep(2)


def al_dia(cid="onix-proyectos", espera=120, otro=True):
    """Espera a que esa carpeta quede igual en los dos lados (antes de actualizar Ónix). True si se logró.
    otro=False: solo que esta compu ya tenga todo lo que sabe que hay (sirve con la otra apagada)."""
    e = estado_local()
    fin = time.time() + espera
    while time.time() < fin:
        try:
            s = _llamar("GET", f"/rest/db/status?folder={cid}") or {}
            remoto = (_llamar("GET", f"/rest/db/completion?folder={cid}&device={e.get('otro')}") or {}) if otro else {}
            if s.get("state") == "idle" and not s.get("needBytes") and (not otro or (remoto.get("completion") or 0) >= 100):
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


def cambiar_carpeta(cid, on):
    """Prende o apaga una carpeta en ESTA compu (la app lo hace en las dos)."""
    c = carpeta(cid)
    e = estado_local()
    if not c or not e.get("activo"):
        return {"ok": False, "error": "Todavía no conectas tu PC y tu nube"}
    if not corriendo():
        threading.Thread(target=prender, daemon=True).start()
        return {"ok": False, "error": "Syncthing se está prendiendo; intenta en un minuto"}
    if on:
        if cid == "onix-datos" and EN_LA_NUBE and cid not in (e.get("carpetas") or []):
            _apartar_datos()                     # igual que al conectar: que no queden dos versiones peleándose
        agregar_carpeta(c, e["otro"])
    else:
        quitar_carpeta(cid)
    ids = set(e.get("carpetas") or [])
    (ids.add if on else ids.discard)(cid)
    e["carpetas"] = sorted(ids)
    _guardar_estado(e)
    return {"ok": True}


# ---------------------------------------------------------------- encargos (lo que solo se puede en tu PC)
def nuevo_encargo(acc, texto):
    """En la nube, con tu PC apagada: apunta lo que pediste para hacerlo al prenderla."""
    import secrets
    ENCARGOS.mkdir(parents=True, exist_ok=True)
    e = {"id": secrets.token_hex(4), "t": time.time(), "texto": str(texto or "")[:300], "acc": acc}
    (ENCARGOS / f"{e['id']}.json").write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
    return e


def encargos():
    out = []
    for p in sorted(ENCARGOS.glob("*.json")) if ENCARGOS.exists() else []:
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            continue
    return sorted(out, key=lambda e: e.get("t", 0))


def borrar_encargo(id_):
    try:
        (ENCARGOS / f"{re.sub(r'[^0-9a-f]', '', str(id_))}.json").unlink()
    except OSError:
        pass


class Encargos(threading.Thread):
    """En tu PC: cuando llega un encargo de la nube, te pregunta (en la app) si lo hace ahora."""

    VIGENCIA = 12 * 3600

    def __init__(self, cerebro):
        super().__init__(daemon=True, name="encargos")
        self.cerebro = cerebro
        self.vistos = set()

    def run(self):
        time.sleep(40)                                      # que termine de arrancar y de copiarse lo nuevo
        while True:
            try:
                self._vuelta()
            except Exception as e:
                log.warning("Encargos: %s", e)
            time.sleep(20)

    def _vuelta(self):
        viejos = []
        for e in encargos():
            if e["id"] in self.vistos:
                continue
            self.vistos.add(e["id"])
            if time.time() - e.get("t", 0) > self.VIGENCIA:
                viejos.append(e.get("texto") or "algo")
                borrar_encargo(e["id"])
                continue
            hace = int((time.time() - e.get("t", 0)) // 60)
            cuando = f"hace {hace} min" if hace < 120 else f"hace {hace // 60} h"
            ok = self.cerebro.pedir_permiso(f"Con tu PC apagada me pediste «{e.get('texto') or 'algo'}» ({cuando}). "
                                            "¿Lo hago ahora?", "cel")
            borrar_encargo(e["id"])
            if not ok:
                continue
            try:
                r = self.cerebro._ejecutar(e.get("acc") or {}, "cel")
            except Exception as ex:
                r = f"No pude: {ex}"
            if r and r != "__JARVIS__" and getattr(self.cerebro, "cel", None):
                self.cerebro.cel.mandar(str(r))
            elif r == "__JARVIS__" and e.get("texto"):
                self.cerebro.a_la_orden(e["texto"], "cel")
        if viejos and getattr(self.cerebro, "cel", None):
            self.cerebro.cel.mandar("Esto me lo pediste con tu PC apagada hace más de 12 horas y ya no lo hice: "
                                   + "; ".join(f"«{v}»" for v in viejos[:5]) + ". Si todavía lo quieres, pídemelo otra vez.")


def arrancar(cerebro=None):
    """Al abrir Ónix en tu PC: prende Syncthing si ya conectaste PC y nube, y vigila los encargos."""
    if not ES_WINDOWS or os.environ.get("ONIX_NUBE"):
        return
    if activo():
        def _prender_y_ajustar():
            prender()
            for _ in range(30):                  # espera a que la API de Syncthing conteste
                if corriendo():
                    break
                time.sleep(2)
            ajustar_tipos()
        threading.Thread(target=_prender_y_ajustar, daemon=True, name="sincro").start()
    if cerebro is not None:
        Encargos(cerebro).start()


# ---------------------------------------------------------------- consola
def main(argv):
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(prog="sincro")
    sub = p.add_subparsers(dest="que", required=True)
    s = sub.add_parser("instalar-aqui")
    s.add_argument("--tag")
    s = sub.add_parser("emparejar")
    s.add_argument("--otro", required=True)
    s.add_argument("--otro-ip", required=True)
    s.add_argument("--carpetas", default="")
    s = sub.add_parser("carpeta")
    s.add_argument("--id", required=True)
    s.add_argument("--on", choices=("si", "no"), required=True)
    sub.add_parser("conectar")
    sub.add_parser("estado")
    sub.add_parser("actualizar-nube")
    a = p.parse_args(argv)
    if a.que == "instalar-aqui":
        print(json.dumps(instalar_aqui(a.tag)))
    elif a.que == "emparejar":
        ids = [x for x in a.carpetas.split(",") if x]
        print(json.dumps(emparejar(a.otro, a.otro_ip, ids, "nube" if EN_LA_NUBE else "pc")))
    elif a.que == "carpeta":
        print(json.dumps(cambiar_carpeta(a.id, a.on == "si")))
    elif a.que == "conectar":
        conectar()
    elif a.que == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1))
    elif a.que == "actualizar-nube":
        from nucleo import desde_nube as DN
        print(json.dumps(DN.actualizar_nube()))


if __name__ == "__main__":
    main(sys.argv[1:])
