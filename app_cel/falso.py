"""Servidor falso para probar la app con datos de ejemplo (no toca nada real)."""
import io, json, math, os, re, struct, time, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

AHORA = time.time()


def _nucleo_falso():
    """nucleo/ importable, con la nube apagada (eventos falso)."""
    import sys, types, pathlib
    raiz = str(pathlib.Path(__file__).resolve().parent.parent)
    if raiz not in sys.path: sys.path.insert(0, raiz)
    ev = sys.modules.get("nucleo.eventos")
    if ev is None or not getattr(ev, "_falso", False):
        ev = types.ModuleType("nucleo.eventos"); ev._falso = True; ev.destino = lambda: (None, None)
        ev.compartido = lambda clave, valor=None, espera=5: None; sys.modules["nucleo.eventos"] = ev


_PT = {}
def _pt():
    if not _PT:
        import tempfile, pathlib
        _nucleo_falso()
        from nucleo import pulso as PU, tareas_prog as TP
        tmp = pathlib.Path(tempfile.mkdtemp())
        PU.ARCHIVO = tmp / "pulso.json"; TP.ARCHIVO = tmp / "tareas.json"
        TP._sincronizar_luego = lambda: None
        TP.EJECUTOR = lambda t, prueba=False: (time.sleep(0.3), "Listo")[1]
        PU.generar = lambda cerebro=None, cfg=None, ahora=None: [
            PU._t("pendientes", "Pagar la luz a las 2:30 pm", ["Llamar a Luis a las 6 pm"]),
            PU._t("agenda", "3 cosas hoy: Diseño de marca a las 10, comida con Ana a las 2 y gym a las 7.", pedir="¿Qué tengo en mi agenda hoy?"),
            PU._t("fechas", "Cumpleaños de Ana en 3 días (viernes)", ["Viaje a Zúrich en 12 días"], abrir="vida:fechas"),
            PU._t("clima", "19° y nublado; llueve después de las 5 pm. Llévate paraguas."),
            PU._t("entregas", "Reporte de Termodinámica el jueves 11:59 pm", pedir="¿Qué entregas tengo esta semana?"),
            PU._t("idea", "El viernes es el cumple de Ana: ¿le apartas mesa o le pides un regalo hoy?", pedir="Ayúdame con el regalo de Ana")]
        TP.de_plantilla("entregas"); TP.de_plantilla("gastos"); TP.de_plantilla("renta")
        TP.pausar(TP.lista()[-1]["id"], True)
        _PT.update(PU=PU, TP=TP, cfg={"resumen_manana": {"activo": True, "hora": "07:30"}, "modelo": "haiku"})
    return _PT


ORDEN = {}      # la orden larga de prueba: el nucleo/progreso.py de verdad, con pasos que tardan
def _pr():
    _nucleo_falso()
    from nucleo import progreso as PR
    return PR


def orden_larga(texto):
    """Como la orden de 5 comandos en la Mac: pasos de 1-2 s, un permiso a la mitad y el resumen al final.
    ONIX_FALSO_RAPIDO=1: pasos de 0.4 s (para las pruebas)."""
    import threading
    PR = _pr()
    oid = PR.nueva(texto); PR.soltar_hilo()
    seg = 0.4 if os.environ.get("ONIX_FALSO_RAPIDO") else 1.6
    pasos = [("t1", "Bash", {"command": "cd ~/dev/onix && git status --short", "description": "Viendo qué cambió en onix"},
              False, " M app.py\n M nucleo/jarvis.py\n?? nucleo/progreso.py"),
             ("t2", "Bash", {"command": "git stash list"}, False, "stash@{0}: WIP en main: 8e71374 Lector seguro"),
             ("t3", "Bash", {"command": "git restore app.py nucleo/jarvis.py", "description": "Deshaciendo los cambios de onix"},
              False, "permiso"),
             ("t4", "Bash", {"command": "python3 -m pytest tests/ -q"}, False, "........................\n384 passed in 92.51s"),
             ("t5", "Read", {"file_path": "/Users/alex/dev/onix/VERSION"}, True, "No existe el archivo")]

    def correr():
        time.sleep(seg)
        PR.texto(oid, "Va, reviso tu Mac y voy haciendo los 5 pasos.")
        time.sleep(seg)
        for tid, nombre, entrada, error, salida in pasos:
            PR.paso(oid, tid, nombre, entrada)
            if salida == "permiso":
                ev = threading.Event(); ORDEN.update(oid=oid, pid=7, ev=ev, ok=None)
                PR.permiso(oid, 7, "Deshacer cambios de un proyecto (onix: app.py y nucleo/jarvis.py)")
                ev.wait(120)
                PR.fin_permiso(oid, 7, ORDEN.get("ok"))
                ORDEN.pop("ev", None)
                if not ORDEN.get("ok"):
                    PR.fin_paso(oid, tid, True, "Negaste el permiso")
                    PR.fin(oid, "Ok, no deshice nada. Lo demás quedó revisado.")
                    return
                salida = "Updated 2 paths from the index"
            time.sleep(seg * (2.5 if tid == "t4" else 1))
            PR.fin_paso(oid, tid, error, salida)
        PR.texto(oid, "Listo: deshice los cambios de app.py y jarvis.py")
        time.sleep(seg)
        PR.fin(oid, "Listo. Deshice los cambios de app.py y nucleo/jarvis.py, las pruebas pasan (384) y el archivo VERSION "
                    "no existe en esa carpeta: la versión está en app.py (4.74).")
    threading.Thread(target=correr, daemon=True).start()
    return oid


def pulso_falso(d):
    x = _pt()
    if d.get("accion") == "audio": return {"ok": False, "error": "En la prueba no hay audio"}
    return x["PU"].accion_app(d, None, x["cfg"])


def tareas_falsas(d):
    x = _pt(); return x["TP"].accion_app(d, "haiku")


_VIDA = {}
def vida_falsa(d):
    """nucleo/vida.py real sobre un archivo temporal, con datos de ejemplo la primera vez."""
    import sys, tempfile, pathlib, types
    if not _VIDA:
        raiz = pathlib.Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(raiz))
        _nucleo_falso()
        from nucleo import vida as V
        V.ARCHIVO = pathlib.Path(tempfile.mkdtemp()) / "vida.json"
        V._sincronizar_luego = lambda: None
        from datetime import date, timedelta, datetime
        gastos = [(datetime.now(), 1840.0, "súper", "Comida"), (datetime.now(), 420.0, "uber", "Transporte"),
                  (datetime.now(), 260.0, "labial", "Maquillaje"), (datetime.now(), 199.0, "netflix", "Suscripciones")]
        V._gastado_mes = lambda cat="": (sum(g[1] for g in gastos), {g[3]: g[1] for g in gastos})
        h = date.today()
        V.perfil_guardar("trabajo", "Diseñadora en una agencia de branding")
        V.perfil_guardar("gym", "3 o 4 días, Músculo")
        V.perfil_guardar("metas", "Aprender a dibujar a mano")
        V.fecha_agregar("Cumpleaños de Ana", (h + timedelta(days=3)).isoformat(), True, 3)
        V.fecha_agregar("Viaje a Zúrich", (h + timedelta(days=12)).isoformat(), False, 7)
        V.fecha_agregar("Aniversario", (h + timedelta(days=80)).isoformat(), True, 7)
        V.proyecto("Rebranding Café Lumbre", estado="Bocetos de logo", personas=["Luis", "Mariana"], pendiente="Mandar la paleta a Luis", quien="yo", cuando="jueves")
        V.proyecto("Rebranding Café Lumbre", pendiente="Cotizar impresión de tarjetas")
        V.proyecto("Web de Estudio Norte", estado="Esperando contenido", personas=["Luis"])
        V.persona("Luis", rol="Director de arte", disponibilidad="Martes y jueves en la tarde")
        V.plan_crear("Dibujo a mano", ["Líneas y formas básicas (1 semana)", "Perspectiva de 1 y 2 puntos", "Proporciones de la cara", "Manos: 10 al día"])
        V.plan_avanzar("Dibujo a mano")
        V.gym_rutina("Lunes", "4x8 sentadilla, 3x10 prensa, 3x12 extensiones")
        V.gym_rutina("Miércoles", "4x8 press banca, 3x10 remo, 3x12 laterales")
        for dia, peso, rir in (("2026-10-26", 60, 2), ("2026-10-29", 62.5, 2), ("2026-11-02", 62.5, 2)):
            V.gym_registrar("Sentadilla", peso, 8, 4, rir)
            dd = V._leer(); k = max(dd["gym_series"], key=lambda k: dd["gym_series"][k]["t"]); dd["gym_series"][k]["dia"] = dia; V._escribir(dd)
        V.gym_registrar("Press banca", 40, 8, 4, 1)
        V.comida_objetivo(2000, 110)
        V.comida_registrar("Chilaquiles verdes con huevo", 620, 24, 58, 30)
        V.comida_registrar("Ensalada con pollo", 480, 38, 22, 24)
        V.presupuesto("Comida", 3000); V.presupuesto("Maquillaje", 300); V.presupuesto("Transporte", 1200)
        V.ingreso(9500, "Quincena")
        V.vence_agregar("Licencia", (h + timedelta(days=12)).isoformat(), "licencia")
        V.vence_agregar("Pasaporte", (h + timedelta(days=140)).isoformat(), "pasaporte")
        V.vence_agregar("Verificación", (h + timedelta(days=40)).isoformat(), "verificacion", "carro")
        V.vence_agregar("Spotify", tipo="suscripcion", monto=129, dia_cobro=(h + timedelta(days=2)).day)
        V.vence_agregar("iCloud", tipo="suscripcion", monto=49, dia_cobro=20)
        V.super_agregar("leche, huevos, aguacate, croquetas del gato, papel de baño")
        V.casa_agregar("Limpiar arenero", 2); V.casa_agregar("Lavar ropa", 7, "Sofi")
        dd = V._leer(); k = V._clave("Limpiar arenero"); dd["casa"][k]["ultimo"] -= 3 * 86400; V._escribir(dd)
        V.habito_agregar("Tomar agua", 6); V.habito_agregar("Leer 10 min", 4)
        for i in range(3):
            V.habito_marcar("tomar-agua", (h - timedelta(days=i)).isoformat())
        V.animo(4, ["Gym", "Amigos"], "Buen día")
        V.salud_agregar("med", "Vitamina D", "08:00, 21:00", "1 cápsula")
        V.salud_agregar("cita", "Dentista", fecha=(h + timedelta(days=5)).isoformat() + "T16:30", nota="la muela de atrás")
        V.viaje("Zúrich", (h + timedelta(days=12)).isoformat(), (h + timedelta(days=26)).isoformat())
        _VIDA["V"] = V
    return _VIDA["V"].accion_app(d)
