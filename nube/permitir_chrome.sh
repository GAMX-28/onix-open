#!/usr/bin/env bash
# Ubuntu 24.04 no deja que Chromium arme su "sandbox" (su caja de seguridad) si no viene de la tienda: AppArmor
# bloquea los user namespaces y Chromium se cierra al abrir. Este perfil se lo permite SOLO a este Chromium,
# igual que hace el paquete oficial de Google Chrome. Así no hace falta correrlo con --no-sandbox.
set -euo pipefail
RUTA="$(cat "$HOME/.onix/chrome_ruta")"
sudo tee /etc/apparmor.d/onix-chrome >/dev/null <<EOF
abi <abi/4.0>,
include <tunables/global>

profile onix-chrome $RUTA flags=(unconfined) {
  userns,
  include if exists <local/onix-chrome>
}
EOF
sudo apparmor_parser -r /etc/apparmor.d/onix-chrome
# que el servicio lo corra con bash (al subir desde Windows el archivo pierde el permiso de ejecutar)
sudo sed -i "s#^ExecStart=$HOME/onix/nube/chrome_nube.sh#ExecStart=/bin/bash $HOME/onix/nube/chrome_nube.sh#" /etc/systemd/system/onix-chrome.service
sudo systemctl daemon-reload
sudo systemctl restart onix-chrome
sleep 8
systemctl --no-pager --plain is-active onix-chrome || true
grep -E "Extensión de Ónix (conectada|desconectada)" "$HOME/onix/onix.log" | tail -1 || echo "La extensión todavía no se conecta"
