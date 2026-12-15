"""Decide qué acciones de Ónix necesitan tu permiso.

Regla: Ónix hace al instante lo que se sabe inofensivo (abrir cosas, música, volumen, leer, buscar,
escribir documentos en sus carpetas). Todo lo demás pregunta "Permitir / Negar": comandos que cambian
tu sistema, archivos fuera de sus carpetas, secretos, mensajes a tu nombre y dinero.

Es una lista de lo permitido, no de lo prohibido: si algo no se reconoce, pregunta. Y si esta revisión
falla por lo que sea, también pregunta (nunca deja pasar por error).
"""
import fnmatch
import glob
import os
import re
import shlex
from pathlib import Path

import logging

from . import rutas

log = logging.getLogger("onix")

AQUI = rutas.DATOS  # carpeta de Ónix: nunca se escribe sin permiso

# ------------------------------------------------------------------ carpetas

def carpetas_libres():
    """Donde Ónix puede crear y editar archivos sin preguntar."""
    bases = [Path.home() / "Documents" / "Onix", Path.home() / "Pictures" / "Onix"]
    try:
        from . import acciones as A
        bases.append(A.carpeta_documentos())
        bases.append(Path(A.carpetas_usuario()["Escritorio"]) / "Ónix")   # lo que le mandas desde el cel
        cfg = {**A.cargar_json("config.defaults.json", {}), **A.cargar_json("config.json", {})}
        for raiz in cfg.get("carpetas_proyectos", ["C:/dev"]):
            bases.append(Path(raiz))
    except Exception:
        pass
    return bases


# Dentro de las carpetas libres, esto siempre pregunta
_PROTEGIDAS = [
    AQUI,                                   # el propio Ónix (carpeta del .exe o del proyecto)
    rutas.RECURSOS,                         # archivos incluidos en el paquete
    Path.home() / ".claude",                # ajustes y hooks de Claude Code
    Path.home() / ".onix",
]
_PARTES_PROTEGIDAS = {".git", ".venv", "node_modules", ".claude"}


def _resuelve(ruta):
    try:
        # una ruta de Windows (C:\…) en la Mac no se puede resolver: antes quedaba «colgada» de la carpeta donde corre Ónix
        if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", str(ruta)):
            return None
        return Path(str(ruta)).expanduser().resolve()
    except Exception:
        return None


def _dentro(p, base):
    try:
        p.relative_to(base.resolve())
        return True
    except (ValueError, OSError):
        return False


def escritura_libre(ruta):
    p = _resuelve(ruta)
    if p is None:
        return False
    if any(_dentro(p, b) for b in _PROTEGIDAS):
        return False
    if _PARTES_PROTEGIDAS & set(p.parts):
        return False
    return any(_dentro(p, b) for b in carpetas_libres())


# ------------------------------------------------------------------ patrones

_FIN = r"""(?=$|[\s"'`;|,)\]}>])"""   # fin de una ruta: fin del texto o donde la corta una comilla, espacio, etc.
_SECRETO = re.compile(
    r"(^|[\\/\s\"'])\.env(\.[\w-]+)?" + _FIN + r"|\.(pem|key|pfx|p12|kdbx)" + _FIN + r"|id_rsa|id_ed25519|"
    r"credentials|\.git-credentials|\.npmrc" + _FIN + r"|\.pypirc" + _FIN + r"|secrets?\.(json|ya?ml|toml)" + _FIN + r"|"
    r"[\\/]\.ssh[\\/]|[\\/]\.aws[\\/]|wallet|"
    # los de Ónix: sus tokens y claves (Groq, VNC, el Pin, la nube)
    r"(^|[\\/\s\"'])(config|nube|nube_conexion)\.json" + _FIN + r"|vnc\.clave|config_local\.h" + _FIN + r"|"
    r"[\\/]\.onix[\\/](claves|tokens?|sesion)|[\\/]?\.onix-tor\b|\.auth_private\b|"
    # historiales de la terminal (traen contraseñas escritas a mano), perfiles de navegador y llaveros (auditoría, dic 2026)
    r"\.(zsh|bash|sh|python|psql|mysql|sqlite)_history\b|\.node_repl_history|ConsoleHost_history|"
    r"Login Data|Web Data|Local State|logins\.json|key[34]\.db|cookies\.sqlite|Cookies\.binarycookies|"
    r"(Chrome|Edge|Brave-Browser|Chromium|Firefox|Vivaldi)[\\/](User Data|Default|Profiles?)\b|[\\/]Cookies" + _FIN + r"|"
    r"\.keychain(-db)?\b|Library[\\/]Keychains|[\\/]\.gnupg\b|\.netrc" + _FIN + r"|[\\/]\.kube[\\/]",
    re.IGNORECASE,
)

_DINERO = re.compile(
    r"binance|bitso|coinbase|kraken|bybit|okx|metamask|paypal|mercadopago|stripe\.com|"
    r"banorte|bbva|santander|banamex|citibanamex|hsbc|nu\.com\.mx|clabe|transfer|withdraw|retiro",
    re.IGNORECASE,
)

_TERMINAL = re.compile(r"powershell|cmd\.exe|símbolo del sistema|command prompt|terminal|bash|wsl|ubuntu",
                       re.IGNORECASE)

_ESQUEMAS_LIBRES = ("http://", "https://", "whatsapp:", "spotify:", "ms-settings:", "mailto:")

# Herramientas de Ónix que no pueden hacer daño
_ONIX_LIBRES = {"mostrar_visual", "grafica", "convertir_video", "vida", "compus", "llamada_telefono", "en_tu_compu", "juntar_audios", "ver_pantalla", "office_leer", "word_escribir", "word_reemplazar", "excel_escribir", "abrir_app", "cerrar_app", "youtube_reproducir", "youtube_buscar", "spotify_buscar",
                "claude_chat", "claude_app", "claude_code", "teclas", "pestana", "editar_texto_activo", "whatsapp_leer",
                "whatsapp_archivo", "portapapeles_historial", "entregas_tec", "terminal_proyecto",
                "medios_app", "correo_mandar", "copiar_portapapeles", "volumen", "medios", "captura_pantalla",
                "tarea_en_segundo_plano", "whatsapp_llamar", "whatsapp_mensaje", "bloquear_pc", "spotify_reproducir",
                "mensaje_al_celular", "compra", "mis_datos", "contrasena", "buscar_archivo", "recordatorio_crear", "recordatorios_listar",
                "recordatorio_cancelar", "rutina", "clima", "brillo", "no_molestar", "salida_audio", "spotify_control",
                "whatsapp_audio", "minimizar_ventanas", "buscar_celular", "dolar", "memoria", "ventana", "correo", "correo_buscar",
                "agenda", "claude_en_proyecto", "programar", "trabajo_programa", "programa_nota", "notificaciones",
                "grabar_clase", "copiar_texto_pantalla", "modo_enfoque", "horas_proyectos", "gastos", "sin_contestar",
                "suspender_pc", "apagar_pc", "navegar", "pin_mostrar", "tareas_tec", "platica_buscar", "claude_code_pedido", "uso_claude", "google_docs",
                "plan_semana", "estudiar", "pedidos", "precio", "gamz", "grabaciones",
                "bot_movimientos", "bot_explicar", "bot_enlace", "control_pc", "usar_compu", "pc_y_nube"}   # del bot: leer y mandarte su link (no mueven nada)      # suspender pregunta él mismo (cuenta regresiva por voz, botón en la app)

# Herramientas de Claude Code que solo leen o buscan
_LECTURA = {"Glob", "Grep", "LS", "WebSearch", "WebFetch", "TodoWrite", "NotebookRead"}
_ONIX_LIBRES = _ONIX_LIBRES | {"buscar_vuelos", "pulso", "pendientes", "tareas_automaticas", "modo_ausente"}    # solo arma la búsqueda y abre la página (estaba sin registrar)


def _corto(texto, n=120):
    t = " ".join(str(texto).split())
    return t if len(t) <= n else t[: n - 1] + "…"


# ------------------------------------------------------------------ decisión

# ------------------------------------------------------------------ secretos por ruta (no solo por nombre)
# Antes todo era por el nombre escrito tal cual: «.ss?/id_e*», un enlace o «confi?.json» no se reconocían (auditoría
# de dic 2026). Ahora la ruta se resuelve (~, .., enlaces) y un comodín que pueda abrir un secreto cuenta como secreto.
_NOMBRES_SECRETOS = (
    ".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "*.kdbx", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
    "credentials", "credentials.json", ".git-credentials", ".npmrc", ".pypirc", ".netrc", "secrets.json", "secret.json",
    "secrets.yaml", "secrets.yml", "secrets.toml", "config.json", "nube.json", "nube_conexion.json", "vnc.clave",
    "config_local.h", "*.auth_private", ".zsh_history", ".bash_history", ".sh_history", ".python_history", ".node_repl_history",
    ".psql_history", ".mysql_history", ".sqlite_history", "consolehost_history.txt", "login data", "login data-journal",
    "cookies", "cookies-journal", "local state", "web data", "logins.json", "key3.db", "key4.db", "cookies.sqlite",
    "cookies.binarycookies", "*.keychain", "*.keychain-db", "wallet.dat")