GRABS = [
    {"id": "a1", "titulo": "Cálculo integral: sustitución trigonométrica", "materia": "Cálculo", "inicio": AHORA - 3600 * 3, "duracion": 3120, "origen": "pin", "audio": "Audio.ogg"},
    {"id": "a2", "titulo": "Junta con Dani sobre Brújula", "materia": "", "inicio": AHORA - 3600 * 27, "duracion": 1840, "origen": "pc", "audio": "Audio.ogg"},
    {"id": "a3", "titulo": "Física II: ley de Gauss", "materia": "Física", "inicio": AHORA - 86400 * 3, "duracion": 4300, "origen": "pc", "audio": "Audio.ogg"},
    {"id": "a4", "titulo": "Narrativa audiovisual: guion final", "materia": "Narrativa", "inicio": AHORA - 86400 * 9, "duracion": 2600, "origen": "pin", "audio": "Audio.ogg"},
]
SEGS = [{"inicio": i * 14, "fin": i * 14 + 13, "hablante": ["Profe Ramírez", "Persona 2"][i % 3 == 2],
         "texto": t} for i, t in enumerate([
    "Bueno, hoy vamos a ver sustitución trigonométrica, que sirve cuando tienen raíces de a cuadrada menos x cuadrada.",
    "La idea es cambiar x por a seno de theta y así la raíz se simplifica con la identidad pitagórica.",
    "¿Y eso entra en el examen del viernes?",
    "Sí, entra, junto con integración por partes. Les dejo cinco ejercicios para el lunes.",
    "Fíjense en los límites: cuando cambian la variable también cambian los límites de integración.",
    "Si no quieren cambiar límites, regresen a x al final usando un triángulo rectángulo.",
])]
DATOS = {"titulo": GRABS[0]["titulo"], "resumen": "Se vio sustitución trigonométrica para integrales con raíces del tipo √(a²−x²), √(a²+x²) y √(x²−a²). La clave es elegir la sustitución que convierte la raíz en una identidad pitagórica.\n\nEl profe dejó cinco ejercicios para el lunes y confirmó que el tema entra en el examen del viernes junto con integración por partes.",
         "puntos": [{"tema": "Tres casos", "detalle": "seno, tangente y secante según el signo dentro de la raíz", "en": 14}, {"tema": "Límites", "detalle": "al cambiar de variable cambian los límites", "en": 56}],
         "capitulos": [{"en": 0, "titulo": "Para qué sirve"}, {"en": 42, "titulo": "Examen y tarea"}, {"en": 56, "titulo": "Límites de integración"}],
         "mapa": {"tema": "Sustitución trigonométrica", "ramas": [{"nombre": "√(a²−x²)", "hijos": [{"nombre": "x = a sen θ"}]}, {"nombre": "√(a²+x²)", "hijos": [{"nombre": "x = a tan θ"}]}, {"nombre": "√(x²−a²)", "hijos": [{"nombre": "x = a sec θ"}]}]},
         "preguntas": [{"pregunta": "¿Qué sustitución usas para √(a²+x²)?", "opciones": ["x = a sen θ", "x = a tan θ", "x = a sec θ", "x = a cos θ"], "correcta": 1, "explicacion": "1 + tan²θ = sec²θ, así la raíz queda a sec θ."}],
         "tarjetas": [{"frente": "Identidad para seno", "reverso": "1 − sen²θ = cos²θ"}],
         "pendientes": [{"que": "Cinco ejercicios de sustitución", "cuando": "lunes"}], "fechas": [{"que": "Examen parcial", "cuando": "viernes"}]}
EVENTOS = [{"id": f"e{i}", "t": AHORA - i * 2400, "origen": o, "texto": t, "respuesta": r, "via": v, "ms_total": ms}
           for i, (o, t, r, v, ms) in enumerate([
               ("iphone", "¿Qué tengo que entregar esta semana?", "El guion final de Narrativa el viernes y la tarea de Cálculo el lunes.", "claude-haiku", 4200),
               ("voz", "Pon un timer de 25 minutos", "Listo, timer de 25 minutos.", "rapido", 300),
               ("cel", "Mándale a Dani que ya subí lo de Brújula", "Ya le mandé el mensaje a Dani.", "claude-haiku", 6100),
               ("pin", "¿Qué hora es?", "Son las 11:40.", "rapido", 250)])] + [
    {"id": f"v{i}", "t": AHORA - 86400 * (1 + i % 6) - i * 900, "origen": ["voz", "cel", "iphone", "pin", "voz"][i % 5], "texto": "orden de prueba",
     "respuesta": "ok", "via": ["rapido", "claude-haiku"][i % 2], "ms_total": 800 + (i * 377) % 5000} for i in range(46)]
EVENTOS_BASE = EVENTOS


# ---------------------------------------------------------------- Actividad y uso › Tu reflejo
# Un año de órdenes de ejemplo (siempre las mismas: sin azar de verdad), con sus herramientas, para que la gráfica, los
# temas, las sugerencias y la comparación contra el periodo anterior se vean completos. ONIX_FALSO_VACIO=1: sin nada,
# para ver el estado vacío. Las cuentas las hace el mismo nube/reflejo.py de verdad; solo el modelo es de mentiras.
_ORDENES = [   # (texto, origen, via, herramientas o acciones, horas a las que suele pedirse, peso)
    ("cómo va a estar el clima hoy", "pin", "rapido", "clima", (7, 8), 9),
    ("pon mi playlist de estudio", "pin", "rapido", "spotify_reproducir", (9, 16, 21), 9),
    ("pon un timer de 25 minutos", "voz", "rapido", "recordatorio", (10, 17, 21), 7),
    ("recuérdame mandar el reporte a las 6", "cel", "claude", "recordatorio_crear", (11, 15), 5),
    ("qué entregas tengo esta semana", "cel", "claude", "entregas_tec", (8, 20), 5),
    ("graba la clase de cálculo", "pin", "rapido", "grabar", (9, 11), 4),
    ("abre vs code y el proyecto de mi-app", "voz", "rapido", "abrir_app", (16, 21, 22), 6),
    ("sigue con el arreglo de las pruebas del bot y avísame al terminar", "cel", "claude", "programar", (22, 23), 5),
    ("qué correos tengo sin contestar", "cel", "claude", "sin_contestar", (8, 13), 5),
    ("mándale a Dani que ya subí lo de Brújula", "cel", "claude", "whatsapp_mensaje", (14, 19), 4),
    ("qué tengo mañana en la agenda", "pin", "claude", "agenda", (21, 22), 5),
    ("anota que comí tres tacos y un agua", "cel", "claude", "vida", (15, 21), 4),
    ("cuánto llevo gastado esta quincena", "cel", "claude", "gastos", (20,), 2),
    ("explícame la sustitución trigonométrica con un ejemplo", "voz", "claude", "", (17, 22), 4),
    ("no, mejor hazlo más corto y sin tanta fórmula", "voz", "claude", "", (17, 22), 2),
    ("revisa si la fecha del examen que te dije es la del calendario", "cel", "claude", "agenda", (20,), 2),
    ("súbele el volumen", "voz", "rapido", "volumen", (16, 21), 3),
    ("pásame la presentación de la expo al cel", "voz", "claude", "enviar_archivo", (12, 18), 2),
]


def _eventos_de_ejemplo(dias=372):
    if os.environ.get("ONIX_FALSO_VACIO"):
        return []
    fuera, semilla = [], 7
    def azar(n):
        nonlocal semilla
        semilla = (semilla * 1103515245 + 12345) % 2147483648
        return semilla % n
    bolsa = [o for o in _ORDENES for _ in range(o[5])]
    hoy0 = AHORA - (AHORA % 86400)
    for d in range(dias):
        entre_semana = time.gmtime(hoy0 - d * 86400).tm_wday < 5
        if azar(100) < (12 if entre_semana else 45):          # días sin hablarle
            continue
        crece = 1.0 if d < 30 else 0.85 if d < 60 else 0.7 if d < 180 else 0.45      # hace meses lo usaba menos
        for k in range(int((3 + azar(9 if entre_semana else 5)) * crece) or 1):
            texto, origen, via, usa, horas, _ = bolsa[azar(len(bolsa))]
            t = hoy0 - d * 86400 + (horas[azar(len(horas))] + 6) * 3600 + azar(3300)   # +6: hora de México en UTC
            if t > AHORA:
                continue
            e = {"id": f"r{d}-{k}", "t": t, "origen": origen, "texto": texto, "via": via, "ms_total": 250 + azar(700) if via == "rapido" else 2800 + azar(5200),
                 "respuesta": "Listo.", "modelo": "haiku" if via == "claude" else None, "dispositivo": "nube" if origen == "cel" and azar(3) == 0 else "pc"}
            e["acciones" if via == "rapido" else "herramientas"] = usa
            fuera.append(e)
    return sorted(fuera, key=lambda e: e["t"])


