"""Manejar tus proyectos y a Ónix desde cualquiera de tus dos compus (tu PC o tu nube).

- Git: ver qué proyectos tienen cambios, subirlos a GitHub y bajar lo nuevo. En tu PC usa C:\\dev y tu sesión de
  Git de siempre; en la nube usa ~/dev (la copia de C:\\dev que llega sola) y un token de GitHub que pones una vez
  desde la app (se guarda solo en la nube, y nunca regresa a la app).
- Candado: nunca sube archivos con claves (.env, llaves, el config.json de Ónix). Si se cuela uno, no sube nada.
- Actualizar Ónix: en la nube copia el código de ~/dev/onix a la Ónix que corre ahí y la reinicia (lo mismo que
  SUBIR_A_NUBE.bat, pero sin tu PC). En tu PC basta reiniciarla: el código ya llegó solo.
"""
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nucleo import sincro as SI     # noqa: E402

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
EN_LA_NUBE = bool(os.environ.get("ONIX_NUBE")) or not ES_WINDOWS
RAIZ = Path("C:/dev") if ES_WINDOWS else Path.home() / "dev"
CREDENCIALES = Path.home() / ".git-credentials"
RESULTADO_NUBE = Path.home() / ".onix" / "actualizacion_nube.json"

_CANDADO = re.compile(r"(^|/)(\.env(\..*)?|[^/]*\.(key|pem|pfx|p12|kdbx)|config_local\.h|id_rsa[^/]*|id_ed25519[^/]*|"
                      r"credentials[^/]*\.json|secrets?[^/]*\.json|service[-_]account[^/]*\.json|\.npmrc|\.pypirc|"
                      r"\.netrc|\.git-credentials)$", re.I)
# lo que no se copia entre tus compus (se vuelve a generar o se usa en vivo): si aquí no está, no es que lo borraste
_NO_SE_COPIA_DIR = {"node_modules", ".venv", "venv", "__pycache__", ".pio", ".next", ".turbo", ".gradle", ".pytest_cache",
                    ".mypy_cache"}
_NO_SE_COPIA_EXT = (".log", ".db", ".sqlite", ".sqlite3", ".pyc")
_NO_SE_COPIA_ONIX = ("modelos/", "app_cel/dist/", "build/", "dist/")
_CANDADO_ONIX = re.compile(r"^(config\.json|contactos\.json|nube_conexion\.json|nube/nube\.json)$", re.I)
_TOKEN = re.compile(r"^(ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})$")


