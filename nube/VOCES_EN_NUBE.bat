@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Instala la separacion de voces en la nube (una sola vez). El token de Hugging Face lo toma de tu Windows, sin mostrarlo.
cd /d C:\dev\onix
set PY=C:\dev\onix\.venv\Scripts\python.exe
scp nucleo\hablantes.py ubuntu@%ONIX_NUBE_HOST%:onix/nucleo/hablantes.py
scp nube\instalar_voces.sh ubuntu@%ONIX_NUBE_HOST%:/tmp/instalar_voces.sh
"%PY%" nube\token_hf_a_nube.py
ssh -t ubuntu@%ONIX_NUBE_HOST% "bash /tmp/instalar_voces.sh; rm -f /tmp/instalar_voces.sh"
echo.
pause
