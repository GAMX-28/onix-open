"""La navegación de la app del cel: cómo se llega a cada pantalla."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"


def _leer(nombre):
    return (SRC / nombre).read_text(encoding="utf-8")


def test_sin_pin_el_lugar_libre_de_la_barra_es_tu_vida():
    """A2: a un cliente sin Pin se le escondía la pestaña y la barra quedaba de cuatro; ahora ahí va Tu vida."""
    main = _leer("main.jsx")
    assert '["pin", "Pin", PinTab], ["vida", "Tu vida", Ico.vida]' in main          # en el mismo lugar
    assert '(k !== "pin" || !sinPin || tab === "pin") && (k !== "vida" || sinPin || tab === "vida")' in main
    assert 'if (k === "vida") return <TuVida abrir={abrir(k)} />;' in main
    assert "vida: []" in main
    assert 'if (sinPin && k === "hoy" && pila[0] && pila[0].que === "vida")' in main   # la lupa abre Tu vida en su pestaña
    assert "vida: (p) => <svg" in _leer("ui.jsx")


def _cuerpo_de_inicio():
    pant = _leer("pantallas.jsx")
    i = pant.index("export function Hoy(")
    return pant[i:pant.index("// ================================================================ Grabaciones", i)]


def test_lo_que_viene_va_justo_abajo_de_los_circulos():
    """B1: lo que pones con Timer y Alarmas sale justo abajo de esos círculos, no después del Resumen de hoy."""
    hoy = _cuerpo_de_inicio()
    atajos, timer, viene = hoy.index("<Atajos "), hoy.index("<HojaTimer "), hoy.index("<LoQueViene ")
    assert atajos < timer < viene < hoy.index("<TarjetaVida ") < hoy.index("<TarjetaPulso ")


def test_hoy_le_pediste_y_tu_plan_de_claude_viven_en_actividad_y_uso():
    """B2: tres bloques al final de Inicio (Hoy le pediste, Tu plan de Claude y Actividad y uso) son una sola fila, y
    los medidores del plan se fueron a Actividad y uso, para que nada se pierda."""
    hoy = _cuerpo_de_inicio()
    assert "<span>Hoy le pediste</span>" not in hoy and "<span>Tu plan de Claude</span>" not in hoy
    assert hoy.count('t="Actividad y uso"') == 1 and "resumenActividad(deHoy.length, uso, !!d0)" in hoy
    an = _leer("analisis.jsx")
    assert "<h2>Tu plan de Claude</h2>" in an and '<Medidor nombre="Sesión de 5 h"' in an and '<Medidor nombre="Semana"' in an
    assert "<h2>Últimas órdenes</h2>" in an                                  # lo que le pediste, también aquí
    indice = _leer("indice.js")
    assert 'ancla: "pediste"' not in indice and 'ancla: "plan"' not in indice  # la lupa ya no busca bloques que no existen


def test_la_fila_de_actividad_dice_lo_de_hoy_y_el_plan():
    import json, shutil, subprocess
    if not shutil.which("node"):
        return
    pant = _leer("pantallas.jsx")
    i = pant.index("const pctUso = ")
    codigo = pant[i:pant.index("\n}\n", pant.index("function resumenActividad(")) + 3]
    prueba = codigo + """
      const ahora = Date.now() / 1000;
      console.log(JSON.stringify([
        resumenActividad(4, { sesion: { usado: 34, reinicia: ahora + 3600 }, semana: { usado: 61, reinicia: ahora + 86400 } }, true),
        resumenActividad(1, { sesion: { usado: 95, reinicia: ahora + 60 } }, true),
        resumenActividad(0, {}, true),
        resumenActividad(0, {}, false)]));"""
    r = subprocess.run(["node", "-e", prueba], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    a, b, c, d = json.loads(r.stdout)
    assert a == "Hoy le pediste 4 cosas · tu plan de Claude va en 34% de la sesión y 61% de la semana"
    assert b == "Hoy le pediste 1 cosa · tu plan de Claude va en 95% de la sesión, casi al tope"
    assert c == "Hoy no le has pedido nada"
    assert d == "Lo que le has pedido, por dónde y tu plan de Claude"
    assert "—" not in codigo


def test_los_buscadores_de_grabaciones_y_ajustes_ofrecen_buscar_en_toda_la_app():
    """G: al final de sus resultados, una fila que lleva lo que escribiste al buscador de toda la app."""
    pant, aj, main = _leer("pantallas.jsx"), _leer("ajustes.jsx"), _leer("main.jsx")
    grab = pant[pant.index("export function Grabaciones("):pant.index("// ================================================================ Detalle")]
    assert 't="Buscar en toda la app"' in grab and "onClick={() => buscar(q.trim())}" in grab
    res = aj[aj.index("function ResultadosAjustes("):aj.index("function alarmasResumen(")]
    assert 't="Buscar en toda la app"' in res and "onClick={() => buscar(q.trim())}" in res
    assert res.count("{enTodo}") == 2                                    # también cuando no hubo nada en Ajustes
    assert "<Grabaciones abrir={abrir(k)} tick={tick} buscar={abrirBuscador} />" in main
    assert "<Ajustes abrir={abrir(k)} pedir={pedir} buscar={abrirBuscador} />" in main
    assert "inicial={buscarInicial}" in main and 'useState(inicial || "")' in _leer("buscar.jsx")   # sin volver a escribir


def test_ajustes_sin_paginas_que_nadie_abria():
    """F: las páginas «modo» y «reiniciar» de Ajustes no tenían fila, aviso ni ruta que las abriera (revisado con grep
    en app_cel, nube, nucleo y app.py: los avisos solo abren /, /#aviso-…, /#buzon y /#actualizar)."""
    import re
    aj = _leer("ajustes.jsx")
    i = aj.index("const PAGINAS = {")
    paginas = set(re.findall(r"^  ([a-z_]+): \(", aj[i:aj.index("\n};", i)], re.M))
    assert "modo" not in paginas and "reiniciar" not in paginas
    assert "function Reiniciar(" not in aj
    assert 't="Reiniciar Ónix"' in aj                                 # reiniciar sigue en la raíz de Ajustes
    for archivo in SRC.glob("*.js*"):
        texto = archivo.read_text(encoding="utf-8")
        assert not re.search(r'id: "(modo|reiniciar)"|ir\("(modo|reiniciar)"', texto), archivo.name
