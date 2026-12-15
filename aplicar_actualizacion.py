"""Instala una actualización de Ónix (onix-actualizacion.zip) sobre la carpeta donde vive Ónix, sin tocar tus datos, y
la vuelve a abrir. Con Python (el mismo de Ónix), no con PowerShell: algunos antivirus (McAfee) bloquean PowerShell.

    pythonw aplicar_actualizacion.py --zip <zip> --destino <carpeta de Ónix> [--pid <Ónix que se está cerrando>]
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

NO_TOCAR_ARCHIVOS = {"config.json", "contactos.json", "nube_conexion.json", "actualizando.json"}
NO_TOCAR_CARPETAS = {".venv", "modelos", "__pycache__"}
SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0


def escribir(bitacora, texto):
    linea = time.strftime("%Y-%m-%d %H:%M:%S ") + texto
    try:
        with open(bitacora, "a", encoding="utf-8") as f:
            f.write(linea + "\n")
    except OSError:
        pass
    try:
        print(linea, flush=True)
    except Exception:
        pass


def vivo(pid):
    if not pid:
        return False
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                           creationflags=SIN_VENTANA)
        return str(pid) in (r.stdout or "")
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def procesos_python():
    """[(pid, línea de comandos)] de los python/pythonw. Windows 11 nuevo ya no trae wmic: si no está, se pregunta por
    PowerShell (CIM). Antes salía «no pude revisar procesos: [WinError 2]» en cada actualización."""
    try:
        r = subprocess.run(["wmic", "process", "where", "name='pythonw.exe' or name='python.exe'", "get",
                            "ProcessId,CommandLine", "/format:csv"], capture_output=True, text=True,
                           creationflags=SIN_VENTANA, timeout=20)
        lista = []
        for linea in (r.stdout or "").splitlines():
            partes = linea.strip().split(",")
            if len(partes) >= 3 and partes[-1].strip().isdigit():
                lista.append((int(partes[-1].strip()), linea))
        return lista
    except FileNotFoundError:
        pass
    orden = ("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | "
             "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", orden], capture_output=True, text=True,
                       creationflags=SIN_VENTANA, timeout=30)
    lista = []
    for linea in (r.stdout or "").splitlines():
        p, _, comando = linea.partition("|")
        if p.strip().isdigit():
            lista.append((int(p.strip()), comando))
    return lista


def cerrar_onix(pid, destino, bitacora):
    """Cierra la Ónix de esta carpeta: la que nos pasaron (espera a que se cierre sola) y, si no, por nombre."""
    if pid:
        for _ in range(20):
            if not vivo(pid):
                break
            time.sleep(0.5)
        if vivo(pid):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=SIN_VENTANA)
    if sys.platform == "win32":
        # a mano (sin pid): la Onix.exe de esta carpeta y el pythonw que corre su app.py
        subprocess.run(["taskkill", "/IM", "Onix.exe", "/F"], capture_output=True, creationflags=SIN_VENTANA)
        try:
            yo = os.getpid()
            for p, linea in procesos_python():
                if str(destino).lower() in linea.lower() and "app.py" in linea.lower() and p != yo:
                    subprocess.run(["taskkill", "/PID", str(p), "/F"], capture_output=True, creationflags=SIN_VENTANA)
        except Exception as e:
            escribir(bitacora, f"(no pude revisar procesos: {e})")
    time.sleep(1.5)
    escribir(bitacora, "Ónix cerrada")


def copiar(origen, destino, bitacora):
    n = 0
    for raiz, carpetas, archivos in os.walk(origen):
        carpetas[:] = [c for c in carpetas if c not in NO_TOCAR_CARPETAS]
        rel = Path(raiz).relative_to(origen)
        (destino / rel).mkdir(parents=True, exist_ok=True)
        for a in archivos:
            if a in NO_TOCAR_ARCHIVOS or a.endswith(".log"):
                continue
            for intento in range(5):
                try:
                    shutil.copy2(Path(raiz) / a, destino / rel / a)
                    n += 1
                    break
                except OSError as e:
                    if intento == 4:
                        escribir(bitacora, f"No pude copiar {rel / a}: {e}")
                    time.sleep(0.6)
    escribir(bitacora, f"Copiados {n} archivos")


def abrir_onix(destino, bitacora):
    exe = destino / "Onix.exe"
    if exe.exists():
        cmd = [str(exe), "--reiniciar"]
    else:
        cmd = [str(destino / ".venv" / "Scripts" / "pythonw.exe"), str(destino / "app.py"), "--reiniciar"]
    subprocess.Popen(cmd, cwd=str(destino), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, creationflags=0x00000008 | 0x00000200)
    escribir(bitacora, "Ónix abierta otra vez")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--zip", default=str(Path(os.environ.get("LOCALAPPDATA", "")) / "onix-actualizacion.zip"))
    p.add_argument("--destino", default=str(Path(os.environ.get("LOCALAPPDATA", "")) / "Onix"))
    p.add_argument("--pid", type=int, default=0)
    a = p.parse_args(argv)
    destino, zip_ = Path(a.destino), Path(a.zip)
    bitacora = destino / "actualizacion.log"
    escribir(bitacora, f"Actualizando Ónix en {destino} con {zip_}")
    if not zip_.exists():
        escribir(bitacora, "No encuentro la actualización")
        return 1
    if not (destino / "app.py").exists():
        escribir(bitacora, "Ahí no hay una instalación de Ónix")
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="onix-act-"))
    try:
        with zipfile.ZipFile(zip_) as z:
            z.extractall(tmp)
        origen = tmp / "onix"
        if not (origen / "app.py").exists():
            escribir(bitacora, "La actualización no trae onix/app.py")
            return 1
        cerrar_onix(a.pid, destino, bitacora)
        copiar(origen, destino, bitacora)
        try:                                   # que la Ónix nueva avise en la app que ya volvió (aunque la vieja no lo supiera)
            import json
            marca = destino / "actualizando.json"    # junto a config.json (ahí la busca app.py al arrancar)
            previa = {}
            try:
                previa = json.loads(marca.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            # la que dejó Ónix al darle Actualizar (trae de qué versión venía) se respeta si es de ahorita; una vieja
            # de otra vez se cambia por una nueva: si no, Ónix la veía de hace horas y no avisaba nada
            if not previa or time.time() - float(previa.get("t") or 0) > 1800:
                marca.write_text(json.dumps({"de": "", "a": "", "t": time.time()}), encoding="utf-8")
        except OSError:
            pass
        py = destino / ".venv" / "Scripts" / ("python.exe" if sys.platform == "win32" else "python")
        if py.exists():
            # versión exacta y hash (requirements.lock); si no aplica en esta compu, las versiones fijas sin hash
            r = None
            if (destino / "requirements.lock").exists():
                r = subprocess.run([str(py), "-m", "pip", "install", "-q", "--require-hashes", "-r",
                                    str(destino / "requirements.lock")], cwd=str(destino), capture_output=True,
                                   text=True, creationflags=SIN_VENTANA, timeout=1800)
            if r is None or r.returncode != 0:
                r = subprocess.run([str(py), "-m", "pip", "install", "-q", "-r", str(destino / "requirements.txt")],
                                   cwd=str(destino), capture_output=True, text=True, creationflags=SIN_VENTANA, timeout=1800)
            escribir(bitacora, "Librerías al día" if r.returncode == 0 else f"pip: {(r.stderr or '')[-400:]}")
        abrir_onix(destino, bitacora)
        try:
            zip_.unlink()
        except OSError:
            pass
        escribir(bitacora, "Listo")
        return 0
    except Exception as e:
        escribir(bitacora, f"Falló: {e.__class__.__name__}: {e}")
        try:
            abrir_onix(destino, bitacora)            # que no se quede sin Ónix
        except Exception:
            pass
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
