"""Lo que corre dentro de la página para la web rápida (30 nov 2026), probado en un Chrome de verdad: que el vistazo
escoja primero lo que se llena o se aprieta, que espere a que la página se arme, que los avisos de cookies se
rechacen (nunca se aceptan), que un clic tapado diga los botones de lo que tapa y que se pueda buscar en toda la
página."""
import pytest

from nucleo.navegador import LILA, _js_extension
from test_navegar_ventana import CHROME, _EnSuHilo   # noqa: F401  (mismo Chrome de pruebas)

pytest.importorskip("playwright")
pytestmark = pytest.mark.skipif(not CHROME, reason="sin Chrome para probar la página")


@pytest.fixture(scope="module")
def pagina():
    try:
        p = _EnSuHilo()
    except Exception as e:
        pytest.skip(f"no pude abrir Chrome con Playwright: {e}")
    yield p
    p.cerrar()


def leer(pagina, maximo=45):
    return pagina.evaluate(f"({_js_extension('LEER')})({maximo}, '{LILA}')")


MENU = "<nav>" + "".join(f'<a href="/m{i}">Sección {i}</a> ' for i in range(60)) + "</nav>"


def test_el_buscador_y_el_boton_no_se_quedan_fuera_por_el_menu(pagina):
    pagina.set_content(f"<body style='margin:0'>{MENU}<main><input type='search' placeholder='Buscar película'>"
                       "<button>Comprar boletos</button><a href='/p'>Wicked</a></main></body>")
    d = leer(pagina, 10)
    nombres = [e["txt"] for e in d["elementos"]]
    assert "Buscar película" in nombres and "Comprar boletos" in nombres
    assert [e["n"] for e in d["elementos"]] == list(range(1, 11)), "los números deben ir seguidos"
    for e in d["elementos"]:                         # cada número apunta a su elemento
        assert pagina.evaluate(f"({_js_extension('APUNTAR')})({e['n']}, '{LILA}')") is not None
    assert pagina.evaluate("document.querySelectorAll('[data-onix]').length") == 10


def test_el_texto_sale_del_contenido_sin_menu_ni_repetidos(pagina):
    tarjetas = "".join(f"<div><h3>Película {i}</h3><p>Funciones 16:00 y 18:30</p><span>Comprar</span></div>" for i in range(8))
    pagina.set_content(f"<body>{MENU}<main>{tarjetas}<p>{'Texto largo de la cartelera. ' * 20}</p></main></body>")
    d = leer(pagina)
    assert "Sección 1" not in d["texto"], "el menú se colaba en el texto"
    # (desde la 5.82 los renglones cortos y los que traen horas o precios se quedan: son de cada tarjeta)
    assert d["texto"].splitlines().count("Funciones 16:00 y 18:30") == 8 and "Película 7" in d["texto"]
    assert d["texto"].count("Texto largo de la cartelera.") >= 1


def test_espera_a_que_la_pagina_se_arme(pagina):
    pagina.set_content("<body><div id='raiz'>Cargando…</div><script>setTimeout(() => { document.getElementById('raiz')"
                       ".innerHTML = '<button>Ver horarios</button>'; }, 600)</script></body>")
    ms = pagina.evaluate(f"({_js_extension('QUIETO')})(350, 3000)")
    assert 600 <= ms < 3000
    assert any(e["txt"] == "Ver horarios" for e in leer(pagina)["elementos"])


def test_una_pagina_que_nunca_se_queda_quieta_no_atora(pagina):
    pagina.set_content("<body><div id='r'></div><script>setInterval(() => { document.getElementById('r').textContent = "
                       "Date.now(); }, 100)</script></body>")
    ms = pagina.evaluate(f"({_js_extension('QUIETO')})(350, 1200)")
    assert 1150 <= ms < 2500


COOKIES = """<div id="aviso-cookies" style="position:fixed;bottom:0;left:0;right:0;height:160px;background:#fff;z-index:999">
  Usamos cookies para mejorar tu experiencia. <button onclick="window.__dijo='aceptar'">Aceptar todo</button>
  <button onclick="window.__dijo='rechazar'; this.parentElement.remove()">Rechazar todo</button></div>"""


def test_las_cookies_se_rechazan(pagina):
    pagina.evaluate("window.__dijo = null")
    pagina.set_content(f"<body><button>Comprar boletos</button>{COOKIES}</body>")
    r = pagina.evaluate(f"({_js_extension('DESPEJAR')})()")
    assert pagina.evaluate("window.__dijo") == "rechazar" and r["cerradas"]


