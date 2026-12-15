@echo off
if "%ONIX_NUBE_HOST%"=="" if exist "%USERPROFILE%\.onix\nube_host" set /p ONIX_NUBE_HOST=<"%USERPROFILE%\.onix\nube_host"
if "%ONIX_NUBE_HOST%"=="" (echo Falta la direccion de tu nube: guardala en %USERPROFILE%\.onix\nube_host. Ver docs\guias\2-nube-propia.md & pause & exit /b 1)
rem Sube a la nube SOLO el codigo de GitHub (el commit en el que esta esta carpeta) y la reinicia.
rem A diferencia de SUBIR_A_NUBE.bat, no sube nada de esta PC: ni config.json, ni contactos, ni archivos sueltos.
rem Es el que se usa desde una PC que NO es la de la casa (su config.json es viejo y pisaria el de la nube).
rem Antes:  git fetch origin   y   git reset --hard origin/main
set SERVIDOR=ubuntu@%ONIX_NUBE_HOST%
cd /d "%~dp0.."
echo Empaquetando solo lo de GitHub, nada de esta PC...
git log -1 --format="Se sube: %%h %%s"
git archive --format=tar.gz --prefix=onix/ -o "%TEMP%\onix-nube.tgz" HEAD
if errorlevel 1 goto error
echo Subiendo...
rem onix-admin (de root) se pone con tu usuario dueno, directo de tu PC: sin el nuevo, el panel no copia sus archivos nuevos y la app da Error 502
scp -q nube\onix-admin dueno@%ONIX_NUBE_HOST%:/tmp/onix-admin.nuevo && ssh dueno@%ONIX_NUBE_HOST% "bash -n /tmp/onix-admin.nuevo && test -s /tmp/onix-admin.nuevo && sudo -n install -m 0755 -o root -g root /tmp/onix-admin.nuevo /usr/local/sbin/onix-admin; rm -f /tmp/onix-admin.nuevo" || echo No pude poner el onix-admin nuevo con tu usuario dueno, sigo con el de antes.
scp -q "%TEMP%\onix-nube.tgz" %SERVIDOR%:/tmp/onix-nube.tgz
if errorlevel 1 goto error
ssh %SERVIDOR% "test -x /usr/local/sbin/onix-admin || { echo Falta el paso 1 de seguridad: corre nube\SEGURIDAD_PASO1.bat; exit 1; } && mkdir -p ~/onix && (cp ~/onix/nube/chrome_nube.sh /tmp/chrome_viejo.sh 2>/dev/null || true) && (cp ~/onix/nube/requirements-nube.lock /tmp/req_vieja.txt 2>/dev/null || true) && tar --warning=no-unknown-keyword -xzf /tmp/onix-nube.tgz -C ~ && (chmod 600 ~/onix/config.json 2>/dev/null || true) && rm -f /tmp/onix-nube.tgz && (cmp -s /tmp/chrome_viejo.sh ~/onix/nube/chrome_nube.sh || sudo -n /usr/local/sbin/onix-admin reiniciar onix-chrome || true) && (cmp -s /tmp/req_vieja.txt ~/onix/nube/requirements-nube.lock || ~/onix/.venv/bin/pip install -q --require-hashes -r ~/onix/nube/requirements-nube.lock || ~/onix/.venv/bin/pip install -q -r ~/onix/nube/requirements-nube.txt || true) && (sudo -n /usr/local/sbin/onix-admin reiniciar onix-walkie || true) && (sudo -n /usr/local/sbin/onix-admin endurecer || true) && sudo -n /usr/local/sbin/onix-admin panel && (sudo -n tailscale serve --bg --https=8443 http://127.0.0.1:8780 >/dev/null 2>&1 || tailscale serve --bg --https=8443 http://127.0.0.1:8780 >/dev/null 2>&1 || echo FALTA_8443) && (sudo -n tailscale serve --bg --https=9143 http://127.0.0.1:8700 >/dev/null 2>&1 || tailscale serve --bg --https=9143 http://127.0.0.1:8700 >/dev/null 2>&1 || true) && (test -f /opt/onix/clientes.json && sudo -n python3 /opt/onix/codigo/nube/clientes.py servir >/dev/null 2>&1 || true) && (sudo -n /usr/local/sbin/onix-admin reiniciar onix || true) && (sudo -n /usr/local/sbin/onix-admin firewall || true) && sleep 12 && (tail -n 200 ~/onix/onix.log 2>/dev/null || echo Todavia no hay log de Onix en la nube)" > nube\onix-nube.log
if errorlevel 1 goto error
rem confirmar el firewall desde una conexion NUEVA (si no entra, se quita solo en 10 minutos)
ssh -o ConnectTimeout=20 %SERVIDOR% "sudo -n /usr/local/sbin/onix-admin firewall-confirmar" || echo No pude confirmar el firewall: se quita solo en 10 minutos.
echo.
echo Listo, Onix en la nube esta actualizado. Su log quedo en nube\onix-nube.log
pause
exit /b 0
:error
echo.
echo Algo fallo. Revisa que el servidor este prendido y que Tailscale/SSH funcione.
pause
exit /b 1
