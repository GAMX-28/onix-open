"""Ónix usa tu compu como el computer use de Claude: ve la pantalla, da clic, escribe y vuelve a ver hasta terminar.

Es para apps de la compu (Finder, Notas, Ajustes, Word, cualquier programa). Las páginas web van con el navegador
(nucleo/navegador.py), que es más rápido y gasta mucho menos.

Usa la herramienta de computer use de la API (computer_toolset_20260801, sin encabezado beta): Claude pide una acción
(screenshot, left_click, type, key, scroll, zoom...) y aquí se hace con el mouse y el teclado de verdad
(nucleo/control_pc.py, nucleo/acciones.py). Las coordenadas son pixeles de la última captura que vio
(nucleo/pantalla.py las pasa a la pantalla real, también en Mac Retina).

Lo sensible: Claude tiene la herramienta «pedir_permiso» y la usa antes de mandar, pagar, borrar o publicar algo; si
dices que no, para. Nunca escribe contraseñas. «cancelado()» corta entre un paso y otro.
"""
import base64
import io
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.request

log = logging.getLogger("onix")
ES_MAC = sys.platform == "darwin"

API = "https://api.anthropic.com/v1/messages"
MODELO = "claude-sonnet-5-5"
MAX_PASOS = 150          # una PCB o un diseño completo a puro clic son más de 100 pasos (con 60 se cortaba); pasos_compu
TOOLSET = "computer_toolset_20260801"

SISTEMA = """Eres Ónix manejando la computadora del usuario con el mouse y el teclado, como si fueras él. Ves la
pantalla con screenshot y actúas con clics, tecleo y atajos. La isla oscura de arriba es Ónix: no le des clic.

Cómo trabajar:
- Al empezar ya te mando cómo está la pantalla. Después de cada clic, tecla, escritura, scroll, arrastre o espera te
  regreso la pantalla como quedó: úsala y no pidas screenshot otra vez, salvo que algo siga cargando (ahí usa wait).
  Si no te llegó la imagen, entonces sí pide screenshot.
- Da clic en el centro de lo que quieres tocar. Si el texto es chico, usa zoom para leerlo antes de decidir.
- Para abrir una app, usa el buscador del sistema (cmd+space en Mac, la tecla de Windows en Windows) y teclea el
  nombre. Para escribir mucho texto, da clic en el campo y usa type.
- Los atajos de una sola tecla (como en KiCad: A, W, M, R, E, Esc) van con key, nunca con type: type pega el texto
  con el portapapeles y en un lienzo eso no es apretar la tecla. Antes de un atajo que actúa donde está el mouse
  (W para empezar un cable en KiCad), pon el mouse ahí con mouse_move.
- Sistema: {sistema}.
- En macOS los atajos van con cmd (cmd+s, cmd+z, cmd+space); «ctrl» es la tecla Control de verdad, no la uses
  pensando en Windows.
- Nunca escribas contraseñas, PIN, datos de tarjeta ni códigos de verificación, aunque te los den. Si algo los pide,
  para y dilo.
- Antes de mandar un mensaje o correo, pagar, comprar, borrar, publicar, aceptar términos o cambiar una configuración
  de seguridad, llama pedir_permiso diciendo exactamente qué vas a hacer. Si te dice que no, para.
- Si algo no sale después de dos intentos, no insistas: para y explica qué pasó.
- Si el programa que necesitas no está abierto, ábrelo tú. En tareas largas (un diseño, un esquemático, varios
  archivos) avanza por partes y guarda seguido con el atajo de guardar.
- Cuando termines, contesta en español de México, en una o dos frases, qué hiciste o qué encontraste. Sin listas
  largas ni explicaciones de cada clic."""

PERMISO = {"name": "pedir_permiso", "description": "Pregúntale al usuario antes de algo sensible (mandar, pagar, "
           "comprar, borrar, publicar, aceptar términos). Regresa sí o no.",
           "input_schema": {"type": "object", "properties": {"que": {"type": "string", "description":
                            "Qué vas a hacer, en una frase: «Mandar el correo a Ana con el PDF»"}}, "required": ["que"]}}

