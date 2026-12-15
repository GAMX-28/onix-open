"""Mensajes en la app del cel (docs/MENSAJES.md): lo que se promete en pantalla se cuida aquí.

Caso real (1 dic 2026): los grupos cifrados vivían escondidos en el Walkie del Pin. Ahora Mensajes es una sección de
Inicio donde un mismo hilo junta lo cifrado con las notas del Walkie (que no van cifradas de extremo a extremo). Estas
pruebas cuidan tres cosas: que la app nunca mande por el Walkie sin que la persona lo elija, que los textos no prometan
de más, y que el asistente siga sin tener por dónde leer un chat.
"""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"
MJ = SRC / "mensajes"


def _leer(ruta):
    return ruta.read_text(encoding="utf-8")


def _todo_mensajes():
    return {p.name: _leer(p) for p in sorted(MJ.iterdir()) if p.suffix in (".js", ".jsx") and ".test." not in p.name}


def test_mensajes_vive_en_inicio_con_su_circulo_su_tarjeta_y_su_pantalla():
    pant = _leer(SRC / "pantallas.jsx")
    hoy = pant[pant.index("export function Hoy("):]
    assert hoy.index("<LoQueViene") < hoy.index("<TarjetaMensajes abrir={abrir} />") < hoy.index("<TarjetaVida")
    main = _leer(SRC / "main.jsx")
    for que in ("mensajes", "mensajes_chat", "mensajes_info"):
        assert f'p.que === "{que}"' in main
    # un grupo abierto desde un enlace viejo cae en el mismo hilo de Mensajes
    assert 'p.que === "grupo" ? <Hilo tipo="grupo"' in main
    lista = _leer(MJ / "lista.jsx")
    assert ".slice(0, 3)" in lista and "Ver todo" in lista
    for filtro in ("Todos", "No leídos", "Grupos"):
        assert f'"{filtro}"' in _leer(MJ / "logica.js")
    for accion in ("Nuevo grupo", "Unirme con un código", "Agregar amigo", "Escribirle a un amigo"):
        assert accion in lista


def test_el_walkie_se_queda_en_el_pin_y_dice_que_no_va_cifrado():
    w = _leer(SRC / "walkie.jsx")
    assert "Las notas entre amigos pasan por el servidor sin cifrado de extremo a extremo. Para eso, usa Mensajes." in w
    assert "Tus grupos ahora están en Mensajes" in w and 'abrir({ que: "mensajes" })' in w
    assert "GruposSeccion" not in w                                   # los grupos ya no se pintan en el Walkie


def test_cada_nota_del_walkie_lleva_su_chip_y_lo_cifrado_no():
    logica, hilo = _leer(MJ / "logica.js"), _leer(MJ / "hilo.jsx")
    assert 'CHIP_WALKIE = "Walkie · Sin cifrado de extremo a extremo"' in logica
    assert "{m.walkie && <span className=\"mj-chip-wk\"><IcoAntena tam={12} />{CHIP_WALKIE}</span>}" in hilo
    assert "walkie_explica" in hilo and "así que no van cifradas de extremo a extremo. Lo que mandes desde aquí sí va cifrado." in hilo
    css = _leer(MJ / "mensajes.css")
    regla = css[css.index(".mj-b.walkie {"):css.index("}", css.index(".mj-b.walkie {"))]
    assert "dashed" in regla                                          # se distingue por forma y texto, no solo por color


