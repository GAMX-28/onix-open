"""Actualizaciones con un botón: cuando llega una versión nueva de Ónix (C:\\dev\\onix-actualizacion.zip), te avisa
en la isla y en la app, y la instala sin que tengas que abrir PowerShell.

Instalar = correr aplicar_onix.bat en modo "auto" (sin pausas, escondido): extrae, instala lo que falte y
reinicia Ónix. Lo que pase queda en onix\\actualizacion.log.

Desde la 4.19 cada zip viene con su firma (onix-actualizacion.zip.firma, Ed25519, ver nucleo/firma.py). Sin firma
válida de Alex no se avisa ni se instala, aunque el zip venga de tu propia nube.
"""
import logging
import re
import subprocess
import sys
import zipfile
import time
from pathlib import Path

from nucleo import firma as F
from nucleo import rutas

log = logging.getLogger("onix")
SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0
ZIP = rutas.RECURSOS.parent / "onix-actualizacion.zip"
APLICAR = rutas.RECURSOS.parent / "aplicar_onix.bat"
FIRMA = ZIP.with_name(ZIP.name + ".firma")
BITACORA = rutas.DATOS / "actualizacion.log"


def _numeros(version):
    return tuple(int(x) for x in re.findall(r"\d+", str(version)))


def version_en_zip(zip_=None):
    """La VERSION que trae el zip (leída de su app.py), o None."""
    try:
        with zipfile.ZipFile(zip_ or ZIP) as z:
            nombre = next((n for n in z.namelist() if n.replace("\\", "/").endswith("onix/app.py")), None)
            if not nombre:
                return None
            texto = z.read(nombre).decode("utf-8", "replace")
        m = re.search(r'^VERSION\s*=\s*"([^"]+)"', texto, re.M)
        return m.group(1) if m else None
    except Exception:
        return None


def hay_nueva(actual, zip_=None):
    """La versión nueva si el zip trae una mayor que la tuya Y viene firmada por Alex; None si no."""
    v = version_en_zip(zip_)
    if not (v and _numeros(v) > _numeros(actual)):
        return None
    ok, por_que = F.revisar_zip(zip_ or ZIP, v, None if zip_ else FIRMA)
    if not ok:
        log.warning("Hay un zip con la versión %s pero no lo instalo: %s", v, por_que)
        return None
    return v


def _revisar_antes_de_instalar():
    """Última revisión justo antes de abrir el zip (entre el aviso y el clic pudo cambiar)."""
    v = version_en_zip()
    ok, por_que = F.revisar_zip(ZIP, v, FIRMA)
    if not ok:
        raise RuntimeError(por_que)


def _abrir_bitacora():
    """El archivo donde queda lo que pasó. Si el de siempre está agarrado por otro proceso (pasaba: el Ónix que
    se abrió en la actualización anterior se quedaba con él y la siguiente ya no arrancaba), usa otro."""
    import time
    for ruta in (BITACORA, BITACORA.with_name(f"actualizacion-{int(time.time())}.log")):
        try:
            return ruta, open(ruta, "wb")
        except OSError as e:
            log.warning("No puedo escribir %s (%s)", ruta, e)
    return None, subprocess.DEVNULL


def instalar():
    """Arranca la instalación y regresa enseguida (Ónix se cierra y se vuelve a abrir solo)."""
    _revisar_antes_de_instalar()
    if sys.platform == "darwin":
        return _instalar_mac()
    if not APLICAR.exists():
        return _instalar_desde_zip()            # una PC de cliente (instalada con OnixSetup): sin aplicar_onix.bat
    ruta, salida = _abrir_bitacora()
    log.info("Instalando la actualización (%s), bitácora en %s", APLICAR, ruta)
    # sin redirigir con ">" de cmd: si el archivo estaba agarrado, cmd no corría NADA y no avisaba
    proceso = subprocess.Popen(["cmd", "/c", str(APLICAR), "auto"], cwd=str(APLICAR.parent),
                               stdin=subprocess.DEVNULL, stdout=salida, stderr=subprocess.STDOUT,
                               creationflags=SIN_VENTANA, close_fds=True)
    if salida is not subprocess.DEVNULL:
        salida.close()                         # el hijo ya tiene su copia
    return ruta, proceso


# ------------------------------------------------------------------ PC de cliente: actualizaciones desde su nube
def _instalar_desde_zip():
    """Corre el aplicar_actualizacion.py que viene DENTRO del zip nuevo (así siempre se usa el más reciente), por fuera
    de Ónix y con el mismo Python de Ónix (no PowerShell: McAfee y otros antivirus lo bloquean): espera a que Ónix se
    cierre, copia lo nuevo sin tocar tus datos y la vuelve a abrir."""
    import os
    import tempfile
    with zipfile.ZipFile(ZIP) as z:
        nombre = next((n for n in z.namelist() if n.replace("\\", "/").endswith("onix/aplicar_actualizacion.py")), None)
        if not nombre:
            raise FileNotFoundError("La actualización no trae aplicar_actualizacion.py")
        datos = z.read(nombre)
    carpeta = Path(tempfile.mkdtemp(prefix="onix-act-"))
    script = carpeta / "aplicar_actualizacion.py"
    script.write_bytes(datos)
    venv = rutas.RECURSOS / ".venv" / "Scripts"
    py = next((x for x in (venv / "pythonw.exe", venv / "python.exe") if x.exists()), Path(sys.executable))
    ruta = rutas.DATOS / "actualizacion.log"
    log.info("Instalando la actualización desde %s con %s (bitácora en %s)", ZIP, py.name, ruta)
    proceso = subprocess.Popen([str(py), str(script), "--zip", str(ZIP), "--destino", str(rutas.RECURSOS),
                                "--pid", str(os.getpid())],
                               cwd=str(carpeta), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, close_fds=True,
                               creationflags=0x00000008 | 0x00000200)      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    return ruta, proceso


