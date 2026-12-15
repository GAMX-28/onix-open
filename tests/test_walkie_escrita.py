"""Walkie en el Pin sin bocina: la nota de voz sale escrita en la pantalla (antes «Oír» no hacía nada y se perdía)."""
import numpy as np

from nucleo import pin as P
from nucleo import voz as V


def _puente(tmp_path, monkeypatch, dicho):
    p = P.PuentePin.__new__(P.PuentePin)
    p.carpeta = tmp_path
    p.mostradas = []
    p.mostrar = lambda tipo, **k: p.mostradas.append(k)
    p.walkie_audio = lambda mid: (tmp_path / f"walkie_{mid}.mp3").write_bytes(b"mp3") and b"mp3"
    monkeypatch.setattr(V, "decodificar_audio", lambda ruta, tasa=16000: np.zeros(16000, dtype=np.float32))

    class Oido:
        def transcribir(self, audio):
            assert audio.dtype == np.dtype("<i2")
            return dicho

    class Cerebro:
        oido = Oido()
        cfg = {}
    p.cerebro = Cerebro()
    return p


def test_la_nota_sale_escrita_con_el_nombre(tmp_path, monkeypatch):
    p = _puente(tmp_path, monkeypatch, " Ya voy para allá, espérame. ")
    p._walkie_escrita({"id": "0123456789abcdef", "nombre": "Rodrigo"})
    assert p.mostradas == [{"titulo": "Rodrigo", "texto": "Ya voy para allá, espérame.", "segundos": 20}]


def test_si_no_se_entiende_lo_dice(tmp_path, monkeypatch):
    p = _puente(tmp_path, monkeypatch, "")
    p._walkie_escrita({"id": "0123456789abcdef", "nombre": "Rodrigo"})
    assert "No se entendió" in p.mostradas[0]["texto"]


def test_si_truena_al_bajarla_no_revienta(tmp_path, monkeypatch):
    p = _puente(tmp_path, monkeypatch, "hola")
    p.walkie_audio = lambda mid: (_ for _ in ()).throw(RuntimeError("sin red"))
    p._walkie_escrita({"id": "0123456789abcdef", "nombre": "Rodrigo"})
    assert "No se entendió" in p.mostradas[0]["texto"]
