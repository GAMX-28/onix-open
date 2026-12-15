"""El vidrio de la isla en Windows, con el motor de composición de Windows (Windows.UI.Composition).

Es lo que usan las apps de Windows 11 para su Acrylic con esquinas de cualquier radio: el fondo que Windows ya da
desenfocado (el «host backdrop», el mismo de los menús), recortado con un rectángulo redondeado suavizado y con un
tinte encima. Va en una ventana sin fondo propio (WS_EX_NOREDIRECTIONBITMAP: solo se ve lo que pinta la composición),
del tamaño de la ventana de la isla y pegada abajo de ella. La página manda la forma de la isla y de la burbuja
cuadro por cuadro, igual que en la Mac, y aquí solo cambian números de la composición: no se mueve ninguna ventana,
por eso la animación no se traba.

Para no tumbar a Ónix si algo de Windows no cuadra, probar_aparte() corre todo primero en otro proceso; solo si sale
bien se pone de verdad. Con «Efectos de transparencia» apagado o el ahorro de batería prendido no se pone: la página
pinta su fondo sólido. En otra cosa que no sea Windows, disponible() da False y nada más se llama.
"""
import sys

DWMWA_USE_HOSTBACKDROPBRUSH = 17
# el tinte: el verde casi negro de Obsidiana a 32 %. Junto con el velo de la página (el mismo de la Mac) deja el vidrio
# como el Liquid Glass de la Mac: oscuro lo justo para que los grises se lean, con el color de atrás asomándose (en una
# captura de la Mac el vidrio queda en ~22 % de brillo). El de Windows no se ajusta solo a lo de atrás como el de la
# Mac, por eso el tinte fijo. Se cambia con «vidrio_tinte_win» (0 a 60) en config.json.
TINTE = (0x52, 15, 18, 17)          # (alfa, rojo, verde, azul)


def tinte(por_ciento=None):
    """El tinte con la opacidad pedida (en por ciento, de 0 a 60); sin nada, el de fábrica."""
    if por_ciento is None:
        return TINTE
    try:
        a = round(max(0.0, min(60.0, float(por_ciento))) * 2.55)
    except (TypeError, ValueError):
        return TINTE
    return (a,) + TINTE[1:]
PELEA_VECES, PELEA_SEG, PELEA_PAUSA = 4, 20.0, 90.0


def nada_en_medio(medias, visible):
    """medias: [(visible, (izq, arriba, der, abajo))] de las ventanas entre la isla y el vidrio. True si ninguna que se
    vea se cruza con lo que se ve del vidrio."""
    l, t, r, b = visible
    for vis, (wl, wt_, wr, wb) in medias:
        if vis and wl < r and wr > l and wt_ < b and wb > t:
            return False
    return True


def pelea(subidas, ahora):
    """¿Ya se reacomodó PELEA_VECES veces en los últimos PELEA_SEG segundos? (limpia las viejas)"""
    subidas[:] = [t for t in subidas if ahora - t <= PELEA_SEG]
    return len(subidas) >= PELEA_VECES


_NOMBRE_CAPSULA = b"winrt.interface"
_IID_INTEROP = "29E691FA-4567-4DCA-B319-D0F207EB6807"   # ICompositorDesktopInterop
_api = None
_cola = None                        # la cola de despacho del hilo de la ventana (la composición la necesita)


def version():
    try:
        return sys.getwindowsversion().build
    except AttributeError:
        return 0


