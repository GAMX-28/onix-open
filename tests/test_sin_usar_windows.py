"""Cuánto llevas sin usar la PC, en Windows, aunque lleve más de 24 días prendida (5.92).

Caso: GetTickCount es un DWORD, pero ctypes lo regresa con signo; a partir de los 24.8 días prendida (contando lo
dormido) salía negativo y la resta daba millones de segundos negativos: parecía que siempre la estabas usando. Con eso
una PC dormida que despierta sola volvía a latir como prendida, y los avisos «si no estás en la PC» no salían."""
import ctypes
import os
import sys
import types

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402

SIN_USAR = app.segundos_sin_usar_pc        # la de verdad: test_alarmas la cambia por una de mentiras y no la regresa


def _windows(monkeypatch, tick, ultimo):
    def ultima_entrada(p):
        p._obj.dwTime = ultimo
        return 1
    windll = types.SimpleNamespace(user32=types.SimpleNamespace(GetLastInputInfo=ultima_entrada),
                                   kernel32=types.SimpleNamespace(GetTickCount=lambda: ctypes.c_int(tick).value))
    monkeypatch.setattr(app, "ctypes", types.SimpleNamespace(
        Structure=ctypes.Structure, c_uint=ctypes.c_uint, sizeof=ctypes.sizeof, byref=ctypes.byref, windll=windll))
    monkeypatch.setattr(app, "sys", types.SimpleNamespace(platform="win32"))


def test_con_30_dias_prendida_dice_bien_cuanto_llevas_sin_usarla(monkeypatch):
    dia = 86_400_000
    _windows(monkeypatch, tick=30 * dia, ultimo=30 * dia - 900_000)        # 15 min sin tocarla
    assert SIN_USAR() == 900.0


def test_cuando_el_contador_da_la_vuelta(monkeypatch):
    _windows(monkeypatch, tick=5_000, ultimo=2**32 - 55_000)               # dio la vuelta hace 5 s; 60 s sin tocarla
    assert SIN_USAR() == 60.0


def test_recien_prendida_igual_que_antes(monkeypatch):
    _windows(monkeypatch, tick=3_600_000, ultimo=3_590_000)
    assert SIN_USAR() == 10.0
