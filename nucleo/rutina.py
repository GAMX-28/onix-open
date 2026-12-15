"""Arma tu rutina de gym a partir del cuestionario, con reglas fijas (el código decide series, reps y descanso;
Claude solo la explica). Basado en reports/Rutinas de gym personalizadas.md:

- ACSM 2026: cada músculo ≥ 2 días por semana, ~10 series por músculo a la semana para crecer, fuerza con cargas altas
  y 2-3 series por ejercicio, no hace falta llegar al fallo (RIR 1-3 alcanza).
- Pelland 2026: la serie cuenta 1 para el músculo principal y 0.5 para los que ayudan; arriba de ~8 directas por
  músculo en una sesión ya no se nota, así que el volumen se reparte en la semana.
- El split sale de los días que de verdad puedes ir (r/Fitness, Nippard): 2-3 días cuerpo completo, 4 torso/pierna,
  5 torso/pierna + empuje/jalón/pierna, 6 empuje/jalón/pierna dos veces. Principiantes: tope de 4 días al inicio.
- Los minutos deciden cuántos ejercicios entran (Fitbod: 4 ejercicios ≈ 27-51 min, 5 ≈ 35-60, 6 ≈ 39-63).
- El equipo filtra la biblioteca (en Smart Fit muchos no tienen rack) y las lesiones quitan los ejercicios de esa zona.
- La rutina va como cola («lo que sigue»), no «lunes = pecho»: si faltas, sigues con la siguiente sesión.
"""
import re

from . import guia_ejercicios as GE

MUSCULOS = ("pecho", "espalda", "hombro", "biceps", "triceps", "cuadriceps", "femoral", "gluteo", "pantorrilla", "abdomen")
NOMBRE_MUSCULO = {"pecho": "Pecho", "espalda": "Espalda", "hombro": "Hombro", "biceps": "Bíceps", "triceps": "Tríceps",
                  "cuadriceps": "Cuádriceps", "femoral": "Femoral", "gluteo": "Glúteo", "pantorrilla": "Pantorrilla",
                  "abdomen": "Abdomen"}

