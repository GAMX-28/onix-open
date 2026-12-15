"""El portal de Ónix: las cuentas de los clientes (nube de GAMZ). Uno por servidor.

    sudo /opt/onix/venv/bin/python nube/portal.py                  lo deja corriendo nube/clientes.py portal (servicio onix-portal)
    sudo python3 nube/portal.py vincular rodrigo correo@x.com     une un cliente que ya existía a una cuenta (le llega un
                                                                   correo para ponerse contraseña)

Qué hace:
  /registro   crear cuenta con nombre, correo y contraseña -> se crea su Ónix solo (clientes.py alta) y entra
  /entrar     correo y contraseña -> a su app, ya adentro
  /olvide     «olvidé mi contraseña»: un link por correo que dura una hora
  /google     entrar o registrarse con Google (y de paso el permiso de leer su Gmail y su Calendario, para Ónix)
  /apple      entrar o registrarse con Apple
  /api/entrar la pantalla de entrada de la app de cada cliente le pregunta aquí (correo y contraseña)

Cómo entra a su app: el portal firma una «sesión» (correo, cuándo vence) con el secreto de ESE cliente (está en su
nube.json y en clientes.json, solo root) y lo manda a https://su-app/entrar?sesion=...; su servidor la revisa y deja
la galleta de siempre. Nada de contraseñas viaja a los servidores de los clientes.

Lo que guarda (/opt/onix/cuentas.db, solo root): correo, nombre, la contraseña con scrypt (nunca en claro), a qué Ónix
pertenece, y el refresh token de Google si entró con Google (para que su Ónix lea su correo y agenda).

Secretos (en /opt/onix/secretos, solo root; nunca por chat):
  correo.json   {"proveedor": "resend", "clave": "...", "de": "Ónix <hola@onixpin.com>"}   ver correo_salida.py (nunca un Gmail)
  google.json   {"client_id": "...", "client_secret": "..."}               Google Cloud > Credenciales > ID de cliente OAuth
  apple.json    {"team_id", "client_id", "key_id", "key_path"}             Apple Developer > Sign in with Apple
"""
import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import direcciones as DI          # corre desde nube/ (como script)
except ImportError:                   # pragma: no cover - importado como paquete
    from nube import direcciones as DI
sys.path.insert(0, str(Path(__file__).resolve().parent))
import portal_llaves as PL  # noqa: E402  (llaves de acceso / Face ID)
import portal_dividir as PD  # noqa: E402  (dividir gastos: grupos con link y QR)
import portal_cuenta as PC  # noqa: E402  (la página «Tu cuenta»)
import cifrado as CI  # noqa: E402  tokens de Google y Spotify cifrados con una llave por cliente
import entrega as EN  # noqa: E402  Google desde la app de pantalla de inicio (PWA): la entrega a su Ónix
import portal_cobros as PCB  # noqa: E402  tu plan: Mercado Pago, el aviso (webhook) y /api/plan
import portal_admin as PA  # noqa: E402  tus suscriptores (solo la Ónix de Alex, desde su app)



class _ServidorLimitado(ThreadingHTTPServer):
    """Hilos con tope: un montón de conexiones a la vez (o colgadas a propósito) ya no tumba el servidor; las de más
    reciben 503 al instante y se cierran."""
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, *a, maximo=256, **k):
        self._cupo = threading.BoundedSemaphore(maximo)
        super().__init__(*a, **k)

    def process_request(self, request, client_address):
        if not self._cupo.acquire(blocking=False):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 2\r\n"
                                b"Connection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._cupo.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._cupo.release()

class _PeticionMala(ValueError):
    """Algo que mandó el cliente no sirve (cuerpo, tamaño, JSON): se contesta con este código, sin traza."""
    def __init__(self, codigo=400, texto="Petición inválida"):
        super().__init__(texto)
        self.codigo, self.texto = codigo, texto


def _objeto(crudo, defecto=b"{}"):
    """El cuerpo JSON de una petición, que tiene que ser un objeto ({...}); si no, _PeticionMala (400)."""
    v = json.loads(crudo or defecto)
    if not isinstance(v, dict):
        raise _PeticionMala(400, "Se esperaba un objeto JSON")
    return v


def _igual(a, b):
    """Comparación en tiempo constante que nunca revienta: con texto no ASCII (un token raro en una cabecera)
    hmac.compare_digest(str, str) lanzaba TypeError antes de revisar la llave."""
    a = a if isinstance(a, (bytes, bytearray)) else str(a if a is not None else "").encode("utf-8", "surrogatepass")
    b = b if isinstance(b, (bytes, bytearray)) else str(b if b is not None else "").encode("utf-8", "surrogatepass")
    return hmac.compare_digest(a, b)


BASE = Path(os.environ.get("ONIX_BASE") or "/opt/onix")
def _ruta_db():
    """La base de cuentas. Con el portal sin root (clientes.py asegurar-portal) vive en /opt/onix/portal/ (carpeta del
    usuario onix-portal: SQLite necesita escribir su diario junto a la base); antes, en /opt/onix."""
    if os.environ.get("ONIX_PORTAL_DB"):
        return Path(os.environ["ONIX_PORTAL_DB"])
    nueva = BASE / "portal" / "cuentas.db"
    return nueva if nueva.parent.is_dir() else BASE / "cuentas.db"


DB = _ruta_db()
SECRETOS = BASE / "secretos"
REGISTRO = BASE / "clientes.json"
CLIENTES_PY = Path(__file__).resolve().parent / "clientes.py"
PUERTO = int(os.environ.get("ONIX_PORTAL_PUERTO") or 8700)
NOMBRE = "Ónix"
SESION_DIAS = 30                  # se renueva al usarla (como las apps), hasta un tope:
SESION_TOPE_DIAS = 90             # pasando esto hay que volver a entrar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("onix-portal")
_candado = threading.Lock()
_fallos = []                      # (t, ip) de contraseñas equivocadas, para frenar a quien adivina
_solicitudes_ip = []              # (t, ip) de «Pedir invitación», para que nadie llene la lista
_comentarios_ip = []              # (t, ip) de la caja de comentarios: su propio límite, aparte del de invitaciones
WEB = Path(__file__).resolve().parent / "web"     # la página de onixpin.com y sus fuentes
MANIFIESTO_PORTAL = json.dumps({
    "name": "Ónix", "short_name": "Ónix", "start_url": "/?ir=1", "scope": "/", "display": "standalone",
    "background_color": "#0F1211", "theme_color": "#0F1211", "lang": "es-MX",
    "icons": [{"src": "/web/icono-180.png", "sizes": "180x180", "type": "image/png"},
              {"src": "/web/icono.svg", "sizes": "any", "type": "image/svg+xml"}],
}, ensure_ascii=False).encode()
WEB_TIPOS = {".html": "text/html; charset=utf-8", ".ttf": "font/ttf", ".woff2": "font/woff2", ".svg": "image/svg+xml",
             ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json",
             ".json": "application/json"}


# ------------------------------------------------------------------ datos
def con():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA secure_delete = ON")        # lo que se borra (un token, una cuenta) se sobrescribe en el archivo
    return c


