"""Los ojos y las manos de Ónix en tu pantalla.

- captura_para_claude(): foto del monitor donde estás trabajando, del tamaño justo para que Claude la lea
  (no la de todos los monitores a resolución completa: sería lenta y cara).
- pegar_texto(): escribe un texto donde está tu cursor (Word, Google Docs, Excel, un correo...) pegándolo de
  golpe, y luego te regresa lo que tenías en el portapapeles.
- ventana_activa(): título y programa de la ventana que tienes al frente (para no teclear en una terminal).
- tu_ventana() / volver_a_tu_ventana(): la última ventana TUYA (no la de Ónix). Si le das clic a la isla
  (Permitir, el cuadro de texto), Ónix regresa ahí antes de escribir o apretar teclas.
- editar_texto_activo(): corrige / mejora / traduce lo que tienes escrito en el cuadro donde está tu cursor.
"""
import base64
import ctypes
import io
import logging
import os
import sys
import time
from ctypes import wintypes

log = logging.getLogger("onix")

ES_WINDOWS = sys.platform == "win32"
LADO_MAX = 1568          # lo más grande que Claude lee sin reducirla él mismo


def _rect_monitor_activo():
    """(izq, arriba, der, abajo) del monitor donde está la ventana que usas, o None."""
    if not ES_WINDOWS:
        return None
    user32 = ctypes.windll.user32

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    hmon = user32.MonitorFromWindow(user32.GetForegroundWindow(), 2)        # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not hmon or not user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
        return None
    r = info.rcMonitor
    return r.left, r.top, r.right, r.bottom


# de qué parte de la pantalla es la última foto que vio Claude (para que su clic caiga donde él vio la cosa)
ULTIMA = {"rect": None, "w": 0, "h": 0}


