"""El Tor de esta compu, para hablarle a tu nube por su dirección .onion (docs/TOR.md, 5.99).

Solo se prende si la dirección de tu nube (nube_conexion.json) es un .onion. Arranca el `tor` que ya tengas instalado
(Mac: `brew install tor`; PC: el Tor Expert Bundle) con su propia carpeta (~/.onix-tor): SOCKS en 127.0.0.1:9057, sin
abrir ningún puerto hacia fuera y sin publicar nada (esta compu es solo cliente de Tor: un servicio .onion por persona
delataría cuándo está en línea). La llave para entrar a tu nube vive en ~/.onix-tor/llaves (la pone
nube/PRENDER_TOR.command) y nunca sale de esta compu. Tor se apaga solo cuando se cierra Ónix (__OwningControllerProcess).

Si no hay `tor` instalado, o no arranca, lo dice en el log y la nube no recibe nada por la ruta normal (nube_segura
cierra): para regresar a la ruta normal, `bash TOR_MAC.command apagar`.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")

CARPETA = Path(os.environ.get("ONIX_TOR_DIR") or (Path.home() / ".onix-tor"))
PUERTO = 9057
# donde suele quedar `tor`: el PATH de un LaunchAgent de la Mac no trae Homebrew
LUGARES = ("/opt/homebrew/bin/tor", "/usr/local/bin/tor", "/usr/bin/tor",
           str(Path.home() / "tor" / "tor" / "tor.exe"), r"C:\Tor\tor\tor.exe")
_proceso = None
_prendido_t = 0.0                                 # cuándo se lanzó (time.monotonic): al principio su puerto tarda en abrir


def nube_por_tor(datos=None):
    """¿La dirección de tu nube es un .onion? (lee nube_conexion.json de esta compu)."""
    from urllib.parse import urlparse

    from nucleo import nube_segura as NS
    if datos is None:
        try:
            from nucleo import rutas
            datos = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            return False
    return NS.es_onion(urlparse(str((datos or {}).get("url") or "")).hostname)


def buscar_tor():
    """La ruta del `tor` de esta compu, o None."""
    return shutil.which("tor") or next((x for x in LUGARES if Path(x).is_file()), None)


def torrc(carpeta=None, puerto=PUERTO, dueno=None):
    """La configuración: solo cliente, SOCKS por dentro con errores claros, llaves de tu nube y se apaga con Ónix."""
    carpeta = Path(carpeta or CARPETA)
    lineas = [
        f"SocksPort 127.0.0.1:{int(puerto)} OnionTrafficOnly ExtendedErrors",
        "SocksPolicy accept 127.0.0.1",
        "SocksPolicy reject *",
        f"DataDirectory {carpeta / 'datos'}",
        f"ClientOnionAuthDir {carpeta / 'llaves'}",
        f"Log notice file {carpeta / 'tor.log'}",
        "AvoidDiskWrites 1",
        "ClientOnly 1",
    ]
    if dueno:
        lineas.append(f"__OwningControllerProcess {int(dueno)}")
    return "\n".join(lineas) + "\n"


def _preparar(carpeta):
    for sub in ("", "datos", "llaves"):
        d = carpeta / sub
        d.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass


def arrancar(forzar=False):
    """Prende el Tor de esta compu si la nube va por .onion. Regresa True si quedó corriendo (o ya había uno)."""
    global _proceso, _prendido_t
    if os.environ.get("ONIX_NUBE"):
        return False                              # la nube no habla con su propio .onion
    if not forzar and not nube_por_tor():
        return False
    if _proceso and _proceso.poll() is None:
        return True
    tor = buscar_tor()
    if not tor:
        log.warning("Tor: tu nube va por .onion pero esta compu no tiene Tor (%s). Para regresar a la ruta normal: "
                    "bash TOR_MAC.command apagar", "Mac: brew install tor" if sys.platform == "darwin"
                    else "instala el Tor Expert Bundle")
        return False
    _preparar(CARPETA)
    conf = CARPETA / "torrc"
    conf.write_text(torrc(CARPETA, PUERTO, os.getpid()), encoding="utf-8")
    try:
        os.chmod(conf, 0o600)
    except OSError:
        pass
    try:
        _proceso = subprocess.Popen([tor, "-f", str(conf)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    stdin=subprocess.DEVNULL)
    except OSError as e:
        log.warning("Tor: no pude arrancarlo (%s)", e)
        return False
    _prendido_t = time.monotonic()
    log.info("Tor: prendido en 127.0.0.1:%s para hablarle a tu nube por su .onion (bitácora: %s)", PUERTO,
             CARPETA / "tor.log")
    _vigilar()
    return True


def recien_prendido(hace=20.0):
    """¿El Tor de esta compu se lanzó hace menos de «hace» segundos y sigue vivo? Su puerto tarda un momento en abrir:
    quien le pregunta en ese rato espera tantito (nube_segura.por_tor) en vez de dar la nube por caída."""
    return bool(_proceso and _proceso.poll() is None and _prendido_t and time.monotonic() - _prendido_t < hace)


_vigia = {"hilo": None}


def _vigilar(cada=15, dormir=time.sleep):
    """Si el Tor de esta compu se cae (o no pudo arrancar porque el de antes de un reinicio todavía tenía el puerto),
    se vuelve a prender mientras la nube siga siendo .onion (revisión 5.99, M5)."""
    if _vigia["hilo"] and _vigia["hilo"].is_alive():
        return

    def vuelta():
        while True:
            dormir(cada)
            try:
                if _proceso is not None and _proceso.poll() is not None and nube_por_tor():
                    log.info("Tor: se cayó; lo vuelvo a prender")
                    arrancar()
            except Exception as e:
                log.warning("Tor (vigía): %s", e)
    _vigia["hilo"] = threading.Thread(target=vuelta, daemon=True, name="tor-vigia")
    _vigia["hilo"].start()


# ------------------------------------------------------------------ prender y apagar (TOR_MAC.command)
LLAVE = "onix.auth_private"        # la llave de esta compu para tu nube (la escribe nube/PRENDER_TOR.command)


def _escribir(ruta, datos):
    """Escribe nube_conexion.json de un jalón y solo para tu usuario desde el primer byte (trae el token)."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(datos))
    os.replace(tmp, ruta)


