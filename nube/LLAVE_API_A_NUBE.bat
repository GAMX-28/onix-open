@echo off
rem Copia tu API key de Claude de tu PC a Onix en la nube (sin mostrarla) y lo reinicia alla.
cd /d "%~dp0.."
".venv\Scripts\python.exe" nube\llave_api_a_nube.py %*
pause
