"""Seguridad de la app de cada Ónix (lo usa servidor.py): sesiones con dispositivo, «Tus sesiones», aviso de
dispositivo nuevo con «No fui yo», reautenticación antes de lo delicado, llaves de acceso (Face ID) a través del
portal y la «Actividad» de la cuenta.

- Sesiones cortas: la galleta dura 30 días, se cae a los 14 sin usarse y cambia sola cada 12 h (la anterior sirve
  2 minutos más para las peticiones que ya iban en camino). En la base solo va la huella; cada sesión tiene un id
  público (sid) para enseñarla y cerrarla sin exponer la galleta.
- Dispositivo: otra galleta (onix_disp, al azar, 400 días) dice «este cel ya entró antes». Si entra uno nuevo, a
  los demás les llega un aviso con «No fui yo», que cierra esa sesión y todas las demás y pide volver a confirmar.
- Dispositivo nuevo en la Ónix de un cliente: la sesión nace «pendiente» y solo puede abrir la app y confirmar con
  un código de 6 dígitos que llega al correo de la cuenta (15 minutos, 5 intentos). Y cada plan deja tener la app
  abierta en cierto número de dispositivos: con el tope lleno, para entrar en otro hay que cerrar uno (como Adobe).
  Así la cuenta no se presta: el dueño tendría que pasar cada código y aun así hay tope.
- Reautenticación: lo delicado (cambiar llaves, ver contraseñas, agregar compu, descargar o borrar tus datos) pide
  haber confirmado con Face ID (llave de acceso) o tu contraseña en los últimos 5 minutos.
- Actividad: se guarda en la nube (nube.db), fuera del alcance de tus compus: ellas solo pueden AGREGAR acciones
  del agente, nunca leer, cambiar ni borrar. Los textos se guardan sin correos, teléfonos ni números completos.
"""
import hashlib
import hmac
import json
import re
import secrets
import time
import urllib.error
import urllib.request

DIAS_GALLETA = 30
INACTIVA_DIAS = 14
ROTAR_HORAS = 12
GRACIA_ROTACION = 120
REAUTH_SEG = 300
ACTIVIDAD_DIAS = 365

_listo = set()      # bases ya preparadas (por ruta: las pruebas usan varias)


def preparar(c):
    """Columnas nuevas de sesiones_app (la tabla vieja tenía h, creada, vence) y las tablas de actividad."""
    clave = c.execute("PRAGMA database_list").fetchone()[2]
    if clave in _listo:
        return
    cols = {r[1] for r in c.execute("PRAGMA table_info(sesiones_app)")}
    for col, tipo in (("sid", "TEXT"), ("disp", "TEXT"), ("nombre", "TEXT"), ("ip", "TEXT"), ("ultima", "REAL"),
                      ("reauth", "REAL"), ("previa", "TEXT"), ("rotada", "REAL"), ("rot_ok", "INTEGER"), ("pendiente", "INTEGER"),
                      ("cod_h", "TEXT"), ("cod_vence", "REAL"), ("cod_intentos", "INTEGER"), ("cod_ok", "INTEGER"),
                      ("cod_mandado", "REAL")):
        if col not in cols:
            c.execute(f"ALTER TABLE sesiones_app ADD COLUMN {col} {tipo}")   # sql-seguro: nombres fijos de esta tupla
    c.execute("CREATE INDEX IF NOT EXISTS sesiones_previa ON sesiones_app(previa)")
    c.execute("UPDATE sesiones_app SET sid = lower(hex(randomblob(8))) WHERE sid IS NULL")
    c.execute("CREATE TABLE IF NOT EXISTS dispositivos (h TEXT PRIMARY KEY, nombre TEXT, primera REAL, ultima REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS actividad (t REAL, tipo TEXT, texto TEXT, origen TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS actividad_t ON actividad(t)")
    c.commit()                     # quien abrió la conexión puede no usar «with»: que no se pierda
    _listo.add(clave)


def _h(t):
    return hashlib.sha256((t or "").encode()).hexdigest()


