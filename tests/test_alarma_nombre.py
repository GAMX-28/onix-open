"""«pon una alarma a las 7am hoy, asegura que me despierte sí o sí, yo creo me voy a dormir tarde»: la alarma no se
llama así. Lo que sobra de la frase solo es su nombre si de veras es un nombre corto; pedir que te despierte sí o
sí la vuelve insistente (suena en todo y no se calla sola a los 2 minutos)."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _arnes as A  # noqa: E402

A.preparar()
from nucleo import recordatorios as R  # noqa: E402

AHORA = datetime(2026, 11, 20, 3, 0)


def _alarma(frase):
    r = R.entender(frase, AHORA)
    assert r and r["accion"] == "crear" and r["tipo"] == "alarma", r
    return r


def test_la_frase_del_reporte():
    r = _alarma("pon una alarma a las 7am hoy, asegura que me despierte si o si, yo creo me voy a dormir tarde")
    assert r["texto"] == "Alarma de las 7:00 am"
    assert r.get("fuerte") is True
    assert datetime.fromtimestamp(r["cuando"]) == datetime(2026, 11, 20, 7, 0)


def test_pedir_que_insista_no_es_el_nombre():
    for frase in ("despiértame a las 6 sí o sí", "pon una alarma a las 6:30 a fuerza",
                  "pon una alarma a las 5 am, no me dejes dormir", "alarma a las 8 que suene bien fuerte",
                  "pon una alarma en 20 minutos sin falta"):
        r = _alarma(frase)
        assert r.get("fuerte") is True, frase
        assert r["texto"].startswith("Alarma"), (frase, r["texto"])


def test_un_comentario_no_es_el_nombre():
    for frase in ("pon una alarma a las 7, yo creo que me voy a dormir tarde", "pon una alarma a las 7 porque mañana tengo examen",
                  "pon una alarma a las 9 porfa"):
        r = _alarma(frase)
        assert r["texto"].startswith("Alarma"), (frase, r["texto"])
        assert not r.get("fuerte"), frase


def test_un_nombre_de_verdad_se_queda():
    assert _alarma("pon una alarma a las 7 para el gym")["texto"] == "el gym"
    assert _alarma("pon una alarma mañana a las 6 para ir al aeropuerto")["texto"] == "ir al aeropuerto"
    r = _alarma("pon una alarma a las 7 para el examen de Redes, sí o sí")
    assert r["texto"] == "el examen de Redes" and r.get("fuerte") is True
    assert _alarma("pon una alarma a las 7 para la clase de IoT")["texto"] == "la clase de IoT"
    assert _alarma("alarma a las 10 llamada pastillas")["texto"] == "pastillas"
    assert not _alarma("pon una alarma a las 7")["texto"].startswith("pon")


def test_la_insistente_suena_en_todo_y_no_se_calla_a_los_dos_minutos():
    fuente = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
    assert 'donde = {"pin", "cel", "pc"}        # pediste que te despierte sí o sí' in fuente
    assert "limite = 900 if fuerte else 120" in fuente
    assert 'extra={"fuerte": True} if fuerte else None' in fuente


def test_dos_alarmas_a_la_misma_hora_son_una_sola():
    import threading
    import time

    class Agenda:
        crear = R.Agenda.crear if hasattr(R, "Agenda") else None

        def __init__(self):
            self.lista, self.candado = [], threading.Lock()

        def _al_dia(self): pass
        def _guardar(self): return True
        def _avisar_cambio(self): pass
        def _sincronizar_luego(self): pass

    clase = next(v for v in vars(R).values() if isinstance(v, type) and "crear" in vars(v) and "cancelar" in vars(v))
    Agenda.crear = clase.crear
    a, t = Agenda(), time.time() + 3600
    uno = a.crear("alarma", t, "Despertar")
    dos = a.crear("alarma", t + 5, "Despertar", destino="cel", extra={"fuerte": True})   # «en la PC y en tu cel»
    assert len(a.lista) == 1 and dos["id"] == uno["id"]
    assert a.lista[0].get("fuerte") is True and a.lista[0].get("destino") == "cel"
    a.crear("alarma", t + 1800, "Otra")                       # otra hora: sí es otra
    a.crear("recordatorio", t, "Comprar pan")                 # un recordatorio a esa hora no se junta con la alarma
    a.crear("recordatorio", t, "Cancelar Amazon Prime")
    assert len(a.lista) == 4
