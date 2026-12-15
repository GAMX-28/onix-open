#!/bin/zsh
# Arma (o actualiza) el proyecto de Xcode de la app de Ónix para iPhone. Se puede correr las veces que quieras.
#   cd ~/dev/onix/app_ios && ./PREPARAR.command
set -e
cd "$(dirname "$0")"
AQUI="$(pwd)"

if ! xcodebuild -version >/dev/null 2>&1; then
  echo "Falta Xcode completo. Instálalo de la App Store, ábrelo una vez y luego corre:"
  echo "  sudo xcode-select -s /Applications/Xcode.app/Contents/Developer"
  exit 1
fi

# 1) la dirección de las cuentas de Ónix: onixpin.com (ahí entras con Apple, Google o correo y de ahí pasas a tu Ónix,
#    <tu-nombre>.onixpin.com). La vieja por Tailscale (…ts.net:9143) ya no sirve para la app: Apple regresa a
#    onixpin.com y tu Ónix vive en onixpin.com, así que la app se salía a Safari.
if [[ -s direccion.txt ]] && grep -q '\.ts\.net' direccion.txt; then
  echo "La app apuntaba a Tailscale; la cambio a https://onixpin.com"
  rm -f direccion.txt
fi
if [[ ! -s direccion.txt ]]; then
  print -r -- "${ONIX_DIR:-https://onixpin.com}" > direccion.txt
fi
DIR="$(head -1 direccion.txt)"
echo "App apuntando a: $DIR"

# 2) la configuración de Capacitor
DIR="$DIR" python3 - <<'PY'
import json, os
from urllib.parse import urlparse
d = os.environ["DIR"]
json.dump({
  "appId": "mx.gamz.onix",
  "appName": "Ónix",
  "webDir": "www",
  # la app abre en las cuentas (el portal); de ahí cada quien pasa a SU Ónix, que vive en el mismo servidor
  "server": {"url": d, "errorPath": "error.html", "cleartext": d.startswith("http://"),
             # el portal y la Ónix de cada quien (<dirección>.onixpin.com): ahí también sirven las llaves (Face ID)
             # y el «Continuar con Apple», que se hace en appleid.apple.com y regresa a onixpin.com: sin esto se
             # abría en Safari y la sesión se quedaba allá
             "allowNavigation": [urlparse(d).hostname] + ([f"*.{urlparse(d).hostname.removeprefix('www.')}"]
                                                         if not (urlparse(d).hostname or "").replace(".", "").isdigit()
                                                         and "." in (urlparse(d).hostname or "") else [])
                                + ["appleid.apple.com", "idmsa.apple.com", "*.apple.com"]},
  "ios": {"contentInset": "never", "appendUserAgent": "OnixApp",
          "preferredContentMode": "mobile", "allowsLinkPreview": False},
  "plugins": {
    "SplashScreen": {"launchAutoHide": True, "launchShowDuration": 900, "showSpinner": False,
                     "launchFadeOutDuration": 180},
    "Keyboard": {"resize": "native", "resizeOnFullScreen": True},
    "StatusBar": {"style": "DEFAULT", "overlaysWebView": True},
  },
}, open("capacitor.config.json", "w"), ensure_ascii=False, indent=2)
# la página de error necesita saber a dónde volver (no se sube a git: va en .gitignore)
open("www/dir.js", "w").write("window.ONIX_DIR = %s;\n" % json.dumps(d))
PY

# 3) librerías y proyecto de Xcode
npm install --no-audit --no-fund
if [[ ! -d ios ]]; then
  npx cap add ios --packagemanager SPM
fi