# ------------------------------------------------------------------ dispositivo (de dónde entra)
def nombre_dispositivo(ua):
    """«iPhone · App de Ónix», «Mac · Chrome»… solo para que lo reconozcas, nunca para decidir nada."""
    ua = ua or ""
    so = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua
          else "Mac" if "Macintosh" in ua else "Windows" if "Windows" in ua else "Linux" if "Linux" in ua else "Otro")
    if "OnixApp" in ua or ("iPhone" in ua and "Safari" not in ua):
        nav = "App de Ónix"
    elif "Edg/" in ua:
        nav = "Edge"
    elif "CriOS" in ua or "Chrome/" in ua:
        nav = "Chrome"
    elif "FxiOS" in ua or "Firefox/" in ua:
        nav = "Firefox"
    elif "Safari/" in ua:
        nav = "Safari"
    else:
        nav = "Navegador"
    return f"{so} · {nav}"


def _ip_corta(ip):
    """La IP sin el último pedazo (para reconocer la red sin guardar la dirección exacta)."""
    ip = str(ip or "")
    if ":" in ip:
        return ":".join(ip.split(":")[:3]) + ":…"
    partes = ip.split(".")
    return ".".join(partes[:3]) + ".…" if len(partes) == 4 else ""


# ------------------------------------------------------------------ sesiones
def nueva(con, candado, disp="", ua="", ip="", verificar=False, tope=None):
    """Crea la sesión (recién confirmada: cuenta como reautenticada 5 min). Regresa (galleta, sid, ¿dispositivo nuevo?).

    verificar: un dispositivo que nunca había entrado (y no es el primero de la cuenta) queda «pendiente» hasta que
    ponga el código que llega al correo. tope: cuántos dispositivos deja el plan con la app abierta; si ya están
    todos, la sesión queda pendiente (sin código que pedir) hasta que cierre uno."""
    t = secrets.token_urlsafe(32)
    sid = secrets.token_hex(8)
    ahora = time.time()
    nombre = nombre_dispositivo(ua)
    hd = _h(disp) if disp else ""
    with candado, con() as c:
        preparar(c)
        c.execute("DELETE FROM sesiones_app WHERE vence < ? OR COALESCE(ultima, creada) < ?",
                  (ahora, ahora - INACTIVA_DIAS * 86400))
        conocido = bool(hd) and bool(c.execute("SELECT 1 FROM dispositivos WHERE h = ?", (hd,)).fetchone())
        hay = c.execute("SELECT COUNT(*) FROM dispositivos").fetchone()[0] > 0
        nuevo = not conocido and hay                 # el primero de todos no es «nuevo» (no hay a quién avisarle)
        falta_codigo = bool(verificar) and nuevo
        lleno = bool(tope) and not falta_codigo and _activos(c, hd, ahora) >= int(tope)
        pendiente = 1 if (falta_codigo or lleno) else 0
        c.execute("INSERT INTO sesiones_app (h, creada, vence, sid, disp, nombre, ip, ultima, reauth, rotada, pendiente, "
                  "cod_ok) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (_h(t), ahora, ahora + DIAS_GALLETA * 86400, sid, hd, nombre, _ip_corta(ip), ahora, ahora, ahora,
                   pendiente, 0 if falta_codigo else 1))
        if hd and not falta_codigo:
            _anotar_dispositivo(c, hd, nombre, ahora)
    return t, sid, nuevo


def _anotar_dispositivo(c, hd, nombre, ahora):
    if c.execute("SELECT 1 FROM dispositivos WHERE h = ?", (hd,)).fetchone():
        c.execute("UPDATE dispositivos SET ultima = ?, nombre = ? WHERE h = ?", (ahora, nombre, hd))
    else:
        c.execute("INSERT INTO dispositivos VALUES (?,?,?,?)", (hd, nombre, ahora, ahora))


def _filas_activas(c, sin_disp, ahora):
    """Las sesiones confirmadas y vivas, una por dispositivo (la más reciente), sin las del dispositivo sin_disp."""
    filas = c.execute("SELECT sid, disp, nombre, ip, creada, ultima FROM sesiones_app WHERE vence > ? AND "
                      "COALESCE(ultima, creada) >= ? AND COALESCE(pendiente, 0) = 0 ORDER BY COALESCE(ultima, creada) DESC",
                      (ahora, ahora - INACTIVA_DIAS * 86400)).fetchall()
    vistos, salida = set(), []
    for r in filas:
        llave = r["disp"] or ("sid:" + (r["sid"] or ""))
        if (sin_disp and r["disp"] == sin_disp) or llave in vistos:
            continue
        vistos.add(llave)
        salida.append(r)
    return salida


