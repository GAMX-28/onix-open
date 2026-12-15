"""WhatsApp desde la nube: con WhatsApp Web en el Chromium del servidor (la extensión de Ónix lo maneja).

En tu PC Ónix usa la app de WhatsApp de Windows; en la nube no hay, así que abre web.whatsapp.com en una pestaña
propia. La sesión se inicia una vez escaneando el QR desde el escritorio remoto, y se queda.
Solo hace lo que le pides (mandar un mensaje, leer un chat): nada de mensajes masivos ni automáticos.
"""
import asyncio
import logging
import re

from nucleo import acciones as A

log = logging.getLogger("onix")

SIN_SESION = ("WhatsApp Web no tiene sesión en la nube. Entra al escritorio (http://<IP de tu nube>:6080/vnc.html), "
              "abre web.whatsapp.com en Chromium y escanea el QR con tu cel (WhatsApp > Dispositivos vinculados).")


def _extension(accion, **kw):
    from nucleo.navegador import NAV
    NAV._arrancar()
    NAV._listo.wait(10)
    futuro = asyncio.run_coroutine_threadsafe(NAV._hacer(accion, **kw), NAV.loop)
    return futuro.result(timeout=120) or {}


def _numero(contacto):
    c = A.buscar_contacto(contacto or "")
    if not c:
        return None, None
    nombre, numero = c
    return nombre, re.sub(r"\D", "", str(numero))


def enviar(contacto, texto):
    nombre, numero = _numero(contacto)
    if not numero:
        return f"No tengo a {contacto} en tus contactos, agrégalo en contactos.json"
    if not (texto or "").strip():
        return f"¿Qué le digo a {nombre}?"
    try:
        r = _extension("wa_enviar", numero=numero, texto=texto)
    except Exception as e:
        log.warning("WhatsApp Web, enviar: %s", e)
        return f"No pude abrir WhatsApp Web para mandarle a {nombre}"
    estado = r.get("estado")
    log.info("WhatsApp Web a %s: %s", nombre, estado)
    if estado == "login":
        return SIN_SESION
    if estado == "invalido":
        return f"WhatsApp dice que el número de {nombre} no es válido; revísalo en contactos.json"
    if estado == "enviado":
        return f"Mensaje enviado a {nombre}"
    if estado == "sin_confirmar":
        return f"Le dejé el mensaje escrito a {nombre} en WhatsApp Web pero no pude confirmar que se mandó"
    return f"WhatsApp Web no cargó el chat de {nombre}; intenta otra vez en un momento"


def leer(contacto=""):
    numero, nombre = None, None
    if contacto:
        nombre, numero = _numero(contacto)
        if not numero:
            return f"No tengo a {contacto} en tus contactos"
    try:
        r = _extension("wa_leer", numero=numero or "", n=15)
    except Exception as e:
        log.warning("WhatsApp Web, leer: %s", e)
        return "No pude abrir WhatsApp Web"
    if r.get("estado") == "login":
        return SIN_SESION
    if numero:
        chat = r.get("chat") or {}
        msjs = chat.get("mensajes") or []
        if not msjs:
            return f"No vi mensajes en el chat de {nombre}"
        lineas = [re.sub(r"^\[([^\]]+)\]\s*", r"(\1) ", m).replace("\n", " ") for m in msjs]
        return f"Chat con {nombre}, lo más reciente al final:\n" + "\n".join("- " + x for x in lineas)
    lista = r.get("lista") or []
    if not lista:
        return "No pude leer tu lista de chats"
    return "Tus chats de WhatsApp, del más reciente (el número suelto es cuántos no has leído):\n" + \
        "\n".join("- " + x for x in lista)
