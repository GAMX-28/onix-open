"""Tus gastos por voz, sin Claude: "gasté 120 en el Oxxo", "¿cuánto llevo esta semana?".

Se apuntan en Escritorio\\Ónix\\Gastos.xlsx (hoja Gastos: fecha, hora, monto, concepto, categoría y de dónde lo
dijiste; hoja Resumen: lo del mes por categoría, con fórmulas). El Excel es el original: si corriges o borras una
fila a mano, Ónix lo toma en cuenta. Si lo tienes abierto (Excel no deja escribirle), lo apunta aparte y lo pasa
en cuanto lo cierras.
"""
import json
import logging
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
PENDIENTES = Path.home() / ".onix" / "gastos_pendientes.json"
_candado = threading.Lock()
ENCABEZADO = ["Fecha", "Hora", "Monto", "Concepto", "Categoría", "Anotado desde"]

CATEGORIAS = [
    ("Comida", r"taco|torta|comida|comer|restaurante|cafe|starbucks|cena|desayun|almuerzo|lonche|pizza|hamburguesa|"
               r"sushi|antojo|botana|snack|helado|pan\b|panaderia|uber\s*eats|didi\s*food|rappi|domino|kfc|mcdonald|"
               r"burger|subway|little\s*caesars|elote|quesadilla|gordita|pollo|chilaquiles|cocina"),
    ("Súper y tienda", r"super\b|supermercado|walmart|soriana|costco|sams|oxxo|seven|7.?eleven|tienda|mercado|"
                       r"chedraui|la\s*comer|aurrera|despensa|abarrotes|mandado|city\s*market|heb\b"),
    ("Transporte", r"uber\b|didi\b|cabify|gasolina|gas\b|taxi|camion|metro\b|caseta|estacionamiento|autobus|"
                   r"boleto\s+de\s+camion|transporte|pasaje|bici|scooter|verificacion|llanta|mecanico|lavado\s+del\s+carro"),
    ("Escuela", r"\btec\b|colegiatura|libro|copias|impresion|material|papeleria|utiles|curso|inscripcion|"
                r"examen|cuaderno|calculadora|maqueta"),
    ("Casa y servicios", r"renta|luz\b|agua\b|internet|starlink|telefono|celular|recarga|plan\b|gas\s+natural|"
                         r"lavanderia|limpieza|mueble"),
    ("Suscripciones", r"netflix|spotify|claude|chatgpt|openai|suscripcion|icloud|google\s*one|youtube\s*premium|"
                      r"disney|hbo|\bmax\b|prime|apple\s*music|xbox|game\s*pass|playstation|steam|crunchyroll|cursor|github"),
    ("Salud", r"farmacia|doctor|medicina|medicamento|consulta|dentista|gym|gimnasio|similares|laboratorio|lentes|"
              r"vitamina|proteina"),
    ("Ropa", r"ropa|tenis|playera|camisa|pantalon|zapato|sudadera|chamarra|calcetin|gorra|shein|zara|pull|"
             r"bershka|nike|adidas|cinturon"),
    ("Salidas", r"cine|fiesta|bar\b|antro|chela|cerveza|concierto|boleto|peda|salida|boliche|karaoke|museo|"
                r"regalo|cumple"),
    ("Negocio", r"gamz|dominio|hosting|vercel|servidor|aws|cliente|factura|publicidad|anuncio|meta\s*ads|"
                r"twilio|api\b|render\b|railway|supabase"),
]

_UNIDADES = {"cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
             "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
             "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
             "veintiun": 21, "veintiuno": 21, "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
             "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
             "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
             "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300,
             "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500,
             "seiscientos": 600, "seiscientas": 600, "setecientos": 700, "setecientas": 700, "ochocientos": 800,
             "ochocientas": 800, "novecientos": 900, "novecientas": 900, "mil": 1000, "y": 0, "medio": 0}
_MONEDA = r"(?:pesos?|varos?|baros?|bolas|mxn|mx|morlacos|lanas?)"


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _palabras_a_numero(palabras):
    """["mil", "doscientos", "cincuenta"] -> 1250. None si no son números."""
    total, actual, alguno = 0, 0, False
    for p in palabras:
        if p not in _UNIDADES:
            return None
        v = _UNIDADES[p]
        if p in ("y", "medio"):
            continue
        alguno = True
        if v == 1000:
            total += (actual or 1) * 1000
            actual = 0
        else:
            actual += v
    return (total + actual) if alguno else None