# 4) icono y pantalla de arranque: blancos en modo claro, negros en modo oscuro (y el tintado de iOS 18)
ICONOS=ios/App/App/Assets.xcassets/AppIcon.appiconset
rm -f $ICONOS/*.png(N)
cp recursos/icono-claro.png recursos/icono-oscuro.png recursos/icono-tintado.png $ICONOS/
cat > $ICONOS/Contents.json <<'JSON'
{
  "images" : [
    { "filename" : "icono-claro.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" },
    { "appearances" : [ { "appearance" : "luminosity", "value" : "dark" } ],
      "filename" : "icono-oscuro.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" },
    { "appearances" : [ { "appearance" : "luminosity", "value" : "tinted" } ],
      "filename" : "icono-tintado.png", "idiom" : "universal", "platform" : "ios", "size" : "1024x1024" }
  ],
  "info" : { "author" : "xcode", "version" : 1 }
}
JSON
ARRANQUE=ios/App/App/Assets.xcassets/Splash.imageset
rm -f $ARRANQUE/*.png(N)
cp recursos/arranque-claro.png recursos/arranque-oscuro.png $ARRANQUE/
cat > $ARRANQUE/Contents.json <<'JSON'
{
  "images" : [
    { "filename" : "arranque-claro.png", "idiom" : "universal" },
    { "appearances" : [ { "appearance" : "luminosity", "value" : "dark" } ],
      "filename" : "arranque-oscuro.png", "idiom" : "universal" }
  ],
  "info" : { "author" : "xcode", "version" : 1 }
}
JSON

# 4b) la tapa con los ojos al salir de la app (como los bancos) y los plugins propios (alarmas con AlarmKit). Van en
#     SceneDelegate.swift porque es el único archivo nuestro que ya está en el proyecto de Xcode.
cp recursos/SceneDelegate.swift ios/App/App/SceneDelegate.swift

# 5) permisos y ajustes de la app (Info.plist)
PL=ios/App/App/Info.plist
pb() { /usr/libexec/PlistBuddy -c "$1" "$PL" >/dev/null 2>&1 || true; }
poner() { pb "Delete :$1"; pb "Add :$1 $2 $3"; }
poner CFBundleDisplayName string "Ónix"
poner NSMicrophoneUsageDescription string "Ónix usa el micrófono para grabar tus clases y juntas, para el walkie y para hablarle."
poner NSCameraUsageDescription string "Para tomarle foto al pizarrón y escanear el código de tu Pin."
poner NSPhotoLibraryUsageDescription string "Para mandarle fotos y archivos a Ónix."
poner NSLocalNetworkUsageDescription string "Para hablar con tu Pin y con tu compu en tu Wi-Fi."
poner NSFaceIDUsageDescription string "Para abrir Ónix con Face ID, sin volver a poner tu contraseña."
poner NSAlarmKitUsageDescription string "Para que tus alarmas y timers de Ónix suenen aunque el cel esté en silencio o en modo enfoque."
pb "Delete :NSSpeechRecognitionUsageDescription"
poner ITSAppUsesNonExemptEncryption bool false
pb "Delete :UIBackgroundModes"; pb "Add :UIBackgroundModes array"; pb "Add :UIBackgroundModes:0 string audio"
pb "Delete :UISupportedInterfaceOrientations"; pb "Add :UISupportedInterfaceOrientations array"
pb "Add :UISupportedInterfaceOrientations:0 string UIInterfaceOrientationPortrait"
# onix:// para regresar a la app después de entrar con Google en Safari
pb "Delete :CFBundleURLTypes"; pb "Add :CFBundleURLTypes array"; pb "Add :CFBundleURLTypes:0 dict"
pb "Add :CFBundleURLTypes:0:CFBundleURLName string mx.gamz.onix"
pb "Add :CFBundleURLTypes:0:CFBundleURLSchemes array"; pb "Add :CFBundleURLTypes:0:CFBundleURLSchemes:0 string onix"
pb "Delete :NSAppTransportSecurity"
if [[ "$DIR" == http://* ]]; then
  pb "Add :NSAppTransportSecurity dict"; pb "Add :NSAppTransportSecurity:NSAllowsArbitraryLoadsInWebContent bool true"
  pb "Add :NSAppTransportSecurity:NSAllowsLocalNetworking bool true"
fi

# 5b) llaves de acceso (Face ID) dentro de la app: «Associated Domains» con webcredentials del portal y de las Ónix
#     de cada quien (<dirección>.onixpin.com). El portal publica /.well-known/apple-app-site-association con tu
#     Team ID + mx.gamz.onix (archivo /opt/onix/portal/apple_app_id en el servidor). El Team ID va en team_id.txt
#     (10 letras/números: developer.apple.com › Membership); sin él, Xcode usa el equipo que escojas a mano.
DOM="$(DIR="$DIR" python3 -c 'import os;from urllib.parse import urlparse;h=urlparse(os.environ["DIR"]).hostname or "";print(h[4:] if h.startswith("www.") else h)')"
ENT=ios/App/App/App.entitlements
PBX=ios/App/App.xcodeproj/project.pbxproj
# Associated Domains solo con la cuenta de Apple Developer (con team_id.txt): la cuenta gratis («Personal Team») no la
# permite y Xcode no deja instalar. Sin ella la app funciona igual; las llaves de acceso piden la contraseña.
if [[ ! -s team_id.txt ]]; then
  rm -f $ENT
  sed -i '' '/CODE_SIGN_ENTITLEMENTS = App\/App.entitlements;/d' $PBX
  echo "Sin team_id.txt: firmando con tu cuenta gratis, sin llaves de acceso (en la app se entra con contraseña)."
elif [[ "$DOM" == *.* && ! "$DOM" =~ '^[0-9.]+$' ]]; then
  cat > $ENT <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>com.apple.developer.associated-domains</key>
  <array>
    <string>webcredentials:$DOM</string>
    <string>webcredentials:*.$DOM</string>
  </array>
</dict>
</plist>
PLIST
  if ! grep -q "CODE_SIGN_ENTITLEMENTS" $PBX; then
    sed -i '' 's|PRODUCT_BUNDLE_IDENTIFIER = mx.gamz.onix;|PRODUCT_BUNDLE_IDENTIFIER = mx.gamz.onix;\
				CODE_SIGN_ENTITLEMENTS = App/App.entitlements;|' $PBX
  fi
  if [[ -s team_id.txt ]]; then
    TEAM="$(head -1 team_id.txt | tr -cd 'A-Z0-9')"
    if [[ ${#TEAM} -eq 10 ]] && ! grep -q "DEVELOPMENT_TEAM = $TEAM;" $PBX; then
      sed -i '' "/DEVELOPMENT_TEAM = /d" $PBX
      sed -i '' "s|PRODUCT_BUNDLE_IDENTIFIER = mx.gamz.onix;|PRODUCT_BUNDLE_IDENTIFIER = mx.gamz.onix;\\
				DEVELOPMENT_TEAM = $TEAM;|" $PBX
    fi
    echo "Llaves de acceso: en el servidor del portal pon en /opt/onix/portal/apple_app_id esto: $TEAM.mx.gamz.onix"
  else
    echo "Llaves de acceso: falta app_ios/team_id.txt con tu Team ID (developer.apple.com › Membership)."
  fi
else
  rm -f $ENT
  sed -i '' '/CODE_SIGN_ENTITLEMENTS = App\/App.entitlements;/d' $PBX
  echo "Llaves de acceso: la dirección no es un dominio (IP o localhost); en la app se entra con contraseña."
fi

# 6) pasar todo al proyecto y abrir Xcode
npx cap sync ios
# los complementos propios (las alarmas, en SceneDelegate.swift) se cargan por su nombre igual que
# los de npm: Capacitor 6+ solo carga los de «packageClassList», y cap sync solo pone ahí los de npm
python3 - <<'PY'
import json
p = "ios/App/App/capacitor.config.json"
c = json.load(open(p))
lista = c.get("packageClassList") or []
lista = [n for n in lista if n != "OnixIslaPlugin"]           # la isla flotante ya no existe
for n in ("OnixAlarmasPlugin",):
    if n not in lista:
        lista.append(n)
c["packageClassList"] = lista
json.dump(c, open(p, "w"), indent="\t", ensure_ascii=False)
print("Complementos de Ónix: " + ", ".join(lista))
PY
echo ""
echo "Listo. Se va a abrir Xcode: arriba escoge tu iPhone conectado por cable y dale al botón ▶"
npx cap open ios
