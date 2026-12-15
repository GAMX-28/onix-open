@echo off
rem Tu PC y tu nube como la misma compu (se corre UNA vez, frente a tu PC).
rem   1) Sube Onix a la nube para que tenga lo nuevo
rem   2) Instala Syncthing en las dos (de su pagina oficial, revisando su huella) y las presenta.
rem      Va directo de tu PC a tu nube por Tailscale: nada queda abierto a internet.
rem   3) Reinicia Onix. Despues se ve y se maneja en la app: Ajustes > Tu PC y tu nube.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo.
echo === Paso 1 de 3: subiendo Onix a la nube...
call nube\SUBIR_A_NUBE.bat < nul
if errorlevel 1 (
  echo No pude subir Onix a la nube. Revisa que Tailscale este prendido.
  pause
  exit /b 1
)
cd /d "%~dp0"
echo.
echo === Paso 2 de 3: conectando tu PC y tu nube...
".venv\Scripts\python.exe" -m nucleo.sincro conectar
if errorlevel 1 (
  echo.
  echo Algo fallo. Mandale a Claude lo que salio arriba.
  pause
  exit /b 1
)
echo.
echo === Paso 3 de 3: reiniciando Onix...
call REINICIAR.bat
echo.
echo Listo. Lo ves en la app: Ajustes ^> Tu PC y tu nube.
pause
