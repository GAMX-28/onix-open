#!/bin/bash
# (Mac) Certificado HTTPS de HARICA («SSL DV Onion») para el .onion de tu nube, con el método «Onion CSR».
# Todo pasa en el servidor por SSH: la llave del .onion (hs_ed25519_secret_key) nunca sale de ahí ni se enseña, y la
# llave TLS del certificado (ECDSA P-256) se crea allá mismo y tampoco sale. Lo único que llega a esta Mac son los dos
# CSR, que son públicos (se pegan en HARICA).
#
#   bash CSR_ONION.command                     1) instala lo que falte, crea la llave TLS y su CSR (y te pregunta el
#                                                 nonce si ya lo tienes)
#   bash CSR_ONION.command <NONCE>             2) con el nonce que da HARICA en «Onion CSR»: el CSR de validación,
#                                                 firmado con la llave del .onion (y otra vez el CSR TLS)
#   bash CSR_ONION.command instalar <archivo>  3) sube el certificado que bajaste de HARICA y lo deja junto a la llave
#   bash CSR_ONION.command estado              qué hay en el servidor (sin secretos)
#   bash CSR_ONION.command limpiar             quita ruby/gcc si este script los instaló
#
# Se puede correr las veces que quieras: si la llave TLS ya existe la reusa (nunca la cambia sola).
# Otro servidor:  SERVIDOR=usuario@ip bash CSR_ONION.command ...
#
# En el servidor queda:
#   /etc/onix/onion-tls/                 root:ubuntu 0750
#     onion-tls.key                      root:ubuntu 0640  (la llave TLS; la lee el panel, que corre como ubuntu)
#     onion-tls.csr                      0644  CSR del certificado (CN y SAN = tu .onion)
#     onion-validacion.csr               0644  CSR «Onion CSR» de la última corrida con nonce
#     onion-tls.crt / .chain.pem / .fullchain.pem   0644  lo que deja «instalar»
# La herramienta de HARICA (github.com/HARICA-official/onion-csr, fijada a un commit revisado) se baja y se compila
# en una carpeta temporal que se borra al terminar. Lo de sistema (ruby, ruby-ffi, gcc, libc6-dev, git) va por apt.
set -euo pipefail

HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
GUARDAR="$AQUI/csr_onion"
SSH_OPTS=(-o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4)

falla() { printf '\nNo se pudo: %s\n' "$*" >&2; exit 1; }

uso() {
  sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
}

