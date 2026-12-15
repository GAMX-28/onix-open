"""Prepara lo pesado: librerías de GPU (si tienes NVIDIA) y el modelo de Whisper.

Lo corren INSTALAR.bat y ACTUALIZAR.bat. Se puede correr las veces que quieras.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))


def cfg():
    datos = {}
    for nombre in ("config.defaults.json", "config.json"):
        try:
            datos.update(json.loads((AQUI / nombre).read_text(encoding="utf-8")))
        except Exception:
            pass
    return datos


def main():
    if shutil.which("nvidia-smi"):
        salida = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                                capture_output=True, text=True).stdout.strip()
        print(f"Tarjeta NVIDIA: {salida or 'detectada'}")
        print("Instalando librerías de GPU para Whisper (una sola vez, ~1 GB)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"])
    else:
        print("Sin tarjeta NVIDIA: Whisper va a usar el procesador.")

    print("Preparando Whisper (la primera vez baja el modelo)...")
    import logging
    logging.basicConfig(level=logging.INFO, format="  %(message)s")
    from nucleo import voz
    voz.cargar_whisper(cfg())
    print("Whisper listo en " + voz.DISPOSITIVO)

    # modelo de hablante para "Solo mi voz" (13 MB, una sola vez); si no se puede, Ónix lo baja al registrar tu voz
    try:
        from nucleo import huella
        if not huella.MODELO.exists():
            print("Bajando el modelo para reconocer tu voz (13 MB)...")
            print("Listo" if huella.descargar() else "No se pudo ahorita; se baja cuando registres tu voz")
    except Exception as e:
        print(f"Sin modelo de hablante por ahora ({e})")


if __name__ == "__main__":
    main()
