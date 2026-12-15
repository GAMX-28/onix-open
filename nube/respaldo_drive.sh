#!/bin/bash
# Respaldo de tus grabaciones (Clases y juntas) a tu Google Drive, desde la nube. Lo corre cron cada 6 horas.
#
# - Solo COPIA: lo nuevo o cambiado sube; nada se borra en Drive aunque lo borres aquí. Es un respaldo, no un espejo.
# - Lo de _papelera no sube (ya estaba respaldado antes de mandarlo a la papelera).
# - rclone entra a Drive con permiso «drive.file»: solo ve lo que él mismo subió, no el resto de tu Drive.
# - Deja cómo le fue en ~/.onix/respaldo_drive.json; si falla te avisa en la app (una vez, no cada 6 horas).
#
# Lo instala nube/respaldo_drive.py (RESPALDO_DRIVE.bat en tu PC). A mano: bash ~/onix/nube/respaldo_drive.sh
set -u
RCLONE="$HOME/.local/bin/rclone"
ORIGEN="$HOME/Desktop/Ónix/Clases y juntas"
DESTINO="respaldo:Ónix respaldo/Clases y juntas"
DIR="$HOME/.onix"
ESTADO="$DIR/respaldo_drive.json"
LOG="$DIR/respaldo_drive.log"
mkdir -p "$DIR"

exec 9>"$DIR/respaldo_drive.lock"
flock -n 9 || exit 0                                   # ya hay uno corriendo

# el log no crece para siempre
if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 5000000 ]; then
    tail -c 1000000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

reportar() {   # $1 = ok (1/0), $2 = mensaje
    python3 - "$1" "$2" "$ESTADO" "$ORIGEN" <<'PY'
import json, os, sys, time, urllib.parse, urllib.request
ok, msg, estado, origen = sys.argv[1] == "1", sys.argv[2], sys.argv[3], sys.argv[4]
try:
    antes = json.load(open(estado, encoding="utf-8"))
except Exception:
    antes = {}
peso = 0
for raiz, _, archivos in os.walk(origen):
    if "_papelera" in raiz.split(os.sep):
        continue
    for a in archivos:
        try:
            peso += os.path.getsize(os.path.join(raiz, a))
        except OSError:
            pass
ahora = {"t": int(time.time()), "ok": ok, "mensaje": msg, "gb": round(peso / 1e9, 2),
         "ultimo_bueno": int(time.time()) if ok else antes.get("ultimo_bueno"),
         "fallas_seguidas": 0 if ok else int(antes.get("fallas_seguidas", 0)) + 1}
tmp = estado + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(ahora, f, ensure_ascii=False)
os.replace(tmp, estado)

# aviso a la app: el primer respaldo bueno, y la PRIMERA falla de una racha (no cada 6 horas)
texto = None
if ok and not antes.get("ultimo_bueno"):
    texto = f"Ya quedó tu primer respaldo de grabaciones en Google Drive ({ahora['gb']} GB), en la carpeta «Ónix respaldo»."
elif not ok and ahora["fallas_seguidas"] == 1:
    texto = "No pude respaldar tus grabaciones en Google Drive: " + msg[:300]
if texto:
    try:
        nube = json.load(open(os.path.expanduser("~/onix/nube/nube.json"), encoding="utf-8"))
        datos = json.dumps({"titulo": "Respaldo en Drive", "texto": texto, "id": "respaldo", "alarma": False}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{int(nube.get('puerto') or 8780)}/api/push", datos,
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + nube["token"]})
        urllib.request.urlopen(req, timeout=20)
    except Exception:
        pass
PY
}

if [ ! -x "$RCLONE" ]; then
    reportar 0 "falta rclone en la nube (corre RESPALDO_DRIVE.bat en tu PC)"
    exit 1
fi
if [ ! -d "$ORIGEN" ]; then
    reportar 0 "no encontré la carpeta de grabaciones en la nube"
    exit 1
fi

echo "=== $(date '+%F %T') respaldo" >> "$LOG"
"$RCLONE" copy "$ORIGEN" "$DESTINO" --update --exclude "_papelera/**" --transfers 2 --checkers 4 \
    --retries 3 --low-level-retries 10 --log-file "$LOG" --log-level NOTICE --stats 0
rc=$?
if [ $rc -eq 0 ]; then
    reportar 1 "listo"
else
    err=$(grep -a "ERROR" "$LOG" | tail -n 1 | cut -c1-250)
    reportar 0 "rclone terminó con error $rc. ${err:-Revisa ~/.onix/respaldo_drive.log}"
fi
exit $rc
