"""Recordatorios, timers y alarmas.

- Entiende cómo lo dices, sin Claude: "recuérdame sacar la ropa en 20 minutos", "pon un timer de diez",
  "recuérdame mañana a las 9 llamar al doctor", "despiértame a las 7", "¿qué recordatorios tengo?",
  "cancela el timer".
- Se guardan en ~/.onix/recordatorios.json: si reinicias Ónix o la PC, siguen ahí. Si la PC estaba apagada
  cuando tocaba (hasta 12 h antes), te avisa en cuanto vuelve.
"""
import json
import os
import logging
import re
import secrets
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "recordatorios.json"
FUERA = Path.home() / ".onix" / "recordatorios_fuera.json"     # los que ya sonaron o cancelaste (id -> cuándo)
CLAVE_NUBE = "agenda:v1"       # la agenda compartida en tu nube: la ven igual tu PC, tu Mac, la nube y la app
FUERA_DIAS = 3

# ---------------------------------------------------------------- números dichos
_NUMEROS = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
    "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
    "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21,
    "veintiuno": 21, "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
    "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29, "treinta": 30, "cuarenta": 40,
    "cincuenta": 50, "sesenta": 60, "noventa": 90, "cien": 100,
}
_PAL = "|".join(sorted(_NUMEROS, key=len, reverse=True))
NUM = rf"(?:\d+(?:[.,]\d+)?|(?:treinta|cuarenta|cincuenta)\s+y\s+(?:{_PAL})|(?:{_PAL}))"


def numero(texto):
    t = texto.strip().replace(",", ".")
    if re.fullmatch(r"\d+(?:\.\d+)?", t):
        return float(t) if "." in t else int(t)
    partes = [p for p in re.split(r"\s+y\s+|\s+", t) if p]
    total = 0
    for p in partes:
        if p not in _NUMEROS:
            return None
        total += _NUMEROS[p]
    return total


def _norm(texto):
    """Minúsculas, sin acentos y signos -> espacio, MISMO largo que el original (para recortar de ahí el texto)."""
    salida = []
    for ch in texto.lower():
        base = unicodedata.normalize("NFD", ch)
        base = "".join(c for c in base if unicodedata.category(c) != "Mn") or ch
        base = base[0] if base else " "
        salida.append(base if (base.isalnum() or base in " :") else " ")
    return "".join(salida)


# ---------------------------------------------------------------- duraciones: "20 minutos", "hora y media"
_PIEZA = (rf"(?:(?P<h>{NUM})\s*(?:horas?|hrs?|h)\b(?P<hm>\s+y\s+media)?"
          rf"|(?P<mh>media\s+hora)|(?P<cuarto>(?:un\s+)?cuarto\s+de\s+hora)|(?P<hym>(?:una\s+)?hora\s+y\s+media)"
          rf"|(?P<m>{NUM})\s*(?:minutos?|mins?|m)\b|(?P<mm>medio\s+minuto)|(?P<s>{NUM})\s*(?:segundos?|segs?|s)\b)")
_PIEZA_SIN = re.sub(r"\(\?P<\w+>", "(?:", _PIEZA)      # sin nombres: se puede repetir dentro de DURACION
DURACION = rf"(?:{_PIEZA_SIN})(?:\s*(?:y|,)\s*(?:{_PIEZA_SIN}))*"


def segundos_de(texto):
    total = 0.0
    for m in re.finditer(_PIEZA, texto):
        if m.group("h"):
            total += float(numero(m.group("h")) or 0) * 3600 + (1800 if m.group("hm") else 0)
        elif m.group("mh"):
            total += 1800
        elif m.group("cuarto"):
            total += 900
        elif m.group("hym"):
            total += 5400
        elif m.group("m"):
            total += float(numero(m.group("m")) or 0) * 60
        elif m.group("mm"):
            total += 30
        elif m.group("s"):
            total += float(numero(m.group("s")) or 0)
    return total


def humano_duracion(seg):
    seg = int(round(seg))
    h, resto = divmod(seg, 3600)
    m, s = divmod(resto, 60)
    partes = []
    if h:
        partes.append(f"{h} hora{'s' if h > 1 else ''}")
    if m:
        partes.append(f"{m} minuto{'s' if m > 1 else ''}")
    if s and not h:
        partes.append(f"{s} segundo{'s' if s > 1 else ''}")
    return " y ".join(partes) or "0 segundos"


# ---------------------------------------------------------------- horas: "a las 7 y media de la tarde"
_AP = (r"a\s*m\b|p\s*m\b|de\s+la\s+manana|en\s+la\s+manana|por\s+la\s+manana|de\s+la\s+madrugada|de\s+la\s+tarde|"
       r"en\s+la\s+tarde|por\s+la\s+tarde|de\s+la\s+noche|en\s+la\s+noche|por\s+la\s+noche|del\s+mediodia")
HORA = (rf"(?:(?:a|para)\s+las?\s+|las\s+)(?P<hh>{NUM})(?:\s*:\s*(?P<mi>\d{{2}}))?"
        rf"(?:\s+y\s+(?P<y>media|cuarto|{NUM}))?(?:\s+menos\s+(?P<menos>cuarto|{NUM}))?(?:\s*(?P<ap>{_AP}))?"
        rf"|(?P<mediodia>a(?:l)?\s+medio\s*dia)|(?P<medianoche>a\s+media\s*noche)")
_DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIA = (r"(?P<pasado>pasado\s+manana)|(?<!la\s)(?<!la\s\s)\b(?P<manana>manana)\b|\b(?P<hoy>hoy)\b"
       r"|(?:el\s+|este\s+|el\s+proximo\s+|este\s+proximo\s+)?\b(?P<dia>lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b")


def _cuando(m_hora, m_dia, ahora, alarma=False):
    """datetime de la hora dicha (y el día, si lo dijiste). Sin "tarde/am/pm": la próxima vez que toque."""
    if m_hora.group("mediodia"):
        h, mi, ap = 12, 0, "pm"
    elif m_hora.group("medianoche"):
        h, mi, ap = 0, 0, "am"
    else:
        h = int(numero(m_hora.group("hh")) or 0)
        mi = int(m_hora.group("mi") or 0)
        y, menos = m_hora.group("y"), m_hora.group("menos")
        if y:
            mi = 30 if y == "media" else 15 if y == "cuarto" else int(numero(y) or 0)
        if menos:
            h, mi = h - 1, 60 - (15 if menos == "cuarto" else int(numero(menos) or 0))
        a = (m_hora.group("ap") or "").replace(" ", "")
        ap = ("am" if a in ("am",) or "manana" in a or "madrugada" in a else
              "pm" if a in ("pm",) or "tarde" in a or "noche" in a or "mediodia" in a else "")
    if h > 23 or mi > 59 or h < 0:
        return None
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    hoy = ahora.replace(second=0, microsecond=0)
    if m_dia:
        if m_dia.group("pasado"):
            base = hoy + timedelta(days=2)
        elif m_dia.group("manana"):
            base = hoy + timedelta(days=1)
        elif m_dia.group("hoy"):
            base = hoy
        else:
            faltan = (_DIAS.index(m_dia.group("dia")) - hoy.weekday()) % 7
            base = hoy + timedelta(days=faltan)
        if not ap and not alarma and (1 <= h <= 6 or (m_dia.group("hoy") and h < 12
                                                       and base.replace(hour=h, minute=mi) <= ahora)):
            h += 12                     # "mañana a las 3" es en la tarde; de madrugada nadie lo dice sin aclarar
        cuando = base.replace(hour=h, minute=mi)
        if m_dia.group("dia") and cuando <= ahora:
            cuando += timedelta(days=7)
        return cuando
    opciones = [hoy.replace(hour=h, minute=mi)]
    if not ap and 1 <= h < 12 and not alarma:
        opciones.append(hoy.replace(hour=h + 12, minute=mi))       # "a las 7" a las 4 de la tarde = 7 pm
    for c in opciones:
        if c > ahora:
            return c
    # ya pasaron las dos de hoy: mañana. "a la una" sin aclarar es 1 pm, no 1 am (salvo en una alarma)
    return opciones[-1 if (len(opciones) > 1 and h <= 6) else 0] + timedelta(days=1)


def momento_dicho(de):
    """«ocho», «las 8 y media de la noche», «hoy», «mañana a las 7», «el lunes» -> (hora, minuto, ap, m_dia) o None si
    no dice ni hora ni día. minuto es None si no lo dijiste («la de las ocho» es la de las 8, sea 8:00 u 8:15)."""
    t = re.sub(r"\s+", " ", _norm(de or "")).strip()
    if not t:
        return None
    m_dia = re.search(DIA, t)
    m_h = re.search(HORA, t) or re.search(HORA, "las " + t)
    h = mi = None
    ap = ""
    if m_h:
        if m_h.group("mediodia"):
            h, mi, ap = 12, 0, "pm"
        elif m_h.group("medianoche"):
            h, mi, ap = 0, 0, "am"
        else:
            h = int(numero(m_h.group("hh")) or 0)
            if m_h.group("mi"):
                mi = int(m_h.group("mi"))
            y, menos = m_h.group("y"), m_h.group("menos")
            if y:
                mi = 30 if y == "media" else 15 if y == "cuarto" else int(numero(y) or 0)
            if menos:
                h, mi = h - 1, 60 - (15 if menos == "cuarto" else int(numero(menos) or 0))
            a = (m_h.group("ap") or "").replace(" ", "")
            ap = ("am" if a == "am" or "manana" in a or "madrugada" in a else
                  "pm" if a == "pm" or "tarde" in a or "noche" in a or "mediodia" in a else "")
        if h is None or h > 23 or h < 0 or (mi is not None and not 0 <= mi <= 59):
            h, mi = None, None
    if h is None and not m_dia:
        return None
    return h, mi, ap, m_dia


# lo que no cuenta como «algo más» al cancelar: artículos y el tipo (la alarma, el recordatorio)
_NO_CUENTA = {"el", "la", "los", "las", "lo", "de", "del", "a", "al", "y", "en", "para", "por", "que", "mi", "mis", "un",
              "una", "uno", "este", "esta", "ese", "esa", "proximo", "recordatorio", "recordatorios", "alarma",
              "alarmas", "timer", "timers", "temporizador", "temporizadores", "aviso", "avisos"}


