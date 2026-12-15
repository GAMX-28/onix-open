"""Los «saltones» de la isla en la Lenovo de Rodrigo: capas de toda la pantalla (Glance de Lenovo, la tarjeta de
video) que se suben solas, peleas que volvían cada dos minutos y Windows bajándole la velocidad a la isla."""
import types

from nucleo import energia_win as EW
from nucleo import pantalla as PA
from nucleo import vidrio_win as VW

MONITOR = (0, 0, 1920, 1200)
ISLA = (730, 8, 1190, 60)
CAPAS, NO_ACTIVA, HERRAMIENTA, TRANSPARENTE = 0x00080000, 0x08000000, 0x00000080, 0x00000020


def test_la_capa_de_toda_la_pantalla_no_tapa_la_isla():
    # Glance (desenfoca u oscurece la pantalla): en capas, no se activa, cubre todo el monitor
    assert not PA.estorba(True, False, False, MONITOR, CAPAS | NO_ACTIVA, ISLA, MONITOR)
    assert not PA.estorba(True, False, False, MONITOR, CAPAS | HERRAMIENTA, ISLA, MONITOR)
    assert not PA.estorba(True, False, False, MONITOR, TRANSPARENTE, ISLA, MONITOR)


def test_una_ventana_de_verdad_si_tapa():
    # una app normal encima de la isla, aunque sea en capas, si no cubre todo el monitor
    assert PA.estorba(True, False, False, (600, 0, 1300, 700), CAPAS | NO_ACTIVA, ISLA, MONITOR)
    # maximizada pero que sí se activa (un video en el navegador): sí tapa
    assert PA.estorba(True, False, False, MONITOR, CAPAS, ISLA, MONITOR)
    assert PA.estorba(True, False, False, MONITOR, 0, ISLA, MONITOR)


def test_con_quien_pelea_una_vez_ya_no_vuelve_a_pelear(monkeypatch):
    monkeypatch.setattr(PA, "_u32", types.SimpleNamespace(GetForegroundWindow=lambda: None))
    monkeypatch.setattr(PA, "_peleoneras", {})
    monkeypatch.setattr(PA, "_subidas", [])
    monkeypatch.setattr(PA, "_pausa_hasta", 0.0)
    monkeypatch.setattr(PA, "_clase", lambda h: "CapaDeLenovo")
    monkeypatch.setattr(PA, "_programa", lambda h: "Glance.exe")
    subidas = []
    monkeypatch.setattr(PA, "_subir", lambda h, v=None: subidas.append(h) or True)
    tapa = {"w": 99}
    monkeypatch.setattr(PA, "quien_la_tapa", lambda h: tapa["w"] if not PA.peleonera(tapa["w"], "CapaDeLenovo") else None)
    for i in range(40):                                    # cada 1.5 s durante un minuto
        PA.mantener_arriba(5, ahora=1000 + i * 1.5)
    assert len(subidas) == PA.PELEA_VECES                  # 4 veces y ya, no 4 cada dos minutos
    assert PA.peleonera(99, "CapaDeLenovo")
    assert not PA.peleonera(99, "OtraClase")               # si Windows reusa el número para otra ventana, no cuenta


def test_en_encima_de_todo_no_se_rinde_para_siempre(monkeypatch):
    monkeypatch.setattr(PA, "_u32", types.SimpleNamespace(GetForegroundWindow=lambda: None))
    monkeypatch.setattr(PA, "_peleoneras", {})
    monkeypatch.setattr(PA, "_subidas", [])
    monkeypatch.setattr(PA, "_pausa_hasta", 0.0)
    monkeypatch.setattr(PA, "_clase", lambda h: "X")
    monkeypatch.setattr(PA, "_programa", lambda h: "x.exe")
    monkeypatch.setattr(PA, "_subir", lambda h, v=None: True)
    monkeypatch.setattr(PA, "quien_la_tapa", lambda h: 99)
    for i in range(10):
        PA.mantener_arriba(5, ahora=1000 + i * 1.5, maximo=True)
    assert PA._peleoneras == {}


def test_el_vidrio_aparta_a_la_que_se_mete_y_no_vuelve_a_parpadear():
    v = object.__new__(VW.VidrioComp)
    llamadas = []
    u = types.SimpleNamespace(SetWindowPos=lambda *a: llamadas.append(a))
    v.a = {"user32": u, "wt": types.SimpleNamespace(HWND=lambda x: x)}
    v.hwnd = 7
    v._lugar = (0, 0, 460, 860)
    v._clase = lambda w: "Intrusa"
    v._visible = lambda: (0, 0, 460, 60)

    def en_medio(encima):
        return [] if getattr(v, "_apartadas", {}).get(42) == "Intrusa" else [(42, True, (0, 0, 800, 800))]
    v._en_medio = en_medio
    v._justo_abajo = lambda encima: not en_medio(encima)
    v._quien_en_medio = lambda encima: "Intrusa"
    for i in range(80):                                    # dos minutos
        v.colocar(0, 0, 460, 860, encima=5, ahora=1000 + i * 1.5)
    assert len(llamadas) == VW.PELEA_VECES
    assert v._apartadas == {42: "Intrusa"}
    assert getattr(v, "_pausa", 0.0) == 0.0                # no hizo falta pausar: ya no cuenta


def test_banderas_del_navegador_sin_repetir():
    assert EW.banderas_chromium("") == " ".join(EW.BANDERAS)
    ya = "--foo " + EW.BANDERAS[0]
    hecho = EW.banderas_chromium(ya).split()
    assert hecho[0] == "--foo" and hecho.count(EW.BANDERAS[0]) == 1
    assert all(b in hecho for b in EW.BANDERAS)


def test_encuentra_el_navegador_de_la_isla_y_no_otros():
    todos = [(10, 1, "python.exe"), (20, 10, "QtWebEngineProcess.exe"), (21, 20, "QtWebEngineProcess.exe"),
             (30, 1, "QtWebEngineProcess.exe"), (40, 10, "pwsh.exe")]
    assert sorted(EW.descendientes(todos, 10, "qtwebengineprocess.exe")) == [20, 21]


def test_fuera_de_windows_no_hace_nada():
    import sys
    if sys.platform != "win32":
        assert EW.sin_ahorro() is False
        assert EW.hijos() == []