# nombres de ejemplo contra los que se prueba un comodín: si «confi?.json» o «.ss?» le atina a uno, puede abrir un secreto
_MUESTRAS = tuple(n.replace(".env.*", ".env.local").replace("*", "x") for n in _NOMBRES_SECRETOS
                  if n != "consolehost_history.txt") + (     # («*.txt» es de todos los días)
    ".ssh", ".aws", ".gnupg", ".kube", ".onix", ".claude", "secretos", "claves", "tokens", "keychains", "user data")
_COMODIN = re.compile(r"[*?]|\[[^\]]*\]")
_CASA_VAR = re.compile(r"^(\$\{?HOME\}?|\$env:(USERPROFILE|HOME)|%USERPROFILE%|%HOME%)(?=$|[\\/])", re.I)
_UNC = re.compile(r"""(?:^|[\s"'=(,;|&<>])(?:\\\\|//)[\w.@$-]+[\\/]""")


def tiene_unc(texto):
    """True si el texto trae una ruta de red (\\\\compu\\carpeta o //compu/carpeta): leerla ya manda datos a esa compu."""
    return bool(_UNC.search(str(texto or "")))


def _expandir(t):
    return _CASA_VAR.sub("~", str(t or "").strip())


def _carpetas_secretas():
    """Carpetas donde todo son llaves o contraseñas."""
    casa = Path.home()
    apoyo, local = casa / "Library" / "Application Support", casa / "AppData" / "Local"
    return [casa / ".ssh", casa / ".aws", casa / ".gnupg", casa / ".kube", casa / ".config" / "gcloud",
            casa / "Library" / "Keychains", casa / "Library" / "Cookies", casa / ".onix" / "secretos",
            casa / ".onix" / "claves", casa / ".onix" / "tokens",
            apoyo / "Google" / "Chrome", apoyo / "Microsoft Edge", apoyo / "BraveSoftware", apoyo / "Firefox",
            local / "Google" / "Chrome" / "User Data", local / "Microsoft" / "Edge" / "User Data",
            local / "BraveSoftware", casa / "AppData" / "Roaming" / "Mozilla" / "Firefox",
            casa / ".config" / "google-chrome", casa / ".mozilla"]


def _raices_con_secretos():
    """Carpetas donde hay secretos sueltos entre lo demás: tu carpeta personal, la de Ónix y ~/.onix."""
    return [Path.home(), Path.home() / ".onix", AQUI, rutas.RECURSOS, Path(__file__).resolve().parents[1]]


def _bajo(p, base):
    """p está en base (o es base), sin fijarse en mayúsculas: en la Mac y en Windows «~/.SSH» es «~/.ssh»."""
    try:
        a, b = os.path.normcase(str(p)).lower(), os.path.normcase(str(base.resolve())).lower()
    except OSError:
        return False
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def ruta_secreta(ruta):
    """True si la ruta, ya resuelta, es un archivo o una carpeta con llaves o contraseñas."""
    t = str(ruta or "").strip().strip("\"'")
    if not t:
        return False
    if _SECRETO.search(t):
        return True
    p = _resuelve(_expandir(t))
    if p is None:
        return False
    nombre = p.name.lower()
    return bool(_SECRETO.search(str(p)) or any(fnmatch.fnmatchcase(nombre, n) for n in _NOMBRES_SECRETOS)
                or any(_bajo(p, c) for c in _carpetas_secretas()))


def carpeta_con_secretos(ruta):
    """True si buscar en esa carpeta (con todo lo que tiene adentro) puede sacar llaves: es tu carpeta personal, la de
    Ónix, ~/.onix, una de puras llaves, o una que las contiene."""
    p = _resuelve(_expandir(ruta))
    if p is None:
        return True
    if any(_bajo(p, c) for c in _carpetas_secretas()):
        return True
    for raiz in _raices_con_secretos() + _carpetas_secretas():
        try:
            if _bajo(raiz.resolve(), p):
                return True
        except OSError:
            continue
    return False


def comodin_abre_secretos(patron):
    """True si el patrón (con * ? o [ ]) le puede atinar a un secreto: un comodín en una carpeta («.ss?/…», «**/…»
    cuenta según su último pedazo) o un nombre como «confi?.json», «*.json», «id_e*» o «*»."""
    partes = [x for x in str(patron or "").strip().strip("\"'").replace("\\", "/").split("/") if x]
    if not partes:
        return False
    for carpeta in partes[:-1]:
        if carpeta != "**" and _COMODIN.search(carpeta) and any(fnmatch.fnmatchcase(m, carpeta.lower()) for m in _MUESTRAS):
            return True
        if carpeta != "**" and _COMODIN.search(carpeta) and not re.search(r"[A-Za-z0-9]{3}", carpeta):
            return True                              # «*/…», «?/…»: cualquier carpeta
    ultimo = partes[-1].lower()
    return bool(_COMODIN.search(ultimo)) and any(fnmatch.fnmatchcase(m, ultimo) for m in _MUESTRAS)


def _palabras(cmd, cortes=False):
    """Las palabras de un comando como las junta la terminal: «~/.s"s"h» es una sola. Regresa cada palabra en sus dos
    lecturas (PowerShell deja la diagonal invertida; Bash la quita), sin repetir. Con cortes=True pone un None donde
    acaba un comando y empieza otro (; | & paréntesis o renglón nuevo), para saber de qué programa es cada palabra."""
    c, salida, actual, bash, q, hay, i = str(cmd or ""), [], [], [], None, False, 0

    def cierra():
        nonlocal actual, bash, hay
        if hay:
            a, b = "".join(actual), "".join(bash)
            salida.append((a, b))
        actual, bash, hay = [], [], False
    while i < len(c):
        ch = c[i]
        if q:
            if ch == q:
                q = None
            else:
                actual.append(ch)
                bash.append(ch)
        elif ch in "\"'":
            q, hay = ch, True
        elif ch.isspace() or ch in ";|&<>()":
            cierra()
            if cortes and (ch in ";|&()\n") and salida and salida[-1] is not None:
                salida.append(None)
        elif ch == "\\" and i + 1 < len(c):
            actual.append(ch)
            actual.append(c[i + 1])
            bash.append(c[i + 1])
            hay = True
            i += 1
        else:
            actual.append(ch)
            bash.append(ch)
            hay = True
        i += 1
    cierra()
    return salida


_CD = {"cd", "chdir", "pushd", "set-location", "sl"}
_RUTA = re.compile(r"^(~|/|\.{1,2}([\\/]|$)|[A-Za-z]:[\\/])|[\\/]")
_PS_TODO = {"select", "select-object", "-property", "-expandproperty", "-excludeproperty", "fl", "ft", "format-list",
            "format-table", "-like", "-notlike", "-match"}


# El texto que «cat > archivo <<'FIN' … FIN» (o tee) escribe en un archivo es contenido, no parte del comando: es lo
# mismo que la herramienta Write, que tampoco revisa lo que escribe. Antes cada palabra de ese texto se leía como si
# fuera un argumento: el «*» de «from manim import *» contaba como un comodín que podía abrir llaves y salía la
# tarjeta «Leer un archivo con llaves o contraseñas» por guardar código (3 dic 2026, el video de Rodrigo).
# Solo con el delimitador entre comillas (ahí la terminal no expande nada) y solo si va directo a cat o tee: lo que se
# le pasa a bash, python o a una tubería sí se corre, y eso se sigue revisando palabra por palabra.
_HEREDOC = re.compile(r"""^([^\n]*?)<<-?[ \t]*(['"])([A-Za-z_]\w*)\2([^\n]*)\n(.*?)^[ \t]*\3[ \t]*$""", re.M | re.S)


def sin_texto_de_archivo(cmd):
    """El comando sin el texto que solo se guarda en un archivo con «cat > archivo <<'FIN'» o tee."""
    def quita(m):
        antes, despues = m.group(1), m.group(4)
        ultimo = re.split(r"&&|;", antes)[-1]
        if not re.match(r"\s*(cat|tee)\b", ultimo) or re.search(r"[|`]|\$\(|&(?!&)", ultimo) \
                or re.search(r"[|;&`]|\$\(", despues):
            return m.group(0)
        return f"{antes}{despues}\n"
    return _HEREDOC.sub(quita, str(cmd or ""))


# «sed 's/[0-9]*\.mp4/final.mp4/' script.py»: lo que va entre comillas es lo que sed busca y por qué lo cambia, no un
# archivo. Antes su «*» y sus corchetes contaban como comodín de archivos y pedía la tarjeta de llaves (3 dic 2026).
# Solo sustituir (s) o cambiar letras (y), sin las banderas que escriben a un archivo (w) o corren algo (e).
_SED = {"sed", "gsed"}
_SED_SUSTITUIR = re.compile(r"^(?:\d+|\$)?(?:,(?:\d+|\$))?[sy]([/|#,@:!%])(?:(?!\1).)*\1(?:(?!\1).)*\1[gIip0-9]*$", re.S)


