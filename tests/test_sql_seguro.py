"""Que nadie arme SQL con datos: toda consulta a sqlite (execute / executemany / executescript) lleva el SQL como
texto fijo y los datos como parámetros (?). Si el SQL se arma con f-string, %, + o .format, la prueba falla, salvo que
lo armado venga solo de constantes del mismo archivo o de una lista blanca marcada con «# sql-seguro: <razón>» en la
misma línea (nombres de tabla o de columna de una lista fija, nunca de la petición).

Corre sola: python tests/test_sql_seguro.py (o con pytest).
"""
import ast
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
METODOS = {"execute", "executemany", "executescript"}


def _archivos():
    for p in sorted(RAIZ.rglob("*.py")):
        partes = set(p.relative_to(RAIZ).parts)
        if partes & {".claude", "node_modules", ".venv", "dist", "build", "tests"}:
            continue
        yield p


def _es_constante(n, consts):
    """¿Este nodo da siempre el mismo texto? (literal, o nombre que en el archivo solo se asigna a un literal)."""
    if isinstance(n, ast.Constant) and isinstance(n.value, str):
        return True
    if isinstance(n, ast.Name) and n.id in consts:
        return True
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        return _es_constante(n.left, consts) and _es_constante(n.right, consts)
    if isinstance(n, ast.JoinedStr):
        return all(isinstance(v, ast.Constant) for v in n.values)
    return False


def _constantes(arbol):
    """Nombres que en todo el archivo solo se asignan a textos fijos (p. ej. ESQUEMA = \"\"\"CREATE ...\"\"\")."""
    vistos, malos = {}, set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                        vistos[t.id] = True
                    else:
                        malos.add(t.id)
    return {k for k in vistos if k not in malos}


def revisar():
    malas, total = [], 0
    for p in _archivos():
        fuente = p.read_text(encoding="utf-8", errors="ignore")
        lineas = fuente.splitlines()
        try:
            arbol = ast.parse(fuente)
        except SyntaxError:
            continue
        consts = _constantes(arbol)
        for n in ast.walk(arbol):
            if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in METODOS
                    and n.args):
                continue
            total += 1
            sql = n.args[0]
            if _es_constante(sql, consts):
                continue
            texto = lineas[n.lineno - 1] if n.lineno - 1 < len(lineas) else ""
            fin = lineas[getattr(n, "end_lineno", n.lineno) - 1] if getattr(n, "end_lineno", 0) else ""
            if "sql-seguro:" in texto or "sql-seguro:" in fin:
                continue
            malas.append(f"{p.relative_to(RAIZ)}:{n.lineno}: {texto.strip()[:120]}")
    return total, malas


def test_sql_sin_datos_armados():
    total, malas = revisar()
    assert total > 50, "no encontré las consultas (¿cambió la estructura?)"
    assert not malas, "SQL armado con datos (usa parámetros ?):\n" + "\n".join(malas)


if __name__ == "__main__":
    total, malas = revisar()
    print(f"{total} consultas revisadas, {len(malas)} armadas sin marcar")
    print("\n".join(malas))
    sys.exit(1 if malas else 0)
