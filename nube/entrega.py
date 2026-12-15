"""La entrada web de cada Ónix (navegador o app de pantalla de inicio) con Google y un segundo paso por código.

El problema que arregla: en la app de pantalla de inicio del iPhone, accounts.google.com se abre en una hoja aparte
con sus propias galletas, y la sesión se quedaba en la hoja. Además la versión web no tiene Face ID: el segundo paso
web es un código de 6 dígitos que te llega a tu correo (lo manda el portal desde hola@onixpin.com, siempre al correo de
la cuenta de esa Ónix; tu Ónix solo le pasa el código, firmado).

Cómo queda (entrega con sondeo, atada al navegador que la pidió):
  1. La página de entrada genera un secreto al azar (n, 256 bits), lo guarda y manda al portal solo su huella
     h = sha256(n). En Safari normal va en la misma pestaña; en la app de pantalla de inicio, en la hoja.
  2. Google y, al volver, el portal manda a esta Ónix /entrar/entrega?e=<pase firmado> (correo, h y qué tiene la
     cuenta). El pase va firmado con una llave DERIVADA del secreto de esta Ónix: una Ónix vieja no lo entiende como
     entrada. Aquí se anota «primer paso hecho» para h (3 min, una vez). Si esa pestaña tiene n, sigue sola; si es la
     hoja (no tiene n), dice «Listo, regresa a la app».
  3. La página pregunta con n (POST /entrar/entrega/recoger). Si ya está, recibe EN SU CONTEXTO una galleta de
     «falta tu segundo paso» (10 min, 5 intentos en total), nunca la sesión, y le llega el código a su correo.
  4. Segundo paso: el código del correo (hasheado, 5 min, un solo uso, atado a esa galleta; reenvío 3 veces como mucho,
     30 s entre uno y otro) o, como alternativas, el código de 6 dígitos de su app autenticadora o su contraseña.
     Hasta entonces se da la sesión.
Así un h robado o un link «phisheado» con el h de otro no da sesión: falta el código que llega al correo de la víctima.
Todos dan segundo paso (todas las cuentas tienen correo); el dueño nunca entra sin él.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time

TTL_ENTREGA = 180          # de que termina Google a que la página lo recoge
TTL_PASO = 600             # para hacer el segundo paso
TTL_CODIGO = 300           # cada código del correo
MAX_INTENTOS = 5           # errores en total por segundo paso (código, contraseña o lo que sea)
MAX_ENVIOS = 3
ENTRE_ENVIOS = 30
GALLETA = "__Host-onix_paso"

_entregas = {}             # h -> {correo, factores, vence}
_pasos = {}                # sha256(galleta) -> {correo, factores, vence, intentos, mail, mail_a, mail_error, codigo_h, ...}
_usados = {}               # firma del pase -> vence (cada pase sirve una vez)
_candado = threading.Lock()
_PIMIENTA = secrets.token_bytes(32)       # los códigos solo viven hasheados y en memoria de este proceso
_HEX64 = re.compile(r"[0-9a-f]{64}")
_N = re.compile(r"[A-Za-z0-9_-]{40,90}")


def _llave(secreto):
    return hmac.new((secreto or "").encode(), b"onix-entrega-v1", "sha256").digest()


def _k(galleta):
    return hashlib.sha256((galleta or "").encode()).hexdigest()


def huella(n):
    """sha256 del secreto de la página, o "" si no parece uno (base64url de 32 bytes o más)."""
    n = str(n or "")
    return hashlib.sha256(n.encode()).hexdigest() if _N.fullmatch(n) else ""


def h_valida(h):
    return bool(_HEX64.fullmatch(str(h or "")))


def firmar(secreto, correo, h, factores, ahora=None):
    """El pase que el portal le da a esta Ónix al volver de Google (lo usa portal.py)."""
    if not secreto or not h_valida(h):
        raise ValueError("pase sin secreto o con huella rara")
    ahora = time.time() if ahora is None else ahora
    datos = {"c": str(correo or "").lower(), "h": h, "v": int(ahora + 120), "a": secrets.token_hex(6),
             "f": {k: bool((factores or {}).get(k)) for k in ("llaves", "clave", "totp")}}
    cuerpo = base64.urlsafe_b64encode(json.dumps(datos, separators=(",", ":")).encode()).decode().rstrip("=")
    return cuerpo + "." + hmac.new(_llave(secreto), cuerpo.encode(), "sha256").hexdigest()


def revisar(secreto, pase, duenos=(), ahora=None):
    """¿El portal firmó este pase para ESTA Ónix, sigue vigente y no se ha usado? Regresa sus datos o None."""
    ahora = time.time() if ahora is None else ahora
    if not secreto or not isinstance(pase, str) or len(pase) > 1200 or pase.count(".") != 1:
        return None
    cuerpo, firma = pase.split(".")
    if not hmac.compare_digest(hmac.new(_llave(secreto), cuerpo.encode(), "sha256").hexdigest().encode(), firma.encode()):
        return None
    try:
        d = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)))
        correo, h, vence, f = str(d["c"]), str(d["h"]), float(d["v"]), d.get("f") or {}
    except Exception:
        return None
    if ahora > vence or not h_valida(h) or not isinstance(f, dict):
        return None
    if duenos and correo.lower() not in [str(x).lower() for x in duenos]:
        return None
    with _candado:
        for k in [k for k, v in _usados.items() if v < ahora]:
            _usados.pop(k, None)
        if firma in _usados:
            return None
        _usados[firma] = vence
    return {"correo": correo, "h": h, "factores": {k: bool(f.get(k)) for k in ("llaves", "clave", "totp")}}


def anotar(datos, ahora=None):
    """Primer paso hecho para esa huella (lo que trajo el pase del portal)."""
    ahora = time.time() if ahora is None else ahora
    with _candado:
        for k in [k for k, v in _entregas.items() if v["vence"] < ahora]:
            _entregas.pop(k, None)
        if len(_entregas) > 500:
            return False
        _entregas[datos["h"]] = {"correo": datos["correo"], "factores": datos["factores"], "vence": ahora + TTL_ENTREGA}
    return True


def nuevo_paso(correo, factores, via="google", ahora=None):
    """Un segundo paso pendiente. Regresa la galleta (va en __Host-onix_paso; aquí solo queda su huella)."""
    ahora = time.time() if ahora is None else ahora
    g = secrets.token_urlsafe(32)
    with _candado:
        for k in [k for k, v in _pasos.items() if v["vence"] < ahora]:
            _pasos.pop(k, None)
        _pasos[_k(g)] = {"correo": correo, "factores": dict(factores or {}), "vence": ahora + TTL_PASO, "intentos": 0,
                         "mail": False, "mail_a": "", "mail_error": "", "codigo_h": "", "codigo_vence": 0, "envios": [],
                         "via": via}
    return g


def recoger(n, ahora=None):
    """La página pregunta con su secreto. Una sola vez: si ya está, regresa (galleta del segundo paso, datos)."""
    ahora = time.time() if ahora is None else ahora
    h = huella(n)
    if not h:
        return None
    with _candado:
        e = _entregas.get(h)
        if not e or e["vence"] < ahora:
            return None
        _entregas.pop(h, None)
    return nuevo_paso(e["correo"], e["factores"], "google", ahora), e


def paso(galleta, ahora=None):
    """El segundo paso pendiente de esa galleta (o None)."""
    ahora = time.time() if ahora is None else ahora
    if not galleta or len(galleta) > 100:
        return None
    with _candado:
        p = _pasos.get(_k(galleta))
        return dict(p) if p and p["vence"] >= ahora and p["intentos"] < MAX_INTENTOS else None


def fallo(galleta):
    with _candado:
        k = _k(galleta)
        if k in _pasos:
            _pasos[k]["intentos"] += 1
            if _pasos[k]["intentos"] >= MAX_INTENTOS:
                _pasos.pop(k, None)


def cerrar(galleta):
    with _candado:
        _pasos.pop(_k(galleta), None)


def _hash_codigo(galleta, codigo):
    return hmac.new(_PIMIENTA, f"{_k(galleta)}|{codigo}".encode(), "sha256").hexdigest()


def nuevo_codigo(galleta, ahora=None):
    """Un código nuevo para ese paso (el anterior deja de servir). (código, None) o (None, por qué no)."""
    ahora = time.time() if ahora is None else ahora
    with _candado:
        p = _pasos.get(_k(galleta))
        if not p or p["vence"] < ahora:
            return None, "Ese paso ya venció. Vuelve a entrar."
        if len(p["envios"]) >= MAX_ENVIOS:
            return None, "Ya se mandaron 3 códigos. Usa el último que te llegó o vuelve a entrar."
        if p["envios"] and ahora - p["envios"][-1] < ENTRE_ENVIOS:
            return None, f"Espera {int(ENTRE_ENVIOS - (ahora - p['envios'][-1])) + 1} segundos para pedir otro."
        codigo = f"{secrets.randbelow(10 ** 6):06d}"
        p["envios"].append(ahora)
        p["codigo_h"], p["codigo_vence"] = _hash_codigo(galleta, codigo), ahora + TTL_CODIGO
    return codigo, None


def marcar_correo(galleta, si, a="", error=""):
    with _candado:
        p = _pasos.get(_k(galleta))
        if p:
            p["mail"] = p["mail"] or bool(si)
            p["mail_a"] = a or p["mail_a"]
            p["mail_error"] = "" if si else (error or "No se pudo mandar el código por correo.")


def codigo_ok(galleta, codigo, ahora=None):
    """¿Es el código vigente de ESE paso? Si sí, ya no vuelve a servir."""
    ahora = time.time() if ahora is None else ahora
    codigo = re.sub(r"\s", "", str(codigo or ""))[:12]
    with _candado:
        p = _pasos.get(_k(galleta))
        if not p or not p["codigo_h"] or p["codigo_vence"] < ahora or not re.fullmatch(r"\d{6}", codigo):
            return False
        if not hmac.compare_digest(p["codigo_h"], _hash_codigo(galleta, codigo)):
            return False
        p["codigo_h"] = ""
    return True


def opciones(p, con_clave_propia=False, dueno=False):
    """Qué segundo paso se le enseña. Web: nunca Face ID. El código del correo (y, si no salió, por qué); el de la
    app autenticadora y la contraseña (si entró con Google) como alternativas. Nadie entra sin uno de ellos."""
    p = p or {}
    f = p.get("factores") or {}
    clave = p.get("via") != "clave" and (con_clave_propia or bool(f.get("clave")))
    return {"correo": bool(p.get("mail")), "a": p.get("mail_a") or "", "aviso": p.get("mail_error") or "",
            "codigo": bool(f.get("totp")), "clave": clave}


# ------------------------------------------------------------------ rutas (servidor.py las llama)
PAGINA_AVISO = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Ónix</title>
<style>:root{--f:#fff;--t:#0B0B0D;--t2:#6E6E73}@media (prefers-color-scheme:dark){:root{--f:#000;--t:#F4F4F6;--t2:#8E8E93}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--f);color:var(--t);font:17px/1.45 -apple-system,system-ui,sans-serif;text-align:center;padding:24px;box-sizing:border-box}
h1{font-size:24px;margin:0 0 12px}p{margin:0 auto;max-width:300px;color:var(--t2)}a{display:inline-block;margin-top:24px;color:var(--t);font-weight:600;text-decoration:none}</style></head>
<body><main><h1>__T__</h1><p>__P__</p><a href="/entrar">Ir a la entrada</a></main></body></html>"""


