"""Barra de estado de Claude Code -> Ónix Lite.

Claude Code le pasa a la barra de estado (statusLine) el uso de tu plan (sesión de 5 h y semana) cada vez que
contesta. Este script se lo pasa a Ónix Lite por localhost: así la isla sabe tu uso sin leer tu token ni preguntarle
nada a Anthropic.

Si ya tenías una barra de estado (la tuya o la de Ónix), se sigue viendo igual: la corre con los mismos datos y
devuelve lo que imprime. Si no tenías, no imprime nada. Si Ónix Lite no está abierto, no pasa nada.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request

entrada = sys.stdin.buffer.read()
carpeta = os.environ.get("ONIX_LITE_DATOS") or os.path.join(os.path.expanduser("~"), ".onix-lite")

# 1) a Ónix Lite: solo lo del uso
if not os.environ.get("ONIX_INTERNO"):
    try:
        limites = json.loads(entrada.decode("utf-8") or "{}").get("rate_limits")
        if isinstance(limites, dict) and limites:
            puerto = 8775
            try:
                with open(os.path.join(carpeta, "config.json"), encoding="utf-8") as f:
                    puerto = int(json.load(f).get("puerto", 8775))
            except Exception:
                pass
            cuerpo = json.dumps({"evento": "StatusLine", "datos": {"rate_limits": limites}}).encode("utf-8")
            req = urllib.request.Request(f"http://127.0.0.1:{puerto}/hook", cuerpo, {"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=0.3)
    except Exception:
        pass

# 2) la barra de estado que ya tenías, tal cual. ONIX_LITE_BARRA evita dar vueltas si esa barra es la de Ónix y la de
#    Ónix tiene guardada esta (pasa si instalas uno encima del otro en los dos sentidos)
comando = ""
if not os.environ.get("ONIX_LITE_BARRA"):
    try:
        with open(os.path.join(carpeta, "barra_original.json"), encoding="utf-8") as f:
            comando = (json.load(f) or {}).get("command", "")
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
                           env={**os.environ, "ONIX_LITE_BARRA": "1"},
                           creationflags=0x08000000 if os.name == "nt" else 0)
        sys.stdout.buffer.write(r.stdout)
    except Exception:
        pass
sys.exit(0)
