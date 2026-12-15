"""Ajustes entre la Mac y la nube: gana el cambio más nuevo. Antes la Mac copiaba lo de la nube cada 5 min aunque fuera
más viejo y «Callado» regresaba solo a «Platicador» al reiniciar."""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import ajustes_cel as AC  # noqa: E402
from nucleo import claves_cel as CC  # noqa: E402


class Cerebro:
    def __init__(self, cfg):
        self.cfg = cfg

    def _guardar_config(self, clave, valor):
        self.cfg[clave] = valor


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    from nucleo import rutas
    monkeypatch.setattr(rutas, "DATOS", tmp_path)
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    cer = Cerebro({"habla": "callado", "segunda_compu": True})
    subidos = []
    import nucleo.eventos as EV
    monkeypatch.setattr(EV, "destino", lambda: ("http://nube", "tok"))
    monkeypatch.setattr(EV, "_post", lambda url, tok, ruta, datos, espera=8: subidos.append((ruta, datos)) or {"ok": True})
    return cer, subidos, EV, monkeypatch


def test_lo_viejo_de_la_nube_no_pisa_lo_nuevo_de_la_mac(entorno):
    cer, subidos, EV, mp = entorno
    AC.marcar(["habla"], t=time.time())                       # pusiste «Callado» en la Mac
    foto = {"ajustes": {"habla": "platicador"}, "tiempos": {"habla": time.time() - 3600}, "claves": {}}
    mp.setattr(EV, "pedir", lambda ruta, espera=0: foto)
    CC._seg["ult"] = ""
    CC.traer_segunda(cer)
    assert cer.cfg["habla"] == "callado"                     # no se regresa a platicador
    assert subidos and subidos[0][0] == "/api/ajustes_pc" and subidos[0][1]["ajustes"]["habla"] == "callado"


def test_lo_nuevo_de_la_nube_si_llega(entorno):
    cer, subidos, EV, mp = entorno
    AC.marcar(["habla"], t=time.time() - 3600)
    t_nube = time.time()
    foto = {"ajustes": {"habla": "breve"}, "tiempos": {"habla": t_nube}, "claves": {}}
    mp.setattr(EV, "pedir", lambda ruta, espera=0: foto)
    CC._seg["ult"] = ""
    CC.traer_segunda(cer)
    assert cer.cfg["habla"] == "breve"
    assert abs(AC.tiempos()["habla"] - t_nube) < 1           # se queda con la hora de la nube
    assert not subidos


def test_marcar_y_clave_de_config(entorno):
    assert AC.clave_de_config("habla") == "habla"
    AC.marcar(["habla", "no_existe"], t=123.0)
    assert AC.tiempos() == {"habla": 123.0}
