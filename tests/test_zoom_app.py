"""Zoom con dos dedos en la app del iPhone (3 dic 2026): «al hacer zoom en una página se bugea horrible, hace
flickering y te muestra lo de atrás». Causa: teclado.js confundía el zoom con el teclado (el visualViewport se encoge
igual), regresaba la vista arriba en cada movimiento y «subía el teclado» cientos de px; además quedaba un desenfoque
(backdrop-filter) en la barra fija y las pantallas empujadas eran capas promovidas. El zoom se queda (accesibilidad)."""
import re
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"


def _leer(nombre):
    return (SRC / nombre).read_text(encoding="utf-8")


def test_el_zoom_no_se_quita():
    html = (RAIZ / "app_cel" / "index.html").read_text(encoding="utf-8")
    vista = re.search(r'<meta name="viewport" content="([^"]+)"', html).group(1)
    assert "user-scalable=no" not in vista and "maximum-scale" not in vista


def test_teclado_usa_la_cuenta_que_entiende_el_zoom():
    t = _leer("teclado.js")
    assert 'import { medirTeclado, conZoom } from "./zoom.js";' in t
    assert "medirTeclado(alto, vv, window.scrollY, kb)" in t and "if (regresar) window.scrollTo(0, 0);" in t
    assert 'classList.toggle("con-zoom", z)' in t
    # la cuenta vieja (que con zoom regresaba la vista arriba) ya no está
    assert "alto - vv.height - vv.offsetTop" not in t and "vv.offsetTop > 0 || window.scrollY > 0" not in t


def test_con_zoom_no_hay_desenfoque_ni_capas_ni_lo_de_atras():
    ios = _leer("ios.css")
    assert "html.con-zoom * { -webkit-backdrop-filter: none !important; backdrop-filter: none !important; }" in ios
    assert "html.con-zoom .pila.empujada { will-change: auto; }" in ios
    assert "html.con-zoom .pila[data-tab]:has(> .pila.empujada) > :not(:last-child) { visibility: hidden; }" in ios


def test_la_barra_solida_no_lleva_desenfoque():
    """marca.css (va al final) le pone fondo sólido a la barra, pero el backdrop-filter de ios.css seguía vivo: no se
    veía y en una capa fija de todo el ancho es lo que el iPhone repinta mal al acercar."""
    marca = _leer("marca.css")
    i = marca.index(".navbar.solida { background: var(--fondo);")
    regla = marca[i:marca.index("}", i)]
    assert "-webkit-backdrop-filter: none" in regla and "backdrop-filter: none" in regla


def test_la_logica_del_zoom_con_node():
    if not shutil.which("node"):
        return
    r = subprocess.run(["node", "--test", str(SRC / "zoom.test.mjs")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