# ---------------------------------------------------------------------------------------------------------------
# Lo que corre en el servidor (bash de Ubuntu). Mensajes para ti: stderr. Lo que lee esta Mac: stdout, entre marcas.
# ---------------------------------------------------------------------------------------------------------------
script_remoto() {
cat <<'REMOTO'
#!/bin/bash
set -euo pipefail
umask 077
export LC_ALL=C

MODO="${1:-}"
ARG="${2:-}"

HS_DIR="/var/lib/tor/onix"
TLS_DIR="/etc/onix/onion-tls"
USUARIO_PANEL="ubuntu"
GRUPO_PANEL="ubuntu"
LLAVE="$TLS_DIR/onion-tls.key"
CSR_TLS="$TLS_DIR/onion-tls.csr"
CSR_VAL="$TLS_DIR/onion-validacion.csr"
CERT="$TLS_DIR/onion-tls.crt"
CADENA="$TLS_DIR/onion-tls.chain.pem"
COMPLETA="$TLS_DIR/onion-tls.fullchain.pem"
PAQ_REG="$TLS_DIR/.paquetes-instalados-por-csr"
CA_SISTEMA="/etc/ssl/certs/ca-certificates.crt"

# La herramienta oficial de HARICA, fijada al commit que se revisó (2024-03-19) y a su submódulo ed25519 (orlp).
REPO_URL="https://github.com/HARICA-official/onion-csr.git"
REPO_COMMIT="353861eb0568a849915fa80a1f2c84dae8835bae"
ED25519_COMMIT="7fa6712ef5d581a6981ec2b08ee623314cd1d1c4"
SHA_ONION_CSR_RB="bf829efd4904e16344cb6dd8e6d6dafe4417a9f5bee25cc2116b597c650908b6"
SHA_ED25519_RB="9a566cb365ac99a9e5048218f060a032629fea18a2d7239f96e43fbecd69e8a7"
PAQUETES="ruby ruby-ffi gcc libc6-dev git ca-certificates"
PAQUETES_QUITABLES="ruby ruby-ffi gcc libc6-dev"

msg() { printf '%s\n' "$*" >&2; }
falla() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
S() { sudo -n "$@"; }
hex() { od -An -tx1 -v | tr -d ' \n'; }
huella_der() { sha256sum | cut -d' ' -f1; }
der_len() {   # largo ASN.1 DER en hex
  local n=$1
  if [ "$n" -lt 128 ]; then printf '%02x' "$n"
  elif [ "$n" -lt 256 ]; then printf '81%02x' "$n"
  else printf '82%04x' "$n"; fi
}
mostrar() { printf '=== %s ===\n' "$1"; S cat "$2"; printf '=== FIN %s ===\n' "$1"; }

revisar_base() {
  S true 2>/dev/null || falla "tu usuario ($(id -un)) necesita sudo sin contraseña en este servidor."
  local c
  for c in openssl od base32 runuser sha256sum; do
    command -v "$c" >/dev/null || falla "falta el comando $c en el servidor"
  done
  S test -d "$HS_DIR" || falla "no existe $HS_DIR (¿ya corriste nube/PRENDER_TOR.command?)"
  S test -s "$HS_DIR/hostname" || falla "no existe $HS_DIR/hostname (¿tor ya arrancó el servicio?)"
  ONION=$(S cat "$HS_DIR/hostname" | tr -d '[:space:]')
  [[ "$ONION" =~ ^[a-z2-7]{56}\.onion$ ]] || falla "$HS_DIR/hostname no trae una dirección .onion v3"
  # la dirección tiene que salir de la llave pública del servicio (y ser versión 3)
  local crudo pub_arch
  crudo=$(printf '%s' "${ONION%.onion}" | tr 'a-z' 'A-Z' | base32 -d 2>/dev/null | hex) || crudo=""
  { [ "${#crudo}" -eq 70 ] && [ "${crudo:68:2}" = "03" ]; } || falla "la dirección .onion no se pudo leer como v3"
  PUB_ONION="${crudo:0:64}"
  pub_arch=$(S tail -c 32 "$HS_DIR/hs_ed25519_public_key" | hex)
  [ "$PUB_ONION" = "$pub_arch" ] || falla "hostname y hs_ed25519_public_key no coinciden en $HS_DIR"
  # solo el tamaño y el encabezado de texto del archivo secreto (nada de la llave)
  [ "$(S stat -c %s "$HS_DIR/hs_ed25519_secret_key")" = "96" ] \
    || falla "hs_ed25519_secret_key no tiene el formato de Tor (96 bytes)"
  [ "$(S head -c 29 "$HS_DIR/hs_ed25519_secret_key")" = "== ed25519v1-secret: type0 ==" ] \
    || falla "hs_ed25519_secret_key no tiene el encabezado de Tor"
  printf 'ONION=%s\n' "$ONION"
}

pub_llave() { S openssl pkey -in "$LLAVE" -pubout -outform DER 2>/dev/null | huella_der; }

csr_tls_bueno() {
  local f="$1" out pub
  S test -s "$f" || return 1
  out=$(S openssl req -in "$f" -noout -verify 2>&1) || return 1
  [[ "$out" == *"verify OK"* ]] || return 1
  pub=$(S openssl req -in "$f" -noout -pubkey 2>/dev/null | openssl pkey -pubin -outform DER 2>/dev/null | huella_der)
  [ "$pub" = "$(pub_llave)" ] || return 1
  [ "$(S openssl req -in "$f" -noout -text 2>/dev/null | grep -o 'DNS:[^, ]*')" = "DNS:$ONION" ]
}

preparar_tls() {
  getent group "$GRUPO_PANEL" >/dev/null || falla "no existe el grupo $GRUPO_PANEL"
  if ! S test -d /etc/onix; then S install -d -m 0755 -o root -g root /etc/onix; fi
  S install -d -m 0750 -o root -g "$GRUPO_PANEL" "$TLS_DIR"
  S chown root:"$GRUPO_PANEL" "$TLS_DIR"
  S chmod 0750 "$TLS_DIR"
  S find "$TLS_DIR" -maxdepth 1 -name '.tmp.*' -type f -delete   # restos de una corrida que se cortó

  local info t
  if S test -e "$LLAVE"; then
    info=$(S openssl pkey -in "$LLAVE" -noout -text_pub 2>/dev/null) || falla "$LLAVE existe pero no se puede leer como llave"
    [[ "$info" == *prime256v1* ]] \
      || falla "$LLAVE existe pero no es ECDSA P-256: no se toca. Si quieres una nueva, muévela tú a otro lado y vuelve a correr."
    msg "Llave TLS: ya existía, se reusa ($LLAVE)."
  else
    t=$(S mktemp "$TLS_DIR/.tmp.XXXXXX")
    if ! S openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -pkeyopt ec_param_enc:named_curve \
        -out "$t" 2>/dev/null; then
      S rm -f "$t"
      falla "openssl no pudo crear la llave TLS"
    fi
    S chown root:"$GRUPO_PANEL" "$t"
    S chmod 0640 "$t"
    S mv -f "$t" "$LLAVE"
    msg "Llave TLS nueva: $LLAVE (ECDSA P-256, root:$GRUPO_PANEL 0640). No sale del servidor."
  fi
  S chown root:"$GRUPO_PANEL" "$LLAVE"
  S chmod 0640 "$LLAVE"

  if csr_tls_bueno "$CSR_TLS"; then
    msg "CSR TLS: ya estaba y corresponde a la llave ($CSR_TLS)."
  else
    t=$(S mktemp "$TLS_DIR/.tmp.XXXXXX")
    if ! S openssl req -new -sha256 -key "$LLAVE" -subj "/CN=$ONION" -addext "subjectAltName=DNS:$ONION" \
        -out "$t" 2>/dev/null; then
      S rm -f "$t"
      falla "openssl no pudo crear el CSR TLS"
    fi
    S chown root:root "$t"
    S chmod 0644 "$t"
    S mv -f "$t" "$CSR_TLS"
    csr_tls_bueno "$CSR_TLS" || falla "el CSR TLS salió mal (no corresponde a la llave o al .onion)"
    msg "CSR TLS nuevo: $CSR_TLS"
  fi

  if ! S runuser -u "$USUARIO_PANEL" -- test -r "$LLAVE"; then
    msg "OJO: el usuario $USUARIO_PANEL no puede leer $LLAVE (revisa que /etc/onix tenga al menos permiso x para otros)."
  fi
}

validar_nonce() {
  NONCE=$(printf '%s' "$1" | tr -d ' :\t\r\n' | tr 'A-Z' 'a-z')
  NONCE="${NONCE#0x}"
  [[ "$NONCE" =~ ^[0-9a-f]+$ ]] || falla "el nonce tiene que ser hexadecimal (0-9 y a-f)"
  [ $(( ${#NONCE} % 2 )) -eq 0 ] || falla "el nonce tiene un número impar de caracteres hex: ¿se cortó al copiarlo?"
  { [ "${#NONCE}" -ge 16 ] && [ "${#NONCE}" -le 512 ]; } || falla "el nonce mide ${#NONCE} caracteres hex (se esperan 16 a 512)"
}

instalar_paquetes() {
  local p faltan=""
  for p in $PAQUETES; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q "install ok installed" || faltan="$faltan $p"
  done
  [ -z "$faltan" ] && return 0
  msg "Instalando lo que necesita la herramienta de HARICA:$faltan (puede tardar un minuto)..."
  S env DEBIAN_FRONTEND=noninteractive apt-get update -qq </dev/null >/dev/null || falla "apt-get update falló"
  # shellcheck disable=SC2086
  S env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $faltan </dev/null >/dev/null \
    || falla "apt-get no pudo instalar:$faltan"
  # shellcheck disable=SC2086
  printf '%s\n' $faltan | S tee -a "$PAQ_REG" >/dev/null   # para «limpiar»
}

csr_val_bueno() {
  local f="$1" out pub der n oct set_
  grep -q -- '-----BEGIN CERTIFICATE REQUEST-----' "$f" || { msg "la herramienta no regresó un CSR"; return 1; }
  out=$(openssl req -in "$f" -noout -verify 2>&1) || { msg "la firma ed25519 del CSR no verifica"; return 1; }
  [[ "$out" == *"verify OK"* ]] || { msg "la firma ed25519 del CSR no verifica"; return 1; }
  pub=$(openssl req -in "$f" -noout -pubkey | openssl pkey -pubin -outform DER | tail -c 32 | hex)
  [ "$pub" = "$PUB_ONION" ] || { msg "el CSR no trae la llave pública de tu .onion"; return 1; }
  [ "$(openssl req -in "$f" -noout -text | grep -o 'DNS:[^, ]*')" = "DNS:$ONION" ] \
    || { msg "el CSR no trae tu .onion como nombre"; return 1; }
  der=$(sed -e '/-----/d' "$f" | base64 -d | hex)
  # caSigningNonce (2.23.140.41) = SET { OCTET STRING <tu nonce> }, exacto
  n=$(( ${#NONCE} / 2 ))
  oct="04$(der_len "$n")$NONCE"
  set_="31$(der_len $(( ${#oct} / 2 )))$oct"
  [[ "$der" == *"060467810c29$set_"* ]] || { msg "el CSR no trae tu nonce (caSigningNonce)"; return 1; }
  # applicantSigningNonce (2.23.140.42), lo pone la herramienta al azar
  [[ "$der" == *"060467810c2a31"* ]] || { msg "el CSR no trae el applicantSigningNonce"; return 1; }
}

generar_onion() {
  instalar_paquetes
  command -v /usr/bin/ruby >/dev/null || falla "no quedó /usr/bin/ruby"
  local tmp src csr
  tmp=$(mktemp -d /tmp/onix-onion-csr.XXXXXX)
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT
  chmod 0755 "$tmp"
  src="$tmp/onion-csr"
  msg "Bajando la herramienta oficial de HARICA (commit ${REPO_COMMIT:0:7}) a una carpeta temporal..."
  git -c advice.detachedHead=false clone --quiet "$REPO_URL" "$src" </dev/null >/dev/null 2>&1 \
    || falla "no se pudo bajar $REPO_URL"
  git -C "$src" checkout --quiet --detach "$REPO_COMMIT" >/dev/null 2>&1 || falla "no existe el commit $REPO_COMMIT"
  [ "$(git -C "$src" rev-parse HEAD)" = "$REPO_COMMIT" ] || falla "el repo no quedó en el commit revisado"
  git -C "$src" submodule update --init --quiet </dev/null >/dev/null 2>&1 || falla "no se pudo bajar el submódulo ed25519"
  [ "$(git -C "$src/ed25519" rev-parse HEAD)" = "$ED25519_COMMIT" ] || falla "ed25519 no quedó en el commit revisado"
  [ "$(huella_der < "$src/onion-csr.rb")" = "$SHA_ONION_CSR_RB" ] || falla "onion-csr.rb no es el que se revisó"
  [ "$(huella_der < "$src/ed25519.rb")" = "$SHA_ED25519_RB" ] || falla "ed25519.rb no es el que se revisó"
  if ! (cd "$src" && gcc -O2 -shared -fPIC -o libed25519.so ed25519/src/*.c) >"$tmp/gcc.log" 2>&1; then
    cat "$tmp/gcc.log" >&2
    falla "gcc no pudo compilar ed25519"
  fi
  chmod -R a+rX "$tmp"   # debian-tor la tiene que leer (no escribir)

  msg "Firmando el CSR de validación con la llave del .onion (la lee el usuario debian-tor; no se copia ni se enseña)..."
  # onion-csr.rb carga ./ed25519.rb y ./libed25519.so desde la carpeta actual: por eso env -C
  csr=$(S runuser -u debian-tor -- env -C "$src" /usr/bin/ruby ./onion-csr.rb -n "$NONCE" -d "$HS_DIR") \
    || falla "la herramienta de HARICA falló (arriba está su error)"
  printf '%s\n' "$csr" > "$tmp/val.csr"
  csr_val_bueno "$tmp/val.csr" || falla "el CSR de validación salió mal: no lo pegues en HARICA"
  S install -m 0644 -o root -g root "$tmp/val.csr" "$CSR_VAL"
  msg "CSR de validación listo ($CSR_VAL): firma ed25519 revisada, trae tu .onion y tu nonce."
}

poner() {   # copia atómica a $TLS_DIR, 0644 (los certificados son públicos)
  local t
  t=$(S mktemp "$TLS_DIR/.tmp.XXXXXX")
  S cp "$1" "$t"
  S chown root:"$GRUPO_PANEL" "$t"
  S chmod 0644 "$t"
  S mv -f "$t" "$2"
}

instalar_cadena() {
  local f="$1" d tmp c hoja="" llave_pub actual usados sig cand emisor ocsp vence
  [[ "$f" =~ ^/tmp/onix-cadena\.[A-Za-z0-9]{6}/cadena\.pem$ ]] || falla "ruta inesperada: $f"
  d="${f%/cadena.pem}"
  { [ -O "$d" ] && [ -f "$f" ]; } || falla "no encuentro el archivo que subió la Mac"
  tmp=$(mktemp -d /tmp/onix-cadena-arma.XXXXXX)
  # shellcheck disable=SC2064
  trap "rm -rf '$d' '$tmp'" EXIT
  S test -s "$LLAVE" || falla "no hay llave TLS en el servidor: primero corre el script sin argumentos"

  awk -v d="$tmp" '
    /-----BEGIN CERTIFICATE-----/ { n++; o = sprintf("%s/c%02d.pem", d, n); f = 1 }
    f { print > o }
    /-----END CERTIFICATE-----/ { if (f) close(o); f = 0 }' "$f"
  ls "$tmp"/c*.pem >/dev/null 2>&1 || falla "el archivo no trae certificados"

  llave_pub=$(pub_llave)
  for c in "$tmp"/c*.pem; do
    openssl x509 -in "$c" -noout 2>/dev/null || falla "un certificado del archivo está dañado ($(basename "$c"))"
    if [ "$(openssl x509 -in "$c" -noout -pubkey | openssl pkey -pubin -outform DER | huella_der)" = "$llave_pub" ]; then
      hoja="$c"
    fi
  done
  [ -n "$hoja" ] || falla "ningún certificado del archivo es de la llave TLS de este servidor (¿es de otro CSR?)"

  # arma la cadena: hoja -> intermedios (las raíces autofirmadas no se sirven: el iPhone ya las trae)
  : > "$tmp/intermedios.pem"
  actual="$hoja"
  usados=" $hoja "
  for _ in 1 2 3 4 5; do   # a lo más 5 niveles
    emisor=$(openssl x509 -in "$actual" -noout -issuer_hash)
    [ "$emisor" = "$(openssl x509 -in "$actual" -noout -subject_hash)" ] && break
    sig=""
    for cand in "$tmp"/c*.pem; do
      case "$usados" in *" $cand "*) continue ;; esac
      [ "$(openssl x509 -in "$cand" -noout -subject_hash)" = "$emisor" ] || continue
      [ "$(openssl x509 -in "$cand" -noout -issuer_hash)" = "$emisor" ] && continue
      sig="$cand"
      break
    done
    [ -n "$sig" ] || break
    cat "$sig" >> "$tmp/intermedios.pem"
    usados="$usados$sig "
    actual="$sig"
  done
  [ -s "$tmp/intermedios.pem" ] || falla "el archivo solo trae tu certificado, sin el intermedio de HARICA. Baja el formato con la cadena completa (PEM bundle o PKCS#7) y vuelve a correr."

  if ! openssl verify -CAfile "$CA_SISTEMA" -untrusted "$tmp/intermedios.pem" -purpose sslserver \
      -verify_hostname "$ONION" "$hoja" >"$tmp/verify.log" 2>&1 || ! grep -q ': OK$' "$tmp/verify.log"; then
    cat "$tmp/verify.log" >&2
    falla "la cadena no verifica contra las raíces del sistema para $ONION"
  fi
  openssl x509 -in "$hoja" -noout -checkend 0 >/dev/null || falla "ese certificado ya venció"
  cat "$hoja" "$tmp/intermedios.pem" > "$tmp/completa.pem"

  if S test -f "$COMPLETA" && S cmp -s "$tmp/completa.pem" "$COMPLETA"; then
    msg "Ese certificado ya estaba instalado: no se cambió nada."
  else
    if S test -f "$COMPLETA"; then
      S cp -p "$COMPLETA" "$COMPLETA.antes-$(date -u +%Y%m%d%H%M%S)"
    fi
    poner "$hoja" "$CERT"
    poner "$tmp/intermedios.pem" "$CADENA"
    poner "$tmp/completa.pem" "$COMPLETA"
    msg "Certificado instalado en $TLS_DIR:"
    msg "  onion-tls.fullchain.pem  (tu certificado + intermedios: este es el que usa el servidor HTTPS)"
    msg "  onion-tls.crt / onion-tls.chain.pem  (por separado, por si algo los pide así)"
  fi
  vence=$(openssl x509 -in "$hoja" -noout -enddate | cut -d= -f2)
  msg "  Para:   $ONION"
  msg "  Emisor: $(openssl x509 -in "$hoja" -noout -issuer -nameopt oneline,-esc_msb | sed 's/^issuer= *//')"
  msg "  Vence:  $vence (renuévalo unas 3 semanas antes)"
  ocsp=$(openssl x509 -in "$hoja" -noout -ocsp_uri 2>/dev/null || true)
  if [ -n "$ocsp" ]; then
    msg "OJO: el certificado trae OCSP ($ocsp). Apaga el OCSP stapling en lo que sirva el HTTPS (PLAN.md): si no, el"
    msg "     servidor le pregunta a HARICA desde su IP real por el certificado de tu .onion."
  fi
  if systemctl is-active --quiet onix-onion-tls 2>/dev/null; then
    S systemctl restart onix-onion-tls && msg "onix-onion-tls (Caddy del .onion) reiniciado con el certificado nuevo."
  else
    msg "Falta que lo use el servidor HTTPS del .onion (PLAN.md, paso 4). Si va dentro del panel (opción A), reinicia el panel."
  fi
}

estado() {
  local info
  msg "Servicio onion: $ONION"
  if S test -d "$TLS_DIR"; then
    msg "Carpeta $TLS_DIR:"
    S ls -la "$TLS_DIR" >&2
  else
    msg "Todavía no existe $TLS_DIR (corre el script sin argumentos)."
  fi
  if S test -s "$LLAVE"; then
    info=$(S openssl pkey -in "$LLAVE" -noout -text_pub 2>/dev/null || true)
    if [[ "$info" == *prime256v1* ]]; then msg "Llave TLS: ECDSA P-256"; else msg "Llave TLS: tipo inesperado"; fi
  fi
  if S test -s "$CERT"; then
    msg "Certificado: vence $(openssl x509 -in "$CERT" -noout -enddate | cut -d= -f2)"
    if ! openssl x509 -in "$CERT" -noout -checkend $(( 21 * 86400 )) >/dev/null; then
      msg "  OJO: vence en menos de 3 semanas (o ya venció): toca renovar."
    fi
  else
    msg "Certificado: todavía no se instala."
  fi
  msg "torrc (líneas del servicio):"
  S grep -n -E '^[[:space:]]*HiddenService(Dir|Port)' /etc/tor/torrc >&2 || msg "  (ninguna)"
  if S test -s "$PAQ_REG"; then msg "Paquetes que puso este script: $(S sort -u "$PAQ_REG" | tr '\n' ' ')"; fi
}

limpiar() {
  S true 2>/dev/null || falla "tu usuario necesita sudo sin contraseña en este servidor."
  local quitar="" p
  if S test -s "$PAQ_REG"; then
    for p in $(S sort -u "$PAQ_REG"); do
      case " $PAQUETES_QUITABLES " in *" $p "*) quitar="$quitar $p" ;; esac
    done
  fi
  if [ -n "$quitar" ]; then
    msg "Quitando lo que instaló este script:$quitar"
    # shellcheck disable=SC2086
    S env DEBIAN_FRONTEND=noninteractive apt-get remove -y -qq $quitar </dev/null >/dev/null || falla "apt-get remove falló"
    msg "(Si quieres quitar también sus dependencias: sudo apt autoremove)"
  else
    msg "Este script no instaló ruby ni gcc (o ya se quitaron): no hay nada que quitar."
  fi
  S rm -f "$PAQ_REG"
  msg "La llave TLS, los CSR y el certificado se quedan en $TLS_DIR."
}

case "$MODO" in
  preparar) revisar_base; preparar_tls; mostrar CSR_TLS "$CSR_TLS" ;;
  onion)    validar_nonce "$ARG"; revisar_base; preparar_tls; generar_onion
            mostrar CSR_TLS "$CSR_TLS"; mostrar CSR_VAL "$CSR_VAL" ;;
  instalar) revisar_base; instalar_cadena "$ARG" ;;
  estado)   revisar_base; estado ;;
  limpiar)  limpiar ;;
  *)        falla "modo desconocido: $MODO" ;;
esac
REMOTO
}

# ---------------------------------------------------------------------------------------------------------------
# Lado Mac
# ---------------------------------------------------------------------------------------------------------------
remoto() {   # baja el script a un archivo temporal del servidor y lo corre ahí, sin nada en su entrada
  local args
  args=$(printf ' %q' "$@")
  script_remoto | ssh "${SSH_OPTS[@]}" "$SERVIDOR" \
    "s=\$(mktemp /tmp/onix-csr-onion.XXXXXX) && cat > \"\$s\" && bash \"\$s\"$args < /dev/null; r=\$?; rm -f \"\$s\"; exit \$r"
}

bloque() { awk -v m="$1" '$0 == "=== FIN " m " ===" { f = 0 } f { print } $0 == "=== " m " ===" { f = 1 }'; }

normalizar_nonce() {
  local n
  n=$(printf '%s' "$1" | tr -d ' :\t\r\n' | tr 'A-Z' 'a-z')
  printf '%s' "${n#0x}"
}

nonce_valido() {
  [[ "$1" =~ ^[0-9a-f]+$ ]] && [ $(( ${#1} % 2 )) -eq 0 ] && [ "${#1}" -ge 16 ] && [ "${#1}" -le 512 ]
}

onion_de() {
  local o
  o=$(printf '%s\n' "$1" | sed -n 's/^ONION=//p' | head -n 1)
  [[ "$o" =~ ^[a-z2-7]{56}\.onion$ ]] || falla "el servidor no regresó la dirección .onion"
  printf '%s' "$o"
}

guardar_y_mostrar() {   # $1 salida, $2 marca, $3 archivo, $4 título, $5 dónde va en HARICA
  local csr
  csr=$(printf '%s\n' "$1" | bloque "$2")
  [[ "$csr" == *"-----BEGIN CERTIFICATE REQUEST-----"* ]] || falla "no llegó el $4 desde el servidor"
  mkdir -p "$GUARDAR"
  printf '%s\n' "$csr" > "$GUARDAR/$3"
  printf '\n================================================================================\n'
  printf '%s\n' "$4"
  printf '%s\n' "$5"
  printf '(también quedó en %s)\n' "$GUARDAR/$3"
  printf -- '--------------------------------------------------------------------------------\n'
  printf '%s\n' "$csr"
  printf '================================================================================\n'
}

hacer_preparar() {
  local salida onion
  echo "Preparando en tu nube ($SERVIDOR) la llave TLS y el CSR del .onion..."
  salida=$(remoto preparar) || falla "el servidor no terminó (revisa Tailscale y que entres por SSH; arriba está el error)."
  onion=$(onion_de "$salida")
  echo "Tu .onion: $onion"
  guardar_y_mostrar "$salida" CSR_TLS onion-tls.csr \
    "1) CSR del certificado (llave TLS ECDSA P-256; la llave se quedó en el servidor)" \
    "   En HARICA: al pedir el certificado, la opción de enviar tu propio CSR (\"submit your .csr\"): pega esto."
}

hacer_onion() {
  local n salida onion
  n=$(normalizar_nonce "${1:-}")
  [ -n "$n" ] || falla "falta el nonce: bash CSR_ONION.command <NONCE>"
  nonce_valido "$n" || falla "ese nonce no es hex válido (0-9 y a-f, número par de caracteres, 16 a 512). La herramienta de HARICA lo pide en hex (su ejemplo: 4841524943413C336F6E696F6E73). Si HARICA te enseña otra cosa, no lo adivines: pregúntales."
  echo "Generando en tu nube ($SERVIDOR) el CSR de validación «Onion CSR» con tu nonce..."
  salida=$(remoto onion "$n") || falla "el servidor no terminó (arriba está el error)."
  onion=$(onion_de "$salida")
  echo "Tu .onion: $onion"
  guardar_y_mostrar "$salida" CSR_TLS onion-tls.csr \
    "1) CSR del certificado (el mismo de antes si ya lo habías mandado; la llave TLS no cambió)" \
    "   En HARICA: el CSR propio del pedido (si ya lo pegaste, no hace falta otra vez)."
  guardar_y_mostrar "$salida" CSR_VAL onion-validacion.csr \
    "2) CSR de validación «Onion CSR» (firmado con la llave del .onion, trae tu nonce)" \
    "   En HARICA: en la validación, método \"Onion CSR\": pega esto."
  if command -v pbcopy >/dev/null 2>&1; then
    printf '%s\n' "$salida" | bloque CSR_VAL | pbcopy
    echo "El CSR de validación (el 2) ya quedó copiado: nomás pégalo en HARICA."
  fi
}

a_pem() {   # PEM, PKCS#7 (PEM o DER) o un .cer/.crt en DER -> solo los certificados, en PEM
  local ent="$1" sal="$2" solo='/-----BEGIN CERTIFICATE-----/{f=1} f{print} /-----END CERTIFICATE-----/{f=0}'
  if grep -q -- 'PRIVATE KEY' "$ent"; then
    falla "ese archivo trae una llave privada: no se sube. Este flujo usa la llave que se creó en el servidor; baja de HARICA solo el certificado (PEM bundle o PKCS#7)."
  fi
  if grep -q -- '-----BEGIN CERTIFICATE-----' "$ent"; then
    tr -d '\r' < "$ent" | awk "$solo" > "$sal"
  elif grep -q -- '-----BEGIN PKCS7-----' "$ent"; then
    tr -d '\r' < "$ent" | openssl pkcs7 -print_certs 2>/dev/null | awk "$solo" > "$sal"
  elif openssl pkcs7 -inform DER -in "$ent" -print_certs >/dev/null 2>&1; then
    openssl pkcs7 -inform DER -in "$ent" -print_certs 2>/dev/null | awk "$solo" > "$sal"
  elif openssl x509 -inform DER -in "$ent" -noout >/dev/null 2>&1; then
    openssl x509 -inform DER -in "$ent" > "$sal"
  else
    return 1
  fi
  grep -q -- '-----BEGIN CERTIFICATE-----' "$sal"
}

hacer_instalar() {
  local archivo="${1:-}" tmp pem n rdir salida onion
  [ -n "$archivo" ] || falla "dime el archivo: bash CSR_ONION.command instalar ~/Downloads/<lo-que-bajaste-de-HARICA>"
  [ -f "$archivo" ] || falla "no encuentro $archivo"
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/onix-cadena.XXXXXX")
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT
  pem="$tmp/cadena.pem"
  a_pem "$archivo" "$pem" || falla "no entendí ese archivo (se aceptan PEM, PKCS#7 .p7b o un .cer/.crt)."
  n=$(grep -c -- '-----BEGIN CERTIFICATE-----' "$pem")
  echo "Subiendo $n certificado(s) a tu nube ($SERVIDOR)..."
  rdir=$(ssh "${SSH_OPTS[@]}" "$SERVIDOR" 'mktemp -d /tmp/onix-cadena.XXXXXX') || falla "no se pudo entrar al servidor."
  [[ "$rdir" =~ ^/tmp/onix-cadena\.[A-Za-z0-9]{6}$ ]] || falla "el servidor regresó una carpeta rara: $rdir"
  if ! scp -q "${SSH_OPTS[@]}" "$pem" "$SERVIDOR:$rdir/cadena.pem"; then
    ssh "${SSH_OPTS[@]}" "$SERVIDOR" "rm -rf '$rdir'" || true
    falla "scp no pudo subir el archivo."
  fi
  salida=$(remoto instalar "$rdir/cadena.pem") || falla "no se instaló (arriba está el porqué)."
  onion=$(onion_de "$salida")
  echo "Listo, en $onion ya está el certificado. Sigue PLAN.md, paso 4, para servir el HTTPS."
}

case "${1:-}" in
  -h|--help|ayuda)
    uso ;;
  "")
    hacer_preparar
    if [ -t 0 ]; then
      echo
      nonce=""
      read -r -p "¿Ya tienes el nonce de HARICA (método «Onion CSR»)? Pégalo y Enter, o nomás Enter para después: " nonce || nonce=""
      if [ -n "$nonce" ]; then hacer_onion "$nonce"; fi
    fi ;;
  preparar)
    hacer_preparar ;;
  instalar)
    hacer_instalar "${2:-}" ;;
  estado)
    remoto estado >/dev/null || falla "el servidor no contestó." ;;
  limpiar)
    remoto limpiar >/dev/null || falla "el servidor no contestó." ;;
  nonce)
    hacer_onion "${2:-}" ;;
  *)
    hacer_onion "$1" ;;
esac
