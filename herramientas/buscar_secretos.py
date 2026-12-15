"""Busca llaves y contraseñas en el código (como gitleaks, sin bajar nada): en lo que vas a subir (pre-commit) o en
TODA la historia de git. Nunca imprime el valor: solo archivo, commit, línea y qué tipo de llave parece.

    python3 herramientas/buscar_secretos.py --staged     # lo que va en el commit (el hook de pre-commit)
    python3 herramientas/buscar_secretos.py --historia   # todos los commits de todas las ramas
    python3 herramientas/buscar_secretos.py archivo...   # unos archivos

Un falso positivo se marca con «secreto-ok» en la misma línea (p. ej. un valor de prueba).
"""
import re
import subprocess
import sys

REGLAS = [
    ("Llave de Anthropic", r"sk-ant-(?:api|admin)\d{2}-[A-Za-z0-9_\-]{20,}"),
    ("Llave de OpenAI", r"sk-(?:proj-)?[A-Za-z0-9]{32,}"),
    ("Llave de AWS", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("Llave de Google", r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    ("Secreto de cliente OAuth de Google", r"\bGOCSPX-[A-Za-z0-9_\-]{20,}"),
    ("Token de GitHub", r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{60,}"),
    ("Token de Slack", r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    ("Token de Telegram", r"\b\d{8,10}:AA[A-Za-z0-9_\-]{33}\b"),
    ("Llave de Stripe", r"\b(?:sk|rk)_live_[A-Za-z0-9]{20,}"),
    ("Llave de Groq", r"\bgsk_[A-Za-z0-9]{40,}"),
    ("Llave de ElevenLabs/Pushover u otra de 30", r"(?i)(?:pushover|eleven|bland|deepgram)[\w\s\"':=]{0,20}[\"'][A-Za-z0-9]{30}[\"']"),
    ("Llave privada", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----"),
    ("Contraseña o token en asignación", r"(?i)\b(?:password|passwd|contrase[nñ]a|secret|token|api_?key|clave_panel|portal_secreto)"
                                         r"\b\s*[\"']?\s*[:=]\s*[\"'][^\"'\s$<>{}]{12,}[\"']"),
    ("URL con usuario y contraseña", r"\b[a-z][a-z0-9+.\-]*://[^/\s:@\"']{2,}:[^/\s:@\"']{6,}@[^\s\"']+"),
    ("Webhook de Discord", r"https://discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_\-]{20,}"),
]
REGLAS = [(n, re.compile(r)) for n, r in REGLAS]
# valores de ejemplo que no son llaves de verdad
FALSOS = re.compile(r"secreto-ok|…|\{[a-z_]+\}|x{8,}|X{8,}|\.\.\.|<[^>]+>|ejemplo|example|EXAMPLE|fake|falso|prueba|test|dummy|"
                    r"tu[_-]?(?:token|clave|llave)|TU_|changeme|placeholder|0{12,}|1234567890ab", re.I)
SALTAR = re.compile(r"(^|/)(node_modules|dist|\.venv|__pycache__)/|package-lock\.json$|\.(png|jpe?g|gif|ico|pdf|zip|woff2?|mp[34]|wav|bin|exe)$|"
                    r"(^|/)nube/app\.html$")


def revisar_texto(texto, donde):
    hallazgos = []
    for n, linea in enumerate(texto.splitlines(), 1):
        if len(linea) > 4000 or FALSOS.search(linea):
            continue
        for nombre, rx in REGLAS:
            if rx.search(linea):
                hallazgos.append((donde, n, nombre))
                break
    return hallazgos


def _git(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True, errors="replace").stdout


def staged():
    out = []
    for ruta in _git("diff", "--cached", "--name-only", "--diff-filter=ACM").splitlines():
        if SALTAR.search(ruta):
            continue
        out += revisar_texto(_git("show", f":{ruta}"), ruta)
    return out


def historia():
    """Cada línea AGREGADA en cualquier commit de cualquier rama (git log -p --all)."""
    out, commit, archivo, n = [], "", "", 0
    p = subprocess.Popen(["git", "log", "--all", "-p", "--no-color", "-U0", "--format=@@COMMIT %H"],
                         stdout=subprocess.PIPE, text=True, errors="replace")
    for linea in p.stdout:
        if linea.startswith("@@COMMIT "):
            commit = linea.split()[1][:10]
        elif linea.startswith("+++ "):
            archivo = linea[6:].strip() if linea.startswith("+++ b/") else ""
        elif linea.startswith("@@"):
            m = re.search(r"\+(\d+)", linea)
            n = int(m.group(1)) - 1 if m else 0
        elif linea.startswith("+") and archivo and not SALTAR.search(archivo):
            n += 1
            for d, _, nombre in revisar_texto(linea[1:], archivo):
                out.append((f"{d} @ {commit}", n, nombre))
    p.wait()
    return out


def main(args):
    if "--staged" in args:
        h = staged()
    elif "--historia" in args:
        h = historia()
    else:
        h = []
        for ruta in args:
            try:
                h += revisar_texto(open(ruta, encoding="utf-8", errors="replace").read(), ruta)
            except OSError:
                pass
    revisados = set()                    # falsos positivos ya revisados a mano (archivo @ commit), sin valores
    try:
        revisados = {l.split("#")[0].strip() for l in open(__file__.rsplit("/", 1)[0] + "/secretos_revisados.txt", encoding="utf-8")}
    except OSError:
        pass
    h = [x for x in h if x[0] not in revisados]
    vistos = set()
    for donde, n, nombre in h:
        if (donde, nombre) not in vistos:
            vistos.add((donde, nombre))
            print(f"{donde}:{n}: parece {nombre} (el valor no se muestra)")
    if h:
        print(f"\n{len(vistos)} posible(s) secreto(s). Si es de prueba, pon «secreto-ok» en esa línea; si es real, "
              "quítalo y cámbialo (rótalo) donde se usa.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
