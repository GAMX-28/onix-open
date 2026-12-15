"""El oído se da cuenta solo si el micrófono dejó de mandar audio (y lo vuelve a abrir) o si él mismo se trabó."""
import inspect
import queue
import threading
import time

from nucleo import voz as V


class Oido:
    mic_mudo = V.Oido.mic_mudo
    _vigilar_atasco = V.Oido._vigilar_atasco
    _callback = V.Oido._callback
    run = V.Oido.run

    def __init__(self):
        self.cola, self.grabadora, self.ident, self.estados = queue.Queue(), None, threading.get_ident(), []

    def al_estado(self, *a):
        self.estados.append(a)


def test_sin_audio_diez_segundos_es_microfono_mudo():
    o = Oido()
    o._t_audio = 100.0
    assert not o.mic_mudo(ahora=105.0) and not o.mic_mudo(ahora=110.0)
    assert o.mic_mudo(ahora=110.5)
    o._callback(b"\x00" * 960, 480, None, None)            # llegó un bloque: ya no está mudo
    assert not o.mic_mudo() and o.cola.qsize() == 1


def test_el_oido_abre_otra_vez_el_microfono_en_vez_de_quedarse_sordo(monkeypatch):
    o, vueltas = Oido(), []
    monkeypatch.setattr(V.time, "sleep", lambda s: None)

    def _run():
        vueltas.append(1)
        if len(vueltas) < 3:
            raise V._MicrofonoMudo()
    o._run = _run
    o.run()
    assert len(vueltas) == 3 and o.estados == []           # dos veces mudo, a la tercera sigue; sin cara triste


def test_otro_error_sigue_avisando_y_no_se_cicla():
    o, vueltas = Oido(), []

    def _run():
        vueltas.append(1)
        raise OSError("sin micrófono")
    o._run = _run
    o.run()
    assert len(vueltas) == 1 and o.estados and o.estados[0][0] == "triste"


def test_si_se_juntan_bloques_sin_atender_lo_dice_una_vez_y_tira_lo_viejo(caplog):
    o = Oido()
    for _ in range(50):
        o.cola.put(b"x")
    assert o._vigilar_atasco(limite=20) is True and o.cola.qsize() == 20
    for _ in range(50):
        o.cola.put(b"x")
    o._vigilar_atasco(limite=20)
    assert sum("bloques sin atender" in r.message for r in caplog.records) == 1
    while not o.cola.empty():
        o.cola.get()
    assert o._vigilar_atasco(limite=20) is False and o._atasco_dicho is False


def test_el_ciclo_de_escucha_revisa_el_microfono():
    fuente = inspect.getsource(V.Oido._run)
    assert "if self.mic_mudo():\n                        raise _MicrofonoMudo()" in fuente
    assert "self._t_audio = time.monotonic()\n        with sd.RawInputStream" in fuente
