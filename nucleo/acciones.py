"""Todo lo que Ónix sabe hacer en tu PC."""
import ctypes
import difflib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from ctypes import wintypes
from pathlib import Path

from nucleo import rutas

ES_WINDOWS = sys.platform == "win32"
ES_MAC = sys.platform == "darwin"
log = logging.getLogger("onix")
SIN_VENTANA = 0x08000000 if ES_WINDOWS else 0
AQUI = rutas.DATOS
CARPETA_AGENTE = Path.home() / ".onix" / "agente"


def normal(texto):
    """minúsculas, sin acentos, sin signos."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", " ", t).strip()


def cargar_json(nombre, defecto):
    try:
        return json.loads(rutas.dato(nombre).read_text(encoding="utf-8"))
    except Exception:
        return defecto


# ---------------------------------------------------------------- teclado

if ES_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class _UNION(ctypes.Union):
        _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]

    class _INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]

    def _enviar(vk=0, scan=0, flags=0):
        entrada = _INPUT(type=1, u=_UNION(ki=_KEYBDINPUT(vk, scan, flags, 0, 0)))
        user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_INPUT))

    def tecla(vk):
        _enviar(vk=vk)
        _enviar(vk=vk, flags=2)

    def teclear(texto):
        for ch in texto:
            if ch == "\n":
                tecla(0x0D)
                continue
            datos = ch.encode("utf-16-le")
            for i in range(0, len(datos), 2):
                unidad = int.from_bytes(datos[i:i + 2], "little")
                _enviar(scan=unidad, flags=4)
                _enviar(scan=unidad, flags=4 | 2)
            time.sleep(0.004)

    def titulo_ventana_activa():
        hwnd = user32.GetForegroundWindow()
        largo = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(largo + 1)
        user32.GetWindowTextW(hwnd, buf, largo + 1)
        return buf.value
elif ES_MAC:  # la Mac: con System Events (pide permiso de Accesibilidad la primera vez)
    from nucleo import mac as MAC

    def tecla(vk):
        if vk in (0xAF, 0xAE, 0xAD):                      # teclas de volumen: directo al volumen de la Mac
            try:
                if vk == 0xAD:
                    MAC.silenciar()
                else:
                    MAC.cambiar(2 if vk == 0xAF else -2)
            except Exception as e:
                log.debug("volumen Mac: %s", e)
        elif vk in (0xB0, 0xB1, 0xB3):                    # siguiente, anterior, pausa
            MAC.medios({0xB0: "siguiente", 0xB1: "anterior", 0xB3: "pausa"}[vk])
        elif vk == 0x0D:
            MAC.combinacion(["enter"])

    def teclear(texto):
        MAC.teclear(texto)

    def titulo_ventana_activa():
        return MAC.ventana_activa()[0]
else:  # en la nube (Linux) no hay teclado ni ventanas
    def tecla(vk):
        pass

    def teclear(texto):
        print("[teclear]", texto)

    def titulo_ventana_activa():
        return ""


# Lo que al abrirse corre código (Windows y Mac). Un archivo así nunca se abre solo por una orden: puede venir de un
# correo, un chat o una página con instrucciones escondidas.
EJECUTABLES = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".ps1", ".psm1", ".psd1", ".vbs", ".vbe", ".js", ".jse",
               ".wsf", ".wsh", ".hta", ".jar", ".lnk", ".reg", ".py", ".pyw", ".pyc", ".appx", ".msix", ".appref-ms",
               ".application", ".cpl", ".msc", ".scf", ".inf", ".chm", ".url", ".settingcontent-ms", ".library-ms",
               ".iso", ".img", ".vhd", ".vhdx", ".docm", ".xlsm", ".pptm", ".dotm", ".xlam",
               ".command", ".app", ".sh", ".zsh", ".bash", ".pkg", ".mpkg", ".dmg", ".scpt", ".applescript",
               ".workflow", ".terminal", ".tool", ".action", ".webloc", ".desktop", ".ipynb"}


def es_ejecutable(ruta):
    p = Path(str(ruta))
    if p.suffix.lower() in EJECUTABLES:
        return True
    try:
        return p.is_dir() and p.name.lower().endswith(".app")
    except OSError:
        return True


def abrir(destino):
    if ES_WINDOWS:
        os.startfile(destino)
    elif ES_MAC:
        MAC.abrir(destino)
    else:
        webbrowser.open(destino)


# ---------------------------------------------------------------- portapapeles

def copiar(texto):
    try:
        from nucleo.portapapeles import PROPIOS
        PROPIOS.append(texto)                     # lo que pone Ónix no entra a tu historial
    except Exception:
        pass
    if ES_MAC:
        MAC.copiar(texto)
        return "Copiado al portapapeles"
    if not ES_WINDOWS:
        print("[portapapeles]", texto)
        return "Copiado"
    k32 = ctypes.windll.kernel32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    datos = texto.encode("utf-16-le") + b"\x00\x00"
    for _ in range(10):  # otra app puede tener el portapapeles abierto un instante
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return "No pude abrir el portapapeles"
    try:
        user32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0002, len(datos))
        ctypes.memmove(k32.GlobalLock(h), datos, len(datos))
        k32.GlobalUnlock(h)
        user32.SetClipboardData(13, h)  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()
    return "Copiado al portapapeles"


def _texto_portapapeles():
    if ES_MAC:
        return MAC.texto_portapapeles()
    k32 = ctypes.windll.kernel32
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.GetClipboardData.argtypes = [ctypes.c_uint]
    for _ in range(10):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        h = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not h:
            return ""
        p = k32.GlobalLock(h)
        try:
            return ctypes.wstring_at(p) if p else ""
        finally:
            k32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


def leer_portapapeles():
    """Lo que tienes copiado en la PC: ('archivos', [rutas]) | ('imagen', png) | ('texto', str) | (None, None)."""
    if not ES_WINDOWS and not ES_MAC:
        return None, None
    try:
        from PIL import ImageGrab
        import io
        c = ImageGrab.grabclipboard()
        archivos = [str(x) for x in c if os.path.isfile(str(x))] if isinstance(c, list) else []
        if archivos:
            return "archivos", archivos
        if c is not None and hasattr(c, "save"):
            buf = io.BytesIO()
            c.save(buf, "PNG")
            return "imagen", buf.getvalue()
    except Exception:
        pass
    texto = _texto_portapapeles()
    return ("texto", texto) if texto.strip() else (None, None)


# ---------------------------------------------------------------- proyectos y Claude Code

def carpetas_proyectos(cfg):
    """Carpetas de proyectos: las de config.json -> proyectos y cada subcarpeta de C:\\dev."""
    proyectos = {normal(k): v for k, v in cfg.get("proyectos", {}).items()}
    raices = list(cfg.get("carpetas_proyectos", ["C:/dev"]))
    if not ES_WINDOWS:                         # en la nube: la copia de C:\dev que llega de tu PC
        raices.append(str(Path.home() / "dev"))
    for raiz in raices:
        r = Path(raiz)
        if r.exists():
            for sub in r.iterdir():
                if sub.is_dir() and not sub.name.startswith("."):
                    proyectos.setdefault(normal(sub.name), str(sub))
    return proyectos


def buscar_proyecto(nombre, cfg):
    if nombre and Path(nombre).is_dir():
        return str(Path(nombre))
    proyectos = carpetas_proyectos(cfg)
    clave = normal(nombre or "")
    if clave in proyectos:
        return proyectos[clave]
    sin_espacios = {k.replace(" ", ""): v for k, v in proyectos.items()}
    if clave.replace(" ", "") in sin_espacios:
        return sin_espacios[clave.replace(" ", "")]
    parecido = difflib.get_close_matches(clave, proyectos.keys(), n=1, cutoff=0.5)
    return proyectos[parecido[0]] if parecido else None


def claude_code_en(proyecto, prompt, cfg):
    """Abre una terminal en la carpeta del proyecto con Claude Code arrancando con ese prompt."""
    carpeta = buscar_proyecto(proyecto, cfg)
    if not carpeta:
        return f"No encontré el proyecto {proyecto}"
    CARPETA_AGENTE.mkdir(parents=True, exist_ok=True)
    archivo = CARPETA_AGENTE / f"prompt-{int(time.time())}.txt"
    archivo.write_text(prompt or "", encoding="utf-8")
    if ES_MAC:
        MAC.terminal_en(carpeta, f"claude \"$(cat '{archivo}')\"" if prompt else "claude")
        return f"Abrí Claude Code en {Path(carpeta).name}"
    orden = f"claude (Get-Content -Raw -Encoding UTF8 '{archivo}')" if prompt else "claude"
    entorno = {k: v for k, v in os.environ.items() if k != "ONIX_INTERNO"}
    if shutil.which("wt"):
        subprocess.Popen(["wt", "-d", carpeta, "powershell", "-NoExit", "-Command", orden], env=entorno)
    else:
        subprocess.Popen(["powershell", "-NoExit", "-Command", orden], cwd=carpeta, env=entorno,
                         creationflags=0x00000010)  # CREATE_NEW_CONSOLE
    return f"Abrí Claude Code en {Path(carpeta).name}"


def terminal_en(proyecto, cfg):
    """Una terminal (sin Claude) en la carpeta de un proyecto."""
    carpeta = buscar_proyecto(proyecto, cfg)
    if not carpeta:
        return f"No encontré el proyecto {proyecto}"
    if ES_MAC:
        MAC.terminal_en(carpeta)
        return f"Abrí la terminal en {Path(carpeta).name}"
    entorno = {k: v for k, v in os.environ.items() if k != "ONIX_INTERNO"}
    if shutil.which("wt"):
        subprocess.Popen(["wt", "-d", carpeta], env=entorno)
    else:
        subprocess.Popen(["powershell", "-NoExit"], cwd=carpeta, env=entorno, creationflags=0x00000010)
    return f"Abrí la terminal en {Path(carpeta).name}"


def ruta_del_explorador(hwnd, archivo=False):
    """La carpeta que tienes abierta en esa ventana del Explorador (o el archivo seleccionado), o None."""
    if not ES_WINDOWS or not hwnd:
        return None
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        for w in win32com.client.Dispatch("Shell.Application").Windows():
            try:
                if int(w.HWND) != int(hwnd):
                    continue
                doc = w.Document
                if archivo:
                    sel = doc.SelectedItems()
                    if sel.Count:
                        return sel.Item(0).Path
                return doc.Folder.Self.Path
            except Exception:
                continue
    except Exception as e:
        log.info("Ruta del Explorador: %s", e)
    return None


def ruta_de(q, cfg, carpeta=False):
    """"Copia la ruta del pdf del panel del bot" (o "de la carpeta del..."): la busca y la deja en tu portapapeles."""
    clave = normal(q)
    lugares = dict(carpetas_proyectos(cfg))
    for nombre, ruta in carpetas_usuario().items():
        lugares.setdefault(normal(nombre), ruta)
    sin_art = re.sub(r"^(?:la|el|mi|mis|carpeta)\s+", "", clave)
    if sin_art in lugares:                               # una carpeta conocida: "mi-app", "descargas"
        copiar(lugares[sin_art])
        return f"Copié la ruta: {lugares[sin_art]}"
    hallados = buscar_archivos(q, cfg, limite=3, max_seg=2.5)
    if not hallados:
        parecida = difflib.get_close_matches(sin_art, list(lugares), n=1, cutoff=0.8)
        if parecida:
            copiar(lugares[parecida[0]])
            return f"Copié la ruta: {lugares[parecida[0]]}"
        return f"No encontré {q}"
    ruta = Path(hallados[0][0])
    final = str(ruta.parent if carpeta and ruta.is_file() else ruta)
    copiar(final)
    return f"Copié la ruta {'de la carpeta' if carpeta else 'de ' + ruta.name}: {final}"


def copiar_ruta(archivo=False):
    """"Copia la ruta de esta carpeta": la del Explorador que tienes enfrente."""
    from nucleo import pantalla as PA
    hwnd = PA.tu_ventana()
    titulo, exe = PA.ventana_activa(hwnd)
    if (exe or "").lower() != "explorer.exe":
        return "Ponte en la carpeta (en el Explorador de archivos) y me lo repites"
    ruta = ruta_del_explorador(hwnd, archivo)
    if not ruta:
        return "No pude leer la ruta de esa carpeta"
    copiar(ruta)
    return f"Copié la ruta: {ruta}"


# ---------------------------------------------------------------- hora y fecha

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def hora():
    ahora = time.localtime()
    h, m = ahora.tm_hour, ahora.tm_min
    h12 = h % 12 or 12
    parte = "de la mañana" if h < 12 else "de la tarde" if h < 19 else "de la noche"
    inicio = "Es la" if h12 == 1 else "Son las"   # "Es la una", "Son las dos"...
    return f"{inicio} {h12}:{m:02d} {parte}"


def fecha():
    a = time.localtime()
    return f"Hoy es {DIAS[a.tm_wday]} {a.tm_mday} de {MESES[a.tm_mon - 1]} de {a.tm_year}"


def ahora_texto():
    a = time.localtime()
    return f"{DIAS[a.tm_wday]} {a.tm_mday} de {MESES[a.tm_mon - 1]} de {a.tm_year}, {a.tm_hour:02d}:{a.tm_min:02d}"


# ---------------------------------------------------------------- volumen y medios

VK = {"subir": 0xAF, "bajar": 0xAE, "silencio": 0xAD, "siguiente": 0xB0, "anterior": 0xB1, "pausa": 0xB3}


def volumen(accion, cantidad=None):
    """accion: subir | bajar | silencio | fijar. Directo al mezclador de Windows (instantáneo y sabe en cuánto
    quedó); si eso falla, con las teclas de volumen (cada toque mueve 2%)."""
    if ES_WINDOWS or ES_MAC:
        try:
            if ES_MAC:
                from nucleo import mac as AU                # mismo nivel / fijar / cambiar / silenciar
            else:
                from nucleo import audio as AU
            if accion == "silencio":
                return "Silencio" if AU.silenciar() else f"Sonido de vuelta, al {AU.nivel()[0]}%"
            if accion == "fijar":
                return f"Volumen al {AU.fijar(int(cantidad or 0))}%"
            if cantidad == "todo":
                return f"Volumen al {AU.fijar(100 if accion == 'subir' else 0)}%"
            paso = int(cantidad) if isinstance(cantidad, int) and cantidad > 0 else 10
            return f"Volumen al {AU.cambiar(paso if accion == 'subir' else -paso)}%"
        except Exception as e:
            log.warning("Volumen directo falló (%s), uso las teclas", e)
    if accion == "silencio":
        tecla(VK["silencio"])
        return "Silencio"
    if accion == "fijar":
        for _ in range(50):
            tecla(VK["bajar"])
        for _ in range(max(0, min(100, int(cantidad or 0))) // 2):
            tecla(VK["subir"])
        return f"Volumen al {cantidad}%"
    toques = 50 if cantidad == "todo" else 5
    for _ in range(toques):
        tecla(VK[accion])
    if cantidad == "todo":
        return "Volumen al máximo" if accion == "subir" else "Volumen al mínimo"
    return "Listo"


# atajos de teclado en la ventana donde estás trabajando: "pega", "deshaz", "guarda"...
ATAJOS = {"pegar": ([0x11, 0x56], "Pegado"), "copiar": ([0x11, 0x43], "Copiado"), "cortar": ([0x11, 0x58], "Cortado"),
          "deshacer": ([0x11, 0x5A], "Deshecho"), "rehacer": ([0x11, 0x59], "Rehecho"),
          "seleccionar_todo": ([0x11, 0x41], "Seleccionado todo"), "guardar": ([0x11, 0x53], "Guardado"),
          "enter": ([0x0D], "Enter"), "cerrar_pestana": ([0x11, 0x57], "Pestaña cerrada")}


def combinacion(teclas):
    """Aprieta varias teclas juntas (Win+M, Ctrl+V...) y las suelta al revés."""
    if ES_MAC:
        inv = {v: k for k, v in _VK_NOMBRE.items()}
        nombres = []
        for vk in teclas:
            if vk in inv:
                nombres.append(inv[vk])
            elif 0x70 <= vk <= 0x7B:
                nombres.append(f"f{vk - 0x6F}")
            elif 0x30 <= vk <= 0x5A:
                nombres.append(chr(vk).lower())
        MAC.combinacion(nombres)
        return
    if ES_WINDOWS:
        for vk in teclas:
            _enviar(vk=vk)
        for vk in reversed(teclas):
            _enviar(vk=vk, flags=2)


_VK_NOMBRE = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 0x09, "enter": 0x0D, "esc": 0x1B,
              "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
              "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
              "printscreen": 0x2C, "capslock": 0x14}
_VK_ALIAS = {"control": "ctrl", "mayus": "shift", "mayús": "shift", "mayusculas": "shift", "windows": "win",
             "escape": "esc", "intro": "enter", "return": "enter", "retroceso": "backspace", "borrar": "backspace",
             "suprimir": "delete", "supr": "delete", "del": "delete", "espacio": "space", "inicio": "home",
             "fin": "end", "arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right",
             "re pag": "pageup", "av pag": "pagedown", "pgup": "pageup", "pgdn": "pagedown", "cmd": "win"}


def teclas(combo, veces=1, maximo=20):
    """Aprieta una tecla o un atajo: "ctrl+tab", "ctrl+shift+t", "alt+tab", "f5", "esc". Regresa la frase."""
    partes = [p.strip().lower() for p in re.split(r"\s*\+\s*", combo or "") if p.strip()]
    vks = []
    for p in partes:
        p = _VK_ALIAS.get(p, p)
        if p in _VK_NOMBRE:
            vks.append(_VK_NOMBRE[p])
        elif re.fullmatch(r"f(?:[1-9]|1[0-2])", p):
            vks.append(0x6F + int(p[1:]))
        elif len(p) == 1 and (p.isalnum()):
            vks.append(ord(p.upper()))
        else:
            return f"No conozco la tecla {p}"
    if not vks or len(vks) > 4:
        return "Dime una tecla o un atajo, como ctrl+tab"
    veces = max(1, min(int(veces or 1), maximo))
    for _ in range(veces):
        combinacion(vks)
        time.sleep(0.07 if veces < 30 else 0.008)
    return f"Apreté {combo}" + (f" {veces} veces" if veces > 1 else "")


def atajo(nombre):
    if nombre == "copiar_todo":
        atajo("seleccionar_todo")
        time.sleep(0.06)
        atajo("copiar")
        return "Copié todo"
    teclas, texto = ATAJOS[nombre]
    combinacion(teclas)
    return texto


def medios(accion):
    if ES_MAC and not MAC.medios(accion):
        return "No hay nada sonando en Spotify ni en Música"
    if not ES_MAC:
        tecla(VK[accion])
    return {"pausa": "Listo", "siguiente": "Siguiente", "anterior": "Anterior"}[accion]


def bloquear():
    if ES_WINDOWS:
        ctypes.windll.user32.LockWorkStation()
    elif ES_MAC:
        return MAC.bloquear()
    return "PC bloqueada"


def cerrar_app(nombre):
    """Cierra una app abierta por su nombre (primero con cariño, luego a la fuerza)."""
    if ES_MAC:
        q = normal(nombre).replace(" ", "")
        if q in ("pc", "mac", "computadora", "compu", "sesion", "todo", "onix") or len(q) < 3:
            return None
        return MAC.cerrar_app(nombre)
    if not ES_WINDOWS:
        return f"(cerraría {nombre})"
    q = normal(nombre).replace(" ", "")
    qt = normal(nombre)
    if q in ("pc", "computadora", "compu", "windows", "sesion", "todo", "onix") or len(q) < 3:
        return None  # eso no es cerrar una app; que lo vea el agente
    ps = (
        f"$q='{q}'; $qt='{qt}';"
        "$nav = 'brave','chrome','msedge','firefox','opera','vivaldi','arc';"
        "$v = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 };"
        "$p = $v | Where-Object { ($_.ProcessName -replace '[^a-zA-Z0-9]','').ToLower() -like \"*$q*\" };"
        "if (-not $p) { $p = $v | Where-Object { $_.MainWindowTitle -and"
        "  $_.MainWindowTitle.ToLower() -like \"*$qt*\" -and ($nav -notcontains $_.ProcessName.ToLower()) } };"
        "if (-not $p) { 'nada' } else {"
        "  $p | ForEach-Object { $_.CloseMainWindow() | Out-Null };"
        "  Start-Sleep -Milliseconds 700;"
        "  $p | Where-Object { -not $_.HasExited } | Stop-Process -Force -ErrorAction SilentlyContinue;"
        "  'ok' }"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           timeout=15, creationflags=SIN_VENTANA)
    except Exception as e:
        return f"No pude cerrar {nombre}: {e}"
    return f"Cerré {nombre}" if "ok" in (r.stdout or "") else f"No vi {nombre} abierto"


# ---------------------------------------------------------------- apps

_accesos = (0.0, None)


def _accesos_menu_inicio():
    """Accesos directos del menú Inicio (con subcarpetas) y del escritorio (solo los de encima: recorrer todo
    el escritorio de OneDrive tardaba segundos). Se guarda 5 min en memoria."""
    global _accesos
    if _accesos[1] is not None and time.time() - _accesos[0] < 300:
        return _accesos[1]
    menus = [Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
             Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
    escritorios = [Path.home() / "Desktop", Path.home() / "OneDrive" / "Desktop"]
    try:
        escritorios.insert(0, Path(carpetas_usuario()["Escritorio"]))
    except Exception:
        pass
    accesos = {}
    for carpeta in menus:
        if carpeta.exists():
            for lnk in list(carpeta.rglob("*.lnk")) + list(carpeta.rglob("*.url")):
                accesos.setdefault(normal(lnk.stem), str(lnk))
    for carpeta in escritorios:
        try:
            for e in os.scandir(carpeta):
                if e.is_file() and e.name.lower().endswith((".lnk", ".url")):
                    accesos.setdefault(normal(e.name.rsplit(".", 1)[0]), e.path)
        except OSError:
            pass
    _accesos = (time.time(), accesos)
    return accesos


_apps_store = None
_apps_leidas = 0.0
APPS_ARCHIVO = Path.home() / ".onix" / "apps.json"


def refrescar_apps(timeout=45):
    """Relee la lista de apps de Inicio y de la Store (Get-StartApps tarda unos segundos). Ónix lo hace al
    arrancar, en segundo plano, y lo guarda en disco: así "abre X" nunca espera a PowerShell."""
    global _apps_store, _apps_leidas
    if not ES_WINDOWS:
        return False
    try:
        # UTF-8 a la fuerza: en Windows en español los nombres con acento ("Cámara") rompían la lista
        ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
              "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=timeout,
                           creationflags=SIN_VENTANA)
        datos = json.loads(r.stdout.decode("utf-8-sig", "replace").strip() or "[]")
        nuevas = {}
        for app in datos if isinstance(datos, list) else [datos]:
            if isinstance(app, dict) and app.get("Name") and app.get("AppID"):
                nuevas.setdefault(normal(app["Name"]), app["AppID"])
    except Exception as e:
        log.warning("No pude leer las apps instaladas: %s", e)
        return False
    if not nuevas:
        return False
    _apps_store, _apps_leidas = nuevas, time.time()
    try:
        APPS_ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        APPS_ARCHIVO.write_text(json.dumps(nuevas, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    log.info("Apps instaladas: %d", len(nuevas))
    return True


def _apps_instaladas():
    """Todas las apps que salen en Inicio, incluidas las de Microsoft Store. Al instante: usa la lista guardada."""
    global _apps_store
    if _apps_store is None:
        try:
            _apps_store = json.loads(APPS_ARCHIVO.read_text(encoding="utf-8"))
        except Exception:
            refrescar_apps(timeout=20)      # primera vez en esta PC: no hay lista guardada
    return _apps_store or {}


def _como_dominio(nombre):
    """Si el nombre suena a página web ('gmail.com', 'gmail punto com'), regresa su URL; si no, None."""
    t = nombre.strip().lower()
    t = re.sub(r"\s+punto\s+", ".", t)          # "gmail punto com" -> "gmail.com"
    t = t.replace(" ", "")
    if re.fullmatch(r"[\w.-]+\.(com|mx|org|net|io|ai|co|app|dev|gob|edu)(\.[a-z]{2})?", t):
        return t if t.startswith("http") else "https://" + t
    return None


def _buscar_app(clave, accesos=None, store=None):
    """La app instalada que de verdad corresponde a lo que pediste, o None si no hay una clara.
    Orden: nombre exacto > palabra completa ("whats" -> "whatsapp desktop") > una palabra empieza
    con lo que dijiste ("team" -> "teams") > error chico de dedo ("spotifi" -> "spotify"). Busca en el menú Inicio y en las apps de la Store juntas."""
    if not clave:
        return None
    accesos = _accesos_menu_inicio() if accesos is None else accesos
    store = _apps_instaladas() if store is None else store
    pide_desinstalar = "desinstal" in clave or "uninstall" in clave
    mejor = None
    for tipo, tabla in (("lnk", accesos), ("store", store)):
        for k, destino in tabla.items():
            if not pide_desinstalar and re.search(r"\b(uninstall|desinstalar|unins\d*)\b", k):
                continue
            if k == clave:
                nivel = 0
            elif f" {clave} " in f" {k} ":
                nivel = 1
            elif len(clave) >= 3 and any(w.startswith(clave) for w in k.split()):
                nivel = 2        # "team" -> "microsoft teams" (pero nunca "steam": no empieza así)
            elif max((difflib.SequenceMatcher(None, clave, w).ratio() for w in [k] + k.split()
                      if w[:1] == clave[:1]), default=0) >= 0.82:
                nivel = 3        # error chico de dedo: "spotifi", "telegrm"
            else:
                continue
            orden = (nivel, len(k), 0 if tipo == "lnk" else 1)
            if mejor is None or orden < mejor[0]:
                mejor = (orden, tipo, destino)
    return (mejor[1], mejor[2]) if mejor else None


def abrir_app(nombre, cfg):
    clave = normal(nombre)
    apps = {normal(k): v for k, v in cfg.get("apps", {}).items()}
    if clave in apps:
        destino = apps[clave]
        if destino.startswith(("http", "whatsapp:", "spotify:", "ms-settings:")):
            if ES_MAC and destino.startswith("ms-settings:"):
                destino = "x-apple.systempreferences:"
            abrir(destino)
        elif ES_MAC:                              # en la Mac las de config son nombres de Windows (calc, notepad...)
            if not MAC.abrir_app(destino) and not MAC.abrir_app(nombre):
                return None
        else:
            subprocess.Popen(destino, shell=True, creationflags=SIN_VENTANA)
        return f"Abriendo {nombre}"
    # "gmail.com", "youtube punto com", etc.: ábrelo como página en el navegador
    dominio = _como_dominio(nombre)
    if dominio:
        abrir(dominio)
        return f"Abriendo {dominio}"
    if ES_MAC:
        return f"Abriendo {nombre}" if MAC.abrir_app(nombre) else None
    hallado = _buscar_app(clave)
    if hallado:
        tipo, destino = hallado
        if tipo == "lnk":
            abrir(destino)
        else:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{destino}"], creationflags=SIN_VENTANA)
        return f"Abriendo {nombre}"
    # ¿se instaló hace poco? relee la lista (solo si la guardada ya tiene rato) y busca otra vez
    if ES_WINDOWS and time.time() - _apps_leidas > 600 and refrescar_apps(timeout=12):
        hallado = _buscar_app(clave, store=_apps_store)
        if hallado:
            tipo, destino = hallado
            if tipo == "lnk":
                abrir(destino)
            else:
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{destino}"], creationflags=SIN_VENTANA)
            return f"Abriendo {nombre}"
    return None


_CARPETAS = {"descargas": "Descargas", "downloads": "Descargas", "documentos": "Documentos", "documents": "Documentos",
             "escritorio": "Escritorio", "desktop": "Escritorio"}
_CARPETAS_CASA = {"imagenes": "Pictures", "fotos": "Pictures", "musica": "Music", "videos": "Videos"}


def abrir_otra_cosa(nombre, cfg):
    """Cuando "abre X" no es una app: una carpeta tuya (descargas, documentos...) o un archivo, si dijiste
    qué tipo es ("abre el pdf de la tarea"). None si no hay nada claro: mejor decirlo que abrir otra cosa."""
    clave = normal(nombre)
    palabras = [w for w in clave.split() if w not in ("carpeta", "mis", "mi", "la", "el", "de")]
    if len(palabras) == 1:
        w = palabras[0]
        if w in _CARPETAS:
            ruta = carpetas_usuario()[_CARPETAS[w]]
            abrir(ruta)
            return f"Abriendo {_CARPETAS[w]}"
        if w in _CARPETAS_CASA:
            ruta = Path.home() / _CARPETAS_CASA[w]
            if ruta.exists():
                abrir(str(ruta))
                return f"Abriendo {w}"
    if "carpeta" in clave.split():
        nombre_c = re.sub(r"^.*?\bcarpeta\s+(?:de\s+|del\s+|de\s+la\s+)?", "", clave).strip()
        lugares = dict(carpetas_proyectos(cfg))
        for raiz in carpetas_usuario().values():
            try:
                for e in os.scandir(raiz):
                    if e.is_dir():
                        lugares.setdefault(normal(e.name), e.path)
            except OSError:
                pass
        if nombre_c in lugares:
            abrir(lugares[nombre_c])
            return f"Abriendo la carpeta {nombre_c}"
        parecida = difflib.get_close_matches(nombre_c, list(lugares), n=1, cutoff=0.8)
        if parecida:
            abrir(lugares[parecida[0]])
            return f"Abriendo la carpeta {parecida[0]}"
    if any(t in clave.split() for t in list(_TIPOS) + ["archivo", "documento", "carpeta"]):
        hallados = buscar_archivos(nombre, cfg, limite=2, max_seg=1.5)
        if hallados and hallados[0][1] >= 1 and (len(hallados) == 1 or hallados[0][1] > hallados[1][1]):
            abrir(hallados[0][0])
            return f"Abriendo {Path(hallados[0][0]).name}"
    return None


# ---------------------------------------------------------------- web

def youtube_buscar(q):
    abrir("https://www.youtube.com/results?search_query=" + urllib.parse.quote(q))
    return f"Buscando {q} en YouTube"


def youtube_reproducir(q, reciente=False):
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
    if reciente:
        url += "&sp=CAI%253D"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "es-MX,es"})
        html = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", "ignore")
        video = re.search(r'"videoId":"([\w-]{11})"', html)
    except Exception:
        video = None
    if video:
        abrir(f"https://www.youtube.com/watch?v={video.group(1)}")
        return f"Poniendo {q}"
    abrir(url)
    return f"No encontré el video exacto, te dejo la búsqueda de {q}"


def google(q, navegador=None):
    """Busca en Google en una pestaña nueva (del navegador que digas, o el tuyo de siempre)."""
    abrir_web("https://www.google.com/search?q=" + urllib.parse.quote(q), navegador)
    return f"Buscando {q}" + (f" en {navegador.title()}" if navegador and navegador in NAVEGADORES else "")


# ---------------------------------------------------------------- navegador

NAVEGADORES = {"brave": "brave.exe", "chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe",
               "microsoft edge": "msedge.exe", "firefox": "firefox.exe", "opera": "opera.exe", "vivaldi": "vivaldi.exe"}
_RE_NAV = r"navegador|brave|google chrome|chrome|microsoft edge|edge|firefox|opera|vivaldi"

# lo que abres seguido y no es app: va directo a la página
SITIOS = {
    "gmail": "https://mail.google.com", "correo": "https://mail.google.com", "mail": "https://mail.google.com",
    "youtube": "https://www.youtube.com", "netflix": "https://www.netflix.com", "chatgpt": "https://chatgpt.com",
    "chat gpt": "https://chatgpt.com", "claude": "https://claude.ai", "gemini": "https://gemini.google.com",
    "perplexity": "https://www.perplexity.ai", "instagram": "https://www.instagram.com", "insta": "https://www.instagram.com",
    "facebook": "https://www.facebook.com", "face": "https://www.facebook.com", "twitter": "https://x.com",
    "tiktok": "https://www.tiktok.com", "tik tok": "https://www.tiktok.com", "whatsapp web": "https://web.whatsapp.com",
    "amazon": "https://www.amazon.com.mx", "mercado libre": "https://www.mercadolibre.com.mx",
    "mercadolibre": "https://www.mercadolibre.com.mx", "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com", "docs": "https://docs.google.com", "google docs": "https://docs.google.com",
    "calendario": "https://calendar.google.com", "calendar": "https://calendar.google.com",
    "google calendar": "https://calendar.google.com", "maps": "https://maps.google.com", "google maps": "https://maps.google.com",
    "mapas": "https://maps.google.com", "outlook": "https://outlook.live.com", "hotmail": "https://outlook.live.com",
    "github": "https://github.com", "notion": "https://www.notion.so", "canva": "https://www.canva.com",
    "linkedin": "https://www.linkedin.com", "reddit": "https://www.reddit.com", "twitch": "https://www.twitch.tv",
    "pinterest": "https://www.pinterest.com", "wikipedia": "https://es.wikipedia.org",
    "traductor": "https://translate.google.com", "google translate": "https://translate.google.com",
    "vercel": "https://vercel.com", "netlify": "https://app.netlify.com", "figma": "https://www.figma.com",
    "binance": "https://www.binance.com", "spotify web": "https://open.spotify.com",
    "disney": "https://www.disneyplus.com", "disney plus": "https://www.disneyplus.com",
    "prime video": "https://www.primevideo.com", "max": "https://play.max.com", "hbo": "https://play.max.com",
    "sat": "https://www.sat.gob.mx", "google": "https://www.google.com",
}
_ARTICULOS = r"^(?:el|la|los|las|mi|mis|un|una|tu)\s+"


def navegador_predeterminado():
    """Ruta del .exe de tu navegador de siempre (el que abre los links), o None.
    Primero le pregunta al shell (lo mismo que usa Windows al abrir un link); el registro viejo (UserChoice) puede
    seguir diciendo Edge aunque ya hayas cambiado: Windows 11 ahora guarda tu elección en UserChoiceLatest."""
    if not ES_WINDOWS:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        # ASSOCF_IS_PROTOCOL = 0x1000, ASSOCSTR_EXECUTABLE = 2
        if ctypes.windll.shlwapi.AssocQueryStringW(0x1000, 2, "https", "open", buf, ctypes.byref(n)) == 0 \
                and buf.value.lower().endswith(".exe") and os.path.exists(buf.value):
            return buf.value
    except Exception as e:
        log.debug("Navegador por el shell: %s", e)
    try:
        import winreg
        for sub in ("UserChoiceLatest", "UserChoice"):
            try:
                clave = rf"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\{sub}"
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, clave) as k:
                    progid = winreg.QueryValueEx(k, "ProgId")[0]
                with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command") as k:
                    comando = winreg.QueryValueEx(k, "")[0]
                m = re.match(r'\s*"([^"]+)"|\s*(\S+)', comando)
                if m:
                    return m.group(1) or m.group(2)
            except OSError:
                continue
    except Exception:
        pass
    return None


_NAV_MAC = {"brave": "Brave Browser", "chrome": "Google Chrome", "google chrome": "Google Chrome",
            "edge": "Microsoft Edge", "microsoft edge": "Microsoft Edge", "firefox": "Firefox", "opera": "Opera",
            "vivaldi": "Vivaldi", "safari": "Safari", "arc": "Arc"}
_NAV_BONITO = {"brave.exe": "Brave", "chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox",
               "opera.exe": "Opera", "vivaldi.exe": "Vivaldi"}


def abrir_navegador(navegador=None):
    """"Abre mi navegador": si ya está abierto lo trae al frente, si no lo abre."""
    if ES_MAC:
        app = _NAV_MAC.get(navegador or "") or MAC.navegador_predeterminado()
        MAC.abrir_app(app)
        return f"Abriendo {app}"
    exe = NAVEGADORES.get(navegador or "") or navegador_predeterminado()
    nombre = re.split(r"[\\/]", exe)[-1].lower() if exe else ""
    bonito = _NAV_BONITO.get(nombre, "tu navegador")
    log.info("Navegador: %s", exe or "no sé cuál es")
    if ES_WINDOWS and nombre:
        from nucleo import controles as W
        ventanas = W._ventanas_con_hwnd()
        # el tuyo de siempre si está abierto; si no, cualquier navegador que ya tengas abierto
        for buscado in [nombre] + [x for x in _NAV_BONITO if x != nombre] if not navegador else [nombre]:
            for hwnd, _titulo, e in ventanas:
                if e == buscado:
                    W._al_frente(hwnd)
                    return f"Ahí está {_NAV_BONITO.get(e, 'tu navegador')}"
        try:
            os.startfile(exe)
            return f"Abriendo {bonito}"
        except OSError as e:
            log.warning("No pude abrir %s: %s", exe, e)
    abrir("https://www.google.com")
    return "Abriendo tu navegador"


def abrir_web(url=None, navegador=None, ventana_nueva=False):
    """Abre una página. Sin navegador: el de siempre, en una pestaña nueva de la ventana que ya tienes.
    navegador: "brave", "chrome"... ventana_nueva: en su propia ventana."""
    if ES_MAC:
        MAC.abrir_web(url or "https://www.google.com", _NAV_MAC.get(navegador or ""))
        return
    exe = NAVEGADORES.get(navegador or "")
    if not exe and (ventana_nueva or not url):
        exe = navegador_predeterminado()
    if not exe:
        abrir(url)
        return
    args = []
    if ventana_nueva:
        args.append("-new-window" if "firefox" in exe.lower() else "--new-window")
    if url:
        args.append(url)
    if not ES_WINDOWS:
        webbrowser.open(url or "about:blank")
        return
    try:
        os.startfile(exe, "open", subprocess.list2cmdline(args))
    except OSError:
        if not url:
            raise
        abrir(url)                      # no encontré ese navegador: en el de siempre


def _como_lo_dijiste(frase, t):
    """El pedazo de tu frase que corresponde a t, con sus mayúsculas y acentos ("SAT", no "sat")."""
    palabras = frase.split()
    for i in range(len(palabras)):
        for j in range(len(palabras), i, -1):
            pedazo = " ".join(palabras[i:j])
            if normal(pedazo) == t:
                return pedazo
    return t


def _sitio(t):
    t = re.sub(_ARTICULOS, "", t).strip()
    return SITIOS.get(t) or SITIOS.get(re.sub(r"\s+web$", "", t))


# ciudades -> aeropuerto, para armar la búsqueda de vuelos sin pelearse con calendarios
AEROPUERTOS = {
    "queretaro": "QRO", "qro": "QRO", "cdmx": "MEX", "ciudad de mexico": "MEX", "mexico": "MEX", "df": "MEX",
    "monterrey": "MTY", "guadalajara": "GDL", "cancun": "CUN", "riviera maya": "CUN", "playa del carmen": "CUN",
    "tulum": "TQO", "nayarit": "PVR", "riviera nayarit": "PVR", "nuevo vallarta": "PVR", "sayulita": "PVR",
    "puerto vallarta": "PVR", "vallarta": "PVR", "tepic": "TPQ", "los cabos": "SJD", "cabos": "SJD",
    "san jose del cabo": "SJD", "la paz": "LAP", "tijuana": "TIJ", "merida": "MID", "oaxaca": "OAX",
    "huatulco": "HUX", "puerto escondido": "PXM", "acapulco": "ACA", "mazatlan": "MZT", "leon": "BJX",
    "bajio": "BJX", "guanajuato": "BJX", "puebla": "PBC", "veracruz": "VER", "villahermosa": "VSA",
    "tuxtla": "TGZ", "chiapas": "TGZ", "chihuahua": "CUU", "hermosillo": "HMO", "culiacan": "CUL",
    "aguascalientes": "AGU", "san luis potosi": "SLP", "morelia": "MLM", "zacatecas": "ZCL", "durango": "DGO",
    "torreon": "TRC", "saltillo": "SLW", "cozumel": "CZM", "ixtapa": "ZIH", "zihuatanejo": "ZIH",
    "madrid": "MAD", "barcelona": "BCN", "nueva york": "NYC", "los angeles": "LAX", "miami": "MIA",
    "houston": "IAH", "dallas": "DFW", "chicago": "ORD", "las vegas": "LAS", "orlando": "MCO",
    "bogota": "BOG", "medellin": "MDE", "lima": "LIM", "buenos aires": "EZE", "santiago": "SCL",
    "paris": "PAR", "londres": "LON", "roma": "ROM", "tokio": "TYO", "toronto": "YYZ", "vancouver": "YVR",
}


def aeropuerto(lugar):
    """'Nayarit' -> 'PVR'. Si ya es código ('QRO') lo deja; si no lo conoce, regresa el nombre tal cual."""
    t = (lugar or "").strip()
    if re.fullmatch(r"[A-Za-z]{3}", t) and normal(t) not in AEROPUERTOS:
        return t.upper()
    n = re.sub(r"^(?:la |el |de |del )+", "", normal(t))
    return AEROPUERTOS.get(n) or next((v for k, v in AEROPUERTOS.items() if len(k) > 3 and k in n), t)


def _ciudad_cfg():
    try:
        from . import clima as CL
        return CL.ciudad_de_cfg({**cargar_json("config.defaults.json", {}), **cargar_json("config.json", {})})["nombre"]
    except Exception:
        return "Ciudad de México"


def url_vuelos(origen, destino, ida, regreso=""):
    """Google Flights ya con la búsqueda hecha (origen, destino, AAAA-MM-DD). En pesos y en español."""
    q = f"Flights to {aeropuerto(destino)} from {aeropuerto(origen or _ciudad_cfg())} on {ida}"
    if regreso:
        q += f" through {regreso}"
    return "https://www.google.com/travel/flights?q=" + urllib.parse.quote(q) + "&hl=es-419&curr=MXN&gl=mx"


_CANVAS = re.compile(r"\b(canvas|experiencia\s*21|mis\s+tareas|tablero(\s+de\s+tareas)?|tareas\s+del\s+tec|mis\s+cursos|"
                     r"calendario\s+(de\s+(mis\s+)?tareas|del\s+tec|de\s+canvas|de\s+entregas))\b")


def abrir_inteligente(frase, cfg):
    """Lo que dice cómo abrirlo: "nueva ventana de Brave", "gmail en Brave", "la página del SAT".
    None si la frase no trae pista de navegador (entonces se busca como app)."""
    t = re.sub(r"\bembrave\b", "en brave", normal(frase))       # Whisper junta "en Brave"
    # "abre mi canvas", "abre mis tareas en Brave": directo a tu Canvas (el login lo llena tu navegador)
    if _CANVAS.search(t):
        from .escuela import portal
        m = re.search(rf"\s+en\s+(?:el\s+)?({_RE_NAV})\b", t)
        abrir_web(portal(cfg) + ("/calendar" if "calendario" in t else ""), m.group(1) if m else None)
        return "Abriendo tu Canvas" + (f" en {m.group(1).title()}" if m and m.group(1) != "navegador" else "")
    # "abre mi navegador", "abre internet"
    if re.sub(_ARTICULOS, "", t).strip() in ("navegador", "internet", "browser", "navegador de internet",
                                               "explorador de internet", "navegador web"):
        return abrir_navegador()
    # nueva ventana / pestaña (de Brave, del navegador...)
    m = re.match(rf"^(?:una\s+|otra\s+)?(?:nueva\s+|otra\s+)?(ventana|pestana|tab)(?:\s+nueva)?"
                 rf"(?:\s+(?:de|del|en)\s+(?:el\s+)?(?P<nav>{_RE_NAV}))?$", t)
    if m and ("nueva" in t or "otra" in t):
        nav = m.group("nav")
        ventana = m.group(1) == "ventana"
        abrir_web(None if ventana else "https://www.google.com", nav, ventana_nueva=ventana)
        quien = f" de {nav.title()}" if nav and nav != "navegador" else ""
        return ("Abriendo una ventana nueva" if ventana else "Abriendo una pestaña nueva") + quien
    # "... en Brave" / "... en el navegador"
    nav = None
    m = re.search(rf"\s+en\s+(?:el\s+)?({_RE_NAV})$", t)
    if m:
        nav, t = m.group(1), t[:m.start()].strip()
    # "la página de X", "el sitio del SAT", "la web de la SEP"
    m = re.match(r"^(?:la\s+|el\s+)?(?:pagina|sitio|web|portal)\s+(?:web\s+|oficial\s+)?(?:de|del)\s+(?:la\s+|el\s+|los\s+)?(?P<x>.+)$", t)
    if m:
        t = m.group("x")
    elif not nav:
        return None
    url = _sitio(t) or _como_dominio(t.replace(" com", ".com").replace(" mx", ".mx"))
    if not url:            # "\SAT" en DuckDuckGo: te lleva directo al primer resultado
        url = "https://duckduckgo.com/?q=" + urllib.parse.quote("\\" + t)
    abrir_web(url, nav)
    return f"Abriendo {_como_lo_dijiste(frase, t)}" + (f" en {nav.title()}" if nav and nav != "navegador" else "")


def abrir_sitio_o_video(frase):
    """Ya sé que no es app ni archivo: ¿es una página conocida o un video de YouTube?"""
    t = re.sub(_ARTICULOS, "", normal(frase)).strip()
    m = re.match(r"^(?:ultimo|nuevo)\s+video\s+de\s+(?P<q>.+)$", t)
    if m:
        return youtube_reproducir(m.group("q"), reciente=True)
    m = re.match(r"^video\s+de\s+(?P<q>.+)$", t)
    if m:
        return youtube_reproducir(m.group("q"))
    m = re.match(r"^canal\s+de\s+(?P<q>.+)$", t)
    if m:
        return youtube_buscar(m.group("q"))
    url = _sitio(t)
    if url:
        abrir_web(url)
        return f"Abriendo {_como_lo_dijiste(frase, re.sub(_ARTICULOS, '', t))}"
    return None


def spotify_buscar(busqueda):
    abrir("spotify:search:" + urllib.parse.quote(busqueda))
    return f"Te abrí {busqueda} en Spotify"


_spotify_app = {"t": 0.0, "valor": None}


def spotify_instalado():
    """¿Esta compu tiene la app de Spotify? (para poner canciones sin conectar la cuenta). Se guarda 10 min."""
    if _spotify_app["valor"] is not None and time.time() - _spotify_app["t"] < 600:
        return _spotify_app["valor"]
    hay = False
    try:
        if ES_MAC:
            hay = MAC.osa('id of application "Spotify"') is not None
        elif ES_WINDOWS:
            import winreg
            try:
                winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "spotify"))
                hay = True
            except OSError:
                hay = os.path.exists(os.path.join(os.environ.get("APPDATA", ""), "Spotify", "Spotify.exe"))
    except Exception:
        hay = False
    _spotify_app.update(t=time.time(), valor=hay)
    return hay


def tocar_cancion(uri, titulo):
    """Pone una canción en el Spotify de esta compu sin la cuenta conectada (sin la API de Spotify).
    Mac: la app de Spotify obedece AppleScript (play track). Windows: la abre y, con los controles de medios,
    revisa que sea esa y le da play. Regresa "sonando" si ya suena, "abierta" si solo se abrió."""
    if ES_MAC:
        if MAC.osa(f'tell application "Spotify" to play track "{uri}"', timeout=15) is not None:
            return "sonando"
        abrir(uri)
        return "abierta"
    abrir(uri)
    if not ES_WINDOWS:
        return "abierta"
    try:
        from nucleo import medios
    except Exception:
        return "abierta"
    buscado = (titulo or "").strip().lower()
    for _ in range(12):                      # Spotify tarda en abrir; hasta ~6 s
        time.sleep(0.5)
        for x in medios.sesiones():
            if "spotify" not in x["app"].lower() or (x["titulo"] or "").strip().lower() != buscado:
                continue
            if x["estado"] == medios.REPRODUCIENDO:
                return "sonando"
            medios.controlar("play", "spotify")    # ya es esa canción, nada más está en pausa
            return "sonando"
    return "abierta"


_claude_app = {"t": 0.0, "valor": None}


def claude_escritorio():
    """¿Tienes la app de escritorio de Claude? Regresa cómo se encontró ("protocolo", "shell", "inicio") o None.
    Ojo: la app de la Microsoft Store (MSIX) no deja su protocolo claude:// en el registro clásico, por eso se
    revisa también la asociación del shell y la lista de apps de Inicio."""
    if not ES_WINDOWS:
        return None
    if time.time() - _claude_app["t"] < 600:
        return _claude_app["valor"]
    valor = None
    import winreg
    for raiz, ruta in ((winreg.HKEY_CURRENT_USER, r"Software\Classes\claude"), (winreg.HKEY_CLASSES_ROOT, "claude")):
        try:
            with winreg.OpenKey(raiz, ruta) as k:
                winreg.QueryValueEx(k, "URL Protocol")
                valor = "protocolo"
                break
        except OSError:
            continue
    if not valor:
        try:
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(1024)
            n = wintypes.DWORD(1024)
            # ASSOCF_IS_PROTOCOL = 0x1000, ASSOCSTR_FRIENDLYAPPNAME = 4: también encuentra apps empaquetadas
            if ctypes.windll.shlwapi.AssocQueryStringW(0x1000, 4, "claude", None, buf, ctypes.byref(n)) == 0 and buf.value:
                valor = "shell"
        except Exception:
            pass
    if not valor and "claude" in _apps_instaladas():
        valor = "inicio"
    _claude_app.update(t=time.time(), valor=valor)
    log.info("App de escritorio de Claude: %s", valor or "no la encontré")
    return valor


def claude_nuevo(modo="chat", proyecto="", prompt="", cfg=None):
    """Abre la app de escritorio de Claude en un chat nuevo (modo chat), una sesión nueva de Claude Code
    (modo sesion) o una tarea nueva de Cowork (modo tarea), con el prompt ya escrito si hay. Sin la app de
    escritorio: el chat en claude.ai y la sesión en una terminal."""
    modo = {"sesión": "sesion", "code": "sesion", "cowork": "tarea"}.get(modo, modo)
    if modo not in ("chat", "sesion", "tarea"):
        modo = "chat"
    carpeta = None
    if proyecto and modo != "chat":
        carpeta = buscar_proyecto(proyecto, cfg or {})
        if not carpeta:
            return f"No encontré el proyecto {proyecto}"
    prompt = (prompt or "").strip()[:12000]
    if claude_escritorio():
        base = {"chat": "claude://claude.ai/new", "sesion": "claude://code/new", "tarea": "claude://cowork/new"}[modo]
        params = {}
        if prompt:
            params["q"] = prompt
        if carpeta:
            params["folder"] = carpeta
        url = base + ("?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote) if params else "")
        try:
            abrir(url)
        except OSError as e:                 # la app está pero no tomó el link: la abro y ya
            log.warning("claude:// no abrió (%s); abro la app de Claude", e)
            aumid = _apps_instaladas().get("claude")
            if aumid:
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{aumid}"], creationflags=SIN_VENTANA)
                if prompt:
                    copiar(prompt)
                    return "Abrí Claude; te dejé lo que le ibas a decir en el portapapeles"
                return "Abrí Claude"
            raise
        que = {"chat": "un chat nuevo en Claude", "sesion": "una sesión nueva de Claude Code",
               "tarea": "una tarea nueva en Claude"}[modo]
        extra = f" en {Path(carpeta).name}; confírmale la carpeta" if carpeta else ""
        return f"Abrí {que}{extra}"
    if modo == "sesion":
        return claude_code_en(carpeta or str(Path.home()), prompt, cfg or {})
    abrir("https://claude.ai/new" + ("?q=" + urllib.parse.quote(prompt) if prompt else ""))
    return "Abrí un chat nuevo en claude.ai"


def claude_escribir(texto):
    r = claude_nuevo("chat", prompt=texto)
    return "Listo, se lo dejé a Claude" if texto else r


# ---------------------------------------------------------------- whatsapp

def buscar_contacto(nombre):
    contactos = cargar_json("contactos.json", {})
    limpio = re.sub(r"^(mi|a|al|la|el)\s+", "", normal(nombre))
    tabla = {normal(k): (k, v) for k, v in contactos.items()}
    if limpio in tabla:
        return tabla[limpio]
    parecido = difflib.get_close_matches(limpio, tabla.keys(), n=1, cutoff=0.6)
    return tabla[parecido[0]] if parecido else None


def _abrir_chat(numero, texto=""):
    numero = re.sub(r"\D", "", numero)
    params = f"phone={numero}" + (f"&text={urllib.parse.quote(texto)}" if texto else "")
    try:
        abrir(f"whatsapp://send?{params}")
    except OSError:  # sin WhatsApp de escritorio, usa el web
        abrir(f"https://web.whatsapp.com/send?{params}")


def _ventana_whatsapp():
    """La ventana de WhatsApp de escritorio (aunque esté atrás), o None."""
    if not ES_WINDOWS:
        return None
    user32 = ctypes.windll.user32
    hallada = []
    PROTO = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def una(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            largo = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(largo + 1)
            user32.GetWindowTextW(hwnd, buf, largo + 1)
            if buf.value.strip().lower().startswith("whatsapp"):
                hallada.append(hwnd)
                return False
        return True

    user32.EnumWindows(PROTO(una), 0)
    return hallada[0] if hallada else None


def _traer_whatsapp():
    """Windows no deja que un programa de fondo (Ónix atendiendo al iPhone o a la app) le robe el frente a otra
    ventana: se le da un Alt suelto, que sí lo permite, y se trae la de WhatsApp."""
    hwnd = _ventana_whatsapp()
    if not hwnd:
        return False
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                     # SW_RESTORE
    tecla(0x12)                                        # Alt
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.3)
    return "whatsapp" in titulo_ventana_activa().lower()


def _esperar_whatsapp(segundos=10):
    fin = time.time() + segundos
    intento = time.time() + 3
    while time.time() < fin:
        if "whatsapp" in titulo_ventana_activa().lower():
            return True
        if time.time() > intento:                      # abrió atrás: tráela al frente
            intento = time.time() + 2.5
            if _traer_whatsapp():
                return True
        time.sleep(0.25)
    return False


_CARGANDO_WA = ("cargando tus chats", "cargando tus mensajes", "no cierres esta ventana", "descargando tus mensajes",
                "loading your chats", "loading chats", "don't close this window", "loading messages")


def _texto_whatsapp():
    """Lo que se lee en la ventana de WhatsApp (con el OCR de Windows), en minúsculas; "" si no se pudo leer."""
    hwnd = _ventana_whatsapp()
    if not hwnd:
        return ""
    try:
        from PIL import ImageGrab
        from nucleo import ocr
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
        if r.right - r.left < 200 or r.bottom - r.top < 200:
            return ""
        img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
        return ocr.leer_imagen(img).lower()
    except Exception as e:
        log.debug("leer WhatsApp: %s", e)
        return ""


def _whatsapp_cargando():
    t = _texto_whatsapp()
    return any(x in t for x in _CARGANDO_WA)


def _esperar_que_cargue(segundos=90):
    """WhatsApp recién abierto se queda en «Cargando tus chats…» un rato: ahí un Enter no manda nada. True si ya
    terminó de cargar (o no estaba cargando)."""
    if not _whatsapp_cargando():
        return True
    log.info("WhatsApp está cargando sus chats; espero antes de mandar")
    fin = time.time() + segundos
    while time.time() < fin:
        time.sleep(3)
        if not _whatsapp_cargando():
            time.sleep(2)
            return True
    return False


def whatsapp_mensaje(contacto, texto):
    encontrado = buscar_contacto(contacto)
    if not encontrado:
        return f"No tengo a {contacto} en tus contactos, agrégalo en contactos.json"
    nombre, numero = encontrado
    _abrir_chat(numero, texto)
    if not _esperar_whatsapp(12):
        return f"Te dejé el mensaje escrito para {nombre}, no pude confirmar que WhatsApp abrió"
    if _whatsapp_cargando():
        # mientras carga, el enlace al chat se pierde: cuando termine se vuelve a abrir el chat con el texto
        if not _esperar_que_cargue():
            return (f"No le mandé nada a {nombre}: WhatsApp de tu PC sigue cargando tus chats. Cuando termine, "
                    "pídemelo otra vez")
        _abrir_chat(numero, texto)
        if not _esperar_whatsapp(12):
            return f"Te dejé el mensaje escrito para {nombre}, no pude confirmar que WhatsApp abrió"
    # WhatsApp tarda en cargar el chat y poner el cursor en el texto; la primera vez más.
    # Esperamos a que la ventana se quede quieta antes de dar Enter.
    time.sleep(3.2)
    if "whatsapp" not in titulo_ventana_activa().lower() and not _traer_whatsapp():
        return f"Te dejé el mensaje escrito para {nombre}, dale tú al enviar"
    if _whatsapp_cargando():
        return f"No le mandé nada a {nombre}: WhatsApp de tu PC está cargando tus chats. Pídemelo otra vez en un rato"
    tecla(0x0D)              # enviar
    time.sleep(0.6)
    tecla(0x0D)             # por si el primero cayó antes de cargar (el segundo en vacío no hace nada)
    return f"Mensaje enviado a {nombre}"


def whatsapp_llamar(contacto):
    encontrado = buscar_contacto(contacto)
    if not encontrado:
        return f"No tengo a {contacto} en tus contactos"
    nombre, numero = encontrado
    _abrir_chat(numero)
    return f"Te abrí el chat de {nombre}, dale al botón de llamada"


# ---------------------------------------------------------------- documentos

def carpetas_usuario():
    """Escritorio, Documentos y Descargas reales (respetando OneDrive)."""
    def _shell(csidl, respaldo):
        if ES_WINDOWS:
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf) == 0:
                return buf.value
        return str(respaldo)
    if ES_MAC:
        return MAC.carpetas_usuario()
    return {"Escritorio": _shell(0x10, Path.home() / "Desktop"),
            "Documentos": _shell(0x05, Path.home() / "Documents"),
            "Descargas": str(Path.home() / "Downloads")}


_SALTAR = {"node_modules", ".git", ".venv", "venv", "__pycache__", "site-packages", ".cache", "appdata",
           "$recycle.bin", "dist", "build", ".next", "library", "packages"}
_VACIAS = {"el", "la", "los", "las", "de", "del", "un", "una", "unos", "unas", "mi", "mis", "a", "al", "por",
           "para", "que", "se", "llama", "y", "en", "con", "archivo", "archivos", "documento", "documentos",
           "ese", "esa", "este", "esta", "the", "of",
           # lo que se cuela de la orden: "mándame a mi celular el pdf que tengo en escritorio de panel del bot"
           "celular", "cel", "telefono", "tengo", "escritorio", "descargas", "pc", "compu", "computadora",
           "mandame", "manda", "pasame", "envia", "enviame", "porfa", "favor", "whatsapp", "correo"}
_TIPOS = {"pdf": (".pdf",), "word": (".docx", ".doc"), "excel": (".xlsx", ".xls", ".csv"),
          "presentacion": (".pptx", ".ppt", ".key"), "foto": (".png", ".jpg", ".jpeg", ".heic", ".webp"),
          "imagen": (".png", ".jpg", ".jpeg", ".heic", ".webp", ".gif"), "video": (".mp4", ".mov", ".mkv", ".avi"),
          "zip": (".zip", ".rar", ".7z")}


def _raices_archivos(cfg=None):
    c = carpetas_usuario()
    raices = [c["Escritorio"], c["Documentos"], c["Descargas"], str(Path.home() / "Pictures"),
              str(Path.home() / "Desktop"), str(Path.home() / "OneDrive" / "Desktop"),
              str(Path.home() / "OneDrive" / "Documentos"), str(Path.home() / "OneDrive" / "Documents")]
    raices += list((cfg or {}).get("carpetas_proyectos", []))
    if not ES_WINDOWS:
        raices.append(str(Path.home() / "dev"))
    vistas, unicas = set(), []
    for r in raices:
        try:
            clave = str(Path(r).resolve()).lower()
        except Exception:
            continue
        if clave not in vistas and Path(r).is_dir():
            vistas.add(clave)
            unicas.append(str(r))
    return unicas


_RUIDO_RUTA = ("\\appdata\\", "\\node_modules\\", "\\.git\\", "\\.venv\\", "\\site-packages\\", "\\$recycle.bin\\",
               "\\.cache\\", "\\__pycache__\\", "\\windows\\")


def _sql(texto):
    return str(texto).replace("'", "''")


def indice_windows(palabras=(), extensiones=None, carpeta=None, limite=300, orden_fecha=True):
    """Rutas desde el índice de búsqueda de Windows (instantáneo, todo tu perfil). None si no está disponible."""
    if not ES_WINDOWS:
        return None
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None
    try:
        pythoncom.CoInitialize()
        conexion = win32com.client.Dispatch("ADODB.Connection")
        conexion.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
    except Exception as e:
        log.debug("Índice de Windows no disponible: %s", e)
        return None
    try:
        conds = []
        # vocales con comodín: "presentacion" también encuentra "Presentación"
        pal = [re.sub(r"[aeiou]", "_", w) for w in palabras if len(w) >= 3]
        if pal:
            conds.append("(" + " OR ".join(f"System.FileName LIKE '%{_sql(w)}%'" for w in pal) + ")")
        if extensiones:
            conds.append("(" + " OR ".join(f"System.FileExtension = '{_sql(e)}'" for e in extensiones) + ")")
        alcance = str(carpeta or Path.home()).replace("\\", "/")
        sql = (f"SELECT TOP {int(limite)} System.ItemPathDisplay FROM SystemIndex WHERE SCOPE='file:{_sql(alcance)}' "
               f"AND System.ItemType <> 'Directory'" + "".join(f" AND {c}" for c in conds) +
               (" ORDER BY System.DateModified DESC" if orden_fecha else ""))
        rs = win32com.client.Dispatch("ADODB.Recordset")
        rs.Open(sql, conexion)
        rutas = []
        while not rs.EOF:
            r = rs.Fields.Item("System.ItemPathDisplay").Value
            if r and not any(x in r.lower() for x in _RUIDO_RUTA):
                rutas.append(r)
            rs.MoveNext()
        rs.Close()
        return rutas
    except Exception as e:
        log.debug("Índice de Windows: %s", e)
        return None
    finally:
        try:
            conexion.Close()
        except Exception:
            pass


def listar_archivos(que="", donde="", limite=8):
    """Los archivos más recientes de un tipo en una carpeta: "qué pdfs tengo en el escritorio"."""
    exts = None
    for clave, e in _TIPOS.items():
        if clave in que or (clave == "presentacion" and "presentac" in que) or (clave == "imagen" and "imagen" in que):
            exts = e
    if not exts and "pdf" in que:
        exts = _TIPOS["pdf"]
    c = carpetas_usuario()
    carpeta = {"escritorio": c["Escritorio"], "descargas": c["Descargas"], "documentos": c["Documentos"],
               "imagenes": str(Path.home() / "Pictures"), "fotos": str(Path.home() / "Pictures")}.get(donde)
    rutas = indice_windows(extensiones=exts, carpeta=carpeta, limite=limite * 3)
    if rutas is None:                          # sin índice: recorre la carpeta (o tus carpetas de siempre)
        rutas = []
        for raiz in ([carpeta] if carpeta else _raices_archivos())[:6]:
            for base, dirs, archivos in os.walk(raiz):
                dirs[:] = [d for d in dirs if d.lower() not in _SALTAR and not d.startswith(".")]
                rutas += [os.path.join(base, a) for a in archivos if not exts or a.lower().endswith(exts)]
                if len(rutas) > 400:
                    break
        rutas.sort(key=lambda r: -os.path.getmtime(r) if os.path.exists(r) else 0)
    return rutas[:limite]


def buscar_archivos(texto, cfg=None, limite=5, max_seg=2.5):
    """Busca archivos por nombre: primero en el índice de Windows (todo tu perfil, al instante), y si no está, en
    Escritorio, Documentos, Descargas, Imágenes y proyectos (corta a los ~2.5 s). Tolerante a errores de dictado:
    "panel del board" encuentra "Panel del bot.pdf". Regresa [(ruta, puntaje)] del mejor al peor."""
    palabras_q = normal(texto).split()
    exts = None
    for t in palabras_q:
        if t in _TIPOS:
            exts = _TIPOS[t]
    q = [t for t in palabras_q if t not in _VACIAS and t not in _TIPOS]
    if not q:
        return []
    fin = time.time() + max_seg
    hallados = {}

    def puntaje(nombre):
        palabras = normal(os.path.splitext(nombre)[0]).split()
        if not palabras:
            return 0
        p = 0.0
        for t in q:
            if t in palabras or (len(t) >= 3 and any(w.startswith(t) for w in palabras)):
                p += 1
            elif len(t) >= 3 and any(difflib.SequenceMatcher(None, t, w).ratio() >= 0.8 for w in palabras):
                p += 0.8
        # Whisper junta o separa palabras: "demonix" es "Demo Onix", "panel delbot" es "Panel del bot"
        jq, junto = "".join(q), "".join(w for w in palabras if w not in _VACIAS)
        if len(jq) >= 5 and junto and (jq in junto or junto in jq or
                                       difflib.SequenceMatcher(None, jq, junto).ratio() >= 0.82):
            return max(p / len(q), 0.9)
        return p / len(q)

    def recorrer(carpeta, prof):
        if prof > 5 or time.time() > fin:
            return
        try:
            entradas = os.scandir(carpeta)
        except OSError:
            return
        with entradas:
            for e in entradas:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name.lower() not in _SALTAR and not e.name.startswith("."):
                            recorrer(e.path, prof + 1)
                    elif not exts or e.name.lower().endswith(exts):
                        sc = puntaje(e.name)
                        if sc >= 0.5 and e.path not in hallados:
                            # desempate por parecido de la frase completa ("panel board" ~ "panel del bot",
                            # no "panel solar cotizacion"); la fecha solo si siguen empatados
                            parecido = difflib.SequenceMatcher(
                                None, " ".join(q), " ".join(w for w in normal(os.path.splitext(e.name)[0]).split()
                                                            if w not in _VACIAS)).ratio()
                            hallados[e.path] = (sc, parecido, e.stat().st_mtime)
                except OSError:
                    continue

    def calificar(ruta):
        nombre = os.path.basename(ruta)
        sc = puntaje(nombre)
        if sc >= 0.5 and ruta not in hallados:
            parecido = difflib.SequenceMatcher(
                None, " ".join(q), " ".join(w for w in normal(os.path.splitext(nombre)[0]).split() if w not in _VACIAS)).ratio()
            try:
                hallados[ruta] = (sc, parecido, os.path.getmtime(ruta))
            except OSError:
                pass

    t0 = time.time()
    del_indice = indice_windows(q, exts)
    if del_indice:
        for ruta in del_indice:
            calificar(ruta)
        log.info("Índice de Windows: %d candidatos, %d sirven (%.2f s)", len(del_indice), len(hallados), time.time() - t0)
    if not hallados:                         # sin índice o no salió nada: a la antigua
        for raiz in _raices_archivos(cfg):
            recorrer(raiz, 0)
    orden = sorted(hallados.items(), key=lambda kv: (-kv[1][0], -kv[1][1], -kv[1][2]))
    return [(ruta, round(sc, 2)) for ruta, (sc, _, _) in orden[:limite]]


def carpeta_recibidos():
    """Escritorio\\Ónix: aquí caen los archivos que le mandas a Ónix desde el celular."""
    carpeta = Path(carpetas_usuario()["Escritorio"]) / "Ónix"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def carpeta_onix(*sub):
    """Escritorio\\Ónix\\<sub>: donde Ónix guarda lo suyo (clases grabadas, textos copiados, gastos, horas)."""
    carpeta = carpeta_recibidos().joinpath(*sub) if sub else carpeta_recibidos()
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def nombre_archivo(texto, maximo=60):
    """Algo que sirve como nombre de archivo en Windows: sin \\ / : * ? " < > | y sin espacios de más."""
    t = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", texto or "")
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t[:maximo].rstrip(" .") or "sin nombre"


