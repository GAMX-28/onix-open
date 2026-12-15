@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Sube el codigo de Onix al servidor de clientes (/opt/onix/codigo) y actualiza a todos (sin tocar sus datos).
rem La primera vez, en el servidor: sudo python3 /opt/onix/codigo/nube/clientes.py preparar --dominio onix.tu-dominio.com
rem Cambia SERVIDOR si tus clientes viven en otro servidor.
set SERVIDOR=dueno@%ONIX_NUBE_HOST%
rem (con tu usuario de administrador: el de Onix, ubuntu, ya no puede hacer esto)
cd /d "%~dp0.."
echo Empaquetando (solo lo de GitHub, nada tuyo)...
git archive --format=tar.gz -o "%TEMP%\onix-codigo.tgz" HEAD
if errorlevel 1 goto error
echo Subiendo...
scp -q "%TEMP%\onix-codigo.tgz" %SERVIDOR%:/tmp/onix-codigo.tgz
if errorlevel 1 goto error
ssh %SERVIDOR% "sudo mkdir -p /opt/onix/codigo && sudo tar -xzf /tmp/onix-codigo.tgz -C /opt/onix/codigo && sudo chmod -R a+rX /opt/onix/codigo && rm -f /tmp/onix-codigo.tgz && (test -f /opt/onix/clientes.json && sudo python3 /opt/onix/codigo/nube/clientes.py actualizar || echo Codigo listo. Falta preparar el servidor: sudo python3 /opt/onix/codigo/nube/clientes.py preparar --dominio TU_DOMINIO)"
if errorlevel 1 goto error
echo.
echo Listo.
pause
exit /b 0
:error
echo Algo fallo. Revisa que el servidor este prendido y que SSH funcione.
pause
exit /b 1
