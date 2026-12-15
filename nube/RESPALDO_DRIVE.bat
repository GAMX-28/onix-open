@echo off
rem Respaldo automatico de tus grabaciones a Google Drive (desde la nube, cada 6 horas).
rem   RESPALDO_DRIVE.bat          la primera vez: permiso de Drive en tu navegador y deja todo programado
rem   RESPALDO_DRIVE.bat estado   cuando fue el ultimo respaldo y cuanto pesa
rem   RESPALDO_DRIVE.bat ahora    corre uno ya
cd /d "%~dp0.."
".venv\Scripts\python.exe" nube\respaldo_drive.py %*
pause
