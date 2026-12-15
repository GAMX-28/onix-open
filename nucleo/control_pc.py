"""Tu PC desde lejos: ver tu pantalla y manejar el mouse y el teclado.

Dos formas de usarlo:
- Tú, desde la app (Ónix › Tu PC): ves tu pantalla casi en vivo. Tocas donde quieres dar clic, o usas el modo
  puntero, que funciona como el trackpad de una laptop.
- Ónix, cuando se lo pides ("dale clic en Aceptar", "cierra esa ventana"): mira la pantalla, ubica el botón y le da
  clic. Desde la app te pide permiso una vez y te deja 10 minutos.

Lo que Windows no deja (y está bien que no deje): escribir en la pantalla de bloqueo. Con la PC bloqueada sí se
puede prender la pantalla, pero el PIN lo pones tú.
"""
import base64
import ctypes
import io
import logging
import sys
import time
from ctypes import wintypes

ES_WINDOWS = sys.platform == "win32"
ES_MAC = sys.platform == "darwin"
log = logging.getLogger("onix")

BLOQUEADA = ("Tu PC está bloqueada. Windows no deja que ningún programa escriba en la pantalla de bloqueo, "
             "así que el PIN lo tienes que poner tú.")

# coordenadas del último monitor que viste desde la app: monitor -> (izq, arriba, der, abajo)
_vistos = {}
_ultimo_uso = {"t": 0.0}


# ---------------------------------------------------------------- la Mac por dentro (CoreGraphics, sin instalar nada)
# Coordenadas en puntos, con (0, 0) arriba a la izquierda de la pantalla principal: las mismas para la foto
# (screencapture -R), el mouse (CGEvent) y los monitores (CGDisplayBounds).
if ES_MAC:
    _cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    _cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    _ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")

    class _Punto(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    class _Tam(ctypes.Structure):
        _fields_ = [("w", ctypes.c_double), ("h", ctypes.c_double)]

    class _Rect(ctypes.Structure):
        _fields_ = [("o", _Punto), ("t", _Tam)]

    _cg.CGMainDisplayID.restype = ctypes.c_uint32
    _cg.CGGetActiveDisplayList.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                           ctypes.POINTER(ctypes.c_uint32)]
    _cg.CGDisplayBounds.argtypes = [ctypes.c_uint32]
    _cg.CGDisplayBounds.restype = _Rect
    _cg.CGEventCreate.argtypes = [ctypes.c_void_p]
    _cg.CGEventCreate.restype = ctypes.c_void_p
    _cg.CGEventGetLocation.argtypes = [ctypes.c_void_p]
    _cg.CGEventGetLocation.restype = _Punto
    _cg.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, _Punto, ctypes.c_uint32]
    _cg.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    _cg.CGEventSetIntegerValueField.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int64]
    _cg.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
    _cg.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    _cg.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    _cg.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    _cg.CGEventCreateScrollWheelEvent2.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                                   ctypes.c_int32, ctypes.c_int32, ctypes.c_int32]
    _cg.CGEventCreateScrollWheelEvent2.restype = ctypes.c_void_p
    _cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
    _cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
    _cf.CFRelease.argtypes = [ctypes.c_void_p]
    _ax.AXIsProcessTrusted.restype = ctypes.c_bool

    def _mac_evento(tipo, x, y, boton=0, clics=1, banderas=0):
        ev = _cg.CGEventCreateMouseEvent(None, tipo, _Punto(x, y), boton)
        if not ev:
            return
        if clics > 1:
            _cg.CGEventSetIntegerValueField(ev, 1, clics)            # kCGMouseEventClickState: doble clic
        if banderas:
            _cg.CGEventSetFlags(ev, banderas)                       # shift+clic, cmd+clic
        _cg.CGEventPost(0, ev)                                      # kCGHIDEventTap
        _cf.CFRelease(ev)

    def _mac_tecla_evento(codigo, abajo, banderas=0):
        ev = _cg.CGEventCreateKeyboardEvent(None, codigo, abajo)
        if not ev:
            raise OSError("macOS no dejó crear la tecla")
        _cg.CGEventSetFlags(ev, banderas)
        _cg.CGEventPost(0, ev)
        _cf.CFRelease(ev)

_avisos_mac = {"pantalla": 0.0, "accesibilidad": 0.0, "app": 0.0}
RUTA_PYTHON_MAC = "/opt/homebrew/opt/python@3.12/Frameworks/Python.framework/Versions/3.12/Resources/Python.app"


