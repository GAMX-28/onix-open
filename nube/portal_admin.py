"""Tus suscriptores (solo la Ónix de Alex): quién tiene Ónix, con qué plan y hasta cuándo, quién espera invitación, y
lo que haces con eso desde la app (aceptar, denegar, invitar, dar tiempo, quitarlo, pausar el acceso, cancelar el cobro).

POST /api/admin, firmado por la Ónix del dueño («llave|slug|ts», el slug tiene que ser el de "dueno" en clientes.json).
Todo lo que cambia algo pide {"seguro": true} y el correo de la persona (que tiene que coincidir); la app además lo
pregunta dos veces y pide Face ID. Cada firma sirve una sola vez.
"""
import logging
import re
import time

import cobros as CB
import portal_cobros as PCB

log = logging.getLogger("onix-portal")
DIA = 86400
CORREO_OK = re.compile(r"^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}$", re.I)
_firmas_usadas = {}
DIAS_OK = (-1, 7, 14, 30, 60, 90, 180, 365)       # -1 = sin fecha


def preparar(P):
    with P.con() as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(solicitudes)").fetchall()}
        for col, tipo in (("denegada", "REAL"), ("regalo_dias", "INTEGER"), ("por", "TEXT")):
            if col not in cols:
                c.execute(f"ALTER TABLE solicitudes ADD COLUMN {col} {tipo}")   # sql-seguro: de la tupla fija
        # Pagos por fuera (en la beta el dinero se maneja aparte): solo para llevar la cuenta. Cada pago puede darle
        # tiempo de acceso y llevar la comisión de quien lo recomendó.
        c.execute("""CREATE TABLE IF NOT EXISTS pagos_fuera (id TEXT PRIMARY KEY, cuenta TEXT, monto REAL, fecha REAL,
                     dias INTEGER, nota TEXT, referido TEXT, comision REAL, comision_pagada REAL, creado REAL)""")
        # quién recomendó a cada quien: otra cuenta (su id) o alguien sin cuenta (solo su nombre), y su porcentaje
        c.execute("""CREATE TABLE IF NOT EXISTS referidos (cuenta TEXT PRIMARY KEY, por_cuenta TEXT, por_nombre TEXT,
                     pct REAL, t REAL)""")


def _firma_del_dueno(h, P):
    slug = str(h.headers.get("X-Onix-Slug") or "")[:40]
    dueno = (P.registro().get("dueno") or {}).get("slug") or ""
    firma = str(h.headers.get("X-Onix-Firma") or "")
    if not (slug and dueno and slug == dueno):
        return False
    if not P.PL._firma_onix_ok(P, slug, h.headers.get("X-Onix-Ts"), firma):
        return False
    ahora = time.time()
    for f in [f for f, t in _firmas_usadas.items() if t < ahora]:
        _firmas_usadas.pop(f, None)
    if firma in _firmas_usadas:                     # la misma petición dos veces (un reintento, o alguien que la copió)
        return False
    _firmas_usadas[firma] = ahora + 300
    return True


