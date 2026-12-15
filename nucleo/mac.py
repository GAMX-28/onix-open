"""Ónix en la Mac: lo que en Windows se hace con las APIs de Windows, aquí con lo que ya trae macOS
(osascript, open, pmset, pbcopy/pbpaste, screencapture, afplay, say, ioreg). Nada que instalar.

Lo usan acciones.py, audio.py, voz.py, controles.py, pantalla.py y app.py cuando sys.platform == "darwin".
Cada función regresa algo útil, o None / False si macOS no dejó (y lo deja en el log).

Permisos que pide la Mac la primera vez (Ajustes del Sistema › Privacidad y seguridad):
- Micrófono: para oírte.
- Accesibilidad: para escribir y apretar teclas por ti (teclear, atajos, bloquear).
- Grabación de pantalla: para las capturas que ve Claude.
- Automatización: para controlar Spotify, Música y Terminal.
"""
import difflib
import logging
import os
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

log = logging.getLogger("onix")


def _normal(texto):
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s]", " ", t).strip()


def _comillas(texto):
    """Texto dentro de comillas de AppleScript."""
    return '"' + str(texto).replace("\\", "\\\\").replace('"', '\\"') + '"'


def osa(script, timeout=10):
    """Corre AppleScript. Regresa lo que imprime (sin espacios de más) o None si falló."""
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        log.debug("osascript: %s", e)
        return None
    if r.returncode != 0:
        log.debug("osascript falló: %s", (r.stderr or "").strip()[:200])
        return None
    return (r.stdout or "").strip()


# ---------------------------------------------------------------- volumen (misma forma que nucleo/audio.py)
def _app_musica():
    """Spotify o Música, la que esté abierta (o None)."""
    for app in ("Spotify", "Music"):
        if osa(f"application {_comillas(app)} is running") == "true":
            return app
    return None


def nivel():
    """(porcentaje 0-100, silenciado). Si la salida no tiene volumen en macOS (bocinas del monitor por HDMI), es el
    volumen de Spotify / Música: así la perilla del Pin sigue subiendo y bajando lo que suena."""
    r = osa("set v to get volume settings\nreturn (output volume of v as text) & \",\" & (output muted of v as text)")
    try:
        pct, mudo = (r or "").split(",")
        return int(pct), mudo.strip() == "true"
    except ValueError:
        pass
    app = _app_musica()
    if app:
        v = osa(f"tell application {_comillas(app)} to get sound volume")
        if v and v.strip().isdigit():
            return int(v), False
    raise RuntimeError("macOS no me dijo el volumen (la salida de audio no tiene volumen y no hay música abierta)")


def _con_volumen_del_sistema():
    r = osa("output volume of (get volume settings) as text")
    return bool(r) and r.strip().isdigit()


def fijar(pct):
    pct = max(0, min(100, int(round(pct))))
    if _con_volumen_del_sistema():
        osa(f"set volume output volume {pct}")
        if pct > 0:
            osa("set volume without output muted")
        return pct
    app = _app_musica()
    if app:
        osa(f"tell application {_comillas(app)} to set sound volume to {pct}")
    return pct


def cambiar(delta):
    actual, mudo = nivel()
    if mudo and delta > 0:
        silenciar(False)
    return fijar(actual + delta)


def silenciar(si=None):
    _, mudo = nivel()
    nuevo = (not mudo) if si is None else bool(si)
    osa("set volume " + ("with" if nuevo else "without") + " output muted")
    return nuevo


# ---------------------------------------------------------------- portapapeles
def copiar(texto):
    subprocess.run(["pbcopy"], input=(texto or "").encode("utf-8"), timeout=5)


def texto_portapapeles():
    try:
        return subprocess.run(["pbpaste"], capture_output=True, timeout=5).stdout.decode("utf-8", "replace")
    except Exception:
        return ""


# ---------------------------------------------------------------- abrir cosas y apps
def abrir(destino):
    """Un link, archivo o carpeta, con lo que la Mac tiene para eso."""
    subprocess.Popen(["open", str(destino)])


CARPETAS_APPS = [Path("/Applications"), Path("/Applications/Utilities"), Path("/System/Applications"),
                 Path("/System/Applications/Utilities"), Path.home() / "Applications"]
