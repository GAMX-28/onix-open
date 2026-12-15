"""El clima con Open-Meteo (gratis, sin cuenta ni API key). Por defecto en tu ciudad (Ajustes > Rutinas)."""
import json
import logging
import time
import urllib.parse
import urllib.request
from datetime import datetime

log = logging.getLogger("onix")

CIUDAD_DEFECTO = {"nombre": "Querétaro", "lat": 20.5888, "lon": -100.3899}
_cache = {}

_CODIGOS = {
    0: "despejado", 1: "casi despejado", 2: "medio nublado", 3: "nublado", 45: "con neblina", 48: "con neblina",
    51: "con llovizna ligera", 53: "con llovizna", 55: "con llovizna fuerte", 56: "con llovizna helada",
    57: "con llovizna helada", 61: "con lluvia ligera", 63: "lloviendo", 65: "con lluvia fuerte",
    66: "con lluvia helada", 67: "con lluvia helada", 71: "con nieve ligera", 73: "nevando", 75: "con nieve fuerte",
    77: "con granizo fino", 80: "con chubascos ligeros", 81: "con chubascos", 82: "con chubascos fuertes",
    85: "con nieve", 86: "con nieve fuerte", 95: "con tormenta", 96: "con tormenta y granizo",
    99: "con tormenta fuerte y granizo",
}