def captura_para_claude(todas=False):
    """(jpg en base64, ancho, alto) del monitor activo (o de todos), reducida a lo que Claude necesita."""
    if sys.platform == "darwin":
        return _captura_mac(todas)
    from PIL import ImageGrab
    from nucleo import control_pc as CP
    CP._dpi()                                     # pixeles reales: los mismos que usa el clic
    imagen = ImageGrab.grab(all_screens=True)
    rect = None if todas else _rect_monitor_activo()
    vx = vy = 0
    if ES_WINDOWS:
        user32 = ctypes.windll.user32
        vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)    # origen de la pantalla virtual
    if rect and ES_WINDOWS:
        izq, arriba, der, abajo = rect
        imagen = imagen.crop((izq - vx, arriba - vy, der - vx, abajo - vy))
    else:
        rect = (vx, vy, vx + imagen.width, vy + imagen.height)
    imagen = imagen.convert("RGB")
    escala = min(1.0, LADO_MAX / max(imagen.size))
    if escala < 1:
        imagen = imagen.resize((round(imagen.width * escala), round(imagen.height * escala)))
    ULTIMA.update(rect=rect, w=imagen.width, h=imagen.height)
    buf = io.BytesIO()
    imagen.save(buf, "JPEG", quality=82, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii"), imagen.width, imagen.height


def monitor_de_caja(caja, monitores):
    """El monitor (izq, arriba, der, abajo) donde está esa ventana (x, y, ancho, alto): el que tiene su centro o, si
    queda entre dos, el que tiene más pedazo de ella. El primero si no toca ninguno."""
    x, y, an, al = caja
    cx, cy = x + an / 2, y + al / 2
    for r in monitores:
        if r[0] <= cx < r[2] and r[1] <= cy < r[3]:
            return r

    def area(r):
        return max(0, min(r[2], x + an) - max(r[0], x)) * max(0, min(r[3], y + al) - max(r[1], y))
    mejor = max(monitores, key=area)
    return mejor if area(mejor) > 0 else monitores[0]


def rect_de_trabajo_mac():
    """La pantalla donde estás trabajando en la Mac (en puntos): la de la ventana que tienes al frente; si no hay,
    la del mouse; si no, la principal. Con un solo monitor ni pregunta."""
    from nucleo import control_pc as CP
    monitores = CP.monitores()
    if len(monitores) == 1:
        return monitores[0]
    from nucleo import mac as MAC
    v = MAC.ventana_de_trabajo()
    if v:
        return monitor_de_caja(v["caja"], monitores)
    p = CP._cursor()
    return monitor_de_caja((p[0], p[1], 0, 0), monitores) if p else monitores[0]


def _captura_mac(todas=False):
    """La pantalla donde trabajas (antes siempre la principal: con KiCad en el otro monitor Claude no lo veía), en
    JPEG y decodificada ya reducida (el PNG Retina completo tardaba en cada paso)."""
    if not todas:
        try:
            from nucleo import control_pc as CP
            rect = rect_de_trabajo_mac()
            imagen = CP._foto_mac(rect, LADO_MAX)
            escala = min(1.0, LADO_MAX / max(imagen.size))
            if escala < 1:
                imagen = imagen.resize((round(imagen.width * escala), round(imagen.height * escala)))
            ULTIMA.update(rect=rect, w=imagen.width, h=imagen.height)
            buf = io.BytesIO()
            imagen.save(buf, "JPEG", quality=82, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii"), imagen.width, imagen.height
        except Exception as e:
            log.info("Captura de la Mac por pantalla: %s; uso la principal", e)
    from nucleo import mac as MAC
    imagen = MAC.captura(todas).convert("RGB")
    ancho_real, alto_real = imagen.size
    escala = min(1.0, LADO_MAX / max(imagen.size))
    if escala < 1:
        imagen = imagen.resize((round(imagen.width * escala), round(imagen.height * escala)))
    # el mouse de la Mac va en puntos y screencapture saca pixeles (el doble en Retina): el rect va en puntos, si no los
    # clics de Claude caían al doble de lejos
    rect = (0, 0, ancho_real, alto_real)
    if not todas:
        try:
            from nucleo import control_pc as CP
            rect = CP.monitores()[0]
        except Exception:
            pass
    ULTIMA.update(rect=rect, w=imagen.width, h=imagen.height)
    buf = io.BytesIO()
    imagen.save(buf, "JPEG", quality=82, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii"), imagen.width, imagen.height


# ---------------------------------------------------------------- tu ventana (no la de Ónix)
_tuya = {"hwnd": None}
_CLASES_NO = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "NotifyIconOverflowWindow",
              "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow", "Windows.UI.Core.CoreWindow",
              "ForegroundStaging", "MultitaskingViewFrame", "TaskSwitcherWnd"}


def _al_frente_hwnd():
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    return u.GetForegroundWindow()


# ---------------------------------------------------------------- la isla siempre hasta arriba
# Windows deja que otra ventana "siempre arriba" (un menú de otra app, el Administrador de tareas, un video
# flotante) se le ponga encima a la isla y ahí se queda. Cada rato se vuelve a subir, sin robarte el foco.
_u32 = None
if ES_WINDOWS:
    _u32 = ctypes.WinDLL("user32", use_last_error=True)     # propio: no le cambia los argtypes a los demás
    _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.UINT]
    _u32.SetWindowPos.restype = wintypes.BOOL
    _u32.GetForegroundWindow.restype = wintypes.HWND
    _u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _u32.MonitorFromWindow.restype = wintypes.HMONITOR
    _u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    _u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.IsZoomed.argtypes = [wintypes.HWND]


def pantalla_completa(hwnd):
    """True si esa ventana es un video o juego en pantalla completa (ocupa justo todo su monitor y no está
    nomás maximizada)."""
    if not _u32 or not hwnd:
        return False
    clase = ctypes.create_unicode_buffer(128)
    _u32.GetClassNameW(hwnd, clase, 128)
    if clase.value in _CLASES_NO or _u32.IsZoomed(hwnd):
        return False

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    r = wintypes.RECT()
    if not _u32.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    hmon = _u32.MonitorFromWindow(hwnd, 2)
    if not hmon or not _u32.GetMonitorInfoW(hmon, ctypes.byref(info)):
        return False
    m = info.rcMonitor
    return (r.left, r.top, r.right, r.bottom) == (m.left, m.top, m.right, m.bottom)


# Lo que hace que Ónix deje de pelear por quedar arriba: si en poco tiempo tuvo que subirse varias veces es que otra
# ventana «siempre arriba» también se sube sola (una capa de la tarjeta de video, un grabador, un chat flotante). Cada
# subida mueve la isla y su vidrio y Windows los vuelve a componer: eso era el parpadeo «de la nada». Mejor se queda
# quieta un rato y lo anota en el log (qué ventana era) para saber con quién fue.
PELEA_VECES, PELEA_SEG, PELEA_PAUSA = 4, 20.0, 90.0
PAUSA_MAXIMO = 5.0            # con «Encima de todo» solo descansa 5 s de pelear (para no parpadear) y vuelve
_subidas = []                 # cuándo se subió las últimas veces
_pausa_hasta = 0.0
# las ventanas que ya pelearon con la isla: no se van, y cada vez que acababa la pausa volvía la pelea (cuatro
# parpadeos cada dos minutos, «saltones»). Ya que una pelea, la isla la deja en paz mientras exista. {hwnd: clase}
_peleoneras = {}


def mantener_arriba(hwnd, vidrio=None, ahora=None, maximo=False):
    """Pone la isla otra vez arriba de todo (HWND_TOPMOST) sin activarla, con su vidrio pegado abajo en el mismo
    movimiento. Solo se mueve si de verdad hay algo tapándola. Normal: si al frente tienes algo en pantalla completa
    (un video, un juego) no se le encima, y si otra app se le encima una y otra vez se rinde 90 s. maximo (Ajustes ›
    La isla › Encima › De todo): también sobre la pantalla completa, y de pelear solo descansa 5 s."""
    global _pausa_hasta
    if not _u32 or not hwnd:
        return False
    try:
        frente = _u32.GetForegroundWindow()
        if not maximo and frente and frente != hwnd and pantalla_completa(frente):
            return False
        tapa = quien_la_tapa(hwnd)
        if not tapa:
            # volver a ponerla arriba si ya está ahí la pasaba encima de su ventana de vidrio y Windows dejaba de
            # dibujar el vidrio un instante: se veía un parpadeo cada segundo y medio
            return True
        ahora = time.time() if ahora is None else ahora
        if ahora < _pausa_hasta:
            return False
        if en_pelea(_subidas, ahora):
            del _subidas[:]
            if not maximo:
                # con quien pelea una vez, pelea siempre (una capa de Lenovo, de la tarjeta de video, un chat
                # flotante): se queda arriba de la isla y ya no se vuelve a pelear con ella
                _peleoneras[int(tapa)] = _clase(tapa)
                log.info("Isla: «%s» (%s) se me encima una y otra vez; ya no me peleo con esa ventana",
                         _clase(tapa), _programa(tapa))
                return False
            _pausa_hasta = ahora + PAUSA_MAXIMO
            log.info("Isla: «%s» (%s) se me encima una y otra vez; dejo de subirme %d s para no parpadear",
                     _clase(tapa), _programa(tapa), int(PAUSA_MAXIMO))
            return False
        _subidas.append(ahora)
        _anotar_tapa(tapa, ahora)
        return _subir(hwnd, vidrio)
    except Exception:
        return False


_anotada = ["", 0.0]


def _anotar_tapa(tapa, ahora):
    """En el log, quién la tapó (una vez por ventana cada 5 minutos): si vuelve a parpadear, ahí dice con quién fue."""
    clase = _clase(tapa)
    if clase != _anotada[0] or ahora - _anotada[1] > 300:
        _anotada[0], _anotada[1] = clase, ahora
        log.info("Isla: me subí porque «%s» (%s) me tapaba", clase, _programa(tapa))


def en_pelea(subidas, ahora):
    """¿Ya se subió PELEA_VECES veces en los últimos PELEA_SEG segundos? (limpia las viejas de la lista)"""
    subidas[:] = [t for t in subidas if ahora - t <= PELEA_SEG]
    return len(subidas) >= PELEA_VECES


def _subir(hwnd, vidrio=None):
    """La isla hasta arriba y el vidrio justo abajo, las dos en un solo movimiento (DeferWindowPos): así Windows no
    dibuja ni un cuadro con el vidrio en otro lado."""
    u = ctypes.windll.user32
    banderas = 0x0001 | 0x0002 | 0x0010 | 0x0200          # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
    if vidrio:
        try:
            u.BeginDeferWindowPos.restype = wintypes.HANDLE
            u.DeferWindowPos.restype = wintypes.HANDLE
            u.DeferWindowPos.argtypes = [wintypes.HANDLE, wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, wintypes.UINT]
            u.EndDeferWindowPos.argtypes = [wintypes.HANDLE]
            lote = u.BeginDeferWindowPos(2)
            if lote:
                lote = u.DeferWindowPos(lote, wintypes.HWND(hwnd), wintypes.HWND(-1), 0, 0, 0, 0, banderas)
            if lote:
                lote = u.DeferWindowPos(lote, wintypes.HWND(vidrio), wintypes.HWND(hwnd), 0, 0, 0, 0, banderas)
            if lote and u.EndDeferWindowPos(lote):
                return True
        except Exception:
            pass
    return bool(_u32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, banderas))


