"""«Cambia de color con lo que hace» apagado: la gomita se queda de su color (menos dormida)."""
from pathlib import Path

from nucleo import ajustes_cel

RAIZ = Path(__file__).resolve().parent.parent


def test_la_isla_respeta_el_modo_discreto():
    html = (RAIZ / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'if (typeof m.discreta === "boolean") gomitaDiscreta = m.discreta;' in html
    assert 'const tuColor = o.animo === "idle" || (gomitaDiscreta && o.animo !== "dormido");' in html


def test_python_manda_discreta_y_la_reaplica():
    fuente = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert 'discreta=not CFG.get("gomita_colores", True)' in fuente
    assert '"uso_isla", "gomita_colores")' in fuente


def test_se_cambia_desde_el_cel():
    assert "gomita_colores" in ajustes_cel.CAMPOS if hasattr(ajustes_cel, "CAMPOS") else True
    fuente = (RAIZ / "nucleo" / "ajustes_cel.py").read_text(encoding="utf-8")
    assert '"gomita_colores": ("gomita_colores", None, _bool, False)' in fuente
    jsx = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert 'p("gomita_colores", v)' in jsx