def _letrero(img, lineas):
    """Escribe el aviso en medio de la foto negra (en vez de un aviso que salía encima cada segundo)."""
    from PIL import ImageDraw
    try:
        from nucleo import pin_pantallas as PP
        f, fc = PP.fuente("medium", max(22, img.width // 34)), PP.fuente("regular", max(18, img.width // 44))
    except Exception:
        from PIL import ImageFont
        f = fc = ImageFont.load_default()
    d = ImageDraw.Draw(img)
    y = img.height * 0.30
    for i, t in enumerate(lineas):
        fuente = f if i == 0 else fc
        b = d.textbbox((0, 0), t, font=fuente)
        d.text(((img.width - (b[2] - b[0])) / 2, y), t, font=fuente, fill=(236, 235, 239) if i == 0 else (160, 156, 170))
        y += (b[3] - b[1]) * (1.9 if i == 0 else 1.6)


def _abrir_ajuste_mac(cual):
    """Abre Ajustes del Sistema en el permiso que falta (una vez cada 10 min, para no estorbar)."""
    import subprocess
    if time.time() - _avisos_mac[cual] < 600:
        return
    _avisos_mac[cual] = time.time()
    panel = "Privacy_ScreenCapture" if cual == "pantalla" else "Privacy_Accessibility"
    try:
        subprocess.Popen(["open", f"x-apple.systempreferences:com.apple.preference.security?{panel}"])
    except OSError:
        pass


def nombre_en_permisos():
    """Cómo sale Ónix en la lista de permisos de la Mac: «Ónix» si corre como Ónix.app; si no, el nombre del Python
    (con el instalador de la Mac es «python3.12», no «Python», y la gente no lo encontraba)."""
    from pathlib import Path
    exe = Path(sys.executable).resolve()
    if ".app/Contents/MacOS/" in str(exe):
        return "Ónix" if "Ónix.app" in str(exe) or exe.name == "Onix" else exe.parent.parent.parent.stem
    return exe.name


def ruta_para_agregar():
    from pathlib import Path
    return str(Path(sys.executable).resolve()).replace(str(Path.home()), "~", 1)


PERMISO_PANTALLA_MAC = ("Para ver tu Mac desde el cel, en tu Mac ve a Ajustes del Sistema › Privacidad y seguridad › "
                        f"Grabación de pantalla y prende «{nombre_en_permisos()}». Si no sale, agrégalo con el +: "
                        f"Cmd+Shift+G y pega {ruta_para_agregar()} (ya te abrí esa pantalla). Luego reinicia Ónix.")
PERMISO_MOUSE_MAC = ("Para dar clics en tu Mac desde el cel, en tu Mac ve a Ajustes del Sistema › Privacidad y "
                     f"seguridad › Accesibilidad y prende «{nombre_en_permisos()}» (ya te abrí esa pantalla).")


def permiso_pantalla_mac():
    """True si macOS deja ver la pantalla. Si no, pide el permiso (sale el aviso de macOS y se abre Ajustes)."""
    if not ES_MAC:
        return True
    try:
        if _cg.CGPreflightScreenCaptureAccess():
            return True
        if not _avisos_mac["pantalla"]:
            _cg.CGRequestScreenCaptureAccess()                      # agrega a Python a la lista y enseña el aviso
    except Exception as e:
        log.debug("permiso de pantalla: %s", e)
        return True                                                 # sin saber: que lo intente
    _abrir_ajuste_mac("pantalla")
    return False


def permiso_mouse_mac():
    if not ES_MAC:
        return True
    try:
        if _ax.AXIsProcessTrusted():
            return True
    except Exception:
        return True
    _abrir_ajuste_mac("accesibilidad")
    return False


# ---------------------------------------------------------------- el teclado de la Mac (para usar la compu)
# Antes cada tecla era un osascript a System Events: unos 200 ms por tecla (KiCad, Figma y casi todo se usan a puro
# atajo), sin el permiso de Automatización fallaba sin avisar y «ctrl» se volvía «cmd» (ctrl+tab abría el cambiador
# de apps). Ahora va directo con CoreGraphics, tal cual se pide, y solo necesita Accesibilidad, el mismo del mouse.
# Las letras, números y teclas con nombre van por su código (en el teclado latinoamericano y el español están en el
# mismo lugar que en el de EE. UU.); la puntuación (+ - , . /) cambia de lugar según el teclado, así que esa va por
# System Events, que sí sabe dónde está en el tuyo.
MAC_CODIGOS = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13,
    "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26,
    "8": 28, "0": 29, "o": 31, "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46,
    "enter": 36, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "capslock": 57, "kp_enter": 76,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109,
    "f11": 103, "f12": 111, "f13": 105, "f14": 107, "f15": 113, "f16": 106, "f17": 64, "f18": 79, "f19": 80,
    "f20": 90, "insert": 114, "home": 115, "pageup": 116, "delete": 117, "end": 119, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126}
# tecla -> (código del modificador, bandera de CGEvent)
MAC_MODS = {"cmd": (55, 0x100000), "shift": (56, 0x20000), "alt": (58, 0x80000), "ctrl": (59, 0x40000),
            "fn": (63, 0x800000)}
_MAC_FLECHAS = {123, 124, 125, 126}
_MAC_FN = _MAC_FLECHAS | {122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90,
                          114, 115, 116, 117, 119, 121}
_NOMBRE_MOD = {"cmd": "cmd", "command": "cmd", "super": "cmd", "meta": "cmd", "win": "cmd", "super_l": "cmd",
               "super_r": "cmd", "meta_l": "cmd", "meta_r": "cmd", "cmd_l": "cmd", "cmd_r": "cmd",
               "shift": "shift", "shift_l": "shift", "shift_r": "shift", "mayus": "shift",
               "alt": "alt", "option": "alt", "opt": "alt", "alt_l": "alt", "alt_r": "alt",
               "ctrl": "ctrl", "control": "ctrl", "control_l": "ctrl", "control_r": "ctrl", "ctrl_l": "ctrl",
               "ctrl_r": "ctrl", "fn": "fn"}
_NOMBRE_TECLA = {"return": "enter", "intro": "enter", "escape": "esc", "back_space": "backspace",
                 "retroceso": "backspace", "del": "delete", "supr": "delete", "forwarddelete": "delete",
                 "page_up": "pageup", "prior": "pageup", "pgup": "pageup", "page_down": "pagedown",
                 "next": "pagedown", "pgdn": "pagedown", "arrowup": "up", "arrowdown": "down",
                 "arrowleft": "left", "arrowright": "right", "caps_lock": "capslock", "help": "insert",
                 "espacio": "space", "spacebar": "space",
                 "plus": "+", "minus": "-", "equal": "=", "equals": "=", "comma": ",", "period": ".",
                 "slash": "/", "backslash": "\\", "semicolon": ";", "apostrophe": "'", "grave": "`",
                 "bracketleft": "[", "bracketright": "]", "asterisk": "*", "underscore": "_"}


def partes_tecla(texto):
    """«cmd+shift+t», «ctrl++», «Return», «super+space» -> (["cmd", "shift"], "t"). La tecla va normalizada: un nombre
    de MAC_CODIGOS («enter», «left», «f5»), una letra o un carácter de puntuación («+»). (None, parte) si no la conozco."""
    t = str(texto or "").replace(" ", "")
    if not t:
        return [], ""
    if t.endswith("++"):                                # «cmd++»: el último + es la tecla
        resto, tecla_ = t[:-2], "+"
    elif t == "+":
        resto, tecla_ = "", "+"
    else:
        partes = t.split("+")
        resto, tecla_ = "+".join(partes[:-1]), partes[-1]
    mods = []
    for p in [x for x in resto.split("+") if x]:
        m = _NOMBRE_MOD.get(p.lower())
        if not m:
            return None, p
        if m not in mods:
            mods.append(m)
    if not tecla_:
        return mods, ""
    if tecla_.lower() in _NOMBRE_MOD and len(tecla_) > 1:  # «shift» solo, o «cmd+shift»: la última es modificador
        m = _NOMBRE_MOD[tecla_.lower()]
        return (mods + [m] if m not in mods else mods), ""
    n = _NOMBRE_TECLA.get(tecla_.lower(), tecla_.lower() if len(tecla_) > 1 else tecla_)
    if len(n) == 1:
        return mods, (n.lower() if n.isalpha() else n)
    if n in MAC_CODIGOS:
        return mods, n
    return None, tecla_


def _mac_banderas(mods, codigo=None):
    b = 0
    for m in mods:
        b |= MAC_MODS[m][1]
    if codigo in _MAC_FLECHAS:
        b |= 0x200000                                   # las flechas de verdad traen «teclado numérico» y fn
    if codigo in _MAC_FN:
        b |= 0x800000
    return b


def _mac_combo(codigo, mods, mantener=0.012):
    """Aprieta los modificadores, la tecla y los suelta al revés (como un teclado de verdad)."""
    puestas = 0
    for m in mods:
        c, b = MAC_MODS[m]
        puestas |= b
        _mac_tecla_evento(c, True, puestas)
        time.sleep(0.008)
    banderas = puestas | _mac_banderas([], codigo)
    if codigo is not None:
        _mac_tecla_evento(codigo, True, banderas)
        time.sleep(mantener)
        _mac_tecla_evento(codigo, False, banderas)
    elif mantener > 0.012:
        time.sleep(mantener)                            # nomás los modificadores (mantener shift)
    for m in reversed(mods):
        c, b = MAC_MODS[m]
        puestas &= ~b
        _mac_tecla_evento(c, False, puestas)
        time.sleep(0.008)


def _mac_puntuacion(caracter, mods):
    """Un + - , . / con System Events: él sabe dónde queda en tu teclado. True si macOS lo aceptó."""
    from nucleo import mac as MAC
    usando = {"cmd": "command down", "shift": "shift down", "alt": "option down", "ctrl": "control down"}
    lista = [usando[m] for m in mods if m in usando]
    extra = f" using {{{', '.join(lista)}}}" if lista else ""
    return MAC.osa(f'tell application "System Events" to keystroke {MAC._comillas(caracter)}{extra}') is not None


def teclas_mac(texto, veces=1, mantener=0.0):
    """Aprieta una tecla o un atajo en la Mac tal cual: «cmd» es Command y «ctrl» es Control (sin traducir de Windows).
    veces: cuántas veces seguidas; mantener: segundos que se queda apretada. Regresa "" si se hizo, o la frase de por
    qué no."""
    if not ES_MAC:
        return "Esto es solo para la Mac"
    mods, tecla_ = partes_tecla(texto)
    if mods is None:
        return f"No conozco la tecla {tecla_}"
    if not mods and not tecla_:
        return "Dime una tecla o un atajo, como cmd+s"
    if not permiso_mouse_mac():
        return PERMISO_MOUSE_MAC
    veces = max(1, min(int(veces or 1), 50))
    mantener = max(0.012, min(float(mantener or 0), 10.0))
    codigo = MAC_CODIGOS.get(tecla_) if tecla_ else None
    if tecla_ and codigo is None:                       # puntuación
        for _ in range(veces):
            if not _mac_puntuacion(tecla_, mods):
                return (f"macOS no me dejó apretar «{texto}». Revisa en Ajustes del Sistema › Privacidad y seguridad › "
                        f"Automatización que «{nombre_en_permisos()}» pueda controlar System Events.")
            time.sleep(0.05)
        return ""
    for _ in range(veces):
        _mac_combo(codigo, mods, mantener)
        time.sleep(0.03)
    return ""


# ---------------------------------------------------------------- Windows por dentro
if ES_WINDOWS:
    _u32 = ctypes.WinDLL("user32", use_last_error=True)
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _UNION(ctypes.Union):
        _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    _u32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
    _u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    _u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _u32.OpenInputDesktop.restype = wintypes.HANDLE
    _u32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _u32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                               ctypes.POINTER(wintypes.DWORD)]
    _u32.CloseDesktop.argtypes = [wintypes.HANDLE]
    _u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    _k32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    _k32.SetThreadExecutionState.restype = wintypes.DWORD
    _ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                               wintypes.LPARAM)