def _pagina(titulo, texto):
    return PAGINA_AVISO.replace("__T__", titulo).replace("__P__", texto)


def _galleta_paso(h):
    for parte in (h.headers.get("Cookie") or "").split(";"):
        k, _, v = parte.strip(" \t").partition("=")
        if k == GALLETA:
            return v
    return ""


def _cuerpo(h):
    largo = h._largo(64000)
    try:
        d = json.loads(h.rfile.read(largo) or b"{}") if largo else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def galleta_set(galleta, borrar=False):
    if borrar:
        return f"{GALLETA}=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict; Secure"
    return f"{GALLETA}={galleta}; Max-Age={TTL_PASO}; Path=/; HttpOnly; SameSite=Strict; Secure"


def _con_galleta(h, obj, galleta=None, borrar=False, entrar=False, codigo=200, verificado=False):
    """JSON con la galleta del segundo paso (o borrándola) y, si ya pasó, la sesión de la app."""
    b = json.dumps(obj, ensure_ascii=False).encode()
    h.send_response(codigo)
    h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Cache-Control", "no-store")
    if galleta:
        h.send_header("Set-Cookie", galleta_set(galleta))
    if borrar:
        h.send_header("Set-Cookie", galleta_set("", True))
    if entrar:
        h._poner_galleta(verificado=verificado)     # con el código del correo: ese dispositivo ya quedó confirmado
    h.send_header("Content-Length", str(len(b)))
    h.end_headers()
    h.wfile.write(b)


