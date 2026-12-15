#!/usr/bin/env bash
# El túnel cifrado del Pin a tu nube (WireGuard), para que el Pin hable con tu nube cuando tu PC está apagada.
# Se corre en la nube con tu usuario (no con sudo), una vez; volver a correrlo no rompe nada:
#     bash ~/onix/nube/instalar_wireguard.sh            (o INSTALAR_TUNEL_PIN.bat desde tu PC)
# Lo que hace:
#   1. Instala WireGuard (wireguard-tools).
#   2. Hace la llave del servidor AQUÍ: la privada se queda en /etc/wireguard (solo root la lee) y no se imprime.
#      Copia el ayudante de root a /usr/local/sbin/onix-wg-pin (de root, no un enlace) y deja que tu usuario lo corra
#      con sudo solo así: «onix-wg-pin sincronizar» y «onix-wg-pin estado» (/etc/sudoers.d/onix-wg-pin).
#   3. Crea la interfaz wg-pin: 10.77.0.1/24 y UDP 51820. Cada Pin es un peer aparte con su IP 10.77.0.X/32.
#   4. Firewall: por wg-pin solo entra TCP 8766 a 10.77.0.1 (el puente del Pin); nada se reenvía desde ni hacia los
#      Pines (ni a internet, ni a tu Tailscale, ni entre ellos), y nadie de otra interfaz llega a 10.77.0.0/24. Abre
#      UDP 51820 solo en la interfaz pública. No prende el reenvío de paquetes (ip_forward). Si no lo puede guardar
#      para los reinicios, para y te avisa.
#   5. Guarda lo público (llave pública del servidor, IP:puerto pública y la red) en ~/.onix/wg.json para Ónix.
#   6. Te dice el único paso que falta, en la consola de Oracle.
# Quitar un Pin (si lo pierdes o te lo roban):
#     bash ~/onix/nube/instalar_wireguard.sh lista
#     bash ~/onix/nube/instalar_wireguard.sh quitar Onix-7F3A        (o QUITAR_PIN_NUBE.bat desde tu PC)
# Si la IP pública no sale bien:  ONIX_WG_IP=1.2.3.4 bash ~/onix/nube/instalar_wireguard.sh
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="${ONIX_WG_RAIZ:-}"                           # vacío de verdad; las pruebas lo apuntan a una carpeta de mentira
IFAZ=wg-pin
RED=10.77.0.0/24
IP_NUBE=10.77.0.1
PUERTO=51820
PUENTE="${ONIX_PUENTE_PUERTO:-8766}"
DIR="$RAIZ/etc/wireguard"
LLAVE="$DIR/$IFAZ.key"
CONF="$DIR/$IFAZ.conf"
PINES="$DIR/$IFAZ-pines.conf"
AYUDANTE_REAL=/usr/local/sbin/onix-wg-pin        # la ruta exacta que llama Ónix (nucleo/pin_nube.py)
AYUDANTE="$RAIZ$AYUDANTE_REAL"
SUDOERS="$RAIZ/etc/sudoers.d/onix-wg-pin"
REGLAS="$RAIZ/etc/iptables"
DATOS="$HOME/.onix"
PY=python3
[ -x "$HOME/onix/.venv/bin/python" ] && PY="$HOME/onix/.venv/bin/python"

case "${1:-}" in                                   # lista / quitar / sincronizar: los Pines dados de alta
  lista|quitar|sincronizar) exec "$PY" "$AQUI/pin_wg.py" "$@" ;;
  "") ;;
  *) echo "Uso: bash $0            (instalar o poner al día)"
     echo "     bash $0 lista | quitar <Pin o IP>"; exit 2 ;;
esac

if [ "$(id -u)" = 0 ]; then
  echo "Córrelo con tu usuario (ubuntu), sin sudo: él pide sudo solo para lo que lo necesita."
  exit 1
fi
YO="$(id -un)"

echo "== 1/6 WireGuard"
if ! command -v wg >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq wireguard-tools >/dev/null
fi
if ! command -v netfilter-persistent >/dev/null 2>&1; then    # para que el firewall sobreviva a los reinicios
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq iptables-persistent >/dev/null
fi

