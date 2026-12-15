"""Permisos de Claude Code -> tu celular.

Claude Code lo corre cuando una sesión te pide permiso (hook PermissionRequest). Si estás en la PC, no hace
nada y Claude Code te pregunta como siempre. Si no estás, Ónix te manda la petición a la app con Permitir y
Negar, y aquí se espera tu respuesta. Si regresas a la PC mientras tanto, o Ónix no está abierto, Claude Code
te pregunta normal en la terminal.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

if os.environ.get("ONIX_INTERNO"):
    sys.exit(0)
try:
    crudo = sys.stdin.buffer.read()            # Claude Code manda UTF-8; sys.stdin en Windows lee cp1252
    try:
        datos = json.loads(crudo.decode("utf-8"))
    except UnicodeDecodeError:
        datos = json.loads(crudo.decode("utf-8", errors="replace"))
except Exception:
    sys.exit(0)

puerto = 8765
try:
    with open(Path(__file__).resolve().parent / "config.json", encoding="utf-8") as f:
        puerto = int(json.load(f).get("puerto", 8765))
except Exception:
    pass

try:
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/permiso", json.dumps(datos).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1795) as r:
        respuesta = json.loads(r.read().decode("utf-8") or "{}")
except Exception:
    sys.exit(0)

decision = respuesta.get("decision")
if decision in ("allow", "deny"):
    salida = {"behavior": decision}
    if respuesta.get("mensaje") and decision == "deny":
        salida["message"] = respuesta["mensaje"]
    if respuesta.get("entrada") and decision == "allow":     # respuesta de AskUserQuestion escogida en el cel
        salida["updatedInput"] = respuesta["entrada"]
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": salida}}))
sys.exit(0)
