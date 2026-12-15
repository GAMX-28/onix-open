#!/bin/bash
# Reinicia Ónix en la Mac (después de actualizarla o si se trabó). Doble clic o: bash REINICIAR_MAC.command
cd "$(dirname "$0")"
PLIST="$HOME/Library/LaunchAgents/mx.gamz.onix.plist"
APP_EXE="$HOME/Applications/Ónix.app/Contents/MacOS/Onix"
# si arranca desde Ónix.app y la app dejó de servir (p. ej. se actualizó Python con Homebrew), se rehace sola;
# si no se puede, regresa al Python de siempre para que Ónix no se quede sin abrir
if [ -f "$PLIST" ] && grep -q "Ónix.app" "$PLIST"; then
  if ! "$APP_EXE" -c "import PySide6" >/dev/null 2>&1; then
    echo "Ónix.app dejó de servir; la rehago..."
    bash ./HACER_APP_MAC.command >/dev/null 2>&1 || {
      /usr/libexec/PlistBuddy -c "Set :ProgramArguments:0 $(pwd)/.venv/bin/python" "$PLIST"
      launchctl bootout "gui/$(id -u)/mx.gamz.onix" 2>/dev/null; sleep 1
      launchctl bootstrap "gui/$(id -u)" "$PLIST"
      echo "Ónix regresó a arrancar con Python."
      exit 0
    }
  fi
fi
if launchctl print "gui/$(id -u)/mx.gamz.onix" >/dev/null 2>&1; then
  launchctl kickstart -k "gui/$(id -u)/mx.gamz.onix"
  echo "Ónix se está reiniciando."
else
  echo "Ónix no está instalada como app de inicio; corre primero INSTALAR_MAC.command"
fi
