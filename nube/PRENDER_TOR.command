#!/bin/bash
# (Mac) Le da a tu nube su dirección .onion de Tor, además de la de siempre (docs/TOR.md). Solo entra quien tiene una
# llave: la de esta Mac se hace AQUÍ (a la nube solo viaja la pública) y la privada se queda en ~/.onix-tor/llaves,
# sin enseñarse en pantalla. El .onion llega a un oído propio de tu panel (127.0.0.1:8781), que lo trata como de
# internet y solo deja pasar a tus compus con su token. No cambia la ruta normal de nadie.
# Para que esta Mac use Tor, después:
#   brew install tor      (una vez)
#   bash TOR_MAC.command prender
# Se puede correr otra vez: vuelve a escribir su parte de la configuración de Tor y le hace una llave nueva a esta Mac.
#
#   bash nube/PRENDER_TOR.command
set -u
HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
NOMBRE="${NOMBRE:-mac}"
cd "$(dirname "$0")/.." || exit 1
[[ "$NOMBRE" =~ ^[a-z0-9-]{1,32}$ ]] || { echo "El nombre de la llave: solo minúsculas, números y guiones"; exit 1; }
LLAVES="$HOME/.onix-tor/llaves"
mkdir -p "$LLAVES" && chmod 700 "$HOME/.onix-tor" "$LLAVES" || exit 1
PY=.venv/bin/python; [ -x "$PY" ] || PY=python3
umask 077

# 1. La llave de esta Mac (x25519): aquí, si hay cryptography; la privada a un archivo temporal 0600
TMPK="$(mktemp "$LLAVES/.nueva.XXXXXX")" || exit 1
trap 'rm -f "$TMPK"' EXIT
pub=$("$PY" - "$TMPK" <<'PY' 2>/dev/null
import base64, sys
from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
k = X25519PrivateKey.generate()
b32 = lambda x: base64.b32encode(x).decode().rstrip("=")
with open(sys.argv[1], "w") as f:
    f.write(b32(k.private_bytes(S.Encoding.Raw, S.PrivateFormat.Raw, S.NoEncryption())))
print(b32(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)))
PY
)
if ! [[ "$pub" =~ ^[A-Z2-7]{52}$ ]]; then
  echo "Esta Mac no pudo hacer la llave (falta cryptography en .venv). Instala: .venv/bin/pip install cryptography"
  exit 1
fi

