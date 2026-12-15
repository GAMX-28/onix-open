#!/bin/bash
# (Mac) Abre Ónix Lite y deja libre la Terminal (se puede cerrar). Se cierra desde su icono en la barra de menús.
cd "$(dirname "$0")/.." || exit 1
if [ -x lite/.venv/bin/python ]; then
  PY="lite/.venv/bin/python"
elif [ -x .venv/bin/python ]; then
  PY=".venv/bin/python"
else
  echo "Ónix Lite no está instalado todavía. Corre: bash lite/INSTALAR_LITE.command"
  exit 1
fi
nohup "$PY" lite/onix_lite.py >/dev/null 2>&1 &
echo "Ónix Lite abierto. Si no se ve la isla, revisa ~/.onix-lite/lite.log"
