"""Límite de gasto del agente y la Actividad de tu cuenta.

- Pagos: Ónix deja las compras listas y tú pagas. Si alguna vez va a dar clic en «Pagar», «Realizar pedido»,
  «Place order»… eso SIEMPRE pregunta. Arriba de tu límite (Ajustes › Compras › «Aprobar desde el cel arriba de»,
  0 = siempre) o si no se sabe el monto, solo se aprueba desde la app de tu cel: ni la isla, ni el Pin, ni la voz
  (alguien junto a tu compu o una página con órdenes escondidas no te puede sacar el dinero).
- Actividad: lo que hizo el agente que tiene efecto afuera (correo, WhatsApp, llamada, compra, archivo) se anota en
  tu nube (Ajustes › Actividad). La compu solo puede AGREGAR; la nube tapa correos, teléfonos y números largos.
"""
import json
import logging
import re
import threading
import time
import urllib.request

log = logging.getLogger("onix")

_PAGO = re.compile(
    r"\b(pagar|paga(r)? ahora|pago seguro|pay( now)?|place (your )?order|comprar (ahora|ya)|finalizar (la )?compra|"
    r"confirmar (la )?(compra|pedido|pago|orden)|realizar (el )?(pedido|pago)|completar (la )?(compra|pedido|pago)|"
    r"checkout|buy now|submit order|proceder al pago|hacer (el )?pedido|enviar pedido|transferir|retirar)\b", re.I)


# «Comprar» solo, o «Comprar ahora», es pagar; «Comprar boletos» o «Comprar entradas» es el botón que ABRE la compra
# (horarios, asientos) y no cobra nada. Antes contaba como pago y pedía permiso desde el cel en cada película.
_COMPRAR_SOLO = re.compile(r"^\W*comprar\W*$", re.I)


def _es_pago_txt(*textos):
    return any(_PAGO.search(t) or _COMPRAR_SOLO.match(t) for t in (str(x or "").strip() for x in textos) if t)


def es_pago(args, nav=None):
    """¿Esta acción del navegador le da clic (o Enter) a un botón de pagar?"""
    a = args or {}
    accion = str(a.get("accion") or "")
    if accion == "clic_texto":
        return _es_pago_txt(a.get("texto"))
    if accion in ("clic", "escribir") and nav is not None:
        try:
            n = int(a.get("n"))
        except (TypeError, ValueError):
            return False
        e = (getattr(nav, "elementos", {}) or {}).get(n) or {}
        if accion == "escribir" and not a.get("enter"):
            return False
        return _es_pago_txt(*(e.get(k) for k in ("txt", "texto", "nombre", "valor")))
    return False


def limite(cfg):
    try:
        return max(0.0, float(str(((cfg or {}).get("compras") or {}).get("aprobar_cel_desde") or 0).replace(",", "").replace("$", "")))
    except ValueError:
        return 0.0


def monto_reciente(minutos=30):
    """El total de la compra que Ónix dejó lista hace poco (compra › lista), o None si no hay."""
    try:
        from nucleo import compras as CO
        pend = [x for x in CO._filas() if x.get("estado") == "por_pagar" and time.time() - x.get("t", 0) < minutos * 60]
        return float(pend[-1]["monto"]) if pend else None
    except Exception:
        return None


def solo_desde_el_cel(cfg, monto=None):
    """Arriba del límite, sin monto conocido o con límite 0: el «sí» solo vale si llega desde la app del cel."""
    lim = limite(cfg)
    return monto is None or monto <= 0 or lim <= 0 or monto > lim


def descripcion_pago(args, nav=None, monto=None):
    url = str(getattr(nav, "url", "") or "")
    sitio = url.split("/")[2] if "//" in url else "la página"
    total = f" de ${monto:,.2f}" if monto else ""
    return f"Dar clic en pagar{total} en {sitio}"


# ------------------------------------------------------------------ Actividad
_EFECTO = {"correo_mandar": "correo", "whatsapp_mensaje": "whatsapp", "whatsapp_audio": "whatsapp",
           "whatsapp_archivo": "whatsapp", "whatsapp_llamar": "llamada", "llamada_telefono": "llamada",
           "compra": "compra", "enviar_archivo": "archivo"}


def tipo_de(corto, args):
    t = _EFECTO.get(corto)
    if corto == "compra" and str((args or {}).get("accion") or "") != "lista":
        return None
    if corto == "navegar" and es_pago(args):
        return "pago"
    return t


def anotar(cfg, tipo, texto):
    """A la nube, sin esperar (si no hay nube, no pasa nada). La nube tapa los datos sensibles."""
    try:
        from nucleo import celular as CEL
        url, token = CEL._nube(cfg or {})
    except Exception:
        return
    if not url or not token:
        return

    def ir():
        try:
            from nucleo import nube_segura as NS
            req = urllib.request.Request(url.rstrip("/") + "/api/actividad",
                                         json.dumps({"tipo": tipo, "texto": str(texto)[:300]}).encode("utf-8"),
                                         method="POST", headers={"Content-Type": "application/json",
                                                                 "Authorization": f"Bearer {token}"})
            with NS.abrir(req, timeout=10) as r:
                r.read()
        except Exception as e:
            log.debug("Actividad: no salió (%s)", e.__class__.__name__)
    threading.Thread(target=ir, daemon=True).start()
