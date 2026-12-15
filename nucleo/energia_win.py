"""Que Windows no le baje la velocidad a la isla.

La isla nunca es la ventana activa (está siempre arriba pero no tiene el foco). En laptops con el modo de energía
«Equilibrado» o en batería (muy común en las Lenovo, con Lenovo Vantage), Windows 11 le aplica a esos procesos el
«ahorro de energía» (EcoQoS): los pasa a los núcleos lentos y junta sus temporizadores. A la isla se le notaba como
saltos en la animación de la gomita y tirones del vidrio. Aquí Ónix le pide a Windows que no le haga eso, a su
proceso y a los del navegador de la isla (QtWebEngineProcess), y al navegador que no frene la página por estar
«en segundo plano». En otra cosa que no sea Windows no hace nada.
"""
import logging
import os
import sys

log = logging.getLogger("onix")

# lo que el navegador de la isla hace para ahorrar con las páginas «de atrás»: la isla nunca está al frente
BANDERAS = ("--disable-renderer-backgrounding", "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows")

_PROCESS_POWER_THROTTLING = 4
_VELOCIDAD = 0x1                    # PROCESS_POWER_THROTTLING_EXECUTION_SPEED
_TEMPORIZADORES = 0x4               # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION


def banderas_chromium(actuales=""):
    """Las banderas que ya traía QTWEBENGINE_CHROMIUM_FLAGS, más las nuestras que falten (sin repetir)."""
    partes = (actuales or "").split()
    for b in BANDERAS:
        if b not in partes:
            partes.append(b)
    return " ".join(partes)


def preparar_navegador():
    """Antes de crear la app de Qt: las banderas del navegador de la isla."""
    if sys.platform != "win32":
        return
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = banderas_chromium(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))


def _estado(que=_VELOCIDAD | _TEMPORIZADORES):
    import ctypes

    class ESTADO(ctypes.Structure):     # PROCESS_POWER_THROTTLING_STATE
        _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]
    # ControlMask dice qué se controla; StateMask en 0 = «no me frenes» en eso
    return ESTADO(1, que, 0)


def sin_ahorro(pid=None):
    """Le quita el ahorro de energía de Windows a un proceso (el de Ónix si no se dice). True si quedó."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes as wt
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    k.SetProcessInformation.restype = wt.BOOL
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.OpenProcess.restype = wt.HANDLE
    k.GetCurrentProcess.restype = wt.HANDLE
    k.CloseHandle.argtypes = [wt.HANDLE]
    propio = pid is None or pid == os.getpid()
    h = k.GetCurrentProcess() if propio else k.OpenProcess(0x0200, False, pid)     # PROCESS_SET_INFORMATION
    if not h:
        return False
    try:
        for que in (_VELOCIDAD | _TEMPORIZADORES, _VELOCIDAD):     # Windows 10 no conoce lo de los temporizadores
            e = _estado(que)
            if k.SetProcessInformation(h, _PROCESS_POWER_THROTTLING, ctypes.byref(e), ctypes.sizeof(e)):
                return True
        return False
    except Exception:
        return False
    finally:
        if not propio:
            k.CloseHandle(h)


def hijos(nombre="QtWebEngineProcess.exe"):
    """Los PID de los procesos hijos de Ónix con ese nombre (el navegador de la isla)."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes as wt

    class ENTRADA(ctypes.Structure):        # PROCESSENTRY32W
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(ENTRADA)]
    k.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(ENTRADA)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    foto = k.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
    if not foto or foto == wt.HANDLE(-1).value:
        return []
    lista, todos = [], []
    try:
        e = ENTRADA()
        e.dwSize = ctypes.sizeof(ENTRADA)
        ok = k.Process32FirstW(foto, ctypes.byref(e))
        while ok:
            todos.append((e.th32ProcessID, e.th32ParentProcessID, e.szExeFile))
            ok = k.Process32NextW(foto, ctypes.byref(e))
    finally:
        k.CloseHandle(foto)
    return descendientes(todos, os.getpid(), nombre)


def descendientes(todos, raiz, nombre):
    """todos: [(pid, papá, exe)]. Los PID con ese exe que vienen de raiz (hijos, nietos)."""
    familia, cambio = {raiz}, True
    while cambio:
        cambio = False
        for pid, papa, _ in todos:
            if papa in familia and pid not in familia and pid != papa:
                familia.add(pid)
                cambio = True
    return [pid for pid, _, exe in todos if pid in familia and pid != raiz and exe.lower() == nombre.lower()]


def a_todo(ya=None):
    """Ónix y el navegador de la isla sin ahorro. ya: los PID que ya se arreglaron (para no repetir ni llenar el log)."""
    ya = set() if ya is None else ya
    hechos = []
    if os.getpid() not in ya and sin_ahorro():
        ya.add(os.getpid())
        hechos.append("Ónix")
    for pid in hijos():
        if pid not in ya and sin_ahorro(pid):
            ya.add(pid)
            hechos.append(f"navegador {pid}")
    if hechos:
        log.info("Energía: Windows ya no le baja la velocidad a %s", ", ".join(hechos))
    return ya