def _url_en_config(config=None):
    """La nube.url de config.json, si la trae: le gana a nube_conexion.json en eventos, celular, Pin y MCP."""
    try:
        if config is None:
            from nucleo import rutas
            config = rutas.CONFIG
        return str(((json.loads(Path(config).read_text(encoding="utf-8-sig")).get("nube") or {}).get("url")) or "")
    except (OSError, ValueError, AttributeError):
        return ""


def cambiar(modo, ruta=None, llaves=None, tor=None, config=None):
    """(ok, mensaje). «prender»: la dirección de tu nube pasa a su .onion (la normal se guarda en url_normal);
    «apagar»: regresa a la normal; «estado»: dice cómo está. Solo toca url y url_normal de nube_conexion.json."""
    from urllib.parse import urlparse

    from nucleo import nube_segura as NS
    if ruta is None:
        from nucleo import rutas
        ruta = rutas.DATOS / "nube_conexion.json"
    ruta, llaves = Path(ruta), Path(llaves or (CARPETA / "llaves"))
    tor = buscar_tor if tor is None else tor
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False, "Esta compu no está vinculada con tu nube (falta nube_conexion.json)"
    actual, onion = str(datos.get("url") or ""), str(datos.get("url_tor") or "")
    va_por_tor = NS.es_onion(urlparse(actual).hostname)
    if modo == "estado":
        return True, ("Va por Tor" if va_por_tor else "Va por la ruta normal") + \
            ("" if NS.es_onion(urlparse(onion).hostname) else " (tu nube todavía no tiene .onion)") + \
            ("" if (llaves / LLAVE).exists() else " (sin llave de Tor en esta compu)") + \
            ("" if tor() else " (sin Tor instalado)")
    if modo == "prender":
        if va_por_tor:
            return True, "Ya iba por Tor"
        if not NS.es_onion(urlparse(onion).hostname) or not (llaves / LLAVE).exists():
            return False, "Primero: bash nube/PRENDER_TOR.command (le da a tu nube su .onion y a esta compu su llave)"
        if not tor():
            return False, "Esta compu no tiene Tor: en la Mac, brew install tor"
        if _url_en_config(config):
            return False, ("Tu config.json trae otra dirección de tu nube (nube.url) y esa le gana al .onion: así no "
                           "iría por Tor aunque dijera que sí. Quita nube.url de config.json y vuelve a intentar")
        datos["url_normal"], datos["url"] = actual, onion
        _escribir(ruta, datos)
        return True, "Listo: esta compu le habla a tu nube por Tor"
    if modo == "apagar":
        if not va_por_tor:
            return True, "Ya iba por la ruta normal"
        normal = str(datos.get("url_normal") or "")
        if not normal or NS.es_onion(urlparse(normal).hostname):
            return False, "No sé cuál es tu dirección normal: vuelve a vincular esta compu (RECONECTAR_MAC.command)"
        datos["url"] = normal
        _escribir(ruta, datos)
        return True, "Listo: esta compu le habla a tu nube por la ruta normal"
    return False, "Uso: prender, apagar o estado"


def cli(args):
    ok, mensaje = cambiar((args or ["estado"])[0])
    print(mensaje)
    return 0 if ok else 1
