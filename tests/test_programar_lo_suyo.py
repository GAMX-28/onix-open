"""En un trabajo de programar, leer su propia copia no es «leer algo de fuera»: probar su trabajo ya no pide tarjeta
en cada paso.

Caso real (3 dic 2026, el juego y el cronómetro de la demo): el primer Read de un archivo de la copia prendía la marca
de «ya leyó algo de fuera» y desde ahí todo pedía permiso («Usar Bash (después de leer algo de fuera en esta
plática)»): correr su prueba, abrir su página en el navegador, deshacer un cambio.
Lo que sí viene de fuera (internet, la pantalla, archivos de otra carpeta) sigue marcando y la terminal pregunta."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from arnes_permisos import correr  # noqa: E402

from nucleo import jarvis as J  # noqa: E402

N = "mcp__onix__navegar"


@pytest.fixture
def copia(tmp_path):
    d = tmp_path / "trabajo"
    d.mkdir()
    (d / "index.html").write_text("<h1>hola</h1>", encoding="utf-8")
    (d / "test_juego.py").write_text("def test_a():\n    assert 1\n", encoding="utf-8")
    (d / "correr.command").write_text("echo hola\n", encoding="utf-8")
    return str(d)


def _estado(copia):
    return {"proyecto": True, "programa": True, "carpeta": copia, "subagentes": 0}


def _res(pasos, estado):
    return [r for r, _ in correr(pasos, estado=estado)]


def test_leer_su_copia_y_probar_su_trabajo_no_pregunta(copia):
    e = _estado(copia)
    pasos = [("Read", {"file_path": f"{copia}/index.html"}),
             ("Grep", {"pattern": "hola"}),                              # sin ruta: busca en su carpeta
             ("Glob", {"pattern": "**/*.py"}),
             ("Bash", {"command": "python3 -m pytest -q"}),              # su prueba
             ("Bash", {"command": "python3 test_juego.py"}),
             ("mcp__onix__abrir_url", {"url": f"file://{copia}/index.html"}),   # su página, en el navegador
             (N, {"accion": "abrir", "url": f"file://{copia}/index.html"}),
             (N, {"accion": "captura"}),
             (N, {"accion": "ver"}),
             ("Bash", {"command": "git checkout -- index.html"}),        # deshacer un cambio suyo
             ("Bash", {"command": "python3 -m pytest -q"})]
    assert _res(pasos, e) == ["ok"] * len(pasos)
    assert not e.get("fuera")


@pytest.mark.parametrize("paso", [
    ("Read", {"file_path": "/etc/hosts"}),                               # un archivo de otra carpeta
    ("Read", {"file_path": "../otro/notas.txt"}),
    ("Grep", {"pattern": "x", "path": "/etc"}),
    ("Glob", {"pattern": "/etc/*"}),
    ("mcp__onix__ver_pantalla", {}),                                     # la pantalla puede traer cualquier cosa
    (N, {"accion": "abrir", "url": "https://sitio-de-alguien.com"}),
    ("WebSearch", {"query": "como centrar un div"}),
])
def test_lo_que_si_viene_de_fuera_sigue_marcando(copia, paso):
    e = _estado(copia)
    correr([paso], estado=e)
    assert e.get("fuera") is True
    r, desc = correr([("Bash", {"command": "python3 -m pytest -q"})], estado=e)[0]
    assert r == "pregunta" and "después de leer algo de fuera" in desc


def test_si_da_un_clic_en_su_pagina_lo_que_lea_despues_ya_cuenta(copia):
    e = _estado(copia)
    correr([(N, {"accion": "abrir", "url": f"file://{copia}/index.html"}), (N, {"accion": "ver"})], estado=e)
    assert not e.get("fuera")
    correr([(N, {"accion": "clic_texto", "texto": "Ir a otra página"}), (N, {"accion": "ver"})], estado=e)
    assert e.get("fuera") is True                       # el clic pudo llevarlo a una página de alguien más


def test_abrir_algo_que_no_es_suyo_o_que_se_corre_sigue_preguntando(copia):
    e = _estado(copia)
    pasos = [("mcp__onix__abrir_url", {"url": "file:///etc/hosts"}),
             ("mcp__onix__abrir_url", {"url": f"file://{copia}/correr.command"}),     # abrirlo lo correría
             ("mcp__onix__abrir_url", {"url": f"file://{copia}/../otro/index.html"})]
    assert _res(pasos, e) == ["pregunta"] * 3


@pytest.mark.parametrize("cmd,esperado", [
    ("git checkout -- index.html", False),
    ("git checkout -- .", False),
    ("git restore index.html", False),
    ("git checkout main", True),                        # cambiar de rama sí es estado compartido
    ("git checkout -- index.html; git stash clear", True),
    ("git checkout -- index.html && git branch -D main", True),
    ("git -C .. checkout -- index.html", True),
    ("git checkout -b otra", True),
    ("git stash", True),
    ("git reset --hard", True),
])
def test_deshacer_sus_archivos_no_es_tocar_tus_ramas(cmd, esperado):
    assert J._git_compartido(cmd) is esperado


def test_fuera_de_un_trabajo_de_programar_leer_sigue_contando(copia):
    e = {}
    correr([("Read", {"file_path": f"{copia}/index.html"})], estado=e)
    assert e.get("fuera") is True
    e = {"proyecto": True, "carpeta": copia}            # un proyecto que no es de programar: igual que antes
    correr([("Read", {"file_path": f"{copia}/index.html"})], estado=e)
    assert e.get("fuera") is True


def test_la_guia_del_trabajo_dice_como_ver_su_pagina():
    fuente = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "nucleo", "jarvis.py"), encoding="utf-8").read()
    assert "ábrela desde su carpeta con navegar" in fuente
