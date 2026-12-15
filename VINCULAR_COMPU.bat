@echo off
rem Conecta esta PC con tu Onix (la de tu nube) como una compu mas. En la app: Tus compus > Agregar compu te da el
rem codigo y este mismo comando ya armado. Baja tu nube, su token y tus ajustes (avisos, Pushover, tu nombre, la llave
rem del Pin) sin ensenarlos en pantalla, y reinicia Onix.
rem     VINCULAR_COMPU.bat ^<direccion^> ^<codigo^>
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python
"%PY%" vincular.py %1 %2
if errorlevel 1 exit /b 1
if exist REINICIAR.bat call REINICIAR.bat
