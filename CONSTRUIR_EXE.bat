@echo off
cd /d "%~dp0"
echo ============================================
echo   Construyendo Onix.exe (tarda unos minutos)
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo No encuentro el entorno .venv. Corre primero INSTALAR.bat.
    pause
    exit /b 1
)

set PY=.venv\Scripts\python.exe

echo [1/4] Dependencias...
"%PY%" -m pip install -q --require-hashes -r requirements.lock || "%PY%" -m pip install -q -r requirements.txt
"%PY%" -m pip install -q pyinstaller

echo [2/4] Modelos de voz y GPU (si hace falta)...
"%PY%" preparar.py

echo [3/4] Generando el icono...
"%PY%" hacer_ico.py

echo [4/4] Empaquetando con PyInstaller...
"%PY%" -m PyInstaller --noconfirm --clean onix.spec

echo.
echo (Onix crea su acceso directo en el escritorio la primera vez que lo abres.)
echo.
if exist "dist\Onix\Onix.exe" (
    echo ============================================
    echo   LISTO.  Tu app esta en:  dist\Onix\Onix.exe
    echo   Puedes mover la carpeta dist\Onix a donde quieras.
    echo   Abrela con doble clic en Onix.exe
    echo ============================================
) else (
    echo No se genero el .exe. Revisa los mensajes de arriba.
)
echo.
pause