echo "== 2/6 La llave del servidor (se queda aquí, no se imprime) y el ayudante de root"
sudo install -d -m 700 -o root -g root "$DIR"
sudo sh -c "umask 077; [ -s '$LLAVE' ] || wg genkey > '$LLAVE'"
sudo chmod 600 "$LLAVE"
PUB_SERVIDOR="$(sudo sh -c "wg pubkey < '$LLAVE'")"
sudo sh -c "umask 077; [ -e '$PINES' ] || : > '$PINES'"
sudo chmod 600 "$PINES"
# el ayudante: una copia de root en /usr/local/sbin (lo que edites en ~/onix no cambia lo que corre root hasta que
# vuelvas a correr este script). Nunca un enlace.
COPIA="$(mktemp)"
sed 's/\r$//' "$AQUI/onix-wg-pin" > "$COPIA"
bash -n "$COPIA"
sudo install -d -m 755 -o root -g root "$(dirname "$AYUDANTE")"
if sudo test -L "$AYUDANTE"; then sudo rm -f "$AYUDANTE"; fi
sudo install -m 755 -o root -g root "$COPIA" "$AYUDANTE"
rm -f "$COPIA"
if sudo test -L "$AYUDANTE" || [ "$(sudo stat -c '%U:%G %a' "$AYUDANTE")" != "root:root 755" ]; then
  echo "El ayudante $AYUDANTE_REAL no quedó como archivo de root (755). No sigo."
  exit 1
fi
# sudo para tu usuario: solo ese ayudante y solo con esas dos órdenes
REGLA_SUDO="$(mktemp)"
cat > "$REGLA_SUDO" <<EOF
# Lo pone nube/instalar_wireguard.sh: Ónix ($YO) corre el ayudante del túnel del Pin solo así.
$YO ALL=(root) NOPASSWD: $AYUDANTE_REAL sincronizar, $AYUDANTE_REAL estado
EOF
if ! sudo visudo -cf "$REGLA_SUDO" >/dev/null; then
  rm -f "$REGLA_SUDO"
  echo "La regla de sudo para el ayudante salió mal (visudo no la aceptó). No sigo."
  exit 1
fi
sudo install -d -m 755 -o root -g root "$(dirname "$SUDOERS")"
sudo install -m 440 -o root -g root "$REGLA_SUDO" "$SUDOERS"
rm -f "$REGLA_SUDO"

echo "== 3/6 La interfaz $IFAZ ($IP_NUBE, UDP $PUERTO)"
NUEVA="$(mktemp)"
cat > "$NUEVA" <<EOF
# Túnel del Pin (Ónix). Lo escribe nube/instalar_wireguard.sh. La llave privada vive aparte en $LLAVE y los Pines
# (solo llaves públicas e IPs /32) en $PINES, que Ónix pone al día con $AYUDANTE_REAL.
[Interface]
Address = $IP_NUBE/24
ListenPort = $PUERTO
MTU = 1420
PostUp = wg set %i private-key $LLAVE
PostUp = test ! -s $PINES || wg addconf %i $PINES
EOF
CAMBIO=0
if ! sudo cmp -s "$NUEVA" "$CONF" 2>/dev/null; then
  sudo install -m 600 -o root -g root "$NUEVA" "$CONF"
  CAMBIO=1
fi
rm -f "$NUEVA"
sudo systemctl enable "wg-quick@$IFAZ" >/dev/null 2>&1
if ! ip link show "$IFAZ" >/dev/null 2>&1; then
  sudo systemctl start "wg-quick@$IFAZ"
elif [ "$CAMBIO" = 1 ]; then
  sudo systemctl restart "wg-quick@$IFAZ"         # los Pines se vuelven a conectar solos en unos segundos
fi
if [ "$(sysctl -n net.ipv4.ip_forward 2>/dev/null || echo 0)" = 1 ]; then
  echo "   Este servidor ya reenvía paquetes por otra cosa (p. ej. Tailscale). No lo toco: el firewall de abajo no deja"
  echo "   que nada pase desde ni hacia los Pines."
fi