def es_capa(estilo_ex, rect, monitor):
    """¿Es una capa encima de toda la pantalla y no una ventana? Transparente a los clics (la de la tarjeta de video,
    un grabador), o «en capas» que no se activa y cubre todo su monitor (la que oscurece o desenfoca la pantalla en
    las Lenovo con Glance, los avisos de algunos programas)."""
    if estilo_ex & 0x00000020:                             # WS_EX_TRANSPARENT
        return True
    if not monitor or not (estilo_ex & 0x00080000):        # WS_EX_LAYERED
        return False
    if not (estilo_ex & (0x08000000 | 0x00000080)):        # WS_EX_NOACTIVATE o WS_EX_TOOLWINDOW
        return False
    izq, arr, der, aba = rect
    m_izq, m_arr, m_der, m_aba = monitor
    return izq <= m_izq and arr <= m_arr and der >= m_der and aba >= m_aba


def estorba(visible, de_onix, oculta, rect, estilo_ex, rect_isla, monitor=None):
    """¿Esa ventana, que está más arriba, de verdad tapa la isla? No cuentan: las de Ónix (su vidrio, un menú), las
    que no se ven, las que Windows tiene «ocultas» (apps suspendidas, otro escritorio), las que no tocan el pedazo
    donde está la isla (la barra de tareas, un aviso en la esquina) ni las capas encima de toda la pantalla (es_capa:
    siempre se vuelven a subir y pelear con ellas era parpadear)."""
    if not visible or de_onix or oculta:
        return False
    if es_capa(estilo_ex, rect, monitor):
        return False
    izq, arr, der, aba = rect
    if der <= izq or aba <= arr:
        return False
    i2, a2, d2, b2 = rect_isla
    return izq < d2 and der > i2 and arr < b2 and aba > a2