# ------------------------------------------------------------------ lo que se ve
def _dias_quedan(hasta, ahora):
    return max(0, int((hasta - ahora + DIA - 1) // DIA)) if hasta else None


def lista(P):
    ahora = time.time()
    a = PCB.aj(P)
    dueno = (P.registro().get("dueno") or {}).get("slug") or ""
    with P.con() as c:
        cuentas = [dict(r) for r in c.execute("SELECT * FROM cuentas ORDER BY creada DESC").fetchall()]
        sols = [dict(r) for r in c.execute("SELECT * FROM solicitudes ORDER BY t DESC").fetchall()]
    correos_con_cuenta = {(x.get("correo") or "").lower() for x in cuentas}
    gente, pagando, ingreso = [], 0, 0.0
    cuenta_estados = {}
    for cu in cuentas:
        e = PCB.estado(P, cu, ahora)
        f = PCB.fila(P, cu["id"]) or {}
        es_dueno = bool(dueno and cu.get("slug") == dueno)
        mp_activa = f.get("estado_mp") == "authorized" and bool(f.get("mp_id"))
        if e["estado"] in ("activa", "gracia") and mp_activa:
            pagando += 1
            ingreso += float((a["planes"].get(e.get("plan") or f.get("plan") or "") or {}).get("precio") or 0)
        cuenta_estados[e["estado"]] = cuenta_estados.get(e["estado"], 0) + 1
        gasto = float(f.get("gasto_usd") or 0) if f.get("gasto_t") and ahora - float(f["gasto_t"]) < 3 * DIA else None
        gente.append({
            "id": cu["id"], "nombre": cu.get("nombre") or "", "correo": cu.get("correo") or "",
            "direccion": cu.get("slug") or "", "con_onix": bool(cu.get("slug")), "creada": cu.get("creada") or 0,
            "estado": e["estado"], "texto": e.get("texto") or "", "plan": e.get("nombre") or "",
            "hasta": e.get("hasta") or 0, "dias_quedan": _dias_quedan(e.get("hasta") or 0, ahora),
            "limitada": bool(e.get("limitada")), "cobro_activo": mp_activa, "dueno": es_dueno,
            "gasto_usd": gasto, "tope_usd": e.get("tope_usd"), "baja": bool(cu.get("baja")),
        })
    _pagos_y_referidos(P, gente, ahora)
    esperando, invitados, denegadas = [], [], []
    for s in sols:
        correo = (s.get("correo") or "").lower()
        if correo in correos_con_cuenta:
            continue
        x = {"correo": correo, "nombre": s.get("nombre") or "", "uso": P.USOS.get(s.get("uso") or "", s.get("uso") or ""),
             "nota": s.get("nota") or "", "t": s.get("t") or 0, "regalo_dias": s.get("regalo_dias"),
             "por_ti": s.get("por") == "dueno"}
        if s.get("denegada"):
            if ahora - float(s["denegada"]) < 60 * DIA:
                denegadas.append({**x, "denegada": s["denegada"]})
        elif s.get("invitado"):
            invitados.append({**x, "invitado": s["invitado"], "quitable": True})
        else:
            esperando.append(x)
    ya = {i["correo"] for i in invitados}
    for correo in P.secreto("invitados.json").get("correos") or []:     # los que invitaste con clientes.py
        correo = str(correo).strip().lower()
        if correo and correo not in correos_con_cuenta and correo not in ya:
            invitados.append({"correo": correo, "nombre": "", "uso": "", "nota": "", "t": 0, "invitado": 0,
                              "quitable": False, "regalo_dias": None, "por_ti": True})
    esperando.sort(key=lambda x: x["t"])                                 # el que lleva más tiempo esperando, primero
    fuera = _resumen_fuera(gente, ahora)
    return {
        "ok": True, "gente": gente, "esperando": esperando, "invitados": invitados, "denegadas": denegadas,
        "resumen": {"con_onix": sum(1 for g in gente if g["con_onix"] and not g["dueno"]), "pagando": pagando,
                    "ingreso_mes": round(ingreso, 2), "estados": cuenta_estados, "esperando": len(esperando),
                    "cobrando": bool(a.get("cobrar")), "mercadopago": PCB.listo(P),
                    "planes": {k: {"nombre": v["nombre"], "precio": v["precio"]} for k, v in a["planes"].items()},
                    **fuera["resumen"]},
        "referidores": fuera["referidores"],
        "dias": list(DIAS_OK), "dias_pago": list(DIAS_PAGO),
    }


# ------------------------------------------------------------------ pagos por fuera y referidos
DIAS_PAGO = (0, 30, 60, 90, 180, 365)              # cuánto tiempo cubre un pago (0 = solo se apunta)
PCT_OK = (0, 5, 10, 15, 20, 25, 30, 40, 50)


def _inicio_mes(ahora):
    t = time.localtime(ahora)
    return time.mktime((t.tm_year, t.tm_mon, 1, 0, 0, 0, 0, 0, -1))


def _pagos_y_referidos(P, gente, ahora):
    """A cada persona: sus pagos por fuera (el más nuevo primero), cuánto lleva, hasta cuándo cubren y quién la
    recomendó."""
    with P.con() as c:
        pagos = [dict(r) for r in c.execute("SELECT * FROM pagos_fuera ORDER BY fecha DESC, creado DESC").fetchall()]
        refs = {r["cuenta"]: dict(r) for r in c.execute("SELECT * FROM referidos").fetchall()}
    nombres = {g["id"]: (g["nombre"] or g["correo"]) for g in gente}
    por_cuenta = {}
    for p in pagos:
        por_cuenta.setdefault(p["cuenta"], []).append(p)
    for g in gente:
        lista_ = por_cuenta.get(g["id"], [])
        g["pagos"] = [{"id": p["id"], "monto": round(float(p["monto"] or 0), 2), "fecha": p["fecha"] or 0,
                       "dias": int(p["dias"] or 0), "nota": p["nota"] or "",
                       "referido": nombres.get(p["referido"]) or p["referido"] or "",
                       "comision": round(float(p["comision"] or 0), 2), "comision_pagada": p["comision_pagada"] or 0}
                      for p in lista_]
        g["total_pagado"] = round(sum(x["monto"] for x in g["pagos"]), 2)
        g["ultimo_pago"] = g["pagos"][0]["fecha"] if g["pagos"] else 0
        # hasta cuándo cubre lo que ha pagado (los pagos se encadenan uno tras otro)
        hasta = 0.0
        for p in sorted(lista_, key=lambda x: (x["fecha"] or 0)):
            if int(p["dias"] or 0) > 0:
                hasta = max(hasta, float(p["fecha"] or 0)) + int(p["dias"]) * DIA
        g["pagado_fuera_hasta"] = hasta
        g["pago_fuera_vigente"] = bool(hasta and hasta > ahora)
        r = refs.get(g["id"])
        g["referido"] = ({"por_cuenta": r.get("por_cuenta") or "", "nombre": nombres.get(r.get("por_cuenta")) or r.get("por_nombre") or "",
                          "pct": float(r.get("pct") or 0)} if r else None)


def _resumen_fuera(gente, ahora):
    mes = _inicio_mes(ahora)
    pagos = [p for g in gente for p in g.get("pagos") or []]
    ref = {}
    for g in gente:
        for p in g.get("pagos") or []:
            if p["comision"] and p["referido"]:
                x = ref.setdefault(p["referido"], {"nombre": p["referido"], "por_pagar": 0.0, "pagado": 0.0, "referidos": set()})
                x["pagado" if p["comision_pagada"] else "por_pagar"] += p["comision"]
                x["referidos"].add(g["id"])
        if g.get("referido") and g["referido"]["nombre"]:
            x = ref.setdefault(g["referido"]["nombre"], {"nombre": g["referido"]["nombre"], "por_pagar": 0.0, "pagado": 0.0,
                                                         "referidos": set()})
            x["referidos"].add(g["id"])
    referidores = sorted(({"nombre": v["nombre"], "por_pagar": round(v["por_pagar"], 2), "pagado": round(v["pagado"], 2),
                           "referidos": len(v["referidos"])} for v in ref.values()),
                         key=lambda x: (-x["por_pagar"], x["nombre"].lower()))
    return {"resumen": {"fuera_mes": round(sum(p["monto"] for p in pagos if p["fecha"] >= mes), 2),
                        "fuera_total": round(sum(p["monto"] for p in pagos), 2),
                        "comisiones_por_pagar": round(sum(r["por_pagar"] for r in referidores), 2),
                        "pagos_mes": sum(1 for p in pagos if p["fecha"] >= mes)},
            "referidores": referidores}


def _monto(x, tope=1_000_000):
    try:
        n = round(float(str(x).replace(",", "").replace("$", "").strip()), 2)
    except (TypeError, ValueError):
        return None
    return n if 0 <= n <= tope else None


def _fecha(x, ahora):
    """«2026-11-26» o un número (epoch). Sin nada: hoy. No se aceptan fechas de más de un año atrás ni del futuro."""
    if x in (None, ""):
        return ahora
    try:
        if isinstance(x, (int, float)) or str(x).replace(".", "").isdigit():
            t = float(x)
        else:
            y, m, d_ = (int(v) for v in str(x)[:10].split("-"))
            t = time.mktime((y, m, d_, 12, 0, 0, 0, 0, -1))
    except (TypeError, ValueError):
        return None
    return t if ahora - 400 * DIA <= t <= ahora + 2 * DIA else None


def _registrar_pago(P, cu, f, d, quien):
    import secrets as _s
    ahora = time.time()
    monto = _monto(d.get("monto"))
    if monto is None or monto <= 0:
        return "Pon cuánto pagó (un número mayor a 0).", 400
    try:
        dias = int(d.get("dias") or 0)
    except (TypeError, ValueError):
        dias = -9
    if dias not in DIAS_PAGO:
        return "Ese tiempo no se puede.", 400
    fecha = _fecha(d.get("fecha"), ahora)
    if fecha is None:
        return "Esa fecha no se puede (máximo un año atrás).", 400
    nota = re.sub(r"[\x00-\x1f<>]", "", str(d.get("nota") or "")).strip()[:120]
    comision = _monto(d.get("comision") or 0, tope=monto)
    if comision is None:
        return "La comisión no puede ser mayor a lo que pagó.", 400
    with P.con() as c:
        r = c.execute("SELECT * FROM referidos WHERE cuenta = ?", (cu["id"],)).fetchone()
    referido = (r["por_cuenta"] or r["por_nombre"]) if r else ""
    if comision and not referido:
        return f"{quien} no tiene referido: primero pon quién lo recomendó.", 400
    with P._candado, P.con() as c:
        c.execute("INSERT INTO pagos_fuera (id, cuenta, monto, fecha, dias, nota, referido, comision, comision_pagada, "
                  "creado) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)",
                  (_s.token_hex(8), cu["id"], monto, fecha, dias, nota, referido if comision else "", comision or 0, ahora))
    texto = f"Apunté ${monto:,.0f} de {quien}."
    if dias > 0:                                   # le da ese tiempo de acceso, encadenado a lo que ya tenía
        antes = float(f.get("pagado_hasta") or 0)
        if f.get("estado_mp") == "authorized" and antes > ahora:
            texto += " Paga también con Mercado Pago, así que su acceso no lo toqué."
        elif f.get("plan") == "cortesia" and not antes:
            texto += " Ya tenía acceso sin fecha de fin, así que no le cambié nada."
        else:
            inicio = max(antes if (f.get("plan") == "cortesia" and antes > ahora) else 0, fecha)
            hasta = inicio + dias * DIA
            if hasta > ahora:
                PCB._guardar(P, cu["id"], plan="cortesia", pagado_hasta=hasta)
                texto += f" Tiene acceso hasta el {CB.dia(hasta)}."
            else:
                texto += " Ese periodo ya pasó, así que solo lo apunté."
    if comision:
        texto += f" Comisión de ${comision:,.0f} por pagar."
    return texto, 200


def _poner_referido(P, cu, d, quien):
    por_cuenta = str(d.get("por_cuenta") or "")[:80]
    por_nombre = re.sub(r"[\x00-\x1f<>]", "", str(d.get("por_nombre") or "")).strip()[:60]
    try:
        pct = float(d.get("pct") or 0)
    except (TypeError, ValueError):
        pct = -1
    if pct not in PCT_OK:
        return "Ese porcentaje no se puede.", 400
    if not por_cuenta and not por_nombre:
        with P._candado, P.con() as c:
            c.execute("DELETE FROM referidos WHERE cuenta = ?", (cu["id"],))
        return f"{quien} ya no tiene referido.", 200
    if por_cuenta:
        if por_cuenta == cu["id"]:
            return "Nadie se puede recomendar a sí mismo.", 400
        otro = P.cuenta_por_id(por_cuenta)
        if not otro:
            return "Esa cuenta no aparece. Recarga la lista.", 404
        por_nombre = otro.get("nombre") or otro.get("correo") or ""
    with P._candado, P.con() as c:
        c.execute("INSERT OR REPLACE INTO referidos (cuenta, por_cuenta, por_nombre, pct, t) VALUES (?, ?, ?, ?, ?)",
                  (cu["id"], por_cuenta or None, por_nombre, pct, time.time()))
    return f"{quien} viene recomendado por {por_nombre}" + (f", con {pct:g}% de comisión." if pct else ", sin comisión."), 200


def _pago_de(P, cu, d):
    pid = str(d.get("pago") or "")[:40]
    with P.con() as c:
        r = c.execute("SELECT * FROM pagos_fuera WHERE id = ? AND cuenta = ?", (pid, cu["id"])).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------------ los correos
def _correo(P, para, asunto, titulo, parrafos, boton=None):
    try:
        return bool(P.mandar_aviso(para, asunto, titulo, parrafos, boton,
                                   por_que="Te llegó porque pediste invitación a Ónix o tienes una cuenta con este correo."))
    except Exception as e:
        log.warning("Correo de suscriptores (%s): %s", asunto, e.__class__.__name__)
        return False


def _hola(nombre):
    n = (nombre or "").strip().split(" ")[0]
    return f"Hola {n}," if n else "Hola,"


def _tiempo_txt(dias):
    if dias is None or dias == 0:
        return ""
    if dias < 0:
        return "sin costo y sin fecha de fin"
    return f"sin costo por {dias} días" if dias not in (30, 60, 90, 180, 365) else \
        {30: "sin costo por un mes", 60: "sin costo por dos meses", 90: "sin costo por tres meses",
         180: "sin costo por seis meses", 365: "sin costo por un año"}[dias]


def _mandar_invitacion(P, correo, nombre, dias):
    url = P.url_portal().rstrip("/") + "/registro"
    extra = _tiempo_txt(dias)
    return _correo(P, correo, "Ya tienes tu invitación a Ónix", "Ya tienes tu invitación", [
        _hola(nombre),
        "Ya puedes crear tu cuenta de Ónix. Entra con este mismo correo." + (f" Tu Ónix va {extra}." if extra else ""),
        "También puedes entrar con Google o Apple, siempre que sea con este correo."], ("Crear mi cuenta", url))


# ------------------------------------------------------------------ lo que haces
def _cuenta(P, d):
    cid = str(d.get("id") or "")[:80]
    cu = P.cuenta_por_id(cid) if cid else None
    if not cu or (cu.get("correo") or "").lower() != str(d.get("correo") or "").strip().lower():
        return None, "Esa cuenta no aparece (o el correo no coincide). Recarga la lista."
    dueno = (P.registro().get("dueno") or {}).get("slug") or ""
    if dueno and cu.get("slug") == dueno:
        return None, "Esa es tu cuenta: a ti no se te cobra ni se te limita."
    return cu, ""


def _dias(d):
    try:
        n = int(d.get("dias"))
    except (TypeError, ValueError):
        return None
    return n if n in DIAS_OK else None


def _solicitud(P, correo):
    with P.con() as c:
        r = c.execute("SELECT * FROM solicitudes WHERE lower(correo) = ?", (correo,)).fetchone()
    return dict(r) if r else None


def _tiene_cuenta(P, correo):
    with P.con() as c:
        return bool(c.execute("SELECT 1 FROM cuentas WHERE lower(correo) = ?", (correo,)).fetchone())


def hacer(P, d):
    """Regresa (texto para la app, código). Solo se llama ya con la firma del dueño y {"seguro": true}."""
    acc = str(d.get("accion") or "")
    correo = str(d.get("correo") or "").strip().lower()

    if acc in ("aceptar", "denegar", "invitar", "quitar_invitacion", "reenviar"):
        if not CORREO_OK.match(correo):
            return "Ese correo no se ve bien.", 400
        s = _solicitud(P, correo)
        if acc == "invitar":
            dias = _dias(d) if d.get("dias") not in (None, "", 0, "0") else 0
            if dias is None:
                return "Ese tiempo no se puede.", 400
            nombre = re.sub(r"[\x00-\x1f<>]", "", str(d.get("nombre") or "")).strip()[:60]
            if _tiene_cuenta(P, correo):
                return "Esa persona ya tiene cuenta. Búscala en la lista y dale tiempo desde ahí.", 409
            with P._candado, P.con() as c:
                if s:
                    c.execute("UPDATE solicitudes SET invitado = ?, denegada = NULL, regalo_dias = ?, por = 'dueno', "
                              "nombre = COALESCE(NULLIF(?, ''), nombre) WHERE lower(correo) = ?",
                              (time.time(), dias or None, nombre, correo))
                else:
                    c.execute("INSERT INTO solicitudes (correo, nombre, uso, nota, ip, t, invitado, regalo_dias, por) "
                              "VALUES (?, ?, '', '', '', ?, ?, ?, 'dueno')",
                              (correo, nombre, time.time(), time.time(), dias or None))
            ok = _mandar_invitacion(P, correo, nombre or (s or {}).get("nombre"), dias)
            return (f"{correo} quedó invitado. " + ("Le llegó el correo." if ok else "El correo no salió: avísale tú.")), 200
        if not s:
            return "Esa persona ya no está en la lista. Recarga.", 404
        if acc == "aceptar":
            if s.get("invitado") and not s.get("denegada"):
                return "Ya estaba aceptada.", 200
            dias = _dias(d) if d.get("dias") not in (None, "", 0, "0") else 0
            if dias is None:
                return "Ese tiempo no se puede.", 400
            with P._candado, P.con() as c:
                c.execute("UPDATE solicitudes SET invitado = ?, denegada = NULL, regalo_dias = ? WHERE lower(correo) = ?",
                          (time.time(), dias or None, correo))
            ok = _mandar_invitacion(P, correo, s.get("nombre"), dias)
            return (f"Aceptaste a {s.get('nombre') or correo}. " +
                    ("Le llegó el correo para crear su cuenta." if ok else "El correo no salió: avísale tú.")), 200
        if acc == "denegar":
            if s.get("denegada"):
                return "Ya estaba denegada.", 200
            with P._candado, P.con() as c:
                c.execute("UPDATE solicitudes SET denegada = ?, invitado = NULL, regalo_dias = NULL WHERE lower(correo) = ?",
                          (time.time(), correo))
            ok = _correo(P, correo, "Sobre tu invitación a Ónix", "Por ahora no hay lugar", [
                _hola(s.get("nombre")),
                "Gracias por pedir tu invitación a Ónix. Por ahora no hay acceso disponible: se está abriendo poco a "
                "poco y con lugares contados.",
                f"Tu correo queda guardado. Si se abre un lugar, te llega un correo. Cualquier duda, en {P.CONTACTO}."])
            return (f"Denegaste a {s.get('nombre') or correo}. " +
                    ("Le llegó el correo." if ok else "El correo no salió.")), 200
        if acc == "reenviar":
            if not s.get("invitado") or s.get("denegada"):
                return "Esa persona no está invitada.", 400
            ok = _mandar_invitacion(P, correo, s.get("nombre"), s.get("regalo_dias"))
            return ("La invitación se volvió a mandar." if ok else "El correo no salió."), 200
        if acc == "quitar_invitacion":
            if _tiene_cuenta(P, correo):
                return "Ya creó su cuenta: para quitarle el acceso, usa Pausar acceso.", 409
            with P._candado, P.con() as c:
                c.execute("UPDATE solicitudes SET invitado = NULL, regalo_dias = NULL WHERE lower(correo) = ?", (correo,))
            return f"{correo} ya no tiene invitación. Ya no puede crear cuenta.", 200

    cu, error = _cuenta(P, d)
    if not cu:
        return error, 404
    f = PCB.fila(P, cu["id"]) or {}
    quien = cu.get("nombre") or cu.get("correo")

    if acc == "dar":
        dias = _dias(d)
        if dias is None:
            return "Ese tiempo no se puede.", 400
        ahora = time.time()
        pagando = f.get("estado_mp") == "authorized" and float(f.get("pagado_hasta") or 0) > ahora
        if pagando and dias < 0:
            return (f"{quien} paga con Mercado Pago. Para darle Ónix sin fecha, primero cancela su cobro "
                    "(así no se le sigue cobrando)."), 409
        if pagando:                                                # paga con Mercado Pago: se le recorre la fecha
            hasta = float(f["pagado_hasta"]) + dias * DIA
            PCB._guardar(P, cu["id"], pagado_hasta=hasta)
            texto = f"Le diste {dias} días más a {quien}: su plan va hasta el {CB.dia(hasta)}."
        else:
            antes = float(f.get("pagado_hasta") or 0) if f.get("plan") == "cortesia" else 0
            if dias < 0:
                hasta = 0
            else:
                hasta = max(antes, ahora) + dias * DIA
            PCB._guardar(P, cu["id"], plan="cortesia", pagado_hasta=hasta)
            texto = (f"{quien} tiene Ónix sin costo y sin fecha de fin." if not hasta else
                     f"{quien} tiene Ónix sin costo hasta el {CB.dia(hasta)}.")
        if d.get("avisar", True):
            _correo(P, cu["correo"], "Tienes tiempo de Ónix sin costo", "Te dimos tiempo de Ónix", [
                _hola(cu.get("nombre")),
                (f"Tu Ónix va sin costo hasta el {CB.dia(hasta)}." if hasta else "Tu Ónix va sin costo, sin fecha de fin.")
                + " No tienes que hacer nada."], ("Ver mi cuenta", P.url_portal().rstrip("/") + "/cuenta"))
        return texto, 200

    if acc == "pago":
        return _registrar_pago(P, cu, f, d, quien)

    if acc == "referido":
        return _poner_referido(P, cu, d, quien)

    if acc in ("comision_pagada", "comision_pendiente", "quitar_pago"):
        p = _pago_de(P, cu, d)
        if not p:
            return "Ese pago no aparece. Recarga la lista.", 404
        with P._candado, P.con() as c:
            if acc == "quitar_pago":
                c.execute("DELETE FROM pagos_fuera WHERE id = ?", (p["id"],))
            else:
                c.execute("UPDATE pagos_fuera SET comision_pagada = ? WHERE id = ?",
                          (time.time() if acc == "comision_pagada" else None, p["id"]))
        if acc == "quitar_pago":
            return (f"Quité el pago de ${float(p['monto'] or 0):,.0f} de {quien}. El tiempo de acceso que le dio no se "
                    "le quita; si quieres, usa Quitar cortesía."), 200
        return ("Comisión marcada como pagada." if acc == "comision_pagada" else "Comisión otra vez por pagar."), 200

    if acc == "quitar_tiempo":
        if f.get("plan") != "cortesia":
            return f"{quien} no tiene tiempo de cortesía que quitar.", 400
        PCB._guardar(P, cu["id"], plan="", pagado_hasta=0)
        return f"Le quitaste la cortesía a {quien}. Ahora va como cualquier cuenta sin plan.", 200

    if acc == "cancelar_cobro":
        if not (f.get("mp_id") and f.get("estado_mp") == "authorized"):
            return f"{quien} no tiene un cobro activo.", 400
        try:
            PCB.cancelar_o_ya_no_existe(P, f["mp_id"])
        except CB.Error as e:
            log.warning("Mercado Pago, cancelar desde la app: %s", e)
            return "Mercado Pago no contestó. Inténtalo en un momento.", 502
        return f"Cancelé el cobro de {quien}. Sigue con su plan hasta lo que ya pagó.", 200

    if acc == "suspender":
        if f.get("suspendida"):
            return f"{quien} ya tenía el acceso en pausa.", 200
        texto = f"Pausaste el acceso de {quien}. Su Ónix guarda todo pero ya no piensa."
        if f.get("mp_id") and f.get("estado_mp") == "authorized":     # nunca cobrarle a alguien sin acceso
            try:
                PCB.cancelar_o_ya_no_existe(P, f["mp_id"])
                texto += " También cancelé su cobro en Mercado Pago."
            except CB.Error as e:
                log.warning("Mercado Pago, cancelar al pausar: %s", e)
                return "No pausé nada: Mercado Pago no contestó para cancelar su cobro. Inténtalo en un momento.", 502
        PCB._guardar(P, cu["id"], suspendida=time.time())
        if d.get("avisar", True):
            _correo(P, cu["correo"], "Tu acceso a Ónix está en pausa", "Tu acceso está en pausa", [
                _hola(cu.get("nombre")),
                "Tu Ónix guarda todo lo tuyo (grabaciones, notas y ajustes), pero por ahora no puede pensar.",
                f"Si crees que es un error, escribe a {P.CONTACTO}."])
        return texto, 200

    if acc == "reactivar":
        if not f.get("suspendida"):
            return f"{quien} no tenía el acceso en pausa.", 200
        PCB._guardar(P, cu["id"], suspendida=None)
        if d.get("avisar", True):
            _correo(P, cu["correo"], "Ya puedes usar tu Ónix otra vez", "Tu Ónix ya está de vuelta", [
                _hola(cu.get("nombre")), "Ya puedes usar tu Ónix como siempre. Todo lo tuyo sigue ahí."],
                ("Abrir mi Ónix", P.url_portal().rstrip("/") + "/?ir=1"))
        return f"{quien} ya tiene su acceso de vuelta.", 200

    return "Esa acción no existe.", 400


def api(h, P):
    """POST /api/admin."""
    if not _firma_del_dueno(h, P):
        time.sleep(1)
        return h._json({"ok": False, "error": "Solo tu Ónix puede ver esto."}, 403)
    try:
        d = P.PL._cuerpo(h, P)
    except P._PeticionMala:
        return h._json({"ok": False, "error": "Petición inválida"}, 400)
    acc = str(d.get("accion") or "lista")
    if acc == "lista":
        return h._json(lista(P))
    if d.get("seguro") is not True:
        return h._json({"ok": False, "error": "Falta que lo confirmes."}, 400)
    try:
        texto, cod = hacer(P, d)
    except Exception as e:
        log.exception("Suscriptores, %s: %s", acc[:30], e)
        texto, cod = "Algo falló en el servidor. No se cambió nada más.", 500
    log.info("Suscriptores: %s (%s) -> %s", acc[:30], cod, texto[:120])
    h._json({**lista(P), "ok": cod < 400, "texto": texto, **({"error": texto} if cod >= 400 else {})}, cod)