_apps = (0.0, {})


def apps_instaladas():
    """{nombre normalizado: ruta del .app}. Se guarda 5 min."""
    global _apps
    if _apps[1] and time.time() - _apps[0] < 300:
        return _apps[1]
    hallas = {}
    for carpeta in CARPETAS_APPS:
        try:
            for e in os.scandir(carpeta):
                if e.name.endswith(".app"):
                    hallas.setdefault(_normal(e.name[:-4]), e.path)
                elif e.is_dir() and not e.name.startswith("."):          # /Applications/Microsoft Office/...
                    try:
                        for s in os.scandir(e.path):
                            if s.name.endswith(".app"):
                                hallas.setdefault(_normal(s.name[:-4]), s.path)
                    except OSError:
                        pass
        except OSError:
            pass
    # nombres en español que la gente dice para las de Apple
    for dicho, real in (("calculadora", "calculator"), ("notas", "notes"), ("calendario", "calendar"),
                        ("mensajes", "messages"), ("musica", "music"), ("fotos", "photos"), ("correo", "mail"),
                        ("configuracion", "system settings"), ("ajustes", "system settings"),
                        ("terminal", "terminal"), ("explorador", "finder"), ("archivos", "finder"),
                        ("recordatorios", "reminders"), ("mapas", "maps"), ("vista previa", "preview"),
                        ("bloc de notas", "textedit"), ("captura", "screenshot"), ("vs code", "visual studio code"),
                        ("code", "visual studio code"), ("app store", "app store"), ("facetime", "facetime")):
        if real in hallas:
            hallas.setdefault(dicho, hallas[real])
    _apps = (time.time(), hallas)
    return hallas


def buscar_app(nombre):
    """Ruta del .app que corresponde a lo que pediste, o None si no hay una clara (mismo criterio que en Windows:
    exacto > palabra completa > empieza igual > error chico de dedo)."""
    clave = _normal(nombre)
    if not clave:
        return None
    mejor = None
    for k, ruta in apps_instaladas().items():
        if k == clave:
            nivel_ = 0
        elif f" {clave} " in f" {k} ":
            nivel_ = 1
        elif len(clave) >= 3 and any(w.startswith(clave) for w in k.split()):
            nivel_ = 2
        elif max((difflib.SequenceMatcher(None, clave, w).ratio() for w in [k] + k.split() if w[:1] == clave[:1]),
                 default=0) >= 0.82:
            nivel_ = 3
        else:
            continue
        orden = (nivel_, len(k))
        if mejor is None or orden < mejor[0]:
            mejor = (orden, ruta)
    return mejor[1] if mejor else None


def abrir_app(nombre):
    """True si encontró la app y la abrió (o la trajo al frente si ya estaba abierta)."""
    ruta = buscar_app(nombre)
    if not ruta:
        return False
    subprocess.Popen(["open", ruta])
    return True


def apps_abiertas():
    r = osa('tell application "System Events" to get name of every application process whose background only is false')
    return [x.strip() for x in (r or "").split(",") if x.strip()]


def cerrar_app(nombre):
    """Cierra una app abierta (como Cmd+Q). Regresa la frase."""
    clave = _normal(nombre).replace(" ", "")
    abiertas = apps_abiertas()
    candidata = next((a for a in abiertas if _normal(a).replace(" ", "") == clave), None) or \
        next((a for a in abiertas if clave and clave in _normal(a).replace(" ", "")), None)
    if not candidata or candidata.lower() in ("finder", "python", "python3", "onix", "ónix"):
        return f"No vi {nombre} abierto"
    osa(f"tell application {_comillas(candidata)} to quit", timeout=15)
    return f"Cerré {candidata}"


