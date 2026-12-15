"""Pendientes: lo que encontró la revisión independiente antes de la expo (30 nov 2026)."""
import os
import sys
import types
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402

from nucleo import cerebro as C  # noqa: E402


def _cerebro(ls):
    c = app.Cerebro.__new__(app.Cerebro)
    c._lista_pendientes = lambda: (ls, [])
    c.agenda = None
    return c


def test_partir_pendiente_solo_si_al_final_va_el_cuando():
    assert app.partir_pendiente("Ejercicios 1, 2 y 3, mañana a las 11:59 pm") == ["Ejercicios 1, 2 y 3", "mañana a las 11:59 pm"]
    assert app.partir_pendiente("Comprar pan, leche") == ["Comprar pan, leche", ""]
    assert app.partir_pendiente("Llamar a mi mamá, hoy a las 6:00 pm") == ["Llamar a mi mamá", "hoy a las 6:00 pm"]
    assert app.partir_pendiente("Examen, el martes 1 a la 1:00 pm") == ["Examen", "el martes 1 a la 1:00 pm"]


def test_pendientes_de_hoy():
    ahora = datetime.now()
    ls = [{"que": "Llamar a mi mamá, hoy a las 11:59 pm", "cuando": ahora.replace(hour=23, minute=59)},
          {"que": "Reporte 4, mañana a las 11:59 pm", "cuando": ahora + timedelta(days=1)}]
    t = app.Cerebro.texto_pendientes_todos(_cerebro(ls), hoy=True)
    assert t.startswith("Para hoy tienes un pendiente: Llamar a mi mamá") and "Reporte" not in t
    t = app.Cerebro.texto_pendientes_todos(_cerebro(ls[1:]), hoy=True)
    assert t.startswith("Hoy no tienes nada pendiente. Lo siguiente: Reporte 4")


def test_el_cerebro_rapido_entiende_hoy():
    acc, _ = C.entender_rapido("¿qué pendientes tengo hoy?")
    assert acc == [{"tipo": "pendientes", "hoy": True}]
    acc, _ = C.entender_rapido("¿qué tengo pendiente?")
    assert acc == [{"tipo": "pendientes"}]


def test_la_caratula_de_pendientes_es_la_misma_lista():
    ls = [{"que": "Reporte 4 de Química, mañana a las 11:59 pm", "cuando": datetime.now() + timedelta(days=1)}]
    c = _cerebro(ls)
    c.agenda = types.SimpleNamespace(pendientes=lambda: [{"tipo": "alarma", "texto": "tomarte la pastilla", "cuando": 0}])
    tipo, datos, resumen = app.Cerebro._tarjeta_pin(c, "pendientes")[:3]
    assert datos["items"] == [["Reporte 4 de Química", "mañana a las 11:59 pm"]]
    assert "pastilla" not in resumen


def test_pon_algo_que_no_es_musica_va_a_youtube():
    for frase in ("pon la película de Shrek", "pon la serie de Friends", "pon el partido del América",
                  "pon las noticias", "pon Netflix"):
        acc, _ = C.entender_rapido(frase)
        assert not acc or acc[0]["tipo"] != "reproducir", frase
    acc, _ = C.entender_rapido("pon Blinding Lights")
    assert acc[0]["tipo"] == "reproducir"


def test_pon_la_siguiente_cambia_de_cancion():
    for frase in ("pon la siguiente", "pon otra", "pon otra canción", "pon la que sigue"):
        acc, _ = C.entender_rapido(frase)
        assert acc == [{"tipo": "medios", "accion": "siguiente", "destino": ""}], frase