def carpeta_documentos():
    """Documentos\\Onix, respetando si Documentos está en OneDrive."""
    base = None
    if ES_WINDOWS:
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
            base = Path(buf.value)
    carpeta = (base or Path.home() / "Documents") / "Onix"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def python_onix():
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe")) if exe.name.lower() == "pythonw.exe" else str(exe)


def guia_documentos(cfg):
    return f"""Documentos y tareas:
- Guarda todo en {carpeta_documentos()} con un nombre claro, y ábrelo al terminar (Start-Process).
- Word: python-docx; Excel: openpyxl; PowerPoint: python-pptx. Ejecuta tus scripts con {python_onix()}
  (ya tiene esas librerías). Borra el script temporal al terminar.
- Tareas escolares, a menos que te pida otra cosa: {cfg.get("estilo_tareas", "")}
- Escribe el contenido completo y de calidad, nada de relleno ni texto que suene a IA.
"""


# ---------------------------------------------------------------- agente

def _claude():
    return shutil.which("claude")


REGLAS_AGENTE = """Eres Ónix, un asistente de voz con acceso completo a esta PC con Windows.
Ejecuta la instrucción del usuario usando tus herramientas (PowerShell, archivos, lo que necesites).
Reglas:
- Si la instrucción implica borrar o sobrescribir archivos, desinstalar programas, pagar, transferir
  dinero, o tocar cuentas de bancos o exchanges, NO lo hagas todavía: responde qué harías exactamente
  y pide que te lo confirme.
- Para abrir apps o páginas usa Start-Process.
- Al terminar responde en una o dos frases cortas en español mexicano casual, sin markdown,
  porque tu respuesta se va a leer en voz alta.
"""


