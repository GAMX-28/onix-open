"""Arma las páginas de onixpin.com a partir de nube/web/_fuente.html (todas las secciones, estilos y scripts en un
solo lugar). Sale un inicio corto y una página por tema: /clases, /compu, /cel, /pin y /claude.

    python3 nube/armar_web.py          las escribe en nube/web/
    python3 nube/armar_web.py --ver    solo dice si están al día (lo usa la prueba)

Se edita _fuente.html y se vuelve a correr; las .html de las páginas no se editan a mano.
"""
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
SITIO = "https://onixpin.com"

# página: (archivo, ruta, nombre en el menú, título, descripción, secciones, ¿arranca en claro?)
# El orden es el del menú; Con Claude no va arriba (va en el pie y desde En tu compu), ver MENU.
PAGINAS = [
    ("index.html", "/", "Inicio", "Ónix, tu asistente personal en la compu y el cel",
     "Le pides algo y lo hace. Graba tus clases, te recuerda tus entregas, abre tus apps y pone tu música. "
     "En beta, por invitación.",
     ["portada", "dia", "cuidado", "invitacion"], False),
    ("clases.html", "/clases", "Clases", "Graba y resume tus clases con Ónix",
     "Graba tu clase y te da la transcripción, el resumen, un repaso y tus pendientes. También te dice qué "
     "tienes que entregar esta semana.", ["clases", "entregas", "masclases", "cierre"], False),
    ("compu.html", "/compu", "En tu compu", "Controla tu compu con la voz | Ónix",
     "Vive en una isla de vidrio arriba de tu pantalla. Le dices «Ónix» y abre lo que sea, pone tu música, manda "
     "mensajes, te explica lo que ves con un dibujo, hace tus gráficas, convierte tus videos y usa tu compu por ti.",
     ["computadora", "ensena", "gomita", "lejos", "programa", "privado", "mascompu", "cuidado", "cierre"], False),
    ("cel.html", "/cel", "En tu cel", "Tu asistente en el cel, aunque la compu esté apagada | Ónix",
     "Ónix en tu cel, iPhone o Android: tu comida y tu dieta, tu rutina, tus gastos, tus llamadas y tu correo "
     "cuando no estás. Y Mensajes cifrados de extremo a extremo con tus amigos.", ["celular", "mensajes", "vida", "mascel", "llamadas", "cierre"], False),
    ("pin.html", "/pin", "Pin", "Ónix Pin, tu asistente de bolsillo",
     "Ónix Pin: un botón para grabar tu clase, le hablas sin sacar el celular y platicas Pin con Pin. "
     "Todavía no está a la venta.", ["pin", "caratulas", "maspin", "cierre"], False),
    ("claude.html", "/claude", "Con Claude", "Ónix para quien programa con Claude",
     "Cuánto te queda de uso, avisos cuando Claude Code termina o te necesita y el conector para Claude.",
     ["claude", "programa", "masclaude", "cierre"], False),
    ("por-dentro.html", "/por-dentro", "Por dentro", "Cómo funciona Ónix por dentro | Ónix",
     "Un Pin que escucha, tu compu que trabaja, tu nube que la cubre y Claude solo para lo que hay que pensar. El "
     "modo privado con Venice, los mensajes cifrados, Tor, la seguridad y cómo se conecta el Pin, explicados.",
     ["pordentro", "viaje", "privado", "seguro", "mensajeria", "tor", "detalles", "conexion", "hardware", "cifras",
      "cierre"], False),
]
# lo que sale en el menú de arriba (y en el renglón del cel); portal_cuenta.SITIO_PAGINAS debe ser igual
MENU = [p for p in PAGINAS[1:] if p[1] != "/claude"]

# cómo cierra cada página: una frase que repite la promesa con otras palabras, distinta en cada una
CIERRES = {
    "/clases": ("Tu próxima clase, ya en apuntes.",
                "Graba, resume y te recuerda lo que toca entregar. En beta, por invitación."),
    "/compu": ("Díselo y sigue con lo tuyo.",
               "Funciona en Mac y Windows. En beta, por invitación."),
    "/cel": ("Tu Ónix también va contigo.",
             "En el cel, iPhone o Android desde el navegador, aunque la compu esté apagada. En beta."),
    "/pin": ("Mientras llega el Pin, Ónix ya funciona.",
             "El Pin todavía no está a la venta. En la compu y en el cel ya se puede usar, por invitación."),
    "/por-dentro": ("Ya sabes cómo funciona. Ahora pruébalo.",
                    "En Mac, Windows y el cel, y pronto en el Pin. En beta, por invitación."),
    "/claude": ("Sigue programando. Ónix te avisa.",
                "Te dice cuánto te queda de Claude y te avisa cuando Claude Code termina. Por invitación."),
}

