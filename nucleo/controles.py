"""Controles de Windows: brillo, no molestar, minimizar todo, suspender y los títulos de las ventanas abiertas
(para saber qué canción o video está sonando aunque Spotify no esté conectado).

Todo responde con lo que de verdad pasó: si Windows no deja hacer algo directo, abre la pantalla de
Configuración donde está y lo dice.
"""
import ctypes
import logging
import os
import re
import subprocess
import sys
import threading
import time
from ctypes import POINTER, byref, wintypes
from ctypes import c_void_p as c_void

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
SIN_VENTANA = 0x08000000 if ES_WINDOWS else 0


def _ps(comando, timeout=12):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", comando], capture_output=True,
                       text=True, timeout=timeout, creationflags=SIN_VENTANA, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


# ---------------------------------------------------------------- brillo
class _PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("desc", wintypes.WCHAR * 128)]


def _monitores_ddc():
    """Monitores externos que aceptan brillo por DDC/CI: [(handle, min, actual, max)]. Hay que liberarlos."""
    user32, dxva2 = ctypes.windll.user32, ctypes.windll.dxva2
    hmons = []
    PROTO = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, POINTER(wintypes.RECT), wintypes.LPARAM)
    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, c_void, PROTO, wintypes.LPARAM]
    dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, POINTER(wintypes.DWORD)]
    dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, wintypes.DWORD, POINTER(_PHYSICAL_MONITOR)]
    dxva2.GetMonitorBrightness.argtypes = [wintypes.HANDLE] + [POINTER(wintypes.DWORD)] * 3
    dxva2.SetMonitorBrightness.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    dxva2.DestroyPhysicalMonitor.argtypes = [wintypes.HANDLE]
    user32.EnumDisplayMonitors(None, None, PROTO(lambda h, *_: hmons.append(h) or True), 0)
    salida = []
    for h in hmons:
        n = wintypes.DWORD()
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(h, byref(n)) or not n.value:
            continue
        arr = (_PHYSICAL_MONITOR * n.value)()
        if not dxva2.GetPhysicalMonitorsFromHMONITOR(h, n.value, arr):
            continue
        for pm in arr:
            mn, ac, mx = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
            if dxva2.GetMonitorBrightness(pm.handle, byref(mn), byref(ac), byref(mx)) and mx.value > mn.value:
                salida.append((pm.handle, mn.value, ac.value, mx.value))
            else:
                dxva2.DestroyPhysicalMonitor(pm.handle)
    return salida


def _wmi():
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    return win32com.client.GetObject(r"winmgmts:\\.\root\WMI")


def brillo_actual():
    """Brillo de la pantalla (0-100) o None si no se puede leer."""
    if not ES_WINDOWS:
        return None
    try:
        for b in _wmi().InstancesOf("WmiMonitorBrightness"):
            return int(b.CurrentBrightness)
    except Exception:
        pass
    try:
        mons = _monitores_ddc()
        try:
            if mons:
                h, mn, ac, mx = mons[0]
                return round((ac - mn) * 100 / (mx - mn))
        finally:
            for m in mons:
                ctypes.windll.dxva2.DestroyPhysicalMonitor(m[0])
    except Exception:
        pass
    return None


def brillo(accion, cantidad=None):
    """accion: subir | bajar | fijar. Pantalla de la laptop (WMI) y monitores externos (DDC/CI)."""
    if not ES_WINDOWS:
        return "(cambiaría el brillo)"
    actual = brillo_actual()
    if accion == "fijar":
        meta = int(cantidad or 0)
    else:
        paso = 100 if cantidad == "todo" else (int(cantidad) if isinstance(cantidad, int) else 20)
        meta = (actual if actual is not None else 50) + (paso if accion == "subir" else -paso)
    meta = max(0, min(100, meta))
    hecho = 0
    try:
        for m in _wmi().InstancesOf("WmiMonitorBrightnessMethods"):
            params = m.Methods_("WmiSetBrightness").InParameters.SpawnInstance_()   # por nombre: sin líos de orden
            params.Properties_.Item("Timeout").Value = 1
            params.Properties_.Item("Brightness").Value = meta
            m.ExecMethod_("WmiSetBrightness", params)
            hecho += 1
    except Exception as e:
        log.debug("Brillo WMI: %s", e)
    if not hecho:                      # sin pywin32: el mismo WMI desde PowerShell
        try:
            code, _, err = _ps(f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods) | "
                               f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={meta}}}")
            hecho += code == 0 and not err
        except Exception as e:
            log.debug("Brillo PowerShell: %s", e)
    try:
        mons = _monitores_ddc()
        for h, mn, _, mx in mons:
            if ctypes.windll.dxva2.SetMonitorBrightness(h, mn + round((mx - mn) * meta / 100)):
                hecho += 1
            ctypes.windll.dxva2.DestroyPhysicalMonitor(h)
    except Exception as e:
        log.debug("Brillo DDC: %s", e)
    if not hecho:
        os.startfile("ms-settings:display")
        return "Tu pantalla no me deja cambiarle el brillo directo, te abrí Configuración > Pantalla"
    return f"Brillo al {meta}%"


