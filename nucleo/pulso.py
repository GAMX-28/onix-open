"""Pulso: tu mañana en 3 a 6 tarjetas que se acaban («Eso es todo por hoy»), como ChatGPT Pulse.

Se arma con lo mismo que el resumen del día (clima, agenda, pendientes, Tu vida, clases, entregas, correo) pero en
tarjetas: cada una con 👍/👎 y «No me muestres esto», que aprenden (lo que no te sirve baja o se esconde) y se guardan
en tu nube para todas tus compus. No gasta Claude: todo sale de tus datos con código, y la «idea del día» también.

- generar(cerebro, cfg): las tarjetas de hoy, en orden de importancia y lo que te gustó primero.
- hoy(...): las de hoy sin las que ya viste (se guardan en ~/.onix/pulso.json; «vistas» se junta en la nube).
- aviso(...): el aviso de la mañana en la app, por secciones y con cada pendiente por su nombre.
- aviso_corto(...): lo mismo para la notificación: los primeros pendientes por su nombre y «y N más».
- texto_voz(...): lo que se dice en voz alta: del correo solo cuántos (nunca de quién ni qué dice).
"""
import html
import hashlib
import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "pulso.json"
CLAVE_PREFS = "pulso:prefs"
MAX_TARJETAS = 6
MAX_PENDIENTES = 12          # en la tarjeta y el aviso; los demás, «Y N más» (y «¿Qué tengo pendiente?» los dice todos)
_candado = threading.RLock()

TIPOS = {
    "agenda": ("Tu agenda", "agenda"), "clima": ("Clima", "clima"), "pendientes": ("Pendientes", "fecha"),
    "fechas": ("Lo que viene", "fecha"), "vencimientos": ("Vencimientos", "documento"),
    "salud": ("Medicinas y citas", "salud"), "proyectos": ("Tus proyectos", "proyecto"),
    "clases": ("De tus clases", "grabacion"), "entregas": ("Entregas", "escuela"),
    "aprender": ("Aprender", "aprender"), "correo": ("Correo", "correo"), "idea": ("Una idea para hoy", "idea"),
}
# importancia base (más alto sale primero); tus 👍/👎 la mueven
_PESO = {"pendientes": 90, "agenda": 85, "salud": 80, "entregas": 75, "vencimientos": 70, "fechas": 65,
         "clima": 60, "clases": 55, "correo": 50, "proyectos": 45, "aprender": 40, "idea": 35}


# ------------------------------------------------------------------ guardar
def _leer():
    try:
        d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _escribir(d):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARCHIVO)


def prefs():
    """{"ocultos": [tipo], "votos": {tipo: n}}: de la nube si contesta (gana lo más nuevo), si no lo de aquí."""
    d = _leer()
    local = d.get("prefs") if isinstance(d.get("prefs"), dict) else {}
    try:
        from nucleo import eventos as EV
        remoto = EV.compartido(CLAVE_PREFS, espera=3)
    except Exception:
        remoto = None
    if isinstance(remoto, dict) and float(remoto.get("t", 0)) > float(local.get("t", 0)):
        local = remoto
        with _candado:
            d = _leer()
            d["prefs"] = local
            _escribir(d)
    return {"ocultos": list(local.get("ocultos") or []), "votos": dict(local.get("votos") or {}),
            "t": local.get("t", 0)}


def _guardar_prefs(p):
    p = {**p, "t": time.time()}
    with _candado:
        d = _leer()
        d["prefs"] = p
        _escribir(d)

    def subir():
        try:
            from nucleo import eventos as EV
            EV.compartido(CLAVE_PREFS, p, espera=5)
        except Exception as e:
            log.debug("Pulso, preferencias a la nube: %s", e)
    threading.Thread(target=subir, daemon=True, name="pulso-prefs").start()
    return p


def votar(tipo, valor):
    """👍 (+1) sube ese tipo de tarjeta; 👎 (-1) la baja y, si queda en negativo, ya no sale (hasta un 👍 o
    «volver a mostrar»)."""
    if tipo not in TIPOS:
        return prefs()
    p = prefs()
    v = int(p["votos"].get(tipo, 0)) + (1 if int(valor) > 0 else -1)
    p["votos"][tipo] = max(-3, min(3, v))
    if v > 0 and tipo in p["ocultos"]:
        p["ocultos"].remove(tipo)
    return _guardar_prefs(p)


