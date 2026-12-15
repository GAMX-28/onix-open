"""El instalador de Windows puede tener semanas: esto baja de tu nube la versión más nueva de Ónix (el mismo zip con
el que se actualizan las PC, firmado por GAMZ) y la pone encima antes de conectar la PC. Así una compu recién
instalada nunca arranca con código viejo (le pasó a un cliente: el instalador traía un vincular.py de antes del
arreglo de Cloudflare y no se pudo conectar).

    python instalador_al_dia.py fernando.onixpin.com

Sin firma válida no toca nada. Si algo falla, sale con 0 igual: se queda la versión del instalador y Ónix se
actualiza sola desde tu nube después.
"""
import json
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))


def _base(direccion):
    d = str(direccion or "").strip().rstrip("/")
    if not d:
        return ""
    return d if "://" in d else "https://" + d


def version_local():
    try:
        import re
        texto = (AQUI / "app.py").read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'^VERSION = "([^"]+)"', texto, re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


def poner_al_dia(direccion, destino=AQUI, abrir=None, decir=print):
    """(ok, texto). abrir: para las pruebas (por defecto, la salida segura de Ónix)."""
    from nucleo import actualizar as AC
    from nucleo import firma as F
    base = _base(direccion)
    if not base:
        return False, "Sin dirección"
    if abrir is None:
        from nucleo import nube_segura as NS
        abrir = NS.abrir
    with abrir(urllib.request.Request(base + "/descargar/hay"), timeout=20) as r:
        info = json.loads(r.read() or b"{}")
    v = str(info.get("actualizacion") or "")
    actual = version_local()
    if not v:
        return False, "Tu nube todavía no tiene versión para las PC"
    if actual and AC._numeros(v) <= AC._numeros(actual):
        return True, f"Ya es la más nueva ({actual})"
    tmp = Path(tempfile.mkdtemp(prefix="onix-al-dia-"))
    try:
        zip_, firma = tmp / "onix.zip", tmp / "onix.zip.firma"
        decir(f"Bajando la versión {v} de tu nube")
        with abrir(urllib.request.Request(base + f"/descargar/onix-actualizacion.zip?t={int(time.time())}"),
                   timeout=900) as r, open(zip_, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
        with abrir(urllib.request.Request(base + f"/descargar/onix-actualizacion.zip.firma?t={int(time.time())}"),
                   timeout=30) as r:
            firma.write_bytes(r.read(64 * 1024))
        if AC.version_en_zip(zip_) != v:
            return False, "La versión llegó incompleta"
        ok, por_que = F.revisar_zip(zip_, v, firma)
        if not ok:
            return False, f"La versión de tu nube no pasó la revisión de firma: {por_que}"
        with zipfile.ZipFile(zip_) as z:
            z.extractall(tmp / "x")
        origen = tmp / "x" / "onix"
        if not (origen / "app.py").exists():
            return False, "La versión no trae onix/app.py"
        import aplicar_actualizacion as AA
        AA.copiar(origen, Path(destino), Path(destino) / "instalacion.log")
        return True, f"Quedó la versión {v} (el instalador traía {actual or 'otra'})"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        ok, texto = poner_al_dia(argv[0] if argv else "")
    except Exception as e:
        ok, texto = False, f"No se pudo bajar la versión nueva ({e.__class__.__name__}: {e})"
    print(("Al día: " if ok else "Sin poner al día: ") + texto, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
