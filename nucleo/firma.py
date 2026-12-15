"""Firmas Ed25519 de lo que se instala solo: la actualización de la PC (onix-actualizacion.zip) y el firmware del Pin.

Dos llaves distintas, a propósito:

- **Actualizaciones de la PC.** Cada Mac de Alex tiene su propia llave privada (~/.onix-firma/actualizaciones.key),
  que nunca sale de esa Mac ni sube al servidor. Las públicas van en nucleo/llave_actualizaciones.pub (una por línea),
  dentro del código: vale la firma de cualquiera de ellas. Si se pierde o se roban una Mac, se borra su línea y la
  siguiente actualización (firmada con la otra) la deja fuera. SUBIR_A_CLIENTES
  firma el zip y sube la firma junto (onix-actualizacion.zip.firma). Cada PC revisa la firma con la llave que YA
  tiene instalada antes de abrir el zip; si el servidor manda un zip que no firmó Alex, no se instala.
- **Firmware del Pin.** Lo compila la PC que tiene el Pin, así que la llave vive en esa PC (~/.onix/firma_pin.key, se
  crea sola) y su pública se escribe en el firmware al compilar (include/llave_firma.h). Si alguien se roba la llave
  del Pin, no puede firmar actualizaciones de PC para los clientes.

Lo firmado es una línea de texto con el propósito, la versión o el tamaño, y el SHA-256: «onix-actualizacion-pc\\n
4.19\\n<sha256>\\n». El propósito va adentro para que una firma de un tipo no sirva para el otro.
"""
import hashlib
import json
import os
from pathlib import Path

from nucleo import ed25519

LLAVE_PC_PUB = Path(__file__).resolve().parent / "llave_actualizaciones.pub"
LLAVE_PC_PRIV = Path.home() / ".onix-firma" / "actualizaciones.key"
LLAVE_PIN_PRIV = Path.home() / ".onix" / "firma_pin.key"


def sha256_de(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def mensaje_pc(version, sha):
    return f"onix-actualizacion-pc\n{version}\n{sha}\n".encode()


def mensaje_pin(n, sha):
    return f"onix-pin-firmware\n{int(n)}\n{sha}\n".encode()


def _leer_semilla(ruta):
    """La llave privada (32 bytes, guardada en hex). Se niega si otros usuarios pueden leer el archivo."""
    if os.name != "nt" and ruta.stat().st_mode & 0o077:
        raise PermissionError(f"{ruta} lo pueden leer otros usuarios; corre: chmod 600 {ruta}")
    semilla = bytes.fromhex(ruta.read_text().strip())
    if len(semilla) != 32:
        raise ValueError(f"{ruta} no es una llave válida")
    return semilla


def _crear_llave(ruta):
    """Una llave nueva. Nunca pisa una que ya existe (O_EXCL)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(ruta.parent, 0o700)
    except OSError:
        pass
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(os.urandom(32).hex() + "\n")


# ------------------------------------------------------------------ actualizaciones de la PC
def leer_publicas(texto):
    """Las públicas de un llave_actualizaciones.pub: una por línea en hex; lo que va después de # es comentario."""
    out = []
    for linea in (texto or "").splitlines():
        linea = linea.split("#", 1)[0].strip()
        try:
            b = bytes.fromhex(linea)
        except ValueError:
            continue
        if len(b) == 32 and b not in out:
            out.append(b)
    return out


def llave_pc_publicas():
    """Las públicas con las que esta copia de Ónix revisa actualizaciones (lista de bytes; vacía si no trae)."""
    try:
        return leer_publicas(LLAVE_PC_PUB.read_text())
    except OSError:
        return []


def llave_pc_publica():
    """La primera pública (bytes), o None si no trae."""
    p = llave_pc_publicas()
    return p[0] if p else None


def firmar_zip(zip_, version, llave=None):
    """(En la Mac) Escribe <zip>.firma y regresa su contenido."""
    zip_ = Path(zip_)
    semilla = _leer_semilla(Path(llave or LLAVE_PC_PRIV))
    sha = sha256_de(zip_)
    datos = {"que": "onix-actualizacion-pc", "version": version, "sha256": sha,
             "firma": ed25519.firmar(semilla, mensaje_pc(version, sha)).hex(),
             "llave": ed25519.publica(semilla).hex()}
    Path(str(zip_) + ".firma").write_text(json.dumps(datos, indent=1) + "\n")
    return datos


def revisar_zip(zip_, version, firma=None):
    """(True, "") si el zip está firmado por Alex y es de esa versión; si no, (False, por qué)."""
    pubs = llave_pc_publicas()
    if not pubs:
        return False, "Esta copia de Ónix no trae la llave para revisar actualizaciones"
    ruta = Path(firma or (str(zip_) + ".firma"))
    try:
        datos = json.loads(ruta.read_text())
    except (OSError, ValueError):
        return False, "La actualización no viene firmada"
    if datos.get("que") != "onix-actualizacion-pc":
        return False, "La firma no es de una actualización de la PC"
    if not version or datos.get("version") != version:
        return False, "La firma es de otra versión"
    sha = sha256_de(zip_)
    if datos.get("sha256") != sha:
        return False, "El zip no es el que se firmó"
    try:
        f = bytes.fromhex(datos.get("firma") or "")
    except ValueError:
        return False, "La firma está mal formada"
    if not any(ed25519.verificar(pub, mensaje_pc(version, sha), f) for pub in pubs):
        return False, "La firma no es válida"
    return True, ""


def zip_ok(zip_, version, firma=None):
    return revisar_zip(zip_, version, firma)[0]


# ------------------------------------------------------------------ firmware del Pin
def llave_pin():
    """La llave privada del Pin en esta compu (se crea la primera vez)."""
    if not LLAVE_PIN_PRIV.exists():
        _crear_llave(LLAVE_PIN_PRIV)
    return _leer_semilla(LLAVE_PIN_PRIV)


def encabezado_pin(semilla):
    """El include/llave_firma.h con la pública de esta compu."""
    pub = ed25519.publica(semilla)
    bytes_c = ", ".join(f"0x{b:02x}" for b in pub)
    return ("#pragma once\n// Lo escribe Ónix (nucleo/firma.py) al compilar: la llave pública de la PC que firma los firmwares.\n"
            "// No lo edites a mano y no lo subas a git: cada compu tiene la suya.\n"
            f"static const uint8_t LLAVE_FIRMA[32] = {{{bytes_c}}};\n")


def poner_encabezado_pin(carpeta_firmware):
    """Escribe include/llave_firma.h si no está o si es de otra llave. True si lo cambió."""
    ruta = Path(carpeta_firmware) / "include" / "llave_firma.h"
    nuevo = encabezado_pin(llave_pin())
    try:
        if ruta.read_text() == nuevo:
            return False
    except OSError:
        pass
    ruta.write_text(nuevo)
    return True


def firmar_firmware(crudo):
    """La firma (hex) de un firmware.bin con la llave del Pin de esta compu."""
    sha = hashlib.sha256(crudo).hexdigest()
    return ed25519.firmar(llave_pin(), mensaje_pin(len(crudo), sha)).hex()
