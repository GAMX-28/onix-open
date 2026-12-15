"""Programar a la vista y sin tocar tu rama hasta que digas.

Cada encargo de código en un repo corre en su propia copia (git worktree) y su rama «onix/<nombre>», junto al repo en
<raíz>/.trabajos-onix/<repo>-<nombre>. Así varios encargos corren a la vez sin pisarse, y tu rama no cambia hasta que
dices «júntalo». Al juntar se anota dónde estaba cada rama para que «deshaz lo último» la regrese.
(La carpeta empieza con punto para que no salga como proyecto, y no vive en ~/.onix porque ahí todo pregunta.)

VS Code (o Cursor) se abre en esa copia y va enseñando cada archivo que el agente escribe.
Las carpetas sin git: se trabaja ahí mismo, con una copia de respaldo antes para poder deshacer.
"""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path

from . import rutas

log = logging.getLogger("onix.programador")

ARCHIVO = "trabajos_programa.json"
ESTILO = "estilo_programacion.md"
CARPETA_TRABAJOS = ".trabajos-onix"
SUBAGENTES_MAX = 6
_candado = threading.RLock()
_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0


# ------------------------------------------------------------------ git
def _git(repo, *args, timeout=60):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,
                          creationflags=_SIN_VENTANA, encoding="utf-8", errors="replace")


