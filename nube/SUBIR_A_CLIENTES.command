#!/bin/bash
# (Mac) Sube el código de Ónix al servidor de clientes (/opt/onix/codigo) y actualiza a todos (sin tocar sus datos).
# Lo mismo que SUBIR_A_CLIENTES.bat de la PC, pero con lo que tienes en esta Mac (incluye lo que todavía no subes a
# GitHub). Nunca sube tus claves: solo archivos que Git conoce o que no están en .gitignore.
# También deja la versión nueva para las PC de tus clientes (onix-actualizacion.zip): su Ónix la baja sola y les sale
# el botón de Actualizar. Sube VERSION en app.py cuando quieras que les llegue.
HOST="${ONIX_NUBE_HOST:-$(cat "$HOME/.onix/nube_host" 2>/dev/null)}"
[ -n "$HOST" ] || { echo "Falta la dirección de tu nube: guárdala en ~/.onix/nube_host (p. ej. echo 100.64.0.10 > ~/.onix/nube_host). Ver docs/guias/2-nube-propia.md"; exit 1; }
SERVIDOR="${SERVIDOR:-dueno@$HOST}"
cd "$(dirname "$0")/.." || exit 1
TMP="$(mktemp -d)"
SECRETOS='(^|/)(config\.json|contactos\.json|nube_conexion\.json|nube/nube\.json|[^/]*\.key|[^/]*\.env)$'
echo "Empaquetando (sin nada tuyo)..."
# el portal corre sin root: un archivo que en esta Mac quedó como «solo yo lo leo» (rw-------) salía con error 500 en
# onixpin.com (pasó con las imágenes del Pin y con las letras Plex). En el servidor también se arregla.
git ls-files -co --exclude-standard | grep -v -E "$SECRETOS" | while IFS= read -r f; do [ -e "$f" ] && printf "%s\n" "$f"; done > "$TMP/todo.txt"   # sin lo que ya borraste
COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -czf "$TMP/onix-codigo.tgz" -T "$TMP/todo.txt" || { echo "No pude empaquetar"; exit 1; }

echo "Armando la actualización para las PC de tus clientes..."
grep -v -E '^(nube|app_cel|pruebas|instalador|lanzador|docs)/|^(SUBIR_A_GITHUB\.bat|CONSTRUIR_[^/]*\.bat)$|^marca/gamz-|\.log$' \
  "$TMP/todo.txt" > "$TMP/pc.txt"
# de lanzador/ solo va OnixArriba.exe: el botón «Encima de todo» de Ajustes lo pone en Program Files
grep -x 'lanzador/OnixArriba.exe' "$TMP/todo.txt" >> "$TMP/pc.txt"
python3 - "$TMP/pc.txt" "$TMP/onix-actualizacion.zip" <<'PY' || { echo "No pude armar la actualización"; exit 1; }
import sys, zipfile
lista, destino = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
    for f in open(lista, encoding="utf-8").read().splitlines():
        try:
            z.write(f, "onix/" + f)
        except (FileNotFoundError, IsADirectoryError):
            pass
PY
VERSION="$(grep -m1 '^VERSION' app.py | cut -d'"' -f2)"
echo "Versión para las PC: $VERSION"
# la firma (Ed25519, llave solo en esta Mac): sin ella las PC no instalan la versión nueva
python3 nube/firmar.py zip "$TMP/onix-actualizacion.zip" || { echo "No pude firmar la actualización"; rm -rf "$TMP"; exit 1; }

echo "Subiendo..."
scp -q "$TMP/onix-codigo.tgz" "$TMP/onix-actualizacion.zip" "$TMP/onix-actualizacion.zip.firma" "$SERVIDOR:/tmp/" || { echo "No pude subir (¿SSH?)"; exit 1; }
ssh "$SERVIDOR" "sudo mkdir -p /opt/onix/codigo /opt/onix/descargas && sudo tar -xzf /tmp/onix-codigo.tgz -C /opt/onix/codigo && sudo chmod -R a+rX /opt/onix/codigo && sudo install -m 644 /tmp/onix-actualizacion.zip.firma /opt/onix/descargas/onix-actualizacion.zip.firma && sudo install -m 644 /tmp/onix-actualizacion.zip /opt/onix/descargas/onix-actualizacion.zip && (test -d /opt/onix-nube && sudo install -d -m 755 /opt/onix-nube/descargas && sudo install -m 644 /tmp/onix-actualizacion.zip.firma /opt/onix-nube/descargas/onix-actualizacion.zip.firma && sudo install -m 644 /tmp/onix-actualizacion.zip /opt/onix-nube/descargas/onix-actualizacion.zip || true) && rm -f /tmp/onix-codigo.tgz /tmp/onix-actualizacion.zip /tmp/onix-actualizacion.zip.firma && (test -f /opt/onix/clientes.json && sudo python3 /opt/onix/codigo/nube/clientes.py actualizar || echo 'Codigo listo. Falta preparar el servidor.')"
rm -rf "$TMP"
echo "Listo."