def preparar():
    BASE.mkdir(parents=True, exist_ok=True)
    with con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS cuentas (id TEXT PRIMARY KEY, correo TEXT UNIQUE, nombre TEXT, hash TEXT,
                                                slug TEXT, google_sub TEXT, apple_sub TEXT, google_refresh TEXT,
                                                creada REAL, verificada INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS sesiones (token TEXT PRIMARY KEY, cuenta TEXT, expira REAL);
            CREATE TABLE IF NOT EXISTS enlaces (token TEXT PRIMARY KEY, cuenta TEXT, tipo TEXT, expira REAL);
            CREATE TABLE IF NOT EXISTS estados (estado TEXT PRIMARY KEY, datos TEXT, expira REAL);
            CREATE TABLE IF NOT EXISTS codigos (cuenta TEXT, tipo TEXT, hash TEXT, expira REAL, intentos INTEGER DEFAULT 0,
                                                mandado REAL, PRIMARY KEY (cuenta, tipo));
            CREATE TABLE IF NOT EXISTS pendientes (token TEXT PRIMARY KEY, cuenta TEXT, motivo TEXT, datos TEXT,
                                                   expira REAL, intentos INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS conexiones (slug TEXT, red TEXT, refresh TEXT, correo TEXT, t REAL,
                                                   PRIMARY KEY (slug, red));
            CREATE TABLE IF NOT EXISTS slugs_retirados (slug TEXT PRIMARY KEY, t REAL);
            CREATE TABLE IF NOT EXISTS solicitudes (correo TEXT PRIMARY KEY, nombre TEXT, uso TEXT, nota TEXT,
                                                    ip TEXT, t REAL, invitado REAL);
            CREATE TABLE IF NOT EXISTS comentarios (id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT, nombre TEXT,
                                                    correo TEXT, ip TEXT, t REAL);
        """)
        if "creada" not in {r[1] for r in c.execute("PRAGMA table_info(sesiones)")}:
            c.execute("ALTER TABLE sesiones ADD COLUMN creada REAL")
        cols = {r[1] for r in c.execute("PRAGMA table_info(cuentas)")}
        for col, tipo in (("totp", "TEXT"), ("respaldo", "TEXT"), ("totp_desde", "REAL"), ("totp_ultimo", "INTEGER"),
                          ("direccion", "TEXT"), ("direccion_elegida", "INTEGER")):
            if col not in cols:
                c.execute(f"ALTER TABLE cuentas ADD COLUMN {col} {tipo}")   # sql-seguro: col/tipo de la tupla fija de arriba
    PL.preparar(sys.modules[__name__])
    PD.preparar(sys.modules[__name__])
    PCB.preparar(sys.modules[__name__])
    PA.preparar(sys.modules[__name__])
    _cifrar_lo_de_antes()
    try:
        DB.chmod(0o600)
    except OSError:
        pass


def _cifrar_lo_de_antes():
    """Los tokens que quedaron en claro (antes de cifrar) se cifran con la llave de su cliente. Una vez y listo."""
    n = 0
    with _candado, con() as c:
        CI.preparar(c)
        for r in c.execute("SELECT slug, red, refresh FROM conexiones WHERE refresh IS NOT NULL AND refresh != '' "
                           "AND refresh NOT LIKE 'v1:%'").fetchall():
            c.execute("UPDATE conexiones SET refresh = ? WHERE slug = ? AND red = ?",
                      (CI.cifrar(c, SECRETOS, r["slug"], r["red"], r["refresh"]), r["slug"], r["red"]))
            n += 1
        for r in c.execute("SELECT id, google_refresh FROM cuentas WHERE google_refresh IS NOT NULL AND google_refresh != '' "
                           "AND google_refresh NOT LIKE 'v1:%'").fetchall():
            c.execute("UPDATE cuentas SET google_refresh = ? WHERE id = ?",
                      (CI.cifrar(c, SECRETOS, "cuenta:" + r["id"], "google", r["google_refresh"]), r["id"]))
            n += 1
    if n:                                          # que el texto claro de antes no quede en páginas libres del archivo
        c = con()
        try:
            c.isolation_level = None
            c.execute("VACUUM")
        except sqlite3.DatabaseError:
            pass
        finally:
            c.close()
        log.info("Tokens de antes cifrados: %s", n)


def _refresh_de_cuenta(fila):
    """El token con el que entró con Google (cifrado con la llave de esa cuenta), en claro solo en memoria."""
    if not fila or not fila["google_refresh"]:
        return None
    with con() as c:
        return CI.descifrar(c, SECRETOS, "cuenta:" + fila["id"], "google", fila["google_refresh"])


def registro():
    try:
        return json.loads(REGISTRO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"dominio": "", "clientes": {}}


def secreto(nombre):
    try:
        return json.loads((SECRETOS / nombre).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def dominio():
    return registro().get("dominio") or ""


def url_portal():
    """Dónde está el portal: con dominio propio, https://dominio; por Tailscale, el mismo nombre con su puerto (9143)."""
    r = registro()
    d = r.get("dominio") or ""
    if not d:
        return f"http://127.0.0.1:{PUERTO}"
    return f"https://{d}:{PUERTO + 443}" if r.get("modo") == "tailscale" else f"https://{d}"


# ------------------------------------------------------------------ contraseñas y sesiones
# scrypt N=2^17, r=8, p=1 (lo que pide OWASP); los hashes viejos (N=2^14, «sal$hash») se siguen aceptando y se
# vuelven a guardar con el nuevo la próxima vez que esa persona entra bien.
SCRYPT_N = 2 ** 17
_MAXMEM = 256 * 1024 * 1024
# Cada hash usa 128 MB: sin tope, 100 intentos al mismo tiempo pedirían más de 12 GB y tumbarían el servidor compartido.
# Como mucho 2 a la vez; el que no alcanza lugar en 10 s se rechaza (cuenta como intento fallido) sin gastar memoria.
_SCRYPT_LUGARES = threading.BoundedSemaphore(2)


def _scrypt(clave, sal, n):
    if not _SCRYPT_LUGARES.acquire(timeout=10):
        raise RuntimeError("portal ocupado")
    try:
        return hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=n, r=8, p=1, dklen=32, maxmem=_MAXMEM)
    finally:
        _SCRYPT_LUGARES.release()


def hash_clave(clave, sal=None):
    sal = sal or secrets.token_bytes(16)
    h = _scrypt(clave, sal, SCRYPT_N)
    return "s17$" + base64.b64encode(sal).decode() + "$" + base64.b64encode(h).decode()


def clave_ok(clave, guardado):
    try:
        partes = guardado.split("$")
        if partes[0] == "s17":
            sal, h, n = partes[1], partes[2], SCRYPT_N
        else:
            sal, h, n = partes[0], partes[1], 2 ** 14
        nuevo = _scrypt(clave, base64.b64decode(sal), n)
        return _igual(nuevo, base64.b64decode(h))
    except Exception:
        return False


def clave_vieja(guardado):
    return bool(guardado) and not guardado.startswith("s17$")


_HASH_FALSO = None


def gastar_tiempo(clave):
    """Si el correo no existe, igual se hace un hash: así no se sabe por lo que tarda si un correo tiene cuenta."""
    global _HASH_FALSO
    if _HASH_FALSO is None:
        _HASH_FALSO = hash_clave(secrets.token_hex(8))
    clave_ok(clave or "x", _HASH_FALSO)


COMUNES = {"12345678", "123456789", "1234567890", "password", "contraseña", "qwertyui", "11111111", "00000000",
           "iloveyou", "password1", "12341234", "87654321", "abcdefgh", "abcd1234", "qwerty123", "1q2w3e4r", "asdfghjk",
           "mexico123", "teamo123", "contrasena", "123123123", "88888888", "a1234567", "onix1234"}


def clave_debil(clave):
    """NIST: sin reglas raras (mayúsculas, símbolos), pero de 8 o más, máximo 128, y que no esté en filtraciones.
    Se revisa contra Have I Been Pwned por k-anonimato (solo viajan 5 letras del hash); si no contesta, se deja pasar."""
    if len(clave) < 8:
        return "La contraseña va de 8 letras o más."
    if len(clave) > 128:
        return "Esa contraseña es demasiado larga (máximo 128)."
    if clave.lower() in COMUNES:
        return "Esa contraseña es de las más usadas. Escoge otra."
    try:
        h = hashlib.sha1(clave.encode("utf-8")).hexdigest().upper()
        req = urllib.request.Request("https://api.pwnedpasswords.com/range/" + h[:5], headers={"Add-Padding": "true",
                                                                                               "User-Agent": "Onix-portal"})
        with urllib.request.urlopen(req, timeout=4) as r:
            for linea in r.read().decode().splitlines():
                suf, _, n = linea.partition(":")
                if suf == h[5:] and int(n or 0) > 0:
                    return "Esa contraseña apareció en filtraciones de otras páginas. Escoge otra."
    except Exception:
        pass
    return ""


# ------------------------------------------------------------------ freno por cuenta (además del de por dirección)
_por_cuenta = {}                   # correo -> [veces seguidas mal, hasta cuándo esperar]


def cuenta_frenada(correo):
    v = _por_cuenta.get(correo)
    return bool(v and v[1] > time.time())


def fallo_cuenta(correo):
    """Cada error seguido en una cuenta la frena un rato que crece (5 → 1 min, 8 → 5 min, 10+ → 15 min)."""
    v = _por_cuenta.setdefault(correo, [0, 0])
    v[0] += 1
    espera = 900 if v[0] >= 10 else 300 if v[0] >= 8 else 60 if v[0] >= 5 else 0
    v[1] = time.time() + espera


def acierto_cuenta(correo):
    _por_cuenta.pop(correo, None)


def nueva_sesion(cuenta_id):
    t = secrets.token_urlsafe(32)
    with _candado, con() as c:
        c.execute("INSERT INTO sesiones (token, cuenta, expira, creada) VALUES (?, ?, ?, ?)",
                  (t, cuenta_id, time.time() + SESION_DIAS * 86400, time.time()))
        c.execute("DELETE FROM sesiones WHERE expira < ?", (time.time(),))
    return t


def cuenta_de_sesion(token):
    if not token:
        return None
    ahora = time.time()
    with con() as c:
        r = c.execute("SELECT c.*, s.creada AS s_creada FROM sesiones s JOIN cuentas c ON c.id = s.cuenta "
                      "WHERE s.token = ? AND s.expira > ?", (token, ahora)).fetchone()
        if r:
            tope = (r["s_creada"] or ahora) + SESION_TOPE_DIAS * 86400
            c.execute("UPDATE sesiones SET expira = ? WHERE token = ?", (min(ahora + SESION_DIAS * 86400, tope), token))
    return dict(r) if r else None


def enlace(cuenta_id, tipo, horas=1):
    t = secrets.token_urlsafe(24)
    with _candado, con() as c:
        c.execute("INSERT INTO enlaces VALUES (?, ?, ?, ?)", (t, cuenta_id, tipo, time.time() + horas * 3600))
        c.execute("DELETE FROM enlaces WHERE expira < ?", (time.time(),))
    return t


def tomar_enlace(token, tipo):
    with _candado, con() as c:
        r = c.execute("SELECT cuenta FROM enlaces WHERE token = ? AND tipo = ? AND expira > ?",
                      (token, tipo, time.time())).fetchone()
        if r:
            c.execute("DELETE FROM enlaces WHERE token = ?", (token,))
    return r["cuenta"] if r else None


# ------------------------------------------------------------------ códigos por correo (verificar la cuenta)
CODIGO_MIN = 10
_mandados = {}                    # cuenta -> cuándo se le mandaron códigos (tope por hora)


def _pimienta():
    """Una llave que vive en secretos/ (no en la base): si alguien se llevara cuentas.db, con las huellas de los
    códigos de respaldo no podría probar combinaciones sin ella."""
    ruta = SECRETOS / "pimienta"
    try:
        return ruta.read_bytes()
    except FileNotFoundError:                    # (si existe pero no se puede leer, mejor fallar que hacer otra)
        SECRETOS.mkdir(parents=True, exist_ok=True)
        llave = secrets.token_bytes(32)
        with os.fdopen(os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:   # 600 desde el inicio
            f.write(llave)
        return llave


def _h(texto):
    return hmac.new(_pimienta(), ("onix-codigo|" + texto).encode(), "sha256").hexdigest()


def nuevo_codigo(cuenta_id, tipo):
    """6 números que se mandan por correo; se guarda solo su huella. Regresa el código o None si se pidió hace <60 s."""
    ahora = time.time()
    with _candado, con() as c:
        r = c.execute("SELECT mandado FROM codigos WHERE cuenta = ? AND tipo = ?", (cuenta_id, tipo)).fetchone()
        if r and r["mandado"] and ahora - r["mandado"] < 60:
            return None
        hora = [t for t in _mandados.get(cuenta_id, []) if ahora - t < 3600]
        if len(hora) >= 6:                            # nadie necesita más de 6 códigos en una hora
            return None
        _mandados[cuenta_id] = hora + [ahora]
        cod = f"{secrets.randbelow(10 ** 6):06d}"
        c.execute("INSERT OR REPLACE INTO codigos VALUES (?, ?, ?, ?, 0, ?)", (cuenta_id, tipo, _h(cod), ahora + CODIGO_MIN * 60, ahora))
    return cod


def _muchos_codigos(cuenta_id):
    """¿Ya se le mandaron los 6 de la hora? (para no decirle «hace menos de un minuto» cuando no es eso)"""
    ahora = time.time()
    return len([t for t in _mandados.get(cuenta_id, []) if ahora - t < 3600]) >= 6


def revisar_codigo(cuenta_id, tipo, cod):
    """True si es el bueno (y se borra). Después de 5 equivocados se tira: hay que pedir otro."""
    cod = re.sub(r"\D", "", cod or "")
    with _candado, con() as c:
        r = c.execute("SELECT * FROM codigos WHERE cuenta = ? AND tipo = ?", (cuenta_id, tipo)).fetchone()
        if not r or r["expira"] < time.time() or r["intentos"] >= 5:
            return False
        if _igual(r["hash"], _h(cod)):
            c.execute("DELETE FROM codigos WHERE cuenta = ? AND tipo = ?", (cuenta_id, tipo))
            return True
        c.execute("UPDATE codigos SET intentos = intentos + 1 WHERE cuenta = ? AND tipo = ?", (cuenta_id, tipo))
    return False


def nuevo_pendiente(cuenta_id, motivo, datos=None, minutos=15):
    """Un paso a medias (verificar correo, el segundo paso al entrar): un token corto que dice de quién es."""
    t = secrets.token_urlsafe(24)
    with _candado, con() as c:
        c.execute("DELETE FROM pendientes WHERE expira < ?", (time.time(),))
        c.execute("INSERT INTO pendientes VALUES (?, ?, ?, ?, ?, 0)", (t, cuenta_id, motivo, json.dumps(datos or {}), time.time() + minutos * 60))
    return t


def ver_pendiente(t, motivo):
    with con() as c:
        r = c.execute("SELECT * FROM pendientes WHERE token = ? AND motivo = ? AND expira > ?", (t or "", motivo, time.time())).fetchone()
    return dict(r, datos=json.loads(r["datos"] or "{}")) if r else None


def fallo_pendiente(t):
    """Un código equivocado en un paso a medias: a los 6 se cierra y hay que empezar de nuevo."""
    with _candado, con() as c:
        c.execute("UPDATE pendientes SET intentos = intentos + 1 WHERE token = ?", (t,))
        c.execute("DELETE FROM pendientes WHERE token = ? AND intentos >= 6", (t,))


def cerrar_pendiente(t):
    with _candado, con() as c:
        c.execute("DELETE FROM pendientes WHERE token = ?", (t,))


def cuenta_por_id(cid):
    with con() as c:
        r = c.execute("SELECT * FROM cuentas WHERE id = ?", (cid,)).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------------ verificación en dos pasos (app de códigos)
def totp_nuevo_secreto():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def totp(secreto_b32, t=None, paso=0):
    clave = base64.b32decode(secreto_b32 + "=" * (-len(secreto_b32) % 8))
    n = int((t or time.time()) // 30) + paso
    h = hmac.new(clave, n.to_bytes(8, "big"), "sha1").digest()
    o = h[-1] & 15
    return f"{(int.from_bytes(h[o:o + 4], 'big') & 0x7FFFFFFF) % 10 ** 6:06d}"


def totp_paso(secreto_b32, cod):
    """El paso de 30 s al que corresponde el código (o None)."""
    cod = re.sub(r"\D", "", cod or "")
    if len(cod) != 6:
        return None
    base = int(time.time() // 30)
    for k in (-1, 0, 1):
        if _igual(totp(secreto_b32, paso=k), cod):
            return base + k
    return None


def totp_ok(secreto_b32, cod):
    return totp_paso(secreto_b32, cod) is not None


def totp_enlace(secreto_b32, correo):
    """otpauth://: en iPhone, tocarlo abre Contraseñas y guarda el código ahí mismo (sin apps extra)."""
    etiqueta = urllib.parse.quote(f"{NOMBRE}:{correo}")
    return f"otpauth://totp/{etiqueta}?secret={secreto_b32}&issuer={urllib.parse.quote(NOMBRE)}&algorithm=SHA1&digits=6&period=30"


def nuevos_respaldos():
    """10 códigos de un solo uso por si pierdes el teléfono. Se enseñan una vez; se guardan solo sus huellas."""
    alfabeto = "abcdefghjkmnpqrstuvwxyz23456789"              # sin 0/o ni 1/l/i: que no se confundan al copiarlos
    cods = ["".join(secrets.choice(alfabeto) for _ in range(5)) + "-" + "".join(secrets.choice(alfabeto) for _ in range(5))
            for _ in range(10)]
    return cods, json.dumps([_h(x) for x in cods])


def usar_respaldo(cuenta, cod):
    cod = re.sub(r"[^a-z0-9]", "", (cod or "").lower())
    cod = cod[:5] + "-" + cod[5:] if len(cod) == 10 else cod
    try:
        hs = json.loads(cuenta.get("respaldo") or "[]")
    except ValueError:
        hs = []
    h = _h(cod)
    if h not in hs:
        return False
    hs.remove(h)
    with _candado, con() as c:                       # se marca usado de una vez (no se puede usar dos veces a la par)
        n = c.execute("UPDATE cuentas SET respaldo = ? WHERE id = ? AND respaldo = ?",
                      (json.dumps(hs), cuenta["id"], cuenta.get("respaldo"))).rowcount
    return n == 1


def segundo_paso_ok(cuenta, cod):
    if not cuenta.get("totp"):
        return False
    paso = totp_paso(cuenta["totp"], cod)
    if paso is not None:
        if paso <= (cuenta.get("totp_ultimo") or 0):          # ese mismo código ya se usó: no sirve otra vez
            return False
        with _candado, con() as c:
            c.execute("UPDATE cuentas SET totp_ultimo = ? WHERE id = ?", (paso, cuenta["id"]))
        return True
    return usar_respaldo(cuenta, cod)


# ------------------------------------------------------------------ la Ónix de cada cuenta
_ocupadas_cache = {"t": 0.0, "v": set(), "e": set()}


def direcciones_ocupadas(menos_cuenta=None):
    """(direcciones, esqueletos) que ya son de alguien, que alguien tuvo o que alguien apartó al registrarse: nunca
    se repiten. Se arma igual para cualquier pregunta (no depende de cuál se busca: no se puede medir con el tiempo
    de respuesta quién la tiene). Caché de 10 s."""
    ahora = time.time()
    if menos_cuenta is None and ahora - _ocupadas_cache["t"] < 10:
        return _ocupadas_cache["v"], _ocupadas_cache["e"]
    r = registro()
    v = set(r.get("retiradas") or [])
    for slug, c in (r.get("clientes") or {}).items():
        v |= {slug, str(c.get("host", "")).split(".")[0]} | {x.get("d") for x in c.get("viejas") or [] if x.get("d")}
    d = r.get("dueno") or {}
    v |= {d.get("slug"), str(d.get("host_publico", "")).split(".")[0]}
    with con() as c:
        for row in c.execute("SELECT id, slug, direccion FROM cuentas"):
            if row["id"] == menos_cuenta:
                continue
            v |= {row["slug"], row["direccion"]}
        v |= {row["slug"] for row in c.execute("SELECT slug FROM slugs_retirados")}
    v = {x for x in v if x}
    e = {DI.esqueleto(x) for x in v}
    if menos_cuenta is None:
        _ocupadas_cache.update(t=ahora, v=v, e=e)
    return v, e


def direccion_ocupada(d, menos_cuenta=None, propia=None):
    """¿Ya es de alguien (o se ve igual que una de alguien: «ana-1opez» frente a «ana-lopez»)? propia: la que ya tiene
    esta misma persona (no cuenta contra ella)."""
    v, e = direcciones_ocupadas(menos_cuenta)
    if propia:
        v = v - {propia}
        e = {DI.esqueleto(x) for x in v}
    return d in v or DI.esqueleto(d) in e


def slug_libre(nombre, correo):
    """La dirección que le toca si no escoge: la primera sugerencia libre a partir de su nombre (ana, analopez,
    ana-lopez, alopez…). Nunca con un número corrido: «ana-2» delata cuántos clientes hay."""
    return DI.primera_libre(nombre, correo, ocupada=direccion_ocupada)


def dominio_de_clientes():
    r = registro()
    return r.get("dominio_clientes") or r.get("dominio") or "onixpin.com"


def info_direccion(c):
    """{direccion, elegida, puede, razon, dueno, creada} de una cuenta. Antes de crear su Ónix: la que apartó."""
    slug = c.get("slug")
    r = registro()
    if not slug:
        return {"direccion": c.get("direccion") or "", "elegida": bool(c.get("direccion_elegida")), "puede": True,
                "dueno": False, "creada": False}
    if (r.get("dueno") or {}).get("slug") == slug:
        return {"direccion": slug, "elegida": True, "puede": False, "dueno": True, "creada": True}
    k = (r.get("clientes") or {}).get(slug) or {}
    actual = str(k.get("host", "")).split(".")[0] or slug
    elegida, cambios = bool(k.get("elegida")), int(k.get("cambios") or 0)
    if r.get("modo") == "tailscale":
        return {"direccion": actual, "elegida": elegida, "puede": False, "razon": "Tu Ónix no usa dirección propia.",
                "dueno": False, "creada": True}
    puede = not (elegida and cambios >= 1)
    return {"direccion": actual, "elegida": elegida, "puede": puede, "razon": "" if puede else "Ya la cambiaste una vez.",
            "dueno": False, "creada": True}


def _texto_direccion(c):
    d = info_direccion(c).get("direccion")
    return f"{d}.{dominio_de_clientes()}" if d else "Todavía no la escoges"


def sugerencias_de(c):
    propia = info_direccion(c).get("direccion")
    return DI.sugerencias(c.get("nombre") or "", c.get("correo") or "",
                          ocupada=lambda d: d == propia or direccion_ocupada(d, menos_cuenta=c["id"], propia=propia))


def cambiar_direccion(c, nueva):
    """Aparta (antes de crear su Ónix) o cambia (después) la dirección de una cuenta. Regresa (ok, mensaje)."""
    m = DI.motivo(nueva)
    if m:
        return False, m
    info = info_direccion(c)
    if info.get("dueno"):
        return False, "Esa no se cambia aquí."
    if not info.get("puede"):
        return False, info.get("razon") or "Ya no se puede cambiar."
    if nueva == info.get("direccion"):
        return True, "Ya es tu dirección."
    if direccion_ocupada(nueva, menos_cuenta=c["id"], propia=info.get("direccion")):
        return False, "Esa ya no está libre."
    if not info.get("creada"):
        with _candado, con() as db:
            db.execute("UPDATE cuentas SET direccion = ?, direccion_elegida = 1 WHERE id = ?", (nueva, c["id"]))
        _ocupadas_cache["t"] = 0
        return True, f"Listo: {nueva}.{dominio_de_clientes()}"
    ok, detalle = _clientes_py("direccion", c["slug"], nueva=nueva)
    _ocupadas_cache["t"] = 0
    if not ok:
        log.warning("Cambio de dirección de %s a %s: %s", c["slug"], nueva, detalle)
        return False, "No se pudo cambiar ahorita. Intenta en un rato."
    log.info("Cuenta %s: dirección %s -> %s", c["correo"], info.get("direccion"), nueva)
    mandar_aviso(c["correo"], f"Cambiaste la dirección de tu {NOMBRE}", f"Tu {NOMBRE} tiene dirección nueva",
                 [f"Ahora está en https://{nueva}.{dominio_de_clientes()}.",
                  f"La de antes ({info.get('direccion')}.{dominio_de_clientes()}) te manda a la nueva 30 días y luego deja de existir.",
                  "Si no fuiste tú, cambia tu contraseña ahora mismo."])
    return True, f"Listo: ahora es {nueva}.{dominio_de_clientes()}"


def redireccion_vieja(host):
    """Una dirección que alguien dejó: los primeros 30 días manda a la nueva; después, nada (""). None si el host no
    es la dirección de un cliente (el portal mismo, Tailscale, localhost)."""
    host = (host or "").split(":")[0].strip().lower().rstrip(".")
    base = dominio_de_clientes()
    r = registro()
    if r.get("modo") != "cloudflare" or not host.endswith("." + base):
        return None
    etiqueta = host[: -len(base) - 1]
    if etiqueta == "www":
        return None
    ahora = time.time()
    for c in (r.get("clientes") or {}).values():
        for v in c.get("viejas") or []:
            if v.get("d") == etiqueta:
                return f"https://{c['host']}" if v.get("hasta", 0) > ahora else ""
    return ""


_libre_ip = {}                    # quién -> [t]: «¿está libre?» con tope, para que no sirva para listar clientes


def tope_libre(quien, n=40, ventana=60):
    ahora = time.time()
    lista = [t for t in _libre_ip.get(quien, []) if ahora - t < ventana]
    if len(lista) >= n:
        _libre_ip[quien] = lista
        return True
    lista.append(ahora)
    _libre_ip[quien] = lista
    if len(_libre_ip) > 5000:
        for k in list(_libre_ip)[:2500]:
            _libre_ip.pop(k, None)
    return False


def invitado(correo):
    """¿Esta persona puede crear su Ónix? Con el portal ya abierto a internet, cada Ónix nueva es un usuario de Linux,
    dos servicios y (si se presta) tu llave de Claude: por eso es solo con invitación, hasta que haya cobro y cuotas.
    secretos/invitados.json: {"correos": ["ana@gmail.com"], "abierto": false, "prestar_llave": true}"""
    inv = secreto("invitados.json")
    if inv.get("abierto") is True:
        return True
    correo = (correo or "").strip().lower()
    if correo in {str(x).strip().lower() for x in inv.get("correos") or []}:
        return True
    try:                                             # los que aceptaste o invitaste desde tu app (Suscriptores)
        with con() as c:
            return bool(c.execute("SELECT 1 FROM solicitudes WHERE lower(correo) = ? AND invitado IS NOT NULL "
                                  "AND denegada IS NULL", (correo,)).fetchone())
    except sqlite3.Error:
        return False


NO_INVITADO = ("Por ahora Ónix es solo con invitación. Si te invitaron, usa el mismo correo al que te llegó; "
               "si no, pídela en onixpin.com.")
# lista blanca: nada de ` | ; $ { } que en una terminal se vuelven comandos
CORREO_OK = re.compile(r"^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}$", re.I)
USOS = {"escuela": "Escuela", "trabajo": "Trabajo", "negocio": "Mi negocio", "personal": "Personal", "otro": "Otro"}


def guardar_solicitud(correo, nombre, uso, nota, ip):
    """«Pedir invitación» de onixpin.com. True si es nueva (para avisarte), False si ya la había pedido."""
    with con() as c:
        if c.execute("SELECT 1 FROM solicitudes WHERE correo=?", (correo,)).fetchone():
            c.execute("UPDATE solicitudes SET nombre=?, uso=?, nota=? WHERE correo=?", (nombre, uso, nota, correo))
            return False
        c.execute("INSERT INTO solicitudes (correo, nombre, uso, nota, ip, t) VALUES (?,?,?,?,?,?)",
                  (correo, nombre, uso, nota, ip, time.time()))
        return True


def guardar_comentario(texto, nombre, correo, ip):
    with con() as c:
        c.execute("INSERT INTO comentarios (texto, nombre, correo, ip, t) VALUES (?,?,?,?,?)",
                  (texto, nombre, correo, ip, time.time()))
    parrafos = [f"{nombre or 'Alguien'} dejó un comentario en onixpin.com:", texto,
                f"Correo para contestarle: {correo}" if correo else "No dejó correo."]
    threading.Thread(target=mandar_aviso, args=(avisos_a(), f"{NOMBRE}: comentario de {nombre or 'alguien'}",
                                                "Un comentario nuevo", parrafos),
                     kwargs={"por_que": "Te llegó porque eres quien recibe los avisos de onixpin.com."}, daemon=True).start()


def avisar_solicitud(correo, nombre, uso, nota):
    parrafos = [f"{nombre or 'Alguien'} pidió invitación a {NOMBRE}.",
                f"Correo: {correo}\nPara: {USOS.get(uso, uso or '-')}" + (f"\nNota: {nota}" if nota else ""),
                "La aceptas o la deniegas desde tu app, en Inicio, Suscriptores. Le llega su correo en cuanto confirmes."]
    threading.Thread(target=mandar_aviso, args=(avisos_a(), f"{NOMBRE}: {nombre or correo} pidió invitación",
                                                "Alguien pidió invitación", parrafos),
                     kwargs={"por_que": "Te llegó porque eres quien recibe los avisos de onixpin.com."}, daemon=True).start()


RESERVADOS = DI.APARTADOS          # lo que nadie puede tener (www, api, admin, soporte, pagos, alex, onix…)


def _llave_apple(ruta):
    """La llave .p8 de Apple. Con el portal sin root, si estaba fuera de secretos/ se copió ahí con el mismo nombre."""
    try:
        return Path(ruta).read_text()
    except OSError:
        return (SECRETOS / Path(ruta).name).read_text()


def _clientes_py(op, slug, prestar=False, nueva=None, elegida=False):
    """alta/baja de una Ónix. El portal ya no corre como root: se lo pide a su ayudante (nube/portal_ayudante.py,
    socket solo para el grupo onix-portal). Como root (un portal viejo o a mano) se corre directo como antes.
    Regresa (ok, detalle)."""
    if os.geteuid() != 0:
        import portal_ayudante as AY
        try:
            r = AY.pedir({"op": op, "slug": slug, "prestar": bool(prestar), "elegida": bool(elegida),
                          **({"nueva": nueva} if nueva else {})})
        except OSError as e:
            return False, f"no pude hablar con el ayudante ({e.__class__.__name__})"
        return bool(r.get("ok")), r.get("error") or ""
    args = [sys.executable, str(CLIENTES_PY), op, slug]
    if op == "direccion":
        args += [nueva]
    else:
        args += ((["--con-mi-llave"] if prestar else []) + (["--elegida"] if elegida else []) + ["--portal"]
                 if op == "alta" else ["--borrar-datos"])
    r = subprocess.run(args, capture_output=True, text=True, timeout=600 if op == "alta" else 900,
                       input=None if op == "alta" else slug + "\n")
    return r.returncode == 0, (r.stderr or r.stdout)[-800:]


def crear_onix(cuenta):
    """Le crea su Ónix a una cuenta nueva (clientes.py alta, como root). Regresa el slug."""
    if not invitado(cuenta["correo"]):
        raise RuntimeError(NO_INVITADO)
    elegida = cuenta.get("direccion")
    if elegida and not DI.motivo(elegida) and not direccion_ocupada(elegida, menos_cuenta=cuenta["id"]):
        slug = elegida
    else:
        slug, elegida = slug_libre(cuenta["nombre"], cuenta["correo"]), None
    log.info("Cuenta %s: creando su Ónix (%s)", cuenta["correo"], slug)
    prestar = secreto("invitados.json").get("prestar_llave", True) is not False
    ok, detalle = _clientes_py("alta", slug, prestar, elegida=bool(elegida and cuenta.get("direccion_elegida")))
    if not ok:
        log.error("No pude crear la Ónix de %s: %s", slug, detalle)
        raise RuntimeError("No se pudo crear tu Ónix. Inténtalo en un momento o escribe a hola@onixpin.com.")
    with _candado, con() as c:
        c.execute("UPDATE cuentas SET slug = ? WHERE id = ?", (slug, cuenta["id"]))
    return slug


def cliente(slug):
    r = registro()
    d = r.get("dueno") or {}                         # la Ónix de Alex (no es cliente: no se publica con los demás)
    if slug and d.get("slug") == slug:
        return d
    return (r.get("clientes") or {}).get(slug) or {}


def cerrar_sesiones_de_su_onix(slug):
    """Cambiaste la contraseña, activaste 2FA o tocaste «Cerrar sesiones»: también se cierran las sesiones abiertas
    en la app de tu Ónix (antes su galleta seguía sirviendo 180 días). Petición firmada con el secreto de esa Ónix."""
    c = cliente(slug) if slug else {}
    secreto_c, puerto = c.get("portal_secreto"), c.get("puerto")
    if not secreto_c or not puerto:
        return False
    ts = str(int(time.time()))
    firma = hmac.new(secreto_c.encode(), f"cerrar-sesiones|{ts}".encode(), "sha256").hexdigest()
    req = urllib.request.Request(f"http://127.0.0.1:{int(puerto)}/api/cerrar_sesiones", data=b"{}", method="POST",
                                 headers={"X-Onix-Ts": ts, "X-Onix-Firma": firma, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status == 200
    except Exception as e:
        log.warning("No pude cerrar las sesiones de la Ónix de %s: %s", slug, e.__class__.__name__)
        return False


def firmar_paso(secreto_c, correo, via, ahora=None):
    """Un pase para que la Ónix del dueño empiece directo en el segundo paso: «ya probó quién es aquí (contraseña o
    Google/Apple)». Con una llave aparte (secreto + "|paso") para que nunca se pueda usar como sesión completa."""
    exp = int((time.time() if ahora is None else ahora) + 300)
    datos = f"{correo}|{via}|{exp}|{secrets.token_hex(6)}"
    firma = hmac.new((secreto_c + "|paso").encode(), datos.encode(), "sha256").hexdigest()
    return base64.urlsafe_b64encode(f"{datos}|{firma}".encode()).decode().rstrip("=")


def entrada_a_su_app(cuenta):
    """La dirección de su app con la sesión firmada para que entre directo."""
    slug = cuenta.get("slug") or crear_onix(cuenta)
    c = cliente(slug)
    secreto_c = c.get("portal_secreto")
    host = c.get("host_publico") or c.get("host")    # Alex: su app también por onixpin.com, sin Tailscale
    if not secreto_c or not host:
        raise RuntimeError("Tu Ónix todavía no está lista. Inténtalo en un momento.")
    exp = int(time.time() + 300)
    datos = f"{cuenta['correo']}|{exp}|{secrets.token_hex(6)}"
    firma = hmac.new(secreto_c.encode(), datos.encode(), "sha256").hexdigest()
    sesion = base64.urlsafe_b64encode(f"{datos}|{firma}".encode()).decode().rstrip("=")
    return f"https://{host}/entrar?sesion={sesion}"


# ------------------------------------------------------------------ correo
def avisos_a():
    """A dónde llegan los avisos de comentarios e invitaciones: «avisos_a» de secretos/correo.json si lo pusiste
    (así ningún correo personal vive en el código), si no hola@onixpin.com."""
    return secreto("correo.json").get("avisos_a") or CONTACTO


def mandar_correo(para, asunto, texto, html=None):
    """Sale de hola@onixpin.com (Resend o SMTP del dominio, secretos/correo.json); nunca de un Gmail personal."""
    import correo_salida as CS
    return CS.mandar(secreto("correo.json"), para, asunto, texto, html)


def mandar_aviso(para, asunto, titulo, parrafos, boton=None, por_que=None, foto=False):
    """Un correo con el marco de Ónix (logo, tarjeta, pie con hola@onixpin.com) y su versión en texto plano."""
    import correo_salida as CS
    texto, html_ = CS.con_marco(titulo, parrafos, boton, por_que or CS.PIE_SEGURIDAD, foto)
    return mandar_correo(para, asunto, texto, html_)


# ------------------------------------------------------------------ Google y Apple
GOOGLE_SCOPES = ("openid email profile https://www.googleapis.com/auth/gmail.readonly "
                 "https://www.googleapis.com/auth/calendar.readonly "
                 # Proyectos de archivos: bajar la carpeta que le pasas, subir el resultado y llenar tu Doc
                 "https://www.googleapis.com/auth/drive.readonly https://www.googleapis.com/auth/drive.file "
                 "https://www.googleapis.com/auth/documents")
GOOGLE_ENTRAR = "openid email profile"           # solo para entrar (sin correo, agenda ni Drive)


def guardar_estado(datos):
    e = secrets.token_urlsafe(18)
    with _candado, con() as c:
        c.execute("INSERT INTO estados VALUES (?, ?, ?)", (e, json.dumps(datos), time.time() + 900))
        c.execute("DELETE FROM estados WHERE expira < ?", (time.time(),))
    return e


def tomar_estado(e):
    with _candado, con() as c:
        r = c.execute("SELECT datos FROM estados WHERE estado = ? AND expira > ?", (e, time.time())).fetchone()
        if r:
            c.execute("DELETE FROM estados WHERE estado = ?", (e,))
    return json.loads(r["datos"]) if r else None


def _entrega_ok(h):
    """La huella (sha256) del secreto que guardó la app de pantalla de inicio, o "" si no parece una."""
    h = str(h or "").lower()
    return h if EN.h_valida(h) else ""


def google_url(para="", app=False, cc="", entrega=""):
    g = secreto("google.json")
    if not g.get("client_id"):
        return None
    # Para ENTRAR solo se pide quién eres (mínimo): el permiso de Gmail, Calendar y Drive se da aparte, con
    # «Conectar Google» en la app (url_conectar), y ese token se guarda cifrado con la llave del cliente.
    q = {"client_id": g["client_id"], "redirect_uri": url_portal() + "/google/vuelta", "response_type": "code",
         "scope": GOOGLE_ENTRAR, "prompt": "select_account",
         "state": guardar_estado({"para": para, "app": bool(app), "cc": cc[:64], "entrega": _entrega_ok(entrega)})}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)


def google_vuelta(code):
    """El código que regresa Google -> quién es (sub, correo, nombre) y su refresh token."""
    g = secreto("google.json")
    datos = urllib.parse.urlencode({"code": code, "client_id": g["client_id"], "client_secret": g["client_secret"],
                                    "redirect_uri": url_portal() + "/google/vuelta", "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/token", data=datos), timeout=20) as r:
        tok = json.loads(r.read())
    req = urllib.request.Request("https://openidconnect.googleapis.com/v1/userinfo",
                                 headers={"Authorization": "Bearer " + tok["access_token"]})
    with urllib.request.urlopen(req, timeout=20) as r:
        yo = json.loads(r.read())
    return {"sub": yo.get("sub"), "correo": (yo.get("email") or "").lower(), "nombre": yo.get("name") or "",
            "refresh": tok.get("refresh_token"), "verificado": yo.get("email_verified") is True}


def apple_url(para="", app=False, cc="", entrega=""):
    a = secreto("apple.json")
    if not a.get("client_id"):
        return None
    q = {"client_id": a["client_id"], "redirect_uri": url_portal() + "/apple/vuelta", "response_type": "code id_token",
         "response_mode": "form_post", "scope": "name email",
         "state": guardar_estado({"para": para, "app": bool(app), "cc": cc[:64], "entrega": _entrega_ok(entrega)})}
    return "https://appleid.apple.com/auth/authorize?" + urllib.parse.urlencode(q)


def apple_vuelta(code, id_token, usuario_json):
    """Apple: el id_token trae sub y correo; el nombre solo viene la primera vez (en «user»)."""
    a = secreto("apple.json")
    import jwt                                      # PyJWT con cryptography (requirements-nube.txt)
    ahora = int(time.time())
    secreto_cliente = jwt.encode({"iss": a["team_id"], "iat": ahora, "exp": ahora + 600, "aud": "https://appleid.apple.com",
                                  "sub": a["client_id"]}, _llave_apple(a["key_path"]), algorithm="ES256",
                                 headers={"kid": a["key_id"]})
    datos = urllib.parse.urlencode({"client_id": a["client_id"], "client_secret": secreto_cliente, "code": code,
                                    "grant_type": "authorization_code", "redirect_uri": url_portal() + "/apple/vuelta"}).encode()
    with urllib.request.urlopen(urllib.request.Request("https://appleid.apple.com/auth/token", data=datos), timeout=20) as r:
        tok = json.loads(r.read())
    # solo el id_token que regresó Apple por el canal directo (el del formulario lo puede escribir cualquiera)
    if not tok.get("id_token"):
        raise RuntimeError("Apple no regresó el id_token")
    claims = jwt.decode(tok["id_token"], options={"verify_signature": False})
    nombre = ""
    try:
        u = json.loads(usuario_json or "{}")
        nombre = " ".join(x for x in ((u.get("name") or {}).get("firstName"), (u.get("name") or {}).get("lastName")) if x)
    except ValueError:
        pass
    return {"sub": claims.get("sub"), "correo": (claims.get("email") or "").lower(), "nombre": nombre,
            "verificado": str(claims.get("email_verified")).lower() == "true"}


def cuenta_social(red, datos):
    """Entró con Google o Apple: la cuenta que ya tenía (por sub o por correo) o una nueva."""
    if red not in ("google", "apple"):              # el nombre de la columna sale de aquí: nunca de la petición
        raise ValueError("red desconocida")
    campo = f"{red}_sub"
    with _candado, con() as c:
        r = c.execute(f"SELECT * FROM cuentas WHERE {campo} = ?", (datos["sub"],)).fetchone()   # sql-seguro: campo de la lista blanca
        if not r and datos.get("correo"):
            r = c.execute("SELECT * FROM cuentas WHERE correo = ?", (datos["correo"],)).fetchone()
            if r and not datos.get("verificado"):
                # Google/Apple no confirman que ese correo es de quien entra: no se liga a la cuenta que ya existe
                raise RuntimeError("Ese correo ya tiene cuenta. Entra con tu contraseña.")
            if r:
                if not r["verificada"]:
                    # alguien la registró con ese correo y nunca la confirmó: pudo ser otra persona que puso SU
                    # contraseña para quedarse con la cuenta cuando el dueño de verdad entrara con Google. Esa
                    # contraseña y sus sesiones se borran; el dueño puede poner una nueva cuando quiera.
                    c.execute("UPDATE cuentas SET hash = '' WHERE id = ?", (r["id"],))
                    for tabla in ("sesiones", "pendientes", "codigos"):
                        c.execute(f"DELETE FROM {tabla} WHERE cuenta = ?", (r["id"],))   # sql-seguro: tabla de la tupla fija
                    log.info("Cuenta %s: estaba sin confirmar, se ligó a %s y se le quitó la contraseña", r["correo"], red)
                c.execute(f"UPDATE cuentas SET {campo} = ?, verificada = 1 WHERE id = ?", (datos["sub"], r["id"]))   # sql-seguro: campo de la lista blanca
                r = c.execute("SELECT * FROM cuentas WHERE id = ?", (r["id"],)).fetchone()
        if not r:
            if not datos.get("correo"):
                raise RuntimeError("No llegó tu correo desde ahí. Prueba con correo y contraseña.")
            if not invitado(datos["correo"]):
                raise RuntimeError(NO_INVITADO)
            cid = secrets.token_hex(8)
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, creada, verificada, %s) VALUES (?, ?, ?, ?, ?, 1, ?)" % campo,   # sql-seguro: campo de la lista blanca
                      (cid, datos["correo"], datos.get("nombre") or datos["correo"].split("@")[0], "", time.time(), datos["sub"]))
            r = c.execute("SELECT * FROM cuentas WHERE id = ?", (cid,)).fetchone()
        if red == "google" and datos.get("refresh"):
            CI.preparar(c)
            c.execute("UPDATE cuentas SET google_refresh = ? WHERE id = ?",
                      (CI.cifrar(c, SECRETOS, "cuenta:" + r["id"], "google", datos["refresh"]), r["id"]))
    return dict(r)


# ------------------------------------------------------------------ conexiones de un toque (Google, Spotify)
# El cliente toca «Conectar Google» en su app: su Ónix le arma un link firmado con SU secreto (así nadie puede conectar
# una cuenta a la Ónix de otro), aquí se hace el permiso con Google y el refresh token se queda en el portal. Su Ónix
# pide un token corto cada vez que lee el correo o la agenda (/api/conexion/token). La llave de la app de Google
# nunca sale del portal y el cliente no copia ni pega nada.
def token_de(slug, secreto):
    """El token con el que la Ónix de un cliente se presenta con el portal (relay:<slug>:<firma>)."""
    return f"relay:{slug}:" + hmac.new(secreto.encode(), f"tg-token|{slug}".encode(), "sha256").hexdigest()[:32]


def slug_de_relevo(token):
    """«relay:<slug>:<firma>» (el token de la Ónix de un cliente) -> slug, también para la Ónix de Alex."""
    m = re.fullmatch(r"relay:([a-z0-9-]{3,22}):([0-9a-f]{32})", token or "")
    if not m:
        return None
    sec = cliente(m.group(1)).get("portal_secreto")
    if not sec or not _igual(token_de(m.group(1), sec), token):
        return None
    return m.group(1)


def firma_conectar(sec, red, slug, t):
    return hmac.new(sec.encode(), f"conectar|{red}|{slug}|{t}".encode(), "sha256").hexdigest()[:32]


def conectar_valido(red, slug, t, firma):
    sec = cliente(slug).get("portal_secreto")
    try:
        vigente = 0 <= time.time() - int(t) < 1800
    except ValueError:
        vigente = False
    return bool(sec and vigente and _igual(firma_conectar(sec, red, slug, t), firma or ""))


def guardar_conexion(slug, red, refresh, correo=""):
    """El token se guarda cifrado con la llave de ese cliente (cifrado.py); nunca en claro ni en el log."""
    with _candado, con() as c:
        CI.preparar(c)
        c.execute("INSERT OR REPLACE INTO conexiones VALUES (?, ?, ?, ?, ?)",
                  (slug, red, CI.cifrar(c, SECRETOS, slug, red, refresh), correo, time.time()))


def conexion(slug, red):
    """(refresh, correo) de esa red para ese cliente. Google: si entró al portal con Google (antes de pedir solo lo
    mínimo al entrar), ese permiso también sirve."""
    with con() as c:
        r = c.execute("SELECT refresh, correo FROM conexiones WHERE slug = ? AND red = ?", (slug, red)).fetchone()
        if r and r["refresh"]:
            claro = CI.descifrar(c, SECRETOS, slug, red, r["refresh"])
            if claro:
                return claro, r["correo"] or ""
        if red == "google":
            r = c.execute("SELECT id, google_refresh, correo FROM cuentas WHERE slug = ? AND google_refresh IS NOT NULL "
                          "AND google_refresh != '' ORDER BY creada LIMIT 1", (slug,)).fetchone()
            if r:
                claro = CI.descifrar(c, SECRETOS, "cuenta:" + r["id"], "google", r["google_refresh"])
                if claro:
                    return claro, r["correo"] or ""
    return None, ""


_tokens = {}         # (slug, red) -> (access_token, vence)


def token_de_conexion(slug, red):
    """Un token de acceso corto (1 h) para la Ónix del cliente. None si no ha conectado esa red.
    «spotify_app»: el de la app de GAMZ, sin cuenta de nadie: solo sirve para BUSCAR canciones (no tiene el límite de
    5 usuarios del modo desarrollo de Spotify) y así cualquier cliente recibe el link exacto de lo que pidió."""
    if red == "spotify_app":
        guardado = _tokens.get(("*", red))
        if guardado and guardado[1] - time.time() > 120:
            return guardado
        sp = secreto("spotify.json")
        if not sp.get("client_id") or not sp.get("client_secret"):
            return None, 0
        try:
            req = urllib.request.Request("https://accounts.spotify.com/api/token",
                                         data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
                                         headers={"Content-Type": "application/x-www-form-urlencoded", "Authorization": "Basic " +
                                                  base64.b64encode(f"{sp['client_id']}:{sp['client_secret']}".encode()).decode()})
            with urllib.request.urlopen(req, timeout=20) as r:
                tok = json.loads(r.read())
        except Exception as e:
            log.info("Spotify (app): %s", e.__class__.__name__)
            return None, 0
        _tokens[("*", red)] = (tok["access_token"], time.time() + int(tok.get("expires_in") or 3600))
        return _tokens[("*", red)]
    guardado = _tokens.get((slug, red))
    if guardado and guardado[1] - time.time() > 120:
        return guardado[0], guardado[1]
    refresh, _ = conexion(slug, red)
    if not refresh:
        return None, 0
    if red == "google":
        g = secreto("google.json")
        url, datos = "https://oauth2.googleapis.com/token", {"client_id": g.get("client_id"), "client_secret": g.get("client_secret"),
                                                             "refresh_token": refresh, "grant_type": "refresh_token"}
        cabeza = {}
    elif red == "spotify":
        sp = secreto("spotify.json")
        url, datos = "https://accounts.spotify.com/api/token", {"refresh_token": refresh, "grant_type": "refresh_token"}
        cabeza = {"Authorization": "Basic " + base64.b64encode(f"{sp.get('client_id')}:{sp.get('client_secret')}".encode()).decode()}
    else:
        return None, 0
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(datos).encode(),
                                     headers={"Content-Type": "application/x-www-form-urlencoded", **cabeza})
        with urllib.request.urlopen(req, timeout=20) as r:
            tok = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):                     # le quitaron el permiso desde su cuenta: ya no está conectado
            log.info("Conexión %s de %s ya no sirve (%s)", red, slug, e.code)
            with _candado, con() as c:
                c.execute("DELETE FROM conexiones WHERE slug = ? AND red = ?", (slug, red))
        return None, 0
    if tok.get("refresh_token") and tok["refresh_token"] != refresh:     # Spotify a veces lo cambia
        guardar_conexion(slug, red, tok["refresh_token"], conexion(slug, red)[1])
    vence = time.time() + int(tok.get("expires_in") or 3600)
    _tokens[(slug, red)] = (tok["access_token"], vence)
    return tok["access_token"], vence


def quitar_conexion(slug, red):
    refresh, _ = conexion(slug, red)
    if refresh and red == "google":
        try:
            urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/revoke",
                                   data=urllib.parse.urlencode({"token": refresh}).encode()), timeout=10).read()
        except Exception as e:
            log.info("Google: no pude revocar (%s)", e.__class__.__name__)
    _tokens.pop((slug, red), None)
    with _candado, con() as c:
        c.execute("DELETE FROM conexiones WHERE slug = ? AND red = ?", (slug, red))
        if red == "google":
            c.execute("UPDATE cuentas SET google_refresh = NULL WHERE slug = ?", (slug,))