def _cargar():
    global _api
    if _api is not None:
        return _api
    import ctypes
    from ctypes import wintypes as wt

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", wt.DWORD), ("BatteryFullLifeTime", wt.DWORD)]

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", ctypes.c_void_p),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE),
                    ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                    ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON)]

    class OPCIONES_COLA(ctypes.Structure):      # DispatcherQueueOptions
        _fields_ = [("dwSize", wt.DWORD), ("threadType", ctypes.c_int), ("apartmentType", ctypes.c_int)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32")
    dwm = ctypes.WinDLL("dwmapi")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                       ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    user32.CreateWindowExW.restype = wt.HWND
    user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
    user32.RegisterClassExW.restype = wt.ATOM
    user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
    user32.SetWindowPos.restype = wt.BOOL
    user32.SetWindowRgn.argtypes = [wt.HWND, wt.HRGN, wt.BOOL]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.DestroyWindow.argtypes = [wt.HWND]
    user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
    gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
    gdi32.CreateRectRgn.restype = wt.HRGN
    dwm.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    dwm.DwmSetWindowAttribute.restype = ctypes.c_long
    kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wt.HMODULE
    papi = ctypes.pythonapi
    papi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
    papi.PyCapsule_GetPointer.restype = ctypes.c_void_p
    papi.PyCapsule_New.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_void_p]
    papi.PyCapsule_New.restype = ctypes.py_object
    _api = dict(ct=ctypes, wt=wt, user32=user32, gdi32=gdi32, dwm=dwm, kernel32=kernel32, papi=papi,
                SPS=SYSTEM_POWER_STATUS, WNDCLASSEXW=WNDCLASSEXW, OPCIONES_COLA=OPCIONES_COLA)
    return _api


