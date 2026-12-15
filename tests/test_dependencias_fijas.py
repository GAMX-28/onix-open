"""Las dependencias van con versión exacta y el lock trae todas con hash (los instaladores usan --require-hashes).
Si cambias un requirements*.txt sin rehacer el lock (bash herramientas/fijar_dependencias.sh), esto lo marca."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PARES = [(RAIZ / "requirements.txt", RAIZ / "requirements.lock"),
         (RAIZ / "nube/requirements-nube.txt", RAIZ / "nube/requirements-nube.lock")]
# lo solo de Windows queda con mínimo en el .txt (no hay venv de Windows de dónde sacar la versión); el lock lo fija


def _norm(n):
    return re.sub(r"[-_.]+", "-", n).lower()


def _directos(txt):
    out = []
    for l in txt.read_text(encoding="utf-8").splitlines():
        l = l.split("#", 1)[0].strip()
        if not l:
            continue
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]+\])?\s*(==|>=|~=)?\s*([^;\s]*)", l)
        out.append((_norm(m.group(1)), m.group(3), m.group(4), 'sys_platform == "win32"' in l))
    return out


def _lock(lock):
    """{nombre: {versiones}} y que cada paquete traiga al menos un hash."""
    s = lock.read_text(encoding="utf-8")
    bloques = re.split(r"\n(?=[A-Za-z0-9])", s)
    vers = {}
    for b in bloques:
        m = re.match(r"^([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==([^\s;\\]+)", b)
        if not m:
            continue
        assert "--hash=sha256:" in b, f"{m.group(1)} sin hash en {lock.name}"
        vers.setdefault(_norm(m.group(1)), set()).add(m.group(3))
    return vers


def test_versiones_exactas_y_en_el_lock():
    for txt, lock in PARES:
        vers = _lock(lock)
        for nombre, op, ver, solo_windows in _directos(txt):
            if solo_windows:
                assert nombre in vers, f"{nombre} falta en {lock.name}"
                continue
            assert op == "==", f"{nombre} en {txt.name} no tiene versión exacta"
            assert ver in vers.get(nombre, set()), f"{nombre}=={ver} no está en {lock.name}: rehaz el lock"


def test_instaladores_usan_el_lock():
    for rel, lock in [("instalar.ps1", "requirements.lock"), ("ACTUALIZAR.bat", "requirements.lock"),
                      ("CONSTRUIR_EXE.bat", "requirements.lock"), ("aplicar_actualizacion.py", "requirements.lock"),
                      ("nube/SUBIR_A_NUBE.command", "requirements-nube.lock"),
                      ("nube/SUBIR_A_NUBE.bat", "requirements-nube.lock"),
                      ("nube/instalar_onix_nube.sh", "requirements-nube.lock"),
                      ("nube/actualizar_desde_nube.sh", "requirements-nube.lock"),
                      ("nube/clientes.py", "requirements-nube.lock")]:
        s = (RAIZ / rel).read_text(encoding="utf-8", errors="replace")
        assert "--require-hashes" in s and lock in s, rel
