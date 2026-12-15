"""5.75: Liquid Glass completo en la Mac (sin borde, brillo ni velo nuestros). 5.76: Windows se queda como estaba."""
import re
from pathlib import Path

UI = (Path(__file__).resolve().parent.parent / "ui" / "index.html").read_text(encoding="utf-8")
APP = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")


def _regla(selector):
    m = re.search(re.escape(selector) + r"[^{]*\{(.*?)\}", UI, re.S)
    assert m, selector
    return m.group(1)


def test_mac_sin_borde_ni_velo():
    r = _regla('body.fondoVidrio.vidrio[data-vidrio="liquido"]:not(.claro),')
    assert "--fondo-isla: transparent" in r and "--borde-isla: transparent" in r and "0 0 0 0 transparent" in r


def test_el_estado_tine_en_la_mac():
    assert "color-mix(in oklch, var(--ok) 16%, transparent)" in UI
    assert "color-mix(in oklch, var(--aviso) 18%, transparent)" in UI


def test_windows_como_estaba():
    assert 'data-vidrio="win"]:not(.claro),\n' not in UI and "-14px rgba(255, 255, 255" not in UI
    assert "tinte_adaptivo" not in APP and "self._reloj" not in APP


def test_reducir_transparencia_y_al_cerrar_siguen_ganando():
    assert "body.fondoVidrio.vidrio[data-vidrio]:not(.claro), body.fondoVidrio.vidrio.abierta[data-vidrio]:not(.claro)" in UI
    assert "body.fondoVidrio.vidrio.cerrandoV[data-vidrio]:not(.claro)" in UI
