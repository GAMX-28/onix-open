#!/bin/bash
# Le carga el firmware al Pin por cable.
# Conecta el Pin a la Mac con su cable USB y dale doble clic a esto (o en la Terminal: bash SUBIR_AL_PIN.command).
#
# Reconoce cuál Pin es por su memoria: el armado a mano (placa ESP32-S3-Zero, 4 MB) o el de la protoboard (16 MB).
# Para escogerlo a mano: bash SUBIR_AL_PIN.command onix-zero   (o onix-proto-nuevo)
# Para borrarle antes todo lo guardado (el Wi-Fi viejo, lo que escogiste en Configuración) y que tome el Wi-Fi de
# include/config_local.h: bash SUBIR_AL_PIN.command limpio
cd "$(dirname "$0")/firmware" || exit 1
PIO="$(command -v pio || true)"
[ -z "$PIO" ] && [ -x "$HOME/.platformio/penv/bin/pio" ] && PIO="$HOME/.platformio/penv/bin/pio"
if [ -z "$PIO" ]; then echo "Falta PlatformIO: brew install platformio"; exit 1; fi
if [ ! -f include/config_local.h ]; then
  echo "Falta include/config_local.h (el Wi-Fi y la dirección de Ónix). Copia include/config_local.ejemplo.h con ese nombre y llénalo."
  exit 1
fi
PUERTO="$(ls /dev/cu.usbmodem* /dev/cu.wchusbserial* /dev/cu.usbserial* 2>/dev/null | head -1)"
if [ -z "$PUERTO" ]; then
  echo "No veo el Pin. Conéctalo por USB (con un cable que pase datos, no solo carga) y vuelve a intentar."
  echo "Si es la placa chiquita: mantén apretado BOOT, conecta el cable y suelta."
  exit 1
fi
LIMPIO=""; PLACA=""
for a in "$@"; do [ "$a" = "limpio" ] && LIMPIO=1 || PLACA="$a"; done
if [ -z "$PLACA" ]; then
  # la memoria de la placa dice cuál es
  PY="$HOME/.platformio/penv/bin/python"; ESPTOOL="$HOME/.platformio/packages/tool-esptoolpy/esptool.py"
  TAM=""
  if [ -x "$PY" ] && [ -f "$ESPTOOL" ]; then
    TAM="$("$PY" "$ESPTOOL" --port "$PUERTO" flash_id 2>/dev/null | sed -n 's/.*Detected flash size: *//p' | head -1)"
  fi
  case "$TAM" in
    4MB) PLACA="onix-zero" ;;
    16MB) PLACA="onix-proto-nuevo" ;;
    *)
      echo "No se pudo reconocer la placa. ¿Cuál Pin es?"
      echo "  1) El armado a mano (placa chiquita ESP32-S3-Zero)"
      echo "  2) El de la protoboard"
      read -r -p "Escribe 1 o 2: " CUAL
      [ "$CUAL" = "2" ] && PLACA="onix-proto-nuevo" || PLACA="onix-zero"
      ;;
  esac
fi
if [ -n "$LIMPIO" ]; then
  echo "Borrando lo guardado en el Pin..."
  "$PIO" run -e "$PLACA" -t erase --upload-port "$PUERTO" || { echo "No se pudo borrar. Revisa el cable y vuelve a intentar."; exit 1; }
  sleep 2
  PUERTO="$(ls /dev/cu.usbmodem* /dev/cu.wchusbserial* /dev/cu.usbserial* 2>/dev/null | head -1)"
fi
echo "Pin en $PUERTO, placa $PLACA. Compilando y cargando (la primera vez tarda unos minutos)..."
"$PIO" run -e "$PLACA" -t upload --upload-port "$PUERTO" && echo "" && echo "  Listo, el Pin se reinicia con lo nuevo."
