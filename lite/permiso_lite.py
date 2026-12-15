"""Permisos de Claude Code -> la isla de Ónix Lite.

Claude Code lo corre cuando una sesión pide permiso (hook PermissionRequest) y al mismo tiempo pregunta en la
terminal: gana la primera respuesta. Si contestas en la isla, aquí se le dice a Claude Code; si contestas en la
terminal, Claude Code corta este hook y la tarjeta se quita sola. Si Ónix Lite no está abierto, no hace nada.
"""
import json
import os
import sys
import urllib.request

if os.environ.get("ONIX_INTERNO"):
    sys.exit(0)
try:
    crudo = sys.stdin.buffer.read()         # Claude Code manda UTF-8; sys.stdin en Windows lee cp1252
    datos = json.loads(crudo.decode("utf-8", errors="replace"))
except Exception:
    sys.exit(0)

puerto = 8775
try:
    carpeta = os.environ.get("ONIX_LITE_DATOS") or os.path.join(os.path.expanduser("~"), ".onix-lite")
    with open(os.path.join(carpeta, "config.json"), encoding="utf-8") as f:
        puerto = int(json.load(f).get("puerto", 8775))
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
    if respuesta.get("entrada") and decision == "allow":     # un plan aprobado regresa el mismo plan
        salida["updatedInput"] = respuesta["entrada"]
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": salida}}))
sys.exit(0)
