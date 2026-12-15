"""La lupa de la app del cel: un buscador de toda la app, con un índice de pantallas que no deja nada sin entrada.

Caso real (1 dic 2026): Alex sentía la app difícil de usar, con cosas repetidas en los círculos de Inicio y otras que
no encontraba (Tu vida y las Tareas automáticas vivían hasta abajo de Ajustes, en «Esta app»). Ahora hay una lupa
arriba en Inicio que busca en todo, y estas pruebas cuidan que cada pantalla nueva tenga su renglón en el índice.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"


def _leer(nombre):
    return (SRC / nombre).read_text(encoding="utf-8")


def _node(codigo):
    r = subprocess.run(["node", "--input-type=module", "-e", codigo], capture_output=True, text=True, timeout=30,
                       cwd=str(RAIZ / "app_cel"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_toda_pantalla_de_la_app_tiene_su_renglon_en_el_indice():
    indice = _leer("indice.js")
    pantallas = set(re.findall(r'p\.que === "([a-z_]+)"', _leer("main.jsx")))
    # estas necesitan algo de tus datos (una grabación, un proyecto, una plantilla, una plática del Walkie): el
    # buscador las abre desde los resultados de tus grabaciones o desde su lista
    # (y un chat concreto de Mensajes y su información: se abren desde la lista de Mensajes)
    con_datos = {"detalle", "proyecto", "plantilla", "walkie_chat", "grupo", "grupo_miembros", "mensajes_chat", "mensajes_info"}
    faltan = sorted(q for q in pantallas - con_datos if f'que: "{q}"' not in indice)
    assert not faltan, f"Pantallas sin renglón en app_cel/src/indice.js: {faltan}"
    assert 'que: "panel"' in indice                      # Actividad y uso (la que sale por omisión en main.jsx)


def test_toda_pagina_de_ajustes_tiene_su_renglon_en_el_indice():
    aj = _leer("ajustes.jsx")
    i = aj.index("const PAGINAS = {")
    paginas = set(re.findall(r"^  ([a-z_]+): \(", aj[i:aj.index("\n};", i)], re.M))
    # isla va adentro de «Ónix en tu PC»
    sin_fila = {"isla"}
    indice = _leer("indice.js")
    faltan = sorted(p for p in paginas - sin_fila
                    if not re.search(rf'aj\("{p}"|id: "{p}", titulo', indice))
    assert not faltan, f"Páginas de Ajustes sin renglón en el índice: {faltan}"


def test_cada_circulo_de_inicio_sale_en_el_buscador():
    pant = _leer("pantallas.jsx")
    atajos = pant[pant.index("function Atajos("):pant.index("// ---------------------------------------------------------------- lo que viene")]
    nombres = re.findall(r'\["([^"]+)", (?:Ico|IcoV)\.', atajos)
    assert nombres[:5] == ["Timer", "Alarmas", "Mi día", "Clima", "Salud"]
    indice = _leer("indice.js")
    for n in nombres:
        assert f'donde: "Inicio › {n}' in indice, f"El círculo «{n}» no tiene renglón en el índice"
    # Mensajes abre la segunda fila (así quedan dos filas de cinco) y lleva su globo de no leídos
    assert '["Mensajes", IconoMensajes, () => abrir({ que: "mensajes" })]' in atajos
    assert atajos.index('["Salud"') < atajos.index('["Mensajes"') < atajos.index('["Walkie"')
    assert 'donde: "Inicio › Mensajes"' in indice


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_mensajes_se_encuentra_con_las_palabras_de_la_gente():
    """Mensajes vive en Inicio (dic 2026): se encuentra buscando chat, whatsapp, grupo, cifrado o «escribirle a», también
    quien solo tiene su iPhone (sin Pin). Los grupos ya no viven en el Walkie."""
    r = _node("""
      import { buscarIndice } from './src/indice.js';
      const yo = { cliente: false, conPin: true, tienePc: true, enTuRed: true, mod: () => true };
      const cli = { cliente: true, conPin: false, tienePc: false, enTuRed: true, mod: () => true };
      const t = (q, c = yo) => buscarIndice(q, c).map((e) => e.t);
      const ir = (q) => buscarIndice(q, yo).filter((e) => e.t === q)[0].ir;
      console.log(JSON.stringify({ chat: t('chat'), wa: t('whatsapp'), grupo: t('grupo'), cif: t('cifrado'), esc: t('escribirle a'),
        men: t('mensajes'), unir: t('unirme'), cli: t('chat', cli), walkie: t('walkie'), irNuevo: ir('Nuevo chat'), irGrupo: ir('Nuevo grupo'),
        irUnir: ir('Unirme con código') }));
    """)
    for q in ("chat", "wa", "cif", "esc", "men", "cli"):
        assert "Mensajes" in r[q][:3], (q, r[q])
    assert "Nuevo chat" in r["esc"] and "Nuevo chat" in r["chat"]
    assert "Nuevo grupo" in r["grupo"][:3] and "Unirme con código" in r["grupo"]
    assert r["unir"][0] == "Unirme con código"
    assert r["walkie"][0] == "Walkie" and "Walkie" not in r["cli"]            # el Walkie sigue siendo del Pin
    assert r["irNuevo"] == {"tab": "hoy", "pila": [{"que": "mensajes", "nuevo": "nuevo"}]}
    assert r["irGrupo"]["pila"][0]["nuevo"] == "grupo" and r["irUnir"]["pila"][0]["nuevo"] == "unirme"


def test_inicio_y_el_pin_tienen_la_pildora_de_buscar_y_abre_con_el_teclado():
    """Caso real: el botón cuadrado que flotaba solo arriba a la derecha, encima de «Buenas tardes», se veía aventado.
    Ahora es una píldora «Buscar en Ónix» abajo del título grande, en Inicio y en el Pin."""
    pant = _leer("pantallas.jsx")
    assert "lupa-btn" not in pant and "lupa-btn" not in _leer("buscar.css")      # ya no hay botón flotante
    assert pant.count("{buscar && <PildoraBuscar buscar={buscar} />}") == 2      # Inicio y el Pin
    pildora = pant[pant.index("function PildoraBuscar("):pant.index("const saludo = () =>")]
    assert 'role="search"' in pildora and 'aria-label="Buscar en Ónix"' in pildora and "<span>Buscar en Ónix</span>" in pildora
    css = _leer("buscar.css")
    regla = css[css.index(".pildora-buscar {"):css.index("}", css.index(".pildora-buscar {"))]
    assert "min-height: 44px" in regla and "border-radius: var(--radio)" in regla and "background: var(--campo)" in regla
    assert "height: 44px" not in regla.replace("min-height: 44px", "")          # con letra grande crece, no se corta
    main = _leer("main.jsx")
    assert "<Buscador abierto={buscando}" in main                                  # teclado al abrir: se dibuja y se
    assert "flushSync(() => {" in main and "setBuscando(true); });" in main         # enfoca en el mismo toque
    assert "if (campoBuscar.current) campoBuscar.current.focus();" in main
    assert "buscar={abrirBuscador}" in main


def test_inicio_sin_circulos_repetidos():
    pant = _leer("pantallas.jsx")
    atajos = pant[pant.index("function Atajos("):pant.index("// ---------------------------------------------------------------- lo que viene")]
    # Proyectos tiene su tarjeta en Inicio, Compus vive en Ajustes › Conectar y el Pin tiene «Encontrar mi Pin»
    for repetido in ('["Proyectos"', '["Compus"', '"Buscar Pin"'):
        assert repetido not in atajos
    assert "{!sinCompu && <TarjetaProyectos" in pant                 # Proyectos sigue a un toque en Inicio
    indice = _leer("indice.js")
    for quitado in ('id: "proyectos"', 'id: "a_compus"', 'id: "encontrar_pin"'):
        assert quitado in indice                                    # y en la lupa


def test_el_buscador_ofrece_preguntarle_a_onix_y_recuerda_lo_reciente():
    b = _leer("buscar.jsx")
    assert 't="Pedírselo a Ónix"' in b and "pedir(qt)" in b
    assert '"onix-buscar-recientes"' in b and "borrarRecientes" in b   # con una forma de borrarlas (Apple HIG)
    assert '"/api/buscar?q="' in b and '"/api/lista"' in b            # tus grabaciones, con la búsqueda de siempre
    assert "buscarEnPaginas(" in b                                     # adentro de las páginas de Ajustes
    for archivo in ("buscar.jsx", "indice.js", "ir.js", "buscar.css"):
        texto = _leer(archivo)
        assert "…" not in texto and "line-clamp: 3" not in texto and "ellipsis" not in texto


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_sinonimos_en_espanol():
    r = _node("""
      import { buscarIndice } from './src/indice.js';
      const yo = { cliente: false, conPin: true, tienePc: true, enTuRed: true, mod: () => true };
      const cli = { cliente: true, conPin: false, tienePc: false, enTuRed: true, mod: () => true };
      const t = (q, c = yo) => buscarIndice(q, c).map((e) => e.t);
      console.log(JSON.stringify({ desp: t('despertador'), cal: t('calorías'), compu: t('compu'), wifi: t('wifi'),
        lana: t('lana'), ine: t('ine'), nada: t('zzzz'), cliCompu: t('compu', cli), cliSus: t('suscriptores', cli) }));
    """)
    assert r["desp"][0] == "Alarmas y timers"
    assert r["cal"][0] == "Comida"
    assert "Tu PC" in r["compu"][:3]
    assert r["wifi"][0].startswith("Conectar el Pin a otro Wi")
    assert r["lana"][0] == "Dinero"
    assert r["ine"] == ["Vencimientos"]                  # tres letras: solo palabra completa (no «dinero»)
    assert r["nada"] == []
    assert "Tus compus" not in r["cliCompu"] and "Tu PC" not in r["cliCompu"]   # lo de Alex no le sale a un cliente
    assert r["cliSus"] == []