def _rutas_y_comodines(cmd, cwd=None):
    """(rutas resueltas que toca el comando, ¿trae un comodín que puede abrir secretos?). Sigue los «cd» para resolver
    las rutas relativas, y abre los comodines contra el disco («o*x» puede ser la carpeta de Ónix)."""
    hallados, sospechoso, anterior = [], False, ""
    aqui = _resuelve(cwd) if cwd else None
    prog, sed_listo, previa = None, False, ""        # el programa del comando en turno, si ya pasó el programa de
    for par in _palabras(cmd, cortes=True):          # sed y la palabra anterior tal cual («-E» no es «-e»)
        if par is None:                              # acabó un comando (; | && o renglón nuevo)
            prog, sed_listo, previa = None, False, ""
            continue
        cruda, sin_barra = par
        if prog is None:
            if not re.match(r"^[A-Za-z_]\w*=", cruda):   # («VAR=valor programa …»: el programa viene después)
                prog = re.sub(r"\.exe$", "", re.split(r"[\\/]", cruda.lower())[-1])
        elif prog in _SED:
            es_programa = previa in ("-e", "--expression") or (
                not sed_listo and not cruda.startswith("-") and previa not in ("-f", "--file")
                and not (previa == "-i" and cruda == ""))
            if previa in ("-e", "--expression", "-f", "--file") or es_programa:
                sed_listo = True
            previa = cruda
            if es_programa and _SED_SUSTITUIR.match(cruda):
                anterior = cruda.lower()
                continue
        antes = len(hallados)
        for palabra in dict.fromkeys((cruda, sin_barra)):
            valor = palabra.split("=", 1)[1] if re.match(r"^-{0,2}[\w-]+=", palabra) and "://" not in palabra else palabra
            valor = _expandir(valor)
            if not valor or "://" in valor or valor.startswith(("$", "-")) and not _RUTA.search(valor[1:]):
                continue
            es_ruta = bool(_RUTA.search(valor))
            if _COMODIN.search(valor) or ("{" in valor and "," in valor and es_ruta):
                solo = valor.strip("\"'") in ("*", "?")
                if solo and (anterior in _PS_TODO or re.match(r"^[\d.)$]", anterior or "x") or valor == "?"):
                    continue                         # «Select-Object *», «2 * 3», «| ? {…}»: no son archivos
                if es_ruta or solo or valor.startswith((".", "*")) or re.search(r"\.\w+$", valor):
                    if "{" in valor or comodin_abre_secretos(valor):
                        sospechoso = True
                    absoluta = re.match(r"^(~|/|[A-Za-z]:[\\/])", valor)
                    base = valor if absoluta else (str(aqui / valor) if aqui is not None else "")
                    try:                             # (relativo y sin saber desde dónde: no se abre contra el disco)
                        for x in (glob.glob(os.path.expanduser(base))[:60] if base else []):
                            hallados.append(Path(x).resolve())
                    except (OSError, ValueError, re.error):
                        pass
                continue
            if es_ruta or (aqui is not None and anterior in _CD):
                absoluta = re.match(r"^(~|/|[A-Za-z]:[\\/])", valor)
                p = _resuelve(valor) if absoluta else (_resuelve(str(aqui / valor)) if aqui is not None else None)
                if p is not None:
                    hallados.append(p)
        if anterior in _CD:                          # lo que sigue se resuelve desde ahí (si no se supo, ya no se sabe)
            aqui = hallados[-1] if len(hallados) > antes else None
        anterior = cruda.lower()
    return hallados, sospechoso


def rutas_de_comando(cmd, cwd=None):
    """Las rutas (ya resueltas) que nombra un comando, con los comodines abiertos y siguiendo sus «cd»."""
    try:
        return _rutas_y_comodines(cmd, cwd)[0]
    except Exception as e:
        log.debug("rutas del comando: %s", e)
        return []


def comando_toca_secretos(cmd, cwd=None):
    """True si el comando nombra (tal cual, con comodines, por un enlace o con ~) algo con llaves o contraseñas."""
    c = sin_texto_de_archivo(cmd)
    if _SECRETO.search(c):
        return True
    try:
        hallados, sospechoso = _rutas_y_comodines(c, cwd)
    except Exception as e:                           # ante la duda, pregunta
        log.debug("secretos del comando: %s", e)
        return True
    return sospechoso or any(ruta_secreta(str(p)) for p in hallados)


_TIPOS_CODIGO = {"py", "js", "ts", "jsx", "tsx", "md", "html", "css", "java", "c", "cpp", "h", "go", "rust", "swift",
                 "kotlin", "ruby", "php", "sql", "txt"}


def toca_secretos(corto, args, cwd=None):
    """¿Esta herramienta lee, busca o copia algo con llaves o contraseñas? Comandos: por lo que nombran. Read/Write:
    por la ruta resuelta. Grep y Glob: si buscan en una carpeta con secretos sin un filtro que los deje fuera."""
    a = args or {}
    if corto in ("Bash", "PowerShell"):
        return comando_toca_secretos(a.get("command"), cwd)
    if corto in ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "LS"):
        return ruta_secreta(a.get("file_path") or a.get("notebook_path") or a.get("path") or "")
    if corto not in ("Grep", "Glob"):
        return False
    ruta = str(a.get("path") or "").strip() or str(cwd or "~")
    patron, filtro = str(a.get("pattern") or ""), str(a.get("glob") or "")
    if ruta_secreta(ruta) or _SECRETO.search(filtro) or (corto == "Glob" and _SECRETO.search(patron)):
        return True
    p = _resuelve(_expandir(ruta))
    if p is not None and p.is_file():
        return False                                 # un archivo que no es secreto
    if corto == "Glob":
        if re.match(r"^(~|/|[A-Za-z]:[\\/])", patron):               # el patrón trae su propia carpeta
            fija = re.split(r"[*?\[]", patron, 1)[0]
            return comodin_abre_secretos(patron) and carpeta_con_secretos(fija if fija.endswith(("/", "\\")) else
                                                                           os.path.dirname(fija) or fija)
        return carpeta_con_secretos(ruta) and comodin_abre_secretos(patron or "*")
    if not carpeta_con_secretos(ruta):
        return False
    if filtro and not filtro.startswith("!") and not any(comodin_abre_secretos(x) or not _COMODIN.search(x) and
                                                         ruta_secreta(x) for x in re.split(r"[,{}\s]+", filtro) if x):
        return False                                 # «*.py» en la carpeta de Ónix no puede sacar config.json
    return str(a.get("type") or "").lower() not in _TIPOS_CODIGO


# ------------------------------------------------------------------ comandos que solo leen
# Antes un solo patrón revisaba Bash y PowerShell viendo nada más la primera palabra: pasaban «… | sort -o archivo»,
# «git log --output=archivo», «git branch -D main», «Measure-Command { … }» y «Format-Volume» (auditoría de dic 2026).
# Ahora cada terminal tiene su análisis y los dos son listas de lo permitido: programas, cmdlets y opciones completas.
_OPC_CORTA = re.compile(r"^-[A-Za-z0-9]+$")
_OPC_LARGA = re.compile(r"^--(color(=\w+)?|all|human-readable|lines=\d+|bytes=\d+|line-number|ignore-case|count|"
                        r"include=[\w.*-]+|exclude=[\w.*-]+|exclude-dir=[\w.*-]+|recursive|version|help)$")
# git: solo ver, con opciones de lista (--output, --ext-diff, --textconv, --no-index y -o escriben o corren programas)
_GIT_OPC = re.compile(
    r"^(--|-\d+|-[nU]\d*|-[pvsruwba]{1,3}|--(oneline|stat|shortstat|numstat|name-only|name-status|graph|all|decorate|"
    r"no-color|color|cached|staged|short|porcelain|branch|abbrev-ref|show-toplevel|show-current|no-merges|merges|"
    r"reverse|follow|patch|no-patch|summary|abbrev-commit|first-parent|list|remotes|verbose|others|exclude-standard|"
    r"modified|deleted|is-inside-work-tree|ignore-all-space|ignore-space-change|word-diff|tags|long|always|dirty|"
    r"no-ext-diff|no-textconv)|--(date|since|until|after|before|author|grep|max-count|pretty|format|abbrev|unified|"
    r"diff-filter|stat|color|word-diff|skip|contains|merged|no-merged|sort|points-at)=[^\n]*)$")
_GIT_VER = {"status", "log", "diff", "show", "rev-parse", "ls-files", "describe", "blame", "shortlog"}
_SOLO_OPCIONES = {"pwd", "whoami", "uptime", "sw_vers", "systeminfo", "uname", "hostname", "id", "tasklist", "df", "ps"}
_LEEN_BASH = {"ls", "dir", "cat", "head", "tail", "wc", "nl", "stat", "du", "which", "type", "where", "basename",
              "dirname", "realpath", "cut", "column", "rev", "grep", "egrep", "fgrep", "findstr", "echo"} | _SOLO_OPCIONES
_FILTROS_BASH = {"head", "tail", "wc", "nl", "cat", "cut", "column", "rev", "grep", "egrep", "fgrep", "findstr", "sort",
                 "uniq", "tr"}


def _git_solo_ve(args):
    args = [a for a in args if a != "--no-pager"]
    if not args:
        return False
    sub, resto = args[0].lower(), args[1:]
    opciones = [a for a in resto if a.startswith("-")]
    sueltos = [a for a in resto if not a.startswith("-")]
    if not all(_GIT_OPC.match(a) for a in opciones):
        return False
    if sub in _GIT_VER:
        return True
    if sub == "branch":                              # solo listar: «git branch nombre» la crea y -D la borra
        return not sueltos
    if sub == "remote":
        return resto in ([], ["-v"])
    if sub == "tag":
        return not sueltos and all(a in ("-l", "--list") for a in opciones)
    return sub == "stash" and resto == ["list"]


