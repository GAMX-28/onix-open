"""La transcripción corregida, gastando lo mínimo de API.

1. Whisper dice qué tan seguro está de cada palabra: solo las dudosas (las de abajo de ~55 %) se revisan.
2. Las dudosas que se parecen a un término del vocabulario de la materia («om» -> «Ohm») se cambian aquí, gratis.
3. Las que quedan se le pasan a Claude en la MISMA llamada de las notas (que ya lee toda la transcripción) y regresa
   solo la lista de correcciones: unas líneas más de respuesta, no otra pasada completa.
4. Las correcciones se aplican con candados: solo donde está la palabra, renglón por renglón, sin cambiar demasiado.
   La de Whisper se guarda tal cual (segmentos_whisper.json) para «Ver como la oyó Whisper» o volver a pulir.

«Pulir otra vez» (desde la app) sí hace una pasada completa, pero solo de esa grabación y solo cuando la pides.
"""
import difflib
import json
import logging
import re
import unicodedata

log = logging.getLogger("onix")

DUDA = 0.55            # abajo de esto Whisper no estaba seguro de la palabra
MAX_DUDAS = 80         # las que se le pasan a Claude (las menos seguras)


def _sin_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()


def dudosas_de(segmento_whisper):
    """Las palabras de un segmento de faster-whisper (con word_timestamps) de las que no estaba seguro."""
    out = []
    for w in getattr(segmento_whisper, "words", None) or []:
        p = float(getattr(w, "probability", 1.0) or 0)
        pal = str(getattr(w, "word", "")).strip(" .,;:¿?¡!\"'()")
        if pal and p < DUDA and len(pal) >= 2:
            out.append({"p": round(p, 2), "w": pal})
    return out


def terminos(vocabulario):
    """«ESP32, sustitución trigonométrica, Ohm» -> lista de términos sin repetir."""
    vistos, out = set(), []
    for t in re.split(r",\s*", vocabulario or ""):
        t = t.strip()
        if t and _sin_acentos(t) not in vistos:
            vistos.add(_sin_acentos(t))
            out.append(t)
    return out


def _reemplazar(texto, de, a):
    """Cambia la primera vez que sale «de» como palabra completa (sin importar acentos ni mayúsculas)."""
    if not de or not a:
        return texto, False
    patron = re.compile(r"(?<!\w)" + re.escape(de) + r"(?!\w)", re.I)
    if patron.search(texto):
        return patron.sub(a, texto, count=1), True
    llano, buscado = _sin_acentos(texto), _sin_acentos(de)        # «tecnica» en vez de «técnica»
    m = re.search(r"(?<!\w)" + re.escape(buscado) + r"(?!\w)", llano)
    if m and len(llano) == len(texto):
        return texto[:m.start()] + a + texto[m.end():], True
    return texto, False


def por_vocabulario(segmentos, vocabulario):
    """Gratis: una palabra dudosa que se parece mucho a un término de la materia se cambia por el término."""
    lista = [t for t in terminos(vocabulario) if len(t.split()) == 1 and len(t) >= 3]
    if not lista:
        return 0
    llanos = {_sin_acentos(t): t for t in lista}
    n = 0
    for s in segmentos:
        quedan = []
        for d in s.get("dudas") or []:
            w = d["w"]
            if _sin_acentos(w) in llanos:
                bueno = llanos[_sin_acentos(w)]
                if bueno != w:
                    s["texto"], ok = _reemplazar(s["texto"], w, bueno)
                    n += ok
                continue
            cerca = difflib.get_close_matches(_sin_acentos(w), list(llanos), n=1, cutoff=0.82)
            if cerca and len(w) >= 4:
                s["texto"], ok = _reemplazar(s["texto"], w, llanos[cerca[0]])
                n += ok
                if ok:
                    continue
            quedan.append(d)
        s["dudas"] = quedan
    return n


def para_claude(segmentos, lineas):
    """El pedacito que va en la llamada de las notas: «L12: om, ardino». Solo las más dudosas."""
    todas = []
    for s in segmentos:
        for d in s.get("dudas") or []:
            todas.append((d["p"], s["inicio"], d["w"]))
    if not todas or not lineas:
        return ""
    todas = sorted(todas)[:MAX_DUDAS]
    por_linea = {}
    for _, t, w in todas:
        r = next((x for x in lineas if x["inicio"] - 0.01 <= t <= x["fin"] + 0.01), None)
        if r:
            por_linea.setdefault(r["id"], []).append(w)
    if not por_linea:
        return ""
    orden = sorted(por_linea, key=lambda k: int(k[1:]))
    return "\n".join(f"{k}: {', '.join(dict.fromkeys(por_linea[k]))}" for k in orden)


