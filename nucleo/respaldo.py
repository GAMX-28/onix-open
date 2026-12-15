"""Recordatorio de respaldo: una vez por semana, si Ónix o el Pin tienen cambios sin subir a GitHub, te lo dice por
la app. Solo lee con git (status y lo que falta por subir); nunca sube nada solo: eso lo hace SUBIR_A_GITHUB.bat."""
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")
MARCA = Path.home() / ".onix" / "respaldo.json"
CADA_SEMANA = 7 * 86400
_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0


def _repos():
    onix = Path(__file__).resolve().parent.parent
    return [p for p in (onix, onix.parent / "onix-pin") if (p / ".git").exists()]


def _git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=30,
                       creationflags=_SIN_VENTANA)
    return r.returncode, (r.stdout or "").strip()


def pendientes():
    """[(nombre del repo, archivos cambiados, commits sin subir)] de los que tienen algo sin respaldar."""
    salida = []
    for repo in _repos():
        try:
            _, st = _git(repo, "status", "--porcelain")
            cambiados = len([x for x in st.splitlines() if x.strip()])
            c, n = _git(repo, "rev-list", "--count", "@{u}..HEAD")
            sin_subir = int(n) if c == 0 and n.isdigit() else 0
        except Exception as e:
            log.debug("respaldo %s: %s", repo.name, e)
            continue
        if cambiados or sin_subir:
            salida.append((repo.name, cambiados, sin_subir))
    return salida


def _revisar(avisar):
    try:
        ultimo = json.loads(MARCA.read_text(encoding="utf-8")).get("t", 0)
    except (OSError, ValueError):
        ultimo = 0
    if time.time() - ultimo < CADA_SEMANA:
        return
    falta = pendientes()
    if not falta:
        return
    lineas = []
    for nombre, cambiados, sin_subir in falta:
        partes = []
        if cambiados:
            partes.append(f"{cambiados} archivo{'s' if cambiados != 1 else ''} cambiado{'s' if cambiados != 1 else ''}")
        if sin_subir:
            partes.append(f"{sin_subir} cambio{'s' if sin_subir != 1 else ''} guardado{'s' if sin_subir != 1 else ''} sin subir")
        lineas.append(f"• {nombre}: {' y '.join(partes)}")
    avisar("Tienes cosas sin respaldar en GitHub:\n" + "\n".join(lineas) +
           "\n\nCorre SUBIR_A_GITHUB.bat en la carpeta de cada uno (C:\\dev\\onix y C:\\dev\\onix-pin).")
    MARCA.parent.mkdir(parents=True, exist_ok=True)
    MARCA.write_text(json.dumps({"t": time.time()}), encoding="utf-8")
    log.info("Respaldo: te recordé subir a GitHub (%s)", ", ".join(x[0] for x in falta))


def arrancar(avisar):
    """El hilo: solo en la PC con Windows. Revisa a los 10 min de arrancar y luego cada 12 horas."""
    if sys.platform != "win32" or os.environ.get("ONIX_NUBE"):
        return

    def bucle():
        time.sleep(600)
        while True:
            try:
                _revisar(avisar)
            except Exception as e:
                log.debug("respaldo: %s", e)
            time.sleep(12 * 3600)

    threading.Thread(target=bucle, daemon=True, name="respaldo").start()
