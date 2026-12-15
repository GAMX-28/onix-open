"""Llaves de acceso (Face ID / Touch ID / huella) en el portal de Ónix. Lo llama portal.py; aquí viven las tablas,
las rutas /api/llave/* y la pantalla «Protege tu cuenta» que el dueño ve hasta que tenga un segundo factor.

RP ID = el dominio del portal (onixpin.com): la misma llave sirve en onixpin.com, en <tu-dirección>.onixpin.com y
dentro de la app de iPhone (que abre onixpin.com). Un sitio falso no la puede usar: el cel solo la ofrece en el dominio
real. Las rutas reciben `P` = el módulo del portal (para no importarlo dos veces cuando corre como __main__).

Rutas (todas JSON, POST):
  /api/llave/entrar/opciones   {}                       -> reto para entrar (sin usuario: el cel ofrece sus llaves)
  /api/llave/entrar            {t, credencial, para?}   -> {ok, url}: la entrada firmada a su Ónix
  /api/llave/registro/opciones {p?}                     -> reto para crear una llave (sesión del portal, pendiente
                                                           «mfa» o la firma de su Ónix)
  /api/llave/registro          {t, credencial, nombre}  -> la guarda
  /api/llave/lista             {}                       -> sus llaves (nombre, cuándo)
  /api/llave/quitar            {id}                     -> la borra (no deja al dueño sin segundo factor)
  /api/llave/paso/opciones     {p}                      -> el dueño confirma su segundo paso con Face ID
  /api/llave/paso              {p, t, credencial}       -> {seguir: /mfa/listo?p=…}
Firmadas por la Ónix del cliente (X-Onix-Slug/Ts/Firma, HMAC con su portal_secreto):
  /api/llave/verificar         {t, credencial}          -> ¿esa llave es de la cuenta de esta Ónix? (reautenticar)
  /api/llave/clave             {clave}                  -> ¿es su contraseña? (reautenticar sin llave)
  /api/llave/codigo            {codigo}                 -> ¿es su código de 6 dígitos (o de respaldo)?
  /api/llave/factores          {}                       -> qué segundo paso tiene (código, contraseña, llaves)
  /api/llave/segundo_paso      {}                       -> el dueño puso su contraseña en su Ónix: a dónde sigue
  /api/llave/actividad         {}                       -> entradas y cambios de llaves de su cuenta
GET /.well-known/apple-app-site-association  -> para que la app de iPhone pueda usar las llaves (webcredentials)
GET /mfa?p=                                   -> «Protege tu cuenta» (dueño sin segundo factor)
"""
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import urllib.parse

import llaves_acceso as L

log = logging.getLogger("portal")
RETO_SEG = 300
_retos_ip = []


