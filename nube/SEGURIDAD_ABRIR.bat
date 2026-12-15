@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Regresa los permisos de antes por 30 minutos (para correr un instalador viejo, como INSTALAR_TUNEL_PIN) y luego
rem se cierra solo. Si algo se rompió después de cerrar, esto también lo regresa.
ssh dueno@%ONIX_NUBE_HOST% "sudo /usr/local/sbin/onix-seguridad abrir 30"
pause
