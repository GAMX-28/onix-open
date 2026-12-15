#!/bin/bash
# (Mac) Instala Ónix Lite: doble clic, o en la Terminal «bash lite/INSTALAR_LITE.command».
# Se puede correr las veces que quieras. Hace tres cosas:
#   1. un Python aparte en lite/.venv con lo único que ocupa (lite/requisitos.txt). Si en esta carpeta ya está
#      Ónix instalado, usa su Python y no baja nada;
#   2. pone los hooks de Claude Code (con respaldo de ~/.claude/settings.json);
#   3. abre la isla.
# Para quitarlo: lite/QUITAR_LITE.command.
cd "$(dirname "$0")/.." || exit 1

if [ -x .venv/bin/python ] && .venv/bin/python -c "import PySide6.QtWebEngineWidgets" 2>/dev/null; then
  PY=".venv/bin/python"
  echo "Aquí ya está Ónix: Ónix Lite usa su Python."
else
  BASE="$(command -v python3 || true)"
  if [ -z "$BASE" ]; then
    echo "Falta Python 3. Instálalo desde https://www.python.org/downloads/ y vuelve a correr esto."
    exit 1
  fi
  if ! "$BASE" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "Tu Python es más viejo que el 3.9. Instala uno nuevo desde https://www.python.org/downloads/ y vuelve a correr esto."
    exit 1
  fi
  if [ ! -x lite/.venv/bin/python ]; then
    echo "Preparando el Python de Ónix Lite (una sola vez)…"
    "$BASE" -m venv lite/.venv || { echo "No se pudo crear lite/.venv."; exit 1; }
  fi
  PY="lite/.venv/bin/python"
  echo "Bajando lo que ocupa (unos cientos de MB la primera vez: es el Qt con el que se pinta la isla)…"
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r lite/requisitos.txt || { echo "No se pudo instalar lo de lite/requisitos.txt. Revisa tu internet y vuelve a correr esto."; exit 1; }
fi

"$PY" lite/instalar_hooks.py || exit 1
echo ""
bash lite/ABRIR_LITE.command
echo "Listo. La isla está arriba de tu pantalla y su icono en la barra de menús."