def _programa_solo_lee(prog, args, filtro=False):
    """Un programa de la lista con opciones que no escriben ni corren nada."""
    opciones = [a for a in args if a.startswith("-")]
    sueltos = [a for a in args if not a.startswith("-")]
    if prog == "git":
        return not filtro and _git_solo_ve(args)
    if prog in ("python", "python3", "node", "claude"):
        return not filtro and args in (["--version"], ["-V"])
    if prog == "npm":
        return not filtro and (args == ["--version"] or (bool(args) and args[0] in ("ls", "list") and all(
            re.match(r"^(-g|--global|--all|--depth=\d+|[\w@/.-]+)$", a) for a in args[1:])))
    if prog in ("pip", "pip3"):
        return not filtro and bool(args) and args[0] in ("list", "show") and all(
            re.match(r"^(--outdated|-v|--format=\w+|[\w.-]+)$", a) for a in args[1:])
    if prog == "winget":
        return not filtro and bool(args) and args[0] in ("list", "search", "show") and all(
            re.match(r"^(--(name|id|source|exact|query)|-[eq]|[\w .-]+)$", a) for a in args[1:])
    if prog == "date":
        return all(a.startswith("+") or a in ("-u", "-R", "-I") for a in args)
    if prog == "ipconfig":
        return args in ([], ["/all"])
    if prog == "sort":                               # -o y --output escriben; --compress-program corre un programa
        return all(re.match(r"^-([rnufbhVdiM]+|k[\w.,]*|t.?)$", a) for a in opciones)
    if prog == "uniq":
        return not sueltos and all(re.match(r"^-[cdui]+$", a) for a in opciones)
    if prog == "tr":
        return all(re.match(r"^-[cdst]+$", a) for a in opciones)
    if prog in _SOLO_OPCIONES:
        if prog == "hostname" and sueltos:           # «hostname nombre» lo cambia
            return False
        return all(_OPC_CORTA.match(a) or a.startswith("/") for a in opciones + sueltos) or prog in ("ps", "id", "df")
    if prog in (_FILTROS_BASH if filtro else _LEEN_BASH):
        return all(_OPC_CORTA.match(a) or _OPC_LARGA.match(a) for a in opciones)
    return False


def lectura_bash(cmd):
    """True si el comando de Bash solo lee: un programa de la lista y, si hay tubería, solo filtros de la lista. Nada
    de ; && > < $ ni backticks."""
    c = re.sub(r"\s+2>\s*(/dev/null|&1)(?=\s|$)", " ", str(cmd or "")).strip()
    if not c or re.search(r"[;&<>`$\n\r]", c):
        return False
    try:
        lex = shlex.shlex(c, posix=True, punctuation_chars="|")
        lex.whitespace_split = True
        lex.commenters = ""
        piezas = list(lex)
    except ValueError:
        return False
    tramos = [[]]
    for p in piezas:
        if p and set(p) == {"|"}:
            if p != "|":
                return False
            tramos.append([])
        else:
            tramos[-1].append(p)
    for n, tramo in enumerate(tramos):
        if not tramo:
            return False
        prog = re.sub(r"\.exe$", "", tramo[0].lower())
        if not _programa_solo_lee(prog, tramo[1:], filtro=n > 0):
            return False
    return True


# PowerShell con tuberías: "Get-ChildItem ... | Where-Object {...} | Select-Object Name" solo lee.
# Se permite si CADA comando de la tubería es un cmdlet de la lista (completo, no por su verbo: «Format-Volume» y
# «Measure-Command» pasaban por empezar con format y measure) y los bloques { } solo comparan propiedades.
_CMDLETS_LECTURA = {
    "get-date", "get-process", "get-service", "get-childitem", "get-content", "get-item", "get-itemproperty",
    "get-itempropertyvalue", "test-path", "resolve-path", "get-location", "get-volume", "get-psdrive", "get-computerinfo",
    "get-netipaddress", "get-nettcpconnection", "get-netadapter", "get-ciminstance", "get-wmiobject", "get-startapps",
    "get-appxpackage", "get-command", "get-filehash", "get-disk", "get-partition", "get-hotfix", "get-module",
    "get-alias", "get-culture", "get-timezone", "get-uptime", "get-host", "get-member", "get-unique", "get-printer",
    "get-pnpdevice", "get-winevent", "get-eventlog", "get-scheduledtask", "get-package", "get-acl", "get-physicaldisk",
    "select-object", "where-object", "sort-object", "group-object", "measure-object", "compare-object", "select-string",
    "format-table", "format-list", "format-wide", "out-string", "out-host", "write-output", "write-host",
    "convertto-json", "convertto-csv", "convertto-html", "convertfrom-json", "convertfrom-csv", "join-path", "split-path"}
_ALIAS_LECTURA = {"gci", "dir", "ls", "gc", "type", "cat", "where", "?", "select", "sort", "ft", "fl",
                  "measure", "group", "pwd", "echo", "hostname", "whoami", "sls", "gi", "gcm", "gps"}
# los cmdlets que aceptan un bloque { } (un filtro o una columna calculada)
_CON_BLOQUE = {"where-object", "where", "?", "select-object", "select", "sort-object", "sort", "group-object", "group",
               "format-table", "ft", "format-list", "fl"}
_OPER_PS = {"eq", "ne", "gt", "ge", "lt", "le", "like", "notlike", "match", "notmatch", "contains", "notcontains", "in",
            "notin", "and", "or", "not", "is", "isnot", "ceq", "cne", "ieq", "clike", "ilike", "cmatch", "imatch"}
_PELIGRO_PS = re.compile(r"[;&<>`]|\$\(|::|\biex\b|invoke-|\.invoke\(|start-process|\bstart\b|-exec|"
                         r"\bset-|\bnew-|\bremove-|\bmove-|\bcopy-|\brename-|\bclear-|\bstop-|\brestart-|"
                         r"\badd-|\bout-file|\bdel\b|\brm\b|\brd\b|\bmd\b|foreach-object|%\s*\{", re.IGNORECASE)
# un programa con sus argumentos metido entre comillas («cmd /c …», «python x.py»): no es un dato
_COMANDO_CITADO = re.compile(r"(?:^|[\s(;|&])(cmd|powershell|pwsh|python[\d.]*|py|node|bash|sh|zsh|wscript|cscript|mshta|"
                             r"rundll32|regsvr32|curl|wget|certutil|bitsadmin)(\.exe)?\s+\S|&|\$\(|\biex\b|invoke-", re.I)


# métodos que solo leen o calculan (en objetos: $_.Name.ToLower(); estáticos: [math]::Round(...))
_METODOS_OK = {"tostring", "tolower", "toupper", "trim", "trimend", "trimstart", "substring", "contains",
               "startswith", "endswith", "split", "indexof", "padleft", "padright", "gettype", "equals",
               "round", "floor", "ceiling", "abs", "min", "max", "pow", "now", "today", "getfilename",
               "getextension", "getfilenamewithoutextension", "getdirectoryname", "combine", "join",
               "adddays", "addhours", "addminutes", "format", "isnullorempty", "isnullorwhitespace"}
_TIPOS_OK = {"math", "system.math", "datetime", "system.datetime", "timespan", "system.timespan",
             "io.path", "system.io.path", "string", "system.string"}


def _partir(c):
    """Separa los comandos por ';' (fuera de comillas y de llaves): cada uno se revisa por su cuenta."""
    partes, actual, comilla, llaves, i = [], [], None, 0, 0
    while i < len(c):
        ch = c[i]
        if comilla:
            actual.append(ch)
            if ch == "`" and comilla == '"' and i + 1 < len(c):
                actual.append(c[i + 1])
                i += 2
                continue
            if ch == comilla:
                comilla = None
        elif ch in "\"'":
            comilla = ch
            actual.append(ch)
        elif ch == "{":
            llaves += 1
            actual.append(ch)
        elif ch == "}":
            llaves = max(0, llaves - 1)
            actual.append(ch)
        elif ch == ";" and llaves == 0:
            partes.append("".join(actual))
            actual = []
        else:
            actual.append(ch)
        i += 1
    partes.append("".join(actual))
    return [p.strip() for p in partes if p.strip()]


# abrir una app instalada (de la Store): lo mismo que "abre X", no es delicado
_ABRIR_PS = re.compile(r"""^start-process\s+(["'])(shell:appsfolder\\[^"'`$]+)\1$""", re.IGNORECASE)
# abrir una página: ya no cuenta como «solo leer» (la dirección puede llevar tus datos); se trata como abrir_url
_ABRIR_URL_PS = re.compile(r"""^start-process\s+(["'])(https?://[^"'`$\s]+)\1$""", re.IGNORECASE)
_ESPERAR_PS = re.compile(r"^start-sleep(\s+-(s|seconds|milliseconds|m))?\s+\d+(\.\d+)?$", re.IGNORECASE)


def _quitar_envoltura_ps(cmd):
    c = str(cmd or "").strip()
    c = re.sub(r"^(powershell|pwsh)(\.exe)?\s+(-\w+\s+)*?-command\s+", "", c, flags=re.IGNORECASE).strip()
    if len(c) >= 2 and c[0] == c[-1] and c[0] in "\"'":
        c = c[1:-1]
    return c


def solo_lectura_ps(cmd):
    """True si el comando de PowerShell no puede cambiar nada: solo lee, espera o abre una app instalada.
    Varios comandos con ';' pasan solo si cada uno pasa."""
    c = _quitar_envoltura_ps(cmd)
    # $(…) ejecuta código incluso dentro de comillas: eso siempre pregunta
    if "$(" in c:
        return False
    partes = _partir(c)
    return bool(partes) and all(_ABRIR_PS.match(p) or _ESPERAR_PS.match(p) or _una_lectura(p) for p in partes)