def ocultar(tipo, ocultar_=True):
    p = prefs()
    if ocultar_ and tipo in TIPOS and tipo not in p["ocultos"]:
        p["ocultos"].append(tipo)
    if not ocultar_:
        p["ocultos"] = [x for x in p["ocultos"] if x != tipo]
        if int(p["votos"].get(tipo, 0)) < 0:
            p["votos"][tipo] = 0
    return _guardar_prefs(p)


def _escondido(tipo, p):
    return tipo in p["ocultos"] or int(p["votos"].get(tipo, 0)) < 0


# ------------------------------------------------------------------ armar las tarjetas
def _entero(x, tope=300):
    """Un renglón sin cortar palabras: solo si pasa de `tope` (algo raro) se corta en el último espacio."""
    x = " ".join(str(x).split())
    if len(x) <= tope:
        return x
    return x[:tope].rsplit(" ", 1)[0].rstrip(",;:")


def _t(tipo, texto, lineas=None, pedir="", abrir="", titulo=None, max_lineas=6):
    titulo_tipo, icono = TIPOS[tipo]
    titulo = titulo or titulo_tipo
    # el id cambia si cambia lo que dice: al «Ver si hay algo nuevo», lo que cambió vuelve a salir (con id = tipo,
    # una vez vista ya nunca salía aunque trajera otra cosa)
    huella = hashlib.sha1(json.dumps([texto, lineas or []], ensure_ascii=False, default=str).encode()).hexdigest()[:8]
    return {"id": f"{tipo}-{huella}", "tipo": tipo, "titulo": titulo, "icono": icono, "texto": texto,
            "lineas": [_entero(x) for x in (lineas or [])][:max_lineas], "pedir": pedir, "abrir": abrir}


_DIAS_SEM = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _cuando(c, hoy):
    """hoy, mañana, «el lunes 9» (antes «en 4 días»: junto a «para el lunes» se contradecía) o «el 23/11»."""
    n = (c - hoy).days
    return "hoy" if n == 0 else "mañana" if n == 1 else f"el {_DIAS_SEM[c.weekday()]} {c.day}" if n < 7 else f"el {c:%d/%m}"


def _ciudad(cfg):
    """Tu ciudad del clima. Se lee también de config.json: si la cambiaste en Ajustes, el cfg que trae quien llama puede
    ser el de antes (a Valeria le seguía saliendo Querétaro después de poner Sankt Moritz)."""
    from nucleo import clima as CL
    try:
        from nucleo import rutas
        guardado = json.loads(rutas.dato("config.json").read_text(encoding="utf-8")).get("ciudad")
    except Exception:
        guardado = None
    return CL.ciudad_de_cfg({**(cfg or {}), **({"ciudad": guardado} if guardado else {})})


