"""El vistazo de navegar cuando hay una ventana abierta encima de la página (elegir cine, ciudad, sucursal).

Caso real: en cinepolis.com «Elige tu cine» abre una ventana con buscador y casillas. Antes se listaba la página de
atrás (80 controles) y lo de la ventana ni salía: Ónix no veía el buscador, picaba el fondo y se rendía."""
import shutil

import pytest

from nucleo.navegador import LILA, _js_extension, formatear

CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
pytest.importorskip("playwright")
pytestmark = pytest.mark.skipif(not CHROME, reason="sin Chrome para probar la página")

FONDO = "".join(f'<a href="/p{i}">Película {i}</a> ' for i in range(120))
VENTANA = """
<div style="position:fixed;inset:0;background:#0008;z-index:99"></div>
<div role="dialog" style="position:fixed;left:200px;top:60px;width:600px;height:500px;background:#fff;z-index:100">
  <h2>Seleccionar cines</h2>
  <label><span style="position:relative"><p aria-hidden="true" style="position:absolute;pointer-events:none">Busca tu
    ciudad o tu cine</p><input type="text" aria-placeholder="Busca tu ciudad o tu cine" value="{valor}"></span></label>
  <ul>
    <li><label style="cursor:pointer"><span style="position:relative;display:inline-block;width:24px;height:24px">
      <input type="checkbox" style="position:absolute;inset:0;width:100%;height:100%;opacity:0"></span><p>Cine Centro</p></label></li>
    <li><label style="cursor:pointer"><span style="position:relative;display:inline-block;width:24px;height:24px">
      <input type="checkbox" style="position:absolute;inset:0;width:100%;height:100%;opacity:0"></span><p>Cine Centro VIP</p></label></li>
    <li>Ciudad Uno</li><li>Ciudad Dos</li>
  </ul>
  <button>Aplicar selección</button>
</div>"""
AVISO = """<div role="dialog" style="position:fixed;right:10px;bottom:10px;width:300px;height:120px;background:#fff;z-index:50">
  Chatea con nosotros <button>Abrir chat</button></div>"""


def _playwright_de_verdad():
    """Otras pruebas dejan un playwright de mentira en sys.modules: aquí hace falta el real (y se deja como estaba)."""
    import importlib
    import sys
    from unittest import mock
    falsos = {k: v for k, v in sys.modules.items() if k.split(".")[0] == "playwright" and isinstance(v, mock.Mock)}
    buscadores = [f for f in sys.meta_path if type(f).__name__ == "_Falso"]      # el arnés que finge lo nativo
    for k in falsos:
        del sys.modules[k]
    for f in buscadores:
        sys.meta_path.remove(f)
    try:
        return importlib.import_module("playwright.sync_api").sync_playwright
    finally:
        for k in [k for k in sys.modules if k.split(".")[0] == "playwright"]:
            if falsos:
                del sys.modules[k]
        sys.modules.update(falsos)
        sys.meta_path[:0] = buscadores


class _EnSuHilo:
    """Playwright síncrono no convive con un event loop en el mismo hilo (otras pruebas dejan uno): va en su hilo."""

    def __init__(self):
        from concurrent.futures import ThreadPoolExecutor
        self._hilo = ThreadPoolExecutor(max_workers=1)
        self._hilo.submit(self._abrir).result()

    def _abrir(self):
        self._pw = _playwright_de_verdad()().start()
        self._nav = self._pw.chromium.launch(executable_path=shutil.which(CHROME), args=["--no-sandbox"])
        self._pag = self._nav.new_page(viewport={"width": 1024, "height": 768})

    def _hacer(self, que, *args):
        return self._hilo.submit(lambda: que(self._pag, *args)).result()

    def set_content(self, html):
        return self._hacer(lambda p: p.set_content(html))

    def evaluate(self, js):
        return self._hacer(lambda p: p.evaluate(js))

    def clic(self, x, y):
        return self._hacer(lambda p: p.mouse.click(x, y))

    def cerrar(self):
        self._hilo.submit(lambda: (self._nav.close(), self._pw.stop())).result()
        self._hilo.shutdown()


@pytest.fixture(scope="module")
def pagina():
    try:
        p = _EnSuHilo()
    except Exception as e:                       # sin Playwright de verdad en esta máquina
        pytest.skip(f"no pude abrir Chrome con Playwright: {e}")
    yield p
    p.cerrar()


def leer(pagina, cuerpo):
    pagina.set_content(f"<body style='margin:0'><button>Elige tu cine</button> {FONDO}{cuerpo}</body>")
    return pagina.evaluate(f"({_js_extension('LEER')})(80, '{LILA}')")


def test_con_ventana_solo_sale_lo_de_la_ventana(pagina):
    d = leer(pagina, VENTANA.format(valor=""))
    nombres = [e["txt"] for e in d["elementos"]]
    assert d["ventana"] == "Seleccionar cines"
    assert not any("Película" in t or t == "Elige tu cine" for t in nombres)
    assert "Busca tu ciudad o tu cine" in nombres                   # el buscador sale con nombre, para escribirle
    assert "[casilla] Cine Centro" in nombres and "[casilla] Cine Centro VIP" in nombres
    assert "Aplicar selección" in nombres and "Ciudad Uno" in nombres
    assert "Película" not in d["texto"]
    assert "Seleccionar cines" in formatear(d) and "solo se puede tocar" in formatear(d)


def test_el_buscador_conserva_su_nombre_ya_escrito(pagina):
    d = leer(pagina, VENTANA.format(valor="centro"))
    campo = next(e for e in d["elementos"] if e["t"] == "input" and e["tipo"] == "text")
    assert campo["txt"] == "Busca tu ciudad o tu cine" and campo["valor"] == "centro"


def test_la_casilla_transparente_se_puede_picar(pagina):
    d = leer(pagina, VENTANA.format(valor=""))
    n = next(e["n"] for e in d["elementos"] if e["txt"] == "[casilla] Cine Centro")
    p = pagina.evaluate(f"({_js_extension('APUNTAR')})({n}, '{LILA}')")
    assert pagina.evaluate(f"({_js_extension('TAPADO')})({n}, {p['x']}, {p['y']})") == ""
    pagina.clic(p["x"], p["y"])
    assert pagina.evaluate("document.querySelector('input[type=checkbox]').checked") is True


def test_sin_ventana_sale_la_pagina(pagina):
    d = leer(pagina, "")
    assert d["ventana"] == "" and d["elementos"][0]["txt"] == "Elige tu cine" and len(d["elementos"]) == 80


def test_un_aviso_en_la_esquina_no_esconde_la_pagina(pagina):
    d = leer(pagina, AVISO)
    assert d["ventana"] == "" and d["elementos"][0]["txt"] == "Elige tu cine"


def test_la_casilla_no_sale_dos_veces(pagina):
    d = leer(pagina, VENTANA.format(valor=""))
    assert sum("Cine Centro VIP" in e["txt"] for e in d["elementos"]) == 1
    assert next(e for e in d["elementos"] if e["txt"] == "[casilla] Cine Centro")["valor"] == ""


def test_clic_por_texto_prefiere_lo_de_la_ventana(pagina):
    pagina.set_content(f"<body style='margin:0'><p style='cursor:pointer'>Cine Centro</p>{VENTANA.format(valor='')}</body>")
    assert pagina.evaluate(f"({_js_extension('POR_TEXTO')})('cine centro', '{LILA}')") is True
    assert pagina.evaluate("!!document.querySelector('[data-onix=t]').closest('[role=dialog]')") is True