def navegador_predeterminado():
    """Nombre de la app de tu navegador de siempre ("Google Chrome", "Safari"...)."""
    try:
        r = subprocess.run(["defaults", "read", "com.apple.LaunchServices/com.apple.launchservices.secure",
                            "LSHandlers"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'LSHandlerRoleAll = "([^"]+)";\s*LSHandlerURLScheme = https;', r)
        ident = m.group(1) if m else ""
    except Exception:
        ident = ""
    return {"com.google.chrome": "Google Chrome", "com.brave.browser": "Brave Browser", "org.mozilla.firefox":
            "Firefox", "com.microsoft.edgemac": "Microsoft Edge", "company.thebrowser.browser": "Arc",
            "com.operasoftware.opera": "Opera"}.get(ident.lower(), "Safari")


def abrir_web(url, app=None):
    """Una página en tu navegador (o en el que digas: "Google Chrome", "Safari"...)."""
    if app:
        subprocess.Popen(["open", "-a", app, url])
    else:
        subprocess.Popen(["open", url])


# ---------------------------------------------------------------- teclado (necesita permiso de Accesibilidad)
_CODIGOS = {"enter": 36, "tab": 48, "space": 49, "backspace": 51, "esc": 53, "delete": 117, "home": 115, "end": 119,
            "pageup": 116, "pagedown": 121, "left": 123, "right": 124, "down": 125, "up": 126,
            "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
            "f10": 109, "f11": 103, "f12": 111}
_MODS = {"ctrl": "control down", "shift": "shift down", "alt": "option down", "win": "command down",
         "cmd": "command down"}


def teclear(texto):
    """Escribe el texto donde está tu cursor."""
    for i, parte in enumerate((texto or "").split("\n")):
        if i:
            osa('tell application "System Events" to key code 36')
        if parte:
            osa(f'tell application "System Events" to keystroke {_comillas(parte)}', timeout=30)


def combinacion(nombres):
    """["ctrl", "c"], ["win", "tab"], ["enter"]... En la Mac «ctrl» de Windows es Cmd (copiar, pegar, guardar)."""
    mods, tecla_ = [], None
    for n in nombres:
        n = n.lower()
        if n == "ctrl":
            n = "cmd"                       # los atajos de Windows con Ctrl, en la Mac van con Cmd
        if n in _MODS:
            mods.append(_MODS[n])
        else:
            tecla_ = n
    if tecla_ is None:
        return False
    usando = f" using {{{', '.join(mods)}}}" if mods else ""
    if tecla_ in _CODIGOS:
        accion = f"key code {_CODIGOS[tecla_]}"
    else:
        accion = f"keystroke {_comillas(tecla_)}"
    return osa(f'tell application "System Events" to {accion}{usando}') is not None


def ventana_activa():
    """(título de la ventana, nombre de la app) de lo que tienes al frente."""
    r = osa('tell application "System Events"\n'
            'set p to first application process whose frontmost is true\n'
            'set n to name of p\n'
            'set t to ""\n'
            'try\n set t to name of front window of p\nend try\n'
            'return n & "|" & t\nend tell')
    if not r or "|" not in r:
        return "", ""
    app, titulo = r.split("|", 1)
    return titulo, app


# ---------------------------------------------------------------- música
def medios(accion):
    """pausa | siguiente | anterior en Spotify o Música (la que esté abierta). True si lo hizo."""
    orden = {"pausa": "playpause", "siguiente": "next track", "anterior": "previous track"}.get(accion)
    if not orden:
        return False
    for app in ("Spotify", "Music"):
        if osa(f"application {_comillas(app)} is running") == "true":
            return osa(f"tell application {_comillas(app)} to {orden}") is not None
    return False


def que_suena():
    """"Canción - Artista" de Spotify o Música si algo está sonando, o ""."""
    for app in ("Spotify", "Music"):
        if osa(f"application {_comillas(app)} is running") != "true":
            continue
        r = osa(f'tell application {_comillas(app)}\nif player state is playing then\n'
                'return (name of current track) & " - " & (artist of current track)\nend if\nend tell')
        if r:
            return r
    return ""


def sonando_ahora():
    """{"nombre", "artistas", "sonando", "portada"} de Spotify o Música en esta Mac (aunque esté en pausa), o None.
    Sirve sin conectar la cuenta de Spotify (lo lee de la app). La primera vez macOS pide permiso para controlarla."""
    for app in ("Spotify", "Music"):
        if osa(f"application {_comillas(app)} is running") != "true":
            continue
        portada = ' & "||" & (artwork url of current track)' if app == "Spotify" else ""
        r = osa(f'tell application {_comillas(app)}\nif player state is stopped then return ""\n'
                f'return (player state as string) & "||" & (name of current track) & "||" & (artist of current track)'
                f'{portada}\nend tell')
        if r:
            partes = r.split("||")
            if len(partes) >= 3 and partes[1]:
                url = partes[3].strip() if len(partes) > 3 else ""
                return {"nombre": partes[1], "artistas": partes[2], "sonando": partes[0].strip() == "playing",
                        "portada": url if url.startswith("https://") else None}
    return None


def ip_tailscale():
    """La IP 100.x de esta Mac en Tailscale (de la app de Tailscale o de sus interfaces), o None."""
    for exe in ("/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/opt/homebrew/bin/tailscale",
                "/usr/local/bin/tailscale"):
        if Path(exe).exists():
            try:
                r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=5)
                ip = (r.stdout or "").split()[0] if (r.stdout or "").strip() else ""
                if ip.startswith("100."):
                    return ip
            except Exception:
                pass
    try:
        r = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=5).stdout
        for m in re.finditer(r"inet (100\.(\d+)\.\d+\.\d+)", r):
            if 64 <= int(m.group(2)) <= 127:
                return m.group(1)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- sistema