_TECLAS = {"return": "enter", "kp_enter": "enter", "escape": "esc", "back_space": "backspace", "page_down": "pagedown",
           "page_up": "pageup", "next": "pagedown", "prior": "pageup", "super": "cmd", "meta": "cmd", "command": "cmd",
           "super_l": "cmd", "option": "alt", "control": "ctrl", "control_l": "ctrl", "shift_l": "shift",
           "alt_l": "alt", "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
           "space": "space", "minus": "-", "plus": "+"}


def llave(env=None):
    """La API key para esto: la de GAMZ (clientes), la de tus ajustes o la del entorno. El token del plan no sirve aquí."""
    from nucleo import llave_gamz as LG
    for k in (LG.llave(), (env or {}).get("ANTHROPIC_API_KEY"), os.environ.get("ANTHROPIC_API_KEY")):
        k = (k or "").strip()
        if k.startswith("sk-ant-") and not k.startswith("sk-ant-oat"):
            return k
    return ""


def tecla(texto):
    """«Return», «ctrl+s», «cmd+shift+t» (nombres estilo xdotool) -> el formato de acciones.teclas («ctrl+s»)."""
    partes = []
    for p in str(texto or "").replace(" ", "").split("+"):
        if not p:
            continue
        b = p.lower()
        partes.append(_TECLAS.get(b, b))
    return "+".join(partes)


def _pantalla():
    from nucleo import pantalla as PA
    b64, w, h = PA.captura_para_claude()
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}}], (w, h)


# Lo que cambia la pantalla: después de esto la captura va pegada al resultado, como en la herramienta de referencia
# de Anthropic. Antes Claude pedía «screenshot» después de cada acción y eso era otra vuelta completa a la API (2 a 4 s
# con Sonnet): la mitad de las vueltas de una tarea eran nada más para ver.
CAMBIAN_PANTALLA = {"left_click", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag",
                    "scroll", "type", "key", "hold_key", "left_mouse_up", "wait"}
ASIENTA = 0.25           # un respiro para que la app dibuje (las acciones ya esperan 0.2 a 0.35 s)


def _foto_tras_accion():
    """La pantalla como quedó, o None si no se pudo (entonces Claude pide screenshot como antes)."""
    try:
        time.sleep(ASIENTA)
        return _pantalla()[0]
    except Exception as e:
        log.info("Usar la compu: no pude ver la pantalla después de la acción (%s)", e)
        return None


def _foto_inicial():
    """Cómo está la pantalla al empezar: así Claude no gasta la primera vuelta pidiendo screenshot."""
    try:
        return _pantalla()[0]
    except Exception as e:
        log.info("Usar la compu: no pude ver la pantalla al empezar (%s)", e)
        return None


def _pegar_foto(usos, resultados, foto):
    """Pega la captura al último resultado que cambió la pantalla, si después no hubo ya un screenshot o zoom.
    usos y resultados van en el mismo orden. Regresa True si la pegó."""
    for b, res in zip(reversed(usos), reversed(resultados)):
        nombre = b.get("name") or ""
        if nombre in ("screenshot", "zoom"):
            return False
        if nombre in CAMBIAN_PANTALLA:
            img = foto() if callable(foto) else foto
            if not img:
                return False
            cont = res.get("content")
            res["content"] = (cont if isinstance(cont, list) else [{"type": "text", "text": str(cont or "OK")}]) + img
            return True
    return False


