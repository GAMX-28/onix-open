#!/usr/bin/env bash
# Instala en la nube lo necesario para separar voces (pyannote en el procesador) y guarda tu token de Hugging Face.
# Lo corre VOCES_EN_NUBE.bat desde tu PC. El token se escribe aquí, en la terminal; no se manda a ningún otro lado.
set -e
cd ~/onix
PY=~/onix/.venv/bin/python
echo "== 1/3 Instalando PyTorch y pyannote (CPU). Tarda unos minutos y baja como 1 GB..."
$PY -m pip install -q --upgrade pip
$PY -m pip install -q "torch==2.11.*" "torchaudio==2.11.*" "pyannote.audio==4.0.7"
echo "   listo."
echo
if [ -s ~/.onix/huggingface.key ]; then
  echo "== 2/3 Ya hay un token de Hugging Face guardado en la nube. (Para cambiarlo borra ~/.onix/huggingface.key)"
else
  echo "== 2/3 Tu token de Hugging Face (empieza con hf_)."
  echo "   Pégalo con clic derecho o Ctrl+V. No se ve mientras lo pegas, es normal; luego Enter."
  for intento in 1 2 3; do
    printf "   Token: "; read -rs TOKEN; echo
    TOKEN=$(printf '%s' "$TOKEN" | tr -d '[:space:]')      # quita espacios o saltos que se cuelen al pegar
    case "$TOKEN" in hf_*) break ;; esac
    if [ -z "$TOKEN" ]; then echo "   No llegó nada. Intenta otra vez."; else echo "   Llegaron ${#TOKEN} caracteres pero no empieza con hf_. Intenta otra vez."; fi
    TOKEN=""
  done
  [ -n "$TOKEN" ] || { echo "No guardé nada. Vuelve a correr VOCES_EN_NUBE.bat cuando tengas el token."; exit 1; }
  mkdir -p ~/.onix && umask 077 && printf '%s' "$TOKEN" > ~/.onix/huggingface.key && chmod 600 ~/.onix/huggingface.key
  unset TOKEN
  echo "   guardado en ~/.onix/huggingface.key (solo tu usuario lo puede leer)."
fi
echo
echo "== 3/3 Probando el modelo de voces..."
$PY - <<'P'
import sys, time, numpy as np
sys.path.insert(0, ".")
from nucleo import hablantes as HB
t = time.time()
p = HB._cargar()
a = (np.random.randn(16000 * 8) * 0.01).astype("float32")
HB.separar(a)
print(f"   funciona: modelo cargado y probado en {time.time() - t:.0f} s")
P
sudo -n /usr/local/sbin/onix-admin reiniciar onix && echo && echo "Listo. Ónix en la nube ya separa voces cuando tu PC está apagada."
