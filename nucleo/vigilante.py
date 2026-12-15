"""El vigilante de Ónix en tu PC y en tu Mac: si Ónix se traba (por ejemplo al despertar la PC) o se cierra solo, lo levanta.

Cómo sabe:
- Ónix deja un «latido» cada 10 s en ~/.onix/latido_pc.json desde su hilo principal (el de la isla), junto con la
  última vez que le pudo avisar a tu nube que la PC está prendida.
- Este vigilante (un proceso aparte, chiquito) lo revisa cada 15 s. Si el latido se queda parado 3 minutos, o el
  aviso a la nube se traba 5 minutos con Ónix vivo, cierra a Ónix y lo vuelve a abrir con REINICIAR.bat. Si Ónix
  desaparece y nadie lo reabre en minuto y medio, también lo abre.
- Al despertar la PC le da 2 minutos de gracia (es normal que todo tarde un poco en volver).
- Si cierras Ónix tú (clic derecho › Salir), el vigilante también se va.
- Antes de trabarse, Ónix deja en ~/.onix/congelado.txt dónde estaba atorado cada hilo (para arreglar la causa).

Lo arranca Ónix solo; no hay que hacer nada.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ONIX = Path.home() / ".onix"
LATIDO = ONIX / "latido_pc.json"
NO_VIGILAR = ONIX / "no_vigilar"          # lo deja Ónix cuando lo cierras tú
REVIVIDO = ONIX / "revivido.json"         # para que Ónix te avise al volver
BITACORA = ONIX / "vigilante.log"
CONGELADO = ONIX / "congelado.txt"
CARPETA = Path(__file__).resolve().parent.parent

TRABADO_S = 180              # latido parado
NUBE_TRABADA_S = 300         # el aviso a la nube atorado (con Ónix vivo)
MUERTO_ESPERA_S = 90         # Ónix no está: espera a que lo reabra Onix.exe o REINICIAR antes de abrirlo yo
GRACIA_DESPERTAR_S = 120
MAX_POR_HORA = 3

_fh = None


# ---------------------------------------------------------------- lo que hace Ónix (dentro de Ónix)
_escribiendo = [False]


def _escribir_aparte(texto):
    """El archivo del latido se escribe en otro hilo: antes se escribía en el de la isla y, cuando el disco tardaba
    (el respaldo o el antivirus revisando la carpeta), la isla se trababa hasta 13 s. Si la escritura de antes no ha
    acabado, esta se salta: el vigilante solo necesita la más reciente."""
    if _escribiendo[0]:
        return

    def hacer():
        try:
            tmp = LATIDO.with_name(LATIDO.name + ".tmp")
            tmp.write_text(texto, encoding="utf-8")
            os.replace(tmp, LATIDO)
        except OSError:
            pass
        finally:
            _escribiendo[0] = False
    _escribiendo[0] = True
    import threading
    threading.Thread(target=hacer, daemon=True, name="latido").start()


def latido(cerebro=None):
    """Desde el hilo principal de Ónix, cada 10 s."""
    global _fh
    try:
        ONIX.mkdir(parents=True, exist_ok=True)
        sub = None
        try:
            from nucleo import eventos as EV
            sub = EV._subidor
        except Exception:
            pass
        d = {"pid": os.getpid(), "t": time.time(),
             "nube_vuelta": getattr(sub, "ultima_vuelta", None), "nube_ok": getattr(sub, "ultimo_ok", None)}
        _escribir_aparte(json.dumps(d))
        import faulthandler                      # si se traba 170 s: deja dónde estaba cada hilo
        if _fh is None:                          # que no crezca sin fin: si ya pesa, empieza de nuevo
            grande = CONGELADO.exists() and CONGELADO.stat().st_size > 512 * 1024
            _fh = open(CONGELADO, "w" if grande else "a", encoding="utf-8")
        faulthandler.cancel_dump_traceback_later()
        faulthandler.dump_traceback_later(170, repeat=False, file=_fh, exit=False)
    except Exception:
        pass


def salida_a_proposito():
    """Cerraste Ónix tú: que el vigilante no lo vuelva a abrir."""
    try:
        NO_VIGILAR.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def lanzar():
    """Al abrir Ónix: quita la marca de «lo cerré yo» y arranca el vigilante si no está corriendo. En Windows y, desde
    la 5.68, en la Mac: el 25 de noviembre Ónix de la Mac se trabó de 8:16 a 11:14 pm y launchd no lo levantó (solo
    reabre si se cierra con error, no si se queda trabado)."""
    if sys.platform not in ("win32", "darwin") or os.environ.get("ONIX_NUBE"):
        return
    try:
        NO_VIGILAR.unlink()
    except OSError:
        pass
    if sys.platform == "darwin":
        try:                                               # su propia sesión: launchd no se lo lleva al reiniciar Ónix
            subprocess.Popen([sys.executable, "-m", "nucleo.vigilante"], cwd=str(CARPETA), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             close_fds=True)
        except OSError:
            pass
        return
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    if pyw.exists():
        py = pyw
    flags = 0x08000000 | 0x00000200 | 0x00000008          # sin ventana, grupo propio, separado de Ónix
    for extra in (0x01000000, 0):                          # CREATE_BREAKAWAY_FROM_JOB si se puede
        try:
            subprocess.Popen([str(py), "-m", "nucleo.vigilante"], cwd=str(CARPETA), creationflags=flags | extra,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             close_fds=True)
            return
        except OSError:
            continue


def aviso_al_volver():
    """Al arrancar Ónix: si el vigilante lo tuvo que revivir, el texto para avisarte (una vez)."""
    try:
        d = json.loads(REVIVIDO.read_text(encoding="utf-8"))
        REVIVIDO.unlink()
    except Exception:
        return None
    if time.time() - float(d.get("t") or 0) > 1800:
        return None
    return ("Me trabé y me reinicié solo" + (f" ({d.get('por')})" if d.get("por") else "") + ". Ya estoy de vuelta.")


# ---------------------------------------------------------------- el vigilante (proceso aparte)
def _anotar(texto):
    try:
        with open(BITACORA, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + texto + "\n")
    except OSError:
        pass


def _vivo(pid):
    if not pid:
        return False
    if sys.platform != "win32":
        try:
            os.kill(int(pid), 0)
            return True
        except ProcessLookupError:
            return False
        except (PermissionError, OSError, ValueError):
            return True
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, int(pid))           # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        codigo = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(codigo))
        return codigo.value == 259                            # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def _reiniciar(por):
    _anotar(f"Reinicio a Ónix: {por}")
    try:
        REVIVIDO.write_text(json.dumps({"t": time.time(), "por": por}), encoding="utf-8")
    except OSError:
        pass
    if sys.platform == "darwin":
        # el servicio de launchd de Ónix (lo deja el instalador de la Mac); sin él, el REINICIAR de la Mac
        r = subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{SERVICIO_MAC}"], capture_output=True)
        if r.returncode != 0:
            subprocess.Popen(["bash", str(CARPETA / "REINICIAR_MAC.command")], cwd=str(CARPETA), start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    subprocess.Popen(["cmd", "/c", str(CARPETA / "REINICIAR.bat")], cwd=str(CARPETA),
                     creationflags=0x08000000, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def _matar(pid):
    if sys.platform == "darwin":
        try:
            os.kill(int(pid), 9)
        except (OSError, ValueError):
            pass
        return
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=0x08000000)


def _soy_el_unico():
    """Un solo vigilante. Windows: un mutex con nombre. Mac: un candado de archivo (se suelta solo si se muere)."""
    if sys.platform == "win32":
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        _unico.append(k32.CreateMutexW(None, False, "Onix_vigilante_alex"))     # vive mientras vigilo
        return ctypes.get_last_error() != 183                                     # 183: ya hay uno
    import fcntl
    try:
        ONIX.mkdir(parents=True, exist_ok=True)
        f = open(ONIX / "vigilante.lock", "w")
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _unico.append(f)
        return True
    except OSError:
        return False


_unico = []
SERVICIO_MAC = "mx.gamz.onix"


def vigilar():
    if not _soy_el_unico():                                  # ya hay un vigilante
        return
    _anotar("Vigilante arrancado")
    reinicios = []
    gracia_hasta = time.time() + GRACIA_DESPERTAR_S
    muerto_desde = None
    antes = time.time()
    while True:
        time.sleep(15)
        ahora = time.time()
        if ahora - antes > 60:                               # la PC estuvo dormida
            gracia_hasta = ahora + GRACIA_DESPERTAR_S
            _anotar(f"La PC despertó (estuvo dormida {int(ahora - antes)} s)")
        antes = ahora
        if NO_VIGILAR.exists():
            _anotar("Cerraste Ónix: me voy")
            return
        if ahora < gracia_hasta:
            continue
        try:
            d = json.loads(LATIDO.read_text(encoding="utf-8"))
        except Exception:
            d = {}
        pid, t = d.get("pid"), float(d.get("t") or 0)
        reinicios = [x for x in reinicios if ahora - x < 3600]
        if len(reinicios) >= MAX_POR_HORA:
            continue                                         # algo está mal de fondo: no lo reinicio en bucle
        if not _vivo(pid):
            muerto_desde = muerto_desde or ahora
            if ahora - muerto_desde >= MUERTO_ESPERA_S:
                _reiniciar("se había cerrado")
                reinicios.append(ahora)
                muerto_desde = None
                gracia_hasta = ahora + GRACIA_DESPERTAR_S
            continue
        muerto_desde = None
        por = None
        if ahora - t > TRABADO_S:
            por = f"no respondía desde hace {int((ahora - t) // 60)} min"
        else:
            vuelta = d.get("nube_vuelta")
            if vuelta and ahora - float(vuelta) > NUBE_TRABADA_S:
                por = "se le trabó el aviso a tu nube"
        if por:
            try:                                             # que quede dónde se atoró
                if CONGELADO.exists():
                    _anotar("Dónde estaba atorado:\n" + CONGELADO.read_text(encoding="utf-8", errors="replace")[-6000:])
            except OSError:
                pass
            _matar(pid)
            time.sleep(2)
            _reiniciar(por)
            reinicios.append(ahora)
            gracia_hasta = ahora + GRACIA_DESPERTAR_S


if __name__ == "__main__":
    if sys.platform in ("win32", "darwin"):
        vigilar()
