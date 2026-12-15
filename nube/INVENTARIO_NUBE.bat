@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Revisa (solo lee, no cambia nada) con qué usuario y permisos corre Ónix en la nube. Queda en nube\inventario-nube.log
cd /d "%~dp0"
ssh ubuntu@%ONIX_NUBE_HOST% "bash -s" < inventario_seguridad.sh > inventario-nube.log 2>&1
echo Listo: nube\inventario-nube.log