# (id, nombre, patrón, principal, ayudan, equipo que necesita (cualquiera de la lista), nivel mínimo 0-3, zona de riesgo)
# El orden importa: a igual nivel sale primero el de más arriba. Los de peso corporal dicen en el nombre qué usan de tu
# casa («Remo bajo una mesa»), y si no tienes ese objeto no salen (reports/Rutinas de ejercicio en apps.md).
_E = [
    # sentadilla / prensa
    ("sentadilla", "Sentadilla con barra", "sentadilla", "cuadriceps", ["gluteo"], ["rack"], 2, "rodilla espalda"),
    ("sentadilla_smith", "Sentadilla en Smith", "sentadilla", "cuadriceps", ["gluteo"], ["smith"], 1, "rodilla"),
    ("prensa", "Prensa de pierna", "sentadilla", "cuadriceps", ["gluteo"], ["maquinas"], 1, "rodilla"),
    ("goblet", "Sentadilla goblet", "sentadilla", "cuadriceps", ["gluteo"], ["mancuernas"], 1, "rodilla"),
    ("hack", "Sentadilla hack", "sentadilla", "cuadriceps", ["gluteo"], ["maquinas"], 2, "rodilla"),
    ("sentadilla_una_silla", "Sentadilla a una pierna hasta la silla", "sentadilla", "cuadriceps", ["gluteo"], ["silla"], 3, "rodilla"),
    ("sentadilla_pausa", "Sentadilla con pausa abajo", "sentadilla", "cuadriceps", ["gluteo"], ["peso_corporal"], 2, "rodilla"),
    ("sentadilla_mochila", "Sentadilla con mochila", "sentadilla", "cuadriceps", ["gluteo"], ["mochila"], 1, "rodilla"),
    ("sentadilla_libre", "Sentadilla con tu peso", "sentadilla", "cuadriceps", ["gluteo"], ["peso_corporal"], 1, "rodilla"),
    ("extension", "Extensión de pierna", "aislamiento_pierna", "cuadriceps", [], ["maquinas"], 1, "rodilla"),
    # zancadas
    ("bulgara", "Sentadilla búlgara", "zancada", "cuadriceps", ["gluteo"], ["silla"], 1, "rodilla"),
    ("subida_escalon", "Subida al escalón", "zancada", "cuadriceps", ["gluteo"], ["escalon"], 1, "rodilla"),
    ("zancada_atras", "Zancada hacia atrás", "zancada", "cuadriceps", ["gluteo"], ["mancuernas", "peso_corporal"], 1, "rodilla"),
    # bisagra
    ("rumano", "Peso muerto rumano", "bisagra", "femoral", ["gluteo", "espalda"], ["barra", "mancuernas"], 1, "espalda"),
    ("hip_thrust", "Hip thrust", "bisagra", "gluteo", ["femoral"], ["barra", "maquinas", "mancuernas"], 1, ""),
    ("peso_muerto_una_pierna", "Peso muerto a una pierna", "bisagra", "femoral", ["gluteo"], ["peso_corporal", "mancuernas"], 2, ""),
    ("puente_una_pierna", "Puente de glúteo a una pierna", "bisagra", "gluteo", ["femoral"], ["peso_corporal"], 2, ""),
    ("puente", "Puente de glúteo", "bisagra", "gluteo", ["femoral"], ["peso_corporal"], 1, ""),
    ("curl_femoral", "Curl femoral en máquina", "curl_pierna", "femoral", [], ["maquinas"], 1, ""),
    ("curl_femoral_libre", "Curl femoral con toalla", "curl_pierna", "femoral", [], ["toalla"], 1, ""),
    ("puente_talones_silla", "Puente con los talones en la silla", "curl_pierna", "femoral", ["gluteo"], ["silla"], 1, ""),
    ("pantorrilla_escalon", "Pantorrilla en escalón", "pantorrilla", "pantorrilla", [], ["escalon"], 1, ""),
    ("pantorrilla", "Elevación de pantorrilla", "pantorrilla", "pantorrilla", [], ["maquinas", "mancuernas", "peso_corporal"], 1, ""),
    # empuje horizontal (las lagartijas van por escalera: de rodillas, en la mesa, normales, con pausa, con pies arriba)
    ("banca", "Press banca", "empuje_h", "pecho", ["triceps", "hombro"], ["rack", "banco_barra"], 1, "hombro"),
    ("banca_mancuerna", "Press con mancuernas en banco", "empuje_h", "pecho", ["triceps", "hombro"], ["mancuernas"], 1, ""),
    ("press_pecho_maq", "Press de pecho en máquina", "empuje_h", "pecho", ["triceps", "hombro"], ["maquinas"], 1, ""),
    ("inclinado_mancuerna", "Press inclinado con mancuernas", "empuje_h", "pecho", ["hombro", "triceps"], ["mancuernas"], 1, ""),
    ("lagartijas_declinadas", "Lagartijas con los pies en la silla", "empuje_h", "pecho", ["triceps", "hombro"], ["silla"], 3, "hombro"),
    ("lagartijas_pausa", "Lagartijas con pausa abajo", "empuje_h", "pecho", ["triceps", "hombro"], ["peso_corporal"], 2, ""),
    ("lagartijas", "Lagartijas", "empuje_h", "pecho", ["triceps", "hombro"], ["peso_corporal"], 1, ""),
    ("lagartijas_inclinadas", "Lagartijas con las manos en la mesa", "empuje_h", "pecho", ["triceps", "hombro"], ["mesa", "silla"], 0, ""),
    ("lagartijas_rodillas", "Lagartijas con las rodillas en el piso", "empuje_h", "pecho", ["triceps", "hombro"], ["peso_corporal"], 0, ""),
    ("aperturas", "Aperturas en polea o pec deck", "aislamiento_pecho", "pecho", [], ["poleas", "maquinas"], 1, "hombro"),
    ("aperturas_mancuerna", "Aperturas con mancuernas", "aislamiento_pecho", "pecho", [], ["mancuernas"], 1, "hombro"),
    # empuje vertical
    ("militar", "Press militar con barra", "empuje_v", "hombro", ["triceps"], ["rack", "barra"], 2, "hombro espalda"),
    ("press_hombro_mancuerna", "Press de hombro con mancuernas", "empuje_v", "hombro", ["triceps"], ["mancuernas"], 1, "hombro"),
    ("press_hombro_maq", "Press de hombro en máquina", "empuje_v", "hombro", ["triceps"], ["maquinas"], 1, ""),
    ("pike_elevado", "Pike con los pies en la silla", "empuje_v", "hombro", ["triceps"], ["silla"], 3, "hombro"),
    ("pike", "Lagartija pike", "empuje_v", "hombro", ["triceps"], ["peso_corporal"], 1, "hombro"),
    ("pike_silla", "Pike con las manos en la silla", "empuje_v", "hombro", ["triceps"], ["silla"], 1, "hombro"),
    ("laterales", "Elevaciones laterales", "aislamiento_hombro", "hombro", [], ["mancuernas", "poleas"], 1, ""),
    ("laterales_liga", "Elevaciones laterales con liga", "aislamiento_hombro", "hombro", [], ["ligas"], 1, ""),
    ("ytw", "Y-T-W boca abajo", "aislamiento_hombro", "hombro", ["espalda"], ["peso_corporal"], 1, ""),
    # jalón horizontal (en casa no hay jalón sin algo de dónde agarrarte: mesa, puerta, mochila, liga o barra)
    ("remo_barra", "Remo con barra", "jalon_h", "espalda", ["biceps"], ["barra"], 2, "espalda"),
    ("remo_mancuerna", "Remo con mancuerna a una mano", "jalon_h", "espalda", ["biceps"], ["mancuernas"], 1, ""),
    ("remo_polea", "Remo sentado en polea", "jalon_h", "espalda", ["biceps"], ["poleas", "maquinas"], 1, ""),
    ("remo_invertido", "Remo invertido en barra baja", "jalon_h", "espalda", ["biceps"], ["barra_baja"], 1, ""),
    ("remo_mesa", "Remo bajo una mesa", "jalon_h", "espalda", ["biceps"], ["mesa"], 1, ""),
    ("remo_puerta", "Remo con toalla en la puerta", "jalon_h", "espalda", ["biceps"], ["puerta"], 1, ""),
    ("remo_liga", "Remo con liga", "jalon_h", "espalda", ["biceps"], ["ligas"], 1, ""),
    ("remo_mochila", "Remo con mochila", "jalon_h", "espalda", ["biceps"], ["mochila"], 1, "espalda"),
    # jalón vertical
    ("dominadas", "Dominadas", "jalon_v", "espalda", ["biceps"], ["barra_dominadas"], 2, "hombro"),
    ("jalon", "Jalón al pecho", "jalon_v", "espalda", ["biceps"], ["poleas", "maquinas"], 1, ""),
    ("pullover", "Pullover en polea", "jalon_v", "espalda", [], ["poleas"], 2, "hombro"),
    ("dominada_negativa", "Dominada negativa, solo bajando", "jalon_v", "espalda", ["biceps"], ["barra_dominadas"], 1, "hombro"),
    ("jalon_liga", "Jalón con liga en la puerta", "jalon_v", "espalda", ["biceps"], ["ligas"], 1, ""),
    # brazos y abdomen
    ("curl_mancuerna", "Curl con mancuernas", "biceps", "biceps", [], ["mancuernas"], 1, ""),
    ("curl_polea", "Curl en polea", "biceps", "biceps", [], ["poleas"], 1, ""),
    ("curl_liga", "Curl con liga", "biceps", "biceps", [], ["ligas"], 1, ""),
    ("curl_mochila", "Curl con mochila", "biceps", "biceps", [], ["mochila"], 1, ""),
    ("triceps_polea", "Extensión de tríceps en polea", "triceps", "triceps", [], ["poleas"], 1, ""),
    ("triceps_mancuerna", "Extensión de tríceps sobre la cabeza", "triceps", "triceps", [], ["mancuernas"], 1, "hombro"),
    ("triceps_liga", "Extensión de tríceps con liga", "triceps", "triceps", [], ["ligas"], 1, ""),
    ("lagartijas_cerradas", "Lagartijas cerradas", "triceps", "triceps", ["pecho"], ["peso_corporal"], 2, ""),
    ("fondos_banco", "Fondos en una silla", "triceps", "triceps", [], ["silla"], 1, "hombro"),
    ("plancha", "Plancha", "abdomen", "abdomen", [], ["peso_corporal"], 1, ""),
    ("bicho_muerto", "Bicho muerto", "abdomen", "abdomen", [], ["peso_corporal"], 1, ""),
    ("plancha_lateral", "Plancha lateral", "abdomen", "abdomen", [], ["peso_corporal"], 1, ""),
    ("hollow", "Barquito (hollow)", "abdomen", "abdomen", [], ["peso_corporal"], 2, "espalda"),
    # para rodilla sensible: cuádriceps sin ir tan abajo (al final de la lista: solo salen si los otros no aplican)
    ("sentadilla_cajon", "Sentadilla a la silla, sin bajar de más", "sentadilla", "cuadriceps", ["gluteo"], ["silla"], 1, ""),
    ("prensa_corta", "Prensa con rango corto, sin dolor", "sentadilla", "cuadriceps", ["gluteo"], ["maquinas"], 1, ""),
    ("hip_thrust_maq", "Hip thrust en máquina o con barra", "zancada", "gluteo", ["femoral"], ["maquinas", "barra"], 1, ""),
    ("crunch_polea", "Crunch en polea", "abdomen", "abdomen", [], ["poleas"], 1, "espalda"),
]
EJERCICIOS = [dict(zip(("id", "nombre", "patron", "principal", "ayudan", "equipo", "nivel", "zona"), e)) for e in _E]
POR_ID = {e["id"]: e for e in EJERCICIOS}

