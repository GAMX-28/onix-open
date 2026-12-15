@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Cambia la clave del widget del iPhone (la vieja deja de servir). Despues copia el codigo otra vez desde la app.
set SERVIDOR=dueno@%ONIX_NUBE_HOST%
rem (con tu usuario de administrador: el de Onix, ubuntu, ya no puede hacer esto)
echo Cambiando la clave del widget...
ssh %SERVIDOR% "sudo python3 -c \"import json; p='/opt/onix-nube/nube.json'; d=json.load(open(p)); d.pop('clave_widget', None); json.dump(d, open(p, 'w'), indent=2)\" && sudo systemctl restart onix-nube && echo ok"
if errorlevel 1 goto error
echo.
echo Listo. La clave vieja ya no sirve. En la app: Ajustes, Widget del iPhone, Copiar el codigo, y pegalo otra vez en Scriptable.
pause
exit /b 0
:error
echo.
echo Algo fallo. Revisa que Tailscale este prendido.
pause
exit /b 1