_REFLEJOS = {}
_MODELO_FALSO = {"ok": True, "se_nota": [
    {"t": "Las mañanas empiezan casi igual: el clima y luego tu playlist, por el Pin.", "ejemplo": "«cómo va a estar el clima hoy» y «pon mi playlist de estudio»"},
    {"t": "Lo de código lo dejas para la noche y lo pides desde el cel, con la compu trabajando sola.", "ejemplo": "«sigue con el arreglo de las pruebas del bot y avísame al terminar»"},
    {"t": "Para la escuela pides explicaciones, no solo la respuesta.", "ejemplo": "«explícame la sustitución trigonométrica con un ejemplo»"},
    {"t": "Las órdenes al Pin son cortas y casi iguales; las del cel traen más contexto.", "ejemplo": "«pon un timer de 25 minutos»"}],
    "cuatro_d": {
        "delegacion": {"t": "Le dejas lo repetido (timers, música, recordatorios) y lo largo de programar. Estudiar lo sigues haciendo tú, con apoyo.", "ejemplo": "«graba la clase de cálculo»"},
        "descripcion": {"t": "Cuando la tarea es larga dices qué quieres y cuándo avisarte. En lo rápido pides en corto, y alcanza.", "ejemplo": "«avísame al terminar»"},
        "discernimiento": {"t": "Corriges cuando la respuesta no te sirve, en vez de quedarte con la primera.", "ejemplo": "«no, mejor hazlo más corto y sin tanta fórmula»"},
        "diligencia": {"t": "Algunas veces pides comprobar un dato antes de usarlo. En lo que sale a tu nombre conviene hacerlo más seguido.", "ejemplo": "«revisa si la fecha del examen que te dije es la del calendario»"}}}


def reflejo_falso(d):
    import sys, pathlib
    nube = str(pathlib.Path(__file__).resolve().parent.parent / "nube")
    if nube not in sys.path: sys.path.insert(0, nube)
    import reflejo as RF
    periodo = d.get("periodo") if d.get("periodo") in RF.PERIODOS else "mes"
    desfase = d.get("desfase") if isinstance(d.get("desfase"), (int, float)) else 360
    desde, hasta, _, _ = RF.rango(periodo, time.time(), desfase)
    if d.get("accion") != "generar":
        return {"ok": True, "reflejo": _REFLEJOS.get(periodo), "ordenes": RF.cifras(EVENTOS, desde, hasta, desfase)["total"]}
    time.sleep(1.2)
    vuelta = (_REFLEJOS.get(periodo) or {}).get("vuelta", -1) + 1
    r = RF.armar(EVENTOS, periodo, time.time(), desfase, _MODELO_FALSO, d.get("ajustes") or {}, vuelta)
    r["vuelta"] = vuelta; _REFLEJOS[periodo] = r
    return {"ok": True, "reflejo": r, "ordenes": r["cifras"]["total"]}


EVENTOS = [] if os.environ.get("ONIX_FALSO_VACIO") else sorted(EVENTOS_BASE[:4] + _eventos_de_ejemplo(), key=lambda e: e["t"])


_AJ_PRUEBA = {}
def ajustes_de_prueba():
    """ONIX_AJUSTES_PRUEBA=archivo.json: unos ajustes de ejemplo que además guardan lo que cambias en la app."""
    if not _AJ_PRUEBA:
        _AJ_PRUEBA.update(json.load(open(os.environ["ONIX_AJUSTES_PRUEBA"], encoding="utf-8")))
    return _AJ_PRUEBA


def wav():
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<h", int(800 * math.sin(i / 9))) for i in range(8000 * 70)))
    return b.getvalue()
AUDIO = wav()


PC = {"cursor": [0.42, 0.38], "bloqueada": False}
PEDIDOS = []     # lo que pidió Tu PC (para las pruebas: /falso/pedidos)


def pantalla_falsa(d=None):
    """Un escritorio de mentira para probar Tu PC: una ventana con un botón y la flecha del mouse. Se dibuja al doble
    (2048 px) para que «acercar» pueda pedir un pedazo nítido (zona), igual que tu PC de verdad."""
    import base64
    from PIL import Image, ImageDraw, ImageFont
    d = d or {}
    k = 2; w, h = 1024 * k, 640 * k
    im = Image.new("RGB", (w, h), (34, 48, 72))
    dr = ImageDraw.Draw(im)
    try:
        fuente = ImageFont.truetype("DejaVuSans.ttf", 11 * k)
    except OSError:
        fuente = None
    R = lambda *c: [v * k for v in c]
    dr.rectangle(R(0, 640 - 40, 1024, 640), fill=(24, 24, 28))
    dr.rectangle(R(180, 120, 840, 480), fill=(246, 245, 242), outline=(90, 90, 90))
    dr.rectangle(R(180, 120, 840, 152), fill=(225, 223, 218))
    dr.text(R(196, 130), "Instalar actualizaciones", fill=(20, 20, 20), font=fuente)
    dr.text(R(210, 200), "Hay 3 actualizaciones listas. ¿Reiniciar ahora?", fill=(40, 40, 40), font=fuente)
    for i in range(8):
        dr.text(R(210, 230 + i * 18), f"KB50{i}4471 · Actualización acumulativa para Windows 11 (letra chiquita {i + 1})", fill=(70, 70, 70), font=fuente)
    dr.rectangle(R(600, 420, 700, 456), fill=(91, 64, 196)); dr.text(R(628, 432), "Aceptar", fill=(255, 255, 255), font=fuente)
    dr.rectangle(R(716, 420, 816, 456), outline=(120, 120, 120)); dr.text(R(740, 432), "Cancelar", fill=(20, 20, 20), font=fuente)
    if not d.get("sin_cursor"):
        x, y = PC["cursor"][0] * w, PC["cursor"][1] * h
        dr.polygon([(x + a * k, y + b * k) for a, b in [(0, 0), (0, 17), (4.5, 13), (7.5, 20), (10, 19), (7, 12), (13, 12)]], fill=(255, 255, 255), outline=(0, 0, 0))
    r = {"monitor": 0, "monitores": 2, "cursor": PC["cursor"], "bloqueada": PC["bloqueada"], "w": 1024, "h": 640}
    z = d.get("zona")
    if z:
        x0, y0, x1, y1 = [max(0.0, min(1.0, float(v))) for v in z]
        im = im.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
        r["zona"] = [x0, y0, x1, y1]
    else:
        im = im.resize((1024, 640), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=70)
    r["img"] = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    PEDIDOS.append({k2: d.get(k2) for k2 in ("accion", "x", "y", "zona", "sin_cursor")})
    return r


_COMPUS = [
    {"id": "b2c4e6a8d0", "nombre": "Mac mini", "equipo": "Mac mini de Alex", "sistema": "mac", "estado": "prendida", "atiende": True,
     "version": "4.57", "capacidades": {"ffmpeg": True, "whisper": True, "gpu": True}, "pin_cerca": True, "tailscale": True},
    {"id": "a1b3c5d7e9", "nombre": "PC", "equipo": "PC-ALEX", "sistema": "windows", "estado": "apagada", "atiende": False,
     "version": "4.56", "atrasada": True, "capacidades": {"ffmpeg": True, "whisper": True, "gpu": True, "whatsapp": True}, "tailscale": True},
    {"id": "c3e5a7b9f1", "nombre": "MacBook Air", "equipo": "MacBook Air de Alex", "sistema": "mac", "estado": "dormida", "atiende": False,
     "version": "4.57", "capacidades": {"ffmpeg": True, "whisper": False}, "tailscale": True}]
_CONF = {"grabaciones": "auto", "proyectos": "b2c4e6a8d0"}


_SUS = {}
def suscriptores_falsos(d=None):
    """Inicio › Suscriptores: gente con cuenta, la lista de espera y lo que hagas (en memoria)."""
    D = 86400
    if not _SUS:
        _SUS.update(gente=[
            {"id": "c-alex", "nombre": "Alex", "correo": "alex@x.com", "dueno": True, "estado": "dueno", "con_onix": True},
            {"id": "c1", "nombre": "Sofía Luna", "correo": "sofia.luna@ejemplo.com", "direccion": "sofi", "con_onix": True,
             "creada": AHORA - 40 * D, "estado": "cortesia", "texto": "Invitación de cortesía, sin costo", "plan": "Cortesía",
             "hasta": 0, "dias_quedan": None, "limitada": False, "cobro_activo": False, "gasto_usd": 1.84, "tope_usd": None},
            {"id": "c2", "nombre": "Mariana Torres Villaseñor", "correo": "mariana.torres.villasenor@universidad.edu.mx", "direccion": "mariana",
             "con_onix": True, "creada": AHORA - 25 * D, "estado": "activa", "texto": "Activa. El siguiente cobro es alrededor del 8 de dic",
             "plan": "Estudiante", "hasta": AHORA + 20 * D, "dias_quedan": 20, "limitada": False, "cobro_activo": True, "gasto_usd": 2.1, "tope_usd": 5},
            {"id": "c3", "nombre": "Luis", "correo": "luis@ejemplo.com", "direccion": "luis", "con_onix": True, "creada": AHORA - 9 * D,
             "estado": "suspendida", "texto": "Tu acceso a Ónix está en pausa", "plan": "", "hasta": 0, "dias_quedan": None,
             "limitada": True, "cobro_activo": False, "gasto_usd": None, "tope_usd": None},
        ], esperando=[
            {"correo": "beto.ruiz@ejemplo.com", "nombre": "Beto Ruiz", "uso": "Escuela", "nota": "Para grabar mis clases de cálculo y no perderme nada", "t": AHORA - 3 * D},
            {"correo": "caro@ejemplo.com", "nombre": "", "uso": "Mi negocio", "nota": "", "t": AHORA - 5 * 3600},
        ], invitados=[{"correo": "dani@ejemplo.com", "nombre": "Dani", "invitado": AHORA - 2 * D, "quitable": True, "regalo_dias": 30}],
           denegadas=[])
    d = d or {}
    acc = d.get("accion") or "lista"
    texto = ""
    if acc == "aceptar":
        s = next((x for x in _SUS["esperando"] + _SUS["denegadas"] if x["correo"] == d.get("correo")), None)
        if s:
            _SUS["esperando"] = [x for x in _SUS["esperando"] if x is not s]; _SUS["denegadas"] = [x for x in _SUS["denegadas"] if x is not s]
            _SUS["invitados"].append({**s, "invitado": time.time(), "quitable": True, "regalo_dias": d.get("dias") or None})
            texto = f"Aceptaste a {s['nombre'] or s['correo']}. Le llegó el correo para crear su cuenta."
    elif acc == "denegar":
        s = next((x for x in _SUS["esperando"] if x["correo"] == d.get("correo")), None)
        if s:
            _SUS["esperando"].remove(s); _SUS["denegadas"].append({**s, "denegada": time.time()})
            texto = f"Denegaste a {s['nombre'] or s['correo']}. Le llegó el correo."
    elif acc == "suspender":
        for g in _SUS["gente"]:
            if g["id"] == d.get("id"): g.update(estado="suspendida", limitada=True)
        texto = "Pausaste el acceso."
    elif acc == "reactivar":
        for g in _SUS["gente"]:
            if g["id"] == d.get("id"): g.update(estado="libre", limitada=False)
        texto = "Ya tiene su acceso de vuelta."
    elif acc != "lista":
        texto = "Listo"
    gente = _SUS["gente"]
    return {"ok": True, "texto": texto, "gente": gente, "esperando": _SUS["esperando"], "invitados": _SUS["invitados"],
            "denegadas": _SUS["denegadas"], "resumen": {"con_onix": 3, "pagando": 1, "ingreso_mes": 199, "esperando": len(_SUS["esperando"]),
            "cobrando": True, "mercadopago": True}}


