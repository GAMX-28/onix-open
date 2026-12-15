"""Doble clic a Ónix.app en la Mac (o cuando macOS la reabre después de darle un permiso).

Ónix.app por dentro es el Python de Ónix con otro nombre, para que los permisos y el Dock digan «Ónix». Si la abres
desde el Finder, el Dock o Spotlight, macOS la arranca SIN decirle qué correr: se cerraba y no aparecía nada. Este
archivo se copia a las librerías de Ónix (con un .pth que Python lee al arrancar) y solo hace algo en ese caso: le
pide a launchd que arranque Ónix como siempre y se sale. Cuando lo arranca launchd, o lo corres tú, no hace nada.
"""
import os
import sys


def _abierta_desde_el_finder():
    if getattr(sys, "argv", None) and len(sys.argv) > 1 and sys.argv[1]:
        return False                                   # le pasaron qué correr (launchd, tú, Ónix mismo)
    if not sys.executable.endswith(".app/Contents/MacOS/Onix"):
        return False
    xpc = os.environ.get("XPC_SERVICE_NAME", "")
    return os.environ.get("ONIX_ABRIR") == "1" or xpc.startswith("application.") or xpc == ""


def _arrancar():
    import subprocess
    import time
    os.environ.pop("ONIX_ABRIR", None)
    uid = os.getuid()
    servicio = f"gui/{uid}/mx.gamz.onix"
    plist = os.path.expanduser("~/Library/LaunchAgents/mx.gamz.onix.plist")

    def lc(*a):
        return subprocess.run(["/bin/launchctl", *a], capture_output=True, timeout=10).returncode

    if lc("print", servicio) != 0 and os.path.exists(plist):
        lc("bootstrap", f"gui/{uid}", plist)
    # si macOS la acaba de cerrar para darle un permiso, la de antes puede estar saliendo todavía: se le pide que
    # arranque ahora y otra vez en un momento (si ya está abierta, no pasa nada; nunca abre dos)
    lc("kickstart", servicio)
    time.sleep(3)
    lc("kickstart", servicio)


if sys.platform == "darwin":
    try:
        if _abierta_desde_el_finder():
            _arrancar()
            os._exit(0)
    except Exception:
        pass
