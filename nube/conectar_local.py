"""Conecta el Ónix de esta PC con el servidor de la nube que corre aquí mismo (para probar antes de Oracle).

Lee las claves de nube/nube.json (las crea el servidor la primera vez) y escribe nube_conexion.json junto a
config.json, que es de donde Ónix saca a dónde subir sus eventos. Al final te dice la contraseña del panel.
"""
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
srv = AQUI / "nube.json"
for _ in range(20):                      # el servidor la crea al arrancar
    if srv.exists():
        break
    time.sleep(0.5)
if not srv.exists():
    sys.exit("No encontré nube/nube.json: arranca primero el servidor")
crudo = srv.read_bytes()                 # PowerShell guarda con BOM o en UTF-16: lo leo como venga
for cod in ("utf-8-sig", "utf-16"):
    try:
        cfg = json.loads(crudo.decode(cod))
        break
    except (UnicodeDecodeError, ValueError):
        cfg = None
if not cfg:
    sys.exit("No pude leer nube/nube.json")
url = sys.argv[1] if len(sys.argv) > 1 else f"http://127.0.0.1:{cfg.get('puerto', 8780)}"
(AQUI.parent / "nube_conexion.json").write_text(json.dumps({"url": url, "token": cfg["token"]}, indent=2),
                                                 encoding="utf-8")
print(f"Listo, Ónix va a subir sus eventos a {url}")
print(f"Panel: {url}/   usuario: el que quieras   contraseña: {cfg['clave_panel']}")
