#!/usr/bin/env python3
"""(Mac) La llave que firma las actualizaciones de la PC.

    python3 nube/firmar.py llave        crea ~/.onix-firma/actualizaciones.key (una sola vez) y agrega su pública
                                        a nucleo/llave_actualizaciones.pub (esa sí va a git; una línea por Mac)
    python3 nube/firmar.py zip X.zip    escribe X.zip.firma (lo corre SUBIR_A_CLIENTES.command)
    python3 nube/firmar.py revisar X.zip  revisa X.zip contra X.zip.firma y la pública del repo

Cada Mac tiene su propia llave privada y nunca sale de ella: no se sube al servidor ni a git, ni se copia de una Mac
a otra. Una Mac nueva crea la suya con «llave»; las compus ya instaladas la aceptan después de UNA actualización
firmada por una Mac que ya conocían (la que trae la línea nueva). Si se pierde una Mac, borra su línea.
"""
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from nucleo import ed25519, firma as F  # noqa: E402


def _version(zip_):
    import re
    with zipfile.ZipFile(zip_) as z:
        n = next((n for n in z.namelist() if n.endswith("onix/app.py")), None)
        texto = z.read(n).decode("utf-8", "replace") if n else ""
        pub_zip = next((n for n in z.namelist() if n.endswith("onix/nucleo/llave_actualizaciones.pub")), None)
        pub_zip = F.leer_publicas(z.read(pub_zip).decode()) if pub_zip else []
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', texto, re.M)
    return (m.group(1) if m else None), pub_zip


def llave():
    if F.LLAVE_PC_PRIV.exists():
        print(f"Ya tienes llave en {F.LLAVE_PC_PRIV} (no la piso).")
    else:
        F._crear_llave(F.LLAVE_PC_PRIV)
        print(f"Llave nueva en {F.LLAVE_PC_PRIV}. Respáldala: sin ella no puedes firmar actualizaciones.")
    pub = ed25519.publica(F._leer_semilla(F.LLAVE_PC_PRIV))
    if pub in F.llave_pc_publicas():
        print(f"Su pública ya está en nucleo/{F.LLAVE_PC_PUB.name}: {pub.hex()[:16]}")
        return
    import platform
    previo = F.LLAVE_PC_PUB.read_text() if F.LLAVE_PC_PUB.exists() else ""
    if previo and not previo.endswith("\n"):
        previo += "\n"
    nombre = (platform.node() or "otra Mac").split(".")[0].replace("#", "")
    F.LLAVE_PC_PUB.write_text(previo + f"{pub.hex()}  # {nombre}\n")
    print(f"Agregué su pública a nucleo/{F.LLAVE_PC_PUB.name}: {pub.hex()[:16]}")


def firmar(zip_):
    v, pub_zip = _version(zip_)
    if not v:
        sys.exit("El zip no trae onix/app.py con VERSION")
    if not F.LLAVE_PC_PRIV.exists():
        sys.exit("No hay llave. Corre primero: python3 nube/firmar.py llave")
    mia = ed25519.publica(F._leer_semilla(F.LLAVE_PC_PRIV))
    if mia not in pub_zip:
        sys.exit("La llave de esta Mac no está en nucleo/llave_actualizaciones.pub del zip. "
                 "Corre python3 nube/firmar.py llave, sube ese cambio a git y vuelve a empaquetar.")
    d = F.firmar_zip(zip_, v)
    print(f"Firmada la {v} (sha256 {d['sha256'][:12]}…)")


def revisar(zip_):
    v, _ = _version(zip_)
    ok, por_que = F.revisar_zip(zip_, v)
    print(f"{v}: " + ("firma válida" if ok else f"NO: {por_que}"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "llave":
        llave()
    elif len(sys.argv) == 3 and sys.argv[1] in ("zip", "revisar"):
        (firmar if sys.argv[1] == "zip" else revisar)(sys.argv[2])
    else:
        sys.exit(__doc__)