# Lo que puede haber en tu casa. En el gym se cuenta que hay banco, cajón y barra baja (Smith o rack).
CASA = {"silla": "Una silla firme o un banco", "mesa": "Una mesa firme, sin pata en medio", "toalla": "Una toalla y piso liso",
        "puerta": "Una puerta que cierre firme", "mochila": "Una mochila que puedas cargar con libros",
        "escalon": "Un escalón o cajón", "barra_dominadas": "Una barra para dominadas", "ligas": "Ligas de resistencia"}
USA = {"silla": "una silla firme pegada a la pared", "mesa": "una mesa firme sin pata en medio", "toalla": "una toalla y piso liso",
       "puerta": "una toalla y una puerta que cierre firme", "mochila": "una mochila con libros o botellas",
       "escalon": "un escalón", "barra_dominadas": "una barra para dominadas", "ligas": "una liga de resistencia",
       "barra_baja": "la barra del Smith o del rack, a la altura de la cadera"}
EN_GYM = {"silla", "escalon", "barra_baja"}
EQUIPOS = {   # lo que trae cada tipo de gym (se puede afinar con la lista)
    "gym_completo": {"rack", "barra", "banco_barra", "smith", "mancuernas", "maquinas", "poleas", "barra_dominadas", "peso_corporal"} | EN_GYM,
    "gym_maquinas": {"smith", "mancuernas", "maquinas", "poleas", "peso_corporal"} | EN_GYM,      # tipo Smart Fit sin peso libre pesado
    "casa_mancuernas": {"mancuernas", "peso_corporal"},
    "peso_corporal": {"peso_corporal"},
}
PESADO = {"rack", "barra", "banco_barra", "smith", "mancuernas", "maquinas", "poleas", "barra_dominadas"}
CORPORAL = {"peso_corporal", "silla", "mesa", "toalla", "puerta", "mochila", "escalon", "barra_baja"}
EMPUJE = {"empuje_h", "empuje_v", "triceps"}
LAGARTIJAS = {"0": 0, "1-5": 1, "6-15": 2, "15+": 3}       # cuántas lagartijas seguidas te salen → escalón de empuje
NOMBRE_EQUIPO = {"gym_completo": "Gym completo (racks, barras, máquinas)", "gym_maquinas": "Gym de máquinas (tipo Smart Fit)",
                 "casa_mancuernas": "Casa con mancuernas", "peso_corporal": "Solo mi peso"}
