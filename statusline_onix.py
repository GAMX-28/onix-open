"""Barra de estado de Claude Code -> Ónix.

Claude Code le pasa a la barra de estado (statusLine) tu uso del plan (sesión de 5 h y semana) cada vez que
contesta. Este script se lo pasa a Ónix por localhost para que la isla esté siempre al día, sin la consulta de
uso que Anthropic limita.

Si ya tenías una barra de estado, la sigue mostrando igual (la corre con los mismos datos y devuelve lo que
imprime). Si no tenías, no imprime nada. Si Ónix no está abierto, no pasa nada: nunca frena a Claude Code.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

entrada = sys.stdin.buffer.read()

# 1) a Ónix: solo lo del uso (rápido, sin esperar respuesta larga)
if not os.environ.get("ONIX_INTERNO"):
    try:
        datos = json.loads(entrada.decode("utf-8") or "{}")
        limites = datos.get("rate_limits")
        if isinstance(limites, dict) and limites:
            puerto = 8765
            try:
                with open(Path(__file__).resolve().parent / "config.json", encoding="utf-8") as f:
                    puerto = int(json.load(f).get("puerto", 8765))
            except Exception:
                pass
            cuerpo = json.dumps({"evento": "StatusLine", "datos": {"rate_limits": limites}}).encode("utf-8")
            req = urllib.request.Request(f"http://127.0.0.1:{puerto}/hook", cuerpo, {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=0.3)
    except Exception:
        pass

# 2) tu barra de estado de antes, tal cual
try:
    original = json.loads((Path.home() / ".onix" / "statusline_original.json").read_text(encoding="utf-8"))
    comando = (original or {}).get("command", "")
except Exception:
    comando = ""
if comando:
    try:
        bash = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH") or shutil.which("bash")
        if not bash and os.name == "nt":
            for p in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
                if os.path.exists(p):
                    bash = p
                    break
        args = [bash, "-c", comando] if bash else comando
        r = subprocess.run(args, input=entrada, capture_output=True, timeout=8, shell=not bash,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        sys.stdout.buffer.write(r.stdout)
    except Exception:
        pass
sys.exit(0)
