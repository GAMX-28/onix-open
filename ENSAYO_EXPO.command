#!/bin/bash
# Ensayo de la expo: mide cuánto tarda Ónix con las frases de la demo (Ónix tiene que estar abierto en esta Mac).
#   bash ENSAYO_EXPO.command            solo las que no hacen nada
#   bash ENSAYO_EXPO.command --todo     también las demás, preguntando antes de cada una
#   bash ENSAYO_EXPO.command --veces 2  cada frase dos veces (la segunda ya con la caché caliente)
cd "$(dirname "$0")"
PY=python3
[ -x .venv/bin/python3 ] && PY=.venv/bin/python3
"$PY" pruebas/ensayo_expo.py "$@"
echo
read -n 1 -s -r -p "Listo. Aprieta una tecla para cerrar."
echo