# «Un día con Ónix»: momentos reales, cada uno con lo que hace Ónix y una liga a su página
DIA = [
    ("En clase", "«Graba la clase de Física II»", "Te da la transcripción, el resumen y tus pendientes.",
     "/clases", "Ver cómo toma tus apuntes",
     '''<div class="dc"><div class="dc-cab"><b>Física II: ley de Gauss</b><small class="num">Hoy, 9:30 a 10:58</small></div>
        <div class="dc-fila"><span>Lo importante</span><p>El flujo eléctrico por una superficie cerrada depende solo de la carga que encierra.</p></div>
        <div class="dc-fila"><span>Pendiente</span><p>Entregar los ejercicios 3 al 9 el lunes.</p></div>
        <div class="dc-fila"><span>Repaso</span><p>Tarjetas para el examen del viernes.</p></div></div>'''),
    ("Entre clases", "«¿Qué tengo que entregar esta semana?»", "Lee tu calendario de Canvas y te avisa antes.",
     "/clases", "Ver tus entregas",
     '''<div class="dc"><div class="dc-cab"><b>Esta semana</b><small>3 entregas</small></div>
        <div class="dc-fila"><span>Lun</span><p>Ejercicios 3 al 9<small>Física II</small></p></div>
        <div class="dc-fila"><span>Mié</span><p>Reporte de práctica 4<small>Química</small></p></div>
        <div class="dc-fila dc-pronto"><span>Vie</span><p>Examen parcial<small>Te avisa el miércoles para que repases.</small></p></div></div>'''),
    ("En la compu", "«Pon Blinding Lights en Spotify»", "Vive arriba de tu pantalla y la gomita te dice cómo va.",
     "/compu", "Ver lo que hace en tu compu",
     '''<div class="dc dc-isla"><div class="dc-pant"><div class="dc-pill"><span class="gm-hueco lugar-gm"></span><div><b>Ya suena Blinding Lights</b><small>The Weeknd, en Spotify</small></div></div></div>
        <div class="dc-fila"><span>También</span><p>«Mándale a Sofi que ya voy», «Apaga la compu en 30 minutos» o «Hazme una gráfica de esta tabla».</p></div></div>'''),
    ("A la hora de comer", "«Apunta lo que comí»", "Le tomas foto y calcula más o menos las calorías.",
     "/cel", "Ver lo que hace en tu cel",
     '''<div class="dc"><div class="dc-cab"><b>Chilaquiles verdes con pollo</b><small class="num">14:20</small></div>
        <div class="dc-fila"><span>Esta comida</span><p class="num">Unas 650 kcal, 34 g de proteína</p></div>
        <div class="dc-fila"><span>Hoy llevas</span><p class="num">1,240 kcal y 86 de 140 g de proteína</p></div></div>'''),
    ("En la tarde", "«Hazme una PCB en KiCad de un parpadeador con un 555»",
     "Abre KiCad y lo usa por ti: ve tu pantalla, da clic y escribe mientras lo ves.",
     "/compu", "Ver cómo usa tu compu",
     '''<div class="dc"><div class="dc-cab"><b>KiCad: parpadeador con 555</b><small>Usando tu compu</small></div>
        <div class="dc-fila"><span>Abrió</span><p>KiCad, con un proyecto nuevo</p></div>
        <div class="dc-fila"><span>Dibujó</span><p>El 555, el LED, sus resistencias y el capacitor</p></div>
        <div class="dc-fila dc-pronto"><span>Ahora</span><p>Acomoda la placa<small>Si algo no te late, lo paras cuando quieras.</small></p></div></div>'''),
    ("Lejos de tu compu", "«Enséñame mi compu»", "Ves tu pantalla en el cel y la mueves con el dedo.",
     "/compu", "Ver cómo se maneja desde el cel",
     '''<div class="dc"><div class="dc-cab"><b>Tu compu, en vivo</b><small>Desde tu cel</small></div>
        <div class="dc-fila"><span>Tocas</span><p>Y da clic donde pusiste el dedo</p></div>
        <div class="dc-fila"><span>Arrastras</span><p>El dedo funciona como trackpad</p></div>
        <div class="dc-fila dc-pronto"><span>Acercas</span><p>Para leer nítido<small>Y si quieres, te manda una captura al cel.</small></p></div></div>'''),
    ("Cuando es personal", "«Cámbiate a modo privado»", "Platicas con un modelo en Venice y no se guarda nada.",
     "/por-dentro", "Ver el modo privado",
     '''<div class="dc"><div class="dc-cab"><b>Modo privado</b><small>Con Venice</small></div>
        <div class="dc-fila"><span>Se guarda</span><p>Nada: ni historial, ni registros, ni chat</p></div>
        <div class="dc-fila"><span>Puede</span><p>Platicar, escribir y ver tu pantalla</p></div>
        <div class="dc-fila dc-pronto"><span>No hace</span><p>Clics, correos ni compras<small>Para eso regresas a Ónix normal.</small></p></div></div>'''),
    ("Con tus amigos", "Mensajes cifrados de extremo a extremo",
     "Uno a uno o en grupo, con texto y notas de voz. Ónix, el asistente, no los lee. También funciona por Tor.",
     "/cel#mensajes", "Ver Mensajes",
     '''<div class="dc"><div class="dc-cab"><b>Chat con Ana</b><small>Cifrado de extremo a extremo</small></div>
        <div class="dc-fila"><span>La nube</span><p>Solo guarda paquetes que no puede abrir.<small>Y olvida quién mandó cada uno en menos de 15 minutos.</small></p></div>
        <div class="dc-fila"><span>En persona</span><p>Comparan sus números de seguridad con un QR.</p></div>
        <div class="dc-fila"><span>Se borran</span><p>Solos, en 7 días.<small>Un grupo puede bajarlo a 24 horas o a 1 hora.</small></p></div>
        <div class="dc-fila"><span><svg class="ico-capas" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="3"/></svg>Por Tor</span><p>Si tu cel se conecta por Tor, Mensajes te lo marca.<small>Cifrado de extremo a extremo con o sin Tor.</small></p></div></div>'''),
    ("En la noche", "«¿Cómo quedamos del fin de semana?»", "Lleva la cuenta y te dice quién le paga a quién.",
     "/cel", "Ver cómo divide gastos",
     '''<div class="dc"><div class="dc-cab"><b>Fin de semana en Valle</b><small class="num">$5,640 entre 4</small></div>
        <div class="dc-fila"><span>Sofi a Luis</span><p class="num">$990</p></div>
        <div class="dc-fila"><span>Sofi a Ana</span><p class="num">$420</p></div>
        <div class="dc-fila"><span>Tú a Ana</span><p class="num">$450</p></div></div>'''),
]