def peleonera(hwnd, clase):
    """¿Esa ventana ya peleó con la isla? (la misma ventana: si Windows reusa el número para otra, no cuenta)"""
    return _peleoneras.get(int(hwnd or 0)) == clase


def monitor_de(hwnd):
    """(izq, arriba, der, abajo) del monitor donde está esa ventana, o None."""
    if not _u32 or not hwnd:
        return None

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    try:
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        hmon = _u32.MonitorFromWindow(wintypes.HWND(hwnd), 2)
        if not hmon or not _u32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            return None
        m = info.rcMonitor
        return (m.left, m.top, m.right, m.bottom)
    except Exception:
        return None


def _rect(hwnd):
    r = wintypes.RECT()
    if not ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
        return (0, 0, 0, 0)
    return (r.left, r.top, r.right, r.bottom)


def _rect_visible(hwnd):
    """El pedazo de la ventana que sí existe (la isla es una ventana grande recortada a lo que se ve)."""
    izq, arr, der, aba = _rect(hwnd)
    try:
        caja = wintypes.RECT()
        if ctypes.windll.user32.GetWindowRgnBox(wintypes.HWND(hwnd), ctypes.byref(caja)) > 1:      # hay recorte
            return (izq + caja.left, arr + caja.top, izq + caja.right, arr + caja.bottom)
    except Exception:
        pass
    return (izq, arr, der, aba)