def _get(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": "Onix/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


_PAISES = {"suiza": "CH", "switzerland": "CH", "schweiz": "CH", "mexico": "MX", "méxico": "MX", "españa": "ES",
           "espana": "ES", "spain": "ES", "alemania": "DE", "germany": "DE", "francia": "FR", "france": "FR",
           "italia": "IT", "italy": "IT", "austria": "AT", "estados unidos": "US", "usa": "US", "eua": "US",
           "eeuu": "US", "canada": "CA", "canadá": "CA", "reino unido": "GB", "inglaterra": "GB", "uk": "GB",
           "argentina": "AR", "colombia": "CO", "chile": "CL", "peru": "PE", "perú": "PE", "japon": "JP", "japón": "JP"}


def _variantes(q):
    """«St Moritz» en la base es «Sankt Moritz»: la abreviatura sola no lo encontraba
    (le pasó a Valeria). Se prueba tal cual y luego con St/Ste/Mt escritos completos."""
    import re
    vistas, salida = set(), []
    for v in (q,
              re.sub(r"^(st|st\.)\s+", "Sankt ", q, flags=re.I),
              re.sub(r"^(st|st\.)\s+", "Saint ", q, flags=re.I),
              re.sub(r"^(st|st\.)\s+", "San ", q, flags=re.I),
              re.sub(r"^(ste|ste\.)\s+", "Sainte ", q, flags=re.I),
              re.sub(r"^(mt|mt\.)\s+", "Mount ", q, flags=re.I),
              q.replace(".", "")):
        v = " ".join(v.split())
        if v and v.lower() not in vistas:
            vistas.add(v.lower())
            salida.append(v)
    return salida


def buscar_ciudad(nombre):
    """{"nombre", "lat", "lon"} de una ciudad dicha ("Monterrey", "CDMX", "St Moritz, Suiza"), o None."""
    alias = {"cdmx": "Ciudad de México", "df": "Ciudad de México", "qro": "Querétaro", "gdl": "Guadalajara",
             "mty": "Monterrey", "edomex": "Toluca"}
    texto = nombre.strip()
    pais = ""
    if "," in texto:                                   # «St Moritz, Suiza»: el país ayuda a escoger
        texto, _, resto = texto.partition(",")
        pais = _PAISES.get(resto.strip().lower(), resto.strip().upper() if len(resto.strip()) == 2 else "")
        texto = texto.strip()
    q = alias.get(texto.lower().replace(".", ""), texto)
    res = []
    for v in _variantes(q):
        for idioma in ("es", "en"):
            datos = _get("https://geocoding-api.open-meteo.com/v1/search?" +
                         urllib.parse.urlencode({"name": v, "count": 10, "language": idioma}))
            res = datos.get("results") or []
            if pais:
                res = [r for r in res if r.get("country_code") == pais]
            if res:
                break
        if res:
            break
    if not res:
        return None
    mx = [r for r in res if r.get("country_code") == "MX"] if not pais else []   # "Guadalajara" es la de Jalisco
    r = (mx or res)[0]
    return {"nombre": r.get("name", q), "lat": r["latitude"], "lon": r["longitude"]}


def pronostico(ciudad=None):
    """Datos crudos (cacheados 10 min) de Open-Meteo para la ciudad."""
    c = ciudad or CIUDAD_DEFECTO
    clave = (round(c["lat"], 2), round(c["lon"], 2))
    if clave in _cache and time.time() - _cache[clave][0] < 600:
        return _cache[clave][1]
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode({
        "latitude": c["lat"], "longitude": c["lon"], "timezone": "auto", "forecast_days": 2,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max",
        "hourly": "precipitation_probability"})
    datos = _get(url)
    _cache[clave] = (time.time(), datos)
    return datos


def _hora(h):
    return ("desde la 1" if h % 12 == 1 else f"desde las {h % 12 or 12}") + (" de la mañana" if h < 12 else
                                                                         " de la tarde" if h < 19 else " de la noche")


def _lluvia_desde(datos, dia):
    """Primera hora del día (desde ahorita si es hoy) con 50% o más de lluvia, o None."""
    horas = datos.get("hourly", {})
    ahora = datetime.now()
    for t, p in zip(horas.get("time", []), horas.get("precipitation_probability", [])):
        d = datetime.fromisoformat(t)
        if d.date() == dia and (dia != ahora.date() or d.hour >= ahora.hour) and (p or 0) >= 50:
            return d.hour
    return None


def _ampm(h):
    return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"


def _horas_de(datos, dia, ahora=None):
    """[(hora, probabilidad)] de ese día; si es hoy, solo de esta hora en adelante (lo que ya pasó no cuenta)."""
    ahora = ahora or datetime.now()
    horas = datos.get("hourly", {})
    salida = []
    for t, p in zip(horas.get("time", []), horas.get("precipitation_probability", [])):
        d = datetime.fromisoformat(t)
        if d.date() == dia and (dia != ahora.date() or d.hour >= ahora.hour):
            salida.append((d.hour, p or 0))
    return salida


def texto_lluvia(datos, i=0, ahora=None):
    """La lluvia en una frase corta que diga CUÁNDO: «Lloviendo», «Puede llover ahorita», «Lluvia desde las 4 pm»,
    «Tal vez llueva, 40%» o "" si ya no se espera. Antes la carátula decía «Lluvia 100%» con la probabilidad más alta
    de todo el día, aunque esa lluvia ya hubiera pasado o faltaran horas: sin llover, no se entendía."""
    ahora = ahora or datetime.now()
    try:
        dia = datetime.fromisoformat(datos["daily"]["time"][i]).date()
        if i == 0:
            cod = int(datos.get("current", {}).get("weather_code") or 0)
            if 51 <= cod <= 67 or 80 <= cod <= 82 or cod >= 95:
                return "Lloviendo"
        horas = _horas_de(datos, dia, ahora)
    except Exception:
        return ""
    if not horas:
        return ""
    fuerte = next((h for h, p in horas if p >= 50), None)
    if fuerte is not None:
        if i == 0 and fuerte == ahora.hour:
            return "Puede llover ahorita"
        return f"Lluvia desde {'la' if fuerte % 12 == 1 else 'las'} {_ampm(fuerte)}"
    maxima = max(p for _, p in horas)
    return f"Tal vez llueva, {round(maxima)}%" if maxima >= 30 else ""


def lluvia_por_hora(datos, i=0, ahora=None, minimo=30, cuantas=6):
    """«4 pm 60%, 5 pm 80%...»: las próximas horas con lluvia probable, o "" si no hay."""
    try:
        dia = datetime.fromisoformat(datos["daily"]["time"][i]).date()
        horas = [(h, p) for h, p in _horas_de(datos, dia, ahora) if p >= minimo][:cuantas]
    except Exception:
        return ""
    return ", ".join(f"{_ampm(h)} {round(p)}%" for h, p in horas)


def resumen(ciudad=None, dia="hoy", corto=False):
    """Frase para decir en voz alta: "En Querétaro hay 22 grados y está medio nublado...". """
    c = ciudad or CIUDAD_DEFECTO
    datos = pronostico(c)
    i = 1 if dia == "manana" else 0
    d = datos["daily"]
    fecha = datetime.fromisoformat(d["time"][i]).date()
    maxi, mini = round(d["temperature_2m_max"][i]), round(d["temperature_2m_min"][i])
    lluvia = d["precipitation_probability_max"][i] or 0
    cielo = _CODIGOS.get(d["weather_code"][i], "")
    partes = []
    if i == 0:
        cur = datos["current"]
        t, st = round(cur["temperature_2m"]), round(cur["apparent_temperature"])
        ahora = _CODIGOS.get(cur["weather_code"], "")
        sensacion = f" (se sienten {st})" if abs(st - t) >= 3 else ""
        partes.append(f"En {c['nombre']} hay {t} grados{sensacion}" + (f" y está {ahora}" if ahora else ""))
        partes.append(f"Hoy máxima de {maxi} y mínima de {mini}")
    else:
        partes.append(f"Mañana en {c['nombre']}: máxima de {maxi}, mínima de {mini}" + (f", {cielo}" if cielo else ""))
    if lluvia >= 30:
        h = _lluvia_desde(datos, fecha)
        partes.append(f"{lluvia}% de probabilidad de lluvia" + (f" {_hora(h)}" if h is not None else ""))
        if lluvia >= 60 and not corto:
            partes.append("llévate paraguas")
    elif not corto:
        partes.append("sin lluvia")
    uv = d.get("uv_index_max", [None, None])[i]
    if uv and uv >= 8 and lluvia < 60 and not corto:
        partes.append("el sol pega fuerte, ponte bloqueador")
    return ". ".join(p[0].upper() + p[1:] for p in partes[:2]) + (", " + ", ".join(partes[2:]) if partes[2:] else "")


def pulso(ciudad=None, ahora=None):
    """El clima de hoy en un renglón para el Pulso: «9° con lluvia ligera, máx 11 y mín 9, lluvia todo el día».
    Antes era «En Querétaro hay 9 grados y está con lluvia ligera. Hoy máxima de 11 y mínima de 9, 100% de
    probabilidad de lluvia desde las 7 de la mañana»: largo y de robot (la ciudad va en el título de la tarjeta)."""
    ahora = ahora or datetime.now()
    datos = pronostico(ciudad or CIUDAD_DEFECTO)
    d, cur = datos["daily"], datos["current"]
    t, st = round(cur["temperature_2m"]), round(cur["apparent_temperature"])
    cielo = _CODIGOS.get(cur["weather_code"], "")
    texto = f"{t}°" + (f" (se sienten {st}°)" if abs(st - t) >= 3 else "")
    if cielo:
        texto += (" " if cielo.startswith("con ") else " y ") + cielo
    texto += f", máx {round(d['temperature_2m_max'][0])} y mín {round(d['temperature_2m_min'][0])}"
    return texto + ", " + _lluvia_del_dia(datos, ahora)


def _lluvia_del_dia(datos, ahora):
    """«lluvia todo el día», «lluvia hasta las 11 am», «lluvia desde las 4 pm», «tal vez llueva en la tarde» o
    «sin lluvia». Mira lo que falta del día, no lo que ya pasó."""
    try:
        dia = datetime.fromisoformat(datos["daily"]["time"][0]).date()
        horas = _horas_de(datos, dia, ahora)
        cod = int(datos.get("current", {}).get("weather_code") or 0)
    except Exception:
        return "sin lluvia"
    lloviendo = 51 <= cod <= 67 or 80 <= cod <= 82 or cod >= 95
    fuertes = [h for h, p in horas if p >= 50]
    if lloviendo or (horas and horas[0][1] >= 50):
        para = next((h for h, p in horas if p < 30), None)
        if para is None or len(fuertes) >= max(3, int(len(horas) * 0.7)):
            return "lluvia todo el día"
        return f"lluvia hasta {'la' if para % 12 == 1 else 'las'} {_ampm(para)}"
    if fuertes:
        return f"lluvia desde {'la' if fuertes[0] % 12 == 1 else 'las'} {_ampm(fuertes[0])}"
    if horas and max(p for _, p in horas) >= 30:
        h = max(horas, key=lambda x: x[1])[0]
        return "tal vez llueva " + ("en la mañana" if h < 12 else "en la tarde" if h < 19 else "en la noche")
    return "sin lluvia"


def ciudad_de_cfg(cfg):
    c = (cfg or {}).get("ciudad") or {}
    if isinstance(c, dict) and c.get("lat") is not None:
        return {"nombre": c.get("nombre", "tu ciudad"), "lat": float(c["lat"]), "lon": float(c["lon"])}
    return CIUDAD_DEFECTO
