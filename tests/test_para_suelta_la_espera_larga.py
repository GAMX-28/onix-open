"""Tras «para» en un usar_compu, la orden siguiente se esperaba hasta 45 min (auditoría, 1 dic 2026).

Caso: mientras usa la compu, la orden se espera hasta 45 min (_larga_hasta). Al terminar, si este ciclo seguía siendo
el de ahorita, se dejaban 2 min de gracia; pero si lo interrumpiste («para»), el corte ya había cambiado y
_larga_hasta se quedaba en ahora + 45 min: la orden siguiente, si se trababa, no se cortaba a los 10 min.
"""
import asyncio
import time
import types

from nucleo import computadora as CU
from nucleo import control_pc as CP
from nucleo import jarvis as J


def _usar_compu(j):
    return next(h for h in J.Jarvis._herramientas_pantalla(j) if h.name == "usar_compu")


def _jarvis():
    cer = types.SimpleNamespace(estado=lambda *a: None)
    return types.SimpleNamespace(app=types.SimpleNamespace(pedir_permiso=lambda *a: True), cfg={}, origen="voz",
                                 cancelado=False, _corte=0, _cerebro=lambda: cer, _entorno=lambda **k: {})


def test_para_en_usar_compu_suelta_los_45_min(monkeypatch):
    j = _jarvis()
    monkeypatch.setattr(CP, "bloqueada", lambda: False)

    def hacer(instruccion, permiso, cancelado, avisar, entorno, modelo, pasos):
        assert j._larga_hasta > time.time() + 40 * 60       # mientras usa la compu sí se espera hasta 45 min
        j._corte += 1                                       # le dijiste «para» a media tarea
        return "Me detuve", 3
    monkeypatch.setattr(CU, "hacer", hacer)
    asyncio.run(_usar_compu(j).handler({"instruccion": "haz una PCB en KiCad"}))
    assert j._larga_hasta == 0


def test_sin_interrumpir_quedan_los_2_min_de_gracia(monkeypatch):
    j = _jarvis()
    monkeypatch.setattr(CP, "bloqueada", lambda: False)
    monkeypatch.setattr(CU, "hacer", lambda *a: ("Listo", 5))
    asyncio.run(_usar_compu(j).handler({"instruccion": "abre KiCad"}))
    assert time.time() + 60 < j._larga_hasta <= time.time() + 120


def test_si_otro_usar_compu_ya_la_puso_no_se_toca(monkeypatch):
    j = _jarvis()
    monkeypatch.setattr(CP, "bloqueada", lambda: False)

    def hacer(*a):
        j._corte += 1
        j._larga_hasta = time.time() + 999                  # el usar_compu de la orden nueva ya puso la suya
        return "Me detuve", 1
    monkeypatch.setattr(CU, "hacer", hacer)
    asyncio.run(_usar_compu(j).handler({"instruccion": "x"}))
    assert j._larga_hasta > time.time() + 900
