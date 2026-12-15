"""Compras con presupuesto, tus datos para registrarte y las contraseñas de las cuentas que Ónix te crea.

Compras (Ajustes > Compras): Ónix arma la compra hasta la pantalla de pago y te avisa en la app con el total y
el link. El pago y los datos de la tarjeta los pones tú, Ónix nunca le da clic a pagar. Cuando le dices que ya
pagaste, lo suma al presupuesto del mes (y te avisa si una compra se pasa de tus topes).

Contraseñas: se generan aquí y se guardan en el Administrador de credenciales de Windows o en el Llavero de la Mac (como la de
Gmail). En ~/.onix/cuentas.json solo queda la lista (servicio, usuario, fecha), nunca la contraseña.
"""
import json
import logging
import secrets
import string
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
CARPETA = Path.home() / ".onix"
GASTOS = CARPETA / "compras.jsonl"
CUENTAS = CARPETA / "cuentas.json"
_candado = threading.Lock()


# ------------------------------------------------------------------ presupuesto
def conf(cfg):
    c = dict(cfg.get("compras") or {})
    for k in ("tope_mes", "tope_compra"):
        try:
            c[k] = float(str(c.get(k) or 0).replace("$", "").replace(",", "").strip() or 0)
        except ValueError:
            c[k] = 0.0
    c["activo"] = bool(c.get("activo"))
    return c


def _filas():
    try:
        with open(GASTOS, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError):
        return []


def gastado_mes():
    mes = datetime.now().strftime("%Y-%m")
    return sum(float(x.get("monto") or 0) for x in _filas()
               if x.get("estado") == "pagada" and datetime.fromtimestamp(x["t"]).strftime("%Y-%m") == mes)


def restante(cfg):
    c = conf(cfg)
    return max(0.0, c["tope_mes"] - gastado_mes()) if c["tope_mes"] else None


def _pesos(v):
    return f"${v:,.2f}"


def estado(cfg):
    c = conf(cfg)
    if not c["activo"]:
        return "Las compras están apagadas. Se prenden en Ajustes > Compras."
    r = restante(cfg)
    partes = [f"Este mes llevas {_pesos(gastado_mes())}" + (f" de {_pesos(c['tope_mes'])}, te quedan {_pesos(r)}." if r is not None else " (sin tope al mes).")]
    if c["tope_compra"]:
        partes.append(f"Máximo por compra {_pesos(c['tope_compra'])}.")
    partes.append("Ónix deja la compra lista y tú pagas.")
    pend = [x for x in _filas() if x.get("estado") == "por_pagar"][-1:]
    if pend and time.time() - pend[0]["t"] < 86400:
        partes.append(f"Pendiente de pagar: {pend[0]['que']} en {pend[0]['tienda']} {_pesos(float(pend[0]['monto']))}.")
    ultimas = [x for x in _filas() if x.get("estado") == "pagada"][-5:]
    if ultimas:
        partes.append("Últimas: " + "; ".join(f"{x['que']} en {x['tienda']} {_pesos(float(x['monto']))} "
                                               f"({datetime.fromtimestamp(x['t']).strftime('%d/%m')})" for x in ultimas))
    return " ".join(partes)


def revisar(cfg, monto):
    """(se_puede, hay_que_preguntar, por_que)."""
    c = conf(cfg)
    if not c["activo"]:
        return False, False, "Las compras están apagadas (Ajustes > Compras)"
    if monto <= 0:
        return False, False, "Falta el monto total exacto (con envío e impuestos) que sale en la pantalla de pago"
    if c["tope_compra"] and monto > c["tope_compra"]:
        return False, False, f"Se pasa del máximo por compra ({_pesos(c['tope_compra'])})"
    r = restante(cfg)
    if r is not None and monto > r:
        return False, False, f"No alcanza: este mes te quedan {_pesos(r)} de {_pesos(c['tope_mes'])}"
    return True, True, ""                      # siempre se le pregunta: ningún pago pasa sin su "sí"


def anotar(que, tienda, monto, estado_="pagada", url=""):
    with _candado:
        CARPETA.mkdir(parents=True, exist_ok=True)
        with open(GASTOS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.time(), "que": que[:200], "tienda": tienda[:80], "monto": round(float(monto), 2),
                                "estado": estado_, "url": url[:300]}, ensure_ascii=False) + "\n")


