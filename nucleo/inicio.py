"""Accesos directos de Ónix: escritorio, menú Inicio (para buscarla como cualquier app) y arranque con Windows.

Todos apuntan a Onix.exe (la app, con su nombre e icono). Si Onix.exe no está, apuntan a pythonw + app.py.
Se rehacen solos cuando cambia a dónde deben apuntar.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from nucleo import rutas

SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0
MARCA = Path.home() / ".onix" / "accesos.json"
DECIDIDO = Path.home() / ".onix" / "inicio_decidido"     # ya quedó (o lo cambiaste en Ajustes): no se vuelve a poner


def _programas():
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _acceso():
    """El de arranque con Windows."""
    return _programas() / "Startup" / "Onix.lnk"


def esta_en_inicio():
    return _acceso().exists()


def _objetivo():
    """(programa, argumentos, icono, carpeta) con que se abre Ónix hoy."""
    from nucleo import arriba
    if arriba.instalado():                       # el de Program Files: la isla encima de todo
        e = arriba.exe()
        return str(e), "", f"{e},0", str(rutas.RECURSOS)
    exe = rutas.RECURSOS / "Onix.exe"
    if not rutas.CONGELADO and exe.exists():
        return str(exe), "", f"{exe},0", str(exe.parent)
    modo, ruta = rutas.como_ejecutar()
    if modo == "exe":
        return str(ruta), "", f"{ruta},0", str(ruta.parent)
    pyw = Path(sys.executable)
    if pyw.name.lower() == "python.exe":
        pyw = pyw.with_name("pythonw.exe")
    return str(pyw), f'"{ruta}"', str(rutas.ICO), str(ruta.parent)


def _ps(texto):
    return str(texto).replace("'", "''")          # comillas simples dentro de PowerShell


def _crear_lnk(ruta, extra=""):
    objetivo, args, icono, trabajo = _objetivo()
    args = f"{args} {extra}".strip()
    ps = (
        f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{_ps(ruta)}');"
        f"$s.TargetPath='{_ps(objetivo)}';$s.Arguments='{_ps(args)}';$s.WorkingDirectory='{_ps(trabajo)}';"
        f"$s.IconLocation='{_ps(icono)}';$s.Description='Ónix, tu asistente';$s.Save()"
    )
    try:
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=SIN_VENTANA, timeout=20)
    except Exception:
        pass


def poner_en_inicio(activo):
    if sys.platform != "win32":
        return
    try:
        DECIDIDO.parent.mkdir(parents=True, exist_ok=True)
        DECIDIDO.write_text("1", encoding="utf-8")
    except OSError:
        pass
    ruta = _acceso()
    if not activo:
        try:
            ruta.unlink()
        except OSError:
            pass
        return
    _crear_lnk(ruta, "--inicio")       # al prender la PC: arranca callada, sin abrir la ventana


def _escritorios():
    lugares = []
    try:
        from nucleo import acciones as A
        lugares.append(Path(A.carpetas_usuario()["Escritorio"]))
    except Exception:
        pass
    lugares += [Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop", Path.home() / "OneDrive" / "Escritorio"]
    vistos, unicos = set(), []
    for p in lugares:
        clave = str(p).lower()
        if clave not in vistos and p.exists():
            vistos.add(clave)
            unicos.append(p)
    return unicos


def crear_acceso_escritorio():
    """Deja un acceso directo de Ónix en el escritorio."""
    if sys.platform != "win32":
        return
    for esc in _escritorios():
        _crear_lnk(esc / "Ónix.lnk")


def crear_acceso_menu_inicio():
    """Ónix en el menú Inicio: la encuentras escribiendo "Ónix" y la puedes anclar a la barra de tareas."""
    if sys.platform != "win32":
        return
    _crear_lnk(_programas() / "Ónix.lnk")


def asegurar_accesos():
    """Escritorio, menú Inicio y arranque con Windows apuntan a como se abre Ónix hoy. Solo si cambió."""
    if sys.platform != "win32":
        return False
    firma = json.dumps(_objetivo())
    if not DECIDIDO.exists() and not esta_en_inicio():
        # nunca quedó para arrancar con Windows (el instalador se cortó antes de su último paso): se pone una vez
        poner_en_inicio(True)
    try:
        if MARCA.read_text(encoding="utf-8") == firma and (_programas() / "Ónix.lnk").exists():
            return False
    except OSError:
        pass
    crear_acceso_escritorio()
    crear_acceso_menu_inicio()
    if esta_en_inicio():
        poner_en_inicio(True)
    MARCA.parent.mkdir(parents=True, exist_ok=True)
    MARCA.write_text(firma, encoding="utf-8")
    return True
