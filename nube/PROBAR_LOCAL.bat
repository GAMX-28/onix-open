@echo off
rem Arranca el servidor de la nube en esta PC (para probar el dashboard antes de tenerlo en Oracle)
cd /d "%~dp0"
set PY=..\.venv\Scripts\python.exe
if not exist "%PY%" set PY=python
start "Onix nube" /min "%PY%" servidor.py
"%PY%" conectar_local.py
start "" http://127.0.0.1:8780/
pause