def _dpi():
    """Que este hilo vea los pixeles reales de cada monitor (si no, en pantallas con zoom de Windows el clic cae
    corrido). Es lo mismo que usa la foto, así que foto y clic quedan en las mismas coordenadas."""
    if not ES_WINDOWS:
        return
    try:
        _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))     # PER_MONITOR_AWARE_V2
    except Exception:
        pass


def bloqueada():
    """True si Windows está en la pantalla de bloqueo (o en una ventana de seguridad, como la de administrador)."""
    if not ES_WINDOWS:
        return False
    h = _u32.OpenInputDesktop(0, False, 0x0100)                    # DESKTOP_SWITCHDESKTOP
    if not h:
        return True
    try:
        nombre = ctypes.create_unicode_buffer(64)
        n = wintypes.DWORD()
        if _u32.GetUserObjectInformationW(h, 2, nombre, ctypes.sizeof(nombre), ctypes.byref(n)):   # UOI_NAME
            return nombre.value.lower() != "default"
        return False
    finally:
        _u32.CloseDesktop(h)


def monitores():
    """Rectángulos (izq, arriba, der, abajo) de tus monitores, el principal primero."""
    if ES_MAC:
        try:
            ids = (ctypes.c_uint32 * 16)()
            n = ctypes.c_uint32(0)
            _cg.CGGetActiveDisplayList(16, ids, ctypes.byref(n))
            principal = _cg.CGMainDisplayID()
            orden = sorted(ids[:n.value], key=lambda d: d != principal)
            lista = []
            for d in orden:
                r = _cg.CGDisplayBounds(d)
                lista.append((int(r.o.x), int(r.o.y), int(r.o.x + r.t.w), int(r.o.y + r.t.h)))
            return lista or [(0, 0, 1920, 1080)]
        except Exception as e:
            log.debug("monitores de la Mac: %s", e)
            return [(0, 0, 1920, 1080)]
    if not ES_WINDOWS:
        return [(0, 0, 1920, 1080)]
    _dpi()
    lista = []

    def uno(hmon, _hdc, _rect, _dato):
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        if _u32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            lista.append(((r.left, r.top, r.right, r.bottom), bool(info.dwFlags & 1)))
        return True

    _u32.EnumDisplayMonitors(None, None, _ENUM(uno), 0)
    lista.sort(key=lambda x: (not x[1], x[0][0], x[0][1]))
    return [r for r, _ in lista] or [(0, 0, 1920, 1080)]


