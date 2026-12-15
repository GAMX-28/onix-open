"""Tu reflejo, la parte que piensa: con los números y los recortes que ya filtró la nube (nube/reflejo.py), el
modelo escribe «Lo que se nota» y las cuatro D. Aquí no se lee ningún evento: solo llega lo que la nube dejó pasar,
y de eso solo se usan las llaves de `_PERMITIDAS`.

Las cuatro D son el marco 4D de AI Fluency de Anthropic (Delegación, Descripción, Discernimiento y Diligencia)."""
import json
import logging
import re

log = logging.getLogger("onix")

_PERMITIDAS = ("periodo", "ordenes", "dias_activos", "hora_pico", "dia_mas_activo", "racha", "canales",
               "resueltas_sin_modelo_pct", "temas", "palabras_por_orden", "ordenes_que_corrigen",
               "ordenes_que_piden_revisar", "repetidas", "ejemplos")

SISTEMA = """Escribes observaciones cortas sobre cómo una persona usa su asistente de voz, a partir de un resumen \
de números y unos cuantos ejemplos recortados de lo que pidió. Reglas:
- Español de México, frases cortas y concretas, como las diría un amigo que pone atención. Nada de frases de folleto.
- Háblale de tú a la persona («Pides…», «Sueles…»). El asistente no habla de sí mismo: nada de «yo», «noté», «me pides».
- Son observaciones, no calificaciones: sin puntos, sin niveles, sin porcentajes en la frase, sin regaños ni halagos.
- Nada de «siempre» ni «nunca»: di «casi siempre», «pocas veces», «en este periodo».
- Cada observación lleva un ejemplo concreto sacado SOLO de los datos (una orden entre «», o un dato). Si no hay \
ejemplo que la sostenga, deja el ejemplo vacío. No inventes órdenes, nombres ni temas que no vengan.
- No adivines cosas de salud, dinero, ánimo ni relaciones.
Contesta SOLO con JSON, sin texto alrededor:
{"se_nota": [{"t": "observación", "ejemplo": "..."}],
 "cuatro_d": {"delegacion": {"t": "...", "ejemplo": "..."}, "descripcion": {"t": "...", "ejemplo": "..."},
              "discernimiento": {"t": "...", "ejemplo": "..."}, "diligencia": {"t": "...", "ejemplo": "..."}}}
se_nota trae de 3 a 5. Las cuatro D: delegacion = qué decide dejarle y qué no; descripcion = qué tan claro pide;
discernimiento = cómo juzga lo que le contestan (corrige, pide otra versión); diligencia = cómo se hace responsable
de lo que hace con eso (revisa antes de mandar, confirma datos). Cada «t» de máximo 160 letras."""


def modelo(cfg, es_dueno=None):
    """Con qué modelo se escribe el reflejo. Lo decide la misma función que reparte los modelos de los trabajos
    (programador.modelos): clientes e invitados solo Sonnet o Haiku, aunque su config diga otra cosa."""
    from . import programador as PG
    dueno = PG.es_dueno() if es_dueno is None else es_dueno
    m = PG.modelos(cfg, None, dueno)
    if not dueno:
        m = PG.para_cliente(m)
    return m["mecanico"]


def _solo_permitido(datos):
    return {k: datos[k] for k in _PERMITIDAS if isinstance(datos, dict) and k in datos}


def _json_de(texto):
    m = re.search(r"\{.*\}", str(texto or ""), re.S)
    if not m:
        return None
    try:
        j = json.loads(m.group(0))
    except ValueError:
        return None
    return j if isinstance(j, dict) else None


def observar(jarvis, cfg, datos, es_dueno=None):
    """{"ok": True, "se_nota": [...], "cuatro_d": {...}} o {"ok": False, "error": ...}. La nube vuelve a filtrar lo
    que salga de aquí y, si no sirve, usa sus reglas: esto puede fallar sin que la pantalla se quede vacía."""
    limpio = _solo_permitido(datos)
    if not limpio.get("ordenes"):
        return {"ok": False, "error": "sin órdenes"}
    if jarvis is None:
        return {"ok": False, "error": "sin cerebro"}
    try:
        texto = jarvis.redactar("Resumen del periodo:\n" + json.dumps(limpio, ensure_ascii=False), SISTEMA,
                                modelo=modelo(cfg, es_dueno), timeout=120)
    except Exception as e:
        log.warning("Reflejo: %s", e.__class__.__name__)
        return {"ok": False, "error": "falló"}
    j = _json_de(texto)
    if not j:
        return {"ok": False, "error": "sin respuesta"}
    return {"ok": True, "se_nota": j.get("se_nota") or [], "cuatro_d": j.get("cuatro_d") or {}}
