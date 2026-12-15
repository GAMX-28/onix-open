#!/bin/bash
# Vuelve a conectar esta Mac con tu nube cuando perdió su conexión: en Tus compus sale «Apagada» aunque esté prendida.
# No reinstala nada. En la app: Ajustes › Tus compus › Agregar › Mac, copia cualquiera de los comandos que salen ahí
# y pégalo cuando lo pida: de ahí se toman la dirección de tu nube y el código (6 números, sirve una vez).
#
#   bash RECONECTAR_MAC.command
cd "$(dirname "$0")" || exit 1
linea="$*"
if [ -z "$linea" ]; then
  echo "En el cel: Ajustes › Tus compus › Agregar › Mac. Copia cualquiera de los comandos que salen ahí."
  printf "Pégalo aquí y dale Enter: "
  IFS= read -r linea
fi
dir=$(printf '%s' "$linea" | grep -oE 'https://[A-Za-z0-9.-]+' | grep -v '^https://github\.com$' | tail -n 1)
codigo=$(printf '%s' "$linea" | grep -oE '(^|[^0-9])[0-9]{6}([^0-9]|$)' | grep -oE '[0-9]{6}' | tail -n 1)
if [ -z "$dir" ] || [ -z "$codigo" ]; then
  echo "No encontré la dirección de tu nube y el código en lo que pegaste. Copia otra vez el comando de la app."
  exit 1
fi
echo "Conectando con ${dir}..."
exec bash ./VINCULAR_COMPU.command "$dir" "$codigo"
