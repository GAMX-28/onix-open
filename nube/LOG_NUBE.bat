@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Trae el log de Ónix en la nube a nube\onix-nube.log (para revisarlo)
cd /d "%~dp0"
ssh ubuntu@%ONIX_NUBE_HOST% "tail -n 300 ~/onix/onix.log" > onix-nube.log
echo Listo: nube\onix-nube.log