def _activos(c, sin_disp, ahora):
    return len(_filas_activas(c, sin_disp, ahora))


def por_sid(con, sid):
    with con() as c:
        preparar(c)
        r = c.execute("SELECT * FROM sesiones_app WHERE sid = ?", (str(sid or "")[:40],)).fetchone()
    return dict(r) if r else None


def dispositivos_activos(con, sin_sid=""):
    """Para la pantalla «Ya tienes tu tope»: los dispositivos con la app abierta (sin el que está entrando)."""
    ahora = time.time()
    with con() as c:
        preparar(c)
        yo = c.execute("SELECT disp FROM sesiones_app WHERE sid = ?", (sin_sid,)).fetchone() if sin_sid else None
        filas = _filas_activas(c, (yo["disp"] if yo else "") or "", ahora)
    return [{"id": r["sid"] or "", "nombre": r["nombre"] or "Sesión de antes", "red": r["ip"] or "",
             "ultima": r["ultima"] or r["creada"]} for r in filas]


def contar_activos(con):
    with con() as c:
        preparar(c)
        return _activos(c, "", time.time())


# ------------------------------------------------------------------ confirmar un dispositivo nuevo
COD_MINUTOS = 15
COD_INTENTOS = 5
COD_ESPERA = 60                 # segundos entre un correo y el siguiente


def nuevo_codigo(con, candado, sid):
    """Un código de 6 dígitos para esa sesión pendiente (en la base solo su huella). (código, "") o ("", por qué no)."""
    ahora = time.time()
    with candado, con() as c:
        preparar(c)
        r = c.execute("SELECT pendiente, cod_ok, cod_mandado FROM sesiones_app WHERE sid = ?", (sid,)).fetchone()
        if not r or not r["pendiente"] or r["cod_ok"]:
            return "", "Este dispositivo no necesita código."
        falta = COD_ESPERA - (ahora - (r["cod_mandado"] or 0))
        if falta > 0:
            return "", f"Espera {int(falta) + 1} segundos para pedir otro."
        codigo = f"{secrets.randbelow(10 ** 6):06d}"
        c.execute("UPDATE sesiones_app SET cod_h = ?, cod_vence = ?, cod_intentos = 0, cod_mandado = ? WHERE sid = ?",
                  (_h(sid + ":" + codigo), ahora + COD_MINUTOS * 60, ahora, sid))
    return codigo, ""


def olvidar_envio(con, candado, sid):
    """El correo no salió: que pueda pedir otro ya, sin esperar el minuto."""
    with candado, con() as c:
        c.execute("UPDATE sesiones_app SET cod_mandado = 0, cod_h = NULL WHERE sid = ?", (sid,))


def revisar_codigo(con, candado, sid, codigo):
    """"ok", "mal", "vencido" (pide otro) o "intentos" (5 fallos: pide otro)."""
    codigo = "".join(ch for ch in str(codigo or "") if ch.isdigit())[:6]
    ahora = time.time()
    with candado, con() as c:
        preparar(c)
        r = c.execute("SELECT cod_h, cod_vence, cod_intentos FROM sesiones_app WHERE sid = ? AND pendiente = 1",
                      (sid,)).fetchone()
        if not r or not r["cod_h"] or (r["cod_vence"] or 0) < ahora:
            return "vencido"
        if (r["cod_intentos"] or 0) >= COD_INTENTOS:
            c.execute("UPDATE sesiones_app SET cod_h = NULL WHERE sid = ?", (sid,))
            return "intentos"
        if len(codigo) == 6 and hmac.compare_digest(r["cod_h"], _h(sid + ":" + codigo)):
            c.execute("UPDATE sesiones_app SET cod_ok = 1, cod_h = NULL WHERE sid = ?", (sid,))
            return "ok"
        n = (r["cod_intentos"] or 0) + 1
        c.execute("UPDATE sesiones_app SET cod_intentos = ? WHERE sid = ?", (n, sid))
        if n >= COD_INTENTOS:
            c.execute("UPDATE sesiones_app SET cod_h = NULL WHERE sid = ?", (sid,))
            return "intentos"
        return "mal"