def palabras_aparte(de):
    """Lo que dijiste además de la hora y el día: «junta» en «la junta del lunes», «pastilla» en «pastilla de las 8».
    Lista vacía si solo dijiste la hora o el día («ocho», «hoy», «mañana a las 7»)."""
    t = re.sub(r"\s+", " ", _norm(de or "")).strip()
    quitar = []
    m = re.search(DIA, t)
    if m:                                            # solo «lunes» (el «el » de DIA también agarra el de «del»)
        quitar.append(m.span("dia") if m.group("dia") else m.span())
    m = re.search(HORA, t)
    if m:
        quitar.append(m.span())
    else:
        m = re.search(HORA, "las " + t)              # «ocho» a secas (como en momento_dicho)
        if m:
            quitar.append((max(0, m.start() - 4), max(0, m.end() - 4)))
    for a, b in sorted(quitar, reverse=True):
        t = t[:a] + " " + t[b:]
    return [w for w in t.split() if w not in _NO_CUENTA]


def _dice_todo(texto, palabras):
    """¿El texto del recordatorio trae todas esas palabras? («pastillas» también encuentra «pastilla»)."""
    t = _norm(texto or "")
    return all((w[:-1] if len(w) > 3 and w.endswith("s") else w) in t for w in palabras)


def coincide_momento(r, momento, ahora=None):
    """¿El recordatorio r cae en la hora/día que dijiste? («quita la alarma de las ocho», «cancela la de hoy»)."""
    if not momento:
        return False
    h, mi, ap, m_dia = momento
    ahora = ahora or datetime.now()
    c = datetime.fromtimestamp(r["cuando"])
    if h is not None:
        if ap == "pm":
            horas = {h + 12 if h < 12 else h}
        elif ap == "am":
            horas = {0 if h == 12 else h}
        else:
            horas = {h, h + 12} if h < 12 else {h}
        if c.hour not in horas or (mi is not None and c.minute != mi):
            return False
    if m_dia:
        hoy = ahora.date()
        if m_dia.group("pasado"):
            dia = hoy + timedelta(days=2)
        elif m_dia.group("manana"):
            dia = hoy + timedelta(days=1)
        elif m_dia.group("hoy"):
            dia = hoy
        else:
            dia = None
            if c.weekday() != _DIAS.index(m_dia.group("dia")):
                return False
        if dia and c.date() != dia:
            return False
    return True


def humano_cuando(epoch, ahora=None):
    ahora = ahora or datetime.now()
    c = datetime.fromtimestamp(epoch)
    hora = c.strftime("%I:%M").lstrip("0") + (" am" if c.hour < 12 else " pm")
    a_las = "a la" if c.strftime("%I") == "01" else "a las"
    if c.date() == ahora.date():
        return f"hoy {a_las} {hora}"
    if c.date() == (ahora + timedelta(days=1)).date():
        return f"mañana {a_las} {hora}"
    nombres = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    return f"el {nombres[c.weekday()]} {c.day} {a_las} {hora}"


# ---------------------------------------------------------------- entender la orden
_DISPARO = r"^(?:oye\s+)?(?:recuerdame|recordame|acuerdame|avisame|apuntame|no\s+me\s+dejes\s+olvidar|ponme\s+un\s+recordatorio(?:\s+de|\s+para)?|pon\s+un\s+recordatorio(?:\s+de|\s+para)?|crea\s+un\s+recordatorio(?:\s+de|\s+para)?)\b"
# "pon" a veces se oye "con", "o", "pongo": también cuentan
_PON = r"(?:pon(?:me|le|go|ga)?|con|o|ponte)"
_TIMER = (rf"^(?:(?:{_PON}|inicia|activa|arranca|empieza|corre)\s+)?(?:un\s+|el\s+|una\s+)?"
          rf"(?:timer|temporizador|cronometro|cuenta\s+regresiva)\s+(?:de|por|para|en|a)?\s*(?P<dur>{DURACION})\s*$")
_ALARMA = (rf"^(?:despiertame|levantame|{_PON}\s+(?:una\s+)?alarma|programa\s+(?:una\s+)?alarma|alarma|"
           rf"{_PON}\s+(?:un\s+|el\s+)?despertador|programa\s+(?:un\s+|el\s+)?despertador|despertador)\b")
_LISTAR = (r"^(?:que|cuales)\s+(?:recordatorios|alarmas|timers|temporizadores|pendientes)\s+(?:tengo|hay)\b|"
           r"^(?:mis\s+recordatorios|mis\s+alarmas|lista\s+de\s+recordatorios)$|"
           r"^cuanto\s+(?:le\s+)?falta(?:\s+al?\s+(?:timer|temporizador|alarma))?$")
_CANCELAR = (r"^(?:cancela|quita|borra|elimina|apaga|deten|para)\s+(?:el\s+|la\s+|los\s+|las\s+|mi\s+|mis\s+|todos\s+los\s+)?"
             r"(?P<que>timer|timers|temporizador|temporizadores|alarma|alarmas|recordatorio|recordatorios)"
             r"(?:\s+(?:de|para|del)\s+(?P<de>.+))?$")