def monto_y_resto(texto):
    """("gasté) 120 en el oxxo" -> (120.0, "en el oxxo"). (None, texto) si no hay cantidad."""
    t = _n(texto)
    # "$1,250.50", "1250", "1 250", "2 mil", "2.5 mil", "dos lucas"
    m = re.search(r"\$?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?:\s*(mil|lucas?|k)\b)?(?:\s*" + _MONEDA + r"\b)?", t)
    if m:
        entero = float(m.group(1).replace(",", ""))
        if m.group(2):
            entero += float("0." + m.group(2))
        if m.group(3):
            entero *= 1000
        resto = (t[:m.start()] + " " + t[m.end():])
        return entero, resto
    # con palabras: "mil doscientos", "trescientos cincuenta pesos", "dos lucas"
    tokens = re.findall(r"[a-z]+", t)
    for i in range(len(tokens)):
        if tokens[i] not in _UNIDADES or tokens[i] in ("y", "un", "una", "medio"):
            if not (tokens[i] in ("un", "una") and i + 1 < len(tokens) and tokens[i + 1] == "mil"):
                continue
        j = i
        while j < len(tokens) and tokens[j] in _UNIDADES:
            j += 1
        n = _palabras_a_numero(tokens[i:j])
        lucas = j < len(tokens) and re.match(r"lucas?$", tokens[j])
        if n and (lucas or n >= 1):
            if lucas:
                n *= 1000
                j += 1
            resto = " ".join(tokens[:i] + tokens[j:])
            return float(n), resto
    return None, texto


def _concepto(resto):
    r = re.sub(rf"\b{_MONEDA}\b", " ", _n(resto))
    r = re.sub(r"\b(?:me\s+)?(?:gaste|pague|compre|apunta(?:me)?|anota(?:me)?|un\s+gasto(?:\s+de)?|gasto)\b", " ", r)
    r = re.sub(r"\s+", " ", r).strip(" ,.")
    for _ in range(3):
        r = re.sub(r"^(?:en|de|del|para|por|a|al|el|la|los|las|un|una|unos|unas|mi|mis|que|lo|y)\s+", "", r)
        r = re.sub(r"\s+(?:en|de|del|para|por|a|al|el|la|los|las|un|una|y)$", "", r)
    return r.strip()


def categoria(concepto):
    c = _n(concepto)
    for nombre, patron in CATEGORIAS:
        if re.search(patron, c):
            return nombre
    return "Otros"


def _como_lo_dijiste(texto, concepto):
    """El concepto con tus acentos y mayúsculas ("cafe" -> "café", "oxxo" -> "Oxxo" si así venía)."""
    originales = re.findall(r"[\w]+", texto or "")
    normales = [_n(w) for w in originales]
    buscadas = concepto.split()
    for i in range(len(normales) - len(buscadas) + 1):
        if normales[i:i + len(buscadas)] == buscadas:
            return " ".join(originales[i:i + len(buscadas)])
    return concepto


def entender(texto):
    """{"monto", "concepto", "categoria"} o None si no hay cantidad."""
    monto, resto = monto_y_resto(texto)
    if not monto or monto <= 0 or monto > 1_000_000:
        return None
    concepto = _concepto(resto)
    dicho = _como_lo_dijiste(texto, concepto) if concepto else ""
    bonito = dicho[:1].upper() + dicho[1:] if dicho else "Sin concepto"
    return {"monto": round(monto, 2), "concepto": bonito, "categoria": categoria(concepto), "dicho": dicho}


# ---------------------------------------------------------------- el Excel
def archivo():
    from nucleo import acciones as A
    return A.carpeta_onix() / "Gastos.xlsx"


