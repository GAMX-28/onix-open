"""«St Moritz» (Valeria, en Suiza): la abreviatura sola no la encontraba. Se prueba con «Sankt» y en inglés."""
import urllib.parse

from nucleo import clima as C


def _falso(base):
    def get(url, timeout=10):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        return {"results": {k.lower(): v for k, v in base.items()}.get(q["name"][0].lower(), [])}   # como la API: sin mayúsculas
    return get


def test_st_gallen_se_encuentra_como_sankt_gallen(monkeypatch):
    monkeypatch.setattr(C, "_get", _falso({"Sankt Moritz": [
        {"name": "Sankt Moritz", "country_code": "CH", "latitude": 46.50, "longitude": 9.84}]}))
    for dicha in ("St Moritz", "St. Moritz", "st moritz, Suiza"):
        assert C.buscar_ciudad(dicha)["nombre"] == "Sankt Moritz", dicha


def test_el_pais_escoge_y_mexico_sigue_primero_sin_pais(monkeypatch):
    gdl = [{"name": "Guadalajara", "country_code": "ES", "latitude": 40.6, "longitude": -3.2},
           {"name": "Guadalajara", "country_code": "MX", "latitude": 20.7, "longitude": -103.3}]
    monkeypatch.setattr(C, "_get", _falso({"Guadalajara": gdl}))
    assert C.buscar_ciudad("Guadalajara")["lat"] == 20.7
    assert C.buscar_ciudad("Guadalajara, España")["lat"] == 40.6
    assert C.buscar_ciudad("Atlantis") is None