def raiz_repo(ruta):
    """La raíz del repo git de esa carpeta, o None si no es git."""
    try:
        r = _git(ruta, "rev-parse", "--show-toplevel", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def rama_actual(repo):
    r = _git(repo, "rev-parse", "--abbrev-ref", "HEAD", timeout=10)
    return r.stdout.strip() if r.returncode == 0 else ""


def _sha(repo, ref):
    r = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", timeout=10)
    return r.stdout.strip() if r.returncode == 0 else ""


def _identidad(repo):
    """git necesita nombre y correo para hacer commits; si el repo no tiene, va como Ónix."""
    r = _git(repo, "config", "user.email", timeout=10)
    return [] if r.stdout.strip() else ["-c", "user.name=Ónix", "-c", "user.email=onix@localhost"]


def _donde_esta(repo, rama):
    """La carpeta (worktree) donde esa rama está abierta, o None."""
    r = _git(repo, "worktree", "list", "--porcelain", timeout=10)
    ruta = None
    for linea in r.stdout.splitlines():
        if linea.startswith("worktree "):
            ruta = linea[9:].strip()
        elif linea.strip() == f"branch refs/heads/{rama}":
            return Path(ruta)
    return None


def slug(texto, maximo=32):
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    t = "-".join(p for p in t.split("-") if p not in ("el", "la", "los", "las", "de", "del", "un", "una", "que",
                                                      "y", "a", "en", "mi", "me", "hazme", "programame"))
    return (t[:maximo].rstrip("-") or "trabajo")


# ------------------------------------------------------------------ reglas del repo
_JUNTAR = re.compile(r"^\s*[`>*-]*\s*onix-juntar:\s*([^\s`]+)((?:\s*->\s*[^\s`]+)*)", re.I | re.M)


def reglas_juntar(repo, cfg=None):
    """(rama base, [ramas que también reciben lo de la base]). De config «ramas_proyecto» (p. ej. {"onix": "main ->
    pin-joya"}), o de la línea «onix-juntar: main -> pin-joya» del CLAUDE.md, o la rama en la que estás."""
    repo = Path(repo)
    regla = ((cfg or {}).get("ramas_proyecto") or {}).get(repo.name.lower())
    if not regla:
        try:
            m = _JUNTAR.search((repo / "CLAUDE.md").read_text(encoding="utf-8", errors="ignore"))
            regla = (m.group(1) + m.group(2)) if m else ""
        except OSError:
            regla = ""
    partes = [p.strip() for p in str(regla or "").split("->") if p.strip()]
    if partes and _sha(repo, partes[0]):
        return partes[0], [p for p in partes[1:] if _sha(repo, p)]
    return rama_actual(repo) or "HEAD", []


# ------------------------------------------------------------------ registro
def _leer():
    try:
        d = json.loads(rutas.dato(ARCHIVO).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _guardar(d):
    p = rutas.DATOS / ARCHIVO
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _poner(t):
    with _candado:
        d = _leer()
        d.setdefault("trabajos", {})[t["id"]] = t
        # solo los últimos 30 trabajos y 20 juntados
        viejos = sorted(d["trabajos"].values(), key=lambda x: x.get("t", 0))[:-30]
        for v in viejos:
            if v.get("estado") not in ("trabajando", "listo"):
                d["trabajos"].pop(v["id"], None)
        _guardar(d)
    return t


def trabajo(tid=""):
    """El trabajo con ese id; sin id, el último que sigue esperando (listo) o el último."""
    d = _leer().get("trabajos") or {}
    if tid:
        return d.get(tid)
    vivos = sorted((t for t in d.values() if t.get("estado") == "listo"), key=lambda x: x.get("t", 0))
    return vivos[-1] if vivos else None


def lista():
    return sorted((_leer().get("trabajos") or {}).values(), key=lambda x: x.get("t", 0))


# ------------------------------------------------------------------ el mismo encargo dos veces
REPETIDO_MIN = 30        # un trabajo que lleva más de esto «trabajando» ya no frena otro igual (pudo quedarse colgado)


def _mismo_encargo(a, b):
    """¿Los dos encargos piden lo mismo? Casi el mismo texto, sin fijarse en acentos ni en palabras de relleno."""
    import difflib
    a, b = slug(a, 400), slug(b, 400)
    return bool(a and b) and (a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.75)


def repetido(encargo, nombre="", proyecto="", ahora=None):
    """El trabajo que ya está en curso para este mismo encargo, o None. El cerebro a veces vuelve a llamar a programar
    con otro nombre mientras el primero sigue («crono» y luego «crono-expo», 3 dic 2026) y salían dos proyectos del
    mismo pedido. Programa nuevo: el mismo nombre (o uno que empieza igual) o casi el mismo encargo. En un repo: solo
    casi el mismo encargo (dos encargos distintos al mismo repo sí corren a la vez, cada uno en su copia)."""
    ahora = time.time() if ahora is None else ahora
    mio = slug(nombre) if nombre else ""
    for t in reversed(lista()):
        if t.get("estado") != "trabajando" or ahora - (t.get("t") or 0) > REPETIDO_MIN * 60:
            continue
        if proyecto:
            if t.get("tipo") != "programa" and t.get("proyecto") == proyecto and _mismo_encargo(encargo, t.get("encargo")):
                return t
            continue
        if t.get("tipo") != "programa":
            continue
        suyo = re.sub(r"-\d+$", "", str(t.get("nombre") or ""))      # («crono-2»: la carpeta ya existía)
        if (mio and suyo and (mio == suyo or mio.startswith(suyo + "-") or suyo.startswith(mio + "-"))) \
                or _mismo_encargo(encargo, t.get("encargo")):
            return t
    return None


# ------------------------------------------------------------------ crear
def nuevo(carpeta, encargo, cfg=None):
    """Prepara el lugar del trabajo. En un repo: worktree y rama nueva desde la base; sin git: copia de respaldo y se
    trabaja ahí. Regresa el trabajo (dict)."""
    carpeta = Path(carpeta)
    tid = f"{int(time.time()) % 10 ** 7:07d}"
    nombre = slug(encargo)
    repo = raiz_repo(carpeta)
    t = {"id": tid, "encargo": str(encargo)[:2000], "nombre": nombre, "t": time.time(), "estado": "trabajando"}
    if not repo:
        t.update(tipo="carpeta", ruta=str(carpeta), repo=str(carpeta), proyecto=carpeta.name,
                 respaldo=_respaldar(carpeta, tid))
        return _poner(t)
    base, tambien = reglas_juntar(repo, cfg)
    if base == "HEAD":                    # sin rama (HEAD suelto): al juntar, el trabajo no quedaría en ninguna rama
        raise RuntimeError(f"{repo.name} no está en ninguna rama (HEAD suelto): cámbiate a una rama y pídemelo otra vez")
    base_sha = _sha(repo, base)
    rama = f"onix/{nombre}"
    if _sha(repo, rama):
        rama = f"onix/{nombre}-{tid[-4:]}"
    destino = repo.parent / CARPETA_TRABAJOS / f"{repo.name}-{nombre}-{tid[-4:]}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    r = _git(repo, "worktree", "add", "-b", rama, str(destino), base_sha or base, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"No pude preparar la copia del repo: {(r.stderr or r.stdout).strip()[:300]}")
    t.update(tipo="git", repo=str(repo), proyecto=repo.name, ruta=str(destino), rama=rama, base=base,
             base_sha=base_sha, tambien=tambien)
    return _poner(t)


def nuevo_programa(nombre, encargo, carpeta_padre):
    """Un programa nuevo («hazme un script que…»): su carpeta con git, para ver qué cambió y deshacer."""
    tid = f"{int(time.time()) % 10 ** 7:07d}"
    base = Path(carpeta_padre) / slug(nombre or encargo)
    ruta = base
    n = 2
    while ruta.exists() and any(ruta.iterdir()):
        ruta = base.with_name(f"{base.name}-{n}")
        n += 1
    ruta.mkdir(parents=True, exist_ok=True)
    try:
        _git(ruta, "init", "-q", timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass
    t = {"id": tid, "encargo": str(encargo)[:2000], "nombre": ruta.name, "t": time.time(), "estado": "trabajando",
         "tipo": "programa", "repo": str(ruta), "ruta": str(ruta), "proyecto": ruta.name}
    return _poner(t)


# (dist/ y build/ sí se copian: si el trabajo las edita, Descartar las tiene que poder regresar)
_NO_COPIAR = shutil.ignore_patterns(".git", ".venv", "venv", "node_modules", "__pycache__", ".DS_Store")


def _tamano(carpeta, tope):
    total = 0
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in (".git", ".venv", "venv", "node_modules", "__pycache__")]
        for a in archivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
            if total > tope:
                return total
    return total


def _respaldar(carpeta, tid, tope=200 * 1024 * 1024):
    """Copia de la carpeta antes de tocarla (sin .venv, node_modules…). None si es muy grande."""
    if _tamano(carpeta, tope) > tope:
        log.info("Programar: %s es muy grande para respaldarla", carpeta)
        return None
    destino = rutas.DATOS / "respaldos_programa" / tid
    shutil.copytree(carpeta, destino, ignore=_NO_COPIAR)
    return str(destino)


# ------------------------------------------------------------------ terminar
def _guardar_cambios(ruta, mensaje):
    """git add -A y commit en la copia del trabajo. Si un gancho (pre-commit) o la firma (gpgsign) lo frenan, lo
    intenta sin ellos: es la rama de Ónix, no la tuya. Regresa "" si quedó (o no había nada), o el error de git."""
    _git(ruta, "add", "-A", timeout=60)
    if _git(ruta, "diff", "--cached", "--quiet", timeout=30).returncode != 1:
        return ""
    r = _git(ruta, *_identidad(ruta), "commit", "-q", "-m", mensaje, timeout=60)
    if r.returncode != 0:
        r = _git(ruta, *_identidad(ruta), "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", mensaje,
                 timeout=60)
    return "" if r.returncode == 0 else _error_git(r)


def _error_git(r):
    """La línea útil de lo que dijo git («error: …», «fatal: …»), no el último renglón («Aborting»)."""
    lineas = [x.strip() for x in ((r.stderr or "") + "\n" + (r.stdout or "")).splitlines() if x.strip()]
    for x in lineas:
        if x.lower().startswith(("error:", "fatal:")):
            return x[:240]
    return (lineas[-1] if lineas else "git no quiso")[:240]


def cerrar(tid, resumen="", pruebas=None):
    """El agente terminó: guarda sus cambios en la rama del trabajo y anota qué cambió."""
    t = trabajo(tid)
    if not t:
        return None
    t["resumen"], t["pruebas"] = str(resumen or "")[:3000], pruebas or ["sin comprobar", ""]
    if t["tipo"] in ("git", "programa"):
        ruta = Path(t["ruta"])
        fallo = _guardar_cambios(ruta, f"Ónix: {t['encargo'][:70]}")
        if fallo:                         # los cambios siguen en la copia; Juntar lo vuelve a intentar antes de juntar
            log.warning("Programar: no pude guardar los cambios de %s: %s", t.get("rama"), fallo)
            t["resumen"] = f"Ojo: no pude guardar los cambios en la rama ({fallo}); siguen en la copia. " + t["resumen"]
        if t["tipo"] == "git":
            rango = f"{t['base_sha']}..HEAD"
            t["archivos"] = [x for x in _git(ruta, "diff", "--name-only", rango).stdout.splitlines() if x][:200]
            t["stat"] = _git(ruta, "diff", "--shortstat", rango).stdout.strip()
        else:
            t["archivos"] = [x for x in _git(ruta, "ls-files").stdout.splitlines() if x][:200]
            t["stat"] = f"{len(t['archivos'])} archivos"
    else:
        t["archivos"], t["stat"] = _cambios_carpeta(t), ""
    t["estado"] = "listo" if t["tipo"] == "git" else "hecho"
    return _poner(t)


def _cambios_carpeta(t):
    if not t.get("respaldo"):
        return []
    a, b = Path(t["respaldo"]), Path(t["ruta"])
    cambios = []
    for raiz, dirs, archivos in os.walk(b):
        dirs[:] = [d for d in dirs if d not in (".git", ".venv", "venv", "node_modules", "__pycache__")]
        for f in archivos:
            p = Path(raiz) / f
            rel = p.relative_to(b)
            viejo = a / rel
            try:
                if not viejo.exists() or viejo.read_bytes() != p.read_bytes():
                    cambios.append(str(rel))
            except OSError:
                pass
    return cambios[:200]


_PRUEBAS = re.compile(r"PRUEBAS:\s*(pasaron|fallaron|no hay)\s*[—–-]?\s*(.*)$", re.I | re.M)


def estado_pruebas(texto):
    """La última línea «PRUEBAS: …» del agente: [estado, detalle]. Sin ella: «sin comprobar»."""
    m = list(_PRUEBAS.finditer(str(texto or "")))
    if not m:
        return ["sin comprobar", ""]
    return [m[-1].group(1).lower(), m[-1].group(2).strip()[:300]]


def sin_linea_pruebas(texto):
    return _PRUEBAS.sub("", str(texto or "")).strip()


def tarjeta(t):
    """Título, renglones y si «Juntar» va como botón principal. Nunca dice «listo» si las pruebas fallaron."""
    estado, detalle = (t.get("pruebas") or ["sin comprobar", ""])[:2]
    nombre = t.get("proyecto", "")
    if estado == "error":
        titulo = f"{nombre}: no pude terminar"
    elif estado == "fallaron":
        titulo = f"{nombre}: quedó, pero fallan pruebas"
    elif t.get("tipo") == "git" and not t.get("archivos"):
        titulo = f"{nombre}: no cambió nada"
    elif t.get("tipo") == "git":
        titulo = f"{nombre}: listo para juntar"
    else:
        titulo = f"{nombre}: listo"
    renglones = []
    if t.get("resumen"):
        renglones.append(sin_linea_pruebas(t["resumen"])[:600])
    if t.get("stat"):
        renglones.append(_stat_es(t["stat"]))
    if estado != "error":
        renglones.append({"pasaron": "Pruebas: pasaron", "fallaron": "Pruebas: fallaron", "no hay": "Sin pruebas",
                          "sin comprobar": "Sin comprobar con pruebas"}.get(estado, estado)
                         + (f" · {detalle}" if detalle else ""))
    return titulo, renglones, estado not in ("fallaron", "error") and bool(t.get("archivos"))


def _stat_es(s):
    """«3 files changed, 40 insertions(+), 2 deletions(-)» -> «3 archivos · +40 −2»."""
    n = re.search(r"(\d+) files? changed", s)
    mas = re.search(r"(\d+) insertions?", s)
    menos = re.search(r"(\d+) deletions?", s)
    if not n:
        return s
    return f"{n.group(1)} {'archivo' if n.group(1) == '1' else 'archivos'} · +{mas.group(1) if mas else 0} −{menos.group(1) if menos else 0}"


# ------------------------------------------------------------------ juntar, descartar, deshacer
def _merge_en(repo, destino, fuente, mensaje):
    """Junta fuente en la rama destino sin cambiarte de rama: donde esté abierta, ahí; si no, en una copia temporal.
    Regresa (antes, después) o lanza RuntimeError con los archivos en conflicto."""
    antes = _sha(repo, destino)
    donde = _donde_esta(repo, destino)
    temporal = None
    if not donde:
        temporal = Path(repo).parent / CARPETA_TRABAJOS / f".juntar-{destino.replace('/', '-')}-{int(time.time())}"
        r = _git(repo, "worktree", "add", str(temporal), destino, timeout=120)
        if r.returncode != 0:
            raise RuntimeError(f"No pude abrir {destino}: {(r.stderr or r.stdout).strip()[:200]}")
        donde = temporal
    try:
        if not temporal:                  # es tu carpeta: si estás a media operación o con cambios, no se toca nada
            ocupado = _a_medias(donde)
            if ocupado:
                raise RuntimeError(f"En {destino} {ocupado}; termina eso y dime «júntalo» otra vez")
        r = _git(donde, *_identidad(donde), "merge", "--no-ff", "--no-edit", "-m", mensaje, fuente, timeout=180)
        if r.returncode != 0:
            choques = [x for x in _git(donde, "diff", "--name-only", "--diff-filter=U").stdout.splitlines() if x]
            _git(donde, "merge", "--abort", timeout=60)          # (solo el merge que empezó Ónix: arriba se revisó)
            if choques:
                raise RuntimeError(f"Choca con cambios de {destino} en: {', '.join(choques[:6])}")
            raise RuntimeError(_error_git(r))
        return antes, _sha(repo, destino)
    finally:
        if temporal:
            _git(repo, "worktree", "remove", "--force", str(temporal), timeout=60)


def _a_medias(donde):
    """Por qué no se puede juntar en esa carpeta ahorita (un merge, rebase o cherry-pick tuyo a medias, o cambios sin
    guardar), o "" si está libre."""
    r = _git(donde, "rev-parse", "--git-dir", timeout=10)
    gd = Path(r.stdout.strip()) if r.returncode == 0 else None
    if gd and not gd.is_absolute():
        gd = Path(donde) / gd
    if gd:
        for marca, que in (("MERGE_HEAD", "tienes un merge a medias"), ("rebase-merge", "tienes un rebase a medias"),
                           ("rebase-apply", "tienes un rebase a medias"), ("CHERRY_PICK_HEAD", "tienes un cherry-pick a medias")):
            if (gd / marca).exists():
                return que
    if _git(donde, "status", "--porcelain", "--untracked-files=no", timeout=30).stdout.strip():
        return "tienes cambios sin guardar"
    return ""


def _ya_esta(repo, fuente, destino):
    """¿destino ya trae todo lo de fuente? (un «júntalo» repetido no vuelve a juntar ni anota nada)"""
    return _git(repo, "merge-base", "--is-ancestor", fuente, destino, timeout=30).returncode == 0


def juntar(tid=""):
    """Lo junta según las reglas del repo (la base, y luego la base en las demás). Anota cómo estaban para deshacer."""
    t = trabajo(tid)
    if not t:
        return "No hay ningún trabajo esperando"
    if t.get("tipo") != "git":
        return "Ese ya quedó en su carpeta, no hay nada que juntar"
    if t.get("estado") != "listo":
        return {"juntado": "Ese ya lo junté", "descartado": "Ese ya lo descarté"}.get(t.get("estado"),
                                                                                   "Ese todavía no termina")
    repo = Path(t["repo"])
    # lo que hayas arreglado a mano en la copia también entra (antes «worktree remove --force» lo borraba)
    fallo = _guardar_cambios(Path(t["ruta"]), f"Ónix: {t['encargo'][:60]} (cambios a mano)") if Path(t["ruta"]).exists() else ""
    if fallo:
        return f"No lo junté: la copia tiene cambios que no pude guardar ({fallo})"
    hechos, ya = [], []
    pasos = [(t["base"], t["rama"], f"Junta {t['rama']} en {t['base']} (Ónix)")] + [
        (otra, t["base"], f"Merge {t['base']} en {otra} (Ónix)") for otra in t.get("tambien") or []]
    try:
        for destino, fuente, mensaje in pasos:
            if _ya_esta(repo, fuente, destino):          # un «júntalo» repetido: solo junta lo que faltó
                ya.append(destino)
                continue
            hechos.append([destino, *_merge_en(repo, destino, fuente, mensaje)])
    except RuntimeError as e:
        if hechos:
            _anotar_juntado(t, hechos)
        donde = " y ".join([*ya, *(h[0] for h in hechos)])
        return (f"Lo junté en {donde}, pero no en la siguiente: {e}" if donde else f"No lo pude juntar: {e}")
    if hechos:
        _anotar_juntado(t, hechos)
    _limpiar(t, borrar_rama=True)
    t["estado"] = "juntado"
    _poner(t)
    return f"Listo, lo junté en {' y '.join([*ya, *(h[0] for h in hechos)])}"


def _anotar_juntado(t, hechos):
    with _candado:
        d = _leer()
        d.setdefault("historial", []).append({"id": t["id"], "repo": t["repo"], "proyecto": t.get("proyecto", ""),
                                              "ramas": hechos, "t": time.time(), "deshecho": False})
        d["historial"] = d["historial"][-20:]
        _guardar(d)


def _limpiar(t, borrar_rama):
    repo = t.get("repo")
    if t.get("tipo") == "git" and repo:
        _git(repo, "worktree", "remove", "--force", t["ruta"], timeout=120)
        _git(repo, "worktree", "prune", timeout=30)
        if borrar_rama:
            _git(repo, "branch", "-D", t["rama"], timeout=30)


def descartar(tid=""):
    t = trabajo(tid)
    if not t:
        return "No hay ningún trabajo esperando"
    if t.get("tipo") == "git":
        if t.get("estado") == "juntado":
            return "Ese ya está juntado; si no lo quieres, dime «deshaz lo último»"
        _limpiar(t, borrar_rama=True)
    elif t.get("tipo") == "carpeta":
        r = _restaurar(t)
        if r:
            return r
    t["estado"] = "descartado"
    _poner(t)
    return "Descartado, tu proyecto quedó como estaba"


def _restaurar(t):
    """Carpeta sin git: regresa los archivos que cambió y borra los que creó el trabajo."""
    if not t.get("respaldo") or not Path(t["respaldo"]).exists():
        return "De esa carpeta no hice copia (era muy grande), no la puedo regresar sola"
    a, b = Path(t["respaldo"]), Path(t["ruta"])
    for rel in _cambios_carpeta(t):
        viejo, actual = a / rel, b / rel
        if viejo.exists():
            shutil.copy2(viejo, actual)
        elif actual.exists() and actual.stat().st_mtime >= t.get("t", 0) - 1:
            actual.unlink()
    return ""


def deshacer():
    """Regresa lo último que se juntó: cada rama a como estaba, si nadie le ha puesto nada encima."""
    with _candado:
        d = _leer()
        h = next((x for x in reversed(d.get("historial") or []) if not x.get("deshecho")), None)
        if not h:
            return "No hay nada juntado que deshacer"
        repo = Path(h["repo"])
        regresadas, no = [], []
        for rama, antes, despues in reversed(h["ramas"]):
            if antes == despues:                          # ahí no se juntó nada nuevo: no hay qué regresar
                continue
            if _git(repo, "branch", "-r", "--contains", despues, timeout=30).stdout.strip():
                no.append(f"{rama} (ya está subido a GitHub)")
                continue
            if _sha(repo, rama) != despues:
                no.append(f"{rama} (ya tiene cambios encima)")
                continue
            donde = _donde_esta(repo, rama)
            if donde:
                if _git(donde, "status", "--porcelain", "--untracked-files=no").stdout.strip():
                    no.append(f"{rama} (tienes cambios sin guardar ahí)")
                    continue
                r = _git(donde, "reset", "-q", "--hard", antes, timeout=60)
            else:
                r = _git(repo, "update-ref", f"refs/heads/{rama}", antes, despues, timeout=30)
            (regresadas if r.returncode == 0 else no).append(rama)
        h["deshecho"] = not no
        _guardar(d)
    if not regresadas:
        return ("No pude deshacerlo: " + ", ".join(no)) if no else "No había nada que regresar"
    return f"Deshecho en {' y '.join(regresadas)}" + (f"; no en {', '.join(no)}" if no else "")


# ------------------------------------------------------------------ páginas web nuevas (6.01, completas en 6.02)
# «Prográmame una página de…»: que salga profesional al primer intento, con frameworks y sin instalar nada (sin npm no
# hay que salir a internet ni pedir permiso), y que no se vea hecha por IA. Solo para programas nuevos en su carpeta.
GUIA_WEB = """

Si el encargo es una página o app web nueva, entrégala completa y con nivel de estudio de diseño aunque te la pidan en
una frase:
- Estructura completa: barra de navegación con anclas, portada con una foto grande y un título que diga algo concreto,
  de 3 a 5 secciones con propósito y forma distinta cada una, y un pie con datos de contacto. Ejemplo, una cafetería:
  menú por categorías como lista con precios alineados (no tarjetas), su historia con foto, horario y ubicación, y
  una invitación a visitarla.
- Stack sin instalar nada: un solo index.html con React 18 desde https://esm.sh (import map y <script type="module">;
  plantillas con htm desde esm.sh, sin JSX que haya que compilar) y Tailwind desde https://cdn.tailwindcss.com. Sin
  npm, sin servidor, sin buscar en internet: usa lo que ya sabes.
- Fotos reales: https://loremflickr.com/ANCHO/ALTO/ETIQUETA?lock=N (ETIQUETA en inglés y del tema, p. ej. coffee,
  bakery, latte; N un número distinto por foto para que no cambien), con alt que describa la foto, object-cover y
  esquinas discretas. Nunca inventes direcciones de fotos de otros sitios.
- Diseño profesional, que no se vea hecho por IA:
  - Contenido real y concreto del tema, en español natural. Nada de «Bienvenido a», «Revoluciona», «Descubre el
    poder», lorem ipsum, cifras ni testimonios inventados.
  - Paleta sobria sacada del tema: neutros y un solo color de acento. Prohibido: gradientes morados o azules,
    glassmorphism, neón, sombras grandes y emojis como íconos.
  - Una sola familia tipográfica (Inter o IBM Plex Sans de Google Fonts), o una serif elegante solo para títulos si el
    tema lo pide, con jerarquía clara: títulos grandes con poco interlineado, texto de 16 a 18 px con interlineado de
    1.5 y renglones de 60 a 75 caracteres.
  - Espaciado en múltiplos de 8, mucho aire y alineado a la izquierda. Nada de rejillas de tarjetas iguales: si hay
    tarjetas, que la última fila no quede coja.
  - Se ve bien en el cel y en la compu, contraste AA, foco visible y sin animaciones de adorno (si acaso transiciones
    de 150 a 200 ms).
- Comprobación: revisa el código tú y con el revisor. No corras scripts de prueba, no tomes capturas ni abras y
  cierres el navegador. Al final ábrela una sola vez desde su ruta en tu carpeta (Windows: Start-Process index.html;
  Mac: open index.html)."""


def guia_web(tipo):
    """Las reglas de páginas web para un programa nuevo; nada para un repo o una carpeta que ya existía."""
    return GUIA_WEB if tipo == "programa" else ""


# ------------------------------------------------------------------ estilo de programación
def estilo(dueno, repo=None):
    """El estilo de programación de esta persona (su archivo en la carpeta de datos). Para el dueño, si no hay copia,
    el del repo de Ónix cuando el trabajo es en Ónix mismo. Los clientes tienen el suyo, que empieza vacío."""
    propio = rutas.DATOS / ESTILO
    try:
        if propio.exists():
            return propio.read_text(encoding="utf-8", errors="ignore").strip()[:12000]
        if not dueno:
            propio.write_text("# Estilo de programación\n\n## Correcciones guardadas\n", encoding="utf-8")
            return ""
        doc = Path(repo or "") / "docs" / "ESTILO_PROGRAMACION.md"
        if repo and (Path(repo) / "nucleo" / "jarvis.py").exists() and doc.exists():   # el repo de Ónix mismo
            return doc.read_text(encoding="utf-8", errors="ignore").strip()[:12000]
    except OSError as e:
        log.debug("estilo: %s", e)
    return ""


def guardar_correccion(nota, proyecto=""):
    """«No, así no»: se anota en su estilo para los siguientes trabajos."""
    nota = re.sub(r"\s+", " ", str(nota or "")).strip()[:400]
    if not nota:
        return "¿Qué anoto?"
    p = rutas.DATOS / ESTILO
    with _candado:
        texto = p.read_text(encoding="utf-8", errors="ignore") if p.exists() else "# Estilo de programación\n"
        if "## Correcciones guardadas" not in texto:
            texto = texto.rstrip() + "\n\n## Correcciones guardadas\n"
        texto = texto.rstrip() + f"\n- {time.strftime('%Y-%m-%d')}{f' ({proyecto})' if proyecto else ''}: {nota}\n"
        p.write_text(texto, encoding="utf-8")
    return "Anotado para la próxima"


# ------------------------------------------------------------------ modelos
_CLIENTE_OK = re.compile(r"sonnet|haiku", re.I)


def modelos(cfg, proyecto, dueno):
    """Qué modelo hace qué en un trabajo de código. El dueño: Opus planea y edita, Sonnet busca y hace lo mecánico,
    Haiku lo trivial, Opus revisa. Los demás (clientes e invitados, que piensan con la llave de Alex): solo Sonnet y
    Haiku, aunque su config diga otra cosa."""
    cfg = cfg or {}
    if not dueno:
        m = {"principal": "sonnet", "esfuerzo": "medium", "buscador": "haiku", "mecanico": "sonnet", "rapido": "haiku",
             "revisor": "sonnet", "esfuerzo_revisor": "medium"}
        return m
    m = {"principal": cfg.get("modelo_programa") or "opus", "esfuerzo": cfg.get("esfuerzo_programa") or "high",
         "buscador": "sonnet", "mecanico": "sonnet", "rapido": "haiku", "revisor": "opus", "esfuerzo_revisor": "medium"}
    for k, v in (cfg.get("modelos_subagentes") or {}).items():
        if k in ("buscador", "mecanico", "rapido", "revisor") and isinstance(v, str) and v.strip():
            m[k] = v.strip()
    por = (cfg.get("modelo_por_proyecto") or {}).get(str(proyecto or "").lower())
    if isinstance(por, str) and por.strip():
        m["principal"] = por.strip()
    elif isinstance(por, dict):
        m["principal"] = por.get("modelo") or m["principal"]
        m["esfuerzo"] = por.get("esfuerzo") or m["esfuerzo"]
    return m


def para_cliente(m):
    """Por si acaso: a un cliente nunca le toca nada que no sea Sonnet o Haiku."""
    return {k: (v if not k.startswith(("principal", "buscador", "mecanico", "rapido", "revisor")) or _CLIENTE_OK.search(str(v))
                else "sonnet") for k, v in m.items()}


def es_dueno():
    """¿Esta Ónix es la de Alex? Los clientes e invitados (llave de GAMZ, usuario onix-<nombre> en la nube, compu que
    habla con su nube solo por token) no. Se decide con la instalación, no con config.json."""
    try:
        from . import llave_gamz as LG
        return not LG.es_cliente()
    except Exception:
        return False


# ------------------------------------------------------------------ VS Code
def editor_cmd(plataforma=None, which=shutil.which, existe=os.path.exists, entorno=None):
    """(comando, completo). completo=False: solo se puede abrir la carpeta (open -a), no ir a un archivo.
    None si no hay VS Code ni Cursor: entonces se trabaja sin editor a la vista."""
    plataforma = plataforma or sys.platform
    entorno = os.environ if entorno is None else entorno
    if plataforma == "darwin":
        for c in ("code",):
            if which(c):
                return [which(c)], True
        for p in ("/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code",
                  str(Path.home() / "Applications/Visual Studio Code.app/Contents/Resources/app/bin/code")):
            if existe(p):
                return [p], True
        if which("cursor"):
            return [which("cursor")], True
        p = "/Applications/Cursor.app/Contents/Resources/app/bin/cursor"
        if existe(p):
            return [p], True
        if existe("/Applications/Visual Studio Code.app"):
            return ["open", "-a", "Visual Studio Code"], False
        return None
    if plataforma == "win32":
        if which("code"):
            return [which("code")], True
        local, prog = entorno.get("LOCALAPPDATA", ""), entorno.get("ProgramFiles", "C:\\Program Files")
        for p in (local and os.path.join(local, "Programs", "Microsoft VS Code", "bin", "code.cmd"),
                  os.path.join(prog, "Microsoft VS Code", "bin", "code.cmd")):
            if p and existe(p):
                return [p], True
        if which("cursor"):
            return [which("cursor")], True
        p = local and os.path.join(local, "Programs", "cursor", "resources", "app", "bin", "cursor.cmd")
        if p and existe(p):
            return [p], True
        return None
    for c in ("code", "cursor"):
        if which(c):
            return [which(c)], True
    return None


_RARO_CMD = re.compile(r'[&|<>^%"\r\n]')


class Editor:
    """VS Code en la copia del trabajo: se abre al empezar y va enseñando cada archivo que se escribe."""

    def __init__(self, raiz, cmd=None):
        self.raiz = str(raiz)
        self.cmd = cmd if cmd is not None else editor_cmd()
        self._ultimo = {}

    @property
    def hay(self):
        return bool(self.cmd)

    def _correr(self, args):
        if not self.cmd:
            return False
        cmd, _ = self.cmd
        todo = [*cmd, *args]
        if sys.platform == "win32" and cmd[0].lower().endswith(".cmd"):
            if any(_RARO_CMD.search(a) for a in args):
                return False
            # «cmd /s /c "<todo>"»: con /s cmd solo quita las comillas de afuera. Con «cmd /c» a secas se comía las
            # comillas de las rutas con espacios («C:\Program Files\…\code.cmd», «C:\Users\Mi Nombre\…»)
            todo = 'cmd /s /c "' + subprocess.list2cmdline(todo) + '"'
        try:
            subprocess.Popen(todo, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                             creationflags=_SIN_VENTANA, close_fds=True)
            return True
        except OSError as e:
            log.info("Editor: %s", e)
            return False

    def abrir(self):
        if not self.cmd:
            return False
        return self._correr(["-n", self.raiz] if self.cmd[1] else [self.raiz])

    def archivo(self, ruta, linea=1):
        if not self.cmd or not self.cmd[1]:
            return False
        ahora = time.time()
        if ahora - self._ultimo.get(ruta, 0) < 0.8:
            return False
        self._ultimo[ruta] = ahora
        return self._correr(["-r", "-g", f"{ruta}:{max(1, int(linea or 1))}"])

    def diff(self, viejo, nuevo):
        if not self.cmd or not self.cmd[1]:
            return False
        return self._correr(["-r", "--diff", str(viejo), str(nuevo)])


def linea_de(ruta, texto):
    """En qué renglón quedó ese texto dentro del archivo (1 si no se encuentra)."""
    try:
        contenido = Path(ruta).read_text(encoding="utf-8", errors="ignore")
        i = contenido.find(str(texto or "")[:400]) if texto else -1
        return contenido.count("\n", 0, i) + 1 if i >= 0 else 1
    except OSError:
        return 1


def _adentro(ruta, raiz):
    try:
        Path(ruta).resolve().relative_to(Path(raiz).resolve())
        return True
    except (ValueError, OSError):
        return False


def gancho_editor(editor):
    """PostToolUse de Write/Edit/MultiEdit: enseña el archivo en VS Code, en el renglón que cambió."""
    async def gancho(entrada, _tool_use_id=None, _ctx=None):
        try:
            args = (entrada or {}).get("tool_input") or {}
            ruta = args.get("file_path") or ""
            if ruta and _adentro(ruta, editor.raiz):
                nuevo = args.get("new_string") or ((args.get("edits") or [{}])[0] or {}).get("new_string") or ""
                editor.archivo(ruta, linea_de(ruta, nuevo) if nuevo else 1)
        except Exception as e:
            log.debug("gancho editor: %s", e)
        return {}
    return gancho


def ver_cambios(t, editor=None):
    """Abre en VS Code la diferencia del archivo que más cambió. Regresa el texto para decirle."""
    if not t:
        return "No hay ningún trabajo esperando"
    archivos = t.get("archivos") or []
    if not archivos:
        return "No cambió ningún archivo"
    editor = editor or Editor(t["ruta"])
    if t.get("tipo") == "git" and editor.hay and Path(t["ruta"]).exists():
        ruta = Path(t["ruta"])
        r = _git(ruta, "diff", "--numstat", f"{t['base_sha']}..HEAD")
        peso = []
        for l in r.stdout.splitlines():
            p = l.split("\t")
            if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
                peso.append((int(p[0]) + int(p[1]), p[2]))
        if peso:
            principal = max(peso)[1]
            viejo = rutas.DATOS / "respaldos_programa" / f"{t['id']}-antes-{Path(principal).name}"
            viejo.parent.mkdir(parents=True, exist_ok=True)
            antes = _git(ruta, "show", f"{t['base_sha']}:{principal}")
            viejo.write_text(antes.stdout if antes.returncode == 0 else "", encoding="utf-8")
            editor.abrir()
            editor.diff(viejo, ruta / principal)
    mas = f" y {len(archivos) - 8} más" if len(archivos) > 8 else ""
    return f"Cambió {', '.join(archivos[:8])}{mas}"
