"""El 25 de noviembre Ónix de la Mac se trabó de 8:16 a 11:14 pm. La alarma de la pastilla de las 9:30 la sonó la nube
de casualidad (en ese momento creía que no había compu). Ahora: la nube la suena de respaldo si en 90 s ninguna compu
la marcó como sonada; las de medicina traen un segundo aviso (apagarla no es tomársela); y la Mac tiene vigilante."""
import json
import threading
import time
from pathlib import Path

import pytest

from nucleo import recordatorios as R
from nucleo import vigilante as VG

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def agenda(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "ARCHIVO", tmp_path / "recordatorios.json")
    monkeypatch.setattr(R, "FUERA", tmp_path / "recordatorios_fuera.json")
    sonadas = []
    a = R.Agenda(lambda r, tarde=False: sonadas.append((r["texto"], tarde)))
    monkeypatch.setattr(a, "sincronizar", lambda: True)
    monkeypatch.setattr(a, "_sincronizar_luego", lambda: None)
    monkeypatch.setattr(a, "_esperar_copia", lambda: None)
    return a, sonadas


def _correr(a, segundos=1.5):
    a._ultima_sync = time.time() + 10 ** 6        # que no intente sincronizar memoria ni tareas
    threading.Thread(target=a.run, daemon=True).start()
    time.sleep(segundos)


def test_la_nube_suena_de_respaldo_si_ninguna_compu_la_sono(agenda, monkeypatch):
    a, sonadas = agenda
    monkeypatch.setattr(R, "PUEDE_SONAR", lambda: False)        # la nube cree que hay una compu prendida
    monkeypatch.setattr(R, "RESPALDO_SEG", 90)
    monkeypatch.setattr(a, "_apartar_sono", lambda r: True)    # nadie la apartó como sonada
    a.lista = [{"id": "a1", "tipo": "alarma", "texto": "tomarte la pastilla", "cuando": time.time() - 100},
               {"id": "a2", "tipo": "alarma", "texto": "todavía no", "cuando": time.time() - 30}]
    _correr(a)
    assert sonadas == [("tomarte la pastilla", False)]          # la de hace 100 s sí; la de hace 30 s todavía no
    assert [r["id"] for r in a.lista] == ["a2"]


def test_si_ya_la_sono_una_compu_la_nube_no_la_repite(agenda, monkeypatch):
    a, sonadas = agenda
    monkeypatch.setattr(R, "PUEDE_SONAR", lambda: False)
    monkeypatch.setattr(R, "RESPALDO_SEG", 90)
    monkeypatch.setattr(a, "_apartar_sono", lambda r: False)   # tu compu ya la apartó
    a.lista = [{"id": "a1", "tipo": "alarma", "texto": "tomarte la pastilla", "cuando": time.time() - 120}]
    _correr(a)
    assert sonadas == [] and a.lista == []


def test_sin_respaldo_una_compu_que_no_atiende_no_suena(agenda, monkeypatch):
    a, sonadas = agenda
    monkeypatch.setattr(R, "PUEDE_SONAR", lambda: False)
    monkeypatch.setattr(R, "RESPALDO_SEG", None)
    a.lista = [{"id": "a1", "tipo": "alarma", "texto": "x", "cuando": time.time() - 500}]
    _correr(a, 1)
    assert sonadas == [] and len(a.lista) == 1


def test_la_nube_trae_el_respaldo_puesto():
    assert "R.RESPALDO_SEG = 90" in (RAIZ / "nube_onix.py").read_text(encoding="utf-8")


def test_las_de_medicina_traen_segundo_aviso():
    for t in ("tomarte la pastilla", "Medicina de la tarde", "jarabe para la tos", "antibiótico", "insulina"):
        assert R.es_medicina(t)
    for t in ("Despertar", "ir al gym", "tomarte agua"):
        assert not R.es_medicina(t)
    assert "tomarte la pastilla" in R.texto_seguimiento("tomarte la pastilla") and "ya cumpliste" in R.texto_seguimiento("x")
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert "R.es_medicina(texto)" in app and 'destino="cel", extra={"seguimiento"' in app
    jv = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert 'de="ya cumpliste"' in jv


def test_el_vigilante_tambien_en_la_mac(monkeypatch, tmp_path):
    import os
    assert VG._vivo(os.getpid()) is True
    assert VG._vivo(99999999) is False
    monkeypatch.setattr(VG, "ONIX", tmp_path)
    monkeypatch.setattr(VG, "_unico", [])
    monkeypatch.setattr(VG.sys, "platform", "darwin")
    assert VG._soy_el_unico() is True
    otro = VG._unico[:]
    VG._unico.clear()
    assert VG._soy_el_unico() is False                           # un segundo vigilante no arranca
    VG._unico.extend(otro)
    fuente = (RAIZ / "nucleo" / "vigilante.py").read_text(encoding="utf-8")
    assert 'sys.platform not in ("win32", "darwin")' in fuente and "launchctl" in fuente and "kickstart" in fuente
