"""Relay de Claude Code -> Ónix.

Claude Code lo ejecuta en cada hook (Stop, Notification, UserPromptSubmit).
Lee el JSON del hook por stdin y se lo pasa a Ónix por localhost.
Si Ónix no está corriendo, sale en silencio: nunca bloquea a Claude Code.
"""
import json
import os
import sys
import urllib.request

# Las tareas que lanza el propio Ónix no deben avisarle a sí misma
if os.environ.get("ONIX_INTERNO"):
    sys.exit(0)

evento = sys.argv[1] if len(sys.argv) > 1 else "?"
try:
    crudo = sys.stdin.buffer.read()            # Claude Code manda UTF-8; sys.stdin en Windows lee cp1252
    try:
        datos = json.loads(crudo.decode("utf-8"))
    except UnicodeDecodeError:
        datos = json.loads(crudo.decode("utf-8", errors="replace"))
except Exception:
    datos = {}

puerto = 8765
try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8") as f:
        puerto = int(json.load(f).get("puerto", 8765))
except Exception:
    pass

try:
    cuerpo = json.dumps({"evento": evento, "datos": datos}).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{puerto}/hook", cuerpo, {"Content-Type": "application/json"}
    )
    urllib.request.urlopen(req, timeout=0.4)
except Exception:
    pass

sys.exit(0)