def compus_falsas(d=None):
    d = d or {}
    if d.get("accion") == "orden":
        orden = d.get("orden") or []
        _COMPUS.sort(key=lambda c: orden.index(c["id"]) if c["id"] in orden else 99)
    if d.get("accion") == "renombrar":
        for c in _COMPUS:
            if c["id"] == d.get("id"): c["nombre"] = d.get("nombre")
    if d.get("accion") in ("grabaciones", "proyectos"):
        _CONF[d["accion"]] = d.get("valor")
    ahora = time.time()
    for n, c in enumerate(_COMPUS):
        c["prioridad"] = n; c["visto"] = ahora - (5 if c["estado"] == "prendida" else 600 if c["estado"] == "dormida" else 86400 * 2)
    return {"ok": True, "ahora": ahora, "compus": _COMPUS, "version_nueva": "4.57", "atiende": "Mac mini",
            "nube": {"version": "4.57", "en_linea": True}, **_CONF}


def dividir_falso(d):
    import sqlite3, sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "nube"))
    import portal_dividir as PD
    g = globals()
    if "_DV" not in g:
        c = sqlite3.connect(":memory:", check_same_thread=False); c.row_factory = sqlite3.Row
        class P:
            con = staticmethod(lambda: c)
        PD.preparar(P)
        t = PD.crear(c, "Viaje a Tequis", "Alex", "alex")
        gr = PD._grupo(c, t)
        for n in ("Dani", "Sofi"): PD._nuevo_miembro(c, gr["id"], n)
        ids = [m["id"] for m in PD._miembros(c, gr["id"])]
        PD.accion(c, gr, {"accion": "gasto", "que": "Hotel", "monto": "2400", "pago": ids[0], "entre": ids})
        PD.accion(c, gr, {"accion": "gasto", "que": "Tacos de la noche", "monto": "385.50", "pago": ids[1], "entre": ids})
        g["_DV"] = c
    c = g["_DV"]
    acc, token = d.get("accion") or "mios", str(d.get("token") or "")
    try:
        if acc == "mios":
            out = {"ok": True, "grupos": PD.mios(c, "alex")}
        elif acc == "crear":
            t = PD.crear(c, d.get("nombre"), "Alex", "alex"); out = {"ok": True, "token": t, "grupos": PD.mios(c, "alex")}
        elif acc in ("unir", "salir"):
            out = {"ok": True, "token": token, "grupos": PD.mios(c, "alex")}
        else:
            out = PD.accion(c, PD._grupo(c, token), d, "alex")
        for x in out.get("grupos") or []:
            x["url"] = "https://onixpin.com/dividir/" + x["token"]
        if out.get("link"):
            out["url"] = "https://onixpin.com" + out["link"]
        c.commit()
        return out
    except ValueError as e:
        return {"ok": False, "error": str(e)}


DIR_FALSA = {"d": "ana-lopez", "elegida": False}


# ------------------------------------------------------------ Grupos del Walkie (docs/GRUPOS.md), de mentiras
# Igual que el hub de verdad (con los cambios de la auditoría del 1 dic 2026): da el id del grupo, lee en claro los
# encabezados de cada mensaje MLS (grupo, época y tipo) y con eso decide (409 si la época no es la de ahora, solo un
# admin manda Commits), lleva un seq por grupo y guarda los Welcome hasta su ack. Nunca abre lo cifrado. Cada pestaña
# es una cuenta según la cookie walkie_falso (para las capturas con dos o tres cels a la vez).
import base64 as _b64, re as _re, secrets as _secrets, struct as _struct, threading as _threading
GR_CUENTAS = {"wyo000000001": ("Alex", "#9ED8C2"), "wbeto0000002": ("Beto Ramírez", "#A9C7F5"), "wcaro0000003": ("Caro Lozano", "#F5D35C"),
              "wana00000004": ("Ana Pérez", "#F5A3B5")}
# Mensajes (docs/MENSAJES.md): todas las cuentas de arriba son amigas entre sí y pueden abrir un chat cifrado de dos.
# Además, «yo» tiene dos amigos que solo usan el Walkie (su Pin): con ellos no hay chat cifrado.
WK_SOLO_PIN = {"w1": ("Dani Ortega", "#BEAF91"), "w2": ("Mamá", "#C9A6B2")}
WK_NOTAS = []          # las notas del Walkie de mentiras: {"id", "de", "para", "t", "dur", "oido", "k"}


def _wk_forma(k):
    return [int(50 + 45 * math.sin(i / 2.3 + k) * math.cos(i / 9.1)) for i in range(64)]


def _wk_sembrar():
    """Unas notas del Walkie de ejemplo: con Ana (de ayer y de hoy, mezcladas con lo cifrado) y con Dani (su Pin)."""
    if WK_NOTAS: return
    yo, ana, t = "wyo000000001", "wana00000004", time.time()
    for i, (de, para, hace, dur, oido) in enumerate([
            (ana, yo, 86400 + 4000, 12.4, True), (yo, ana, 86400 + 3900, 6.1, True), (ana, yo, 86400 + 3600, 21.0, True),
            ("w1", yo, 7200, 12.4, True), (yo, "w1", 7100, 6.1, True), ("w1", yo, 300, 21.0, False), ("w1", yo, 60, 4.2, False)]):
        WK_NOTAS.append({"id": f"{i + 1:016x}", "de": de, "para": para, "t": t - hace, "dur": dur, "oido": (t - hace + 60) if oido else None, "k": i + 1})


def wk_nota(de, para, dur=8.0):
    _wk_sembrar()
    n = {"id": f"{len(WK_NOTAS) + 1:016x}", "de": de, "para": para, "t": time.time(), "dur": float(dur), "oido": None, "k": len(WK_NOTAS) + 1}
    WK_NOTAS.append(n)
    with GRUPOS.nuevo: GRUPOS.nuevo.notify_all()
    return n


def wk_amigos(yo):
    _wk_sembrar()
    lista = [(c, n, col, bool(GRUPOS.disps.get(c))) for c, (n, col) in GR_CUENTAS.items() if c != yo]
    if yo == "wyo000000001": lista += [(c, n, col, False) for c, (n, col) in WK_SOLO_PIN.items()]
    out = []
    for c, n, col, cifrado in lista:
        suyas = [x for x in WK_NOTAS if {x["de"], x["para"]} == {yo, c}]
        out.append({"id": c, "nombre": n, "color": col, "visto": time.time() - (40 if cifrado else 7200), "cifrado": cifrado,
                    "pendientes": sum(1 for x in suyas if x["de"] == c and not x["oido"]), "ultimo": max((x["t"] for x in suyas), default=None)})
    return out


def wk_bandeja(yo, con):
    _wk_sembrar()
    return [{"id": x["id"], "de": x["de"], "para": x["para"], "mio": x["de"] == yo, "t": x["t"], "dur": x["dur"], "oido": x["oido"],
             "hay_audio": True, "forma": _wk_forma(x["k"])} for x in WK_NOTAS if yo in (x["de"], x["para"]) and (not con or con in (x["de"], x["para"]))]

GR_LETRAS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class _GrError(Exception):
    def __init__(self, codigo, texto, **extra):
        super().__init__(texto); self.codigo = codigo; self.texto = texto; self.extra = extra


def _varint(b, i):
    """Largo variable de RFC 9420 §2.1.2 (1, 2 o 4 bytes según los dos bits altos)."""
    n = b[i] >> 6
    if n == 0: return b[i] & 0x3F, i + 1
    if n == 1: return ((b[i] & 0x3F) << 8) | b[i + 1], i + 2
    if n == 2: return int.from_bytes(bytes([b[i] & 0x3F]) + b[i + 1:i + 4], "big"), i + 4
    raise ValueError("varint")


def _encabezado_mls(datos_b64):
    """(group_id, epoch, content_type) de un MLSMessage PrivateMessage o PublicMessage, sin abrir nada."""
    try:
        b = _b64.b64decode(datos_b64, validate=True)
        _, wf = _struct.unpack(">HH", b[:4]); i = 4
        n, i = _varint(b, i); gid = b[i:i + n]; i += n
        epoca = int.from_bytes(b[i:i + 8], "big"); i += 8
        if wf == 2: return gid, epoca, b[i]
        if wf == 1:
            tipo = b[i]; i += 1
            if tipo in (1, 2): i += 4                       # member / external: el índice
            n, i = _varint(b, i); i += n                    # authenticated_data
            return gid, epoca, b[i]
    except Exception:
        pass
    raise _GrError(400, "Eso no es un mensaje de grupo")


