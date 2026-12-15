"""Tus grabaciones iguales en la PC y en la nube, solas.

- Lo que grabas o cambias en la PC sube a la nube (para verlo en la app del cel).
- Lo que se resumió en la nube con la PC apagada, o lo que editaste en la app, baja a la PC.
- Si una grabación cambió en los dos lados, gana la versión más nueva.
- Nunca borra nada de verdad: lo que mandas a la papelera en un lado (la app o la PC) se va a la papelera del otro.
  Todo viaja por Tailscale (ssh a la nube).
- Los nombres de las voces (~/.onix/voces.json) también se emparejan: gana el cambio más nuevo de cada nombre, y un
  nombre que borraste en un lado se borra en el otro (voces_olvidadas.json).

Corre solo en la PC: al terminar cada grabación y cada 20 minutos. También a mano con nube\\SUBIR_GRABACIONES.bat.
"""
import ctypes
import json
import logging
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")
from nucleo import mi_nube as _mi_nube
SERVIDOR = _mi_nube.ssh()
NUBE = "~/Desktop/Ónix/Clases y juntas"          # donde la Ónix de la nube busca sus grabaciones
VIGILAR = ("datos.json", "segmentos.json", "Transcripción.txt")
CADA = 20 * 60
_candado = threading.Lock()
_despierta = threading.Event()
_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0


def raiz_pc():
    base = None
    if sys.platform == "win32":
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0:   # respeta OneDrive
            base = Path(buf.value)
    return (base or Path.home() / "Desktop") / "Ónix" / "Clases y juntas"


def _estado(carpeta):
    """(huella, cuándo cambió) de una grabación, con los archivos que importan."""
    partes, t = [], 0.0
    for n in VIGILAR:
        p = Path(carpeta) / n
        if p.exists():
            st = p.stat()
            partes.append(f"{n}:{st.st_size}")
            t = max(t, st.st_mtime)
    return "|".join(partes), t


def _locales():
    raiz = raiz_pc()
    if not raiz.is_dir():
        return raiz, {}
    return raiz, {d.name: _estado(d) for d in raiz.iterdir() if d.is_dir() and not d.name.startswith(("_", "."))}


_LISTA = r'''
import json, os
from pathlib import Path
raiz = Path(os.path.expanduser(%r)); raiz.mkdir(parents=True, exist_ok=True)
out = {}
for d in raiz.iterdir():
    if d.is_dir() and not d.name.startswith(("_", ".")):
        partes, t = [], 0.0
        for n in %r:
            p = d / n
            if p.exists():
                st = p.stat(); partes.append(f"{n}:{st.st_size}"); t = max(t, st.st_mtime)
        out[d.name] = ["|".join(partes), t]
pap = raiz / "_papelera"
borradas = sorted({__import__("re").sub(r" \(\d+\)$", "", d.name) for d in pap.iterdir() if d.is_dir()}) if pap.is_dir() else []
print(json.dumps({"carpetas": out, "papelera": borradas}))
'''

_PONER = r'''
import os, tarfile, urllib.request
from pathlib import Path
raiz = Path(os.path.expanduser(%r)); raiz.mkdir(parents=True, exist_ok=True)
paquete = Path("/tmp/onix-grabaciones.tgz")
with tarfile.open(paquete, "r:gz") as tar:
    for m in tar.getmembers():                      # nada fuera de la carpeta de grabaciones
        destino = (raiz / m.name).resolve()
        if not str(destino).startswith(str(raiz.resolve()) + os.sep) or m.issym() or m.islnk():
            raise SystemExit("paquete raro: " + m.name)
    tar.extractall(raiz)
paquete.unlink()
try:
    urllib.request.urlopen("http://127.0.0.1:8768/api/lista?sincronizar=1", timeout=60).read()
except Exception:
    pass
print("OK")
'''

# mandar a la papelera de la nube lo que borraste en la PC (nunca se borra de verdad, solo se mueve)
_A_PAPELERA = r'''
import json, os, shutil, time, urllib.request
from pathlib import Path
raiz = Path(os.path.expanduser(%r)); pap = raiz / "_papelera"; pap.mkdir(exist_ok=True)
for n in json.loads(%r):
    d = raiz / n
    if d.is_dir() and d.parent == raiz:
        destino = pap / n
        if destino.exists():
            destino = pap / f"{n} ({int(time.time())})"
        shutil.move(str(d), str(destino))
try:
    urllib.request.urlopen("http://127.0.0.1:8768/api/lista?sincronizar=1", timeout=60).read()
except Exception:
    pass
print("OK")
'''