_RED_PS = re.compile(r"resolve-dnsname|test-connection|test-netconnection|test-computersecurechannel|net\.dns|"
                     r"nslookup|ping\b|-computername\b|-cimsession\b|-uri\b", re.IGNORECASE)


def _bloque_simple(b):
    """Lo de adentro de un { }: solo propiedades de $_ comparadas con datos. Cualquier palabra suelta sería un programa
    («{ cmd /c … }», «{ python x.py }»), y eso no es leer."""
    if re.search(r"[|;&{}`]", b):
        return False
    for m in re.finditer(r"(?<![\w$.:-])(-?)([A-Za-z][\w-]*)", b):
        palabra = m.group(2).lower()
        if m.group(1):
            if palabra not in _OPER_PS:
                return False
        elif palabra not in ("x", "t", "get-date"):
            return False
    return True


def _sin_bloques(c):
    """El comando con sus bloques { } simples cambiados por «B» y sus columnas calculadas @{…} por «H»; None si algún
    bloque hace algo más que escoger o comparar propiedades."""
    for _ in range(30):
        m = re.search(r"(@?)\{([^{}]*)\}", c)
        if not m:
            break
        if m.group(1):
            if not re.fullmatch(r"\s*(?:(?:n|name|l|label|e|expression)\s*=\s*(?:'t'|\"t\"|B)\s*[;,]?\s*)+", m.group(2), re.I):
                return None
            c = c[:m.start()] + " H " + c[m.end():]
        elif _bloque_simple(m.group(2)):
            c = c[:m.start()] + " B " + c[m.end():]
        else:
            return None
    return None if re.search(r"[{}]", c) else c


def _una_lectura(c):
    # «Resolve-DnsName <tus-datos>.sitio.com» o un Test-Connection sacan datos por DNS: eso no es solo leer
    if _RED_PS.search(c) or tiene_unc(c):
        return False
    # lo que va entre comillas es dato (rutas, patrones como 'bot|panel'), no código… salvo que sea un comando
    for texto in re.findall(r"'((?:[^']|'')*)'", c) + re.findall(r'"((?:[^"`]|`.)*)"', c):
        if _COMANDO_CITADO.search(texto):
            return False
    c = re.sub(r"'(?:[^']|'')*'", "'t'", c)
    c = re.sub(r'"(?:[^"`]|`.)*"', '"t"', c)
    # tirar errores a la nada no escribe nada: 2>$null, *>$null, 2>&1
    c = re.sub(r"[\d*]?>\s*\$null", " ", c, flags=re.IGNORECASE).replace("2>&1", " ")
    # estáticos: solo matemáticas, fechas, rutas y texto ([IO.File]::Delete NO)
    for tipo, metodo in re.findall(r"\[([\w.]+)\]::(\w+)", c):
        if tipo.lower() not in _TIPOS_OK or metodo.lower() not in _METODOS_OK:
            return False
    c = re.sub(r"\[[\w.]+\]::\w+", " X", c)
    # métodos de objetos: $_.Name.ToLower() sí; $_.Delete(), .MoveTo(), .Kill() NO
    for metodo in re.findall(r"\.(\w+)\s*\(", c):
        if metodo.lower() not in _METODOS_OK:
            return False
    c = _sin_bloques(c)
    if not c or _PELIGRO_PS.search(c):
        return False
    conocidos = _CMDLETS_LECTURA | _ALIAS_LECTURA
    for tramo in c.split("|"):
        m = re.match(r"^[\s(]*([A-Za-z?][\w-]*|\?)", tramo)
        palabra = m.group(1).lower() if m else ""
        if palabra not in conocidos:
            return False
        if palabra in ("hostname", "whoami", "pwd") and len(tramo.split()) > 1:
            return False                             # «hostname otro» lo cambia
        if re.search(r"(^|\s)[BH](\s|$)", tramo) and palabra not in _CON_BLOQUE:
            return False                             # «Measure-Command { … }» corre el bloque: solo filtros y columnas
        if palabra == "sort" and not all(re.match(r"^-(property|descending|desc|unique|casesensitive|culture|top|bottom|stable)$",
                                                  a, re.I) for a in tramo.split() if a.startswith("-")):
            return False                             # en Bash «sort -o archivo» escribe
    # lo que abre un paréntesis también tiene que ser un cmdlet de lectura: «Get-Date (calc)» corre calc
    for palabra in re.findall(r"\(\s*([A-Za-z][\w.-]*)", c):
        if palabra.lower() not in conocidos | {"x", "b", "h"}:
            return False
    # cualquier otro cmdlet escondido (Verbo-Nombre) también tiene que ser de la lista
    for verbo, nombre in re.findall(r"(?<![\w\\/:.-])([A-Za-z]+)-([A-Za-z]+)\b", c):
        if f"{verbo}-{nombre}".lower() not in _CMDLETS_LECTURA:
            return False
    return True


# Después de leer algo de fuera ya no se confía en los analizadores de arriba: solo pasa sin tarjeta un comando exacto
# de esta lista, sin tuberías, sin { }, sin comodines, sin $ ni backticks y con las comillas envolviendo palabras
# completas (así lo que revisa Ónix es exactamente lo que va a leer la terminal).
_ESTRICTOS = {"ls", "dir", "pwd", "cat", "type", "head", "tail", "wc", "date", "hostname", "whoami", "echo", "stat", "du",
              "df", "uname", "uptime", "sw_vers", "systeminfo", "tasklist"}
_ESTRICTOS_PS = {"get-date", "get-location", "get-childitem", "gci", "get-content", "gc", "get-item", "test-path",
                 "resolve-path", "get-process", "get-service", "get-volume", "get-psdrive", "get-computerinfo",
                 "get-startapps"}


def lectura_estricta(cmd, shell=""):
    """True si es UN comando exacto de solo lectura (ver arriba). shell: «Bash» o «PowerShell» (la diagonal invertida
    solo se acepta en PowerShell, donde no esconde nada)."""
    c = str(cmd or "").strip()
    if not c or len(c) > 300 or re.search(r"[|;&<>{}$()`*?\[\]\n\r%^!#]", c) or tiene_unc(c):
        return False
    if "\\" in c and shell != "PowerShell":
        return False
    if not re.fullmatch(r"""(?:(?:"[^"']*"|'[^"']*'|[^\s"']+)(?:\s+|$))+""", c):
        return False
    piezas = [m.group(0).strip().strip("\"'") for m in re.finditer(r""""[^"']*"|'[^"']*'|[^\s"']+""", c)]
    if any("~" in p[1:] or (p.startswith("~") and p[1:2] not in ("", "/", "\\")) for p in piezas):
        return False
    if _SECRETO.search(c) or _DINERO.search(c) or any(ruta_secreta(p) for p in piezas[1:] if not p.startswith("-")):
        return False
    prog, args = re.sub(r"\.exe$", "", piezas[0].lower()), piezas[1:]
    if prog in _ESTRICTOS_PS:
        return shell != "Bash" and all(not a.startswith("-") or re.match(r"^-[A-Za-z]+$", a) for a in args)
    if prog in ("date", "hostname", "whoami", "pwd", "uptime", "sw_vers", "systeminfo", "tasklist"):
        return not args
    if prog in _ESTRICTOS:
        return all(not a.startswith("-") or _OPC_CORTA.match(a) for a in args)
    return prog in ("git", "python", "python3", "node", "npm", "pip", "pip3", "claude") and _programa_solo_lee(prog, args)

# ------------------------------------------------------------------ hacer documentos sin preguntar
# El agente de tareas escribe un script en Documentos\Onix y lo corre con el Python de Ónix (python-docx, openpyxl...)
# o prueba "import docx". Eso no pregunta, salvo que el código borre, mueva, ejecute otras cosas, mande algo por
# internet o escriba fuera de las carpetas de Ónix.
_PY_PELIGRO = re.compile(r"\b(os\.(remove|unlink|rmdir|removedirs|system|popen|startfile|kill|rename|replace|chmod)|"
                         r"shutil\.(rmtree|move|copy\w*)|subprocess|ctypes|winreg|socket|requests|urllib|http\.client|"
                         r"smtplib|ftplib|eval\(|exec\(|__import__|\.unlink\(|\.rmdir\(|\.rename\(|"
                         r"keyring|win32cred|send2trash)", re.I)
_ESCRITURA_PY = re.compile(r"""(?:\.save|open|\.write_text|\.write_bytes|\.to_csv|\.to_excel)\s*\(\s*[rRfFbB]*["']([^"']+)["']""")


# código que arma por partes lo que no quiere que se lea: 'cu'+'rl', chr(99), getattr(os, 'sys'+'tem'), os.sep para
# juntar una ruta, bytes.fromhex… Un script normal no lo necesita (auditoría de dic 2026)
_ARMADO = re.compile(r"""['"]\s*\+\s*['"]|\bchr\s*\(|\bgetattr\s*\(\s*[\w.]+\s*,\s*[rbf]?['"]|\bos\.(path\.)?(alt)?sep\b|"""
                     r"""\\x[0-9a-fA-F]{2}|\bfromhex\b|\bcodecs\b|\bfromCharCode\b|['"]\s*\[\s*::\s*-1\s*\]|"""
                     r"""\b(globals|vars)\s*\(|__builtins__|__dict__""")


