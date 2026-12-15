#!/bin/bash
# Hace «Ónix.app» para la Mac: que en el Dock, el Monitor de Actividad y los permisos (micrófono, accesibilidad)
# salga «Ónix» y no «Python». Doble clic o: bash HACER_APP_MAC.command
#
# Cómo: la app lleva adentro una copia del intérprete de Python (el binario de verdad, no el lanzador) con su propio
# nombre, y usa las librerías de .venv (un enlace). Arranca app.py igual que antes. Si algo falla, launchd sigue con
# el Python de siempre.
set -e
cd "$(dirname "$0")"
AQUI="$(pwd)"
APP="$HOME/Applications/Ónix.app"
VER=$(grep -m1 '^VERSION' app.py | cut -d'"' -f2)

if [ ! -x .venv/bin/python ]; then echo "Primero corre INSTALAR_MAC.command"; exit 1; fi
# el intérprete de verdad. Homebrew: Python.framework/.../Resources/Python.app/Contents/MacOS/Python. El instalador
# para clientes usa el Python «standalone» (~/.onix/python), que no trae Python.app: ahí es bin/python3.X, y por eso
# en los permisos salía «python3.12» en vez de «Ónix»
BASE=$(.venv/bin/python -c 'import sys; print(sys.base_prefix)')
PYV=$(.venv/bin/python -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
REAL="$BASE/Resources/Python.app/Contents/MacOS/Python"
SUELTO=0
if [ ! -x "$REAL" ]; then
  REAL=$(.venv/bin/python -c "import os, sys; print(os.path.realpath(os.path.join(sys.base_prefix, 'bin', 'python$PYV')))")
  SUELTO=1
fi
if [ ! -x "$REAL" ]; then echo "No encontré el intérprete en $REAL"; exit 1; fi

echo "Armando Ónix.app..."
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$REAL" "$APP/Contents/MacOS/Onix"
# que use las librerías de .venv: pyvenv.cfg junto al ejecutable y lib → .venv/lib
sed "s#^executable = .*#executable = $APP/Contents/MacOS/Onix#" .venv/pyvenv.cfg > "$APP/Contents/pyvenv.cfg"
if [ "$SUELTO" = 1 ]; then
  # el standalone busca su libpython junto a él (../lib): una carpeta lib con las librerías de .venv y esa dylib
  mkdir -p "$APP/Contents/lib"
  ln -s "$AQUI/.venv/lib/python$PYV" "$APP/Contents/lib/python$PYV"
  for d in "$BASE"/lib/libpython*.dylib; do [ -e "$d" ] && ln -s "$d" "$APP/Contents/lib/$(basename "$d")"; done
else
  ln -s "$AQUI/.venv/lib" "$APP/Contents/lib"
fi
# el ícono: el mismo de la app del iPhone (puros ojos, sin borde) en la forma redondeada de la Mac. Lleva la versión en
# el nombre: la Mac guarda los íconos en caché y con el mismo nombre seguía enseñando el de antes
ICONO=marca/icono-mac-1024.png; [ -f "$ICONO" ] || ICONO=marca/logo-onix-1024.png
if [ -f "$ICONO" ]; then
  SET="$TMPDIR/onix.iconset"; rm -rf "$SET"; mkdir -p "$SET"
  for t in 16 32 128 256 512; do
    sips -z $t $t "$ICONO" --out "$SET/icon_${t}x${t}.png" >/dev/null
    sips -z $((t * 2)) $((t * 2)) "$ICONO" --out "$SET/icon_${t}x${t}@2x.png" >/dev/null
  done
  iconutil -c icns "$SET" -o "$APP/Contents/Resources/Onix-$VER.icns" 2>/dev/null || true
fi
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Ónix</string>
  <key>CFBundleDisplayName</key><string>Ónix</string>
  <key>CFBundleIdentifier</key><string>mx.gamz.onix</string>
  <key>CFBundleExecutable</key><string>Onix</string>
  <key>CFBundleIconFile</key><string>Onix-$VER.icns</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>$VER</string>
  <key>CFBundleVersion</key><string>$VER</string>
  <key>LSMinimumSystemVersion</key><string>13.0</string>
  <key>LSUIElement</key><true/>
  <key>LSEnvironment</key><dict><key>ONIX_ABRIR</key><string>1</string></dict>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSMicrophoneUsageDescription</key><string>Ónix te escucha cuando le hablas («Ónix, ...») y para grabar tus clases.</string>
  <key>NSAppleEventsUsageDescription</key><string>Ónix controla la música y abre apps cuando se lo pides.</string>
  <key>NSCameraUsageDescription</key><string>Ónix usa la cámara solo si se lo pides.</string>
</dict>
</plist>
PL
# firma local (sin Apple ID): así los permisos quedan a nombre de «Ónix»
codesign --force --deep --sign - "$APP" 2>/dev/null || codesign --force --sign - "$APP/Contents/MacOS/Onix" || true
touch "$APP"                                        # que Spotlight y el Dock tomen el ícono nuevo
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP" 2>/dev/null || true
killall Dock 2>/dev/null || true                      # el Dock y Spotlight vuelven a leer los íconos

# doble clic a la app (o macOS reabriéndola tras un permiso): que arranque Ónix y no un Python vacío (mac_abrir.py)
SITIO=$(.venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
cp mac_abrir.py "$SITIO/_onix_abrir.py" && echo "import _onix_abrir" > "$SITIO/_onix_abrir.pth"

# prueba: ¿arranca Python con las librerías de Ónix?
if ! "$APP/Contents/MacOS/Onix" -c "import PySide6, vosk; import sys; assert sys.prefix.endswith('Contents')" 2>/dev/null; then
  echo "La app no pudo cargar las librerías; Ónix sigue con Python como antes."
  exit 1
fi
echo "Ónix.app lista en $APP"

# launchd: que Ónix arranque desde la app
PLIST="$HOME/Library/LaunchAgents/mx.gamz.onix.plist"
if [ -f "$PLIST" ]; then
  /usr/libexec/PlistBuddy -c "Set :ProgramArguments:0 $APP/Contents/MacOS/Onix" "$PLIST"
  launchctl bootout "gui/$(id -u)/mx.gamz.onix" 2>/dev/null || true
  sleep 1
  launchctl bootstrap "gui/$(id -u)" "$PLIST"
  echo "Ónix se reinició como «Ónix»."
  echo "La Mac te va a pedir otra vez el permiso del Micrófono (ahora para «Ónix»). Accesibilidad y Grabación de"
  echo "pantalla: Ajustes del Sistema › Privacidad y seguridad, agrega Ónix (está en tu carpeta Aplicaciones)."
fi
