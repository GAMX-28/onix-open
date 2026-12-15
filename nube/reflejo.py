"""Tu reflejo: lo que cuenta la pantalla «Actividad y uso › Tu reflejo» de la app.

Todo sale del registro de órdenes de tu nube (la tabla eventos). Aquí no hay red ni modelo: son cuentas. Lo único
que se le manda al modelo (lo arma `para_modelo`) son números y pedacitos cortos de órdenes ya filtradas.

Privacidad, en código (cada regla tiene su prueba en tests/test_reflejo.py):
- Lo del modo privado no entra (ni se registra, y si algo llegara marcado como privado, se descarta aquí).
- Solo cuentan las órdenes que llegaron por tus propios canales: lo de un invitado u otro origen no se mezcla.
- Salud (comida, gym, medicinas, ánimo) y dinero solo salen como nombre de categoría: sin número, sin porcentaje,
  sin ejemplos, nunca hasta arriba, y los porcentajes de lo demás se calculan sin ellas (no se pueden deducir).
- De correo y mensajes no sale ningún texto: ni lo que dictaste ni lo que Ónix contestó.
- La respuesta de Ónix nunca sale de aquí (puede traer lo que leyó de tu correo, tu agenda o tus archivos).
"""
import calendar
import datetime as dt
import hashlib
import re
import unicodedata

PERIODOS = {"mes": "Este mes", "mes_pasado": "Mes pasado", "3m": "3 meses", "6m": "6 meses", "12m": "12 meses"}
_MESES = {"3m": 3, "6m": 6, "12m": 12}
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")

# por dónde le hablas: solo estos orígenes son tuyos. Lo que llegue con otro (un invitado, algo nuevo) no cuenta.
CANALES = {"pin": "Pin", "cel": "Cel", "app": "Cel", "iphone": "Cel", "atajo": "Cel", "vida": "Cel", "seguimiento": "Cel",
           "voz": "Voz en la compu", "teclado": "Teclado en la compu", "telegram": "Telegram"}
_VIAS = ("rapido", "claude")
_PRIVADO = re.compile(r"privad|sin_filtros|venice|kimi|deepseek|uncensored", re.I)

# (id, nombre, herramientas y acciones que la delatan, sensible, sin_texto)
CATEGORIAS = (
    ("salud", "Salud", (), True, True),
    ("dinero", "Dinero", ("gastos", "dolar", "compra", "precio", "pedidos"), True, True),
    ("correo", "Correo", ("correo", "correo_buscar", "correo_mandar", "correo_de", "sin_contestar", "importantes"),
     False, True),
    ("mensajes", "Mensajes y llamadas", ("whatsapp_mensaje", "whatsapp_llamar", "whatsapp_audio", "whatsapp_leer",
                                         "whatsapp_archivo", "wa_archivo", "wa_audio", "wa_contestar", "wa_leer",
                                         "walkie_pc", "llamada_telefono", "mensaje_al_celular"), False, True),
    ("recordatorios", "Alarmas y recordatorios", ("recordatorio", "recordatorio_crear", "recordatorios_listar",
                                                  "recordatorio_cancelar", "pendientes", "tareas_automaticas",
                                                  "alarma", "timer"), False, False),
    ("musica", "Música y videos", ("spotify", "spotify_reproducir", "spotify_buscar", "spotify_control",
                                   "youtube_reproducir", "youtube_buscar", "medios", "medios_app", "reproducir",
                                   "volumen", "salida_audio", "audio_salida"), False, False),
    ("clases", "Clases y grabaciones", ("grabar", "grabar_clase", "grabaciones", "estudiar", "tareas_tec",
                                        "entregas_tec", "entregas", "juntar_audios", "dictado"), False, False),
    ("proyectos", "Proyectos y código", ("claude_code", "claude_code_pedido", "claude_code_terminal", "claude_trabajo",
                                         "programar", "trabajo_programa", "programa_nota", "claude_en_proyecto",
                                         "terminal_proyecto", "proyecto_archivos", "horas_proyectos", "horas",
                                         "tarea_en_segundo_plano", "convertir_video"), False, False),
    ("agenda", "Agenda y tu día", ("agenda", "pulso", "resumen", "clima", "hora", "fecha", "plan_semana", "rutina",
                                   "modo_ausente", "modo_enfoque", "enfoque", "no_molestar"), False, False),
    ("vida", "Tu vida", ("vida", "memoria", "mis_datos", "firmar_documento", "contrasena"), False, True),
    ("compu", "La compu", ("abrir_app", "cerrar_app", "abrir_url", "ventana", "ventanas", "minimizar_ventanas",
                           "captura", "captura_pantalla", "teclas", "pestana", "brillo", "bloquear", "bloquear_pc",
                           "suspender", "suspender_pc", "apagar_pc", "control_pc", "usar_compu", "en_tu_compu",
                           "escribir", "escribir_texto", "escribir_en_cursor", "portapapeles", "portapapeles_historial",
                           "copiar_portapapeles", "buscar_archivo", "listar_archivos", "ver_pantalla", "navegar",
                           "office_leer", "word_escribir", "word_reemplazar", "excel_escribir", "google_docs",
                           "enviar_archivo", "mandar_archivo", "ocr", "copiar_texto_pantalla", "compus", "pc_y_nube",
                           "notificaciones", "buscar_celular", "buscar_cel", "editar_texto_activo", "seleccion"),
     False, False),
    ("buscar", "Buscar y preguntar", ("google", "buscar_vuelos", "claude_chat", "claude_app", "claude_nuevo",
                                      "claude_escribir", "mostrar_visual", "grafica", "platica_buscar", "uso_claude"),
     False, False),
)
_DE_HERRAMIENTA = {h: c[0] for c in CATEGORIAS for h in c[2]}
_INFO = {c[0]: c for c in CATEGORIAS}
_INFO["platica"] = ("platica", "Preguntas y plática", (), False, False)
_INFO["otros"] = ("otros", "Otras cosas", (), False, False)

