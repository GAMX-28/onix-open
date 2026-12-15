"""Llamadas de teléfono de verdad, en tu nombre, con Bland (https://docs.bland.ai).

«Ónix, llama a la pizzería y pide una hawaiana grande para recoger». Ónix arma el encargo, te pregunta «¿Le marco?»
en la plática (como Siri), la voz de Bland marca y platica, y al colgar te llega el resumen a la isla y a
la app. La voz dice desde el principio que es un asistente que llama de tu parte: nadie debe creer que habla
contigo.

Clave: Ajustes o la app (`bland.clave` en config.json, que nunca sube a GitHub). Para llamar a México Bland pide
haber comprado al menos 5 USD de crédito; sin un número propio (`bland.desde`) la llamada sale de un número de EE. UU.

Recados (`bland.recepcion`): si compras un número en Bland, cuando alguien le marca contesta Ónix, toma el recado y
te lo manda a la app, o te llama para dártelo (`bland.recados`: app, llamada o urgente = la app siempre y
llamada solo si es urgente, a `bland.mi_numero`). Lo revisan tu PC y tu Mac cada 45 s, sin abrir puertos; el recado
sale una sola vez (la primera que lo aparta en la nube).
"""
import json
import logging
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("onix")
API = "https://api.bland.ai/v1/calls"


def clave(cfg):
    return str(((cfg or {}).get("bland") or {}).get("clave") or "").strip()


def numero_e164(texto, pais="52"):
    """«442 123 4567», «+52 1 442...», «4421234567» -> +524421234567. None si no parece un número."""
    t = (texto or "").strip()
    mas = t.startswith("+")
    d = re.sub(r"\D", "", t)
    if mas:
        if pais == "52" and d.startswith("521") and len(d) == 13:     # el 1 viejo de los celulares de México
            d = "52" + d[3:]
        return "+" + d if 10 <= len(d) <= 15 else None
    if len(d) == 10:
        return f"+{pais}{d}"
    if d.startswith(pais) and len(d) == 10 + len(pais):
        return "+" + d
    return None