def _oculta(hwnd):
    try:
        v = wintypes.DWORD()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(v), ctypes.sizeof(v))   # DWMWA_CLOAKED
        return bool(v.value)
    except Exception:
        return False


def _programa(hwnd):
    """El nombre del programa dueño de esa ventana («Discord.exe»), para el log."""
    try:
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = wintypes.HANDLE
        h = k.OpenProcess(0x1000, False, _pid(hwnd))                 # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return "?"
        try:
            buf, n = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
            if k.QueryFullProcessImageNameW(wintypes.HANDLE(h), 0, buf, ctypes.byref(n)):
                return os.path.basename(buf.value)
        finally:
            k.CloseHandle(wintypes.HANDLE(h))
    except Exception:
        pass
    return "?"


def quien_la_tapa(hwnd):
    """La ventana de otra app que de verdad está encima de la isla, o None."""
    try:
        u = ctypes.windll.user32
        u.GetWindow.restype = wintypes.HWND
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        isla = _rect_visible(hwnd)
        monitor = monitor_de(hwnd)
        w = u.GetWindow(wintypes.HWND(hwnd), 3)         # GW_HWNDPREV: la que está justo encima
        for _ in range(400):
            if not w:
                return None
            if estorba(bool(u.IsWindowVisible(w)), es_de_onix(w), _oculta(w), _rect(w),
                       u.GetWindowLongW(w, -20) & 0xFFFFFFFF, isla, monitor) and not (
                           _peleoneras and peleonera(w, _clase(w))):
                return w
            w = u.GetWindow(w, 3)
        return None
    except Exception:
        return None


def ya_arriba(hwnd):
    """¿Nada de otra app está tapando esta ventana?"""
    return quien_la_tapa(hwnd) is None


def _pid(hwnd):
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    return pid.value


def _clase(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(wintypes.HWND(hwnd), buf, 256)
    return buf.value


def es_de_onix(hwnd):
    return bool(hwnd) and _pid(hwnd) == os.getpid()


def _es_tuya(hwnd):
    return bool(hwnd) and not es_de_onix(hwnd) and _clase(hwnd) not in _CLASES_NO


def vigilar_tu_ventana():
    """Hilo que recuerda la última ventana tuya que tuviste al frente (no Ónix ni la barra de tareas)."""
    if not ES_WINDOWS:
        return
    import threading

    def bucle():
        while True:
            try:
                h = _al_frente_hwnd()
                if _es_tuya(h):
                    _tuya["hwnd"] = h
            except Exception:
                pass
            time.sleep(0.3)
    threading.Thread(target=bucle, daemon=True, name="tu-ventana").start()


def tu_ventana():
    """La ventana donde estás trabajando: la de al frente, o si Ónix está al frente, la última tuya."""
    if not ES_WINDOWS:
        return None
    h = _al_frente_hwnd()
    if _es_tuya(h):
        return h
    h = _tuya["hwnd"]
    return h if h and ctypes.windll.user32.IsWindow(wintypes.HWND(h)) else None


def volver_a_tu_ventana():
    """Si Ónix quedó al frente (le diste clic a la isla), te regresa a tu ventana. True si tu ventana está al frente."""
    if sys.platform == "darwin":
        from nucleo import mac as MAC
        if not MAC.onix_al_frente():
            return True
        v = MAC.ventana_de_trabajo()             # la de enfrente que no es de Ónix: donde estabas
        return bool(v) and MAC.activar_app(v["pid"])
    if not ES_WINDOWS:
        return True
    if _es_tuya(_al_frente_hwnd()):
        return True
    destino = tu_ventana()
    if not destino:
        return False
    from nucleo import controles as W
    W._al_frente(destino)
    time.sleep(0.1)
    return _al_frente_hwnd() == destino


def ventana_activa(hwnd=None):
    """(título, programa.exe) de la ventana donde estás trabajando (si Ónix está al frente, la tuya de antes)."""
    if sys.platform == "darwin":
        from nucleo import mac as MAC
        return MAC.ventana_activa()
    if not ES_WINDOWS:
        return "", ""
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = hwnd or tu_ventana() or user32.GetForegroundWindow()
    largo = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(largo + 1)
    user32.GetWindowTextW(hwnd, buf, largo + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x1000, False, pid.value)                          # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        try:
            ruta = ctypes.create_unicode_buffer(1024)
            tam = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, ruta, ctypes.byref(tam)):
                exe = os.path.basename(ruta.value)
        finally:
            k32.CloseHandle(h)
    return buf.value, exe