_SALUD = re.compile(
    r"\b(com[ií]|desayun\w*|almorc\w*|cen[eé]|calor[ií]as?|kcal|prote[ií]na|dieta|gym|gimnasio|entren\w*|pesas|"
    r"cardio|medicin\w*|pastillas?|medicament\w*|dosis|doctor\w*|dentista|psic[oó]log\w*|terapia|[aá]nimo|"
    r"me siento|me sent[ií]|triste\w*|ansiedad|ansios\w*|estr[eé]s\w*|deprim\w*|insomnio|dorm[ií]|"
    r"me duele|dolor|enferm\w*|gripa|fiebre|peso|pes[eé]|presi[oó]n|glucosa|menstru\w*|regla)\b", re.I)
_SECRETO = re.compile(r"contrase[nñ]a|password|\bnip\b|\bclave\b|tarjeta|cvv|token|\bcurp\b|\brfc\b", re.I)
_CORREO_TXT = re.compile(r"\b(correo|mail|email|gmail|whats\w*|mensaje|m[aá]ndale|escr[ií]bele|dile a|cont[eé]stale)\b", re.I)

PREGUNTAS = (
    "¿Qué quieres seguir haciendo sin ayuda, aunque Ónix lo haga más rápido?",
    "¿Qué le pediste este periodo que antes ni intentabas hacer?",
    "¿Hay algo que le pides por costumbre y ya no te sirve?",
    "¿En qué momento del día te ayuda más, y en cuál te distrae?",
    "¿Qué tarea te gustaría entender mejor antes de volver a delegarla?",
    "Cuando te contesta algo importante, ¿cómo compruebas que está bien?",
    "¿Qué harías con una hora libre a la semana si Ónix se encargara de lo repetido?",
    "¿Qué le pedirías si supieras explicárselo mejor?",
    "¿Hay alguna decisión que prefieres tomar sin preguntarle a nadie, tampoco a Ónix?",
    "¿De lo que delegaste, qué te gustaría volver a hacer a mano de vez en cuando?",
)


# ---------------------------------------------------------------------------------------------- tiempo y periodos
def _zona(desfase_min):
    """La zona del cel: lo que da `new Date().getTimezoneOffset()` (minutos, positivo al oeste de UTC)."""
    try:
        m = max(-840, min(840, int(desfase_min)))
    except (TypeError, ValueError):
        m = 0
    return dt.timezone(dt.timedelta(minutes=-m))