echo "== 4/6 Firewall"
PUB_IF="$(ip -4 route show default | awk '{for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit }}')"
if [ -z "$PUB_IF" ]; then echo "No encontré la interfaz pública (la de la ruta por defecto). No cambié el firewall."; exit 1; fi
regla() {                                          # regla <tabla> <cadena> <regla...>: la pone hasta arriba si no está
  local tabla=$1 cadena=$2
  shift 2
  sudo iptables -t "$tabla" -C "$cadena" "$@" 2>/dev/null || sudo iptables -t "$tabla" -I "$cadena" 1 "$@"
}
cadena() {                                         # cadena <tabla> <nombre>: nueva o vacía
  sudo iptables -t "$1" -N "$2" 2>/dev/null || true
  sudo iptables -t "$1" -F "$2"
}
# a) raw PREROUTING (antes que todo, hasta antes de decidir a dónde va): a 10.77.0.0/24 solo se llega por wg-pin (o
#    desde esta misma máquina). Así nadie de otra interfaz (Tailscale incluido, aunque reacomode sus reglas al
#    reiniciar y aunque el servidor reenvíe paquetes) le habla a un Pin ni se hace pasar por uno.
cadena raw ONIX-WG-RAW
sudo iptables -t raw -A ONIX-WG-RAW -i "$IFAZ" -j RETURN
sudo iptables -t raw -A ONIX-WG-RAW -i lo -j RETURN
sudo iptables -t raw -A ONIX-WG-RAW -j DROP
regla raw PREROUTING -d "$RED" -j ONIX-WG-RAW
# b) mangle PREROUTING: de wg-pin solo sigue TCP a 10.77.0.1:8766 (más los avisos ICMP de esa conexión)
cadena mangle ONIX-WG-PIN
sudo iptables -t mangle -A ONIX-WG-PIN -d "$IP_NUBE/32" -p tcp --dport "$PUENTE" -j RETURN
sudo iptables -t mangle -A ONIX-WG-PIN -d "$IP_NUBE/32" -p icmp -m conntrack --ctstate RELATED -j RETURN
sudo iptables -t mangle -A ONIX-WG-PIN -j DROP
regla mangle PREROUTING -i "$IFAZ" -j ONIX-WG-PIN
# c) mangle FORWARD: nada se reenvía desde ni hacia wg-pin (Tailscale no toca mangle)
regla mangle FORWARD -i "$IFAZ" -j DROP
regla mangle FORWARD -o "$IFAZ" -j DROP
# d) filter INPUT: lo mismo, más las respuestas de lo que ya se abrió; lo demás que llegue por wg-pin se tira
cadena filter ONIX-WG-PIN
sudo iptables -A ONIX-WG-PIN -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
sudo iptables -A ONIX-WG-PIN -d "$IP_NUBE/32" -p tcp --dport "$PUENTE" -m conntrack --ctstate NEW -j ACCEPT
sudo iptables -A ONIX-WG-PIN -j DROP
regla filter INPUT -i "$IFAZ" -j ONIX-WG-PIN
cadena filter ONIX-WG-AJENO
sudo iptables -A ONIX-WG-AJENO -i lo -j RETURN
sudo iptables -A ONIX-WG-AJENO -j DROP
regla filter INPUT ! -i "$IFAZ" -d "$RED" -j ONIX-WG-AJENO
# e) filter FORWARD: lo mismo que mangle, por si acaso
regla filter FORWARD -i "$IFAZ" -j DROP
regla filter FORWARD -o "$IFAZ" -j DROP
# f) IPv6 por wg-pin: nada
for c in INPUT FORWARD; do
  sudo ip6tables -C "$c" -i "$IFAZ" -j DROP 2>/dev/null || sudo ip6tables -I "$c" 1 -i "$IFAZ" -j DROP
done
sudo ip6tables -C FORWARD -o "$IFAZ" -j DROP 2>/dev/null || sudo ip6tables -I FORWARD 1 -o "$IFAZ" -j DROP
# g) UDP 51820 solo en la interfaz pública (WireGuard no le contesta nada a quien no tenga una llave dada de alta)
regla filter INPUT -i "$PUB_IF" -p udp --dport "$PUERTO" -j ACCEPT
# h) que sobreviva a los reinicios: si no se pudo guardar, aquí se para (si no, al reiniciar quedaría abierto)
if ! sudo netfilter-persistent save >/dev/null 2>&1; then
  echo "No pude guardar el firewall para los reinicios (netfilter-persistent save falló). Revísalo y córrelo otra vez."
  exit 1
fi
for c in ONIX-WG-PIN ONIX-WG-RAW; do
  if ! sudo grep -q -- "$c" "$REGLAS/rules.v4" 2>/dev/null; then
    echo "El firewall guardado ($REGLAS/rules.v4) no trae $c. No sigo: revisa netfilter-persistent."
    exit 1
  fi
done
if ! sudo grep -q -- "$IFAZ" "$REGLAS/rules.v6" 2>/dev/null; then
  echo "El firewall de IPv6 guardado ($REGLAS/rules.v6) no trae $IFAZ. No sigo: revisa netfilter-persistent."
  exit 1
fi

