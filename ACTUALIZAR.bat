@echo off
cd /d "%~dp0"
echo Instalando lo nuevo...
".venv\Scripts\python.exe" -m pip install -q --require-hashes -r requirements.lock || ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
".venv\Scripts\python.exe" preparar.py
".venv\Scripts\python.exe" instalar_hooks.py
call "%~dp0REINICIAR.bat"
rem "auto" = lo lanzo Onix con su boton de Actualizar: sin esperar teclas
if /i not "%~1"=="auto" pause
