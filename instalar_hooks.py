"""Instala (o quita) los hooks y la barra de estado de Ónix en %USERPROFILE%\\.claude\\settings.json.

    python instalar_hooks.py          -> instala
    python instalar_hooks.py --quitar -> quita solo lo de Ónix

Siempre hace un respaldo con fecha antes de escribir y no toca tus otros hooks. Si ya tenías una barra de
estado (statusLine), Ónix la sigue mostrando igual: la guarda en ~/.onix/statusline_original.json y la corre
por dentro; al quitar a Ónix te la regresa.
"""
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARCA = "hook_onix.py"
MARCA_BARRA = "statusline_onix.py"
MARCA_PERMISO = "permiso_onix.py"
EVENTOS = ["Stop", "Notification", "UserPromptSubmit", "PostToolUse", "SessionEnd"]

aqui = Path(__file__).resolve().parent
settings = Path.home() / ".claude" / "settings.json"
python = Path(sys.executable).as_posix()
script = (aqui / MARCA).as_posix()

settings.parent.mkdir(parents=True, exist_ok=True)
datos = {}
if settings.exists():
    texto = settings.read_text(encoding="utf-8").strip()
    datos = json.loads(texto) if texto else {}
    respaldo = settings.with_name(f"settings.json.respaldo-{datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(settings, respaldo)
    print(f"Respaldo: {respaldo}")

hooks = datos.setdefault("hooks", {})

# Quita cualquier entrada vieja de Ónix
for evento in list(hooks.keys()):
    grupos = []
    for grupo in hooks[evento]:
        restantes = [h for h in grupo.get("hooks", []) if MARCA not in h.get("command", "")
                     and MARCA_PERMISO not in h.get("command", "")]
        if restantes:
            grupo["hooks"] = restantes
            grupos.append(grupo)
    if grupos:
        hooks[evento] = grupos
    else:
        del hooks[evento]

if "--quitar" not in sys.argv:
    for evento in EVENTOS:
        hooks.setdefault(evento, []).append(
            {"hooks": [{"type": "command", "command": f'"{python}" "{script}" {evento}', "timeout": 5}]}
        )
    # permisos desde el celular: si no estás en la PC, Ónix te pregunta en la app y espera tu respuesta
    hooks.setdefault("PermissionRequest", []).append(
        {"matcher": "", "hooks": [{"type": "command", "command": f'"{python}" "{(aqui / MARCA_PERMISO).as_posix()}"',
                                   "timeout": 1800}]})
    print("Hooks de Ónix instalados.")
else:
    print("Hooks de Ónix quitados.")

if not hooks:
    del datos["hooks"]

# barra de estado: por ahí Claude Code pasa tu uso del plan al día (sesión de 5 h y semana)
guardada = Path.home() / ".onix" / "statusline_original.json"
actual = datos.get("statusLine")
es_nuestra = isinstance(actual, dict) and MARCA_BARRA in str(actual.get("command", ""))
if "--quitar" not in sys.argv:
    if actual and not es_nuestra:
        guardada.parent.mkdir(parents=True, exist_ok=True)
        guardada.write_text(json.dumps(actual, ensure_ascii=False), encoding="utf-8")
        print("Tu barra de estado de Claude Code se queda igual (Ónix la corre por dentro).")
    elif not actual:
        try:
            guardada.unlink()
        except OSError:
            pass
    nueva = {k: v for k, v in (actual or {}).items() if k not in ("type", "command")} if not es_nuestra else \
        {k: v for k, v in actual.items() if k not in ("type", "command")}
    datos["statusLine"] = {"type": "command", "command": f'"{python}" "{(aqui / MARCA_BARRA).as_posix()}"', **nueva}
else:
    if es_nuestra:
        try:
            datos["statusLine"] = json.loads(guardada.read_text(encoding="utf-8"))
        except Exception:
            del datos["statusLine"]

settings.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
