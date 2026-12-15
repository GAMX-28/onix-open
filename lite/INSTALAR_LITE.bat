@echo off
rem (Windows) Instala Onix Lite: doble clic. Se puede correr las veces que quieras.
rem   1. un Python aparte en lite\.venv con lo unico que ocupa (lite\requisitos.txt). Si en esta carpeta ya esta
rem      Onix instalado, usa su Python y no baja nada;
rem   2. pone los hooks de Claude Code (con respaldo de %USERPROFILE%\.claude\settings.json);
rem   3. abre la isla.
rem Para quitarlo: lite\QUITAR_LITE.bat
cd /d "%~dp0.."
set "PY="
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import PySide6.QtWebEngineWidgets" >NUL 2>NUL && set "PY=.venv\Scripts\python.exe"
)
if defined PY (
    echo Aqui ya esta Onix: Onix Lite usa su Python.
    goto hooks
)
where py >NUL 2>NUL
if errorlevel 1 (
    echo Falta Python 3. Instalalo desde https://www.python.org/downloads/ y vuelve a correr esto.
    pause
    exit /b 1
)
if not exist "lite\.venv\Scripts\python.exe" (
    echo Preparando el Python de Onix Lite, una sola vez...
    py -3 -m venv lite\.venv
    if errorlevel 1 (
        echo No se pudo crear lite\.venv.
        pause
        exit /b 1
    )
)
set "PY=lite\.venv\Scripts\python.exe"
echo Bajando lo que ocupa, unos cientos de MB la primera vez: es el Qt con el que se pinta la isla...
"%PY%" -m pip install --quiet --upgrade pip
"%PY%" -m pip install --quiet -r lite\requisitos.txt
if errorlevel 1 (
    echo No se pudo instalar lo de lite\requisitos.txt. Revisa tu internet y vuelve a correr esto.
    pause
    exit /b 1
)
:hooks
"%PY%" lite\instalar_hooks.py
if errorlevel 1 (
    pause
    exit /b 1
)
call "%~dp0ABRIR_LITE.bat"
echo Listo. La isla esta arriba de tu pantalla y su icono junto al reloj.
pause
