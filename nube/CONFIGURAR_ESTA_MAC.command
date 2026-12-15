#!/bin/bash
# (Mac) Deja esta Mac lista para subir Ónix (SUBIR_A_NUBE y SUBIR_A_CLIENTES), igual que la Mac mini.
# No copia ni enseña llaves privadas: cada Mac tiene su llave SSH y su llave de firma propias. Lo que imprime son
# llaves PÚBLICAS, que no son secretas. Lo puedes volver a correr: lo que ya está, lo deja.
HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
HOST="${SERVIDOR#*@}"
cd "$(dirname "$0")/.." || exit 1
FALTA=0
ok() { echo "   listo: $1"; }
falta() { echo "   falta: $1"; FALTA=1; }
NOMBRE="$(scutil --get ComputerName 2>/dev/null || hostname -s)"

echo ""
echo "  ~ Configurando $NOMBRE para subir Ónix ~"
echo ""
echo "1) Programas"
for p in git python3 ssh scp tar; do
  if command -v "$p" >/dev/null 2>&1; then ok "$p"; else falta "$p (instala las herramientas de Xcode: xcode-select --install)"; fi
done
if command -v tailscale >/dev/null 2>&1 || [ -d /Applications/Tailscale.app ]; then ok "Tailscale"; else falta "Tailscale (bájalo de tailscale.com y entra con tu misma cuenta)"; fi

echo "2) Llegar a tu servidor por Tailscale"
if nc -z -G 5 "$HOST" 22 >/dev/null 2>&1; then ok "llego a tu servidor"; else falta "no llego a tu servidor: abre Tailscale y entra con la misma cuenta que la Mac mini"; fi

echo "3) Llave SSH de esta Mac"
if [ ! -f "$HOME/.ssh/id_ed25519" ]; then
  mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
  ssh-keygen -t ed25519 -N "" -q -C "onix-$NOMBRE" -f "$HOME/.ssh/id_ed25519" && ok "llave nueva creada"
fi
SSH_OK=0
if ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new "$SERVIDOR" true 2>/dev/null; then
  ok "tu servidor ya deja entrar a esta Mac"; SSH_OK=1
else
  FALTA=1
  pbcopy < "$HOME/.ssh/id_ed25519.pub" 2>/dev/null
  echo "   falta: que tu servidor conozca esta Mac. Su llave PÚBLICA (no es secreta) ya quedó copiada; es esta:"
  echo ""
  cat "$HOME/.ssh/id_ed25519.pub"
  echo ""
fi
if [ "$SSH_OK" = 1 ]; then
  if ssh -o BatchMode=yes "$SERVIDOR" "sudo -n true" 2>/dev/null; then ok "sudo en tu servidor"; else falta "tu usuario del servidor pide contraseña para sudo"; fi
fi

echo "4) Llave para firmar las actualizaciones de las compus"
python3 nube/firmar.py llave || falta "no pude crear la llave de firma"
if ! git diff --quiet -- nucleo/llave_actualizaciones.pub 2>/dev/null; then
  git add nucleo/llave_actualizaciones.pub && git commit -q -m "Firma: agrega la llave de $NOMBRE" \
    && { git push -q origin HEAD:main && ok "su pública quedó en git" || falta "no pude subir a git (git push origin HEAD:main)"; }
  echo "   Las compus ya instaladas aceptan esta llave después de UNA actualización hecha desde la Mac mini."
fi

echo ""
if [ "$FALTA" = 0 ]; then echo "  Todo listo: desde esta Mac ya puedes correr SUBIR_A_NUBE y SUBIR_A_CLIENTES."
else echo "  Faltan cosas (arriba dice cuáles). Cuando las arregles, vuelve a correr este archivo."; fi
echo ""
