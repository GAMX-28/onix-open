@echo off
cd /d "%~dp0"
echo ===== Uso de Claude =====
".venv\Scripts\python.exe" -c "from nucleo.uso import leer_uso, CREDENCIALES; print('Credenciales:', CREDENCIALES, CREDENCIALES.exists()); print(leer_uso())"
echo.
echo ===== Ultimas lineas del log =====
powershell -NoProfile -Command "if (Test-Path onix.log) { Get-Content onix.log -Tail 25 } else { 'Sin log todavia' }"
pause
