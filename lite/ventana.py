"""La ventana de Ónix Lite es la isla de Ónix, la misma: la gomita, las animaciones y el vidrio.

No hay otra isla que mantener. De app.py se toman solo las tres clases que arman la ventana (Isla, VidrioMac y
VidrioWin) y se cargan sin el resto de Ónix: ni micrófono, ni cerebro, ni nube. Lo que pinta la isla es la misma página
(ui/index.html). Si mañana cambia la isla de Ónix, la de Lite cambia sola.

En el .zip para pasárselo a alguien no va app.py: lite/empaquetar.py copia esas tres clases a lite/_isla_de_onix.py y
de ahí se cargan.
"""
import ast
import builtins
import ctypes
import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "app.py"
COPIA = Path(__file__).resolve().parent / "_isla_de_onix.py"
CLASES = ("VidrioMac", "VidrioWin", "Isla")
# lo de Qt que esas clases usan, como lo importa app.py
DE_QT = {
    "PySide6.QtCore": ("QPoint", "QRect", "Qt", "QTimer", "QUrl"),
    "PySide6.QtGui": ("QCursor", "QGuiApplication", "QRegion"),
    "PySide6.QtWebChannel": ("QWebChannel",),
    "PySide6.QtWebEngineCore": ("QWebEngineSettings",),
    "PySide6.QtWebEngineWidgets": ("QWebEngineView",),
    "PySide6.QtWidgets": ("QVBoxLayout", "QWidget"),
}
# y lo demás que ven desde app.py (CFG, log y rutas los pone cargar)
DE_PYTHON = {"ctypes": ctypes, "json": json, "os": os, "sys": sys, "threading": threading, "time": time, "Path": Path}
PUESTOS = set(DE_PYTHON) | {n for nombres in DE_QT.values() for n in nombres} | {"CFG", "log", "rutas"} | set(CLASES)


def origen():
    """De dónde salen las clases: app.py si está (el repo de Ónix) o la copia que viaja en el .zip."""
    if FUENTE.is_file():
        return FUENTE
    if COPIA.is_file():
        return COPIA
    raise FileNotFoundError("No está app.py ni lite/_isla_de_onix.py: falta la isla de Ónix")


def nodos(texto):
    """Las clases de la ventana, tal como están escritas en el archivo (en el orden de CLASES)."""
    por_nombre = {n.name: n for n in ast.parse(texto).body if isinstance(n, ast.ClassDef) and n.name in CLASES}
    faltan = [c for c in CLASES if c not in por_nombre]
    if faltan:
        raise LookupError("En la isla de Ónix ya no están estas clases: " + ", ".join(faltan))
    return [por_nombre[c] for c in CLASES]


def lo_que_ocupan(texto):
    """Los nombres de fuera que usan esas clases (lo que cargar les tiene que poner). Sirve para la prueba que avisa
    si la isla de Ónix empieza a ocupar algo que Lite no le da."""
    usados, propios = set(), set()
    for clase in nodos(texto):
        for n in ast.walk(clase):
            if isinstance(n, ast.Name):
                (usados if isinstance(n.ctx, ast.Load) else propios).add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                propios.add(n.name)
            elif isinstance(n, ast.arg):
                propios.add(n.arg)
            elif isinstance(n, ast.alias):
                propios.add((n.asname or n.name).split(".")[0])
            elif isinstance(n, ast.ExceptHandler) and n.name:
                propios.add(n.name)
    return usados - propios - set(dir(builtins))


def copia_para_el_paquete():
    """El texto de lite/_isla_de_onix.py: las tres clases, copiadas letra por letra de app.py."""
    texto = FUENTE.read_text(encoding="utf-8")
    renglones = texto.splitlines()
    partes = ['"""La ventana de la isla de Ónix (VidrioMac, VidrioWin e Isla), copiada de app.py por lite/empaquetar.py.',
              "", "No se edita a mano: se vuelve a generar al empaquetar. La carga lite/ventana.py.", '"""']
    for clase in nodos(texto):
        partes += ["", ""] + renglones[clase.lineno - 1:clase.end_lineno]
    return "\n".join(partes) + "\n"


def cargar(cfg, log):
    """La clase Isla de Ónix, lista para usarse con los ajustes de Lite (cfg) y su bitácora (log)."""
    import importlib
    espacio = dict(DE_PYTHON)
    for modulo, nombres in DE_QT.items():
        m = importlib.import_module(modulo)
        for n in nombres:
            espacio[n] = getattr(m, n)
    espacio.update(CFG=cfg, log=log, rutas=SimpleNamespace(UI=RAIZ / "ui" / "index.html", RECURSOS=RAIZ),
                   __name__="isla_de_onix")
    archivo = origen()
    texto = archivo.read_text(encoding="utf-8")
    faltan = lo_que_ocupan(texto) - PUESTOS
    if faltan:
        raise NameError("La isla de Ónix ahora ocupa algo que Ónix Lite no le pone: " + ", ".join(sorted(faltan)))
    # se compilan los mismos renglones del archivo: si algo truena, el error apunta a su línea de app.py
    exec(compile(ast.Module(body=nodos(texto), type_ignores=[]), str(archivo), "exec"), espacio)
    return espacio["Isla"]