def segundos_inactivo():
    """Cuánto llevas sin mover el mouse ni teclear."""
    try:
        r = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', r)
        return int(m.group(1)) / 1e9 if m else 0
    except Exception:
        return 0


def bloquear():
    """Bloquea la sesión (como Ctrl+Cmd+Q). Sin permiso de Accesibilidad, apaga la pantalla (se bloquea si
    pides contraseña al despertar)."""
    if osa('tell application "System Events" to keystroke "q" using {control down, command down}') is None:
        subprocess.run(["pmset", "displaysleepnow"], timeout=5)
    return "Mac bloqueada"


def suspender():
    _despues(1.0, lambda: subprocess.run(["pmset", "sleepnow"], timeout=10))
    return "Suspendiendo la Mac"


def apagar(reiniciar=False):
    """True si macOS aceptó. Si tienes algo sin guardar, macOS te lo pregunta."""
    return osa('tell application "System Events" to ' + ("restart" if reiniciar else "shut down")) is not None


def _despues(segundos, f):
    import threading
    t = threading.Timer(segundos, f)
    t.daemon = True
    t.start()


def captura(todas=False):
    """Imagen de PIL de tu pantalla (la principal, o todas). Necesita permiso de Grabación de pantalla."""
    import tempfile
    from PIL import Image
    ruta = Path(tempfile.gettempdir()) / f"onix-captura-{os.getpid()}.png"
    try:
        subprocess.run(["screencapture", "-x"] + ([] if todas else ["-m"]) + [str(ruta)], timeout=15, check=True)
        with Image.open(ruta) as im:
            return im.copy()
    finally:
        try:
            ruta.unlink()
        except OSError:
            pass


# NSActivityUserInitiatedAllowingIdleSystemSleep: como si el usuario estuviera usando Ónix (sin App Nap ni temporizadores
# juntados), pero la Mac sí se puede dormir sola
_SIN_APP_NAP = 0x00FFFFFF & ~(1 << 20)
_actividad = None


def sin_app_nap(motivo="La isla de Ónix siempre está a la vista y responde a tu voz"):
    """Que macOS no le aplique App Nap a Ónix. La isla nunca es la app del frente, y macOS le juntaba los
    temporizadores: la isla se trababa casi un segundo de vez en cuando con el hilo de Python sin hacer nada (59 veces
    del 18 al 29 nov 2026, a cualquier hora). Es lo mismo que energia_win hace en Windows. True si quedó."""
    global _actividad
    if sys.platform != "darwin":
        return False
    if _actividad is not None:
        return True
    try:
        from Foundation import NSProcessInfo
        _actividad = NSProcessInfo.processInfo().beginActivityWithOptions_reason_(_SIN_APP_NAP, motivo)
    except Exception as e:
        log.warning("Mac: no pude quitarle App Nap a Ónix: %s", e)
        return False
    return _actividad is not None


_despierta = None