def preparar(P):
    with P.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS llaves (id TEXT PRIMARY KEY, cuenta TEXT NOT NULL, cose TEXT NOT NULL,
                                               contador INTEGER DEFAULT 0, nombre TEXT, creada REAL, usada REAL);
            CREATE INDEX IF NOT EXISTS llaves_cuenta ON llaves (cuenta);
            CREATE TABLE IF NOT EXISTS retos (reto TEXT PRIMARY KEY, tipo TEXT, cuenta TEXT, datos TEXT, expira REAL);
            CREATE TABLE IF NOT EXISTS actividad (cuenta TEXT, t REAL, tipo TEXT, texto TEXT);
            CREATE INDEX IF NOT EXISTS actividad_cuenta ON actividad (cuenta, t);
            CREATE TABLE IF NOT EXISTS bajas (cuenta TEXT PRIMARY KEY, pedida REAL, vence REAL);
        """)


def rp_id(P):
    d = (P.dominio() or "").split(":")[0].lower()
    return d or "localhost"


def origen_valido(P, origen):
    """https del dominio del portal o de un subdominio suyo (la app de cada cliente). Nada de http, puertos raros
    ni dominios que solo terminen igual («evilonixpin.com»)."""
    rp = rp_id(P)
    m = re.fullmatch(r"https://([a-z0-9.-]+)(?::(\d+))?", (origen or "").lower())
    if not m:
        return rp == "localhost" and (origen or "").startswith("http://localhost")
    host, puerto = m.group(1), m.group(2)
    if puerto and puerto not in ("443", str(P.PUERTO + 443)):
        return False
    return host == rp or host.endswith("." + rp)


def tiene_llaves(P, cuenta_id):
    with P.con() as c:
        return c.execute("SELECT 1 FROM llaves WHERE cuenta = ? LIMIT 1", (cuenta_id,)).fetchone() is not None


def es_dueno(P, cuenta):
    d = P.registro().get("dueno") or {}
    if cuenta.get("slug") and d.get("slug") == cuenta.get("slug"):
        return True
    return (cuenta.get("correo") or "").lower() in [str(x).lower() for x in (d.get("correos") or [])]


def falta_segundo_factor(P, cuenta):
    """MFA obligatorio para el dueño: sin código de 6 dígitos ni llave de acceso, no entra hasta crear una."""
    return es_dueno(P, cuenta) and not cuenta.get("totp") and not tiene_llaves(P, cuenta["id"])


def paso_del_dueno(P, cuenta, datos):
    """Después de la contraseña (o Google/Apple), el dueño SIEMPRE da un segundo paso: crear su llave (si no tiene
    nada) o confirmar con Face ID (si ya tiene llave). Con solo código de 6 dígitos sigue el paso de siempre (None).
    Regresa la ruta a la que va, o None si no le toca."""
    if not es_dueno(P, cuenta):
        return None
    if tiene_llaves(P, cuenta["id"]):
        modo = "usar"
    elif cuenta.get("totp"):
        return None
    else:
        modo = "crear"
    t = P.nuevo_pendiente(cuenta["id"], "mfa", {**(datos or {}), "modo": modo}, minutos=15)
    return f"/mfa?p={t}"


def _listo_para_seguir(P, cuenta_id, datos):
    """El segundo paso quedó: un pase de 2 minutos a /mfa/listo (que termina la entrada)."""
    datos = {k: v for k, v in (datos or {}).items() if k != "modo"}
    return "/mfa/listo?p=" + P.nuevo_pendiente(cuenta_id, "mfa_ok", datos, minutos=2)


def _nuevo_reto(P, tipo, cuenta="", datos=None):
    r = L.b64u(secrets.token_bytes(32))
    with P._candado, P.con() as c:
        c.execute("DELETE FROM retos WHERE expira < ?", (time.time(),))
        c.execute("INSERT INTO retos VALUES (?, ?, ?, ?, ?)", (r, tipo, cuenta, json.dumps(datos or {}), time.time() + RETO_SEG))
    return r


def _tomar_reto(P, r, tipo):
    """Un reto se usa una sola vez (aunque falle): así no se puede repetir una respuesta grabada."""
    if not isinstance(r, str) or len(r) > 100:
        return None
    with P._candado, P.con() as c:
        fila = c.execute("SELECT * FROM retos WHERE reto = ? AND tipo = ? AND expira > ?", (r, tipo, time.time())).fetchone()
        c.execute("DELETE FROM retos WHERE reto = ?", (r,))
    if not fila:
        return None
    return {"cuenta": fila["cuenta"], "datos": json.loads(fila["datos"] or "{}")}


def _cuerpo(h, P):
    largo = h._largo(64000)
    crudo = h.rfile.read(largo) if largo else b"{}"
    try:
        d = json.loads(crudo or b"{}")
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise P._PeticionMala(400, "json")
    return d


def _firma_onix_ok(P, slug, ts, firma):
    """La app de un cliente pide algo de SU cuenta (crear o ver llaves, su actividad): su servidor firma «llave|slug|ts»
    con el secreto que solo comparten el portal y esa Ónix."""
    c = P.cliente(slug) if slug else {}
    sec = c.get("portal_secreto") or ""
    try:
        fresca = abs(time.time() - int(ts)) < 120
    except (TypeError, ValueError):
        return False
    esperada = hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest() if sec else ""
    return bool(sec and fresca and P._igual(firma or "", esperada))


def _cuenta_para_registro(P, h, d):
    """Quién está creando la llave: sesión del portal, el pendiente «mfa» (el dueño sin segundo factor) o la firma de
    su Ónix (desde la app). Nunca por un correo que manda el navegador solo."""
    yo = h._cuenta()
    if yo:
        return yo, ""
    p = d.get("p") or ""
    if p:
        pend = P.ver_pendiente(p, "mfa")
        c = pend and P.cuenta_por_id(pend["cuenta"])
        # solo para crear la PRIMERA llave: si ya tiene una, la contraseña sola no deja agregar otra
        if c and (pend["datos"] or {}).get("modo") != "usar" and falta_segundo_factor(P, c):
            return c, p
    slug = str(h.headers.get("X-Onix-Slug") or "")[:40]
    if slug and _firma_onix_ok(P, slug, h.headers.get("X-Onix-Ts"), h.headers.get("X-Onix-Firma")):
        with P.con() as c:
            r = c.execute("SELECT * FROM cuentas WHERE slug = ? ORDER BY creada LIMIT 1", (slug,)).fetchone()
        if r:
            return dict(r), ""
    return None, ""


def _origen(h):
    """El origen que dice el navegador (la app de cada Ónix lo reenvía tal cual). Solo sirve si además coincide con
    el que viene FIRMADO dentro de la respuesta de la llave y es onixpin.com o un subdominio suyo."""
    return h.headers.get("Origin") or ""


def atender(h, P, ruta, metodo):
    """Regresa True si la ruta era de llaves y ya se contestó."""
    if metodo == "GET" and ruta == "/.well-known/apple-app-site-association":
        return _aasa(h, P)
    if metodo == "GET" and ruta == "/mfa":
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query).items()}
        pend = P.ver_pendiente(q.get("p", ""), "mfa")
        if not pend:
            h._html(P.pag_aviso("Ese paso ya venció", "Vuelve a entrar.", "/entrar", "Entrar"), 400)
            return True
        c = P.cuenta_por_id(pend["cuenta"]) or {}
        h._html(pag_mfa(P, q["p"], (pend["datos"] or {}).get("modo") or "crear", bool(c.get("totp")),
                        h.headers.get("User-Agent") or ""))
        return True
    if metodo == "GET" and ruta == "/mfa/codigo":       # el dueño con llave Y código: prefiere el código
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query).items()}
        pend = P.ver_pendiente(q.get("p", ""), "mfa")
        c = pend and P.cuenta_por_id(pend["cuenta"])
        if not c or not c.get("totp"):
            h._ir("/entrar")
            return True
        P.cerrar_pendiente(q["p"])
        datos = {k: v for k, v in (pend["datos"] or {}).items() if k != "modo"}
        h._ir("/dos-pasos?p=" + P.nuevo_pendiente(c["id"], "dos", datos, minutos=10))
        return True
    if metodo == "GET" and ruta == "/mfa/onix":         # el dueño sin su llave a la mano: el código que da su Ónix
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query).items()}
        pend = P.ver_pendiente(q.get("p", ""), "mfa")
        c = pend and P.cuenta_por_id(pend["cuenta"])
        if not c or not es_dueno(P, c):
            h._ir("/entrar")
            return True
        P.cerrar_pendiente(q["p"])
        if not h._dueno_a_su_onix(c, bool((pend["datos"] or {}).get("social"))):
            h._ir("/entrar")
        return True
    if metodo == "GET" and ruta == "/mfa/listo":
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(h.path).query).items()}
        pend = P.ver_pendiente(q.get("p", ""), "mfa_ok")
        c = pend and P.cuenta_por_id(pend["cuenta"])
        if not c or falta_segundo_factor(P, c):
            h._ir("/entrar")
            return True
        P.cerrar_pendiente(q["p"])
        h._terminar(c, pend["datos"] or {})
        return True
    if metodo != "POST" or not ruta.startswith("/api/llave/"):
        return False
    d = _cuerpo(h, P)
    origen = _origen(h)
    ahora = time.time()
    if ruta == "/api/llave/entrar/opciones":
        _retos_ip[:] = [(t, q) for t, q in _retos_ip if ahora - t < 300][-5000:]
        quien = h._ip()
        if sum(1 for _, q in _retos_ip if q == quien) > 40:
            h._json({"error": "Demasiados intentos, espera unos minutos."}, 429)
            return True
        _retos_ip.append((ahora, quien))
        r = _nuevo_reto(P, "entrar", "", {"para": str(d.get("para") or "")[:40]})
        h._json({"ok": True, "t": r, "opciones": L.opciones_entrada(rp_id(P), r)})
        return True
    if ruta == "/api/llave/entrar":
        if h._frenado():
            h._json({"error": "Demasiados intentos, espera unos minutos."}, 429)
            return True
        reto = _tomar_reto(P, d.get("t"), "entrar")
        cred = d.get("credencial") if isinstance(d.get("credencial"), dict) else {}
        cid = str(cred.get("id") or "")[:1400]
        with P.con() as c:
            llave = c.execute("SELECT * FROM llaves WHERE id = ?", (cid,)).fetchone()
        try:
            if not reto or not llave or not origen_valido(P, origen):
                raise L.LlaveMala("reto, llave u origen")
            nuevo = L.revisar_entrada(cred, d["t"], rp_id(P), {origen}, llave["cose"], int(llave["contador"] or 0))
        except L.LlaveMala as e:
            P._fallos.append((ahora, h._ip()))
            log.info("Llave de acceso rechazada (%s)", str(e)[:40])
            h._json({"error": "No se pudo entrar con tu llave. Inténtalo otra vez o entra con tu contraseña."}, 401)
            return True
        with P._candado, P.con() as c:
            c.execute("UPDATE llaves SET contador = ?, usada = ? WHERE id = ?", (nuevo, ahora, cid))
        cuenta = P.cuenta_por_id(llave["cuenta"])
        if not cuenta:
            h._json({"error": "Esa cuenta ya no existe."}, 401)
            return True
        para = (reto["datos"].get("para") or str(d.get("para") or ""))[:40]
        if para and cuenta.get("slug") and para != cuenta["slug"]:
            h._json({"error": f"Esa cuenta no es de esta {P.NOMBRE}."}, 403)
            return True
        _registrar_actividad(P, cuenta, "entrada", "Entró con su llave de acceso")
        propio = P.url_portal().rstrip("/")
        en_la_web = origen.rstrip("/") in (propio, propio.replace("https://", "https://www.", 1))
        galleta = P.nueva_sesion(cuenta["id"]) if en_la_web else None
        if (en_la_web and not para and cuenta.get("slug") and not h._quiere_ir()
                and "OnixApp" not in (h.headers.get("User-Agent") or "")):
            url = "/cuenta"            # en onixpin.com, en un navegador: tu cuenta (de ahí abres tu Ónix)
        else:
            try:
                url = P.entrada_a_su_app(cuenta)
            except Exception:
                url = "/"
        b = json.dumps({"ok": True, "url": url}).encode()
        h.send_response(200)
        h.send_header("Content-Type", "application/json; charset=utf-8")
        h.send_header("Content-Length", str(len(b)))
        h.send_header("Cache-Control", "no-store")
        if galleta:
            h.send_header("Set-Cookie", P._galleta_set(P.GALLETA, galleta, P.SESION_DIAS * 86400))
        h.end_headers()
        h.wfile.write(b)
        return True
    if ruta == "/api/llave/registro/opciones":
        cuenta, p = _cuenta_para_registro(P, h, d)
        if not cuenta:
            h._json({"error": "Entra primero a tu cuenta."}, 401)
            return True
        with P.con() as c:
            ya = [r["id"] for r in c.execute("SELECT id FROM llaves WHERE cuenta = ?", (cuenta["id"],))]
        if len(ya) >= 10:
            h._json({"error": "Ya tienes 10 llaves: quita una que no uses."}, 400)
            return True
        r = _nuevo_reto(P, "registro", cuenta["id"], {"p": p})
        h._json({"ok": True, "t": r, "opciones": L.opciones_registro(rp_id(P), P.NOMBRE, cuenta["id"], cuenta["correo"],
                                                                     cuenta.get("nombre"), r, ya)})
        return True
    if ruta == "/api/llave/registro":
        reto = _tomar_reto(P, d.get("t"), "registro")
        cuenta = reto and P.cuenta_por_id(reto["cuenta"])
        try:
            if not cuenta or not origen_valido(P, origen):
                raise L.LlaveMala("reto u origen")
            g = L.revisar_registro(d.get("credencial"), d["t"], rp_id(P), {origen})
        except L.LlaveMala as e:
            log.info("Registro de llave rechazado (%s)", str(e)[:40])
            h._json({"error": "No se pudo crear la llave. Inténtalo otra vez."}, 400)
            return True
        nombre = re.sub(r"[^\w áéíóúñÁÉÍÓÚÑ'.()-]", "", str(d.get("nombre") or "Mi cel"))[:40] or "Mi cel"
        with P._candado, P.con() as c:
            if c.execute("SELECT 1 FROM llaves WHERE id = ?", (g["id"],)).fetchone():
                h._json({"error": "Esa llave ya está guardada."}, 409)
                return True
            c.execute("INSERT INTO llaves VALUES (?, ?, ?, ?, ?, ?, ?)", (g["id"], cuenta["id"], g["cose"], g["contador"],
                                                                         nombre, time.time(), None))
        _registrar_actividad(P, cuenta, "seguridad", f"Creó una llave de acceso ({nombre})")
        try:
            P.mandar_aviso(cuenta["correo"], f"Nueva llave de acceso en tu {P.NOMBRE}", "Nueva llave de acceso",
                           [f"Se agregó una llave de acceso («{nombre}») a tu cuenta. Con ella entras sin contraseña.",
                            "Si no fuiste tú, quítala desde tu cuenta y cambia tu contraseña."],
                           boton=("Revisar mi cuenta", f"{P.url_portal()}/cuenta"))
        except Exception:
            pass
        p = (reto["datos"] or {}).get("p")
        seguir = ""
        if p:
            pend = P.ver_pendiente(p, "mfa")
            if pend and pend["cuenta"] == cuenta["id"]:
                P.cerrar_pendiente(p)
                seguir = _listo_para_seguir(P, cuenta["id"], pend["datos"])
        h._json({"ok": True, "seguir": seguir})
        return True
    if ruta in ("/api/llave/lista", "/api/llave/quitar"):
        cuenta, _ = _cuenta_para_registro(P, h, d)
        if not cuenta:
            h._json({"error": "Entra primero a tu cuenta."}, 401)
            return True
        if ruta == "/api/llave/quitar":
            lid = str(d.get("id") or "")[:1400]
            with P.con() as c:
                total = c.execute("SELECT COUNT(*) FROM llaves WHERE cuenta = ?", (cuenta["id"],)).fetchone()[0]
            if es_dueno(P, cuenta) and not cuenta.get("totp") and total <= 1:
                h._json({"error": "Es tu única protección: crea otra llave o activa el código de 6 dígitos antes."}, 400)
                return True
            with P._candado, P.con() as c:
                n = c.execute("DELETE FROM llaves WHERE id = ? AND cuenta = ?", (lid, cuenta["id"])).rowcount
            if n:
                _registrar_actividad(P, cuenta, "seguridad", "Quitó una llave de acceso")
        with P.con() as c:
            lista = [{"id": r["id"], "nombre": r["nombre"], "creada": r["creada"], "usada": r["usada"]}
                     for r in c.execute("SELECT * FROM llaves WHERE cuenta = ? ORDER BY creada", (cuenta["id"],))]
        h._json({"ok": True, "llaves": lista, "dueno": es_dueno(P, cuenta)})
        return True
    if ruta == "/api/llave/paso/opciones":
        pend = P.ver_pendiente(str(d.get("p") or ""), "mfa")
        if not pend:
            h._json({"error": "Ese paso ya venció. Vuelve a entrar."}, 401)
            return True
        with P.con() as c:
            ids = [r["id"] for r in c.execute("SELECT id FROM llaves WHERE cuenta = ?", (pend["cuenta"],))]
        r = _nuevo_reto(P, "paso", pend["cuenta"], {"p": d["p"]})
        h._json({"ok": True, "t": r, "opciones": L.opciones_entrada(rp_id(P), r, ids)})
        return True
    if ruta in ("/api/llave/paso", "/api/llave/verificar"):
        return _confirmar(h, P, ruta, d, origen, ahora)
    if ruta in ("/api/llave/clave", "/api/llave/codigo", "/api/llave/factores", "/api/llave/segundo_paso",
                "/api/llave/actividad", "/api/llave/baja", "/api/llave/mis_datos"):
        return _firmadas(h, P, ruta, d, ahora)
    h._json({"error": "No existe"}, 404)
    return True


def _cuenta_firmada(h, P):
    """La cuenta de la Ónix que firmó la petición (o None)."""
    slug = str(h.headers.get("X-Onix-Slug") or "")[:40]
    if not (slug and _firma_onix_ok(P, slug, h.headers.get("X-Onix-Ts"), h.headers.get("X-Onix-Firma"))):
        return None
    with P.con() as c:
        fila = c.execute("SELECT * FROM cuentas WHERE slug = ? ORDER BY creada LIMIT 1", (slug,)).fetchone()
    return dict(fila) if fila else None


def _confirmar(h, P, ruta, d, origen, ahora):
    """Face ID para confirmar: el segundo paso del dueño (/paso) o reautenticar en su Ónix (/verificar, firmada)."""
    if h._frenado():
        h._json({"error": "Demasiados intentos, espera unos minutos."}, 429)
        return True
    pend = None
    if ruta == "/api/llave/paso":
        reto = _tomar_reto(P, d.get("t"), "paso")
        pend = reto and P.ver_pendiente(str((reto["datos"] or {}).get("p") or ""), "mfa")
        cuenta_id = reto["cuenta"] if (pend and pend["cuenta"] == reto["cuenta"]) else None
    else:
        cuenta = _cuenta_firmada(h, P)
        if not cuenta:
            time.sleep(1)
            h._json({"error": "firma"}, 401)
            return True
        reto = _tomar_reto(P, d.get("t"), "entrar")
        cuenta_id = cuenta["id"]
    cred = d.get("credencial") if isinstance(d.get("credencial"), dict) else {}
    cid = str(cred.get("id") or "")[:1400]
    with P.con() as c:
        llave = c.execute("SELECT * FROM llaves WHERE id = ?", (cid,)).fetchone()
    try:
        if not reto or not cuenta_id or not llave or llave["cuenta"] != cuenta_id or not origen_valido(P, origen):
            raise L.LlaveMala("reto, llave, cuenta u origen")
        nuevo = L.revisar_entrada(cred, d["t"], rp_id(P), {origen}, llave["cose"], int(llave["contador"] or 0))
    except L.LlaveMala as e:
        P._fallos.append((ahora, h._ip()))
        log.info("Confirmación con llave rechazada (%s)", str(e)[:40])
        h._json({"error": "No se pudo confirmar con tu llave. Inténtalo otra vez."}, 401)
        return True
    with P._candado, P.con() as c:
        c.execute("UPDATE llaves SET contador = ?, usada = ? WHERE id = ?", (nuevo, ahora, cid))
    cuenta = P.cuenta_por_id(cuenta_id) or {"id": cuenta_id}
    if ruta == "/api/llave/verificar":
        _registrar_actividad(P, cuenta, "seguridad", "Confirmó que era quien dice con su llave de acceso")
        h._json({"ok": True})
        return True
    P.cerrar_pendiente(reto["datos"]["p"])
    _registrar_actividad(P, cuenta, "entrada", "Entró con contraseña y su llave de acceso")
    h._json({"ok": True, "seguir": _listo_para_seguir(P, cuenta_id, pend["datos"])})
    return True


# ------------------------------------------------------------------ el código del segundo paso web, por correo
CORREOS_MAX, CORREOS_VENTANA = 3, 600
_correos_slug = {}                  # slug -> [cuándo] (3 cada 10 min por Ónix)


def enmascarar(correo):
    """g•••@gmail.com: para que sepa a cuál le llegó, sin enseñarlo completo."""
    usuario, _, dominio = str(correo or "").partition("@")
    return (usuario[:1] + "•••@" + dominio) if usuario and dominio else ""


def correo_listo(P):
    """¿Hay con qué mandar correos (Resend o SMTP) desde el dominio de Ónix?"""
    import correo_salida as CS
    cfg = P.secreto("correo.json") or {}
    _, bueno = CS.remitente(cfg)
    hay = bool(cfg.get("clave")) and (cfg.get("proveedor") == "resend" or bool(cfg.get("servidor") or cfg.get("usuario")))
    return bueno and hay


def correo_codigo(h, P):
    """POST /api/correo/codigo {codigo, motivo}, firmado por la Ónix (como las demás /api/llave/ firmadas). Se manda
    SIEMPRE al correo de la cuenta de esa Ónix (nunca a uno que venga en la petición); el código no va al log."""
    d = _cuerpo(h, P)
    cuenta = _cuenta_firmada(h, P)
    if not cuenta:
        time.sleep(1)
        h._json({"ok": False, "error": "firma"}, 403)
        return True
    codigo = str(d.get("codigo") or "")
    motivo = d.get("motivo")
    if not re.fullmatch(r"\d{6}", codigo) or motivo not in ("entrada", "dispositivo"):
        h._json({"ok": False, "error": "Petición inválida"}, 400)
        return True
    if not cuenta.get("correo"):
        h._json({"ok": False, "error": "Tu cuenta no tiene correo."}, 400)
        return True
    if not correo_listo(P):
        log.warning("Código de entrada: no hay correo configurado (secretos/correo.json)")
        h._json({"ok": False, "error": "Falta configurar el correo de Ónix (Resend). Mientras, usa tu contraseña o "
                                       "el código de tu app autenticadora."}, 503)
        return True
    slug, ahora = cuenta.get("slug") or "", time.time()
    with P._candado:
        lista = [t for t in _correos_slug.get(slug, []) if ahora - t < CORREOS_VENTANA]
        if len(lista) >= CORREOS_MAX:
            _correos_slug[slug] = lista
            h._json({"ok": False, "error": "Ya se mandaron 3 códigos en 10 minutos. Espera un poco o usa el último."}, 429)
            return True
        lista.append(ahora)
        _correos_slug[slug] = lista
    import correo_salida as CS
    if motivo == "dispositivo":
        # el nombre del dispositivo lo da su Ónix («iPhone · Safari»): solo letras, números y poco más
        disp = re.sub(r"[^\w ·.\-]", "", str(d.get("dispositivo") or ""), flags=re.UNICODE)[:40].strip() or "un dispositivo nuevo"
        disp = disp.replace(" · App de Ónix", " (app de Ónix)").replace(" · ", " con ")
        texto, html = CS.con_codigo(f"Tu código para confirmar {disp}", codigo,
                                    f"Alguien está entrando a tu {P.NOMBRE} desde {disp}. Si eres tú, ponlo en la "
                                    "pantalla que te lo pide. Vence en 15 minutos.\n\nSi no fuiste tú, no se lo des a "
                                    "nadie, cambia tu contraseña y revisa Tus sesiones en tu Ónix. Tu cuenta es "
                                    "personal: cada dispositivo nuevo se confirma con un código como este.")
        asunto = f"{codigo} es tu código para confirmar {disp} en {P.NOMBRE}"
    else:
        texto, html = CS.con_codigo(f"Tu código para entrar a {P.NOMBRE} es:", codigo,
                                    "Vence en 5 minutos.\n\nSi no fuiste tú, cambia tu contraseña y revisa Tus sesiones en tu Ónix.")
        # El código en el asunto: se lee desde la notificación sin abrir el correo y cada código es un hilo aparte en
        # Gmail (con el mismo asunto se juntaban y a veces se veía el de antes). El cuerpo lo trae igual (autollenado).
        asunto = f"{codigo} es tu código para entrar a {P.NOMBRE}"
    if not P.mandar_correo(cuenta["correo"], asunto, texto, html):
        h._json({"ok": False, "error": "No se pudo mandar el correo. Inténtalo en un momento."}, 502)
        return True
    _registrar_actividad(P, cuenta, "entrada", "Pidió un código para confirmar un dispositivo nuevo (por correo)"
                         if motivo == "dispositivo" else "Pidió un código para entrar desde la web (por correo)")
    h._json({"ok": True, "correo": enmascarar(cuenta["correo"])})
    return True


def _firmadas(h, P, ruta, d, ahora):
    cuenta = _cuenta_firmada(h, P)
    if not cuenta:
        time.sleep(1)
        h._json({"error": "firma"}, 401)
        return True
    if ruta == "/api/llave/actividad":
        with P.con() as c:
            filas = c.execute("SELECT t, tipo, texto FROM actividad WHERE cuenta = ? ORDER BY t DESC LIMIT 300",
                              (cuenta["id"],)).fetchall()
        h._json({"ok": True, "actividad": [dict(r) for r in filas]})
        return True
    if ruta == "/api/llave/mis_datos":
        h._json({"ok": True, "datos": mis_datos(P, cuenta)})
        return True
    if ruta == "/api/llave/factores":                   # qué segundo paso puede dar en la web (sin secretos)
        h._json({"ok": True, "totp": bool(cuenta.get("totp")), "clave": bool(cuenta.get("hash")),
                 "llaves": tiene_llaves(P, cuenta["id"])})
        return True
    if ruta == "/api/llave/baja":                       # su Ónix ya pidió confirmar (Face ID o contraseña)
        accion = str(d.get("accion") or "estado")
        if accion == "pedir":
            if es_dueno(P, cuenta):
                h._json({"error": "Tu Ónix (la del dueño) no se borra desde la app."}, 403)
                return True
            programar_baja(P, cuenta)
        elif accion == "cancelar":
            cancelar_baja(P, cuenta)
        h._json({"ok": True, "vence": baja_pendiente(P, cuenta["id"])})
        return True
    if ruta == "/api/llave/segundo_paso":               # el dueño ya puso su contraseña en SU Ónix (alex.onixpin.com)
        if not es_dueno(P, cuenta):
            h._json({"error": "Solo para el dueño"}, 403)
            return True
        h._despues_de_clave(cuenta, api=True)
        return True
    if h._frenado():
        h._json({"error": "Demasiados intentos, espera unos minutos."}, 429)
        return True
    if ruta == "/api/llave/codigo":                     # el código de 6 dígitos (o uno de respaldo) de su cuenta
        ok = bool(cuenta.get("totp")) and bool(P.segundo_paso_ok(cuenta, str(d.get("codigo") or "")[:20]))
        if not ok:
            P._fallos.append((ahora, h._ip()))
            time.sleep(1)
        else:
            _registrar_actividad(P, cuenta, "entrada", "Entró con Google y su código de 6 dígitos (app de pantalla de inicio)")
        h._json({"ok": ok}, 200 if ok else 401)
        return True
    ok = bool(cuenta.get("hash")) and P.clave_ok(str(d.get("clave") or "")[:200], cuenta["hash"])
    if not ok:
        P._fallos.append((ahora, h._ip()))
        time.sleep(1)
    else:
        _registrar_actividad(P, cuenta, "seguridad", "Confirmó que era quien dice con su contraseña")
    h._json({"ok": ok}, 200 if ok else 401)
    return True


# ------------------------------------------------------------------ baja con 7 días de gracia (LFPDPPP: cancelación)
GRACIA_BAJA = 7 * 86400


def baja_pendiente(P, cuenta_id):
    with P.con() as c:
        r = c.execute("SELECT vence FROM bajas WHERE cuenta = ?", (cuenta_id,)).fetchone()
    return r["vence"] if r else None


def programar_baja(P, cuenta):
    """Se borra en 7 días (te puedes arrepentir). Te avisa por correo con la fecha."""
    vence = baja_pendiente(P, cuenta["id"]) or time.time() + GRACIA_BAJA
    with P._candado, P.con() as c:
        c.execute("INSERT OR REPLACE INTO bajas VALUES (?, ?, ?)", (cuenta["id"], time.time(), vence))
    _registrar_actividad(P, cuenta, "datos", "Pidió borrar su cuenta (se borra en 7 días)")
    fecha = time.strftime("%d/%m/%Y", time.localtime(vence))
    try:
        P.mandar_aviso(cuenta["correo"], f"Tu cuenta de {P.NOMBRE} se borra el {fecha}", f"Tu cuenta se borra el {fecha}",
                       [f"Pediste borrar tu cuenta. El {fecha} se borran tu cuenta y tu {P.NOMBRE} con todo lo que tiene "
                        "(grabaciones, notas, ajustes, conexiones y tokens).",
                        f"Si cambiaste de opinión, entra a {P.url_portal()}/cuenta o a Ajustes › Seguridad en la app y toca "
                        "«No borrar mi cuenta».",
                        "Si no fuiste tú, entra ya y cambia tu contraseña."])
    except Exception:
        pass
    return vence


def cancelar_baja(P, cuenta):
    with P._candado, P.con() as c:
        n = c.execute("DELETE FROM bajas WHERE cuenta = ?", (cuenta["id"],)).rowcount
    if n:
        _registrar_actividad(P, cuenta, "datos", "Canceló el borrado de su cuenta")
    return bool(n)


def revisar_bajas(P):
    """Las que ya cumplieron sus 7 días: se borran de verdad (eliminar_cuenta)."""
    with P.con() as c:
        filas = c.execute("SELECT cuenta FROM bajas WHERE vence <= ?", (time.time(),)).fetchall()
    for r in filas:
        cuenta = P.cuenta_por_id(r["cuenta"])
        with P._candado, P.con() as c:
            c.execute("DELETE FROM bajas WHERE cuenta = ?", (r["cuenta"],))
        if cuenta:
            log.info("Baja programada: se borra la cuenta %s", cuenta.get("slug") or cuenta["id"])
            P.eliminar_cuenta(cuenta)
    return len(filas)


def vigilar_bajas(P):
    import threading

    def bucle():
        while True:
            try:
                revisar_bajas(P)
            except Exception as e:
                log.warning("Bajas: %s", e.__class__.__name__)
            time.sleep(3600)
    threading.Thread(target=bucle, daemon=True, name="bajas").start()


def mis_datos(P, cuenta):
    """Lo que el portal sabe de ti (sin contraseñas, códigos, tokens ni llaves privadas): para «Descargar mis datos»."""
    quitar = {"hash", "totp", "respaldo", "google_refresh", "totp_ultimo"}
    with P.con() as c:
        conex = [{"red": r["red"], "cuenta": r["correo"], "desde": r["t"]}
                 for r in c.execute("SELECT red, correo, t FROM conexiones WHERE slug = ?", (cuenta.get("slug") or "",))]
        llaves = [{"nombre": r["nombre"], "creada": r["creada"], "usada": r["usada"]}
                  for r in c.execute("SELECT nombre, creada, usada FROM llaves WHERE cuenta = ?", (cuenta["id"],))]
        act = [dict(r) for r in c.execute("SELECT t, tipo, texto FROM actividad WHERE cuenta = ? ORDER BY t", (cuenta["id"],))]
    return {"cuenta": {k: v for k, v in cuenta.items() if k not in quitar},
            "segundo_paso": {"codigo_6_digitos": bool(cuenta.get("totp")), "llaves_de_acceso": llaves},
            "conexiones": conex, "actividad": act, "baja_programada": baja_pendiente(P, cuenta["id"])}


def _registrar_actividad(P, cuenta, tipo, texto):
    """La actividad de la cuenta vive en el portal (fuera del alcance de su compu)."""
    try:
        with P._candado, P.con() as c:
            c.execute("INSERT INTO actividad VALUES (?, ?, ?, ?)", (cuenta["id"], time.time(), tipo, texto[:200]))
            c.execute("DELETE FROM actividad WHERE t < ?", (time.time() - 365 * 86400,))
    except Exception as e:
        log.debug("actividad: %s", e)


def _aasa(h, P):
    """apple-app-site-association: deja que la app de Ónix (Team ID.bundle) use las llaves de este dominio.
    El App ID sale de ONIX_APPLE_APP_ID o de /opt/onix/portal/apple_app_id (p. ej. «ABCDE12345.mx.gamz.onix»)."""
    app = (os.environ.get("ONIX_APPLE_APP_ID") or "").strip()
    if not app:
        try:
            app = (P.BASE / "portal" / "apple_app_id").read_text(encoding="utf-8").strip()
        except OSError:
            app = ""
    if not re.fullmatch(r"[A-Z0-9]{10}\.[A-Za-z0-9.-]{3,100}", app):
        h._json({"error": "sin app"}, 404)
        return True
    h._json({"webcredentials": {"apps": [app]}})
    return True


def resumen_llaves(P, cuenta):
    with P.con() as c:
        n = c.execute("SELECT COUNT(*) FROM llaves WHERE cuenta = ?", (cuenta["id"],)).fetchone()[0]
    if not n:
        return "Ninguna. Con una entras sin contraseña (en el iPhone, con Face ID)"
    return f"{n} guardada{'s' if n > 1 else ''}, entras sin contraseña"


def _por_su_onix(p):
    """Sin la llave a la mano (la compu de la escuela, Windows sin tu iPhone): entra a tu Ónix con el código que te
    manda a tu correo. Así no se queda sesión en esta web; Tu cuenta la abres después con tu llave."""
    return (f'<p class="nota"><a href="/mfa/onix?p={urllib.parse.quote(p)}">Sin llave aquí: entrar a tu Ónix con un '
            f'código a tu correo</a></p>')


def como_llave(ua):
    """Cómo se llama la llave en ese aparato: en el iPhone es Face ID; en una compu (la Mac mini, Windows) no hay Face
    ID, es tu llave de acceso (la passkey se confirma con la contraseña de la compu, Windows Hello o tu cel)."""
    return "Face ID" if re.search(r"iPhone|iPad|OnixApp", ua or "") else "tu llave de acceso"


def pag_mfa(P, p, modo="crear", con_codigo=False, ua=""):
    """El dueño entra con contraseña: si ya tiene llave, confirma con ella; si no tiene nada, la crea aquí."""
    llave = como_llave(ua)
    if modo == "usar":
        js = JS_PASO.replace("__P__", json.dumps(p))
        otro = (f'<p class="nota"><a href="/mfa/codigo?p={urllib.parse.quote(p)}">Usar mi código de 6 dígitos</a></p>'
                if con_codigo else "") + _por_su_onix(p)
        return P.pagina("Confirma que eres tú", f"""
