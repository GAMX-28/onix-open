@echo off
rem Arma instalador\OnixSetup.exe para vender Onix: solo con lo que esta en GitHub (git archive), asi nunca se
rem cuela nada tuyo (config, contactos, grabaciones, claves). Necesita Inno Setup 6 (winget install JRSoftware.InnoSetup).
cd /d "%~dp0"
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" (
    echo No encuentro Inno Setup 6. Instalalo con:  winget install JRSoftware.InnoSetup
    pause
    exit /b 1
)
echo [1/3] Copia limpia del codigo (lo ultimo que subiste a GitHub)...
if exist instalador\limpio rmdir /s /q instalador\limpio
git archive --format=zip -o "%TEMP%\onix-limpio.zip" HEAD
if errorlevel 1 goto error
powershell -NoProfile -Command "Expand-Archive -Force '%TEMP%\onix-limpio.zip' 'instalador\limpio'"
if errorlevel 1 goto error
if exist Onix.exe copy /y Onix.exe instalador\limpio\ >nul
echo [2/3] Armando el instalador...
"%ISCC%" /Q instalador\onix.iss
if errorlevel 1 goto error
rmdir /s /q instalador\limpio
echo [3/3] Listo: instalador\OnixSetup.exe
echo Para que tus clientes lo bajen desde su app: nube\SUBIR_INSTALADOR.bat (con Tailscale prendido en esta PC)
pause
exit /b 0
:error
echo Algo fallo armando el instalador.
pause
exit /b 1
