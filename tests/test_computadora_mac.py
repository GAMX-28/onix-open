"""Usar la compu en la Mac: teclas directas con CoreGraphics (ctrl es Control), clics con teclas, scroll de lado y
botón abajo/arriba. Corren en cualquier sistema: los eventos de macOS se cambian por una lista."""
import pytest

from nucleo import computadora as CU
from nucleo import control_pc as CP


@pytest.mark.parametrize("texto, esperado", [
    ("Return", ([], "enter")), ("ctrl+s", (["ctrl"], "s")), ("cmd+shift+T", (["cmd", "shift"], "t")),
    ("super+space", (["cmd"], "space")), ("Page_Down", ([], "pagedown")), ("BackSpace", ([], "backspace")),
    ("Delete", ([], "delete")), ("F5", ([], "f5")), ("KP_Enter", ([], "kp_enter")), ("A", ([], "a")),
    ("cmd++", (["cmd"], "+")), ("cmd+plus", (["cmd"], "+")), ("cmd+minus", (["cmd"], "-")),
    ("cmd+comma", (["cmd"], ",")), ("option+Left", (["alt"], "left")), ("shift", (["shift"], "")),
    ("ctrl + c", (["ctrl"], "c")), ("Escape", ([], "esc")),
])
def test_partes_de_la_tecla(texto, esperado):
    assert CP.partes_tecla(texto) == esperado


def test_tecla_que_no_existe():
    assert CP.partes_tecla("hyper+x")[0] is None
    assert CP.partes_tecla("cmd+nosequees")[0] is None


@pytest.fixture
def mac(monkeypatch):
    eventos = []
    monkeypatch.setattr(CP, "ES_MAC", True)
    monkeypatch.setattr(CP, "permiso_mouse_mac", lambda: True)
    monkeypatch.setattr(CP, "_mac_tecla_evento", lambda c, abajo, b=0: eventos.append((c, abajo, b)), raising=False)
    monkeypatch.setattr(CP.time, "sleep", lambda s: None)
    return eventos


def test_ctrl_es_control_no_cmd(mac):
    assert CP.teclas_mac("ctrl+tab") == ""
    assert mac == [(59, True, 0x40000), (48, True, 0x40000), (48, False, 0x40000), (59, False, 0)]


def test_cmd_s_aprieta_y_suelta_en_orden(mac):
    CP.teclas_mac("cmd+shift+s")
    assert [e[:2] for e in mac] == [(55, True), (56, True), (1, True), (1, False), (56, False), (55, False)]
    assert mac[2][2] == 0x100000 | 0x20000


def test_las_flechas_llevan_fn_como_un_teclado_de_verdad(mac):
    CP.teclas_mac("Down", veces=3)
    abajo = [e for e in mac if e[1]]
    assert len(abajo) == 3 and all(e == (125, True, 0x200000 | 0x800000) for e in abajo)


def test_la_puntuacion_va_por_system_events(mac, monkeypatch):
    hechas = []
    monkeypatch.setattr(CP, "_mac_puntuacion", lambda c, mods: (hechas.append((c, mods)), True)[1])
    assert CP.teclas_mac("cmd++") == "" and CP.teclas_mac("cmd+minus") == ""
    assert hechas == [("+", ["cmd"]), ("-", ["cmd"])] and mac == []


def test_puntuacion_sin_permiso_lo_dice(mac, monkeypatch):
    monkeypatch.setattr(CP, "_mac_puntuacion", lambda c, mods: False)
    assert "Automatización" in CP.teclas_mac("cmd+,")


def test_sin_accesibilidad_no_teclea(mac, monkeypatch):
    monkeypatch.setattr(CP, "permiso_mouse_mac", lambda: False)
    assert CP.teclas_mac("cmd+s") == CP.PERMISO_MOUSE_MAC and mac == []


def test_mantener_shift_solo(mac):
    CP.teclas_mac("shift", mantener=1)
    assert mac == [(56, True, 0x20000), (56, False, 0)]


