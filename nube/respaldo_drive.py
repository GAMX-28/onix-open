"""Respaldo automático de tus grabaciones a Google Drive, desde la nube (cada 6 horas).

    python nube/respaldo_drive.py conectar   la primera vez: abre tu navegador para que le des permiso a Drive,
                                             instala rclone en la nube, deja el respaldo programado y corre el primero
    python nube/respaldo_drive.py estado     cuándo fue el último respaldo y cuánto pesa
    python nube/respaldo_drive.py ahora      corre un respaldo ya (en la nube, en segundo plano)

Lo corre nube\\RESPALDO_DRIVE.bat.

Seguridad:
- El permiso que pide es «drive.file»: rclone solo puede ver y tocar los archivos que él mismo subió. El resto de
  tu Drive (tus documentos, fotos, etc.) no lo ve.
- El permiso (token) nunca sale en pantalla ni en la línea de comandos: se crea en una carpeta temporal de tu PC,
  viaja a la nube por SSH (Tailscale) por la entrada estándar y se borra de tu PC. En la nube queda en
  ~/.config/rclone/rclone.conf, que solo tu usuario puede leer.
- rclone se baja de downloads.rclone.org y se revisa contra su lista oficial de SHA256 antes de usarlo.
- Para quitarle el permiso: myaccount.google.com/permissions > rclone > Quitar acceso.
"""
import configparser
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

import os as _os
from pathlib import Path as _P
SERVIDOR = _os.environ.get("ONIX_NUBE_SSH") or ("ubuntu@" + ((_P.home() / ".onix" / "nube_host").read_text().strip()
           if (_P.home() / ".onix" / "nube_host").exists() else "100.64.0.10"))
AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI / "respaldo_drive.sh"
BASE_PC = Path.home() / ".onix" / "rclone"
DESCARGAS = "https://downloads.rclone.org"


def _bajar(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "onix-respaldo"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _rclone_pc():
    """rclone.exe en ~/.onix/rclone (lo baja la primera vez, revisando su SHA256)."""
    exe = BASE_PC / "rclone.exe"
    if exe.exists():
        return exe
    version = _bajar(f"{DESCARGAS}/version.txt", 30).decode().split()[-1].strip()      # «rclone v1.xx.x»
    nombre = f"rclone-{version}-windows-amd64.zip"
    print(f"Bajando rclone {version} para tu PC...")
    datos = _bajar(f"{DESCARGAS}/{version}/{nombre}")
    sumas = _bajar(f"{DESCARGAS}/{version}/SHA256SUMS", 30).decode("utf-8", "ignore")
    esperado = next((l.split()[0] for l in sumas.splitlines() if l.strip().endswith(nombre)), None)
    if not esperado or hashlib.sha256(datos).hexdigest() != esperado:
        sys.exit("El rclone que bajé no coincide con su SHA256 oficial. No lo uso.")
    BASE_PC.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        miembro = next(n for n in z.namelist() if n.endswith("/rclone.exe"))
        with z.open(miembro) as src, open(exe, "wb") as dst:
            shutil.copyfileobj(src, dst)
    return exe


def _permiso_drive():
    """Abre tu navegador para que entres con tu cuenta de Google y le des permiso. Regresa el token (texto JSON)."""
    exe = _rclone_pc()
    with tempfile.TemporaryDirectory() as d:
        conf = Path(d) / "rclone.conf"
        print("\nSe va a abrir tu navegador: entra con tu cuenta de Google y dale «Permitir».")
        print("(rclone solo podrá ver lo que él mismo suba a tu Drive, nada más.)\n")
        # stdout se tira: al final rclone imprime la config CON el token. El link por si no se abre el navegador
        # sale por stderr, que sí se ve.
        try:
            r = subprocess.run([str(exe), "config", "create", "respaldo", "drive", "scope=drive.file",
                                "--config", str(conf)], stdout=subprocess.DEVNULL, timeout=600)
        except subprocess.TimeoutExpired:
            sys.exit("Pasaron 10 minutos sin que se completara el permiso. Corre otra vez RESPALDO_DRIVE.bat.")
        if r.returncode != 0 or not conf.exists():
            sys.exit("No se completó el permiso de Google Drive.")
        c = configparser.ConfigParser(interpolation=None)
        c.read(conf, encoding="utf-8")
        token = c.get("respaldo", "token", fallback="")
    if '"refresh_token"' not in token:
        sys.exit("Google no regresó el permiso completo. Intenta otra vez.")
    return token


# En la nube: recibe el token por la entrada estándar, instala rclone si falta, guarda la config (600),
# programa el respaldo cada 6 horas y corre el primero en segundo plano.
REMOTO = r'''
import configparser, hashlib, io, json, os, stat, subprocess, sys, urllib.request, zipfile
token = sys.stdin.read().strip()
casa = os.path.expanduser("~")
binario = os.path.join(casa, ".local/bin/rclone")
D = "https://downloads.rclone.org"
def bajar(u, t=180):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "onix-respaldo"}), timeout=t).read()
if not os.path.exists(binario):
    arq = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "amd64"}.get(os.uname().machine, "amd64")
    v = bajar(D + "/version.txt", 30).decode().split()[-1].strip()
    nombre = "rclone-%s-linux-%s.zip" % (v, arq)
    datos = bajar("%s/%s/%s" % (D, v, nombre))
    sumas = bajar("%s/%s/SHA256SUMS" % (D, v), 30).decode("utf-8", "ignore")
    esperado = next((l.split()[0] for l in sumas.splitlines() if l.strip().endswith(nombre)), None)
    if not esperado or hashlib.sha256(datos).hexdigest() != esperado:
        sys.exit("rclone no coincide con su SHA256")
    os.makedirs(os.path.dirname(binario), exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        m = next(n for n in z.namelist() if n.endswith("/rclone"))
        open(binario, "wb").write(z.read(m))
    os.chmod(binario, 0o755)
    print("rclone instalado", v)
conf_dir = os.path.join(casa, ".config/rclone")
os.makedirs(conf_dir, exist_ok=True)
os.chmod(conf_dir, 0o700)
conf = os.path.join(conf_dir, "rclone.conf")
c = configparser.ConfigParser(interpolation=None)
if os.path.exists(conf):
    c.read(conf, encoding="utf-8")
c["respaldo"] = {"type": "drive", "scope": "drive.file", "token": token}
tmp = conf + ".tmp"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
    c.write(f)
os.replace(tmp, conf)
os.chmod(conf, 0o600)
print("permiso guardado")
linea = "17 */6 * * * /bin/bash %s/onix/nube/respaldo_drive.sh >/dev/null 2>&1" % casa
actual = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
nuevas = [l for l in actual.splitlines() if "respaldo_drive.sh" not in l] + [linea]
subprocess.run(["crontab", "-"], input="\n".join(nuevas) + "\n", text=True, check=True)
print("programado cada 6 horas")
subprocess.Popen(["/bin/bash", os.path.join(casa, "onix/nube/respaldo_drive.sh")], stdout=subprocess.DEVNULL,
                 stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
print("primer respaldo corriendo")
'''


def _ssh(comando, entrada=None, timeout=600):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", SERVIDOR, comando], input=entrada, text=True,
                          capture_output=True, timeout=timeout)