def _menos_meses(d, n):
    y, m = d.year, d.month - n
    while m <= 0:
        y, m = y - 1, m + 12
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def rango(periodo, ahora, desfase_min=0):
    """(desde, hasta, antes_desde, antes_hasta) en epoch. «antes» es el tramo del mismo largo justo antes, para
    comparar parejo: este mes contra los mismos días del mes pasado, 3 meses contra los 3 anteriores."""
    if periodo not in PERIODOS:
        raise ValueError("periodo")
    z = _zona(desfase_min)
    hoy = dt.datetime.fromtimestamp(ahora, z)
    inicio_mes = hoy.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if periodo == "mes":
        desde, hasta = inicio_mes, hoy
        a_desde = _menos_meses(inicio_mes, 1)
        a_hasta = min(a_desde + (hasta - desde), inicio_mes)
    elif periodo == "mes_pasado":
        desde, hasta = _menos_meses(inicio_mes, 1), inicio_mes
        a_desde, a_hasta = _menos_meses(inicio_mes, 2), desde
    else:
        n = _MESES[periodo]
        desde, hasta = _menos_meses(hoy, n), hoy
        a_desde, a_hasta = _menos_meses(hoy, 2 * n), desde
    return desde.timestamp(), hasta.timestamp(), a_desde.timestamp(), a_hasta.timestamp()


# ---------------------------------------------------------------------------------------------- qué cuenta
def _lista(v):
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def es_propia(e):
    """¿Esta orden entra a tu reflejo? Fuera: lo privado, lo de un invitado y lo que no fue una orden atendida."""
    if not isinstance(e, dict) or e.get("via") not in _VIAS:
        return False
    if (e.get("origen") or "") not in CANALES:
        return False
    if e.get("invitado") or e.get("de") or e.get("privado"):
        return False
    return not any(_PRIVADO.search(str(e.get(k) or "")) for k in ("via", "modelo", "origen", "dispositivo"))


def propias(eventos):
    return [e for e in eventos or [] if es_propia(e)]


def categoria(e):
    """La categoría de una orden. Salud manda sobre cualquier otra (aunque haya usado «vida» o el correo)."""
    texto = str(e.get("texto") or "")
    nombres = _lista(e.get("herramientas")) + _lista(e.get("acciones"))
    if _SALUD.search(texto):
        return "salud"
    cats = [_DE_HERRAMIENTA[n] for n in nombres if n in _DE_HERRAMIENTA]
    for c in ("dinero", "correo", "mensajes"):          # lo delicado gana si hay varias
        if c in cats:
            return c
    if cats:
        return cats[0]
    return "platica" if e.get("via") == "claude" else "otros"


def _norm(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ñ ]", " ", t)).strip()


def recorte(texto, largo=80):
    """Un pedacito de una orden para enseñar o mandar de ejemplo: sin correos, links, teléfonos ni números largos,
    y cortado en palabra completa. Vacío si la orden trae algo que parece secreto."""
    t = re.sub(r"\s+", " ", str(texto or "")).strip()
    if not t or _SECRETO.search(t):
        return ""
    t = re.sub(r"\S+@\S+", "(correo)", t)
    t = re.sub(r"https?://\S+|www\.\S+", "(link)", t)
    t = re.sub(r"\+?\d[\d\s().-]{6,}\d", "(número)", t)
    t = re.sub(r"\d{5,}", "(número)", t)
    if len(t) > largo:
        t = t[:largo].rsplit(" ", 1)[0].rstrip(",;:.")
    return t


def _con_texto(e, cat):
    """¿Se puede enseñar el texto de esta orden? Nunca el de salud, dinero, correo, mensajes ni Tu vida, ni una
    orden que hable de correo o mensajes aunque la haya resuelto otra herramienta."""
    return not _INFO[cat][4] and not _CORREO_TXT.search(str(e.get("texto") or ""))


