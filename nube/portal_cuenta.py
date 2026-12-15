"""«Tu cuenta» en onixpin.com, como la de cualquier servicio en la web: tu información, seguridad, plan y
facturación, lo que conectaste, tus datos y privacidad, y eliminar la cuenta. Lo llama portal.py.

Es una página ancha con su propia hoja (Obsidiana e IBM Plex, como la app y la página): en la compu lleva el índice
a la izquierda y en el cel va todo en una columna. Las pantallas de un solo paso (cambiar contraseña, dos pasos,
dirección, eliminar) siguen siendo las de siempre.

`P` es el módulo del portal, para no importarlo dos veces cuando corre como __main__.
"""
import json
import re
import time

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
REDES = {"google": "Google", "spotify": "Spotify", "apple": "Apple"}
NOMBRE_MAX = 60

# ------------------------------------------------------------------ lo que comparten todas las páginas del portal
# La barra de onixpin.com (la misma de nube/web/_fuente.html, con sus medidas) para que entrar, tu cuenta, los
# términos y el aviso no se sientan como otro sitio: mismo menú, mismo fondo. Dentro de la app (iPhone o la de
# pantalla de inicio) no sale: ahí la página es una pantalla de la app y sigue el tema del sistema.
SITIO_PAGINAS = (("/clases", "Clases"), ("/compu", "En tu compu"), ("/cel", "En tu cel"), ("/pin", "Pin"),
                 ("/por-dentro", "Por dentro"))

# antes de pintar: ¿es la app? (así no parpadea el tema ni la barra)
TEMA_JS = ("<script>(function(){var d=document.documentElement,a=false;try{a=!!window.Capacitor||!!navigator.standalone||"
           "(window.matchMedia&&matchMedia('(display-mode: standalone)').matches)}catch(e){}"
           "if(a){d.classList.add('app')}else{var m=document.querySelectorAll('meta[name=theme-color]');"
           "for(var i=0;i<m.length;i++)m[i].setAttribute('content','#0F1211')}})();</script>")

FUENTES_CSS = """@font-face{font-family:"IBM Plex Sans";src:url(/web/plex-regular.woff2) format("woff2");font-weight:400;font-display:swap}
@font-face{font-family:"IBM Plex Sans";src:url(/web/plex-medium.woff2) format("woff2");font-weight:500;font-display:swap}
@font-face{font-family:"IBM Plex Sans";src:url(/web/plex-semibold.woff2) format("woff2");font-weight:600;font-display:swap}
"""

BARRA_CSS = """
.sitio{position:absolute;inset:0 0 auto 0;z-index:5;view-transition-name:barra;font:15px/1.5 "IBM Plex Sans",-apple-system,system-ui,sans-serif;-webkit-user-select:none;user-select:none}
.sitio .cont{display:flex;align-items:center;justify-content:space-between;height:76px;max-width:clamp(1180px,80vw,1520px);margin:0 auto;padding:0 clamp(20px,5vw,64px)}
.sitio .logo{display:inline-flex;align-items:center;gap:10px;text-decoration:none;font-weight:600;font-size:19px;letter-spacing:-.01em;color:#E6E7E2}
.sitio .logo svg{width:30px;height:30px}
.sitio nav{display:flex;align-items:center;gap:26px}
.sitio nav a:not(.boton){text-decoration:none;color:#959A95}
.sitio nav a:not(.boton):hover,.sitio nav a[aria-current=page]:not(.boton){color:#E6E7E2}
.sitio .boton{display:inline-flex;align-items:center;height:40px;padding:0 16px;border-radius:8px;background:#E6E7E2;color:#0F1211;text-decoration:none;font-weight:500;font-size:15px}
.sitio .boton:hover{background:#F4F5F1}
.sitio a:focus-visible{outline:2px solid #E6E7E2;outline-offset:3px;border-radius:4px}
.sitio-sec{display:none}
@media (max-width:1000px){.sitio nav{gap:20px}}
@media (max-width:920px){
  .sitio nav .opc{display:none}.sitio nav{gap:18px}
  .sitio-sec{display:flex;justify-content:space-between;position:absolute;inset:66px 0 auto 0;z-index:5;gap:14px;overflow-x:auto;scrollbar-width:none;padding:8px clamp(20px,5vw,64px) 12px;font:15px/1.5 "IBM Plex Sans",-apple-system,system-ui,sans-serif;white-space:nowrap}
  .sitio-sec::-webkit-scrollbar{display:none}
  @media (max-width:400px){.sitio-sec{font-size:14px;gap:9px}}
  .sitio-sec a{text-decoration:none;color:#959A95;padding:6px 0}
  .sitio-sec a[aria-current=page]{color:#E6E7E2;box-shadow:0 2px 0 #D9A04A}
}
html.app .sitio,html.app .sitio-sec{display:none}
@view-transition{navigation:auto}
::view-transition-old(root),::view-transition-new(root){animation-duration:.2s}
@media (prefers-reduced-motion:reduce){@view-transition{navigation:none}}
"""

