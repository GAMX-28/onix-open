"""La isla encima de todo en Windows, por encima incluso de lo que otras apps ponen «siempre visible».

Windows solo deja eso a programas con uiAccess: firmados con un certificado de confianza y guardados en Program Files.
INSTALAR_ENCIMA.bat (pide permiso de administrador una sola vez) copia lanzador/OnixArriba.exe a
C:\\Program Files\\Onix\\Onix.exe, lo firma con una llave que se crea ahí mismo y se borra al terminar, y apunta su
raiz.txt a esta carpeta. El código de Ónix se queda aquí, así que las actualizaciones no tocan Program Files ni vuelven
a pedir permiso. Solo hay que correr INSTALAR_ENCIMA.bat otra vez si cambia el lanzador (lanzador_desactualizado).

Un exe con uiAccess no se puede abrir con CreateProcess (Windows responde error 740): se abre con ShellExecute (abrir).
"""
import ctypes
import hashlib
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from nucleo import rutas


def carpeta():
    return Path(os.environ.get("ProgramFiles") or r"C:\Program Files") / "Onix"


def exe():
    return carpeta() / "Onix.exe"


def _misma(a, b):
    return os.path.normcase(os.path.abspath(str(a))).rstrip("\\/") == \
        os.path.normcase(os.path.abspath(str(b))).rstrip("\\/")


def instalado():
    """Ya corriste INSTALAR_ENCIMA.bat para esta carpeta de Ónix."""
    if sys.platform != "win32" or rutas.CONGELADO:
        return False
    try:
        raiz = (carpeta() / "raiz.txt").read_text(encoding="utf-8-sig").strip()
    except OSError:
        return False
    return bool(raiz) and exe().exists() and _misma(raiz, rutas.RECURSOS)


def activo():
    """Este proceso tiene uiAccess (abrió con el Onix.exe de Program Files)."""
    if sys.platform != "win32":
        return False
    try:
        adv = ctypes.WinDLL("advapi32")
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        adv.OpenProcessToken.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        adv.GetTokenInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32,
                                            ctypes.POINTER(ctypes.c_uint32)]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        token = ctypes.c_void_p()
        if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):   # TOKEN_QUERY
            return False
        try:
            valor, largo = ctypes.c_uint32(0), ctypes.c_uint32(0)
            ok = adv.GetTokenInformation(token, 26, ctypes.byref(valor), 4, ctypes.byref(largo))   # TokenUIAccess
            return bool(ok and valor.value)
        finally:
            k32.CloseHandle(token)
    except Exception:
        return False


def lanzador_desactualizado():
    """El OnixArriba.exe de esta carpeta ya no es el que está en Program Files (hay que reinstalar para tenerlo)."""
    if not instalado():
        return False
    try:
        puesto = (carpeta() / "lanzador.sha256").read_text(encoding="utf-8-sig").strip().lower()
        nuevo = hashlib.sha256((rutas.RECURSOS / "lanzador" / "OnixArriba.exe").read_bytes()).hexdigest()
    except OSError:
        return False
    return bool(puesto) and puesto != nuevo


def estado():
    """Una línea para la bitácora."""
    if sys.platform != "win32":
        return "no aplica"
    if activo():
        return "sí" + (" (hay un lanzador nuevo: corre INSTALAR_ENCIMA.bat)" if lanzador_desactualizado() else "")
    if instalado():
        return "instalado, pero este Ónix no abrió desde Program Files"
    return "no"


def abrir(programa, *args, cwd=None):
    """Abre un programa con ShellExecute (lo único que acepta un exe con uiAccess); en otro sistema, con Popen."""
    if sys.platform == "win32":
        try:
            os.startfile(str(programa), "open", subprocess.list2cmdline([str(a) for a in args]),
                         str(cwd) if cwd else None)
            return
        except (TypeError, AttributeError):
            pass
    subprocess.Popen([str(programa), *[str(a) for a in args]], cwd=str(cwd) if cwd else None)