SIN_CUENTA_CLAUDE = ("Todavía no conectas tu Claude. En la app ve a Ajustes › Tu cuenta de Claude y sigue los pasos: "
                     "son 5 minutos y luego ya te contesto todo.")


def sin_cuenta_claude(cfg):
    """En la nube de un cliente: sin su token, sin API key y sin sesión de Claude Code no hay con qué pensar. Antes
    agarraba la llave de quien le prestó el servidor; ahora le pide la suya y no gasta la de nadie."""
    if not os.environ.get("ONIX_NUBE"):
        return False
    if str((cfg or {}).get("api_key") or "").strip():
        return False
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return False
    from pathlib import Path as _P
    return not (_P.home() / ".claude" / ".credentials.json").exists()


def _entorno_claude():
    """Entorno para los subprocesos de Claude; agrega la API key si la pusiste en los ajustes."""
    env = dict(os.environ, ONIX_INTERNO="1")
    from nucleo import llave_gamz as LG
    if LG.entorno(env):                           # Ónix de un cliente: la API de Alex, nunca su cuenta de Claude
        return env
    try:
        cfg = cargar_json("config.json", {})
        key = (cfg.get("api_key") or "").strip()
        if key.startswith("sk-ant-oat"):          # token de tu Claude Pro/Max: tu plan
            env["CLAUDE_CODE_OAUTH_TOKEN"] = key
            env["ANTHROPIC_API_KEY"] = ""
        elif key:
            env["ANTHROPIC_API_KEY"] = key
    except Exception:
        pass
    return env


