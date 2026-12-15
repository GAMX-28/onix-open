@echo off
cd /d "%~dp0"
echo Quitando lo de la isla encima de todo. Windows te va a pedir permiso de administrador.
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $p = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File \"%CD%\herramientas\encima_de_todo.ps1\" -Quitar'); exit $p.ExitCode } catch { exit 2 }"
if errorlevel 2 (
    echo No se dio el permiso. No cambio nada.
    pause
    exit /b 1
)
call "%~dp0REINICIAR.bat"