class HubGruposFalso:
    def __init__(self):
        self.disps = {}; self.paquetes = {}; self.grupos = {}; self.welcomes = {}; self.invitaciones = {}; self.blobs = {}
        self.nuevo = _threading.Condition(); self.wid = 0

    def _pub(self, c, **extra):
        n, col = GR_CUENTAS.get(c, ("Alguien", "#BEAF91"))
        return {"cuenta": c, "nombre": n, "color": col, **extra}

    def _tipo(self, g, yo):
        par = g.get("par")
        return {"tipo": "directo", "amigo": next(c for c in par if c != yo)} if par else {"tipo": "grupo"}

    def _no_directo(self, gid):
        if (self.grupos.get(gid) or {}).get("par"): raise _GrError(400, "Un chat de dos no admite eso: para eso crea un grupo", motivo="directo")

    def _mio(self, yo, d):
        if d not in self.disps.get(yo, set()): raise _GrError(404, "Ese dispositivo no está registrado")

    def _g(self, gid, yo, admin=False):
        g = self.grupos.get(gid)
        if not g: raise _GrError(404, "Ese grupo no existe")
        rol = g["activos"].get(yo)
        if admin and rol != "admin": raise _GrError(403, "Solo un admin puede hacer eso")
        if not admin and not rol: raise _GrError(403, "No estás en ese grupo")
        return g

    def _revisar(self, gid, g, yo, datos, solo_commit=False):
        grupo, epoca, tipo = _encabezado_mls(datos)
        if grupo != _b64.urlsafe_b64decode(gid + "=="): raise _GrError(400, "Ese paquete es de otro grupo")
        if tipo == 2: raise _GrError(400, "Las propuestas sueltas no se usan")
        if solo_commit and tipo != 3: raise _GrError(400, "Eso no es un Commit")
        if tipo == 3 and g["activos"].get(yo) != "admin": raise _GrError(403, "Solo un admin manda cambios del grupo")
        if epoca != g["epoca"]: raise _GrError(409, "El grupo cambió: vuelve a intentar", motivo="epoca", epoca=g["epoca"])
        return epoca, tipo

    def _push(self, gid, tipo, epoca, datos, yo):
        if len(datos) > 90000: raise _GrError(413, "Paquete muy grande")
        g = self.grupos[gid]
        if any(m["datos"] == datos for m in g["log"]): raise _GrError(409, "Ese paquete ya está guardado en este grupo", motivo="repetido")
        g["seq"] += 1
        m = {"grupo": gid, "seq": g["seq"], "tipo": tipo, "epoca": epoca, "datos": datos, "de": yo, "t": time.time()}
        g["log"].append(m)
        with self.nuevo: self.nuevo.notify_all()
        return m

    def get(self, yo, accion, q):
        if accion == "lista":
            out = []
            for gid, g in self.grupos.items():
                rol = g["activos"].get(yo)
                if rol:
                    x = {"grupo": gid, "rol": rol, "estado": "activo", "ttl": g["ttl"], "epoca": g["epoca"], "ultimo_seq": g["seq"],
                         "desde": g["desde"].get(yo, 0), "miembros": [self._pub(c, rol=r) for c, r in g["activos"].items()], **self._tipo(g, yo)}
                    if rol == "admin":
                        x["pendientes"] = [self._pub(c, con_llaves=sum(1 for d in self.disps.get(c, ()) if self.paquetes.get(d)), por_quitar=pq)
                                           for c, pq in g["pendientes"].items()]
                        x["por_quitar"] = [self._pub(c) for c in g["por_quitar"] if c not in g["pendientes"]]
                    out.append(x)
                elif yo in g["pendientes"]: out.append({"grupo": gid, "estado": "pendiente", **self._tipo(g, yo)})
                elif yo in g["salidos"]: out.append({"grupo": gid, "estado": "salio", **self._tipo(g, yo)})
            return {"grupos": out}
        if accion == "bandeja":
            d = (q.get("dispositivo") or [""])[0]
            self._mio(yo, d)
            acks = set(filter(None, (q.get("ack") or [""])[0].split(",")))
            self.welcomes[d] = [w for w in self.welcomes.get(d, []) if w["id"] not in acks]
            cursores = {}
            for par in filter(None, (q.get("desde") or [""])[0].split(",")):
                gid, _, sq = par.partition(":")
                if sq.isdigit(): cursores[gid] = int(sq)
            espera = min(25.0, float((q.get("espera") or ["0"])[0] or 0)); fin = time.time() + espera
            while True:
                ms = []
                for gid, g in self.grupos.items():
                    if yo in g["activos"]:
                        de = cursores.get(gid, g["desde"].get(yo, 0))
                        ms += [m for m in g["log"] if m["seq"] > de]
                ws = self.welcomes.get(d, [])
                if ms or ws or time.time() >= fin: return {"ahora": time.time(), "mensajes": ms[:500], "welcomes": ws, "mas": len(ms) > 500}
                with self.nuevo: self.nuevo.wait(timeout=min(2.0, max(0.1, fin - time.time())))
        raise _GrError(404, "No existe")

    def post(self, yo, accion, d, q, crudo):
        if accion == "llaves":
            dv = d.get("dispositivo") or ""
            if not _re.fullmatch(r"[A-Za-z0-9_-]{16,64}", dv): raise _GrError(400, "dispositivo inválido")
            s = self.disps.setdefault(yo, set())
            if dv not in s and len(s) >= 5: raise _GrError(400, "Ya tienes 5 dispositivos en los grupos")
            s.add(dv); l = self.paquetes.setdefault(dv, []); n = 0
            for p in d.get("paquetes") or []:
                if len(l) < 20: l.append(p); n += 1
            return {"guardados": n, "total": len(l)}
        if accion == "olvidar":
            dv = d.get("dispositivo"); self._mio(yo, dv)
            self.disps[yo].discard(dv); self.paquetes.pop(dv, None); self.welcomes.pop(dv, None)
            return {"ok": True}
        if accion == "crear":
            self._mio(yo, d.get("dispositivo"))
            gid = _b64.urlsafe_b64encode(_secrets.token_bytes(16)).decode().rstrip("=")
            self.grupos[gid] = {"activos": {yo: "admin"}, "pendientes": {}, "salidos": set(), "por_quitar": set(), "desde": {yo: 0},
                                "epoca": 0, "ttl": 604800, "seq": 0, "log": []}
            return {"grupo": gid, "rol": "admin", "epoca": 0, "ttl": 604800}
        if accion == "directo":              # el chat cifrado de dos: solo entre amigos, único por pareja, los dos admin
            self._mio(yo, d.get("dispositivo")); amigo = d.get("amigo")
            if amigo == yo or amigo not in GR_CUENTAS: raise _GrError(403, "Solo se puede abrir un chat con alguien que ya es tu amigo en el Walkie", motivo="amigos")
            par = tuple(sorted((yo, amigo)))
            for gid, g in self.grupos.items():
                if g.get("par") == par and not g.get("cerrado"):
                    activo = yo in g["activos"]
                    return {"grupo": gid, "tipo": "directo", "amigo": amigo, "rol": "admin", "nuevo": False, "estado": "activo" if activo else "pendiente",
                            "epoca": g["epoca"] if activo else None, "ttl": g["ttl"]}
            gid = _b64.urlsafe_b64encode(_secrets.token_bytes(16)).decode().rstrip("=")
            self.grupos[gid] = {"activos": {yo: "admin"}, "pendientes": {amigo: False}, "salidos": set(), "por_quitar": set(), "desde": {yo: 0},
                                "epoca": 0, "ttl": 604800, "seq": 0, "log": [], "par": par}
            with self.nuevo: self.nuevo.notify_all()
            return {"grupo": gid, "tipo": "directo", "amigo": amigo, "rol": "admin", "nuevo": True, "estado": "activo", "epoca": 0, "ttl": 604800}
        if accion in ("invitar", "rechazar", "quitar"): self._no_directo(d.get("grupo"))
        if accion in ("paquetes", "aprobar") and (self.grupos.get(d.get("grupo")) or {}).get("par") and d.get("cuenta") not in self.grupos[d["grupo"]]["par"]:
            raise _GrError(400, "Un chat de dos no admite a nadie más: para eso crea un grupo", motivo="directo")
        if accion == "invitar":
            self._g(d.get("grupo"), yo, admin=True)
            c = "".join(_secrets.choice(GR_LETRAS) for _ in range(8)); self.invitaciones[c] = d["grupo"]
            return {"codigo": f"{c[:4]}-{c[4:]}", "expira": time.time() + 86400}
        if accion == "unirse":
            c = _re.sub(r"[\s-]", "", str(d.get("codigo") or "").upper())
            gid = self.invitaciones.pop(c, None)
            if not gid: raise _GrError(404, "Ese código ya no sirve: pide uno nuevo")
            self._mio(yo, d.get("dispositivo")); g = self.grupos[gid]
            if yo in g["activos"]: raise _GrError(400, "Ya estás en ese grupo")
            g["pendientes"][yo] = yo in g["por_quitar"]; g["salidos"].discard(yo)
            with self.nuevo: self.nuevo.notify_all()
            return {"grupo": gid, "estado": "pendiente"}
        if accion == "paquetes":
            g = self._g(d.get("grupo"), yo, admin=True); c = d.get("cuenta")
            if c not in g["pendientes"]: raise _GrError(404, "Esa persona no está esperando")
            if g["pendientes"][c]: raise _GrError(409, "Primero hay que quitarla del grupo", motivo="por_quitar")
            out = []
            for dv in self.disps.get(c, set()):
                l = self.paquetes.get(dv) or []
                if l: out.append({"dispositivo": dv, "paquete": l.pop(0)})
            return {"paquetes": out}
        if accion in ("aprobar", "quitar"):
            g = self._g(d.get("grupo"), yo, admin=True); c = d.get("cuenta")
            if accion == "aprobar":
                if c not in g["pendientes"]: raise _GrError(404, "Esa persona no está esperando")
                if g["pendientes"][c]: raise _GrError(409, "Primero hay que quitarla del grupo", motivo="por_quitar")
            elif c not in g["activos"] and c not in g["por_quitar"]: raise _GrError(404, "Esa persona no está en el grupo")
            epoca, _ = self._revisar(d["grupo"], g, yo, d.get("commit") or "", solo_commit=True)
            m = self._push(d["grupo"], "handshake", epoca, d["commit"], yo); g["epoca"] += 1
            if accion == "aprobar":
                g["pendientes"].pop(c); g["activos"][c] = "admin" if g.get("par") else "miembro"; g["desde"][c] = m["seq"]
                for w in d.get("welcome") or []:
                    self.wid += 1
                    self.welcomes.setdefault(w["dispositivo"], []).append({"id": f"w{self.wid}", "grupo": d["grupo"], "datos": w["datos"],
                                                                          "seq": m["seq"], "epoca": g["epoca"]})
            else:
                g["activos"].pop(c, None); g["por_quitar"].discard(c)
                if c in g["pendientes"]: g["pendientes"][c] = False
                else: g["salidos"].add(c)
            with self.nuevo: self.nuevo.notify_all()
            return {"seq": m["seq"], "epoca": g["epoca"]}
        if accion == "rechazar":
            g = self._g(d.get("grupo"), yo, admin=True); g["pendientes"].pop(d.get("cuenta"), None)
            return {"ok": True}
        if accion == "salir":
            g = self.grupos.get(d.get("grupo"))
            if g and g.get("par") and (yo in g["activos"] or yo in g["pendientes"]):      # un directo se cierra para los dos
                g["salidos"] |= set(g["activos"]); g["activos"] = {}; g["pendientes"] = {}; g["cerrado"] = True
                with self.nuevo: self.nuevo.notify_all()
                return {"ok": True}
            g = self._g(d.get("grupo"), yo); g["activos"].pop(yo); g["salidos"].add(yo); g["por_quitar"].add(yo)
            if g["activos"] and "admin" not in g["activos"].values(): g["activos"][next(iter(g["activos"]))] = "admin"
            return {"ok": True}
        if accion == "mandar":
            g = self._g(d.get("grupo"), yo); self._mio(yo, d.get("dispositivo"))
            epoca, tipo = self._revisar(d["grupo"], g, yo, d.get("datos") or "")
            m = self._push(d["grupo"], "handshake" if tipo == 3 else "app", epoca, d["datos"], yo)
            if tipo == 3: g["epoca"] += 1
            return {"seq": m["seq"], "epoca": g["epoca"]}
        if accion == "ttl":
            g = self._g(d.get("grupo"), yo, admin=True); g["ttl"] = int(d.get("segundos") or 604800); return {"ttl": g["ttl"]}
        if accion == "blob":
            gid = (q.get("grupo") or [""])[0]; self._g(gid, yo)
            if len(crudo) > 6 * 1024 * 1024: raise _GrError(413, "Nota muy grande")
            bid = _secrets.token_urlsafe(12); self.blobs[bid] = (gid, crudo)
            return {"blob": bid}
        raise _GrError(404, "No existe")


