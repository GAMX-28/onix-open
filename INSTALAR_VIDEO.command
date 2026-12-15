#!/bin/bash
# Herramientas para que Ónix edite videos como profesional (App › Proyectos):
# ffmpeg (con vid.stab, libass y VideoToolbox), faster-whisper, OpenCV, PySceneDetect, auto-editor,
# y lo que se usa sin internet: fuentes libres, modelo de ruido, detector de caras, LUTs y modelos de Whisper.
# Doble clic o: bash INSTALAR_VIDEO.command   (se puede correr las veces que sea)
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "== ffmpeg =="
if command -v brew >/dev/null 2>&1; then
  if brew list ffmpeg >/dev/null 2>&1; then
    echo "Ya está (reviso si hay versión nueva)."
    brew upgrade ffmpeg 2>/dev/null || true
  else
    brew install ffmpeg
  fi
elif command -v ffmpeg >/dev/null 2>&1; then
  echo "Ya está (sin Homebrew no lo actualizo)."
else
  echo "Falta Homebrew: instálalo de https://brew.sh y vuelve a correr esto."
fi
echo
echo "== Python (faster-whisper, OpenCV, PySceneDetect, auto-editor) =="
PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"
"$PY" -m pip install --upgrade --quiet faster-whisper "opencv-python-headless>=4.9,<5" scenedetect
"$PY" -m pip install --upgrade --quiet auto-editor 2>/dev/null || echo "(auto-editor no se pudo; no es indispensable)"
echo
echo "== Fuentes, modelos y LUTs =="
"$PY" nucleo/video/instalar.py
echo
echo "Listo. Reinicia Ónix para que lo vea: bash REINICIAR_MAC.command"