def activar(con, candado, sid, tope=None):
    """Ya puso su código (o es un dispositivo conocido): entra si cabe en el tope. "ok", "lleno" o "falta_codigo"."""
    ahora = time.time()
    with candado, con() as c:
        preparar(c)
        r = c.execute("SELECT pendiente, cod_ok, disp, nombre FROM sesiones_app WHERE sid = ?", (sid,)).fetchone()
        if not r:
            return "falta_codigo"
        if not r["pendiente"]:
            return "ok"
        if not r["cod_ok"]:
            return "falta_codigo"
        if tope and _activos(c, r["disp"] or "", ahora) >= int(tope):
            return "lleno"
        c.execute("UPDATE sesiones_app SET pendiente = 0, reauth = ? WHERE sid = ?", (ahora, sid))
        if r["disp"]:
            _anotar_dispositivo(c, r["disp"], r["nombre"] or "", ahora)
    return "ok"


def cerrar_dispositivo(con, candado, objetivo, actual_sid):
    """Cierra la app en otro dispositivo (todas sus sesiones). Nunca el que la pide. Regresa cuántas cerró."""
    objetivo = str(objetivo or "")[:40]
    if not objetivo or objetivo == actual_sid:
        return 0
    with candado, con() as c:
        r = c.execute("SELECT disp FROM sesiones_app WHERE sid = ? AND COALESCE(pendiente, 0) = 0", (objetivo,)).fetchone()
        if not r:
            return 0
        if r["disp"]:
            return c.execute("DELETE FROM sesiones_app WHERE disp = ? AND sid IS NOT ?", (r["disp"], actual_sid)).rowcount
        return c.execute("DELETE FROM sesiones_app WHERE sid = ?", (objetivo,)).rowcount


def buscar(con, t):
    """La sesión de esa galleta (viva) o None.

    La galleta anterior a una rotación sigue sirviendo mientras el cel no use la nueva (rot_ok = 0): si la respuesta
    que traía la nueva se perdió (una espera larga que iOS cortó al mandar la app al fondo), antes a los 2 minutos te
    sacaba y había que volver a entrar (2 dic 2026). En cuanto llega la nueva, la anterior ya solo vale 2 minutos más
    (las peticiones que ya iban en camino)."""
    if not t or len(t) > 100:
        return None
    ahora = time.time()
    with con() as c:
        preparar(c)
        r = c.execute("SELECT * FROM sesiones_app WHERE h = ? AND vence > ?", (_h(t), ahora)).fetchone()
        por_previa = False
        if r is None:
            r = c.execute("SELECT * FROM sesiones_app WHERE previa = ? AND vence > ? AND (rotada > ? OR COALESCE(rot_ok, 1) = 0)",
                          (_h(t), ahora, ahora - GRACIA_ROTACION)).fetchone()
            por_previa = r is not None
        elif r["previa"] and r["rot_ok"] is not None and not r["rot_ok"]:
            c.execute("UPDATE sesiones_app SET rot_ok = 1 WHERE sid = ?", (r["sid"],))   # el cel ya trae la nueva
    if r is None:
        return None
    r = dict(r)
    if (r.get("ultima") or r.get("creada") or 0) < ahora - INACTIVA_DIAS * 86400:
        return None
    r["_por_previa"] = por_previa
    return r


