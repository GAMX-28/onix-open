"""Rutinas: una frase y Ónix hace varias cosas seguidas. "Ónix, vamos a trabajar" pone no molestar, abre tus
cosas y pone música. Se editan en Ajustes > Rutinas: cada paso se escribe como se lo dirías a Ónix (o se
elige del menú "Agregar paso"). Una rutina también puede correr sola a una hora, los días que elijas.
"""
import re
import unicodedata
from datetime import datetime

DIAS_CORTOS = ["L", "M", "M", "J", "V", "S", "D"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

# el menú "Agregar paso" de Ajustes: (lo que ves, lo que se escribe; "|" marca dónde va el cursor)
PASOS_SUGERIDOS = [
    ("Activar no molestar", "activa no molestar"),
    ("Quitar no molestar", "quita no molestar"),
    ("Abrir una app…", "abre |"),
    ("Abrir una página…", "abre la página de |"),
    ("Poner una playlist de Spotify…", "pon la playlist | en spotify"),
    ("Poner mis Me gusta", "pon mis me gusta"),
    ("Poner una canción…", "pon | en spotify"),
    ("Aleatorio en Spotify", "pon aleatorio"),
    ("Volumen al…", "volumen al |30"),
    ("Brillo al…", "brillo al |70"),
    ("Audio a los audífonos", "usa los audífonos"),
    ("Audio a las bocinas", "pon las bocinas"),
    ("Minimizar todo", "minimiza todo"),
    ("Mandar un WhatsApp…", "mándale a | que "),
    ("Recordatorio…", "recuérdame en |50 minutos tomar un descanso"),
    ("Timer…", "pon un timer de |25 minutos"),
    ("Decir el clima", "cómo está el clima"),
    ("Resumen del día", "dame el resumen del día"),
    ("Abrir Claude Code en un proyecto…", "abre claude code en |"),
    ("Cualquier otra cosa (la hace el cerebro)", "|"),
]

DEFECTO = [
    {"nombre": "Trabajar", "frases": ["vamos a trabajar", "a trabajar", "a chambear", "vamos a chambear"],
     "pasos": ["activa no molestar", "volumen al 30", "abre Visual Studio Code", "pon la playlist lofi en spotify"],
     "decir": "Listo, a darle."},
    {"nombre": "Estudiar", "frases": ["vamos a estudiar", "a estudiar", "hora de estudiar"],
     "pasos": ["activa no molestar", "minimiza todo", "pon la playlist de estudio en spotify"],
     "decir": "A estudiar, aquí ando si ocupas algo."},
    {"nombre": "Ya terminé", "frases": ["ya terminé", "ya acabé", "terminamos", "a descansar", "ya estuvo por hoy"],
     "pasos": ["quita no molestar"],
     "decir": "Buen trabajo, ya descansa."},
]


def _n(texto):
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def lista(cfg):
    r = (cfg or {}).get("rutinas")
    return r if isinstance(r, list) else DEFECTO


def buscar(texto, cfg):
    """La rutina que corresponde a lo que dijiste, o None. Acepta "vamos a trabajar", "ónix vamos a trabajar",
    "modo trabajar", "rutina de trabajar" y el nombre de la rutina."""
    t = _n(texto)
    t = re.sub(r"^(?:oye\s+)?(?:onix\s+)?", "", t)
    t = re.sub(r"^(?:pon\s+|activa\s+|inicia\s+|empieza\s+)?(?:la\s+)?(?:rutina|modo)\s+(?:de\s+|para\s+)?", "", t)
    t = re.sub(r"\s+(?:onix|por favor|porfa)$", "", t).strip()
    if not t:
        return None
    for r in lista(cfg):
        frases = [_n(f) for f in r.get("frases", []) if f.strip()] + [_n(r.get("nombre", ""))]
        if t in frases:
            return r
    return None


def descripcion_horario(r):
    """"L a V, 9:00 am" / "" si no corre sola."""
    hora, dias = (r.get("hora") or "").strip(), sorted(set(r.get("dias") or []))
    if not hora or not dias:
        return ""
    h, m = (int(x) for x in hora.split(":")[:2])
    texto_hora = f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}"
    if dias == list(range(7)):
        cuando = "diario"
    elif dias == [0, 1, 2, 3, 4]:
        cuando = "L a V"
    elif dias == [5, 6]:
        cuando = "fines de semana"
    else:
        cuando = ", ".join(DIAS[d][:3] for d in dias)
    return f"{cuando}, {texto_hora}"


def toca_ahora(r, ahora=None, margen_min=10):
    """¿Le toca correr sola ahorita? (dentro de los primeros minutos de su hora, un día que elegiste)"""
    ahora = ahora or datetime.now()
    hora, dias = (r.get("hora") or "").strip(), r.get("dias") or []
    if not hora or ahora.weekday() not in dias:
        return False
    try:
        h, m = (int(x) for x in hora.split(":")[:2])
    except ValueError:
        return False
    desde = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    return 0 <= (ahora - desde).total_seconds() < margen_min * 60
