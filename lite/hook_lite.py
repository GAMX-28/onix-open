"""Relay de Claude Code -> Ónix Lite.

Claude Code lo corre en cada hook (Stop, Notification, UserPromptSubmit, PostToolUse, SessionEnd). Lee el JSON del
hook por stdin y se lo pasa a Ónix Lite por localhost. Si Lite no está abierto, sale en silencio: nunca frena a
Claude Code. Solo usa lo que trae Python, para que arranque rápido.
"""
import json
import os
import sys
import urllib.request

if os.environ.get("ONIX_INTERNO"):          # las tareas que lanza el propio Ónix no cuentan como sesiones tuyas
    sys.exit(0)

evento = sys.argv[1] if len(sys.argv) > 1 else "?"
try:
    crudo = sys.stdin.buffer.read()         # Claude Code manda UTF-8; sys.stdin en Windows lee cp1252
    datos = json.loads(crudo.decode("utf-8", errors="replace"))
except Exception:
    datos = {}

puerto = 8775
try:
    carpeta = os.environ.get("ONIX_LITE_DATOS") or os.path.join(os.path.expanduser("~"), ".onix-lite")
    with open(os.path.join(carpeta, "config.json"), encoding="utf-8") as f:
        puerto = int(json.load(f).get("puerto", 8775))
except Exception:
    pass

try:
    cuerpo = json.dumps({"evento": evento, "datos": datos}).encode("utf-8")
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/hook", cuerpo, {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=0.4)
except Exception:
    pass

sys.exit(0)