def tocar(con, candado, fila, ip="", rotar=True):
    """Marca «usada ahora» (a lo más una vez por minuto) y, si ya le toca, la rota. Regresa la galleta nueva o None.

    rotar=False en las esperas largas (bandeja y avisos): esas respuestas son las que iOS corta al mandar la app al
    fondo, y la galleta nueva se perdía con ellas. Si el cel sigue llegando con la anterior pasada la gracia (no le llegó
    la nueva), se le da otra nueva en esta respuesta; la anterior sigue sirviendo hasta que use alguna."""
    ahora = time.time()
    nueva_t = None
    if fila.get("_por_previa"):
        if not rotar or (fila.get("rotada") or 0) > ahora - GRACIA_ROTACION or not fila.get("h"):
            return None                                  # la nueva va en camino (o no es buen momento): nada
        nueva_t = secrets.token_urlsafe(32)
        with candado, con() as c:
            # solo la primera de varias peticiones que llegan juntas con la de antes da una nueva (las demás, nada):
            # si cada una diera la suya, el cel se quedaba con una que ya no era la buena y te sacaba
            n = c.execute("UPDATE sesiones_app SET h = ?, rotada = ?, ultima = ?, ip = ? WHERE sid = ? AND previa = ? "
                          "AND COALESCE(rotada, 0) < ?",
                          (_h(nueva_t), ahora, ahora, _ip_corta(ip) or fila.get("ip"), fila.get("sid"),
                           fila.get("previa"), ahora - GRACIA_ROTACION)).rowcount
        return nueva_t if n else None
    if rotar and (fila.get("rotada") or fila.get("creada") or 0) < ahora - ROTAR_HORAS * 3600 and fila.get("h"):
        nueva_t = secrets.token_urlsafe(32)
        with candado, con() as c:
            n = c.execute("UPDATE sesiones_app SET h = ?, previa = ?, rotada = ?, rot_ok = 0, ultima = ?, ip = ?, vence = ? "
                          "WHERE h = ?", (_h(nueva_t), fila["h"], ahora, ahora, _ip_corta(ip) or fila.get("ip"),
                                          ahora + DIAS_GALLETA * 86400, fila["h"])).rowcount
        return nueva_t if n else None
    if (fila.get("ultima") or 0) < ahora - 60:
        with candado, con() as c:
            c.execute("UPDATE sesiones_app SET ultima = ?, ip = ? WHERE sid = ?",
                      (ahora, _ip_corta(ip) or fila.get("ip"), fila.get("sid")))
    return None


def listar(con, actual_sid=""):
    with con() as c:
        preparar(c)
        filas = c.execute("SELECT sid, nombre, ip, creada, ultima, pendiente FROM sesiones_app WHERE vence > ? "
                          "ORDER BY COALESCE(ultima, creada) DESC", (time.time(),)).fetchall()
    return [{"id": r["sid"] or "", "nombre": r["nombre"] or "Sesión de antes", "red": r["ip"] or "",
             "creada": r["creada"], "ultima": r["ultima"] or r["creada"], "actual": bool(actual_sid) and r["sid"] == actual_sid,
             "sin_confirmar": bool(r["pendiente"])}
            for r in filas]


def cerrar_sid(con, candado, sid):
    with candado, con() as c:
        return c.execute("DELETE FROM sesiones_app WHERE sid = ?", (str(sid or "")[:40],)).rowcount


def cerrar_demas(con, candado, actual_sid):
    with candado, con() as c:
        return c.execute("DELETE FROM sesiones_app WHERE sid IS NOT ? OR sid IS NULL", (actual_sid or "",)).rowcount


def marcar_reauth(con, candado, sid, cuando=None):
    with candado, con() as c:
        c.execute("UPDATE sesiones_app SET reauth = ? WHERE sid = ?", (time.time() if cuando is None else cuando, sid))


def reauth_ok(fila):
    return bool(fila) and (fila.get("reauth") or 0) > time.time() - REAUTH_SEG


# ------------------------------------------------------------------ actividad
_PATRONES = [
    (re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})"), r"\1***@\2"),
    (re.compile(r"(?:(?:\+|00)\d{1,3}[\s.-]?)?(?:\d[\s.-]?){6,}(\d{2})"), r"•••• \1"),
    (re.compile(r"(https?://[^\s?#]+)[?#]\S*"), r"\1"),
    (re.compile(r"(?i)\b(sk|pk|ghp|xox[bap]|AKIA|AIza)[-_A-Za-z0-9]{8,}"), "[llave tapada]"),
]


def tapar(texto):
    """Sin datos sensibles en claro: correos, teléfonos y números largos, llaves y parámetros de links."""
    s = " ".join(str(texto or "").split())[:400]
    for p, r in _PATRONES:
        s = p.sub(r, s)
    return s[:200]


