"""Lo que cada quien prende o apaga de Ónix (Ajustes > Módulos, en el cel o en la PC).

Ónix trae cosas que no le sirven a todos: la escuela (Canvas), un negocio con cotizaciones,
Claude Code para programadores. Cada una es un módulo: si está apagado, no sale en los ajustes ni en el menú de
la app, el cerebro ni se entera de que existe (no gasta en su descripción) y sus avisos no corren.

En el texto del cerebro, lo de un módulo va entre [[nombre]] y [[/nombre]]; filtrar() lo quita si está apagado.
"""
import re

# nombre: (cómo se llama en los ajustes, qué hace, prendido de fábrica)
MODULOS = {
    "grabaciones": ("Grabar clases y juntas", "Graba, transcribe, separa quién habló y te arma resumen, mapa, "
                    "repaso y pendientes.", True),
    "escuela": ("Escuela", "Tus entregas de Canvas con su plan, avisos un día antes, el plan de la semana y el "
                "repaso antes del examen.", False),
    "negocio": ("Mi negocio", "Prospectos y clientes por etapa, cotizaciones en PDF con tu logo y seguimientos.",
                False),
    "programador": ("Claude Code", "Abre Claude Code en tus proyectos, te avisa cuando termina y te pide los "
                    "permisos en la isla o en la app.", False),
    "compras": ("Compras y reservas", "Llega hasta la pantalla de pago en la página y te avisa para que pagues tú.",
                True),
    "pedidos": ("Pedidos y precios", "Sigue tus paquetes leyendo tu correo y te avisa si baja un precio.", True),
    "llamadas": ("Llamadas por teléfono", "Ónix llama por ti para pedir comida, hacer citas o preguntar algo, y te "
                 "cuenta cómo salió; antes de marcar te pregunta «¿Le marco?». También contesta tu número y te pasa el recado.", True),
    "pin": ("Ónix Pin", "El aparato que te pegas en la ropa: le hablas, graba tus clases y te enseña tus cosas en su "
            "pantalla.", False),
}

# herramientas del cerebro que solo existen con su módulo prendido
HERRAMIENTAS = {
    "escuela": {"tareas_tec", "entregas_tec", "plan_semana"},
    "negocio": {"gamz"},
    "programador": {"claude_en_proyecto", "terminal_proyecto", "claude_code", "programar", "trabajo_programa", "programa_nota"},
    "compras": {"compra"},
    "pedidos": {"pedidos", "precio"},
    "grabaciones": {"grabar_clase", "grabaciones"},
    "llamadas": {"llamada_telefono"},
}


def activo(cfg, nombre):
    m = (cfg or {}).get("modulos") or {}
    if nombre in m:
        return bool(m[nombre])
    return MODULOS.get(nombre, ("", "", True))[2]


def todos(cfg):
    """{nombre: {"nombre", "desc", "activo"}} para los ajustes."""
    return {k: {"nombre": n, "desc": d, "activo": activo(cfg, k)} for k, (n, d, _) in MODULOS.items()}


def herramienta_permitida(cfg, nombre):
    for mod, nombres in HERRAMIENTAS.items():
        if nombre in nombres and not activo(cfg, mod):
            return False
    return True


_BLOQUE = re.compile(r"\[\[(\w+)\]\](.*?)\[\[/\1\]\]", re.S)


def filtrar(texto, cfg):
    """Quita del texto lo de los módulos apagados y deja lo de los prendidos (sin las marcas)."""
    def uno(m):
        return m.group(2) if activo(cfg, m.group(1)) else ""
    anterior = None
    while anterior != texto:                    # por si hay bloques dentro de bloques
        anterior, texto = texto, _BLOQUE.sub(uno, texto)
    return re.sub(r"\n{3,}", "\n\n", texto)


if __name__ == "__main__":
    cfg = {"modulos": {"escuela": True}}
    t = "a\n[[escuela]]- canvas\n[[/escuela]][[negocio]]- gamz\n[[/negocio]]b"
    assert filtrar(t, cfg) == "a\n- canvas\nb", repr(filtrar(t, cfg))
    assert activo({}, "grabaciones") and not activo({}, "negocio")
    assert not herramienta_permitida({}, "gamz") and herramienta_permitida({}, "clima")
    print("ok")
