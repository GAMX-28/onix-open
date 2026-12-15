"""Datos de tu PC para /estado: encendida, inactividad, CPU, RAM, disco, batería y GPU.

Todo con llamadas directas a Windows (sin librerías extra). En otros sistemas regresa lo que pueda
o None, para poder probarlo sin Windows.
"""
import ctypes
import os
import platform
import shutil
import subprocess
import sys
import time

ES_WINDOWS = sys.platform == "win32"
SIN_VENTANA = 0x08000000 if ES_WINDOWS else 0


def nombre_pc():
    return os.environ.get("COMPUTERNAME") or platform.node() or "tu PC"


def tiempo_encendida():
    """Segundos desde que prendiste la PC."""
    if ES_WINDOWS:
        k32 = ctypes.windll.kernel32
        k32.GetTickCount64.restype = ctypes.c_ulonglong
        return k32.GetTickCount64() / 1000.0
    try:
        with open("/proc/uptime") as f:
            return float(f.read().split()[0])
    except Exception:
        return None


def inactividad():
    """Segundos sin tocar teclado ni mouse."""
    if sys.platform == "darwin":
        from nucleo import mac as MAC
        return MAC.segundos_inactivo()
    if not ES_WINDOWS:
        return 0.0

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0


def memoria():
    """(usada, total) en bytes."""
    if ES_WINDOWS:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        m = MEMORYSTATUSEX()
        m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return m.ullTotalPhys - m.ullAvailPhys, m.ullTotalPhys
    try:
        info = {}
        with open("/proc/meminfo") as f:
            for linea in f:
                clave, _, valor = linea.partition(":")
                info[clave] = int(valor.split()[0]) * 1024
        return info["MemTotal"] - info["MemAvailable"], info["MemTotal"]
    except Exception:
        return None


def disco():
    """(libre, total) en bytes del disco del sistema."""
    raiz = (os.environ.get("SystemDrive", "C:") + "\\") if ES_WINDOWS else "/"
    try:
        u = shutil.disk_usage(raiz)
        return u.free, u.total
    except Exception:
        return None


def bateria():
    """(porcentaje, cargando) o None si es de escritorio / sin batería."""
    if not ES_WINDOWS:
        return None

    class SYSTEM_POWER_STATUS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                    ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    s = SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return None
    if s.BatteryFlag & 128 or s.BatteryLifePercent == 255:      # 128 = sin batería
        return None
    return int(s.BatteryLifePercent), s.ACLineStatus == 1


def cpu(intervalo=0.5):
    """Porcentaje de CPU en uso (mide durante `intervalo` segundos)."""
    if ES_WINDOWS:
        FT = ctypes.c_ulonglong

        def tiempos():
            ocioso, kernel, usuario = FT(), FT(), FT()
            ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(ocioso), ctypes.byref(kernel), ctypes.byref(usuario))
            return ocioso.value, kernel.value + usuario.value      # kernel ya incluye el tiempo ocioso

        o1, t1 = tiempos()
        time.sleep(intervalo)
        o2, t2 = tiempos()
    else:
        def tiempos():
            with open("/proc/stat") as f:
                v = [int(x) for x in f.readline().split()[1:]]
            return v[3] + v[4], sum(v)

        try:
            o1, t1 = tiempos()
            time.sleep(intervalo)
            o2, t2 = tiempos()
        except Exception:
            return None
    total = t2 - t1
    if total <= 0:
        return None
    return max(0, min(100, round(100 * (1 - (o2 - o1) / total))))


def gpu():
    """(nombre, uso %, memoria usada MB, memoria total MB) de la NVIDIA, o None."""
    if not shutil.which("nvidia-smi"):
        return None
    try:
        salida = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, creationflags=SIN_VENTANA).stdout.strip().splitlines()
        nombre, uso, usada, total = [x.strip() for x in salida[0].split(",")]
        return nombre.replace("NVIDIA GeForce ", ""), int(uso), int(usada), int(total)
    except Exception:
        return None


def procesos():
    """[(pid, pid del padre, nombre del .exe)] de todo lo que corre en la PC, o None si no se puede saber."""
    if not ES_WINDOWS:
        return None

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_uint32), ("cntUsage", ctypes.c_uint32), ("th32ProcessID", ctypes.c_uint32),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", ctypes.c_uint32),
                    ("cntThreads", ctypes.c_uint32), ("th32ParentProcessID", ctypes.c_uint32),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", ctypes.c_uint32),
                    ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k32.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    k32.Process32FirstW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k32.CreateToolhelp32Snapshot(0x2, 0)               # TH32CS_SNAPPROCESS
    if not h or h == ctypes.c_void_p(-1).value:
        return None
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        lista = []
        ok = k32.Process32FirstW(h, ctypes.byref(e))
        while ok:
            lista.append((e.th32ProcessID, e.th32ParentProcessID, e.szExeFile))
            ok = k32.Process32NextW(h, ctypes.byref(e))
        return lista
    finally:
        k32.CloseHandle(h)