GRUPOS = HubGruposFalso()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, o):
        c = json.dumps(o).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(c))); self.end_headers(); self.wfile.write(c)
    def _cuenta_falsa(self):
        m = _re.search(r"walkie_falso=([A-Za-z0-9_-]+)", self.headers.get("Cookie") or "")
        return m.group(1) if m else "wyo000000001"
    def _grupos(self, metodo, ruta, cuerpo=b""):
        from urllib.parse import parse_qs
        u = urlparse(ruta); accion = u.path[len("/app/walkie/grupos/"):]; q = parse_qs(u.query); yo = self._cuenta_falsa()
        try:
            if self.headers.get("X-Onix") != "1": raise _GrError(403, "Falta la cabecera de la app")
            if metodo == "GET" and accion.startswith("blob/"):
                gid, datos = GRUPOS.blobs.get(accion[5:], (None, None))
                if datos is None: raise _GrError(404, "Esa nota ya se borró")
                GRUPOS._g(gid, yo)
                self.send_response(200); self.send_header("Content-Type", "application/octet-stream"); self.send_header("Content-Length", str(len(datos)))
                self.end_headers(); return self.wfile.write(datos)
            if metodo == "GET": return self._j(GRUPOS.get(yo, accion, q))
            d = {} if accion == "blob" else json.loads(cuerpo or b"{}")
            return self._j(GRUPOS.post(yo, accion, d, q, cuerpo))
        except _GrError as e:
            c = json.dumps({"error": e.texto, **e.extra}).encode(); self.send_response(e.codigo); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(c))); self.end_headers(); self.wfile.write(c)
    def do_GET(self):
        p = urlparse(self.path).path
        if p.startswith("/app/walkie/grupos/"): return self._grupos("GET", self.path)
        if p == "/biblioteca":                   # la página de Grabaciones de la compu, con los mismos datos
            c = open("../ui/biblioteca.html", "rb").read(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); return self.wfile.write(c)
        if p in ("/", "/index.html"):
            c = open("dist/index.html", "rb").read(); self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); return self.wfile.write(c)
        if p == "/falso/pedidos":
            return self._j(PEDIDOS[-40:])
        if p.startswith("/panel"):
            self.send_response(200); self.send_header("Content-Type", "text/html"); self.end_headers(); return self.wfile.write(b"<body style='background:#08070A;color:#ccc;font-family:sans-serif;padding:20px'>Panel</body>")
        if p == "/api/datos":
            from urllib.parse import parse_qs
            try: dias_q = max(1, min(90, int((parse_qs(urlparse(self.path).query).get("dias") or ["7"])[0])))
            except ValueError: dias_q = 7
            EVENTOS = [e for e in globals()["EVENTOS"] if e["t"] >= time.time() - dias_q * 86400]   # como la nube: solo esos días
            uso = {"sesion": {"usado": 34, "reinicia": time.time() + 7200}, "semana": {"usado": 61, "reinicia": time.time() + 86400 * 3}}
            if os.environ.get("ONIX_FALSO_CLIENTE"):     # un cliente con puro iPhone: sin PC ni Pin, solo su nube
                return self._j({"ahora": time.time(), "eventos": EVENTOS, "latidos": {"nube": {"t": time.time() - 8, "uso": uso}}})
            if os.environ.get("ONIX_FALSO_PC_APAGADA"):   # para ver la app con la PC apagada y el Pin entrando por su túnel
                return self._j({"ahora": time.time(), "eventos": EVENTOS, "latidos": {"pc": {"t": time.time() - 4000, "pin_cerca": False},
                                "nube": {"t": time.time() - 8, "pin_cerca": True, "pin_rssi": -64, "pin_visto": time.time() - 12, "uso": uso}}})
            return self._j({"ahora": time.time(), "eventos": EVENTOS, "latidos": {"pc": {"t": time.time() - 5, "pin_cerca": True, "pin_rssi": -62, "pin_visto": time.time() - 20, "uso": uso,
                            "version": os.environ.get("ONIX_FALSO_VERSION_PC", "5.17")}, "nube": {"t": time.time() - 10, "version": "5.17"}}})
        if p == "/descargar/hay":                # la versión que tu nube reparte a tus compus
            return self._j({"hay": True, "actualizacion": "5.17"})
        if p == "/app/ajustes" and os.environ.get("ONIX_AJUSTES_PRUEBA"):   # solo para probar: unos ajustes de ejemplo
            return self._j(ajustes_de_prueba())
        if p == "/app/walkie/amigos":
            yo = self._cuenta_falsa()
            return self._j({"yo": GRUPOS._pub(yo) | {"id": yo}, "amigos": wk_amigos(yo)})
        if p.startswith("/app/walkie/bandeja"):
            from urllib.parse import parse_qs
            q = parse_qs(urlparse(self.path).query); yo = self._cuenta_falsa(); con = (q.get("con") or [""])[0]
            fin = time.time() + min(20.0, float((q.get("espera") or ["0"])[0] or 0)); desde = float((q.get("desde") or ["0"])[0] or 0)
            while time.time() < fin and not any(x["t"] > desde for x in WK_NOTAS if yo in (x["de"], x["para"])):
                with GRUPOS.nuevo: GRUPOS.nuevo.wait(timeout=1.0)
            return self._j({"ahora": time.time(), "mensajes": wk_bandeja(yo, con)})
        if p.startswith("/app/walkie/audio/"):
            self.send_response(200); self.send_header("Content-Type", "audio/wav"); self.send_header("Content-Length", str(len(AUDIO))); self.end_headers(); return self.wfile.write(AUDIO)
        if p == "/app/compus": return self._j(compus_falsas())
        if p.startswith("/app/proyectos/video/") and os.environ.get("ONIX_FALSO_VIDEO"):   # un mp4 de prueba, con Range
            q = urlparse(self.path).query
            ruta = os.environ["ONIX_FALSO_VIDEO"] + (".jpg" if "v=poster" in q else "")
            datos = open(ruta, "rb").read(); tam = len(datos)
            m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
            a, b = (int(m.group(1) or 0), int(m.group(2) or tam - 1)) if m else (0, tam - 1)
            self.send_response(206 if m else 200)
            self.send_header("Content-Type", "image/jpeg" if "v=poster" in q else "video/mp4")
            self.send_header("Accept-Ranges", "bytes"); self.send_header("Content-Length", str(b - a + 1))
            if m: self.send_header("Content-Range", f"bytes {a}-{b}/{tam}")
            self.end_headers(); return self.wfile.write(datos[a:b + 1])
        if p == "/app/latidos": return self._j({"ahora": time.time(), "n_compus": 3, "latidos": {"pc": {"t": time.time() - 5, "nombre": "Mac mini", "compu_id": "b2c4e6a8d0", "pin_cerca": True}, "nube": {"t": time.time() - 10}}})
        if p == "/app/trabajos": return self._j({"trabajos": []})
        if p == "/app/conector": return self._j({"url": "http://100.64.0.10:8443/mcp/xxxxxxxxxxxxxxxxxxxxxxxx", "pc_escritorio": True})
        if p == "/app/caratulas": return self._j(CARAS)
        if p == "/app/firma": return self._j({})
        if p == "/api/lista": return self._j({"grabaciones": GRABS, "materias": ["Cálculo", "Física", "Narrativa"]})
        if p.startswith("/api/grabacion/"): return self._j({**GRABS[0], "datos": DATOS, "segmentos": SEGS, "hablantes": {"Persona 1": "Profe Ramírez"}})
        if p == "/api/buscar": return self._j({"resultados": [{"grabacion": "a1", "titulo": GRABS[0]["titulo"], "inicio": 42, "texto": SEGS[3]["texto"]}]})
        if p.startswith("/api/audio/"):
            self.send_response(200); self.send_header("Content-Type", "audio/wav"); self.send_header("Content-Length", str(len(AUDIO))); self.end_headers(); return self.wfile.write(AUDIO)
        self.send_response(404); self.end_headers()
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); cuerpo = self.rfile.read(n)
        p = urlparse(self.path).path
        if p.startswith("/app/walkie/grupos/"): return self._grupos("POST", self.path, cuerpo)
        if p == "/app/compus": return self._j({**compus_falsas(json.loads(cuerpo or b"{}")), "texto": "Listo"})
        if p == "/app/actualizar_pc": return self._j({"ok": True, "texto": "Bajando la 5.17, tu PC se reinicia sola en un minuto"})
        if p == "/app/dispositivo":                # «Confirma este dispositivo» (ONIX_FALSO_DISPOSITIVO=codigo o lleno)
            modo = os.environ.get("ONIX_FALSO_DISPOSITIVO", "")
            if modo == "codigo":
                return self._j({"ok": True, "pendiente": True, "codigo_ok": False, "mandado": True, "correo": "g•••@gmail.com", "nombre": "Windows · Chrome"})
            if modo == "lleno":
                return self._j({"ok": True, "pendiente": True, "codigo_ok": True, "lleno": True, "tope": 3, "plan": "Estudiante",
                                "dispositivos": [{"id": "a1", "nombre": "iPhone · App de Ónix", "ultima": time.time() - 300},
                                                 {"id": "b2", "nombre": "Mac · Safari", "ultima": time.time() - 86400},
                                                 {"id": "c3", "nombre": "iPad · Safari", "ultima": time.time() - 4 * 86400}]})
            return self._j({"ok": True, "pendiente": False})
        if p == "/app/suscriptores": return self._j(suscriptores_falsos(json.loads(cuerpo or b"{}")))
        if p == "/app/proyectos" and os.environ.get("ONIX_FALSO_CLIENTE"):   # sin compus: lo que dice la nube
            return self._j({"ok": True, "proyectos": [], "herramientas": {}, "opciones_video": [], "compus": [], "sin_compu": True})
        if p == "/app/proyectos":                    # un proyecto ya listo, con su video y una versión anterior
            d = json.loads(cuerpo or b"{}")
            pr = {"id": "pv1", "nombre": "Actividad 2 · Lógica combinacional", "origen": "drive", "estado": "listo", "etapa": "",
                  "creado": time.time() - 4000, "t": time.time() - 60, "hechos": 13, "total": 13, "bytes": 1.3e9, "bytes_total": 1.3e9,
                  "pct": 100, "compu": "b2c4e6a8d0", "compu_nombre": "Mac mini", "herramientas": {"ffmpeg": True, "whisper": True},
                  "vistas": [], "historial": [{"t": time.time() - 3000, "pedido": "[0:04] la portada más grande"}],
                  "versiones": [{"n": 1, "t": time.time() - 3000, "resumen": "Primera versión, con la portada chica.", "clase": "video", "previa": True, "final": True}],
                  "resultado": {"archivo_final": "salida/Actividad2_final.mp4", "clase": "video", "duracion": 12, "previa": "salida/.vista_previa.mp4",
                                "poster": "salida/.poster.jpg", "resumen": "Junté las 5 simulaciones y los 5 físicos con portada, cortinillas y cintillo.",
                                "link": "https://drive.google.com/file/d/prueba/view",
                                "tomas": [{"video": "P1_MUX (2).mp4", "problema": "P1", "toma": "2", "ok": True, "detalle": "las 16 combinaciones bien"}]},
                  "archivos": [], "carpeta": "/Users/alex/Desktop/Ónix/Proyectos/Actividad 2"}
            if d.get("accion") == "detalle": return self._j({"ok": True, "proyecto": pr})
            if d.get("accion") == "lista": return self._j({"ok": True, "proyectos": [pr], "herramientas": {}, "opciones_video": []})
            return self._j({"ok": True, "texto": "Va"})
        if p == "/app/vincular": return self._j({"codigo": "482 913", "direccion": "onix-alex.tail1234.ts.net:8443"})
        if p == "/app/direccion":                    # «Tu dirección» (ONIX_FALSO_DIR=elegida | dueno para ver los otros casos)
            d = json.loads(cuerpo or b"{}")
            modo = os.environ.get("ONIX_FALSO_DIR", "")
            base = {"ok": True, "direccion": "alex" if modo == "dueno" else DIR_FALSA["d"], "dominio": "onixpin.com",
                    "elegida": modo in ("elegida", "dueno") or DIR_FALSA["elegida"], "puede": modo != "dueno",
                    "dueno": modo == "dueno", "url_cambiar": "https://onixpin.com/cuenta/direccion"}
            if d.get("accion") == "sugerencias":
                return self._j({**base, "sugerencias": [{"d": "ana", "libre": False}, {"d": "analopez", "libre": True},
                                                        {"d": "ana-lopez", "libre": True}, {"d": "ana-mx", "libre": True},
                                                        {"d": "alopez", "libre": True}, {"d": "mi-ana", "libre": True}]})
            if d.get("accion") == "libre":
                x = d.get("d") or ""
                if x in ("ana", "alex", "onix", "soporte"):
                    return self._j({"libre": False, "motivo": "Esa está apartada." if x != "ana" else "Esa ya no está libre"})
                return self._j({"libre": len(x) >= 3, "motivo": None if len(x) >= 3 else "Muy corta: mínimo 3."})
            if d.get("accion") == "elegir":
                DIR_FALSA.update(d=d.get("d"), elegida=True)
                return self._j({**base, "direccion": DIR_FALSA["d"], "elegida": True, "mensaje": f"Listo: {DIR_FALSA['d']}.onixpin.com"})
            return self._j(base)
        if p == "/app/reflejo": return self._j(reflejo_falso(json.loads(cuerpo or b"{}")))
        if p == "/app/ajustes" and os.environ.get("ONIX_AJUSTES_PRUEBA") and cuerpo[:1] == b"{" and not any(k in cuerpo for k in (b"conexion_", b"predeterminados")):
            ajustes_de_prueba().update(json.loads(cuerpo)); return self._j({"ok": True})
        if p == "/app/ajustes" and b"conexion_url" in cuerpo:      # botón «Conectar Google/Spotify» (prueba)
            return self._j({"ok": True, "url": "https://accounts.google.com/o/oauth2/v2/auth?prueba=1"})
        if p == "/app/ajustes" and b"conexion_quitar" in cuerpo:
            return self._j({"ok": True, "aviso": "Listo, lo desconecté"})
        if p == "/app/sincro":
            d = json.loads(cuerpo or b"{}")
            if d.get("accion") != "estado":
                time.sleep(0.6); return self._j({"ok": True, "texto": "Listo, subí onix a GitHub (4 archivos)."})
            return self._j({"pc": True, "github": False, "encargos": 1, "nube": True, "sincro": {
                "activo": True, "corriendo": True, "conectado": True, "al_dia": False,
                "conflictos": ["/home/ubuntu/Documents/Tec/Reporte final.sync-conflict-20261015-101500-ABC.docx"],
                "carpetas": [
                    {"id": "onix-escritorio", "nombre": "Escritorio", "on": True, "estado": "idle", "gb": 2.4, "falta_mb": 0},
                    {"id": "onix-documentos", "nombre": "Documentos", "on": True, "estado": "syncing", "gb": 6.1, "falta_mb": 310},
                    {"id": "onix-proyectos", "nombre": "Proyectos", "on": True, "estado": "idle", "gb": 1.2, "falta_mb": 0, "nota": "C:\\dev"},
                    {"id": "onix-datos", "nombre": "Lo de Ónix", "on": True, "estado": "idle", "gb": 0.01, "falta_mb": 0},
                    {"id": "onix-descargas", "nombre": "Descargas", "on": False, "nota": ""},
                    {"id": "onix-imagenes", "nombre": "Imágenes", "on": False, "nota": ""}]},
                "repos": [{"nombre": "onix", "rama": "main", "cambios": 4, "adelante": 0, "atras": 0, "ultimo": "Respaldo 14/10/2026", "cuando": time.time() - 50000},
                          {"nombre": "onix-pin", "rama": "main", "cambios": 0, "adelante": 0, "atras": 2, "ultimo": "v0.5", "cuando": time.time() - 90000},
                          {"nombre": "mi-proyecto", "rama": "main", "cambios": 0, "adelante": 0, "atras": 0, "ultimo": "Bloque N", "cuando": time.time() - 200000}]})
        if p == "/app/pin/codigo":
            VINC["t"] = time.time(); return self._j({"ok": True, "codigo": "482913", "dura": 900, "modo": "pc", "nube_posible": True})
        if p == "/app/pin/vinculo":   # a los 5 s «llega» un Pin con su huella, para ver la pantalla de comparar
            listo = time.time() - VINC.get("t", 0) > 5
            return self._j({"estado": "listo" if listo else "esperando", "quedan": 900, **({"huella": "A1B2 C3D4 E5F6 0718"} if listo else {})})
        if p == "/app/pin/rechazar": time.sleep(0.8); return self._j({"ok": True})
        if p == "/app/walkie/mandar":
            from urllib.parse import parse_qs
            para = (parse_qs(urlparse(self.path).query).get("para") or [""])[0]
            return self._j({"ok": True, "id": wk_nota(self._cuenta_falsa(), para, max(1.0, len(cuerpo) / 32000))["id"]})
        if p == "/app/walkie/oido":
            for x in WK_NOTAS:
                if x["id"] == json.loads(cuerpo or b"{}").get("id") and x["para"] == self._cuenta_falsa(): x["oido"] = time.time()
            return self._j({"ok": True})
        if p == "/app/walkie/borrar": return self._j({"ok": True})
        if p == "/falso/walkie":             # para las capturas: llega una nota del Walkie de alguien, ahorita
            d = json.loads(cuerpo or b"{}"); return self._j(wk_nota(d.get("de"), d.get("para"), d.get("dur") or 8))
        if p == "/app/walkie/invitar": return self._j({"codigo": "KXMR7PQA"})
        if p == "/app/walkie/aceptar": return self._j({"ok": True, "amigo": {"id": "w3", "nombre": "Sofi", "color": "#A9C7F5"}})
        if p == "/app/pulso": return self._j(pulso_falso(json.loads(cuerpo or b"{}")))
        if p == "/app/tareas": return self._j(tareas_falsas(json.loads(cuerpo or b"{}")))
        if p == "/app/dividir":              # Dividir gastos: con la misma lógica del portal, en memoria
            return self._j(dividir_falso(json.loads(cuerpo or b"{}")))
        if p == "/app/atajo":                # Hablarle con el botón: la llave del atajo (de mentiras)
            d = json.loads(cuerpo or b"{}")
            base = {"ok": True, "url": "https://sofi.onixpin.com/atajo", "tiene": d.get("accion") == "crear", "usado": None}
            return self._j({**base, "llave": "a_PruebaDeMentiras123"} if d.get("accion") == "crear" else base)
        if p == "/app/vida":                 # Tu vida: el nucleo/vida.py de verdad, con un archivo de prueba
            return self._j(vida_falsa(json.loads(cuerpo or b"{}")))
        if p == "/app/orden/progreso":
            d = json.loads(cuerpo or b"{}")
            if d.get("accion") == "detener" and _pr().estado_de(d.get("id")) in ("trabajando", "permiso"):
                _pr().fin(d.get("id"), "Lo paré.", "detenida")
                if ORDEN.get("ev"): ORDEN["ok"] = False; ORDEN["ev"].set()
            return self._j(_pr().leer(d.get("id"), d.get("desde")) or {"ok": False, "error": "Ya no sé de esa orden"})
        if p == "/app/inicio":
            d = json.loads(cuerpo or b"{}"); texto = None
            if d.get("accion") == "permiso" and ORDEN.get("ev") and int(d.get("id") or 0) == ORDEN.get("pid"):
                ORDEN["ok"] = bool(d.get("ok")); ORDEN["ev"].set(); texto = "Permitido" if d.get("ok") else "Negado"
            permisos = [{"id": 7, "texto": "Deshacer cambios de un proyecto (onix: app.py y nucleo/jarvis.py)",
                         "cabeza": "¿Te parece?", "t": time.time()}] if ORDEN.get("ev") and not ORDEN["ev"].is_set() else []
            if d.get("accion") == "timer":
                seg = int(float(d.get("minutos") or 0) * 60)
                VIENE.append({"id": f"t{len(VIENE)}", "tipo": "timer", "texto": d.get("nombre") or f"Timer de {seg // 60} minutos",
                              "cuando": time.time() + seg, "duracion": seg, "enfoque": False, "de_app": False})
                texto = f"Timer de {seg // 60} minutos, va"
            if d.get("accion") == "quitar":
                VIENE[:] = [r for r in VIENE if r["id"] != d.get("id")]; texto = "Listo, lo quité"
            return self._j({"ok": True, "texto": texto, "ahora": time.time(), "pc": True, "permisos": permisos, "avisos": [],
                            "pendientes":sorted([r for r in VIENE if r["cuando"] > time.time()], key=lambda r: r["cuando"])})
        if p == "/app/pantalla":
            d = json.loads(cuerpo or b"{}")
            if d.get("x") is not None and d.get("accion") in ("clic", "doble", "derecho", "mover"):
                PC["cursor"] = [d["x"], d["y"]]
            time.sleep(0.15)
            return self._j(pantalla_falsa(d))
        if p == "/app/orden":
            d = json.loads(cuerpo or b"{}") if cuerpo[:1] == b"{" else {}
            if d.get("progreso") and re.search(r"\bmac\b|pasos|comandos", str(d.get("texto") or ""), re.I):
                time.sleep(0.6); c = _pr().marca(orden_larga(d["texto"])).encode()   # tarda: la app sigue los pasos
            else:
                time.sleep(1); c = "Listo, te puse el recordatorio para mañana a las 9.".encode()
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); return self.wfile.write(c)
        if p == "/app/archivo":                   # una foto o archivo del + del chat
            time.sleep(1); c = "Es una banqueta mojada de noche con un letrero beige. Si me dices dónde la tomaste, te digo más.".encode()
            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); return self.wfile.write(c)
        if p == "/app/pin/conectar_wifi":
            return self._j({"ok": True, "mensaje": "Listo, tu Pin prendió su red."})
        if p == "/app/pin/actualizar":
            return self._j({"ok": True, "hay": True, "nueva": True, "fecha": time.time() - 600, "mensaje": "Listo, tu Pin se está actualizando. Tarda como un minuto y se reinicia solo."})
        if p == "/app/encontrar":
            c = "Listo, tu Pin está sonando. Dale clic a la perilla para callarlo.".encode(); self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers(); return self.wfile.write(c)
        if p == "/api/preguntar": time.sleep(1); return self._j({"respuesta": "El profe dijo que el examen del viernes incluye sustitución trigonométrica e integración por partes."})
        return self._j({"texto": "Te lo mandé a Inicio", **GRABS[0], "datos": DATOS, "segmentos": SEGS, "hablantes": {}})