TIPOS = ("entrada", "sesion", "seguridad", "compu", "correo", "whatsapp", "llamada", "compra", "pago", "archivo",
         "mensaje", "datos", "agente")


def anotar(con, candado, tipo, texto, origen="nube"):
    tipo = tipo if tipo in TIPOS else "agente"
    ahora = time.time()
    with candado, con() as c:
        preparar(c)
        c.execute("INSERT INTO actividad VALUES (?,?,?,?)", (ahora, tipo, tapar(texto), str(origen or "")[:40]))
        c.execute("DELETE FROM actividad WHERE t < ?", (ahora - ACTIVIDAD_DIAS * 86400,))


def actividad(con, limite=200, antes=None):
    with con() as c:
        preparar(c)
        filas = c.execute("SELECT t, tipo, texto, origen FROM actividad WHERE t < ? ORDER BY t DESC LIMIT ?",
                          (antes or time.time() + 1, max(1, min(int(limite), 500)))).fetchall()
    return [dict(r) for r in filas]


# ------------------------------------------------------------------ portal (llaves de acceso, segundo paso)
def firma_portal(cfg):
    """Encabezados firmados para pedirle al portal algo de ESTA cuenta (sin que el navegador diga quién es)."""
    slug, sec = cfg.get("slug") or "", cfg.get("portal_secreto") or ""
    ts = str(int(time.time()))
    f = hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest() if sec else ""
    return {"X-Onix-Slug": slug, "X-Onix-Ts": ts, "X-Onix-Firma": f}


PORTAL_LOCAL = "http://127.0.0.1:8700"     # el portal vive en este mismo servidor (cloudflared también llega aquí)
_UA = "OnixNube/1 (+https://onixpin.com)"


def _a_donde(cfg):
    """[(base, Host)] en orden: primero el portal por dentro (127.0.0.1, sin pasar por Cloudflare, que a veces frena
    peticiones de servidor con su página de «verificando»), luego la dirección pública. Con portal_local = "0" o un
    portal que ya es local, solo esa."""
    import os
    import urllib.parse
    portal = (cfg.get("portal_url") or "").rstrip("/")
    local = str(cfg.get("portal_local") or os.environ.get("ONIX_PORTAL_LOCAL") or "").rstrip("/")
    u = urllib.parse.urlparse(portal)
    if local == "0" or u.scheme != "https" or (u.hostname or "") in ("127.0.0.1", "localhost", "::1") or u.port:
        return [(portal, None)]
    return [(local or PORTAL_LOCAL, u.hostname), (portal, None)]


def al_portal(cfg, ruta, datos, firmado=False, origen="", ip="", espera=20, extra=None):
    """POST JSON al portal. Regresa (código, dict). Nunca deja en el log lo que mandó. Si el portal contesta algo
    que no es JSON (una página de Cloudflare, un 404 de un portal sin actualizar), el error dice cuál fue."""
    import logging
    log = logging.getLogger("onix-nube")
    if not (cfg.get("portal_url") or "").strip():
        return 503, {"error": "Esta Ónix no tiene portal."}
    cuerpo = json.dumps(datos).encode()
    ultimo = (502, {"error": "El portal no contesta. Inténtalo en un momento."})
    for base, host in _a_donde(cfg):
        h = {"Content-Type": "application/json", "User-Agent": _UA}
        if host:
            h["Host"] = host
            h["X-Forwarded-Proto"] = "https"
        if firmado:
            h.update(firma_portal(cfg))
        if extra:
            h.update(extra)
        if origen:
            h["Origin"] = origen
        if ip:
            h["CF-Connecting-IP"] = ip
        req = urllib.request.Request(base + ruta, cuerpo, h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=espera if not host else min(espera, 10)) as r:
                crudo = r.read()
                try:
                    return r.status, json.loads(crudo or b"{}")
                except ValueError:
                    log.warning("Portal %s: contestó %s sin JSON (%s)", ruta, r.status, r.headers.get("Content-Type"))
                    return 502, {"error": f"El portal contestó algo raro en {ruta}. ¿Ya subiste los clientes (SUBIR_A_CLIENTES)?"}
        except urllib.error.HTTPError as e:
            crudo = e.read() or b""
            try:
                return e.code, json.loads(crudo or b"{}")
            except ValueError:
                tipo, servidor = e.headers.get("Content-Type") or "", (e.headers.get("Server") or "").lower()
                log.warning("Portal %s: %s sin JSON (%s, %s)", ruta, e.code, tipo, servidor or "?")
                if "cloudflare" in servidor:
                    ultimo = (502, {"error": f"Cloudflare frenó la petición a tu portal ({e.code}). Inténtalo en un momento."})
                elif e.code == 404:
                    ultimo = (502, {"error": "Tu portal todavía no tiene esto. Sube los clientes (SUBIR_A_CLIENTES) y vuelve a intentar."})
                else:
                    ultimo = (502, {"error": f"El portal contestó {e.code} sin datos. Inténtalo en un momento."})
                if not host:
                    return ultimo
        except Exception as e:
            log.info("Portal %s por %s: %s", ruta, "dentro" if host else "fuera", e.__class__.__name__)
    return ultimo