INSTRUCCION = """
Correcciones: abajo de la transcripción vienen palabras que Whisper no oyó bien, por renglón. En "correcciones" pon solo
las que por el contexto se ve claro qué se dijo (un término mal escrito, una palabra que no existe o no cuadra): el
renglón, la palabra tal cual viene y cómo se dijo. Si no estás seguro, no la pongas. Nunca cambies ideas, números,
nombres de personas ni fechas, y nunca agregues palabras que no se dijeron."""

FORMA = ''' "correcciones": [{{"l": "L12", "de": "como viene", "a": "como se dijo"}}],'''


def _aceptable(de, a):
    """Candados: una o pocas palabras, sin cambiar números, y que no sea otra frase."""
    de, a = str(de or "").strip(), str(a or "").strip()
    if not de or not a or de == a or len(de) > 40 or len(a) > 50:
        return False
    if len(a.split()) > max(3, len(de.split()) + 2):
        return False
    if re.findall(r"\d+", de) != re.findall(r"\d+", a):          # nunca cambiar números (ni fechas)
        return False
    return True


def aplicar(segmentos, correcciones, lineas):
    """Pone las correcciones de Claude en los segmentos: solo en el renglón que dijo y solo si ahí está la palabra."""
    if not correcciones or not lineas:
        return 0
    por_id = {r["id"]: r for r in lineas}
    n = 0
    for c in correcciones[:120]:
        if not isinstance(c, dict):
            continue
        r = por_id.get(str(c.get("l") or "").strip().upper())
        de, a = str(c.get("de") or "").strip(), str(c.get("a") or "").strip()
        if not r or not _aceptable(de, a):
            continue
        for s in segmentos:
            if r["inicio"] - 0.01 <= s["inicio"] <= r["fin"] + 0.01:
                s["texto"], ok = _reemplazar(s["texto"], de, a)
                if ok:
                    n += 1
                    break
    return n


def sin_dudas(segmentos):
    """Lo que se guarda: los segmentos sin la lista de dudas (eso solo sirve mientras se procesa)."""
    return [{k: v for k, v in s.items() if k != "dudas"} for s in segmentos]


# ------------------------------------------------------------------ «Pulir otra vez» (pasada completa, a pedido)
SISTEMA_PULIR = """Corriges la transcripción automática (Whisper) de una grabación. Cada renglón viene con su número.
Arregla solo lo que Whisper oyó mal: palabras que no existen o no cuadran por el contexto, términos técnicos mal
escritos, puntuación y mayúsculas. No resumas, no cambies el orden ni el sentido, no agregues ni quites ideas, no
cambies números, fechas ni nombres de personas. Cada renglón se queda en el idioma en que está (español, inglés o
alemán): nunca lo traduzcas. Si un renglón está bien o no estás seguro, no lo pongas.
Respondes SOLO con un JSON: {"renglones": [{"n": 12, "texto": "el renglón corregido completo"}]}"""


def _parecido(a, b):
    return difflib.SequenceMatcher(None, re.findall(r"\w+", _sin_acentos(a)), re.findall(r"\w+", _sin_acentos(b))).ratio()


def pulir_completo(jarvis, segmentos, vocabulario="", modelo="haiku", bloque=60):
    """Pasada completa por bloques. Un renglón solo se cambia si se parece al menos 50 % al original y no cambia
    números: así no puede reescribir lo que se dijo. Regresa (segmentos nuevos, cuántos cambió)."""
    nuevos = [dict(s) for s in segmentos]
    cambios = 0
    pista = f"Términos de la materia: {vocabulario}\n\n" if vocabulario else ""
    for i in range(0, len(nuevos), bloque):
        trozo = nuevos[i:i + bloque]
        texto = "\n".join(f"{i + j + 1}: {s['texto']}" for j, s in enumerate(trozo))
        r = jarvis.redactar(pista + texto, SISTEMA_PULIR, modelo, timeout=180)
        try:
            m = re.search(r"\{.*\}", r or "", re.S)
            filas = json.loads(m.group(0)).get("renglones") if m else []
        except ValueError:
            filas = []
        for f in filas or []:
            try:
                k = int(f.get("n")) - 1
            except (TypeError, ValueError):
                continue
            if not (i <= k < i + len(trozo)):
                continue
            viejo, nuevo = nuevos[k]["texto"], str(f.get("texto") or "").strip()
            if not nuevo or nuevo == viejo or len(nuevo) > len(viejo) * 1.6 + 20:
                continue
            if re.findall(r"\d+", viejo) != re.findall(r"\d+", nuevo) or _parecido(viejo, nuevo) < 0.5:
                continue
            nuevos[k]["texto"] = nuevo
            cambios += 1
    return nuevos, cambios
