"""Ónix Lite: la isla de Ónix (la misma gomita y el mismo vidrio) con solo lo de Claude: el uso de tu plan y cómo van
tus sesiones de Claude Code.

Es para quien no ocupa todo Ónix: sin cuenta, sin nube, sin micrófono, sin Whisper y sin cerebro. La ventana y la
página son las de Ónix (lite/ventana.py); lo que sabe sale de nucleo/uso.py y nucleo/claude_sesiones.py por
lite/estado.py. Cómo se instala: lite/LEEME.md.
"""
import json
import os
from pathlib import Path

VERSION = "0.2"
CARPETA = Path(os.environ.get("ONIX_LITE_DATOS") or (Path.home() / ".onix-lite"))    # ajustes y lo que se guarda
PUERTO = 8775            # el de Ónix es 8765 y el del Pin 8766: así las dos islas pueden estar abiertas a la vez
DE_FABRICA = {
    "puerto": PUERTO,
    # cómo se ve la isla: lo mismo que se cambia desde su menú de tres puntos
    "posicion": "arriba-centro",
    "color_isla": "lila",           # lila, orquidea, chicle o perla
    "fondo_isla": "vidrio",         # vidrio o negro
    "uso_isla": True,               # las rayas de uso de Claude alrededor de la gomita y en el panel
    "tamano": "mediano",            # chico, mediano o grande
    "tema": "oscuro",
    # El uso llega solo por la barra de estado de Claude Code (lo documentado). Preguntárselo además a Anthropic usa el
    # token con el que Claude Code inició sesión (en la Mac está en el Llavero y la Mac pregunta si lo permites): por
    # eso viene apagado y se prende en el menú del icono
    "consultar_uso": False,
}


def ajustes():
    """Los ajustes de fábrica con lo que haya en ~/.onix-lite/config.json encima."""
    try:
        propios = json.loads((CARPETA / "config.json").read_text(encoding="utf-8"))
    except Exception:
        propios = {}
    return {**DE_FABRICA, **(propios if isinstance(propios, dict) else {})}


def guardar_ajustes(cambios):
    """Guarda solo lo que cambió (lo demás sigue saliendo de fábrica)."""
    ruta = CARPETA / "config.json"
    try:
        propios = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        propios = {}
    propios = {**(propios if isinstance(propios, dict) else {}), **cambios}
    CARPETA.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(propios, indent=2, ensure_ascii=False), encoding="utf-8")
    return {**DE_FABRICA, **propios}
