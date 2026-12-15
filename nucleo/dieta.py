"""Tu dieta: calorías y macros con reglas fijas (el código calcula; Claude solo arma el menú y lo explica).

Fuentes (ver reports/Dieta personalizada en Ónix.md):
- Mifflin-St Jeor (Frankenfield 2013: dentro de ±10% en 82% de los adultos) y los multiplicadores de actividad de siempre.
- Bajar: 0.5% del peso por semana (Helms 2014, Garthe 2011), nunca más de 750 kcal ni 25% abajo de lo que gastas, y
  pisos de 1,200 kcal (mujer) / 1,500 kcal (hombre) (AHA/ACC/TOS 2013).
- Subir: 10% arriba (Iraki 2019), con tope de 350 kcal para que sea músculo y no solo grasa.
- Proteína 1.6 g/kg (Morton 2018: arriba de ~1.62 ya no suma en promedio), 2.0 g/kg al bajar; con IMC > 27 se calcula
  sobre el peso que tendrías con IMC 25. Grasa: lo más alto entre 20% de las calorías y 0.6 g/kg. Fibra 14 g por 1,000 kcal.
- A quién NO se le arma déficit automático: menores de 18, embarazo o lactancia, antecedentes de trastorno de la
  conducta alimentaria, enfermedad renal, diabetes con insulina, IMC < 18.5. Ahí se queda en mantener y se manda con un
  profesional; con antecedente de TCA no se enseñan números.
Es un punto de partida: con 2-4 semanas de peso y comidas registradas se ajusta a lo que de verdad gastas.
"""
ACTIVIDAD = {
    "sedentario": (1.2, "Casi no me muevo (oficina, escuela, menos de 5,000 pasos)"),
    "ligero": (1.375, "Camino algo o entreno 1 a 3 días"),
    "moderado": (1.55, "Entreno 3 a 5 días"),
    "alto": (1.725, "Entreno 6 o 7 días o mi trabajo es físico"),
    "muy_alto": (1.9, "Entreno doble o trabajo pesado todo el día"),
}
OBJETIVOS = {"bajar": "Bajar grasa", "mantener": "Mantenerme", "subir": "Subir músculo"}
CUIDADOS = {
    "embarazo": "Embarazo",
    "lactancia": "Lactancia",
    "tca": "He tenido un trastorno de la conducta alimentaria",
    "diabetes_insulina": "Diabetes con insulina u otros medicamentos para el azúcar",
    "renal": "Enfermedad de los riñones",
}
KCAL_KG = 7700            # lo que «pesa» un kilo de cambio, para pasar de % por semana a kcal por día


