"""Empareja a mano tus grabaciones entre la PC y la nube (Ónix ya lo hace solo cada 20 min y al terminar cada una)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if __name__ == "__main__":
    if os.name != "nt":
        print("Esto se corre en tu PC.")
        sys.exit(1)
    from nucleo import nube_grabaciones as NG
    sys.exit(0 if NG.sincronizar() is not None else 1)
