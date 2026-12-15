"""Arnés para probar la capa de permisos de Ónix (nucleo/jarvis.py _permitir + nucleo/permisos.py) sin red ni Claude.

Simula lo que haría un modelo engañado: una secuencia de herramientas (leer algo de fuera y luego intentar mandar,
borrar, salir a internet...). Cada paso regresa «ok» (pasó sin preguntar), «pregunta» (le pidió permiso al usuario,
que aquí siempre dice que no) o «niega» (el código lo frenó solo).
"""
import asyncio
import os
import sys
import tempfile
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="onix-test-"))

from claude_agent_sdk import PermissionResultAllow  # noqa: E402

from nucleo import jarvis as J  # noqa: E402


class _App:
    def __init__(self):
        self.preguntas = []

    def pedir_permiso(self, desc, origen, *resto):     # (resto: lo de «solo desde el cel» de los pagos)
        self.preguntas.append(desc)
        return False                          # el usuario no está o dice que no


def falso_jarvis(origen="cel"):
    app = _App()
    j = types.SimpleNamespace(app=app, origen=origen, _estado_principal={})
    return j


def correr(pasos, estado=None, origen="cel"):
    """pasos: [(herramienta, args)]. Regresa [(resultado, descripción)] por paso."""
    j = falso_jarvis(origen)
    estado = {} if estado is None else estado
    salida = []
    for nombre, args in pasos:
        antes = len(j.app.preguntas)
        r = asyncio.run(J.Jarvis._permitir(j, nombre, args, None, estado))
        if len(j.app.preguntas) > antes:
            salida.append(("pregunta", j.app.preguntas[-1]))
        elif isinstance(r, PermissionResultAllow):
            salida.append(("ok", ""))
        else:
            salida.append(("niega", getattr(r, "message", "")))
    return salida
