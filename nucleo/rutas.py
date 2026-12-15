"""Rutas de Ónix, que funcionan igual corriendo normal (con Python) o empaquetado como .exe.

- RECURSOS: donde viven los archivos que vienen incluidos (ui, modelos, config.defaults.json).
- DATOS: donde Ónix guarda y lee lo que cambia (config.json, contactos.json, onix.log, onix.ico).
"""
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):          # corriendo como Onix.exe (PyInstaller)
    RECURSOS = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    DATOS = Path(sys.executable).parent
else:                                       # corriendo con Python normal
    RECURSOS = Path(__file__).resolve().parent.parent
    DATOS = RECURSOS
# Las pruebas (tests/conftest.py) guardan en una carpeta temporal. Antes escribían en la carpeta del proyecto: correr
# pytest con Ónix instalado ahí borraba tu config.json de verdad (el Pin y sus llaves, el atajo, la voz…) y llenaba
# onix.log de pruebas.
if os.environ.get("ONIX_DATOS_PRUEBAS"):
    DATOS = Path(os.environ["ONIX_DATOS_PRUEBAS"])

CONGELADO = bool(getattr(sys, "frozen", False))

# Archivos de recursos (incluidos en el paquete)
UI = RECURSOS / "ui" / "index.html"
MODELOS = RECURSOS / "modelos"
DEFECTOS = RECURSOS / "config.defaults.json"

# Archivos de datos (se leen y escriben; viven junto al .exe o en el proyecto)
CONFIG = DATOS / "config.json"
CONTACTOS = DATOS / "contactos.json"
LOG = DATOS / "onix.log"
ICO = DATOS / "onix.ico"


def recurso(nombre):
    """Ruta de un archivo incluido en el paquete (solo lectura)."""
    return RECURSOS / nombre


def dato(nombre):
    """Ruta de un archivo que Ónix lee y escribe. Prefiere DATOS; si solo existe
    en RECURSOS (primera vez con el .exe), toma ese como base."""
    d = DATOS / nombre
    if d.exists():
        return d
    r = RECURSOS / nombre
    return r if r.exists() else d


def como_ejecutar():
    """Cómo relanzar Ónix: ('exe', ruta) si está empaquetado, ('py', ruta app.py) si no."""
    if CONGELADO:
        return "exe", Path(sys.executable)
    return "py", (RECURSOS / "app.py")