# ---------------------------------------------------------------- git
def _git(ruta, *args, espera=60):
    """Corre git en ese proyecto. En la nube normaliza los fines de línea de Windows (si no, todo sale cambiado)."""
    extra = ["-c", "core.quotepath=off"] + ([] if ES_WINDOWS else ["-c", "core.autocrlf=input"])
    entorno = dict(os.environ, GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    r = subprocess.run(["git", *extra, "-C", str(ruta), *args], capture_output=True, text=True, timeout=espera,
                       env=entorno, creationflags=SI.SIN_VENTANA)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def repos():
    """Tus proyectos con Git (las carpetas de C:\\dev o ~/dev que tienen .git)."""
    if not RAIZ.exists():
        return []
    return sorted((p for p in RAIZ.iterdir() if p.is_dir() and (p / ".git").exists()), key=lambda p: p.name.lower())


def _repo(nombre):
    p = next((r for r in repos() if r.name.lower() == str(nombre or "").strip().lower()), None)
    if p is None:
        raise ValueError(f"No encontré el proyecto «{nombre}»")
    return p


def estado_repo(p, traer=False):
    """{nombre, rama, cambios, adelante, atras, ultimo, cuando}. traer: primero pregunta a GitHub qué hay nuevo."""
    d = {"nombre": p.name, "rama": "", "cambios": 0, "adelante": 0, "atras": 0, "ultimo": "", "cuando": 0}
    try:
        if traer:
            _git(p, "fetch", "--quiet", espera=20)
        c, out, _ = _git(p, "--no-optional-locks", "status", "--porcelain", "-b", espera=20)
        if c == 0:
            lineas = out.splitlines()
            if lineas and lineas[0].startswith("## "):
                cab = lineas.pop(0)[3:]
                d["rama"] = cab.split("...")[0].split()[0]
                m = re.search(r"ahead (\d+)", cab)
                d["adelante"] = int(m.group(1)) if m else 0
                m = re.search(r"behind (\d+)", cab)
                d["atras"] = int(m.group(1)) if m else 0
            # en la otra compu no están las claves (no se copian): que no cuenten como «borradas»
            d["cambios"] = len([ln for ln in lineas if not (ln[:2].strip() == "D" and _no_esta_aqui(ln[3:].strip('"'), p))])
        c, out, _ = _git(p, "log", "-1", "--format=%s%x1f%ct", espera=10)
        if c == 0 and "\x1f" in out:
            d["ultimo"], t = out.split("\x1f", 1)
            d["cuando"] = int(t or 0)
    except Exception as e:
        d["error"] = str(e)[:120]
    return d


def todos_los_repos(traer=False):
    lista = repos()[:15]
    out = [None] * len(lista)
    traer = traer and hay_token()

    def uno(i, p):
        out[i] = estado_repo(p, traer)
    hilos = [threading.Thread(target=uno, args=(i, p), daemon=True) for i, p in enumerate(lista)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(25)
    return [x for x in out if x]


def _es_clave(ruta, p):
    ruta = ruta.replace("\\", "/")
    return bool(_CANDADO.search(ruta) or (p.name.lower() == "onix" and _CANDADO_ONIX.match(ruta)))


def _no_esta_aqui(ruta, p):
    """En la otra compu no existe porque no se copia (una clave, una base de datos, algo que se genera solo)."""
    if _es_clave(ruta, p):
        return True
    if ES_WINDOWS:
        return False
    r = ruta.replace("\\", "/")
    partes = r.split("/")
    if any(x in _NO_SE_COPIA_DIR for x in partes[:-1]) or r.lower().endswith(_NO_SE_COPIA_EXT) or "-journal" in r:
        return True
    return p.name.lower() == "onix" and (r.startswith(_NO_SE_COPIA_ONIX) or r == "Onix.exe")


def _quien(p):
    """Quién firma el commit: el de tu Git, o si en esta compu no hay (la nube), el del último commit."""
    c, email, _ = _git(p, "config", "user.email", espera=10)
    if c == 0 and email:
        return []
    c, out, _ = _git(p, "log", "-1", "--format=%an%x1f%ae", espera=10)
    if c == 0 and "\x1f" in out:
        nombre, correo = out.split("\x1f", 1)
        return ["-c", f"user.name={nombre}", "-c", f"user.email={correo}"]
    return ["-c", "user.name=Onix", "-c", "user.email=onix@localhost"]


def subir(nombre, mensaje=""):
    """Sube los cambios de un proyecto a GitHub. Regresa {ok, texto}."""
    p = _repo(nombre)
    _git(p, "add", "-A", espera=120)
    c, cambiados, err = _git(p, "diff", "--cached", "--name-status", "--no-renames", "-z", espera=60)
    if c != 0:
        return {"ok": False, "texto": f"Git no pudo revisar {p.name}: {err[-200:]}"}
    archivos, malos, no_borrar = [], [], []
    trozos = [t for t in cambiados.split("\0")]
    for estado, ruta in zip(trozos[0::2], trozos[1::2]):
        if not ruta:
            continue
        base = ruta.rsplit("/", 1)[-1]
        if ".sync-conflict-" in base or (base.startswith(".syncthing.") and base.endswith(".tmp")) or base.startswith("~syncthing~"):
            no_borrar.append(ruta)              # copias de Syncthing (choques o a medio llegar): nunca van a GitHub
        elif estado.startswith("D") and _no_esta_aqui(ruta, p):
            no_borrar.append(ruta)              # aquí no está porque no se copia: no se borra del repo
        elif _es_clave(ruta, p):
            malos.append(ruta)
        else:
            archivos.append(ruta)
    if no_borrar:
        _git(p, "reset", "-q", "--", *no_borrar, espera=60)
    if malos:
        _git(p, "reset", "-q", espera=60)
        return {"ok": False, "texto": "No subí nada: se iba a ir un archivo con claves (" + ", ".join(malos[:3]) + ")."}
    if archivos:
        lado = "desde la nube" if EN_LA_NUBE else "desde la PC"
        msj = (mensaje or "").strip() or f"Respaldo {time.strftime('%d/%m/%Y %H:%M')} ({lado})"
        c, _, err = _git(p, *_quien(p), "commit", "-q", "-m", msj, espera=120)
        if c != 0:
            return {"ok": False, "texto": f"No pude guardar los cambios de {p.name}: {err[-200:]}"}
    e = estado_repo(p)
    # lo guardado que no está en GitHub (sirve aunque la rama todavía no tenga su par en GitHub)
    c, ya, _ = _git(p, "log", "--name-only", "-z", "--format=", "--diff-filter=AM", "HEAD", "--not", "--remotes", espera=60)
    pendientes = [r for r in ya.replace("\n", "\0").split("\0") if r] if c == 0 else []
    sin_par = _git(p, "rev-parse", "--abbrev-ref", "@{upstream}", espera=30)[0] != 0
    if not e["adelante"] and not archivos and not pendientes and not sin_par:
        return {"ok": True, "texto": f"{p.name} ya estaba al día en GitHub."}
    # lo que ya estaba guardado sin subir también pasa por el candado
    viejos = [r for r in pendientes if _es_clave(r, p)]
    if viejos:
        return {"ok": False, "texto": "No subí nada: un guardado anterior trae un archivo con claves (" + ", ".join(viejos[:3]) + ")."}
    if not ES_WINDOWS and not hay_token():
        return {"ok": False, "texto": "Guardé los cambios, pero para subirlos desde la nube falta tu token de GitHub "
                                      "(App › Ajustes › Tu PC y tu nube)."}
    c, _, err = _git(p, "push", "-u", "origin", e["rama"] or "HEAD", espera=120)
    if c != 0:
        if "rejected" in err or "fetch first" in err:
            return {"ok": False, "texto": f"GitHub tiene cambios que no están aquí. Primero baja lo nuevo de {p.name}."}
        return {"ok": False, "texto": f"No pude subir {p.name}: {err[-200:]}"}
    n = len(archivos)
    return {"ok": True, "texto": f"Listo, subí {p.name} a GitHub" + (f" ({n} archivo{'s' if n != 1 else ''})." if n else ".")}


def bajar(nombre):
    """Trae lo nuevo de GitHub a ese proyecto (sin mezclar a la fuerza)."""
    p = _repo(nombre)
    c, _, err = _git(p, "pull", "--ff-only", espera=180)
    if c != 0:
        if "would be overwritten" in err or "local changes" in err:
            return {"ok": False, "texto": f"{p.name} tiene cambios sin subir que chocan con lo nuevo. Súbelos primero."}
        if "Not possible to fast-forward" in err or "diverge" in err:
            return {"ok": False, "texto": f"{p.name} y GitHub tienen cambios distintos; eso hay que juntarlo a mano."}
        return {"ok": False, "texto": f"No pude bajar {p.name}: {err[-200:]}"}
    return {"ok": True, "texto": f"Listo, {p.name} ya tiene lo último de GitHub."}


def hay_token():
    if ES_WINDOWS:
        return True                                        # tu PC usa tu sesión de Git de siempre
    try:
        return "github.com" in CREDENCIALES.read_text(encoding="utf-8")
    except OSError:
        return False


def poner_token(token):
    """Solo en la nube: el token para subir a GitHub. Se guarda en un archivo que solo tu usuario lee."""
    token = (token or "").strip()
    if ES_WINDOWS:
        return {"ok": False, "error": "En tu PC Git ya usa tu sesión; el token es para la nube"}
    if token and not _TOKEN.match(token):
        return {"ok": False, "error": "Eso no parece un token de GitHub (empieza con github_pat_ o ghp_)"}
    lineas = []
    try:
        lineas = [ln for ln in CREDENCIALES.read_text(encoding="utf-8").splitlines() if "github.com" not in ln]
    except OSError:
        pass
    if token:
        lineas.append(f"https://x-access-token:{token}@github.com")
    CREDENCIALES.write_text("\n".join(lineas) + ("\n" if lineas else ""), encoding="utf-8")
    os.chmod(CREDENCIALES, 0o600)
    subprocess.run(["git", "config", "--global", "credential.helper", "store"], capture_output=True, timeout=15)
    log.info("Token de GitHub %s en la nube", "puesto" if token else "borrado")
    return {"ok": True}


# ---------------------------------------------------------------- actualizar Ónix
def actualizar_nube():
    """La Ónix de la nube con el código de tu PC. Tarda como un minuto; al volver te avisa en la app."""
    if ES_WINDOWS:
        if SI.activo() and not SI.al_dia("onix-proyectos", 180):
            return {"ok": False, "texto": "Tu código todavía se está copiando a la nube; intenta en un momento."}
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", SI.NUBE_SSH,
                            f"{SI.NUBE_PY} actualizar-nube"], capture_output=True, text=True, timeout=120,
                           creationflags=SI.SIN_VENTANA)
        ultima = next((ln for ln in reversed((r.stdout or "").splitlines()) if ln.startswith("{")), None)
        if r.returncode != 0 or not ultima:
            return {"ok": False, "texto": "No pude hablar con tu nube. ¿Está prendido Tailscale?"}
        return json.loads(ultima)
    fuente = Path.home() / "dev" / "onix"
    script = fuente / "nube" / "actualizar_desde_nube.sh"
    if not script.exists():
        return {"ok": False, "texto": "Todavía no llega el código de Ónix a la nube (C:\\dev\\onix de tu PC)."}
    if SI.activo() and not SI.al_dia("onix-proyectos", 60, otro=False):
        return {"ok": False, "texto": "Tu código todavía se está copiando desde tu PC; intenta en un momento."}
    RESULTADO_NUBE.parent.mkdir(parents=True, exist_ok=True)
    RESULTADO_NUBE.write_text(json.dumps({"pedido": time.time()}), encoding="utf-8")
    # aparte de Ónix (así sigue aunque Ónix se reinicie a la mitad) y como tu usuario, no como administrador:
    # onix-admin solo sabe lanzar ese script fijo (ver nube/onix-admin)
    r = subprocess.run(["sudo", "-n", "/usr/local/sbin/onix-admin", "actualizar"], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        return {"ok": False, "texto": f"No pude empezar la actualización: {(r.stderr or '').strip()[-200:]}"}
    return {"ok": True, "texto": "Actualizando Ónix en la nube. Tarda como un minuto y te aviso cuando quede."}


def avisar_si_se_actualizo(tg):
    """En la nube, al arrancar: si venía de una actualización, te dice cómo salió (una sola vez)."""
    try:
        d = json.loads(RESULTADO_NUBE.read_text(encoding="utf-8"))
    except Exception:
        return
    if "ok" not in d or d.get("avisado") or time.time() - float(d.get("t") or 0) > 900:
        return
    d["avisado"] = True
    RESULTADO_NUBE.write_text(json.dumps(d), encoding="utf-8")
    texto = ("Listo, Ónix en la nube ya está actualizada." if d.get("ok")
             else f"No pude actualizar Ónix en la nube (falló al {d.get('paso') or 'copiar'}). Sigue la versión de antes.")
    try:
        with (tg.a_peticion() if hasattr(tg, "a_peticion") else _nada()):
            tg.mandar(texto)
    except Exception as e:
        log.info("Aviso de actualización: %s", e)


class _nada:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def esperar_codigo_en_pc(espera=180):
    """En la nube: antes de reiniciar tu PC, que ya le haya llegado el código."""
    return (not SI.activo()) or SI.al_dia("onix-proyectos", espera)


def actualizar_pc(cerebro):
    """Ónix en tu PC con el código nuevo: como el código ya llegó solo a C:\\dev\\onix, basta con reiniciarla."""
    if ES_WINDOWS and not EN_LA_NUBE:
        threading.Thread(target=cerebro.reiniciar_desde_cel, daemon=True).start()
        return {"ok": True, "texto": "Reiniciando Ónix en tu PC con lo nuevo. Tarda unos 20 segundos."}
    pin = getattr(cerebro, "pin", None)
    if pin is None:
        return {"ok": False, "texto": "No tengo cómo hablarle a tu PC."}
    if not pin._pc_por_tailscale():
        return {"ok": True, "texto": "Tu PC está apagada. Cuando la prendas, Ónix arranca ya con lo nuevo."}
    if not esperar_codigo_en_pc(180):
        return {"ok": False, "texto": "El código nuevo todavía va llegando a tu PC; intenta en un momento."}
    r = pin.en_la_pc("POST", "/cel/reiniciar", {})
    if not r or r.get("pc") is False:
        return {"ok": True, "texto": "Tu PC está apagada. Cuando la prendas, Ónix arranca ya con lo nuevo."}
    return {"ok": True, "texto": "Reiniciando Ónix en tu PC con lo nuevo. Tarda unos 20 segundos."}


def hacer(accion, datos, cerebro):
    """Lo mismo para la app y para cuando se lo pides a Ónix. Regresa {ok, texto}."""
    datos = datos or {}
    try:
        if accion == "subir":
            return subir(datos.get("repo") or datos.get("proyecto"), datos.get("mensaje") or "")
        if accion == "bajar":
            return bajar(datos.get("repo") or datos.get("proyecto"))
        if accion in ("actualizar_nube", "actualizar_pc", "actualizar_las_dos"):
            # tarda (esperar a que se copie el código, reiniciar): va en segundo plano y te avisa en la app
            threading.Thread(target=_actualizar_y_avisar, args=(accion, cerebro), daemon=True).start()
            donde = {"actualizar_nube": "en tu nube", "actualizar_pc": "en tu PC", "actualizar_las_dos": "en las dos"}[accion]
            return {"ok": True, "texto": f"Va, actualizo Ónix {donde}. Te aviso en la app cuando quede."}
    except ValueError as e:
        return {"ok": False, "texto": str(e)}
    except subprocess.TimeoutExpired:
        return {"ok": False, "texto": "Git tardó demasiado; intenta otra vez."}
    return {"ok": False, "texto": "No conozco esa acción"}


def _actualizar_y_avisar(accion, cerebro):
    try:
        if accion == "actualizar_nube":
            r = actualizar_nube()
        elif accion == "actualizar_pc":
            r = actualizar_pc(cerebro)
        elif EN_LA_NUBE:                                    # la nube se reinicia a sí misma: va al último
            a = actualizar_pc(cerebro)
            b = actualizar_nube()
            r = {"ok": a["ok"] and b["ok"], "texto": f"{a['texto']} {b['texto']}"}
        else:
            b = actualizar_nube()
            a = actualizar_pc(cerebro)
            r = {"ok": a["ok"] and b["ok"], "texto": f"{b['texto']} {a['texto']}"}
    except Exception as e:
        log.exception("Actualizar Ónix: %s", e)
        r = {"ok": False, "texto": f"No pude actualizar Ónix ({e.__class__.__name__})."}
    tg = getattr(cerebro, "cel", None)
    if tg and r.get("texto"):
        try:
            with (tg.a_peticion() if hasattr(tg, "a_peticion") else _nada()):
                tg.mandar(r["texto"])
        except Exception as e:
            log.info("Aviso de actualizar: %s", e)


def resumen():
    """En palabras, para la app o la voz: cómo va la copia y qué proyectos tienen algo pendiente."""
    s = SI.estado()
    partes = []
    if not s["activo"]:
        partes.append("Tu PC y tu nube todavía no están conectadas (en tu PC corre CONECTAR_PC_Y_NUBE.bat).")
    else:
        if s["al_dia"]:
            partes.append("Tu PC y tu nube están iguales.")
        elif not s["conectado"]:
            partes.append("Ahorita no se ven tu PC y tu nube (¿PC apagada?); se ponen al día al conectarse.")
        else:
            falta = sum(c.get("falta_mb") or 0 for c in s["carpetas"] if c.get("on"))
            partes.append(f"Se están copiando {falta:.0f} MB entre tu PC y tu nube.")
        if s["conflictos"]:
            partes.append(f"Hay {len(s['conflictos'])} archivo(s) que se cambiaron en las dos a la vez; quedaron "
                          "las dos versiones.")
    pend = [r for r in todos_los_repos(traer=True) if r["cambios"] or r["adelante"] or r["atras"]]
    for r in pend[:6]:
        cosas = []
        if r["cambios"]:
            cosas.append(f"{r['cambios']} cambio{'s' if r['cambios'] != 1 else ''} sin subir")
        if r["adelante"]:
            cosas.append(f"{r['adelante']} guardado{'s' if r['adelante'] != 1 else ''} sin subir a GitHub")
        if r["atras"]:
            cosas.append(f"{r['atras']} nuevo{'s' if r['atras'] != 1 else ''} en GitHub")
        partes.append(f"{r['nombre']}: " + ", ".join(cosas) + ".")
    if not pend:
        partes.append("Tus proyectos están al día con GitHub.")
    return " ".join(partes)
