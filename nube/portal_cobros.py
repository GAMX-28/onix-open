"""Tu plan en el portal (onixpin.com/cuenta): escoger un plan y pagarlo en Mercado Pago, cancelarlo, el aviso de
Mercado Pago (webhook) y lo que la Ónix de cada cliente pregunta para saber si puede pensar (/api/plan, firmado).
La lógica (planes, estados, la API de Mercado Pago) vive en cobros.py.

Las llaves: /opt/onix/secretos/mercadopago.json {"access_token": "...", "secreto_webhook": "..."}. Se ponen con nano
por ssh y nunca salen en el log ni en una página.
"""
import json
import logging
import re
import threading
import time
import urllib.parse

import cobros as CB

log = logging.getLogger("onix-portal")
REVISAR_CADA = 6 * 3600          # la revisión de todas las suscripciones (por si se perdió un aviso)
_ultimo_aviso_ip = []


def preparar(P):
    with P.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS cobros (cuenta TEXT PRIMARY KEY, plan TEXT, mp_id TEXT, estado_mp TEXT,
                                               pagado_hasta REAL, creada REAL, actualizada REAL, correo_pago TEXT,
                                               avisado TEXT, gasto_usd REAL, gasto_t REAL);
            CREATE INDEX IF NOT EXISTS cobros_mp ON cobros (mp_id);
        """)
        cols = {r[1] for r in c.execute("PRAGMA table_info(cobros)").fetchall()}
        if "suspendida" not in cols:
            c.execute("ALTER TABLE cobros ADD COLUMN suspendida REAL")
        for col, tipo in (("recordatorio", "TEXT"), ("tarjeta", "TEXT"), ("pagos", "TEXT"), ("compus_n", "INTEGER"),
                          ("dispositivos_n", "INTEGER")):
            if col not in cols:
                c.execute(f"ALTER TABLE cobros ADD COLUMN {col} {tipo}")      # sql-seguro: de la tupla fija
        c.executescript("""
            CREATE TABLE IF NOT EXISTS facturacion (cuenta TEXT PRIMARY KEY, rfc TEXT, razon TEXT, regimen TEXT, cp TEXT,
                                                    uso TEXT, actualizada REAL);
            CREATE TABLE IF NOT EXISTS facturas (cuenta TEXT, pago TEXT, t REAL, PRIMARY KEY (cuenta, pago));
        """)


def _llaves(P):
    s = P.secreto("mercadopago.json") or {}
    return str(s.get("access_token") or "").strip(), str(s.get("secreto_webhook") or "").strip()


def llave_publica(P):
    """La public_key de Mercado Pago (no es secreta: va en la página para el formulario de la tarjeta)."""
    k = str((P.secreto("mercadopago.json") or {}).get("public_key") or "").strip()
    return k if re.fullmatch(r"(TEST|APP_USR)-[A-Za-z0-9-]{8,80}", k) else ""


def listo(P):
    return bool(_llaves(P)[0])


def con_tarjeta_aqui(P):
    """¿Se paga con la tarjeta en nuestra página? (si no, se manda al checkout de Mercado Pago)."""
    return listo(P) and bool(llave_publica(P))


def aj(P):
    return CB.ajustes(P.BASE)


def fila(P, cuenta_id):
    with P.con() as c:
        r = c.execute("SELECT * FROM cobros WHERE cuenta = ?", (cuenta_id,)).fetchone()
    return dict(r) if r else None


def _es_dueno(P, cuenta):
    slug = (cuenta or {}).get("slug") or ""
    return bool(slug and (P.registro().get("dueno") or {}).get("slug") == slug)


def _regalo(P, cuenta):
    """Tiempo de cortesía que le diste al invitarla (solicitudes.regalo_dias): se le pone cuando ya tiene cuenta.
    -1 = sin fecha."""
    correo = (cuenta.get("correo") or "").strip().lower()
    if not correo:
        return
    try:
        with P.con() as c:
            r = c.execute("SELECT regalo_dias FROM solicitudes WHERE lower(correo) = ? AND regalo_dias IS NOT NULL",
                          (correo,)).fetchone()
    except Exception:
        return
    if not r or not r[0]:
        return
    f = fila(P, cuenta["id"]) or {}
    dias = int(r[0])
    hasta = 0 if dias < 0 else float(cuenta.get("creada") or time.time()) + dias * CB.DIA
    cur, antes = f.get("plan") or "", float(f.get("pagado_hasta") or 0)
    if not cur or (cur == "cortesia" and antes and (hasta == 0 or hasta > antes)):
        _guardar(P, cuenta["id"], plan="cortesia", pagado_hasta=hasta)
    with P._candado, P.con() as c:
        c.execute("UPDATE solicitudes SET regalo_dias = NULL WHERE lower(correo) = ?", (correo,))


def estado(P, cuenta, ahora=None):
    _regalo(P, cuenta)
    return CB.estado_de(fila(P, cuenta["id"]), cuenta.get("creada"), aj(P), ahora, dueno=_es_dueno(P, cuenta))


def _guardar(P, cuenta_id, **campos):
    campos["actualizada"] = time.time()
    with P._candado, P.con() as c:
        if not c.execute("SELECT 1 FROM cobros WHERE cuenta = ?", (cuenta_id,)).fetchone():
            c.execute("INSERT INTO cobros (cuenta, creada) VALUES (?, ?)", (cuenta_id, time.time()))
        cols = [k for k in campos if k in ("plan", "mp_id", "estado_mp", "pagado_hasta", "actualizada", "correo_pago",
                                            "avisado", "gasto_usd", "gasto_t", "creada", "suspendida", "recordatorio", "tarjeta", "pagos",
                                            "compus_n", "dispositivos_n")]
        c.execute(f"UPDATE cobros SET {', '.join(k + ' = ?' for k in cols)} WHERE cuenta = ?",   # sql-seguro: cols fijas
                  [campos[k] for k in cols] + [cuenta_id])


def _plan_sin_pisar_cortesia(antes, plan, status):
    """Mientras la suscripción nueva no esté autorizada, una cortesía vigente se queda (si abandona el pago o Mercado
    Pago sigue revisando la tarjeta, no pierde su tiempo sin costo)."""
    hasta = float(antes.get("pagado_hasta") or 0)
    if status != "authorized" and antes.get("plan") == "cortesia" and (not hasta or hasta > time.time()):
        return "cortesia"
    return plan


def inicio_cobro(P, cuenta):
    """Si tiene cortesía con fecha que no se ha acabado: ese día (ahí empieza a cobrar el plan que escoja). Si no, 0."""
    f = fila(P, cuenta["id"]) or {}
    hasta = float(f.get("pagado_hasta") or 0)
    return hasta if f.get("plan") == "cortesia" and hasta > time.time() + 3600 else 0


def poner_cortesia(P, cuenta_id, si=True):
    """clientes.py cortesia: sin cobro para esa cuenta (o quitarla)."""
    f = fila(P, cuenta_id) or {}
    if si:
        _guardar(P, cuenta_id, plan="cortesia", pagado_hasta=0)        # sin fecha de fin
    elif f.get("plan") == "cortesia":
        _guardar(P, cuenta_id, plan="")


# ------------------------------------------------------------------ refrescar desde Mercado Pago
def refrescar(P, mp_id):
    """Le pregunta a Mercado Pago cómo está una suscripción y lo guarda. Regresa la cuenta (dict) o None."""
    token, _ = _llaves(P)
    pre, pagos = CB.consultar(token, mp_id)
    ref = str(pre.get("external_reference") or "")
    cuenta_id, _, plan = ref.partition("|")
    with P.con() as c:
        r = c.execute("SELECT * FROM cobros WHERE mp_id = ?", (str(mp_id),)).fetchone()
    if r:
        cuenta_id = r["cuenta"]          # lo que diga la suscripción guardada manda, no la referencia
    cuenta = P.cuenta_por_id(cuenta_id) if cuenta_id else None
    if not cuenta:
        log.warning("Mercado Pago: suscripción %s sin cuenta de Ónix", str(mp_id)[:24])
        return None
    antes = fila(P, cuenta["id"]) or {}
    if antes.get("mp_id") and antes["mp_id"] != str(mp_id) and (antes.get("estado_mp") == "authorized"
                                                                 and pre.get("status") != "authorized"):
        return cuenta                    # una suscripción vieja (pendiente o cancelada) no pisa la que está activa
    plan = plan if plan in aj(P)["planes"] else (antes.get("plan") or "")
    plan = _plan_sin_pisar_cortesia(antes, plan, str(pre.get("status") or ""))
    hasta = max(CB.pagado_hasta(pre, pagos), float(antes.get("pagado_hasta") or 0) if antes.get("mp_id") == str(mp_id) else 0)
    extra = {"pagos": json.dumps(CB.resumen_pagos(pagos))}
    if not antes.get("tarjeta") and pre.get("payment_method_id"):
        extra["tarjeta"] = CB.texto_tarjeta(pre.get("payment_method_id"), "")
    _guardar(P, cuenta["id"], plan=plan, mp_id=str(mp_id), estado_mp=str(pre.get("status") or ""), pagado_hasta=hasta,
             **extra)
    _avisar_si_cambio(P, cuenta)
    return cuenta


def _avisar_si_cambio(P, cuenta):
    """Un correo cuando el estado cambia de algo que le importa: ya quedó, falló un cobro, quedó limitada."""
    e = estado(P, cuenta)
    antes = (fila(P, cuenta["id"]) or {}).get("avisado") or ""
    if e["estado"] == antes:
        return
    _guardar(P, cuenta["id"], avisado=e["estado"])
    cuenta_url = P.url_portal().rstrip("/") + "/cuenta"
    nombre = (cuenta.get("nombre") or "").strip().split(" ")[0]
    hola = f"Hola {nombre}," if nombre else "Hola,"
    # (asunto, título, párrafos, botón): con el mismo marco que los demás correos de Ónix
    textos = {
        "activa": (f"Tu plan {e['nombre']} de {P.NOMBRE} está activo", f"Ya quedó tu plan {e['nombre']}",
                   [hola, (f"Tu plan {e['nombre']} está activo. Mercado Pago te cobra cada mes y te manda cada recibo a "
                           "este correo.") + (f" El siguiente cobro es alrededor del {CB.dia(e['hasta'])}." if e.get("hasta")
                                              else ""),
                    "Lo ves, lo cambias o lo cancelas cuando quieras desde tu cuenta."],
                   ("Ver mi plan", cuenta_url)),
        "gracia": (f"Tu pago de {P.NOMBRE} no pasó", "Tu pago no pasó",
                   [hola, "Mercado Pago no pudo cobrar tu plan. Lo va a volver a intentar en los próximos días: revisa que "
                    "tu tarjeta tenga fondos y no esté vencida.",
                    "Mientras, tu Ónix sigue funcionando normal."],
                   ("Ver mi plan", cuenta_url)),
        "limitada": (f"Tu {P.NOMBRE} quedó en pausa", "Tu Ónix quedó en pausa",
                     [hola, "Tu Ónix guarda todo lo tuyo (grabaciones, notas y ajustes), pero no puede pensar hasta que "
                      "tengas un plan activo.",
                      "Escoge uno en tu cuenta y en cuanto se confirme el pago, sigue como siempre."],
                     ("Escoger mi plan", cuenta_url)),
        "cancelada": (f"Cancelaste tu plan de {P.NOMBRE}", "Cancelaste tu plan",
                      [hola, "Ya no te vamos a cobrar." + (f" Sigues con tu plan hasta el {CB.dia(e['hasta'])}."
                                                          if e.get("hasta") else ""),
                       "Si cambias de opinión, lo vuelves a escoger desde tu cuenta."],
                      ("Ver mi cuenta", cuenta_url)),
    }
    # el primer estado que se anota no manda correo (salvo que ya quedó tu plan: eso sí se avisa siempre)
    if e["estado"] in textos and cuenta.get("correo") and (antes or e["estado"] == "activa"):
        asunto, titulo, parrafos, boton = textos[e["estado"]]
        threading.Thread(target=P.mandar_aviso, args=(cuenta["correo"], asunto, titulo, parrafos, boton),
                         kwargs={"por_que": "Te llegó porque tienes cuenta de Ónix con este correo."}, daemon=True).start()


def texto_prueba(P, cuenta):
    """Para el correo de bienvenida: si ya se cobra, cuánto dura su prueba y cuánto cuestan los planes."""
    try:
        e = estado(P, cuenta)
    except Exception:
        return []
    if e["estado"] != "prueba":
        return []
    pl = aj(P)["planes"]
    precios = " o ".join(f"{p['nombre']} ${int(p['precio'])}" for p in pl.values())
    return [f"Tienes prueba sin costo hasta el {CB.dia(e['hasta'])}, sin tarjeta. Después, si te gustó, escoges tu plan en "
            f"Tu cuenta: {precios} al mes."]


PIE_CUENTA = "Te llegó porque tienes cuenta de Ónix con este correo."


def recordar(P, ahora=None):
    """Lo que prometen los términos (y la LFPC desde dic 2025: al menos 5 días naturales antes): un correo antes de cada
    renovación (unos 6 días antes del cobro) y otro cuando su prueba está por acabar (2 días antes). Cada uno se manda una sola vez por fecha (cobros.recordatorio)."""
    ahora = ahora or time.time()
    a = aj(P)
    with P.con() as c:
        cuentas = [dict(r) for r in c.execute("SELECT * FROM cuentas WHERE slug IS NOT NULL").fetchall()]
    mandados = 0
    for cu in cuentas:
        if not cu.get("correo"):
            continue
        e = estado(P, cu, ahora)
        f = fila(P, cu["id"]) or {}
        cuenta_url = P.url_portal().rstrip("/") + "/cuenta"
        nombre = (cu.get("nombre") or "").strip().split(" ")[0]
        hola = f"Hola {nombre}," if nombre else "Hola,"
        hasta = float(e.get("hasta") or 0)
        correo = None
        if (e["estado"] == "activa" and f.get("estado_mp") == "authorized" and f.get("plan") in a["planes"]
                and float(f.get("pagado_hasta") or 0) > 0 and 0 < hasta - ahora <= 7 * CB.DIA):
            clave = f"renueva:{int(hasta)}"
            p = a["planes"][f["plan"]]
            correo = (clave, f"Tu plan de {P.NOMBRE} se renueva el {CB.dia(hasta)}", f"Tu plan se renueva el {CB.dia(hasta)}",
                      [hola, f"Alrededor del {CB.dia(hasta)}, Mercado Pago te va a cobrar ${int(p['precio'])} de tu plan "
                             f"{p['nombre']} con la tarjeta que registraste.",
                       "Si quieres seguir, no tienes que hacer nada. Si no, cancélalo antes de esa fecha desde tu cuenta: ya "
                       "no se te cobra y sigues con tu plan hasta ese día."], ("Ver mi plan", cuenta_url))
        elif e["estado"] == "prueba" and a.get("cobrar") and 0 < hasta - ahora <= 2 * CB.DIA:
            clave = f"prueba:{int(hasta)}"
            precios = " o ".join(f"{p['nombre']} ${int(p['precio'])}" for p in a["planes"].values())
            correo = (clave, f"Tu prueba de {P.NOMBRE} termina el {CB.dia(hasta)}", f"Tu prueba termina el {CB.dia(hasta)}",
                      [hola, f"Tu prueba sin costo de {P.NOMBRE} termina el {CB.dia(hasta)}.",
                       f"Para seguir, escoge tu plan en tu cuenta: {precios} al mes. Si no, tu Ónix guarda todo lo tuyo "
                       "pero deja de contestar hasta que tengas uno."], ("Escoger mi plan", cuenta_url))
        if not correo or f.get("recordatorio") == correo[0]:
            continue
        clave, asunto, titulo, parrafos, boton = correo
        _guardar(P, cu["id"], recordatorio=clave)
        try:
            P.mandar_aviso(cu["correo"], asunto, titulo, parrafos, boton, por_que=PIE_CUENTA)
            mandados += 1
        except Exception as x:
            log.warning("Recordatorio de plan: %s", x.__class__.__name__)
    return mandados


def cancelar_o_ya_no_existe(P, mp_id):
    """Cancela en Mercado Pago. Si Mercado Pago ya no la conoce (404: otra cuenta, o de cuando eran llaves de prueba),
    se da por cancelada aquí. Lanza CB.Error si Mercado Pago no contestó."""
    try:
        CB.cancelar(_llaves(P)[0], mp_id)
    except CB.Error as e:
        if getattr(e, "codigo", 0) != 404:
            raise
        with P._candado, P.con() as c:
            c.execute("UPDATE cobros SET estado_mp = 'cancelled', actualizada = ? WHERE mp_id = ?", (time.time(), str(mp_id)))
        log.info("Mercado Pago no conoce la suscripción %s: la doy por cancelada", str(mp_id)[:24])
        return
    try:
        refrescar(P, mp_id)
    except CB.Error:
        pass


def vigilar(P):
    """Cada 6 horas revisa todas las suscripciones con Mercado Pago (por si se perdió un aviso) y los estados que
    cambian solos con el tiempo (se acabó la prueba, la gracia o lo que ya pagó alguien que canceló)."""
    def vuelta():
        time.sleep(60)
        while True:
            try:
                if listo(P):
                    with P.con() as c:
                        ids = [r["mp_id"] for r in c.execute(
                            "SELECT mp_id FROM cobros WHERE mp_id IS NOT NULL AND mp_id != '' "
                            "AND (estado_mp IN ('authorized', 'paused', 'pending') OR pagado_hasta > ?)",
                            (time.time() - 40 * CB.DIA,)).fetchall()]
                    for mp_id in ids:
                        try:
                            refrescar(P, mp_id)
                        except CB.Error as e:
                            log.warning("Mercado Pago, revisar %s: %s", str(mp_id)[:24], e)
                        time.sleep(1)
                if aj(P).get("cobrar"):
                    with P.con() as c:
                        cuentas = [dict(r) for r in c.execute("SELECT * FROM cuentas WHERE slug IS NOT NULL").fetchall()]
                    for cu in cuentas:
                        _avisar_si_cambio(P, cu)
                recordar(P)
            except Exception as e:
                log.warning("Revisión de planes: %s", e)
            time.sleep(REVISAR_CADA)
    threading.Thread(target=vuelta, daemon=True, name="planes").start()


# ------------------------------------------------------------------ lo que se ve en Tu cuenta
def filas(P, cuenta, fila_html):
    """Los renglones de «Plan y facturación» en Tu cuenta: tu plan (y escoger, cambiar o cancelar), tu tarjeta, tus
    pagos y tus datos de facturación. fila_html(titulo, detalle, accion) arma cada uno."""
    return _filas_plan(P, cuenta, fila_html) + filas_pagos(P, cuenta, fila_html)


def _filas_plan(P, cuenta, fila_html):
    E = P.E
    e = estado(P, cuenta)
    a = aj(P)
    f = fila(P, cuenta["id"]) or {}
    salida = [fila_html("Tu plan", E(f"{e['nombre']}. {e['texto']}" if e.get("nombre") and e["estado"] not in
                                     ("libre", "dueno", "cortesia") else e["texto"]))]
    if e.get("tope_usd") and f.get("gasto_t") and time.time() - float(f["gasto_t"]) < 3 * CB.DIA:
        pct = min(100, round(100 * float(f.get("gasto_usd") or 0) / float(e["tope_usd"])))
        salida.append(fila_html("Uso de este mes", f"Llevas el {pct}% de lo que incluye tu plan. Se renueva el día 1"))
    probar = (cuenta.get("correo") or "").lower() in [str(x).lower() for x in a.get("probar_con") or []]
    if e["estado"] in ("dueno", "suspendida"):
        return "".join(salida)
    if e["estado"] == "cortesia":
        # con cortesía también puede escoger un plan: si su cortesía tiene fecha, el primer cobro es ese día
        if not (listo(P) and (a.get("cobrar") or probar)):
            return "".join(salida)
        hasta = inicio_cobro(P, cuenta)
        salida.append(fila_html("Si escoges un plan", (f"Tu cortesía sigue hasta el {CB.dia(hasta)} y el primer cobro "
                                                       "es ese día; luego, cada mes") if hasta else
                                "Tu cortesía no tiene fecha de fin. Si escoges un plan, se cobra desde hoy"))
    if e["estado"] in ("activa", "gracia") and listo(P):
        for pid, p in a["planes"].items():
            if pid != f.get("plan"):
                salida.append(fila_html(f"Cambiar a {E(p['nombre'])}, ${int(p['precio'])} al mes", E(p["incluye"]) +
                                        ". El precio nuevo se cobra desde el siguiente mes",
                                        f'<form method="post" action="/cuenta/plan/cambiar"><input type="hidden" '
                                        f'name="plan" value="{E(pid)}"><button class="b" type="submit">Cambiar a '
                                        f'{E(p["nombre"])}</button></form>'))
    if e["estado"] in ("activa", "gracia"):
        salida.append(fila_html("Cancelar", "Ya no se cobra y sigues con tu plan hasta el día que ya pagaste",
                                '<form method="post" action="/cuenta/plan/cancelar"><button class="b" type="submit">'
                                'Cancelar mi plan</button></form>'))
        aqui = bool(f.get("tarjeta")) and f.get("estado_mp") == "authorized" and con_tarjeta_aqui(P)
        salida.append(fila_html("Recibos", "Mercado Pago te manda cada recibo a tu correo. Abajo están tus pagos para "
                                "pedir su factura" + ("" if aqui else ". La tarjeta la cambias en tu cuenta de Mercado "
                                                      "Pago, en Suscripciones")))
        return "".join(salida)
    if e["estado"] == "libre" and not probar:
        salida.append(fila_html("Cobros y facturas", "No hay ninguno. Tampoco se guardan tarjetas ni datos de pago"))
        salida.append(fila_html("Cuando haya planes de pago", "Antes te llega un correo con el precio y lo que "
                                "incluye, y solo se cobra si tú aceptas. Aquí vas a ver tu plan y cómo cancelar"))
        return "".join(salida)
    if not listo(P):
        salida.append(fila_html("Planes", "Muy pronto vas a poder escoger tu plan aquí. Antes te llega un correo"))
        return "".join(salida)
    aqui = con_tarjeta_aqui(P)
    for pid, p in a["planes"].items():
        if aqui:
            boton = f'<a class="b" href="/cuenta/plan/pagar?plan={E(pid)}">Escoger {E(p["nombre"])}</a>'
        else:
            boton = (f'<form method="post" action="/cuenta/plan/suscribir"><input type="hidden" name="plan" '
                     f'value="{E(pid)}"><button class="b" type="submit">Escoger {E(p["nombre"])}</button></form>')
        salida.append(fila_html(f"{E(p['nombre'])}, ${int(p['precio'])} al mes", E(p["incluye"]), boton))
    if aqui:
        salida.append(fila_html("Cómo se cobra", "Con tarjeta, cada mes, en pesos con IVA incluido. La pones aquí mismo: "
                                "la recibe Mercado Pago cifrada y Ónix nunca la ve ni la guarda. Cancelas cuando "
                                "quieras desde aquí"))
        return "".join(salida)
    salida.append(fila_html("Cómo se cobra", "Con tarjeta en Mercado Pago, cada mes, en pesos con IVA incluido. Cancelas cuando "
                            "quieras desde aquí. Si tu cuenta de Mercado Pago tiene otro correo, ponlo antes de escoger",
                            f'<form method="post" action="/cuenta/plan/correo" class="nombre"><input name="correo_pago" '
                            f'type="email" placeholder="{E(cuenta.get("correo") or "")}" value="{E(f.get("correo_pago") or "")}" '
                            f'aria-label="Correo de tu cuenta de Mercado Pago" maxlength="120"><button class="b" '
                            f'type="submit">Guardar correo</button></form>'))
    return "".join(salida)


def _correo_pago(P, yo, correo):
    """El correo que va a Mercado Pago. Con las credenciales de prueba, Mercado Pago puede pedir que el que paga sea su
    comprador de prueba: para las cuentas de probar_con se usa correo_pago_prueba de planes.json si está puesto."""
    a = aj(P)
    if (yo.get("correo") or "").lower() in [str(x).lower() for x in a.get("probar_con") or []]:
        prueba = _correo_valido(a.get("correo_pago_prueba"))
        if prueba:
            return prueba
    return correo


def _correo_valido(t):
    import re
    t = (t or "").strip().lower()
    return t if re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,120}\.[a-z]{2,24}", t) else ""


REGIMENES = {"605": "Sueldos y salarios", "626": "Régimen Simplificado de Confianza (RESICO)",
             "612": "Personas físicas con actividades empresariales y profesionales", "616": "Sin obligaciones fiscales",
             "606": "Arrendamiento", "621": "Incorporación fiscal", "625": "Plataformas tecnológicas",
             "601": "General de ley personas morales", "603": "Personas morales con fines no lucrativos"}
USOS_CFDI = {"G03": "Gastos en general", "S01": "Sin efectos fiscales"}
RFC_OK = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")


def facturacion(P, cuenta_id):
    with P.con() as c:
        r = c.execute("SELECT * FROM facturacion WHERE cuenta = ?", (cuenta_id,)).fetchone()
    return dict(r) if r else None


def pagos_de(P, cuenta_id):
    try:
        return json.loads((fila(P, cuenta_id) or {}).get("pagos") or "[]")
    except ValueError:
        return []


def _facturas_pedidas(P, cuenta_id):
    with P.con() as c:
        return {r[0]: r[1] for r in c.execute("SELECT pago, t FROM facturas WHERE cuenta = ?", (cuenta_id,)).fetchall()}


def _fecha_larga(t):
    return f"{CB.dia(t)} de {time.localtime(t).tm_year}"


def resumen_compus(P, cuenta):
    """(compus conectadas o None si no se sabe, cuántas deja su plan o None sin límite)."""
    e = estado(P, cuenta)
    n = (fila(P, cuenta["id"]) or {}).get("compus_n")
    return (int(n) if n is not None else None), e.get("compus")


def resumen_dispositivos(P, cuenta):
    """(dispositivos con la app abierta o None si no se sabe, cuántos deja su plan o None sin límite)."""
    e = estado(P, cuenta)
    n = (fila(P, cuenta["id"]) or {}).get("dispositivos_n")
    return (int(n) if n is not None else None), e.get("dispositivos")


def filas_pagos(P, cuenta, fila_html):
    """Tarjeta, tus pagos y tus datos de facturación (para quien ya pagó o tiene un plan de pago)."""
    E = P.E
    f = fila(P, cuenta["id"]) or {}
    e = estado(P, cuenta)
    pagos = pagos_de(P, cuenta["id"])
    if e["estado"] in ("dueno",) or not (pagos or f.get("plan") in aj(P)["planes"]):
        return ""
    salida = []
    if f.get("tarjeta"):
        accion = ('<a class="b" href="/cuenta/plan/tarjeta-nueva">Cambiar tarjeta</a>'
                  if e["estado"] in ("activa", "gracia") and f.get("estado_mp") == "authorized" and con_tarjeta_aqui(P)
                  else "")
        salida.append(fila_html("Tarjeta", E(f["tarjeta"]) + (". Si un cobro no pasó, cámbiala aquí y Mercado Pago lo "
                                                             "vuelve a intentar con la nueva" if e["estado"] == "gracia" else ""),
                                accion))
    datos = facturacion(P, cuenta["id"])
    pedidas = _facturas_pedidas(P, cuenta["id"])
    for x in pagos[:6]:
        accion = ""
        if x.get("estado") == "approved":
            if x.get("id") in pedidas:
                accion = '<span class="s">Factura pedida</span>'
            elif datos:
                accion = (f'<form method="post" action="/cuenta/plan/factura"><input type="hidden" name="pago" '
                          f'value="{E(x.get("id") or "")}"><button class="b" type="submit">Pedir factura</button></form>')
        salida.append(fila_html(f"{_fecha_larga(x['t'])}, ${x['monto']:,.0f}", E(x.get("texto") or ""), accion))
    if not pagos:
        salida.append(fila_html("Tus pagos", "Aquí vas a ver cada cobro en cuanto salga"))
    if datos:
        detalle = (f"{E(datos['razon'])}, RFC {E(datos['rfc'])}, {E(REGIMENES.get(datos['regimen'], datos['regimen']))}, "
                   f"CP {E(datos['cp'])}")
        salida.append(fila_html("Datos de facturación", detalle,
                                '<a class="b" href="/cuenta/plan/facturacion">Cambiar mis datos</a>'))
    else:
        salida.append(fila_html("Datos de facturación", "Si necesitas factura, pon tus datos y la pides desde cada pago. "
                                "Si no, no hace falta", '<a class="b" href="/cuenta/plan/facturacion">Poner mis datos</a>'))
    return "".join(salida)


def pagina_facturacion(P, yo, error="", previos=None):
    E = P.E
    d = previos or facturacion(P, yo["id"]) or {}
    opcion = lambda dic, sel: "".join(f'<option value="{E(k)}"{" selected" if k == sel else ""}>{E(k)}, {E(v)}</option>'
                                      for k, v in dic.items())
    cuerpo = f"""<h1>Datos de facturación</h1>
