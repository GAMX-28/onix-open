"""El Llavero de la Mac (donde macOS guarda tus contraseñas), para lo que en Windows va al Administrador de credenciales.

Se usa la herramienta `security` que trae macOS. La contraseña nunca va en la línea de comandos (ahí la podría ver
otro programa con `ps`): se le pasa por la entrada estándar, en hexadecimal. Si el Llavero falla por lo que sea,
quien llama sigue guardando como antes (un archivo que solo tu usuario puede leer), así nada se pierde.
"""
import logging
import re
import subprocess
import sys

log = logging.getLogger("onix")
ES_MAC = sys.platform == "darwin"


def _correr(args, entrada=None):
    return subprocess.run(["/usr/bin/security", *args], input=entrada, capture_output=True, text=True, timeout=10)


def leer(servicio):
    """(cuenta, contraseña) o (None, None)."""
    if not ES_MAC:
        return None, None
    try:
        r = _correr(["find-generic-password", "-s", servicio, "-w"])
        if r.returncode != 0:
            return None, None
        secreto = r.stdout.rstrip("\n")
        cuenta = None
        a = _correr(["find-generic-password", "-s", servicio])
        m = re.search(r'"acct"<blob>="(.*)"', a.stdout or "")
        if m:
            cuenta = m.group(1)
        return cuenta, (secreto or None)
    except Exception as e:
        log.info("Llavero: no pude leer %s (%s)", servicio, e)
        return None, None


def leer_secreto(servicio):
    """Solo la contraseña, o None: una sola llamada a `security` (leer() hace dos para sacar también la cuenta)."""
    if not ES_MAC:
        return None
    try:
        r = _correr(["find-generic-password", "-s", servicio, "-w"])
        return (r.stdout.rstrip("\n") or None) if r.returncode == 0 else None
    except Exception as e:
        log.info("Llavero: no pude leer %s (%s)", servicio, e)
        return None


def guardar(servicio, cuenta, secreto):
    """True si quedó en el Llavero (y se comprobó leyéndolo)."""
    if not ES_MAC or not secreto:
        return False
    cuenta = re.sub(r'["\\\s]', "", cuenta or "") or "onix"
    try:
        hexa = secreto.encode("utf-8").hex()
        _correr(["-i"], entrada=f'add-generic-password -U -s "{servicio}" -a "{cuenta}" -l "Onix" -X {hexa}\n')
        _, leido = leer(servicio)
        if leido == secreto:
            return True
        log.info("Llavero: %s no quedó guardada", servicio)
    except Exception as e:
        log.info("Llavero: no pude guardar %s (%s)", servicio, e)
    return False


def borrar(servicio):
    if not ES_MAC:
        return
    try:
        _correr(["delete-generic-password", "-s", servicio])
    except Exception:
        pass


def donde():
    """Cómo decirle al usuario dónde quedó guardado, según la compu."""
    if sys.platform == "win32":
        return "en el Administrador de credenciales de Windows"
    if ES_MAC:
        return "en el Llavero de tu Mac"
    return "en tu nube, en un archivo que solo tu usuario puede leer"
