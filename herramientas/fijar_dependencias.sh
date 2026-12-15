#!/usr/bin/env bash
# Rehace requirements.lock (PC/Mac) y nube/requirements-nube.lock con TODAS las dependencias, versión exacta y hash.
# Los instaladores instalan con «pip install --require-hashes -r <lock>»: si alguien publica una versión maliciosa de
# un paquete (como pasó con chalk/debug, Shai-Hulud o el SDK de dYdX), no entra sola, y un archivo cambiado no pasa.
#
#   bash herramientas/fijar_dependencias.sh
#
# Necesita uv (pip install uv). Las versiones de las dependencias de abajo se toman de herramientas/restricciones.txt
# (las que ya corren bien en la Mac), para no cambiar nada que funciona. Después: pip-audit sobre los dos locks.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "Falta uv: pip install uv"; exit 1; }
# un solo lock para Windows, Mac (y Linux): uv resuelve para todas las plataformas a la vez y deja los marcadores
uv pip compile requirements.txt --universal --python-version 3.12 --generate-hashes \
  -c herramientas/restricciones.txt --no-header --quiet -o requirements.lock
# la nube: Ubuntu 24.04 (Python 3.12), x86 o ARM
uv pip compile nube/requirements-nube.txt --universal --python-version 3.12 --generate-hashes \
  -c herramientas/restricciones.txt --no-header --quiet -o nube/requirements-nube.lock
echo "Listo: requirements.lock y nube/requirements-nube.lock"
if command -v pip-audit >/dev/null; then
  pip-audit --no-deps --disable-pip -r requirements.lock --progress-spinner off || true
  pip-audit --no-deps --disable-pip -r nube/requirements-nube.lock --progress-spinner off || true
fi
