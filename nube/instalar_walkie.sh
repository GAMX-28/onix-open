#!/usr/bin/env bash
# Deja corriendo el Walkie de Ónix (nube/walkie_hub.py) como servicio. Uno por servidor, para todos los clientes.
# Solo escucha en 127.0.0.1:8770: los servidores de cada Ónix le hablan ahí, nunca queda abierto a internet.
# Lo corre SUBIR_A_NUBE.bat la primera vez (si el servicio no existe); se puede correr otra vez sin problema.
set -euo pipefail
ONIX="$HOME/onix"
mkdir -p "$HOME/onix-walkie" && chmod 700 "$HOME/onix-walkie"
sudo tee /etc/systemd/system/onix-walkie.service >/dev/null <<UNIT
[Unit]
Description=Onix Walkie (notas de voz Pin con Pin)
After=network-online.target

[Service]
User=$USER
WorkingDirectory=$ONIX
Environment=HOME=$HOME
Environment=ONIX_WALKIE_DIR=$HOME/onix-walkie
ExecStart=$ONIX/.venv/bin/python $ONIX/nube/walkie_hub.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now onix-walkie >/dev/null 2>&1
sleep 2
curl -s http://127.0.0.1:8770/salud || echo "El Walkie no contestó: revisa con  journalctl -u onix-walkie -n 50"