def test_mensajes_nunca_manda_por_el_walkie_sin_que_se_elija():
    """Lo que se escribe o graba sale por la cola cifrada. La única llamada a /app/walkie/mandar está detrás de «alPin»,
    que solo se prende con un toque explícito y se apaga sola después de una nota."""
    fuentes = _todo_mensajes()
    donde = [n for n, t in fuentes.items() if "/app/walkie/mandar" in t]
    assert donde == ["hilo.jsx"]
    hilo = fuentes["hilo.jsx"]
    assert hilo.count("/app/walkie/mandar") == 1
    i = hilo.index("/app/walkie/mandar")
    antes = hilo[hilo.rindex("const alTerminarNota", 0, i):i]
    assert "if (alPin) {" in antes and "setAlPin(false)" in antes     # se elige cada vez: vale para una sola nota
    assert sorted(set(re.findall(r"setAlPin\((\w+)\)", hilo))) == ["false", "true"]
    # se prende solo desde dos botones con su texto: la hoja «Mandar al Pin de …» y «Mandar por Walkie»
    assert hilo.count("setAlPin(true)") == 2
    assert "no va cifrada de extremo a extremo" in hilo and "Mandar por Walkie" in hilo
    assert "solo tiene el Walkie. Lo que le mandes irá sin cifrado de extremo a extremo." in hilo
    # el texto nunca sale por el Walkie: solo hay enviar() a la cola cifrada
    assert 'enviar(cliente, { tipo, id: chatId }, { tipo: "texto"' in hilo
    tienda = fuentes["tienda.js"]
    assert "walkie/mandar" not in tienda and "cliente.mandarTexto(" in tienda and "cliente.mandarVoz(" in tienda


def test_los_textos_no_prometen_de_mas_ni_hablan_en_primera_persona():
    for nombre, texto in _todo_mensajes().items():
        sin_comentarios = re.sub(r"//[^\n]*|/\*.*?\*/", "", texto, flags=re.S)
        for malo in ("inhackeable", "nivel militar", "100%", "100 %", "nadie nunca", "imposible de"):
            assert malo not in sin_comentarios.lower(), (nombre, malo)
        cadenas = " ".join(re.findall(r'"([^"\n]{12,})"|>([^<>{}\n]{12,})<', sin_comentarios)[i][j]
                           for i in range(len(re.findall(r'"([^"\n]{12,})"|>([^<>{}\n]{12,})<', sin_comentarios))) for j in (0, 1))
        for primera in (" yo ", " nosotros ", "no puedo ", "no podemos ", " guardamos ", " leemos ", "nuestro ", "nuestros "):
            assert primera not in f" {cadenas.lower()} ", (nombre, primera)
    info = _leer(MJ / "info.jsx")
    assert "Ónix (el asistente) no lee estos chats: solo se abren en tus dispositivos." in info
    assert "Las notas del Walkie en este chat no van cifradas de extremo a extremo." in info
    assert ('LINEA_CIFRADO = "Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus '
            'números en persona."') in _leer(MJ / "logica.js")


def test_el_asistente_no_tiene_por_donde_leer_un_chat():
    """«Ónix (el asistente) no lee estos chats»: nada en nucleo/ (el cerebro y sus herramientas) pide paquetes, blobs ni
    bandejas de los grupos; con el token de la compu la nube solo deja pasar lista y avisos (sin contenido); y las llaves
    solo las abre el código de la app (IndexedDB «onix-grupos»)."""
    for p in sorted((RAIZ / "nucleo").glob("*.py")):
        t = _leer(p)
        assert "walkie/grupos" not in t and "/grupos/" not in t, p.name
        assert "onix-grupos" not in t, p.name
    servidor = _leer(RAIZ / "nube" / "servidor.py")
    assert '_WALKIE_GRUPOS_API = ("lista", "avisos")' in servidor
    quien_abre = sorted(p.relative_to(RAIZ).as_posix() for p in list(SRC.rglob("*.js")) + list(SRC.rglob("*.jsx")) + list((RAIZ / "nube").glob("*.py"))
                        + list((RAIZ / "nube").glob("*.js")) if "abrirAlmacen(" in _leer(p) or "onix-grupos" in _leer(p))
    assert set(quien_abre) <= {"app_cel/src/grupos/almacen.js", "app_cel/src/grupos/estado.js", "app_cel/src/grupos/mls.js",
                               "app_cel/src/mensajes/tienda.js", "app_cel/src/grupos/grupos.test.mjs"}, quien_abre
    # Mensajes no manda texto de un chat a ninguna ruta de la nube que no sea la de los grupos (ya cifrado) o el Walkie elegido
    rutas = set()
    for t in _todo_mensajes().values():
        rutas |= set(re.findall(r'[`"](/a(?:pp|pi)/[a-z_/]+)', t))
    # (/app/walkie/borrar: «Borrar chat» esconde de tu lado las notas del Walkie con esa persona; solo lleva su cuenta)
    # (/app/red: «Por Tor», un GET sin cuerpo que solo contesta {"tor": true|false})
    assert rutas <= {"/app/walkie/amigos", "/app/walkie/bandeja", "/app/walkie/grupos/", "/app/walkie/mandar", "/app/walkie/audio/",
                     "/app/walkie/oido", "/app/walkie/borrar", "/app/red"}, rutas


