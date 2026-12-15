"""Si en la compu Claude Code no abre (se quedó a medio actualizar), las órdenes de la app que pasan por la nube las
hace la nube: la compu contesta 503 y la nube, al no poder pasárselas, las atiende ella con su propio Claude Code."""
import pytest

from nucleo import jarvis as J
from nucleo import pin


@pytest.fixture(autouse=True)
def limpio(monkeypatch):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    J._PRUEBA_CEREBRO.update(t=0.0, ok=True)
    yield
    J._PRUEBA_CEREBRO.update(t=0.0, ok=True)


NUBE = next(iter(pin._NUBE_IPS))


def test_sin_claude_code_la_nube_atiende(monkeypatch):
    monkeypatch.setattr(J, "_cli_del_sdk", lambda: None)
    monkeypatch.setattr(J, "buscar_claude_code", lambda: None)
    assert pin._sin_cerebro_aqui("/cel/texto", NUBE)
    assert pin._sin_cerebro_aqui("/cel/archivo?nombre=a.jpg&nota=x", NUBE)
    # las grabaciones y lo demás no: eso no necesita a Claude en el momento
    assert not pin._sin_cerebro_aqui("/cel/grabacion?nombre=x", NUBE)
    assert not pin._sin_cerebro_aqui("/cel/ajustes", NUBE)


def test_con_claude_code_atiende_la_compu(monkeypatch):
    monkeypatch.setattr(J, "_cli_del_sdk", lambda: None)
    monkeypatch.setattr(J, "buscar_claude_code", lambda: "/bin/true")
    assert not pin._sin_cerebro_aqui("/cel/texto", NUBE)


def test_solo_si_viene_de_la_nube_y_no_en_la_nube(monkeypatch):
    monkeypatch.setattr(J, "_cli_del_sdk", lambda: None)
    monkeypatch.setattr(J, "buscar_claude_code", lambda: None)
    assert not pin._sin_cerebro_aqui("/cel/texto", "100.64.0.9")       # el Atajo viejo directo a tu PC
    monkeypatch.setenv("ONIX_NUBE", "1")
    assert not pin._sin_cerebro_aqui("/cel/texto", NUBE)               # la nube nunca se pasa a sí misma


def test_si_fallo_al_conectar_pasa_a_la_nube_un_rato(monkeypatch):
    monkeypatch.setattr(J, "_cli_del_sdk", lambda: None)
    monkeypatch.setattr(J, "buscar_claude_code", lambda: "/bin/true")
    J.cerebro_falto()                       # el SDK no lo pudo abrir aunque el archivo esté
    assert pin._sin_cerebro_aqui("/cel/texto", NUBE)
    J._PRUEBA_CEREBRO["t"] -= 120           # al minuto lo vuelve a probar de verdad
    assert not pin._sin_cerebro_aqui("/cel/texto", NUBE)


def test_un_claude_que_no_corre_no_cuenta(monkeypatch):
    monkeypatch.setattr(J, "_cli_del_sdk", lambda: None)
    monkeypatch.setattr(J, "buscar_claude_code", lambda: "/bin/false")
    assert not J.claude_code_responde()
