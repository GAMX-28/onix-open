"""Instalar las herramientas de video: un solo instalador, el registro se cierra y «falló» no se queda pegado
(auditoría, 1 dic 2026).

Caso: dos toques a «Instalar» casi juntos lanzaban dos instaladores (se revisaba y se marcaba «instalando» sin
candado); si el instalador no arrancaba, el archivo del registro se quedaba abierto; y «No se pudieron instalar las
herramientas» seguía en la app hasta reiniciar Ónix aunque ya estuvieran instaladas.
"""
import threading
import time

from nucleo import proyectos as PR


class _Proc:
    def __init__(self, termina=None):
        self.termina = termina

    def wait(self, timeout=None):
        if self.termina:
            self.termina.wait(5)                   # el instalador tarda minutos: sigue «instalando» mientras
        return 0


def test_dos_toques_lanzan_un_solo_instalador(monkeypatch, tmp_path):
    monkeypatch.setattr(PR.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(PR, "_instalacion", {"estado": "", "desde": 0.0})
    lanzados, adentro, soltar, segundo = [], threading.Event(), threading.Event(), threading.Event()
    termina = threading.Event()

    def popen(cmd, **k):
        lanzados.append(cmd)
        if len(lanzados) == 1:
            adentro.set()                          # el primero va arrancando el instalador
            soltar.wait(5)
        else:
            segundo.set()
        return _Proc(termina)
    monkeypatch.setattr(PR.subprocess, "Popen", popen)
    a = threading.Thread(target=PR.instalar_herramientas)
    a.start()
    assert adentro.wait(5)
    b = threading.Thread(target=PR.instalar_herramientas)    # el segundo toque, mientras el primero arranca
    b.start()
    lanzo_otro = segundo.wait(0.5)                 # sin candado, el segundo llega a Popen luego luego
    soltar.set()
    a.join(5)
    b.join(5)
    termina.set()
    assert not lanzo_otro and len(lanzados) == 1


def test_si_no_arranca_el_registro_se_cierra(monkeypatch, tmp_path):
    monkeypatch.setattr(PR.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(PR, "_instalacion", {"estado": "", "desde": 0.0})
    abiertos = []
    abrir = open

    def open_vigilado(*a, **k):
        f = abrir(*a, **k)
        abiertos.append(f)
        return f
    monkeypatch.setattr(PR, "open", open_vigilado, raising=False)
    monkeypatch.setattr(PR.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("no hay bash")))
    assert PR.instalar_herramientas()["estado"] == "fallo"
    assert abiertos and all(f.closed for f in abiertos)


def test_fallo_se_quita_cuando_ya_estan(monkeypatch):
    ahora = time.time()
    todo = {"ffmpeg": True, "whisper": True, "faltan": [], "aviso": "", "pro": {"fuentes": True}, "avanzada": True}
    monkeypatch.setattr(PR, "_instalacion", {"estado": "fallo", "desde": ahora - 60})
    monkeypatch.setattr(PR, "_herr_cache", [ahora - 120, todo])          # revisión de ANTES del fallo: no cuenta
    assert PR.herramientas()["instalacion"] == "fallo"
    monkeypatch.setattr(PR, "_herr_cache", [ahora, {**todo, "faltan": ["ffmpeg"], "ffmpeg": False}])
    assert PR.herramientas()["instalacion"] == "fallo"                  # todavía falta algo
    monkeypatch.setattr(PR, "_herr_cache", [ahora, {**todo, "pro": {}, "avanzada": False}])
    assert PR.herramientas()["instalacion"] == "fallo"                  # lo avanzado no quedó: sigue «Reintentar»
    monkeypatch.setattr(PR, "_herr_cache", [ahora, todo])
    assert PR.herramientas()["instalacion"] == ""                       # ya están: se quita
