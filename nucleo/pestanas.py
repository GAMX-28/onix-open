"""Las pestañas de tu navegador (Chrome, Brave, Edge, Firefox, Opera, Vivaldi): "ve a mi pestaña de YouTube".

Las lee con UI Automation de Windows (lo mismo que usan los lectores de pantalla), sin extensiones y sin tocar
lo que tienes abierto. Solo recorre la barra de pestañas, no las páginas.
"""
import ctypes
import difflib
import logging
import re
import sys
import time
import unicodedata

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
NAVEGADORES = ("chrome", "brave", "msedge", "firefox", "opera", "vivaldi", "arc", "zen")
_SUFIJOS = re.compile(r"\s+[-–—]\s+(?:google chrome|brave|microsoft​? edge|mozilla firefox|opera|vivaldi)\s*$", re.I)


# Brave/Chrome le agregan cosas al nombre de la pestaña: "Uso de memoria de <título>: 175 MB",
# "<título> - Memory usage - 175 MB", "- Reproduciendo audio"...
_RUIDO = [re.compile(p, re.I) for p in (
    r"^(?:uso\s+de\s+memoria|memory\s+usage)(?:\s+(?:elevado|alto|high))?\s+(?:de|of|for)\s+",
    r"^(?:high\s+memory\s+usage)\s*(?:-|of|for)?\s*",
    r"\s*[:\-–]\s*(?:uso\s+de\s+memoria(?:\s+elevado)?|memory\s+usage)?\s*[:\-–]?\s*[\d.,]+\s*[KMG]B\s*$",
    r"\s+[-–]\s+(?:reproduciendo\s+audio|audio\s+playing|silenciad[oa]|muted|en\s+suspensi[oó]n|sleeping)\s*$",
    r"^\(\d+\)\s*")]


def _limpio(nombre):
    t = (nombre or "").strip()
    for _ in range(2):
        for p in _RUIDO:
            t = p.sub("", t).strip()
        t = _SUFIJOS.sub("", t).strip()
    return t or (nombre or "").strip()


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).split())


def _uia():
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U
    return U, comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)


def _pestanas_de(U, uia, hwnd, maximo=2500):
    """Recorre el árbol de la ventana del navegador sin meterse a las páginas (Document) y junta las pestañas."""
    caminante = uia.ControlViewWalker
    raiz = uia.ElementFromHandle(hwnd)
    cola, vistos, salida = [(raiz, 0)], 0, []
    while cola and vistos < maximo:
        el, prof = cola.pop(0)
        vistos += 1
        try:
            tipo = el.CurrentControlType
        except Exception:
            continue
        if tipo == U.UIA_TabItemControlTypeId:
            nombre = (el.CurrentName or "").strip()
            if nombre:
                salida.append((nombre, el))
            continue
        if tipo == U.UIA_DocumentControlTypeId or prof > 14:
            continue
        try:
            hijo = caminante.GetFirstChildElement(el)
        except Exception:
            hijo = None
        while hijo:
            cola.append((hijo, prof + 1))
            try:
                hijo = caminante.GetNextSiblingElement(hijo)
            except Exception:
                break
    return salida


def todas():
    """[(hwnd, exe, nombre de la pestaña, elemento)] de todas las ventanas de navegador abiertas."""
    if not ES_WINDOWS:
        return [], None
    from nucleo import controles as W
    U, uia = _uia()
    salida = []
    for hwnd, titulo, exe in W._ventanas_con_hwnd():
        if not any(exe.startswith(b) for b in NAVEGADORES):
            continue
        try:
            for nombre, el in _pestanas_de(U, uia, hwnd):
                salida.append((hwnd, exe, nombre, el))
        except Exception as e:
            log.debug("Pestañas de %s: %s", exe, e)
    return salida, U


def _puntaje(consulta, nombre):
    q, n = _n(consulta), _n(_limpio(nombre))
    if not q:
        return 0.0
    palabras = q.split()
    dentro = sum(1 for w in palabras if w in n.split() or (len(w) > 3 and w in n))
    if dentro == len(palabras):
        return 2.0 + (0.6 if n == q else 0.5 if n.endswith(q) else 0.3 if n.startswith(q) else 0)
    return dentro / len(palabras) + difflib.SequenceMatcher(None, q, n).ratio() * 0.5


def _titulo(hwnd):
    u = ctypes.windll.user32
    largo = u.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(largo + 1)
    u.GetWindowTextW(hwnd, buf, largo + 1)
    return buf.value


def _ya_esta(hwnd, nombre):
    """El título de la ventana del navegador es el de la pestaña activa."""
    t, n = _n(_titulo(hwnd)), _n(_limpio(nombre))
    return bool(n) and (t.startswith(n[:40]) or n[:40] in t)