NIVELES = {"nuevo": 1, "principiante": 1, "intermedio": 2, "avanzado": 3}
OBJETIVOS = {"musculo": "Ganar músculo", "fuerza": "Más fuerza", "bajar": "Bajar grasa", "salud": "Salud y condición"}
VARIEDAD = ("poca", "normal", "mucha")
DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
NOMBRE_DIA = {"lunes": "Lunes", "martes": "Martes", "miercoles": "Miércoles", "jueves": "Jueves", "viernes": "Viernes",
              "sabado": "Sábado", "domingo": "Domingo"}

# Parámetros por objetivo: (reps compuestos, reps aislamiento, RIR compuestos, RIR aislamiento, descanso compuesto, descanso aislamiento)
PARAMS = {
    "fuerza": ("4-6", "8-10", "2-3", "1-2", "3 min", "1.5 min"),
    "musculo": ("6-10", "10-15", "1-3", "0-1", "2 min", "1.5 min"),
    "bajar": ("8-12", "12-15", "1-3", "1-2", "1.5 min", "1 min"),
    "salud": ("8-12", "12-15", "2-4", "2-3", "1.5 min", "1 min"),
}
# Series por músculo a la semana (inicio del bloque) por nivel; «salud» va más ligero
VOLUMEN = {1: 8, 2: 10, 3: 12}