def etiqueta_normal(manija):
    """Un proceso con uiAccess crea sus objetos un escalón arriba del tuyo, y entonces un Ónix normal (o el
    lanzador) ya no podía abrir el candado ni el evento del menú. Esto los deja al nivel normal."""
    if sys.platform != "win32" or not manija:
        return
    try:
        adv = ctypes.WinDLL("advapi32")
        k32 = ctypes.WinDLL("kernel32")
        sd = ctypes.c_void_p()
        adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
        if not adv.ConvertStringSecurityDescriptorToSecurityDescriptorW("S:(ML;;NW;;;ME)", 1, ctypes.byref(sd), None):
            return
        try:
            hay, por_omision, sacl = ctypes.c_int(0), ctypes.c_int(0), ctypes.c_void_p()
            adv.GetSecurityDescriptorSacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                                                      ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int)]
            if adv.GetSecurityDescriptorSacl(sd, ctypes.byref(hay), ctypes.byref(sacl), ctypes.byref(por_omision)) \
                    and hay.value and sacl.value:
                adv.SetSecurityInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p,
                                                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
                adv.SetSecurityInfo(ctypes.c_void_p(manija), 6, 0x10, None, None, None, sacl)   # objeto del kernel
        finally:
            k32.LocalFree.argtypes = [ctypes.c_void_p]
            k32.LocalFree(sd)
    except Exception:
        pass


# ------------------------------------------------------------------ el botón de Ajustes
cambiando = {"activo": False, "texto": "", "ok": None}


def _orden_powershell(quitar, salida):
    """La línea que abre el instalador como administrador (la ventana de permiso de siempre) y espera a que acabe."""
    ps1 = rutas.RECURSOS / "herramientas" / "encima_de_todo.ps1"
    args = f'-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{ps1}" '
    args += "-Quitar" if quitar else f'-Raiz "{rutas.RECURSOS}"'
    args += f' -Salida "{salida}"'
    return ("try { $p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden -ArgumentList '"
            + args.replace("'", "''") + "'; exit $p.ExitCode } catch { exit 2 }")


ESPERA = 180          # antes 15 min: con el antivirus frenando el paso de firmar, el botón se quedaba «Esperando permiso»


def _leer(salida):
    try:
        return salida.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def sin_respuesta(texto, quitar=False):
    """Qué decir cuando el permiso se aceptó pero el paso no terminó. texto: lo último que anotó el script («EN:...»)."""
    if quitar:
        return "No terminó de quitarse. Reinicia Ónix y vuelve a intentar."
    paso = texto[3:].strip() if texto.startswith("EN:") else ""
    donde = f" Se quedó en «{paso}»." if paso else ""
    return ("No terminó." + donde + " Casi siempre es el antivirus frenando el paso de firmar a Ónix: en tu antivirus "
            "permite Onix y PowerShell (o pausa la protección un momento) y vuelve a darle a Activar.")


def cambiar(quitar=False):
    """Instala (o quita) lo de encima de todo. Bloquea hasta que contestas la ventana de permiso.
    Devuelve (ok, texto)."""
    if sys.platform != "win32":
        return False, "Esto solo es para Windows."
    salida = Path(tempfile.gettempdir()) / f"onix-encima-{os.getpid()}.txt"
    try:
        salida.unlink()
    except OSError:
        pass
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                            _orden_powershell(quitar, salida)],
                           creationflags=0x08000000, capture_output=True, timeout=ESPERA)
        codigo = r.returncode
    except subprocess.TimeoutExpired:
        return False, sin_respuesta(_leer(salida), quitar)
    except OSError as e:
        return False, f"No pude abrir PowerShell: {e}"
    texto = _leer(salida)
    try:
        salida.unlink()
    except OSError:
        pass
    if texto.startswith("EN:"):               # se quedó a medias (el antivirus lo cortó): no es un resultado
        return False, sin_respuesta(texto, quitar)
    if codigo == 2:
        return False, "No se dio el permiso. No cambió nada."
    if codigo != 0:
        return False, texto or "No se pudo. Ónix sigue como estaba."
    return True, texto or "Listo."


def cambiar_aparte(quitar=False, al_terminar=None):
    """cambiar() en otro hilo; cambiando dice en qué va (para pintar el botón)."""
    if cambiando["activo"]:
        return
    cambiando.update(activo=True, ok=None, texto="Acepta la ventana de permiso de Windows")

    def trabajo():
        ok, texto = cambiar(quitar)
        cambiando.update(activo=False, ok=ok, texto=texto)
        if ok and al_terminar:
            al_terminar()
    threading.Thread(target=trabajo, daemon=True).start()