_EMPACAR = r'''
import json, os, sys, tarfile
from pathlib import Path
raiz = Path(os.path.expanduser(%r))
nombres = json.loads(%r)
with tarfile.open("/tmp/onix-grabaciones-bajar.tgz", "w:gz", format=tarfile.PAX_FORMAT) as tar:
    for n in nombres:
        d = raiz / n
        if d.is_dir() and d.parent == raiz:
            tar.add(d, arcname=n)
print("OK")
'''


_VOCES_LEER = r'''
import json, os
from pathlib import Path
d = Path(os.path.expanduser("~/.onix"))
def leer(n):
    try:
        return json.loads((d / n).read_text(encoding="utf-8"))
    except Exception:
        return {}
print(json.dumps({"voces": leer("voces.json"), "olvidadas": leer("voces_olvidadas.json")}))
'''

_VOCES_PONER = r'''
import json, os
from pathlib import Path
d = Path(os.path.expanduser("~/.onix")); d.mkdir(parents=True, exist_ok=True)
datos = json.loads(%r)
for n in ("voces.json", "voces_olvidadas.json"):
    tmp = d / (n + ".tmp")
    tmp.write_text(json.dumps(datos[n]), encoding="utf-8")
    os.replace(tmp, d / n)
print("OK")
'''
_DIR_VOCES = Path.home() / ".onix"


def _leer_local(n):
    try:
        return json.loads((_DIR_VOCES / n).read_text(encoding="utf-8"))
    except Exception:
        return {}


def mezclar_voces(a, oa, b, ob):
    """Junta dos juegos de voces. Por nombre gana el más nuevo ("t"; si no hay, el que tiene más muestras).
    Un nombre borrado después de su último cambio se queda borrado."""
    olvidadas = dict(oa)
    for k, t in ob.items():
        olvidadas[k] = max(t, olvidadas.get(k, 0))
    voces = {}
    for k in set(a) | set(b):
        cands = [x for x in (a.get(k), b.get(k)) if isinstance(x, dict) and x.get("huella")]
        if not cands:
            continue
        mejor = max(cands, key=lambda x: (x.get("t", 0), x.get("n", 1)))
        if olvidadas.get(k, 0) >= mejor.get("t", 0) and k in olvidadas:
            continue
        voces[k] = mejor
    olvidadas = {k: t for k, t in olvidadas.items() if k not in voces}
    return voces, olvidadas


def _sincronizar_voces():
    """Empareja los nombres de las voces. Regresa cuántos nombres cambiaron en total."""
    r = _ssh(_VOCES_LEER, timeout=60)
    if r.returncode != 0:
        return 0
    alla = json.loads(r.stdout.decode("utf-8") or "{}")
    va, oa = _leer_local("voces.json"), _leer_local("voces_olvidadas.json")
    vb, ob = alla.get("voces") or {}, alla.get("olvidadas") or {}
    voces, olvidadas = mezclar_voces(va, oa, vb, ob)
    cambios = 0
    if (voces, olvidadas) != (va, oa):
        _DIR_VOCES.mkdir(parents=True, exist_ok=True)
        for n, dat in (("voces.json", voces), ("voces_olvidadas.json", olvidadas)):
            tmp = _DIR_VOCES / (n + ".tmp")
            tmp.write_text(json.dumps(dat), encoding="utf-8")
            os.replace(tmp, _DIR_VOCES / n)
        cambios += 1
    if (voces, olvidadas) != (vb, ob):
        paquete = json.dumps({"voces.json": voces, "voces_olvidadas.json": olvidadas})
        if b"OK" not in _ssh(_VOCES_PONER % (paquete,), timeout=120).stdout:
            log.warning("Voces a la nube: no se pudieron guardar")
            return cambios
        cambios += 1
    if cambios:
        log.info("Voces emparejadas: %d nombres en total", len(voces))
    return cambios


_ARCHIVO_LEER = r'''
import json, os
from pathlib import Path
p = Path(os.path.expanduser("~/.onix")) / %r
if not p.exists():
    print("NO")
else:
    try:
        json.loads(p.read_text(encoding="utf-8"))
        print(p.read_text(encoding="utf-8"))
    except Exception:
        print("ERR")
'''