echo "== 5/6 Lo público para Ónix ($DATOS/wg.json)"
IP_PUB="${ONIX_WG_IP:-}"
DE="la que pusiste en ONIX_WG_IP"
if [ -z "$IP_PUB" ]; then                         # Oracle: los datos de la máquina (si traen la IP pública)
  IP_PUB="$(curl -fsS -m 4 -H 'Authorization: Bearer Oracle' http://169.254.169.254/opc/v2/vnics/ 2>/dev/null | "$PY" -c '
import json, sys
try:
    v = json.load(sys.stdin)
except Exception:
    v = []
for x in (v if isinstance(v, list) else []):
    if isinstance(x, dict) and x.get("publicIp"):
        print(x["publicIp"])
        break
' 2>/dev/null || true)"
  DE="los datos de Oracle"
fi
if [ -z "$IP_PUB" ]; then                         # si no, preguntándole a internet cuál es
  IP_PUB="$(curl -4 -fsS -m 6 https://api.ipify.org 2>/dev/null || curl -4 -fsS -m 6 https://ifconfig.me 2>/dev/null || true)"
  DE="internet (api.ipify.org)"
fi
if ! "$PY" -c '
import ipaddress, sys
a = ipaddress.ip_address(sys.argv[1])
sys.exit(0 if a.version == 4 and a.is_global else 1)' "$IP_PUB" 2>/dev/null; then
  echo "No pude saber la IP pública de esta nube (salió «$IP_PUB»). Búscala en la consola de Oracle (Compute › Instances"
  echo "› tu máquina › Public IP) y córrelo así:  ONIX_WG_IP=<esa IP> bash $0"
  exit 1
fi
mkdir -p "$DATOS"
"$PY" - "$DATOS/wg.json" "$IP_PUB:$PUERTO" "$PUB_SERVIDOR" "$PUENTE" <<'EOF'
import json, os, sys, time
ruta, endpoint, pub, puente = sys.argv[1:5]
datos = {"interfaz": "wg-pin", "red": "10.77.0.0/24", "ip": "10.77.0.1", "puerto": 51820, "endpoint": endpoint,
         "server_pub": pub, "puerto_puente": int(puente), "actualizado": int(time.time())}
tmp = ruta + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(datos, f, indent=1)
os.chmod(tmp, 0o644)                               # solo trae cosas públicas
os.replace(tmp, ruta)
EOF
echo "   IP pública del túnel: $IP_PUB:$PUERTO (sacada de $DE)"
"$PY" "$AQUI/pin_wg.py" sincronizar || echo "   (no pude poner al día los Pines; se hace solo cuando Ónix arranque)"

echo "== 6/6 Revisión"
ip -br addr show "$IFAZ" || true
if sudo ss -ulpn | grep -q ":$PUERTO\b"; then echo "   WireGuard escucha en UDP $PUERTO"; else echo "   ¡Ojo! WireGuard no está escuchando en UDP $PUERTO"; fi
if sudo ss -tlnp | grep -Eq "(0\.0\.0\.0|\*|$IP_NUBE):$PUENTE\b"; then
  echo "   El puente del Pin ya escucha en $IP_NUBE:$PUENTE"
else
  echo "   El puente del Pin todavía no escucha en $IP_NUBE:$PUENTE: reinicia Ónix (sudo systemctl restart onix) o"
  echo "   sube la versión nueva con SUBIR_A_NUBE.bat; si ya está, lo abre solo en menos de un minuto."
fi
echo
echo "Listo: el túnel del Pin quedó en esta nube. La llave privada del servidor no salió de /etc/wireguard."
echo
echo "FALTA UN PASO, en la consola de Oracle (una sola vez):"
echo "  1. Entra a cloud.oracle.com › Networking › Virtual cloud networks › la red de esta máquina."
echo "  2. Security Lists › la «Default Security List» › Add Ingress Rules."
echo "  3. Source CIDR: 0.0.0.0/0 · IP Protocol: UDP · Destination Port Range: $PUERTO · Add Ingress Rules."
echo "  Nada más: no abras ningún otro puerto. Sin la llave de un Pin dado de alta, WireGuard no le contesta a nadie."
echo
echo "Recomendado: que la IP pública de esta máquina no cambie (si Oracle te da otra, los Pines fuera de casa no llegan"
echo "hasta que vuelvan a tu Wi-Fi). En la consola: Networking › IP Management › Reserved public IPs › Reserve, y luego"
echo "en tu máquina › Attached VNICs › IPv4 Addresses › Edit › «Reserved public IP». Después corre otra vez este script."