def generar(cerebro=None, cfg=None, ahora=None):
    """Todas las tarjetas posibles de hoy (sin filtrar por tus gustos). Cada fuente va en su try: si una falla, las
    demás salen igual."""
    cfg = cfg if cfg is not None else (getattr(cerebro, "cfg", None) or {})
    ahora = ahora or datetime.now()
    hoy = ahora.date()
    out = []
    try:
        from nucleo import clima as CL
        ciudad = _ciudad(cfg)
        cl = CL.pulso(ciudad, ahora)
        if cl:
            out.append(_t("clima", cl, titulo=f"Clima en {ciudad['nombre']}" if ciudad.get("nombre") else None))
    except Exception as e:
        log.debug("Pulso, clima: %s", e)
    try:
        # lo que queda de hoy en tu calendario, cada evento con su hora (antes una frase «Hoy tienes: 9 am Clase; …»,
        # y si el calendario no contestaba, la tarjeta decía «No pude leer tu calendario»)
        from nucleo import google as G
        if G.calendario_conectado(cfg):
            desde = ahora.astimezone()
            fin = desde.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            evs = [(f"{e['titulo']}, todo el día" if e["todo_el_dia"] else
                    f"{e['titulo']} {'a la' if e['inicio'].hour % 12 == 1 else 'a las'} {G._hora(e['inicio'])}")
                   for e in G.eventos(cfg, desde, fin)]
            if evs:
                out.append(_t("agenda", evs[0], evs[1:MAX_PENDIENTES], pedir="¿Qué tengo en mi agenda hoy?",
                              max_lineas=MAX_PENDIENTES))
    except Exception as e:
        log.debug("Pulso, agenda: %s", e)
    ag = getattr(cerebro, "agenda", None)
    pend = []
    try:
        # cada pendiente por su nombre y su día (antes: «Hoy tienes 2 pendientes», y eran 2 alarmas de la pastilla
        # que en la lista salían como «Alarma a las 9:30 pm»). Entregas y fechas de clase van aquí, en orden
        from nucleo import pendientes as PE
        errores = []
        pend = PE.lista(cfg, ag, 7, ahora, errores=errores)
        if pend:
            lineas = [x["que"] for x in pend[1:MAX_PENDIENTES]]
            if len(pend) > MAX_PENDIENTES:
                lineas.append(f"Y {len(pend) - MAX_PENDIENTES} más")
            out.append(_t("pendientes", pend[0]["que"], lineas, pedir="¿Qué tengo pendiente?", max_lineas=MAX_PENDIENTES))
        elif not errores and (ag is not None or _canvas(cfg)):
            out.append(_t("pendientes", "Nada pendiente esta semana"))
    except Exception as e:
        log.debug("Pulso, pendientes: %s", e)
    alarmas_med = []
    try:
        # la alarma de una medicina («tomarte la pastilla» a la 1:30 y 9:30) va en Medicinas, con sus horas juntas
        if ag:
            from nucleo import recordatorios as R
            horas = {}
            for r in ag.pendientes():
                c = datetime.fromtimestamp(r["cuando"])
                if r.get("tipo") == "alarma" and c.date() == hoy and c >= ahora and R.es_medicina(r.get("texto")):
                    horas.setdefault(" ".join(str(r["texto"]).split()), []).append(c)
            for que, cs in horas.items():
                alarmas_med.append(f"{que[:1].upper() + que[1:]} {_horas(sorted(cs))}")
    except Exception as e:
        log.debug("Pulso, alarmas de medicina: %s", e)
    d = None
    try:
        from nucleo import vida as V
        d = V._leer()
        aten = V.atencion(d, hoy)
        fechas = [x for x in aten if x["sec"] in ("fechas", "viajes") and x["faltan"] is not None and x["faltan"] <= 7]
        if fechas:
            out.append(_t("fechas", fechas[0]["que"] + " " + _cuando(hoy + timedelta(days=fechas[0]["faltan"]), hoy),
                          [f"{x['que']}, {_cuando(hoy + timedelta(days=x['faltan']), hoy)}" for x in fechas[1:5]],
                          abrir="vida:fechas"))
        venc = [x for x in aten if x["sec"] == "vencimientos" and x["faltan"] is not None and x["faltan"] <= 15]
        if venc:
            out.append(_t("vencimientos", venc[0]["que"] + (" " + _cuando(hoy + timedelta(days=venc[0]["faltan"]), hoy)
                                                             if venc[0]["faltan"] >= 0 else ""),
                          [x["que"] for x in venc[1:4]], abrir="vida:vencimientos"))
        sal = V._salud(d, hoy)
        meds = [m for m in sal["meds"] if m.get("horas")]
        lineas = [f"{m['nombre']}{' ' + m['dosis'] if m.get('dosis') else ''}: {', '.join(m['horas'])}"
                  + (f" (ya {len(m['hoy'])})" if m.get("hoy") else "") for m in meds[:4]]
        citas = []
        for c in sal["citas"]:
            try:
                dd = (date.fromisoformat((c.get("fecha") or "")[:10]) - hoy).days
            except ValueError:
                continue
            if 0 <= dd <= 2:
                citas.append(f"Cita: {c['nombre']} {_cuando(hoy + timedelta(days=dd), hoy)}")
        todo = citas + lineas + alarmas_med
        if todo:
            out.append(_t("salud", todo[0], todo[1:], abrir="vida:salud"))
            alarmas_med = []
        prs = sorted(V._vivos(d, "proyectos").values(), key=lambda x: -x.get("t", 0))
        pend_pr = [(p["nombre"], x.get("que", "")) for p in prs for x in (p.get("pendientes") or [])][:4]
        if pend_pr:
            out.append(_t("proyectos", f"{pend_pr[0][0]}: {pend_pr[0][1]}", [f"{n}: {q}" for n, q in pend_pr[1:]],
                          abrir="vida:proyectos"))
        pl = [p for p in V._vivos(d, "planes").values() if any(not x["hecho"] for x in p["pasos"])]
        if pl:
            p = sorted(pl, key=lambda x: -x.get("t", 0))[0]
            sig = next(x["que"] for x in p["pasos"] if not x["hecho"])
            out.append(_t("aprender", f"{p['nombre']}: {sig}", abrir="vida:aprender"))
    except Exception as e:
        log.debug("Pulso, Tu vida: %s", e)
    if alarmas_med:                                   # sin medicinas en Tu vida: la tarjeta sale solo con las alarmas
        out.append(_t("salud", alarmas_med[0], alarmas_med[1:], abrir="vida:salud"))
    # las entregas de Canvas y las fechas que se dijeron en clase ya van en Pendientes, por su nombre y en orden
    try:
        fn = getattr(cerebro, "_correos_para_resumen", None)
        if fn:
            n, nota = fn()
            if n:
                out.append(_t("correo", f"{n} correo{'s' if n != 1 else ''} sin leer", [nota] if nota else [],
                              pedir="Dime solo mis correos importantes sin leer"))
    except Exception as e:
        log.debug("Pulso, correo: %s", e)
    idea = _idea(d, hoy, out, pend)
    if idea:
        out.append(_t("idea", idea))
    return out


