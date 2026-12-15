@echo off
cd /d "%~dp0"
echo Reiniciando Onix...
rem Onix arranca sin heredar la bitacora de la actualizacion (si se la quedaba abierta, la siguiente ya no arrancaba)
powershell -NoProfile -Command "$d=(Get-Location).Path; $a=Join-Path $env:ProgramFiles 'Onix\Onix.exe'; Get-CimInstance Win32_Process | Where-Object { ($_.Name -like 'Onix*.exe' -and $_.ExecutablePath -and ($_.ExecutablePath.StartsWith($d, [StringComparison]::OrdinalIgnoreCase) -or $_.ExecutablePath -ieq $a)) -or (($_.Name -eq 'pythonw.exe' -or $_.Name -eq 'python.exe') -and $_.CommandLine -like '*onix*app.py*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
timeout /t 1 /nobreak >NUL
rem Si pusiste la isla encima de todo (INSTALAR_ENCIMA.bat), se abre el Onix.exe de Program Files
set "ARRIBA="
if exist "%ProgramFiles%\Onix\Onix.exe" if exist "%ProgramFiles%\Onix\raiz.txt" (
    set /p ARRIBA=<"%ProgramFiles%\Onix\raiz.txt"
)
if /i "%ARRIBA%"=="%CD%" (
    start "" "%ProgramFiles%\Onix\Onix.exe" --reiniciar <NUL >NUL 2>NUL
) else if exist "Onix.exe" (
    start "" "%~dp0Onix.exe" --reiniciar <NUL >NUL 2>NUL
) else (
    start "" ".venv\Scripts\pythonw.exe" "%~dp0app.py" --reiniciar <NUL >NUL 2>NUL
)
echo Listo.
