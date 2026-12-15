"""Word y Excel abiertos, directo (como una macro): Ónix lee lo que tienes y escribe donde toca, sin mover tu
mouse ni tu cursor.

Usa pywin32 (COM). Cada función corre en su propio hilo, así que inicializa COM ella misma.
- En Word todo se puede deshacer con Ctrl+Z.
- En Excel lo que escribe una macro NO se deshace: por eso, antes de escribir encima de celdas con datos,
  Ónix te pregunta (lo decide quien llama, con celdas_con_datos()).
"""
import re
from contextlib import contextmanager

_CELDA = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d{1,7})$")


@contextmanager
def _com():
    import pythoncom
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


def _abierta(nombre):
    import win32com.client
    try:
        return win32com.client.GetActiveObject(nombre)
    except Exception:
        return None


def _word():
    w = _abierta("Word.Application")
    if not w or not w.Documents.Count:
        raise RuntimeError("No tienes ningún documento de Word abierto")
    return w, w.ActiveDocument


def _excel():
    x = _abierta("Excel.Application")
    if not x or not x.Workbooks.Count:
        raise RuntimeError("No tienes ningún Excel abierto")
    return x, x.ActiveSheet


def _a_word(texto):
    return texto.replace("\r\n", "\n").replace("\n", "\r")       # en Word el salto de párrafo es \r


def leer(max_chars=15000, max_celdas=600):
    """Lo que tienes abierto en Word y/o Excel, como texto para Claude."""
    with _com():
        partes = []
        w = _abierta("Word.Application")
        if w and w.Documents.Count:
            d = w.ActiveDocument
            texto = d.Content.Text.replace("\r", "\n").replace("\x07", "\t")
            sel = (w.Selection.Text or "").replace("\r", "\n").strip()
            corte = "" if len(texto) <= max_chars else f"\n[... recortado, son {len(texto)} caracteres]"
            partes.append(f"WORD abierto: {d.Name}\nTexto seleccionado: {sel[:500] or '(nada, solo el cursor)'}\n"
                          f"--- contenido ---\n{texto[:max_chars]}{corte}")
        x = _abierta("Excel.Application")
        if x and x.Workbooks.Count:
            ws = x.ActiveSheet
            usado = ws.UsedRange
            valores = usado.Value
            if not isinstance(valores, tuple):
                valores = ((valores,),)
            inicio = str(usado.Address).replace("$", "").split(":")[0]
            filas, n = [], 0
            for fila in valores:
                if n >= max_celdas:
                    filas.append("[... más filas]")
                    break
                filas.append("\t".join("" if v is None else str(v) for v in fila))
                n += len(fila)
            partes.append(f"EXCEL abierto: {x.ActiveWorkbook.Name}, hoja «{ws.Name}»\n"
                          f"Rango con datos: {str(usado.Address).replace('$', '')} (empieza en {inicio})\n"
                          f"Celda activa: {str(x.ActiveCell.Address).replace('$', '')} · "
                          f"selección: {str(x.Selection.Address).replace('$', '')}\n"
                          f"--- valores (separados por tabulador) ---\n" + "\n".join(filas))
        if not partes:
            raise RuntimeError("No tienes Word ni Excel abiertos")
        return "\n\n".join(partes)


def word_escribir(texto, donde="cursor"):
    """donde: cursor (donde tienes el cursor), final (al final del documento), seleccion (reemplaza lo seleccionado)."""
    with _com():
        w, d = _word()
        t = _a_word(texto)
        if donde == "final":
            d.Content.InsertAfter("\r" + t)
        elif donde == "seleccion":
            w.Selection.Range.Text = t
        else:
            w.Selection.TypeText(t)
        return f"Escribí {len(texto)} caracteres en {d.Name}"


def word_reemplazar(buscar, reemplazar):
    """Reemplaza en todo el documento (para llenar plantillas: "[NOMBRE]", "____")."""
    with _com():
        _, d = _word()
        veces = d.Content.Text.lower().count(buscar.lower())
        if not veces:
            return f"No encontré «{buscar}» en {d.Name}"
        rango = d.Content
        f = rango.Find
        f.ClearFormatting()
        f.Replacement.ClearFormatting()
        f.Execute(FindText=buscar, MatchCase=False, Forward=True, Wrap=1, ReplaceWith=_a_word(reemplazar),
                  Replace=2)                                                  # wdReplaceAll
        return f"Reemplacé «{buscar}» {veces} {'vez' if veces == 1 else 'veces'} en {d.Name}"


def _col_num(letras):
    n = 0
    for ch in letras.upper():
        n = n * 26 + ord(ch) - 64
    return n


def _col_letras(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _plan(celdas=None, desde=None, filas=None):
    """{"B2": valor, ...} de lo que se va a escribir (de un diccionario o de un bloque de filas desde una celda)."""
    plan = {}
    for k, v in (celdas or {}).items():
        if not _CELDA.match(str(k).strip()):
            raise ValueError(f"«{k}» no es una celda (ej. B2)")
        plan[str(k).strip().upper().replace("$", "")] = v
    if desde and filas:
        m = _CELDA.match(str(desde).strip())
        if not m:
            raise ValueError(f"«{desde}» no es una celda (ej. B2)")
        c0, f0 = _col_num(m.group(1)), int(m.group(2))
        for i, fila in enumerate(filas):
            for j, v in enumerate(fila if isinstance(fila, (list, tuple)) else [fila]):
                plan[f"{_col_letras(c0 + j)}{f0 + i}"] = v
    if not plan:
        raise ValueError("No me dijiste qué escribir")
    return plan


def celdas_con_datos(celdas=None, desde=None, filas=None):
    """Cuántas de las celdas que se van a escribir ya tienen algo (y en qué hoja)."""
    plan = _plan(celdas, desde, filas)
    with _com():
        _, ws = _excel()
        llenas = sum(1 for k in plan if ws.Range(k).Formula not in (None, ""))
        return llenas, ws.Name


def excel_escribir(celdas=None, desde=None, filas=None):
    """Escribe valores o fórmulas (las que empiezan con =) en la hoja activa."""
    plan = _plan(celdas, desde, filas)
    with _com():
        x, ws = _excel()
        for k, v in plan.items():
            if isinstance(v, str) and v.startswith("="):
                ws.Range(k).Formula = v
            else:
                ws.Range(k).Value = v
        return f"Escribí {len(plan)} celdas en «{ws.Name}» de {x.ActiveWorkbook.Name}"
