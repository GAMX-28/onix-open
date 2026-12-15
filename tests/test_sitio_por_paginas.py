"""onixpin.com por páginas: un inicio corto y una página por tema, armadas desde nube/web/_fuente.html."""
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "nube" / "web"
PAGINAS = ["index", "compu", "clases", "cel", "claude", "pin", "por-dentro"]


def test_las_paginas_estan_al_dia_con_la_fuente():
    r = subprocess.run([sys.executable, str(RAIZ / "nube" / "armar_web.py"), "--ver"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + " (corre: python3 nube/armar_web.py)"


def test_cada_pagina_completa_y_sin_marcas():
    for p in PAGINAS:
        h = (WEB / f"{p}.html").read_text(encoding="utf-8")
        assert "<!--solo" not in h and "<!--secciones" not in h and "</html>" in h, p
        assert len(re.findall(r"<h1\b", h)) == 1, p
        assert "var(--lila)" not in h and "--negro:#000" not in h, p             # Obsidiana, sin lila ni negro puro
        if p != "index":
            assert 'href="/#invitacion"' in h and 'class="cierre"' in h and 'aria-current="page"' in h, p
    inicio = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="invitacion"' in inicio and 'class="dia"' in inicio and 'id="pin"' not in inicio and 'id="vida"' not in inicio
    for ruta in ("/compu", "/clases", "/cel", "/claude", "/pin", "/por-dentro"):
        assert f'href="{ruta}"' in inicio


def test_el_portal_sirve_las_paginas_y_la_fuente_no():
    portal = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    assert 'if ruta in ("/compu", "/clases", "/cel", "/claude", "/pin", "/por-dentro"):' in portal
    assert not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", "_fuente.html")          # /web/_fuente.html no se sirve


def test_robots_deja_entrar_a_cada_pagina():
    """/por-dentro no estaba en robots.txt (auditoría, 1 dic 2026): con «Disallow: /» al final, los buscadores no la
    veían. Cada página que arma nube/armar_web.py tiene que tener su «Allow»."""
    portal = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    robots = re.search(r'b"(User-agent: \*[^"]*)"', portal).group(1).replace("\\n", "\n").splitlines()
    rutas = re.findall(r'\("[\w-]+\.html", "(/[\w-]+)"', (RAIZ / "nube" / "armar_web.py").read_text(encoding="utf-8"))
    assert "/por-dentro" in rutas and len(rutas) >= 6
    for ruta in rutas:
        assert f"Allow: {ruta}" in robots, ruta
    assert robots[-1] == "Disallow: /"


def test_cada_seccion_con_su_aire_y_nada_debajo_de_la_barra():
    """El aire entre secciones sale de una sola regla (no de un estilo pegado a cada una) y la primera sección de
    una página de adentro siempre empieza debajo de la barra: antes #computadora traía su propio relleno y en /compu
    el texto quedaba tapado por el menú."""
    import re
    from pathlib import Path
    fuente = (Path(__file__).resolve().parent.parent / "nube" / "web" / "_fuente.html").read_text(encoding="utf-8")
    assert not re.search(r'<section[^>]*style="[^"]*padding-top', fuente)
    assert not re.search(r"#computadora\s*\{[^}]*padding-top", fuente)
    assert "main>section+section{padding-top:clamp(24px,3vw,44px)}" in fuente
    assert "body.pag main>section:first-child{padding-top:calc(76px + clamp(36px,6vw,88px))}" in fuente


def test_mismo_fondo_y_mismo_menu_en_todo_el_sitio():
    """Ninguna página arranca en claro (el brinco de color al cambiar de página), el menú de secciones va en todas
    (también en el inicio, en el cel) y el portal (entrar, tu cuenta, términos, aviso) lleva la misma barra."""
    import re
    import sys
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    web = raiz / "nube" / "web"
    for pag in ("index", "compu", "clases", "cel", "claude", "pin", "por-dentro"):
        h = (web / f"{pag}.html").read_text(encoding="utf-8")
        assert 'class="claro"' not in h and "arriba-claro" not in re.search(r"<body[^>]*>", h).group(0)
        assert '<nav class="secciones"' in h and "@view-transition{navigation:auto}" in h
        for ruta in ("/compu", "/clases", "/cel", "/claude", "/pin", "/por-dentro"):
            assert f'href="{ruta}"' in h
    sys.path.insert(0, str(raiz / "nube"))
    import armar_web
    import portal_cuenta as PC
    assert [r for r, _ in PC.SITIO_PAGINAS] == [p[1] for p in armar_web.MENU]       # el mismo menú, en el mismo orden
    assert [n for _, n in PC.SITIO_PAGINAS] == [p[2] for p in armar_web.MENU]
    barra = PC.barra_sitio("/entrar")
    assert 'href="/entrar" aria-current="page"' in barra and "Pedir invitación" in barra
    assert "Abrir mi Ónix" in PC.barra_sitio("/cuenta", sesion=True)
    portal = (raiz / "nube" / "portal.py").read_text(encoding="utf-8")
    estilo = portal.split('ESTILO = """')[1].split('"""')[0]
    assert "#FFFFFF" not in estilo and "#000000" not in estilo and "--f: #0F1211" in estilo
    assert "html.app { --f: #E9EAE5" in estilo                 # el tema claro solo dentro de la app
    assert "__BARRA__<main>" in estilo and "html.app .sitio" in PC.BARRA_CSS


def test_revision_de_la_pagina_noviembre():
    """Lo que salió de revisar la página contra docs/DESIGN.md: sin blanco puro en los ojos, sin iPhone dibujado
    (captura real), la columna de descripciones alineada, renglones con línea en vez de cuadrícula de 3 y un solo
    formulario a la vista en el inicio."""
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    fuente = (raiz / "nube" / "web" / "_fuente.html").read_text(encoding="utf-8")
    assert ".ojo span{display:block;width:100%;height:100%;border-radius:50%;background:var(--crema);" in fuente
    assert 'src="/web/app-inicio.webp"' in fuente and "Jueves 5 de noviembre" not in fuente
    assert ".tel .tel-isla,.tel .tel-estado,.tel .tel-tabs,.tel .tel-barrita{display:none}" in fuente
    assert (raiz / "nube" / "web" / "app-inicio.webp").stat().st_size < 80_000
    assert ".momento{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,8fr)" in fuente
    assert ".cosas{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))" in fuente
    assert '<details class="abrir-coment">' in fuente and "Enviar comentario" not in fuente
    assert '<h2 class="para-lector">Lo que hace en tu compu</h2>' in fuente


def test_portada_con_la_isla_funcionando_y_cel_mas_corto():
    """La portada enseña el producto (la isla funcionando junto al saludo) y la página del cel bajó de texto."""
    import re
    from pathlib import Path
    web = Path(__file__).resolve().parent.parent / "nube" / "web"
    inicio = (web / "index.html").read_text(encoding="utf-8")
    portada = re.search(r'<section class="portada".*?</section>', inicio, re.S).group(0)
    assert 'id="frases"' in portada and 'class="pantalla"' in portada and 'id="hola"' in portada
    assert '<template id="p-cc">' in portada and inicio.count('id="frases"') == 1
    assert '<section id="computadora"' not in inicio                 # no se repite la misma demo dos veces
    cel = re.sub(r"<(script|style|svg)\b.*?</\1>", "", (web / "cel.html").read_text(encoding="utf-8"), flags=re.S)
    main = re.search(r"<main>(.*)</main>", cel, re.S).group(1)
    assert len(re.sub(r"<[^>]+>", " ", main).split()) < 1280         # (subió con Gym, 19-nov, «Más en tu cel» y Mensajes, 1-dic, y Tor en Mensajes, 3-dic)


def test_la_portada_no_trae_reglas_de_la_portada_vieja():
    """En pantallas de 1500 px o más quedaba una regla de la portada anterior que hacía los ojos de 1,120 px de ancho:
    el ojo derecho quedaba detrás de la pantalla de la demo y el botón se iba abajo."""
    from pathlib import Path
    fuente = (Path(__file__).resolve().parent.parent / "nube" / "web" / "_fuente.html").read_text(encoding="utf-8")
    assert fuente.count(".cara{") == 1 and "min(92vw,1120px)" not in fuente
    assert ".portada{min-height" not in fuente


def test_rediseno_con_la_paleta_de_hoy():
    """El rediseño de noviembre: misma paleta Obsidiana, sin colores sueltos, una voz (Ónix en primera persona),
    un solo verbo para la invitación, «Un día con Ónix» en el inicio y un cierre distinto en cada página."""
    import re
    from pathlib import Path
    raiz = Path(__file__).resolve().parent.parent
    fuente = (raiz / "nube" / "web" / "_fuente.html").read_text(encoding="utf-8")
    css = fuente[fuente.index("<style>"):fuente.index("</style>")]
    for color in ("--negro:#0F1211", "--carbon:#161A18", "--grafito:#222725", "--piedra:#959A95", "--crema:#E6E7E2",
                  "--cempa:#D9A04A"):
        assert color in css                                            # la paleta de hoy, igual
    for suelto in ("#ffd45c", "#141312", "#8e9097", "#2a2825", "#2c2a27", "#1c1c1e", "#0c1220", "#1c2740", "#6ee7a8"):
        assert suelto not in css.lower(), suelto                       # nada de amarillo, cafés, grises de iOS ni menta
    assert '<meta name="theme-color" content="#0F1211">' in fuente and "color-scheme:dark" in css and "::selection" in css
    assert 'fill="#000"/><circle cx="322"' not in fuente               # el logo sin negro y blanco puros
    assert "Solicitar invitación" not in fuente and "Solicita tu invitación" not in fuente
    assert "Ya tengo cuenta" not in fuente and "cualquier celular" not in fuente and "al instante" not in fuente
    assert "En beta, por invitación" in fuente and "7 días gratis" not in fuente and "iPhone o Android" in fuente
    assert "Estamos dando acceso" not in fuente and "Te escribiremos" not in fuente
    assert '<details class="mensaje-opc">' in fuente and fuente.count("<details><summary>") >= 4   # preguntas frecuentes
    assert "Render del Pin. Todavía no está a la venta." in fuente
    sys.path.insert(0, str(raiz / "nube"))
    import armar_web
    paginas = armar_web.armar()
    assert "Un día con Ónix." in paginas["index.html"] and "Todo lo que hace, por partes." not in paginas["index.html"]
    frases = [re.search(r'<h2 id="t-cierre" class="frase">(.*?)</h2>', h).group(1) for a, h in paginas.items() if a != "index.html"]
    assert len(frases) == len(set(frases)) == 6                        # cada página cierra distinto
    titulos = [re.search(r"<title>(.*?)</title>", h).group(1) for h in paginas.values()]
    assert len(set(titulos)) == len(titulos)
    assert "/claude" not in [p[1] for p in armar_web.MENU]             # Con Claude va en el pie


def test_en_tu_cel_ensena_la_rutina_con_las_figuras_de_la_app():
    """En tu cel › Gym: la rutina personalizada con las mismas figuras de «Cómo hacerlo» (cuadros de figuras.json)."""
    import json
    cel = (RAIZ / "nube" / "web" / "cel.html").read_text(encoding="utf-8")
    assert 'id="gym-fig"' in cel and "Tu rutina, hecha para ti." in cel and "/web/figuras.json" in cel
    figs = json.loads((RAIZ / "nube" / "web" / "figuras.json").read_text(encoding="utf-8"))
    for anim in ("sentadilla", "press_banca", "remo_inclinado", "hip_thrust", "laterales", "lagartija"):
        assert f'data-anim="{anim}"' in cel and len(figs[anim]["cuadros"]) >= 12
        assert all("<script" not in c for c in figs[anim]["cuadros"])
    portal = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    assert '".json": "application/json"' in portal


def test_mensajes_y_tor_dicen_solo_lo_cierto():
    """Mensajes (6.00) en el inicio, En tu cel y Por dentro: lo que de verdad hace la nube (paquetes que no puede abrir,
    olvida quién mandó cada uno en menos de 15 min), Tor con su propio renglón y el ícono de capas (genérico, no la
    marca de Tor), el .onion solo como lo de la nube de GAMZ y «próximamente» para las demás, el Walkie nunca de
    extremo a extremo y nada exagerado. Además, la nota de lo que sí ve la nube salía arriba del título en el cel
    angosto: en la vista de columna no tenía orden y quedaba antes que todo."""
    fuente = (WEB / "_fuente.html").read_text(encoding="utf-8")
    assert ".cel .nota-cel{order:5}" in fuente and 'class="tenue nota-cel"' in fuente
    capas = '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="3"/></svg>'
    for p in ("index", "cel", "por-dentro"):
        h = (WEB / f"{p}.html").read_text(encoding="utf-8")
        texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", "", h, flags=re.S)))
        assert "menos de 15 minutos" in texto and "Por Tor" in texto and capas in h, p
        assert "con o sin Tor" in texto or "el cifrado de extremo a extremo no cambia" in texto, p
        for exagerado in ("inhackeable", "nivel militar", "anonimato", "anónim", "indetectable", "gobierno",
                          "ni el servidor puede", "el servidor no lo lee", "la nube no puede leer"):
            assert exagerado not in texto.lower(), (p, exagerado)
    cel = (WEB / "cel.html").read_text(encoding="utf-8")
    assert "Funciona por Tor</b>" in cel and "marcadas «Sin cifrado de extremo a extremo»" in cel
    por = (WEB / "por-dentro.html").read_text(encoding="utf-8")
    assert '<section id="mensajeria"' in por and '<section id="tor"' in por
    assert "Para tu nube, próximamente." in por and "Así corre hoy en la nube de GAMZ" in por and "HARICA" in por
    assert "No van de extremo a extremo" in por and "Todavía no tiene una auditoría formal." in por
    for p in ("index", "cel"):                       # el .onion no se vende como algo que ya tiene cada cliente
        assert ".onion" not in (WEB / f"{p}.html").read_text(encoding="utf-8"), p
