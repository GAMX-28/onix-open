"""Quién es el dueño de este Ónix, para los textos que van a Claude (apuntes, quiz, corrector, preguntas).

Antes decían "Alex, estudiante del Tec" fijo. Ahora salen de los ajustes (Ajustes > Tú, o la bienvenida):
usuario (cómo te llamas) y sobre_mi (una frase de quién eres: "estudiante de Medicina en la UNAM", "contadora con
despacho propio"). En los textos se escribe «USUARIO» o «USUARIO_LARGO» y p() los cambia al usarse.
"""
import json
import time

_cache = {"t": 0.0, "cfg": {}}


def _cfg():
    if time.time() - _cache["t"] > 20:
        try:
            from . import acciones as A
            _cache["cfg"] = {**A.cargar_json("config.defaults.json", {}), **A.cargar_json("config.json", {})}
        except Exception:
            pass
        _cache["t"] = time.time()
    return _cache["cfg"]


def nombre(cfg=None):
    return (str((cfg or _cfg()).get("usuario") or "")).strip() or "el usuario"


def largo(cfg=None):
    cfg = cfg or _cfg()
    sobre = str(cfg.get("sobre_mi") or "").strip().rstrip(".")
    return f"{nombre(cfg)} ({sobre})" if sobre else nombre(cfg)


def p(texto, cfg=None):
    """Pone el nombre (y quién es) donde el texto dice «USUARIO» / «USUARIO_LARGO»."""
    if not isinstance(texto, str):
        return texto
    return texto.replace("«USUARIO_LARGO»", largo(cfg)).replace("«USUARIO»", nombre(cfg))


def olvidar():
    """Después de cambiar tu nombre en los ajustes: que lo tome ya."""
    _cache["t"] = 0.0


if __name__ == "__main__":
    c = {"usuario": "Ana", "sobre_mi": "estudiante de Medicina."}
    assert p("Apuntes de «USUARIO_LARGO», «USUARIO» marcó", c) == "Apuntes de Ana (estudiante de Medicina), Ana marcó"
    assert p("«USUARIO»", {"usuario": ""}) == "el usuario"
    print("ok", json.dumps(largo(c), ensure_ascii=False))