def spotify_permitido(slug):
    """Conectar Spotify (poner play, saber qué suena) solo a quien Alex dé de alta: Spotify en modo desarrollo deja 5
    personas y hay que agregarlas a mano en su panel. secretos/spotify.json: {"permitidos": ["alex", "rodrigo"]}.
    Los demás igual piden canciones: Ónix les manda el link exacto (spotify_app)."""
    return slug in set(secreto("spotify.json").get("permitidos") or [])


SPOTIFY_SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing "
                  "playlist-read-private user-library-read")


def url_conectar(red, slug, nonce=""):
    """A dónde mandar al cliente para darle permiso a esa red (Google o Spotify) para su Ónix. El `nonce` va en una
    galleta del navegador que empezó: la vuelta solo se acepta en ese mismo navegador (así el link de Google no se
    le puede pasar a otra persona para que su correo quede en una Ónix ajena)."""
    est = guardar_estado({"conectar": red, "slug": slug, "n": hashlib.sha256(nonce.encode()).hexdigest()})
    if red == "google":
        g = secreto("google.json")
        if not g.get("client_id"):
            return None
        q = {"client_id": g["client_id"], "redirect_uri": url_portal() + "/google/vuelta", "response_type": "code",
             "scope": GOOGLE_SCOPES, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true",
             "state": est}
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)
    if red == "spotify":
        sp = secreto("spotify.json")
        if not sp.get("client_id"):
            return None
        q = {"client_id": sp["client_id"], "redirect_uri": url_portal() + "/spotify/vuelta", "response_type": "code",
             "scope": SPOTIFY_SCOPES, "state": est, "show_dialog": "true"}
        return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(q)
    return None


def spotify_vuelta(code):
    sp = secreto("spotify.json")
    datos = urllib.parse.urlencode({"code": code, "redirect_uri": url_portal() + "/spotify/vuelta",
                                    "grant_type": "authorization_code"}).encode()
    cabeza = {"Authorization": "Basic " + base64.b64encode(f"{sp['client_id']}:{sp['client_secret']}".encode()).decode(),
              "Content-Type": "application/x-www-form-urlencoded"}
    with urllib.request.urlopen(urllib.request.Request("https://accounts.spotify.com/api/token", data=datos, headers=cabeza), timeout=20) as r:
        tok = json.loads(r.read())
    correo = ""
    try:
        req = urllib.request.Request("https://api.spotify.com/v1/me", headers={"Authorization": "Bearer " + tok["access_token"]})
        with urllib.request.urlopen(req, timeout=15) as r:
            yo = json.loads(r.read())
        correo = yo.get("email") or yo.get("display_name") or ""
    except Exception:
        pass
    return tok.get("refresh_token"), correo


def pag_confirmar_conexion(red, slug, query):
    nombre = {"google": "Google", "spotify": "Spotify"}.get(red, red)
    with con() as c:
        r = c.execute("SELECT nombre, correo FROM cuentas WHERE slug = ? ORDER BY creada LIMIT 1", (slug,)).fetchone()
    quien = (r["nombre"] if r else "") or slug
    correo = r["correo"] if r else ""
    if correo:                                      # a medias, para reconocerlo sin enseñarlo completo
        u_, _, d_ = correo.partition("@")
        correo = (u_[:2] + "•" * max(1, len(u_) - 2)) + "@" + d_
    que = "leer tu correo y tu agenda (solo lectura)" if red == "google" else "poner tu música"
    return pagina(f"Conectar {nombre} · {NOMBRE}", f"""<h1>Conectar {E(nombre)}</h1>
<p class="sub">Vas a dejar que la Ónix de <b>{E(quien)}</b>{(" (" + E(correo) + ")") if correo else ""} pueda {que}.</p>
<p class="sub">Si esa no es tu cuenta, no sigas: cierra esta página.</p>
<a class="btn solido" href="/conectar/{E(red)}/ir?{E(query)}">Sí, es mi Ónix: seguir</a>""")


def pag_conectado(slug, red, ok=True):
    """La pantalla al regresar de Google o Spotify. No se manda directo a la app: en el iPhone el permiso se da en
    Safari (Google no deja hacerlo dentro de una app) y ahí la app no tiene tu sesión. Con esto basta con regresar."""
    host = cliente(slug).get("host_publico") or cliente(slug).get("host")
    nombre = {"google": "Google", "spotify": "Spotify"}.get(red, red)
    app = f"https://{host}/" if host else "/"
    if ok:
        que = "tu correo y tu agenda" if red == "google" else "tu música"
        return pag_aviso(f"{nombre} quedó conectado", f"Ónix ya puede ver {que}. Regresa a Ónix: ahí ya sale conectado.", app, "Abrir Ónix")
    return pag_aviso("No se conectó", f"No se dio el permiso de {nombre}. Regresa a Ónix y vuelve a tocar «Conectar» cuando quieras.",
                     app, "Abrir Ónix")


# ------------------------------------------------------------------ eliminar cuenta (App Store 5.1.1(v))
def eliminar_cuenta(c):
    """Borra la cuenta (sesiones, códigos, pasos a medias), le quita el permiso a Google y, si es cliente, da de baja
    su Ónix y borra sus datos en segundo plano. La Ónix del dueño (Alex) nunca se borra desde aquí: solo se desliga."""
    cid, slug, correo = c["id"], c.get("slug"), c["correo"]
    refresh_cuenta = _refresh_de_cuenta(c) if c.get("google_refresh") else None
    if refresh_cuenta:
        try:
            urllib.request.urlopen(urllib.request.Request("https://oauth2.googleapis.com/revoke",
                                   data=urllib.parse.urlencode({"token": refresh_cuenta}).encode()), timeout=10).read()
        except Exception as e:
            log.info("Google: no pude revocar el permiso (%s)", e.__class__.__name__)
    if slug:                                         # sus conexiones (Google, Spotify) se van con ella
        for red in ("google", "spotify"):
            try:
                quitar_conexion(slug, red)
            except Exception as e:
                log.info("Conexión %s de %s: %s", red, slug, e.__class__.__name__)
    with _candado, con() as db:
        for tabla, col in (("sesiones", "cuenta"), ("codigos", "cuenta"), ("pendientes", "cuenta"), ("enlaces", "cuenta"),
                           ("llaves", "cuenta"), ("actividad", "cuenta"), ("bajas", "cuenta")):
            db.execute(f"DELETE FROM {tabla} WHERE {col} = ?", (cid,))   # sql-seguro: tabla/col de la tupla fija
        db.execute("DELETE FROM cuentas WHERE id = ?", (cid,))
        CI.preparar(db)
        CI.olvidar(db, "cuenta:" + cid)               # sin su llave, ni un respaldo viejo abre sus tokens
        if slug:
            db.execute("DELETE FROM conexiones WHERE slug = ?", (slug,))
            CI.olvidar(db, slug)
            try:
                db.execute("DELETE FROM tg_chats WHERE slug = ?", (slug,))
            except sqlite3.OperationalError:
                pass
            # ese nombre ya no se le da a nadie más: una cuenta nueva con el mismo nombre heredaba lo de la anterior
            db.execute("INSERT OR IGNORE INTO slugs_retirados VALUES (?, ?)", (slug, time.time()))
    log.info("Cuenta eliminada: %s (%s)", correo, slug or "sin Ónix")
    es_dueno = slug and (registro().get("dueno") or {}).get("slug") == slug

    def borrar():
        ok = True
        if slug and not es_dueno and (registro().get("clientes") or {}).get(slug):
            ok, detalle = _clientes_py("baja", slug)
            if not ok:
                log.error("No pude borrar la Ónix de %s: %s", slug, detalle[-600:])
        mandar_aviso(correo, f"Tu cuenta de {NOMBRE} se eliminó", "Tu cuenta se eliminó",
                     ["Ya borramos tu cuenta" + (" y todo lo de tu Ónix." if ok else ". Tu Ónix tardará un poco más en "
                      "borrarse; nos encargamos nosotros."), "Gracias por haberla usado."],
                     por_que="Te llegó porque tenías cuenta de Ónix con este correo.")
    threading.Thread(target=borrar, daemon=True).start()


# ------------------------------------------------------------------ páginas
# Mismo lenguaje que la entrada de cada Ónix y que la app: los dos ojos, blanco en claro y negro en oscuro, campos
# grandes, un solo botón sólido por pantalla. Nada de logo ni de bienvenidas largas.
ESTILO = """<!doctype html><html lang="es-MX"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="theme-color" content="#E9EAE5" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0F1211" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Ónix">
<link rel="apple-touch-icon" href="/web/icono-180.png"><link rel="icon" href="/web/icono.svg" type="image/svg+xml">
<link rel="manifest" href="/manifest.webmanifest">
<title>__TITULO__</title>
__TEMA__<style>
__FUENTES__/* Obsidiana, como la página y la app (nunca negro ni blanco puros). En la web va en oscuro igual que onixpin.com, para
   que pasar de la página a entrar o a los términos no cambie de color; dentro de la app sigue el tema del sistema. */
:root { --f: #0F1211; --t: #E6E7E2; --t2: #999A97; --campo: #232826; --l: rgba(230,231,226,.12); --mal: #DB6D60; --bien: #97BBAA; color-scheme: dark; }
@media (prefers-color-scheme: light) { html.app { --f: #E9EAE5; --t: #171B19; --t2: #5C605D; --campo: #DADCD6; --l: rgba(23,27,25,.14); --mal: #A8372E; --bien: #386652; color-scheme: light; } }
__BARRA_CSS__
/* en la web el contenido empieza debajo del menú; en la app, donde no hay menú, como siempre */
html:not(.app) main { padding-top: calc(env(safe-area-inset-top) + max(15vh, 136px)); }
html:not(.app) .atras { top: 84px; left: max(12px, calc((100% - 360px) / 2 - 14px)); }
@media (max-width: 920px) { html:not(.app) main { padding-top: 168px; } html:not(.app) .atras { top: 116px; left: 14px; } }
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html { touch-action: manipulation; -webkit-text-size-adjust: 100%; }
html, body { margin: 0; background: var(--f); color: var(--t); font: 17px/1.45 "IBM Plex Sans", -apple-system, system-ui, sans-serif; }
body { -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
input, .copiable { -webkit-user-select: text; user-select: text; -webkit-touch-callout: default; }
a, svg, .ojos { -webkit-user-drag: none; }
main { position: relative; min-height: 100vh; min-height: 100dvh; display: flex; flex-direction: column;
       padding: calc(env(safe-area-inset-top) + 15vh) 28px calc(env(safe-area-inset-bottom) + 32px); }
.caja { width: 100%; max-width: 360px; margin: 0 auto; }
.ojos { display: flex; gap: 16px; margin: 0 0 32px; }
.ojos i { width: 18px; height: 18px; border-radius: 50%; background: var(--t); animation: parpadeo 4.2s cubic-bezier(.2,0,0,1) 1.1s 1 both; }
@keyframes parpadeo { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(.1); } }
@media (prefers-reduced-motion: reduce) { .ojos i { animation: none; } }
h1 { font-size: 28px; line-height: 1.15; font-weight: 600; letter-spacing: -0.02em; margin: 0 0 8px; }
.sub { color: var(--t2); margin: 0 0 24px; }
.sub b { color: var(--t); font-weight: 500; }
.campo { display: block; width: 100%; height: 54px; padding: 0 16px; margin: 0 0 10px; border: 1px solid transparent;
         background: var(--campo); color: var(--t); font: inherit; border-radius: 14px; outline: none; -webkit-appearance: none; }
.campo::placeholder { color: var(--t2); }
.campo:focus { border-color: var(--l); }
.etq { display: block; font-size: 14px; color: var(--t2); margin: 16px 2px 6px; }
select.campo { padding-right: 40px; text-overflow: ellipsis; cursor: pointer;
               background-image: linear-gradient(45deg, transparent 50%, var(--t2) 50%), linear-gradient(135deg, var(--t2) 50%, transparent 50%);
               background-position: calc(100% - 22px) 24px, calc(100% - 16px) 24px; background-size: 6px 6px; background-repeat: no-repeat; }
.campo.codigo { text-align: center; font: 600 26px/1 ui-monospace, "SF Mono", monospace; letter-spacing: .35em; padding-left: 0.35em; }
.btn { display: flex; align-items: center; justify-content: center; gap: 10px; width: 100%; height: 54px; border-radius: 14px;
       font: 600 17px/1 "IBM Plex Sans", -apple-system, system-ui, sans-serif; text-decoration: none; cursor: pointer; border: 0; margin-top: 6px; }
.btn:active { opacity: .7; }
.solido { background: var(--t); color: var(--f); }
.con-ojo { position: relative; display: block; }
.con-ojo .campo { padding-right: 86px; }
.ver-clave { position: absolute; right: 6px; top: 7px; height: 40px; padding: 0 12px; border: 0; background: none; color: var(--t2);
             font: 500 15px "IBM Plex Sans", -apple-system, system-ui, sans-serif; border-radius: 10px; }
.ver-clave:active { opacity: .5; }
.peligro { background: var(--mal); color: var(--f); margin-top: 6px; }
.fila-peligro { color: var(--mal); text-decoration: none; font-weight: 500; }
.otra { background: transparent; color: var(--t); border: 1px solid var(--l); margin-top: 10px; }
.texto { background: none; color: var(--t2); height: 44px; font-weight: 500; font-size: 15px; }
.o { display: flex; align-items: center; gap: 14px; color: var(--t2); font-size: 13px; margin: 24px 0 14px; }
.o::before, .o::after { content: ""; flex: 1; border-top: 1px solid var(--l); }
.mal { color: var(--mal); font-size: 14px; margin: 12px 2px 0; }
.mal:empty { display: none; }
.bien { color: var(--bien); font-size: 14px; margin: 14px 2px 0; }
.pie { display: flex; justify-content: center; flex-wrap: wrap; gap: 6px 22px; font-size: 15px; color: var(--t2); margin: 24px 0 0; text-align: center; }
.pie a { color: var(--t); text-decoration: none; font-weight: 500; }
.pie span + a { margin-left: -16px; }
.atras { position: absolute; top: calc(env(safe-area-inset-top) + 10px); left: 12px; display: flex; align-items: center; gap: 4px;
         height: 44px; padding: 0 10px 0 6px; color: var(--t); text-decoration: none; font-size: 17px; }
.atras svg { width: 12px; height: 21px; }
.grupo { border-top: 1px solid var(--l); padding: 18px 0; }
.grupo:last-of-type { border-bottom: 1px solid var(--l); }
.fila { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.fila .t { font-weight: 500; }
.fila .s { color: var(--t2); font-size: 14px; }
.chico { height: 38px; width: auto; padding: 0 16px; font-size: 15px; margin: 0; border-radius: 10px; }
.clave { font: 500 17px/1.6 ui-monospace, "SF Mono", monospace; letter-spacing: .06em; background: var(--campo); border-radius: 14px;
         padding: 14px 16px; word-break: break-all; margin: 0 0 10px; }
.mantener { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin: 4px 2px 10px; color: var(--t); font-size: 15px; }
.mantener[hidden] { display: none; }
.acepto { display: flex; gap: 10px; align-items: flex-start; margin: 6px 2px 14px; color: var(--t); font-size: 14px; line-height: 1.45; text-align: left; }
.acepto input { width: 20px; height: 20px; flex: none; margin: 1px 0 0; accent-color: currentColor; }
.acepto a, .legal-nota a { color: inherit; text-decoration: underline; text-underline-offset: 2px; }
.legal-nota { font-size: 13px; line-height: 1.45; color: var(--t); opacity: .8; margin: 12px 2px 0; text-align: center; }
.sw { position: relative; width: 51px; height: 31px; flex: none; }
.sw input { position: absolute; opacity: 0; inset: 0; margin: 0; }
.sw span { position: absolute; inset: 0; border-radius: 31px; background: var(--l); transition: background .2s cubic-bezier(.2,0,0,1); }
.sw span::after { content: ""; position: absolute; top: 2px; left: 2px; width: 27px; height: 27px; border-radius: 50%; background: #F4F5F1;
                  box-shadow: 0 2px 4px rgba(15,18,17,.2); transition: transform .2s cubic-bezier(.2,0,0,1); }
.sw input:checked + span { background: var(--t); }
.sw input:checked + span::after { transform: translateX(20px); background: var(--f); }
.respaldos { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; font: 500 17px/1.5 ui-monospace, "SF Mono", monospace;
             background: var(--campo); border-radius: 14px; padding: 16px 18px; margin: 0 0 10px; }
/* los mismos detalles que los botones de la app: se hunden tantito al tocarlos, vibran suave y no se repiten */
.btn { transition: transform .12s cubic-bezier(.2,.8,.2,1), background-color .12s, opacity .15s; }
.btn:active { opacity: 1; transform: scale(.97); }
.btn[disabled] { opacity: .45; }
.campo { transition: border-color .15s cubic-bezier(.2,0,0,1), background-color .15s; }
.pie a, .atras { transition: opacity .12s; }
.pie a:active, .atras:active { opacity: .45; }
.caja { animation: entra .32s cubic-bezier(.2,0,0,1) both; }
.caja:has(.legal) { max-width: 680px; }
.legal { font-size: 15.5px; line-height: 1.6; }
.legal h2 { font-size: 17px; font-weight: 600; margin: 26px 0 6px; }
.legal p, .legal li { color: var(--t); margin: 0 0 10px; }
.legal ul { padding-left: 20px; margin: 0 0 10px; }
.legal .fecha { color: var(--t2); font-size: 14px; }
.legal a { color: var(--t); text-decoration: underline; text-underline-offset: 2px; }
.quien { width: 100%; max-width: 680px; margin: auto auto 0; padding-top: 40px; display: flex; flex-wrap: wrap; justify-content: center;
         gap: 4px 16px; font-size: 13px; line-height: 1.45; color: var(--t2); text-align: center; }
.quien a { color: inherit; text-decoration: none; }
html.app .quien { display: none; }
@keyframes entra { from { opacity: 0; transform: translateY(6px); } }
.mal:not(:empty) { animation: entra .2s cubic-bezier(.2,0,0,1) both; }
@media (prefers-reduced-motion: reduce) { .btn:active { transform: none; } .caja, .mal:not(:empty) { animation: none; } }
</style></head><body>__BARRA__<main><div class="caja"><div class="ojos" aria-hidden="true"><i></i><i></i></div>"""
FIN = """</div><p class="quien"><a href="/privacidad">Privacidad</a><a href="/terminos">Términos</a><!--email_off--><a href="mailto:hola@onixpin.com">hola@onixpin.com</a><!--/email_off--><span>Ónix es de GAMZ, México.</span></p></main>
<script>__BLOQUEO__</script>
<script>
// «Mantener sesión con Face ID»: solo en la app de iPhone y si el cel tiene Face ID / Touch ID / código
(function () {
  var M = document.querySelector(".mantener"), B = window.OnixBloqueo;
  if (!M || !B) return;
  B.disponible().then(function (si) {
    if (!si) return;
    M.hidden = false;
    var cb = M.querySelector("input"), seguir = false;
    B.estado().then(function (on) { if (on) cb.checked = true; });
    function antes(listo) {
      if (!cb.checked) { B.apagar(); return listo(); }
      B.estado().then(function (on) { return on ? true : B.activar(); }).then(function () { listo(); });
    }
    var f = M.closest("form");
    if (f) f.addEventListener("submit", function (e) {
      if (seguir) return;
      e.preventDefault();
      antes(function () { seguir = true; f.submit(); });
    });
    document.querySelectorAll("a[data-red]").forEach(function (a) {
      a.addEventListener("click", function () { if (!cb.checked) B.apagar(); else B.estado().then(function (on) { if (!on) B.activar(); }); }, true);
    });
  });
})();
</script>
<script>
// La app de iPhone: Google no deja entrar desde adentro de una app; se abre en Safari y regresa con onix://
// vibración solo al mover un interruptor (como iOS), un error vibra distinto, y el botón de enviar no se puede picar dos veces
(function () {
  var C = window.Capacitor, H = C && C.Plugins && C.Plugins.Haptics;
  function vib(t) { try { if (H) H.impact({ style: t || "LIGHT" }); } catch (e) {} }
  document.addEventListener("click", function (e) {
    if (e.target.closest && e.target.closest(".sw, input[type=checkbox]")) vib();
  }, { passive: true, capture: true });
  var mal = document.querySelector(".mal");
  if (mal && mal.textContent.trim()) { try { if (H) H.notification({ type: "ERROR" }); } catch (e) {} }
  document.querySelectorAll("form").forEach(function (f) {
    f.addEventListener("submit", function () {
      var b = f.querySelector('button[type="submit"]:not([formaction])');
      if (!b) return;
      setTimeout(function () { b.disabled = true; b.dataset.t = b.textContent; b.textContent = "Un momento…"; }, 0);
    });
  });
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("button[data-t]").forEach(function (b) { b.disabled = false; b.textContent = b.dataset.t; });
  });
})();
// «Mostrar» dentro de cada campo de contraseña
document.querySelectorAll('input[type="password"]').forEach(function (i) {
  var w = document.createElement("span"); w.className = "con-ojo"; i.parentNode.insertBefore(w, i); w.appendChild(i);
  var b = document.createElement("button"); b.type = "button"; b.className = "ver-clave"; b.textContent = "Mostrar";
  b.setAttribute("aria-label", "Mostrar contraseña");
  b.addEventListener("click", function () { var v = i.type === "password"; i.type = v ? "text" : "password";
    b.textContent = v ? "Ocultar" : "Mostrar"; b.setAttribute("aria-label", v ? "Ocultar contraseña" : "Mostrar contraseña"); });
  w.appendChild(b);
});
// tocar fuera de un campo quita el teclado (como en las apps nativas)
document.addEventListener("touchstart", function (e) {
  var a = document.activeElement;
  if (a && /^(INPUT|TEXTAREA)$/.test(a.tagName) && !e.target.closest("input, textarea, button, label")) a.blur();
}, { passive: true });
(function () {
  var C = window.Capacitor, P = C && C.Plugins;
  try { P && P.Keyboard && P.Keyboard.setAccessoryBarVisible({ isVisible: false }); } catch (e) {}
  if (!P || !P.Browser || !/OnixApp/.test(navigator.userAgent)) return;
  function b64(buf) { return btoa(String.fromCharCode.apply(null, new Uint8Array(buf))).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=+$/, ""); }
  document.querySelectorAll("a[data-red]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      var v = b64(crypto.getRandomValues(new Uint8Array(32)));
      try { localStorage.setItem("onix_pkce", v); } catch (x) {}
      crypto.subtle.digest("SHA-256", new TextEncoder().encode(v)).then(function (h) {
        P.Browser.open({ url: a.href + (a.href.indexOf("?") < 0 ? "?" : "&") + "app=1&cc=" + b64(h), presentationStyle: "popover" });
      });
    });
  });
  if (P.App) P.App.addListener("appUrlOpen", function (d) {
    try {
      var u = new URL(d.url), a = new URL(u.searchParams.get("a") || "");
      // el pase puede venir con la dirección pública (onixpin.com) y la app vivir en la de Tailscale: es el mismo
      // portal, así que se usa la dirección donde ya está la app
      if (u.protocol === "onix:" && a.protocol === "https:" && (a.hostname === location.hostname || /(^|\\.)onixpin\\.com$/.test(a.hostname))) {
        a.protocol = location.protocol; a.host = location.host;
        var v = ""; try { v = localStorage.getItem("onix_pkce") || ""; localStorage.removeItem("onix_pkce"); } catch (x) {}
        a.searchParams.set("v", v);
        if (P.Browser) P.Browser.close().catch(function () {});
        location.replace(a.href);
      }
    } catch (e) {}
  });
})();
</script></body></html>"""
G_ICONO = ('<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.4-.4-3.5z"/>'
           '<path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/>'
           '<path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/>'
           '<path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C36.9 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>')
