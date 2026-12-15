#!/usr/bin/env bash
# Paso 1 de 2 para que Ónix en la nube ya no pueda hacer todo como administrador. NO le quita nada a nadie todavía:
#   1. crea tu usuario de administrador «dueno» (entras con tu misma llave SSH; Ónix no lo puede usar),
#   2. instala onix-admin (lo poquito que Ónix sí puede hacer como administrador) y onix-seguridad (cerrar/abrir),
#   3. deja el token del panel solo para el panel (600) e instala rsync (lo usa la actualización).
# Lo corre nube\SEGURIDAD_PASO1.bat con tu usuario ubuntu. Correrlo otra vez no rompe nada.
set -euo pipefail
AQUI=/tmp/onix-seguridad
[ "$(id -un)" = ubuntu ] || { echo "Córrelo con el usuario ubuntu"; exit 1; }
sudo -n true 2>/dev/null || { echo "ubuntu ya no tiene permisos de administrador: este paso ya se hizo"; exit 1; }

echo "== 1/4 Tu usuario de administrador: dueno"
if ! id dueno >/dev/null 2>&1; then
  sudo adduser --disabled-password --gecos "Dueño (administrador)" dueno >/dev/null
fi
sudo install -d -m 700 -o dueno -g dueno /home/dueno/.ssh
sudo install -m 600 -o dueno -g dueno "$HOME/.ssh/authorized_keys" /home/dueno/.ssh/authorized_keys
sudo chmod 750 /home/dueno
T="$(mktemp)"; echo "dueno ALL=(ALL) NOPASSWD:ALL" > "$T"
sudo visudo -cqf "$T" && sudo install -m 0440 -o root -g root "$T" /etc/sudoers.d/dueno; rm -f "$T"
if sudo sshd -T 2>/dev/null | grep -qiE '^(allowusers|allowgroups) '; then
  echo "OJO: el SSH tiene lista de usuarios permitidos:"; sudo sshd -T | grep -iE '^(allowusers|allowgroups) '
fi

echo "== 2/4 onix-admin y onix-seguridad"
sudo install -m 0755 -o root -g root "$AQUI/onix-admin" /usr/local/sbin/onix-admin
sudo install -m 0755 -o root -g root "$AQUI/onix-seguridad" /usr/local/sbin/onix-seguridad
T="$(mktemp)"; echo "ubuntu ALL=(root) NOPASSWD: /usr/local/sbin/onix-admin" > "$T"
sudo visudo -cqf "$T" && sudo install -m 0440 -o root -g root "$T" /etc/sudoers.d/onix-admin; rm -f "$T"

echo "== 3/4 Token del panel y rsync"
[ -f /opt/onix-nube/nube.json ] && sudo chown onix:onix /opt/onix-nube/nube.json && sudo chmod 600 /opt/onix-nube/nube.json
command -v rsync >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq rsync >/dev/null

echo "== 4/4 Revisión"
sudo -n /usr/local/sbin/onix-admin estado
stat -c '%a %U  %n' /opt/onix-nube/nube.json
sudo visudo -cq && echo "Reglas de sudo: bien"
rm -rf "$AQUI"
echo
echo "Listo el paso 1. Todavía no le quité nada a ubuntu."
