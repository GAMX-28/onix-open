"""Volver a vincular la compu de casa no la convierte en compu de cliente.

Caso real (3 dic 2026): la Mac de Alex se volvió a conectar con Agregar › Mac (RECONECTAR_MAC). La dirección de su nube
quedó https://….onixpin.com, sin el puerto 8780 con el que se reconocía la instalación de casa, y la Mac pasó a
contarse como cliente: programar y los subagentes con Sonnet, y los límites del plan de cliente. Se arregló a mano
con "nube_ssh": true en su config.json; esto es el arreglo de raíz."""
import io
import json

import pytest

import vincular as V
from nucleo import rutas


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def compu(tmp_path, monkeypatch):
    monkeypatch.setattr(V, "AQUI", tmp_path)
    monkeypatch.setattr(rutas, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(V, "_guardar_ajustes", lambda d: [])
    monkeypatch.setattr(V.NS, "abrir", lambda req, timeout=0: _Resp(json.dumps(
        {"ok": True, "token": "tok-nuevo", "url": "https://casa.onixpin.com"}).encode()))
    import instalar_mcp
    monkeypatch.setattr(instalar_mcp, "instalar", lambda: None)
    return tmp_path


def _cfg(compu):
    return json.loads((compu / "config.json").read_text(encoding="utf-8"))


def test_la_compu_de_casa_sigue_siendolo_con_la_direccion_nueva(compu):
    (compu / "config.json").write_text(json.dumps({"usuario": "Alex"}), encoding="utf-8")
    (compu / "nube_conexion.json").write_text(json.dumps({"url": "http://100.64.0.1:8780", "token": "viejo"}))
    ok, _ = V.vincular("https://casa.onixpin.com", "123456")
    assert ok
    assert json.loads((compu / "nube_conexion.json").read_text())["url"] == "https://casa.onixpin.com"
    assert _cfg(compu) == {"usuario": "Alex", "nube_ssh": True}       # ya no depende del puerto


def test_la_compu_de_un_cliente_sigue_siendo_de_cliente(compu):
    (compu / "config.json").write_text(json.dumps({"usuario": "Ana"}), encoding="utf-8")
    (compu / "nube_conexion.json").write_text(json.dumps({"url": "https://ana.onixpin.com", "token": "viejo"}))
    assert V.vincular("https://casa.onixpin.com", "123456")[0]
    assert "nube_ssh" not in _cfg(compu)
    (compu / "nube_conexion.json").unlink()                          # una compu nueva, sin conexión anterior
    assert V.vincular("https://casa.onixpin.com", "123456")[0]
    assert "nube_ssh" not in _cfg(compu)


def test_si_sus_ajustes_ya_lo_dicen_no_se_toca(compu):
    (compu / "config.json").write_text(json.dumps({"nube_ssh": False}), encoding="utf-8")
    (compu / "nube_conexion.json").write_text(json.dumps({"url": "http://100.64.0.1:8780", "token": "viejo"}))
    assert V.vincular("https://casa.onixpin.com", "123456")[0]
    assert _cfg(compu) == {"nube_ssh": False}
