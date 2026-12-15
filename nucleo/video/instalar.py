#!/usr/bin/env python3
"""Baja lo que el agente de Proyectos necesita para editar sin internet (lo llaman INSTALAR_VIDEO.bat / .command).

Fuentes libres (OFL), modelo de ruido RNNoise, detector de caras YuNet, LUTs propios y modelos de faster-whisper
(small y medium) en la carpeta de recursos (~/.onix/video). Se puede correr las veces que sea: lo que ya está no se
vuelve a bajar. Al final imprime ✓/✗ de cada cosa.
"""
import json
import sys
import urllib.request
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import herramientas_video as HV  # noqa: E402

_GH = "https://raw." + "githubusercontent.com/"
BAJAR = [
    (_GH + "google/fonts/main/ofl/poppins/Poppins-Bold.ttf", HV.FUENTES / "Poppins-Bold.ttf"),
    (_GH + "google/fonts/main/ofl/poppins/Poppins-Regular.ttf", HV.FUENTES / "Poppins-Regular.ttf"),
    (_GH + "google/fonts/main/ofl/bebasneue/BebasNeue-Regular.ttf", HV.FUENTES / "BebasNeue-Regular.ttf"),
    (_GH + "google/fonts/main/ofl/montserrat/Montserrat%5Bwght%5D.ttf", HV.FUENTES / "Montserrat.ttf"),
    (_GH + "google/fonts/main/ofl/poppins/OFL.txt", HV.FUENTES / "LICENCIA-OFL.txt"),
    (_GH + "GregorR/rnnoise-models/master/somnolent-hogwash-2018-09-01/sh.rnnn", HV.RNNOISE),
    ("https://" + "github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
     HV.RECURSOS / "modelos" / "yunet.onnx"),
]


def _bajar(url, destino):
    if destino.exists() and destino.stat().st_size > 1000:
        return True
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(destino.suffix + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Onix-instalador"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        tmp.replace(destino)
        return True
    except Exception as e:
        print(f"  no pude bajar {destino.name}: {e}")
        tmp.unlink(missing_ok=True)
        return False


def _whisper(nombre):
    destino = HV.MODELOS_WHISPER / nombre
    if (destino / "model.bin").exists():
        return True
    try:
        warnings.filterwarnings("ignore")
        from faster_whisper.utils import download_model
        download_model(nombre, output_dir=str(destino))
        return (destino / "model.bin").exists()
    except Exception as e:
        print(f"  no pude bajar el modelo {nombre} de Whisper: {e}")
        return False


def _haar():
    try:
        import cv2
        return (Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml").exists()
    except Exception:
        return False


def main():
    print(f"Recursos en {HV.RECURSOS}")
    for url, destino in BAJAR:
        print(f"  {destino.name}…", flush=True)
        _bajar(url, destino)
    HV.generar_luts()
    for m in ("small", "medium"):
        print(f"  Whisper {m} (puede tardar)…", flush=True)
        _whisper(m)
    h = HV.herramientas()
    filas = [
        ("ffmpeg", h.get("ffmpeg")), ("ffprobe", h.get("ffprobe")),
        (f"codificador: {h.get('codificador', '?')}", h.get("ffmpeg")),
        ("estabilizar (vid.stab)", h.get("vidstab")), ("quitar ruido (RNNoise)", h.get("rnnoise")),
        ("subtítulos (libass)", h.get("subtitulos")), ("títulos (drawtext)", h.get("drawtext")),
        ("transiciones (xfade)", h.get("xfade")), ("faster-whisper", h.get("whisper")),
        ("Whisper small", "small" in h.get("modelos_whisper", [])),
        ("Whisper medium", "medium" in h.get("modelos_whisper", [])),
        ("GPU para Whisper", h.get("gpu_whisper")), ("OpenCV (caras)", h.get("opencv")),
        ("detector de caras (YuNet, o Haar de OpenCV)", (HV.RECURSOS / "modelos" / "yunet.onnx").exists() or _haar()),
        ("PySceneDetect", h.get("scenedetect")), ("auto-editor (opcional)", h.get("auto_editor")),
        (f"fuentes ({len(h.get('fuentes', []))})", len(h.get("fuentes", [])) >= 3),
        (f"LUTs ({len(h.get('luts', []))})", len(h.get("luts", [])) >= 5),
    ]
    print()
    for nombre, ok in filas:
        print(f"  {'✓' if ok else '✗'} {nombre}")
    (HV.RECURSOS / "instalado.json").write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    faltan = [n for n, ok in filas if not ok and "opcional" not in n and "GPU" not in n]
    print("\nTodo listo." if not faltan else f"\nFaltan: {', '.join(faltan)}. Vuelve a correr esto con internet.")


if __name__ == "__main__":
    main()