LOGO_SVG = ('<svg viewBox="0 0 1024 1024" aria-hidden="true"><rect width="1024" height="1024" rx="230" fill="#000"/>'
            '<circle cx="322" cy="512" r="118" fill="#fff"/><circle cx="702" cy="512" r="118" fill="#fff"/></svg>')


def barra_sitio(actual="", sesion=False):
    """El menú de onixpin.com. actual: la ruta de esta página; sesion: ya entró (cambia lo de la derecha)."""
    def liga(ruta, nombre, clase=""):
        c = f' class="{clase}"' if clase else ""
        aqui = ' aria-current="page"' if ruta == actual else ""
        return f'<a{c} href="{ruta}"{aqui}>{nombre}</a>'
    paginas = "".join(liga(r, n, "opc") for r, n in SITIO_PAGINAS)
    derecha = (liga("/cuenta", "Tu cuenta") + '<a class="boton" href="/?ir=1">Abrir mi Ónix</a>' if sesion else
               liga("/entrar", "Entrar") + '<a class="boton" href="/#invitacion">Pedir invitación</a>')
    fila = "".join(liga(r, n) for r, n in SITIO_PAGINAS)
    return (f'<header class="sitio"><div class="cont"><a class="logo" href="/" translate="no" aria-label="Ónix, inicio">{LOGO_SVG}Ónix</a>'
            f'<nav aria-label="Principal">{paginas}{derecha}</nav></div></header>'
            f'<nav class="sitio-sec" aria-label="Secciones">{fila}</nav>')


