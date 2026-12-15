#!/usr/bin/env bash
# Instala el servidor de Ónix en una máquina Ubuntu (Oracle Cloud, Hetzner o cualquiera).
# Se corre una sola vez, dentro del servidor, desde la carpeta nube que copiaste:
#     bash ~/nube/instalar_servidor.sh
# Lo que hace:
#   1. Instala Python y las actualizaciones de seguridad automáticas.
#   2. Copia el servidor a /opt/onix-nube y lo deja como servicio (arranca solo y se reinicia si falla).
#   3. El panel escucha solo por dentro (127.0.0.1): a internet sale con el túnel de Cloudflare
#      (nube/publicar_cloudflare.sh), sin abrir puertos. Con CON_TAILSCALE=1 instala además Tailscale.
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
DESTINO=/opt/onix-nube

echo "== 1/4 Paquetes"
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 curl iptables-persistent unattended-upgrades >/dev/null
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' | sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null

sudo timedatectl set-timezone "${ZONA_HORARIA:-America/Mexico_City}"   # tu zona (ZONA_HORARIA=Europe/Madrid ...)

echo "== 2/4 Servidor de Ónix en $DESTINO"
sudo useradd --system --home "$DESTINO" --shell /usr/sbin/nologin onix 2>/dev/null || true
sudo mkdir -p "$DESTINO"
for f in servidor.py panel.html app.html widget_scriptable.js push_nube.py push_web.py escuchar.py seguridad_app.py \
         seguridad_rutas.py entrega.py reflejo.py avisos_mensajes.py totp.py; do
  [ -f "$AQUI/$f" ] && sudo cp "$AQUI/$f" "$DESTINO/"
done
[ -f "$AQUI/../nucleo/mcp_onix.py" ] && sudo cp "$AQUI/../nucleo/mcp_onix.py" "$DESTINO/"
sudo chown -R onix:onix "$DESTINO"
sudo chmod 711 "$DESTINO"          # se puede entrar a un archivo conocido, pero no listar ni leer los datos
# la llave de la biblioteca de grabaciones (la comparten onix-nube y onix): solo root la lee, systemd la pasa
sudo mkdir -p /etc/onix && sudo chmod 700 /etc/onix
[ -f /etc/onix/biblioteca.env ] || echo "ONIX_BIBLIOTECA_LLAVE=$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')" | sudo tee /etc/onix/biblioteca.env >/dev/null
sudo chmod 600 /etc/onix/biblioteca.env
sudo tee /etc/systemd/system/onix-nube.service >/dev/null <<EOF
[Unit]
Description=Onix nube (eventos y dashboard)
After=network-online.target
Wants=network-online.target

[Service]
User=onix
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
RestrictRealtime=yes
EnvironmentFile=-/etc/onix/biblioteca.env
WorkingDirectory=$DESTINO
ExecStart=/usr/bin/python3 $DESTINO/servidor.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now onix-nube

if [ "${CON_TAILSCALE:-0}" = 1 ]; then
  echo "== 3/4 Tailscale (opcional)"
  if ! command -v tailscale >/dev/null; then
    curl -fsSL https://tailscale.com/install.sh | sh
  fi
  # Oracle trae reglas de firewall que bloquean todo menos SSH: dejo pasar lo que llegue por Tailscale
  sudo iptables -C INPUT -i tailscale0 -j ACCEPT 2>/dev/null || sudo iptables -I INPUT 1 -i tailscale0 -j ACCEPT
  sudo netfilter-persistent save >/dev/null 2>&1 || true
  if ! tailscale status >/dev/null 2>&1; then
    echo
    echo "Abre el link que sale abajo e inicia sesión con tu cuenta de Tailscale para unir este servidor:"
    sudo tailscale up --hostname onix-nube
  fi
else
  echo "== 3/4 Acceso: el panel queda solo por dentro; lo abres a internet con nube/publicar_cloudflare.sh"
fi

echo "== 4/4 Revisión"
sleep 2
curl -fsS http://127.0.0.1:8780/salud && echo
echo
echo "Listo. El servidor de Ónix ya está corriendo (por dentro, en el puerto 8780)."
echo "Siguiente: ábrelo a internet con tu dominio:  bash ~/onix/nube/publicar_cloudflare.sh onix.tu-dominio.com"
echo "Las claves están en $DESTINO/nube.json (token para Ónix y clave_panel para el dashboard):"
echo "(no las imprimo aquí para que no queden en el historial de la terminal: léelas con  sudo cat $DESTINO/nube.json)"