<h1>Confirma que eres tú</h1>
<p>Tu contraseña está bien. Falta tu segundo paso: confirma con {llave}.</p>
<button class="btn" id="usar" type="button">Confirmar con {llave}</button>
<p class="nota" id="msg" role="status"></p>{otro}
<script>{js}</script>""")
    js = JS_LLAVE.replace("__P__", json.dumps(p))
    return P.pagina("Protege tu cuenta", f"""
<h1>Protege tu cuenta</h1>
<p>Tu Ónix controla tu compu, tu correo y tu cel. Antes de seguir, crea tu llave de acceso: desde ahora entras
{"con Face ID" if llave == "Face ID" else "con la llave que guarda esta compu o tu cel"} y nadie puede usar tu
contraseña aunque se la roben.</p>
<button class="btn" id="crear" type="button">{"Crear mi llave con Face ID" if llave == "Face ID" else "Crear mi llave de acceso"}</button>
<p class="nota" id="msg" role="status"></p>
<p class="nota">¿Prefieres un código de 6 dígitos? Después de crear tu llave lo activas en «Tu cuenta».</p>{_por_su_onix(p)}
<script>{js}</script>""")


# El navegador: crea o usa la llave. Convierte base64url <-> ArrayBuffer (WebAuthn solo habla en bytes).
JS_COMUN = r"""
function _b(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var b=atob(s),u=new Uint8Array(b.length);for(var i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return u.buffer}
function _s(buf){var u=new Uint8Array(buf),s='';for(var i=0;i<u.length;i++)s+=String.fromCharCode(u[i]);return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
function onixCrearLlave(opc){opc.challenge=_b(opc.challenge);opc.user.id=_b(opc.user.id);(opc.excludeCredentials||[]).forEach(function(c){c.id=_b(c.id)});
 return navigator.credentials.create({publicKey:opc}).then(function(c){return {id:c.id,rawId:_s(c.rawId),type:c.type,response:{clientDataJSON:_s(c.response.clientDataJSON),attestationObject:_s(c.response.attestationObject)}}})}
function onixUsarLlave(opc){opc.challenge=_b(opc.challenge);(opc.allowCredentials||[]).forEach(function(c){c.id=_b(c.id)});
 return navigator.credentials.get({publicKey:opc}).then(function(c){return {id:c.id,rawId:_s(c.rawId),type:c.type,response:{clientDataJSON:_s(c.response.clientDataJSON),authenticatorData:_s(c.response.authenticatorData),signature:_s(c.response.signature),userHandle:c.response.userHandle?_s(c.response.userHandle):''}}})}
function _post(u,d){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},credentials:'same-origin',body:JSON.stringify(d)}).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||'No se pudo');return j})})}
"""

JS_LLAVE = JS_COMUN + r"""
(function(){var b=document.getElementById('crear'),m=document.getElementById('msg'),p=__P__;
 if(!window.PublicKeyCredential){m.textContent='Este navegador no puede crear llaves de acceso. Ábrelo en Safari o en la app de Ónix.';b.disabled=true;return}
 b.onclick=function(){b.disabled=true;m.textContent='';
  _post('/api/llave/registro/opciones',{p:p}).then(function(j){var t=j.t;return onixCrearLlave(j.opciones).then(function(cred){
   return _post('/api/llave/registro',{t:t,credencial:cred,nombre:(navigator.userAgent.match(/iPhone|iPad|Mac|Android|Windows/)||['Mi cel'])[0]})})})
  .then(function(j){m.textContent='Listo, tu llave quedó guardada.';location.href=j.seguir||location.href})
  .catch(function(e){b.disabled=false;m.textContent=(e&&e.name==='NotAllowedError')?'Se canceló. Toca el botón otra vez.':(e.message||'No se pudo')})}})();