def tarea_pc(instruccion, cfg, continuar=False):
    if sin_cuenta_claude(cfg):
        return SIN_CUENTA_CLAUDE
    exe = _claude()
    if not exe:
        return "No encontré Claude Code instalado"
    CARPETA_AGENTE.mkdir(parents=True, exist_ok=True)
    args = [exe, "-p", "--output-format", "text"]
    if continuar:
        args.append("--continue")
    # modo -p con permisos normales: lo que necesite permiso se niega solo (modo respaldo, sin preguntar)
    entorno = _entorno_claude()
    prompt = instruccion if continuar else REGLAS_AGENTE + guia_documentos(cfg) + "\nInstrucción: " + instruccion
    try:
        r = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8",
                           cwd=CARPETA_AGENTE, env=entorno, timeout=600, creationflags=SIN_VENTANA)
    except subprocess.TimeoutExpired:
        return "Se tardó demasiado, lo corté"
    salida = (r.stdout or "").strip()
    if r.returncode != 0 and not salida:
        return "Algo falló con Claude Code: " + (r.stderr or "").strip()[:150]
    return salida[-400:] or "Listo"



def preguntar_claude(prompt, modelo="haiku", timeout=60):
    """Llamada corta a Claude (sin herramientas) para entender comandos."""
    exe = _claude()
    if not exe:
        return None
    CARPETA_AGENTE.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([exe, "-p", "--model", modelo, "--output-format", "text"], input=prompt,
                           capture_output=True, text=True, encoding="utf-8", cwd=CARPETA_AGENTE,
                           env=_entorno_claude(), timeout=timeout,
                           creationflags=SIN_VENTANA)
        return r.stdout
    except Exception:
        return None