_ARCHIVO_PONER = r'''
import json, os
from pathlib import Path
d = Path(os.path.expanduser("~/.onix")); d.mkdir(parents=True, exist_ok=True)
tmp = d / (%r + ".tmp")
tmp.write_text(%r, encoding="utf-8")
os.replace(tmp, d / %r)
print("OK")
'''


def _sincronizar_plantillas():
    """Las plantillas de notas (~/.onix/plantillas.json) iguales en los dos lados: las que creas o cambias en la
    app del cel se guardan en la nube, las de la PC en la PC; aquí se juntan (gana el cambio más nuevo)."""
    from nucleo import notas as NT
    r = _ssh(_ARCHIVO_LEER % ("plantillas.json",), timeout=60)
    if r.returncode != 0:
        return 0
    salida = r.stdout.decode("utf-8").strip()
    if salida == "ERR" or not salida:
        return 0                                   # allá está mal o no contestó: mejor no tocar nada
    try:
        alla = {} if salida == "NO" else json.loads(salida)
    except ValueError:
        return 0
    try:
        aca = NT._leer_usuario(estricto=True)
    except Exception:
        return 0
    junto = NT.mezclar_plantillas(aca, alla)
    cambios = 0
    texto = json.dumps(junto, ensure_ascii=False, indent=1)
    if junto != aca:
        tmp = _DIR_VOCES / "plantillas.json.tmp"
        tmp.write_text(texto, encoding="utf-8")
        os.replace(tmp, _DIR_VOCES / "plantillas.json")
        cambios += 1
    if junto != alla:
        if b"OK" not in _ssh(_ARCHIVO_PONER % ("plantillas.json", texto, "plantillas.json"), timeout=120).stdout:
            log.warning("Plantillas a la nube: no se pudieron guardar")
            return cambios
        cambios += 1
    return cambios


_PENDIENTES_TOMAR = r'''
import os
from pathlib import Path
p = Path(os.path.expanduser("~/.onix/pendientes_pc.json"))
if p.exists():
    t = p.with_name("pendientes_pc.tomados")
    os.replace(p, t)
    print(t.read_text(encoding="utf-8"))
    t.unlink()
else:
    print("[]")
'''


def _traer_pendientes():
    """Lo que cambiaste desde el cel con tu PC apagada (ajustes, claves, firma) se quedó en la nube: aquí se trae a
    ~/.onix/pendientes_de_la_nube.json y Ónix lo aplica (claves_cel.aplicar_local)."""
    r = _ssh(_PENDIENTES_TOMAR, timeout=60)
    if r.returncode != 0:
        return 0
    try:
        cola = json.loads(r.stdout.decode("utf-8") or "[]")
    except ValueError:
        return 0
    if not cola:
        return 0
    local = _DIR_VOCES / "pendientes_de_la_nube.json"
    try:
        antes = json.loads(local.read_text(encoding="utf-8"))
    except Exception:
        antes = []
    tmp = local.with_name(local.name + ".tmp")
    tmp.write_text(json.dumps(antes + cola, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, local)
    log.info("Traje %d cambio(s) que hiciste desde el cel con la PC apagada", len(cola))
    return len(cola)


def _ssh(script, timeout=120):
    return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", SERVIDOR, "python3 -"],
                          input=script.encode("utf-8"), capture_output=True, timeout=timeout,
                          creationflags=_SIN_VENTANA)


def _scp(origen, destino, timeout=1800):
    return subprocess.run(["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", origen, destino],
                          capture_output=True, timeout=timeout, creationflags=_SIN_VENTANA)


def _extraer_seguro(paquete, raiz):
    raiz.mkdir(parents=True, exist_ok=True)
    base = str(raiz.resolve()) + os.sep
    with tarfile.open(paquete, "r:gz") as tar:
        miembros = tar.getmembers()
        for m in miembros:
            if not str((raiz / m.name).resolve()).startswith(base) or m.issym() or m.islnk():
                raise RuntimeError("paquete raro: " + m.name)
        tar.extractall(raiz, members=miembros)


