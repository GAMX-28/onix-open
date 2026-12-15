@echo off
rem Pide a la Onix de ESTA compu un codigo para conectar un Pin, sin la app ni la nube.
rem Para cuando el Pin se va a quedar con esta compu y no con la de la casa.
cd /d "%~dp0"
".venv\Scripts\python.exe" herramientas\codigo_pin.py
pause