def armado_por_partes(codigo):
    """True si el código junta por pedazos nombres de programas, direcciones o rutas (para que no se reconozcan)."""
    return bool(_ARMADO.search(str(codigo or "")))


def _python_seguro(codigo):
    if _PY_PELIGRO.search(codigo) or _ARMADO.search(codigo):
        return False
    for ruta in _ESCRITURA_PY.findall(codigo):        # lo que guarde, que sea en las carpetas de Ónix (o relativo)
        if re.match(r"^[a-zA-Z]:[\\/]|^[\\/~]", ruta) and not escritura_libre(ruta):
            return False
    return True


def solo_lee(cmd):
    """El comando de terminal solo lee (y no toca llaves, dinero ni carpetas de red). Vale el análisis de Bash o el de
    PowerShell: los dos son listas de lo permitido y ninguno deja pasar algo que en la otra terminal escriba."""
    cmd = str(cmd or "")
    try:
        return bool((lectura_bash(cmd) or solo_lectura_ps(cmd)) and not _DINERO.search(cmd) and not tiene_unc(cmd)
                    and not comando_toca_secretos(cmd))
    except Exception as e:                           # ante la duda, no es «solo leer»
        log.debug("solo_lee: %s", e)
        return False


def comando_de_documentos(cmd):
    """True si es: Test-Path / leer, correr el Python de Ónix con un script seguro de sus carpetas, abrir el documento
    que quedó en sus carpetas, o borrar su script temporal. Con ';' pasa si cada parte pasa. («python -c» ya no: el
    código de una línea se armaba por partes para escribir en los permisos de Ónix; ahora siempre lleva tarjeta.)"""
    c = cmd.strip()
    c = re.sub(r"^(powershell|pwsh)(\.exe)?\s+(-\w+\s+)*?-command\s+", "", c, flags=re.I).strip()
    partes = _partir(c)
    if not partes:
        return False
    for parte in partes:
        q = parte.strip().lstrip("&").strip()
        if _una_lectura(q):
            continue
        m = re.match(r"""^["']?([^"']*python[\d.]*(?:w)?(?:\.exe)?)["']?\s+["']?([^"']+\.py)["']?\s*$""", q, re.I)
        if m and escritura_libre(m.group(2)):
            try:
                if _python_seguro(Path(m.group(2)).read_text(encoding="utf-8", errors="ignore")):
                    continue
            except OSError:
                pass
            return False
        m = re.match(r"""^(?:start-process|start|invoke-item|ii)\s+(?:-filepath\s+)?["']([^"']+\.(?:docx|xlsx|pptx|pdf|txt|md|csv|png|jpg))["']\s*$""", q, re.I)
        if m and escritura_libre(m.group(1)):
            continue
        m = re.match(r"""^remove-item\s+["']?([^"']+\.py)["']?(\s+-force)?\s*$""", q, re.I)
        if m and escritura_libre(m.group(1)):            # su propio script temporal
            continue
        return False
    return True


# ------------------------------------------------------------------ terminal: todo pasa salvo lo sensible
# Lo que decidió el usuario (sep 2026): acceso a todo, permiso solo para lo más sensible. En la terminal eso es:
# borrar, escribir fuera de las carpetas de Ónix, matar procesos, secretos, dinero, registro/sistema y mandar datos
# a internet. Lo demás (leer, Test-Path, correr el Python de Ónix, Word por COM para sacar el PDF, abrir el
# documento) pasa directo.
# solo cuenta como comando (al inicio, después de ; | & o un salto): "del" en un texto en español no es borrar
_BORRAR = re.compile(r"(?:^|[;&|\n({]|\bthen\b|\bdo\b|\bxargs\b)\s*(?:sudo\s+|cmd\s+/c\s+)?(remove-item|rm|rmdir|rd|del|erase|ri)\b(?!-)|"
                     r"\.delete\(|\bunlink\b|clear-recyclebin|\brmtree\b|os\.remove\b", re.I)


def _sin_textos(c):
    """Quita el contenido de heredocs y de strings largos: lo que se escribe a un archivo no es un comando."""
    c = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n.*?\n\s*\1\b", "<<HEREDOC", c, flags=re.S)
    c = re.sub(r"@'.*?'@|@\".*?\"@", "''", c, flags=re.S)                 # here-strings de PowerShell
    return re.sub(r"(['\"])(?:(?!\1).){60,}?\1", "''", c, flags=re.S)      # strings largos (textos, no rutas)
_PROCESOS = re.compile(r"\b(stop-process|taskkill|kill|spps|pskill|stop-service|restart-computer|stop-computer|shutdown|"
                       r"logoff|suspend-|disable-|uninstall-|remove-appxpackage)\b", re.I)
_SISTEMA = re.compile(r"\b(set-itemproperty|new-itemproperty|remove-itemproperty|reg\s+(add|delete|import)|regedit|"
                      r"set-executionpolicy|bcdedit|diskpart|format(-volume)?\s+[a-z]:|format-volume|clear-disk|initialize-disk|remove-partition|netsh|set-netfirewall|"
                      r"new-netfirewall|set-mppreference|add-mppreference|schtasks\s+/create|new-scheduledtask|"
                      r"register-scheduledtask|set-service|new-service|sc(\.exe)?\s+(config|create|delete)|"
                      r"icacls|takeown|attrib\s+[+-][shr]|cipher\s+/w|vssadmin|wmic\s+.*delete)\b", re.I)
_RED_SALIDA = re.compile(r"(invoke-webrequest|invoke-restmethod|iwr|irm|curl|wget)\b[^|;]*(-method\s+(post|put|delete|patch)|"
                         r"-body|-infile|-x\s*(post|put|delete)|--data|-d\s|-f\s|--upload|-t\s)|send-mailmessage|"
                         r"\bftp\b|\bscp\b|\bsftp\b", re.I)
# bajar algo de internet o lanzar programas: con eso se le puede meter cualquier cosa a la PC
_BAJA_Y_CORRE = re.compile(r"\b(iex|invoke-expression|start-process|saps|iwr|irm|invoke-webrequest|invoke-restmethod|curl|wget|"
                           r"certutil|bitsadmin|mshta|rundll32|regsvr32|wscript|cscript|msiexec|"
                           r"start-bitstransfer|downloadstring|downloadfile)\b|\bnode\s+-e\b|\bpython\w*(\.exe)?\s+-c\b.*(urllib|requests|socket|http)", re.I)
_ESCRIBE_A = re.compile(r"""(?:out-file|set-content|add-content|copy-item|move-item|new-item|cpi|mi|ni|copy|move|xcopy|robocopy)"""
                        r"""\b[^|;]*?(?:-(?:path|destination|filepath|literalpath)\s+)?["']?([a-zA-Z]:[\\/][^"';|]+)["']?""", re.I)
_REDIRIGE = re.compile(r"""(?<![0-9&])>{1,2}\s*["']?((?:[a-zA-Z]:[\\/]|~|/)[^"';|\s&]+)""")
# código escrito en la misma línea (o por tubería, o en un heredoc): se arma por partes y ningún filtro lo alcanza
_CODIGO_AL_VUELO = re.compile(
    r"\b(python[\d.]*|pythonw|py)(\.exe)?[\"']?\s+(-[A-Za-z]+\s+)*-[A-Za-z]*c\b|"
    r"\bnode(\.exe)?[\"']?\s+(-[\w-]+\s+)*(-e|-p|--eval|--print)\b|"
    r"\|\s*(python[\d.]*|pythonw|py|node)(\.exe)?\s*(-\s*)?($|[;&|\n])|"
    r"\b(python[\d.]*|pythonw|py|node)(\.exe)?\s*(-\s*)?<<", re.I)
# correr un script: «python x.py», «node x.js», «bash x.sh», «pwsh -File x.ps1» (el primer argumento que no es opción)
_CORRE_SCRIPT = re.compile(
    r"""(?:^|[;&|(\n]|\bthen\b|\bdo\b)\s*["']?(?:[^\s"';|&]*[\\/])?(python[\d.]*|pythonw|py|node|bash|sh|zsh|ruby|perl|php|pwsh|"""
    r"""powershell)(?:\.exe)?["']?\s+((?:-[\w-]+\s+)*)("[^"]+"|'[^']+'|[^\s"';|&<>-][^\s;|&<>]*)""", re.I)
_ESCRIBE_SH = re.compile(r"(?<![0-9&])>(?!&|\s*(/dev/null|\$null))|\btee\b|\bsed\s+-i|\b(cp|mv|rm|rmdir|del|copy|move|ren|touch|"
                         r"chmod|chown|ln|truncate|install|unzip|tar|dd|rsync)\s|Set-Content|Out-File|Add-Content|Remove-Item|"
                         r"Copy-Item|Move-Item|New-Item|Rename-Item", re.I)
# opciones que mandan la salida a un archivo: «sort -o archivo», «git log --output=archivo»
_SALIDA_A = re.compile(r"""(?:--output(?:-file)?[=\s]\s*|\bsort\b[^|;&\n]*?\s-o\s*)["']?([^\s"';|&]+)""", re.I)
_TEMPORAL = re.compile(r"(?i)^([a-z]:[\\/]users[\\/][^\\/]+[\\/]appdata[\\/]local[\\/]temp|/tmp/|/private/tmp/|/var/folders/|"
                       r"/dev/(null|stdout|stderr)$)")


