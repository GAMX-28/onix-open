@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Revisa por que no salen las voces en la nube: version de edge-tts, hora del servidor, una prueba de voz y el log.
rem Todo queda en nube\voz-nube.log (sin claves).
cd /d "%~dp0"
ssh ubuntu@%ONIX_NUBE_HOST% "~/onix/.venv/bin/pip show edge-tts 2>/dev/null | head -2; echo hora del servidor: $(date -u); ~/onix/.venv/bin/edge-tts --voice es-MX-DaliaNeural --text hola --write-media /tmp/prueba_voz.mp3 2>&1 | tail -n 3; ls -la /tmp/prueba_voz.mp3 2>&1; rm -f /tmp/prueba_voz.mp3; ls -la ~/.onix/pin/muestra_* 2>&1; grep -a -i -e muestra.de.voz -e voz_muestra ~/onix/onix.log | tail -n 20" > voz-nube.log 2>&1
echo Listo: nube\voz-nube.log