@pytest.fixture
def accion_mac(monkeypatch):
    hechas = []
    monkeypatch.setattr(CU, "ES_MAC", True)
    monkeypatch.setattr(CU.time, "sleep", lambda s: None)
    monkeypatch.setattr(CP, "bloqueada", lambda: False)
    monkeypatch.setattr(CP, "de_imagen_a_pantalla", lambda x, y: (x * 2, y * 2))
    monkeypatch.setattr(CP, "_clic", lambda *a: hechas.append(("clic",) + a))
    monkeypatch.setattr(CP, "teclas_mac", lambda t, v=1, m=0.0: (hechas.append(("teclas", t, v, m)), "")[1])
    monkeypatch.setattr(CP, "rueda_lado_mac", lambda c: hechas.append(("lado", c)))
    monkeypatch.setattr(CP, "boton_mac", lambda abajo: hechas.append(("boton", abajo)))
    import nucleo.pantalla as PA
    monkeypatch.setattr(PA, "volver_a_tu_ventana", lambda: hechas.append(("volver",)) or True)
    return hechas


def test_key_en_mac_va_directo(accion_mac):
    r = CU.hacer_accion("key", {"text": "ctrl+tab", "repeat": 2})
    assert r[0]["text"] == "OK" and accion_mac == [("volver",), ("teclas", "ctrl+tab", 2, 0.0)]


def test_hold_key_en_mac(accion_mac):
    CU.hacer_accion("hold_key", {"text": "shift", "duration": 2})
    assert accion_mac[-1] == ("teclas", "shift", 1, 2.0)


def test_shift_clic_en_mac(accion_mac):
    assert CU.hacer_accion("left_click", {"coordinate": [10, 20], "text": "shift"})[0]["text"] == "OK"
    assert accion_mac == [("clic", 20, 40, "izq", 1, ["shift"])]


def test_clic_medio_en_mac(accion_mac):
    CU.hacer_accion("middle_click", {"coordinate": [1, 1]})
    assert accion_mac == [("clic", 2, 2, "medio", 1, [])]


def test_clic_con_letra_no(accion_mac):
    r = CU.hacer_accion("left_click", {"coordinate": [1, 1], "text": "a"})
    assert "modificadores" in r[0]["text"] and accion_mac == []


def test_scroll_de_lado_en_mac(accion_mac):
    CU.hacer_accion("scroll", {"scroll_direction": "left", "scroll_amount": 4})
    assert accion_mac == [("lado", -4)]


def test_boton_abajo_y_arriba_en_mac(accion_mac):
    CU.hacer_accion("left_mouse_down", {})
    CU.hacer_accion("left_mouse_up", {})
    assert accion_mac == [("boton", True), ("boton", False)]


def test_en_windows_sigue_igual(accion_mac, monkeypatch):
    monkeypatch.setattr(CU, "ES_MAC", False)
    r = CU.hacer_accion("left_click", {"coordinate": [1, 1], "text": "shift"})
    assert "no está disponible" in r[0]["text"]
    r = CU.hacer_accion("scroll", {"scroll_direction": "right"})
    assert "no está disponible" in r[0]["text"]


# ---------------------------------------------------------------- la pantalla donde trabajas y regresar a tu ventana
from PIL import Image  # noqa: E402

from nucleo import mac as MAC  # noqa: E402
from nucleo import pantalla as PA  # noqa: E402

PRINCIPAL, HUAWEI = (0, 0, 1512, 982), (1512, -200, 4952, 1240)


def _w(pid, x, y, an, al, capa=0, alfa=1, app="App"):
    return {"kCGWindowOwnerPID": pid, "kCGWindowLayer": capa, "kCGWindowAlpha": alfa, "kCGWindowOwnerName": app,
            "kCGWindowBounds": {"X": x, "Y": y, "Width": an, "Height": al}}


def test_la_ventana_de_trabajo_no_es_la_isla_ni_el_menu():
    lista = [_w(99, 600, 0, 300, 40, capa=25, app="Ónix"),          # la isla
             _w(1, 0, 0, 1512, 24, capa=24, app="Window Server"),  # barra de menús
             _w(99, 100, 100, 600, 400, app="Ónix"),               # Ajustes de Ónix
             _w(5, 10, 10, 40, 40),                                  # ventanita
             _w(7, 1600, 50, 2000, 1100, app="KiCad"),
             _w(8, 0, 0, 1512, 982, app="Finder")]
    v = MAC.primera_ventana_tuya(lista, 99)
    assert v == {"pid": 7, "app": "KiCad", "caja": (1600.0, 50.0, 2000.0, 1100.0)}


