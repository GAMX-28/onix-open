@echo off
rem (Windows) Abre Onix Lite sin dejar una ventana negra. Se cierra desde su icono junto al reloj.
cd /d "%~dp0.."
if exist "lite\.venv\Scripts\pythonw.exe" (
    start "" "lite\.venv\Scripts\pythonw.exe" "lite\onix_lite.py"
) else if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" "lite\onix_lite.py"
) else (
    echo Onix Lite no esta instalado todavia. Corre lite\INSTALAR_LITE.bat
    exit /b 1
)
echo Onix Lite abierto. Si no se ve la isla, revisa %USERPROFILE%\.onix-lite\lite.log