def transparencia_prendida():
    """Configuración > Personalización > Colores > Efectos de transparencia."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "EnableTransparency")[0] != 0
    except OSError:
        return True
    except ImportError:
        return False


def ahorro_de_bateria():
    try:
        a = _cargar()
        s = a["SPS"]()
        return bool(a["kernel32"].GetSystemPowerStatus(a["ct"].byref(s))) and s.SystemStatusFlag == 1
    except Exception:
        return False


def disponible():
    """¿Se puede poner el vidrio aquí? Windows 10 1903 o más nuevo (el recorte redondeado de la composición), con las
    librerías de Windows de Ónix, la transparencia prendida y sin ahorro de batería."""
    if sys.platform != "win32" or version() < 18362:
        return False
    try:
        import winrt.windows.ui.composition  # noqa: F401
        import winrt.windows.ui.composition.desktop  # noqa: F401
        import winrt.runtime.interop  # noqa: F401
    except Exception:
        return False
    return transparencia_prendida() and not ahorro_de_bateria()


def _asegurar_cola():
    """La composición necesita una cola de despacho en el hilo de la ventana (el de Qt, que ya bombea mensajes)."""
    global _cola
    if _cola is not None:
        return
    a = _cargar()
    ct = a["ct"]
    op = a["OPCIONES_COLA"](ct.sizeof(a["OPCIONES_COLA"]), 2, 0)      # este hilo, sin tocar su COM
    ctl = ct.c_void_p()
    f = ct.WinDLL("CoreMessaging").CreateDispatcherQueueController
    f.argtypes = [a["OPCIONES_COLA"], ct.POINTER(ct.c_void_p)]
    f.restype = ct.c_long
    hr = f(op, ct.byref(ctl))
    if hr != 0:
        raise OSError(f"CreateDispatcherQueueController: {hr & 0xFFFFFFFF:#x}")
    _cola = ctl                     # se queda viva mientras viva Ónix


def _clase_ventana():
    a = _cargar()
    ct = a["ct"]
    wc = a["WNDCLASSEXW"]()
    wc.cbSize = ct.sizeof(wc)
    wc.lpfnWndProc = ct.cast(a["user32"].DefWindowProcW, ct.c_void_p).value
    wc.hInstance = a["kernel32"].GetModuleHandleW(None)
    wc.lpszClassName = "OnixVidrio"
    a["user32"].RegisterClassExW(ct.byref(wc))      # si ya existe, da 0 y no importa
    return wc.hInstance


def rect_de(hwnd):
    """(x, y, ancho, alto) de una ventana en pixeles reales de la pantalla."""
    a = _cargar()
    r = a["wt"].RECT()
    a["user32"].GetWindowRect(a["wt"].HWND(hwnd), a["ct"].byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


class VidrioComp:
    """La ventana del vidrio y sus piezas de composición (una por forma: la isla y la burbuja)."""

    def __init__(self, piezas=2, color=TINTE):
        a = _cargar()
        self.a = a
        ct, wt, u = a["ct"], a["wt"], a["user32"]
        _asegurar_cola()
        hinst = _clase_ventana()
        # sin fondo propio, de herramienta (no sale en la barra), no se activa, siempre arriba y sin clics
        estilo_ex = 0x00200000 | 0x00000080 | 0x08000000 | 0x00000008 | 0x00000020
        self.hwnd = u.CreateWindowExW(estilo_ex, "OnixVidrio", None, 0x80000000, -200, -200, 10, 10,
                                      None, None, hinst, None)
        if not self.hwnd:
            raise OSError(f"CreateWindowExW: {ct.get_last_error()}")
        si = wt.BOOL(1)
        a["dwm"].DwmSetWindowAttribute(self.hwnd, DWMWA_USE_HOSTBACKDROPBRUSH, ct.byref(si), ct.sizeof(si))
        from winrt.windows.ui import Color
        from winrt.windows.ui.composition import Compositor
        self.comp = Compositor()
        self.objetivo = self._objetivo(self.comp, self.hwnd)
        self.raiz = self.comp.create_container_visual()
        self.objetivo.root = self.raiz
        self.piezas = []
        for _ in range(piezas):
            caja = self.comp.create_container_visual()
            geo = self.comp.create_rounded_rectangle_geometry()
            caja.clip = self.comp.create_geometric_clip_with_geometry(geo)
            fondo = self.comp.create_sprite_visual()
            fondo.brush = self.comp.create_host_backdrop_brush()       # lo de atrás, ya desenfocado por Windows
            tinte = self.comp.create_sprite_visual()
            tinte.brush = self.comp.create_color_brush_with_color(Color(*color))
            caja.children.insert_at_top(fondo)
            caja.children.insert_at_top(tinte)
            caja.is_visible = False
            self.raiz.children.insert_at_top(caja)
            self.piezas.append({"caja": caja, "geo": geo, "fondo": fondo, "tinte": tinte, "ultimo": None})
        u.ShowWindow(self.hwnd, 4)      # SW_SHOWNOACTIVATE: fuera de la pantalla hasta que se acomode

    def _objetivo(self, comp, hwnd):
        """ICompositorDesktopInterop::CreateDesktopWindowTarget: lo único que no trae la librería de Windows."""
        import uuid
        from winrt.runtime.interop import as_interface, wrap_interface
        from winrt.windows.ui.composition.desktop import DesktopWindowTarget
        a = self.a
        ct, wt, papi = a["ct"], a["wt"], a["papi"]
        capsula = as_interface(comp, uuid.UUID(_IID_INTEROP))
        p = papi.PyCapsule_GetPointer(capsula, _NOMBRE_CAPSULA)
        tabla = ct.cast(p, ct.POINTER(ct.POINTER(ct.c_void_p)))[0]
        crear = ct.WINFUNCTYPE(ct.c_long, ct.c_void_p, wt.HWND, wt.BOOL, ct.POINTER(ct.c_void_p))(tabla[3])
        salida = ct.c_void_p()
        hr = crear(p, hwnd, True, ct.byref(salida))
        if hr != 0 or not salida.value:
            raise OSError(f"CreateDesktopWindowTarget: {hr & 0xFFFFFFFF:#x}")
        return wrap_interface(papi.PyCapsule_New(salida.value, _NOMBRE_CAPSULA, None), DesktopWindowTarget)

    def colocar(self, x, y, ancho, alto, encima=None, ahora=None):
        """Mismo lugar y tamaño que la ventana de la isla, justo abajo de ella (pixeles reales). Si ya está ahí, solo
        se acomoda abajo de la isla (moverla o cambiarle el tamaño otra vez hace que Windows recomponga todo)."""
        import time
        u = self.a["user32"]
        detras = self.a["wt"].HWND(encima) if encima else self.a["wt"].HWND(-1)
        lugar = (int(x), int(y), int(ancho), int(alto))
        if lugar == getattr(self, "_lugar", None):
            if encima and self._justo_abajo(encima):
                return                  # ya está en su lugar: tocarla otra vez hace que el vidrio parpadee
            ahora = time.time() if ahora is None else ahora
            if not hasattr(self, "_subidas"):
                self._subidas, self._pausa = [], 0.0
            if ahora < self._pausa:
                return
            if pelea(self._subidas, ahora):
                # otra ventana se mete una y otra vez entre la isla y el vidrio: cada vez que se reacomodaba, Windows
                # recomponía el vidrio y se veía un parpadeo (escritorio, algunas apps). Esa ventana ya no cuenta
                # mientras exista (antes solo se pausaba 90 s y luego volvía a parpadear: los «saltones»).
                del self._subidas[:]
                import logging
                quien = self._apartar_las_de_en_medio(encima)
                if not quien:
                    self._pausa = ahora + PELEA_PAUSA
                logging.getLogger("onix").info("Vidrio: «%s» se mete entre la isla y el vidrio una y otra vez; %s",
                                               ", ".join(quien) or self._quien_en_medio(encima),
                                               "ya no la cuento" if quien else f"lo dejo quieto {int(PELEA_PAUSA)} s")
                return
            self._subidas.append(ahora)
            # SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
            u.SetWindowPos(self.hwnd, detras, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0200)
            return
        self._lugar = lugar
        u.SetWindowPos(self.hwnd, detras, *lugar, 0x0010 | 0x0200)

    def _en_medio(self, encima):
        """[(hwnd, visible, (izq, arriba, der, abajo))] de las ventanas entre la isla y el vidrio que sí cuentan, o
        None si el vidrio no está abajo de la isla. No cuentan las capas de toda la pantalla (no tapan nada: el vidrio
        toma lo que hay atrás de él, no lo que tiene encima) ni las que ya pelearon."""
        ct, wt, u = self.a["ct"], self.a["wt"], self.a["user32"]
        u.GetWindow.restype = wt.HWND
        u.GetWindow.argtypes = [wt.HWND, wt.UINT]
        u.GetWindowLongW.argtypes = [wt.HWND, ct.c_int]
        from nucleo import pantalla as PA
        monitor = PA.monitor_de(encima)
        apartadas = getattr(self, "_apartadas", {})
        medias, w = [], u.GetWindow(wt.HWND(encima), 2)          # GW_HWNDNEXT
        for _ in range(60):
            if not w:
                return None
            if int(w) == int(self.hwnd):
                return medias
            r = wt.RECT()
            u.GetWindowRect(w, ct.byref(r))
            rect = (r.left, r.top, r.right, r.bottom)
            if not PA.es_capa(u.GetWindowLongW(w, -20) & 0xFFFFFFFF, rect, monitor) and not (
                    apartadas and apartadas.get(int(w)) == self._clase(w)):
                medias.append((int(w), bool(u.IsWindowVisible(w)), rect))
            w = u.GetWindow(w, 2)
        return None

    def _clase(self, w):
        buf = self.a["ct"].create_unicode_buffer(128)
        self.a["user32"].GetClassNameW(self.a["wt"].HWND(w), buf, 128)
        return buf.value

    def _apartar_las_de_en_medio(self, encima):
        """Las ventanas que se ven entre la isla y el vidrio ya no cuentan (mientras existan). Sus clases, para el
        log."""
        if not hasattr(self, "_apartadas"):
            self._apartadas = {}
        quien = []
        try:
            for w, vis, r in self._en_medio(encima) or []:
                if vis and not nada_en_medio([(vis, r)], self._visible()):
                    self._apartadas[int(w)] = self._clase(w)
                    quien.append(self._apartadas[int(w)])
        except Exception:
            pass
        return quien

    def _visible(self):
        """Lo que de verdad se ve del vidrio (su recorte), en pixeles de la pantalla."""
        x, y, w, h = getattr(self, "_lugar", (0, 0, 0, 0))
        rx, ry, rw, rh = getattr(self, "_recorte", (0, 0, w, h))
        return (x + rx, y + ry, x + rx + rw, y + ry + rh)

    def _justo_abajo(self, encima):
        """¿El vidrio ya está abajo de la isla sin nada que se vea en medio? Una ventana que se metió entre las dos
        pero no toca la isla (la barra de tareas, un aviso en la esquina) no cuenta: reacomodar por ella era parpadear
        de gusto."""
        try:
            medias = self._en_medio(encima)
            return medias is not None and nada_en_medio([(v, r) for _, v, r in medias], self._visible())
        except Exception:
            return False

    def _quien_en_medio(self, encima):
        try:
            for w, vis, r in self._en_medio(encima) or []:
                if vis and not nada_en_medio([(vis, r)], self._visible()):
                    return self._clase(w)
        except Exception:
            pass
        return "otra ventana"

    def recortar(self, x, y, ancho, alto):
        """Solo esta parte de la ventana existe (la misma que deja ver la isla): fuera de ahí los clics pasan. El mismo
        recorte otra vez no se vuelve a poner: cada SetWindowRgn hace que Windows recomponga la ventana (un tirón)."""
        caja = (int(x), int(y), int(ancho), int(alto))
        if caja == getattr(self, "_recorte", None):
            return
        self._recorte = caja
        rgn = self.a["gdi32"].CreateRectRgn(caja[0], caja[1], caja[0] + caja[2], caja[1] + caja[3])
        self.a["user32"].SetWindowRgn(self.hwnd, rgn, True)       # Windows se queda con la región

    def forma(self, lista, escala=1.0):
        """lista: [[x, y, ancho, alto, esquina, opacidad], ...] en pixeles de la página; escala: pixeles reales por
        pixel de la página."""
        for i, p in enumerate(self.piezas):
            caja = p["caja"]
            if i >= len(lista) or float(lista[i][5]) < 0.01:
                if p["ultimo"] is not None:
                    caja.is_visible = False
                    p["ultimo"] = None
                continue
            x, y, w, h, r, op = (float(n) * (escala if k < 5 else 1) for k, n in enumerate(lista[i][:6]))
            r = max(0.0, min(r, w / 2, h / 2))
            nuevo = (round(x, 1), round(y, 1), round(w, 1), round(h, 1), round(r, 1), round(op, 2))
            if nuevo == p["ultimo"]:
                continue
            caja.offset = (x, y, 0.0)
            caja.size = (w, h)
            p["geo"].size = (w, h)
            p["geo"].corner_radius = (r, r)
            p["fondo"].size = (w, h)
            p["tinte"].size = (w, h)
            caja.opacity = max(0.0, min(1.0, op))
            if p["ultimo"] is None:
                caja.is_visible = True
            p["ultimo"] = nuevo

    def bombear(self, ms=200):
        """Para la prueba aparte: atiende los mensajes de Windows un rato (en Ónix lo hace Qt)."""
        import time
        a = self.a
        msg = a["wt"].MSG()
        fin = time.time() + ms / 1000
        while time.time() < fin:
            while a["user32"].PeekMessageW(a["ct"].byref(msg), None, 0, 0, 1):
                a["user32"].TranslateMessage(a["ct"].byref(msg))
                a["user32"].DispatchMessageW(a["ct"].byref(msg))
            time.sleep(0.01)

    def quitar(self):
        try:
            self.raiz.children.remove_all()
        except Exception:
            pass
        try:
            self.a["user32"].DestroyWindow(self.hwnd)
        except Exception:
            pass


def probar():
    """Todo el camino del vidrio en una ventana de prueba fuera de la pantalla. True si salió bien."""
    v = VidrioComp()
    v.colocar(-400, -400, 200, 120)
    v.recortar(0, 0, 200, 120)
    v.forma([[10, 10, 180, 100, 28, 1.0], [10, 10, 36, 36, 18, 0.5]])
    v.bombear(250)
    v.forma([])
    v.bombear(50)
    v.quitar()
    return True


def probar_aparte(raiz, timeout=20):
    """Corre probar() en otro proceso: si Windows truena con algo, truena allá y no Ónix. (ok, detalle)"""
    import subprocess
    codigo = ("import sys\nfrom nucleo import vidrio_win as V\n"
              "sys.exit(0 if V.disponible() and V.probar() else 3)\n")
    try:
        r = subprocess.run([sys.executable, "-c", codigo], cwd=str(raiz), capture_output=True, text=True,
                           timeout=timeout, creationflags=0x08000000)     # sin ventana de consola
    except Exception as e:
        return False, str(e)[:200]
    return r.returncode == 0, ((r.stderr or "") + (r.stdout or "")).strip()[-300:] or f"salió con {r.returncode}"