def test_si_solo_se_puede_aceptar_no_lo_toca(pagina):
    pagina.evaluate("window.__dijo = null")
    pagina.set_content("""<body><div class="cookie-banner" style="position:fixed;bottom:0;left:0;right:0;height:140px;
      background:#fff;z-index:999">We use cookies. <button onclick="window.__dijo='aceptar'">Accept all</button></div></body>""")
    r = pagina.evaluate(f"({_js_extension('DESPEJAR')})()")
    assert pagina.evaluate("window.__dijo") is None and r["encima"] and not r["cerradas"]


def test_el_clic_tapado_dice_los_botones_de_lo_que_tapa(pagina):
    pagina.set_content("""<body><button style="margin:200px">Comprar boletos</button>
      <div style="position:fixed;inset:0;background:#0009;z-index:50"><div style="background:#fff;margin:120px auto;width:300px">
      Elige tu ciudad <button>Querétaro</button><button>CDMX</button><button aria-label="Cerrar">×</button></div></div></body>""")
    botones = pagina.evaluate(f"({_js_extension('BOTONES_CAPA')})(240, 220)")
    assert botones[:3] == ["Querétaro", "CDMX", "×"] or "Querétaro" in botones


def test_buscar_en_toda_la_pagina_sin_acentos(pagina):
    relleno = "<p>Otra película sin nada que ver.</p>" * 120
    pagina.set_content(f"<body>{relleno}<p>Función de Wicked: 18:30 en sala 4</p>{relleno}</body>")
    r = pagina.evaluate(f"({_js_extension('BUSCAR_TEXTO')})('funcion de wicked')")
    assert r["total"] == 1 and "18:30" in r["trozos"][0]
    assert pagina.evaluate("scrollY") > 500, "no bajó hasta donde sale"
    nada = pagina.evaluate(f"({_js_extension('BUSCAR_TEXTO')})('avatar')")
    assert nada["total"] == 0 and nada["trozos"] == [] and not nada.get("bajo")


# ------------------------------------------------------------------ revisión antes de la expo (30 nov 2026)
def test_no_cierra_un_inicio_de_sesion_aunque_hable_de_privacidad(pagina):
    pagina.set_content("<body><div role='dialog' style='position:fixed;inset:0;z-index:99;background:#fff'>"
                       "<p>Inicia sesión. Aviso de privacidad. Suscríbete a nuestro boletín.</p><input type='email'>"
                       "<button onclick='window.cerrado=1'>Rechazar</button><button onclick='window.cerrado=1'>×</button>"
                       "</div><p>Contenido</p></body>")
    r = pagina.evaluate(f"({_js_extension('DESPEJAR')})()")
    assert not r["cerradas"] and not pagina.evaluate("window.cerrado || 0")


def test_cookies_con_solo_x_o_entendido_no_se_tocan(pagina):
    pagina.set_content("<body><div id='cookie-aviso' style='position:fixed;bottom:0;left:0;right:0;height:120px;"
                       "z-index:99;background:#eee'>Usamos cookies para mejorar tu experiencia."
                       "<button onclick='window.tocado=1'>Entendido</button><button onclick='window.tocado=1'>×</button>"
                       "</div><p>Contenido</p></body>")
    r = pagina.evaluate(f"({_js_extension('DESPEJAR')})()")
    assert not r["cerradas"] and not pagina.evaluate("window.tocado || 0")


def test_un_spinner_de_abajo_no_detiene_la_lectura(pagina):
    pagina.set_content("<body><p>Cartelera lista</p><div style='height:3000px'></div>"
                       "<div class='skeleton-loader' style='width:200px;height:50px'></div></body>")
    t = pagina.evaluate(f"({_js_extension('QUIETO')})(200, 2500)")
    assert t < 1500


def test_buscar_texto_partido_en_pedazos_si_baja(pagina):
    pagina.set_content("<body><div style='height:3000px'></div><p>Función de <b>Wic</b>ked a las 21:15</p></body>")
    r = pagina.evaluate(f"({_js_extension('BUSCAR_TEXTO')})('Wicked')")
    assert r["total"] == 1 and r["bajo"] is True
    assert pagina.evaluate("scrollY") > 1000