A_ICONO = ('<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M16.4 12.7c0-2.5 2-3.7 2.1-3.8-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.8.9-.8 0-2-.9-3.3-.9-1.7 0-3.2 1-4.1 2.5-1.8 3.1-.5 7.6 1.3 10.1.9 1.2 1.9 2.6 3.2 2.5 1.3 0 1.8-.8 3.3-.8 1.6 0 2 .8 3.3.8 1.4 0 2.3-1.2 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9-.1 0-2.9-1.1-2.9-4.9zM13.9 5.2c.7-.8 1.2-2 1-3.2-1 0-2.2.7-2.9 1.5-.6.7-1.2 1.9-1.1 3.1 1.1.1 2.3-.6 3-1.4z"/></svg>')
E = html.escape
try:
    BLOQUEO_JS = (Path(__file__).resolve().parent / "bloqueo.js").read_text(encoding="utf-8")
except OSError:
    BLOQUEO_JS = ""
FIN = FIN.replace("__BLOQUEO__", BLOQUEO_JS.replace("</", "<\\/"))


ATRAS_ICO = '<svg viewBox="0 0 12 21" aria-hidden="true"><path d="M10 2 2 10.5 10 19" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'


def pagina(titulo, cuerpo, atras=None, atras_texto="Volver", actual=""):
    """atras: a dónde regresa la flecha de arriba (como en iOS); None = pantalla principal, sin flecha.
    actual: la ruta de esta página en el menú del sitio (el menú no sale dentro de la app)."""
    flecha = f'<a class="atras" href="{E(atras)}">{ATRAS_ICO}{E(atras_texto)}</a>' if atras else ""
    sesion = bool(atras and str(atras).startswith("/cuenta"))          # las pantallas de Tu cuenta: ya entró
    hoja = (ESTILO.replace("__TITULO__", E(titulo)).replace("__TEMA__", PC.TEMA_JS).replace("__FUENTES__", PC.FUENTES_CSS)
            .replace("__BARRA_CSS__", PC.BARRA_CSS).replace("__BARRA__", PC.barra_sitio(actual, sesion)))
    return hoja.replace("<main>", "<main>" + flecha, 1) + cuerpo + FIN


CONTACTO = "hola@onixpin.com"            # el que se ve en las páginas (nunca un correo personal)
# email_off: que Cloudflare no lo cambie por «[email protected]» con su script (así se ve en los kits de phishing y los
# antivirus no encuentran un contacto)
CONTACTO_A = f'<!--email_off--><a href="mailto:{CONTACTO}">{CONTACTO}</a><!--/email_off-->'
# /.well-known/security.txt (RFC 9116): a quién reportar un problema de seguridad
SEGURIDAD_TXT = (f"Contact: mailto:{CONTACTO}\nExpires: "
                 f"{time.strftime('%Y-%m-%dT00:00:00Z', time.gmtime(time.time() + 300 * 86400))}\n"
                 "Preferred-Languages: es, en\nCanonical: https://onixpin.com/.well-known/security.txt\n").encode()


LEGAL_FECHA = "19 de noviembre de 2026"


def pag_privacidad():
    return pagina(f"Aviso de privacidad · {NOMBRE}", f"""<div class="legal">
<h1>Aviso de privacidad</h1><p class="fecha">Última actualización: {LEGAL_FECHA}</p>
<p>Este aviso explica qué datos personales usa Ónix, para qué, con quién los comparte y cómo puedes acceder a ellos,
corregirlos, borrarlos u oponerte a su uso. Se emite conforme a la Ley Federal de Protección de Datos Personales en
Posesión de los Particulares.</p>

<h2>1. Quién es responsable de tus datos</h2>
<p>El responsable es GAMZ, el equipo que desarrolla y opera Ónix, con domicilio en México. Para cualquier tema de
privacidad, incluido recibir notificaciones, escríbenos a {CONTACTO_A}.</p>

<h2>2. Qué datos usamos</h2>
<p><b>Los que nos das al crear tu cuenta:</b> nombre, correo, contraseña (guardada cifrada, nunca la vemos) y, si
entras con Google o Apple, el identificador que te asignan.</p>
<p><b>Lo que le pides a tu asistente:</b> tus mensajes, notas de voz y lo que dictas; recordatorios, alarmas, notas,
fechas, proyectos, viajes y pendientes; las grabaciones de clases o juntas que tú decides hacer, con su transcripción y
resumen.</p>
<p><b>Lo que conectas tú, solo si lo activas:</b> Google (Gmail y Calendar), tu correo en modo ausente, WhatsApp,
Spotify y la plataforma de tu escuela (por ejemplo Canvas).</p>
<p><b>De tu computadora, si instalas Ónix en ella:</b> cuando le pides que use tu compu, capturas de tu pantalla
mientras hace la tarea; los nombres de apps y archivos que le pides abrir; y el uso de tus servicios de IA (por ejemplo,
cuánto te queda de Claude).</p>
<p><b>Llamadas:</b> si le pides que llame por ti o que conteste tu número de Ónix, la grabación y la transcripción de
esa llamada, y el número y nombre de la otra persona.</p>
<p><b>Pagos, si escoges un plan:</b> el plan, el estado de tu suscripción, las fechas y montos de tus cobros, la marca y
los últimos 4 números de tu tarjeta y, si nos lo das, el correo de tu cuenta de Mercado Pago. Si pides factura, tus
datos fiscales: RFC, nombre o razón social, régimen fiscal, código postal y uso del CFDI. Los datos de tu tarjeta los recibe Mercado Pago directamente y cifrados: nosotros
nunca los vemos ni los guardamos.</p>
<p><b>Datos técnicos:</b> tipo de dispositivo y navegador, dirección IP, fechas de acceso y registros de errores, para
que el servicio funcione y sea seguro.</p>

<h2>3. Datos sensibles</h2>
<p>Algunos datos son sensibles según la ley y los tratamos con más cuidado. Solo los usamos si tú decides usar esas
funciones y nos das tu consentimiento expreso:</p>
<ul><li><b>Salud:</b> fotos de tu comida y sus calorías, tu peso, estatura, edad y meta para tu dieta, tu rutina de
ejercicio con tus lesiones y el cuestionario de salud, tus medicinas y tus citas médicas.</li></ul>
<p>Además, estos datos no son sensibles, pero te pedimos tu consentimiento expreso para usarlos: los gastos que
divides y los datos financieros que conectes.</p>
<p>No usamos tu voz para identificarte (no hacemos huella de voz). Si algún día lo hiciéramos, por ejemplo en el Pin,
te pediríamos permiso antes.</p>

<h2>4. Para qué usamos tus datos</h2>
<p><b>Finalidades necesarias</b> (sin ellas Ónix no puede funcionar):</p>
<ul><li>Crear y proteger tu cuenta, verificar tu correo y dejarte entrar.</li>
<li>Que tu asistente te conteste, haga lo que le pides, te recuerde cosas y resuma tus grabaciones.</li>
<li>Conectarse a las cuentas que tú autorizas para leer o hacer lo que le pidas en ellas.</li>
<li>Mandarte avisos del servicio: códigos de verificación, alertas de seguridad y cambios importantes.</li>
<li>Cobrar tu plan, avisarte antes de cada renovación y cuando un pago no pase, y cumplir con nuestras obligaciones
fiscales.</li>
<li>Prevenir fraude y abuso, resolver fallas y cumplir obligaciones legales.</li></ul>
<p><b>Finalidades opcionales:</b></p>
<ul><li>Escribirte sobre funciones nuevas de Ónix.</li>
<li>Usar datos agregados y sin identificarte para entender qué funciones se usan y mejorarlas.</li></ul>
<p>Si no quieres las opcionales, escríbenos a {CONTACTO_A} en cualquier momento. Negarte
no afecta tu cuenta.</p>
<p><b>Lo que no hacemos:</b> no vendemos tus datos, no los usamos para publicidad y no los usamos para entrenar modelos
de inteligencia artificial, ni nuestros ni de terceros.</p>

<h2>5. Datos de Google</h2>
<p>Si conectas Google, Ónix usa los permisos que tú le das solo para lo que le pides: decirte qué correos y eventos
tienes, encontrar un correo y, si lo activas, contestar con tus reglas en modo ausente. El uso y la transferencia de la
información recibida de las APIs de Google se apegan a la
<a href="https://developers.google.com/terms/api-services-user-data-policy">Política de Datos del Usuario de los
Servicios de API de Google</a>, incluidos los requisitos de Uso Limitado. Los datos de Google no se venden, no se usan
para publicidad ni para entrenar modelos de IA, y solo los lee una persona si tú lo pides, si hace falta por seguridad o
si la ley lo exige.</p>

<h2>6. Con quién compartimos tus datos</h2>
<p>Ónix se apoya en proveedores que procesan datos por nuestra cuenta y solo para darte el servicio. Algunos están fuera
de México, sobre todo en Estados Unidos:</p>
<ul><li><b>Oracle Cloud:</b> el servidor donde vive tu asistente.</li>
<li><b>Anthropic (Claude):</b> entiende lo que le pides y redacta las respuestas. Sus condiciones comerciales no le
permiten entrenar sus modelos con estos datos.</li>
<li><b>Groq:</b> convierte tus notas de voz y grabaciones en texto.</li>
<li><b>Cloudflare:</b> la conexión segura entre tus dispositivos y tu asistente.</li>
<li><b>Resend:</b> manda los correos del servicio, como tus códigos.</li>
<li><b>Mercado Pago:</b> cobra tu plan con tu tarjeta, si escoges uno.</li>
<li><b>Bland AI:</b> hace y contesta las llamadas, solo si usas esa función.</li>
<li><b>Open-Meteo:</b> el clima, con la ciudad que configuras.</li>
<li><b>Google, Apple, Spotify, WhatsApp, tu escuela y tu exchange:</b> solo si tú los conectas, y con los permisos
que tú apruebas.</li></ul>
<p>Fuera de eso solo compartiríamos datos cuando la ley lo exija, por orden de una autoridad competente o para
proteger los derechos y la seguridad de las personas, en los casos que la ley permite sin tu consentimiento. Si en algún
momento GAMZ se convierte en otra empresa o es comprada, tus datos pasarían a ella bajo este mismo aviso, y te
avisaríamos antes.</p>

<h2>7. Cuánto tiempo los guardamos</h2>
<ul><li>Tu cuenta y lo que guarda tu asistente: mientras tengas tu cuenta.</li>
<li>Las grabaciones que mandas a la papelera: se pueden recuperar un tiempo y luego se borran.</li>
<li>Los registros técnicos y de seguridad: el tiempo necesario para resolver fallas y prevenir abusos.</li></ul>
<p>Cuando borras tu cuenta, borramos sus datos y le quitamos el permiso a las cuentas que conectaste. Algo puede quedar
por un tiempo limitado en copias de seguridad hasta que se reemplazan, y solo guardamos lo que la ley nos obligue a
conservar.</p>

<h2>8. Tus derechos (ARCO) y cómo ejercerlos</h2>
<p>Puedes pedir <b>acceder</b> a tus datos, <b>rectificarlos</b> si están mal, <b>cancelarlos</b> u
<b>oponerte</b> a su uso. También puedes <b>revocar tu consentimiento</b> y <b>limitar</b> el uso o la divulgación de
tus datos.</p>
<p>Muchas cosas las puedes hacer tú mismo: corregir tus datos y borrar tu cuenta en <a href="/cuenta">Tu cuenta</a>,
desconectar Google, Spotify y lo demás en Ajustes de tu app, y borrar grabaciones, notas o datos de salud desde la app.</p>
<p>Para todo lo demás, escribe a {CONTACTO_A} desde el correo de tu cuenta con: tu
nombre, qué derecho quieres ejercer, sobre qué datos y, si es una corrección, el dato correcto. Te contestamos en un
máximo de 20 días y, si procede, lo hacemos en los 15 días siguientes. Es gratis.</p>
<p>Si no estás de acuerdo con nuestra respuesta, puedes acudir a la Secretaría Anticorrupción y Buen Gobierno, la
autoridad encargada de la protección de datos personales.</p>

<h2>9. Menores de edad</h2>
<p>Ónix es para mayores de 18 años. Si tienes menos, solo puedes usarlo con permiso de tu mamá, papá o tutor, que
acepta este aviso por ti. Si nos enteramos de que una cuenta es de un menor sin ese permiso, la podemos cerrar y borrar
sus datos.</p>

<h2>10. Datos de otras personas</h2>
<p>Cuando grabas una clase, le das a Ónix el correo de alguien o le pides llamar a una persona, también usamos datos de
esa persona, solo para hacer lo que pediste. Tú te encargas de tener permiso para compartirlos y para grabar.</p>

<h2>11. Cookies y almacenamiento</h2>
<p>Usamos cookies y almacenamiento del navegador solo para que funcione: mantener tu sesión abierta, recordar tus
preferencias y proteger tu cuenta. No usamos cookies de publicidad ni de rastreo de terceros. Puedes borrarlas desde tu
navegador, pero tendrás que volver a entrar.</p>

<h2>12. Seguridad</h2>
<p>Ciframos las conexiones y los datos delicados, como los permisos de las cuentas que conectas. Pedimos verificación en
dos pasos o llaves de acceso si las activas, y limitamos quién puede entrar a los servidores. Ningún sistema es
perfecto: si pasara algo que afecte tus datos, te avisaríamos.</p>

<h2>13. Cambios a este aviso</h2>
<p>Si cambiamos algo importante, te avisamos en la app o por correo antes de que aplique, y la versión vigente siempre
está en esta página con su fecha.</p>
</div>""", "/", "Inicio")


