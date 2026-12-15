"""«Anótame…» sale en la app (Tu vida › Notas) al momento, se tacha y se quita."""
import pytest

from nucleo import vida as V


@pytest.fixture
def vida(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "ARCHIVO", tmp_path / "vida.json")
    for n in ("_subir", "_sincronizar", "_avisar_cambio"):
        if hasattr(V, n):
            monkeypatch.setattr(V, n, lambda *a, **k: None)
    return V


def test_anotar_tachar_y_quitar(vida):
    r = vida.accion_app({"accion": "nota_agregar", "texto": "Que funcione el botón de agregar rutinas", "sobre": "Ónix"})
    assert r["ok"] and "Anotado" in r["texto"]
    notas = vida.para_app()["notas"]
    assert notas[0]["texto"].startswith("Que funcione") and not notas[0]["hecho"]
    vida.accion_app({"accion": "nota_hecha", "nombre": "botón de agregar rutinas"})
    assert vida.para_app()["notas"][0]["hecho"]
    assert "No tienes notas" in vida.ver_seccion("notas")
    vida.accion_app({"accion": "nota_quitar", "id": notas[0]["id"]})
    assert vida.para_app()["notas"] == []