def _cursor():
    if ES_MAC:
        try:
            ev = _cg.CGEventCreate(None)
            p = _cg.CGEventGetLocation(ev)
            _cf.CFRelease(ev)
            return (p.x, p.y)
        except Exception:
            return None
    if not ES_WINDOWS:
        return None
    p = wintypes.POINT()
    return (p.x, p.y) if _u32.GetCursorPos(ctypes.byref(p)) else None


def _raton(flags, datos=0, dx=0, dy=0):
    entrada = _INPUT(type=0, u=_UNION(mi=_MOUSEINPUT(dx, dy, ctypes.c_ulong(datos & 0xFFFFFFFF).value, flags, 0, 0)))
    _u32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_INPUT))


_BOTON = {"izq": (0x0002, 0x0004), "der": (0x0008, 0x0010), "medio": (0x0020, 0x0040)}


_mac_abajo = {"izq": False}                                        # left_mouse_down sin soltar: moverse es arrastrar


def _ir(x, y):
    if ES_MAC:
        _mac_evento(6 if _mac_abajo["izq"] else 5, x, y)            # kCGEventLeftMouseDragged / kCGEventMouseMoved
        return
    _dpi()
    _u32.SetCursorPos(int(round(x)), int(round(y)))


def _clic(x, y, boton="izq", veces=1, mods=None):
    """mods (solo en la Mac): ["shift"], ["cmd"]... para shift+clic o cmd+clic."""
    if ES_MAC:
        abajo, arriba, b = {"der": (3, 4, 1), "medio": (25, 26, 2)}.get(boton, (1, 2, 0))
        banderas = _mac_banderas(mods or [])
        _ir(x, y)
        time.sleep(0.04)
        for i in range(veces):
            _mac_evento(abajo, x, y, b, i + 1, banderas)
            time.sleep(0.03)
            _mac_evento(arriba, x, y, b, i + 1, banderas)
            time.sleep(0.06)
        return
    _ir(x, y)
    time.sleep(0.04)
    abajo, arriba = _BOTON[boton]
    for _ in range(veces):
        _raton(abajo)
        time.sleep(0.03)
        _raton(arriba)
        time.sleep(0.06)


