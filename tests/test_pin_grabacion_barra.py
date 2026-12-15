"""Una grabación del Pin sale en Grabaciones de la app desde el primer pedazo (antes no se veía nada hasta el final)."""
from nucleo import pin as P
from nucleo import trabajos_cel as TC


def _puente(tmp_path, monkeypatch):
    vistos = []
    monkeypatch.setattr(TC, "reportar", lambda tid, etapa, pct=None, **k: vistos.append((tid, etapa, k)))
    monkeypatch.setattr(TC, "sigo", lambda tid, etapa, pct=None: vistos.append((tid, etapa, {"sigo": True})))
    p = P.PuentePin.__new__(P.PuentePin)
    p.carpeta = tmp_path
    return p, vistos


def test_el_primer_pedazo_abre_su_barra_y_los_demas_la_mantienen(tmp_path, monkeypatch):
    p, vistos = _puente(tmp_path, monkeypatch)
    p.recibir_trozo("1795450000", 0, b"\x00" * 100)
    p.recibir_trozo("1795450000", 1, b"\x00" * 100)
    tid = P.PuentePin._trabajo_de_grab("1795450000")
    assert TC.valido(tid)
    assert vistos[0] == (tid, "subiendo", {"nombre": "Grabación del Pin", "creado": 1795450000, "origen": "pin"})
    assert vistos[1] == (tid, "subiendo", {"sigo": True})
    assert P.PuentePin._trabajo_de_grab("otra") != tid


def test_si_sale_muy_cortita_la_barra_lo_dice(tmp_path, monkeypatch):
    p, vistos = _puente(tmp_path, monkeypatch)

    class Cerebro:
        grabadora = object()
    p.cerebro = Cerebro()
    p.recibir_trozo("abc123", 0, b"\x00" * 1000)
    assert "cortita" in p.terminar_grabacion("abc123", 1)
    assert vistos[-1][1] == "error" and "cortita" in vistos[-1][2]["error"]
