#!/usr/bin/env bash
# Actualiza la Ónix de la nube con el código que llegó de tu PC (~/dev/onix). Es lo mismo que SUBIR_A_NUBE.bat,
# pero sin tu PC: lo lanza Ónix (App › Ajustes › Tu PC y tu nube › Actualizar) con systemd-run, así sigue aunque
# Ónix se reinicie a la mitad. Al final deja cómo salió en ~/.onix/actualizacion_nube.json y Ónix te avisa.
set -uo pipefail
FUENTE="$HOME/dev/onix"
DESTINO="$HOME/onix"
RES="$HOME/.onix/actualizacion_nube.json"
ADMIN=/usr/local/sbin/onix-admin       # lo único que Ónix puede hacer como administrador (nube/onix-admin)
mkdir -p "$HOME/.onix"
exec >"$HOME/.onix/actualizacion_nube.log" 2>&1
echo "== $(date) actualizando desde $FUENTE"

RESPALDO="$HOME/.onix/codigo-anterior"
PANEL_ANTES="$HOME/.onix/panel-anterior"
fallo() {
  # si ya se había copiado el código nuevo, se regresa el de antes (para que siga funcionando igual que antes)
  if [ "${COPIADO:-0}" = 1 ] && [ -d "$RESPALDO" ]; then
    rsync -a "$RESPALDO/" "$DESTINO/" && echo "Regresé el código de antes"
  fi
  # y si ya se había tocado el panel, también el panel de antes (que no queden desparejados)
  if [ "${PANEL:-0}" = 1 ] && [ -d "$PANEL_ANTES" ]; then
    sudo -n "$ADMIN" panel-regresar && echo "Regresé el panel de antes"
  fi
  sudo -n "$ADMIN" reiniciar onix || true
  printf '{"ok": false, "t": %s, "paso": "%s"}\n' "$(date +%s)" "$1" > "$RES"
  echo "FALLO: $1"
  exit 1
}

[ -f "$FUENTE/nube_onix.py" ] || fallo "buscar el codigo"
command -v rsync >/dev/null || fallo "rsync no está instalado (lo instala nube/seguridad_paso1.sh)"

cp "$DESTINO/nube/chrome_nube.sh" /tmp/chrome_viejo.sh 2>/dev/null || true
cp "$DESTINO/nube/requirements-nube.lock" /tmp/req_vieja.txt 2>/dev/null || true

# una copia del código de ahora, por si algo sale mal (solo código: sin audios, subidas ni nada que pese)
rsync -a --delete --exclude=.venv --exclude=modelos --exclude='*.log' --exclude='*.db' --exclude='*.db-*' --exclude=__pycache__ \
  --exclude=config.json --exclude=contactos.json --exclude=nube_conexion.json --exclude=nube/nube.json \
  --exclude='*.wav' --exclude='*.ogg' --exclude='*.mp3' --exclude='*.m4a' --exclude='*.mp4' --exclude=audios_pin \
  --exclude=nube/subidas --exclude=nube/descargas --exclude=grabaciones --exclude=node_modules --exclude=dist \
  "$DESTINO/" "$RESPALDO/" || fallo "respaldar el codigo de antes"
# y los archivos del panel que se van a cambiar (solo esos)
rm -rf "$PANEL_ANTES" && mkdir -p "$PANEL_ANTES"
for f in servidor.py panel.html app.html widget_scriptable.js mcp_onix.py push_nube.py push_web.py totp.py; do
  [ -f "/opt/onix-nube/$f" ] && cp "/opt/onix-nube/$f" "$PANEL_ANTES/" 2>/dev/null
done

# Lo de cada compu (claves, datos, modelos, entorno) no se toca
COPIADO=1
rsync -a \
  --exclude=.git --exclude=.venv --exclude=.env --exclude='.env.*' --exclude='*.key' --exclude='*.pem' --exclude='*.pfx' \
  --exclude=modelos --exclude=__pycache__ --exclude='*.log' --exclude='*.db' --exclude='*.db-*' \
  --exclude=config.json --exclude=contactos.json --exclude=nube_conexion.json --exclude=nube/nube.json \
  --exclude=Onix.exe --exclude=lanzador --exclude=node_modules --exclude=.stfolder --exclude=.stversions \
  --exclude='*.sync-conflict-*' \
  "$FUENTE/" "$DESTINO/" || fallo "copiar el codigo"
chmod 600 "$DESTINO/config.json" "$DESTINO/nube/nube.json" 2>/dev/null || true

cmp -s /tmp/chrome_viejo.sh "$DESTINO/nube/chrome_nube.sh" || sudo -n "$ADMIN" reiniciar onix-chrome || true
cmp -s /tmp/req_vieja.txt "$DESTINO/nube/requirements-nube.lock" || \
  "$DESTINO/.venv/bin/pip" install -q --require-hashes -r "$DESTINO/nube/requirements-nube.lock" || \
  "$DESTINO/.venv/bin/pip" install -q -r "$DESTINO/nube/requirements-nube.txt" || fallo "instalar librerias"
systemctl list-unit-files onix-walkie.service | grep -q onix-walkie || bash "$DESTINO/nube/instalar_walkie.sh" || true
sudo -n "$ADMIN" reiniciar onix-walkie || true

PANEL=1
sudo -n "$ADMIN" panel || fallo "poner el panel nuevo"

# el resultado va antes de reiniciar Ónix: así, al volver, ya sabe que tiene que avisarte
printf '{"ok": true, "t": %s}\n' "$(date +%s)" > "$RES"
sudo -n "$ADMIN" reiniciar onix || true
echo "== listo $(date)"