def es_dueno(cfg):
    return bool(cfg.get("entrar_con_clave") or cfg.get("dueno_correos"))


def mandar_correo(galleta, enviar):
    """Genera el código de ese paso y se lo pide mandar al portal. (salió, error, ¿fue por el límite?)."""
    if not paso(galleta):
        return False, "Ese paso ya venció. Vuelve a entrar.", True
    codigo, err = nuevo_codigo(galleta)
    if not codigo:
        return False, err, True
    try:
        r = enviar(codigo) if enviar else {"ok": False, "error": "No se pudo mandar el código por correo."}
    except Exception:
        r = {"ok": False, "error": "No se pudo mandar el código por correo."}
    ok = bool(r.get("ok"))
    marcar_correo(galleta, ok, str(r.get("correo") or "")[:80], str(r.get("error") or "")[:200])
    return ok, (None if ok else (r.get("error") or "No se pudo mandar el código por correo.")), False


def empezar(galleta, cfg, enviar):
    """Recién creado el paso: manda el primer código y dice qué enseñar."""
    if not paso(galleta):
        return None
    mandar_correo(galleta, enviar)
    return opciones(paso(galleta), bool(cfg.get("entrar_con_clave")), es_dueno(cfg))


def _anotar_entrada(S, SA, texto):
    try:
        SA.anotar(S.con, S._candado, "entrada", texto)
    except Exception:
        pass