def _nuevo_libro():
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Gastos"
    ws.append(ENCABEZADO)
    for celda in ws[1]:
        celda.font = Font(bold=True)
    for col, ancho in zip("ABCDEF", (12, 8, 12, 34, 18, 14)):
        ws.column_dimensions[col].width = ancho
    ws.freeze_panes = "A2"
    r = wb.create_sheet("Resumen")
    r["A1"], r["B1"], r["C1"] = "Categoría", "Este mes", "Mes pasado"
    for celda in r[1]:
        celda.font = Font(bold=True)
    inicio = "DATE(YEAR(TODAY()),MONTH(TODAY()),1)"
    pasado = "DATE(YEAR(TODAY()),MONTH(TODAY())-1,1)"
    for i, (nombre, _) in enumerate(CATEGORIAS + [("Otros", "")], start=2):
        r[f"A{i}"] = nombre
        r[f"B{i}"] = f'=SUMIFS(Gastos!C:C,Gastos!E:E,A{i},Gastos!A:A,">="&{inicio})'
        r[f"C{i}"] = f'=SUMIFS(Gastos!C:C,Gastos!E:E,A{i},Gastos!A:A,">="&{pasado},Gastos!A:A,"<"&{inicio})'
    fin = len(CATEGORIAS) + 2
    r[f"A{fin + 1}"] = "Total"
    r[f"A{fin + 1}"].font = Font(bold=True)
    r[f"B{fin + 1}"] = f"=SUM(B2:B{fin})"
    r[f"C{fin + 1}"] = f"=SUM(C2:C{fin})"
    for fila in r.iter_rows(min_row=2, min_col=2, max_col=3):
        for celda in fila:
            celda.number_format = '"$"#,##0.00'
    r.column_dimensions["A"].width = 20
    r.column_dimensions["B"].width = 14
    r.column_dimensions["C"].width = 14
    return wb


def _pendientes():
    try:
        return json.loads(PENDIENTES.read_text(encoding="utf-8"))
    except Exception:
        return []


def _guardar_pendientes(lista):
    PENDIENTES.parent.mkdir(parents=True, exist_ok=True)
    PENDIENTES.write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")


def _escribir(filas, ruta=None):
    """Agrega filas al Excel. True si quedó; False si está abierto en Excel."""
    from openpyxl import load_workbook
    ruta = ruta or archivo()
    wb = load_workbook(ruta) if ruta.exists() else _nuevo_libro()
    ws = wb["Gastos"] if "Gastos" in wb.sheetnames else wb.active
    for g in filas:
        cuando = datetime.fromtimestamp(g["t"])
        ws.append([cuando.date(), cuando.time().replace(second=0, microsecond=0), g["monto"], g["concepto"],
                   g["categoria"], g.get("origen", "voz")])
        n = ws.max_row
        ws.cell(n, 1).number_format = "dd/mm/yyyy"
        ws.cell(n, 2).number_format = "HH:MM"
        ws.cell(n, 3).number_format = '"$"#,##0.00'
    try:
        wb.save(ruta)
        return True
    except PermissionError:
        return False


def _vaciar_pendientes():
    lista = _pendientes()
    if lista and _escribir(lista):
        _guardar_pendientes([])
        log.info("Gastos: pasé %d pendientes al Excel", len(lista))


def apuntar(gasto, origen="voz"):
    """Lo apunta. Regresa la frase para decirte."""
    g = dict(gasto, t=datetime.now().timestamp(), origen={"voz": "voz", "cel": "app"}.get(origen, origen))
    with _candado:
        _vaciar_pendientes()
        try:
            listo = _escribir([g])
        except Exception as e:
            log.warning("Gastos: %s", e)
            listo = False
        if not listo:
            _guardar_pendientes(_pendientes() + [g])
    monto = f"${g['monto']:,.2f}".replace(".00", "")
    que = g.pop("dicho", "") or ("gasto" if g["concepto"] == "Sin concepto" else g["concepto"])
    frase = f"Apunté {monto} de {que} en {g['categoria'].lower()}"
    if not listo:
        frase += " (tienes el Excel abierto: lo paso en cuanto lo cierres)"
    return frase