def test_lo_guardado_fuera_del_almacen_cifrado_son_solo_marcas():
    """En localStorage solo van marcas (silenciados, lo ya visto, qué grupo es un chat de dos): nunca el texto de un
    mensaje. La cola de salida, que sí lleva texto y audio, va en el almacén cifrado."""
    tienda = _leer(MJ / "tienda.js")
    assert 'almacen()).guardar("mj:cola", S.cola)' in tienda
    for linea in tienda.splitlines():
        if "guardar(CLAVE" in linea:
            assert "cola" not in linea and "texto" not in linea, linea
    voz = _leer(MJ / "voz.jsx")
    assert 'CLAVE_OIDAS = "onix-mj-oidas"' in voz                     # ids de notas ya escuchadas, sin contenido


def test_accesibilidad_basica_del_hilo():
    hilo, css, voz = _leer(MJ / "hilo.jsx"), _leer(MJ / "mensajes.css"), _leer(MJ / "voz.jsx")
    assert 'role="log"' in hilo and "aria-label={tipo === \"amigo\" ? `Mensajes con ${nombre}`" in hilo
    assert "Nota del Walkie, sin cifrado de extremo a extremo" in hilo            # lo lee el lector de pantalla
    assert "prefers-reduced-motion: reduce" in css
    for regla in (".mj-redondo {", ".mj-play {"):                                  # objetivos de 44 px (o 40 con su margen de toque)
        cuerpo = css[css.index(regla):css.index("}", css.index(regla))]
        assert "width: 44px" in cuerpo or "width: 40px" in cuerpo
    assert ".mj-play::after { content: \"\"; position: absolute; inset: -4px; }" in css
    assert 'role="slider"' in voz and "aria-valuetext" in voz                      # la onda se puede mover sin arrastrar
    assert "toca una vez para manos libres" in hilo                                # grabar sin mantener presionado


def test_verificar_explica_el_camino_de_mensajes():
    """Los grupos se mudaron del Walkie a Mensajes: la hoja de verificar ya no manda a «Walkie, este grupo, Miembros»."""
    hojas = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "grupos" / "hojas.jsx").read_text(encoding="utf-8")
    assert "Walkie, este grupo" not in hojas
    assert "Mensajes, este chat" in hojas


def test_borrar_vistos_y_fotos_en_la_app():
    """2 dic 2026: borrar para todos y para mí, borrar chat, vistos con interruptor, fotos sin EXIF y avisos que abren el chat."""
    hilo = _leer(SRC / "mensajes" / "hilo.jsx")
    assert "Borrar para todos" in hilo and "Borrar para mí" in hilo and "borrarParaTodos" in hilo
    assert "Se eliminó este mensaje" in _leer(SRC / "mensajes" / "logica.js")
    assert "image/jpeg" in hilo and "toBlob" in hilo and "sin sus datos de ubicación" in hilo     # se vuelve a dibujar: sin EXIF
    assert 'accept="image/*"' in hilo and "createPortal" in hilo
    assert "mandarVisto" in hilo and "vistosPrendidos" in hilo
    tienda = _leer(SRC / "mensajes" / "tienda.js")
    assert "export async function borrarChat" in tienda and "vistos(si)" in tienda
    assert "Borrar chat" in _leer(SRC / "mensajes" / "lista.jsx") and "Borrar chat" in _leer(SRC / "mensajes" / "info.jsx")
    main = _leer(SRC / "main.jsx")
    assert "#mensajes" in main and "empujando(true)" in main
    assert "body.empujando .tabs" in _leer(SRC / "ios.css")