# ---------------------------------------------------------------- no molestar
_DND_REG = (r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\Cache\DefaultAccount"
            r"\$$windows.data.notifications.quiethourssettings\Current")


def no_molestar_activo():
    """True / False según Windows, o None si no se puede saber."""
    if not ES_WINDOWS:
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _DND_REG) as k:
            datos, _ = winreg.QueryValueEx(k, "Data")
    except OSError:
        return None
    if "PriorityOnly".encode("utf-16-le") in datos or "AlarmsOnly".encode("utf-16-le") in datos:
        return True
    if "Unrestricted".encode("utf-16-le") in datos:
        return False
    return None


def _boton_dnd_uia(quiero):
    """Abre el centro de notificaciones (Win+N), aprieta el botón de No molestar si hace falta y lo cierra.
    Regresa el estado final (True/False) o None si no encontró el botón."""
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as U
    uia = comtypes.client.CreateObject(U.CUIAutomation, interface=U.IUIAutomation)
    from nucleo import acciones as A
    A.combinacion([0x5B, 0x4E])                    # Win+N
    boton, fin, abierto = None, time.time() + 3.5, False
    try:
        while not boton and time.time() < fin:
            time.sleep(0.25)
            raiz, todo = uia.GetRootElement(), uia.CreateTrueCondition()
            ventanas = raiz.FindAll(U.TreeScope_Children, todo)
            for i in range(ventanas.Length):
                w = ventanas.GetElement(i)
                nombre = (w.CurrentName or "").lower()
                if "notific" in nombre:
                    abierto = True
                if not ("notific" in nombre or w.CurrentClassName == "Windows.UI.Core.CoreWindow"):
                    continue
                hijos = w.FindAll(U.TreeScope_Descendants, todo)
                for j in range(hijos.Length):
                    e = hijos.GetElement(j)
                    n = (e.CurrentName or "").lower()
                    if "molestar" in n or "do not disturb" in n:
                        boton, abierto = e, True
                        break
                if boton:
                    break
        if not boton:
            return None
        patron = boton.GetCurrentPattern(U.UIA_TogglePatternId)
        if patron:
            tp = patron.QueryInterface(U.IUIAutomationTogglePattern)
            if bool(tp.CurrentToggleState) != quiero:
                tp.Toggle()
                time.sleep(0.3)
            return bool(tp.CurrentToggleState)
        inv = boton.GetCurrentPattern(U.UIA_InvokePatternId)
        if inv:                                     # sin estado: lo aprieto y confirmo con el registro
            antes = no_molestar_activo()
            if antes is None or antes != quiero:
                inv.QueryInterface(U.IUIAutomationInvokePattern).Invoke()
                time.sleep(0.5)
            return no_molestar_activo()
        return None
    finally:
        if abierto:                                # Esc: cierra el centro de notificaciones (solo si se abrió)
            time.sleep(0.15)
            A.tecla(0x1B)


def no_molestar(activar=True):
    """Prende o apaga No molestar. Solo dice que quedó si Windows lo confirma."""
    if not ES_WINDOWS:
        return "(activaría no molestar)"
    activar = bool(activar)
    if no_molestar_activo() == activar:
        return "No molestar ya estaba activado" if activar else "No molestar ya estaba apagado"
    try:
        estado = _boton_dnd_uia(activar)
    except Exception as e:
        log.warning("No molestar (UIA): %s", e)
        estado = None
    if estado is None:
        time.sleep(0.4)
        estado = no_molestar_activo()
    if estado == activar:
        return "Listo, no molestar activado" if activar else "Quité no molestar"
    os.startfile("ms-settings:notifications")
    return ("No pude moverlo yo, te abrí Configuración > Notificaciones: ahí está No molestar"
            if activar else "No pude quitarlo yo, te abrí Configuración > Notificaciones")


