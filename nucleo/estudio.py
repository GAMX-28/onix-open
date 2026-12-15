"""Estudiar con tus clases grabadas (Escritorio\\Ónix\\Clases y juntas).

- "Hazme preguntas de la clase de IoT" / "quiz de lo de esta semana": preguntas tipo examen que te llegan a
  la app (con las respuestas al final).
- "Mándame un repaso en audio de la clase de bases de datos": un audio de unos 3 minutos con lo importante,
  para oírlo en el camino.
- La noche antes de un examen o quiz de Canvas (8 pm) te pregunta si quieres preguntas de repaso.

No gasta Claude: las preguntas y el repaso se escriben en la misma llamada que ya hace la grabadora para resumir
la clase (datos.json). Solo las clases grabadas antes de esto usan Haiku una vez y se guarda para la próxima.
"""
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from . import perfil as PF

log = logging.getLogger("onix")
AVISADOS = Path.home() / ".onix" / "estudio_avisados.json"

SISTEMA_QUIZ = """Eres el profe que le arma a «USUARIO_LARGO»
preguntas de repaso tipo examen a partir de sus apuntes de clase. Pregunta lo que de verdad podría venir en un
examen: conceptos, diferencias, para qué sirve algo, aplicar una idea a un caso. Nada de preguntas de "en qué minuto
dijo el profe". Usa SOLO lo que viene en los apuntes, no inventes datos.

Respondes SOLO con un JSON válido, sin texto antes ni después:
{"preguntas": [{"pregunta": "máximo 250 caracteres", "opciones": ["4 opciones de máximo 90 caracteres, una correcta y 3
que suenen creíbles"], "correcta": 0, "explicacion": "por qué es esa, máximo 180 caracteres"}]}
Cambia la posición de la correcta entre preguntas. Español de México, natural."""

SISTEMA_AUDIO = """Le vas a explicar a «USUARIO» en voz alta, como un compañero que entendió bien la clase, lo importante
de sus apuntes para repasar camino a la escuela. Unas 380 a 450 palabras (unos 3 minutos hablando). Empieza directo
con el tema, sin saludo largo. Explica las ideas en orden, con ejemplos cortos, y cierra con las 3 cosas que no se le
pueden olvidar. Es para escucharse: nada de listas, viñetas, títulos, símbolos, links ni markdown, solo párrafos.
Español de México, natural, que no suene a IA. Usa SOLO lo que viene en los apuntes."""

_EXAMEN = re.compile(r"\b(examen|parcial|quiz|evaluaci[oó]n|prueba|final)\b", re.I)


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def carpeta():
    from . import acciones as A
    return A.carpeta_onix("Clases y juntas")


def clases():
    """[{"ruta", "titulo", "fecha" (datetime), "nombre" (como la grabaste)}], de la más nueva a la más vieja."""
    salida = []
    for d in carpeta().iterdir():
        if not d.is_dir() or not ((d / "Transcripción.txt").exists() or (d / "datos.json").exists()):
            continue
        m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2})\.(\d{2}) - (.+)", d.name)
        fecha = datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}", "%Y-%m-%d %H:%M") if m else \
            datetime.fromtimestamp(d.stat().st_mtime)
        titulo = m.group(4) if m else d.name
        nombre = ""
        try:
            datos = json.loads((d / "datos.json").read_text(encoding="utf-8"))
            titulo = datos.get("titulo") or titulo
            nombre = datos.get("grabada_como") or ""
        except Exception:
            pass
        salida.append({"ruta": d, "titulo": titulo, "fecha": fecha, "nombre": nombre})
    return sorted(salida, key=lambda c: c["fecha"], reverse=True)