# ------------------------------------------------------------------ lo que se le pone a la página de entrada
BOTON_ENTRAR = """<button type="button" class="btn otra" id="con-llave" draggable="false">Entrar con Face ID</button>
<p id="msg-llave" style="min-height:1em;font-size:13px;opacity:.75;margin:6px 0 0"></p>
<script>(function(){
// Solo en la app nativa de Ónix. El botón sale solo si en este cel ya se usó o activó Face ID: si no hay llave, iOS enseñaba «usar una llave de otro
// dispositivo» (un QR) y parecía que pedía algo raro. Sin la marca, la llave del llavero se ofrece sola al tocar el
// campo (autollenado de iOS) y si no hay, no sale nada.
var b=document.getElementById('con-llave'),m=document.getElementById('msg-llave');
// La versión web (navegador o app de pantalla de inicio) no ofrece Face ID: su segundo paso es el código al cel.
if(!window.PublicKeyCredential||!/OnixApp/.test(navigator.userAgent)){b.style.display='none';m.style.display='none';return}
var tiene=false;try{tiene=localStorage.getItem('onix-faceid')==='1'}catch(e){}
function a(s){s=s.replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';var r=atob(s),u=new Uint8Array(r.length);for(var i=0;i<r.length;i++)u[i]=r.charCodeAt(i);return u.buffer}
function c(b){var u=new Uint8Array(b),s='';for(var i=0;i<u.length;i++)s+=String.fromCharCode(u[i]);return btoa(s).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'')}
function p(r,d){return fetch(r,{method:'POST',credentials:'include',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(function(x){return x.json().then(function(j){if(!x.ok)throw new Error(j.error||'No se pudo');return j})})}
function usar(modo){return p('/api/llave/entrar/opciones',{}).then(function(j){var o=j.opciones;o.challenge=a(o.challenge);
var q={publicKey:o};if(modo)q.mediation=modo;
return navigator.credentials.get(q).then(function(k){var r=k.response;
return p('/api/llave/entrar',{t:j.t,credencial:{id:k.id,rawId:c(k.rawId),type:k.type,response:{clientDataJSON:c(r.clientDataJSON),authenticatorData:c(r.authenticatorData),signature:c(r.signature),userHandle:r.userHandle?c(r.userHandle):''}}})})})
.then(function(j){try{localStorage.setItem('onix-faceid','1')}catch(e){}location.href=j.url||'/'})}
if(!tiene){b.style.display='none';
 if(PublicKeyCredential.isConditionalMediationAvailable)PublicKeyCredential.isConditionalMediationAvailable().then(function(ok){
  var f=document.getElementById('e')||document.getElementById('c');if(!ok||!f)return;
  f.setAttribute('autocomplete',f.getAttribute('autocomplete')+' webauthn');usar('conditional').catch(function(){})}).catch(function(){});
 return}
b.onclick=function(){m.textContent='';b.disabled=true;
usar('').catch(function(e){b.disabled=false;m.textContent=(e&&e.name==='NotAllowedError')?'Se canceló.':(e&&e.message)||'No se pudo.'})}})();</script>"""
