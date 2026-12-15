@echo off
rem Herramientas para que Onix edite videos como profesional (App > Proyectos):
rem ffmpeg completo (vid.stab, libass, NVENC de NVIDIA), faster-whisper (usa la GPU si hay), OpenCV,
rem PySceneDetect, auto-editor, y lo que se usa sin internet: fuentes, modelo de ruido, detector de caras,
rem LUTs y modelos de Whisper. Doble clic o: .\INSTALAR_VIDEO.bat   (se puede correr las veces que sea)
cd /d "%~dp0"
chcp 65001 >NUL
echo.
echo == ffmpeg (build completo de Gyan) ==
where ffmpeg >NUL 2>NUL
if %errorlevel%==0 (
    echo Ya esta, reviso si hay version nueva.
    winget upgrade -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements >NUL 2>NUL
) else (
    winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
    if errorlevel 1 (
        echo No se pudo con winget. Instalalo a mano: https://www.gyan.dev/ffmpeg/builds/  ^(release full^)
    )
)
rem lo recien instalado todavia no esta en el PATH de esta ventana
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
echo.
echo == Python: faster-whisper, OpenCV, PySceneDetect, auto-editor ==
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -m pip install --upgrade --quiet faster-whisper "opencv-python-headless>=4.9,<5" scenedetect
"%PY%" -m pip install --upgrade --quiet auto-editor 2>NUL || echo (auto-editor no se pudo; no es indispensable)
rem con tarjeta NVIDIA, faster-whisper usa CUDA si estan las librerias de cuBLAS/cuDNN
where nvidia-smi >NUL 2>NUL
if %errorlevel%==0 (
    echo Hay NVIDIA: instalo las librerias para que Whisper use la GPU.
    "%PY%" -m pip install --upgrade --quiet nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" 2>NUL
)
echo.
echo == Fuentes, modelos y LUTs ==
"%PY%" nucleo\video\instalar.py
echo.
echo Listo. Reinicia Onix para que lo vea: .\REINICIAR.bat
pause