def descripcion(cfg, que, tienda, monto):
    c = conf(cfg)
    r = restante(cfg)
    t = f"Pagar {_pesos(monto)} por {que} en {tienda}"
    if c.get("ultimos4"):
        t += f" con la tarjeta ...{c['ultimos4']}"
    if r is not None:
        t += f". Te quedarían {_pesos(r - monto)} este mes"
    return t


# ------------------------------------------------------------------ tus datos para registrarte
CAMPOS_PERFIL = [("nombre", "Nombre(s)"), ("apellidos", "Apellidos"), ("correo", "Correo"), ("telefono", "Teléfono"),
                 ("nacimiento", "Fecha de nacimiento (dd/mm/aaaa)"), ("genero", "Género"), ("pais", "País de residencia"),
                 ("calle", "Calle y número"), ("colonia", "Colonia"),
                 ("cp", "Código postal"), ("ciudad", "Ciudad o municipio"), ("estado", "Estado")]


def perfil(cfg):
    p = cfg.get("perfil") or {}
    lineas = [f"{etq}: {p[k]}" for k, etq in CAMPOS_PERFIL if p.get(k)]
    if not lineas:
        return "No hay datos en Ajustes > Compras > Tus datos; pídele al usuario lo que falte."
    return "Datos del usuario para registros y envíos:\n" + "\n".join(lineas)


# ------------------------------------------------------------------ contraseñas (Administrador de credenciales)
def _objetivo(servicio):
    return f"Onix/cuenta/{servicio.strip().lower()}"


def generar(n=20):
    """Contraseña fuerte: mayúsculas, minúsculas, números y símbolos que aceptan casi todas las páginas."""
    simbolos = "!#$%&*+-=?@_"
    todo = string.ascii_letters + string.digits + simbolos
    while True:
        p = "".join(secrets.choice(todo) for _ in range(n))
        if (any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p)
                and any(c in simbolos for c in p)):
            return p


def _lista():
    try:
        return json.loads(CUENTAS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def guardar(servicio, usuario, contrasena):
    if sys.platform == "darwin":
        from . import llavero as LL
        if not LL.guardar(_objetivo(servicio), usuario, contrasena):
            raise RuntimeError("no se pudo guardar en el Llavero")
    elif not ES_WINDOWS:
        raise RuntimeError("solo en Windows o en la Mac")
    else:
        import win32cred
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": _objetivo(servicio),
                             "UserName": usuario, "CredentialBlob": contrasena,
                             "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE, "Comment": "Cuenta creada por Ónix"}, 0)
    with _candado:
        cuentas = [c for c in _lista() if c["servicio"].lower() != servicio.strip().lower()]
        cuentas.append({"servicio": servicio.strip(), "usuario": usuario, "creada": datetime.now().strftime("%Y-%m-%d %H:%M")})
        CARPETA.mkdir(parents=True, exist_ok=True)
        CUENTAS.write_text(json.dumps(cuentas, ensure_ascii=False, indent=1), encoding="utf-8")


def leer(servicio):
    """(usuario, contraseña) o (None, None)."""
    if sys.platform == "darwin":
        from . import llavero as LL
        return LL.leer(_objetivo(servicio))
    if not ES_WINDOWS:
        return None, None
    import win32cred
    try:
        c = win32cred.CredRead(_objetivo(servicio), win32cred.CRED_TYPE_GENERIC)
    except Exception:
        return None, None
    blob = c["CredentialBlob"]
    if isinstance(blob, bytes):
        blob = blob.decode("utf-16-le", errors="ignore")
    return c["UserName"], blob


def nueva(servicio, usuario):
    """Crea y guarda una contraseña para esa cuenta. No la regresa: se escribe con escribir() o se manda al celular."""
    usuario_viejo, vieja = leer(servicio)
    if vieja and usuario_viejo == usuario:
        return f"Ya había una contraseña guardada para {servicio} ({usuario}); se usa esa"
    guardar(servicio, usuario, generar())
    from . import llavero as LL
    return f"Contraseña nueva guardada para {servicio} ({usuario}) {LL.donde()}"


def lista():
    cs = _lista()
    if not cs:
        return "Todavía no hay cuentas creadas por Ónix"
    return "\n".join(f"- {c['servicio']}: {c['usuario']} (creada {c['creada']})" for c in cs)
