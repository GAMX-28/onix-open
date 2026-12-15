"""Pegar una captura (Ctrl + V) en la isla o en el chat de la app: va con lo que escribas."""
import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _arnes as AR  # noqa: E402

AR.preparar()
import app  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()


def test_guarda_la_captura_pegada(tmp_path, monkeypatch):
    monkeypatch.setattr(app.A, "carpeta_recibidos", lambda: tmp_path)
    ruta = app.guardar_captura_pegada(f"data:image/png;base64,{PNG}")
    assert ruta and ruta.parent == tmp_path and ruta.suffix == ".png" and ruta.name.startswith("Captura ")
    otra = app.guardar_captura_pegada(f"data:image/png;base64,{PNG}")
    assert otra != ruta                                  # nunca pisa la anterior


def test_no_acepta_lo_que_no_es_imagen(tmp_path, monkeypatch):
    monkeypatch.setattr(app.A, "carpeta_recibidos", lambda: tmp_path)
    assert app.guardar_captura_pegada("data:text/html;base64,PGI+") is None
    assert app.guardar_captura_pegada("C:/Windows/system32") is None
    assert not list(tmp_path.iterdir())


def test_la_isla_y_la_app_pegan_imagenes():
    html = (RAIZ / "ui" / "index.html").read_text(encoding="utf-8")
    assert '$("orden").addEventListener("paste"' in html and "imagen: capturaPegada" in html
    jsx = (RAIZ / "app_cel" / "src" / "pantallas.jsx").read_text(encoding="utf-8")
    assert "onPaste={pegar}" in jsx