def _limpiar_texto(original, quitar):
    """El texto del recordatorio: tu frase sin las palabras de la orden ni la hora."""
    marcas = [False] * len(original)
    for a, b in quitar:
        for i in range(a, b):
            marcas[i] = True
    texto = "".join(ch if not m else " " for ch, m in zip(original, marcas))
    texto = re.sub(r"\s+", " ", texto).strip(" ,.;:!?¡¿")
    texto = re.sub(r"^(?:que\s+|de\s+que\s+|de\s+|para\s+|a\s+)", "", texto, flags=re.I).strip()
    texto = re.sub(r"\s+(?:que|de|para|y)$", "", texto, flags=re.I).strip()
    # "pon una alarma para mañana a las 6": de la frase solo sobra "para", eso no es un nombre
    if all(p in _RELLENO for p in re.findall(r"\w+", texto.lower())):
        return ""
    return texto


_RELLENO = {"que", "de", "para", "a", "al", "el", "la", "los", "las", "en", "y", "por", "me", "mi", "una", "un",
            "porfa", "porfavor", "favor", "plis", "oye", "onix", "ónix"}


# «asegura que me despierte sí o sí», «a fuerza», «no me dejes dormir»: no es el nombre de la alarma, es que insista
_INSISTE = (r"\bsi\s+o\s+si\b|\ba\s+fuerzas?\b|\bsin\s+falta\b|\ba\s+como\s+de\s+lugar\b|\binsistente\b|"
            r"\basegura(?:te|me)?\s+(?:de\s+)?que(?:\s+(?:de\s+verdad\s+|si\s+)?(?:me\s+)?(?:despierte|levante|pare|suene)s?)?\b|\bque\s+(?:de\s+verdad\s+|si\s+)?me\s+(?:despierte|levante|pare)s?\b|"
            r"\bno\s+me\s+dejes\s+(?:dormir|quedarme|seguir)|\bhasta\s+que\s+me\s+(?:despierte|levante|pare)\b|"
            r"\bque\s+no\s+(?:pare|deje)\s+de\s+sonar\b|\bque\s+suene\s+(?:bien\s+)?(?:fuerte|duro|mucho)\b")
# con lo que empieza un comentario para Ónix (no un nombre): «yo creo que me voy a dormir tarde», «porque mañana…»
_COMENTARIO = (r"^(?:y\s+)?(?:yo\s+)?(?:creo|pienso|siento|supongo)\b|^(?:porque|es\s+que|ya\s+que|pues|osea|o\s+sea)\b|"
               r"^(?:me|te|se)\s+\w+|^(?:voy\s+a|tengo\s+que|necesito|quiero|ando|estoy)\b|^(?:por\s*fa(?:vor)?|porfa|plis|gracias)\b")


def _nombre_de_alarma(extra):
    """De lo que sobra de la frase de una alarma (ya sin la hora ni el «sí o sí»), su nombre. «pon una alarma a las
    7 para el gym» se llama «el gym»; «…a las 7, asegura que me despierte sí o sí, yo creo me voy a dormir tarde»
    no se llama así: eso es pedirle que insista y platicarle. Antes toda la frase quedaba de nombre de la alarma."""
    nombre = ""
    for parte in re.split(r"[,.;:!?¡¿\n]+", extra):       # el nombre, si lo hay, es lo primero que dijiste
        parte = re.sub(r"^(?:que\s+diga|que\s+se\s+llame|llamada|de\s+nombre|para|de)\s+", "", parte.strip(), flags=re.I)
        n = _norm(parte).strip()
        if not n:
            continue
        if not re.search(_COMENTARIO, n) and len(parte) <= 40 and len(parte.split()) <= 6:
            nombre = parte
        break
    return nombre


# "en mi teléfono", "a mi cel": que te suene en el celular
_AL_CEL = r"\b(?:en|a|al|para|por)\s+(?:mi\s+)?(?:telefono|cel|celular|movil)\b"


def entender(texto, ahora=None):
    """{"accion": "crear", "tipo", "cuando", "texto"[, "destino": "cel"]} · {"accion": "listar"} ·
    {"accion": "cancelar", "que", "de"} o None si no es de recordatorios. Si suena a recordatorio pero no entendí
    cuándo: {"accion": "no_entendi"}."""
    original = texto.strip()
    t = _norm(original)
    destino = None
    m = re.search(_AL_CEL, t)
    if m:                                      # se quita de la frase (mismo largo: los índices siguen sirviendo)
        destino = "cel"
        original = original[:m.start()] + " " * (m.end() - m.start()) + original[m.end():]
    r = _entender(original, ahora or datetime.now())
    if r and destino and r.get("accion") in ("crear", "no_entendi"):
        r["destino"] = destino
    return r


