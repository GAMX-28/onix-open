#!/bin/bash
# Conecta esta Mac con tu Ónix (la de tu nube) como una compu más. En la app: Tus compus › Agregar compu te da el
# código y este mismo comando ya armado. Baja tu nube, su token y tus ajustes que no son de una compu (avisos,
# Pushover, tu nombre, la llave del Pin); ninguno se enseña en pantalla. Luego reinicia Ónix.
#
#   bash VINCULAR_COMPU.command <dirección de tu Ónix> <código>
#
# Si Ónix todavía no está instalado en esta Mac, primero: bash INSTALAR_MAC.command
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
"$PY" vincular.py "$1" "$2" || exit 1
if [ -f "$HOME/Library/LaunchAgents/mx.gamz.onix.plist" ]; then
  echo "Reiniciando Ónix..."
  bash ./REINICIAR_MAC.command
else
  echo "Ahora instala Ónix: bash INSTALAR_MAC.command (ya no hace falta pasarle tu config.json)"
fi
