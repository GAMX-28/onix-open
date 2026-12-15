"""Mide cuánto tarda Whisper en el servidor (sin GPU) con una orden de prueba, para escoger el modelo.

    sudo apt-get install -y ffmpeg && ~/onix/.venv/bin/python ~/onix/nube/probar_whisper.py
"""
import asyncio
import os
import subprocess
import tempfile
import time

import numpy as np

FRASES = ["Ónix, qué tengo que entregar esta semana", "Ónix, pon un timer de cinco minutos y avísame en el celular"]


async def _voz(texto, ruta):
    import edge_tts
    await edge_tts.Communicate(texto, "es-MX-JorgeNeural").save(ruta)


def main():
    from faster_whisper import WhisperModel
    carpeta = tempfile.mkdtemp()
    audios = []
    for i, f in enumerate(FRASES):
        ruta = os.path.join(carpeta, f"orden{i}.mp3")
        asyncio.run(_voz(f, ruta))
        # a PCM de 16 kHz con ffmpeg, igual que llega el audio del Pin (así no depende de la librería av)
        crudo = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", ruta, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                               capture_output=True, check=True).stdout
        audios.append((f, np.frombuffer(crudo, dtype="<i2").astype(np.float32) / 32768.0))
    for nombre in ("small", "medium", "large-v3-turbo"):
        t0 = time.time()
        m = WhisperModel(nombre, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
        carga = time.time() - t0
        list(m.transcribe(audios[0][1], language="es")[0])            # calentar
        for frase, ruta in audios:
            t0 = time.time()
            texto = " ".join(s.text for s in m.transcribe(ruta, language="es", beam_size=1)[0]).strip()
            print(f"{nombre:15s} {time.time() - t0:5.2f} s   «{texto}»")
        print(f"{nombre:15s} (cargó en {carga:.0f} s)\n")


if __name__ == "__main__":
    main()