# ---------------------------------------------------------------------------------------------- las cuentas
def _racha(dias):
    """(la racha más larga, la racha que sigue viva al final) de un conjunto de fechas."""
    if not dias:
        return 0, 0
    orden = sorted(dias)
    mejor = actual = 1
    for a, b in zip(orden, orden[1:]):
        actual = actual + 1 if (b - a).days == 1 else 1
        mejor = max(mejor, actual)
    return mejor, actual


def _serie(ev, desde, hasta, z):
    """La gráfica: por día si el periodo es de hasta 62 días, por semana hasta 6 meses y por mes en adelante."""
    d0, d1 = dt.datetime.fromtimestamp(desde, z).date(), dt.datetime.fromtimestamp(max(desde, hasta - 1), z).date()
    n = (d1 - d0).days + 1
    paso = "dia" if n <= 62 else "semana" if n <= 190 else "mes"
    cubetas, claves = {}, []

    def clave(d):
        if paso == "dia":
            return d
        if paso == "semana":
            return d - dt.timedelta(days=d.weekday())
        return d.replace(day=1)
    d = d0
    while d <= d1:
        k = clave(d)
        if k not in cubetas:
            cubetas[k] = 0
            claves.append(k)
        d += dt.timedelta(days=1)
    for e in ev:
        k = clave(dt.datetime.fromtimestamp(e["t"], z).date())
        if k in cubetas:
            cubetas[k] += 1
    return paso, [{"d": k.isoformat(), "n": cubetas[k]} for k in claves]


def cifras(eventos, desde, hasta, desfase_min=0):
    """Los números del periodo, ya solo con tus órdenes."""
    z = _zona(desfase_min)
    ev = [e for e in propias(eventos) if desde <= float(e.get("t") or 0) < hasta]
    horas, semana, por_dia, canales = [0] * 24, [0] * 7, {}, {}
    for e in ev:
        f = dt.datetime.fromtimestamp(e["t"], z)
        horas[f.hour] += 1
        semana[f.weekday()] += 1
        por_dia[f.date()] = por_dia.get(f.date(), 0) + 1
        c = CANALES[e.get("origen") or ""]
        canales[c] = canales.get(c, 0) + 1
    total = len(ev)
    racha, racha_viva = _racha(set(por_dia))
    hoy = dt.datetime.fromtimestamp(max(desde, hasta - 1), z).date()
    if not por_dia or (hoy - max(por_dia)).days > 1:
        racha_viva = 0
    mejor_dia = max(por_dia.items(), key=lambda kv: (kv[1], kv[0])) if por_dia else None
    paso, serie = _serie(ev, desde, hasta, z)
    return {
        "total": total,
        "dias_activos": len(por_dia),
        "dias_periodo": max(1, (hoy - dt.datetime.fromtimestamp(desde, z).date()).days + 1),
        "hora_pico": horas.index(max(horas)) if total else None,
        "dia_mas_activo": DIAS[semana.index(max(semana))] if total else None,
        "mejor_fecha": {"d": mejor_dia[0].isoformat(), "n": mejor_dia[1]} if mejor_dia else None,
        "racha": racha, "racha_viva": racha_viva,
        "canales": [{"n": k, "v": v, "pct": round(100 * v / total)} for k, v in sorted(canales.items(), key=lambda kv: -kv[1])],
        "por_hora": horas, "por_dia_semana": semana, "paso": paso, "serie": serie,
        "sin_claude": sum(1 for e in ev if e.get("via") == "rapido"),
    }


def temas(eventos, desde, hasta):
    """Qué le delegas, por tipo. Lo sensible va al final, sin número ni porcentaje; el porcentaje de lo demás se
    saca sin contar lo sensible. Si en el periodo solo hubo temas sensibles, no se desglosa nada."""
    ev = [e for e in propias(eventos) if desde <= float(e.get("t") or 0) < hasta]
    cuenta = {}
    for e in ev:
        c = categoria(e)
        cuenta[c] = cuenta.get(c, 0) + 1
    abiertas = {c: n for c, n in cuenta.items() if not _INFO[c][3]}
    base = sum(abiertas.values())
    # sin la cuenta de cada tema: con el total y las cuentas se podría deducir cuánto fue lo sensible
    filas = [{"id": c, "nombre": _INFO[c][1], "pct": round(100 * n / base)}
             for c, n in sorted(abiertas.items(), key=lambda kv: (-kv[1], kv[0]))]
    if not filas:
        return {"filas": [], "solo_personales": bool(cuenta)}
    filas += [{"id": c, "nombre": _INFO[c][1], "sensible": True} for c in sorted(cuenta) if _INFO[c][3]]
    return {"filas": filas, "solo_personales": False}