_TERMINALES = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "wt.exe", "conhost.exe",
               "openconsole.exe", "bash.exe", "wsl.exe", "mintty.exe", "alacritty.exe", "wezterm-gui.exe",
               "ubuntu.exe", "putty.exe", "kitty.exe"}


def es_terminal(titulo, exe):
    """En una terminal, lo que se teclea se EJECUTA: ahí sí hay que preguntar."""
    t = (titulo or "").lower().strip()
    return ((exe or "").lower() in _TERMINALES or t in ("ejecutar", "run")
            or any(x in t for x in ("windows powershell", "símbolo del sistema", "command prompt", "cmd.exe")))


def pegar_texto(texto):
    """Escribe el texto donde está tu cursor pegándolo (rápido y con acentos y saltos de línea bien), y luego
    deja tu portapapeles como estaba."""
    from nucleo import acciones as A
    volver_a_tu_ventana()
    antes = None
    if ES_WINDOWS or sys.platform == "darwin":
        try:
            antes = A._texto_portapapeles()
        except Exception:
            antes = None
    r = A.copiar(texto)
    if not r.startswith("Copiado"):
        return r
    time.sleep(0.05)
    if sys.platform == "darwin":
        from nucleo import control_pc as CP
        if CP.teclas_mac("cmd+v"):                # sin Accesibilidad: lo intenta por System Events
            A.atajo("pegar")
    else:
        A.atajo("pegar")
    # que la app termine de pegar antes de devolverte lo tuyo (en la Mac, una app ocupada como KiCad redibujando tomaba
    # el cmd+v tarde y pegaba lo que tenías antes: 1 s)
    time.sleep(1.0 if sys.platform == "darwin" else 0.45)
    if antes:
        A.copiar(antes)
    return f"Escribí {len(texto)} caracteres donde está tu cursor"


# ---------------------------------------------------------------- corregir / mejorar / traducir lo que escribiste
_OFFICE = {"winword.exe", "excel.exe", "powerpnt.exe", "onenote.exe", "outlook.exe", "olk.exe"}
_EDITORES = {"code.exe", "cursor.exe", "windsurf.exe", "devenv.exe", "idea64.exe", "pycharm64.exe", "webstorm64.exe",
             "sublime_text.exe", "notepad++.exe", "zed.exe", "rider64.exe", "clion64.exe", "android studio.exe", "studio64.exe"}
_MARCA = "\u2063onix\u2063"


class SinTexto(RuntimeError):
    pass


class EnOffice(LookupError):
    """Estás en Word/Excel/Outlook: eso va con sus herramientas, para no perder el formato."""


