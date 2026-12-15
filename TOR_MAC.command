#!/bin/bash
# Que esta Mac le hable a tu nube por Tor (su dirección .onion) o por la ruta normal (docs/TOR.md).
# Antes, una vez: bash nube/PRENDER_TOR.command (le da a tu nube su .onion y a esta Mac su llave) y brew install tor.
#
#   bash TOR_MAC.command prender     # por Tor (y reinicia Ónix)
#   bash TOR_MAC.command apagar      # por la ruta normal (y reinicia Ónix)
#   bash TOR_MAC.command estado
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
modo="${1:-estado}"
"$PY" -c 'import sys; from nucleo import tor_local as T; sys.exit(T.cli(sys.argv[1:]))' "$modo" || exit 1
if [ "$modo" = "prender" ] || [ "$modo" = "apagar" ]; then
  echo "Reiniciando Ónix..."
  bash ./REINICIAR_MAC.command
fi
