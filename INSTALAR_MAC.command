#!/bin/bash
# Instalador de Ónix para la Mac. Doble clic (o en la Terminal: bash INSTALAR_MAC.command).
# Se puede correr las veces que quieras: lo que ya está, lo deja.
#
# Antes: pásale a esta Mac tu config.json (y contactos.json) desde tu PC con Tailscale; caen en Descargas y
# este instalador los acomoda. Sin config.json, Ónix arranca pero sin tus claves (no piensa ni habla).
set -e
cd "$(dirname "$0")"
AQUI="$(pwd)"
echo ""
echo "  ~ Instalando Ónix en tu Mac ~"
echo ""

# 1. Python 3.12 (de Homebrew). Con ONIX_PY (el instalador para clientes, /descargar/mac.sh) usa ese Python y no
#    necesita Homebrew.
PY="${ONIX_PY:-}"
if [ -n "$PY" ] && [ ! -x "$PY" ]; then PY=""; fi
if [ -z "$PY" ]; then
  for p in /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 "$(command -v python3.12 || true)"; do
    if [ -n "$p" ] && [ -x "$p" ]; then PY="$p"; break; fi
  done
fi
if [ -z "$PY" ]; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "Falta Homebrew. Instálalo primero (https://brew.sh) y vuelve a correr esto."
    exit 1
  fi
  echo "Instalando Python 3.12..."
  brew install python@3.12 portaudio ffmpeg
  PY=/opt/homebrew/bin/python3.12
fi
if command -v brew >/dev/null 2>&1; then            # sin Homebrew (clientes) no hacen falta: el audio va con sounddevice
  command -v ffmpeg >/dev/null 2>&1 || brew install ffmpeg || true
  brew list portaudio >/dev/null 2>&1 || brew install portaudio || true
fi

# 2. Entorno y librerías
if [ ! -d .venv ]; then
  echo "Creando el entorno..."
  "$PY" -m venv .venv
fi
echo "Instalando librerías (la primera vez tarda unos minutos)..."
.venv/bin/python -m pip install --upgrade pip -q
# Vosk para Mac (Apple Silicon) llega hasta la 0.3.44: la 0.3.45 solo trae Windows y Linux
grep -v -i '^piper-tts' requirements.txt | sed -E 's/^vosk>=.*/vosk>=0.3.42/' > "$TMPDIR/onix-requisitos.txt"
.venv/bin/python -m pip install -q -r "$TMPDIR/onix-requisitos.txt" pyobjc-framework-Cocoa
.venv/bin/python -m pip install -q "piper-tts>=1.3" || echo "  (sin Piper: si no hay internet usa la voz de la Mac)"

# 3. Modelo de voz para «Ónix» (~40 MB, una sola vez)
if [ ! -d modelos/vosk-es ]; then
  echo "Bajando el modelo de voz en español..."
  mkdir -p modelos
  curl -L --fail -o modelos/vosk.zip https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip
  (cd modelos && unzip -q vosk.zip && mv vosk-model-small-es-0.42 vosk-es && rm vosk.zip)
fi

# 4. Tus datos (config.json y contactos.json) desde Descargas, solo si aquí no están
.venv/bin/python preparar_mac.py

# 5. Whisper (la primera vez baja el modelo)
echo "Preparando la transcripción de voz..."
.venv/bin/python preparar.py

# 6. Avisos de Claude Code (cuando termina o te necesita)
.venv/bin/python instalar_hooks.py || true

# 7. Que arranque sola al iniciar sesión (y que se levante si se cierra por un error)
PLIST="$HOME/Library/LaunchAgents/mx.gamz.onix.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.onix"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>mx.gamz.onix</string>
  <key>ProgramArguments</key>
  <array>
    <string>$AQUI/.venv/bin/python</string>
    <string>$AQUI/app.py</string>
    <string>--inicio</string>
  </array>
  <key>WorkingDirectory</key><string>$AQUI</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>20</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StandardOutPath</key><string>$HOME/.onix/onix-mac.out</string>
  <key>StandardErrorPath</key><string>$HOME/.onix/onix-mac.out</string>
</dict>
</plist>
EOF
launchctl bootout "gui/$(id -u)/mx.gamz.onix" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"

# 8. Ónix.app: que salga como «Ónix» (Dock, permisos, Monitor de Actividad) y no como «Python»
bash ./HACER_APP_MAC.command || echo "  (sin Ónix.app: sigue arrancando con Python)"

echo ""
echo "  ¡Listo! Ónix ya está abriendo y arranca sola cada vez que inicies sesión."
echo "  La primera vez la Mac te pide permisos: Micrófono (para oírte), y luego en"
echo "  Ajustes del Sistema › Privacidad y seguridad: Accesibilidad y Grabación de pantalla para Python."
echo "  Si algo falla, lo que pasó queda en $AQUI/onix.log"
echo ""