def _demo(seccion):
    """El bloque <div class="demo"> (la isla funcionando y las frases) de la sección de la compu, con sus plantillas."""
    i = seccion.index('<div class="demo">')
    nivel = 0
    for m in re.finditer(r"<div\b|</div>", seccion[i:]):
        nivel += 1 if m.group(0).startswith("<div") else -1
        if nivel == 0:
            plantillas = "".join(re.findall(r'<template id="p-[^"]+">.*?</template>', seccion, re.S))
            return seccion[i:i + m.end()] + plantillas         # lo que sale en el panel de la isla con cada frase
    raise ValueError("la demo de la compu no cierra")


def _secciones(main):
    """{nombre: html} de cada <section> de la fuente, en su orden."""
    out = {}
    for m in re.finditer(r"<section\b([^>]*)>.*?</section>", main, re.S):
        attrs = m.group(1)
        ident = re.search(r'\bid="([^"]+)"', attrs)
        nombre = ident.group(1) if ident else ("portada" if "portada" in attrs else
                                               "cuidado" if "t-cuidado" in attrs else None)
        if nombre:
            out[nombre] = m.group(0)
    return out


def _solo(html, pagina):
    """Deja lo marcado <!--solo:x--> … <!--/solo--> solo en la página x."""
    def cambia(m):
        return m.group(2) if m.group(1) == pagina else ""
    return re.sub(r"[ \t]*<!--solo:(\w+)-->\n?(.*?)[ \t]*<!--/solo-->\n?", cambia, html, flags=re.S)


def _dia():
    filas = "\n".join(f'''    <div class="momento">
      <div class="m-texto"><p class="m-cuando">{cuando}</p><h3>{dice}</h3><p>{hago}</p><a class="liga" href="{ruta}">{liga}</a></div>
      {vista}
    </div>''' for cuando, dice, hago, ruta, liga, vista in DIA)
    return f'''<section class="dia" aria-labelledby="t-dia">
  <div class="cont">
    <h2 id="t-dia">Un día con Ónix.</h2>
{filas}
  </div>
</section>'''


