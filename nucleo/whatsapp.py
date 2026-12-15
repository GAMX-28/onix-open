"""WhatsApp sin abrir WhatsApp: lo que te dijeron (de las notificaciones de Windows que Ónix ya lee) y los
archivos que te mandaron (los que WhatsApp de escritorio ya bajó a tu PC).

WhatsApp no deja que otro programa descargue por ti: un archivo existe en tu PC cuando le das descargar (o
lo abres) en el chat. De ahí Ónix lo encuentra solo, aunque no sepas dónde lo guardó.
"""
import difflib
import glob
import os
import re
import time
import unicodedata
from pathlib import Path

EXTENSIONES = ("pdf", "docx", "doc", "xlsx", "xls", "pptx", "ppt", "txt", "csv", "zip", "rar", "png", "jpg", "jpeg",
               "heic", "mp4", "mp3", "ogg", "opus", "m4a", "odt", "rtf", "py", "ipynb")
_ARCHIVO = re.compile(r"([\w\-.() ,áéíóúñÁÉÍÓÚÑ]+?\.(?:%s))\b" % "|".join(EXTENSIONES), re.I)
_A_MEDIAS = (".tmp", ".crdownload", ".part", ".partial", ".download")


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def es_de(nombre_notif, contacto):
    """¿La notificación (título "Rodrigo Ruiz" o "Grupo de la tarea") es de ese contacto?"""
    a, b = _n(nombre_notif), _n(contacto)
    if not b:
        return True
    if b in a or a in b:
        return True
    if a and a.split()[0] == b.split()[0]:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.7


def mensajes(recientes, contacto=""):
    """Las notificaciones de WhatsApp (de ese contacto si lo dices), las más nuevas al final."""
    return [n for n in recientes if n.get("app") == "WhatsApp" and es_de(n.get("titulo", ""), contacto)]


def hace(t):
    s = max(0, time.time() - t)
    if s < 90:
        return "hace un momento"
    if s < 3600:
        return f"hace {int(s // 60)} min"
    return f"hace {int(s // 3600)} h"


def resumen(lista, contacto=""):
    if not lista:
        quien = f"de {contacto} " if contacto else ""
        return (f"No me ha llegado nada {quien}por WhatsApp desde que abrí. Solo veo lo que te llega como "
                f"notificación (si tenías WhatsApp abierto en ese chat, Windows no la muestra)")
    ult = lista[-4:]
    if contacto:
        textos = "; ".join(n["texto"] or n["titulo"] for n in ult)
        return f"{ult[-1]['titulo']} te dijo ({hace(ult[-1]['t'])}): {textos}"
    partes = [f"{n['titulo']}: {n['texto']}" for n in ult]
    return "Lo último de WhatsApp: " + "; ".join(reversed(partes))


def nombre_de_archivo(lista):
    """(nombre del archivo más nuevo que se menciona en esas notificaciones, quién lo mandó) o (None, None)."""
    for n in reversed(lista):
        m = _ARCHIVO.search(f"{n.get('texto', '')} {n.get('titulo', '')}")
        if m:
            return m.group(1).strip(" ,"), n.get("titulo", "")
    return None, None


def carpetas():
    """Donde quedan los archivos de WhatsApp: su carpeta interna (app de la Store) y tus Descargas."""
    salida = []
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        for patron in (r"Packages\*WhatsApp*\LocalState\shared\transfers", r"Packages\*WhatsApp*\LocalState"):
            salida += [Path(p) for p in glob.glob(os.path.join(local, patron))]
    from nucleo import acciones as A
    descargas = A.carpetas_usuario().get("Descargas")
    if descargas:
        salida.append(Path(descargas))
    vistos, unicas = set(), []
    for c in salida:
        if c.is_dir() and str(c).lower() not in vistos:
            vistos.add(str(c).lower())
            unicas.append(c)
    return unicas


def _archivos(carpeta, desde, profundidad=4):
    base = len(carpeta.parts)
    for raiz, dirs, nombres in os.walk(carpeta):
        if len(Path(raiz).parts) - base >= profundidad:
            dirs[:] = []
        for nombre in nombres:
            if nombre.lower().endswith(_A_MEDIAS) or "." not in nombre:
                continue
            if nombre.rsplit(".", 1)[-1].lower() not in EXTENSIONES:
                continue
            ruta = Path(raiz) / nombre
            try:
                t = ruta.stat().st_mtime
            except OSError:
                continue
            if t >= desde:
                yield t, ruta


def buscar(nombre=None, horas=48):
    """El archivo que te mandaron: por su nombre si lo sé, si no el más nuevo. Regresa Path o None."""
    desde = time.time() - horas * 3600
    candidatos = []
    for c in carpetas():
        candidatos += list(_archivos(c, desde))
    if not candidatos:
        return None
    candidatos.sort(reverse=True)
    if nombre:
        q = _n(Path(nombre).stem)
        for _, ruta in candidatos:
            if q and (q in _n(ruta.stem) or _n(ruta.stem) in q):
                return ruta
        parecido = max(candidatos, key=lambda x: difflib.SequenceMatcher(None, q, _n(x[1].stem)).ratio())
        if difflib.SequenceMatcher(None, q, _n(parecido[1].stem)).ratio() >= 0.75:
            return parecido[1]
        return None
    return candidatos[0][1]