_P = lambda *x: list(x)
# Cada sesión es una lista de «huecos»: un patrón de movimiento (se escoge el ejercicio que tu equipo permite)
PLANTILLAS = {
    "cuerpo_A": ("Cuerpo completo A", _P("sentadilla", "empuje_h", "jalon_v", "bisagra", "aislamiento_hombro", "biceps", "abdomen")),
    "cuerpo_B": ("Cuerpo completo B", _P("bisagra", "empuje_v", "jalon_h", "zancada", "aislamiento_pecho", "triceps", "pantorrilla")),
    "cuerpo_C": ("Cuerpo completo C", _P("sentadilla", "empuje_h", "jalon_h", "curl_pierna", "aislamiento_hombro", "triceps", "abdomen")),
    "torso_A": ("Torso A", _P("empuje_h", "jalon_h", "empuje_v", "jalon_v", "aislamiento_hombro", "biceps", "triceps")),
    "pierna_A": ("Pierna A", _P("sentadilla", "bisagra", "zancada", "curl_pierna", "pantorrilla", "abdomen")),
    "torso_B": ("Torso B", _P("jalon_v", "empuje_h", "jalon_h", "empuje_v", "aislamiento_pecho", "triceps", "biceps")),
    "pierna_B": ("Pierna B", _P("bisagra", "sentadilla", "aislamiento_pierna", "curl_pierna", "pantorrilla", "abdomen")),
    "empuje": ("Empuje", _P("empuje_h", "empuje_v", "empuje_h", "aislamiento_hombro", "aislamiento_pecho", "triceps")),
    "jalon": ("Jalón", _P("jalon_v", "jalon_h", "jalon_h", "aislamiento_hombro", "biceps", "abdomen")),
    "pierna": ("Pierna", _P("sentadilla", "bisagra", "zancada", "curl_pierna", "aislamiento_pierna", "pantorrilla")),
}
# Si tu equipo no tiene nada para un hueco, va otro ejercicio del movimiento más cercano (en casa no hay extensión de
# pierna ni aperturas, pero sí otra zancada u otra lagartija)
SUSTITUTO = {"jalon_v": "jalon_h", "aislamiento_pierna": "zancada", "curl_pierna": "bisagra", "biceps": "jalon_h",
             "zancada": "sentadilla"}
# Dosis que no van por el objetivo: lo que se aguanta va en segundos, el abdomen y Y-T-W lejos del fallo, y lo de tu peso
# que es fácil (sentadilla sin peso, puente) lleva más repeticiones para que cuente (Schoenfeld 2016: con poca carga
# también se crece si llegas cerca del fallo). Los de una pierna o un lado dicen «por lado».
TIEMPO = {"plancha": "20-40 s", "plancha_lateral": "20-30 s por lado", "hollow": "15-30 s"}
REPS_FIJAS = {"bicho_muerto": "6-10 por lado", "ytw": "6-10", "pantorrilla": "12-20", "pantorrilla_escalon": "12-20",
              "sentadilla_libre": "12-20", "puente": "12-20", "sentadilla_mochila": "10-15", "lagartijas_rodillas": "8-15",
              "dominada_negativa": "3-6"}
POR_LADO = {"bulgara", "zancada_atras", "subida_escalon", "sentadilla_una_silla", "peso_muerto_una_pierna",
            "puente_una_pierna", "remo_mancuerna", "remo_mochila"}
CORTO = {"espalda": "la espalda", "femoral": "la parte de atrás del muslo", "pecho": "el pecho", "cuadriceps": "el cuádriceps",
         "hombro": "el hombro", "gluteo": "el glúteo"}
SPLITS = {
    2: ("Cuerpo completo, 2 días", ["cuerpo_A", "cuerpo_B"]),
    3: ("Cuerpo completo, 3 días", ["cuerpo_A", "cuerpo_B", "cuerpo_C"]),
    4: ("Torso y pierna, 4 días", ["torso_A", "pierna_A", "torso_B", "pierna_B"]),
    5: ("Torso, pierna, empuje, jalón y pierna, 5 días", ["torso_A", "pierna_A", "empuje", "jalon", "pierna"]),
    6: ("Empuje, jalón y pierna dos veces", ["empuje", "jalon", "pierna", "empuje", "jalon", "pierna"]),
}
COMPUESTOS = {"sentadilla", "bisagra", "zancada", "empuje_h", "empuje_v", "jalon_h", "jalon_v"}


def _ejercicios_para(minutos, nivel):
    n = 4 if minutos <= 35 else 5 if minutos <= 50 else 6 if minutos <= 65 else 7
    return min(n, 6) if nivel == 1 else n


