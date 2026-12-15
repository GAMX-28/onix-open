"""Pone (o quita) los hooks y la barra de estado de Ónix Lite en ~/.claude/settings.json.

    python lite/instalar_hooks.py          -> los pone
    python lite/instalar_hooks.py --quitar -> quita solo los de Ónix Lite

Siempre hace un respaldo con fecha antes de escribir y no toca los demás hooks (tampoco los de Ónix, si lo tienes).
Si ya había una barra de estado (statusLine), se sigue viendo igual: se guarda en ~/.onix-lite/barra_original.json,
Lite la corre por dentro y al quitar a Lite regresa como estaba.
"""
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARCA = "hook_lite.py"
MARCA_PERMISO = "permiso_lite.py"
MARCA_BARRA = "barra_lite.py"
EVENTOS = ["Stop", "Notification", "UserPromptSubmit", "PostToolUse", "SessionEnd"]


def _es_de_lite(hook):
    comando = str(hook.get("command", ""))
    return MARCA in comando or MARCA_PERMISO in comando


def sin_lite(datos):
    """Quita de los hooks todo lo que sea de Ónix Lite y deja lo demás como estaba."""
    hooks = datos.get("hooks") or {}
    for evento in list(hooks.keys()):
        grupos = []
        for grupo in hooks[evento]:
            restantes = [h for h in grupo.get("hooks", []) if not _es_de_lite(h)]
            if restantes:
                grupos.append({**grupo, "hooks": restantes})
        if grupos:
            hooks[evento] = grupos
        else:
            del hooks[evento]
    if "hooks" in datos and not hooks:
        del datos["hooks"]
    return datos


def poner(datos, python, carpeta, guardada):
    """Regresa los ajustes de Claude Code con los hooks y la barra de estado de Lite. «guardada» es el archivo donde
    se guarda la barra de estado que ya había."""
    datos = sin_lite(datos)
    python, carpeta = Path(python).as_posix(), Path(carpeta)
    hooks = datos.setdefault("hooks", {})
    for evento in EVENTOS:
        comando = f'"{python}" "{(carpeta / MARCA).as_posix()}" {evento}'
        hooks.setdefault(evento, []).append({"hooks": [{"type": "command", "command": comando, "timeout": 5}]})
    # permisos: la tarjeta de la isla espera tu respuesta mientras Claude Code pregunta en la terminal
    hooks.setdefault("PermissionRequest", []).append(
        {"matcher": "", "hooks": [{"type": "command", "timeout": 1800,
                                   "command": f'"{python}" "{(carpeta / MARCA_PERMISO).as_posix()}"'}]})
    # barra de estado: por ahí Claude Code pasa tu uso del plan (sesión de 5 h y semana)
    actual = datos.get("statusLine")
    es_nuestra = isinstance(actual, dict) and MARCA_BARRA in str(actual.get("command", ""))
    if actual and not es_nuestra:
        guardada.parent.mkdir(parents=True, exist_ok=True)
        guardada.write_text(json.dumps(actual, ensure_ascii=False), encoding="utf-8")
    elif not actual:
        guardada.unlink(missing_ok=True)
    resto = {k: v for k, v in (actual or {}).items() if k not in ("type", "command")}
    datos["statusLine"] = {"type": "command", "command": f'"{python}" "{(carpeta / MARCA_BARRA).as_posix()}"', **resto}
    return datos


def quitar(datos, guardada):
    """Regresa los ajustes sin nada de Lite, con la barra de estado de antes en su lugar."""
    datos = sin_lite(datos)
    actual = datos.get("statusLine")
    if isinstance(actual, dict) and MARCA_BARRA in str(actual.get("command", "")):
        try:
            datos["statusLine"] = json.loads(guardada.read_text(encoding="utf-8"))
        except Exception:
            del datos["statusLine"]
        guardada.unlink(missing_ok=True)
    return datos


def principal(argumentos):
    aqui = Path(__file__).resolve().parent
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
    settings = claude / "settings.json"
    guardada = Path(os.environ.get("ONIX_LITE_DATOS") or (Path.home() / ".onix-lite")) / "barra_original.json"
    datos = {}
    if settings.exists():
        texto = settings.read_text(encoding="utf-8").strip()
        try:
            datos = json.loads(texto) if texto else {}
        except ValueError:
            print(f"No se pudo leer {settings}: no es JSON válido. No se cambió nada; revísalo y vuelve a intentar.")
            return 1
        respaldo = settings.with_name(f"settings.json.respaldo-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(settings, respaldo)
        print(f"Respaldo: {respaldo}")
    if not isinstance(datos, dict):
        print(f"{settings} no tiene la forma esperada. No se cambió nada.")
        return 1
    tenia_barra = bool(datos.get("statusLine")) and MARCA_BARRA not in str(datos.get("statusLine"))
    if "--quitar" in argumentos:
        datos = quitar(datos, guardada)
        print("Hooks de Ónix Lite quitados.")
    else:
        datos = poner(datos, sys.executable, aqui, guardada)
        print("Hooks de Ónix Lite puestos.")
        if tenia_barra:
            print("La barra de estado que ya tenías en Claude Code se queda igual (Lite la corre por dentro).")
        print("Las sesiones de Claude Code que ya estaban abiertas los toman al cerrarlas y volver a abrirlas.")
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
