"""Páginas web nuevas del modo programador (6.01): profesionales al primer intento, con frameworks y sin instalar nada."""
from pathlib import Path

from nucleo import programador as PG

RAIZ = Path(__file__).resolve().parents[1]


def test_programa_nuevo_trae_la_guia_web():
    g = PG.guia_web("programa")
    for pieza in ("esm.sh", "cdn.tailwindcss.com", "Sin\n  npm", "gradientes morados", "Start-Process index.html"):
        assert pieza in g


def test_repo_o_carpeta_existente_no():
    assert PG.guia_web("git") == ""
    assert PG.guia_web("carpeta") == ""
    assert PG.guia_web(None) == ""


def test_jarvis_la_agrega_al_prompt_del_programador():
    src = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert 'PG.guia_web(t.get("tipo"))' in src


def test_la_guia_no_pide_capturas_ni_pruebas_con_scripts():
    g = PG.guia_web("programa")
    assert "No corras scripts de prueba" in g and "no tomes capturas" in g


def test_pagina_completa_con_fotos_y_sin_tarjetas_iguales():
    g = PG.guia_web("programa")
    for pieza in ("barra de navegación", "portada con una foto", "loremflickr.com", "lock=N", "Nunca inventes direcciones",
                  "Nada de rejillas de tarjetas iguales"):
        assert pieza in g


def test_toda_pagina_nueva_va_con_programar_y_sin_pedir_pruebas():
    src = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert "Toda página web, app o script nuevo va con esta herramienta, nunca con Write directo" in src
    assert "en el encargo de una página web no pidas pruebas ni capturas" in src
