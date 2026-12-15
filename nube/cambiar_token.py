"""Cambia el token del Pin por uno largo y nuevo, en Ónix (config.json) y en el firmware (config_local.h) a la vez.

No imprime el token viejo. El nuevo solo sale en esta ventana para que lo copies al Atajo del iPhone.
Si no encuentra el token viejo en los dos archivos, no cambia nada (así nunca quedan disparejos).
"""
import json
import secrets
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "config.json"
FIRMWARE = REPO / "pin" / "firmware" / "include" / "config_local.h"
LETRAS = "abcdefghjkmnpqrstuvwxyz23456789"     # sin 0/o, 1/l/i: fácil de escribir en el cel


def nuevo_token():
    grupos = ["".join(secrets.choice(LETRAS) for _ in range(5)) for _ in range(5)]
    return "onix-" + "-".join(grupos)            # 25 caracteres al azar, unos 124 bits


def main():
    for p in (CONFIG, FIRMWARE):
        if not p.exists():
            print(f"No encontré {p}. No cambié nada.")
            return 1
    cfg = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    viejo = (cfg.get("pin") or {}).get("token") or ""
    fw = FIRMWARE.read_text(encoding="utf-8-sig")
    if not viejo or f'"{viejo}"' not in fw:
        print("El token de config.json no coincide con el de config_local.h. No cambié nada.")
        return 1

    nuevo = nuevo_token()
    sello = time.strftime("%Y%m%d-%H%M%S")
    respaldo = Path.home() / ".onix" / "respaldos"     # fuera de C:\dev: que no se suba ni a la nube ni a GitHub
    respaldo.mkdir(parents=True, exist_ok=True)
    shutil.copy2(CONFIG, respaldo / f"config.json.antes-token-{sello}")
    shutil.copy2(FIRMWARE, respaldo / f"config_local.h.antes-token-{sello}")

    cfg.setdefault("pin", {})["token"] = nuevo
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    FIRMWARE.write_text(fw.replace(f'"{viejo}"', f'"{nuevo}"'), encoding="utf-8")

    print("Listo, ya cambié el token en Ónix y en el firmware del Pin.")
    print()
    print("Tu token nuevo (escríbelo en el Atajo, encabezado X-Onix-Token):")
    print()
    print("    " + nuevo)
    print()
    print(f"Guardé copia de los dos archivos en {respaldo}")
    print("Cuando ya funcione todo puedes borrar esas copias, porque tienen el token viejo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
