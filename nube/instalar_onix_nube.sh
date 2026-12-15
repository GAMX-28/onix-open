#!/usr/bin/env bash
# Deja Ónix corriendo en el servidor como servicio (se instala una vez; las actualizaciones las hace SUBIR_A_NUBE.bat).
# Requisitos: ya corriste instalar_servidor.sh (dashboard) e iniciaste sesión en Claude con el comando `claude`.
set -euo pipefail
ONIX="$HOME/onix"
cd "$ONIX"

echo "== 1/3 Python y librerías"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-venv python3-pip fonts-dejavu-core >/dev/null
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q --require-hashes -r nube/requirements-nube.lock || .venv/bin/pip install -q -r nube/requirements-nube.txt

echo "== 2/3 Conexión con el dashboard"
sudo cp nube/servidor.py nube/panel.html /opt/onix-nube/ && sudo chown onix:onix /opt/onix-nube/servidor.py /opt/onix-nube/panel.html
sudo systemctl restart onix-nube
TOKEN="$(sudo python3 -c 'import json;print(json.load(open("/opt/onix-nube/nube.json"))["token"])')"
printf '{"url": "http://127.0.0.1:8780", "url_local": "http://127.0.0.1:8780", "token": "%s"}\n' "$TOKEN" > nube_conexion.json
chmod 600 nube_conexion.json config.json 2>/dev/null || true

echo "== 3/3 Servicio"
sudo tee /etc/systemd/system/onix.service >/dev/null <<EOF
[Unit]
Description=Onix en la nube (atiende cuando la PC esta apagada)
After=network-online.target onix-nube.service
Wants=network-online.target

[Service]
User=$USER
UMask=0077
EnvironmentFile=-/etc/onix/biblioteca.env
WorkingDirectory=$ONIX
Environment=HOME=$HOME
Environment=PATH=$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$ONIX/.venv/bin/python $ONIX/nube_onix.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable onix >/dev/null 2>&1
sudo systemctl restart onix
sleep 8
echo
tail -n 15 "$ONIX/onix.log" || true
echo
echo "Listo. Ónix en la nube está corriendo (servicio 'onix')."
