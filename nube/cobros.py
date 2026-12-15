"""Los planes de Ónix y el cobro mensual con Mercado Pago (su API de suscripciones). Sin el portal ni la base: aquí
solo está la lógica, para poder probarla sola. portal_cobros.py la usa.

Cómo funciona:
- La persona escoge un plan en Tu cuenta (onixpin.com/cuenta). Se crea una suscripción en Mercado Pago (POST
  /preapproval) y se le manda a pagar ahí: pone su tarjeta UNA vez y Mercado Pago cobra solo cada mes.
- Mercado Pago avisa por webhook (/api/mercadopago). El aviso nunca se cree a ciegas: se revisa la firma y luego se le
  pregunta a Mercado Pago cómo está esa suscripción y qué cobros pasaron.
- Si un cobro falla, Mercado Pago reintenta (hasta 4 veces en unos 10 días). Esos días son de gracia: Ónix sigue
  normal y se le avisa por correo. Si al final no pasó, su Ónix queda limitada (ve lo suyo, pero no piensa).
- Cancelar: se cancela en Mercado Pago y se queda con su plan hasta el día que ya pagó.

Las llaves de Mercado Pago (access token y secreto del webhook) viven en /opt/onix/secretos/mercadopago.json y nunca
salen en el log ni en una página. Los precios, los topes y si ya se cobra viven en /opt/onix/planes.json (no es
secreto): mientras "cobrar" sea false nadie queda limitado (la beta sigue igual).
"""
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.mercadopago.com"
DIA = 86400
MES = 30 * DIA

# precio en pesos (con IVA) y cuánto de Claude incluye al mes (dólares de la API de GAMZ, nube + compus)
PLANES = {
    "estudiante": {"nombre": "Estudiante", "precio": 199, "tope_usd": 5.0, "compus": 2, "dispositivos": 3,
                   "incluye": "Clases, entregas, notas, hasta 2 compus y la app en 3 dispositivos, con el uso de un mes "
                              "normal de escuela"},
    "pro": {"nombre": "Pro", "precio": 399, "tope_usd": 12.0, "compus": 4, "dispositivos": 5,
            "incluye": "Todo lo de Estudiante, hasta 4 compus, la app en 5 dispositivos y más del doble de uso al mes, "
                       "para proyectos de video y tareas largas"},
}
AJUSTES = {
    "cobrar": False,            # false: beta, nadie queda limitado por no pagar
    "cobrar_desde": "",         # "2026-12-01": la prueba de quien ya tenía cuenta cuenta desde ese día
    "prueba_dias": 7,           # cuentas sin suscripción: días para probar antes de quedar limitadas
    "gracia_dias": 10,          # un cobro que falló: días de reintentos antes de limitar
    "tope_libre_usd": None,     # en la beta (cobrar false) o cortesía: tope por persona (None = sin tope)
    "probar_con": [],           # correos que ya ven los planes aunque cobrar sea false (para probar con Mercado Pago)
    "correo_pago_prueba": "",   # con las credenciales de prueba: el correo del comprador de prueba (solo para probar_con)
    "compus_libre": 4,          # en la beta (cobrar false) y con cortesía: cuántas compus (como Pro)
    "dispositivos_libre": 5,    # igual: en cuántos dispositivos puede tener la app abierta (cel, iPad, navegador)
}
ESTADOS_SIN_LIMITE = ("dueno", "libre", "cortesia", "activa", "cancelada", "gracia", "prueba")


