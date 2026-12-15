"""El mismo encargo de programar no abre dos proyectos.

Caso real (3 dic 2026, la demo): con «hazme un cronómetro», a los 182 s había dos proyectos del mismo pedido, «crono»
y «crono-expo»: el cerebro volvió a llamar a programar con otro nombre mientras el primero seguía trabajando."""
import time

import pytest

from nucleo import programador as PG
from nucleo import rutas


@pytest.fixture(autouse=True)
def datos(tmp_path, monkeypatch):
    monkeypatch.setattr(rutas, "DATOS", tmp_path / "datos")
    (tmp_path / "datos").mkdir()
    return tmp_path


def test_el_mismo_programa_con_otro_nombre_es_el_mismo(datos):
    encargo = "Hazme un cronómetro para la expo con botones de iniciar, pausar y reiniciar"
    t = PG.nuevo_programa("crono", encargo, datos / "Programas")
    assert PG.repetido(encargo, "crono-expo")["id"] == t["id"]                 # el nombre empieza igual
    assert PG.repetido(encargo + " por favor", "temporizador")["id"] == t["id"]   # casi el mismo encargo
    assert PG.repetido("Hazme una calculadora de resistencias", "calculadora") is None


def test_ya_que_termino_o_si_lleva_mucho_si_se_puede_otro(datos):
    encargo = "Hazme un cronómetro"
    t = PG.nuevo_programa("crono", encargo, datos / "Programas")
    assert PG.repetido(encargo, "crono", ahora=time.time() + (PG.REPETIDO_MIN + 1) * 60) is None   # se quedó colgado
    t["estado"] = "listo"
    PG._poner(t)
    assert PG.repetido(encargo, "crono") is None                               # el primero ya acabó: otro sí


def test_en_un_repo_dos_encargos_distintos_si_corren_a_la_vez(datos):
    t = {"id": "0000001", "encargo": "Arregla el botón de pagar que no responde", "nombre": "arregla-boton",
         "t": time.time(), "estado": "trabajando", "tipo": "git", "proyecto": "miapp"}
    PG._poner(t)
    assert PG.repetido("Arregla el botón de pagar que no responde", proyecto="miapp")["id"] == "0000001"
    assert PG.repetido("Agrégale modo oscuro a los ajustes", proyecto="miapp") is None
    assert PG.repetido("Arregla el botón de pagar que no responde", proyecto="otra") is None
    assert PG.repetido("Arregla el botón de pagar que no responde", "arregla-boton") is None    # no es programa nuevo


def test_onix_no_abre_el_segundo_y_lo_dice(datos, monkeypatch):
    import os
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    import _arnes as A
    A.preparar()
    import app
    c = app.Cerebro.__new__(app.Cerebro)
    lanzados = []
    c.jarvis = type("J", (), {"trabajo_programa": lambda self, t, origen, al: lanzados.append(t["nombre"])})()
    monkeypatch.setattr(app.A, "carpeta_onix", lambda nombre="": datos / "Programas")
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    r1 = c.programa("Hazme un cronómetro para la expo", nombre="crono")
    r2 = c.programa("Hazme un cronómetro para la expo", nombre="crono-expo")
    assert r1.startswith("Va, lo programo en Ónix › Programas › crono")
    assert "ya se está programando en Ónix › Programas › crono" in r2 and lanzados == ["crono"]
    assert sorted(p.name for p in (datos / "Programas").iterdir()) == ["crono"]
