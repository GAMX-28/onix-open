"""Buscar en Ajustes: en la PC (ventana de Qt) y en la app del cel."""
import os
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def ventana():
    import sys
    if any(type(f).__name__ == "_Falso" for f in sys.meta_path):   # otra prueba ya cambió Qt por uno de mentiras
        pytest.skip("Qt de mentiras en esta corrida")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from nucleo import ajustes as A
    v = A.VentanaAjustes({}, Path(tempfile.mkdtemp()) / "c.json", QPixmap(16, 16), version="x")
    yield v
    v.deleteLater()
    app.processEvents()


def test_pc_encuentra_sin_acentos_y_por_varias_palabras(ventana):
    assert ("Apariencia", "Color de la gomita") in [(r[1], r[2]) for r in ventana.coincidencias("color GOMITA")]
    assert any(r[2] == "Token de Hugging Face" for r in ventana.coincidencias("hugging token"))
    assert ventana.coincidencias("zzzz") == []


def test_pc_resultado_lleva_al_ajuste(ventana):
    ventana.buscar.setText("color de la gomita")
    i, _, _, fila = ventana.coincidencias("color de la gomita")[0]
    ventana._ir_a(i, fila)
    assert ventana.pila._i == i and ventana.buscar.text() == ""


def test_cel_tiene_buscador_y_reconectar():
    fuente = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert 'placeholder="Buscar en Ajustes"' in fuente and "export function buscarAjustes" in fuente
    assert "Si tu PC dejó de conectarse con tu nube" in fuente
    assert "…" not in fuente.split("// ---------------------------------------------------------------- buscar en Ajustes")[1].split("function alarmasResumen")[0]


def test_cel_busca_tambien_adentro_de_componentes():
    fuente = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert "renderToStaticMarkup" in fuente and "SOLO_TEXTO.activo = true" in fuente
    ui = (RAIZ / "app_cel" / "src" / "ui.jsx").read_text(encoding="utf-8")
    assert "return SOLO_TEXTO.activo ? null : <HojaViva {...props} />;" in ui   # las hojas no truenan el dibujo en texto


def test_pc_encuentra_borrar_y_olvidar(ventana):
    borrar = [(r[1], r[2]) for r in ventana.coincidencias("borrar")]
    assert ("General", "Borrar toda su memoria") in borrar and ("General", "Borrar los últimos 10 mensajes") in borrar
    assert ("General", "Borrar los últimos 10 mensajes") in [(r[1], r[2]) for r in ventana.coincidencias("olvid")]
    assert ("General", "Borrar los últimos 10 mensajes") in [(r[1], r[2]) for r in ventana.coincidencias("bor")]
