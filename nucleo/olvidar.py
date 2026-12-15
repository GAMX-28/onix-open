"""Borrar memoria desde la app: «Olvidar los últimos 10 mensajes» y «Borrar toda su memoria».

Llegan como órdenes especiales por /app/orden (como «__borrar_platica__») y las hace la Ónix que recibe la orden.
- Los últimos 10: salen de la bitácora de la plática (platica.jsonl) y el cerebro empieza sesión nueva, así ya no
  los tiene en la cabeza.
- Toda: lo que le pediste recordar (memoria.md, también en tu nube y tus otras compus) y toda la plática. No toca
  grabaciones, notas, contactos, ajustes ni archivos.
"""
import logging

log = logging.getLogger("onix")

OLVIDAR_10 = "__olvidar_10__"
BORRAR_MEMORIA = "__borrar_memoria__"
ORDENES = (OLVIDAR_10, BORRAR_MEMORIA)
CUANTOS = 10


def _sesion_nueva(cerebro):
    j = getattr(cerebro, "jarvis", None)
    if j:
        j._borrar = True


def aplicar(cerebro, que):
    """Hace el borrado y lo dice en la isla. Regresa lo que se le contesta a la app."""
    texto = _aplicar(cerebro, que)
    if texto:
        try:
            cerebro.estado("feliz", texto)
        except Exception:
            pass
    return texto


def _aplicar(cerebro, que):
    from nucleo import memoria as ME
    from nucleo import platica as PL
    if que == OLVIDAR_10:
        n = PL.quitar_ultimos(CUANTOS)
        _sesion_nueva(cerebro)
        log.info("Memoria: olvidé los últimos %d mensajes", n)
        return f"Listo, ya olvidé los últimos {n} mensajes." if n else "No había mensajes que olvidar."
    if que == BORRAR_MEMORIA:
        cosas = ME.borrar_todo()
        PL.borrar_todo()
        _sesion_nueva(cerebro)
        log.info("Memoria: la borré toda (%d cosas guardadas y la plática)", cosas)
        return "Listo, empecé de cero: ya no me acuerdo de lo que me pediste recordar ni de nuestras pláticas."
    return ""
