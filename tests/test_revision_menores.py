"""Detalles menores de la revisión independiente (30 nov 2026)."""
import subprocess
from pathlib import Path

from nucleo import programador as PG


def test_vs_code_en_windows_con_espacios_no_pierde_las_comillas(monkeypatch):
    lanzados = []
    monkeypatch.setattr(PG.sys, "platform", "win32")
    monkeypatch.setattr(PG.subprocess, "Popen", lambda todo, **k: lanzados.append(todo))
    ed = PG.Editor(r"C:\Users\Mi Nombre\dev\.trabajos-onix\miapp-x",
                   cmd=([r"C:\Program Files\Microsoft VS Code\bin\code.cmd"], True))
    assert ed.abrir()
    linea = lanzados[0]
    assert isinstance(linea, str) and linea.startswith('cmd /s /c "') and linea.endswith('"')
    adentro = linea[len('cmd /s /c "'):-1]
    assert adentro == subprocess.list2cmdline([r"C:\Program Files\Microsoft VS Code\bin\code.cmd", "-n",
                                               r"C:\Users\Mi Nombre\dev\.trabajos-onix\miapp-x"])


def test_en_la_mac_espera_mas_antes_de_devolver_tu_portapapeles():
    from nucleo import pantalla as PA
    fuente = Path(PA.__file__).read_text(encoding="utf-8")
    assert 'time.sleep(1.0 if sys.platform == "darwin" else 0.45)' in fuente