def _cierre(ruta):
    frase, linea = CIERRES[ruta]
    return f'''<section class="cierre" aria-labelledby="t-cierre">
  <div class="cont">
    <h2 id="t-cierre" class="frase">{frase}</h2>
    <div class="cierre-pie"><p>{linea}</p><a class="boton" href="/#invitacion">Pedir invitación</a></div>
  </div>
</section>'''


def armar():
    """{archivo: html} de todas las páginas."""
    fuente = (WEB / "_fuente.html").read_text(encoding="utf-8")
    i, j = fuente.index("<main>") + len("<main>"), fuente.index("</main>")
    antes, main, despues = fuente[:i], fuente[i:j], fuente[j:]
    secs = _secciones(main)
    salida = {}
    for archivo, ruta, nombre, titulo, desc, orden, claro in PAGINAS:
        pagina = archivo[:-5]
        piezas = []
        for k, s in enumerate(orden):
            h = _dia() if s == "dia" else _cierre(ruta) if s == "cierre" else secs[s]
            if s == "portada":                     # la isla funcionando va junto al saludo
                h = h.replace("<!--demo-->", _demo(secs["computadora"]))
            if k == 0 and pagina != "index":
                # la primera sección es el encabezado de la página: su h2 pasa a ser el h1 (mismo tamaño) y pierde
                # el espacio de arriba que traía por ir después de otra sección
                h = re.sub(r'(<section\b[^>]*?)\s+style="padding-top:[^"]*"', r"\1", h, count=1)
                h = re.sub(r"<h2\b([^>]*)>(.*?)</h2>", r'<h1 class="como-h2"\1>\2</h1>', h, count=1, flags=re.S)
            piezas.append(h)
        cabeza = antes
        cabeza = re.sub(r"<title>.*?</title>", f"<title>{titulo}</title>", cabeza, count=1, flags=re.S)
        cabeza = re.sub(r'(<meta name="description" content=")[^"]*"', lambda m: m.group(1) + desc + '"', cabeza, count=1)
        cabeza = re.sub(r'(<link rel="canonical" href=")[^"]*"', lambda m: m.group(1) + SITIO + ruta + '"', cabeza, count=1)
        cabeza = re.sub(r'(<meta property="og:url" content=")[^"]*"', lambda m: m.group(1) + SITIO + ruta + '"', cabeza, count=1)
        cabeza = re.sub(r'(<meta property="og:title" content=")[^"]*"', lambda m: m.group(1) + titulo + '"', cabeza, count=1)
        cabeza = re.sub(r'(<meta property="og:description" content=")[^"]*"', lambda m: m.group(1) + desc + '"', cabeza, count=1)
        clases = " ".join(c for c in ("pag" if pagina != "index" else "", "arriba-claro" if claro else "") if c)
        cabeza = cabeza.replace("<body>", f'<body class="{clases}">' if clases else "<body>", 1)
        cabeza = cabeza.replace(f'<a class="opc" href="{ruta}">', f'<a class="opc" href="{ruta}" aria-current="page">')
        menu = "".join(f'<a href="{r}"{" aria-current=" + chr(34) + "page" + chr(34) if r == ruta else ""}>{n}</a>'
                       for _a, r, n, *_ in MENU)
        cabeza = cabeza.replace("<!--secciones-->", f'<nav class="secciones" aria-label="Secciones">{menu}</nav>')
        if pagina == "index":
            cabeza = cabeza.replace('href="/#invitacion"', 'href="#invitacion"')
        pie = despues.replace(f'<a href="{ruta}">', f'<a href="{ruta}" aria-current="page">', 1)   # el pie también dice dónde estás
        html = _solo(cabeza + "\n" + "\n\n".join(piezas) + "\n" + pie, pagina)
        salida[archivo] = html
    return salida


if __name__ == "__main__":
    paginas = armar()
    if "--ver" in sys.argv:
        viejas = [a for a, h in paginas.items() if not (WEB / a).is_file() or (WEB / a).read_text(encoding="utf-8") != h]
        print("Al día" if not viejas else "Falta volver a armar: " + ", ".join(viejas))
        sys.exit(1 if viejas else 0)
    for archivo, html in paginas.items():
        (WEB / archivo).write_text(html, encoding="utf-8")
        print(f"{archivo}: {len(html) // 1024} KB")