<p class="sub">Como vienen en tu constancia de situación fiscal. Con ellos pides la factura de cada pago desde Tu cuenta.</p>
{f'<p class="mal" role="alert">{E(error)}</p>' if error else ''}
<form method="post" action="/cuenta/plan/facturacion" class="form">
<label class="etq" for="f-rfc">RFC</label>
<input class="campo" id="f-rfc" name="rfc" value="{E(d.get('rfc') or '')}" maxlength="13" autocapitalize="characters" autocomplete="off" spellcheck="false" required>
<label class="etq" for="f-razon">Nombre o razón social</label>
<input class="campo" id="f-razon" name="razon" value="{E(d.get('razon') or '')}" maxlength="250" autocomplete="organization" required>
<label class="etq" for="f-regimen">Régimen fiscal</label>
<select class="campo" id="f-regimen" name="regimen" required>{'' if d.get('regimen') else '<option value="" selected disabled>Escoge el tuyo</option>'}{opcion(REGIMENES, d.get('regimen') or '')}</select>
<label class="etq" for="f-cp">Código postal de tu domicilio fiscal</label>
<input class="campo" id="f-cp" name="cp" value="{E(d.get('cp') or '')}" inputmode="numeric" maxlength="5" autocomplete="postal-code" required>
<label class="etq" for="f-uso">Uso del CFDI</label>
<select class="campo" id="f-uso" name="uso" required>{opcion(USOS_CFDI, d.get('uso') or 'G03')}</select>
<button class="btn solido" type="submit">Guardar mis datos</button>
</form>"""
    return P.pagina(f"Datos de facturación · {P.NOMBRE}", cuerpo, atras="/cuenta", atras_texto="Tu cuenta")


def _guardar_facturacion(h, P, yo, f):
    import unicodedata
    d = {"rfc": re.sub(r"\s", "", str(f.get("rfc") or "")).upper(),
         "razon": unicodedata.normalize("NFC", re.sub(r"[\x00-\x1f<>]", "", str(f.get("razon") or ""))).strip().upper()[:250],
         "regimen": str(f.get("regimen") or ""), "cp": str(f.get("cp") or "").strip(), "uso": str(f.get("uso") or "")}
    error = ("Ese RFC no se ve bien: son 12 o 13 letras y números, como viene en tu constancia." if not RFC_OK.match(d["rfc"])
             else "Falta tu nombre o razón social." if len(d["razon"]) < 3
             else "Escoge tu régimen fiscal." if d["regimen"] not in REGIMENES
             else "El código postal son 5 números." if not re.fullmatch(r"\d{5}", d["cp"])
             else "Escoge el uso del CFDI." if d["uso"] not in USOS_CFDI else "")
    if error:
        h._html(pagina_facturacion(P, yo, error, d), 400)
        return
    with P._candado, P.con() as c:
        c.execute("INSERT OR REPLACE INTO facturacion (cuenta, rfc, razon, regimen, cp, uso, actualizada) "
                  "VALUES (?, ?, ?, ?, ?, ?, ?)", (yo["id"], d["rfc"], d["razon"], d["regimen"], d["cp"], d["uso"], time.time()))
    h._ir("/cuenta?plan=facturacion#plan")


def _pedir_factura(h, P, yo, f):
    pago = str(f.get("pago") or "")[:40]
    x = next((p for p in pagos_de(P, yo["id"]) if p.get("id") == pago and p.get("estado") == "approved"), None)
    datos = facturacion(P, yo["id"])
    if not x or not datos:
        h._html(P.pag_cuenta(yo, "", "Ese pago no aparece, o faltan tus datos de facturación."), 400)
        return
    if pago in _facturas_pedidas(P, yo["id"]):
        h._html(P.pag_cuenta(yo, "Esa factura ya la pediste. Te llega a tu correo."))
        return
    with P._candado, P.con() as c:
        c.execute("INSERT OR IGNORE INTO facturas (cuenta, pago, t) VALUES (?, ?, ?)", (yo["id"], pago, time.time()))
    plan = (aj(P)["planes"].get((fila(P, yo["id"]) or {}).get("plan") or "") or {}).get("nombre") or "Ónix"
    try:
        P.mandar_aviso(P.avisos_a(), f"{P.NOMBRE}: piden factura ({datos['rfc']})", "Te pidieron una factura", [
            f"{yo.get('nombre') or yo.get('correo')} ({yo.get('correo')}) pidió factura de un pago.",
            f"Pago: {_fecha_larga(x['t'])}, ${x['monto']:,.2f} MXN, plan {plan}, folio de Mercado Pago {pago}",
            f"RFC: {datos['rfc']}\nNombre o razón social: {datos['razon']}\nRégimen fiscal: {datos['regimen']}, "
            f"{REGIMENES.get(datos['regimen'], '')}\nCódigo postal: {datos['cp']}\nUso del CFDI: {datos['uso']}, "
            f"{USOS_CFDI.get(datos['uso'], '')}",
            f"Mándasela a {yo.get('correo')}."], por_que="Te llegó porque eres quien recibe los avisos de onixpin.com.")
    except Exception as e:
        log.warning("Aviso de factura: %s", e.__class__.__name__)
    h._html(P.pag_cuenta(yo, "Listo, tu factura quedó pedida. Te llega a tu correo."))


def _cambiar_tarjeta(h, P, yo, f):
    f0 = fila(P, yo["id"]) or {}
    if not (f0.get("mp_id") and f0.get("estado_mp") == "authorized" and con_tarjeta_aqui(P)):
        h._json({"ok": False, "error": "No tienes una suscripción activa a la que cambiarle la tarjeta."}, 400)
        return
    card = str(f.get("token") or "")
    if not re.fullmatch(r"[A-Za-z0-9]{16,64}", card):
        h._json({"ok": False, "error": "El formulario de la tarjeta no terminó. Vuelve a intentarlo."}, 400)
        return
    try:
        CB.cambiar_tarjeta(_llaves(P)[0], f0["mp_id"], card)
    except CB.Error as e:
        log.warning("Mercado Pago, cambiar tarjeta: %s", e)
        rechazo = getattr(e, "codigo", 0) in (400, 402, 422)
        h._json({"ok": False, "error": "Mercado Pago no aceptó esa tarjeta. Revisa los datos o prueba con otra." if rechazo
                 else "Mercado Pago no contestó. Inténtalo en un momento."}, 402 if rechazo else 502)
        return
    _guardar(P, yo["id"], tarjeta=CB.texto_tarjeta(f.get("marca"), f.get("ultimos")))
    h._json({"ok": True, "ir": "/cuenta?plan=tarjeta#plan"})


def atender_post(h, P, ruta, yo, f):
    """POST /cuenta/plan/… (ya con sesión y revisado que viene de la misma página). True si contestó."""
    if ruta == "/cuenta/plan/correo":
        correo = _correo_valido(f.get("correo_pago"))
        if (f.get("correo_pago") or "").strip() and not correo:
            h._html(P.pag_cuenta(yo, "", "Ese correo no se ve bien."), 400)
            return True
        _guardar(P, yo["id"], correo_pago=correo)
        h._html(P.pag_cuenta(yo, "Listo, el correo de tu Mercado Pago quedó guardado." if correo else "Listo, se usa el de tu cuenta."))
        return True
    if ruta == "/cuenta/plan/suscribir":
        plan = str(f.get("plan") or "")
        a = aj(P)
        probar = (yo.get("correo") or "").lower() in [str(x).lower() for x in a.get("probar_con") or []]
        if plan not in a["planes"] or not listo(P) or not (a.get("cobrar") or probar):
            h._html(P.pag_cuenta(yo, "", "Ese plan no existe." if plan not in a["planes"] else
                                 "Todavía no se puede escoger un plan."), 400)
            return True
        e = estado(P, yo)
        if e["estado"] == "suspendida":
            h._html(P.pag_cuenta(yo, "", "Tu acceso está en pausa. Escribe a hola@onixpin.com."), 403)
            return True
        if e["estado"] in ("activa", "gracia", "dueno"):
            h._html(P.pag_cuenta(yo, "Ya tienes tu plan."))
            return True
        correo = _correo_pago(P, yo, (fila(P, yo["id"]) or {}).get("correo_pago") or yo.get("correo") or "")
        token, _ = _llaves(P)
        try:
            mp_id, link = CB.crear(token, yo["id"], correo, plan, a, P.url_portal().rstrip("/") + "/cuenta/plan/listo",
                                   inicio=inicio_cobro(P, yo))
        except CB.Error as e:
            log.warning("Mercado Pago, crear suscripción: %s", e)
            h._html(P.pag_cuenta(yo, "", "Mercado Pago no contestó. Inténtalo en un momento."), 502)
            return True
        antes = fila(P, yo["id"]) or {}
        if antes.get("estado_mp") != "authorized":   # nunca pisa una activa con una pendiente
            _guardar(P, yo["id"], plan=_plan_sin_pisar_cortesia(antes, plan, "pending"), mp_id=mp_id,
                     estado_mp="pending", creada=time.time())
        if not link.startswith(("https://www.mercadopago.com", "https://mercadopago.com", "https://sandbox.mercadopago.com")):
            h._html(P.pag_cuenta(yo, "", "Mercado Pago regresó un link raro y no se abrió."), 502)
            return True
        h._ir(link)
        return True
    if ruta == "/cuenta/plan/tarjeta":
        return _tarjeta(h, P, yo, f)
    if ruta == "/cuenta/plan/cambiar-tarjeta":
        _cambiar_tarjeta(h, P, yo, f)
        return True
    if ruta == "/cuenta/plan/facturacion":
        _guardar_facturacion(h, P, yo, f)
        return True
    if ruta == "/cuenta/plan/factura":
        _pedir_factura(h, P, yo, f)
        return True
    if ruta == "/cuenta/plan/cambiar":
        plan = str(f.get("plan") or "")
        a = aj(P)
        f0 = fila(P, yo["id"]) or {}
        if plan not in a["planes"] or not f0.get("mp_id") or f0.get("estado_mp") != "authorized" or not listo(P):
            h._html(P.pag_cuenta(yo, "", "Ese cambio no se puede hacer."), 400)
            return True
        if plan == f0.get("plan"):
            h._html(P.pag_cuenta(yo, "Ya tienes ese plan."))
            return True
        try:
            CB.cambiar(_llaves(P)[0], f0["mp_id"], yo["id"], plan, a)
        except CB.Error as e:
            log.warning("Mercado Pago, cambiar de plan: %s", e)
            h._html(P.pag_cuenta(yo, "", "Mercado Pago no contestó. Inténtalo en un momento."), 502)
            return True
        _guardar(P, yo["id"], plan=plan)
        h._html(P.pag_cuenta(yo, f"Listo, ya tienes {a['planes'][plan]['nombre']}. El precio nuevo se cobra desde el "
                                 "siguiente mes."))
        return True
    if ruta == "/cuenta/plan/cancelar":
        f0 = fila(P, yo["id"]) or {}
        if not f0.get("mp_id") or f0.get("estado_mp") != "authorized":
            h._html(P.pag_cuenta(yo, "No tienes un plan que cancelar."))
            return True
        try:
            cancelar_o_ya_no_existe(P, f0["mp_id"])
        except CB.Error as e:
            log.warning("Mercado Pago, cancelar: %s", e)
            h._html(P.pag_cuenta(yo, "", "Mercado Pago no contestó. Inténtalo en un momento."), 502)
            return True
        e = estado(P, yo)
        hasta = f" Sigues con tu plan hasta el {CB.dia(e['hasta'])}." if e.get("hasta") else ""
        h._html(P.pag_cuenta(yo, "Listo, cancelé tu plan y ya no se va a cobrar." + hasta))
        return True
    return False


def _puede_escoger(P, yo, plan):
    a = aj(P)
    probar = (yo.get("correo") or "").lower() in [str(x).lower() for x in a.get("probar_con") or []]
    if plan not in a["planes"] or not con_tarjeta_aqui(P) or not (a.get("cobrar") or probar):
        return "Ese plan no existe." if plan not in a["planes"] else "Todavía no se puede escoger un plan."
    e = estado(P, yo)
    if e["estado"] == "suspendida":
        return "Tu acceso está en pausa. Escribe a hola@onixpin.com."
    if e["estado"] in ("activa", "gracia", "dueno"):
        return "Ya tienes tu plan."
    return ""


def _tarjeta(h, P, yo, f):
    """POST /cuenta/plan/tarjeta (de la página de pago, ya revisado que viene de aquí): el card_token que armó el
    formulario de Mercado Pago. Crea la suscripción ya autorizada. Contesta JSON."""
    plan = str(f.get("plan") or "")
    error = _puede_escoger(P, yo, plan)
    if error:
        h._json({"ok": False, "error": error}, 400)
        return True
    card = str(f.get("token") or "")
    if not re.fullmatch(r"[A-Za-z0-9]{16,64}", card):
        h._json({"ok": False, "error": "El formulario de la tarjeta no terminó. Vuelve a intentarlo."}, 400)
        return True
    correo = _correo_pago(P, yo, _correo_valido(f.get("correo")) or (yo.get("correo") or ""))
    a = aj(P)
    try:
        mp_id, status = CB.crear_con_tarjeta(_llaves(P)[0], yo["id"], correo, plan, a, card,
                                             P.url_portal().rstrip("/") + "/cuenta", inicio=inicio_cobro(P, yo))
    except CB.Error as e:
        log.warning("Mercado Pago, suscripción con tarjeta: %s", e)
        rechazo = getattr(e, "codigo", 0) in (400, 402, 422)
        h._json({"ok": False, "error": "Mercado Pago no aceptó la tarjeta. Revisa los datos o prueba con otra." if rechazo
                 else "Mercado Pago no contestó. No se te cobró nada; inténtalo en un momento."}, 402 if rechazo else 502)
        return True
    _guardar(P, yo["id"], plan=_plan_sin_pisar_cortesia(fila(P, yo["id"]) or {}, plan, status), mp_id=mp_id,
             estado_mp=status or "pending", creada=time.time(),
             tarjeta=CB.texto_tarjeta(f.get("marca"), f.get("ultimos")))
    try:
        refrescar(P, mp_id)
    except CB.Error:
        pass
    ok = status == "authorized"
    h._json({"ok": ok, "revision": not ok, "ir": "/cuenta?plan=" + ("listo" if ok else "revision") + "#plan"},
            200 if ok else 202)
    return True


def _pagina_tarjeta(P, titulo, sub, monto, correo, accion, boton, campos, nota_extra=""):
    """El formulario de la tarjeta (Card Payment Brick). Los campos de la tarjeta viven en un marco de Mercado Pago: lo
    que se teclea ahí no lo puede leer esta página. Manda a «accion» el card_token, la marca y los últimos 4."""
    E = P.E
    datos = json.dumps({"pk": llave_publica(P), "monto": float(monto), "correo": correo or "", "accion": accion,
                        "boton": boton, "campos": campos}).replace("<", "\\u003c")
    cuerpo = f"""<h1>{E(titulo)}</h1>