def es_laptop():
    """True si esta Mac tiene batería (MacBook)."""
    try:
        r = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5)
        return "InternalBattery" in (r.stdout or "")
    except Exception:
        return False


def no_dormir(laptop=None):
    """Que la Mac no se duerma sola mientras Ónix está abierto: es la compu que suena las alarmas, atiende la app y el
    Pin. La pantalla sí se apaga. El 30 nov 2026 la Mac mini se durmió a las 7:54 y ni la alarma de las 8 ni la de las
    9 sonaron (el log se quedó callado de 7:54 en adelante). En una MacBook solo cuando está conectada a la luz
    (`caffeinate -s`), para no acabarse la batería; en una de escritorio siempre (`caffeinate -i`). El caffeinate se
    muere solo cuando se cierra Ónix (`-w`). True si quedó."""
    global _despierta
    if sys.platform != "darwin":
        return False
    if _despierta is not None and _despierta.poll() is None:
        return True
    laptop = es_laptop() if laptop is None else laptop
    try:
        _despierta = subprocess.Popen(["caffeinate", "-s" if laptop else "-i", "-w", str(os.getpid())],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log.warning("Mac: no pude evitar que se durmiera: %s", e)
        _despierta = None
        return False
    return True


def primera_ventana_tuya(ventanas, pid):
    """De la lista de CGWindowListCopyWindowInfo (de enfrente para atrás): la primera ventana normal de otra app que
    se ve. Sin Ónix (la isla, Ajustes), la barra de menús, el Dock ni ventanitas."""
    for w in ventanas or []:
        w = dict(w)
        if int(w.get("kCGWindowLayer", 0)) != 0 or int(w.get("kCGWindowOwnerPID", 0)) == pid:
            continue
        if float(w.get("kCGWindowAlpha", 1)) < 0.05:
            continue
        b = w.get("kCGWindowBounds") or {}
        x, y, an, al = (float(b.get(k, 0)) for k in ("X", "Y", "Width", "Height"))
        if an < 80 or al < 60:
            continue
        return {"pid": int(w.get("kCGWindowOwnerPID", 0)), "app": str(w.get("kCGWindowOwnerName") or ""),
                "caja": (x, y, an, al)}
    return None


def ventana_de_trabajo():
    """La ventana de otra app que tienes al frente: {"pid", "app", "caja": (x, y, ancho, alto)} en puntos, o None.
    No necesita permisos (solo el tamaño y el dueño; el título sí pediría Grabación de pantalla)."""
    try:
        import Quartz
        lista = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly
                                                  | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID)
    except Exception as e:
        log.debug("ventanas de la Mac: %s", e)
        return None
    return primera_ventana_tuya(lista, os.getpid())


def activar_app(pid):
    """Trae al frente la app de ese proceso. True si quedó al frente."""
    try:
        from AppKit import NSRunningApplication, NSWorkspace
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(int(pid))
        if app is None:
            return False
        app.activateWithOptions_(1 << 1)                 # NSApplicationActivateIgnoringOtherApps
        for _ in range(6):
            time.sleep(0.05)
            frente = NSWorkspace.sharedWorkspace().frontmostApplication()
            if frente is not None and int(frente.processIdentifier()) == int(pid):
                return True
        ident = app.bundleIdentifier()                   # macOS 14+ a veces ignora lo de arriba: open sí la trae
        if ident:
            subprocess.run(["open", "-b", str(ident)], timeout=5, capture_output=True)
            time.sleep(0.25)
            frente = NSWorkspace.sharedWorkspace().frontmostApplication()
            return frente is not None and int(frente.processIdentifier()) == int(pid)
    except Exception as e:
        log.debug("activar app %s: %s", pid, e)
    return False


def onix_al_frente():
    """True si la app al frente es Ónix (le diste clic a la isla o a Ajustes)."""
    try:
        from AppKit import NSWorkspace
        frente = NSWorkspace.sharedWorkspace().frontmostApplication()
        return frente is not None and int(frente.processIdentifier()) == os.getpid()
    except Exception:
        return False


def notificar(titulo, texto):
    osa(f"display notification {_comillas(texto)} with title {_comillas(titulo)}")