def _instalar_mac():
    """En una Mac instalada sin GitHub (la de un cliente, con /descargar/mac.sh): copia lo nuevo del zip (ya revisado
    con su firma) encima de Ónix sin tocar tus datos, pone al día las librerías y reinicia con launchd."""
    import os
    raiz = rutas.RECURSOS
    if (raiz / ".git").exists():
        raise RuntimeError("Esta Mac tiene Ónix desde GitHub: se actualiza con git (Tus compus › Actualizar)")
    no_tocar = {"config.json", "contactos.json", "nube_conexion.json", "actualizando.json"}
    with zipfile.ZipFile(ZIP) as z:
        for n in z.namelist():
            if not n.startswith("onix/") or n.endswith("/"):
                continue
            rel = n[len("onix/"):]
            if not rel or Path(rel).parts[0] in (".venv", ".git", "modelos") or Path(rel).name in no_tocar \
                    or rel.endswith(".log"):
                continue
            dest = (raiz / rel).resolve()
            if raiz.resolve() not in dest.parents:
                continue                               # nada fuera de la carpeta de Ónix
            dest.parent.mkdir(parents=True, exist_ok=True)
            t = dest.with_name(dest.name + ".nuevo")
            t.write_bytes(z.read(n))
            os.replace(t, dest)                        # cada archivo cambia de golpe (nunca a medias)
    py = raiz / ".venv" / "bin" / "python"
    req = raiz / "requirements.txt"
    if py.exists() and req.exists():
        filtro = [x.split("#")[0].strip() for x in req.read_text(encoding="utf-8").splitlines()]
        filtro = [x for x in filtro if x and not x.lower().startswith(("piper-tts", "vosk", "-"))]
        r = subprocess.run([str(py), "-m", "pip", "install", "-q", *filtro], cwd=str(raiz), capture_output=True,
                           text=True, timeout=1800)
        log.info("Actualizar (Mac): %s", "librerías al día" if r.returncode == 0 else (r.stderr or "")[-300:])
    try:
        ZIP.unlink()
    except OSError:
        pass
    ruta, salida = _abrir_bitacora()
    proceso = subprocess.Popen(["bash", str(raiz / "REINICIAR_MAC.command")], cwd=str(raiz), stdin=subprocess.DEVNULL,
                               stdout=salida, stderr=subprocess.STDOUT, start_new_session=True)
    if salida is not subprocess.DEVNULL:
        salida.close()
    return ruta, proceso


def bajar_de_la_nube(actual):
    """En una PC de cliente: si su nube tiene una versión más nueva que la tuya, la baja a ZIP (la isla y la app te
    avisan con el botón de Actualizar, como siempre). Regresa la versión bajada o None."""
    import json
    import os
    import urllib.request
    if sys.platform not in ("win32", "darwin") or os.environ.get("ONIX_NUBE"):
        return None
    if sys.platform == "darwin" and (rutas.RECURSOS / ".git").exists():
        return None                              # la Mac de Alex (con GitHub) se actualiza con git
    from nucleo import eventos as EV
    from nucleo import nube_segura as NS
    # (antes la PC de Alex no bajaba de aquí: su nube no tenía el zip. Ya lo tiene: SUBIR_A_CLIENTES lo deja en su panel)
    url, _ = EV.destino()
    if not url:
        return None
    base = url.rstrip("/")
    with NS.abrir(urllib.request.Request(base + "/descargar/hay"), timeout=15) as r:
        info = json.loads(r.read() or b"{}")
    v = info.get("actualizacion")
    if not v or _numeros(v) <= _numeros(actual) or (version_en_zip() == v and F.zip_ok(ZIP, v, FIRMA)):
        return None
    tmp = ZIP.with_name(ZIP.name + ".bajando")
    with NS.abrir(urllib.request.Request(base + f"/descargar/onix-actualizacion.zip?t={int(time.time())}"), timeout=600) as r, open(tmp, "wb") as f:
        while True:
            trozo = r.read(1 << 20)
            if not trozo:
                break
            f.write(trozo)
    if version_en_zip(tmp) != v:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("La actualización llegó incompleta")
    tmp_firma = FIRMA.with_name(FIRMA.name + ".bajando")
    try:
        with NS.abrir(urllib.request.Request(base + f"/descargar/onix-actualizacion.zip.firma?t={int(time.time())}"), timeout=30) as r:
            tmp_firma.write_bytes(r.read(64 * 1024))
    except Exception as e:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Tu nube tiene la {v} pero sin firma; no la bajo ({e.__class__.__name__})")
    ok, por_que = F.revisar_zip(tmp, v, tmp_firma)
    if not ok:
        tmp.unlink(missing_ok=True)
        tmp_firma.unlink(missing_ok=True)
        raise RuntimeError(f"La {v} de tu nube no pasó la revisión de firma: {por_que}")
    os.replace(tmp_firma, FIRMA)                 # la firma primero: así el zip nuevo nunca se ve sin la suya
    os.replace(tmp, ZIP)
    log.info("Bajé de tu nube la versión %s (tienes %s)", v, actual)
    return v
