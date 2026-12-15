"""El segundo paso para entrar a tu nube desde internet: el código de 6 dígitos de tu app autenticadora (Google
Authenticator, 1Password, Authy...). TOTP normal (RFC 6238: SHA-1, 30 s, 6 dígitos), sin dependencias.

Por Tailscale o por tu red no se pide; por el túnel de Cloudflare sí, junto con tu contraseña.

    python3 nube/totp.py activar      crea tu secreto, lo guarda en nube.json y te enseña cómo agregarlo a tu app
    python3 nube/totp.py quitar       lo borra (desde internet ya no se puede entrar hasta que lo actives otra vez)

Después de activarlo o quitarlo, reinicia el servidor de tu nube para que lo tome.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

PASO = 30
DIGITOS = 6
CONFIG = Path(__file__).resolve().parent / "nube.json"
_usados = {}          # secreto -> el último paso de 30 s que ya entró (un código no sirve dos veces)


def secreto_nuevo():
    """20 bytes al azar en base32 (lo que piden las apps autenticadoras)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _llave(secreto):
    s = "".join(str(secreto or "").split()).upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def codigo(secreto, cuando=None):
    """El código de 6 dígitos de ese momento."""
    paso = int((time.time() if cuando is None else cuando) // PASO)
    h = hmac.new(_llave(secreto), struct.pack(">Q", paso), hashlib.sha1).digest()
    o = h[-1] & 0x0F
    n = (struct.unpack(">I", h[o:o + 4])[0] & 0x7FFFFFFF) % (10 ** DIGITOS)
    return str(n).zfill(DIGITOS)


def revisar(secreto, dicho, cuando=None, holgura=1):
    """¿Es bueno el código? Acepta el de antes y el de después (el reloj del cel puede ir 30 s chueco) y no deja
    usar dos veces el mismo."""
    dicho = "".join(ch for ch in str(dicho or "") if ch.isdigit())
    if not secreto or len(dicho) != DIGITOS:
        return False
    ahora = time.time() if cuando is None else cuando
    base = int(ahora // PASO)
    try:
        for d in range(-holgura, holgura + 1):
            paso = base + d
            if hmac.compare_digest(codigo(secreto, paso * PASO), dicho):
                if _usados.get(secreto, -1) >= paso:
                    return False
                _usados[secreto] = paso
                return True
    except (ValueError, TypeError):
        return False
    return False


def uri(secreto, cuenta="Ónix", emisor="Ónix"):
    """El otpauth:// que se pega en la app o se vuelve QR."""
    return (f"otpauth://totp/{quote(emisor)}:{quote(cuenta)}?secret={secreto}&issuer={quote(emisor)}"
            f"&algorithm=SHA1&digits={DIGITOS}&period={PASO}")


def _leer(ruta):
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}


def _guardar(ruta, cfg):
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(ruta)


def activar(ruta=CONFIG):
    cfg = _leer(ruta)
    s = secreto_nuevo()
    cfg["totp_secreto"] = s
    _guardar(ruta, cfg)
    u = uri(s)
    print("Listo. Agrégalo a tu app autenticadora (Google Authenticator, 1Password, Authy...).\n")
    if shutil.which("qrencode"):
        subprocess.run(["qrencode", "-t", "ansiutf8", u])
        print()
    else:
        print("(Para ver un QR aquí mismo: sudo apt install -y qrencode y vuelve a correr esto.)\n")
    print("O agrégalo a mano con esta clave:", " ".join(s[i:i + 4] for i in range(0, len(s), 4)))
    print("\nNo se la pases a nadie. Reinicia el servidor de tu nube para que la tome.")


def quitar(ruta=CONFIG):
    cfg = _leer(ruta)
    cfg.pop("totp_secreto", None)
    _guardar(ruta, cfg)
    print("Quitado. Desde internet ya no se puede entrar hasta que lo actives otra vez.")


if __name__ == "__main__":
    que = sys.argv[1] if len(sys.argv) > 1 else ""
    if que == "activar":
        activar()
    elif que == "quitar":
        quitar()
    else:
        print(__doc__)
