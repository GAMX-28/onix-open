#!/bin/bash
# (Mac) Quita Ónix Lite: lo cierra, quita sus hooks de Claude Code y regresa la barra de estado que había.
# No borra la carpeta lite/ ni ~/.onix-lite (ahí están sus ajustes y su bitácora): eso se borra a mano.
cd "$(dirname "$0")/.." || exit 1
if [ -x lite/.venv/bin/python ]; then
  PY="lite/.venv/bin/python"
elif [ -x .venv/bin/python ]; then
  PY=".venv/bin/python"
else
  PY="$(command -v python3)"
fi
pkill -f "lite/onix_lite.py" 2>/dev/null       # solo Ónix Lite (Ónix corre app.py y no se toca)
"$PY" lite/instalar_hooks.py --quitar
echo "Ónix Lite quitado de Claude Code."