VINC = {}
_T = [("timer", "Timer", "Solo mientras corre uno: el anillo y lo que falta", 1, 1), ("grabacion", "Grabación", "Solo mientras grabas una clase, en el Pin o en la PC", 1, 1),
      ("musica", "Música", "Solo mientras suena algo en tu Spotify, con la portada del álbum", 1, 1), ("hora", "Hora", "La hora grande con el día", 1, 0),
      ("agenda", "Agenda", "Lo que te queda hoy (o mañana, ya en la noche)", 1, 0), ("clima", "Clima", "Temperatura, máxima, mínima y si va a llover", 1, 0),
      ("tareas", "Entregas", "Lo que tienes que entregar en Canvas esta semana", 1, 0), ("notificaciones", "Notificaciones", "Las últimas de tus apps importantes", 0, 0),
      ("correo", "Correo", "Cuántos sin leer y de quién", 0, 0), ("monedas", "Monedas", "Cuántos pesos vale cada moneda que escojas", 1, 0),
      ("acciones", "Acciones", "Precio y cuánto cambió hoy, de los símbolos que pongas", 1, 0), ("claude", "Uso de Claude", "Cuánto llevas de tus 5 horas y de la semana", 1, 0)]
CARAS = {"tarjetas": [{"id": a, "nombre": b, "desc": c, "on": bool(d), "momento": bool(e)} for a, b, c, d, e in _T],
         "monedas": ["USD", "EUR"], "monedas_todas": [["USD", "Dólar"], ["EUR", "Euro"], ["GBP", "Libra"], ["JPY", "Yen"], ["CAD", "Dólar canadiense"], ["BTC", "Bitcoin"]],
         "acciones": "NVDA, WALMEX.MX", "esfera_hora": False, "esfera_clima": True, "cerca": True}
