"""El aviso de una entrega de Canvas dice el día de verdad y no llega en la madrugada.

Antes era «24 horas antes» con el título fijo «Mañana se entrega»: una entrega del 19 a las 11:59 pm avisaba a las
12:05 am del 19 «Mañana se entrega … vence hoy, 11:59 pm»."""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
from nucleo import escuela as ES  # noqa: E402

TZ = datetime.now().astimezone().tzinfo


def _e(vence):
    return {"uid": "x", "titulo": "Concientización sobre mi Proyecto Solidario", "curso": "WA1068", "vence": vence}


def _f(dia, h, m=0):
    return datetime(2026, 11, dia, h, m, tzinfo=TZ)


def test_a_las_12_05_no_avisa_y_el_titulo_dice_hoy():
    e = _e(_f(19, 23, 59))
    ahora = _f(19, 0, 5)
    assert not ES.avisar_ya(e, ahora)                       # en la madrugada espera
    assert ES.avisar_ya(e, _f(19, 8, 0))                    # a las 8 am sí
    assert ES.encabezado_entrega(e, ahora) == "Hoy se entrega"
    assert "hoy" in ES.corto(e["vence"], ahora)


def test_el_dia_antes_desde_las_9():
    e = _e(_f(20, 23, 59))
    assert not ES.avisar_ya(e, _f(19, 0, 5))
    assert not ES.avisar_ya(e, _f(19, 8, 59))
    assert ES.avisar_ya(e, _f(19, 9, 0))
    assert ES.encabezado_entrega(e, _f(19, 9, 0)) == "Mañana se entrega"
    assert not ES.avisar_ya(_e(_f(21, 9, 0)), _f(19, 12, 0))   # pasado mañana todavía no


def test_algo_que_vence_en_la_madrugada_si_avisa():
    e = _e(_f(19, 7, 0))
    assert ES.avisar_ya(e, _f(19, 1, 0))                    # faltan 6 horas: no se espera a las 8
    assert not ES.avisar_ya(e, _f(19, 7, 1))                # ya venció