def atender(h, S, ruta, metodo, SA, enviar=None):
    """True si la ruta era de la entrega y ya se contestó. S = el módulo servidor (CFG, con, _candado, _fallos);
    enviar(codigo) -> {"ok", "correo" (enmascarado), "error"}: el portal lo manda al correo de la cuenta."""
    if not ruta.startswith("/entrar/entrega"):
        return False
    cfg = S.CFG
    if metodo == "GET" and ruta == "/entrar/entrega":
        from urllib.parse import parse_qs, urlparse
        pase = (parse_qs(urlparse(h.path).query).get("e") or [""])[0]
        datos = revisar(cfg.get("portal_secreto") or "", pase, cfg.get("dueno_correos") or ())
        if not datos or not anotar(datos):
            h._html(_pagina("Ese link ya no sirve", "Vuelve a la entrada y toca «Continuar con Google» otra vez."), 401)
            return True
        # la misma pestaña que empezó (tiene el secreto) sigue sola; la hoja de la app de pantalla de inicio dice
        # «regresa a la app» (lo decide PAGINA_JS con lo que tiene guardado)
        pagina = getattr(S, "pagina_entrar", None)
        h._html(pagina() if pagina else _pagina("Listo, regresa a la app", "Cierra esta ventana y regresa a Ónix."))
        return True
    if metodo != "POST":
        h._json({"error": "no existe"}, 404)
        return True
    if h.headers.get("X-Onix") != "1":               # solo la propia página (otro sitio no puede poner este encabezado)
        h._json({"error": "origen"}, 403)
        return True
    d = _cuerpo(h)
    ahora, quien = time.time(), h._ip()
    if ruta == "/entrar/entrega/recoger":
        r = recoger(d.get("n"))
        if not r:
            h._json({"listo": False})
            return True
        g, e = r
        que = empezar(g, cfg, enviar)
        _con_galleta(h, {"listo": True, "pasos": que}, galleta=g)
        return True
    g = _galleta_paso(h)
    p = paso(g)
    if not p:
        _con_galleta(h, {"ok": False, "error": "Ese paso ya venció. Vuelve a entrar."}, borrar=True, codigo=401)
        return True
    que = opciones(p, bool(cfg.get("entrar_con_clave")), es_dueno(cfg))
    if ruta == "/entrar/entrega/reenviar":
        if not p["envios"]:
            h._json({"ok": False, "error": "Este paso no es con código por correo."}, 400)
            return True
        ok, err, limite = mandar_correo(g, enviar)
        h._json({"ok": True, "correo": (paso(g) or {}).get("mail_a") or ""} if ok else {"ok": False, "error": err},
                200 if ok else 429 if limite else 502)
        return True
    if sum(1 for t, q in S._fallos if q == quien and ahora - t < 600) >= 10:
        h._json({"ok": False, "error": "Demasiados intentos, espera unos minutos."}, 429)
        return True
    ok = False
    if ruta == "/entrar/entrega/correo" and que["correo"] and d.get("codigo"):
        ok = codigo_ok(g, d.get("codigo"))
    elif ruta == "/entrar/entrega/codigo" and que["codigo"] and d.get("codigo"):
        cod, j = SA.al_portal(cfg, "/api/llave/codigo", {"codigo": str(d["codigo"])[:20]}, firmado=True, ip=quien)
        if cod not in (200, 401):
            h._json({"ok": False, "error": j.get("error") or "No se pudo revisar tu código. Inténtalo en un momento."}, 502)
            return True
        ok = cod == 200 and bool(j.get("ok"))
    elif ruta == "/entrar/entrega/clave" and que["clave"] and d.get("clave"):
        clave = str(d["clave"])[:200]
        # con portal es SIEMPRE la contraseña de tu cuenta de onixpin.com (también la del dueño): antes al dueño se le
        # revisaba la vieja del panel y su contraseña de siempre salía «No es correcto»
        if not cfg.get("portal_url"):
            ok = bool(cfg.get("clave_panel")) and S._igual(clave.encode(), (cfg.get("clave_panel") or "").encode())
        else:
            cod, j = SA.al_portal(cfg, "/api/llave/clave", {"clave": clave}, firmado=True, ip=quien)
            if cod not in (200, 401):
                h._json({"ok": False, "error": j.get("error") or "No se pudo revisar tu contraseña. Inténtalo en un momento."}, 502)
                return True
            ok = cod == 200 and bool(j.get("ok"))
    else:
        h._json({"ok": False, "error": "Ese paso no aplica para tu cuenta."}, 400)
        return True
    if not ok:
        fallo(g)
        S._fallos.append((ahora, quien))
        time.sleep(1)
        quedan = paso(g)
        h._json({"ok": False, "error": "No es correcto. Revísalo e inténtalo otra vez." if quedan
                 else "Demasiados intentos. Vuelve a entrar."}, 401)
        return True
    cerrar(g)
    _anotar_entrada(S, SA, "Entró desde la web con " + ("Google" if p.get("via") == "google" else "su contraseña")
                    + " y su segundo paso")
    _con_galleta(h, {"ok": True, "url": "/"}, borrar=True, entrar=True, verificado=ruta == "/entrar/entrega/correo")
    return True