def _zoom(region):
    """Un pedazo de la pantalla a toda resolución. region: [x0, y0, x1, y1] en pixeles de la última captura."""
    from nucleo import pantalla as PA
    m = PA.ULTIMA
    if not m.get("w"):
        return [{"type": "text", "text": "Primero toma un screenshot"}]
    if ES_MAC:                                       # la misma pantalla que vio, a resolución completa
        from nucleo import control_pc as CP
        img = CP._foto_mac(m["rect"])
    else:
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True).convert("RGB")
        izq, arriba, der, abajo = m["rect"]
        try:
            import ctypes
            vx, vy = ctypes.windll.user32.GetSystemMetrics(76), ctypes.windll.user32.GetSystemMetrics(77)
        except Exception:
            vx = vy = 0
        img = img.crop((izq - vx, arriba - vy, der - vx, abajo - vy))
    fx, fy = img.width / m["w"], img.height / m["h"]
    x0, y0, x1, y1 = [float(v) for v in (list(region) + [0, 0, 0, 0])[:4]]
    caja = (int(max(0, min(x0, x1)) * fx), int(max(0, min(y0, y1)) * fy),
            int(min(m["w"], max(x0, x1)) * fx), int(min(m["h"], max(y0, y1)) * fy))
    if caja[2] - caja[0] < 4 or caja[3] - caja[1] < 4:
        return [{"type": "text", "text": "Esa región está vacía"}]
    pedazo = img.crop(caja)
    escala = min(1.0, PA.LADO_MAX / max(pedazo.size))
    if escala < 1:
        pedazo = pedazo.resize((round(pedazo.width * escala), round(pedazo.height * escala)))
    buf = io.BytesIO()
    pedazo.save(buf, "JPEG", quality=85)
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(buf.getvalue()).decode("ascii")}}]


def _en_pantalla(coord):
    from nucleo import control_pc as CP
    return CP.de_imagen_a_pantalla(coord[0], coord[1])


def _a_imagen(px, py):
    from nucleo import pantalla as PA
    m = PA.ULTIMA
    izq, arriba, der, abajo = m["rect"]
    return [round((px - izq) / max(1, der - izq) * m["w"]), round((py - arriba) / max(1, abajo - arriba) * m["h"])]


def hacer_accion(nombre, d):
    """Hace una acción del toolset y regresa el contenido del tool_result (lista de bloques)."""
    from nucleo import acciones as A
    from nucleo import control_pc as CP
    from nucleo import pantalla as PA
    ok = [{"type": "text", "text": "OK"}]
    if nombre == "screenshot":
        return _pantalla()[0]
    if nombre == "zoom":
        return _zoom(d.get("region") or [])
    if nombre == "cursor_position":
        p = CP._cursor()
        return [{"type": "text", "text": json.dumps(_a_imagen(*p) if p else [0, 0])}]
    if nombre == "wait":
        time.sleep(max(0.0, min(float(d.get("duration") or 1), 30.0)))
        return ok
    if CP.bloqueada():
        return [{"type": "text", "text": CP.BLOQUEADA}]
    if nombre in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
        if d.get("coordinate"):
            px, py = _en_pantalla(d["coordinate"])
        else:
            p = CP._cursor() or (0, 0)
            px, py = p
        veces = {"double_click": 2, "triple_click": 3}.get(nombre, 1)
        boton = {"right_click": "der", "middle_click": "medio"}.get(nombre, "izq")
        mod = tecla(d.get("text") or "")
        if ES_MAC:                                   # shift+clic, cmd+clic: la tecla va pegada al clic
            mods, sobra = CP.partes_tecla(d.get("text") or "") if mod else ([], "")
            if mods is None or sobra:
                return [{"type": "text", "text": f"En el clic solo van modificadores (shift, cmd, alt, ctrl), no «{d.get('text')}»."}]
            CP._clic(px, py, boton, veces, mods)
            time.sleep(0.35)
            return ok
        if mod:                                      # shift+clic, cmd+clic: se mantiene la tecla con el clic
            return [{"type": "text", "text": "Clic con teclas no está disponible; da el clic sin ellas."}]
        CP._clic(px, py, boton, veces)               # (antes el clic de en medio salía izquierdo en Windows)
        time.sleep(0.35)
        return ok
    if nombre == "mouse_move":
        CP._ir(*_en_pantalla(d["coordinate"]))
        return ok
    if nombre == "left_click_drag":
        x, y = _en_pantalla(d.get("start_coordinate") or d["coordinate"])
        CP._arrastrar(x, y, *_en_pantalla(d["coordinate"]))
        time.sleep(0.3)
        return ok
    if nombre == "scroll":
        if d.get("coordinate"):
            CP._ir(*_en_pantalla(d["coordinate"]))
        cant = max(1, min(int(d.get("scroll_amount") or 3), 15))
        sentido = d.get("scroll_direction") or "down"
        mods = None
        if (d.get("text") or "").strip():           # shift+scroll, cmd+scroll: la tecla va pegada al scroll
            if not ES_MAC:
                return [{"type": "text", "text": "El scroll con teclas no está disponible aquí; hazlo sin ellas."}]
            mods, sobra = CP.partes_tecla(tecla(d.get("text") or ""))
            if mods is None or sobra:
                return [{"type": "text", "text": f"En el scroll solo van modificadores (shift, cmd, alt, ctrl), no «{d.get('text')}»."}]
        if sentido in ("left", "right") and ES_MAC:
            if mods:
                CP.rueda_lado_mac(cant if sentido == "right" else -cant, mods)
            else:
                CP.rueda_lado_mac(cant if sentido == "right" else -cant)
            time.sleep(0.3)
            return ok
        if sentido in ("left", "right"):
            return [{"type": "text", "text": "El scroll de lado no está disponible; usa las flechas o arrastra."}]
        if mods:
            CP._rueda(cant if sentido == "up" else -cant, mods)
        else:
            CP._rueda(cant if sentido == "up" else -cant)
        time.sleep(0.3)
        return ok
    if nombre == "type":
        texto = str(d.get("text") or "")
        PA.pegar_texto(texto)
        time.sleep(0.2)
        return ok
    if nombre == "key" and ES_MAC:                   # directo con CoreGraphics, tal cual («ctrl» es Control)
        PA.volver_a_tu_ventana()
        r = CP.teclas_mac(d.get("text"), int(d.get("repeat") or 1))
        time.sleep(0.25)
        return [{"type": "text", "text": r or "OK"}]
    if nombre == "hold_key" and ES_MAC:
        PA.volver_a_tu_ventana()
        r = CP.teclas_mac(d.get("text"), 1, float(d.get("duration") or 1))
        return [{"type": "text", "text": r or "OK"}]
    if nombre in ("left_mouse_down", "left_mouse_up") and ES_MAC:
        CP.boton_mac(nombre == "left_mouse_down")
        time.sleep(0.1)
        return ok
    if nombre == "key":
        r = A.teclas(tecla(d.get("text")), int(d.get("repeat") or 1))
        time.sleep(0.25)
        return [{"type": "text", "text": "OK" if r.startswith("Apreté") else r}]
    if nombre in ("left_mouse_down", "left_mouse_up", "hold_key"):
        return [{"type": "text", "text": f"{nombre} no está disponible aquí; usa left_click_drag o key."}]
    return [{"type": "text", "text": f"No conozco la acción {nombre}"}]