"""

JS_PASO = JS_COMUN + r"""
(function(){var b=document.getElementById('usar'),m=document.getElementById('msg'),p=__P__;
 if(!window.PublicKeyCredential){m.textContent='Este navegador no puede usar llaves de acceso. Ábrelo en Safari o en la app de Ónix.';b.disabled=true;return}
 b.onclick=function(){b.disabled=true;m.textContent='';
  _post('/api/llave/paso/opciones',{p:p}).then(function(j){var t=j.t;return onixUsarLlave(j.opciones).then(function(cred){return _post('/api/llave/paso',{t:t,credencial:cred})})})
  .then(function(j){location.href=j.seguir||'/entrar'})
  .catch(function(e){b.disabled=false;m.textContent=(e&&e.name==='NotAllowedError')?'Se canceló. Toca el botón otra vez.':(e.message||'No se pudo')})}})();
"""

JS_ENTRAR = JS_COMUN + r"""
(function(){var b=document.getElementById('con-llave'),m=document.getElementById('msg-llave');if(!b)return;
 if(!window.PublicKeyCredential||!/OnixApp/.test(navigator.userAgent)){b.hidden=true;b.style.display='none';return}   // la web no ofrece Face ID
 b.onclick=function(){b.disabled=true;m.textContent='';var para=b.getAttribute('data-para')||'';
  _post('/api/llave/entrar/opciones',{para:para}).then(function(j){var t=j.t;return onixUsarLlave(j.opciones).then(function(cred){return _post('/api/llave/entrar',{t:t,credencial:cred,para:para})})})
  .then(function(j){location.href=j.url||'/'})
  .catch(function(e){b.disabled=false;m.textContent=(e&&e.name==='NotAllowedError')?'Se canceló.':(e.message||'No se pudo')})}})();
"""


def boton_entrar(para=""):
    """El botón «Entrar con Face ID» para las pantallas de entrada (portal y app de cada Ónix)."""
    from html import escape
    return (f'<button class="btn" id="con-llave" type="button" data-para="{escape(para)}">Entrar con Face ID</button>'
            f'<p class="nota" id="msg-llave" role="status"></p><script>{JS_ENTRAR}</script>')
