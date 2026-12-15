#!/usr/bin/env bash
# Abre tu nube a internet con el túnel de Cloudflare, para que tu cel y tus compus entren por https://tu-dominio
# sin instalar nada. El túnel sale de tu servidor hacia Cloudflare: no se abre ningún puerto en Oracle.
#
#     bash ~/onix/nube/publicar_cloudflare.sh onix.tu-dominio.com
#
# Antes: tu dominio tiene que estar en tu cuenta de Cloudflare (guía 2, paso 2).
# Lo que hace:
#   1. Instala cloudflared (del repositorio oficial de Cloudflare) y qrencode.
#   2. Te pide autorizar el túnel en tu cuenta de Cloudflare (abres un link en tu compu y escoges tu dominio).
#   3. Crea el túnel «onix», apunta tu dirección a él y lo deja como servicio.
#   4. Le dice a tu nube cuál es su dirección pública.
# Se puede volver a correr: lo que ya está no se repite.
set -euo pipefail

HOST="${1:-}"
if ! [[ "$HOST" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]]; then
  echo "Uso: bash $0 onix.tu-dominio.com   (la dirección con la que vas a abrir tu Ónix)"
  exit 1
fi
PANEL=/opt/onix-nube
PUERTO="${ONIX_PUERTO:-8780}"
TUNEL="${TUNEL:-onix}"

echo "== 1/4 cloudflared"
if ! command -v cloudflared >/dev/null; then
  sudo mkdir -p --mode=0755 /usr/share/keyrings
  curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg | sudo tee /usr/share/keyrings/cloudflare-main.gpg >/dev/null
  echo "deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main" \
    | sudo tee /etc/apt/sources.list.d/cloudflared.list >/dev/null
  sudo apt-get update -qq
fi
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq cloudflared qrencode >/dev/null

echo "== 2/4 Tu cuenta de Cloudflare"
if [ ! -f "$HOME/.cloudflared/cert.pem" ]; then
  echo "Abre el link que sale abajo en tu compu, entra a Cloudflare y escoge tu dominio:"
  cloudflared tunnel login
fi

echo "== 3/4 El túnel «$TUNEL» hacia $HOST"
id_del_tunel() {
  { cloudflared tunnel list --output json 2>/dev/null || echo "[]"; } | python3 -c "
import json, sys
try:
    lista = json.load(sys.stdin) or []
except ValueError:
    lista = []
print(next((t.get('id', '') for t in lista if t.get('name') == '$TUNEL'), ''))" || true
}
ID="$(id_del_tunel)"
if [ -z "$ID" ]; then
  cloudflared tunnel create "$TUNEL" >/dev/null
  ID="$(id_del_tunel)"
fi
[ -n "$ID" ] || { echo "No se pudo crear el túnel. Revisa que tu dominio esté en tu cuenta de Cloudflare."; exit 1; }
cloudflared tunnel route dns --overwrite-dns "$TUNEL" "$HOST" >/dev/null 2>&1 \
  || cloudflared tunnel route dns "$TUNEL" "$HOST" >/dev/null 2>&1 || true
sudo mkdir -p /etc/cloudflared
sudo install -m 600 "$HOME/.cloudflared/$ID.json" "/etc/cloudflared/$ID.json"
sudo tee /etc/cloudflared/config.yml >/dev/null <<EOF
tunnel: $ID
credentials-file: /etc/cloudflared/$ID.json
ingress:
  - hostname: $HOST
    service: http://127.0.0.1:$PUERTO
  - service: http_status:404
EOF
if systemctl list-unit-files cloudflared.service >/dev/null 2>&1 && systemctl cat cloudflared >/dev/null 2>&1; then
  sudo systemctl restart cloudflared
else
  sudo cloudflared service install >/dev/null
fi

echo "== 4/4 Tu nube ya sabe su dirección"
sudo -u onix python3 - "$PANEL/nube.json" "https://$HOST" <<'PY'
import json, os, sys
ruta, url = sys.argv[1], sys.argv[2]
cfg = json.load(open(ruta, encoding="utf-8")) if os.path.exists(ruta) else {}
cfg["url_publica"] = url
tmp = ruta + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
os.chmod(tmp, 0o600)
os.replace(tmp, ruta)
PY
sudo systemctl restart onix-nube
sleep 3
echo
if curl -fsS --max-time 15 "https://$HOST/salud" >/dev/null 2>&1; then
  echo "Listo: tu Ónix ya abre en https://$HOST"
else
  echo "El túnel quedó puesto. Si https://$HOST todavía no abre, espera un par de minutos (el DNS tarda)."
fi
echo
echo "Último paso, para poder entrar desde internet: activa tu app autenticadora."
echo "  sudo -u onix python3 $PANEL/totp.py activar && sudo systemctl restart onix-nube"
