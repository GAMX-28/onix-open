#!/bin/bash
# (Mac) Vuelve a crear en Oracle la máquina de tu nube con SU DISCO de siempre, e insiste hasta que Oracle tenga lugar.
#
# Para qué: el 6 dic 2026 se acabó la prueba gratis de Oracle y Oracle quitó la máquina de la nube (era de paga). El
# disco «onix-nube (Boot Volume)» se quedó, con todo: cuentas, mensajes, llaves de Tailscale y del .onion. Para revivir
# la nube basta una máquina gratis (VM.Standard.A1.Flex, 2 OCPU y 12 GB) que arranque con ese disco, pero Oracle
# contesta «Out of capacity» cuando no tiene A1 libres para cuentas gratis, a veces por horas. Esto lo pide cada rato.
#
# Antes (una vez): brew install oci-cli, y tu llave de API en ~/.oci/config (docs/FALLAS_Y_ARREGLOS.md, «Oracle quitó
# la máquina de la nube»). Aquí no va ninguna llave ni dirección: todo se lee de tu cuenta.
#
#   bash nube/REVIVIR_EN_ORACLE.command            insiste cada 90 s hasta que quede
#   CADA=300 bash nube/REVIVIR_EN_ORACLE.command   cada 5 minutos
#   OCPUS=1 MEMORIA=6 bash nube/REVIVIR_EN_ORACLE.command   una más chica
NOMBRE="${NOMBRE:-onix-nube}"
DISCO="${DISCO:-onix-nube (Boot Volume)}"
FORMA="${FORMA:-VM.Standard.A1.Flex}"
OCPUS="${OCPUS:-2}"                      # 2 y 12 es lo que cabe en lo gratis de Oracle; más ya se cobra
MEMORIA="${MEMORIA:-12}"
CADA="${CADA:-90}"                       # segundos entre intentos
CONFIG="${OCI_CONFIG:-$HOME/.oci/config}"

hora() { date "+%H:%M:%S"; }
avisar() {                               # un aviso de la Mac, si se puede (SIN_AVISO=1 lo calla: las pruebas)
  [ -n "${SIN_AVISO:-}" ] && return 0
  command -v osascript >/dev/null 2>&1 && osascript -e "display notification \"$1\" with title \"Ónix: tu nube\" sound name \"Glass\"" >/dev/null 2>&1
  return 0
}

OCI="$(command -v oci || true)"
if [ -z "$OCI" ]; then echo "Falta la herramienta de Oracle. Instálala con:  brew install oci-cli"; exit 1; fi
if [ ! -f "$CONFIG" ]; then
  echo "Falta $CONFIG (tu llave de API de Oracle). Los pasos están en docs/FALLAS_Y_ARREGLOS.md."
  exit 1
fi
CUENTA="$(sed -n 's/^[[:space:]]*tenancy[[:space:]]*=[[:space:]]*//p' "$CONFIG" | head -1 | tr -d '[:space:]')"
if [ -z "$CUENTA" ]; then echo "En $CONFIG no viene el renglón «tenancy=»."; exit 1; fi

pedir() { "$OCI" --config-file "$CONFIG" "$@"; }

echo "$(hora) Reviso tu cuenta de Oracle..."
ZONA="${ZONA:-$(pedir iam availability-domain list --compartment-id "$CUENTA" --query 'data[0].name' --raw-output 2>/tmp/onix_oci_err)}"
if [ -z "$ZONA" ] || [ "$ZONA" = "None" ]; then
  echo "No pude entrar a tu cuenta de Oracle con esa llave:"; tail -5 /tmp/onix_oci_err; exit 1
fi

# si ya hay una máquina con ese nombre, no se crea otra (dos máquinas ya no caben en lo gratis)
YA="$(pedir compute instance list --compartment-id "$CUENTA" --display-name "$NOMBRE" --all \
      --query "data[?\"lifecycle-state\"!='TERMINATED' && \"lifecycle-state\"!='TERMINATING'] | [0].\"lifecycle-state\"" --raw-output 2>/dev/null)"
if [ -n "$YA" ] && [ "$YA" != "None" ]; then
  echo "Ya hay una máquina «${NOMBRE}» en tu cuenta (estado: $YA). No creo otra."
  exit 0