def pag_terminos():
    return pagina(f"Términos y condiciones · {NOMBRE}", f"""<div class="legal">
<h1>Términos y condiciones</h1><p class="fecha">Última actualización: {LEGAL_FECHA}</p>
<p>Estos términos son el acuerdo entre tú y GAMZ, el equipo que desarrolla y opera Ónix, desde México. Contacto:
{CONTACTO_A}. Al crear tu cuenta y marcar que los aceptas, aceptas estos términos y el
<a href="/privacidad">aviso de privacidad</a>. Si no estás de acuerdo, no uses Ónix.</p>

<h2>1. Qué es Ónix</h2>
<p>Ónix es un asistente personal con inteligencia artificial. Vive en tu app, en tu computadora y en la nube, y puede
platicar contigo, recordarte cosas, grabar y resumir tus clases, conectarse con las cuentas que autorices y hacer tareas
por ti, como usar tu computadora, mandar mensajes y correos o hacer llamadas.</p>
<p>Ónix está en beta por invitación y hoy no tiene costo (sección 15). Es un servicio nuevo: puede tener errores,
cambiar o dejar de tener alguna función.</p>

<h2>2. Quién puede usarlo</h2>
<p>Necesitas tener 18 años o más. Si tienes menos, solo con permiso de tu mamá, papá o tutor, que acepta estos
términos por ti y responde por tu uso. Por ahora damos acceso por invitación.</p>

<h2>3. Tu cuenta</h2>
<p>Da datos reales y cuida tu contraseña, tus llaves de acceso y tus dispositivos. Lo que se haga desde tu cuenta y tus
dispositivos se considera hecho por ti, salvo que nos avises que alguien entró sin permiso. Si pasa, escríbenos de
inmediato.</p>
<p><b>Tu cuenta es personal.</b> Es para una sola persona: no la prestes, no compartas tu contraseña ni los códigos que
te mandamos, y no vendas ni revendas el acceso. Cada dispositivo nuevo se confirma con un código que llega a tu correo,
y cada plan deja tener la app abierta en cierto número de dispositivos; para entrar en otro cierras uno. Si vemos que
una cuenta se usa por varias personas, podemos cerrar sus sesiones y pedir que se vuelva a confirmar, y si se repite,
aplicar lo del punto 14.</p>

<h2>4. Ónix actúa por ti y siguiendo tus instrucciones</h2>
<p>Cuando le pides a Ónix que haga algo, como usar tu compu, mandar un mensaje o un correo, contestar en modo ausente,
hacer una llamada o llenar un formulario, actúa en tu nombre y por tu cuenta, como lo haría alguien a quien le das un
encargo. Por eso:</p>
<ul><li>Lo que Ónix haga siguiendo tus instrucciones o las reglas que tú le diste cuenta como hecho por ti.</li>
<li>Antes de algo que no se puede deshacer, como mandar, borrar, publicar o confirmar, te pide permiso, salvo que tú
mismo hayas activado que lo haga solo (por ejemplo, el modo ausente en modo automático).</li>
<li>Ónix nunca paga por ti: en una compra deja todo listo y el pago lo haces tú.</li>
<li>Revisa lo que hace, sobre todo en tareas importantes, y no lo dejes trabajando sin supervisión en algo que te
pueda costar dinero o que afecte a otras personas. Guarda respaldos de lo que te importe.</li></ul>

<h2>5. Uso permitido</h2>
<p>Puedes usar Ónix para tus asuntos personales, de escuela y de trabajo, siempre de forma legal. No puedes usarlo para:</p>
<ul><li>Cometer delitos o fraudes, o ayudar a otros a cometerlos.</li>
<li>Acosar, amenazar, extorsionar, suplantar o engañar a otras personas.</li>
<li>Grabar conversaciones en las que no participas, ni grabar o difundir a alguien sin su permiso cuando la ley lo
exige.</li>
<li>Hacer llamadas o mandar mensajes masivos, de publicidad no pedida o a números inscritos en el Registro Público
para Evitar Publicidad, o para que la voz de Ónix finja ser una persona. En las llamadas, Ónix dice que es un
asistente.</li>
<li>Entrar a cuentas, sistemas o datos que no son tuyos o para los que no tienes permiso, o intentar vulnerar la
seguridad de Ónix o de otros.</li>
<li>Copiar, descompilar o hacer ingeniería inversa de Ónix, salvo lo que la ley permita, o usarlo para crear un
producto que compita con él.</li>
<li>Generar o difundir contenido ilegal, de explotación de menores, que incite a la violencia o que viole derechos de
autor o la privacidad de otros.</li>
<li>Saturar el servicio, usar bots para crear cuentas o revender el acceso.</li></ul>
<p>También aplican las reglas de uso de los servicios en los que se apoya Ónix, como la política de uso de
Anthropic.</p>

<h2>6. Tu responsabilidad por el mal uso</h2>
<p>Tú eres el único responsable de cómo usas Ónix, de las instrucciones que le das, del contenido que subes y de las
acciones que haga siguiendo tus instrucciones. Si usas Ónix de forma ilegal, malintencionada o contra estos términos,
las consecuencias son tuyas y no de GAMZ.</p>
<p>En particular, te comprometes a responder y a dejar a GAMZ libre de cualquier reclamación, demanda, multa, daño o
gasto razonable (incluidos honorarios de abogados) que un tercero o una autoridad presente contra GAMZ por: (a) que uses
Ónix contra la ley o contra estos términos; (b) el contenido que subes o compartes; (c) las acciones que Ónix hizo por
tus instrucciones; o (d) que grabes, llames o compartas datos de otras personas sin el permiso que la ley pide. Esto
sigue vigente aunque cierres tu cuenta. No aplica a lo que haya sido culpa de GAMZ.</p>

<h2>7. Grabaciones y datos de otras personas</h2>
<p>Si grabas una clase, una junta o una llamada, tú te encargas de avisar a quienes participan y de pedir su permiso
cuando la ley o las reglas de tu escuela o trabajo lo pidan. Lo mismo al compartir con Ónix correos, números o datos de
otras personas.</p>

<h2>8. Lo que contesta la inteligencia artificial</h2>
<p>Las respuestas, resúmenes, transcripciones, cálculos de calorías, dietas, rutinas y demás los hace inteligencia
artificial y pueden equivocarse, quedar incompletos o no aplicar a tu caso. Revísalos antes de usarlos para algo
importante.</p>
<ul><li><b>Salud:</b> Ónix no es médico, nutriólogo ni entrenador. Lo que te sugiere sobre comida, ejercicio o
medicinas es informativo y no sustituye a un profesional. Consulta a uno antes de empezar una dieta, una rutina o
cambiar un tratamiento, y en una emergencia llama al 911.</li>
<li><b>Dinero:</b> Ónix no es asesor financiero ni de inversiones y no está registrado ante la CNBV. Lo que te
muestra de tus gastos o de precios es informativo, y lo que decidas con tu dinero es tu decisión y tu riesgo.</li>
<li><b>Legal:</b> Ónix no da asesoría legal.</li></ul>

<h2>9. Servicios de terceros</h2>
<p>Ónix se conecta con servicios de otras empresas, como Google, Apple, WhatsApp, Spotify, tu escuela, tu exchange y
los proveedores de IA. Cada uno tiene sus propios términos, que también aceptas al conectarlo. No controlamos esos
servicios, así que no respondemos si fallan, cambian, bloquean tu cuenta o dejan de funcionar con Ónix.</p>

<h2>10. Tu contenido</h2>
<p>Lo que subes y creas con Ónix es tuyo. Nos das permiso de guardarlo, procesarlo y mostrártelo solo para darte el
servicio, por el tiempo que tengas tu cuenta. No lo usamos para entrenar modelos de IA ni lo vendemos.</p>

<h2>11. Lo que es de Ónix</h2>
<p>El software, la app, el diseño, la gomita, la marca Ónix y lo demás de Ónix son de GAMZ o de quien nos dio
licencia. Te damos permiso de usarlos mientras tengas tu cuenta y cumplas estos términos, pero no te pasamos su
propiedad.</p>

<h2>12. Disponibilidad y cambios al servicio</h2>
<p>Hacemos lo posible para que Ónix funcione siempre, pero puede haber fallas, mantenimientos o interrupciones,
incluidas las de nuestros proveedores. Podemos agregar, cambiar o quitar funciones. Si alguna vez dejáramos de dar el
servicio, te avisaríamos con anticipación razonable y te daríamos forma de descargar tus datos.</p>

<h2>13. Límite de responsabilidad</h2>
<p>En la medida en que la ley lo permite, Ónix se ofrece tal como está, y GAMZ no responde por daños indirectos, lucro
cesante, pérdida de datos o de oportunidades derivados de: errores de la inteligencia artificial; acciones que Ónix hizo
siguiendo tus instrucciones; tu uso contra estos términos; fallas de servicios de terceros; o accesos a tu cuenta por no
cuidar tus datos de entrada. Si no pagas un plan, nuestra responsabilidad total frente a ti se limita a lo que la ley
establezca como mínimo; si pagas uno, a lo que hayas pagado en los últimos 12 meses.</p>
<p>Nada de esto limita lo que no se puede limitar por ley: los daños por dolo o culpa grave de GAMZ ni los derechos que
te da la Ley Federal de Protección al Consumidor.</p>

<h2>14. Suspensión y cierre</h2>
<p>Puedes cerrar tu cuenta cuando quieras desde <a href="/cuenta">Tu cuenta</a> › Eliminar cuenta. Podemos suspender o
cerrar tu cuenta si la usas contra la ley o contra estos términos, si pone en riesgo a otras personas o al servicio, o si
una autoridad lo ordena. Cuando sea posible, te avisaremos antes y te diremos por qué.</p>

<h2>15. Costo</h2>
<p><b>En beta, sin costo.</b> Ónix está en beta por invitación y hoy no tiene ningún costo: no cobramos nada, no
pedimos tarjeta y no hay una prueba con fecha límite. Mientras dure la beta, tu cuenta sigue sin costo.</p>
<p><b>Si algún día cobramos.</b> Si más adelante ponemos un plan de pago, te avisaremos por correo con al menos 30 días
de anticipación, con el precio y lo que incluye, y tú decides si te quedas. Nunca te cobraremos sin que lo hayas
aceptado antes, y jamás guardamos los datos de ninguna tarjeta por nuestra cuenta.</p>

<h2>16. Ónix Pin</h2>
<p>Si compras un Ónix Pin, tendrá su propia garantía y sus condiciones de compra y devolución, que te daremos al
momento de comprarlo, con los derechos que te da la ley.</p>

<h2>17. Cambios a estos términos</h2>
<p>Si cambiamos algo importante, te avisamos en la app o por correo antes de que aplique. Si no estás de acuerdo, puedes
dejar de usar Ónix y borrar tu cuenta; seguir usándolo después de la fecha del cambio significa que lo aceptas.</p>

<h2>18. Ley aplicable y quejas</h2>
<p>Estos términos se rigen por las leyes de México. Antes de cualquier otra cosa, escríbenos a
{CONTACTO_A} y buscamos resolverlo. Como consumidor, siempre puedes acudir a la Procuraduría
Federal del Consumidor (PROFECO). Para cualquier controversia serán competentes los tribunales de México que
correspondan conforme a la ley.</p>

<h2>19. Lo demás</h2>
<p>Si alguna parte de estos términos no fuera válida, el resto sigue vigente. Que no exijamos algo en un momento no
significa que renunciamos a hacerlo después.</p>
</div>""", "/", "Inicio")


def botones_sociales(para=""):
    """Solo los que de verdad funcionan: Apple aparece cuando apple.json exista (requiere la cuenta de Apple Developer).
    En la app de iPhone/iPad, Google y Apple se abren en una hoja de Safari y regresan con onix:// (ver el script de
    abajo, «a[data-red]»)."""
    q = f"?para={urllib.parse.quote(para)}" if para else ""
    out = ""
    if secreto("google.json").get("client_id"):
        out += f'<a class="btn otra" draggable="false" data-red="google" href="/google{q}">{G_ICONO}Continuar con Google</a>'
    if secreto("apple.json").get("client_id"):
        out += f'<a class="btn otra" draggable="false" data-red="apple" href="/apple{q}">{A_ICONO}Continuar con Apple</a>'
    return ('<div class="o">o</div>' + out) if out else ""


def pag_entrar(error="", correo="", para="", titulo="", sub=""):
    cab = f'<h1>{E(titulo)}</h1><p class="sub">{E(sub)}</p>' if titulo else ""
    return pagina(f"Entrar · {NOMBRE}", actual="/entrar", cuerpo=f"""<form method="post" action="/entrar">{cab}
<input type="hidden" name="para" value="{E(para)}">
<input class="campo" name="correo" type="email" autocomplete="username" inputmode="email" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="Correo" aria-label="Correo" value="{E(correo)}" required>
<input class="campo" name="clave" type="password" autocomplete="current-password" placeholder="Contraseña" aria-label="Contraseña" required>
<label class="mantener" hidden><span>Mantener sesión con Face ID</span><span class="sw"><input type="checkbox" checked><span></span></span></label>
<button class="btn solido" type="submit">Entrar</button>
<p class="mal" role="alert">{E(error)}</p>
{botones_sociales(para)}
<p class="pie"><a href="/olvide">Olvidé mi contraseña</a><a href="/registro">Crear cuenta</a></p>
</form>
<div class="con-llave">{PL.boton_entrar(para)}</div>""")


def pag_registro(error="", nombre="", correo=""):
    return pagina(f"Crear cuenta · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<form method="post" action="/registro">
<h1>Crea tu cuenta</h1><p class="sub">Con ella se arma tu {NOMBRE}: la app en tu cel y, si quieres, tu compu y tu Pin.</p>
<input class="campo" name="nombre" autocomplete="name" placeholder="Tu nombre" aria-label="Tu nombre" value="{E(nombre)}" maxlength="40" required>
<input class="campo" name="correo" type="email" autocomplete="username" inputmode="email" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="Correo" aria-label="Correo" value="{E(correo)}" required>
<input class="campo" name="clave" type="password" autocomplete="new-password" placeholder="Contraseña (8 o más)" aria-label="Contraseña" minlength="8" required>
<label class="mantener" hidden><span>Mantener sesión con Face ID</span><span class="sw"><input type="checkbox" checked><span></span></span></label>
<label class="acepto"><input type="checkbox" name="acepto" value="1" required><span>Acepto los
<a href="/terminos" target="_blank" rel="noopener">términos y condiciones</a> y el
<a href="/privacidad" target="_blank" rel="noopener">aviso de privacidad</a>, incluido el uso de mis datos de salud
si uso esas funciones.</span></label>
<button class="btn solido" type="submit">Crear cuenta</button>
<p class="mal" role="alert">{E(error)}</p>
{botones_sociales()}
<p class="legal-nota">Si continúas con Google o Apple, aceptas los mismos <a href="/terminos">términos</a> y el
<a href="/privacidad">aviso de privacidad</a>.</p>
<p class="pie"><span>¿Ya tienes cuenta?</span><a href="/entrar">Entrar</a></p>
</form>""")


def pag_codigo(token, correo, error="", aviso=""):
    """Verificar el correo: 6 números que le llegan. En iPhone el teclado los sugiere solo (one-time-code)."""
    return pagina(f"Verifica tu correo · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<form method="post" action="/verificar">
<h1>Revisa tu correo</h1><p class="sub">Se mandó un código de 6 números a <b>{E(correo)}</b>. Vence en {CODIGO_MIN} minutos.</p>
<input type="hidden" name="p" value="{E(token)}">
<input class="campo codigo" name="codigo" autocomplete="one-time-code" inputmode="numeric" pattern="[0-9 ]*" maxlength="7" placeholder="000000" aria-label="Código" required autofocus>
<button class="btn solido" type="submit">Verificar</button>
<p class="mal" role="alert">{E(error)}</p>{f'<p class="bien">{E(aviso)}</p>' if aviso else ''}
</form>
<form method="post" action="/reenviar"><input type="hidden" name="p" value="{E(token)}"><button class="btn texto" type="submit">Mandar otro código</button></form>
<p class="pie"><a href="/registro">Usar otro correo</a></p>""")


def pag_dos_pasos(token, error=""):
    return pagina(f"Verificación · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<form method="post" action="/dos-pasos">
<h1>Verificación en dos pasos</h1><p class="sub">Escribe el código de 6 números de tu app de códigos (Contraseñas en iPhone, Google Authenticator…).</p>
<input type="hidden" name="p" value="{E(token)}">
<input type="text" name="usuario" autocomplete="username" value="" hidden>
<input class="campo codigo" name="codigo" autocomplete="one-time-code" inputmode="numeric" maxlength="9" placeholder="000000" aria-label="Código" required autofocus>
<button class="btn solido" type="submit">Seguir</button>
<p class="mal" role="alert">{E(error)}</p>
</form>
<details class="pie"><summary style="cursor:pointer">¿Perdiste tu teléfono?</summary>
<p style="text-align:left">Escribe uno de tus códigos de respaldo (como <b>k7m2q-x9p4t</b>) en el mismo campo. Cada uno sirve una vez.</p></details>""")


def pag_olvide_mandado(correo):
    return pagina(f"Revisa tu correo · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<div class="form">
<h1>Revisa tu correo</h1>
<p class="sub">Si <b>{E(correo)}</b> tiene cuenta, le llegó un link para ponerte una contraseña nueva. Sirve una hora.</p>
<p class="sub">Si no te llega en unos minutos, búscalo en spam o correo no deseado.</p>
<a class="btn solido" href="/entrar">Volver a entrar</a>
<p class="pie"><a href="/olvide">Mandarlo otra vez</a></p>
</div>""")


def pag_olvide(msg="", error=""):
    return pagina(f"Recuperar · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<form method="post" action="/olvide">
<h1>¿Olvidaste tu contraseña?</h1><p class="sub">Te llega un link a tu correo para ponerte una nueva.</p>
<input class="campo" name="correo" type="email" autocomplete="username" inputmode="email" autocapitalize="off" autocorrect="off" spellcheck="false" placeholder="Correo" aria-label="Correo" required autofocus>
<button class="btn solido" type="submit">Mandar el link</button>
<p class="mal" role="alert">{E(error)}</p>{f'<p class="bien">{E(msg)}</p>' if msg else ''}
</form>""")


def pag_restablecer(token, error=""):
    return pagina(f"Nueva contraseña · {NOMBRE}", atras="/entrar", atras_texto="Entrar", cuerpo=f"""<form method="post" action="/restablecer">
<h1>Tu nueva contraseña</h1><p class="sub">De 8 letras o más. Se cierran tus sesiones en otros dispositivos.</p>
<input type="hidden" name="t" value="{E(token)}">
<input class="campo" name="clave" type="password" autocomplete="new-password" placeholder="Contraseña nueva" aria-label="Contraseña nueva" minlength="8" required autofocus>
<button class="btn solido" type="submit">Guardar y entrar</button>
<p class="mal" role="alert">{E(error)}</p></form>""")


def _aviso_baja(c):
    vence = PL.baja_pendiente(sys.modules[__name__], c["id"])
    if not vence:
        return ""
    return (f'<div class="grupo"><form method="post" action="/cuenta/no-borrar" class="fila"><div><div class="t">Tu cuenta se '
            f'borra el {time.strftime("%d/%m/%Y", time.localtime(vence))}</div><div class="s">Hasta entonces puedes cancelarlo'
            f'</div></div><button class="btn otra chico" type="submit">No borrar mi cuenta</button></form></div>')


def pag_cuenta(c, msg="", error=""):
    """Tu cuenta, completa (nube/portal_cuenta.py): información, seguridad, plan, conexiones, datos y eliminar."""
    return PC.pagina(sys.modules[__name__], PL, c, msg, error)


def pag_clave(c, error=""):
    actual = ('<input class="campo" name="actual" type="password" autocomplete="current-password" placeholder="Contraseña actual" '
              'aria-label="Contraseña actual" required>') if c.get("hash") else ""
    return pagina(f"Contraseña · {NOMBRE}", atras="/cuenta", atras_texto="Tu cuenta", cuerpo=f"""<form method="post" action="/cuenta/clave">
<h1>{'Cambia tu contraseña' if c.get('hash') else 'Ponle contraseña'}</h1><p class="sub">De 8 letras o más.</p>
<input type="hidden" name="usuario" autocomplete="username" value="{E(c['correo'])}">
{actual}
<input class="campo" name="clave" type="password" autocomplete="new-password" placeholder="Contraseña nueva" aria-label="Contraseña nueva" minlength="8" required>
<button class="btn solido" type="submit">Guardar</button>
<p class="mal" role="alert">{E(error)}</p>{'<p class="pie"><a href="/olvide">Olvidé mi contraseña</a></p>' if c.get('hash') else ''}</form>""")


def pag_activar_dos(c, token, secreto_b32, error=""):
    grupos = " ".join(secreto_b32[k:k + 4] for k in range(0, len(secreto_b32), 4))
    return pagina(f"Dos pasos · {NOMBRE}", atras="/cuenta", atras_texto="Tu cuenta", cuerpo=f"""<h1>Verificación en dos pasos</h1>
<p class="sub">Además de tu contraseña, al entrar te va a pedir un código que cambia cada 30 segundos.</p>
<a class="btn otra" href="{E(totp_enlace(secreto_b32, c['correo']))}" style="margin-bottom:14px">Agregar a Contraseñas</a>
<p class="sub" style="margin-bottom:10px">¿Usas otra app (Google Authenticator, 1Password)? Pega esta clave:</p>
<div class="clave copiable">{E(grupos)}</div>
<form method="post" action="/cuenta/dos-pasos/activar">
<input type="hidden" name="p" value="{E(token)}">
<input class="campo codigo" name="codigo" autocomplete="one-time-code" inputmode="numeric" maxlength="7" placeholder="000000" aria-label="Código" required>
<button class="btn solido" type="submit">Activar</button>
<p class="mal" role="alert">{E(error)}</p></form>
""")


def pag_quitar_dos(error=""):
    return pagina(f"Dos pasos · {NOMBRE}", atras="/cuenta", atras_texto="Tu cuenta", cuerpo=f"""<h1>Verificación en dos pasos</h1><p class="sub">Está activada. Para apagarla o sacar códigos de respaldo nuevos, escribe un código de tu app.</p>
<form method="post" action="/cuenta/dos-pasos/respaldos">
<input class="campo codigo" name="codigo" autocomplete="one-time-code" inputmode="numeric" maxlength="9" placeholder="000000" aria-label="Código" required>
<button class="btn solido" type="submit">Códigos de respaldo nuevos</button>
<button class="btn otra" type="submit" formaction="/cuenta/dos-pasos/quitar">Apagar</button>
<p class="mal" role="alert">{E(error)}</p></form>""")


def pag_eliminar(c, error=""):
    pide = []
    if c.get("hash"):
        pide.append('<input class="campo" name="clave" type="password" autocomplete="current-password" placeholder="Tu contraseña" aria-label="Tu contraseña" required>')
    if c.get("totp"):
        pide.append('<input class="campo codigo" name="codigo" autocomplete="one-time-code" inputmode="numeric" maxlength="11" placeholder="000000" aria-label="Código de tu app" required>')
    if not pide:
        pide.append(f'<input class="campo" name="confirma" type="email" autocomplete="off" placeholder="Escribe {E(c["correo"])}" aria-label="Tu correo" required>')
    return pagina(f"Eliminar cuenta · {NOMBRE}", atras="/cuenta", atras_texto="Tu cuenta", cuerpo=f"""<form method="post" action="/cuenta/eliminar">
<h1>Eliminar tu cuenta</h1>
<p class="sub">Se borra tu cuenta y tu {NOMBRE} con todo lo que tiene: grabaciones, notas, ajustes y conexiones. Tienes 7 días
para arrepentirte (en Tu cuenta, «No borrar mi cuenta»); después ya no se puede deshacer. Antes puedes bajar tus datos desde
la app: Ajustes › Seguridad › Descargar mis datos.</p>
<input type="hidden" name="usuario" autocomplete="username" value="{E(c['correo'])}">
{''.join(pide)}
<button class="btn peligro" type="submit">Borrar mi cuenta en 7 días</button>
<p class="mal" role="alert">{E(error)}</p>{'<p class="pie"><a href="/olvide">Olvidé mi contraseña</a></p>' if c.get('hash') else ''}</form>""")


def pag_respaldos(cods):
    filas = "".join(f"<span>{E(x)}</span>" for x in cods)
    return pagina(f"Códigos de respaldo · {NOMBRE}", f"""<h1>Guarda estos códigos</h1>
<p class="sub">Si pierdes tu teléfono, cada uno te deja entrar una vez. Solo los vas a ver ahorita: guárdalos en Notas o en tus contraseñas.</p>
<div class="respaldos copiable">{filas}</div>
<a class="btn solido" href="/cuenta" style="margin-top:14px">Ya están guardados</a>""")


_CSS_DIR = """<style>
.dir { display:flex; align-items:center; height:54px; border-radius:14px; background:var(--campo); border:1px solid transparent;
       padding:0 14px 0 16px; margin:0 0 6px; font-size:17px; }
.dir:focus-within { border-color: var(--l); }
.dir input { flex:1; min-width:0; border:0; background:transparent; color:var(--t); font:inherit; outline:none; padding:0; }
.dir span { color: var(--t2); white-space:nowrap; }
.estado-dir { min-height:22px; font-size:14px; color:var(--t2); margin:0 0 14px 4px; }
.estado-dir.ok { color: var(--bien); } .estado-dir.no { color: var(--mal); }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 22px; }
.chip { border:1px solid var(--l); background:transparent; color:var(--t); border-radius:999px; padding:9px 14px;
        font:15px/1 "IBM Plex Sans", -apple-system, system-ui, sans-serif; cursor:pointer; }
.chip.on { background: var(--t); color: var(--f); border-color: var(--t); }
.chip[disabled] { text-decoration: line-through; color: var(--t2); cursor:default; }
.nota { font-size:14px; color:var(--t2); margin:-8px 0 18px; }
</style>"""


def _js_direccion(dominio):
    """La revisión en vivo (la de verdad la hace el servidor al guardar)."""
    return """<script>(function () {
  var f = document.getElementById("fdir"), i = f.querySelector("input[name=d]"), e = document.getElementById("edir"),
      b = f.querySelector("button.solido"), t = null, ult = null;
  function chips(v) { f.querySelectorAll(".chip").forEach(function (c) { c.classList.toggle("on", c.dataset.d === v); }); }
  function revisar() {
    var v = i.value.trim().toLowerCase(); if (i.value !== v) i.value = v; chips(v);
    if (v === ult) return; ult = v; b.disabled = true;
    if (!v) { e.textContent = ""; e.className = "estado-dir"; return; }
    clearTimeout(t); t = setTimeout(function () {
      fetch("/api/direccion/libre?d=" + encodeURIComponent(v), {credentials: "same-origin"}).then(function (r) { return r.json(); })
        .then(function (d) { if (i.value.trim() !== v) return;
          e.textContent = d.libre ? "Libre: " + v + "." + __DOM__ : (d.motivo || "Esa no está libre");
          e.className = "estado-dir " + (d.libre ? "ok" : "no"); b.disabled = !d.libre; })
        .catch(function () {});
    }, 280);
  }
  i.addEventListener("input", revisar);
  f.querySelectorAll(".chip").forEach(function (c) { c.addEventListener("click", function () { if (c.disabled) return; i.value = c.dataset.d; revisar(); }); });
  revisar();
})();</script>""".replace("__DOM__", json.dumps(dominio))


def _chips(sugerencias, actual=""):
    salida = ""
    for d, libre in sugerencias:
        extra = "" if libre else f' disabled aria-label="{E(d)} (ocupada)"'
        salida += f'<button type="button" class="chip{" on" if d == actual else ""}" data-d="{E(d)}"{extra}>{E(d)}</button>'
    return salida


def pag_direccion(c, sugerencias, error=""):
    """Al crear la cuenta: «Tu dirección» (ana.onixpin.com), con sugerencias de su nombre. Saltable."""
    dom = dominio_de_clientes()
    primera = next((d for d, libre in sugerencias if libre), "")
    return pagina(f"Tu dirección · {NOMBRE}", f"""{_CSS_DIR}<h1>Tu dirección</h1>
<p class="sub">Así se va a llamar tu {NOMBRE} en internet. Escoge una o escribe la tuya.</p>
<form method="post" action="/direccion" id="fdir">
<div class="chips">{_chips(sugerencias, primera)}</div>
<label class="dir"><input name="d" value="{E(primera)}" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="{DI.MAX}"
 aria-label="Tu dirección"><span>.{E(dom)}</span></label>
