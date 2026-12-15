"""El vidrio de la isla: Liquid Glass en la Mac, Acrylic en Windows y un velo delgado en la página (4.92)."""
import re
from pathlib import Path

from nucleo import vidrio_win as VW

RAIZ = Path(__file__).resolve().parent.parent
APP = (RAIZ / "app.py").read_text(encoding="utf-8")
UI = (RAIZ / "ui" / "index.html").read_text(encoding="utf-8")


def test_fuera_de_windows_no_hay_vidrio_ni_truena():
    assert VW.disponible() is False


def test_tinte_deja_leer_la_letra_clara():
    a, r, g, b = VW.TINTE
    assert max(r, g, b) < 40 and 0x40 <= a <= 0x60          # como la Mac: ni lavado (18 %) ni sólido
    assert VW.tinte(None) == VW.TINTE and VW.tinte(100)[0] == 153 and VW.tinte("x") == VW.TINTE


def test_windows_usa_el_motor_de_composicion_con_curva_suave():
    fuente = (RAIZ / "nucleo" / "vidrio_win.py").read_text(encoding="utf-8")
    for pieza in ("create_host_backdrop_brush", "create_rounded_rectangle_geometry",
                  "create_geometric_clip_with_geometry", "corner_radius", "0x00200000", "DWMWA_USE_HOSTBACKDROPBRUSH"):
        assert pieza in fuente
    assert "probar_aparte" in APP           # se prueba en otro proceso antes de ponerlo en Ónix
    req = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    assert "winrt-Windows.UI.Composition>=3" in req and "winrt-Windows.UI.Composition.Desktop>=3" in req


def test_mac_usa_liquid_glass_con_respaldo():
    assert 'objc.lookUpClass("NSGlassEffectView")' in APP
    assert "setCornerRadius_" in APP and "NSVisualEffectView" in APP     # el de antes sigue para macOS viejos
    assert 'CFG.get("vidrio_mac", "normal")' in APP


def test_windows_tambien_pone_vidrio():
    assert "class VidrioWin" in APP
    assert 'sys.platform in ("darwin", "win32") and CFG.get("vidrio_nativo", True)' in APP
    assert "VidrioMac(self) if sys.platform == \"darwin\" else VidrioWin(self)" in APP


def test_velo_abierto_delgado_y_sin_el_negro_de_antes():
    assert "rgba(18, 17, 22, .68)" not in UI and "rgba(16, 15, 20, .34)" not in UI
    regla = re.search(r"body\.fondoVidrio\.vidrio\.abierta:not\(\.claro\) \{(.*?)\}", UI, re.S).group(1)
    alfas = [float(x) for x in re.findall(r"rgba\(\s*\d+,\s*\d+,\s*\d+,\s*(\.\d+|\d\.?\d*)\)", regla.split("--borde")[0])]
    assert alfas and max(alfas) <= 0.35                # el tope que usa Apple para oscurecer
    assert 'document.body.dataset.vidrio = m.vidrio_tipo' in UI


def test_punto_de_version_no_usa_el_degradado():
    assert "0 0 0 2px var(--fondo-isla)" not in UI       # un degradado ahí invalida la sombra



def test_windows_sin_capas_ni_esquinas_de_8():
    assert "dataset.listo" not in UI and "#isla { border-radius: 8px" not in UI
    assert "transparent 22.5px" not in UI and "rgba(28, 33, 31" not in UI


def test_sin_tirones_por_trabajo_repetido():
    fuente = (RAIZ / "nucleo" / "vidrio_win.py").read_text(encoding="utf-8")
    assert 'getattr(self, "_recorte", None)' in fuente and 'getattr(self, "_lugar", None)' in fuente
    assert "sys.setswitchinterval(0.002)" in APP
    assert "lejos and ahora - getattr(self, \"_t_cursor\", 0.0) < 0.066" in APP


def test_sin_parpadeo_por_reacomodar():
    pa = (RAIZ / "nucleo" / "pantalla.py").read_text(encoding="utf-8")
    assert "tapa = quien_la_tapa(hwnd)" in pa and "if not tapa:" in pa
    fuente = (RAIZ / "nucleo" / "vidrio_win.py").read_text(encoding="utf-8")
    assert "self._justo_abajo(encima)" in fuente


def test_uso_apagado_sin_burbuja_ni_isla_partida():
    assert "body.sinUso #secUso, body.sinUso #burbuja { display: none !important; }" in UI
    assert '!b.contains("sinUso")' in UI and 'const justa = divide || b_.contains("sinUso");' in UI


