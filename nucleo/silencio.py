"""Horas de silencio: un horario en el que Ónix no manda al cel avisos que pueden esperar.

Apagado si no lo prendes (Ajustes › Tiempo y enfoque). Lo urgente sigue llegando: las alarmas, timers y
recordatorios (van por su propio camino, celular.push_web con alarma), los permisos («¿Te parece?»), cualquier aviso
con botones (espera una decisión), las contraseñas que pediste y lo marcado como urgente. Lo demás se queda en
Inicio › Avisos, sin notificación, para cuando abras la app.

`en_horario` es la misma cuenta del Modo noche del Pin (de 23 a 7 cruza la medianoche); el Pin la usa de aquí."""
import re
import time

_URGENTE = re.compile(r"🚨|\burgente\b|\balarma\b|\btimer\b|\brecordatorio\b|\bmedicina\b|\bseguridad\b|no fui yo", re.I)


def en_horario(desde, hasta, hora):
    """¿`hora` (0-23) cae en el horario que va de `desde` a `hasta`? Si desde > hasta, cruza la medianoche.
    Iguales: horario vacío (antes de 23 a 23 se entendía como «todo el día»)."""
    desde, hasta, hora = int(desde), int(hasta), int(hora)
    if desde == hasta:
        return False
    return (desde <= hora or hora < hasta) if desde > hasta else (desde <= hora < hasta)


def conf(cfg):
    c = (cfg or {}).get("silencio") or {}
    return {"activo": bool(c.get("activo", False)), "desde": int(c.get("desde", 22)), "hasta": int(c.get("hasta", 7))}


def ahora(cfg, cuando=None):
    """¿Ahorita son horas de silencio? Apagado por defecto."""
    c = conf(cfg)
    return c["activo"] and en_horario(c["desde"], c["hasta"], (cuando or time.localtime()).tm_hour)


def parece_urgente(texto):
    return bool(_URGENTE.search(str(texto or "")))


def espera(cfg, texto, botones=None, efimero=False, urgente=None, cuando=None):
    """True si este aviso puede esperar (no se manda la notificación; se queda en la app). urgente=True lo manda
    siempre; urgente=False lo deja esperar aunque el texto suene urgente; None: se decide por lo que trae."""
    if urgente or botones or efimero:
        return False
    if urgente is None and parece_urgente(texto):
        return False
    return ahora(cfg, cuando)
