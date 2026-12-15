#!/bin/bash
# (Mac) Sube el OnixSetup.exe que armaste en la PC (CONSTRUIR_INSTALADOR.bat) al servidor, para que tus clientes lo
# bajen desde su app (Ajustes › Agregar tu PC). Lo normal es nube\SUBIR_INSTALADOR.bat desde la misma PC, con su
# Tailscale prendido (apagado sale «scp: Connection closed»). Si no se puede desde la PC, pásate el instalador a la
# Mac (Taildrop, Drive, USB) y corre esto:
#   bash nube/SUBIR_INSTALADOR.command                 busca ~/Downloads/OnixSetup.exe
#   bash nube/SUBIR_INSTALADOR.command /ruta/al/OnixSetup.exe
HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
EXE="${1:-$HOME/Downloads/OnixSetup.exe}"
if [ ! -f "$EXE" ]; then
  echo "No encuentro $EXE. Pásalo de la PC a la Mac (por ejemplo a Descargas) o dime dónde está:"
  echo "  bash nube/SUBIR_INSTALADOR.command /ruta/al/OnixSetup.exe"
  exit 1
fi
# que sea un .exe de Windows de verdad (empieza con MZ) y no una página de error que se bajó con ese nombre
if [ "$(head -c 2 "$EXE")" != "MZ" ]; then
  echo "$EXE no parece un instalador de Windows. Revisa que sea el de instalador\\OnixSetup.exe de la PC."
  exit 1
fi
echo "Subiendo $(du -h "$EXE" | cut -f1) a tu servidor"
scp -q "$EXE" "$SERVIDOR:/tmp/OnixSetup.exe" || { echo "No pude subirlo (¿SSH?)"; exit 1; }
ssh "$SERVIDOR" "sudo mkdir -p /opt/onix/descargas /opt/onix-nube/descargas && sudo install -m 644 /tmp/OnixSetup.exe /opt/onix/descargas/OnixSetup.exe && sudo install -m 644 /tmp/OnixSetup.exe /opt/onix-nube/descargas/OnixSetup.exe && rm -f /tmp/OnixSetup.exe" \
  || { echo "Se subió pero no pude dejarlo en su lugar"; exit 1; }
echo "Listo: tus clientes ya bajan el instalador nuevo desde su app (Ajustes › Agregar tu PC)."