def _seleccionada(U, el):
    """True/False si la pestaña dice si está activa (SelectionItem), None si no lo dice."""
    try:
        p = el.GetCurrentPattern(U.UIA_SelectionItemPatternId)
        if p:
            return bool(p.QueryInterface(U.IUIAutomationSelectionItemPattern).CurrentIsSelected)
    except Exception:
        pass
    return None


def _quedo(U, hwnd, nombre, el, espera=1.2):
    """¿Ya está activa? Espera un poco: una pestaña dormida tarda en despertar (y mientras su título es la URL)."""
    fin = time.time() + espera
    while True:
        if _seleccionada(U, el) or _ya_esta(hwnd, nombre):
            return True
        if time.time() >= fin:
            return False
        time.sleep(0.15)


def _por_teclado(indice, total):
    """Ctrl+1..8 van a esa pestaña y Ctrl+9 a la última (Chrome, Brave, Edge, Firefox). Sin mouse: nada de clics
    que caigan donde no es."""
    from nucleo import acciones as A
    if indice < 8:
        A.combinacion([0x11, 0x31 + indice])
        return
    desde_final = total - 1 - indice
    A.combinacion([0x11, 0x39])                    # la última
    for _ in range(min(desde_final, 60)):
        time.sleep(0.03)
        A.combinacion([0x11, 0x10, 0x09])          # Ctrl+Shift+Tab: una a la izquierda


def _activar(U, hwnd, nombre, el, indice, total):
    from nucleo import controles as W
    W._al_frente(hwnd)
    if _seleccionada(U, el) or _ya_esta(hwnd, nombre):
        return "ya estaba"
    intentos = []
    try:
        p = el.GetCurrentPattern(U.UIA_SelectionItemPatternId)
        if p:
            intentos.append(("select", lambda: p.QueryInterface(U.IUIAutomationSelectionItemPattern).Select()))
    except Exception:
        pass
    intentos.append(("teclado", lambda: _por_teclado(indice, total)))
    for como, intento in intentos:
        try:
            intento()
        except Exception as e:
            log.info("Pestaña: %s falló (%s)", como, e)
            continue
        if _quedo(U, hwnd, nombre, el):
            log.info("Pestaña activada con %s", como)
            return como
        log.info("Pestaña: %s no la activó (título ahora: %s)", como, _titulo(hwnd)[:80])
    return None


def ir(consulta, cerrar=False, cual=""):
    """Te lleva a la pestaña que más se parece (cual="ultima" si hay varias y quieres la de más a la derecha) y
    la cierra si cerrar=True. Regresa la frase para el usuario."""
    if not ES_WINDOWS:
        return f"(iría a la pestaña de {consulta})"
    t0 = time.time()
    lista, U = todas()
    log.info("Pestañas: %d en %d ventanas (%.1f s): %s", len(lista), len({h for h, *_ in lista}), time.time() - t0,
             " | ".join(_limpio(n)[:45] for _, _, n, _ in lista[:20]))
    if not lista:
        return "No veo pestañas abiertas en tu navegador"
    puntos = [(_puntaje(consulta, n), i) for i, (_, _, n, _) in enumerate(lista)]
    mejor = max(p for p, _ in puntos)
    if mejor < 0.9:
        return f"No veo una pestaña de {consulta}"
    candidatas = [i for p, i in puntos if p >= mejor - 0.01]
    i = candidatas[-1] if cual.startswith("ult") else candidatas[0]
    hwnd, exe, nombre, el = lista[i]
    de_su_ventana = [k for k, (h, *_) in enumerate(lista) if h == hwnd]
    indice, total = de_su_ventana.index(i), len(de_su_ventana)
    limpio = _limpio(nombre)[:60]
    log.info("Pestaña elegida: %s (la %d de %d en su ventana)", nombre[:70], indice + 1, total)
    if not _activar(U, hwnd, nombre, el, indice, total):
        return f"Encontré «{limpio}» pero no pude cambiarme a ella"
    if cerrar:
        from nucleo import acciones as A
        A.combinacion([0x11, 0x57])            # Ctrl+W
        return f"Cerré «{limpio}»"
    otra = f" (tienes {len(candidatas)} parecidas)" if len(candidatas) > 1 else ""
    return f"Listo, «{limpio}»{otra}"


def listar():
    if not ES_WINDOWS:
        return "(pestañas)"
    lista, _ = todas()
    if not lista:
        return "No veo pestañas abiertas en tu navegador"
    nombres = [_limpio(n)[:50] for _, _, n, _ in lista]
    return f"Tienes {len(nombres)} pestañas: " + "; ".join(nombres[:15]) + (" y más" if len(nombres) > 15 else "")
