"""A un cliente nunca le toca Opus, tampoco en sus trabajos de fondo.

Pendiente del 3 dic 2026: `modelo_tareas` viene en «opus» de fábrica y los clientes piensan con la llave de GAMZ.
Programar ya lo cuidaba (programador.modelos), pero la tarea en segundo plano de un cliente corría en Opus."""
from pathlib import Path

import pytest

from nucleo import jarvis as J
from nucleo import programador as PG

FUENTE = Path(J.__file__).read_text(encoding="utf-8")


@pytest.mark.parametrize("pedido,toca", [("opus", "sonnet"), ("claude-opus-4-5", "sonnet"), ("fable", "sonnet"),
                                         ("sonnet", "sonnet"), ("claude-sonnet-4-5", "claude-sonnet-4-5"),
                                         ("haiku", "haiku"), ("", ""), (None, None)])
def test_al_cliente_solo_sonnet_y_haiku(monkeypatch, pedido, toca):
    monkeypatch.setattr(PG, "es_dueno", lambda: False)
    assert J._modelo_permitido(pedido) == toca


def test_el_dueno_usa_lo_que_diga_su_config(monkeypatch):
    monkeypatch.setattr(PG, "es_dueno", lambda: True)
    assert J._modelo_permitido("opus") == "opus"


def test_todos_los_agentes_pasan_por_ahi():
    # _opciones arma el agente de la plática, las tareas de fondo, los proyectos y programar; y el cambio de modelo de
    # cada orden va aparte
    assert 'model=_modelo_permitido(modelo or self.cfg.get("modelo", "haiku"))' in FUENTE
    assert "modelo = _modelo_permitido(self._modelo_para(texto))" in FUENTE
    assert 'modelo=self.cfg.get("modelo_tareas", "opus"), tarea=True' in FUENTE     # la tarea de fondo usa _opciones
    assert "model=_modelo_permitido(modelo_p), effort=esfuerzo_p" in FUENTE         # los Proyectos de la app
    assert "model=_modelo_permitido(modelo), tools=[], setting_sources=[], system_prompt=_sistema_seguro(sistema)" in FUENTE
