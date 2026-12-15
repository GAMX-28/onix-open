"""Cada Mac firma con su propia llave: vale la firma de cualquiera que esté en llave_actualizaciones.pub."""
import json
import zipfile

from nucleo import ed25519
from nucleo import firma as F


def _zip(tmp_path, pubs_txt, version="9.9"):
    z = tmp_path / "onix-actualizacion.zip"
    with zipfile.ZipFile(z, "w") as zz:
        zz.writestr("onix/app.py", f'VERSION = "{version}"\n')
        zz.writestr("onix/nucleo/llave_actualizaciones.pub", pubs_txt)
    return z


def _llave(tmp_path, nombre):
    r = tmp_path / nombre
    F._crear_llave(r)
    return r, ed25519.publica(F._leer_semilla(r))


def test_leer_publicas_con_comentarios_y_basura():
    a, b = bytes(range(32)), bytes(range(1, 33))
    txt = f"{a.hex()}\n{b.hex()}  # MacBook Air\n\nno-es-hex\n{a.hex()}\n"
    assert F.leer_publicas(txt) == [a, b]
    assert F.leer_publicas(a.hex() + "\n") == [a]          # el archivo de antes (una sola línea) sigue sirviendo


def test_firma_de_cualquiera_de_las_dos_macs(tmp_path, monkeypatch):
    mini, pub_mini = _llave(tmp_path, "mini.key")
    air, pub_air = _llave(tmp_path, "air.key")
    otra, _ = _llave(tmp_path, "otra.key")
    pub = tmp_path / "llave_actualizaciones.pub"
    pub.write_text(f"{pub_mini.hex()}\n{pub_air.hex()}  # Air\n")
    monkeypatch.setattr(F, "LLAVE_PC_PUB", pub)
    z = _zip(tmp_path, pub.read_text())
    for llave in (mini, air):
        F.firmar_zip(z, "9.9", llave)
        assert F.revisar_zip(z, "9.9") == (True, "")
    F.firmar_zip(z, "9.9", otra)
    assert F.revisar_zip(z, "9.9")[0] is False
    # si se quita la línea de la Air (se perdió), lo que firme la Air ya no pasa
    pub.write_text(pub_mini.hex() + "\n")
    F.firmar_zip(z, "9.9", air)
    assert F.revisar_zip(z, "9.9")[0] is False
    d = json.loads((tmp_path / "onix-actualizacion.zip.firma").read_text())
    assert d["llave"] == pub_air.hex()


def test_firmar_llave_agrega_sin_borrar_la_de_la_otra_mac(tmp_path, monkeypatch):
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location("firmar", pathlib.Path(__file__).parent.parent / "nube" / "firmar.py")
    firmar = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(firmar)
    mini = bytes(range(32)).hex()
    pub = tmp_path / "llave_actualizaciones.pub"
    pub.write_text(mini + "\n")
    monkeypatch.setattr(F, "LLAVE_PC_PUB", pub)
    monkeypatch.setattr(F, "LLAVE_PC_PRIV", tmp_path / "firma" / "actualizaciones.key")
    firmar.llave()
    firmar.llave()                                      # la segunda vez no la repite
    lineas = F.leer_publicas(pub.read_text())
    assert len(lineas) == 2 and lineas[0].hex() == mini
    # firmar un zip que trae las dos públicas sí deja; uno que solo trae la de la mini, no
    z = _zip(tmp_path, pub.read_text())
    firmar.firmar(str(z))
    solo_mini = tmp_path / "solo"
    solo_mini.mkdir()
    import pytest
    with pytest.raises(SystemExit):
        firmar.firmar(str(_zip(solo_mini, mini + "\n")))
