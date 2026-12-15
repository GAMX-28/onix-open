"""Cancelar con algo más que la hora o el día quitaba de más (auditoría, 1 dic 2026).

Caso: desde 5.85 la hora o el día bastaban para cancelar («quita la alarma de las ocho»), pero también cuando dijiste
algo más: «quita el recordatorio de la junta del lunes» quitaba todo lo del lunes, «pastilla de las 8» también la
alarma de las 8 am, y «la de la una» lo de la 1 am y lo de la 1 pm. Ahora la hora o el día solos bastan solo si no
dijiste nada más; si dijiste más, tienen que coincidir las dos cosas, y sin am/pm se quita la que toca primero.
"""
from datetime import datetime, timedelta

from nucleo import recordatorios as R


def _r(i, cuando, texto, tipo="recordatorio"):
    return {"id": i, "tipo": tipo, "cuando": cuando.timestamp(), "texto": texto}


def _agenda(monkeypatch, tmp_path, lista):
    monkeypatch.setattr(R, "ARCHIVO", tmp_path / "recordatorios.json")
    monkeypatch.setattr(R, "FUERA", tmp_path / "recordatorios_fuera.json")
    a = R.Agenda(lambda *x, **k: None)
    a.lista = list(lista)
    monkeypatch.setattr(a, "_al_dia", lambda: None)
    monkeypatch.setattr(a, "_sincronizar_luego", lambda: None)
    return a


def _dia(dias, hora, minuto=0):
    return (datetime.now() + timedelta(days=dias)).replace(hour=hora, minute=minuto, second=0, microsecond=0)


def _lunes(hora):
    ahora = datetime.now()
    return _dia((0 - ahora.weekday()) % 7 or 7, hora)


def test_la_junta_del_lunes_no_quita_lo_demas_del_lunes(monkeypatch, tmp_path):
    a = _agenda(monkeypatch, tmp_path, [_r("junta", _lunes(9), "junta con el equipo"),
                                        _r("dentista", _lunes(16), "ir al dentista"),
                                        _r("pastilla", _dia(1, 20), "tomar la pastilla")])
    pedido = R.entender("quita el recordatorio de la junta del lunes")
    assert a.cancelar(pedido["que"], pedido["de"]) == 1
    assert [r["id"] for r in a.lista] == ["dentista", "pastilla"]


def test_la_pastilla_de_las_8_no_quita_la_alarma_de_las_8(monkeypatch, tmp_path):
    lista = [_r("pastilla", _dia(1, 20), "tomar la pastilla"), _r("mama", _dia(1, 20), "llamar a mamá"),
             _r("alarma", _dia(2, 8), "Alarma de las 8:00 am", "alarma"), _r("basura", _dia(2, 9), "sacar la basura")]
    a = _agenda(monkeypatch, tmp_path, lista)
    pedido = R.entender("quita el recordatorio de la pastilla de las 8")
    assert a.cancelar(pedido["que"], pedido["de"]) == 1
    assert [r["id"] for r in a.lista] == ["mama", "alarma", "basura"]
    a = _agenda(monkeypatch, tmp_path, lista)
    assert a.cancelar("", "pastilla de las 8") == 1                 # sin tipo (como lo puede mandar el cerebro)
    assert [r["id"] for r in a.lista] == ["mama", "alarma", "basura"]


def test_la_de_la_una_es_la_que_toca_primero(monkeypatch, tmp_path):
    a = _agenda(monkeypatch, tmp_path, [_r("1pm", _dia(2, 13), "Alarma de la 1:00 pm", "alarma"),
                                        _r("1am", _dia(2, 1), "Alarma de la 1:00 am", "alarma"),
                                        _r("9am", _dia(2, 9), "Alarma de las 9:00 am", "alarma")])
    pedido = R.entender("cancela la alarma de la una")
    assert pedido["de"] == "una"
    assert a.cancelar(pedido["que"], pedido["de"]) == 1
    assert [r["id"] for r in a.lista] == ["1pm", "9am"]


def test_con_varias_alarmas_la_de_las_ocho_sigue_funcionando(monkeypatch, tmp_path):
    a = _agenda(monkeypatch, tmp_path, [_r("7am", _dia(1, 7), "Alarma de las 7:00 am", "alarma"),
                                        _r("8am", _dia(1, 8), "Alarma de las 8:00 am", "alarma"),
                                        _r("830", _dia(1, 8, 30), "Alarma de las 8:30 am", "alarma"),
                                        _r("9pm", _dia(1, 21), "Alarma de las 9:00 pm", "alarma"),
                                        _r("pastilla", _dia(1, 20), "tomar la pastilla")])
    pedido = R.entender("Quita la alarma de las ocho")
    assert a.cancelar(pedido["que"], pedido["de"]) == 2              # 8:00 y 8:30: no dijiste los minutos
    assert [r["id"] for r in a.lista] == ["7am", "9pm", "pastilla"]
    assert a.cancelar("alarma", "8 de la noche") == 0                # la pastilla no es alarma


def test_solo_la_hora_o_el_dia_sigue_bastando(monkeypatch, tmp_path):
    a = _agenda(monkeypatch, tmp_path, [_r("junta", _lunes(9), "junta con el equipo"),
                                        _r("dentista", _lunes(16), "ir al dentista"),
                                        _r("otro", _dia(1, 9) if datetime.now().weekday() != 6 else _dia(2, 9), "x")])
    assert a.cancelar("recordatorio", "el lunes a las 9") == 1
    assert [r["id"] for r in a.lista] == ["dentista", "otro"]
    assert a.cancelar("recordatorio", "el lunes") == 1
    assert [r["id"] for r in a.lista] == ["otro"]


def test_lo_que_se_dijo_aparte_de_la_hora():
    assert R.palabras_aparte("junta del lunes") == ["junta"]
    assert R.palabras_aparte("pastilla de las 8") == ["pastilla"]
    assert R.palabras_aparte("la alarma de las ocho") == []
    assert R.palabras_aparte("mañana a las 7") == []
    assert R.palabras_aparte("las 8 de la noche") == []