def buscar(texto="", dias=None, maximo=4):
    """Las clases que van con lo que dijiste ("la de IoT", "lo de esta semana", "las últimas 3")."""
    todas = clases()
    if not todas:
        return []
    t = _n(texto)
    if "hoy" in t.split() or "ayer" in t.split():          # «quiz de hoy», «lo de ayer»: todas las de ese día
        dia = (datetime.now() - timedelta(days=1 if "ayer" in t.split() else 0)).date()
        del_dia = [c for c in todas if c["fecha"].date() == dia]
        t = " ".join(w for w in t.split() if w not in ("hoy", "ayer"))
        if del_dia:
            todas = del_dia
            if not [p for p in t.split() if len(p) > 2 and p not in ("las", "los", "del", "que", "clases", "clase")]:
                return del_dia[:6]
    if dias is None:
        dias = 7 if "semana" in t else 31 if "mes" in t else None
    if dias:
        limite = datetime.now() - timedelta(days=dias)
        todas = [c for c in todas if c["fecha"] >= limite] or todas[:1]
    m = re.search(r"\b(ultimas?|ultimos?)\s+(\d)\b", t)
    if m:
        return todas[:int(m.group(2))]
    palabras = [p for p in t.split() if len(p) > 2 and p not in {
        "clase", "clases", "las", "los", "del", "de", "la", "el", "que", "esta", "semana", "mes", "hazme", "preguntas",
        "quiz", "repaso", "audio", "sobre", "para", "ultima", "ultimo", "junta", "juntas", "mandame", "dame", "con"}]
    if palabras:
        puntos = []
        for c in todas:
            hay = _n(f"{c['titulo']} {c['nombre']} {c['ruta'].name}")
            p = sum(1 for w in palabras if w in hay)
            if p:
                puntos.append((p, c))
        if puntos:
            puntos.sort(key=lambda x: (-x[0], -x[1]["fecha"].timestamp()))
            mejor = puntos[0][0]
            return [c for p, c in puntos if p == mejor][:maximo]
        return []
    return todas[:1] if not dias else todas[:maximo]


