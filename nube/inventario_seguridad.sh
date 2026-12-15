#!/usr/bin/env bash
# Solo LEE: qué corre Ónix en la nube, con qué usuario y qué puede hacer con sudo. No cambia nada y no imprime
# claves ni contenidos de archivos (solo nombres, dueños y permisos). Lo corre nube\INVENTARIO_NUBE.bat.
set -u
s() { echo; echo "== $*"; }
s "Usuario y grupos"; id
s "Qué puede hacer con sudo (sin contraseña o no)"; sudo -n -l 2>&1 | sed -n '1,40p'
s "Reglas extra de sudo (solo nombres)"; ls -l /etc/sudoers.d/ 2>&1
s "Contraseña del usuario (P = tiene, L/NP = no tiene)"; sudo -n passwd -S "$(id -un)" 2>&1 | awk '{print $1, $2}'
s "Usuarios con shell"; getent passwd | awk -F: '$7 !~ /(nologin|false)$/ {print $1, $3, $6, $7}'
s "Servicios de Ónix: con qué usuario corren"
for u in $(systemctl list-unit-files 'onix*' --no-legend 2>/dev/null | awk '{print $1}'); do
  printf '%-28s %-9s User=%s\n' "$u" "$(systemctl is-active "$u" 2>/dev/null)" "$(systemctl show -p User --value "$u" 2>/dev/null)"
done
s "Procesos de Ónix"; ps -eo user:12,pid,args --sort=user | grep -Ei 'onix|chrom|walkie|xvfb|vnc|syncthing|claude' | grep -v grep | cut -c1-150
s "Puertos escuchando"; sudo -n ss -ltnup 2>/dev/null | awk 'NR==1 || /LISTEN|UNCONN/' | awk '{print $1, $5, $7}' | cut -c1-120
s "Carpetas (dueño, permisos, tamaño)"
for d in "$HOME/onix" "$HOME/.onix" "$HOME/dev" "$HOME/.claude" "$HOME/onix-walkie" "$HOME/.config/onix-sincro" "$HOME/.local/share/onix-sincro" /opt/onix-nube /opt/onix; do
  [ -e "$d" ] && printf '%s  %s\n' "$(stat -c '%U:%G %a' "$d")" "$(du -sh "$d" 2>/dev/null | cut -f1)  $d"
done
s "Archivos sensibles (solo permisos)"
for f in "$HOME/onix/config.json" "$HOME/onix/nube_conexion.json" "$HOME/.git-credentials" "$HOME/.claude/.credentials.json" /opt/onix-nube/nube.json; do
  [ -e "$f" ] && echo "$(stat -c '%U:%G %a' "$f")  $f"
done
s "Llaves SSH autorizadas (cuántas)"; [ -f "$HOME/.ssh/authorized_keys" ] && grep -c . "$HOME/.ssh/authorized_keys"
s "Firewall de Ubuntu"; sudo -n ufw status 2>&1 | head -5
s "Reglas de entrada (iptables, resumen)"; sudo -n iptables -S INPUT 2>/dev/null | head -25
s "Versión"; lsb_release -ds 2>/dev/null; uname -r