def _pedir(cfg, metodo, url, datos=None):
    req = urllib.request.Request(url, json.dumps(datos).encode() if datos is not None else None, method=metodo,
                                 headers={"authorization": clave(cfg), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def _quien_soy(cfg):
    """(«Ónix», «Alex Rivera»): el nombre de tu asistente y tu nombre con el primer apellido (de tus datos)."""
    cfg = cfg or {}
    p = cfg.get("perfil") or {}
    nombre = (str(p.get("nombre") or "").split() or [str(cfg.get("usuario") or "mi usuario")])[0]
    apellido = (str(p.get("apellidos") or "").split() or [""])[0]
    return str(cfg.get("nombre") or "Ónix"), (nombre + " " + apellido).strip()


def _primera(cfg):
    asis, yo = _quien_soy(cfg)
    return f"Hola, soy {asis}, el asistente de inteligencia artificial personal de {yo}."


COLGAR = ("- Cuando ya lograste lo que necesitabas, o la persona se despide («adiós», «bye», «nos vemos», «gracias, "
          "es todo»), despídete en una frase corta y CUELGA de inmediato. No sigas platicando ni preguntes si necesita "
          "algo más.\n- Frases cortas y naturales, como en una llamada de verdad; nada de listas ni explicaciones largas.\n")

_voz = {"id": None, "t": 0.0}
VOZ_ONIX = "8db4f854-b480-4293-83d3-7f1834af63b0"     # Ricky Morales (Bland V3, voz latina): la de Ónix por defecto


def voz(cfg):
    """La voz de las llamadas: la que pusiste (bland.voz) o la más natural en español de las que recomienda Bland
    («Bland Curated»), escogida una vez al día. None: la de Bland por defecto."""
    b = (cfg or {}).get("bland") or {}
    if b.get("voz"):
        return b["voz"]
    if VOZ_ONIX:
        return VOZ_ONIX
    if _voz["id"] and time.time() - _voz["t"] < 86400:
        return _voz["id"]
    try:
        r = _pedir(cfg, "GET", "https://api.bland.ai/v1/voices")
        lista = r.get("voices") if isinstance(r, dict) else r
        mejor, puntos = None, -1
        for v in lista or []:
            if not isinstance(v, dict):
                continue
            tags = " ".join(str(t) for t in (v.get("tags") or [])).lower()
            texto = (tags + " " + str(v.get("description") or "") + " " + str(v.get("name") or "")).lower()
            p = 0
            p += 4 if "curated" in tags else 0
            p += 2 if "btts_v3" in str(v.get("service") or "").lower() or "v3" in tags else 0
            p += 5 if any(x in texto for x in ("spanish", "español", "espanol", "latin", "mexic")) else 0
            p += 2 if "mexic" in texto else 0
            p += 1 if any(x in texto for x in ("female", "mujer", "woman")) else 0
            if p > puntos:
                mejor, puntos = v, p
        if mejor and puntos >= 5:
            _voz.update(id=mejor.get("id") or mejor.get("name"), t=time.time())
            log.info("Llamadas: uso la voz %s de Bland", mejor.get("name"))
            return _voz["id"]
    except Exception as e:
        log.info("Llamadas, voces de Bland: %s", e)
    _voz.update(id=None, t=time.time())
    return None


def _encargo(cfg, quien, que):
    asis, yo = _quien_soy(cfg)
    a_quien = f"al mismo {yo} (le llamas directo a él, de tú)" if quien == "tu cel" else (quien or "este número")
    return (f"Eres {asis}, el asistente de inteligencia artificial personal de {yo}, y llamas por teléfono en su nombre "
            f"{'' if quien == 'tu cel' else 'a '}{a_quien}. Lo que necesitas lograr: {que}\n\n"
            f"Reglas:\n- Habla en español de México, cálido, relajado y natural, como una persona; nada de tono de "
            f"robot ni de call center.\n"
            f"- Ya te presentaste al empezar; no lo repitas.\n" + COLGAR +
            f"- Solo usa los datos que vienen en lo que necesitas lograr. Si te piden algo que no sabes (tarjeta, "
            f"dirección, un dato personal), di que {yo} lo confirma después y no lo inventes.\n"
            f"- Nunca aceptes pagos, cargos ni cambios de contrato.\n"
            f"- Si es un recado para alguien conocido (familia, amigos), dalo tal cual, con cariño y sin rodeos, y "
            f"pregunta si quiere contestarle algo a {yo}.\n"
            f"- Si contesta un buzón o una grabación («deje su mensaje», «después del tono», «marque uno…»): NO "
            f"contestes al menú ni marques nada; espera el tono, deja UN recado de una o dos frases con lo que "
            f"necesitas y quién llama, y cuelga en ese momento.")


def _resumen_para(cfg, quien):
    """Cómo quiere Bland el resumen: escrito para ti, de tú, como te lo contaría una persona."""
    yo = _quien_soy(cfg)[1].split()[0] if _quien_soy(cfg)[1] else "el usuario"
    base = (f"Escribe en español de México, para {yo} y hablándole de tú, en 1 o 2 frases cortas y naturales, qué "
            f"pasó en la llamada. Nunca digas «el usuario», «la IA», «el asistente» ni «la interacción». ")
    if quien == "tu cel":
        return base + (f"Llamaste al mismo {yo}: cuéntale qué te contestó él, como si se lo recordaras (ej.: «Te "
                       f"pregunté cómo estabas y me dijiste que bien»). Si no contestó, dilo.")
    return base + (f"Llamaste a {quien or 'ese número'}: di qué contestó, si se logró lo que se pedía y lo que se "
                   f"acordó (hora, precio, nombre, número de pedido), si mandó un recado de vuelta y qué le falta "
                   f"hacer a {yo}.")


def llamar(cfg, numero, que, quien="", avisar=None, tarea=None):
    """Hace la llamada y regresa qué pasó al marcar. Al colgar llama a avisar(texto) con el resultado."""
    if not clave(cfg):
        return ("Todavía no tengo la clave de llamadas (Bland). Ponla en la app, en Ajustes › «Llamadas por teléfono», y después lo "
                "intento.")
    tel = numero_e164(numero)
    if not tel:
        return f"«{numero}» no parece un número de teléfono. Pásamelo con lada, 10 dígitos."
    b = (cfg or {}).get("bland") or {}
    datos = {"phone_number": tel, "task": (tarea or _encargo(cfg, quien, que))[:2000], "language": b.get("idioma") or "es",
             "wait_for_greeting": True, "record": False, "max_duration": int(b.get("max_min") or 6),
             "first_sentence": _primera(cfg),
             # Bland detecta buzón por cómo suena el saludo y, por defecto, CUELGA: a un «¿bueno?» de celular de México
             # lo tomaba como buzón. Con «ignore» la voz sigue y ella misma deja el recado si de verdad es buzón.
             "voicemail": {"action": "ignore"},
             "summary_prompt": _resumen_para(cfg, quien)}
    if b.get("espera_ms"):                         # sin esto Bland ajusta solo cuándo contestar (más rápido)
        datos["interruption_threshold"] = int(b["espera_ms"])
    v = voz(cfg)
    if v:
        datos["voice"] = v
    if b.get("desde"):
        datos["from"] = numero_e164(b["desde"]) or b["desde"]
    try:
        r = _pedir(cfg, "POST", API, datos)
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "ignore")[:300]
        log.warning("Llamada: Bland %s %s", e.code, cuerpo)
        if e.code in (401, 403):
            return "La clave de llamadas no funciona. Revísala en Ajustes."
        if "international" in cuerpo.lower() or "credit" in cuerpo.lower():
            return "Para llamar a México Bland pide tener crédito comprado (mínimo 5 USD). Agrégalo en su página."
        return "No pude hacer la llamada. Intenta otra vez en un momento."
    except Exception as e:
        log.warning("Llamada: %s", e)
        return "No pude conectarme para llamar. Revisa tu internet."
    cid = r.get("call_id")
    if not cid:
        log.warning("Llamada: Bland no regresó call_id: %s", str(r)[:200])
        return "No pude hacer la llamada."
    log.info("Llamada %s a %s: %s", cid, quien or tel, que[:80])
    threading.Thread(target=_esperar, args=(cfg, cid, quien or tel, avisar), daemon=True, name="llamada").start()
    return f"Llamando a {quien or tel}. Te aviso cómo salió cuando cuelguen."


def _esperar(cfg, cid, quien, avisar):
    fin = time.time() + 20 * 60
    d = {}
    while time.time() < fin:
        time.sleep(10)
        try:
            d = _pedir(cfg, "GET", f"{API}/{cid}")
        except Exception as e:
            log.debug("Llamada %s: %s", cid, e)
            continue
        if d.get("completed") or str(d.get("queue_status", "")).endswith("error"):
            break
    estado = d.get("status") or "unknown"
    # el resumen y la transcripción completa los arma Bland después de colgar (a veces tarda más de un minuto):
    # antes avisaba con lo que hubiera y salía a medias
    if d.get("completed") and estado == "completed":
        for _ in range(12):
            if d.get("summary") and d.get("answered_by") is not None:
                break
            time.sleep(10)
            try:
                d = _pedir(cfg, "GET", f"{API}/{cid}")
            except Exception:
                pass
    quien_contesto = d.get("answered_by")
    resumen = (d.get("summary") or "").strip()
    minutos = d.get("call_length")
    # lo que dijo la otra persona: Bland a veces marca «voicemail» aunque contestó una persona (si saludas largo
    # o tardas en hablar), así que manda lo que de verdad se oyó en la llamada
    dijo = [re.sub(r"<[^>]*>", "", str(t.get("text") or "")).strip() for t in (d.get("transcripts") or [])
            if isinstance(t, dict) and str(t.get("user") or "").lower() in ("user", "human") and str(t.get("text") or "").strip()]
    # el buzón de Telcel/Movistar/AT&T «habla»: «para dejar su mensaje… marque uno». Eso no es una persona
    buzon = bool(re.search(r"dej(e|ar) su mensaje|despu[eé]s del tono|buz[oó]n|no se encuentra disponible|"
                           r"marque (uno|dos|tres|asterisco)|grabe su mensaje|leave (a|your) message|after the (tone|beep)",
                           " ".join(dijo).lower()))
    hablo = sum(len(x.split()) for x in dijo) >= 3 and not buzon
    log.info("Llamada %s: status=%s answered_by=%s min=%s, la persona dijo %d frase(s)", cid, estado, quien_contesto,
             minutos, len(dijo))
    if estado in ("busy", "no-answer", "failed", "canceled") or (quien_contesto == "no-answer" and not hablo):
        texto = {"busy": f"{quien} estaba ocupado.", "failed": f"No se pudo llamar a {quien}.",
                 "canceled": f"Se canceló la llamada a {quien}."}.get(estado, f"{quien} no contestó.")
    elif buzon or (quien_contesto == "voicemail" and not hablo):
        texto = f"Me mandó al buzón de {quien}; dejé el recado."
    else:
        literal = " ".join(dijo)[-240:]
        texto = f"Llamé a {quien}" + (f" ({minutos:.1f} min)" if isinstance(minutos, (int, float)) else "") + ". "
        if resumen:
            texto += resumen + (f"\n{'Lo que dijiste' if quien == 'tu cel' else 'Lo que dijo'}: «{literal}»" if literal else "")
        else:
            texto += (f"{'Dijiste' if quien == 'tu cel' else 'Dijo'}: «{literal}»" if literal else "Ya colgaron; no me llegó el resumen.")
    if d.get("error_message"):
        log.warning("Llamada %s: %s", cid, d["error_message"])
    log.info("Llamada %s terminó: %s", cid, texto[:160])
    if avisar:
        try:
            avisar(texto)
        except Exception as e:
            log.warning("Llamada, aviso: %s", e)


# ---------------------------------------------------------------- contactos: «llama a mi mamá» sin dictar el número

def _llano(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return " ".join(w for w in t.split() if w not in ("mi", "mis", "a", "al", "la", "el", "los", "las", "de", "del", "con"))


def _contactos():
    try:
        from nucleo import rutas
        d = json.loads(rutas.dato("contactos.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _num_de(v):
    return str(v.get("numero") if isinstance(v, dict) else v or "")


def buscar_contacto(quien):
    """«mi mamá» -> [(«Mamá», «+5255...»)]: los contactos de Ónix que se llaman así (vacío si nadie)."""
    q = _llano(quien)
    if not q:
        return []
    d = _contactos()
    exactos = [(k, _num_de(v)) for k, v in d.items() if _llano(k) == q]
    if exactos:
        return exactos
    return [(k, _num_de(v)) for k, v in d.items() if _llano(k) and (q in _llano(k) or _llano(k) in q)][:4]


def nombre_de(numero):
    """+5255... -> «Mamá» si está en tus contactos."""
    d10 = re.sub(r"\D", "", str(numero or ""))[-10:]
    for k, v in _contactos().items():
        if d10 and re.sub(r"\D", "", _num_de(v))[-10:] == d10:
            return k
    return ""


# ---------------------------------------------------------------- recados: alguien le marca a Ónix

def _b(cfg):
    return (cfg or {}).get("bland") or {}


def numero_onix(cfg):
    """El número que compraste en Bland para que conteste Ónix (el que pones o el primero de tu cuenta)."""
    b = _b(cfg)
    if b.get("numero_onix"):
        return numero_e164(b["numero_onix"]) or str(b["numero_onix"])
    try:
        r = _pedir(cfg, "GET", "https://api.bland.ai/v1/inbound")
        lista = r.get("inbound_numbers") or r.get("numbers") or (r if isinstance(r, list) else [])
        for x in lista:
            n = x.get("phone_number") if isinstance(x, dict) else x
            if n:
                return str(n)
    except Exception as e:
        log.debug("Recados, números de Bland: %s", e)
    return ""


def _recepcionista(cfg):
    yo = (cfg or {}).get("usuario") or "mi usuario"
    return (f"Contestas el teléfono de {yo}. Eres Ónix, su asistente de inteligencia artificial, y {yo} no puede "
            f"contestar ahorita. Tu trabajo es tomar el recado.\n\nReglas:\n"
            f"- Habla en español de México, cálido, natural y breve. Si te hablan en inglés, contesta en inglés.\n"
            f"- Pregunta, sin interrogar: quién habla, para qué llama, si es urgente y a qué número o a qué hora le "
            f"puede regresar la llamada. Si ya lo dijo, no lo vuelvas a preguntar.\n"
            f"- Al final repite el recado en una frase y di que se lo pasas a {yo} enseguida.\n"
            f"- Nunca des datos de {yo}: dónde está, dirección, horarios, otros teléfonos ni datos de pago. No "
            f"prometas nada en su nombre ni aceptes pagos o compromisos.\n"
            f"- Si es una venta, encuesta o spam, despídete amable y cuelga.\n"
            f"- Si es una emergencia, di que llamen al 911 y que avisas a {yo} de inmediato.")


RESUMEN_RECADO = ("Primera línea: solo URGENTE o NORMAL. Después, en español y en 2 o 3 frases: quién llamó (nombre y "
                  "de dónde o de qué empresa), qué quiere, a qué número y a qué hora regresarle la llamada. Si fue "
                  "venta o spam, dilo en una frase.")


def configurar_recepcion(cfg, num):
    """Le pone a tu número de Bland la recepcionista de Ónix (cuando cambia tu nombre o la voz)."""
    yo = (cfg or {}).get("usuario") or "mi usuario"
    b = _b(cfg)
    asis, completo = _quien_soy(cfg)
    datos = {"prompt": _recepcionista(cfg) + "\n" + COLGAR,
             "first_sentence": f"Hola, contesta {asis}, el asistente de inteligencia artificial personal de {completo}. "
                               f"¿Quién le llama?",
             "language": b.get("idioma") or "es", "record": False, "max_duration": 5,
             "summary_prompt": RESUMEN_RECADO}
    v = voz(cfg)
    if v:
        datos["voice"] = v
    _pedir(cfg, "POST", "https://api.bland.ai/v1/inbound/" + urllib.parse.quote(num.lstrip("+")), datos)
    log.info("Recados: la recepcionista quedó lista en %s", num[:-4] + "····")


NUMERO_ONIX = ""      # el que encontró Recepcion (para que la app lo enseñe)


class Recepcion(threading.Thread):
    """Cada 45 s busca llamadas nuevas al número de Ónix y te pasa el recado (la app, llamada o las dos)."""
    CADA = 45

    def __init__(self, cfg, mandar_cel, en_isla=None, apartar=None):
        super().__init__(daemon=True, name="recados")
        self.cfg, self.mandar_cel, self.en_isla = cfg, mandar_cel, en_isla
        self.apartar = apartar or (lambda clave: True)     # PC y Mac revisan: el recado sale de la que lo aparta
        self.listo_para = ""          # firma de lo que ya se le configuró a Bland
        self.num = ""
        self._buscar_desde = 0

    def _visto_ruta(self):
        from nucleo import rutas
        return rutas.dato("llamadas_recibidas.json")

    def _vistos(self):
        try:
            return set(json.loads(self._visto_ruta().read_text(encoding="utf-8")))
        except Exception:
            return None

    def _guardar(self, vistos):
        try:
            self._visto_ruta().write_text(json.dumps(sorted(vistos)[-500:]), encoding="utf-8")
        except Exception as e:
            log.debug("Recados, guardar: %s", e)

    def run(self):
        time.sleep(20)
        while True:
            try:
                self.revisar()
            except Exception as e:
                log.warning("Recados: %s", e)
                time.sleep(120)
            time.sleep(self.CADA)

    def revisar(self):
        global NUMERO_ONIX
        b = _b(self.cfg)
        if not clave(self.cfg):
            return
        if not self.num or b.get("numero_onix") and numero_e164(b["numero_onix"]) != self.num:
            if time.time() < self._buscar_desde:
                return
            self.num = NUMERO_ONIX = numero_onix(self.cfg)
            if not self.num:                    # todavía no compras número: vuelvo a ver en 10 min
                self._buscar_desde = time.time() + 600
                return
        if not b.get("recepcion"):
            return
        firma = json.dumps([self.cfg.get("usuario"), b.get("voz"), b.get("idioma"), self.num])
        if firma != self.listo_para:
            configurar_recepcion(self.cfg, self.num)
            self.listo_para = firma
        desde = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 2 * 86400))
        url = "https://api.bland.ai/v1/calls?" + urllib.parse.urlencode(
            {"to_number": self.num, "inbound": "true", "start_date": desde, "completed": "true", "limit": 30})
        r = _pedir(self.cfg, "GET", url)
        llamadas = [x for x in (r.get("calls") or []) if x.get("call_id")]
        vistos = self._vistos()
        if vistos is None:                     # la primera vez: lo de antes no se avisa
            self._guardar({x["call_id"] for x in llamadas})
            return
        nuevas = [x for x in llamadas if x["call_id"] not in vistos]
        for x in sorted(nuevas, key=lambda x: str(x.get("created_at"))):
            vistos.add(x["call_id"])
            self._guardar(vistos)
            if not self.apartar("recado:" + x["call_id"]):
                continue
            try:
                self.avisar(x["call_id"])
            except Exception as e:
                log.warning("Recados, avisar: %s", e)

    def avisar(self, cid):
        d = _pedir(self.cfg, "GET", f"{API}/{cid}")
        de = str(d.get("from") or "")
        quien = nombre_de(de) or (de if de else "Un número privado")
        lineas = [l.strip() for l in str(d.get("summary") or "").strip().splitlines() if l.strip()]
        urgente = bool(lineas) and lineas[0].upper().startswith("URGENTE")
        if lineas and lineas[0].upper().strip(" .*:") in ("URGENTE", "NORMAL"):
            lineas = lineas[1:]
        recado = " ".join(lineas) or "Colgó sin dejar recado."
        texto = ("🚨 Urgente. " if urgente else "") + f"📞 Te llamó {quien}: {recado}"
        log.info("Recados: llamada %s, urgente=%s", cid, urgente)
        modo = _b(self.cfg).get("recados") or "app"
        if modo not in ("app", "llamada", "urgente"):   # un modo viejo guardado (antes había otro canal): a la app
            modo = "app"
        if self.en_isla:
            try:
                self.en_isla(texto)
            except Exception:
                pass
        if modo in ("app", "urgente") or not _b(self.cfg).get("mi_numero"):
            self.mandar_cel(texto)
        if modo == "llamada" or (modo == "urgente" and urgente):
            self.llamarte(quien, recado, urgente, texto, ya_por_app=modo != "llamada")

    def llamarte(self, quien, recado, urgente, texto, ya_por_app):
        yo = self.cfg.get("usuario") or "tu usuario"
        tarea = (f"Eres {_quien_soy(self.cfg)[0]}, el asistente de {yo}, y le llamas a él para pasarle un recado de una llamada que "
                 f"contestaste. {'Es urgente. ' if urgente else ''}Llamó {quien}. El recado: {recado}\n\n"
                 f"Reglas: habla en español de México, de tú, breve. Saluda, di el recado claro y pregunta si quiere "
                 f"que hagas algo más; si dice que no, despídete y cuelga. Si entra el buzón, deja el recado corto.\n" + COLGAR)
        # si no le contestas (o falla), el recado te llega a la app para que no se pierda
        de_respaldo = None if ya_por_app else (lambda t: None if t.startswith("Llamé a") else self.mandar_cel(texto))
        r = llamar(self.cfg, _b(self.cfg).get("mi_numero"), recado, quien=yo, tarea=tarea, avisar=de_respaldo)
        if not r.startswith("Llamando") and not ya_por_app:
            self.mandar_cel(texto)
        log.info("Recados, te llamé: %s", r[:80])


if __name__ == "__main__":
    assert numero_e164("442 123 4567") == "+524421234567"
    assert numero_e164("+52 1 442 123 4567") == "+524421234567"
    assert numero_e164("+1 415 555 0100") == "+14155550100"
    assert numero_e164("12345") is None
    assert _llano("a mi Mamá") == "mama" and _llano("Doctora López") == "doctora lopez"
    print("ok")
