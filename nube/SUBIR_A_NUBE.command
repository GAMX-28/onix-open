#!/bin/bash
# (Mac) Sube Ónix a TU nube (la de Alex, ~ubuntu/onix y el panel en /opt/onix-nube) y la reinicia. Lo mismo que
# SUBIR_A_NUBE.bat de la PC, pero desde la Mac y con tu usuario de administrador (dueno@). No sube el config.json ni
# los contactos de la Mac: tu nube se queda con los suyos (los de tu PC).
HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
cd "$(dirname "$0")/../.." || exit 1
TMP="$(mktemp -d)"
echo "Empaquetando (sin nada tuyo)..."
COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -czf "$TMP/onix-nube.tgz" \
  --exclude=.venv --exclude=.git --exclude=.env --exclude='*.key' --exclude='*.pem' --exclude='*.pfx' --exclude=modelos \
  --exclude=__pycache__ --exclude='*.log' --exclude='*.db' --exclude=nube/nube.json --exclude=nube_conexion.json \
  --exclude=onix/config.json --exclude=onix/contactos.json --exclude=Onix.exe --exclude=lanzador \
  --exclude="*/node_modules" --exclude=.DS_Store onix || { echo "No pude empaquetar"; exit 1; }
echo "Subiendo..."
scp -q "$TMP/onix-nube.tgz" "$SERVIDOR:/tmp/onix-nube.tgz" || { echo "No pude subir (¿SSH?)"; exit 1; }
ssh "$SERVIDOR" 'set -e
sudo chmod 644 /tmp/onix-nube.tgz
sudo -u ubuntu tar --warning=no-unknown-keyword -xzf /tmp/onix-nube.tgz -C /home/ubuntu
# onix-admin (dueño root) se pone directo del paquete que mandó tu Mac, no de la carpeta de Ónix (que Ónix puede tocar)
if sudo sh -c "tar --warning=no-unknown-keyword -xzOf /tmp/onix-nube.tgz onix/nube/onix-admin > /tmp/onix-admin.nuevo" && sudo bash -n /tmp/onix-admin.nuevo && [ -s /tmp/onix-admin.nuevo ]; then
  sudo install -m 0755 -o root -g root /tmp/onix-admin.nuevo /usr/local/sbin/onix-admin
fi
sudo rm -f /tmp/onix-admin.nuevo
sudo rm -f /tmp/onix-nube.tgz
# librerías con versión exacta y hash (si el lock no aplica en este servidor, las versiones fijas sin hash)
sudo -u ubuntu /home/ubuntu/onix/.venv/bin/pip install -q --require-hashes -r /home/ubuntu/onix/nube/requirements-nube.lock || \
  sudo -u ubuntu /home/ubuntu/onix/.venv/bin/pip install -q -r /home/ubuntu/onix/nube/requirements-nube.txt || true
sudo /usr/local/sbin/onix-admin endurecer || true
sudo /usr/local/sbin/onix-admin panel
# si usas Tailscale (opcional): «onix-admin panel» borra sus direcciones https y se vuelven a poner
command -v tailscale >/dev/null && sudo tailscale serve --bg --https=8443 http://127.0.0.1:8780 >/dev/null 2>&1 || true
command -v tailscale >/dev/null && sudo tailscale serve --bg --https=9143 http://127.0.0.1:8700 >/dev/null 2>&1 || true   # el portal: la app del iPhone entra por aquí
if [ -f /opt/onix/clientes.json ]; then sudo python3 /opt/onix/codigo/nube/clientes.py servir || true; fi
sudo /usr/local/sbin/onix-admin reiniciar onix-walkie || true
sudo /usr/local/sbin/onix-admin reiniciar onix || true
# lo que entra por internet: solo SSH, el WireGuard del Pin y Tailscale (se regresa solo en 10 min si no se confirma)
sudo /usr/local/sbin/onix-admin firewall || true
echo "Tu nube quedó actualizada."'
# confirmar desde una conexión NUEVA: si entra, el firewall se queda; si no, en 10 min se quita solo
if ssh -o ConnectTimeout=20 "$SERVIDOR" 'sudo /usr/local/sbin/onix-admin firewall-confirmar && sudo /usr/local/sbin/onix-admin puertos'; then
  echo "Firewall confirmado."
else
  echo "No pude volver a entrar para confirmar el firewall: se quita solo en 10 minutos."
fi
rm -rf "$TMP"
echo "Listo."