def ejemplos(eventos, desde, hasta, por_tema=3, largo=80):
    """Pedacitos de órdenes por tema, para dar ejemplos. Solo de temas que se pueden enseñar."""
    ev = [e for e in propias(eventos) if desde <= float(e.get("t") or 0) < hasta]
    fuera, vistos = {}, set()
    for e in sorted(ev, key=lambda e: -float(e.get("t") or 0)):
        c = categoria(e)
        if not _con_texto(e, c):
            continue
        t = recorte(e.get("texto"), largo)
        if len(t) < 6 or _norm(t) in vistos or len(fuera.get(c, [])) >= por_tema:
            continue
        vistos.add(_norm(t))
        fuera.setdefault(c, []).append(t)
    return fuera


def repetidas(eventos, desde, hasta, desfase_min=0, minimo=3, tope=5):
    """Lo que pides casi con las mismas palabras varias veces: [{texto, n, hora}] (hora: a la que más lo pides)."""
    z = _zona(desfase_min)
    grupos = {}
    for e in propias(eventos):
        if not desde <= float(e.get("t") or 0) < hasta:
            continue
        c = categoria(e)
        if not _con_texto(e, c):
            continue
        k = _norm(e.get("texto"))
        if len(k) < 6:
            continue
        g = grupos.setdefault(k, {"texto": recorte(e.get("texto")), "n": 0, "horas": [0] * 24, "cat": c})
        g["n"] += 1
        g["horas"][dt.datetime.fromtimestamp(e["t"], z).hour] += 1
    fuera = [{"texto": g["texto"], "n": g["n"], "hora": g["horas"].index(max(g["horas"])), "tema": g["cat"]}
             for g in grupos.values() if g["n"] >= minimo and g["texto"]]
    return sorted(fuera, key=lambda g: -g["n"])[:tope]


def _usa(e, *nombres):
    return any(n in nombres for n in _lista(e.get("herramientas")) + _lista(e.get("acciones")))