# ---------------------------------------------------------------- ventanas
def minimizar_todo(restaurar=False):
    from nucleo import acciones as A
    A.combinacion([0x5B, 0x10, 0x4D] if restaurar else [0x5B, 0x4D])      # Win+Shift+M / Win+M
    return "Ventanas de vuelta" if restaurar else "Minimicé todo"


def titulos_ventanas():
    """[(título, programa.exe)] de las ventanas visibles con título."""
    if not ES_WINDOWS:
        return []
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.OpenProcess.restype = wintypes.HANDLE
    salida = []
    PROTO = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def una(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        largo = user32.GetWindowTextLengthW(hwnd)
        if not largo:
            return True
        buf = ctypes.create_unicode_buffer(largo + 1)
        user32.GetWindowTextW(hwnd, buf, largo + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, byref(pid))
        exe = ""
        h = k32.OpenProcess(0x1000, False, pid.value)
        if h:
            ruta = ctypes.create_unicode_buffer(1024)
            tam = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, ruta, byref(tam)):
                exe = os.path.basename(ruta.value).lower()
            k32.CloseHandle(h)
        salida.append((buf.value, exe))
        return True

    user32.EnumWindows(PROTO(una), 0)
    return salida


_NAVEGADORES = ("chrome.exe", "msedge.exe", "brave.exe", "firefox.exe", "opera.exe", "vivaldi.exe")


def que_suena_ventanas():
    """Lo que suena según los títulos: Spotify de escritorio ("Artista - Canción") o YouTube en el navegador."""
    for titulo, exe in titulos_ventanas():
        if exe == "spotify.exe" and " - " in titulo and not titulo.lower().startswith("spotify"):
            artista, _, cancion = titulo.partition(" - ")
            return f"{cancion.strip()} de {artista.strip()}"
    for titulo, exe in titulos_ventanas():
        if exe in _NAVEGADORES and "youtube" in titulo.lower():
            t = re.sub(r"\s*[-–]\s*YouTube.*$", "", titulo, flags=re.I)
            t = re.sub(r"^\(\d+\)\s*", "", t).strip()
            if t and t.lower() != "youtube":
                return f"{t} (en YouTube)"
    return None


# ---------------------------------------------------------------- suspender
class _CAPACIDADES(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ubyte) for n in (
        "PowerButtonPresent", "SleepButtonPresent", "LidPresent", "SystemS1", "SystemS2", "SystemS3", "SystemS4",
        "SystemS5", "HiberFilePresent", "FullWake", "VideoDimPresent", "ApmPresent", "UpsPresent", "ThermalControl",
        "ProcessorThrottle", "ProcessorMinThrottle", "ProcessorMaxThrottle", "FastSystemS4", "Hiberboot",
        "WakeAlarmPresent", "AoAc")] + [("resto", ctypes.c_ubyte * 64)]


def _privilegio_apagar():
    """Los programas necesitan "encender" el permiso de apagar/suspender antes de usarlo."""
    advapi, k32 = ctypes.windll.advapi32, ctypes.windll.kernel32

    class LUID(ctypes.Structure):
        _fields_ = [("Low", wintypes.DWORD), ("High", wintypes.LONG)]

    class TP(ctypes.Structure):
        _fields_ = [("Count", wintypes.DWORD), ("Luid", LUID), ("Attr", wintypes.DWORD)]

    k32.GetCurrentProcess.restype = wintypes.HANDLE
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, POINTER(wintypes.HANDLE)]
    advapi.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p]
    advapi.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p, wintypes.DWORD,
                                             ctypes.c_void_p, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(k32.GetCurrentProcess(), 0x20 | 0x8, byref(token)):
        return False
    try:
        luid = LUID()
        if not advapi.LookupPrivilegeValueW(None, "SeShutdownPrivilege", byref(luid)):
            return False
        tp = TP(1, luid, 2)                             # SE_PRIVILEGE_ENABLED
        return bool(advapi.AdjustTokenPrivileges(token, False, byref(tp), 0, None, None))
    finally:
        k32.CloseHandle(token)


def modo_espera_moderno():
    if not ES_WINDOWS:
        return False
    cap = _CAPACIDADES()
    try:
        if ctypes.windll.powrprof.GetPwrCapabilities(byref(cap)):
            return bool(cap.AoAc) and not cap.SystemS3
    except Exception:
        pass
    return False