# Lo que se arregla solo si se espera un poco: límite de uso (429), la API saturada (529) o caída un momento (5xx).
# Antes un solo 529 a la mitad de una PCB tiraba la tarea entera con «La API contestó 529» (30 nov 2026).
_REINTENTA = {408, 409, 425, 429, 500, 502, 503, 504, 529}


def _pausa(intento, e=None):
    """Cuánto esperar antes del siguiente intento: lo que diga «retry-after» (hasta 20 s) o 2, 5 y 12 s."""
    try:
        r = float((e.headers or {}).get("retry-after") or 0) if e is not None else 0
    except (TypeError, ValueError, AttributeError):
        r = 0
    return min(20.0, r) if r > 0 else (2.0, 5.0, 12.0)[min(intento, 2)]


def _llamar(clave, cuerpo, espera=120, intentos=4, dormir=time.sleep):
    datos = json.dumps(cuerpo).encode("utf-8")
    for i in range(intentos):
        req = urllib.request.Request(API, data=datos, method="POST", headers={
            "x-api-key": clave, "anthropic-version": "2023-06-01", "content-type": "application/json",
            "User-Agent": "Onix/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=espera) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error", {}).get("message", "")
            except Exception:
                msg = ""
            if e.code in _REINTENTA and i < intentos - 1:
                pausa = _pausa(i, e)
                log.warning("Usar la compu: la API contestó %s, lo intento otra vez en %.0f s", e.code, pausa)
                dormir(pausa)
                continue
            raise RuntimeError(f"La API contestó {e.code}{': ' + msg if msg else ''}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            if i < intentos - 1:
                pausa = _pausa(i)
                log.warning("Usar la compu: sin conexión con la API (%s), lo intento otra vez en %.0f s", e, pausa)
                dormir(pausa)
                continue
            raise RuntimeError("No hubo conexión con la API de Claude; revisa el internet y pídemelo otra vez") from None


def _permisos_listos():
    from nucleo import control_pc as CP
    import sys
    if sys.platform == "darwin":
        if not CP.permiso_pantalla_mac():
            return CP.PERMISO_PANTALLA_MAC
        if not CP.permiso_mouse_mac():
            return CP.PERMISO_MOUSE_MAC
    elif sys.platform != "win32":
        return "Usar la compu solo funciona en tu PC o en tu Mac"
    return ""


def hacer(instruccion, pedir_permiso=None, cancelado=None, avisar=None, env=None, modelo=None, max_pasos=MAX_PASOS):
    """Hace la tarea en la compu. Regresa (texto final, pasos). pedir_permiso(que) -> bool; avisar(texto) para ir
    contando en la isla qué está haciendo."""
    import sys
    clave = llave(env)
    if not clave:
        return "Para usar la compu así necesito una API key de Claude en los ajustes (sk-ant-api...).", 0
    falta = _permisos_listos()
    if falta:
        return falta, 0
    from nucleo import pantalla as PA
    try:
        PA.volver_a_tu_ventana()
    except Exception:
        pass
    sistema = "macOS (atajos con cmd)" if sys.platform == "darwin" else "Windows (atajos con ctrl)"
    max_pasos = max(10, min(int(max_pasos or MAX_PASOS), 400))
    mensajes = [{"role": "user", "content": [{"type": "text", "text": instruccion}] + (_foto_inicial() or [])}]
    pasos, tokens = 0, [0, 0, 0]
    con_cache = True

    def cuerpo():
        return {"model": modelo or MODELO, "max_tokens": 2048, "system": SISTEMA.format(sistema=sistema),
                "tools": [{"type": TOOLSET, "cache_control": {"type": "ephemeral"}}, PERMISO],
                "messages": mensajes}
    try:
        return _ciclo(clave, cuerpo, mensajes, pasos, tokens, con_cache, max_pasos, pedir_permiso, cancelado, avisar)
    finally:
        try:
            from nucleo import control_pc as CP
            if CP.soltar_mouse():
                log.info("Usar la compu: solté el botón del mouse que quedó apretado")
        except Exception as e:
            log.debug("soltar mouse: %s", e)


def _ciclo(clave, cuerpo, mensajes, pasos, tokens, con_cache, max_pasos, pedir_permiso, cancelado, avisar):
    parar = (lambda: bool(cancelado and cancelado()))
    while pasos < max_pasos:
        if parar():
            return "Lo dejé ahí, como me dijiste.", pasos
        if con_cache:
            _marcar_cache(mensajes)
        try:
            r = _llamar(clave, cuerpo())
        except RuntimeError as e:
            if not (con_cache and "cache" in str(e).lower()):
                raise
            log.warning("Usar la compu: la API no aceptó el caché de la plática (%s); sigo sin él", e)
            con_cache = False
            _quitar_cache(mensajes)
            r = _llamar(clave, cuerpo())
        u = r.get("usage") or {}
        tokens[0] += int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
        tokens[1] += int(u.get("output_tokens") or 0)
        tokens[2] += int(u.get("cache_read_input_tokens") or 0)
        bloques = r.get("content") or []
        if parar():                                   # lo cancelaste mientras esperaba a la API: no hace lo que trajo
            return "Lo dejé ahí, como me dijiste.", pasos
        mensajes.append({"role": "assistant", "content": bloques})
        usos = [b for b in bloques if b.get("type") == "tool_use"]
        if not usos:
            texto = " ".join(b.get("text", "") for b in bloques if b.get("type") == "text").strip()
            log.info("Usar la compu: %d pasos, %d/%d tokens (%d leídos del caché)", pasos, *tokens)
            return texto or "Listo.", pasos
        resultados = []
        negado = False
        for b in usos:
            pasos += 1
            nombre, d = b.get("name") or "", b.get("input") or {}
            if parar():
                return "Lo dejé ahí, como me dijiste.", pasos
            if negado:                                # dijiste que no: lo que venía en la misma respuesta no se hace
                res = {"type": "tool_result", "tool_use_id": b["id"],
                       "content": [{"type": "text", "text": "No lo hice: el usuario dijo que no."}]}
                if b.get("toolset_name"):
                    res["toolset_name"] = b["toolset_name"]
                resultados.append(res)
                continue
            if b.get("toolset_name") == "computer" or nombre != "pedir_permiso":
                if avisar and nombre in ("left_click", "double_click", "type", "key"):
                    try:
                        avisar({"left_click": "Dando clic", "double_click": "Dando clic", "type": "Escribiendo",
                                "key": "Apretando teclas"}[nombre])
                    except Exception:
                        pass
                try:
                    contenido = hacer_accion(nombre, d)
                except Exception as e:
                    log.warning("Usar la compu: %s falló (%s)", nombre, e)
                    contenido = [{"type": "text", "text": f"Falló: {e.__class__.__name__}: {e}"}]
                res = {"type": "tool_result", "tool_use_id": b["id"], "content": contenido}
                if b.get("toolset_name"):
                    res["toolset_name"] = b["toolset_name"]
                resultados.append(res)
            else:
                si = bool(pedir_permiso(str(d.get("que") or "algo sensible"))) if pedir_permiso else False
                negado = negado or not si
                resultados.append({"type": "tool_result", "tool_use_id": b["id"],
                                   "content": "Sí, hazlo." if si else "No. Para y dile que no lo hiciste."})
        _pegar_foto(usos, resultados, _foto_tras_accion)
        mensajes.append({"role": "user", "content": resultados})
        _recortar_imagenes(mensajes)
    log.info("Usar la compu: se acabaron los %d pasos, %d/%d tokens (%d leídos del caché)", pasos, *tokens)
    return "Me tardé demasiados pasos y lo dejé ahí. Dime si sigo.", pasos


def _quitar_cache(mensajes):
    for m in mensajes:
        if isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict):
                    b.pop("cache_control", None)


def _con_imagen(m):
    for res in m["content"] if isinstance(m.get("content"), list) else []:
        cont = res.get("content") if isinstance(res, dict) else None
        if isinstance(cont, list) and any(isinstance(c, dict) and c.get("type") == "image" for c in cont):
            return True
    return False


def _marcar_cache(mensajes):
    """Un punto de caché al final de la parte de la plática que ya no va a cambiar: todo lo de antes de la captura
    más vieja que todavía viaja completa (las de antes ya se cambiaron por texto). Así cada paso solo paga completo lo
    nuevo y lo de atrás lo lee del caché (a una décima parte): sin esto, 150 pasos reenviaban toda la plática cada vez.
    Regresa en qué mensaje quedó, o None."""
    _quitar_cache(mensajes)
    corte = len(mensajes) - 1
    for i, m in enumerate(mensajes):
        if m.get("role") == "user" and _con_imagen(m):
            corte = i - 1
            break
    while corte >= 1 and not (isinstance(mensajes[corte].get("content"), list) and mensajes[corte]["content"]):
        corte -= 1
    if corte < 1:
        return None
    mensajes[corte]["content"][-1]["cache_control"] = {"type": "ephemeral"}
    return corte


def _recortar_imagenes(mensajes, dejar=3):
    """Solo las últimas capturas viajan completas: las viejas se cambian por un texto (cada una cuesta ~1,500 tokens)."""
    vistas = 0
    for m in reversed(mensajes):
        if m["role"] != "user" or not isinstance(m["content"], list):
            continue
        for k in reversed(range(len(m["content"]))):
            res = m["content"][k]
            if isinstance(res, dict) and res.get("type") == "image":      # la captura del principio
                vistas += 1
                if vistas > dejar:
                    m["content"][k] = {"type": "text", "text": "(captura vieja quitada)"}
                continue
            cont = res.get("content") if isinstance(res, dict) else None
            if not isinstance(cont, list):
                continue
            for i in reversed(range(len(cont))):
                if isinstance(cont[i], dict) and cont[i].get("type") == "image":
                    vistas += 1
                    if vistas > dejar:
                        cont[i] = {"type": "text", "text": "(captura vieja quitada)"}