def sugerencias(eventos, desde, hasta, desfase_min=0, ajustes=None):
    """Sugerencias con su botón. Salen de reglas (no del modelo), así cada botón lleva a una pantalla que existe.
    `ir` lo entiende la app: {"ajuste": id de la página, "titulo"} o {"que": pantalla}."""
    z = _zona(desfase_min)
    ajustes = ajustes or {}
    ev = [e for e in propias(eventos) if desde <= float(e.get("t") or 0) < hasta]
    total, fuera = len(ev), []
    if not total:
        return fuera
    hora = lambda e: dt.datetime.fromtimestamp(e["t"], z).hour   # noqa: E731
    clima = {dt.datetime.fromtimestamp(e["t"], z).date() for e in ev if _usa(e, "clima") and 5 <= hora(e) < 11}
    if len(clima) >= 3:
        fuera.append({"id": "clima", "t": f"Pediste el clima {len(clima)} mañanas",
                      "s": "El Resumen de la mañana ya lo trae: llega solo a la hora que escojas.",
                      "boton": "Abrir Resumen de la mañana", "ir": {"ajuste": "manana", "titulo": "Resumen de la mañana y la noche"}})
    rep = [r for r in repetidas(eventos, desde, hasta, desfase_min, minimo=4) if r["tema"] != "agenda" or "clima" not in _norm(r["texto"])]
    if rep:
        r = rep[0]
        fuera.append({"id": "repetida", "t": f"«{r['texto']}» lo pediste {r['n']} veces",
                      "s": f"Casi siempre cerca de las {r['hora']}:00. Una tarea automática lo hace sola a esa hora.",
                      "boton": "Abrir Tareas automáticas", "ir": {"que": "tareas"}})
    noche = sum(1 for e in ev if hora(e) >= 23 or hora(e) < 5)
    if total >= 20 and noche / total >= 0.2 and not ajustes.get("silencio_activo"):
        fuera.append({"id": "noche", "t": "Una de cada cinco órdenes fue de madrugada" if noche / total < 0.3 else "Buena parte de tus órdenes fue de madrugada",
                      "s": "Con Horas de silencio, los avisos que no urgen esperan a la mañana. Las alarmas siguen sonando.",
                      "boton": "Abrir Horas de silencio", "ir": {"ajuste": "enfoque", "titulo": "Tiempo y enfoque"}})
    por_hora = {}
    for e in ev:
        k = int(e["t"] // 3600)
        por_hora[k] = por_hora.get(k, 0) + 1
    seguidas = sum(1 for n in por_hora.values() if n >= 15)
    if seguidas >= 3 and not ajustes.get("pausa_activa"):
        fuera.append({"id": "pausa", "t": f"{seguidas} veces pasaste de 15 órdenes en una hora",
                      "s": "El Recordatorio de pausa avisa cuando llevas un rato largo. Se quita con un toque.",
                      "boton": "Abrir Recordatorio de pausa", "ir": {"ajuste": "enfoque", "titulo": "Tiempo y enfoque"}})
    codigo = sum(1 for e in ev if categoria(e) == "proyectos" and CANALES[e.get("origen") or ""] in ("Cel", "Pin"))
    if codigo >= 5:
        fuera.append({"id": "proyectos", "t": f"Pediste {codigo} cosas de tus proyectos desde el cel o el Pin",
                      "s": "En Proyectos cada uno guarda su contexto: no hace falta volver a explicarlo.",
                      "boton": "Abrir Proyectos", "ir": {"que": "proyectos"}})
    correo = sum(1 for e in ev if categoria(e) == "correo")
    if correo >= 8 and not any(s["id"] == "clima" for s in fuera):
        fuera.append({"id": "correo", "t": "Revisas el correo seguido con Ónix",
                      "s": "El Resumen de la mañana puede traer lo que quedó sin contestar.",
                      "boton": "Abrir Resumen de la mañana", "ir": {"ajuste": "manana", "titulo": "Resumen de la mañana y la noche"}})
    return fuera[:4]


def pregunta(periodo, ahora, vuelta=0):
    """La pregunta de reflexión: cambia cada semana y cada vez que vuelves a generar."""
    semana = dt.datetime.fromtimestamp(ahora, dt.timezone.utc).isocalendar()
    base = int(hashlib.sha256(f"{periodo}|{semana[0]}|{semana[1]}".encode()).hexdigest(), 16)
    return PREGUNTAS[(base + int(vuelta or 0)) % len(PREGUNTAS)]


# ---------------------------------------------------------------------------------------------- lo que ve el modelo
def para_modelo(eventos, periodo, ahora, desfase_min=0):
    """Lo ÚNICO que sale hacia el modelo: números del periodo y ejemplos recortados de temas que se pueden enseñar.
    Sin respuestas de Ónix, sin correo ni mensajes, sin salud ni dinero (ni su cuenta)."""
    desde, hasta, _, _ = rango(periodo, ahora, desfase_min)
    c, t = cifras(eventos, desde, hasta, desfase_min), temas(eventos, desde, hasta)
    ev = [e for e in propias(eventos) if desde <= float(e.get("t") or 0) < hasta]
    visibles = [e for e in ev if _con_texto(e, categoria(e))]
    palabras = sorted(len(str(e.get("texto") or "").split()) for e in visibles)
    corrige = sum(1 for e in visibles if re.match(r"\s*(no[, ]|mejor |corrige|c[aá]mbialo|otra vez|as[ií] no)", str(e.get("texto") or ""), re.I))
    revisa = sum(1 for e in visibles if re.search(r"\b(revisa|verifica|comprueba|seguro que|de d[oó]nde|fuente|conf[ií]rmame)\b", str(e.get("texto") or ""), re.I))
    return {
        "periodo": PERIODOS[periodo],
        "ordenes": c["total"], "dias_activos": c["dias_activos"], "hora_pico": c["hora_pico"],
        "dia_mas_activo": c["dia_mas_activo"], "racha": c["racha"],
        "canales": {x["n"]: x["pct"] for x in c["canales"]},
        "resueltas_sin_modelo_pct": round(100 * c["sin_claude"] / c["total"]) if c["total"] else 0,
        "temas": {f["nombre"]: f["pct"] for f in t["filas"] if not f.get("sensible")},
        "palabras_por_orden": palabras[len(palabras) // 2] if palabras else 0,
        "ordenes_que_corrigen": corrige, "ordenes_que_piden_revisar": revisa,
        "repetidas": [{"texto": r["texto"], "veces": r["n"], "hora": r["hora"]} for r in repetidas(eventos, desde, hasta, desfase_min)],
        "ejemplos": {_INFO[k][1]: v for k, v in ejemplos(eventos, desde, hasta).items()},
    }


# ---------------------------------------------------------------------------------------------- observaciones
_PRIMERA = re.compile(r"\b(yo|not[eé]|he notado|veo que|me pides|me pediste|me pregunt\w+|me dices|te ayud[eé]|puedo|"
                      r"te recomiendo|te sugiero|creo que|mi |mis )\b", re.I)
_ABSOLUTO = re.compile(r"\b(siempre|nunca|jam[aá]s|garantiz\w+|100 ?%|sin falta)\b", re.I)
CUATRO_D = (("delegacion", "Delegación", "Decidir qué le dejas y qué haces sin ayuda"),
            ("descripcion", "Descripción", "Pedir con claridad"),
            ("discernimiento", "Discernimiento", "Juzgar lo que te contesta"),
            ("diligencia", "Diligencia", "Hacerte responsable de lo que haces con eso"))


def _obs(x):
    """Una observación del modelo, o None si no sirve: corta, sin primera persona, sin absolutos, sin porcentajes."""
    if not isinstance(x, dict):
        return None
    t, ej = (re.sub(r"\s+", " ", str(x.get(k) or "")).strip() for k in ("t", "ejemplo"))
    if not 12 <= len(t) <= 180 or len(ej) > 160:
        return None
    fuera_de_citas = [re.sub(r"«[^»]*»", "", s) for s in (t, ej)]    # lo que va entre «» son palabras tuyas
    if any(p.search(s) for p in (_PRIMERA, _ABSOLUTO) for s in fuera_de_citas) or "%" in t:
        return None
    return {"t": t, "ejemplo": ej}


def de_reglas(datos):
    """Observaciones sin modelo (si no contestó o lo que dijo no pasó el filtro): las mismas cuentas, en frases."""
    se_nota, d = [], datos or {}
    tm = list((d.get("temas") or {}).items())
    ej = d.get("ejemplos") or {}
    uno = lambda nombre: (ej.get(nombre) or [""])[0]   # noqa: E731
    if tm:
        se_nota.append({"t": f"Lo que más le dejas es {tm[0][0].lower()}" + (f", y luego {tm[1][0].lower()}" if len(tm) > 1 else "") + ".",
                        "ejemplo": uno(tm[0][0]) and f"«{uno(tm[0][0])}»"})
    if d.get("hora_pico") is not None:
        se_nota.append({"t": f"Le hablas sobre todo cerca de las {d['hora_pico']}:00, y el día con más órdenes suele ser {d.get('dia_mas_activo')}.",
                        "ejemplo": "1 día con órdenes en el periodo" if d.get("dias_activos") == 1 else f"{d.get('dias_activos')} días con órdenes en el periodo"})
    can = list((d.get("canales") or {}).items())
    if can:
        se_nota.append({"t": f"Casi todo llega por {can[0][0]}." if can[0][1] >= 60 else f"Repartes entre {can[0][0]}" + (f" y {can[1][0]}." if len(can) > 1 else "."),
                        "ejemplo": ", ".join(f"{k} {v}%" for k, v in can[:3])})
    rep = d.get("repetidas") or []
    if rep:
        se_nota.append({"t": "Hay órdenes que repites casi con las mismas palabras.",
                        "ejemplo": f"«{rep[0]['texto']}», {rep[0]['veces']} veces"})
    if d.get("racha", 0) >= 3:
        se_nota.append({"t": f"Tu racha más larga fue de {d['racha']} días seguidos.", "ejemplo": ""})
    n, pal = d.get("ordenes") or 0, d.get("palabras_por_orden") or 0
    cuatro = {
        "delegacion": {"t": (f"Delegas sobre todo {tm[0][0].lower()}." if tm else "Todavía hay pocas órdenes para ver qué delegas."),
                       "ejemplo": (uno(tm[0][0]) and f"«{uno(tm[0][0])}»") if tm else ""},
        "descripcion": {"t": ("Pides en corto: una orden típica tiene " + str(pal) + " palabras. Para lo sencillo alcanza; en lo complicado, dar contexto ahorra vueltas."
                              if pal <= 8 else f"Sueles dar contexto: una orden típica tiene {pal} palabras."),
                        "ejemplo": ""},
        "discernimiento": {"t": (f"En {d.get('ordenes_que_corrigen')} órdenes corregiste lo que salió: señal de que lo revisas."
                                 if d.get("ordenes_que_corrigen") else "Casi no hay órdenes que corrijan una respuesta. Vale la pena leer con calma lo importante."),
                           "ejemplo": ""},
        "diligencia": {"t": (f"En {d.get('ordenes_que_piden_revisar')} órdenes pediste revisar o confirmar antes de usar el resultado."
                             if d.get("ordenes_que_piden_revisar") else "Lo que sale a tu nombre (correos, mensajes, entregas) conviene leerlo antes de mandarlo."),
                       "ejemplo": ""},
    }
    return {"se_nota": se_nota[:5] if n else [], "cuatro_d": cuatro if n else {}}


def observaciones(del_modelo, datos):
    """Lo que dijo el modelo, ya revisado. Lo que no pase el filtro se repone con las reglas. `fuente` dice de dónde
    salió (modelo, reglas o mixto) para la nota de la pantalla."""
    reglas = de_reglas(datos)
    m = del_modelo if isinstance(del_modelo, dict) else {}
    buenas = [o for o in (_obs(x) for x in (m.get("se_nota") or [])[:5]) if o]
    usadas = 0
    if len(buenas) >= 3:
        se_nota, usadas = buenas, usadas + 1
    else:
        se_nota = reglas["se_nota"]
    cuatro, crudo = {}, m.get("cuatro_d") if isinstance(m.get("cuatro_d"), dict) else {}
    for k, _, _ in CUATRO_D:
        o = _obs(crudo.get(k))
        if o:
            usadas += 1
        cuatro[k] = o or reglas["cuatro_d"].get(k)
    if not (datos or {}).get("ordenes"):
        return {"se_nota": [], "cuatro_d": {}, "fuente": "reglas"}
    return {"se_nota": se_nota, "cuatro_d": cuatro, "fuente": "modelo" if usadas == 5 else "mixto" if usadas else "reglas"}


# ---------------------------------------------------------------------------------------------- todo junto
def armar(eventos, periodo, ahora, desfase_min=0, del_modelo=None, ajustes=None, vuelta=0):
    """El reflejo completo, listo para guardar y para que la app lo dibuje."""
    desde, hasta, a_desde, a_hasta = rango(periodo, ahora, desfase_min)
    c = cifras(eventos, desde, hasta, desfase_min)
    antes = cifras(eventos, a_desde, a_hasta, desfase_min)
    datos = para_modelo(eventos, periodo, ahora, desfase_min)
    obs = observaciones(del_modelo, datos)
    return {
        "v": 1, "periodo": periodo, "nombre": PERIODOS[periodo], "generado": ahora, "desde": desde, "hasta": hasta,
        "cifras": c,
        "antes": {"total": antes["total"], "dias_activos": antes["dias_activos"]} if antes["total"] else None,
        "temas": temas(eventos, desde, hasta),
        "se_nota": obs["se_nota"],
        "cuatro_d": [{"id": k, "nombre": n, "que": q, **obs["cuatro_d"][k]} for k, n, q in CUATRO_D if obs["cuatro_d"].get(k)],
        "fuente": obs["fuente"],
        "sugerencias": sugerencias(eventos, desde, hasta, desfase_min, ajustes),
        "pregunta": pregunta(periodo, ahora, vuelta),
    }
