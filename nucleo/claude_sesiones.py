"""Sesiones de Claude Code que ya estaban abiertas, leídas de su historial.

Los hooks le avisan a Ónix lo que pasa en Claude Code, pero solo DESPUÉS de que Ónix abrió. Para saber qué
estaba corriendo antes, Ónix lee el historial que cada sesión va escribiendo en
%USERPROFILE%\\.claude\\projects\\<proyecto>\\<sesión>.jsonl: la última línea dice si está trabajando
(corriendo una herramienta o pensando), si ya terminó o si la paraste con Esc.

Solo lee el final de los archivos que cambiaron hace poco, así que es rápido.
"""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

CARPETA = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude")) / "projects"
RECIENTES = 30 * 60               # solo sesiones que se movieron en la última media hora
_TERMINA = ("end_turn", "stop_sequence", "max_tokens", "refusal")


def _cola(ruta, cuanto=96_000):
    """Las últimas líneas del archivo (sin leerlo completo: hay historiales de muchos MB)."""
    with open(ruta, "rb") as f:
        f.seek(0, 2)
        largo = f.tell()
        f.seek(max(0, largo - cuanto))
        datos = f.read()
    lineas = datos.split(b"\n")
    return lineas[1:] if largo > cuanto else lineas      # la primera puede venir cortada


def _epoch(ts):
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _texto(contenido):
    if isinstance(contenido, str):
        return contenido
    if isinstance(contenido, list):
        return " ".join(b.get("text", "") for b in contenido if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _es_resultado(contenido):
    return isinstance(contenido, list) and any(isinstance(b, dict) and b.get("type") == "tool_result"
                                               for b in contenido)


def leer_estado(lineas):
    """(estado, carpeta, entrypoint, inicio_del_turno) leyendo de la última línea hacia atrás."""
    estado = cwd = entrada = inicio = None
    mas_viejo = None
    for crudo in reversed(lineas):
        if not crudo.strip():
            continue
        try:
            d = json.loads(crudo)
        except Exception:
            continue
        if d.get("isSidechain"):                # pasos de subagentes: no cuentan como la sesión
            continue
        cwd = cwd or d.get("cwd")
        entrada = entrada or d.get("entrypoint")
        mas_viejo = _epoch(d.get("timestamp")) or mas_viejo
        tipo, m = d.get("type"), d.get("message") or {}
        if estado is None:
            if tipo == "system" and d.get("subtype") == "stop_hook_summary":
                estado = "terminó"
            elif tipo == "assistant":
                estado = "terminó" if m.get("stop_reason") in _TERMINA else "trabajando"
            elif tipo == "user":
                estado = "en pausa" if "[Request interrupted by user" in _texto(m.get("content")) else "trabajando"
        # cuándo empezó a trabajar: tu último mensaje (no los resultados de herramientas)
        if estado == "trabajando" and inicio is None and tipo == "user" and not _es_resultado(m.get("content")):
            inicio = _epoch(d.get("timestamp"))
        if estado and cwd and entrada and (estado != "trabajando" or inicio):
            break
    if estado == "trabajando" and inicio is None:
        inicio = mas_viejo                     # el turno es más largo que lo que leímos: al menos desde ahí
    return estado, cwd, entrada, inicio


def escanear(recientes=RECIENTES):
    """{session_id: {proyecto, estado, t, desde}} de las sesiones de Claude Code que se movieron hace poco.
    Ignora las que corre el propio Ónix (u otras apps hechas con el SDK)."""
    ahora = time.time()
    halladas = {}
    if not CARPETA.is_dir():
        return halladas
    for proyecto in os.scandir(CARPETA):
        if not proyecto.is_dir():
            continue
        try:
            archivos = list(os.scandir(proyecto.path))
        except OSError:
            continue
        for a in archivos:
            if not a.name.endswith(".jsonl") or not a.is_file():
                continue
            try:
                mt = a.stat().st_mtime
            except OSError:
                continue
            if ahora - mt > recientes:
                continue
            try:
                estado, cwd, entrada, inicio = leer_estado(_cola(a.path))
            except Exception:
                continue
            if not estado or str(entrada or "").startswith("sdk"):
                continue
            nombre = re.split(r"[\\/]", cwd.rstrip("\\/"))[-1] if cwd else proyecto.name
            halladas[a.name[:-len(".jsonl")]] = {"proyecto": nombre or "Claude Code", "estado": estado, "t": mt,
                                                 "desde": inicio or mt}
    return halladas


def _ruta_exe(pid):
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = wintypes.HANDLE
    h = k32.OpenProcess(0x1000, False, int(pid))
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        tam = wintypes.DWORD(1024)
        return buf.value if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)) else ""
    finally:
        k32.CloseHandle(h)


def _es_app_de_escritorio(ruta):
    """La app de Claude (Electron) también se llama Claude.exe, pero no es una sesión de Claude Code."""
    r = (ruta or "").lower()
    return "\\windowsapps\\" in r or "anthropicclaude" in r or bool(re.search(r"\\app-[\d.]+\\claude\.exe$", r))


def claude_code_abiertos(mi_pid):
    """Cuántos Claude Code (de terminal o de la pestaña Code de la app) están corriendo, sin contar los de Ónix
    ni la app de escritorio de Claude. None si no se puede saber."""
    from nucleo import sistema as S
    lista = S.procesos()
    if lista is None:
        return None
    hijos = {}
    for pid, padre, _ in lista:
        hijos.setdefault(padre, []).append(pid)
    mios, pendientes = set(), [mi_pid]          # Ónix y todo lo que Ónix abrió (su propio Claude)
    while pendientes:
        p = pendientes.pop()
        if p in mios:
            continue
        mios.add(p)
        pendientes.extend(hijos.get(p, []))
    n = 0
    for pid, padre, nombre in lista:
        if pid in mios or nombre.lower() != "claude.exe":
            continue
        ruta = _ruta_exe(pid)
        if not ruta or _es_app_de_escritorio(ruta):
            continue
        # un Claude Code que es hijo de otro claude.exe de Claude Code es el mismo (subprocesos)
        n += 1
    return n


def hay_claude_abierto(mi_pid):
    """True si hay algún Claude Code corriendo (que no sea de Ónix), False si seguro no hay, None si no se sabe."""
    n = claude_code_abiertos(mi_pid)
    return None if n is None else n > 0
