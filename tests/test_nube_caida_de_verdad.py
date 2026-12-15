"""Con la nube caída, el hilo que sube no dice «otra vez en línea» en las vueltas en que no le habló.

Visto en el log de la Mac el 4 y el 8 dic 2026: tras cada falla la siguiente vuelta (10 s después) no tenía latido
pendiente ni nada que subir, no mandaba nada, y eso contaba como éxito: «Nube: otra vez en línea» cada 30 s con la
nube caída. Peor: cada «éxito» reiniciaba la cuenta del aviso «tu nube no contesta desde hace 15 minutos», que así
nunca salía."""
import logging

import pytest

from nucleo import eventos as EV
from tests.test_compu_dormida import _Basta, _Espera, _Reloj


def _correr(monkeypatch, caplog, saltos, falla_hasta):
    """Corre el hilo con la nube caída hasta el segundo «falla_hasta» (desde el arranque) y viva después."""
    reloj = _Reloj()
    t0 = reloj.t
    avisos = []
    monkeypatch.setattr(EV, "time", reloj)
    monkeypatch.setattr(EV, "DISPOSITIVO", "pc")
    monkeypatch.setattr(EV, "_ip_tailscale", lambda: "100.64.0.5")
    monkeypatch.setattr(EV, "_avisar", _Espera(reloj, saltos))

    def post(url, token, ruta, datos, espera=8):
        if reloj.t - t0 < falla_hasta:
            raise OSError("timed out")
        if ruta == "/api/compu":
            return {"ok": True, "atiende": True, "nombre": "PC", "orden": 0, "quitada": False}
        return {"ok": True}
    monkeypatch.setattr(EV, "_post", post)
    sub = EV.Subidor({"nube": {"url": "http://100.64.0.1:8780", "token": "x" * 32}})
    sub.avisar = avisos.append
    sub._llave_gamz = lambda url, token: None
    sub._subir = lambda url, token: None                     # nada pendiente de subir
    sub._dormida_sin_nadie = lambda ahora=None: False
    sub._hay_internet = lambda: True
    with caplog.at_level(logging.INFO, logger="onix"), pytest.raises(_Basta):
        sub.run()
    return sub, avisos, [r.getMessage() for r in caplog.records]


def test_con_la_nube_caida_no_dice_que_volvio_y_avisa_a_los_15_min(monkeypatch, caplog):
    sub, avisos, log = _correr(monkeypatch, caplog, [10] * 100, falla_hasta=10 ** 9)      # 1000 s caída
    assert not any("otra vez en línea" in x for x in log), [x for x in log if "línea" in x]
    assert sum("no pude subir" in x for x in log) == 1                # lo dice una vez, no cada vuelta
    assert sub.error and not sub.ultimo_ok
    assert len(avisos) == 1 and "no contesta desde hace 15 minutos" in avisos[0]
    assert "Tailscale" in avisos[0]                                   # esta compu le habla por Tailscale


def test_cuando_de_verdad_vuelve_lo_dice_una_vez(monkeypatch, caplog):
    sub, avisos, log = _correr(monkeypatch, caplog, [10] * 30, falla_hasta=95)
    assert sum("otra vez en línea" in x for x in log) == 1
    assert sub.error is None and sub.ultimo_ok
    assert avisos == []                                               # no llegó a los 15 min


def test_el_aviso_dice_que_revisar_segun_por_donde_va_la_nube():
    onion = "http://" + "a" * 56 + ".onion"
    for url, palabra in ((onion, "Tor"), ("https://casa.onixpin.com", "internet"), ("http://100.64.0.1:8780", "Tailscale")):
        sub = EV.Subidor({"nube": {"url": url, "token": "x" * 32}})
        assert palabra in sub._que_revisar(), url
    assert "Tailscale" not in EV.Subidor({"nube": {"url": onion, "token": "x" * 32}})._que_revisar()
