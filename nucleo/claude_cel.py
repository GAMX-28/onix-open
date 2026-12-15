"""Lo que Claude Code te pide desde el cel, escrito para leerse bien en la app.

- md_a_html(texto): el Markdown de Claude (títulos, **negritas**, `código`, listas, bloques ```) a HTML de
  la app, partido en mensajes de menos de 4000 caracteres sin cortar una etiqueta a la mitad.
- guardar(...): cada petición queda en ~/.onix/claude_code/ (el plan completo, tal cual) y en memoria, para que
  Ónix te lo pueda volver a mandar entero si se lo pides ("pásame el plan", "qué dijo Claude").
"""
import html
import re
import threading
import time
from pathlib import Path

CARPETA = Path.home() / ".onix" / "claude_code"
LARGO = 3600                      # por mensaje (queda espacio para la cabeza y los botones)
_recientes = []                   # [{t, proyecto, herramienta, texto, archivo, estado}]
_candado = threading.Lock()


def _linea(t):
    """Una línea de Markdown a HTML sencillo (ya escapada)."""
    partes = re.split(r"(`[^`\n]+`)", t)
    salida = []
    for p in partes:
        if len(p) > 1 and p.startswith("`") and p.endswith("`"):
            salida.append("<code>" + html.escape(p[1:-1]) + "</code>")
            continue
        p = html.escape(p)
        p = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", p)
        p = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", p)
        salida.append(p)
    return "".join(salida)


def _bloques(md):
    """Divide el Markdown en pedazos que no se deben partir: párrafos/listas línea por línea y bloques ``` enteros."""
    lineas = (md or "").replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lineas):
        l = lineas[i]
        if l.strip().startswith("```"):
            cuerpo = []
            i += 1
            while i < len(lineas) and not lineas[i].strip().startswith("```"):
                cuerpo.append(lineas[i])
                i += 1
            i += 1
            yield ("pre", "\n".join(cuerpo))
            continue
        yield ("linea", l)
        i += 1


def md_a_html(md, largo=LARGO):
    """Lista de mensajes en HTML sencillo."""
    piezas = []
    for tipo, t in _bloques(md):
        if tipo == "pre":
            cuerpo = html.escape(t)
            while len(cuerpo) > largo - 20:          # un bloque de código enorme: en varios <pre>
                corte = cuerpo.rfind("\n", 0, largo - 20)
                corte = corte if corte > 0 else largo - 20
                piezas.append("<pre>" + cuerpo[:corte] + "</pre>")
                cuerpo = cuerpo[corte:].lstrip("\n")
            piezas.append("<pre>" + cuerpo + "</pre>")
            continue
        s = t.rstrip()
        m = re.match(r"^\s{0,3}(#{1,6})\s+(.*)$", s)
        if m:
            piezas.append(("\n" if piezas else "") + "<b>" + _linea(m.group(2).strip("# ")) + "</b>")
            continue
        m = re.match(r"^(\s*)[-*+]\s+(.*)$", s)
        if m:
            piezas.append(" " * min(len(m.group(1)), 6) + "• " + _linea(m.group(2)))
            continue
        if re.match(r"^\s*([-*_]\s*){3,}$", s):     # --- separador
            piezas.append("")
            continue
        while len(s) > largo:                         # una sola línea larguísima
            piezas.append(_linea(s[:largo]))
            s = s[largo:]
        piezas.append(_linea(s))
    mensajes, actual = [], ""
    for p in piezas:
        if actual and len(actual) + len(p) + 1 > largo:
            mensajes.append(actual.strip("\n"))
            actual = ""
        actual += p + "\n"
    if actual.strip():
        mensajes.append(actual.strip("\n"))
    # sin líneas vacías de más (los títulos ya traen su espacio)
    return [re.sub(r"\n{3,}", "\n\n", m) for m in mensajes] or [""]


def guardar(proyecto, herramienta, texto):
    """Guarda la petición (el plan completo) y regresa su registro."""
    r = {"t": time.time(), "proyecto": proyecto, "herramienta": herramienta, "texto": texto or "", "archivo": "",
         "estado": "esperando"}
    try:
        CARPETA.mkdir(parents=True, exist_ok=True)
        nombre = time.strftime("%Y-%m-%d_%H%M%S") + "_" + re.sub(r"[^\w.-]+", "-", proyecto)[:40] + ".md"
        archivo = CARPETA / nombre
        archivo.write_text(f"# Claude Code en {proyecto} · {herramienta}\n\n{texto}\n", encoding="utf-8")
        r["archivo"] = str(archivo)
        viejos = sorted(CARPETA.glob("*.md"))[:-60]   # se queda con los últimos 60
        for v in viejos:
            v.unlink(missing_ok=True)
    except OSError:
        pass
    with _candado:
        _recientes.append(r)
        del _recientes[:-20]
    return r


def ultimos(horas=24):
    """Las peticiones de las últimas horas (si Ónix se reinició, las saca de los archivos guardados)."""
    limite = time.time() - horas * 3600
    with _candado:
        r = [x for x in _recientes if x["t"] >= limite]
    if r:
        return r
    try:
        for a in sorted(CARPETA.glob("*.md"))[-5:]:
            if a.stat().st_mtime >= limite:
                cuerpo = a.read_text(encoding="utf-8")
                cabeza, _, texto = cuerpo.partition("\n\n")
                m = re.match(r"# Claude Code en (.+) · (.+)", cabeza)
                r.append({"t": a.stat().st_mtime, "proyecto": m.group(1) if m else "?", "herramienta": m.group(2) if m else "?",
                          "texto": texto.strip(), "archivo": str(a), "estado": "?"})
    except OSError:
        pass
    return r
