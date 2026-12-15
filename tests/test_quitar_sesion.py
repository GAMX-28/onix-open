"""La × de las sesiones de Claude Code en la isla: todas menos la que trabaja y la que dejó un shell corriendo."""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _arnes as A  # noqa: E402

A.preparar()
import app as APP  # noqa: E402

RAIZ = Path(APP.__file__).parent


class Falso:
    quitar_sesion = APP.Cerebro.quitar_sesion

    def __init__(self, sesiones):
        self.sesiones, self._candado_sesiones, self.mandadas, self.soltadas = sesiones, threading.Lock(), 0, []

    def _mandar_sesiones(self):
        self.mandadas += 1

    def _soltar_permisos_claude(self, sid):
        self.soltadas.append(sid)


def test_se_quitan_la_pausada_la_terminada_y_la_que_espera():
    ahora = time.time()
    c = Falso({"a": {"estado": "en pausa", "t": ahora - 1300}, "b": {"estado": "terminó", "t": ahora - 5},
               "c": {"estado": "te necesita", "t": ahora - 60}, "d": {"estado": "trabajando", "t": ahora - 13 * 60}})
    for sid in "abcd":                                   # «d» dice trabajando pero lleva 13 min callada: la isla la pinta en pausa
        c.quitar_sesion(sid)
    assert c.sesiones == {} and c.mandadas == 4
    assert "c" in c.soltadas                             # su tarjeta de permiso no se queda colgada
    assert set(c._cerradas) == set("abcd")


def test_no_se_quita_la_que_trabaja_ni_la_que_tiene_un_shell():
    ahora = time.time()
    c = Falso({"a": {"estado": "trabajando", "t": ahora - 30}, "b": {"estado": "en segundo plano", "t": ahora - 3000}})
    c.quitar_sesion("a"); c.quitar_sesion("b"); c.quitar_sesion("no-existe")
    assert set(c.sesiones) == {"a", "b"} and c.mandadas == 0


def test_la_isla_pone_la_x_con_la_misma_regla():
    ui = (RAIZ / "ui" / "index.html").read_text(encoding="utf-8")
    assert 'e !== "trabajando" && e !== "fondo" && x.id' in ui
    assert "const SIN_ACTIVIDAD = 12 * 60;" in ui and APP.SESION_SIN_ACTIVIDAD == 12 * 60