def _canvas(cfg):
    try:
        from nucleo import escuela as ES
        return ES.conectado(cfg)
    except Exception:
        return False


def _horas(cs):
    """[13:30, 21:30] -> «a la 1:30 pm y a las 9:30 pm»."""
    from nucleo import recordatorios as R
    partes = [R.humano_cuando(c.timestamp(), c).split(" ", 1)[1] for c in cs]     # «a las 9:30 pm»
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def _idea(d, hoy, ya, pend=()):
    """La sugerencia proactiva, con reglas (sin Claude). La primera que aplique."""
    tipos = {x["tipo"] for x in ya}
    try:
        from nucleo import vida as V
        if d is not None:
            for x in V.atencion(d, hoy):
                if x["sec"] == "fechas" and x["faltan"] is not None and 1 <= x["faltan"] <= 5 and "cumple" in V._n(x["que"]):
                    return f"Faltan {x['faltan']} días para {x['que']}: ¿le compras algo hoy o lo pides ya?"
            hab = [h for h in V._vivos(d, "habitos").values()] if "habitos" in d else []
            if hab:
                h = sorted(hab, key=lambda x: -x.get("t", 0))[0]
                return f"Hoy es buen día para «{h.get('nombre', 'tu hábito')}», aunque sea 10 minutos."
    except Exception:
        pass
    if "aprender" in tipos:
        return "15 minutos de lo que estás aprendiendo antes de abrir redes."
    if any(x.get("de") == "canvas" for x in pend):
        return "Empieza por la entrega más cercana mientras tienes la mente fresca."
    return ""


def ordenar(tarjetas, p=None):
    p = p or prefs()
    vis = [x for x in tarjetas if not _escondido(x["tipo"], p)]
    vis.sort(key=lambda x: -(_PESO.get(x["tipo"], 0) + 12 * int(p["votos"].get(x["tipo"], 0))))
    return vis[:MAX_TARJETAS]