def test_solo_cuenta_lo_que_de_verdad_tapa_la_isla():
    """En la PC de Rodrigo parpadeaba «de la nada»: cualquier ventana siempre-arriba, aunque estuviera en otra parte
    de la pantalla o fuera una capa invisible, hacía que la isla se volviera a subir (y eso mueve el vidrio)."""
    from nucleo import pantalla as PA
    isla = (800, 0, 1120, 60)
    encima = (700, 0, 1300, 400)
    assert PA.estorba(True, False, False, encima, 0, isla)                       # una ventana normal encima: sí
    assert not PA.estorba(False, False, False, encima, 0, isla)                  # no se ve
    assert not PA.estorba(True, True, False, encima, 0, isla)                    # es de Ónix (su vidrio, un menú)
    assert not PA.estorba(True, False, True, encima, 0, isla)                    # Windows la tiene oculta
    assert not PA.estorba(True, False, False, (0, 1000, 1920, 1080), 0, isla)    # la barra de tareas: no la toca
    assert not PA.estorba(True, False, False, (1500, 800, 1900, 1000), 0, isla)  # un aviso en la esquina
    assert not PA.estorba(True, False, False, (0, 0, 1920, 1080), 0x00080020, isla)   # capa que deja pasar los clics
    assert not PA.estorba(True, False, False, (900, 10, 900, 10), 0, isla)       # sin tamaño


def test_si_otra_ventana_pelea_el_lugar_onix_deja_de_subirse():
    from nucleo import pantalla as PA
    subidas = []
    for t in (0, 2, 4):
        assert not PA.en_pelea(subidas, t)
        subidas.append(t)
    assert not PA.en_pelea(subidas, 5)
    subidas.append(5)
    assert PA.en_pelea(subidas, 6)                           # cuatro subidas en 6 segundos: alguien se le encima sola
    assert not PA.en_pelea(subidas, 60) and subidas == []    # ya pasó: las viejas no cuentan
    pa = (RAIZ / "nucleo" / "pantalla.py").read_text(encoding="utf-8")
    assert "BeginDeferWindowPos" in pa and "_pausa_hasta = ahora + PAUSA_MAXIMO" in pa and "_peleoneras[int(tapa)]" in pa
    assert "PA.mantener_arriba(int(self.winId()), vidrio," in APP
    assert PA.mantener_arriba(0) is False                    # fuera de Windows no truena


def test_la_respuesta_se_quita_con_una_x():
    assert 'id="quitarResp"' in UI and 'aria-label="Quitar la respuesta"' in UI
    assert '$("secResp").classList.add("quitada")' in UI and "#secResp.quitada { display: none; }" in UI
    assert '$("secResp").classList.remove("quitada");' in UI          # la siguiente respuesta vuelve a salir


def test_en_la_mac_la_isla_va_encima_de_todo():
    """Había apps que se quedaban encima de la isla en la Mac (Qt solo le pone el nivel de «flotante»)."""
    from nucleo import mac as A
    caja = (900, 0, 320, 60)
    otra = {"kCGWindowOwnerPID": 50, "kCGWindowAlpha": 1.0, "kCGWindowLayer": 3, "kCGWindowOwnerName": "Notas flotantes",
            "kCGWindowBounds": {"X": 800, "Y": 0, "Width": 500, "Height": 400}}
    assert A.estorba_mac(otra, 10, caja)
    assert not A.estorba_mac({**otra, "kCGWindowOwnerPID": 10}, 10, caja)              # es de Ónix (su vidrio)
    assert not A.estorba_mac({**otra, "kCGWindowAlpha": 0.0}, 10, caja)                # invisible
    assert not A.estorba_mac({**otra, "kCGWindowBounds": {"X": 0, "Y": 700, "Width": 400, "Height": 300}}, 10, caja)
    assert "kCGScreenSaverWindowLevelKey)) + 1" in APP and "ns.orderFrontRegardless()" in APP      # el máximo
    assert "(1 << 0) | (1 << 4) | (1 << 6) | (1 << 8)" in APP                          # todos los escritorios y pantalla completa
    assert 'mandar({ tipo: "escribiendo" })' in UI and "pedir_frente.connect(lambda: self._arriba_mac(al_escribir=True))" in APP


def test_encima_de_todo_tambien_sobre_pantalla_completa(monkeypatch):
    """Ajustes › La isla › Encima › De todo: no se hace a un lado con videos o juegos y casi no se rinde al pelear."""
    from nucleo import pantalla as PA
    subidas = []

    class U:
        def GetForegroundWindow(self):
            return 99
    monkeypatch.setattr(PA, "_u32", U())
    monkeypatch.setattr(PA, "pantalla_completa", lambda h: True)
    monkeypatch.setattr(PA, "quien_la_tapa", lambda h: 99)
    monkeypatch.setattr(PA, "_anotar_tapa", lambda *a: None)
    monkeypatch.setattr(PA, "_subir", lambda h, v=None: subidas.append(h) or True)
    monkeypatch.setattr(PA, "_pausa_hasta", 0.0)
    PA._subidas.clear()
    assert PA.mantener_arriba(5, ahora=1000) is False and not subidas          # normal: respeta el video
    assert PA.mantener_arriba(5, ahora=1001, maximo=True) is True and subidas  # de todo: se sube encima
    for t in (1002, 1003, 1004):
        PA.mantener_arriba(5, ahora=t, maximo=True)
    assert PA.mantener_arriba(5, ahora=1005, maximo=True) is False            # pelea: descansa...
    assert PA._pausa_hasta - 1005 <= PA.PAUSA_MAXIMO                          # ...pero solo unos segundos
    assert 'CFG.get("isla_nivel", "alto") == "maximo"' in APP and "kCGAssistiveTechHighWindowLevelKey" in APP