def terminal_en(carpeta, orden=None):
    """Una ventana de Terminal en esa carpeta (y si hay orden, la corre)."""
    script = "cd '" + str(carpeta).replace("'", "'\\''") + "'" + (f" && {orden}" if orden else "")
    osa(f'tell application "Terminal"\nactivate\ndo script {_comillas(script)}\nend tell')


def carpetas_usuario():
    return {"Escritorio": str(Path.home() / "Desktop"), "Documentos": str(Path.home() / "Documents"),
            "Descargas": str(Path.home() / "Downloads")}


# ---------------------------------------------------------------- voz
VOCES_ES = ("Paulina", "Juan", "Mónica", "Monica", "Jorge")


def decir(texto):
    """La voz de la Mac (sin internet). Regresa el proceso para poder cortarlo."""
    voces = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=5).stdout
    voz = next((v for v in VOCES_ES if re.search(rf"^{v}\s", voces, re.M)), None)
    return subprocess.Popen(["say"] + (["-v", voz] if voz else []) + [texto])


def reproducir(ruta):
    """Un MP3/WAV con el reproductor de la Mac. Regresa el proceso para poder cortarlo."""
    return subprocess.Popen(["afplay", str(ruta)])


# ---------------------------------------------------------------- una sola Ónix abierta
_candado = None


def tomar_candado():
    """True si este proceso es EL Ónix de esta Mac (no había otro abierto)."""
    global _candado
    import fcntl
    ruta = Path.home() / ".onix" / "onix.lock"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    f = open(ruta, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    f.write(str(os.getpid()))
    f.flush()
    _candado = f
    return True


def sin_icono_en_el_dock():
    """Ónix vive arriba de la pantalla, no en el Dock (como las apps de la barra de menús)."""
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except Exception as e:
        log.info("Ícono del Dock: %s", e)


def isla_en_todos_los_escritorios(win_id):
    """Que la isla salga en todos los escritorios (Spaces) y encima de las apps en pantalla completa."""
    try:
        import objc
        from AppKit import NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary
        from AppKit import NSStatusWindowLevel
        vista = objc.objc_object(c_void_p=win_id)
        ventana = vista.window()
        ventana.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces |
                                       NSWindowCollectionBehaviorFullScreenAuxiliary)
        ventana.setLevel_(NSStatusWindowLevel)       # el nivel de verdad lo pone Isla._arriba_mac (encima de todo)
        if hasattr(ventana, "setHidesOnDeactivate_"):          # una ventana «Tool» de Qt se escondía al cambiar de app
            ventana.setHidesOnDeactivate_(False)
        from AppKit import NSColor                            # transparente de verdad (sin fondo ni sombra de ventana)
        ventana.setOpaque_(False)
        ventana.setBackgroundColor_(NSColor.clearColor())
        ventana.setHasShadow_(False)
    except Exception as e:
        log.info("Isla en todos los escritorios: %s", e)


def quien_tapa_en_mac(Quartz, numero, pid, caja):
    """La ventana de otra app que se ve encima de la isla, tocando el pedazo donde se ve (su info), o None."""
    encima = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenAboveWindow
                                               | Quartz.kCGWindowListExcludeDesktopElements, numero) or []
    for w in encima:
        w = dict(w)
        if estorba_mac(w, pid, caja):
            return w
    return None


def estorba_mac(w, pid, caja):
    """Una ventana (lo que da CGWindowListCopyWindowInfo) tapa la isla si es de otra app, se ve y toca su pedazo."""
    if int(w.get("kCGWindowOwnerPID", 0)) == pid or float(w.get("kCGWindowAlpha", 1)) < 0.05:
        return False
    if w.get("kCGWindowOwnerName") in ("Window Server", "Dock") and int(w.get("kCGWindowLayer", 0)) > 1000:
        return False                        # el cursor y los indicadores del sistema
    b = w.get("kCGWindowBounds") or {}
    x, y, an, al = (float(b.get(k, 0)) for k in ("X", "Y", "Width", "Height"))
    if an < 2 or al < 2:
        return False
    cx, cy, can, cal = caja
    return x < cx + can and x + an > cx and y < cy + cal and y + al > cy
