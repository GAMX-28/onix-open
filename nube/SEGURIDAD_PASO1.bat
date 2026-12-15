@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Paso 1: crea tu usuario de administrador «dueno» e instala lo que Ónix sí puede hacer. No le quita nada a nadie todavía.
cd /d "%~dp0"
ssh ubuntu@%ONIX_NUBE_HOST% "mkdir -p /tmp/onix-seguridad && chmod 700 /tmp/onix-seguridad"
scp -q onix-admin onix-seguridad seguridad_paso1.sh ubuntu@%ONIX_NUBE_HOST%:/tmp/onix-seguridad/
if errorlevel 1 goto error
ssh ubuntu@%ONIX_NUBE_HOST% "bash /tmp/onix-seguridad/seguridad_paso1.sh"
if errorlevel 1 goto error
echo.
echo Ahora prueba tu usuario nuevo:
ssh -o BatchMode=yes dueno@%ONIX_NUBE_HOST% "sudo -n /usr/local/sbin/onix-seguridad estado"
if errorlevel 1 goto error
echo.
echo Listo: tu usuario dueno entra y es administrador.
pause
exit /b 0
:error
echo.
echo Algo fallo. No se quito ningun permiso. Mandale esta ventana a Claude.
pause
exit /b 1