CARAS["vista"] = {"textos": {"fecha": "Sáb 24", "siguiente": "7:00 Alarma", "claude": "Claude 34%"}, "clima": {"t": 19, "i": "nube"}, "claude": 0.34}
CARAS["cara"] = {"arriba": "hora", "abajo": "clima", "aro": "claude", "ojos": 0, "color": 0}
CARAS["cara_opciones"] = {"arriba": [["hora", "La hora"], ["fecha", "La fecha"], ["siguiente", "Lo que sigue"], ["nada", "Nada"]],
    "abajo": [["clima", "El clima"], ["siguiente", "Lo que sigue"], ["fecha", "La fecha"], ["claude", "Uso de Claude"], ["hora", "La hora"], ["nada", "Nada"]],
    "aro": [["nada", "Sin aro"], ["claude", "Uso de Claude (sesión)"], ["dia", "Cuánto va del día"]],
    "ojos": ["Clásicos", "Píldora", "Brillitos", "Robot", "Grandes"],
    "colores": [["Lavanda", "#B8A1FF"], ["Menta", "#5EE6B0"], ["Ámbar", "#FFB447"], ["Cielo", "#62C2FF"], ["Rosa", "#FF8CC6"], ["Blanco", "#F2F0EA"]]}
VIENE = [
    {"id": "t1", "tipo": "timer", "texto": "Pasta", "cuando": AHORA + 431, "duracion": 600, "enfoque": False, "de_app": False},
    {"id": "r1", "tipo": "recordatorio", "texto": "Pagar la luz", "cuando": AHORA + 3600 * 2.4, "duracion": None, "enfoque": False, "de_app": False},
    {"id": "a1", "tipo": "alarma", "texto": "Alarma", "cuando": AHORA + 3600 * 9, "duracion": None, "enfoque": False, "de_app": True}]
ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("ONIX_FALSO_PUERTO") or 8790)), H).serve_forever()