def test_monitor_de_la_ventana():
    assert PA.monitor_de_caja((1600, 50, 2000, 1100), [PRINCIPAL, HUAWEI]) == HUAWEI
    assert PA.monitor_de_caja((100, 100, 500, 400), [PRINCIPAL, HUAWEI]) == PRINCIPAL
    assert PA.monitor_de_caja((1300, 990, 400, 300), [PRINCIPAL, HUAWEI]) == HUAWEI   # el centro no cae en ninguno
    assert PA.monitor_de_caja((9000, 9000, 10, 10), [PRINCIPAL, HUAWEI]) == PRINCIPAL


def test_no_pisa_el_monitor_de_de_windows():
    import inspect
    assert list(inspect.signature(PA.monitor_de).parameters) == ["hwnd"]


def test_captura_de_la_pantalla_donde_trabajas(monkeypatch):
    monkeypatch.setattr(CP, "monitores", lambda: [PRINCIPAL, HUAWEI])
    monkeypatch.setattr(MAC, "ventana_de_trabajo", lambda: {"pid": 7, "app": "KiCad", "caja": (1600, 50, 2000, 1100)})
    pedidas = []
    monkeypatch.setattr(CP, "_foto_mac", lambda rect, ancho=None: (pedidas.append((rect, ancho)),
                                                                   Image.new("RGB", (6880, 2880)))[1])
    b64, w, h = PA._captura_mac()
    assert pedidas == [(HUAWEI, PA.LADO_MAX)] and (w, h) == (1568, 656) and b64
    assert PA.ULTIMA["rect"] == HUAWEI
    PA.ULTIMA.update(w=1568, h=656)
    x, y = CP.de_imagen_a_pantalla(784, 328)          # el centro de la foto cae en el centro del Huawei (en puntos)
    assert (round(x), round(y)) == (3232, 520)


def test_sin_ventana_usa_la_del_mouse(monkeypatch):
    monkeypatch.setattr(CP, "monitores", lambda: [PRINCIPAL, HUAWEI])
    monkeypatch.setattr(MAC, "ventana_de_trabajo", lambda: None)
    monkeypatch.setattr(CP, "_cursor", lambda: (2000.0, 300.0))
    assert PA.rect_de_trabajo_mac() == HUAWEI


def test_si_falla_usa_la_principal(monkeypatch):
    monkeypatch.setattr(CP, "monitores", lambda: [PRINCIPAL])
    monkeypatch.setattr(CP, "_foto_mac", lambda *a, **k: (_ for _ in ()).throw(OSError("screencapture")))
    monkeypatch.setattr(MAC, "captura", lambda todas=False: Image.new("RGB", (3024, 1964)))
    _, w, h = PA._captura_mac()
    assert (w, h) == (1568, 1018) and PA.ULTIMA["rect"] == PRINCIPAL


def test_regresa_a_tu_app_si_onix_quedo_al_frente(monkeypatch):
    monkeypatch.setattr(PA.sys, "platform", "darwin")
    activadas = []
    monkeypatch.setattr(MAC, "onix_al_frente", lambda: True)
    monkeypatch.setattr(MAC, "ventana_de_trabajo", lambda: {"pid": 7, "app": "KiCad", "caja": (0, 0, 900, 700)})
    monkeypatch.setattr(MAC, "activar_app", lambda pid: (activadas.append(pid), True)[1])
    assert PA.volver_a_tu_ventana() is True and activadas == [7]
    monkeypatch.setattr(MAC, "onix_al_frente", lambda: False)
    assert PA.volver_a_tu_ventana() is True and activadas == [7]     # ya estabas en tu app: no mueve nada


def test_escribir_en_la_mac_regresa_tu_portapapeles(monkeypatch):
    from nucleo import acciones as A
    monkeypatch.setattr(PA.sys, "platform", "darwin")
    monkeypatch.setattr(PA, "volver_a_tu_ventana", lambda: True)
    monkeypatch.setattr(PA.time, "sleep", lambda s: None)
    monkeypatch.setattr(A, "_texto_portapapeles", lambda: "lo que tenías")
    copiados, teclas = [], []
    monkeypatch.setattr(A, "copiar", lambda t: (copiados.append(t), "Copiado al portapapeles")[1])
    monkeypatch.setattr(CP, "teclas_mac", lambda t, *a: (teclas.append(t), "")[1])
    PA.pegar_texto("NE555 astable")
    assert copiados == ["NE555 astable", "lo que tenías"] and teclas == ["cmd+v"]