def sincronizar(avisar=print):
    """Empareja PC y nube. Regresa (subidas, bajadas) o None si no se pudo hablar con la nube."""
    from nucleo import eventos as EV
    if not EV.nube_por_ssh():
        return None
    with _candado:
        raiz, aqui = _locales()
        r = _ssh(_LISTA % (NUBE, VIGILAR), timeout=60)
        if r.returncode != 0:
            avisar("No pude entrar a la nube. Revisa que Tailscale esté prendido.")
            log.info("Grabaciones a la nube: no contestó (%s)", r.stderr.decode("utf-8", "ignore")[-160:].strip())
            return None
        crudo = json.loads(r.stdout.decode("utf-8") or "{}")
        if "carpetas" in crudo:
            alla = {n: tuple(v) for n, v in crudo["carpetas"].items()}
            papelera_nube = set(crudo.get("papelera") or [])
        else:                                       # la nube todavía con el script viejo
            alla, papelera_nube = {n: tuple(v) for n, v in crudo.items()}, set()
        # lo que borraste en un lado se va a la papelera del otro (una sola vez: si luego la regresas a mano, se queda)
        try:
            raiz, aqui, alla = _borrados(raiz, aqui, alla, papelera_nube)
        except Exception as e:
            log.warning("Grabaciones borradas: %s", e)
        try:
            _sincronizar_voces()
        except Exception as e:
            log.warning("Voces a la nube: %s", e)
        try:
            _sincronizar_plantillas()
        except Exception as e:
            log.warning("Plantillas a la nube: %s", e)

        subir = [n for n, (h, t) in aqui.items() if n not in alla or (h != alla[n][0] and t > alla[n][1] + 2)]
        bajar = [n for n, (h, t) in alla.items() if n not in aqui or (h != aqui[n][0] and t > aqui[n][1] + 2)]
        if not subir and not bajar:
            avisar(f"Todo igual: {len(aqui)} grabaciones en la PC y {len(alla)} en la nube.")
            return 0, 0

        tmp = Path(tempfile.gettempdir())
        if subir:
            paquete = tmp / "onix-grabaciones.tgz"
            with tarfile.open(paquete, "w:gz", format=tarfile.PAX_FORMAT) as tar:
                for n in subir:
                    tar.add(raiz / n, arcname=n)
            avisar(f"Subiendo {len(subir)} a la nube ({paquete.stat().st_size / 1e6:.1f} MB)...")
            ok = _scp(str(paquete), f"{SERVIDOR}:/tmp/onix-grabaciones.tgz").returncode == 0
            ok = ok and b"OK" in _ssh(_PONER % (NUBE,), timeout=600).stdout
            paquete.unlink(missing_ok=True)
            if not ok:
                avisar("Falló la subida a la nube; lo intento la próxima vez.")
                subir = []
        if bajar:
            avisar(f"Bajando {len(bajar)} de la nube...")
            paquete = tmp / "onix-grabaciones-bajar.tgz"
            ok = b"OK" in _ssh(_EMPACAR % (NUBE, json.dumps(bajar)), timeout=600).stdout
            ok = ok and _scp(f"{SERVIDOR}:/tmp/onix-grabaciones-bajar.tgz", str(paquete)).returncode == 0
            if ok:
                try:
                    _extraer_seguro(paquete, raiz)
                    try:
                        from nucleo import biblioteca as BI
                        BI.sincronizar()
                    except Exception:
                        pass
                except Exception as e:
                    log.warning("Grabaciones de la nube: %s", e)
                    ok = False
            paquete.unlink(missing_ok=True)
            if not ok:
                avisar("Falló la bajada de la nube; lo intento la próxima vez.")
                bajar = []
        log.info("Grabaciones: %d subidas a la nube, %d bajadas a la PC", len(subir), len(bajar))
        avisar(f"Listo: {len(subir)} subidas a la nube y {len(bajar)} bajadas a tu PC.")
        return len(subir), len(bajar)


_APLICADAS = Path.home() / ".onix" / "borradas_aplicadas.json"