HOJA = """<!doctype html><html lang="es-MX"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#E9EAE5" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0F1211" media="(prefers-color-scheme: dark)">
<meta name="robots" content="noindex">
<link rel="apple-touch-icon" href="/web/icono-180.png"><link rel="icon" href="/web/icono.svg" type="image/svg+xml">
<title>__TITULO__</title>
__TEMA__<style>
__FUENTES__:root { --fondo:#0F1211; --hoja:#151918; --campo:#232826; --linea:rgba(230,231,226,.12);
  --tinta:#E6E7E2; --tinta-2:rgba(230,231,226,.78); --tinta-3:#999A97; --mal:#DB6D60; --bien:#97BBAA; --sobre-mal:#0F1211; color-scheme: dark; }
@media (prefers-color-scheme: light) { html.app { --fondo:#E9EAE5; --hoja:#F4F5F1; --campo:#DADCD6; --linea:rgba(23,27,25,.14); --tinta:#171B19;
  --tinta-2:rgba(23,27,25,.80); --tinta-3:#5C605D; --mal:#A8372E; --bien:#386652; --sobre-mal:#F4F5F1; color-scheme: light; } }
__BARRA_CSS__
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html { -webkit-text-size-adjust: 100%; scroll-behavior: smooth; scroll-padding-top: 24px; }
body { margin: 0; background: var(--fondo); color: var(--tinta); font: 17px/1.5 "IBM Plex Sans", -apple-system, system-ui, sans-serif; }
a { color: inherit; }
.marco { max-width: 1080px; margin: 0 auto; padding: 132px 24px calc(env(safe-area-inset-bottom) + 72px); display: grid;
  grid-template-columns: 220px minmax(0, 1fr); gap: 0 72px; align-items: start; }
.cabeza { grid-column: 1 / -1; margin: 0 0 44px; }
h1 { font-size: clamp(34px, 5vw, 48px); line-height: 1.08; font-weight: 600; letter-spacing: -.025em; margin: 0 0 10px; }
.quien { margin: 0; color: var(--tinta-3); overflow-wrap: anywhere; }
.quien b { color: var(--tinta); font-weight: 500; }
.cabeza { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 16px 32px; }
.salidas { display: flex; flex-wrap: wrap; gap: 10px; }
html.app .marco { padding-top: calc(env(safe-area-inset-top) + 28px); }
html:not(.app) .salidas .lleno { display: none; }       /* en la web ese botón ya está en el menú */
.indice { position: sticky; top: 24px; display: grid; gap: 2px; margin: 0; padding: 0; list-style: none; }
.indice a { display: flex; align-items: center; min-height: 44px; padding: 0 12px; margin-left: -12px; border-radius: 12px; text-decoration: none; color: var(--tinta-3); font-weight: 500; font-size: 16px; }
.indice a:hover { color: var(--tinta); background: var(--linea); }
.indice a.rojo { color: var(--mal); }
section { padding: 0 0 56px; }
section:last-child { padding-bottom: 0; }
h2 { font-size: 24px; line-height: 1.2; font-weight: 600; letter-spacing: -.015em; margin: 0 0 6px; }
.de-que { margin: 0 0 18px; color: var(--tinta-3); max-width: 60ch; }
.r { display: flex; align-items: center; justify-content: space-between; gap: 12px 24px; flex-wrap: wrap; padding: 18px 0; border-top: 1px solid var(--linea); }
.r:last-child { border-bottom: 1px solid var(--linea); }
.r > div:first-child { flex: 1 1 260px; min-width: 0; }
.t { font-weight: 500; }
.s { color: var(--tinta-3); font-size: 15px; overflow-wrap: anywhere; }
.b { display: inline-flex; align-items: center; justify-content: center; min-height: 44px; padding: 0 18px; border-radius: 12px; border: 1px solid var(--linea);
  background: transparent; color: var(--tinta); font: 500 16px/1.2 "IBM Plex Sans", -apple-system, system-ui, sans-serif; text-decoration: none; cursor: pointer; white-space: nowrap;
  transition: transform .12s cubic-bezier(.2,.8,.2,1), background-color .12s; }
.b:hover { background: var(--linea); } .b:active { transform: scale(.97); }
.b.lleno { background: var(--tinta); color: var(--fondo); border-color: var(--tinta); }
.b.rojo { background: var(--mal); color: var(--sobre-mal); border-color: var(--mal); }
a:focus-visible, button:focus-visible, input:focus-visible { outline: 2px solid var(--tinta); outline-offset: 2px; }
.nombre { display: flex; gap: 10px; flex-wrap: wrap; flex: 1 1 320px; justify-content: flex-end; }
.nombre input { flex: 1 1 200px; min-width: 0; max-width: 320px; height: 44px; padding: 0 14px; border-radius: 12px; border: 1px solid transparent; background: var(--campo);
  color: var(--tinta); font: inherit; }
.nombre input:focus { border-color: var(--tinta-3); outline: none; }
.aviso { grid-column: 1 / -1; margin: -20px 0 32px; padding: 14px 16px; border-radius: 12px; background: var(--hoja); border: 1px solid var(--linea); }
.aviso.mal { color: var(--mal); } .aviso.bien { color: var(--bien); }
.nota { margin: 8px 0 0; font-size: 15px; color: var(--tinta-3); } .nota:empty { display: none; }
.lista-s { margin: 4px 0 0; padding: 0; list-style: none; }
.sw { position: relative; width: 51px; height: 31px; flex: none; }
.sw input { position: absolute; opacity: 0; inset: 0; margin: 0; }
.sw span { position: absolute; inset: 0; border-radius: 31px; background: var(--campo); transition: background .2s; }
.sw span::after { content: ""; position: absolute; top: 2px; left: 2px; width: 27px; height: 27px; border-radius: 50%; background: var(--hoja); transition: transform .2s; }
.sw input:checked + span { background: var(--tinta); } .sw input:checked + span::after { transform: translateX(20px); }
[hidden] { display: none !important; }
@media (max-width: 860px) {
  .marco { grid-template-columns: minmax(0, 1fr); padding-top: 150px; }
  .indice { position: static; display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 40px; }
  .indice a { margin: 0; padding: 0 14px; border: 1px solid var(--linea); font-size: 15px; }
  .cabeza { margin-bottom: 28px; }
  .nombre { justify-content: flex-start; } .nombre input { max-width: none; }
}
@media (max-width: 480px) { .marco { padding-left: 20px; padding-right: 20px; } .b { white-space: normal; } }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } .b { transition: none; } .b:active { transform: none; } }
</style></head><body>"""


