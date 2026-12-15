@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Ya probaste que todo funciona: se queda cerrado (cancela el regreso automático).
ssh dueno@%ONIX_NUBE_HOST% "sudo /usr/local/sbin/onix-seguridad confirmar"
pause