def _arrastrar(x, y, x2, y2):
    if ES_MAC:
        _ir(x, y)
        time.sleep(0.05)
        _mac_evento(1, x, y)
        pasos = 14
        for i in range(1, pasos + 1):
            _mac_evento(6, x + (x2 - x) * i / pasos, y + (y2 - y) * i / pasos)   # kCGEventLeftMouseDragged
            time.sleep(0.015)
        time.sleep(0.05)
        _mac_evento(2, x2, y2)
        return
    _ir(x, y)
    time.sleep(0.05)
    _raton(0x0002)
    pasos = 14
    for i in range(1, pasos + 1):
        _ir(x + (x2 - x) * i / pasos, y + (y2 - y) * i / pasos)
        time.sleep(0.015)
    time.sleep(0.05)
    _raton(0x0004)


def soltar_mouse():
    """Si una tarea se cortó con el botón del mouse «apretado» (left_mouse_down sin up), lo suelta: si no, macOS cree
    que sigue abajo y en la siguiente tarea cada movimiento es un arrastre."""
    if ES_MAC and _mac_abajo["izq"]:
        try:
            boton_mac(False)
        except Exception:
            _mac_abajo["izq"] = False
        return True
    return False


def boton_mac(abajo):
    """left_mouse_down / left_mouse_up donde está el mouse (en la Mac). Mientras está abajo, mover es arrastrar."""
    p = _cursor() or (0, 0)
    _mac_abajo["izq"] = bool(abajo)
    _mac_evento(1 if abajo else 2, p[0], p[1])


def rueda_lado_mac(clics, mods=None):
    """clics > 0 va a la derecha, < 0 a la izquierda (en la Mac). mods: teclas que se mantienen (shift, cmd…)."""
    ev = _cg.CGEventCreateScrollWheelEvent2(None, 1, 2, 0, -int(clics) * 3, 0)   # rueda 2: positivo es a la izquierda
    if ev:
        if mods:
            _cg.CGEventSetFlags(ev, _mac_banderas(mods))
        _cg.CGEventPost(0, ev)
        _cf.CFRelease(ev)