def fecha(t):
    """«13 de noviembre de 2026»."""
    try:
        l = time.localtime(float(t))
    except (TypeError, ValueError):
        return ""
    return f"{l.tm_mday} de {MESES[l.tm_mon - 1]} de {l.tm_year}"


def nombre_limpio(texto):
    """El nombre como lo escribió, sin saltos ni espacios de más. '' si no sirve."""
    t = re.sub(r"[\x00-\x1f\x7f<>]", " ", str(texto or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t if 0 < len(t) <= NOMBRE_MAX else ""


def cambiar_nombre(P, cuenta, texto):
    """(ok, mensaje). Cambia el nombre con el que Ónix le habla."""
    nombre = nombre_limpio(texto)
    if not nombre:
        return False, f"Escribe tu nombre, de 1 a {NOMBRE_MAX} letras."
    with P._candado, P.con() as db:
        db.execute("UPDATE cuentas SET nombre = ? WHERE id = ?", (nombre, cuenta["id"]))
    return True, "Listo, tu nombre quedó guardado."


def datos(P, c, galleta=""):
    """Lo que la página enseña y no viene en la cuenta: sesiones abiertas y lo que conectó."""
    ahora = time.time()
    with P.con() as db:
        sesiones = db.execute("SELECT COUNT(*) FROM sesiones WHERE cuenta = ? AND expira > ?", (c["id"], ahora)).fetchone()[0]
        conexiones = []
        if c.get("slug"):
            conexiones = [(r["red"], r["correo"] or "") for r in db.execute(
                "SELECT red, correo FROM conexiones WHERE slug = ? AND refresh IS NOT NULL AND refresh != '' ORDER BY red",
                (c["slug"],))]
    return {"sesiones": sesiones, "conexiones": conexiones}


def _fila(titulo, detalle, accion=""):
    return f'<div class="r"><div><div class="t">{titulo}</div><div class="s">{detalle}</div></div>{accion}</div>'


def pagina(P, PL, c, msg="", error="", galleta=""):
    E = P.E
    d = datos(P, c, galleta)
    dos = bool(c.get("totp"))
    try:
        quedan = len(json.loads(c.get("respaldo") or "[]"))
    except ValueError:
        quedan = 0
    entra_con = [n for n, k in (("Google", "google_sub"), ("Apple", "apple_sub")) if c.get(k)]
    con_clave = bool(c.get("hash"))
    desde = fecha(c.get("creada"))
    otras = max(d["sesiones"] - 1, 0)
    vence = PL.baja_pendiente(P, c["id"])
    correo_v = E(c["correo"])
    nombre_v = E(c.get("nombre") or "")
    abiertas = "Solo esta" if not otras else f"Esta y {otras} más en otros dispositivos"
    clave_boton = "Cambiar contraseña" if con_clave else "Poner contraseña"
    dos_boton = "Ajustar dos pasos" if dos else "Activar dos pasos"

    aviso = (f'<p class="aviso mal" role="alert">{E(error)}</p>' if error else
             f'<p class="aviso bien" role="status">{E(msg)}</p>' if msg else "")

    info = "".join([
        f'<form class="r" method="post" action="/cuenta/nombre"><div><label class="t" for="nombre">Nombre</label>'
        f'<div class="s">Así te habla Ónix</div></div><div class="nombre"><input id="nombre" name="nombre" '
        f'value="{nombre_v}" maxlength="{NOMBRE_MAX}" autocomplete="name" required>'
        f'<button class="b" type="submit">Guardar nombre</button></div></form>',
        _fila("Correo", f'{correo_v}<br>Para cambiarlo, escribe a {P.CONTACTO_A}'),
        _fila("Tu dirección", f"{E(P._texto_direccion(c))}<br>Ahí abres tu Ónix desde cualquier navegador",
              '<a class="b" href="/cuenta/direccion">Cambiar dirección</a>'),
        _fila("Tu cuenta", f"La abriste el {desde}" if desde else "Activa"),
    ])

    seguridad = "".join([
        _fila("Contraseña", "Tiene contraseña" if con_clave else
              "Sin contraseña, entras con " + (" y ".join(entra_con) or "tu llave de acceso"),
              f'<a class="b" href="/cuenta/clave">{clave_boton}</a>'),
        f'<div class="r"><div><div class="t">Llaves de acceso</div><div class="s" id="llaves-s">'
        f'{E(PL.resumen_llaves(P, c))}</div><p class="nota" id="msg" role="status"></p></div>'
        f'<button class="b" id="crear" type="button">Crear una llave</button></div>',
        _fila("Verificación en dos pasos",
              (f"Activada, te quedan {quedan} códigos de respaldo" if dos else
               "Apagada. Al entrar te pediría además un código que cambia cada 30 segundos"),
              f'<a class="b" href="/cuenta/dos-pasos">{dos_boton}</a>'),
        _fila("Entrar con", E(" y ".join(entra_con)) if entra_con else "Ni Google ni Apple están ligados a tu cuenta"),
        f'<form class="r" method="post" action="/cuenta/cerrar-todo"><div><div class="t">Sesiones abiertas</div>'
        f'<div class="s">{abiertas}</div></div>'
        f'<button class="b" type="submit">Cerrar las otras sesiones</button></form>',
        '<div class="r" id="faceid" hidden><div><div class="t">Face ID al abrir</div><div class="s">Tu sesión se queda '
        'abierta y la app pide Face ID</div></div><span class="sw"><input type="checkbox" aria-label="Face ID al abrir">'
        '<span></span></span></div>',
    ])

    try:
        plan = P.PCB.filas(P, c, _fila)                     # portal_cobros.py: tu plan, tu uso, escoger y cancelar
    except Exception as e:
        P.log.warning("Tu plan en Tu cuenta: %s", e.__class__.__name__)
        plan = _fila("Tu plan", "Tu plan no se pudo leer ahorita. Recarga en un momento")

    # Tu Ónix: entrar a la app, bajarla para la compu y cuántas compus te deja tu plan
    try:
        n_compus, tope = P.PCB.resumen_compus(P, c)
    except Exception:
        n_compus, tope = None, None
    compus_txt = ("Mac y Windows. " + (f"Tienes {n_compus} de {tope} {'compu' if tope == 1 else 'compus'} que incluye tu plan"
                                      if tope and n_compus is not None else
                                      f"Tu plan incluye hasta {tope} compus" if tope else "Las que quieras")
                  + ". Cada descarga sirve una sola vez y solo para tu cuenta")
    try:
        n_disp, tope_disp = P.PCB.resumen_dispositivos(P, c)
    except Exception:
        n_disp, tope_disp = None, None
    disp_txt = ("Abre tu dirección en Safari o Chrome y agrégala a tu pantalla de inicio: queda como app. "
                + (f"Tienes la app abierta en {n_disp} de {tope_disp} dispositivos que incluye tu plan"
                   if tope_disp and n_disp is not None else
                   f"Tu plan incluye la app en {tope_disp} dispositivos" if tope_disp else "")
                + (". Uno nuevo se confirma con un código que llega a tu correo" if tope_disp else ""))
    onix = "".join([
        _fila("Abrir mi Ónix", f"Tu asistente, en {E(P._texto_direccion(c))}", '<a class="b" href="/?ir=1">Abrir mi Ónix</a>'),
        _fila("En tu compu", compus_txt, '<a class="b" href="/instalar">Descargar</a>'),
        _fila("En tu cel, iPad o navegador", disp_txt.rstrip(". ")),
    ])

    if d["conexiones"]:
        conect = "".join(_fila(E(REDES.get(red, red.capitalize())), E(correo) if correo else "Conectado")
                         for red, correo in d["conexiones"])
    else:
        conect = _fila("Nada conectado todavía", "Google, Spotify y lo demás se conectan desde tu app")
    conect += _fila("Para desconectar algo", "En tu app, en Ajustes. Al desconectarlo, Ónix borra ese acceso",
                    '<a class="b" href="/?ir=1">Abrir mi Ónix</a>')

    privacidad = "".join([
        _fila("Descargar tus datos", "Una copia de lo que guarda tu Ónix. Está en tu app, en Ajustes, Seguridad, "
              "Descargar mis datos", '<a class="b" href="/?ir=1">Abrir mi Ónix</a>'),
        _fila("Acceder, corregir, borrar u oponerte", f'Escribe a {P.CONTACTO_A} '
              "desde el correo de tu cuenta. La respuesta llega en 20 días como máximo y no cuesta"),
        _fila("Aviso de privacidad", "Qué datos usa Ónix, para qué y con quién se comparten",
              '<a class="b" href="/privacidad">Leer el aviso</a>'),
        _fila("Términos y condiciones", "Las reglas para usar Ónix", '<a class="b" href="/terminos">Leer los términos</a>'),
    ])

    if vence:
        baja = (f'<form class="r" method="post" action="/cuenta/no-borrar"><div><div class="t">Tu cuenta se borra el '
                f'{fecha(vence)}</div><div class="s">Hasta ese día puedes cancelarlo y todo se queda como está</div></div>'
                f'<button class="b lleno" type="submit">No borrar mi cuenta</button></form>')
    else:
        baja = _fila("Eliminar tu cuenta", f"Se borra tu cuenta y tu {P.NOMBRE} con todo: grabaciones, notas, ajustes y "
                     "conexiones. Tienes 7 días para arrepentirte; después ya no se puede deshacer",
                     '<a class="b rojo" href="/cuenta/eliminar">Eliminar mi cuenta</a>')

    partes = [
        ("onix", "Tu Ónix", "Entra a tu asistente o bájalo para tu compu.", onix),
        ("informacion", "Tu información", "Con qué nombre y en qué dirección vive tu Ónix.", info),
        ("seguridad", "Seguridad", "Cómo entras y en dónde tienes la sesión abierta.", seguridad),
        ("plan", "Plan y facturación", "", plan),
        ("conexiones", "Lo que conectaste", "Los servicios a los que le diste acceso a tu Ónix.", conect),
        ("privacidad", "Tus datos y privacidad", "", privacidad),
        ("eliminar", "Eliminar cuenta", "", baja),
    ]
    indice = "".join('<li><a href="#%s"%s>%s</a></li>' % (i, ' class="rojo"' if i == "eliminar" else "", E(t))
                     for i, t, _, _ in partes)
    cuerpo = "".join('<section id="%s" aria-labelledby="t-%s"><h2 id="t-%s">%s</h2>%s%s</section>'
                     % (i, i, i, E(t), ('<p class="de-que">%s</p>' % E(q)) if q else "", filas)
                     for i, t, q, filas in partes)
    nombre = E(c.get("nombre") or "")
    quien = ("<b>%s</b><br>" % nombre if nombre else "") + E(c["correo"])
    hoja = (HOJA.replace("__TITULO__", f"Tu cuenta, {P.NOMBRE}").replace("__TEMA__", TEMA_JS)
            .replace("__FUENTES__", FUENTES_CSS).replace("__BARRA_CSS__", BARRA_CSS))
    return (hoja + barra_sitio("/cuenta", sesion=True)
            + '<main class="marco"><div class="cabeza"><div><h1>Tu cuenta</h1>'
            + f'<p class="quien">{quien}</p></div><div class="salidas"><a class="b lleno" href="/?ir=1">Abrir mi Ónix</a>'
              '<a class="b" href="/salir">Cerrar sesión</a></div></div>'
            + aviso + f'<ul class="indice" aria-label="Secciones">{indice}</ul><div>{cuerpo}</div></main>'
            + f'<script>{PL.JS_LLAVE.replace("__P__", chr(34) * 2)}</script>'
            + f'<script>{P.BLOQUEO_JS.replace("</", chr(60) + chr(92) + "/")}</script>'
            + '<script>(function () { var B = window.OnixBloqueo, g = document.getElementById("faceid"); if (!B) return;'
              ' B.disponible().then(function (si) { if (!si) return; g.hidden = false; var cb = g.querySelector("input");'
              ' B.estado().then(function (on) { cb.checked = on; });'
              ' cb.addEventListener("change", function () { if (cb.checked) B.activar().then(function (ok) { cb.checked = ok; });'
              ' else B.apagar(); }); }); })();</script></body></html>')