<p class="sub">{E(sub)}</p>
<div id="tarjeta" style="margin:18px 0 6px"></div>
<p class="mal" id="e" role="alert"></p>
<p class="sub">La tarjeta la recibe Mercado Pago cifrada; {E(P.NOMBRE)} nunca la ve ni la guarda. {E(nota_extra)}</p>
<script src="https://sdk.mercadopago.com/js/v2"></script>
<script>
(function () {{
  var D = {datos};
  var e = document.getElementById("e");
  function mal(t) {{ e.textContent = t; }}
  if (!window.MercadoPago) {{ mal("No cargó el formulario de Mercado Pago. Revisa tu internet y recarga la página."); return; }}
  var oscuro = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches;
  var mp = new MercadoPago(D.pk, {{ locale: "es-MX" }});
  mp.bricks().create("cardPayment", "tarjeta", {{
    initialization: {{ amount: D.monto, payer: {{ email: D.correo }} }},
    customization: {{ visual: {{ style: {{ theme: oscuro ? "dark" : "default" }}, texts: {{ formSubmit: D.boton }} }},
                     paymentMethods: {{ maxInstallments: 1 }} }},
    callbacks: {{
      onReady: function () {{}},
      onError: function () {{ mal("Algo falló en el formulario de la tarjeta. Recarga la página."); }},
      onSubmit: function (f, extra) {{
        mal("");
        return new Promise(function (bien, falla) {{
          var c = Object.assign({{ token: f.token || "", correo: (f.payer && f.payer.email) || D.correo,
                                   marca: f.payment_method_id || "", ultimos: (extra && extra.lastFourDigits) || "" }}, D.campos);
          fetch(D.accion, {{ method: "POST", body: new URLSearchParams(c), credentials: "same-origin" }})
            .then(function (r) {{ return r.json().then(function (d) {{ return {{ ok: r.ok, d: d }}; }}); }})
            .then(function (x) {{
              if (x.ok && x.d.ir) {{ bien(); location.href = x.d.ir; }}
              else {{ mal(x.d.error || "No se pudo."); falla(); }}
            }})
            .catch(function () {{ mal("No hubo conexión. No se te cobró nada; inténtalo otra vez."); falla(); }});
        }});
      }}
    }}
  }});
}})();
</script>"""
    return P.pagina(f"{titulo} · {P.NOMBRE}", cuerpo, atras="/cuenta", atras_texto="Tu cuenta")


def pagina_pagar(P, yo, plan):
    p = aj(P)["planes"][plan]
    hasta = inicio_cobro(P, yo)
    cuando = (f"Tu cortesía sigue hasta el {CB.dia(hasta)}: ese día es el primer cobro y luego cada mes, con esta tarjeta, "
              "en pesos con IVA incluido." if hasta else
              "Se cobra cada mes con esta tarjeta, en pesos con IVA incluido.")
    return _pagina_tarjeta(P, f"{p['nombre']}, ${int(p['precio'])} al mes",
                           f"{p['incluye']}. {cuando} Cancelas cuando quieras desde Tu cuenta.", p["precio"],
                           yo.get("correo"), "/cuenta/plan/tarjeta", "Pagar y activar mi plan", {"plan": plan},
                           "Para validarla, Mercado Pago puede hacer un cargo mínimo que te devuelve al momento.")


def pagina_cambiar_tarjeta(P, yo):
    f = fila(P, yo["id"]) or {}
    p = aj(P)["planes"].get(f.get("plan") or "") or {"precio": 199}
    actual = f.get("tarjeta") or "la que registraste"
    return _pagina_tarjeta(P, "Cambiar tarjeta", f"Ahora se cobra con {actual}. Con la nueva no se te cobra nada en "
                           "este momento: tu siguiente cobro sale de ella.", p["precio"], yo.get("correo"),
                           "/cuenta/plan/cambiar-tarjeta", "Guardar tarjeta", {},
                           "Para validarla, Mercado Pago puede hacer un cargo mínimo que te devuelve al momento.")


def atender_get(h, P, ruta, q, yo):
    """GET /cuenta/plan/pagar (el formulario de la tarjeta) y /cuenta/plan/listo (Mercado Pago te regresa aquí después
    de pagar en su checkout; trae preapproval_id)."""
    if ruta == "/cuenta/plan/tarjeta-nueva":
        f0 = fila(P, yo["id"]) or {}
        if not (f0.get("mp_id") and f0.get("estado_mp") == "authorized" and con_tarjeta_aqui(P)):
            h._html(P.pag_cuenta(yo, "", "No tienes una suscripción activa a la que cambiarle la tarjeta."), 400)
            return True
        h._html(pagina_cambiar_tarjeta(P, yo))
        return True
    if ruta == "/cuenta/plan/facturacion":
        h._html(pagina_facturacion(P, yo))
        return True
    if ruta == "/cuenta/plan/pagar":
        plan = str(q.get("plan") or "")
        error = _puede_escoger(P, yo, plan)
        if error:
            h._html(P.pag_cuenta(yo, "Ya tienes tu plan.") if error == "Ya tienes tu plan." else P.pag_cuenta(yo, "", error),
                    200 if error == "Ya tienes tu plan." else 400)
            return True
        h._html(pagina_pagar(P, yo, plan))
        return True
    if ruta != "/cuenta/plan/listo":
        return False
    mp_id = str(q.get("preapproval_id") or "")[:64]
    f0 = fila(P, yo["id"]) or {}
    msg = "Gracias. En cuanto Mercado Pago confirme el pago, tu plan queda activo y te llega un correo."
    if mp_id and mp_id == f0.get("mp_id") and listo(P):
        try:
            refrescar(P, mp_id)
            if estado(P, yo)["estado"] == "activa":
                msg = "Listo, tu plan quedó activo."
        except CB.Error as e:
            log.warning("Mercado Pago, al volver: %s", e)
    h._html(P.pag_cuenta(yo, msg))
    return True


# ------------------------------------------------------------------ el aviso de Mercado Pago
def webhook(h, P, u):
    """POST /api/mercadopago. Siempre contesta 200 rápido (Mercado Pago reintenta si no) y trabaja después. Solo si la
    firma es buena, y aun así no le cree al cuerpo: le pregunta a Mercado Pago."""
    q = dict(urllib.parse.parse_qsl(u.query))
    largo = h._largo(16000)
    crudo = h.rfile.read(largo) if largo else b"{}"
    try:
        d = json.loads(crudo or b"{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    tipo = str(q.get("type") or q.get("topic") or d.get("type") or "")
    data_id = str(q.get("data.id") or q.get("id") or (d.get("data") or {}).get("id") or "")[:64]
    # Mercado Pago da una clave por modo (prueba y productivo): sirve cualquiera de las dos
    s = P.secreto("mercadopago.json") or {}
    secretos = [str(s.get(k) or "").strip() for k in ("secreto_webhook", "secreto_webhook_prueba")]
    if not any(CB.firma_ok(x, h.headers.get("x-signature"), h.headers.get("x-request-id"), data_id)
               for x in secretos if x):
        log.warning("Mercado Pago: aviso con firma mala o sin secreto (%s)", tipo[:40])
        h._json({"ok": False}, 401)
        return True
    h._json({"ok": True})

    def trabajar():
        try:
            token, _ = _llaves(P)
            if tipo in ("subscription_preapproval", "preapproval"):
                refrescar(P, data_id)
            elif tipo == "subscription_authorized_payment":
                mp_id = CB.de_pago_autorizado(token, data_id)
                if mp_id:
                    refrescar(P, mp_id)
        except CB.Error as e:
            log.warning("Mercado Pago, aviso %s: %s", tipo[:40], e)
        except Exception as e:
            log.warning("Mercado Pago, aviso %s: %s", tipo[:40], e.__class__.__name__)
    threading.Thread(target=trabajar, daemon=True).start()
    return True


# ------------------------------------------------------------------ la Ónix de un cliente pregunta su plan
def api_plan(h, P, cuenta, d):
    """POST /api/plan, firmado por la Ónix del cliente: su estado y su tope. Manda lo que lleva gastado este mes (nube
    más compus) para enseñarlo en Tu cuenta."""
    try:
        gasto = max(0.0, min(10000.0, float((d or {}).get("gasto_usd") or 0)))
        n = (d or {}).get("compus")
        nd = (d or {}).get("dispositivos")
        _guardar(P, cuenta["id"], gasto_usd=round(gasto, 4), gasto_t=time.time(),
                 **({"compus_n": int(n)} if isinstance(n, int) and 0 <= n < 100 else {}),
                 **({"dispositivos_n": int(nd)} if isinstance(nd, int) and 0 <= nd < 100 else {}))
    except (TypeError, ValueError):
        pass
    e = estado(P, cuenta)
    h._json({"ok": True, **{k: e.get(k) for k in ("estado", "plan", "nombre", "tope_usd", "hasta", "limitada", "texto",
                                                  "compus", "dispositivos")},
             "cuenta_url": P.url_portal().rstrip("/") + "/cuenta"})