def _entender(original, ahora):
    t = _norm(original)
    tt = re.sub(r"\s+", " ", t).strip()
    if re.search(_LISTAR, tt):
        return {"accion": "listar"}
    m = re.match(_CANCELAR, tt)
    if m:
        de = re.sub(r"^(?:el|la|los|las|mi|mis)\s+", "", (m.group("de") or "").strip())
        return {"accion": "cancelar", "que": m.group("que"), "de": de}
    m = re.match(_TIMER, t.strip())
    dur_txt = m.group("dur") if m else None
    if not m:                                   # "pon un timer de diez": sin unidad son minutos
        m = re.match(rf"^(?:(?:{_PON}|inicia|activa)\s+)?(?:un\s+|el\s+)?(?:timer|temporizador)\s+(?:de\s+)?"
                     rf"(?P<dur>{NUM})\s*$", t.strip())
        dur_txt = f"{m.group('dur')} minutos" if m else None
    if dur_txt:
        seg = segundos_de(dur_txt)
        if seg <= 0:
            return None
        return {"accion": "crear", "tipo": "timer", "cuando": time.time() + seg,
                "texto": f"Timer de {humano_duracion(seg)}", "duracion": seg}
    if re.match(_ALARMA, t.strip()):
        mh = re.search(HORA, t)
        if not mh:                              # "pon una alarma de 5 minutos" / "alarma en media hora"
            mr = re.search(rf"\b(?:de|en|dentro\s+de|por|para\s+dentro\s+de)\s+(?P<dur>{DURACION})", t)
            seg = segundos_de(mr.group("dur")) if mr else 0
            if seg > 0:
                insiste = [x.span() for x in re.finditer(_INSISTE, t)]
                extra = _nombre_de_alarma(_limpiar_texto(original, [re.match(_ALARMA, t.strip()).span(), mr.span()] + insiste))
                return {"accion": "crear", "tipo": "alarma", "cuando": time.time() + seg, "texto": extra or "Alarma",
                        "duracion": seg, **({"fuerte": True} if insiste else {})}
            return {"accion": "no_entendi", "tipo": "alarma"}
        md = re.search(DIA, t[:mh.start()] + " " * (mh.end() - mh.start()) + t[mh.end():])
        c = _cuando(mh, md, ahora, alarma=True)
        if not c:
            return {"accion": "no_entendi", "tipo": "alarma"}
        quitar = [re.match(_ALARMA, t.strip()).span(), mh.span()] + ([md.span()] if md else [])
        insiste = [x.span() for x in re.finditer(_INSISTE, t)]
        extra = _nombre_de_alarma(_limpiar_texto(original, quitar + insiste))
        return {"accion": "crear", "tipo": "alarma", "cuando": c.timestamp(),
                "texto": extra or f"Alarma de las {c.strftime('%I:%M').lstrip('0')} {'am' if c.hour < 12 else 'pm'}",
                **({"fuerte": True} if insiste else {})}
    md0 = re.match(_DISPARO, t.strip())
    if not md0:
        return None
    inicio = len(t) - len(t.lstrip())
    disparo = (md0.start() + inicio, md0.end() + inicio)
    # "en 20 minutos" / "dentro de una hora"
    mr = re.search(rf"\b(?:en|dentro\s+de)\s+(?P<dur>{DURACION})", t)
    if mr:
        seg = segundos_de(mr.group("dur"))
        if seg > 0:
            cuerpo = _limpiar_texto(original, [disparo, mr.span()])
            return {"accion": "crear", "tipo": "recordatorio", "cuando": time.time() + seg,
                    "texto": cuerpo or f"Ya pasaron {humano_duracion(seg)}"}
    mh = re.search(HORA, t)
    if mh:
        md = re.search(DIA, t[:mh.start()] + " " * (mh.end() - mh.start()) + t[mh.end():])
        c = _cuando(mh, md, ahora)
        if c:
            quitar = [disparo, mh.span()] + ([md.span()] if md else [])
            cuerpo = _limpiar_texto(original, quitar)
            return {"accion": "crear", "tipo": "recordatorio", "cuando": c.timestamp(), "texto": cuerpo or "Lo que me pediste"}
    return {"accion": "no_entendi", "tipo": "recordatorio"}


# ---------------------------------------------------------------- la agenda (corre sola)
# En la nube se cambia por «solo si tu PC está apagada» (nube_onix.py), antes de que arranque la agenda.
PUEDE_SONAR = lambda: True        # noqa: E731
# En la nube: segundos después de la hora en que suena de respaldo lo que ninguna compu sonó (None = nunca). Antes la
# nube se quedaba quieta si creía que había una compu prendida aunque esa compu estuviera trabada o no tuviera la
# alarma: si nadie la apartaba como sonada, no sonaba en ningún lado.
RESPALDO_SEG = None


_MEDICINA = re.compile(r"\b(pastill|medicin|medicament|p[ií]ldora|c[aá]psula|jarabe|insulina|dosis|antibi[oó]tic|"
                       r"inyecci[oó]n|gotas)", re.I)
SEGUIMIENTO_MIN = 10


def es_medicina(texto):
    """¿Es la alarma de una medicina? Esas traen un segundo aviso: apagar la alarma no es tomársela."""
    return bool(_MEDICINA.search(str(texto or "")))


def texto_seguimiento(texto):
    return f"¿ya cumpliste con «{str(texto or '').strip()[:80]}»? Si apagaste la alarma sin hacerlo, es ahorita"


