#!/usr/bin/env bash
# El navegador de Ónix en la nube y una PC Linux completa que controlas desde tu PC o tu cel (una sola vez):
#   - una pantalla virtual (Xvfb) con escritorio XFCE (barra, menú de apps, terminal, archivos, ajustes),
#   - Chromium con la extensión de Ónix (el mismo que maneja en tu PC),
#   - un escritorio remoto en el navegador (noVNC) para que inicies sesión en tus páginas y pagues tú.
# Todo queda solo dentro de Tailscale: desde internet no se ve.
set -euo pipefail
ONIX="$HOME/onix"

echo "== 1/4 Paquetes"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq xvfb x11vnc novnc python3-websockify xfce4 xfce4-terminal dbus-x11 xrdp \
  mousepad ristretto xarchiver fonts-noto-core fonts-noto-color-emoji >/dev/null

echo "== 2/4 Chromium"
"$ONIX/.venv/bin/pip" install -q playwright
"$ONIX/.venv/bin/python" -m playwright install chromium >/dev/null
sudo "$ONIX/.venv/bin/python" -m playwright install-deps chromium >/dev/null
mkdir -p "$HOME/.onix"
"$ONIX/.venv/bin/python" - <<'PY' > "$HOME/.onix/chrome_ruta"
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    print(p.chromium.executable_path)
PY
echo "Chromium en: $(cat "$HOME/.onix/chrome_ruta")"
chmod +x "$ONIX/nube/chrome_nube.sh"

echo "== 3/4 Clave del escritorio remoto"
if [ ! -f "$HOME/.onix/vnc.pass" ]; then
  CLAVE="$(python3 -c 'import secrets; print(secrets.token_urlsafe(6))')"
  x11vnc -storepasswd "$CLAVE" "$HOME/.onix/vnc.pass" >/dev/null 2>&1 || true
  echo "$CLAVE" > "$HOME/.onix/vnc.clave"; chmod 600 "$HOME/.onix/vnc.clave" "$HOME/.onix/vnc.pass"
fi

echo "== 4/4 Servicios"
crear() {  # nombre, descripción, comando, depende de
  sudo tee "/etc/systemd/system/$1.service" >/dev/null <<EOF
[Unit]
Description=$2
After=network-online.target $4
Requires=$4

[Service]
User=$USER
Environment=HOME=$HOME
Environment=DISPLAY=:99
ExecStart=$3
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
}
sudo tee /etc/systemd/system/onix-pantalla.service >/dev/null <<EOF
[Unit]
Description=Onix: pantalla virtual
After=network-online.target

[Service]
User=$USER
ExecStart=/usr/bin/Xvfb :99 -screen 0 1920x1080x24 -nolisten tcp
Restart=always

[Install]
WantedBy=multi-user.target
EOF
crear onix-escritorio "Onix: escritorio XFCE" "/usr/bin/dbus-launch --exit-with-session /usr/bin/startxfce4" "onix-pantalla.service"
crear onix-chrome "Onix: Chromium con la extension" "/bin/bash $ONIX/nube/chrome_nube.sh" "onix-pantalla.service"
crear onix-vnc "Onix: escritorio remoto (VNC)" "/usr/bin/x11vnc -display :99 -rfbauth $HOME/.onix/vnc.pass -forever -shared -quiet -localhost" "onix-pantalla.service"
crear onix-novnc "Onix: escritorio remoto en el navegador" "/bin/sh -c 'exec /usr/bin/websockify --web /usr/share/novnc $(tailscale ip -4 | head -n1):6080 localhost:5900'" "onix-vnc.service"
# Escritorio remoto de Windows (y la app Windows App del cel): entra al MISMO escritorio, donde vive el Chrome de Ónix
sudo adduser xrdp ssl-cert >/dev/null 2>&1 || true
if ! grep -q "^\[Onix\]" /etc/xrdp/xrdp.ini; then
  sudo sed -i '0,/^\[Xorg\]/s//[Onix]\nname=Escritorio de Onix\nlib=libvnc.so\nip=127.0.0.1\nport=5900\nusername=na\npassword=ask\n\n[Xorg]/' /etc/xrdp/xrdp.ini
fi
sudo systemctl enable --now xrdp >/dev/null 2>&1
sudo systemctl restart xrdp

sudo systemctl daemon-reload
for s in onix-pantalla onix-escritorio onix-chrome onix-vnc onix-novnc; do sudo systemctl enable "$s" >/dev/null 2>&1; sudo systemctl restart "$s"; done
sudo systemctl restart onix
sleep 8
echo
systemctl --no-pager --plain is-active onix-pantalla onix-escritorio onix-chrome onix-vnc onix-novnc | paste -sd' '
grep -E "Extensión de Ónix (conectada|desconectada)" "$ONIX/onix.log" | tail -1 || true
echo
echo "Listo. Escritorio remoto en el dashboard (pestaña Navegador) o en http://onix-nube:6080/vnc.html"
echo "Desde Windows: Conexión a Escritorio remoto -> onix-nube (sesión 'Escritorio de Onix', usuario cualquiera)"
echo "Con una app de VNC (RealVNC Viewer): onix-nube:5900"
echo "Contraseña: $(cat "$HOME/.onix/vnc.clave")"
