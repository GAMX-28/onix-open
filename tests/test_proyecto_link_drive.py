"""El link de «Abrir en Drive» de un proyecto solo lo pone Ónix después de subirlo, y la app solo abre links de Drive.

Caso real (auditoría de seguridad, dic 2026): el resultado.json lo escribe el agente que trabajó con archivos de otros;
si ahí ponía «link», la app pintaba «Abrir en Drive» hacia cualquier página (o un javascript:)."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from nucleo import proyectos as PY

RAIZ = Path(__file__).resolve().parents[1]


def test_el_link_que_escribe_el_agente_no_se_cree():
    res = PY._sin_links({"resumen": "listo", "archivo_final": "salida/final.mp4", "link": "https://sitio.example/entrar",
                         "drive_id": "abc", "compartido": True})
    assert res == {"resumen": "listo", "archivo_final": "salida/final.mp4"}
    assert PY._sin_links(["raro"]) == {}
    fuente = (RAIZ / "nucleo" / "proyectos.py").read_text(encoding="utf-8")
    cuerpo = fuente[fuente.index("def _al_terminar("):fuente.index("def _al_terminar(") + 4000]
    assert cuerpo.index("res = _sin_links(res)") < cuerpo.index("_subir_drive("), "se quita antes de subirlo a Drive"


def test_la_app_solo_pinta_links_de_drive():
    jsx = (RAIZ / "app_cel" / "src" / "proyectos.jsx").read_text(encoding="utf-8")
    assert "linkDeDrive" in jsx
    assert not re.search(r"(?<!linkDeDrive\()\b(res|p\.resultado)\.link\b", jsx), "un link del resultado sin revisar"


def test_link_de_drive_solo_acepta_drive_y_docs():
    node = subprocess.run(["node", "--version"], capture_output=True, text=True) if _hay_node() else None
    if not node or node.returncode != 0:
        pytest.skip("sin node")
    casos = ["https://drive.google.com/file/d/abc/view", "https://docs.google.com/document/d/abc/edit",
             "javascript:alert(1)", "https://sitio.example/drive.google.com", "http://drive.google.com/x",
             "https://drive.google.com.sitio.example/x", "https://usuario@drive.google.com/x", "", None]
    guion = ("import { linkDeDrive } from './app_cel/src/enlaces_seguros.js';"
             f"console.log(JSON.stringify({json.dumps(casos)}.map((u) => !!linkDeDrive(u))));")
    r = subprocess.run(["node", "--input-type=module", "-e", guion], capture_output=True, text=True, cwd=str(RAIZ), timeout=60)
    assert r.returncode == 0, r.stderr[-500:]
    assert json.loads(r.stdout) == [True, True, False, False, False, False, False, False, False]


def _hay_node():
    import shutil
    return bool(shutil.which("node"))
