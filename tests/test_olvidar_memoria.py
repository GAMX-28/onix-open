"""«Borrar los últimos 10 mensajes» y «Borrar toda su memoria» desde la app."""
import json
import types

import pytest

from nucleo import memoria as ME
from nucleo import olvidar as OL
from nucleo import platica as PL


@pytest.fixture
def casa(tmp_path, monkeypatch):
    monkeypatch.setattr(PL, "ARCHIVO", tmp_path / "platica.jsonl")
    monkeypatch.setattr(ME, "ARCHIVO", tmp_path / "memoria.md")
    monkeypatch.setattr(ME, "OLVIDADAS", tmp_path / "olvidadas.json")
    monkeypatch.setattr(ME, "_sincronizar_luego", lambda: None)
    cerebro = types.SimpleNamespace(jarvis=types.SimpleNamespace(_borrar=False))
    return tmp_path, cerebro


def test_olvida_solo_los_ultimos_10(casa):
    _, cerebro = casa
    for i in range(14):
        PL.agregar("tú" if i % 2 == 0 else "Ónix", f"mensaje {i}")
    r = OL.aplicar(cerebro, OL.OLVIDAR_10)
    filas = [json.loads(l) for l in PL.ARCHIVO.read_text(encoding="utf-8").splitlines()]
    assert [f["texto"] for f in filas] == [f"mensaje {i}" for i in range(4)]
    assert "10" in r and cerebro.jarvis._borrar is True


def test_con_pocos_mensajes_quita_los_que_hay(casa):
    _, cerebro = casa
    PL.agregar("tú", "hola")
    assert "1 mensajes" in OL.aplicar(cerebro, OL.OLVIDAR_10)
    assert PL.ARCHIVO.read_text(encoding="utf-8") == ""
    assert OL.aplicar(cerebro, OL.OLVIDAR_10) == "No había mensajes que olvidar."


def test_borra_toda_la_memoria_y_no_regresa_de_la_nube(casa):
    _, cerebro = casa
    ME.guardar("los martes tengo clase a las 9")
    ME.guardar("mi color favorito es el verde")
    PL.agregar("tú", "hola")
    OL.aplicar(cerebro, OL.BORRAR_MEMORIA)
    assert ME.lista() == [] and not PL.ARCHIVO.exists()
    olvidadas = json.loads(ME.OLVIDADAS.read_text(encoding="utf-8"))
    assert len(olvidadas) == 2                           # así la otra compu tampoco las regresa
    assert cerebro.jarvis._borrar is True


def test_la_app_las_manda_como_ordenes_especiales():
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    jsx = (raiz / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert '"__olvidar_10__"' in jsx and '"__borrar_memoria__"' in jsx
    assert OL.ORDENES == ("__olvidar_10__", "__borrar_memoria__")
    app = (raiz / "app.py").read_text(encoding="utf-8")
    assert "if texto.strip() in OL.ORDENES:" in app


def test_todo_lo_que_borra_pide_confirmar():
    from pathlib import Path
    jsx = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    for paso in ("platica", "diez", "todo"):
        assert f'onClick={{() => setPaso("{paso}")}}' in jsx       # el menú solo lleva al paso de confirmar
    assert "Sí, borrar los últimos 10" in jsx and "Sí, borrar esta plática" in jsx
    pc = (Path(__file__).resolve().parent.parent / "nucleo" / "ajustes.py").read_text(encoding="utf-8")
    assert pc.count("con_confirmar(") == 3                            # la definición y los dos botones


def test_avisa_que_ya_borro(casa):
    _, cerebro = casa
    dichos = []
    cerebro.estado = lambda animo, texto: dichos.append((animo, texto))
    PL.agregar("tú", "hola")
    r = OL.aplicar(cerebro, OL.OLVIDAR_10)
    assert dichos == [("feliz", r)]                      # la isla también lo dice
    from pathlib import Path
    jsx = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert 'setPaso("listo")' in jsx                      # la hoja se queda diciendo qué se borró


def test_desde_la_busqueda_se_borra_ahi_mismo():
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    jsx = (raiz / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert "acciones={acciones}" in jsx and 'hacer: () => setOlvidar("todo")' in jsx
    pc = (raiz / "nucleo" / "ajustes.py").read_text(encoding="utf-8")
    assert "se aprieta aquí mismo, sin ir a su sección" in pc