def test_empezar_el_chat_cifrado_siempre_dice_que_paso():
    """«No me deja picarle nada en Empezar el chat cifrado» (2 dic 2026): con un chat que el hub tenía y este cel ya no,
    el botón no hacía nada. Ahora cada resultado avisa, y sin llaves ofrece entrar o empezar de nuevo."""
    info = _leer(SRC / "mensajes" / "info.jsx")
    for frase in ("Empezar de nuevo el chat cifrado", "Entrar con este cel", "tiene que abrir Mensajes en su cel una vez",
                  "Este cel ya no tiene las llaves", "miNumero"):
        assert frase in info, frase


def test_preparando_dice_que_falta():
    """«Preparando el chat cifrado…» se quedaba para siempre sin decir por qué (2 dic 2026): ahora dice qué falta."""
    hilo = _leer(SRC / "mensajes" / "hilo.jsx")
    assert "abra Mensajes en su cel una vez" in hilo and "mj.preparando" in hilo
    assert "S.preparando" in _leer(SRC / "mensajes" / "tienda.js") and "preparando: S.preparando" in _leer(SRC / "mensajes" / "gancho.js")


def test_un_chat_que_no_queda_no_se_pide_en_cada_vuelta():
    """«Vas muy rápido: espera un momento» (2 dic 2026): con un mensaje esperando un chat de dos que no quedaba, cada
    cambio de la lista lo volvía a pedir y se llenaba el tope del hub. Ahora espera 15 s, 30, 60 y hasta 2 min."""
    t = _leer(SRC / "mensajes" / "tienda.js")
    assert "reintentoDirecto" in t and "esperarDirecto(c.amigo)" in t and "Math.min(120000" in t
    assert "reintentoDirecto.delete(h.amigo)" in t                     # si el hub dice que ya tiene llaves, de inmediato


def test_si_borraste_tus_llaves_empezar_ofrece_empezar_de_nuevo():
    """«Borré la llave y es la misma conversación» (2 dic 2026): el hub decía «sin llaves» pero la fila seguía en
    «Empezar el chat cifrado». Ahora con esa respuesta sale «Empezar de nuevo» y cierra ese chat."""
    info = _leer(SRC / "mensajes" / "info.jsx")
    assert "setPerdido(r.gid)" in info and "perdido ? { id: perdido" in info and "...(perdido ? [perdido] : [])" in info


def test_por_tor_en_la_lista_y_en_el_chat():
    """6.00: Alex y Rodrigo usan Mensajes con Orbot. Cuando la nube dice que la conexión va por Tor, la lista y el chat
    enseñan «Por Tor» (y una hoja al tocarla); sin Tor, nada. Se pregunta al abrir, cada 60 s y al volver a la app."""
    red, lista, hilo = _leer(MJ / "red.js"), _leer(MJ / "lista.jsx"), _leer(MJ / "hilo.jsx")
    assert 'api("/app/red")' in red and ".catch(() => null)" in red          # si falla, nada (y no truena)
    assert "CADA_MS = 60000" in red and "setInterval(cadaRato, CADA_MS)" in red
    assert 'addEventListener("visibilitychange", alVolver)' in red and 'removeEventListener("visibilitychange", alVolver)' in red
    assert "localStorage" not in red and "guardar(" not in red                 # vive en la memoria de la sesión
    assert "sub={tor ? <PastillaTor tor /> : undefined}" in lista and "usePorTor(useAviso())" in lista
    assert "der={tor ? <PastillaTor tor /> : undefined}" in hilo and "usePorTor(aviso)" in hilo
    piezas = _leer(MJ / "piezas.jsx")
    pastilla = piezas[piezas.index("export function PastillaTor("):]
    assert "if (!tor) return null;" in pastilla and "TOR_EXPLICA" in pastilla and "<Hoja" in pastilla
    css = _leer(MJ / "mensajes.css")
    assert ".mj-tor {" in css and "min-height: 28px" in css[css.index(".mj-tor {"):] and ".mj-tor::after" in css
    # solo Mensajes pregunta: Inicio (el círculo y la tarjeta) no
    inicio = lista[lista.index("export function IconoMensajes("):lista.index("// ------------------------------------------------------------ primer uso")]
    assert "usePorTor" not in inicio