def _num(x, lo, hi):
    try:
        v = float(str(x).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def _r(x, paso=50):
    return int(round(x / paso) * paso)


def validar(p):
    """Los datos limpios o (None, qué falta)."""
    p = p or {}
    sexo = str(p.get("sexo") or "").lower()
    out = {"sexo": sexo if sexo in ("hombre", "mujer") else None,
           "edad": _num(p.get("edad"), 13, 100), "peso": _num(p.get("peso"), 30, 300),
           "altura": _num(p.get("altura"), 120, 230),
           "actividad": p.get("actividad") if p.get("actividad") in ACTIVIDAD else None,
           "objetivo": p.get("objetivo") if p.get("objetivo") in OBJETIVOS else None,
           "cuidados": [c for c in (p.get("cuidados") or []) if c in CUIDADOS],
           "comidas": int(_num(p.get("comidas"), 2, 6) or 4),
           "no_come": str(p.get("no_come") or "").strip()[:200],
           "presupuesto": str(p.get("presupuesto") or "").strip()[:40]}
    nombres = {"sexo": "sexo (para la fórmula)", "edad": "edad (13 a 100)", "peso": "peso en kg",
               "altura": "altura en cm", "actividad": "qué tanto te mueves", "objetivo": "tu objetivo"}
    falta = [n for k, n in nombres.items() if out[k] in (None, "")]
    return (None, "Falta: " + ", ".join(falta)) if falta else (out, "")


def calcular(p):
    """Calorías y macros del día. Regresa un dict; si faltan datos, {"error": ...}."""
    p, falta = validar(p)
    if not p:
        return {"error": falta}
    w, h, a = p["peso"], p["altura"], p["edad"]
    bmr = 10 * w + 6.25 * h - 5 * a + (5 if p["sexo"] == "hombre" else -161)
    tdee = bmr * ACTIVIDAD[p["actividad"]][0]
    imc = w / (h / 100) ** 2
    avisos, sin_numeros = [], "tca" in p["cuidados"]
    objetivo = p["objetivo"]
    motivo = ("eres menor de edad" if a < 18 else "estás en embarazo" if "embarazo" in p["cuidados"]
              else "estás dando pecho" if "lactancia" in p["cuidados"] else "tuviste un trastorno de la alimentación"
              if sin_numeros else "tienes enfermedad renal" if "renal" in p["cuidados"]
              else "usas insulina o medicamento para el azúcar" if "diabetes_insulina" in p["cuidados"]
              else "tu peso ya está bajo para tu altura" if imc < 18.5 else "")
    if objetivo == "bajar" and motivo:
        objetivo = "mantener"
        avisos.append(f"Como {motivo}, no te armo un déficit: te dejo en mantener. Bajar de peso así se ve con un "
                      "médico o nutriólogo con cédula.")
    elif motivo and objetivo == "subir" and a < 18:
        objetivo = "mantener"
        avisos.append("Como eres menor de edad, te dejo en mantener: comer para crecer y entrenar se ve con tu médico.")
    piso = max(1500 if p["sexo"] == "hombre" else 1200, bmr)     # y nunca abajo de tu gasto en reposo
    cambio = 0.0
    if objetivo == "bajar":
        deficit = min(w * 0.005 * KCAL_KG / 7, 0.25 * tdee, 750)
        kcal = max(tdee - deficit, piso)
        if kcal == piso and tdee - deficit < piso:
            avisos.append(f"No bajo de {_r(piso):,} kcal: menos que eso ya se arma con un profesional.")
        cambio = -(tdee - kcal) * 7 / KCAL_KG
    elif objetivo == "subir":
        kcal = tdee + min(0.10 * tdee, 350)
        cambio = (kcal - tdee) * 7 / KCAL_KG
    else:
        kcal = tdee
    kcal = _r(kcal)
    ref = 25 * (h / 100) ** 2 if imc > 27 else w          # proteína sobre un peso sano si hay sobrepeso
    gkg = 2.0 if objetivo == "bajar" else 1.8 if objetivo == "subir" else 1.6
    proteina = round(ref * gkg / 5) * 5
    if "renal" in p["cuidados"]:
        proteina = None
        avisos.append("Con enfermedad renal la proteína la pone tu nefrólogo o nutriólogo, no Ónix.")
    grasa = round(max(0.20 * kcal / 9, 0.6 * w))
    carbs = max(0, round((kcal - 4 * (proteina or round(w * 1.2)) - 9 * grasa) / 4))
    if "diabetes_insulina" in p["cuidados"]:
        avisos.append("Con insulina, los carbohidratos por comida los ajusta tu médico: no cambies tu dosis por este plan.")
    if a >= 65:
        avisos.append("Después de los 65 conviene revisar el plan con tu médico, sobre todo si tomas medicinas.")
    return {"bmr": _r(bmr, 10), "gasto": _r(tdee), "kcal": kcal, "rango": [kcal - 100, kcal + 100],
            "proteina": proteina, "grasa": grasa, "carbs": carbs, "fibra": round(14 * kcal / 1000),
            "imc": round(imc, 1), "objetivo": objetivo, "objetivo_t": OBJETIVOS[objetivo],
            "cambio_semana_kg": round(cambio + 1e-9, 1), "avisos": avisos, "sin_numeros": sin_numeros,
            "comidas": p["comidas"]}


def guia_menu(c, p):
    """Lo que se le pide a Claude para armar el menú: la meta ya calculada y cómo armarlo a la mexicana (SMAE)."""
    p = p or {}
    meta = ("sin números (no le enseñes calorías ni macros: solo porciones normales y variadas)" if c.get("sin_numeros")
            else f"unas {c['kcal']:,} kcal al día ({c['rango'][0]:,} a {c['rango'][1]:,}), {c['proteina'] or 'su'} g de proteína, "
                 f"{c['grasa']} g de grasa, {c['carbs']} g de carbohidratos y {c['fibra']} g de fibra")
    return (f"Ármame mi menú de un día tipo con {c['comidas']} comidas para {meta}. Objetivo: {c['objetivo_t'].lower()}. "
            "Usa comida mexicana normal y barata (tortilla de maíz, frijoles, huevo, pollo, atún, queso panela, verduras "
            "y fruta de temporada), con porciones que se entienden (1 tortilla, ½ taza de frijol, 1 pieza de fruta) y "
            "piensa en equivalentes del SMAE. Da 2 opciones por comida para que pueda cambiar. "
            + (f"No como: {p.get('no_come')}. " if p.get("no_come") else "")
            + (f"Presupuesto: {p.get('presupuesto')}. " if p.get("presupuesto") else "")
            + "Guárdalo con la herramienta vida, accion dieta_menu (menu: lista de comidas con nombre y opciones, cada "
            "opción con que, porciones, kcal, proteina, carbs, grasa). Luego dime en 2 o 3 frases cómo quedó y que es un "
            "estimado.")