class _Ctx:
    """Lo que decide qué ejercicios te tocan: tu equipo, tu nivel, las zonas que duelen y tu escalón de lagartijas."""
    def __init__(self, equipo, nivel, zonas, empuje=None):
        self.equipo, self.nivel, self.zonas, self.empuje = equipo, nivel, zonas, empuje

    def corporal_empuje(self, e):
        return self.empuje is not None and e["patron"] in EMPUJE and set(e["equipo"]) <= CORPORAL

    def elegible(self, e):
        tope = self.empuje if self.corporal_empuje(e) else self.nivel
        return bool(set(e["equipo"]) & self.equipo) and e["nivel"] <= tope and not (set(e["zona"].split()) & self.zonas)

    def pesado(self, e):
        return bool(set(e["equipo"]) & self.equipo & PESADO)

    def opciones(self, patron):
        ops = [e for e in EJERCICIOS if e["patron"] == patron and self.elegible(e)]
        # con la escalera de lagartijas, solo tu escalón y el de abajo (no te pongo las de rodillas si te salen 20)
        if self.empuje is not None and any(self.corporal_empuje(e) for e in ops):
            cerca = [e for e in ops if not self.corporal_empuje(e) or e["nivel"] >= self.empuje - 1]
            ops = cerca or ops
        # pesas antes que tu peso y, entre iguales, el orden de la lista (de más difícil a más fácil)
        ops.sort(key=lambda e: 0 if self.pesado(e) else 1)
        return ops

    def usa(self, e):
        for t in e["equipo"]:
            if t in self.equipo and t in USA and not self.pesado(e):
                return USA[t]
        return ""


def _escoger(patron, ctx, usados, evitar, variante, sustituto=True):
    """El ejercicio para un hueco: ninguno repetido en la sesión; si hay uno que no esté en «evitar» (el de la otra
    vuelta de esta sesión o, para variar, lo que ya salió en la semana), ese; si no, rota por la variante."""
    ops = [e for e in ctx.opciones(patron) if e["id"] not in usados]
    # en el gym (o con mancuernas) van las pesas y máquinas mientras queden; los de tu peso quedan para «Cambiar»
    ops = [e for e in ops if ctx.pesado(e)] or ops
    if not ops:
        sig = SUSTITUTO.get(patron)
        return _escoger(sig, ctx, usados, evitar, variante, False) if sig and sustituto else None
    nuevos = [e for e in ops if e["id"] not in evitar]
    return nuevos[0] if nuevos else ops[variante % len(ops)]


def alternativas(e, ctx, usados):
    """Para el botón «Cambiar»: otros del mismo movimiento (y del sustituto) que tu equipo permite y no están en la sesión."""
    vistos, out = set(), []
    for p in (e["patron"], SUSTITUTO.get(e["patron"])):
        for x in ctx.opciones(p) if p else []:
            if x["id"] != e["id"] and x["id"] not in usados and x["id"] not in vistos:
                vistos.add(x["id"])
                out.append(x)
    return out[:8]