def _rueda(clics, mods=None):
    """clics > 0 sube, < 0 baja. mods (solo Mac): teclas que se mantienen, p. ej. shift para moverse de lado."""
    if ES_MAC:
        ev = _cg.CGEventCreateScrollWheelEvent2(None, 1, 1, int(clics) * 3, 0, 0)   # en líneas
        if ev:
            if mods:
                _cg.CGEventSetFlags(ev, _mac_banderas(mods))
            _cg.CGEventPost(0, ev)
            _cf.CFRelease(ev)
        return
    _raton(0x0800, int(clics) * 120)


def despertar():
    """Prende la pantalla si se apagó sola (mueve el mouse un pixel y lo regresa). Regresa la frase."""
    if ES_MAC:
        import subprocess
        try:
            subprocess.Popen(["caffeinate", "-u", "-t", "5"])         # «hay alguien»: prende la pantalla
        except OSError:
            pass
        return "Listo, tu pantalla ya está prendida."
    if not ES_WINDOWS:
        return "Listo"
    _k32.SetThreadExecutionState(0x00000002 | 0x00000001)          # ES_DISPLAY_REQUIRED | ES_SYSTEM_REQUIRED
    _raton(0x0001, dx=1)
    time.sleep(0.05)
    _raton(0x0001, dx=-1)
    if bloqueada():
        return "Ya prendí tu pantalla, pero está bloqueada: el PIN lo tienes que poner tú frente a la PC."
    return "Listo, tu pantalla ya está prendida."


