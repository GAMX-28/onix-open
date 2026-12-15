"""Proyectos decía «Para editar como profesional corre INSTALAR_VIDEO.bat una vez» en un recuadro amarillo (1 dic 2026).

Ahora la app enseña un botón «Instalar» y Ónix corre el instalador solo, en segundo plano y sin ventana.
"""
import io

from nucleo import proyectos as PR


def test_el_aviso_no_habla_de_archivos(monkeypatch):
    monkeypatch.setattr(PR, "_buscar_ffmpeg", lambda: "")
    monkeypatch.setattr(PR, "herramientas_pro", lambda: {})
    monkeypatch.setattr(PR, "_python", lambda: __import__("sys").executable)
    r = PR._revisar_herramientas()
    assert "INSTALAR_VIDEO" not in r["aviso"] and ".bat" not in r["aviso"] and ".command" not in r["aviso"]
    assert r["faltan"] and r["avanzada"] is False
    monkeypatch.setattr(PR, "_buscar_ffmpeg", lambda: "/usr/bin/ffmpeg")
    monkeypatch.setattr(PR, "herramientas_pro", lambda: {"fuentes": True})
    r = PR._revisar_herramientas()
    assert r["aviso"] == "" or "ffmpeg" not in r["faltan"]


def test_instalar_corre_solo_y_sin_esperar_tecla(monkeypatch, tmp_path):
    lanzados = []

    class _Proc:
        def wait(self, timeout=None):
            return 0

    def popen(cmd, **k):
        lanzados.append((cmd, k))
        return _Proc()

    monkeypatch.setattr(PR.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(PR.subprocess, "Popen", popen)
    PR._instalacion.update(estado="", desde=0)
    estado = PR.instalar_herramientas()
    assert estado["estado"] in ("instalando", "listo")
    cmd, k = lanzados[0]
    assert any("INSTALAR_VIDEO" in str(x) for x in cmd)
    assert k["stdin"] is PR.subprocess.DEVNULL                  # el «pause» del .bat no se queda esperando
    for _ in range(50):                                          # el hilo que espera al instalador termina
        if PR._instalacion["estado"] == "listo":
            break
        __import__("time").sleep(0.02)
    assert PR._instalacion["estado"] == "listo"


def test_no_lanza_dos_veces(monkeypatch, tmp_path):
    monkeypatch.setattr(PR.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(PR.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no otra vez")))
    PR._instalacion.update(estado="instalando", desde=0)
    assert PR.instalar_herramientas()["estado"] == "instalando"
    PR._instalacion.update(estado="", desde=0)


def test_la_app_pide_instalar(monkeypatch):
    llamado = []
    monkeypatch.setattr(PR, "instalar_herramientas", lambda: llamado.append(1) or {"estado": "instalando"})
    monkeypatch.setattr(PR, "herramientas", lambda esperar=False: {"faltan": [], "instalando": True})
    r = PR.atender({"accion": "instalar_herramientas"})
    assert llamado and r["ok"] and r["instalando"]