<div class="estado-dir" id="edir" role="status"></div>
<p class="nota">De {DI.MIN} a {DI.MAX} letras, números o guiones. Después la puedes cambiar una vez.</p>
<button class="btn solido" type="submit">Usar esta</button>
<button class="btn otra" type="submit" name="saltar" value="1" formnovalidate style="margin-top:10px">Ahorita no</button>
<p class="mal" role="alert">{E(error)}</p></form>{_js_direccion(dom)}""")


def pag_cambiar_direccion(c, info, sugerencias, error="", msg=""):
    """Tu cuenta › Tu dirección: la actual, y cambiarla (la primera vez que escoges es libre; luego una vez)."""
    dom = dominio_de_clientes()
    actual = info.get("direccion") or ""
    ok = f'<p class="bien">{E(msg)}</p>' if msg else ""
    if info.get("dueno"):
        cuerpo = f"""<h1>Tu dirección</h1><p class="sub"><b>{E(actual)}.{E(dom)}</b></p><p class="nota">Es la tuya: no se cambia.</p>"""
    elif not info.get("puede"):
        cuerpo = f"""<h1>Tu dirección</h1><p class="sub"><b>{E(actual)}.{E(dom)}</b></p>
<p class="nota">{E(info.get("razon") or "Ya la cambiaste una vez.")}</p>{ok}"""
    else:
        reauth = ""
        if info.get("elegida"):
            if c.get("totp"):
                reauth = ('<input class="campo codigo" name="codigo" inputmode="numeric" autocomplete="one-time-code" '
                          'maxlength="6" placeholder="000000" aria-label="Código de verificación" required>')
            elif c.get("hash"):
                reauth = ('<input class="campo" name="actual" type="password" autocomplete="current-password" '
                          'placeholder="Tu contraseña" aria-label="Tu contraseña" required>'
                          '<p class="pie"><a href="/olvide">Olvidé mi contraseña</a></p>')
        aviso = ("La puedes cambiar una sola vez. La de antes te manda a la nueva 30 días y luego nadie la puede usar."
                 if info.get("elegida") else "Escoge la tuya. Después la puedes cambiar una vez más.")
        cuerpo = f"""<h1>Tu dirección</h1><p class="sub">Ahora: <b>{E(actual)}.{E(dom)}</b></p>
<form method="post" action="/cuenta/direccion" id="fdir">
<div class="chips">{_chips(sugerencias)}</div>
<label class="dir"><input name="d" value="" autocomplete="off" autocapitalize="none" spellcheck="false" maxlength="{DI.MAX}"
 aria-label="Dirección nueva" placeholder="nueva"><span>.{E(dom)}</span></label>
<div class="estado-dir" id="edir" role="status"></div>
<p class="nota">{E(aviso)}</p>
{reauth}
<button class="btn solido" type="submit" disabled>Cambiar</button>
<p class="mal" role="alert">{E(error)}</p>{ok}</form>{_js_direccion(dom)}"""
    return pagina(f"Tu dirección · {NOMBRE}", _CSS_DIR + cuerpo, atras="/cuenta", atras_texto="Tu cuenta")


def pag_aviso(titulo, texto, link=None, boton="Seguir"):
    b = f'<a class="btn solido" href="{E(link)}">{E(boton)}</a>' if link else ""
    return pagina(f"{titulo} · {NOMBRE}", f"""<h1>{E(titulo)}</h1><p class="sub">{E(texto)}</p>{b}""")


def pag_creando(sesion):
    """Crear su Ónix tarda un rato (medio minuto): una página que espera y lo manda solo cuando está."""
    return pagina(f"Preparando · {NOMBRE}", f"""<h1>Preparando tu {NOMBRE}</h1><p class="sub">Tarda uno o dos minutos: se crea tu Ónix y su dirección. En cuanto esté, se abre tu app.</p>