fi

ID_DISCO="$(pedir bv boot-volume list --compartment-id "$CUENTA" --availability-domain "$ZONA" --all \
            --query "data[?\"display-name\"=='$DISCO' && \"lifecycle-state\"=='AVAILABLE'] | [0].id" --raw-output 2>/dev/null)"
if [ -z "$ID_DISCO" ] || [ "$ID_DISCO" = "None" ]; then
  echo "No encuentro el disco «${DISCO}» libre en $ZONA. Revísalo en Storage › Block Storage › Boot Volumes."
  echo "Si se llama distinto:  DISCO=\"su nombre\" bash $0"
  exit 1
fi

if [ -z "${SUBRED:-}" ]; then
  CUANTAS="$(pedir network subnet list --compartment-id "$CUENTA" --all --query 'length(data)' --raw-output 2>/dev/null)"
  if [ "$CUANTAS" != "1" ]; then
    echo "Tu cuenta tiene ${CUANTAS:-0} subredes y no sé cuál usar. Pásame su OCID:  SUBRED=ocid1.subnet... bash $0"
    exit 1
  fi
  SUBRED="$(pedir network subnet list --compartment-id "$CUENTA" --all --query 'data[0].id' --raw-output 2>/dev/null)"
fi

echo "$(hora) Disco «${DISCO}» encontrado. Pido una $FORMA de $OCPUS OCPU y $MEMORIA GB en $ZONA cada $CADA s."
echo "         Déjalo abierto; se detiene solo cuando la máquina quede. Para pararlo: Ctrl+C."
# que la Mac no se duerma mientras insiste
[ -z "${SIN_AVISO:-}" ] && command -v caffeinate >/dev/null 2>&1 && caffeinate -i -w $$ &

INTENTO=0
while true; do
  INTENTO=$((INTENTO + 1))
  SALIDA="$(pedir compute instance launch --compartment-id "$CUENTA" --availability-domain "$ZONA" \
            --display-name "$NOMBRE" --shape "$FORMA" --shape-config "{\"ocpus\": $OCPUS, \"memoryInGBs\": $MEMORIA}" \
            --source-boot-volume-id "$ID_DISCO" --subnet-id "$SUBRED" --assign-public-ip true \
            --query 'data.id' --raw-output 2>&1)"
  CODIGO=$?
  if [ $CODIGO -eq 0 ] && printf '%s' "$SALIDA" | grep -q "ocid1.instance"; then
    echo "$(hora) ¡Quedó! Oracle ya creó la máquina (intento $INTENTO). Tarda unos 3 minutos en prender."
    avisar "Oracle ya creó la máquina. En unos minutos tu nube vuelve."
    echo
    echo "Cuando prenda, revisa que tu nube ya contesta y sube lo pendiente:"
    echo "  cd ~/dev/onix"
    echo "  /Applications/Tailscale.app/Contents/MacOS/Tailscale status | grep onix-nube"
    echo "  bash nube/SUBIR_A_NUBE.command"
    exit 0
  fi
  if printf '%s' "$SALIDA" | grep -qi "out of host capacity\|out of capacity"; then
    echo "$(hora) Intento $INTENTO: Oracle no tiene lugar todavía. Vuelvo a pedir en $CADA s."
    sleep "$CADA"
  elif printf '%s' "$SALIDA" | grep -qi "TooManyRequests\|\"status\": 429"; then
    echo "$(hora) Intento $INTENTO: Oracle pide ir más despacio. Espero $((CADA * 3)) s."
    sleep $((CADA * 3))
  elif printf '%s' "$SALIDA" | grep -qi "timed out\|timeout\|connection\|ServiceUnavailable\|\"status\": 50[234]"; then
    echo "$(hora) Intento $INTENTO: no contestó Oracle (red o servicio). Vuelvo a pedir en $CADA s."
    sleep "$CADA"
  else                                   # otro error (límites, permisos, datos): insistir no lo arregla
    echo "$(hora) Oracle contestó otra cosa y aquí me detengo:"
    printf '%s\n' "$SALIDA" | tail -12
    avisar "Se detuvo el reintento: Oracle contestó un error distinto."
    exit 1
  fi
done
