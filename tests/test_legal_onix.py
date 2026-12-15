"""Términos, aviso de privacidad, aceptación al crear cuenta y búsqueda en el correo."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PORTAL = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
JARVIS = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")


def _seccion(nombre):
    i = PORTAL.index(f"def {nombre}():")
    return PORTAL[i:PORTAL.index("\ndef ", i + 10)]


def test_sin_nombre_del_dueno_en_paginas_publicas():
    for pagina in ("pag_privacidad", "pag_terminos"):
        texto = _seccion(pagina)
        assert "Rivera" not in texto and "Alex" not in texto and "Solís" not in texto


def test_aviso_trae_lo_que_pide_la_ley():
    aviso = _seccion("pag_privacidad")
    for pieza in ("responsable", "Datos sensibles", "Finalidades necesarias", "Finalidades opcionales", "ARCO",
                  "revocar tu consentimiento", "limitar", "Secretaría Anticorrupción y Buen Gobierno", "Cookies",
                  "Cambios a este aviso", "Uso Limitado", "Menores"):
        assert pieza in aviso, pieza


def test_terminos_deslinde_valido():
    t = _seccion("pag_terminos")
    assert "Tu responsabilidad por el mal uso" in t and "dejar a GAMZ libre" in t
    assert "No aplica a lo que haya sido culpa de GAMZ" in t                # sin trasladar la culpa propia (LFPC 90)
    assert "dolo o culpa grave" in t and "PROFECO" in t
    assert not re.search(r"tribunales de (Querétaro|Estados Unidos)", t)


def test_registro_pide_aceptar():
    assert 'name="acepto" value="1" required' in PORTAL
    assert 'f.get("acepto") != "1"' in PORTAL


def test_onix_busca_en_todo_el_correo():
    assert '@tool("correo_buscar"' in JARVIS
    from nucleo import google as G
    assert callable(G.buscar_correos) and callable(G.resumen_busqueda)


def test_subir_a_clientes_deja_legible_el_codigo():
    for nombre in ("SUBIR_A_CLIENTES.command", "SUBIR_A_CLIENTES.bat"):
        texto = (RAIZ / "nube" / nombre).read_text(encoding="utf-8")
        assert "sudo chmod -R a+rX /opt/onix/codigo" in texto, nombre


def test_rutina_vieja_trae_como_hacerlo():
    from nucleo import vida as V
    plan = {"sesiones": [{"ejercicios": [{"id": "sentadilla", "nombre": "Sentadilla", "series": 3}]}]}
    e = V._con_guias(plan)["sesiones"][0]["ejercicios"][0]
    assert e["pasos"] and e["anim"] and e["series"] == 3
