#!/bin/bash
# Le pasa a esta Mac los ajustes de avisos de tu PC (Pushover, ntfy, avisos de la app, Canvas, módulos y la clave de llamadas) para que
# las alarmas suenen en tu cel también cuando las pones desde la Mac. Lo demás de la Mac (posición, tamaño, voz) no
# se toca. No enseña ninguna clave.
#
# Antes: en tu PC manda su config.json a esta Mac por Taildrop (queda en Descargas). Luego: bash TRAER_AJUSTES_DE_LA_PC.command
cd "$(dirname "$0")"
ORIGEN="${1:-$HOME/Downloads/config.json}"
if [ ! -f "$ORIGEN" ]; then
  echo "No encontré el config.json de tu PC en Descargas. Mándalo por Taildrop y vuelve a correr esto."
  exit 1
fi
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" - "$ORIGEN" <<'PYEOF'
import json, shutil, sys, time
from pathlib import Path
origen, destino = Path(sys.argv[1]), Path("config.json")
try:
    pc = json.loads(origen.read_text(encoding="utf-8"))
except Exception:
    print("Ese archivo no es un config.json válido."); sys.exit(1)
mac = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else {}
if pc is mac or origen.resolve() == destino.resolve():
    print("Ese es el config de esta misma Mac."); sys.exit(1)
CLAVES = ("pushover", "ntfy", "push_web", "canvas", "modulos", "bland")
tomadas = []
for k in CLAVES:
    v = pc.get(k)
    if isinstance(v, dict) and v:
        mac[k] = {**(mac.get(k) or {}), **v}
        tomadas.append(k)
if not tomadas:
    print("El config de tu PC no trae avisos que pasar."); sys.exit(0)
if destino.exists():
    shutil.copy2(destino, destino.with_name(f"config.json.antes_{time.strftime('%Y%m%d_%H%M%S')}"))
destino.write_text(json.dumps(mac, ensure_ascii=False, indent=2), encoding="utf-8")
nombres = {"pushover": "Pushover", "ntfy": "ntfy", "push_web": "avisos de la app", "canvas": "Canvas", "modulos": "módulos (escuela, etc.)", "bland": "llamadas (Bland)"}
print("Listo, la Mac ya tiene: " + ", ".join(nombres[k] for k in tomadas))
PYEOF
r=$?
if [ $r -eq 0 ]; then
  rm -P "$ORIGEN" 2>/dev/null || rm -f "$ORIGEN"
  echo "Borré la copia de Descargas. Reiniciando Ónix..."
  bash ./REINICIAR_MAC.command
fi
