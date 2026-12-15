"""Copia tu API key de Claude de tu PC (config.json) a Ónix en la nube, sin enseñarla en ningún lado: viaja por
SSH (Tailscale) por la entrada estándar, nunca en la línea de comandos ni en pantalla. Después reinicia a Ónix allá.
Lo corre nube\\LLAVE_API_A_NUBE.bat.  Con --quitar, la borra de la nube (Ónix allá regresa a tu plan)."""
import json
import subprocess
import sys
from pathlib import Path

import os as _os
from pathlib import Path as _P
SERVIDOR = _os.environ.get("ONIX_NUBE_SSH") or ("ubuntu@" + ((_P.home() / ".onix" / "nube_host").read_text().strip()
           if (_P.home() / ".onix" / "nube_host").exists() else "100.64.0.10"))
CONFIG = Path(__file__).resolve().parent.parent / "config.json"

# en la nube: lee la llave de la entrada estándar y la guarda en ~/onix/config.json (solo tu usuario la puede leer)
REMOTO = r'''
import json, os, sys
p = os.path.expanduser("~/onix/config.json")
cfg = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
llave = sys.stdin.read().strip()
if llave:
    cfg["api_key"] = llave
else:
    cfg.pop("api_key", None)
tmp = p + ".tmp"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
os.replace(tmp, p)
os.chmod(p, 0o600)
print("guardada" if llave else "quitada")
'''


def main():
    quitar = "--quitar" in sys.argv
    llave = ""
    if not quitar:
        try:
            llave = (json.loads(CONFIG.read_text(encoding="utf-8-sig")).get("api_key") or "").strip()
        except (OSError, ValueError):
            sys.exit("No pude leer tu config.json")
        if not llave.startswith("sk-ant-"):
            sys.exit("En tu PC no hay API key de Claude (ponla primero en la app: Ajustes > Claude Code)")
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", SERVIDOR, "python3 -c " + _comillas(REMOTO)],
                       input=llave, text=True, capture_output=True)
    if r.returncode != 0 or not r.stdout.strip():
        sys.exit("No se pudo guardar en la nube: " + (r.stderr or r.stdout).strip()[-300:])
    print("Nube: llave " + r.stdout.strip())
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", SERVIDOR, "sudo -n /usr/local/sbin/onix-admin reiniciar onix"],
                       capture_output=True, text=True)
    print("Ónix en la nube reiniciado" if r.returncode == 0 else "No pude reiniciar a Ónix en la nube: " + r.stderr.strip())


def _comillas(codigo):
    return "'" + codigo.replace("'", "'\"'\"'") + "'"


if __name__ == "__main__":
    main()