class Agenda(threading.Thread):
    def __init__(self, al_sonar, al_cambiar=None):
        super().__init__(daemon=True)
        self.al_sonar = al_sonar                    # al_sonar(recordatorio, tarde=False)
        self.al_cambiar = al_cambiar or (lambda lista: None)
        self.candado = threading.Lock()
        self.despierta = threading.Event()
        self._visto = None
        self.lista = self._cargar()
        self.fuera = self._cargar_fuera()
        self._ultima_sync = 0
        self._sync_ok = None

    # El archivo se copia entre tu PC y tu nube: si lo cambió la otra compu, se vuelve a leer antes de usarlo.
    @staticmethod
    def _firma():
        try:
            st = ARCHIVO.stat()
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    def _cargar(self):
        try:
            lista = [r for r in json.loads(ARCHIVO.read_text(encoding="utf-8")) if r.get("cuando")]
            for r in lista:     # migración: los de antes decían el canal viejo; «ponla en mi cel» ahora es "cel"
                for k in ("destino", "origen"):
                    if r.get(k) == "telegram":
                        r[k] = "cel"
        except FileNotFoundError:
            lista = []
        except Exception as e:
            # antes un archivo a medias se volvía [] y el siguiente guardado borraba todo: ahora se aparta
            lista = []
            try:
                if ARCHIVO.exists():
                    copia = ARCHIVO.with_name(f"recordatorios.corrupto-{int(time.time())}.json")
                    os.replace(ARCHIVO, copia)
                    log.error("Recordatorios: el archivo no se pudo leer (%s); lo aparté en %s", e, copia.name)
            except OSError:
                pass
        self._visto = self._firma()
        return lista

    @staticmethod
    def _cargar_fuera():
        try:
            d = json.loads(FUERA.read_text(encoding="utf-8"))
            return {str(k): float(v) for k, v in d.items()} if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _sacar(self, quitados):
        """Lo que sonó o cancelaste: se apunta para que la otra compu (o la nube) no lo vuelva a meter."""
        ahora = time.time()
        for r in quitados:
            if r.get("id"):
                self.fuera[str(r["id"])] = ahora
        limite = ahora - FUERA_DIAS * 86400
        self.fuera = {k: v for k, v in self.fuera.items() if v > limite}
        try:
            tmp = FUERA.with_name(FUERA.name + ".tmp")
            tmp.write_text(json.dumps(self.fuera), encoding="utf-8")
            os.replace(tmp, FUERA)
        except OSError as e:
            log.warning("Recordatorios: no pude apuntar los quitados: %s", e)

    # ------------------------------------------------------------ la agenda compartida en tu nube
    def sincronizar(self):
        """Junta esta agenda con la de tu nube (por id): lo nuevo de cualquiera se queda, lo que ya sonó o se canceló
        en cualquiera se va. Así tu PC, tu Mac, la nube y la app ven lo mismo aunque no se copien archivos (la Mac y
        las compus de los clientes no tienen Syncthing). Sin nube, no hace nada."""
        try:
            from nucleo import eventos as EV
            url, token = EV.destino()
            if not url or not token:
                return False
            r = EV.pedir("/api/compartido?clave=" + CLAVE_NUBE, espera=6)    # None = no contestó (no es «vacío»)
        except Exception as e:
            log.debug("Agenda compartida: %s", e)
            return False
        if not isinstance(r, dict):
            return False                            # sin respuesta: no subo nada (podría borrar lo de otra compu)
        remoto = r.get("valor") if isinstance(r.get("valor"), dict) else {"items": [], "fuera": {}}
        with self.candado:
            self._al_dia()
            limite = time.time() - FUERA_DIAS * 86400
            fuera = {**{str(k): float(v) for k, v in (remoto.get("fuera") or {}).items()}, **self.fuera}
            fuera = {k: v for k, v in fuera.items() if v > limite}
            juntos = {}
            # las alarmas de la app (cel_alarma) no se comparten: cada compu las arma de sus propios ajustes
            for r in [x for x in (remoto.get("items") or []) if isinstance(x, dict) and not x.get("cel_alarma")] + \
                    list(self.lista):
                if isinstance(r, dict) and r.get("id") and r.get("cuando") and str(r["id"]) not in fuera:
                    juntos[str(r["id"])] = r
            nueva = sorted(juntos.values(), key=lambda r: r["cuando"])
            compartidos = [r for r in nueva if not r.get("cel_alarma")]
            cambio_local = {r["id"] for r in nueva} != {r["id"] for r in self.lista}
            if fuera != self.fuera:
                self.fuera = fuera
                self._sacar([])
            if cambio_local:
                llegaron = len({r["id"] for r in nueva} - {r["id"] for r in self.lista})
                self.lista = nueva
                self._guardar()
                if llegaron:
                    log.info("Agenda compartida: llegaron %d de tu otra compu o de la nube", llegaron)
            remoto_ids = {str(r.get("id")) for r in (remoto.get("items") or []) if isinstance(r, dict)}
            subir = remoto_ids != {r["id"] for r in compartidos} or set(remoto.get("fuera") or {}) != set(fuera)
        if subir:
            EV.compartido(CLAVE_NUBE, {"items": compartidos, "fuera": fuera, "t": time.time()}, espera=6)
        self._ultima_sync = time.time()
        if cambio_local:
            self._avisar_cambio()
        return True

    def _sincronizar_luego(self):
        threading.Thread(target=self.sincronizar, daemon=True, name="agenda-nube").start()

    def _apartar_sono(self, r):
        """Que suene en UNA sola compu: la primera que lo aparta en la nube. Sin nube que conteste, suena (mejor
        doble que perdido)."""
        try:
            from nucleo import eventos as EV
            clave = ("sono-r:" + str(r.get("id")))[:80]
            if EV.compartido(clave, espera=4):
                return False
            EV.compartido(clave, int(time.time()), espera=4)
        except Exception:
            pass
        return True

    @staticmethod
    def puede_sonar():
        return PUEDE_SONAR()

    def _esperar_copia(self):
        """En tu PC, si está conectada con tu nube: antes de sonar lo atrasado, espera (hasta 75 s) a que llegue lo que
        la nube hizo mientras (lo que ya sonó allá no vuelve a sonar aquí; lo que agregaste desde el cel sí está)."""
        try:
            from nucleo import sincro as SI
            # solo si lo de Ónix sí se copia y la nube está a la mano (si no, esperar nada más atrasaba tus alarmas)
            if (SI.activo() and not SI.EN_LA_NUBE and "onix-datos" in (SI.estado_local().get("carpetas") or [])
                    and SI.conectado(espera=20)):
                SI.al_dia("onix-datos", 50, otro=False)
        except Exception as e:
            log.debug("Recordatorios, esperar copia: %s", e)

    def _al_dia(self):
        """Con el candado puesto. True si había cambios de la otra compu (ya quedaron cargados)."""
        f = self._firma()
        if f is None or f == self._visto:
            return False
        self.lista = self._cargar()
        log.info("Recordatorios: llegaron cambios de tu otra compu (%d pendientes)", len(self.lista))
        return True

    def _guardar(self):
        try:
            ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
            tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
            tmp.write_text(json.dumps(self.lista, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, ARCHIVO)
            self._visto = self._firma()
            return True
        except OSError as e:
            log.error("No pude guardar los recordatorios: %s", e)
            return False

    def _avisar_cambio(self):
        self.despierta.set()
        try:
            self.al_cambiar(self.pendientes())
        except Exception:
            pass

    def crear(self, tipo, cuando, texto, origen="voz", duracion=None, destino=None, extra=None):
        r = {"id": secrets.token_hex(3), "tipo": tipo, "cuando": float(cuando), "texto": texto.strip(),
             "origen": origen, "creado": time.time(), **(extra or {})}
        if duracion:
            r["duracion"] = duracion
        if destino:
            r["destino"] = destino               # "cel": te suena en el celular aunque estés en la PC
        with self.candado:
            self._al_dia()
            # Una alarma a la misma hora que otra es la misma alarma: «despiértame a las 7, en la PC y en el cel» ponía
            # dos iguales. La que ya estaba se queda y toma lo que la nueva pedía de más (insistente, sonar en el cel).
            igual = next((x for x in self.lista if tipo == "alarma" and x.get("tipo") == "alarma"
                          and abs(x["cuando"] - r["cuando"]) < 60), None)
            if igual:
                if r.get("fuerte"):
                    igual["fuerte"] = True
                if r.get("destino") and not igual.get("destino"):
                    igual["destino"] = r["destino"]
                r = igual
            else:
                self.lista.append(r)
            ok = self._guardar()
        log.info("Recordatorio (%s) para %s: %s%s", tipo, humano_cuando(r["cuando"]), texto, " (ya estaba)" if igual else "")
        self._avisar_cambio()
        self._sincronizar_luego()                  # que la nube y tus otras compus lo tengan ya
        if not ok:
            r["no_guardado"] = True
        return r

    def pendientes(self):
        with self.candado:
            self._al_dia()
            return sorted((dict(r) for r in self.lista), key=lambda r: r["cuando"])

    def cancelar(self, que="", de="", id_=None):
        """Cancela por id, o por tipo (timer/alarma/recordatorio) y opcionalmente por texto. Regresa cuántos."""
        que = (que or "").rstrip("s").replace("temporizadore", "timer").replace("temporizador", "timer")
        de = _norm(de or "").strip()
        # «quita la alarma de las ocho» / «cancela la de hoy»: el texto de la alarma es «Alarma de las 8:00 am», así
        # que también se busca por la hora y el día que dijiste (30 nov 2026: «ocho» y «hoy» no quitaban nada). La
        # hora o el día solos bastan solo si no dijiste nada más; «la junta del lunes» o «pastilla de las 8» piden las
        # dos cosas (1 dic 2026: quitaban todo lo del lunes o también la alarma de las 8 am)
        momento = momento_dicho(de)
        aparte = palabras_aparte(de) if momento else []

        def por_momento(r):
            return coincide_momento(r, momento) and (not aparte or _dice_todo(r["texto"], aparte))
        with self.candado:
            self._al_dia()
            quitar = [r for r in self.lista if (
                (id_ and r["id"] == id_) or
                (not id_ and (not que or r["tipo"] == que) and (
                    not de or de in _norm(r["texto"]) or por_momento(r))))]
            if not id_:
                quitar = self._solo_la_mas_cercana(quitar, momento, de)
            self.lista = [r for r in self.lista if r not in quitar]
            n = len(quitar)
            if n:
                self._sacar(quitar)
                self._guardar()
        if n:
            self._avisar_cambio()
            self._sincronizar_luego()
        return n

    @staticmethod
    def _solo_la_mas_cercana(quitar, momento, de):
        """«La de la una» sin decir si es de la mañana o de la tarde, con una a la 1 am y otra a la 1 pm: es la que
        toca primero, no las dos (1 dic 2026). Lo que coincide por su texto no se toca."""
        if not momento or momento[0] is None or momento[2] or momento[0] >= 12:
            return quitar
        por_hora = [r for r in quitar if de not in _norm(r["texto"])]
        horas = {datetime.fromtimestamp(r["cuando"]).hour for r in por_hora}
        if len(horas) < 2:
            return quitar
        primera = datetime.fromtimestamp(min(r["cuando"] for r in por_hora)).hour
        return [r for r in quitar if r not in por_hora or datetime.fromtimestamp(r["cuando"]).hour == primera]

    def run(self):
        self._esperar_copia()
        self.sincronizar()
        with self.candado:
            self._al_dia()
        # lo que tocaba mientras la PC estaba apagada: hasta 12 h tarde se avisa, lo más viejo se descarta
        ahora = time.time()
        with self.candado:
            viejos = [r for r in self.lista if r["cuando"] < ahora - 12 * 3600]
            if viejos:
                self.lista = [r for r in self.lista if r not in viejos]
                self._sacar(viejos)
                self._guardar()
                log.info("Recordatorios: quité %d que ya tenían más de 12 h de atraso: %s", len(viejos),
                         "; ".join(r.get("texto", "")[:40] for r in viejos[:5]))
        self._avisar_cambio()
        tic = time.time()
        while True:
            ahora = time.time()
            if ahora - tic > 120:
                # la compu estuvo dormida: antes de sonar lo pendiente, deja que llegue lo que hizo la otra compu
                # mientras (si ya sonó allá, no vuelve a sonar aquí)
                self._esperar_copia()
                ahora = time.time()
            tic = ahora
            if ahora - self._ultima_sync > 30:      # la agenda compartida y la memoria, cada 30 s
                self.sincronizar()
                try:
                    from nucleo import memoria as ME
                    ME.sincronizar()
                    from nucleo import vida as V
                    V.sincronizar()
                except Exception as e:
                    log.debug("Memoria compartida: %s", e)
                try:                                # las tareas automáticas: se juntan y, si te toca sonar, se corren
                    from nucleo import tareas_prog as TP
                    TP.sincronizar()
                    if self.puede_sonar():
                        TP.revisar()
                except Exception as e:
                    log.debug("Tareas automáticas: %s", e)
                try:                                # el modo ausente (nucleo/ausente.py): lo corre la compu que suena
                    from nucleo import ausente as AU
                    if AU.RELOJ and self.puede_sonar():
                        AU.RELOJ()
                except Exception as e:
                    log.debug("Modo ausente: %s", e)
                if ahora - getattr(self, "_ultima_vida", 0) > 3600 and self.puede_sonar():
                    # una vez por hora, solo la compu que suena: lo que viene (cumpleaños, viajes) se vuelve aviso
                    self._ultima_vida = ahora
                    try:
                        from nucleo import vida as V
                        n = V.revisar_fechas(self) + V.revisar_extras(self)
                        if n:
                            log.info("Vida: %d avisos de fechas importantes", n)
                    except Exception as e:
                        log.debug("Vida: %s", e)
            respaldo = []
            with self.candado:
                llego = self._al_dia()
                if not self.puede_sonar():
                    toca, siguiente = [], None
                    if RESPALDO_SEG:
                        respaldo = [r for r in self.lista if r["cuando"] <= ahora - RESPALDO_SEG]
                        if respaldo:
                            self.lista = [r for r in self.lista if r not in respaldo]
                            self._sacar(respaldo)
                            self._guardar()
                        siguiente = min((r["cuando"] + RESPALDO_SEG for r in self.lista), default=None)
                else:
                    toca = [r for r in self.lista if r["cuando"] <= ahora + 0.3]
                    if toca:
                        self.lista = [r for r in self.lista if r not in toca]
                        self._sacar(toca)
                        self._guardar()
                    siguiente = min((r["cuando"] for r in self.lista), default=None)
            if respaldo:
                self._sincronizar_luego()
                for r in respaldo:
                    if self._apartar_sono(r):            # nadie la sonó: aquí sí
                        log.warning("Respaldo: «%s» no salió como sonada en ninguna compu; la suena la nube", r.get("texto", "")[:60])
                        toca.append(r)
            if toca and not respaldo:
                self._sincronizar_luego()
                toca = [r for r in toca if self._apartar_sono(r)]     # si ya sonó en otra compu, aquí no
            for r in toca:
                try:
                    self.al_sonar(r, tarde=ahora - r["cuando"] > (RESPALDO_SEG or 0) + 90)
                except Exception as e:
                    log.exception("Recordatorio: %s", e)
            if toca or llego:
                self._avisar_cambio()
                self.despierta.clear()
            # cada 15 s como máximo: así se nota pronto si la otra compu agregó o quitó algo
            espera = 15 if siguiente is None else max(0.05, min(siguiente - time.time(), 15))
            self.despierta.wait(espera)
            self.despierta.clear()
