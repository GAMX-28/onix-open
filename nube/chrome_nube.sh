#!/usr/bin/env bash
# El Chrome (Chromium) de Ónix en la nube: con la extensión de Ónix y un perfil propio que guarda tus sesiones.
# Corre en la pantalla virtual :99, que ves desde el escritorio remoto (noVNC) para iniciar sesión y pagar.
export DISPLAY=:99
CHROME="$(cat "$HOME/.onix/chrome_ruta" 2>/dev/null)"
PERFIL="$HOME/.onix/chrome"
mkdir -p "$PERFIL"
rm -f "$PERFIL/SingletonLock" "$PERFIL/SingletonSocket" "$PERFIL/SingletonCookie"   # si se cerró de golpe
exec "$CHROME" \
  --user-data-dir="$PERFIL" \
  --load-extension="$HOME/onix/extension" \
  --disable-extensions-except="$HOME/onix/extension" \
  --no-first-run --no-default-browser-check --disable-dev-shm-usage \
  --disable-blink-features=AutomationControlled \
  --deny-permission-prompts --disable-notifications \
  --lang=es-MX --window-position=0,0 --window-size=1920,1040 --start-maximized \
  about:blank