# ------------------------------------------------------------------ la página de entrada (servidor.py la pega)
# «Continuar con Google» guarda un secreto, va a Google con su huella (misma pestaña en Safari; en la app de pantalla
# de inicio, en la hoja) y pregunta hasta que termina; el segundo paso (código por correo) se hace aquí mismo.
PAGINA_JS = r"""<style>
.ent { display: none; } .ent.ver { display: block; } form.esperando > :not(.ent) { display: none; }
.ent h2 { font-size: 24px; line-height: 1.2; margin: 0 0 10px; }
.ent p { color: var(--t2); margin: 0 0 22px; }
.ent .rueda { width: 22px; height: 22px; border: 2px solid var(--l); border-top-color: var(--t); border-radius: 50%; margin: 0 0 20px; animation: gira 1s linear infinite; }
@keyframes gira { to { transform: rotate(360deg); } } @media (prefers-reduced-motion: reduce) { .ent .rueda { animation: none; } }
.ent .campo { margin: 0 0 12px; }
.ent .btn + .btn, .ent .campo + .btn { margin-top: 0; }
.ent .alt { margin-top: 28px; padding-top: 20px; border-top: 1px solid var(--l); }
.ent .alt p { font-size: 15px; margin: 0 0 12px; }
.ent .alt p:not(:first-child):not(.mal) { margin-top: 28px; }
.ent .mal { color: var(--mal); font-size: 15px; margin: 14px 2px 4px; }
.ent .mal:empty { display: none; }
.ent .liga { display: block; margin: 22px auto 0; padding: 8px 12px; background: none; border: 0; color: var(--t2); font: inherit; font-size: 15px; }
.ent .liga.chica { display: inline-block; margin: 6px 0 0; padding: 6px 0; }
</style>
<script>
(function () {
  if (/OnixApp/.test(navigator.userAgent)) return;          // la app nativa tiene su propio regreso (onix://)
  var solo = (window.navigator.standalone === true) || (window.matchMedia && matchMedia("(display-mode: standalone)").matches);
  var form = document.querySelector("form"), CL = "onix-entrega", vuelta = null, hasta = 0, reloj = null;
  if (!form) return;
  function b64(u) { return btoa(String.fromCharCode.apply(null, u)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); }
  function post(r, d) {
    return fetch(r, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Onix": "1" }, body: JSON.stringify(d || {}) })
      .then(function (x) { return x.text().then(function (t) { var j = {}; try { j = JSON.parse(t || "{}"); } catch (e) { j = { error: "Tu Ónix no contestó bien (" + x.status + "). Inténtalo en un momento." }; }
        if (!x.ok) throw new Error(j.error || "No se pudo"); return j; }); });
  }
  function guardado() { try { var g = JSON.parse(localStorage.getItem(CL) || "null"); return g && Date.now() - g.t < 180000 ? g : null; } catch (e) { return null; } }
  function olvidar() { try { localStorage.removeItem(CL); } catch (e) {} }
  var caja = document.createElement("div"); caja.className = "ent"; form.appendChild(caja);
  function pantalla(html) { caja.innerHTML = html; caja.classList.add("ver"); form.classList.add("esperando"); }
  function cancelar() {
    olvidar(); clearTimeout(vuelta); clearInterval(reloj); caja.classList.remove("ver"); form.classList.remove("esperando"); caja.innerHTML = "";
    if (location.pathname !== "/entrar" && location.pathname !== "/") location.replace("/entrar");
  }
  function liga() { var b = caja.querySelector(".liga:not(.chica)"); if (b) b.onclick = cancelar; }
  // el segundo paso se venció (10 min, o Ónix se reinició en medio): de regreso al principio, donde tu contraseña sí
  // sirve. Antes se quedaba en «Ese paso ya venció» y ni la contraseña de abajo dejaba entrar (usa el mismo paso).
  // El dueño empieza en el portal (onixpin.com); un cliente, en esta misma pantalla
  function reiniciar() {
    olvidar(); clearTimeout(vuelta); clearInterval(reloj); clearTimeout(caduca);
    if (window.__onixInicio) { location.replace(window.__onixInicio); return; }
    location.replace("/entrar?vencio=1");
  }
  var caduca = null;
  function esperar() {
    pantalla('<div class="rueda" aria-hidden="true"></div><h2>Termina con Google</h2><p>' + (solo ? "Cuando acabes en la ventana de Google, ciérrala y regresa aquí." : "Un momento…") + '</p><button type="button" class="liga">Cancelar</button>');
    liga(); hasta = Date.now() + 180000; preguntar();
  }
  function preguntar() {
    clearTimeout(vuelta);
    var g = guardado();
    if (!g) { if (!caja.querySelector("input")) cancelar(); return; }
    post("/entrar/entrega/recoger", { n: g.n }).then(function (j) {
      if (j.listo) { olvidar(); if (j.entro) { location.replace(j.url || "/"); return; } segundo(j.pasos || {}); return; }
      if (Date.now() < hasta) vuelta = setTimeout(preguntar, 2000); else cancelar();
    }).catch(function () { if (Date.now() < hasta) vuelta = setTimeout(preguntar, 3000); });
  }
  function listo(j) { location.replace(j.url || "/"); }
  function esc(t) { return String(t || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function segundo(p) {
    var h = '<h2>Confirma que eres tú</h2>', alt = "", hay = p.correo || p.codigo || p.clave;
    if (p.correo) {
      h += '<p>Se mandó un código a tu correo' + (p.a ? ' (' + esc(p.a) + ')' : '') + '. Escríbelo aquí.</p>' +
        '<input class="campo" id="ent-mail" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="Código de 6 dígitos" aria-label="Código que te llegó al correo">' +
        '<button type="button" class="btn entrar" id="ent-mail-b">Confirmar</button>' +
        '<p class="mal" id="ent-mal-mail" role="alert"></p>' +
        '<button type="button" class="liga chica" id="ent-otra">Mandar otro código</button>';
    } else {
      h += '<p>No se pudo mandar el código por correo.</p><p class="mal" id="ent-mal-mail" role="alert">' + esc(p.aviso || "") + '</p>' +
        '<button type="button" class="liga chica" id="ent-otra">Intentar otra vez</button>';
    }
    if (p.codigo) alt += '<p>O con el código de tu app autenticadora:</p><input class="campo" id="ent-cod" inputmode="numeric" autocomplete="one-time-code" placeholder="Código de tu app" aria-label="Código de tu app autenticadora"><button type="button" class="btn otra" id="ent-cod-b">Confirmar código</button><p class="mal" id="ent-mal-cod" role="alert"></p>';
    if (p.clave) alt += '<p>O con tu contraseña:</p><input class="campo" id="ent-clave" type="password" autocomplete="current-password" placeholder="Contraseña" aria-label="Contraseña"><button type="button" class="btn otra" id="ent-clave-b">Entrar con contraseña</button><p class="mal" id="ent-mal-clave" role="alert"></p>' +
      (window.__onixPortal ? '<a class="liga chica olvide" href="' + window.__onixPortal + '/olvide">Olvidé mi contraseña</a>' : '');
    if (alt) h += '<div class="alt">' + alt + '</div>';
    if (!hay) h += '<p>Mientras, entra desde la app de Ónix para iPhone.</p>';
    h += '<button type="button" class="liga">Cancelar</button>';
    pantalla(h); liga();
    function limpiar() { caja.querySelectorAll(".mal").forEach(function (m) { m.textContent = ""; m.style.color = ""; }); }
    clearTimeout(caduca);
    caduca = setTimeout(function () {             // antes de que truene al picar: avisa y lleva al principio
      pantalla('<h2>Se acabó el tiempo</h2><p>Por seguridad este paso dura 10 minutos. Entra otra vez y te llega un código nuevo.</p>' +
        '<button type="button" class="btn entrar" id="ent-otra-vez">Entrar otra vez</button>');
      caja.querySelector("#ent-otra-vez").onclick = reiniciar;
    }, 590000);
    function falla(donde) { return function (e) { if (e && /venci/.test(e.message || "")) { reiniciar(); return; }
      limpiar(); var m = caja.querySelector("#ent-mal-" + donde); if (m) m.textContent = (e && e.message) || "No se pudo.";
      caja.querySelectorAll("button").forEach(function (b) { if (b.id !== "ent-otra") b.disabled = false; }); }; }
    function enter(i, b) { if (i && b) i.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); b.click(); } }); }
    var ci = caja.querySelector("#ent-mail"), cb = caja.querySelector("#ent-mail-b"), otra = caja.querySelector("#ent-otra");
    var t = 30;
    function cuenta() { var base = p.correo ? "Mandar otro código" : "Intentar otra vez"; otra.disabled = t > 0; otra.textContent = t > 0 ? base + " (" + t + ")" : base; }
    function arrancar() { clearInterval(reloj); t = 30; cuenta(); reloj = setInterval(function () { t--; cuenta(); if (t <= 0) clearInterval(reloj); }, 1000); }
    arrancar();
    if (cb) {
      cb.onclick = function () { var v = ci.value.replace(/\s/g, ""); if (!v) return; cb.disabled = true; limpiar(); post("/entrar/entrega/correo", { codigo: v }).then(listo).catch(falla("mail")); };
      enter(ci, cb);
      ci.addEventListener("input", function () { if (/^\d{6}$/.test(ci.value.replace(/\s/g, ""))) cb.click(); });
      setTimeout(function () { try { ci.focus(); } catch (e) {} }, 50);
    }
    otra.onclick = function () {
      otra.disabled = true; limpiar();
      var m = caja.querySelector("#ent-mal-mail");
      post("/entrar/entrega/reenviar").then(function (j) {
        if (!p.correo) { var q = {}; for (var k in p) q[k] = p[k]; q.correo = true; q.a = j.correo || p.a; q.aviso = ""; segundo(q); return; }
        m.textContent = "Listo, se mandó otro."; m.style.color = "var(--t2)"; arrancar();
      }).catch(function (e) { if (/venci/.test(e.message || "")) { reiniciar(); return; }
        m.textContent = e.message; if (/3 códigos/.test(e.message)) { otra.hidden = true; } else { otra.disabled = false; } });
    };
    var kb = caja.querySelector("#ent-cod-b"), ki = caja.querySelector("#ent-cod");
    if (kb) { kb.onclick = function () { if (!ki.value) return; kb.disabled = true; limpiar(); post("/entrar/entrega/codigo", { codigo: ki.value.replace(/\s/g, "") }).then(listo).catch(falla("cod")); }; enter(ki, kb); }
    var lb = caja.querySelector("#ent-clave-b"), li = caja.querySelector("#ent-clave");
    if (lb) { lb.onclick = function () { if (!li.value) return; lb.disabled = true; limpiar(); post("/entrar/entrega/clave", { clave: li.value }).then(listo).catch(falla("clave")); }; enter(li, lb); }
  }
  window.onixSegundoPaso = segundo;
  function ir(a) {
    if (!window.crypto || !crypto.subtle) { location.href = a.href; return; }
    var n = b64(crypto.getRandomValues(new Uint8Array(32)));
    try { localStorage.setItem(CL, JSON.stringify({ n: n, t: Date.now() })); } catch (x) { location.href = a.href; return; }
    crypto.subtle.digest("SHA-256", new TextEncoder().encode(n)).then(function (d) {
      var hx = Array.prototype.map.call(new Uint8Array(d), function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
      var url = a.href + (a.href.indexOf("?") < 0 ? "?" : "&") + "entrega=" + hx;
      if (!solo) { location.href = url; return; }        // Safari: misma pestaña, al volver sigue sola
      esperar();
      var w = null; try { w = window.open(url, "_blank"); } catch (x) {}
      if (!w) location.href = url;
    });
  }
  document.querySelectorAll("a[data-red]").forEach(function (a) {
    a.addEventListener("click", function (e) { e.preventDefault(); ir(a); });
  });
  if (window.__onixPaso) { segundo(window.__onixPaso); return; }      // después de tu contraseña: el código por correo
  if (location.pathname === "/entrar/entrega") {
    if (guardado()) esperar();
    else pantalla('<h2>Listo, regresa a la app</h2><p>Cierra esta ventana. En la app de Ónix te falta confirmar que eres tú.</p>');
    return;
  }
  if (guardado()) esperar();                             // regresó de la hoja (o la app se recargó): sigue preguntando
  else if (/[?&]google=1/.test(location.search)) { var a = document.querySelector('a[data-red="google"]'); if (a) ir(a); }
  document.addEventListener("visibilitychange", function () { if (!document.hidden && guardado()) { hasta = Math.max(hasta, Date.now() + 60000); preguntar(); } });
})();
</script>"""
