"""«Quita la alarma de las ocho» y «cancela la alarma de hoy» no quitaban nada (30 nov 2026).

La alarma se guarda con el texto «Alarma de las 8:00 am», y cancelar solo buscaba lo que dijiste dentro del texto:
«ocho» y «hoy» no aparecen ahí. Ahora también se busca por la hora y el día que dijiste.
"""
from datetime import datetime, timedelta

from nucleo import cerebro as CE
from nucleo import mac as MAC
from nucleo import recordatorios as R

HOY = datetime(2026, 11, 30, 7, 51)


def _r(i, cuando, texto, tipo="alarma"):
    return {"id": i, "tipo": tipo, "cuando": cuando.timestamp(), "texto": texto}


def test_momento_dicho():
    assert R.momento_dicho("ocho")[:3] == (8, None, "")
    assert R.momento_dicho("las 9 y media de la noche")[:3] == (9, 30, "pm")
    assert R.momento_dicho("hoy")[3].group("hoy")
    assert R.momento_dicho("mañana a las 7")[0] == 7 and R.momento_dicho("mañana a las 7")[3].group("manana")
    assert R.momento_dicho("tomarte la pastilla") is None
    assert R.momento_dicho("") is None


def test_coincide_por_hora_y_dia():
    ocho = _r("a", HOY.replace(hour=8, minute=0), "Alarma de las 8:00 am")
    nueve_noche = _r("b", HOY.replace(hour=21, minute=0), "Alarma de las 9:00 pm")
    manana = _r("c", (HOY + timedelta(days=1)).replace(hour=8, minute=0), "Alarma de las 8:00 am")
    assert R.coincide_momento(ocho, R.momento_dicho("ocho"), HOY)
    assert R.coincide_momento(nueve_noche, R.momento_dicho("nueve"), HOY)          # sin am/pm: cualquiera de las dos
    assert not R.coincide_momento(nueve_noche, R.momento_dicho("9 de la mañana"), HOY)
    assert R.coincide_momento(ocho, R.momento_dicho("hoy"), HOY)
    assert not R.coincide_momento(manana, R.momento_dicho("hoy"), HOY)
    assert R.coincide_momento(manana, R.momento_dicho("mañana"), HOY)
    assert not R.coincide_momento(ocho, R.momento_dicho("las 8 y media"), HOY)


def _agenda(monkeypatch, tmp_path, lista):
    monkeypatch.setattr(R, "ARCHIVO", tmp_path / "recordatorios.json")
    monkeypatch.setattr(R, "FUERA", tmp_path / "recordatorios_fuera.json")
    a = R.Agenda(lambda *x, **k: None)
    a.lista = list(lista)
    monkeypatch.setattr(a, "_al_dia", lambda: None)
    monkeypatch.setattr(a, "_sincronizar_luego", lambda: None)
    return a


def test_quita_la_alarma_de_las_ocho(monkeypatch, tmp_path):
    ahora = datetime.now()
    ocho = _r("a", (ahora + timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0), "Alarma de las 8:00 am")
    nueve = _r("b", (ahora + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0), "Alarma de las 9:00 am")
    a = _agenda(monkeypatch, tmp_path, [ocho, nueve])
    pedido = R.entender("Quita la alarma de las ocho")
    assert pedido["accion"] == "cancelar"
    assert a.cancelar(pedido["que"], pedido["de"]) == 1
    assert [r["id"] for r in a.lista] == ["b"]


def test_cancela_la_alarma_de_hoy(monkeypatch, tmp_path):
    ahora = datetime.now()
    hoy = _r("a", ahora + timedelta(minutes=5), "Alarma de las X")
    manana = _r("b", ahora + timedelta(days=1, minutes=5), "Alarma de las Y")
    a = _agenda(monkeypatch, tmp_path, [hoy, manana])
    pedido = R.entender("Cancela la alarma de hoy")
    assert a.cancelar(pedido["que"], pedido["de"]) == 1
    assert [r["id"] for r in a.lista] == ["b"]


def test_por_texto_sigue_igual(monkeypatch, tmp_path):
    ahora = datetime.now()
    p = _r("a", ahora + timedelta(hours=2), "tomarte la pastilla")
    otra = _r("b", ahora + timedelta(hours=3), "sacar la basura")
    a = _agenda(monkeypatch, tmp_path, [p, otra])
    assert a.cancelar("alarma", "tomarte la pastilla") == 1
    assert [r["id"] for r in a.lista] == ["b"]


def test_que_temperatura_hay_es_al_instante():
    for frase in ("Qué temperatura hay", "¿Qué temperatura hay?", "cuántos grados hay"):
        acciones, _ = CE.entender_rapido(frase)
        assert acciones and acciones[0]["tipo"] == "clima", frase


def test_mac_no_dormir(monkeypatch):
    llamadas = []

    class _P:
        def poll(self):
            return None

    monkeypatch.setattr(MAC.sys, "platform", "darwin")
    monkeypatch.setattr(MAC, "_despierta", None)
    monkeypatch.setattr(MAC.subprocess, "Popen", lambda cmd, **k: llamadas.append(cmd) or _P())
    assert MAC.no_dormir(laptop=False)
    assert llamadas[-1][:2] == ["caffeinate", "-i"] and llamadas[-1][2] == "-w"
    assert MAC.no_dormir(laptop=False) and len(llamadas) == 1          # no abre otro si ya está
    monkeypatch.setattr(MAC, "_despierta", None)
    assert MAC.no_dormir(laptop=True)
    assert llamadas[-1][1] == "-s"                                      # MacBook: solo conectada a la luz
