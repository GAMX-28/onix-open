#!/bin/bash
# Deja el escritorio remoto de la nube (VNC, noVNC y Escritorio remoto de Windows) escuchando solo por Tailscale.
# Antes escuchaban en todas las interfaces y solo los frenaban las reglas de Oracle y de iptables.
# Se corre una vez:  ssh ubuntu@<ip de tailscale> "bash ~/onix/nube/cerrar_puertos.sh"
set -u
IP=$(tailscale ip -4 | head -n1)
if [ -z "$IP" ]; then echo "No encontré la IP de Tailscale, no cambié nada"; exit 1; fi

# VNC: solo para la misma máquina (noVNC y xrdp se conectan por localhost)
U=/etc/systemd/system/onix-vnc.service
if [ -f "$U" ] && ! grep -q -- "-localhost" "$U"; then
  sudo sed -i 's#^\(ExecStart=/usr/bin/x11vnc .*\)$#\1 -localhost#' "$U"
fi
# noVNC (el escritorio en el navegador): solo en la IP de Tailscale
U=/etc/systemd/system/onix-novnc.service
if [ -f "$U" ]; then
  sudo sed -i "s#websockify --web /usr/share/novnc [0-9.:]*6080 #websockify --web /usr/share/novnc $IP:6080 #" "$U"
fi
sudo systemctl daemon-reload
sudo systemctl restart onix-vnc onix-novnc

# Escritorio remoto de Windows: solo en la IP de Tailscale; si xrdp no arranca así, se regresa como estaba
if [ -f /etc/xrdp/xrdp.ini ]; then
  sudo cp /etc/xrdp/xrdp.ini /etc/xrdp/xrdp.ini.antes
  sudo sed -i "0,/^port=.*/s##port=tcp://$IP:3389#" /etc/xrdp/xrdp.ini
  sudo systemctl restart xrdp; sleep 2
  if ! systemctl is-active --quiet xrdp; then
    echo "xrdp no arrancó con la IP fija, lo regresé como estaba"
    sudo cp /etc/xrdp/xrdp.ini.antes /etc/xrdp/xrdp.ini; sudo systemctl restart xrdp
  fi
fi
sleep 1
echo "Quién escucha ahora (debe decir 127.0.0.1 o $IP, nunca 0.0.0.0 ni *):"
sudo ss -tlnp | grep -E ':(5900|6080|3389)\b' || echo "(nada en esos puertos)"