<p class="mal" id="e"></p>
<script>
(async () => {{
  for (let i = 0; i < 120; i++) {{
    try {{ const r = await fetch('/api/lista?s={E(sesion)}'); const d = await r.json();
      if (d.url) {{ location.href = d.url; return; }} if (d.error) {{ document.getElementById('e').textContent = d.error; return; }} }} catch (e) {{}}
    await new Promise(r => setTimeout(r, 2000));
  }}
  document.getElementById('e').textContent = 'Se está tardando más de lo normal. Vuelve a entrar en un minuto.';
}})();
</script>""")


# ------------------------------------------------------------------ HTTP
_creando = {}                     # cuenta id -> {"hilo", "url" | "error"}
_firmas_dir = {}                  # firmas de /api/direccion ya usadas (no se repiten): firma -> vence


_DOH = ("https://cloudflare-dns.com/dns-query?type=A&name=", "https://dns.google/resolve?type=A&name=")


def ya_existe_en_dns(host, abrir=None):
    """¿Internet ya ve esa dirección? Se pregunta a Cloudflare y a Google por DNS sobre https. Si el cel o la compu
    del cliente preguntan por su dirección antes de que exista, su internet se queda con «no existe» hasta 30 min (le
    pasó al primer cliente: «no existe el dominio» en su compu aunque ya estaba creado)."""
    abrir = abrir or urllib.request.urlopen
    vistos = 0
    for base in _DOH:
        try:
            req = urllib.request.Request(base + urllib.parse.quote(host), headers={"Accept": "application/dns-json",
                                                                                   "User-Agent": "OnixPortal/1"})
            with abrir(req, timeout=6) as r:
                d = json.loads(r.read() or b"{}")
            if d.get("Status") == 0 and any(x.get("type") in (1, 5) for x in d.get("Answer") or []):
                vistos += 1
        except Exception:
            continue
    return vistos == len(_DOH)


def esperar_dns(url, tope=90, cada=3, abrir=None, dormir=time.sleep):
    """Espera (hasta tope segundos) a que la dirección de su Ónix ya exista para Cloudflare y Google antes de mandarlo
    ahí. Regresa True si ya existía o apareció; False si se acabó el tiempo (se le manda igual)."""
    host = urllib.parse.urlparse(url or "").hostname or ""
    if not host or host in ("localhost", "127.0.0.1") or host.endswith(".ts.net"):
        return True
    for _ in range(max(1, int(tope / cada))):
        if ya_existe_en_dns(host, abrir):
            return True
        dormir(cada)
    log.warning("La dirección %s no apareció en DNS en %s s; se le manda igual", host, tope)
    return False


def crear_en_segundo_plano(cuenta):
    def ir():
        try:
            url = entrada_a_su_app(cuenta)
            esperar_dns(url)                  # que no pregunte por su dirección antes de que exista
            _creando[cuenta["id"]] = {"url": url}
        except Exception as e:
            log.warning("Crear Ónix de %s: %s", cuenta["correo"], e)
            _creando[cuenta["id"]] = {"error": str(e)}
    if cuenta["id"] not in _creando:
        _creando[cuenta["id"]] = {}
        threading.Thread(target=ir, daemon=True).start()


GALLETA = "__Host-onix_portal"       # __Host-: sin Domain, Secure, Path=/ -> ningún subdominio la puede poner ni pisar
GALLETA_VIEJA = "onix_portal"         # la de antes: ya NO se lee (un subdominio la podía «aventar» con Domain=onixpin.com
                                      # y meterte a su sesión); solo se borra. Se vuelve a entrar una vez.
GALLETA_CX = "__Host-onix_cx"


def _galleta_set(nombre, valor, max_age):
    return f"{nombre}={valor}; Max-Age={max_age}; Path=/; HttpOnly; SameSite=Lax; Secure"


class Manejador(BaseHTTPRequestHandler):
    def do_POST(self):
        return self._seguro(self._do_POST)

    def do_OPTIONS(self):
        return self._seguro(self._do_OPTIONS)

    def do_GET(self):
        return self._seguro(self._do_GET)


    timeout = 60                       # un cliente que manda la petición a cuentagotas (slowloris) se corta solo

    def send_response(self, *a, **k):
        self._respondio = True
        return super().send_response(*a, **k)

    def _largo(self, tope=2_000_000, cortar=False):
        """Content-Length validado: basura o negativo -> 400; más grande que el tope -> 413 (o se corta al tope si
        cortar: se acepta por compatibilidad; antes se leía a medias y el cuerpo llegaba cortado)."""
        crudo = self.headers.get("Content-Length")
        if crudo in (None, ""):
            return 0
        try:
            n = int(str(crudo).strip())
        except ValueError:
            raise _PeticionMala(400, "Content-Length inválido")
        if n < 0:
            raise _PeticionMala(400, "Content-Length inválido")
        if n > tope:                       # más grande que lo que acepta esa ruta: 413 ya, sin esperar
            raise _PeticionMala(413, "Demasiado grande")
        return n

    def _seguro(self, fn):
        """Corre el manejador: nada que mande un cliente deja una traza, una conexión colgada o un 500 sin cuerpo."""
        self._respondio = False
        try:
            return fn()
        except _PeticionMala as e:
            self._error_limpio(e.codigo, e.texto)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            log.warning("Petición %s %s: %s", self.command, str(self.path or "").split("?")[0][:80], e.__class__.__name__,
                        exc_info=True)
            self._error_limpio(500, "Error interno")

    def _error_limpio(self, codigo, texto):
        self.close_connection = True
        if getattr(self, "_respondio", False):
            return
        try:
            datos = json.dumps({"error": texto}, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(datos)
        except OSError:
            pass

    server_version = "OnixPortal/1"

    def log_message(self, fmt, *args):
        pass

    def _ip(self):
        # Solo se cree un encabezado de IP si la conexión viene de un proxy de esta misma máquina (Tailscale Serve o
        # cloudflared), y de X-Forwarded-For se toma el ÚLTIMO valor, el que puso ese proxy: el primero lo escribe
        # quien sea. Antes se tomaba CF-Connecting-IP o el primer valor tal cual, y cambiándolos en cada intento uno
        # se brincaba el freno por IP (el de la cuenta sí lo paraba).
        directa = self.client_address[0]
        if directa not in ("127.0.0.1", "::1"):
            return directa
        # Tailscale Serve y cloudflared siempre agregan X-Forwarded-For, y quien pregunta no lo puede quitar
        xff = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
        if xff:
            return xff[-1]
        # sin X-Forwarded-For solo puede ser el servidor.py de una Ónix (127.0.0.1 directo, sin proxy), que pasa en
        # CF-Connecting-IP la IP real de quien está entrando a su app
        return (self.headers.get("CF-Connecting-IP") or "").strip() or directa

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("CF-Connecting-IP"):
            # en onixpin.com con Cloudflare todos los subdominios van por https: includeSubDomains evita que alguien en
            # la red meta galletas por un http://algo.onixpin.com. Sin «preload» (eso no tiene vuelta atrás rápida).
            host = (self.headers.get("Host") or "").split(":")[0].lower()
            todos = registro().get("modo") == "cloudflare" and host in (dominio(), "www." + dominio())
            self.send_header("Strict-Transport-Security", "max-age=31536000" + ("; includeSubDomains" if todos else ""))
        if getattr(self, "_migrar", False) and not getattr(self, "_galleta_puesta", False):
            self._galleta_puesta = True
            self.send_header("Set-Cookie", _galleta_set(GALLETA_VIEJA, "x", 0))   # la vieja (sin __Host-) se borra
        super().end_headers()

    def _html(self, cuerpo, codigo=200, galleta=None, extra=()):
        b = cuerpo.encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        for k, v in extra:
            self.send_header(k, v)
        if galleta:
            self._poner_galleta(galleta)
        self.end_headers()
        self.wfile.write(b)

    def _origen_web(self):
        """Los formularios de la página (Webflow o onixpin.com) pueden leer la respuesta; nadie más."""
        o = (self.headers.get("Origin") or "").strip()
        ok = o in ("https://onixpin.com", "https://www.onixpin.com") or re.fullmatch(r"https://onix-[a-z0-9]+\.webflow\.io", o)
        return o if ok else ""

    def _do_OPTIONS(self):
        ruta = urllib.parse.urlparse(self.path).path.rstrip("/")
        o = self._origen_web()
        self.send_response(204 if (o and ruta in ("/api/invitacion", "/api/comentario")) else 403)
        if o and ruta in ("/api/invitacion", "/api/comentario"):
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _json(self, obj, codigo=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        if urllib.parse.urlparse(self.path).path.rstrip("/") in ("/api/invitacion", "/api/comentario") and self._origen_web():
            self.send_header("Access-Control-Allow-Origin", self._origen_web())
            self.send_header("Vary", "Origin")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _quiere_ir(self):
        """¿Venía a bajar Ónix para su compu (onixpin.com/instalar)? Se acuerda con una galleta de 15 min."""
        if getattr(self, "_ir_a", ""):
            return self._ir_a
        return "instalar" if re.search(r"(^|;\s*)onix_ir=instalar(;|$)", self.headers.get("Cookie") or "") else ""

    def _ir(self, url, galleta=None):
        ir = self._quiere_ir()
        # a la entrada de SU Ónix (la sesión firmada o el paso del dueño): que abra directo el instalador
        hacia_su_onix = ir and re.match(r"https://[A-Za-z0-9.\-]+/entrar(\?|$)", url)
        if hacia_su_onix:
            url += ("&" if "?" in url else "?") + "ir=" + ir
        self.send_response(303)
        self.send_header("Location", url)
        if hacia_su_onix:
            self.send_header("Set-Cookie", "onix_ir=; Path=/; Max-Age=0; Secure; SameSite=Lax")
        if galleta:
            self._poner_galleta(galleta)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _formulario(self):
        largo = self._largo(20000, cortar=True)
        crudo = self.rfile.read(largo).decode("utf-8", "ignore") if largo else ""
        if "json" in (self.headers.get("Content-Type") or ""):
            try:
                return {k: str(v) for k, v in _objeto(crudo).items()}
            except ValueError:
                return {}
        return {k: v[0] for k, v in urllib.parse.parse_qs(crudo).items()}

    def _mismo_navegador(self, est):
        """¿La vuelta de «Conectar» llegó al navegador que la empezó? (galleta onix_cx contra el hash en el estado)"""
        n = ""
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip(" \t").partition("=")   # solo ASCII: .strip() volvía «U+00A0__Host-…» la nuestra
            if k == GALLETA_CX and not n:
                n = v
        return bool(n) and _igual(hashlib.sha256(n.encode()).hexdigest(), str(est.get("n") or ""))

    def _galleta(self):
        nueva = ""
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip(" \t").partition("=")   # solo ASCII: .strip() volvía «U+00A0__Host-…» la nuestra
            if k == GALLETA and not nueva:
                nueva = v
            elif k == GALLETA_VIEJA:
                self._migrar = True                     # se borra en esta respuesta; nunca se usa
        return nueva

    def _poner_galleta(self, galleta):
        """Pone (o borra, con «x; Max-Age=0») la sesión del portal, siempre como __Host- y quitando la vieja."""
        self._galleta_puesta = True
        if str(galleta).startswith("x; Max-Age=0"):
            self.send_header("Set-Cookie", _galleta_set(GALLETA, "x", 0))
        else:
            self.send_header("Set-Cookie", _galleta_set(GALLETA, galleta, SESION_DIAS * 86400))
        self.send_header("Set-Cookie", _galleta_set(GALLETA_VIEJA, "x", 0))

    def _frenado(self):
        ahora, quien = time.time(), self._ip()
        _fallos[:] = [(t, q) for t, q in _fallos if ahora - t < 900][-5000:]
        return sum(1 for _, q in _fallos if q == quien) >= 8

    # ---- entrar con la cuenta y mandarlo a su app
    def _a_su_app(self, cuenta, galleta=None):
        if not cuenta.get("slug") and not cuenta.get("direccion") and registro().get("modo") == "cloudflare":
            return self._ir("/direccion", galleta)           # primero escoge cómo se va a llamar (ana.onixpin.com)
        if cuenta.get("slug") and cliente(cuenta["slug"]).get("portal_secreto"):
            try:
                return self._ir(entrada_a_su_app(cuenta), galleta)
            except Exception as e:
                return self._html(pag_aviso("Casi", str(e), "/entrar", "Intentar otra vez"), 500, galleta)
        crear_en_segundo_plano(cuenta)
        return self._html(pag_creando(galleta or self._galleta()), 200, galleta)

    def _cuenta(self):
        return cuenta_de_sesion(self._galleta())

    def _mismo_origen(self):
        """Lo que cambia la cuenta solo si el navegador dice que viene de esta misma página: los subdominios de los
        clientes son «el mismo sitio» y SameSite=Lax no los frena (nunca se confía en «termina en .onixpin.com»)."""
        origen = (self.headers.get("Origin") or "").rstrip("/")
        sitio = self.headers.get("Sec-Fetch-Site") or ""
        propio = url_portal().rstrip("/")
        permitidos = {propio, propio.replace("https://", "https://www.", 1)}
        # con Referrer-Policy: no-referrer el navegador manda «Origin: null» en cualquier POST de formulario, aunque sea
        # de esta misma página (así lo pide la especificación de fetch): a Valeria le salía «No se pudo» al escoger su
        # dirección. «null» solo cuenta si Sec-Fetch-Site confirma que viene de aquí mismo; sin eso se rechaza
        if origen == "null":
            return sitio == "same-origin"
        return not ((origen and origen not in permitidos) or (sitio and sitio not in ("same-origin", "none")))

    def _vieja(self):
        """Pidieron una dirección que un cliente dejó: 30 días se manda a la nueva, luego 404. True si ya contestó."""
        red = redireccion_vieja(self.headers.get("Host"))
        if red is None:
            return False
        if red:
            self.send_response(308 if self.command == "POST" else 301)
            self.send_header("Location", red + (self.path if self.path.startswith("/") else "/"))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        self._html(pag_aviso("Esta dirección ya no existe", f"Quien la usaba ya no está aquí. Si es tuya, entra en {dominio()}.",
                             f"https://{dominio()}/entrar", "Entrar"), 404)
        return True

    def _api_plan(self):
        """POST /api/plan, firmado por la Ónix de un cliente («llave|slug|ts», como las demás): su plan, su tope y si
        puede pensar. La lógica vive en portal_cobros.py."""
        P = sys.modules[__name__]
        slug = str(self.headers.get("X-Onix-Slug") or "")[:40]
        if not (slug and PL._firma_onix_ok(P, slug, self.headers.get("X-Onix-Ts"), self.headers.get("X-Onix-Firma"))):
            time.sleep(1)
            return self._json({"ok": False, "error": "firma"}, 403)
        try:
            d = PL._cuerpo(self, P)
        except _PeticionMala:
            d = {}
        cuenta = PL._cuenta_firmada(self, P)
        if not cuenta:                                  # una Ónix sin cuenta en el portal (la del dueño, o vieja)
            dueno = (registro().get("dueno") or {}).get("slug") == slug
            return self._json({"ok": True, "estado": "dueno" if dueno else "libre", "plan": "", "nombre": "",
                               "tope_usd": None, "hasta": 0, "limitada": False, "texto": "",
                               "cuenta_url": url_portal().rstrip("/") + "/cuenta"})
        return PCB.api_plan(self, P, cuenta, d)

    def _api_direccion(self):
        """La app de una Ónix (su servidor, firmando con el secreto del portal de ESA Ónix) pregunta por su dirección:
        info, sugerencias, libre, elegir. «elegir» solo es la primera vez (le había tocado la sugerida); cambiarla
        después se hace aquí en el portal, con tu contraseña o tu código."""
        cuerpo = self.rfile.read(self._largo(4000))
        slug = (self.headers.get("X-Onix-Slug") or "").strip()
        ts = (self.headers.get("X-Onix-Ts") or "").strip()
        firma = (self.headers.get("X-Onix-Firma") or "").strip()
        k = cliente(slug) if re.fullmatch(r"[a-z][a-z0-9-]{1,21}", slug or "") else {}
        sec = k.get("portal_secreto") or ""
        try:
            fresca = abs(time.time() - int(ts)) < 300
        except ValueError:
            fresca = False
        esperada = hmac.new(sec.encode(), f"direccion|{slug}|{ts}|{hashlib.sha256(cuerpo).hexdigest()}".encode(),
                            "sha256").hexdigest() if sec else ""
        if not (sec and fresca and _igual(firma, esperada)) or firma in _firmas_dir:
            return self._json({"error": "no"}, 403)
        _firmas_dir[firma] = time.time() + 600
        for x in [x for x, t in _firmas_dir.items() if t < time.time()]:
            _firmas_dir.pop(x, None)
        try:
            d = _objeto(cuerpo or b"{}")
        except ValueError:
            return self._json({"error": "json"}, 400)
        with con() as db:
            row = db.execute("SELECT * FROM cuentas WHERE slug = ?", (slug,)).fetchone()
        c = dict(row) if row else {"id": "", "slug": slug, "nombre": "", "correo": ""}
        info = info_direccion(c)
        base = {"ok": True, "direccion": info.get("direccion"), "dominio": dominio_de_clientes(),
                "elegida": bool(info.get("elegida")), "puede": bool(info.get("puede")), "dueno": bool(info.get("dueno")),
                "url_cambiar": url_portal().rstrip("/") + "/cuenta/direccion"}
        accion = str(d.get("accion") or "info")
        if accion == "info":
            return self._json(base)
        if accion == "sugerencias":
            return self._json({**base, "sugerencias": [{"d": x, "libre": l} for x, l in sugerencias_de(c)] if c["id"] else []})
        nueva = str(d.get("d") or "").strip()
        if accion == "libre":
            if tope_libre("s:" + slug):
                return self._json({"error": "Espera un momento"}, 429)
            m = DI.motivo(nueva) or ("Esa ya no está libre" if direccion_ocupada(nueva, menos_cuenta=c["id"] or None, propia=info.get("direccion"))
                                     and nueva != info.get("direccion") else None)
            return self._json({"libre": m is None, "motivo": m})
        if accion == "elegir":
            if info.get("dueno") or not c["id"]:
                return self._json({**base, "ok": False, "error": "Esa no se cambia aquí."}, 403)
            if info.get("elegida"):
                return self._json({**base, "ok": False, "error": "Para cambiarla otra vez, hazlo en tu cuenta.",
                                   "reautenticar": True}, 403)
            ok, msg = cambiar_direccion(c, nueva)
            info = info_direccion(c)
            return self._json({**base, "ok": ok, "mensaje": msg, "direccion": info.get("direccion"),
                               "elegida": bool(info.get("elegida")), "puede": bool(info.get("puede"))}, 200 if ok else 400)
        return self._json({"error": "acción"}, 400)

    def _correo_listo(self):
        return bool(secreto("correo.json").get("usuario"))

    def _mandar_codigo(self, cuenta, token):
        cod = nuevo_codigo(cuenta["id"], "verificar")
        if cod is None:
            return ("Ya se mandaron varios en la última hora. Espera un rato y pide otro." if _muchos_codigos(cuenta["id"])
                    else "Ya se mandó uno hace menos de un minuto. Espera tantito.")
        import correo_salida as CS
        nombre = (cuenta.get("nombre") or "").split(" ")[0]
        texto, html = CS.con_codigo(f"Hola{(' ' + nombre) if nombre else ''}, tu código para verificar tu correo es:", cod,
                                    f"Vence en {CODIGO_MIN} minutos. Si no fuiste tú, ignora este mensaje.")
        ok = mandar_correo(cuenta["correo"], f"{cod} es tu código de {NOMBRE}", texto, html)
        return "" if ok else "No se pudo mandar el correo. Inténtalo en un momento."

    def _despues_de_clave(self, cuenta, app=False, api=False, cc="", entrega="", social=False):
        """Ya puso bien su contraseña (o entró con Google/Apple): falta verificar el correo o el segundo paso?"""
        datos = {"app": bool(app), "cc": cc or ""}
        entrega = _entrega_ok(entrega) if not (app or api) else ""
        if entrega:
            datos["entrega"] = entrega
        if not cuenta.get("verificada") and cuenta.get("hash") and self._correo_listo():
            t = nuevo_pendiente(cuenta["id"], "verificar", datos)
            err = self._mandar_codigo(cuenta, t)
            if api:
                return self._json({"ok": True, "url": f"{url_portal()}/verificar?p={t}"})
            return self._html(pag_codigo(t, cuenta["correo"], err))
        if entrega:
            r = self._entregar(cuenta, entrega)
            if r is not None:
                return r
        if social:
            datos["social"] = True              # (si el dueño no tiene su llave a la mano, su Ónix sigue con Google)
        # el dueño: segundo paso obligatorio aquí (Face ID o su código de 6 dígitos) y termina en Tu cuenta. Sin su
        # llave a la mano, «entrar a mi Ónix con un código a mi correo» lo manda a su Ónix sin sesión en la web
        paso = PL.paso_del_dueno(sys.modules[__name__], cuenta, datos)
        if paso:
            # el dueño: MFA obligatorio. Sin nada, crea su llave (Face ID); con llave, confirma con Face ID
            if api:
                return self._json({"ok": True, "url": f"{url_portal()}{paso}"})
            return self._ir(paso)
        if cuenta.get("totp"):
            t = nuevo_pendiente(cuenta["id"], "dos", datos, minutos=10)
            if api:
                return self._json({"ok": True, "url": f"{url_portal()}/dos-pasos?p={t}"})
            return self._ir(f"/dos-pasos?p={t}")
        if api:
            try:
                return self._json({"ok": True, "url": entrada_a_su_app(cuenta)})
            except Exception as e:
                return self._json({"error": str(e)}, 500)
        return self._terminar(cuenta, datos)

    def _dueno_a_su_onix(self, cuenta, social=False):
        """El dueño ya puso aquí su contraseña (o entró con Google/Apple). Su Ónix no le vuelve a pedir contraseña: le
        pasa un «paso» firmado (5 min, un solo uso) y ahí solo hace el segundo paso (el código a su correo). Antes su
        Ónix le pedía otra contraseña (la del panel) y parecía que la de su cuenta «no era»."""
        slug = cuenta.get("slug")
        c = cliente(slug) if slug else {}
        host = c.get("host_publico") or c.get("host")
        if not host:
            return None
        if not c.get("portal_secreto"):
            self._ir(f"https://{host}/entrar" + ("?google=1" if social else ""))
            return True
        self._ir(f"https://{host}/entrar?paso=" + firmar_paso(c["portal_secreto"], cuenta["correo"],
                                                              "google" if social else "clave"))
        return True

    def _entregar(self, cuenta, h):
        """Entró con Google desde la app de pantalla de inicio: la hoja no se queda con nada. Se le pasa a su Ónix un
        pase firmado (con una llave derivada de su secreto) con la huella de la app y qué segundo paso tiene la
        cuenta; el segundo paso (Face ID, código o contraseña) se hace ya dentro de la app. None si su Ónix no está
        lista (sigue la entrada de siempre)."""
        slug = cuenta.get("slug")
        c = cliente(slug) if slug else {}
        host = c.get("host_publico") or c.get("host")
        if not (c.get("portal_secreto") and host):
            return None
        factores = {"llaves": PL.tiene_llaves(sys.modules[__name__], cuenta["id"]), "clave": bool(cuenta.get("hash")),
                    "totp": bool(cuenta.get("totp"))}
        pase = EN.firmar(c["portal_secreto"], cuenta["correo"], h, factores)
        return self._ir(f"https://{host}/entrar/entrega?e={urllib.parse.quote(pase, safe='')}")

    def _terminar(self, cuenta, datos):
        """Todo listo: a su Ónix (o de regreso a la app de iPhone si entró con Google desde ahí)."""
        if datos.get("app"):
            # Google se abrió en Safari: la galleta que se pone ahí no le sirve a la app. Se regresa a la app con un
            # pase de un solo uso al portal (/continuar), que pone la sesión ADENTRO de la app y la manda a su Ónix
            # atado a la app que lo pidió (como PKCE): la app guardó un secreto y mandó solo su huella (cc); al
            # regresar manda el secreto. Si otra app se roba el onix://, sin ese secreto el pase no le sirve.
            if not datos.get("cc"):
                return self._html(pag_aviso("Vuelve a la app", "Abre Ónix y toca «Continuar con Google» otra vez.", "/entrar", "Entrar"), 400)
            t = nuevo_pendiente(cuenta["id"], "continuar", {"cc": datos["cc"]}, minutos=2)
            ir = "onix://entrar?a=" + urllib.parse.quote(f"{url_portal()}/continuar?t={t}", safe="")
            # La hoja de Safari no siempre sigue sola un salto a onix:// (a Rodrigo se le quedaba Ónix abierto ahí
            # adentro): se intenta solo y queda un botón para regresar a la app con un toque
            return self._html(pag_aviso("Listo", "Toca el botón para regresar a la app de Ónix.", ir, "Abrir Ónix").replace(
                "</body>", f'<script>setTimeout(function(){{location.href={json.dumps(ir)}}},150)</script></body>', 1))
        if cuenta.get("slug") and not self._quiere_ir() and "OnixApp" not in (self.headers.get("User-Agent") or ""):
            return self._ir("/cuenta", nueva_sesion(cuenta["id"]))   # en la web: tu cuenta, con «Abrir mi Ónix» arriba
        return self._a_su_app(cuenta, nueva_sesion(cuenta["id"]))

    def _archivo_web(self, nombre, con_sesion=False):
        """Archivos de nube/web (la página de onixpin.com): solo nombres sencillos y extensiones conocidas."""
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", nombre or "") or ".." in nombre:
            return self._crudo(404, "text/plain", b"no")
        ruta = WEB / nombre
        tipo = WEB_TIPOS.get(ruta.suffix.lower())
        if not tipo or not ruta.is_file():
            return self._crudo(404, "text/plain", b"no")
        datos = ruta.read_bytes()
        if con_sesion and ruta.suffix == ".html":         # ya tienes cuenta: «Entrar» se vuelve «Abrir mi Ónix»
            datos = re.sub(rb'<a href="/entrar">Entrar</a>(\s*<a href="/privacidad">)',       # abajo: «Tu cuenta»
                           rb'<a href="/cuenta">Tu cuenta</a>\1', datos)
            datos = (datos.replace(b'<a href="/entrar">Entrar</a>', '<a href="/cuenta">Tu cuenta</a>'.encode())
                     .replace(b'href="/entrar">Ya tengo cuenta</a>', 'href="/cuenta">Tu cuenta</a>'.encode())
                     .replace(b'<a class="boton chico" href="/#invitacion">Pedir invitaci\xc3\xb3n</a>',
                              '<a class="boton chico" href="/?ir=1">Abrir mi Ónix</a>'.encode())
                     .replace(b'<a class="boton chico" href="#invitacion">Pedir invitaci\xc3\xb3n</a>',
                              '<a class="boton chico" href="/?ir=1">Abrir mi Ónix</a>'.encode()))
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-cache" if ruta.suffix == ".html" else "public, max-age=604800")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if ruta.suffix == ".html":
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
                             "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(datos)

    def _crudo(self, codigo, tipo, datos):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def _do_GET(self):
        if self._vieja():
            return
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        ruta = u.path.rstrip("/") or "/"
        if ruta == "/direccion":                         # al crear la cuenta: «Tu dirección»
            yo = self._cuenta()
            if not yo:
                return self._ir("/entrar?quedarse=1")
            if yo.get("slug"):
                return self._ir("/cuenta/direccion")
            return self._html(pag_direccion(yo, sugerencias_de(yo)))
        if ruta == "/api/direccion/libre":               # la revisión en vivo (solo con sesión y con tope)
            yo = self._cuenta()
            if not yo:
                return self._json({"error": "Entra primero"}, 401)
            if tope_libre(self._ip()) or tope_libre("c:" + yo["id"]):
                return self._json({"error": "Espera un momento"}, 429)
            d = (q.get("d") or "").strip()
            propia = info_direccion(yo).get("direccion")
            m = DI.motivo(d) or ("Esa ya no está libre" if d != propia and direccion_ocupada(d, menos_cuenta=yo["id"], propia=propia) else None)
            return self._json({"libre": m is None, "motivo": m})
        if ruta in ("/.well-known/apple-app-site-association", "/mfa", "/mfa/listo", "/mfa/codigo", "/mfa/onix") and \
                PL.atender(self, sys.modules[__name__], ruta, "GET"):
            return
        if ruta == "/salud":
            return self._json({"ok": True})
        if ruta in ("/", "/entrar"):
            yo = cuenta_de_sesion(self._galleta())
            app = "OnixApp" in (self.headers.get("User-Agent") or "")
            # en el navegador onixpin.com siempre enseña la página (con sesión, sus botones dicen «Abrir mi Ónix» y
            # llevan a /?ir=1); la app del iPhone, ?ir=1 y los regresos con ?para= van directo a tu Ónix
            if yo and ruta == "/" and not q.get("quedarse") and (app or q):
                return self._a_su_app(yo)
            if ruta == "/" and not q and not app:
                return self._archivo_web("index.html", con_sesion=bool(yo))
            if yo and ruta == "/entrar" and not app and not q:
                return self._ir("/cuenta")                    # ya entraste: tu cuenta (de ahí abres tu Ónix)
            return self._html(pag_entrar(para=q.get("para", "")))
        if ruta in ("/instalar", "/descargar"):
            # Bajar Ónix para tu compu: solo con cuenta (y para tener cuenta te tuvieron que invitar). Con sesión te
            # lleva a tu Ónix con el instalador abierto; sin sesión, primero entras y luego sigue solo
            yo = cuenta_de_sesion(self._galleta())
            if yo:
                self._ir_a = "instalar"
                return self._a_su_app(yo)
            cuerpo = pag_entrar(titulo="Ónix en tu compu", sub="Entra con tu cuenta y sigue la descarga para Mac o Windows.")
            return self._html(cuerpo, 200, extra=[("Set-Cookie", "onix_ir=instalar; Path=/; Max-Age=900; Secure; HttpOnly; SameSite=Lax")])
        if ruta in ("/inicio", "/web"):                  # la página aunque tengas sesión abierta
            return self._archivo_web("index.html")
        if ruta in ("/compu", "/clases", "/cel", "/claude", "/pin", "/por-dentro"):   # una página por tema (nube/armar_web.py)
            return self._archivo_web(ruta[1:] + ".html", con_sesion=bool(cuenta_de_sesion(self._galleta())))
        if ruta.startswith("/web/"):
            return self._archivo_web(ruta[5:])
        # «Agregar a inicio» en el iPhone: sin esto salía una «Ó» en vez de los ojos (las páginas del portal no decían
        # cuál era su ícono e iOS lo busca en la raíz). Desde la pantalla de inicio abre directo tu Ónix (/?ir=1)
        if ruta in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png"):
            return self._archivo_web("icono-180.png")
        if ruta == "/manifest.webmanifest":
            return self._crudo(200, "application/manifest+json", MANIFIESTO_PORTAL)
        if ruta == "/.well-known/security.txt":
            return self._crudo(200, "text/plain; charset=utf-8", SEGURIDAD_TXT)
        if ruta in ("/robots.txt",):                     # cada página de tema va aquí también (faltaba /por-dentro)
            return self._crudo(200, "text/plain; charset=utf-8", b"User-agent: *\nAllow: /$\nAllow: /web/\nAllow: /compu\nAllow: /clases\nAllow: /cel\nAllow: /claude\nAllow: /pin\nAllow: /por-dentro\nAllow: /privacidad\nAllow: /terminos\nDisallow: /\n")
        if ruta == "/registro":
            return self._html(pag_registro())
        if ruta == "/verificar":
            pend = ver_pendiente(q.get("p"), "verificar")
            c = pend and cuenta_por_id(pend["cuenta"])
            correo_p = c["correo"] if c else (pend or {}).get("datos", {}).get("correo")
            if not correo_p:
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar y te llega otro código.", "/entrar", "Entrar"), 400)
            return self._html(pag_codigo(q["p"], correo_p))
        if ruta == "/continuar":                        # el pase de regreso de la app (ver _terminar)
            pend = ver_pendiente(q.get("t"), "continuar")
            c = pend and cuenta_por_id(pend["cuenta"])
            v = q.get("v", "")
            huella = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).decode().rstrip("=") if v else ""
            if not c or not pend["datos"].get("cc") or not _igual(huella, pend["datos"]["cc"]):
                if pend:
                    cerrar_pendiente(q["t"])
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar.", "/entrar", "Entrar"), 400)
            cerrar_pendiente(q["t"])
            return self._a_su_app(c, nueva_sesion(c["id"]))
        if ruta == "/dos-pasos":
            if not ver_pendiente(q.get("p"), "dos"):
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar.", "/entrar", "Entrar"), 400)
            return self._html(pag_dos_pasos(q["p"]))
        if ruta.startswith("/cuenta"):
            yo = self._cuenta()
            if not yo:
                return self._ir("/entrar?quedarse=1")
            if ruta == "/cuenta":
                avisos = {"listo": "Listo, tu plan quedó activo. Te llega un correo con los detalles.",
                          "revision": "Mercado Pago está revisando tu tarjeta. En cuanto la apruebe, tu plan queda activo.",
                          "tarjeta": "Listo, tu tarjeta nueva quedó guardada. Tu siguiente cobro sale de ella.",
                          "facturacion": "Listo, tus datos de facturación quedaron guardados. Ya puedes pedir la factura de cada pago."}
                return self._html(pag_cuenta(yo, avisos.get(q.get("plan") or "", "")))
            if ruta.startswith("/cuenta/plan/") and PCB.atender_get(self, sys.modules[__name__], ruta, q, yo):
                return
            if ruta == "/cuenta/clave":
                return self._html(pag_clave(yo))
            if ruta == "/cuenta/direccion":
                return self._html(pag_cambiar_direccion(yo, info_direccion(yo), sugerencias_de(yo)))
            if ruta == "/cuenta/eliminar":
                return self._html(pag_eliminar(yo))
            if ruta == "/cuenta/dos-pasos":
                if yo.get("totp"):
                    return self._html(pag_quitar_dos())
                sec = totp_nuevo_secreto()
                return self._html(pag_activar_dos(yo, nuevo_pendiente(yo["id"], "activar", {"secreto": sec}, minutos=20), sec))
        if ruta == "/olvide":
            return self._html(pag_olvide())
        if ruta == "/restablecer":
            return self._html(pag_restablecer(q.get("t", "")))
        if ruta == "/salir":
            with _candado, con() as db:
                db.execute("DELETE FROM sesiones WHERE token = ?", (self._galleta(),))
            return self._ir("/entrar?quedarse=1", "x; Max-Age=0")
        if ruta in ("/conectar/spotify", "/conectar/spotify/ir") and not spotify_permitido(q.get("slug", "")):
            return self._html(pag_aviso("Spotify no se conecta aquí", "Pídele la canción a Ónix y te la abre en tu Spotify.",
                                        "/", "Volver"), 403)
        if ruta in ("/conectar/google", "/conectar/spotify", "/conectar/google/ir", "/conectar/spotify/ir"):
            # el botón «Conectar» de la app de un cliente. Primero una pantalla que dice A QUÉ Ónix se va a conectar
            # tu cuenta: sin ella, alguien podía mandarte SU link y, si dabas Permitir, tu correo quedaba en SU Ónix.
            partes = ruta.split("/")
            red, ir = partes[2], len(partes) > 3
            slug = q.get("slug", "")
            if not conectar_valido(red, slug, q.get("t", ""), q.get("f", "")):
                return self._html(pag_aviso("Ese botón ya venció", "Regresa a tu app y tócalo otra vez.", "/", "Volver"), 400)
            yo = self._cuenta()
            if yo and yo.get("slug") and yo["slug"] != slug:
                return self._html(pag_aviso("Ese link no es tuyo", "Es de la Ónix de otra persona. Conecta desde tu propia app.",
                                            "/", "Volver"), 403)
            if not ir:
                return self._html(pag_confirmar_conexion(red, slug, u.query))
            nonce = secrets.token_urlsafe(16)
            destino = url_conectar(red, slug, nonce)
            if not destino:
                return self._html(pag_aviso("Todavía no", "Esta conexión aún no está activada. Pronto.", "/", "Volver"), 404)
            self.send_response(303)
            self.send_header("Location", destino)
            self.send_header("Set-Cookie", _galleta_set(GALLETA_CX, nonce, 900))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if ruta == "/spotify/vuelta":
            est = tomar_estado(q.get("state", ""))
            if not est or est.get("conectar") != "spotify" or not self._mismo_navegador(est):
                return self._html(pag_aviso("No se pudo", "Spotify no regresó bien. Inténtalo otra vez desde tu app.", "/", "Volver"), 400)
            if not q.get("code"):                       # le diste «Cancelar» en Spotify
                return self._html(pag_conectado(est["slug"], "spotify", False))
            try:
                refresh, correo = spotify_vuelta(q["code"])
                guardar_conexion(est["slug"], "spotify", refresh, correo)
                log.info("Spotify conectado para %s", est["slug"])
            except Exception as e:
                log.warning("Spotify (%s): %s", est.get("slug"), e)
                return self._html(pag_conectado(est["slug"], "spotify", False))
            return self._html(pag_conectado(est["slug"], "spotify"))
        if ruta == "/api/conexion/token":                # la Ónix del cliente: un token corto de Google o Spotify
            slug = slug_de_relevo(q.get("token", ""))
            if not slug:
                return self._json({"error": "token"}, 401)
            red = q.get("red", "")
            if red == "spotify" and not spotify_permitido(slug):
                return self._json({"conectado": False, "access_token": None, "vence": 0, "cuenta": ""})
            tok, vence = token_de_conexion(slug, red)
            return self._json({"conectado": bool(tok), "access_token": tok, "vence": vence, "cuenta": conexion(slug, red)[1] if tok else ""})
        if ruta == "/api/conexion/quitar":               # «Desconectar» en la app del cliente (lo pide su Ónix)
            slug = slug_de_relevo(q.get("token", ""))
            if not slug:
                return self._json({"error": "token"}, 401)
            quitar_conexion(slug, q.get("red", ""))
            return self._json({"ok": True})
        if ruta == "/api/conexion/estado":               # qué botones enseñar y qué ya está conectado
            slug = slug_de_relevo(q.get("token", ""))
            if not slug:
                return self._json({"error": "token"}, 401)
            out = {}
            for red, archivo in (("google", "google.json"), ("spotify", "spotify.json")):
                refresh, cuenta = conexion(slug, red)
                disponible = bool(secreto(archivo).get("client_id")) and (red != "spotify" or spotify_permitido(slug))
                out[red] = {"disponible": disponible, "conectado": bool(refresh) and disponible, "cuenta": cuenta}
            out["spotify_buscar"] = bool(secreto("spotify.json").get("client_secret"))
            return self._json(out)
        if ruta.startswith("/dividir/") and PD.atender_get(self, sys.modules[__name__], ruta):
            return                                       # la página de un grupo de gastos (cualquiera con el link)
        if ruta == "/privacidad":                       # públicas: Google las pide para dejar publicar la app
            return self._html(pag_privacidad())
        if ruta == "/terminos":
            return self._html(pag_terminos())
        if ruta == "/api/redes":                        # la pantalla de entrada de cada Ónix: qué botones enseñar
            return self._json({"google": bool(secreto("google.json").get("client_id")),
                               "apple": bool(secreto("apple.json").get("client_id"))})
        if ruta == "/google":
            g = google_url(q.get("para", ""), q.get("app") == "1", q.get("cc", ""), q.get("entrega", ""))
            return self._ir(g) if g else self._html(pag_aviso("Todavía no", "Entrar con Google aún no está activado.", "/entrar", "Volver"), 404)
        if ruta == "/google/vuelta":
            est = tomar_estado(q.get("state", ""))
            if est and est.get("conectar") == "google":     # «Conectar Google» desde la app (no es entrar)
                if not self._mismo_navegador(est):
                    log.warning("Conectar Google (%s): la vuelta llegó a otro navegador; no se guarda", est.get("slug"))
                    return self._html(pag_aviso("No se pudo", "Termina de conectar en el mismo teléfono o navegador donde "
                                                "tocaste «Conectar». Inténtalo otra vez desde tu app.", "/", "Volver"), 400)
                if not q.get("code"):
                    return self._html(pag_conectado(est["slug"], "google", False))
                try:
                    d = google_vuelta(q["code"])
                    if not d.get("refresh"):
                        raise RuntimeError("Google no dio permiso para seguir leyendo")
                    guardar_conexion(est["slug"], "google", d["refresh"], d.get("correo", ""))
                    _tokens.pop((est["slug"], "google"), None)
                    log.info("Google conectado para %s", est["slug"])
                except Exception as e:
                    log.warning("Conectar Google (%s): %s", est.get("slug"), e)
                    return self._html(pag_conectado(est["slug"], "google", False))
                return self._html(pag_conectado(est["slug"], "google"))
            if not est or not q.get("code"):
                return self._html(pag_aviso("No se pudo", "Google no regresó bien. Inténtalo otra vez.", "/entrar", "Volver"), 400)
            try:
                cuenta = cuenta_social("google", google_vuelta(q["code"]))
            except Exception as e:
                log.warning("Google: %s", e)
                return self._html(pag_aviso("No se pudo", "No se pudo entrar con Google. Inténtalo otra vez o usa correo y contraseña.", "/entrar", "Volver"), 400)
            # la app de iPhone abrió Google en Safari (Google no deja entrar desde adentro de una app): al terminar
            # (y después del segundo paso, si lo tiene) regresa a la app con su entrada firmada
            return self._despues_de_clave(cuenta, app=est.get("app"), cc=est.get("cc", ""), entrega=est.get("entrega", ""), social=True)
        if ruta == "/apple":
            a = apple_url(q.get("para", ""), q.get("app") == "1", q.get("cc", ""), q.get("entrega", ""))
            return self._ir(a) if a else self._html(pag_aviso("Todavía no", "Entrar con Apple aún no está activado.", "/entrar", "Volver"), 404)
        if ruta == "/api/lista":                  # la página de «preparando» pregunta si ya está su Ónix
            yo = cuenta_de_sesion(q.get("s") or self._galleta())
            if not yo:
                return self._json({"error": "Tu sesión se cerró, vuelve a entrar."})
            est = _creando.get(yo["id"]) or {}
            if est.get("url"):
                _creando.pop(yo["id"], None)
                return self._json({"url": est["url"]})
            if est.get("error"):
                _creando.pop(yo["id"], None)
                return self._json({"error": est["error"]})
            if not est and yo.get("slug"):
                try:
                    return self._json({"url": entrada_a_su_app(yo)})
                except Exception as e:
                    return self._json({"error": str(e)})
            crear_en_segundo_plano(yo)
            return self._json({})
        return self._html(pag_aviso("No existe", "Esa página no está.", "/", "Ir al inicio"), 404)

    def _do_POST(self):
        if self._vieja():
            return
        u = urllib.parse.urlparse(self.path)
        ruta = u.path.rstrip("/") or "/"
        if ruta == "/api/direccion":                     # la app de una Ónix, firmada (ver _api_direccion)
            return self._api_direccion()
        if ruta.startswith("/api/llave/"):              # llaves de acceso (Face ID): nube/portal_llaves.py
            PL.atender(self, sys.modules[__name__], ruta, "POST")
            return
        if ruta == "/api/correo/codigo":                 # su Ónix, firmada: el código del segundo paso web a SU correo
            PL.correo_codigo(self, sys.modules[__name__])
            return
        if ruta.startswith("/api/dividir") and PD.atender_post(self, sys.modules[__name__], ruta):
            return                                       # dividir gastos (con el link, o tu Ónix firmada)
        if ruta == "/api/mercadopago":                   # el aviso de Mercado Pago (firmado con el secreto del webhook)
            return PCB.webhook(self, sys.modules[__name__], u)
        if ruta == "/api/plan":                          # su Ónix, firmada: qué plan tiene y si puede pensar
            return self._api_plan()
        if ruta == "/api/admin":                         # la Ónix de Alex, firmada: sus suscriptores y la lista de espera
            return PA.api(self, sys.modules[__name__])
        f = self._formulario()
        if ruta == "/direccion":                         # «Tu dirección» al crear la cuenta
            if not self._mismo_origen():
                return self._html(pag_aviso("No se pudo", "Hazlo desde la página de tu cuenta.", "/", "Volver"), 403)
            yo = self._cuenta()
            if not yo:
                return self._ir("/entrar?quedarse=1")
            if yo.get("slug"):
                return self._ir("/cuenta/direccion")
            if f.get("saltar"):
                d = slug_libre(yo.get("nombre") or "", yo["correo"])
                with _candado, con() as db:
                    db.execute("UPDATE cuentas SET direccion = ?, direccion_elegida = 0 WHERE id = ?", (d, yo["id"]))
                _ocupadas_cache["t"] = 0
            else:
                if tope_libre("c:" + yo["id"]):
                    return self._html(pag_direccion(yo, sugerencias_de(yo), "Espera un momento y vuelve a intentar."), 429)
                ok, msg = cambiar_direccion(yo, (f.get("d") or "").strip().lower())
                if not ok:
                    return self._html(pag_direccion(yo, sugerencias_de(yo), msg), 400)
            return self._a_su_app(cuenta_por_id(yo["id"]))
        correo = (f.get("correo") or "").strip().lower()
        if ruta == "/api/comentario":                   # la caja de comentarios de onixpin.com
            if f.get("sitio"):
                return self._json({"ok": True})
            ahora, ip = time.time(), self._ip()
            _comentarios_ip[:] = [(t, x) for t, x in _comentarios_ip if ahora - t < 3600][-5000:]
            if sum(1 for _, x in _comentarios_ip if x == ip) >= 8:
                return self._json({"ok": False, "error": "Ya enviaste varios comentarios. Intenta de nuevo más tarde."}, 429)
            texto = (f.get("texto") or f.get("comentario") or "").strip()[:2000]
            nombre = re.sub(r"\s+", " ", f.get("nombre") or "").strip()[:80]
            if len(texto) < 3:
                return self._json({"ok": False, "error": "Escribe tu comentario."}, 400)
            if correo and (not CORREO_OK.match(correo) or len(correo) > 254):
                return self._json({"ok": False, "error": "Revisa tu correo o déjalo vacío."}, 400)
            _comentarios_ip.append((ahora, ip))
            guardar_comentario(texto, nombre, correo, ip)
            log.info("Nuevo comentario en la página")
            return self._json({"ok": True})
        if ruta == "/api/invitacion":                   # «Pedir invitación» de onixpin.com
            if f.get("sitio"):                          # el campo escondido: solo un robot lo llena
                return self._json({"ok": True})
            ahora, ip = time.time(), self._ip()
            _solicitudes_ip[:] = [(t, x) for t, x in _solicitudes_ip if ahora - t < 3600][-5000:]
            if sum(1 for _, x in _solicitudes_ip if x == ip) >= 5:
                return self._json({"ok": False, "error": "Ya enviaste varias solicitudes. Intenta de nuevo más tarde."}, 429)
            nombre = re.sub(r"\s+", " ", f.get("nombre") or "").strip()[:80]
            uso = (f.get("uso") or "").strip().lower()
            uso = uso if uso in USOS else ""
            nota = (f.get("nota") or f.get("mensaje") or "").strip()[:500]
            if not CORREO_OK.match(correo) or len(correo) > 254:
                return self._json({"ok": False, "error": "Revisa tu correo."}, 400)
            if not nombre:
                return self._json({"ok": False, "error": "Escribe tu nombre."}, 400)
            _solicitudes_ip.append((ahora, ip))
            if guardar_solicitud(correo, nombre, uso, nota, ip):
                avisar_solicitud(correo, nombre, uso, nota)
                log.info("Nueva solicitud de invitación (%s)", uso or "-")
            return self._json({"ok": True})
        if ruta == "/registro":
            if self._frenado():
                time.sleep(2)
                return self._html(pag_registro("Demasiados intentos, espera unos minutos."), 429)
            nombre = " ".join((f.get("nombre") or "").split())[:40]
            clave = f.get("clave") or ""
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
                return self._html(pag_registro("Ese correo no se ve bien.", nombre, correo), 400)
            if not nombre:
                return self._html(pag_registro("Falta tu nombre.", nombre, correo), 400)
            if f.get("acepto") != "1":
                return self._html(pag_registro("Para crear tu cuenta tienes que aceptar los términos y el aviso de "
                                               "privacidad.", nombre, correo), 400)
            if not invitado(correo):
                _fallos.append((time.time(), self._ip()))
                return self._html(pag_registro(NO_INVITADO, nombre, correo), 403)
            debil = clave_debil(clave)
            if debil:
                return self._html(pag_registro(debil, nombre, correo), 400)
            h = hash_clave(clave)                       # fuera del candado: tarda una fracción de segundo
            with _candado, con() as c:
                existe = c.execute("SELECT * FROM cuentas WHERE correo = ?", (correo,)).fetchone()
                if not existe:
                    cid = secrets.token_hex(8)
                    c.execute("INSERT INTO cuentas (id, correo, nombre, hash, creada) VALUES (?, ?, ?, ?, ?)",
                              (cid, correo, nombre, h, time.time()))
                    cuenta = dict(c.execute("SELECT * FROM cuentas WHERE id = ?", (cid,)).fetchone())
            if existe and existe["hash"] and not cuenta_frenada(correo) and clave_ok(clave, existe["hash"]):
                # Ya tenía cuenta y puso SU contraseña (volvió a «Crear cuenta» en vez de «Entrar»): es ella, entra
                # normal. Antes caía en la pantalla de mentiritas de abajo y el código nunca le llegaba (a Valeria)
                acierto_cuenta(correo)
                log.info("Registro con un correo que ya tenía cuenta y su contraseña: entra (%s)", correo)
                return self._despues_de_clave(dict(existe))
            if existe:
                fallo_cuenta(correo)                    # la contraseña no era: cuenta como intento fallido
                # Ese correo ya tiene cuenta. En pantalla se ve igual que una cuenta nueva («revisa tu correo»): así
                # nadie averigua quién usa Ónix. Al dueño le llega un aviso y su código de siempre no cambia.
                _fallos.append((time.time(), self._ip()))
                if nuevo_codigo("aviso-" + existe["id"], "registro-repetido") is not None:
                    mandar_aviso(correo, f"Ya tienes cuenta de {NOMBRE}", "Ya tienes cuenta",
                                 [f"Alguien (quizá tú) intentó crear una cuenta de {NOMBRE} con este correo, pero ya tienes una. "
                                  f"Si no recuerdas tu contraseña, pide una nueva en {url_portal()}/olvide.",
                                  "Si no fuiste tú, no tienes que hacer nada."],
                                 boton=(f"Entrar a {NOMBRE}", f"{url_portal()}/entrar"))
                t = nuevo_pendiente("x-" + secrets.token_hex(8), "verificar", {"correo": correo})
                return self._html(pag_codigo(t, correo))
            log.info("Cuenta nueva: %s", correo)
            return self._despues_de_clave(cuenta)
        if ruta in ("/entrar", "/api/entrar"):
            es_api = ruta == "/api/entrar"
            if self._frenado():
                time.sleep(2)
                return self._json({"error": "Demasiados intentos, espera unos minutos."}, 429) if es_api else \
                    self._html(pag_entrar("Demasiados intentos, espera unos minutos.", correo), 429)
            if cuenta_frenada(correo):
                time.sleep(1)
                msg = "Muchos intentos con esta cuenta. Espera unos minutos o usa «Olvidé mi contraseña»."
                return self._json({"error": msg}, 429) if es_api else self._html(pag_entrar(msg, correo, f.get("para", "")), 429)
            with con() as c:
                r = c.execute("SELECT * FROM cuentas WHERE correo = ?", (correo,)).fetchone()
            if not r or not r["hash"]:
                gastar_tiempo(f.get("clave"))
            if not r or not r["hash"] or not clave_ok(f.get("clave") or "", r["hash"]):
                _fallos.append((time.time(), self._ip()))
                fallo_cuenta(correo)
                time.sleep(0.5)
                msg = "Correo o contraseña equivocados." if (r and r["hash"]) or not r else "Esa cuenta entra con Google o Apple (o ponle contraseña en «Olvidé mi contraseña»)."
                return self._json({"error": msg}, 401) if es_api else self._html(pag_entrar(msg, correo, f.get("para", "")), 401)
            acierto_cuenta(correo)
            cuenta = dict(r)
            if clave_vieja(cuenta["hash"]):            # se guardó con el hash viejo: ahora con el fuerte
                with _candado, con() as c:
                    c.execute("UPDATE cuentas SET hash = ? WHERE id = ?", (hash_clave(f.get("clave") or ""), cuenta["id"]))
            if es_api:                             # la pantalla de entrada de la app de un cliente: su sesión firmada
                para = (f.get("para") or "").strip()
                if para and cuenta.get("slug") and para != cuenta["slug"]:
                    return self._json({"error": f"Esa cuenta no es de esta {NOMBRE}. Entra desde {url_portal()}"}, 403)
            return self._despues_de_clave(cuenta, api=es_api)
        if ruta == "/verificar":
            t = f.get("p") or ""
            pend = ver_pendiente(t, "verificar")
            c = pend and cuenta_por_id(pend["cuenta"])
            if pend and not c and pend["datos"].get("correo"):   # registro con un correo que ya tenía cuenta
                fallo_pendiente(t)
                time.sleep(0.4)
                return self._html(pag_codigo(t, pend["datos"]["correo"], "Ese código no es. Revísalo o pide otro."), 401)
            if not c:
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar y te llega otro código.", "/entrar", "Entrar"), 400)
            if not revisar_codigo(c["id"], "verificar", f.get("codigo")):
                fallo_pendiente(t)
                return self._html(pag_codigo(t, c["correo"], "Ese código no es. Revísalo o pide otro."), 401)
            cerrar_pendiente(t)
            with _candado, con() as db:
                db.execute("UPDATE cuentas SET verificada = 1 WHERE id = ?", (c["id"],))
            c["verificada"] = 1
            log.info("Correo verificado: %s", c["correo"])
            mandar_aviso(c["correo"], f"Bienvenido a {NOMBRE}", "Ya quedó tu cuenta",
                         [f"Hola{(' ' + c['nombre']) if c.get('nombre') else ''},",
                          f"Tu cuenta de {NOMBRE} está lista. Entra cuando quieras con este correo.",
                          *PCB.texto_prueba(sys.modules[__name__], c),
                          "Si no fuiste tú, contéstanos este correo."],
                         boton=(f"Entrar a {NOMBRE}", url_portal()),
                         por_que="Te llegó porque creaste una cuenta de Ónix con este correo.", foto=True)
            return self._despues_de_clave(c, app=pend["datos"].get("app"), entrega=pend["datos"].get("entrega", ""))
        if ruta == "/reenviar":
            t = f.get("p") or ""
            pend = ver_pendiente(t, "verificar")
            c = pend and cuenta_por_id(pend["cuenta"])
            if pend and not c and pend["datos"].get("correo"):
                return self._html(pag_codigo(t, pend["datos"]["correo"], "", "Listo, se mandó otro. Revisa también en spam."))
            if not c:
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar y te llega otro código.", "/entrar", "Entrar"), 400)
            err = self._mandar_codigo(c, t)
            return self._html(pag_codigo(t, c["correo"], err, "" if err else "Listo, se mandó otro. Revisa también en spam."))
        if ruta == "/dos-pasos":
            t = f.get("p") or ""
            pend = ver_pendiente(t, "dos")
            c = pend and cuenta_por_id(pend["cuenta"])
            if not c:
                return self._html(pag_aviso("Ese paso ya venció", "Vuelve a entrar.", "/entrar", "Entrar"), 400)
            if cuenta_frenada("2p-" + c["id"]):
                return self._html(pag_dos_pasos(t, "Muchos intentos. Espera unos minutos."), 429)
            if not segundo_paso_ok(c, f.get("codigo")):
                fallo_pendiente(t)
                fallo_cuenta("2p-" + c["id"])
                _fallos.append((time.time(), self._ip()))
                time.sleep(0.6)
                return self._html(pag_dos_pasos(t, "Ese código no es. Fíjate que sea el de ahorita."), 401)
            cerrar_pendiente(t)
            return self._terminar(c, pend["datos"])
        if ruta.startswith("/cuenta/"):
            # CSRF: los subdominios de los clientes (<slug>.onixpin.com) son «el mismo sitio» y SameSite=Lax no los
            # frena. Lo que cambia la cuenta solo se acepta si el navegador dice que viene del mismo origen.
            origen = (self.headers.get("Origin") or "").rstrip("/")
            sitio = self.headers.get("Sec-Fetch-Site") or ""
            propio = url_portal().rstrip("/")
            permitidos = {propio, propio.replace("https://", "https://www.", 1)}
            if (origen and origen not in permitidos) or (sitio and sitio not in ("same-origin", "none")):
                log.warning("POST %s rechazado: Origin=%s Sec-Fetch-Site=%s", ruta, origen or "-", sitio or "-")
                return self._html(pag_aviso("No se pudo", "Esa acción solo se hace desde la página de tu cuenta.",
                                            "/cuenta", "Volver"), 403)
            yo = self._cuenta()
            if not yo:
                return self._ir("/entrar?quedarse=1")
            if ruta.startswith("/cuenta/plan/") and PCB.atender_post(self, sys.modules[__name__], ruta, yo, f):
                return
            if ruta == "/cuenta/clave":
                nueva = f.get("clave") or ""
                if yo.get("hash") and not clave_ok(f.get("actual") or "", yo["hash"]):
                    _fallos.append((time.time(), self._ip()))
                    return self._html(pag_clave(yo, "Tu contraseña actual no es esa."), 401)
                debil = clave_debil(nueva)
                if debil:
                    return self._html(pag_clave(yo, debil), 400)
                with _candado, con() as db:
                    db.execute("UPDATE cuentas SET hash = ? WHERE id = ?", (hash_clave(nueva), yo["id"]))
                    db.execute("DELETE FROM sesiones WHERE cuenta = ? AND token != ?", (yo["id"], self._galleta()))
                threading.Thread(target=cerrar_sesiones_de_su_onix, args=(yo.get("slug"),), daemon=True).start()
                mandar_aviso(yo["correo"], f"Cambiaste tu contraseña de {NOMBRE}", "Cambiaste tu contraseña",
                             "Se cambió la contraseña de tu cuenta. Si no fuiste tú, entra a «Olvidé mi contraseña» ahora mismo.",
                             boton=("Olvidé mi contraseña", f"{url_portal()}/olvide"))
                return self._html(pag_cuenta(cuenta_por_id(yo["id"]), "Listo, contraseña guardada. Tus otras sesiones se cerraron."))
            if ruta == "/cuenta/eliminar":
                # hay que volver a comprobar que eres tú (contraseña y/o código), aunque ya tengas sesión
                ok = True
                if yo.get("hash"):
                    ok = ok and clave_ok(f.get("clave") or "", yo["hash"])
                if yo.get("totp"):
                    ok = ok and segundo_paso_ok(yo, f.get("codigo"))
                if not yo.get("hash") and not yo.get("totp"):
                    ok = (f.get("confirma") or "").strip().lower() == yo["correo"]
                if not ok:
                    _fallos.append((time.time(), self._ip()))
                    fallo_cuenta(yo["correo"])
                    return self._html(pag_eliminar(yo, "No coincide. Revisa e inténtalo otra vez."), 401)
                vence = PL.programar_baja(sys.modules[__name__], yo)      # 7 días para arrepentirte (LFPDPPP)
                return self._html(pag_aviso("Tu cuenta se va a borrar",
                                            f"El {time.strftime('%d/%m/%Y', time.localtime(vence))} se borran tu cuenta y tu {NOMBRE} "
                                            "con todo lo que tiene. Si cambias de opinión, entra a Tu cuenta y toca «No borrar mi cuenta».",
                                            "/cuenta", "Tu cuenta"))
            if ruta == "/cuenta/no-borrar":
                PL.cancelar_baja(sys.modules[__name__], yo)
                return self._html(pag_cuenta(yo, "Listo, tu cuenta ya no se va a borrar."))
            if ruta == "/cuenta/direccion":
                info = info_direccion(yo)
                if info.get("elegida") and info.get("puede"):   # ya la escogió una vez: cambiarla pide que seas tú
                    if yo.get("totp"):
                        bien = segundo_paso_ok(yo, f.get("codigo"))
                    elif yo.get("hash"):
                        bien = clave_ok(f.get("actual") or "", yo["hash"])
                    else:                                       # entra solo con Google/Apple: sesión de hace poco
                        bien = time.time() - float(yo.get("s_creada") or 0) < 15 * 60
                        if not bien:
                            return self._html(pag_cambiar_direccion(yo, info, sugerencias_de(yo),
                                              "Por seguridad, sal y vuelve a entrar, y luego cámbiala (tienes 15 minutos)."), 401)
                    if not bien:
                        _fallos.append((time.time(), self._ip()))
                        time.sleep(0.6)
                        return self._html(pag_cambiar_direccion(yo, info, sugerencias_de(yo), "Eso no es correcto."), 401)
                ok, msg = cambiar_direccion(yo, (f.get("d") or "").strip().lower())
                yo = cuenta_por_id(yo["id"]) or yo
                return self._html(pag_cambiar_direccion(yo, info_direccion(yo), sugerencias_de(yo),
                                                        "" if ok else msg, msg if ok else ""), 200 if ok else 400)
            if ruta == "/cuenta/nombre":
                ok, dicho = PC.cambiar_nombre(sys.modules[__name__], yo, f.get("nombre"))
                yo = cuenta_por_id(yo["id"]) or yo
                return self._html(pag_cuenta(yo, dicho if ok else "", "" if ok else dicho), 200 if ok else 400)
            if ruta == "/cuenta/cerrar-todo":
                with _candado, con() as db:
                    db.execute("DELETE FROM sesiones WHERE cuenta = ? AND token != ?", (yo["id"], self._galleta()))
                threading.Thread(target=cerrar_sesiones_de_su_onix, args=(yo.get("slug"),), daemon=True).start()
                return self._html(pag_cuenta(yo, "Listo, tu cuenta se cerró en tus otros dispositivos y en la app de tu Ónix."))
            if ruta == "/cuenta/dos-pasos/activar":
                t = f.get("p") or ""
                pend = ver_pendiente(t, "activar")
                if not pend or pend["cuenta"] != yo["id"]:
                    return self._ir("/cuenta/dos-pasos")
                sec = pend["datos"]["secreto"]
                if not totp_ok(sec, f.get("codigo")):
                    fallo_pendiente(t)
                    return self._html(pag_activar_dos(yo, t, sec, "Ese código no es. Fíjate que sea el de Ónix y el de ahorita."), 401)
                cerrar_pendiente(t)
                cods, hs = nuevos_respaldos()
                with _candado, con() as db:
                    db.execute("UPDATE cuentas SET totp = ?, respaldo = ?, totp_desde = ? WHERE id = ?", (sec, hs, time.time(), yo["id"]))
                threading.Thread(target=cerrar_sesiones_de_su_onix, args=(yo.get("slug"),), daemon=True).start()
                mandar_aviso(yo["correo"], f"Activaste la verificación en dos pasos de {NOMBRE}", "Activaste la verificación en dos pasos",
                             "Desde ahora, al entrar te vamos a pedir un código de tu app. Si no fuiste tú, avísanos ya.")
                log.info("Dos pasos activado: %s", yo["correo"])
                return self._html(pag_respaldos(cods))
            if ruta in ("/cuenta/dos-pasos/quitar", "/cuenta/dos-pasos/respaldos"):
                if not yo.get("totp"):
                    return self._ir("/cuenta")
                if not segundo_paso_ok(yo, f.get("codigo")):
                    _fallos.append((time.time(), self._ip()))
                    return self._html(pag_quitar_dos("Ese código no es."), 401)
                if ruta.endswith("/quitar"):
                    with _candado, con() as db:
                        db.execute("UPDATE cuentas SET totp = NULL, respaldo = NULL, totp_desde = NULL WHERE id = ?", (yo["id"],))
                    mandar_aviso(yo["correo"], f"Apagaste la verificación en dos pasos de {NOMBRE}", "Apagaste la verificación en dos pasos",
                                 "Se apagó la verificación en dos pasos de tu cuenta. Si no fuiste tú, cambia tu contraseña ya.")
                    return self._html(pag_cuenta(cuenta_por_id(yo["id"]), "Listo, la verificación en dos pasos quedó apagada."))
                cods, hs = nuevos_respaldos()
                with _candado, con() as db:
                    db.execute("UPDATE cuentas SET respaldo = ? WHERE id = ?", (hs, yo["id"]))
                return self._html(pag_respaldos(cods))
            return self._json({"error": "no existe"}, 404)
        if ruta == "/olvide":
            if self._frenado():
                time.sleep(2)
                return self._html(pag_olvide(error="Demasiados intentos, espera unos minutos."), 429)
            _fallos.append((time.time() - 600, self._ip()))     # cuenta poquito: no se puede usar para mandar mil correos
            with con() as c:
                r = c.execute("SELECT * FROM cuentas WHERE correo = ?", (correo,)).fetchone()
            if r:
                t = enlace(r["id"], "restablecer", horas=1)
                mandar_aviso(correo, f"Tu contraseña de {NOMBRE}", "Ponte una contraseña nueva",
                             [f"Hola{(' ' + r['nombre']) if r['nombre'] else ''},",
                              "Para ponerte una contraseña nueva usa este botón. Sirve una hora.",
                              "Si no lo pediste tú, ignora este mensaje: tu contraseña no cambia."],
                             boton=("Poner contraseña nueva", f"{url_portal()}/restablecer?t={t}"))
            time.sleep(0.8)                        # igual de rápido haya cuenta o no: no se adivinan correos
            return self._html(pag_olvide_mandado(correo))
        if ruta == "/restablecer":
            clave = f.get("clave") or ""
            debil = clave_debil(clave)
            if debil:
                return self._html(pag_restablecer(f.get("t", ""), debil), 400)
            cid = tomar_enlace(f.get("t", ""), "restablecer")
            if not cid:
                return self._html(pag_aviso("Ese link ya no sirve", "Pide otro en «Olvidé mi contraseña».", "/olvide", "Pedir otro"), 400)
            with _candado, con() as c:
                c.execute("UPDATE cuentas SET hash = ?, verificada = 1 WHERE id = ?", (hash_clave(clave), cid))
                c.execute("DELETE FROM sesiones WHERE cuenta = ?", (cid,))     # se cierran las sesiones viejas
                cuenta = dict(c.execute("SELECT * FROM cuentas WHERE id = ?", (cid,)).fetchone())
            threading.Thread(target=cerrar_sesiones_de_su_onix, args=(cuenta.get("slug"),), daemon=True).start()   # y las de la app de su Ónix
            mandar_aviso(cuenta["correo"], f"Cambiaste tu contraseña de {NOMBRE}", "Cambiaste tu contraseña",
                         "Se cambió la contraseña de tu cuenta. Si no fuiste tú, entra a «Olvidé mi contraseña» ahora mismo.",
                         boton=("Olvidé mi contraseña", f"{url_portal()}/olvide"))
            return self._despues_de_clave(cuenta)
        if ruta == "/apple/vuelta":
            est = tomar_estado(f.get("state", ""))
            if not est or not f.get("code"):
                return self._html(pag_aviso("No se pudo", "Apple no regresó bien. Inténtalo otra vez.", "/entrar", "Volver"), 400)
            try:
                cuenta = cuenta_social("apple", apple_vuelta(f["code"], f.get("id_token", ""), f.get("user", "")))
            except Exception as e:
                log.warning("Apple: %s", e)
                return self._html(pag_aviso("No se pudo", "No se pudo entrar con Apple. Inténtalo otra vez o usa correo y contraseña.", "/entrar", "Volver"), 400)
            return self._despues_de_clave(cuenta, app=est.get("app"), cc=est.get("cc", ""), entrega=est.get("entrega", ""), social=True)
        return self._json({"error": "no existe"}, 404)


# ------------------------------------------------------------------ administración
def vincular(slug, correo):
    """Un cliente que ya existía (alta a mano) con su cuenta: se crea la cuenta sin contraseña y le llega el link."""
    correo = correo.strip().lower()
    c_reg = cliente(slug)
    if not c_reg:
        raise SystemExit(f"No hay un cliente «{slug}» en {REGISTRO}")
    if not c_reg.get("portal_secreto"):
        raise SystemExit(f"A «{slug}» le falta el secreto del portal: corre  sudo python3 clientes.py portal  primero")
    with _candado, con() as c:
        r = c.execute("SELECT * FROM cuentas WHERE correo = ?", (correo,)).fetchone()
        if r:
            c.execute("UPDATE cuentas SET slug = ? WHERE id = ?", (slug, r["id"]))
            cid = r["id"]
        else:
            cid = secrets.token_hex(8)
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada) VALUES (?, ?, ?, ?, ?, ?)",
                      (cid, correo, slug.capitalize(), "", slug, time.time()))
    t = enlace(cid, "restablecer", horas=48)
    link = f"{url_portal()}/restablecer?t={t}"
    ok = mandar_aviso(correo, f"Tu cuenta de {NOMBRE}", f"Ya tienes cuenta de {NOMBRE}",
                      [f"Ya tienes cuenta de {NOMBRE} con este correo. Ponte tu contraseña con este botón (sirve dos días).",
                       f"Después entras en {url_portal()}/entrar."],
                      boton=("Poner mi contraseña", link), por_que="Te llegó porque se creó una cuenta de Ónix con este correo.",
                      foto=True)
    print(f"Listo: {slug} ↔ {correo}." + ("" if ok else f" No pude mandar el correo (¿secretos/correo.json?). Pásale este link: {link}"))


def main():
    preparar()
    if len(sys.argv) > 1 and sys.argv[1] == "vincular":
        return vincular(sys.argv[2], sys.argv[3])
    srv = _ServidorLimitado((os.environ.get("ONIX_HOST") or "127.0.0.1", PUERTO), Manejador, maximo=200)
    srv.daemon_threads = True
    PL.vigilar_bajas(sys.modules[__name__])        # las cuentas que pidieron borrarse, a los 7 días
    PCB.vigilar(sys.modules[__name__])             # las suscripciones de Mercado Pago, cada 6 horas
    log.info("Portal de Ónix en el puerto %s (%s)", PUERTO, url_portal())
    srv.serve_forever()


if __name__ == "__main__":
    main()
