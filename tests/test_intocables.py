"""El candado de tests/conftest.py: ninguna prueba puede dejar cambiado lo de verdad de la compu (1 dic 2026: una
corrida dejó nube_conexion.json apuntando a http://127.0.0.1:1 y la Mac dejó de llegar a la nube)."""
import json

import conftest as C


def test_el_archivo_de_conexion_es_intocable():
    assert "nube_conexion.json" in C._INTOCABLES


def test_lo_cambiado_se_regresa_como_estaba(tmp_path):
    ruta = tmp_path / "nube_conexion.json"
    bueno = json.dumps({"url": "https://ejemplo.onixpin.com", "token": "t" * 43}).encode()
    ruta.write_bytes(bueno)
    antes = C._foto(tmp_path)
    ruta.write_text(json.dumps({"url": "http://127.0.0.1:1", "token": "x"}))      # lo que pasó el 1 dic
    assert C._regresar(antes, tmp_path) == ["nube_conexion.json"]
    assert ruta.read_bytes() == bueno
    assert C._regresar(antes, tmp_path) == []                                       # ya estaba bien


def test_lo_borrado_vuelve_y_lo_nuevo_se_quita(tmp_path):
    ruta = tmp_path / "nube_conexion.json"
    ruta.write_text("{}")
    antes = C._foto(tmp_path)
    ruta.unlink()
    assert C._regresar(antes, tmp_path) == ["nube_conexion.json"] and ruta.read_text() == "{}"
    ruta.unlink()
    vacio = C._foto(tmp_path)
    ruta.write_text("{}")                                                            # una prueba lo creó donde no había
    assert C._regresar(vacio, tmp_path) == ["nube_conexion.json"] and not ruta.exists()