echo "Preparando Tor en tu nube (instala tor si falta; tarda hasta un minuto)..."
salida=$(ssh -o ConnectTimeout=20 -- "$SERVIDOR" "NOMBRE='$NOMBRE' PUB='$pub' bash -s" <<'REMOTO'
set -euo pipefail
[[ "$PUB" =~ ^[A-Z2-7]{52}$ ]] || { echo "La llave pública no es válida" >&2; exit 1; }
if ! command -v tor >/dev/null 2>&1; then
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq >/dev/null
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq tor >/dev/null
fi
v=$(tor --version 2>/dev/null | grep -oE '[0-9]+(\.[0-9]+){2,3}' | head -n 1 || true)
pow=""
if tor --list-modules 2>/dev/null | grep -qx 'pow: yes'; then pow="HiddenServicePoWDefensesEnabled 1"; fi
# la carpeta y la llave van ANTES de prender el servicio: sin un .auth válido Tor lo publicaría abierto
sudo install -d -m 700 -o debian-tor -g debian-tor /var/lib/tor/onix /var/lib/tor/onix/authorized_clients
printf 'descriptor:x25519:%s\n' "$PUB" | sudo tee "/var/lib/tor/onix/authorized_clients/$NOMBRE.auth" >/dev/null
sudo chown debian-tor:debian-tor "/var/lib/tor/onix/authorized_clients/$NOMBRE.auth"
sudo chmod 600 "/var/lib/tor/onix/authorized_clients/$NOMBRE.auth"
validas=$(sudo sh -c 'cat /var/lib/tor/onix/authorized_clients/*.auth 2>/dev/null' | grep -cE '^descriptor:x25519:[A-Z2-7]{52}$' || true)
[ "${validas:-0}" -ge 1 ] || { echo "No quedó ninguna llave válida: no prendo el .onion (se publicaría abierto)" >&2; exit 1; }
# la configuración: se arma una candidata (sin el bloque viejo + el nuevo), se revisa como la revisa el servicio de
# Ubuntu y solo entonces se instala. SocksPort 0: la nube no hace de proxy (y el 9050 lo usa una Ónix de cliente)
cand=$(mktemp)
sudo awk '/^# --- onix-nube/{fuera=1} !fuera{print} /^# --- fin onix-nube ---/{fuera=0}' /etc/tor/torrc > "$cand"
[ -z "$(tail -c 1 "$cand")" ] || echo >> "$cand"
cat >> "$cand" <<CONF
# --- onix-nube: tu nube como servicio .onion, solo con llave (nube/PRENDER_TOR.command) ---
SocksPort 0
HiddenServiceDir /var/lib/tor/onix/
HiddenServicePort 80 127.0.0.1:8781
HiddenServiceEnableIntroDoSDefense 1
HiddenServiceMaxStreams 64
$pow
# --- fin onix-nube ---
CONF
if ! revision=$(sudo tor --defaults-torrc /usr/share/tor/tor-service-defaults-torrc -f "$cand" --RunAsDaemon 0 \
    --verify-config 2>&1); then
  echo "La configuración de Tor no pasó la revisión (no toqué la que había):" >&2
  printf '%s\n' "$revision" | tail -n 15 >&2
  rm -f "$cand"; exit 1
fi
sudo install -m 644 -o root -g root "$cand" /etc/tor/torrc
rm -f "$cand"
sudo systemctl enable tor >/dev/null 2>&1 || true
sudo systemctl reset-failed tor@default >/dev/null 2>&1 || true
sudo systemctl restart tor@default
for i in $(seq 1 60); do
  systemctl is-active --quiet tor@default && sudo test -s /var/lib/tor/onix/hostname && break
  sleep 1
done
if ! systemctl is-active --quiet tor@default || ! sudo test -s /var/lib/tor/onix/hostname; then
  echo "Tor no quedó prendido con el .onion. Lo que dice Tor:" >&2
  sudo journalctl -u tor@default -n 20 --no-pager 2>&1 >&2 || true
  exit 1
fi
echo "ONION=$(sudo cat /var/lib/tor/onix/hostname)"
echo "VERSION=$v"
REMOTO
) || { echo "No se pudo preparar Tor en tu nube (arriba dice por qué)."; exit 1; }
onion=$(printf '%s\n' "$salida" | sed -n 's/^ONION=//p' | head -n 1)
version=$(printf '%s\n' "$salida" | sed -n 's/^VERSION=//p' | head -n 1)
if ! [[ "$onion" =~ ^[a-z2-7]{56}\.onion$ ]]; then
  echo "Tor no regresó la dirección .onion. Vuelve a correr este script."
  exit 1
fi
printf '%s:descriptor:x25519:%s\n' "${onion%.onion}" "$(cat "$TMPK")" > "$LLAVES/onix.auth_private"
chmod 600 "$LLAVES/onix.auth_private"
tmutil addexclusion "$HOME/.onix-tor" >/dev/null 2>&1 || true      # la llave no se va a los respaldos de Time Machine
"$PY" - "$onion" <<'PY' || { echo "No pude guardar la dirección .onion en nube_conexion.json"; exit 1; }
import json, os, sys
from pathlib import Path
ruta = Path("nube_conexion.json")
if not ruta.exists():
    sys.exit("Esta Mac no está vinculada con tu nube (falta nube_conexion.json): corre RECONECTAR_MAC.command")
datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
datos["url_tor"] = "http://" + sys.argv[1]
tmp = ruta.with_name(ruta.name + ".tmp")
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    f.write(json.dumps(datos))
os.replace(tmp, ruta)
PY
echo "Listo: tu nube ya tiene su dirección .onion (Tor $version) y esta Mac su llave."
echo "Tu dirección .onion: $onion"
echo "Para que esta Mac le hable por Tor: brew install tor (si no lo tienes) y luego bash TOR_MAC.command prender"
