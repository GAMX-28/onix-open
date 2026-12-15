"""Proyectos › ver el resultado en la app: vista previa H.264 720p con faststart, Range (0-1023, -500, 416), nada fuera
de la carpeta del proyecto, el proxy de la nube por pedazos y las versiones (v1, v2…). Necesita ffmpeg."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="sin ffmpeg")
def test_video_de_proyecto():
    with tempfile.TemporaryDirectory() as casa:
        r = subprocess.run([sys.executable, str(RAIZ / "tests" / "_video_proyecto.py"), str(RAIZ), casa],
                           capture_output=True, text=True, timeout=240)
        assert "TODO BIEN" in r.stdout, r.stdout[-2000:] + r.stderr[-3000:]