def editar_texto_activo(transformar, maximo=8000):
    """Toma lo que tienes escrito en el cuadro donde está tu cursor (Ctrl+A, Ctrl+C), lo pasa por
    transformar(texto) -> texto nuevo y lo reemplaza (Ctrl+A y pegar). Tu portapapeles queda como estaba.
    Regresa (antes, después). RuntimeError con la frase para el usuario si no se puede; EnOffice si
    estás en Word/Excel/Outlook (eso va con sus herramientas, para no perder el formato)."""
    from nucleo import acciones as A
    from nucleo import controles as W
    if not ES_WINDOWS:
        texto = "hola como estas"
        return texto, transformar(texto)
    if not volver_a_tu_ventana():
        raise RuntimeError("No sé en qué ventana estás escribiendo; dale clic al cuadro de texto y repítemelo")
    hwnd = _al_frente_hwnd()
    titulo, exe = ventana_activa(hwnd)
    if es_terminal(titulo, exe):
        raise RuntimeError("En la terminal no lo hago")
    if (exe or "").lower() in _OFFICE:
        raise EnOffice("office")
    if (exe or "").lower() in _EDITORES:
        raise RuntimeError("En un editor de código no lo hago así, reemplazaría todo el archivo")
    try:
        guardado = A._texto_portapapeles()
    except Exception:
        guardado = None
    try:
        texto = ""
        for espera in (0.25, 0.6):                 # algunas apps tardan en llenar el portapapeles
            A.copiar(_MARCA)
            A.atajo("seleccionar_todo")
            time.sleep(0.08)
            A.atajo("copiar")
            time.sleep(espera)
            texto = A._texto_portapapeles()
            if texto and texto != _MARCA:
                break
        if not texto or texto == _MARCA or not texto.strip():
            raise SinTexto("No encontré texto donde está tu cursor; dale clic al cuadro donde escribiste y repítemelo")
        if len(texto) > maximo:
            A.tecla(0x23)                          # Fin: que no se quede todo seleccionado
            raise RuntimeError("Es demasiado texto para hacerlo así; pásamelo por partes")
        try:
            nuevo = (transformar(texto) or "").strip()
        except Exception:
            A.tecla(0x23)                          # Fin: que tu texto no se quede todo seleccionado
            raise
        if not nuevo:
            A.tecla(0x23)
            raise RuntimeError("No pude corregirlo, Claude no contestó")
        if nuevo == texto.strip():
            A.tecla(0x23)
            return texto, texto
        if _al_frente_hwnd() != hwnd:              # te moviste mientras pensaba: regreso a esa ventana
            W._al_frente(hwnd)
        A.atajo("seleccionar_todo")
        time.sleep(0.08)
        A.copiar(nuevo)
        time.sleep(0.05)
        A.atajo("pegar")
        time.sleep(0.45)
        return texto, nuevo
    finally:
        if guardado:
            A.copiar(guardado)


def texto_seleccionado():
    """Lo que tienes seleccionado en tu ventana (Ctrl+C sin tocar tu portapapeles), o "" si no hay nada."""
    from nucleo import acciones as A
    if not ES_WINDOWS or not volver_a_tu_ventana():
        return ""
    try:
        guardado = A._texto_portapapeles()
    except Exception:
        guardado = None
    try:
        A.copiar(_MARCA)
        A.atajo("copiar")
        for _ in range(6):
            time.sleep(0.1)
            t = A._texto_portapapeles()
            if t and t != _MARCA:
                return t.strip()
        return ""
    finally:
        if guardado:
            A.copiar(guardado)


def estilo_win11(hwnd, oscuro=True, esquinas=2, fondo=None):
    """Windows 11: barra de título oscura, esquinas redondas (2 = normales, 3 = chicas) y, si se pide, el material del
    sistema detrás (2 = Mica para ventanas, 3 = Acrylic para menús). En Windows 10 o en la Mac no hace nada."""
    import sys
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        import ctypes
        dwm = ctypes.windll.dwmapi
        def poner(attr, valor):
            v = ctypes.c_int(int(valor))
            return dwm.DwmSetWindowAttribute(ctypes.c_void_p(int(hwnd)), ctypes.c_uint(attr), ctypes.byref(v), ctypes.sizeof(v))
        poner(20, 1 if oscuro else 0)                 # DWMWA_USE_IMMERSIVE_DARK_MODE
        if esquinas is not None:
            poner(33, esquinas)                       # DWMWA_WINDOW_CORNER_PREFERENCE
        if fondo is not None:
            poner(38, fondo)                          # DWMWA_SYSTEMBACKDROP_TYPE (Windows 11 22H2+)
        return True
    except Exception:
        return False