# ---------------------------------------------------------------- la foto
def _dibujar_puntero(img, x, y, tam):
    """La flecha del mouse (la captura de Windows no la trae): blanca con borde oscuro, para que se vea en todo."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    forma = [(0, 0), (0, 16), (4.2, 12.3), (7, 18.5), (9.6, 17.4), (6.9, 11.4), (12, 11.4)]
    k = tam / 18.5
    puntos = [(x + px * k, y + py * k) for px, py in forma]
    d.polygon(puntos, fill=(255, 255, 255), outline=(20, 20, 24))
    d.line(puntos + [puntos[0]], fill=(20, 20, 24), width=max(1, round(k * 1.2)))


def foto(monitor=0, ancho=1280, calidad=62, zona=None, con_cursor=True):
    """Foto de un monitor, chica para que viaje rápido al cel. Regresa {img, w, h, monitor, monitores, cursor,
    bloqueada}. cursor va de 0 a 1 (dónde está el mouse en la foto) o None si está en otro monitor.
    zona = [x0, y0, x1, y1] de 0 a 1: solo ese pedazo, con más detalle (lo que ves con la foto acercada en el cel);
    entonces img es ese pedazo, "zona" dice cuál quedó y w/h siguen siendo los de la foto completa (para la proporción).
    con_cursor=False: sin dibujar la flecha (el cel pone la suya, la morada)."""
    from PIL import ImageGrab
    _dpi()
    lista = monitores()
    monitor = max(0, min(int(monitor or 0), len(lista) - 1))
    rect = lista[monitor]
    _vistos[monitor] = rect
    izq, arriba, der, abajo = rect
    bloq = bloqueada()
    sin_permiso = ES_MAC and not permiso_pantalla_mac()
    try:
        if sin_permiso:
            raise OSError("sin permiso de grabación de pantalla")
        t0 = time.time()
        img = _foto_mac(rect, ancho if not zona else None) if ES_MAC else ImageGrab.grab(bbox=rect, all_screens=True).convert("RGB")
        if ES_MAC:
            _tiempos.append(time.time() - t0)
            if len(_tiempos) >= 20:
                log.info("Tu Mac desde la app: cada foto tarda %.0f ms", 1000 * sum(_tiempos) / len(_tiempos))
                _tiempos.clear()
    except Exception as e:                                         # bloqueada (Windows) o sin permiso (Mac)
        if ES_MAC and time.time() - _avisos_mac.get("log", 0) > 300:
            _avisos_mac["log"] = time.time()
            log.warning("Tu Mac desde la app: no pude ver la pantalla (permiso según macOS: %s; %s)",
                        "no" if sin_permiso else "sí", e)
        from PIL import Image
        img = Image.new("RGB", (max(1, der - izq), max(1, abajo - arriba)), (12, 12, 14))
        if ES_MAC:
            sin_permiso = True
            _letrero(img, ["Falta un permiso en tu Mac",
                           "Ajustes del Sistema › Privacidad y seguridad › Grabación de pantalla",
                           f"Prende «{nombre_en_permisos()}» y reinicia Ónix",
                           f"Si no sale: botón +, Cmd+Shift+G y pega {ruta_para_agregar()}"])
    ancho = max(480, min(int(ancho or 1280), 1920))
    gw, gh = img.width, img.height
    completo = (min(ancho, img.width), round(img.height * min(ancho, img.width) / img.width))
    corte = None
    if zona:
        try:
            x0, y0, x1, y1 = (max(0.0, min(1.0, float(v))) for v in list(zona)[:4])
        except (TypeError, ValueError):
            x0 = y0 = 0.0; x1 = y1 = 1.0
        if x1 - x0 > 0.02 and y1 - y0 > 0.02 and (x1 - x0 < 0.98 or y1 - y0 < 0.98):
            corte = (round(x0 * img.width), round(y0 * img.height), round(x1 * img.width), round(y1 * img.height))
    cur = _cursor()
    rel = None
    if cur and izq <= cur[0] < der and arriba <= cur[1] < abajo:
        rel = ((cur[0] - izq) / (der - izq), (cur[1] - arriba) / (abajo - arriba))
    if corte:
        img = img.crop(corte)                                      # el pedazo se queda a su tamaño real: nítido
    if img.width > ancho:
        img = img.resize((ancho, round(img.height * ancho / img.width)), Image_LANCZOS())
    if rel and con_cursor:
        if corte:
            fx = img.width / (corte[2] - corte[0])
            cx, cy = (rel[0] * gw - corte[0]) * fx, (rel[1] * gh - corte[1]) * fx
            _dibujar_puntero(img, cx, cy, max(16, 22 * fx))
        else:
            _dibujar_puntero(img, rel[0] * img.width, rel[1] * img.height, max(16, img.width / 60))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(calidad), optimize=True)
    r = {"img": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
         "w": img.width, "h": img.height, "monitor": monitor, "monitores": len(lista),
         "cursor": [round(rel[0], 4), round(rel[1], 4)] if rel else None, "bloqueada": bloq}
    if ES_MAC and sin_permiso and time.time() - _avisos_mac["app"] > 300:   # el aviso de arriba, una vez
        _avisos_mac["app"] = time.time()
        r["aviso"] = PERMISO_PANTALLA_MAC
    if corte:
        r["w"], r["h"] = completo
        r["zona"] = [round(corte[0] / gw, 5), round(corte[1] / gh, 5), round(corte[2] / gw, 5), round(corte[3] / gh, 5)]
    return r


_tiempos = []


def _foto_mac(rect, ancho=None):
    """La pantalla de la Mac en JPEG (screencapture -t jpg: mucho más rápido que el PNG que usa ImageGrab) y, si la
    quieres chica, decodificada ya reducida (draft): con pantallas Retina/4K la foto PNG + achicarla tardaba segundos."""
    import os
    import subprocess
    import tempfile
    from PIL import Image
    izq, arriba, der, abajo = rect
    fd, ruta = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    try:
        subprocess.run(["screencapture", "-x", "-t", "jpg", "-R", f"{izq},{arriba},{der - izq},{abajo - arriba}", ruta],
                       check=True, timeout=10, capture_output=True)
        img = Image.open(ruta)
        if ancho:
            img.draft("RGB", (int(ancho), int(ancho * img.height / max(1, img.width))))
        return img.convert("RGB")                       # todo va de 0 a 1 sobre la foto: el tamaño da igual
    finally:
        try:
            os.unlink(ruta)
        except OSError:
            pass


def Image_LANCZOS():
    from PIL import Image
    return getattr(Image, "Resampling", Image).LANCZOS


def _a_pixeles(monitor, nx, ny):
    """De 0-1 sobre la foto a pixeles reales de la pantalla."""
    rect = _vistos.get(monitor) or monitores()[max(0, min(monitor, len(monitores()) - 1))]
    izq, arriba, der, abajo = rect
    nx, ny = max(0.0, min(float(nx), 0.9999)), max(0.0, min(float(ny), 0.9999))
    return izq + nx * (der - izq), arriba + ny * (abajo - arriba)


# ---------------------------------------------------------------- lo que haces tú desde la app
ACCIONES_APP = {"ver", "clic", "doble", "derecho", "mover", "arrastrar", "rueda", "escribir", "pegar", "teclas", "despertar"}


def desde_app(d, avisar=None):
    """Lo que mandas desde Ónix › Tu PC. d = {accion, x, y, x2, y2 (de 0 a 1 sobre la foto), texto, combo,
    cantidad, monitor, ancho, zona, sin_cursor}. Hace la acción y regresa la foto de cómo quedó (y "aviso" si algo no se pudo).
    avisar(texto): para que en la isla se vea que alguien está usando la PC desde el cel."""
    from nucleo import acciones as A
    d = d if isinstance(d, dict) else {}
    accion = str(d.get("accion") or "ver")
    if accion not in ACCIONES_APP:
        return {"error": "No conozco esa acción"}
    monitor = int(d.get("monitor") or 0)
    aviso = ""
    if accion == "despertar":
        aviso = despertar()
        time.sleep(0.5)
    elif accion != "ver":
        if bloqueada():
            aviso = BLOQUEADA
        else:
            ahora = time.time()
            if avisar and ahora - _ultimo_uso["t"] > 120:
                try:
                    avisar("Usando tu PC desde el cel")
                except Exception as e:
                    log.debug("aviso de control: %s", e)
            _ultimo_uso["t"] = ahora
            try:
                aviso = _hacer_app(A, accion, d, monitor)
            except (TypeError, ValueError) as e:
                return {"error": f"Datos raros ({e})"}
            time.sleep(0.25 if accion in ("mover", "rueda") else 0.45)
    r = foto(monitor, d.get("ancho") or 1280, 70 if d.get("zona") else 62, zona=d.get("zona"),
             con_cursor=not d.get("sin_cursor"))
    if aviso and not r.get("aviso"):
        r["aviso"] = aviso
    return r


def _hacer_app(A, accion, d, monitor):
    if not (ES_WINDOWS or ES_MAC):
        return "Esto solo funciona en tu PC o en tu Mac"
    if ES_MAC and accion not in ("escribir", "pegar", "teclas") and not permiso_mouse_mac():
        return PERMISO_MOUSE_MAC
    if accion in ("clic", "doble", "derecho", "mover", "arrastrar"):
        x, y = _a_pixeles(monitor, d.get("x"), d.get("y"))
        if accion == "mover":
            _ir(x, y)
        elif accion == "arrastrar":
            _arrastrar(x, y, *_a_pixeles(monitor, d.get("x2"), d.get("y2")))
        else:
            _clic(x, y, "der" if accion == "derecho" else "izq", 2 if accion == "doble" else 1)
        return ""
    if accion == "rueda":
        _rueda(max(-15, min(15, int(d.get("cantidad") or -3))))
        return ""
    if accion == "pegar":                       # lo que copiaste en el cel: a tu portapapeles y Ctrl+V donde está el cursor
        texto = str(d.get("texto") or "")[:20000]
        if texto:
            A.copiar(texto)
            time.sleep(0.08)
            A.teclas("ctrl+v")
        return ""
    if accion == "escribir":
        texto = str(d.get("texto") or "")[:2000]
        if texto:
            A.teclear(texto)
        return ""
    r = A.teclas(str(d.get("combo") or ""), int(d.get("cantidad") or 1))
    return "" if r.startswith("Apreté") else r


# ---------------------------------------------------------------- lo que hace Ónix cuando se lo pides
def ver_para_claude():
    """Foto del monitor donde estás trabajando para que Claude ubique dónde dar clic. Las coordenadas que use después
    son pixeles de ESTA imagen. Regresa (jpg en base64, ancho, alto)."""
    from nucleo import pantalla as PA
    _dpi()
    b64, ancho, alto = PA.captura_para_claude()
    return b64, ancho, alto


def de_imagen_a_pantalla(x, y):
    """Pixeles de la última imagen que vio Claude -> pixeles reales de la pantalla."""
    from nucleo import pantalla as PA
    m = PA.ULTIMA
    if not m.get("rect"):
        raise ValueError("Primero mira la pantalla")
    izq, arriba, der, abajo = m["rect"]
    x = max(0.0, min(float(x), m["w"] - 1)) / m["w"]
    y = max(0.0, min(float(y), m["h"] - 1)) / m["h"]
    return izq + x * (der - izq), arriba + y * (abajo - arriba)


def hacer_ia(accion, x=None, y=None, x2=None, y2=None, cantidad=None):
    """Clic, doble clic, clic derecho, mover, arrastrar o rueda con coordenadas de la última imagen. Regresa la frase."""
    if not (ES_WINDOWS or ES_MAC):
        return "Esto solo funciona en tu PC o en tu Mac"
    if ES_MAC and not permiso_mouse_mac():
        return PERMISO_MOUSE_MAC
    if bloqueada():
        return BLOQUEADA
    if accion == "rueda":
        _rueda(max(-15, min(15, int(cantidad or -3))))
        return "Moví la rueda"
    if x is None or y is None:
        return "Me faltó dónde (x, y en la imagen)"
    px, py = de_imagen_a_pantalla(x, y)
    if accion == "mover":
        _ir(px, py)
        return "Moví el mouse"
    if accion == "arrastrar":
        if x2 is None or y2 is None:
            return "Me faltó a dónde arrastrar (x2, y2)"
        _arrastrar(px, py, *de_imagen_a_pantalla(x2, y2))
        return "Arrastré"
    boton = "der" if accion == "clic_derecho" else "izq"
    _clic(px, py, boton, 2 if accion == "doble_clic" else 1)
    return {"clic": "Di clic", "doble_clic": "Di doble clic", "clic_derecho": "Di clic derecho"}.get(accion, "Di clic")
