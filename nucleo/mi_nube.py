"""Dónde está tu nube de Ónix.

Se lee, en este orden, de la variable ONIX_NUBE_HOST, del archivo ~/.onix/nube_host (una línea con la IP o el nombre
de tu nube, p. ej. 100.64.0.10 si usas Tailscale) o se queda en la dirección de ejemplo. Para entrar por SSH:
ONIX_NUBE_SSH (completa, usuario@host) o ubuntu@<host>."""
import os
from pathlib import Path

EJEMPLO = "100.64.0.10"


def host() -> str:
    v = (os.environ.get("ONIX_NUBE_HOST") or "").strip()
    if v:
        return v
    try:
        v = (Path.home() / ".onix" / "nube_host").read_text(encoding="utf-8").strip()
    except OSError:
        v = ""
    return v or EJEMPLO


def ssh() -> str:
    return (os.environ.get("ONIX_NUBE_SSH") or "").strip() or f"ubuntu@{host()}"