def _y(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " y " + xs[-1]


def validar(r):
    r = r or {}
    try:
        dias = [d for d in (r.get("dias") or []) if d in DIAS_SEMANA]
    except TypeError:
        dias = []
    n = len(dias) or int(r.get("n_dias") or 0)
    cambios = r.get("cambios") if isinstance(r.get("cambios"), dict) else {}
    out = {"dias": dias, "n_dias": max(2, min(6, n)) if n else 0,
           "minutos": int(r.get("minutos") or 60), "nivel": r.get("nivel") if r.get("nivel") in NIVELES else None,
           "objetivo": r.get("objetivo") if r.get("objetivo") in OBJETIVOS else None,
           "equipo": r.get("equipo") if r.get("equipo") in EQUIPOS else None,
           "lesiones": [z for z in (r.get("lesiones") or []) if z in ("rodilla", "espalda", "hombro")],
           "edad": r.get("edad"), "parq": bool(r.get("parq")), "prioridad": [m for m in (r.get("prioridad") or []) if m in MUSCULOS][:2],
           "casa": [c for c in (r.get("casa") or []) if c in CASA],
           "lagartijas": r.get("lagartijas") if r.get("lagartijas") in LAGARTIJAS else None,
           "variedad": r.get("variedad") if r.get("variedad") in VARIEDAD else "normal",
           "cambios": {str(k)[:40]: str(v)[:40] for k, v in list(cambios.items())[:60] if str(v) in POR_ID}}
    falta = [t for k, t in (("n_dias", "qué días puedes ir"), ("nivel", "cuánto llevas entrenando"),
                            ("objetivo", "qué buscas"), ("equipo", "dónde entrenas")) if not out[k]]
    return (None, "Falta: " + ", ".join(falta)) if falta else (out, "")


def generar(respuestas):
    """La rutina completa: {"split", "sesiones": [{nombre, dia, ejercicios: [{nombre, series, reps, rir, descanso}]}],
    "volumen": {músculo: series a la semana}, "notas": [...]}. Si faltan respuestas: {"error"}."""
    r, falta = validar(respuestas)
    if not r:
        return {"error": falta}
    nivel = NIVELES[r["nivel"]]
    notas = []
    n = r["n_dias"]
    if nivel == 1 and n > 4:
        notas.append(f"Pusiste {n} días: para empezar te armo 4 y los otros pueden ser caminar o cardio. En 2 o 3 meses subimos.")
        n = 4
    titulo, plan = SPLITS[n]
    if nivel == 1 and n == 3:
        plan = ["cuerpo_A", "cuerpo_B", "cuerpo_A"]
    en_casa = r["equipo"] in ("casa_mancuernas", "peso_corporal")
    equipo, zonas = EQUIPOS[r["equipo"]] | (set(r["casa"]) if en_casa else set()), set(r["lesiones"])
    ctx = _Ctx(equipo, nivel, zonas, LAGARTIJAS.get(r["lagartijas"]) if en_casa else None)
    reps_c, reps_a, rir_c, rir_a, desc_c, desc_a = PARAMS[r["objetivo"]]
    ligero = r["parq"]
    try:
        edad = int(float(r["edad"])) if r.get("edad") not in (None, "") else None
    except (TypeError, ValueError):
        edad = None
    if ligero:
        rir_c = rir_a = "3-4"
        notas.append("Como contestaste que sí a alguna pregunta de salud, va en modo ligero (sin llegar cerca del fallo) "
                     "hasta que un médico o profesional del ejercicio te dé luz verde.")
    if edad is not None and edad < 18:
        rir_c = rir_a = "3"
        notas.append("Como eres menor de edad, entrena con alguien que te corrija la técnica (un coach del gym) y sin "
                     "buscar récords.")
    elif edad is not None and edad >= 65:
        notas.append("Después de los 65 conviene sumar equilibrio 3 días por semana y no llegar al fallo.")
    if zonas:
        notas.append("Quité los ejercicios que suelen cargar " + ", ".join(sorted(zonas)) + ". Si algo duele, para y "
                     "cámbialo; si el dolor sigue, ve con un profesional.")
    max_ej = _ejercicios_para(r["minutos"], nivel)
    # series por ejercicio: reparte el volumen semanal de cada músculo entre las veces que sale en la semana
    meta = VOLUMEN[nivel] - (2 if r["objetivo"] == "salud" else 0)
    veces = {m: 0 for m in MUSCULOS}
    # Variedad (Kassiano 2022: rotar con plan ayuda, cambiar todo al azar no; Fitbod: 9 de 10 cambios son del mismo
    # músculo). Normal: los básicos se quedan fijos para medir avance y los accesorios rotan entre días; en la segunda
    # vuelta de una sesión (Empuje otra vez) cambian también los básicos, salvo a principiantes. Poca: todo igual.
    # Mucha: cambia todo lo que se pueda.
    var = r["variedad"]
    sesiones, por_plantilla, en_semana = [], {}, set()
    for i, clave in enumerate(plan):
        nombre_s, huecos = PLANTILLAS[clave]
        vuelta = plan[:i].count(clave)
        lista, usados = [], set()
        for patron in huecos:
            if len(lista) >= max_ej:
                break
            comp = patron in COMPUESTOS
            fijo = var == "poca" or (comp and var == "normal" and nivel == 1)
            v = 0 if fijo else vuelta
            evitar = set()
            if v:
                evitar |= por_plantilla.get(clave, set())
            if not fijo and (not comp or var == "mucha"):
                evitar |= en_semana
            e = _escoger(patron, ctx, usados, evitar, v)
            if not e:
                continue
            k = f"{i}:{e['id']}"
            nuevo = POR_ID.get(r["cambios"].get(k, ""))
            if nuevo and nuevo["id"] not in usados and nuevo in alternativas(e, ctx, usados):
                e = nuevo
            usados.add(e["id"])
            lista.append((e, k))
            veces[e["principal"]] += 1
        por_plantilla.setdefault(clave, set()).update(usados)
        en_semana |= usados
        sesiones.append((nombre_s + (" (otra vez)" if vuelta and clave in ("empuje", "jalon", "pierna") else ""), lista))
    if en_casa and not any(e["patron"] in ("jalon_h", "jalon_v") for _, l in sesiones for e, _ in l):
        notas.append("Sin mesa, puerta, mochila, liga ni barra no hay un buen ejercicio para jalar, y la espalda se queda "
                     "corta. Con una mesa firme o una toalla en la puerta ya se puede: márcalo en «Qué tienes en casa».")
    volumen = {m: 0.0 for m in MUSCULOS}
    salida = []
    dias = r["dias"] or []
    for i, (nombre_s, lista) in enumerate(sesiones):
        ejercicios = []
        ids = {e["id"] for e, _ in lista}
        for e, k in lista:
            comp = e["patron"] in COMPUESTOS
            base = meta + (2 if e["principal"] in r["prioridad"] else 0)
            series = max(2, min(4, round(base / max(1, veces[e["principal"]]))))
            if r["objetivo"] == "fuerza" and comp:
                series = min(series, 3)
            if e["principal"] == "abdomen" or e["patron"] == "pantorrilla":
                series = 3
            volumen[e["principal"]] += series
            for m in e["ayudan"]:
                volumen[m] += series * 0.5
            reps = TIEMPO.get(e["id"]) or REPS_FIJAS.get(e["id"]) or (reps_c if comp else reps_a)
            if not ctx.pesado(e) and e["nivel"] <= 1 and e["patron"] in ("sentadilla", "zancada", "bisagra") and e["id"] not in REPS_FIJAS:
                reps = "10-15"      # pierna con tu peso y sin carga extra: más repeticiones para llegar cerca del fallo
            if e["id"] in POR_LADO and "lado" not in reps:
                reps += " por lado"
            rir = (rir_c if comp else rir_a) if e["id"] not in TIEMPO and e["principal"] != "abdomen" and e["id"] != "ytw" \
                else ("3-4" if ligero else "2-3")
            ejercicios.append({"id": e["id"], "nombre": e["nombre"], "series": series,
                               "reps": reps, "rir": rir, "tiempo": e["id"] in TIEMPO,
                               "descanso": desc_c if comp else desc_a, "musculo": NOMBRE_MUSCULO[e["principal"]],
                               "ayudan": [NOMBRE_MUSCULO[m] for m in e["ayudan"]], "usa": ctx.usa(e), "clave": k,
                               **GE.guia(e["id"]),
                               "alternativas": [{"id": x["id"], "nombre": x["nombre"], "que": GE.guia(x["id"]).get("que", ""),
                                                 "usa": ctx.usa(x)} for x in alternativas(e, ctx, ids)]})
        dia = dias[i] if i < len(dias) else ""
        salida.append({"nombre": nombre_s, "dia": dia, "dia_t": NOMBRE_DIA.get(dia, f"Día {i + 1}"), "ejercicios": ejercicios})
    seguidos = [i for i in range(len(dias) - 1) if DIAS_SEMANA.index(dias[i + 1]) - DIAS_SEMANA.index(dias[i]) == 1]
    if titulo.startswith("Cuerpo completo") and seguidos:
        notas.append("Escogiste días seguidos con cuerpo completo: si puedes, deja un día de descanso entre sesiones; "
                     "si no, baja una serie el segundo día.")
    if len(dias) > len(salida) and not any(n.startswith("Pusiste") for n in notas):   # sin repetir el aviso de arriba
        notas.append("Te sobran días: úsalos para caminar, cardio suave o descansar.")
    cortos = [CORTO[m] for m in CORTO if volumen.get(m, 0) < 6 and not (m == "espalda" and any("jalar" in n for n in notas))]
    if cortos:
        notas.append("Con lo que tienes, " + _y(cortos) + (" queda" if len(cortos) == 1 else " quedan") + " con pocas series a la "
                     "semana. Marca más cosas en «Qué tienes en casa» o cambia algún ejercicio por uno de esa zona." if en_casa else
                     "Con tus días y tu tiempo, " + _y(cortos) + (" queda" if len(cortos) == 1 else " quedan") +
                     " con pocas series a la semana. Si puedes, suma un día o unos minutos.")
    if r["objetivo"] in ("bajar", "salud"):
        notas.append("Suma 150 a 300 minutos a la semana de cardio moderado (caminar rápido cuenta) y busca unos 7,000 pasos al día.")
    minutos_est = [round(sum(x["series"] * (0.75 + (3 if x["descanso"] == "3 min" else 2 if x["descanso"] == "2 min" else 1.5 if x["descanso"] == "1.5 min" else 1))
                             for x in s["ejercicios"]) + 10) for s in salida]
    return {"split": titulo, "sesiones": salida, "objetivo": OBJETIVOS[r["objetivo"]], "nivel": r["nivel"],
            "equipo": NOMBRE_EQUIPO[r["equipo"]], "minutos": r["minutos"], "minutos_est": minutos_est,
            "volumen": {NOMBRE_MUSCULO[m]: round(v, 1) for m, v in volumen.items() if v},
            "notas": notas, "respuestas": r}


def como_texto(e):
    """«3x6-10 Press banca» para la rutina de siempre (Tu vida › Gym)."""
    return f"{e['series']}x{e['reps']} {e['nombre']}"
