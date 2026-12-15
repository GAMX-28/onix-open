@echo off
rem Pasa a la nube las grabaciones de Escritorio\Onix\Clases y juntas que todavia no tiene (no borra nada).
chcp 65001 >nul
cd /d C:\dev\onix
set PYTHONIOENCODING=utf-8
set PY=C:\dev\onix\.venv\Scripts\python.exe
if not exist "%PY%" set PY=py
"%PY%" nube\subir_grabaciones.py
echo.
pause
