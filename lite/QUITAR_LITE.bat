@echo off
rem (Windows) Quita Onix Lite: lo cierra, quita sus hooks de Claude Code y regresa la barra de estado que habia.
rem No borra la carpeta lite ni %USERPROFILE%\.onix-lite: eso se borra a mano.
cd /d "%~dp0.."
rem solo Onix Lite (Onix corre app.py y no se toca)
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq 'pythonw.exe' -or $_.Name -eq 'python.exe') -and $_.CommandLine -like '*onix_lite.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
set "PY=py -3"
if exist "lite\.venv\Scripts\python.exe" set "PY=lite\.venv\Scripts\python.exe"
if not exist "lite\.venv\Scripts\python.exe" if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
%PY% lite\instalar_hooks.py --quitar
echo Onix Lite quitado de Claude Code.
pause