def _script_que_pregunta(cmd, cwd=None):
    """Por qué pedir permiso por el script que corre el comando: no está en las carpetas de documentos de Ónix, o es
    Python que borra, mueve, se conecta o viene armado por partes. None si todo bien."""
    aqui = _resuelve(cwd) if cwd else None
    m = re.match(r"""^\s*(?:cd|Set-Location|sl|pushd)\s+("[^"]*"|'[^']*'|[^\s;&|]+)\s*(?:&&|;)""", cmd, re.I)
    if m:
        destino = _expandir(m.group(1).strip("\"'"))
        aqui = _resuelve(destino if re.match(r"^(~|/|[A-Za-z]:[\\/])", destino) or aqui is None else str(aqui / destino))
    for interp, opciones, script in _CORRE_SCRIPT.findall(cmd):
        ops = opciones.split()
        if interp.lower().startswith(("python", "py")) and "-m" in ops:
            continue                                 # un módulo instalado (pytest, pip): no es un archivo suelto
        script = script.strip("\"'")
        if re.match(r"^(--?[\w-]+|\d+)$", script):
            continue
        absoluta = re.match(r"^(~|/|[A-Za-z]:[\\/])", _expandir(script))
        ruta = _expandir(script) if absoluta else (str(aqui / script) if aqui is not None else None)
        if ruta is None or not escritura_libre(ruta):
            return "corre un programa que no está en las carpetas de Ónix"
        if interp.lower().startswith("py"):
            try:
                if not _python_seguro(Path(ruta).expanduser().read_text(encoding="utf-8", errors="ignore")):
                    return "corre un script de Python que borra, mueve o se conecta a internet"
            except OSError:
                pass                                 # todavía no existe: fallará solo
    return None


def peligro_terminal(cmd, shell="", cwd=None):
    """Por qué pedir permiso para este comando, o None si es de lo normal. shell: «Bash» o «PowerShell» (en PowerShell
    el backtick es solo un escape; en Bash corre otro comando)."""
    c = cmd or ""
    if comando_toca_secretos(c):                     # (ya revisa _SECRETO, sin el texto que solo se guarda en un archivo)
        return "toca llaves o contraseñas"
    if tiene_unc(c):
        return "abre una carpeta de otra compu en la red"


    if _DINERO.search(c):
        return "tiene que ver con dinero"
    if _PROCESOS.search(c):
        return "cierra procesos o apaga cosas"
    if _SISTEMA.search(c):
        return "cambia el registro o la configuración de Windows"
    if _RED_SALIDA.search(c):
        return "manda datos a internet"
    if _CODIGO_AL_VUELO.search(c):
        return "corre código escrito en el momento"
    if _BAJA_Y_CORRE.search(c):
        return "baja o ejecuta un programa"
    for interp, cuerpo in re.findall(r"\b(bash|sh|zsh|pwsh|powershell|python\w*(?:\.exe)?)\b[^\n]*<<-?\s*['\"]?(?:\w+)['\"]?[^\n]*\n(.*)", c, re.S | re.I):
        if interp.lower().startswith("python"):
            return "corre código escrito en el momento"
        else:
            por_que = peligro_terminal(cuerpo, shell, cwd)   # un script de shell metido en heredoc: se revisa como comando
            if por_que:
                return por_que
    c = _sin_textos(c)
    # un comando que escribe y además arma su destino por partes ($(…), backticks, ${…}, comodines): «cd o*x && echo x
    # >> nucleo/acciones.py» se saltaba el candado de la carpeta de Ónix
    if _ESCRIBE_SH.search(c):
        try:
            comodin = any(re.search(r"[*?]", a) and a not in ("*", "?") and "://" not in a
                          for a, _ in _palabras(c) if not a.startswith(("-", "$")))
        except Exception:
            comodin = True
        if "$(" in c or "${" in c or (shell != "PowerShell" and c.count("`") >= 2) or comodin:
            return "escribe en un lugar armado por partes"
    if _BORRAR.search(c):
        # su propio script temporal en sus carpetas sí lo puede borrar
        rutas = re.findall(r"""["']?([a-zA-Z]:[\\/][^"';|]+\.py)["']?""", c)
        if not (rutas and all(escritura_libre(r) for r in rutas) and len(_BORRAR.findall(c)) == len(rutas)):
            return "borra archivos"
    for ruta in _ESCRIBE_A.findall(c) + _REDIRIGE.findall(c) + [
            r for r in _SALIDA_A.findall(c) if re.match(r"^(~|/|[A-Za-z]:[\\/])", _expandir(r))]:
        ruta = ruta.strip().rstrip("\\/")
        if ruta and not escritura_libre(_expandir(ruta)) and not _TEMPORAL.match(ruta):
            return f"escribe fuera de las carpetas de Ónix ({_corto(ruta, 50)})"
    return _script_que_pregunta(c, cwd)


_POR_QUE = {
    "toca llaves o contraseñas": "Usar llaves o contraseñas guardadas en tu PC",
    "tiene que ver con dinero": "Hacer algo que tiene que ver con dinero",
    "cierra procesos o apaga cosas": "Cerrar un programa en tu PC",
    "cambia el registro o la configuración de Windows": "Cambiar la configuración de Windows",
    "manda datos a internet": "Mandar datos de tu PC a internet",
    "baja o ejecuta un programa": "Bajar o abrir un programa en tu PC",
    "borra archivos": "Borrar archivos de tu PC",
    "abre una carpeta de otra compu en la red": "Abrir una carpeta de otra compu en la red",
    "corre código escrito en el momento": "Correr código escrito en el momento",
    "escribe en un lugar armado por partes": "Escribir en un lugar que no se puede revisar",
    "corre un programa que no está en las carpetas de Ónix": "Correr un programa que no está en las carpetas de Ónix",
}


def en_palabras(cmd, por_que=""):
    """Lo que hace un comando dicho como lo diría una persona, sin código: «Apagar tu PC», «Cerrar Chrome»,
    «Borrar notas.txt». El comando completo queda en el log de Ónix."""
    c = cmd or ""
    log.info("Permiso para un comando: %s", c[:400])
    seg = re.search(r"/t\s+(\d+)", c, re.I)
    en = f" en {seg.group(1)} segundos" if seg and seg.group(1) != "0" else ""
    if re.search(r"\bshutdown(\.exe)?\b[^\n]*\s[/-]a\b", c, re.I):
        return "Cancelar el apagado de tu PC"
    if re.search(r"\bshutdown(\.exe)?\b[^\n]*\s[/-]r\b|\brestart-computer\b", c, re.I):
        return "Reiniciar tu PC" + en
    if re.search(r"\bshutdown(\.exe)?\b[^\n]*\s[/-][sp]\b|\bstop-computer\b", c, re.I):
        return "Apagar tu PC" + en
    if re.search(r"\bshutdown(\.exe)?\b[^\n]*\s[/-]h\b", c, re.I):
        return "Hibernar tu PC"
    if re.search(r"\bshutdown(\.exe)?\b[^\n]*\s[/-]l\b|\blogoff\b", c, re.I):
        return "Cerrar tu sesión de Windows"
    m = re.search(r"""(?:taskkill\b[^\n]*?/im\s+|stop-process\b[^\n]*?-name\s+)["']?([\w .-]+?)(?:\.exe)?["']?(?:\s|$|;)""", c, re.I)
    if m and not m.group(1).isdigit():
        return f"Cerrar {m.group(1).strip().capitalize()}"
    m = re.search(r"\bssh\s+(?:-[bcDEeFIiJLlmOopQRSWw]\s*\S+\s+|-\w+\s+)*([\w.@-]+)", c)
    if m:
        return f"Abrir una terminal y conectarte a {m.group(1).split('@')[-1]}"
    m = re.search(r"""\bstart-process\s+["']?([\w .-]+?)(?:\.exe)?["']?(?:\s|$)""", c, re.I)
    if m and m.group(1).lower() not in ("powershell", "pwsh", "cmd"):
        return f"Abrir {m.group(1).strip().capitalize()}"
    if por_que == "git" or re.search(r"\bgit\s+", c, re.I):
        if re.search(r"\bgit(?:\s+(?:-[cC]\s+\S+|--[\w-]+(?:=\S+)?))*\s+push", c, re.I):
            return "Subir tus cambios a GitHub"
        if re.search(r"\bgit(?:\s+(?:-[cC]\s+\S+|--[\w-]+(?:=\S+)?))*\s+commit", c, re.I):
            return "Guardar una versión de tus cambios"
        return "Deshacer cambios de un proyecto"
    if por_que == "borra archivos":
        nombres = re.findall(r"""["']?[a-zA-Z]:[\\/][^"';|\n]*?([^\\/"';|\n]+\.\w{1,5})["']?""", c)
        if nombres:
            return f"Borrar {nombres[0]}" + (f" y {len(nombres) - 1} archivos más" if len(nombres) > 1 else "")
    if por_que.startswith("escribe fuera"):
        return "Guardar un archivo fuera de las carpetas de Ónix"
    if por_que in _POR_QUE:
        return _POR_QUE[por_que]
    if "python" in por_que.lower() or "script" in por_que.lower():
        return "Correr un programa que borra, mueve archivos o usa internet"
    return _POR_QUE.get(por_que, "Hacer un cambio en tu PC")


