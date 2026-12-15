@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Quita un Pin del tunel de tu nube (si lo perdiste o te lo robaron). Primero ensena la lista.
rem Despues, si te lo robaron: CAMBIAR_TOKEN.bat (la llave del Pin en tu PC) y cambia la contrasena de tu Wi-Fi.
set SERVIDOR=ubuntu@%ONIX_NUBE_HOST%
ssh %SERVIDOR% "python3 ~/onix/nube/pin_wg.py lista"
echo.
set PIN=
set /p PIN=Escribe el nombre del Pin que quieres quitar (o solo Enter para salir): 
if "%PIN%"=="" exit /b 0
echo %PIN%| findstr /r /x "[A-Za-z0-9._-]*" >nul || (echo Ese nombre se ve raro, copialo tal cual de la lista. & pause & exit /b 1)
ssh %SERVIDOR% "python3 ~/onix/nube/pin_wg.py quitar %PIN%"
echo.
pause
