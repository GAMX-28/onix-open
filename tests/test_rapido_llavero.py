"""El token de Hugging Face se queda en memoria (leerlo del Llavero trababa la isla) y leer_secreto hace una sola
llamada a `security`."""
import types

import pytest

HB = pytest.importorskip("nucleo.hablantes")
from nucleo import llavero as LL  # noqa: E402


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    monkeypatch.setattr(HB, "_TOKEN", {"t": 0.0, "v": None})


def test_se_lee_una_vez_y_se_queda(monkeypatch):
    lecturas = []
    monkeypatch.setattr(HB, "_leer_token_ya", lambda: (lecturas.append(1), "hf_abc")[1])
    assert HB.leer_token() == "hf_abc" and HB.leer_token() == "hf_abc" and HB.leer_token() == "hf_abc"
    assert len(lecturas) == 1


def test_al_guardar_otro_se_vuelve_a_leer(monkeypatch, tmp_path):
    valores = ["hf_viejo", "hf_nuevo"]
    monkeypatch.setattr(HB, "_leer_token_ya", lambda: valores.pop(0))
    monkeypatch.setattr(HB, "ARCHIVO_TOKEN", tmp_path / "hf.key")
    monkeypatch.setattr(HB.sys, "platform", "linux")
    assert HB.leer_token() == "hf_viejo"
    HB.guardar_token("hf_nuevo")
    assert HB.leer_token() == "hf_nuevo"


def test_sin_token_se_vuelve_a_buscar_pronto(monkeypatch):
    lecturas = []
    monkeypatch.setattr(HB, "_leer_token_ya", lambda: (lecturas.append(1), None)[1])
    assert HB.leer_token() is None and HB.leer_token() is None and len(lecturas) == 1
    HB._TOKEN["t"] -= 61                                    # pasó más de un minuto
    assert HB.leer_token() is None and len(lecturas) == 2


def test_leer_secreto_es_una_sola_llamada(monkeypatch):
    llamadas = []
    monkeypatch.setattr(LL, "ES_MAC", True)
    monkeypatch.setattr(LL, "_correr", lambda args, entrada=None: (llamadas.append(args),
                                                                    types.SimpleNamespace(returncode=0, stdout="hf_x\n"))[1])
    assert LL.leer_secreto("Onix/huggingface") == "hf_x" and len(llamadas) == 1
    monkeypatch.setattr(LL, "_correr", lambda args, entrada=None: types.SimpleNamespace(returncode=44, stdout=""))
    assert LL.leer_secreto("Onix/huggingface") is None