def apuntes(c, limite=60_000):
    """Lo que hay para estudiar de una clase: el resumen y los puntos, o la transcripción si es vieja."""
    d = c["ruta"]
    try:
        datos = json.loads((d / "datos.json").read_text(encoding="utf-8"))
        partes = [f"Clase: {datos.get('titulo') or c['titulo']} ({c['fecha']:%d/%m/%Y})", datos.get("resumen", "")]
        partes += [f"- {p.get('tema')}: {p.get('detalle')}" for p in datos.get("puntos") or []]
        partes += [f"Fecha importante: {f.get('que')} {f.get('cuando')}" for f in datos.get("fechas") or []]
        texto = "\n".join(x for x in partes if x)
        tr = d / "Transcripción.txt"
        if tr.exists() and len(texto) < 6000:     # el resumen es corto: agrega algo de la transcripción para más detalle
            texto += "\n\nTranscripción (parte):\n" + re.sub(r"\[\d+:\d+(:\d+)?\]\s*", "", tr.read_text(encoding="utf-8"))[:limite // 2]
        return texto[:limite]
    except Exception:
        pass
    tr = d / "Transcripción.txt"
    if tr.exists():
        t = re.sub(r"\[\d+:\d+(:\d+)?\]\s*", "", tr.read_text(encoding="utf-8"))
        return f"Clase: {c['titulo']} ({c['fecha']:%d/%m/%Y})\nTranscripción:\n{t[:limite]}"
    return ""


def _json(r):
    m = re.search(r"\{.*\}", r or "", re.S)
    try:
        return json.loads(m.group(0)) if m else None
    except ValueError:
        return None


def _datos(c):
    try:
        return json.loads((c["ruta"] / "datos.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _guardar_datos(c, cambios):
    d = _datos(c)
    d.update(cambios)
    try:
        (c["ruta"] / "datos.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def _validas(lista_q):
    salida = []
    for q in lista_q or []:
        ops = [str(o)[:100] for o in (q.get("opciones") or [])][:10]
        try:
            correcta = int(q.get("correcta", 0))
        except (TypeError, ValueError):
            continue
        if len(ops) >= 2 and 0 <= correcta < len(ops) and q.get("pregunta"):
            salida.append({"pregunta": str(q["pregunta"])[:300], "opciones": ops, "correcta": correcta,
                           "explicacion": str(q.get("explicacion") or "")[:200]})
    return salida


def preguntas(jarvis, lista, n=8, modelo="haiku"):
    """Las preguntas que ya se hicieron al resumir cada clase (gratis). Solo las clases viejas, que no las traen,
    usan Haiku UNA vez y se guardan para la próxima."""
    import random
    todas = []
    for c in lista:
        qs = _validas(_datos(c).get("preguntas"))
        if not qs and jarvis is not None:
            material = apuntes(c, 40_000)
            if material.strip():
                r = jarvis.redactar(f"Haz 8 preguntas.\n\nApuntes:\n{material}", PF.p(SISTEMA_QUIZ), modelo, timeout=240)
                qs = _validas((_json(r) or {}).get("preguntas"))
                if qs:
                    _guardar_datos(c, {"preguntas": qs})
        todas += [dict(q, _de=str(c["ruta"])) for q in qs]     # de qué clase es (para el repaso espaciado)
    random.shuffle(todas)
    return todas[:n]


def guion_audio(jarvis, lista, modelo="haiku"):
    """El repaso que ya se escribió al resumir la clase (gratis); si es vieja, el resumen tal cual. Solo si no hay
    ni resumen usa Haiku una vez y lo guarda."""
    partes = []
    for c in lista[:3]:
        d = _datos(c)
        texto = (d.get("repaso") or "").strip()
        if not texto and d.get("resumen"):
            texto = d["resumen"].replace("\n\n", " ")
            puntos = [f"{p.get('tema')}: {p.get('detalle')}" for p in (d.get("puntos") or [])[:6] if p.get("tema")]
            if puntos:
                texto += " Lo que no se te puede olvidar. " + ". ".join(x.rstrip(".") for x in puntos) + "."
        if not texto and jarvis is not None:
            material = apuntes(c, 40_000)
            if material.strip():
                texto = (jarvis.redactar(f"Apuntes:\n{material}", PF.p(SISTEMA_AUDIO), modelo, timeout=240) or "").strip()
                if texto:
                    _guardar_datos(c, {"repaso": texto})
        if texto:
            partes.append((f"De la clase de {c['titulo']}. " if len(lista) > 1 else "") + texto)
    return " ".join(partes)


def nombres(lista):
    return ", ".join(f"{c['titulo']} ({c['fecha']:%d/%m})" for c in lista)


# ------------------------------------------------------------------ la noche antes del examen
def examenes_manana(cfg):
    """Entregas de Canvas de mañana que suenan a examen y no se han avisado (las marca)."""
    from . import escuela as ES
    if not ES.conectado(cfg):
        return []
    manana = (datetime.now() + timedelta(days=1)).date()
    try:
        avisados = json.loads(AVISADOS.read_text(encoding="utf-8"))
    except Exception:
        avisados = {}
    nuevos = []
    for e in ES.entregas(cfg, 2):
        if e["vence"].date() == manana and _EXAMEN.search(e["titulo"]) and e["uid"] not in avisados:
            avisados[e["uid"]] = time.time()
            nuevos.append(e)
    if nuevos:
        AVISADOS.parent.mkdir(parents=True, exist_ok=True)
        AVISADOS.write_text(json.dumps({k: v for k, v in avisados.items() if v > time.time() - 60 * 86400}), encoding="utf-8")
    return nuevos


def clases_de_curso(curso, dias=45):
    """Las clases grabadas que parecen de esa materia (por cómo las grabaste o su título)."""
    palabras = [w for w in _n(curso).split() if len(w) > 3]
    limite = datetime.now() - timedelta(days=dias)
    salida = []
    for c in clases():
        if c["fecha"] < limite:
            continue
        hay = _n(f"{c['titulo']} {c['nombre']} {c['ruta'].name}")
        if palabras and sum(1 for w in palabras if w in hay) >= min(2, len(palabras)):
            salida.append(c)
    return salida[:6]
