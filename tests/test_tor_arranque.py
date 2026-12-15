"""Al arrancar, a la nube por Tor no se le pregunta antes de que Tor abra su puerto.

En los 5 arranques de la Mac del 2 al 8 dic 2026 el log dice «Tor no está prendido en esta compu: no mandé nada» y
«no pude traer lo de la app desde tu nube», y en la misma fracción de segundo «Tor: prendido». Tor se prendía
después del puente del Pin y de la agenda, y su puerto tarda un momento en abrir."""
import re
from pathlib import Path

import pytest

from nucleo import nube_segura as NS
from nucleo import tor_local as TL

RAIZ = Path(__file__).resolve().parent.parent
ONION = "a" * 56 + ".onion"


class _Sock:
    def close(self):
        pass


def _tor_que_abre_al(monkeypatch, intento_bueno):
    llamadas = []

    def conectar(a_donde, timeout):
        llamadas.append(a_donde)
        if len(llamadas) < intento_bueno:
            raise ConnectionRefusedError()
        return _Sock()
    monkeypatch.setattr(NS, "_conectar", conectar)
    monkeypatch.setattr(NS, "_socks5", lambda sock, host, puerto: None)
    monkeypatch.setattr(NS.time, "sleep", lambda s: None)
    monkeypatch.delenv("ONIX_TOR_SOCKS", raising=False)
    return llamadas


def test_si_tor_se_acaba_de_prender_se_le_espera_a_que_abra(monkeypatch):
    llamadas = _tor_que_abre_al(monkeypatch, 4)
    monkeypatch.setattr(NS, "_tor_recien_prendido", lambda: True)
    assert isinstance(NS.por_tor(ONION, 80), _Sock)
    assert len(llamadas) == 4


def test_si_tor_no_esta_prendido_falla_de_inmediato_y_no_sale_por_otro_lado(monkeypatch):
    llamadas = _tor_que_abre_al(monkeypatch, 99)
    monkeypatch.setattr(NS, "_tor_recien_prendido", lambda: False)
    with pytest.raises(NS.TorApagado):
        NS.por_tor(ONION, 80)
    assert len(llamadas) == 1 and llamadas[0][0] == "127.0.0.1"


def test_la_espera_tiene_tope(monkeypatch):
    _tor_que_abre_al(monkeypatch, 10 ** 9)
    monkeypatch.setattr(NS, "_tor_recien_prendido", lambda: True)
    reloj = [0.0]

    def monotonic():
        reloj[0] += 0.5
        return reloj[0]
    monkeypatch.setattr(NS.time, "monotonic", monotonic)
    with pytest.raises(NS.TorApagado):
        NS.por_tor(ONION, 80)
    assert reloj[0] <= NS.ESPERA_TOR_NUEVO + 2


def test_recien_prendido_solo_con_el_proceso_vivo_y_nuevo(monkeypatch):
    class _Vivo:
        def poll(self):
            return None

    class _Muerto:
        def poll(self):
            return 1
    monkeypatch.setattr(TL, "_proceso", None)
    assert TL.recien_prendido() is False
    monkeypatch.setattr(TL, "_proceso", _Vivo())
    monkeypatch.setattr(TL, "_prendido_t", TL.time.monotonic())
    assert TL.recien_prendido() is True
    monkeypatch.setattr(TL, "_prendido_t", TL.time.monotonic() - 60)
    assert TL.recien_prendido() is False
    monkeypatch.setattr(TL, "_proceso", _Muerto())
    monkeypatch.setattr(TL, "_prendido_t", TL.time.monotonic())
    assert TL.recien_prendido() is False


def test_tor_se_prende_antes_que_lo_que_le_habla_a_la_nube():
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    servicios = app[app.index("    def iniciar_servicios(self):"):]
    servicios = servicios[:re.search(r"\n    def ", servicios[10:]).start() + 10]
    assert servicios.count("_TL.arrancar()") == 1
    assert servicios.index("_TL.arrancar()") < servicios.index("PuentePin(self, CFG)")
    assert servicios.index("_TL.arrancar()") < servicios.index("EV.arrancar(")


def test_el_mcp_dice_por_que_no_llego_cuando_va_por_tor():
    import onix_mcp as M
    t = M._por_que_no_llego(NS.TorApagado("Tor no encontró la dirección de tu nube (¿está prendida?)"))
    assert "por Tor" in t and "no encontró la dirección" in t and "Tailscale" not in t
    assert "Tailscale" in M._por_que_no_llego(TimeoutError("timed out"))