def _borrados(raiz, aqui, alla, papelera_nube):
    """Empareja las papeleras. Regresa (raiz, aqui, alla) ya sin lo borrado."""
    import re as _re
    import shutil
    try:
        aplicadas = set(json.loads(_APLICADAS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        aplicadas = set()
    pap = raiz / "_papelera"
    papelera_pc = {_re.sub(r" \(\d+\)$", "", d.name) for d in pap.iterdir() if d.is_dir()} if pap.is_dir() else set()
    # borradas en la nube (desde la app) que siguen en la PC: a la papelera de la PC
    for n in sorted((papelera_nube & set(aqui)) - aplicadas):
        pap.mkdir(exist_ok=True)
        destino = pap / n if not (pap / n).exists() else pap / f"{n} ({int(time.time())})"
        shutil.move(str(raiz / n), str(destino))
        aqui.pop(n, None)
        aplicadas.add(n)
        log.info("Grabaciones: «%s» la borraste en la app, la mandé a la papelera de la PC", n)
    # borradas en la PC que siguen en la nube: a la papelera de la nube
    mandar = sorted((papelera_pc & set(alla)) - aplicadas - set(aqui))
    if mandar and b"OK" in _ssh(_A_PAPELERA % (NUBE, json.dumps(mandar)), timeout=120).stdout:
        for n in mandar:
            alla.pop(n, None)
            aplicadas.add(n)
        log.info("Grabaciones: %d borradas en la PC, también a la papelera de la nube", len(mandar))
    # aunque ya se haya aplicado, lo que está en una papelera no viaja al otro lado
    for n in papelera_nube - set(aqui):
        alla.pop(n, None)
    try:
        _APLICADAS.parent.mkdir(parents=True, exist_ok=True)
        _APLICADAS.write_text(json.dumps(sorted(aplicadas)[-2000:]), encoding="utf-8")
    except OSError:
        pass
    if any(n in aplicadas for n in papelera_nube):
        try:
            from nucleo import biblioteca as BI
            BI.sincronizar()                            # que también desaparezca de la página de la PC
        except Exception:
            pass
    return raiz, aqui, alla



def subir_http(carpeta, espera=900):
    """Sube UNA grabación ya hecha (su carpeta completa) a tu nube por HTTPS con el token de esta compu, para que
    salga en Grabaciones de la app. Sirve en la Mac y en las PCs de clientes, que no entran por SSH.
    Regresa True si la nube la guardó."""
    import io
    import urllib.request
    from urllib.parse import quote
    from nucleo import eventos as EV, nube_segura as NS
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return False
    url, token = EV.destino()
    if not url or not token:                              # corriendo suelto (sin Ónix): de config.json
        try:
            from nucleo import rutas
            n = json.loads(rutas.CONFIG.read_text(encoding="utf-8")).get("nube") or {}
            url, token = (n.get("url") or "").strip(), (n.get("token") or "").strip()
        except Exception:
            pass
    if not url or not token:
        log.info("Grabación a la nube: esta compu no tiene nube configurada")
        return False
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in sorted(carpeta.rglob("*")):
            if f.is_file() and not f.is_symlink() and not f.name.startswith("."):
                tar.add(str(f), arcname=str(Path(carpeta.name) / f.relative_to(carpeta)))
    req = urllib.request.Request(url.rstrip("/") + "/api/grabaciones/subir?nombre=" + quote(carpeta.name, safe=""),
                                 data=buf.getvalue(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/gzip"})
    try:
        with NS.abrir(req, timeout=espera) as r:
            ok = bool(json.loads(r.read().decode("utf-8") or "{}").get("ok"))
    except Exception as e:
        log.warning("Grabación a la nube (%s): %s", carpeta.name, e)
        return False
    log.info("Grabación a la nube: %s %s (%d KB)", carpeta.name, "subida" if ok else "NO se guardó",
             len(buf.getvalue()) // 1024)
    return ok


def _a_m4a(datos, tipo=""):
    """Un WAV (o PCM de 16 kHz) a AAC mono de 48 kbps con PyAV, para no subir 275 MB por 2 h de clase (queda ~45 MB).
    Si no se puede, regresa (datos, tipo) tal cual."""
    import io
    try:
        import av
        import numpy as np
        if datos[:4] == b"RIFF":
            import wave
            with wave.open(io.BytesIO(datos)) as w:
                if w.getnchannels() != 1 or w.getsampwidth() != 2:
                    return datos, tipo
                tasa, pcm = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        else:
            return datos, tipo
        sal = io.BytesIO()
        with av.open(sal, "w", format="ipod") as cont:
            st = cont.add_stream("aac", rate=tasa)
            st.bit_rate = 48000
            st.layout = "mono"
            rem = av.AudioResampler(format="fltp", layout="mono", rate=tasa)
            for i in range(0, len(pcm), tasa * 20):
                fr = av.AudioFrame.from_ndarray(pcm[i:i + tasa * 20].reshape(1, -1), format="s16", layout="mono")
                fr.sample_rate = tasa
                for f in rem.resample(fr):
                    for paq in st.encode(f):
                        cont.mux(paq)
            for f in rem.resample(None) or []:
                for paq in st.encode(f):
                    cont.mux(paq)
            for paq in st.encode(None):
                cont.mux(paq)
        return sal.getvalue(), "audio/mp4"
    except Exception as e:
        log.info("Grabación: no la pude comprimir (%s), la subo como está", e)
        return datos, tipo


def mandar_a_resumir(datos, tipo, nombre, espera=900):
    """Sube un audio a tu nube para que lo resuma tu Mac (o la nube si la Mac está apagada) y salga con su barra en
    Grabaciones de la app. Regresa el id del trabajo, o None si no se pudo (entonces lo resume esta compu)."""
    import urllib.request
    from urllib.parse import quote
    from nucleo import eventos as EV, nube_segura as NS
    url, token = EV.destino()
    if not url or not token:
        return None
    t0 = time.time()
    cuerpo, tipo = _a_m4a(datos, tipo)
    req = urllib.request.Request(url.rstrip("/") + "/api/grabacion?nombre=" + quote((nombre or "")[:80], safe=""),
                                 data=cuerpo, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": tipo or "audio/mp4"})
    try:
        with NS.abrir(req, timeout=espera) as r:
            tid = json.loads(r.read().decode("utf-8") or "{}").get("trabajo")
    except Exception as e:
        log.warning("Grabación a resumir en la nube: %s", e)
        return None
    log.info("Grabación: la mandé a resumir a la nube (%s, %.1f MB, %.0f s)", tid, len(cuerpo) / 1048576, time.time() - t0)
    return tid


def recibir_http(paquete_bytes, nombre):
    """En la nube: guarda la grabación que subió una compu (tar.gz con una sola carpeta)."""
    nombre = os.path.basename(str(nombre or "")).strip()
    if not nombre or nombre.startswith((".", "_")):
        raise RuntimeError("nombre raro")
    raiz = raiz_pc()
    with tempfile.TemporaryDirectory() as tmp:
        paquete = Path(tmp) / "g.tgz"
        paquete.write_bytes(paquete_bytes)
        with tarfile.open(paquete, "r:gz") as tar:
            for m in tar.getmembers():
                if Path(m.name).parts[:1] != (nombre,):
                    raise RuntimeError("paquete raro: " + m.name)
        _extraer_seguro(paquete, raiz)
    log.info("Grabación que llegó de una compu: %s", nombre)
    return raiz / nombre


def ya():
    """Pide una sincronizada pronto (por ejemplo, al terminar una grabación)."""
    _despierta.set()


def arrancar():
    """El hilo de fondo: solo en la PC con Windows (en la nube no hace nada) y solo si esta PC entra por SSH a su
    servidor (la de Alex). Una PC de cliente no: ni intenta, su nube le llega por HTTP (claves_cel.traer_http)."""
    if sys.platform != "win32" or os.environ.get("ONIX_NUBE"):
        return
    from nucleo import eventos as EV
    if not EV.nube_por_ssh():
        log.info("Grabaciones a la nube: esta PC habla con su nube por HTTP (sin SSH)")
        return

    def bucle():
        time.sleep(120)                                    # que Ónix termine de arrancar primero
        while True:
            try:
                sincronizar(avisar=lambda *_: None)
            except Exception as e:
                log.warning("Grabaciones a la nube: %s", e)
            _despierta.wait(CADA)
            _despierta.clear()
            time.sleep(5)

    threading.Thread(target=bucle, daemon=True, name="grabaciones-nube").start()

    def pendientes():
        time.sleep(45)
        while True:
            try:
                if _traer_pendientes():
                    from nucleo import claves_cel as CC     # aplicarlos ya, sin esperar la vuelta de 5 min
                    c = _cerebro()
                    if c is not None:
                        CC.aplicar_local(c)
            except Exception as e:
                log.warning("Cambios del cel pendientes: %s", e)
            time.sleep(300)

    threading.Thread(target=pendientes, daemon=True, name="pendientes-cel").start()


def _cerebro():
    try:
        import __main__
        return getattr(__main__, "CEREBRO", None)
    except Exception:
        return None


if __name__ == "__main__":
    # Subir a mano las grabaciones de esta compu que no salen en la app:
    #   .venv/bin/python -m nucleo.nube_grabaciones "2026-10-23"      (las que empiezan así)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raiz = raiz_pc()
    for patron in sys.argv[1:] or [time.strftime("%Y-%m-%d")]:
        for d in sorted(raiz.iterdir()):
            if d.is_dir() and d.name.startswith(patron):
                print(("Subida: " if subir_http(d) else "NO se pudo: ") + d.name)