def _todos():
    """[(datetime, monto, concepto, categoria)] del Excel más los pendientes."""
    salida = []
    ruta = archivo()
    if ruta.exists():
        from openpyxl import load_workbook
        try:
            wb = load_workbook(ruta, read_only=True, data_only=True)
            ws = wb["Gastos"] if "Gastos" in wb.sheetnames else wb.active
            for fila in ws.iter_rows(min_row=2, values_only=True):
                if not fila or fila[0] is None or fila[2] is None:
                    continue
                f = fila[0]
                if isinstance(f, datetime):
                    cuando = f
                elif isinstance(f, date):
                    cuando = datetime.combine(f, datetime.min.time())
                else:
                    try:
                        cuando = datetime.strptime(str(f)[:10], "%d/%m/%Y")
                    except ValueError:
                        continue
                try:
                    monto = float(fila[2])
                except (TypeError, ValueError):
                    continue
                salida.append((cuando, monto, str(fila[3] or ""), str(fila[4] or "Otros")))
            wb.close()
        except Exception as e:
            log.warning("Gastos: no pude leer el Excel: %s", e)
    for g in _pendientes():
        salida.append((datetime.fromtimestamp(g["t"]), g["monto"], g["concepto"], g["categoria"]))
    return salida


def _desde(periodo, hoy=None):
    hoy = hoy or date.today()
    if periodo == "hoy":
        return hoy, "Hoy"
    if periodo == "ayer":
        return hoy - timedelta(days=1), "Ayer"
    if periodo == "mes":
        return hoy.replace(day=1), "Este mes"
    if periodo == "mes_pasado":
        primero = hoy.replace(day=1)
        return (primero - timedelta(days=1)).replace(day=1), "El mes pasado"
    if periodo == "semana_pasada":
        return hoy - timedelta(days=hoy.weekday() + 7), "La semana pasada"
    return hoy - timedelta(days=hoy.weekday()), "Esta semana"


def _dinero(x):
    return f"${x:,.2f}".replace(".00", "")


def resumen(periodo="semana", cat=""):
    """'Esta semana llevas $1,245: comida $480, transporte $350...'"""
    desde, nombre = _desde(periodo)
    hasta = date.today() + timedelta(days=1)
    if periodo == "ayer":
        hasta = date.today()
    elif periodo == "mes_pasado":
        hasta = date.today().replace(day=1)
    elif periodo == "semana_pasada":
        hasta = date.today() - timedelta(days=date.today().weekday())
    with _candado:
        try:
            _vaciar_pendientes()
        except Exception:
            pass
        lista = [g for g in _todos() if desde <= g[0].date() < hasta]
    if cat:
        cn = _n(cat)
        lista = [g for g in lista if cn in _n(g[3]) or cn in _n(g[2]) or categoria(cat) == g[3]]
    if not lista:
        return f"{nombre} no tienes gastos apuntados" + (f" de {cat}" if cat else "")
    total = sum(g[1] for g in lista)
    if cat:
        return f"{nombre} llevas {_dinero(total)} en {cat} ({len(lista)} gasto{'s' if len(lista) != 1 else ''})"
    por = {}
    for g in lista:
        por[g[3]] = por.get(g[3], 0) + g[1]
    top = sorted(por.items(), key=lambda x: -x[1])
    detalle = ", ".join(f"{c.lower()} {_dinero(v)}" for c, v in top[:4])
    return f"{nombre} llevas {_dinero(total)}: {detalle}"


def borrar_ultimo():
    """Quita el último gasto que apuntó Ónix."""
    with _candado:
        pend = _pendientes()
        if pend:
            g = pend.pop()
            _guardar_pendientes(pend)
            return f"Quité el gasto de {_dinero(g['monto'])} ({g['concepto'].lower()})"
        ruta = archivo()
        if not ruta.exists():
            return "No tienes gastos apuntados"
        from openpyxl import load_workbook
        wb = load_workbook(ruta)
        ws = wb["Gastos"] if "Gastos" in wb.sheetnames else wb.active
        if ws.max_row < 2:
            return "No tienes gastos apuntados"
        fila = [c.value for c in ws[ws.max_row]]
        ws.delete_rows(ws.max_row)
        try:
            wb.save(ruta)
        except PermissionError:
            return "Cierra el Excel de gastos y vuelve a pedírmelo"
        monto = fila[2] if len(fila) > 2 and isinstance(fila[2], (int, float)) else 0
        return f"Quité el gasto de {_dinero(float(monto))} ({str(fila[3] or '').lower()})"
