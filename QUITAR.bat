@echo off
cd /d "%~dp0"
echo Cerrando Onix...
powershell -NoProfile -Command "$d=(Get-Location).Path; $a=Join-Path $env:ProgramFiles 'Onix\Onix.exe'; Get-CimInstance Win32_Process | Where-Object { ($_.Name -like 'Onix*.exe' -and $_.ExecutablePath -and ($_.ExecutablePath.StartsWith($d, [StringComparison]::OrdinalIgnoreCase) -or $_.ExecutablePath -ieq $a)) -or (($_.Name -eq 'pythonw.exe' -or $_.Name -eq 'python.exe') -and $_.CommandLine -like '*onix*app.py*') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
".venv\Scripts\python.exe" instalar_hooks.py --quitar
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Onix.lnk" 2>NUL
powershell -NoProfile -Command "$n = [string][char]0x00D3 + 'nix.lnk'; foreach ($e in @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:USERPROFILE 'Desktop'), (Join-Path $env:USERPROFILE 'OneDrive\Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))) { Remove-Item -LiteralPath (Join-Path $e $n) -ErrorAction SilentlyContinue }"
if exist "%ProgramFiles%\Onix\Onix.exe" echo Si pusiste la isla encima de todo, corre tambien QUITAR_ENCIMA.bat antes de borrar la carpeta.
echo Onix ya no arranca solo, se quitaron sus accesos directos y sus hooks de Claude Code. Ya puedes borrar esta carpeta.
pause
