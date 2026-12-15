@echo off
cd /d "%~dp0"
echo Poniendo la isla de Onix encima de todo, incluso de lo que otras apps dejan siempre visible.
echo Windows te va a pedir permiso de administrador. Es una sola vez: las actualizaciones ya no lo piden.
rem Solo hay que volver a correrlo si Onix te avisa que hay un lanzador nuevo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $p = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File \"%CD%\herramientas\encima_de_todo.ps1\" -Raiz \"%CD%\"'); exit $p.ExitCode } catch { exit 2 }"
if errorlevel 2 (
    echo No se dio el permiso. No cambio nada.
    pause
    exit /b 1
)
if errorlevel 1 (
    echo No se pudo. Onix sigue como estaba.
    pause
    exit /b 1
)
call "%~dp0REINICIAR.bat"
echo Listo. En el log de Onix debe salir: Isla encima de todo (uiAccess): si