def _comillas(codigo):
    return "'" + codigo.replace("'", "'\"'\"'") + "'"


def conectar():
    token = _permiso_drive()
    # el script del respaldo va primero (por si todavía no corres SUBIR_A_NUBE)
    r = _ssh("mkdir -p ~/onix/nube && cat > ~/onix/nube/respaldo_drive.sh && chmod 755 ~/onix/nube/respaldo_drive.sh",
             SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n"))
    if r.returncode != 0:
        sys.exit("No pude copiar el script a la nube: " + r.stderr.strip()[-300:])
    r = _ssh("python3 -c " + _comillas(REMOTO), token)
    if r.returncode != 0:
        sys.exit("No se pudo dejar listo en la nube: " + (r.stderr or r.stdout).strip()[-300:])
    for l in r.stdout.strip().splitlines():
        print("Nube: " + l)
    print("\nListo. Cuando termine el primer respaldo te llega un aviso a la app.")
    print("Tus grabaciones quedan en Google Drive > «Ónix respaldo».")


def estado():
    r = _ssh("cat ~/.onix/respaldo_drive.json 2>/dev/null; echo; crontab -l 2>/dev/null | grep -c respaldo_drive.sh",
             timeout=30)
    lineas = [l for l in r.stdout.splitlines() if l.strip()]
    programado = lineas and lineas[-1].strip().isdigit() and int(lineas[-1]) > 0
    try:
        e = json.loads(lineas[0]) if lineas and lineas[0].startswith("{") else None
    except ValueError:
        e = None
    if not e:
        print("Todavía no hay ningún respaldo." + ("" if programado else " Corre: RESPALDO_DRIVE.bat"))
        return
    cuando = time.strftime("%d/%m %H:%M", time.localtime(e["t"]))
    print(f"Último intento: {cuando} -> {'bien' if e['ok'] else 'FALLÓ: ' + e.get('mensaje', '')}")
    if e.get("ultimo_bueno"):
        print("Último respaldo bueno: " + time.strftime("%d/%m %H:%M", time.localtime(e["ultimo_bueno"])))
    print(f"Tus grabaciones pesan {e.get('gb', 0)} GB (Google Drive gratis da 15 GB, compartidos con Gmail y Fotos)")
    print("Programado cada 6 horas: " + ("sí" if programado else "NO, corre RESPALDO_DRIVE.bat"))


def ahora():
    r = _ssh("setsid nohup /bin/bash ~/onix/nube/respaldo_drive.sh >/dev/null 2>&1 < /dev/null & echo ok", timeout=30)
    print("Respaldo corriendo en la nube. Revisa con: RESPALDO_DRIVE.bat estado" if "ok" in r.stdout
          else "No pude arrancarlo: " + r.stderr.strip())


if __name__ == "__main__":
    que = (sys.argv[1] if len(sys.argv) > 1 else "conectar").lower()
    {"conectar": conectar, "estado": estado, "ahora": ahora}.get(que, conectar)()