def suspender():
    """Duerme la PC. En laptops con "espera moderna" (sin S3) Windows no deja dormirla desde un programa sin
    que hiberne, así que bloquea y apaga la pantalla y Windows la duerme solo."""
    if sys.platform == "darwin":
        from nucleo import mac as MAC
        return MAC.suspender()
    if not ES_WINDOWS:
        return "(suspendería la PC)"
    if modo_espera_moderno():
        ctypes.windll.user32.LockWorkStation()
        time.sleep(0.6)
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)    # pantalla apagada (SC_MONITORPOWER)
        return "Bloqueé y apagué la pantalla, Windows la duerme solita"
    _privilegio_apagar()
    threading.Timer(1.0, lambda: ctypes.windll.powrprof.SetSuspendState(False, False, False)).start()
    return "Suspendiendo la PC"


# ---------------------------------------------------------------- acomodar ventanas
def _ventanas_con_hwnd():
    """[(hwnd, título, programa.exe)] de las ventanas visibles con título, de la de hasta arriba a la de abajo."""
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    k32.OpenProcess.restype = wintypes.HANDLE
    salida = []
    PROTO = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def una(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):          # GW_OWNER: no popups
            return True
        largo = user32.GetWindowTextLengthW(hwnd)
        if not largo:
            return True
        buf = ctypes.create_unicode_buffer(largo + 1)
        user32.GetWindowTextW(hwnd, buf, largo + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, byref(pid))
        exe = ""
        h = k32.OpenProcess(0x1000, False, pid.value)
        if h:
            ruta = ctypes.create_unicode_buffer(1024)
            tam = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, ruta, byref(tam)):
                exe = os.path.basename(ruta.value).lower()
            k32.CloseHandle(h)
        if exe not in ("textinputhost.exe",) and buf.value not in ("Ónix", "Program Manager"):
            salida.append((hwnd, buf.value, exe))
        return True

    user32.EnumWindows(PROTO(una), 0)
    return salida


def _al_frente(hwnd):
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                                   # SW_RESTORE
    from nucleo import acciones as A
    A.tecla(0x12)                     # un Alt suelto: Windows deja que otro programa traiga ventanas al frente
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.12)


def _buscar_ventana(app):
    import difflib
    import unicodedata

    def n(t):
        t = unicodedata.normalize("NFD", (t or "").lower())
        return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()

    q = n(app).replace("google ", "")
    alias = {"chrome": "chrome.exe", "brave": "brave.exe", "edge": "msedge.exe", "spotify": "spotify.exe",
             "discord": "discord.exe", "word": "winword.exe", "excel": "excel.exe", "vs code": "code.exe",
             "visual studio code": "code.exe", "code": "code.exe", "explorador": "explorer.exe",
             "terminal": "windowsterminal.exe", "whatsapp": "whatsapp"}
    exe_q = alias.get(q)
    ventanas = _ventanas_con_hwnd()
    for hwnd, titulo, exe in ventanas:
        if (exe_q and exe_q in exe) or (q and (q.replace(" ", "") in exe.replace(".exe", "") or q in n(titulo))):
            return hwnd, titulo
    nombres = {n(t): (h, t) for h, t, _ in ventanas}
    parecido = difflib.get_close_matches(q, nombres, n=1, cutoff=0.6)
    return nombres[parecido[0]] if parecido else (None, None)


def ventana(accion, app=""):
    """accion: izquierda | derecha | maximizar | minimizar | otro_monitor. app vacía = la ventana al frente."""
    if not ES_WINDOWS:
        return f"(ventana {accion})"
    user32 = ctypes.windll.user32
    from nucleo import acciones as A
    titulo = None
    if app:
        hwnd, titulo = _buscar_ventana(app)
        if not hwnd:
            return f"No veo {app} abierto"
        _al_frente(hwnd)
    else:
        from nucleo import pantalla as PA
        PA.volver_a_tu_ventana()                   # si le diste clic a la isla, es la tuya, no la de Ónix
        hwnd = user32.GetForegroundWindow()
    nombre = (titulo or "la ventana")[:40]
    if accion == "maximizar":
        user32.ShowWindow(hwnd, 3)                                   # SW_MAXIMIZE
        return f"Maximicé {nombre}"
    if accion == "minimizar":
        user32.ShowWindow(hwnd, 6)                                   # SW_MINIMIZE
        return f"Minimicé {nombre}"
    if accion in ("izquierda", "derecha"):
        if user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, 9)
            time.sleep(0.1)
        A.combinacion([0x5B, 0x25 if accion == "izquierda" else 0x27])     # Win+← / Win+→
        return f"Puse {nombre} a la {accion}"
    if accion == "otro_monitor":
        A.combinacion([0x5B, 0x10, 0x27])                            # Win+Shift+→
        return f"Mandé {nombre} al otro monitor"
    return "No sé acomodarla así"
