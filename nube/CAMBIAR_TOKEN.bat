@echo off
rem Cambia el token del Pin por uno nuevo en Onix y en el firmware. Despues: SUBIR_A_NUBE, REINICIAR, subir firmware al Pin y cambiar el Atajo.
cd /d C:\dev\onix
set PY=C:\dev\onix\.venv\Scripts\python.exe
if not exist "%PY%" set PY=py
"%PY%" nube\cambiar_token.py
echo.
pause
