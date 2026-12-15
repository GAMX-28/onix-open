@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Instala (o pone al dia) el tunel cifrado del Pin en tu nube. Antes sube la version nueva con SUBIR_A_NUBE.bat.
rem Al final te dice el unico paso que falta en la consola de Oracle (abrir UDP 51820).
set SERVIDOR=ubuntu@%ONIX_NUBE_HOST%
ssh %SERVIDOR% "bash ~/onix/nube/instalar_wireguard.sh"
if errorlevel 1 goto error
echo.
pause
exit /b 0
:error
echo.
echo Algo fallo. Revisa que el servidor este prendido y que Tailscale/SSH funcione.
pause
exit /b 1
