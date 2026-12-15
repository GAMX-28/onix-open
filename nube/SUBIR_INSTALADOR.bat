@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Sube instalador\OnixSetup.exe al servidor para que tus clientes lo bajen desde su app (tu-direccion/descargar).
rem Primero arma el instalador con CONSTRUIR_INSTALADOR.bat.
set SERVIDOR=dueno@%ONIX_NUBE_HOST%
rem (con tu usuario de administrador: el de Onix, ubuntu, ya no puede hacer esto)
cd /d "%~dp0.."
if not exist instalador\OnixSetup.exe (
    echo No hay instalador\OnixSetup.exe. Corre primero CONSTRUIR_INSTALADOR.bat
    pause
    exit /b 1
)
scp -q instalador\OnixSetup.exe %SERVIDOR%:/tmp/OnixSetup.exe
if errorlevel 1 goto error
ssh %SERVIDOR% "sudo mkdir -p /opt/onix/descargas /opt/onix-nube/descargas && sudo cp /tmp/OnixSetup.exe /opt/onix/descargas/ && sudo cp /tmp/OnixSetup.exe /opt/onix-nube/descargas/ && sudo chmod 644 /opt/onix/descargas/OnixSetup.exe /opt/onix-nube/descargas/OnixSetup.exe && rm -f /tmp/OnixSetup.exe"
if errorlevel 1 goto error
echo Listo: ya se puede bajar desde la app (Ajustes, Agregar tu PC).
pause
exit /b 0
:error
echo Algo fallo subiendo el instalador.
pause
exit /b 1