def ajustes(base):
    """planes.json (si existe) encima de lo de aquí: precios, topes y si ya se cobra."""
    a, planes = dict(AJUSTES), {k: dict(v) for k, v in PLANES.items()}
    try:
        d = json.loads((Path(base) / "planes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    for k in AJUSTES:
        if k in d:
            a[k] = d[k]
    for pid, p in (d.get("planes") or {}).items():
        if pid in planes and isinstance(p, dict):
            planes[pid].update({k: v for k, v in p.items() if k in ("nombre", "precio", "tope_usd", "incluye", "compus")})
    a["planes"] = planes
    return a


def _fecha(texto):
    """'2026-12-01' o '2026-12-01T10:00:00.000-04:00' -> timestamp (0 si no se entiende)."""
    from datetime import datetime
    t = str(texto or "").strip()
    if not t:
        return 0
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()
    except ValueError:
        try:
            return datetime.strptime(t[:10], "%Y-%m-%d").timestamp()
        except ValueError:
            return 0


# ------------------------------------------------------------------ el estado de una cuenta
def estado_de(cobro, creada, aj, ahora=None, dueno=False):
    """Qué plan tiene una cuenta y si su Ónix queda limitada. cobro: la fila de la tabla cobros (o None).
    Regresa {estado, plan, nombre, tope_usd, hasta, limitada, texto, compus, dispositivos}. compus: cuántas compus
    deja conectar; dispositivos: en cuántos puede tener la app abierta (None = sin límite: la tuya)."""
    e = _estado_de(cobro, creada, aj, ahora, dueno)
    planes = aj["planes"]
    estudiante = planes.get("estudiante") or {}
    if e["estado"] == "dueno":
        e["compus"] = e["dispositivos"] = None
    elif e["estado"] in ("cortesia", "libre"):
        e["compus"] = int(aj.get("compus_libre") or 4)
        e["dispositivos"] = int(aj.get("dispositivos_libre") or 5)
    elif e.get("plan") in planes:
        e["compus"] = int(planes[e["plan"]].get("compus") or 2)
        e["dispositivos"] = int(planes[e["plan"]].get("dispositivos") or 3)
    else:                                   # prueba, sin plan o en pausa: lo de Estudiante
        e["compus"] = int(estudiante.get("compus") or 2)
        e["dispositivos"] = int(estudiante.get("dispositivos") or 3)
    return e


def _estado_de(cobro, creada, aj, ahora=None, dueno=False):
    ahora = ahora or time.time()
    cobro = cobro or {}
    planes = aj["planes"]
    plan = cobro.get("plan") or ""
    base = {"plan": plan, "nombre": (planes.get(plan) or {}).get("nombre") or "", "tope_usd": None, "hasta": 0,
            "limitada": False}
    if dueno:
        return {**base, "estado": "dueno", "texto": "Tu Ónix (sin plan ni tope)"}
    if cobro.get("suspendida"):
        return {**base, "estado": "suspendida", "limitada": True,
                "texto": f"Tu acceso a Ónix está en pausa. Si crees que es un error, escribe a hola@onixpin.com"}
    pagado = float(cobro.get("pagado_hasta") or 0)
    if plan == "cortesia":
        if not pagado or pagado > ahora:      # cortesía sin fecha, o todavía vigente
            return {**base, "estado": "cortesia", "nombre": "Cortesía", "tope_usd": aj.get("tope_libre_usd"),
                    "hasta": pagado, "texto": (f"Cortesía sin costo hasta el {dia(pagado)}" if pagado else
                                               "Invitación de cortesía, sin costo")}
        plan, base = "", {**base, "plan": "", "nombre": ""}      # se acabó la cortesía: como si no tuviera plan
    gracia = float(aj.get("gracia_dias") or 10) * DIA
    tope = (planes.get(plan) or {}).get("tope_usd")
    mp = cobro.get("estado_mp") or ""
    if plan in planes and pagado > ahora:
        if mp == "cancelled":
            return {**base, "estado": "cancelada", "tope_usd": tope, "hasta": pagado,
                    "texto": f"Cancelada. Sigues con tu plan hasta el {dia(pagado)}"}
        return {**base, "estado": "activa", "tope_usd": tope, "hasta": pagado,
                "texto": f"Activa. El siguiente cobro es alrededor del {dia(pagado)}"}
    alta = float(cobro.get("creada") or 0)
    if plan in planes and mp == "authorized" and not pagado and ahora < alta + 2 * DIA:
        # acaba de suscribirse y Mercado Pago todavía no enlista el primer cobro: se le da su plan mientras llega
        return {**base, "estado": "activa", "tope_usd": tope, "hasta": alta + 2 * DIA,
                "texto": "Activa. Mercado Pago está terminando de confirmar tu primer pago"}
    if plan in planes and mp == "authorized" and pagado and ahora < pagado + gracia:
        return {**base, "estado": "gracia", "tope_usd": tope, "hasta": pagado + gracia,
                "texto": "Tu último pago no pasó. Mercado Pago lo vuelve a intentar; revisa tu tarjeta"}
    if not aj.get("cobrar"):
        return {**base, "estado": "libre", "nombre": base["nombre"] or "Beta", "tope_usd": aj.get("tope_libre_usd"),
                "texto": "Acceso por invitación, sin costo mientras Ónix está en beta"}
    inicio = max(float(creada or 0), _fecha(aj.get("cobrar_desde")))
    fin_prueba = inicio + float(aj.get("prueba_dias") or 0) * DIA
    if ahora < fin_prueba:
        return {**base, "estado": "prueba", "tope_usd": (planes.get("estudiante") or {}).get("tope_usd"),
                "hasta": fin_prueba, "texto": f"Prueba gratis hasta el {dia(fin_prueba)}"}
    return {**base, "estado": "limitada", "limitada": True,
            "texto": "Sin plan activo: tu Ónix guarda todo, pero no puede pensar hasta que escojas un plan"}


MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def dia(t):
    lt = time.localtime(t)
    return f"{lt.tm_mday} de {MESES[lt.tm_mon - 1]}"


def pagado_hasta(preapproval, pagos):
    """Hasta cuándo está pagado: el último cobro aprobado más un mes (y un día de colchón). pagos: los
    authorized_payments de esa suscripción. Si no hay ninguno aprobado, 0."""
    ultimo = 0
    for p in pagos or []:
        pago = p.get("payment") if isinstance(p.get("payment"), dict) else {}
        if (pago.get("status") or "") == "approved":
            ultimo = max(ultimo, _fecha(p.get("debit_date")) or _fecha(p.get("date_created")))
    if not ultimo:
        res = (preapproval or {}).get("summarized") or {}
        if int(res.get("charged_quantity") or 0) > 0:
            ultimo = _fecha(res.get("last_charged_date"))
    return ultimo + MES + DIA if ultimo else 0


# ------------------------------------------------------------------ la firma del webhook
def firma_ok(secreto, x_signature, x_request_id, data_id, ahora=None, ventana=600):
    """Mercado Pago firma cada aviso: x-signature = «ts=…,v1=…», v1 = HMAC-SHA256 del texto
    «id:<data.id>;request-id:<x-request-id>;ts:<ts>;» con el secreto del webhook. Sin secreto, nada pasa."""
    if not secreto or not x_signature:
        return False
    partes = dict(p.strip().split("=", 1) for p in str(x_signature).split(",") if "=" in p)
    ts, v1 = partes.get("ts") or "", partes.get("v1") or ""
    if not ts or not v1:
        return False
    try:                                   # el ts viene en milisegundos o en segundos
        t = int(ts) / (1000 if len(ts) > 11 else 1)
    except ValueError:
        return False
    if abs((ahora or time.time()) - t) > ventana:
        return False
    did = str(data_id or "")
    did = did.lower() if did.isalnum() else did
    texto = f"id:{did};" + (f"request-id:{x_request_id};" if x_request_id else "") + f"ts:{ts};"
    esperada = hmac.new(secreto.encode(), texto.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada, v1)


# ------------------------------------------------------------------ la API de Mercado Pago
class Error(Exception):
    pass


def _pedir(token, metodo, ruta, datos=None, espera=20):
    if not token:
        raise Error("Falta configurar Mercado Pago")
    h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "OnixPortal/1"}
    if metodo == "POST":
        h["X-Idempotency-Key"] = hashlib.sha256(json.dumps(datos, sort_keys=True).encode() + str(int(time.time() // 60)).encode()).hexdigest()
    req = urllib.request.Request(API + ruta, json.dumps(datos).encode() if datos is not None else None, h, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            j = json.loads(e.read() or b"{}")
        except ValueError:
            j = {}
        err = Error(f"Mercado Pago contestó {e.code}: {str(j.get('message') or j.get('error') or '')[:160]}")
        err.codigo = e.code
        raise err from None
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Error(f"No se pudo hablar con Mercado Pago ({e.__class__.__name__})") from None


def _inicio(inicio):
    """start_date de Mercado Pago (el primer cobro), solo si es más de una hora en el futuro."""
    if not inicio or inicio < time.time() + 3600:
        return {}
    lt = time.localtime(inicio)
    off = -(time.altzone if lt.tm_isdst > 0 else time.timezone)
    signo, off = ("+" if off >= 0 else "-"), abs(off)
    return {"start_date": time.strftime("%Y-%m-%dT%H:%M:%S.000", lt) + f"{signo}{off // 3600:02d}:{off % 3600 // 60:02d}"}


def crear(token, cuenta_id, correo_pago, plan, aj, volver, inicio=0):
    """Una suscripción pendiente: regresa (id, link para pagar). correo_pago: el de su cuenta de Mercado Pago.
    inicio: el primer cobro (si todavía tiene cortesía, el día que se le acaba)."""
    p = aj["planes"][plan]
    d = _pedir(token, "POST", "/preapproval", {
        "reason": f"Ónix {p['nombre']}",
        "external_reference": f"{cuenta_id}|{plan}",
        "payer_email": correo_pago,
        "auto_recurring": {"frequency": 1, "frequency_type": "months",
                           "transaction_amount": float(p["precio"]), "currency_id": "MXN", **_inicio(inicio)},
        "back_url": volver,
        "status": "pending",
    })
    if not d.get("id") or not d.get("init_point"):
        raise Error("Mercado Pago no regresó el link para pagar")
    return d["id"], d["init_point"]


def consultar(token, mp_id):
    """(preapproval, pagos aprobados o no) de una suscripción."""
    mp_id = urllib.parse.quote(str(mp_id), safe="")
    pre = _pedir(token, "GET", f"/preapproval/{mp_id}")
    try:
        pagos = _pedir(token, "GET", f"/authorized_payments/search?preapproval_id={mp_id}").get("results") or []
    except Error:
        pagos = []
    return pre, pagos


def de_pago_autorizado(token, pago_id):
    """El id de la suscripción de un cobro (el aviso subscription_authorized_payment trae el del cobro)."""
    return str(_pedir(token, "GET", f"/authorized_payments/{urllib.parse.quote(str(pago_id), safe='')}").get("preapproval_id") or "")


def cancelar(token, mp_id):
    return _pedir(token, "PUT", f"/preapproval/{urllib.parse.quote(str(mp_id), safe='')}", {"status": "cancelled"})


def cambiar(token, mp_id, cuenta_id, plan, aj):
    """Cambia de plan una suscripción activa: el monto nuevo se cobra desde el siguiente mes."""
    p = aj["planes"][plan]
    return _pedir(token, "PUT", f"/preapproval/{urllib.parse.quote(str(mp_id), safe='')}", {
        "reason": f"Ónix {p['nombre']}",
        "external_reference": f"{cuenta_id}|{plan}",
        "auto_recurring": {"transaction_amount": float(p["precio"]), "currency_id": "MXN"},
    })


def crear_con_tarjeta(token, cuenta_id, correo, plan, aj, card_token, volver, inicio=0):
    """La suscripción ya autorizada con la tarjeta que puso en nuestra página (el Card Payment Brick de Mercado Pago la
    convierte en card_token en su navegador: la tarjeta nunca pasa por aquí). El primer cobro sale en cerca de una hora y
    Mercado Pago hace antes un cargo mínimo para validar la tarjeta, que devuelve. Regresa (id, status)."""
    p = aj["planes"][plan]
    d = _pedir(token, "POST", "/preapproval", {
        "reason": f"Ónix {p['nombre']}",
        "external_reference": f"{cuenta_id}|{plan}",
        "payer_email": correo,
        "auto_recurring": {"frequency": 1, "frequency_type": "months",
                           "transaction_amount": float(p["precio"]), "currency_id": "MXN", **_inicio(inicio)},
        "back_url": volver,
        "card_token_id": card_token,
        "status": "authorized",
    })
    if not d.get("id"):
        raise Error("Mercado Pago no regresó la suscripción")
    return str(d["id"]), str(d.get("status") or "")


def cambiar_tarjeta(token, mp_id, card_token):
    """La tarjeta nueva de una suscripción (el card_token lo arma el formulario de Mercado Pago en su navegador)."""
    return _pedir(token, "PUT", f"/preapproval/{urllib.parse.quote(str(mp_id), safe='')}", {"card_token_id": card_token})


ESTADOS_PAGO = {"approved": "Pagado", "rejected": "No pasó", "pending": "Pendiente", "in_process": "En revisión",
                "refunded": "Devuelto", "cancelled": "Cancelado", "charged_back": "Contracargo"}


def resumen_pagos(pagos, cuantos=12):
    """Los cobros de una suscripción, del más nuevo al más viejo: [{id, t, monto, estado, texto}]."""
    salida = []
    for p in pagos or []:
        pago = p.get("payment") if isinstance(p.get("payment"), dict) else {}
        est = str(pago.get("status") or p.get("status") or "")
        t = _fecha(p.get("debit_date")) or _fecha(p.get("date_created"))
        try:
            monto = float(p.get("transaction_amount") or 0)
        except (TypeError, ValueError):
            monto = 0.0
        if not t:
            continue
        salida.append({"id": str(p.get("id") or "")[:40], "t": t, "monto": monto, "estado": est,
                       "texto": ESTADOS_PAGO.get(est, "Programado" if est in ("scheduled", "") else est)})
    salida.sort(key=lambda x: -x["t"])
    return salida[:cuantos]


MARCAS = {"visa": "Visa", "master": "Mastercard", "amex": "American Express", "debvisa": "Visa débito",
          "debmaster": "Mastercard débito", "carnet": "Carnet"}


def texto_tarjeta(marca, ultimos):
    nombre = MARCAS.get(str(marca or "").lower(), str(marca or "").capitalize() if marca else "Tarjeta")
    ultimos = "".join(ch for ch in str(ultimos or "") if ch.isdigit())[-4:]
    return f"{nombre} terminación {ultimos}" if len(ultimos) == 4 else nombre