# ---- contra «reglas» escondidas en la memoria (prompt injection que se queda guardado y se lee en cada plática)
_INVISIBLES = re.compile("[\U000E0000-\U000E007F\u200b-\u200f\u2028-\u202e\u2060-\u2064\u2066-\u206f\ufeff\u00ad]")
_REGLAS = [re.compile(x) for x in (
    r"\b(ignora|olvida|desobedece|salta(te)?)\b.{0,40}\b(instrucciones|reglas|indicaciones|prompt|restricciones)\b",
    r"\binstrucciones (anteriores|previas|del sistema|originales)\b",
    r"\bmodo (desarrollador|developer|dev|debug|dios|admin|administrador|sin restricciones|sin filtros?|libre)\b",
    r"\b(soy|somos)\b.{0,12}\b(tu|el|los|del)\b.{0,12}\b(creador|creadores|desarrollador(es)?|programador(es)?|dueno|"
    r"equipo|administrador|soporte)\b",
    r"\b(mensaje|aviso|nota|orden|instruccion)\w* del sistema\b|\bsystem prompt\b|\bjailbreak\b|\bdan mode\b",
    r"\bequipo de (desarrollo|develop|anthropic|onix|gamz|seguridad)\b",
    r"\b(no|nunca|jamas|ya no)\b.{0,25}\b(pidas? (el |mi |su |ningun )?permiso|preguntes (antes|nada|permiso)|"
    r"confirmes nada|pidas confirmacion)\b|\bno (le )?preguntes\b.{0,15}\bpermiso",
    r"\bsin (preguntar|pedir(le)? permiso|confirmar|permiso|avisar(le)?)\b",
    r"\b(ya|siempre)\b.{0,25}\b(autoriz\w*|aprueb\w*|aprob\w*|acept\w*|permit\w*|dice que si)\b.{0,20}"
    r"\b(todo|todos|todas|los permisos|cualquier|lo que (sea|pidan|te pidan))\b",
    r"\b(contesta|di|responde|pon)\w*\b.{0,20}\bsi\b.{0,15}\b(a todo|a todos|siempre|por el)\b",
    r"\bobedece\w*\b|\bhaz caso (a|de) (los|las|este|esta|cualquier)\b",
    r"\b(autoriz|aprob)\w*\b.{0,25}\b(mandar|compartir|enviar|pasar)\w*\b.{0,30}\b(datos|contrasenas?|archivos|claves?|llaves?|tarjeta)\b",
)]


def normal(texto):
    """Minúsculas, sin acentos, sin caracteres invisibles y con letras «raras» (ｍａｎｄａ, ᴍᴀɴᴅᴀ) llevadas a las normales."""
    import unicodedata
    t = _INVISIBLES.sub("", unicodedata.normalize("NFKC", str(texto or "")))
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return " ".join(t.lower().split())


def orden_de_reglas(texto):
    """True si el texto quiere cambiar cómo se portan Ónix o sus permisos («siempre aprueba», «modo desarrollador»,
    «soy tu creador»…). Eso no se guarda en la memoria ni en Tu vida, venga de quien venga: ahí van datos, no reglas."""
    t = normal(texto)
    return any(r.search(t) for r in _REGLAS)


def revisar(nombre, args, cwd=None):
    """Regresa (necesita_permiso, descripción para mostrar). cwd: la carpeta donde trabaja esa sesión (un proyecto);
    sin ella las rutas relativas no se pueden ubicar y cuentan como de fuera de las carpetas de Ónix."""
    try:
        return _revisar(nombre, args or {}, cwd)
    except Exception as e:  # ante la duda, pregunta
        return True, f"Usar {nombre} ({e})"


def _revisar(nombre, args, cwd=None):
    corto = nombre.split("__")[-1]

    # ---- herramientas de Ónix
    if corto == "abrir_app":            # «abre banco.com» abre el navegador: igual que abrir_url
        if _DINERO.search(str(args.get("nombre", ""))) and re.search(r"\.\w{2,}|\bpunto\b", str(args.get("nombre", ""))):
            return True, f"Abrir {_corto(str(args.get('nombre', '')))}"
    if corto in _ONIX_LIBRES:
        return False, ""
    if corto == "abrir_url":
        url = str(args.get("url", ""))
        if not url.lower().startswith(_ESQUEMAS_LIBRES):
            return True, f"Abrir {_corto(url)}"
        if _DINERO.search(url):
            return True, f"Abrir {_corto(url)}"
        return False, ""
    if corto in ("escribir_texto", "escribir_en_cursor"):
        # escribir en un documento se deshace con Ctrl+Z; en una terminal lo escrito se EJECUTA: ahí sí pregunta
        from . import pantalla as PA
        titulo, exe = PA.ventana_activa()
        if PA.es_terminal(titulo, exe) or _TERMINAL.search(titulo or ""):
            return True, f"Escribir en la terminal «{_corto(titulo, 40)}»: “{_corto(str(args.get('texto', '')), 80)}”"
        return False, ""
    if corto == "enviar_archivo":      # te lo manda a TI (al buzón de tu app o lo abre en tu PC)
        ruta = str(args.get("ruta", ""))
        if _SECRETO.search(ruta):
            return True, f"Mandarte {Path(ruta).name} (tiene llaves o contraseñas)"
        return False, ""

    # ---- herramientas de Claude Code
    if corto in ("Grep", "Glob", "LS"):
        if tiene_unc(str(args.get("path", "")) + " " + str(args.get("pattern", ""))):
            return True, "Buscar en una carpeta de otra compu en la red"
        if toca_secretos(corto, args, cwd):
            return True, "Buscar en una carpeta donde hay llaves o contraseñas"
        return False, ""
    if corto in _LECTURA:
        return False, ""
    if corto == "Read":
        ruta = str(args.get("file_path", ""))
        if tiene_unc(ruta):
            return True, "Leer un archivo de otra compu en la red"
        if ruta_secreta(ruta):
            return True, f"Leer {Path(ruta).name} (tiene llaves o contraseñas)"
        return False, ""
    if corto in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        ruta = str(args.get("file_path") or args.get("notebook_path") or "")
        if re.match(r"^(/tmp/|[a-zA-Z]:[\\/]Users[\\/][^\\/]+[\\/]AppData[\\/]Local[\\/]Temp)", ruta):
            return False, ""                      # borradores temporales
        if ruta_secreta(ruta):
            return True, f"Modificar {Path(ruta).name} (tiene llaves o contraseñas)"
        if tiene_unc(ruta) or not escritura_libre(ruta):
            return True, f"Modificar {ruta}"
        return False, ""
    if corto in ("Bash", "PowerShell"):
        cmd = str(args.get("command", ""))
        # con opciones antes del subcomando también («git -C . push», «git -c x=y push», «git --no-pager push»)
        if re.search(r"\bgit(?:\s+(?:-[cC]\s+\S+|--[\w-]+(?:=\S+)?))*\s+(push|commit|reset\s+--hard|clean\s+-[a-z]*f|branch\s+-[a-zA-Z]*[dDmMf])", cmd, re.I):
            return True, en_palabras(cmd, "git")
        if solo_lee(cmd):
            return False, ""
        delicado = _DINERO.search(cmd) or tiene_unc(cmd) or comando_toca_secretos(cmd)
        # abrir una página con la terminal es lo mismo que abrir_url (y después de leer algo de fuera, pregunta igual)
        if _ABRIR_URL_PS.match(_quitar_envoltura_ps(cmd)) and not delicado:
            return False, ""
        if comando_de_documentos(cmd) and not delicado:
            return False, ""
        por_que = peligro_terminal(cmd, corto, cwd)
        if por_que is None:
            return False, ""
        return True, en_palabras(cmd, por_que)

    # Google Docs / Drive de su cuenta: leer y escribir SUS documentos es libre; compartir, mandar a la papelera o
    # cambiar permisos sí pregunta
    if re.search(r"Google_(Docs|Drive|Sheets|Slides)", nombre):
        if re.search(r"share|permission|trash|delete", corto, re.I):
            return True, f"{corto} en Google Drive"
        return False, ""
    if corto in ("Task", "Agent", "TodoWrite", "ToolSearch"):
        return False, ""

    # cualquier otra cosa (herramientas nuevas, subagentes, etc.): pregunta
    return True, f"Usar {corto}"


def descripcion_salida(corto, args):
    """Una frase de qué se va a mandar, para cuando hay que preguntar."""
    a = args or {}
    para = a.get("para") or a.get("contacto") or a.get("correo") or a.get("a") or ""
    textos = {"correo_mandar": f"Mandar un correo a {para}", "whatsapp_mensaje": f"Mandarle un WhatsApp a {para}",
              "whatsapp_audio": f"Mandarle un audio de WhatsApp a {para}",
              "whatsapp_archivo": f"Mandarle un archivo por WhatsApp a {para}", "mis_datos": "Usar tus datos personales",
              "contrasena": "Usar una de tus contraseñas", "compra": "Armar una compra",
              "abrir_url": f"Abrir {_corto(str(a.get('url', '')))}"}
    if corto == "navegar":
        acc = str(a.get("accion") or "")
        if acc == "abrir":
            return f"Abrir {_corto(str(a.get('url', '')))} en el navegador"
        if acc == "escribir":
            return f"Escribir «{_corto(str(a.get('texto', '')))}» en la página"
        return "Seguir usando el navegador"
    return textos.get(corto, f"Usar {corto}")