# ------------------------------------------------------------------ el Pulso de hoy
def hoy(cerebro=None, cfg=None, nuevo=False):
    """{"fecha", "tarjetas" (las que faltan por ver), "total", "fin" (ya las viste todas), "hora"}."""
    fecha = date.today().isoformat()
    with _candado:
        d = _leer()
        dia = d.get("hoy") if isinstance(d.get("hoy"), dict) else {}
    cfg_ = cfg if cfg is not None else (getattr(cerebro, "cfg", None) or {})
    try:
        ciudad = _ciudad(cfg_)["nombre"]
    except Exception:
        ciudad = ""
    # las tarjetas se arman una vez al día: si cambiaste de ciudad, se rehacen (el clima seguía en la de antes)
    if nuevo or dia.get("fecha") != fecha or not isinstance(dia.get("tarjetas"), list) or dia.get("ciudad") != ciudad:
        tarjetas = ordenar(generar(cerebro, cfg))
        with _candado:
            d = _leer()
            vistas = (d.get("hoy") or {}).get("vistas", []) if (d.get("hoy") or {}).get("fecha") == fecha else []
            dia = {"fecha": fecha, "tarjetas": tarjetas, "vistas": vistas, "t": time.time(), "ciudad": ciudad}
            d["hoy"] = dia
            _escribir(d)
    p = prefs()
    vistas = set(dia.get("vistas") or []) | set(_vistas_nube(fecha))
    faltan = [x for x in dia["tarjetas"] if x["id"] not in vistas and not _escondido(x["tipo"], p)]
    hora = ((cfg if cfg is not None else getattr(cerebro, "cfg", None) or {}).get("resumen_manana") or {}).get("hora", "07:30")
    return {"fecha": fecha, "tarjetas": faltan, "total": len(dia["tarjetas"]), "fin": bool(dia["tarjetas"]) and not faltan,
            "hora": hora, "ocultos": [{"tipo": t, "titulo": TIPOS[t][0]} for t in TIPOS if _escondido(t, p)]}


def _vistas_nube(fecha):
    try:
        from nucleo import eventos as EV
        v = EV.compartido("pulso:vistas:" + fecha, espera=3)
        return v if isinstance(v, list) else []
    except Exception:
        return []


def visto(tid):
    """Ya la viste (o la pasaste): sale del Pulso de hoy en todas tus compus."""
    fecha = date.today().isoformat()
    with _candado:
        d = _leer()
        dia = d.get("hoy") if isinstance(d.get("hoy"), dict) else {}
        if dia.get("fecha") == fecha:
            dia["vistas"] = sorted(set(dia.get("vistas") or []) | {str(tid)[:40]})
            d["hoy"] = dia
            _escribir(d)
        vistas = dia.get("vistas") or [str(tid)[:40]]

    def subir():
        try:
            from nucleo import eventos as EV
            EV.compartido("pulso:vistas:" + fecha, sorted(set(_vistas_nube(fecha)) | set(vistas)), espera=5)
        except Exception as e:
            log.debug("Pulso, vistas: %s", e)
    threading.Thread(target=subir, daemon=True, name="pulso-visto").start()
    return True


def _renglones(x):
    """Lo que dice una tarjeta, renglón por renglón (el texto y sus líneas)."""
    return [x["texto"]] + list(x.get("lineas") or [])


def aviso(datos):
    """El aviso de la mañana en la app: «Tu Pulso» de título y cada tarjeta como sección con sus renglones, todos
    con su nombre (antes: «• Para hoy: Hoy tienes 2 pendientes» sin decir cuáles, y «Ábrelo en Inicio…» aunque ya
    estuvieras en Inicio). La notificación lleva aviso_corto()."""
    secciones = [x["titulo"] + "\n" + "\n".join("• " + r.rstrip(".") for r in _renglones(x))
                 for x in datos.get("tarjetas") or []]
    if not secciones:
        return ""
    return "<b>Tu Pulso</b>\n" + "\n".join(secciones)


def aviso_corto(datos, tope=300):
    """Para la notificación (cabe en 300 letras): los primeros pendientes por su nombre y «y N más», y de las demás
    tarjetas su primer renglón. Nunca corta un renglón a la mitad: lo que no cabe se cuenta en «y N más»."""
    salida = []
    for x in datos.get("tarjetas") or []:
        if x["tipo"] in ("idea", "aprender"):         # sugerencias: en la app, no en la notificación
            continue
        if x["tipo"] == "pendientes":
            todos = [r for r in _renglones(x) if not r.startswith("Y ")]
            extra = sum(int(r.split()[1]) for r in _renglones(x) if r.startswith("Y ") and r.split()[1].isdigit())
            salida.append(("pend", todos, extra))
        else:
            salida.append(("otra", [x["texto"]], 0))
    def armar(n_pend):
        renglones = []
        for clase, rs, extra in salida:
            if clase == "pend":
                vistos = rs[:n_pend]
                resto = len(rs) - len(vistos) + extra
                if vistos and resto:
                    vistos = vistos[:-1] + [f"{vistos[-1]}, y {resto} más"]
                elif resto:
                    vistos = [f"{resto} pendiente{'s' if resto != 1 else ''}"]
                renglones += ["• " + r.rstrip(".") for r in vistos]
            else:
                renglones += ["• " + rs[0].rstrip(".")]
        return "\n".join(renglones)
    total = max((len(rs) for c, rs, _ in salida if c == "pend"), default=0)
    for n in range(min(3, total), 0 if total else -1, -1):
        texto = armar(n)
        if len(texto) <= tope:
            return texto
    # ni así: se quitan tarjetas del final hasta que quepa
    while salida and len(armar(0)) > tope:
        salida.pop()
    return armar(0)


