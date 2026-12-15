"""El Pin se va con la primera compu del orden de «Tus compus» que lo alcance, no con la que conteste más rápido.

Caso real (3 dic 2026): en casa, con la PC y la Mac prendidas, la Mac le ganó a la PC al contestar el «ONIX?» del Pin
y el Pin se fue con la Mac, aunque en «Tus compus» la PC va primero. El Pin se queda con la primera respuesta, así
que la compu que atiende contesta al momento y las de relevo esperan un poco, en su orden."""
import json
import socket
import threading
import time
import types

import pytest

from nucleo import eventos as EV
from nucleo import pin as P


class _Sub:
    def __init__(self, atiende, orden=0, registro=True):
        self.registro, self.atiende, self.yo = registro, atiende, {"orden": orden}


def _puente(segunda=False):
    p = P.PuentePin.__new__(P.PuentePin)
    p.segunda = segunda
    return p


def test_la_que_atiende_contesta_al_momento(monkeypatch):
    monkeypatch.setattr(EV, "_subidor", _Sub(True))
    assert _puente()._espera_de_relevo() == 0


@pytest.mark.parametrize("orden,espera", [(1, 0.4), (2, 0.8), (3, 1.2), (9, 1.2), (0, 0.4), (None, 0.4)])
def test_las_de_relevo_esperan_en_su_orden_y_caben_en_lo_que_escucha_el_pin(monkeypatch, orden, espera):
    monkeypatch.setattr(EV, "_subidor", _Sub(False, orden))
    assert _puente()._espera_de_relevo() == pytest.approx(espera)
    assert espera < 1.5                                   # el Pin escucha 1.5 s por intento (conectar.h)


def test_sin_lista_de_compus_espera_tu_otra_compu(monkeypatch):
    for sub in (None, _Sub(None, registro=False), _Sub(None)):
        monkeypatch.setattr(EV, "_subidor", sub)
        assert _puente(segunda=True)._espera_de_relevo() == pytest.approx(P.ESPERA_RELEVO)
        assert _puente(segunda=False)._espera_de_relevo() == 0


def _preguntar(puerto, espera=2.0):
    c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    c.settimeout(espera)
    t0 = time.time()
    c.sendto(b"ONIX?", ("127.0.0.1", puerto))
    try:
        datos, _ = c.recvfrom(200)
    finally:
        c.close()
    return json.loads(datos), time.time() - t0


def _prender(monkeypatch, sub):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    monkeypatch.setattr(EV, "_subidor", sub)
    monkeypatch.setattr(P, "_de_la_red", lambda ip: True)
    libre = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    libre.bind(("127.0.0.1", 0))
    puerto = libre.getsockname()[1]
    libre.close()
    p = _puente()
    p.cfg, p.puerto = {"nombre": "Ónix"}, 8766
    p.conf = types.MethodType(lambda self: {"puerto_descubrir": puerto}, p)
    threading.Thread(target=p._bucle_descubrir, daemon=True).start()
    time.sleep(0.2)
    return puerto


def test_por_la_red_la_de_relevo_contesta_despues_y_la_que_atiende_ya(monkeypatch):
    puerto = _prender(monkeypatch, _Sub(False, 1))
    r, tardo = _preguntar(puerto)
    assert r["onix"] == 1 and r["puerto"] == 8766 and 0.35 <= tardo < 1.2
    EV._subidor.atiende = True                            # la que atendía se apagó: ahora atiende esta
    r, tardo = _preguntar(puerto)
    assert r["onix"] == 1 and tardo < 0.3
