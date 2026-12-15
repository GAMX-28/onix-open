"""Conecta Ónix a Claude de escritorio y a Claude Code como conector (MCP). Lo corre el instalador y Ónix al
arrancar (una vez). No toca tus otros conectores; antes de escribir hace un respaldo.

    python instalar_mcp.py            -> conecta
    python instalar_mcp.py --quitar   -> quita solo el de Ónix

Claude de escritorio: %APPDATA%\\Claude\\claude_desktop_config.json, en "mcpServers" > "onix".
Claude Code: «claude mcp add --scope user onix -- python onix_mcp.py» (si tienes Claude Code).
"""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NOMBRE = "onix"


def _python():
    """El python que corre onix_mcp.py: el del entorno de Ónix (python.exe, no pythonw: necesita su consola)."""
    for p in (AQUI / ".venv" / "Scripts" / "python.exe", AQUI / ".venv" / "bin" / "python"):
        if p.exists():
            return str(p)
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and (exe.parent / "python.exe").exists():
        return str(exe.parent / "python.exe")
    return str(exe)


def _configs_escritorio():
    """Dónde guarda su configuración Claude de escritorio: %APPDATA%\\Claude con el instalador normal, o dentro
    de %LOCALAPPDATA%\\Packages\\...Claude...\\LocalCache\\Roaming\\Claude si vino de la Microsoft Store."""
    rutas = []
    if os.environ.get("APPDATA"):
        rutas.append(Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json")
    if os.environ.get("LOCALAPPDATA"):
        for paquete in (Path(os.environ["LOCALAPPDATA"]) / "Packages").glob("*Claude*"):
            rutas.append(paquete / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json")
    rutas.append(Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json")
    return [r for r in rutas if r.parent.exists()]


def escritorio(quitar=False):
    """True si quedó conectado (o quitado) en todas las que haya. None si Claude de escritorio no está instalado."""
    rutas = _configs_escritorio()
    if not rutas:
        return None
    return all(_escritorio_en(r, quitar) for r in rutas)


def _escritorio_en(ruta, quitar):
    datos = {}
    if ruta.exists():
        try:
            texto = ruta.read_text(encoding="utf-8").strip()
            datos = json.loads(texto) if texto else {}
        except ValueError:
            return False                               # está a medio escribir o roto: mejor no tocarlo
        shutil.copy2(ruta, ruta.with_name(f"claude_desktop_config.antes_de_onix_{datetime.now():%Y%m%d_%H%M%S}.json"))
    servidores = datos.setdefault("mcpServers", {})
    if quitar:
        servidores.pop(NOMBRE, None)
    else:
        nuevo = {"command": _python(), "args": [str(AQUI / "onix_mcp.py")]}
        if servidores.get(NOMBRE) == nuevo:
            return True
        servidores[NOMBRE] = nuevo
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, ruta)
    return True


def code(quitar=False):
    """Igual en Claude Code (alcance de usuario: sirve en todos tus proyectos). None si no tienes Claude Code."""
    claude = shutil.which("claude")
    if not claude:
        return None
    sin_ventana = 0x08000000 if sys.platform == "win32" else 0
    correr = lambda *a: subprocess.run([claude, "mcp", *a], capture_output=True, text=True, timeout=60,
                                       creationflags=sin_ventana)
    try:
        correr("remove", NOMBRE, "--scope", "user")      # si ya estaba (con otra ruta), se vuelve a poner
        if quitar:
            return True
        r = correr("add", "--scope", "user", NOMBRE, "--", _python(), str(AQUI / "onix_mcp.py"))
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def instalar(quitar=False):
    r = {"escritorio": escritorio(quitar), "code": code(quitar)}
    try:                                                 # que la app del cel sepa que tu PC ya está conectada
        sys.path.insert(0, str(AQUI))
        from nucleo import eventos as EV
        EV.compartido("mcp_pc", {k: bool(v) and not quitar for k, v in r.items()}, espera=4)
    except Exception:
        pass
    return r


if __name__ == "__main__":
    r = instalar("--quitar" in sys.argv)
    nombres = {"escritorio": "Claude de escritorio", "code": "Claude Code"}
    for k, v in r.items():
        print(f"{nombres[k]}: {'no está instalado' if v is None else 'listo' if v else 'no se pudo'}")