def texto_voz(datos, nombre=""):
    """Para escucharlo (30-60 s). Del correo solo cuántos; nada de remitentes ni contenido."""
    partes = [f"Buenos días{', ' + nombre if nombre else ''}. Esto es tu Pulso."]
    for x in datos.get("tarjetas") or []:
        if x["tipo"] == "correo":
            partes.append(x["texto"])
        elif x["tipo"] == "pendientes":
            rs = [r for r in _renglones(x) if not r.startswith("Y ")]
            mas = len(rs) - 3 + sum(int(r.split()[1]) for r in _renglones(x) if r.startswith("Y ") and r.split()[1].isdigit())
            partes.append("Pendientes: " + ". ".join(rs[:3]) + (f". Y {mas} más" if mas > 0 else ""))
        else:
            partes.append(x["texto"] + (". " + ". ".join(x["lineas"][:2]) if x.get("lineas") else ""))
    partes.append("Eso es todo por hoy.")
    return " ".join(p.rstrip(".") + "." for p in partes)


def para_claude(cerebro=None, cfg=None):
    d = hoy(cerebro, cfg)
    if not d["tarjetas"] and not d["total"]:
        return "No hay nada en su Pulso de hoy."
    tarjetas = d["tarjetas"] or (_leer().get("hoy") or {}).get("tarjetas") or []
    return "\n".join(f"- {x['titulo']}: {x['texto']}" + ("; " + "; ".join(x["lineas"] if x["tipo"] == "pendientes"
                                                                          else x["lineas"][:3]) if x.get("lineas") else "")
                     for x in tarjetas)


def accion_app(datos, cerebro=None, cfg=None):
    a = str((datos or {}).get("accion") or "")
    tipo = str(datos.get("tipo") or "")[:20]
    if a == "voto":
        votar(tipo, int(datos.get("valor") or 0))
    elif a == "ocultar":
        ocultar(tipo, True)
    elif a == "mostrar":
        ocultar(tipo, False)
    elif a == "visto":
        visto(str(datos.get("id") or ""))
    elif a == "audio":
        d = hoy(cerebro, cfg)
        texto = texto_voz(d, (cfg or getattr(cerebro, "cfg", {}) or {}).get("usuario", ""))
        try:
            import base64
            from nucleo import tts as TTS
            c = cfg if cfg is not None else (getattr(cerebro, "cfg", None) or {})
            mp3 = TTS.mp3(texto, c.get("voz", "es-MX-DaliaNeural"), c.get("velocidad_voz", "+0%"), c)
            return {"ok": True, "audio": base64.b64encode(mp3).decode("ascii"), "texto": texto}
        except Exception as e:
            log.info("Pulso, audio: %s", e)
            return {"ok": False, "error": "No pude hacer el audio ahorita", "texto": texto}
    elif a and a != "actualizar":
        return {"ok": False, "error": "No conozco esa acción"}
    # lo que vuelve a salir (👍 o «volver a mostrar») se arma otra vez: al esconderla ya no se guardó
    volver = a == "mostrar" or (a == "voto" and int(datos.get("valor") or 0) > 0)
    return {"ok": True, **hoy(cerebro, cfg, nuevo=(a == "actualizar" or volver))}


def html_aviso(datos):
    """Por si algo quiere el formato viejo (html) del resumen."""
    return "\n\n".join(f"<b>{html.escape(x['titulo'])}</b>\n{html.escape(x['texto'])}" for x in datos.get("tarjetas") or [])
