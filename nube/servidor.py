"""Servidor de Ónix en la nube: guarda los eventos que manda la PC (y después el Pin) y sirve el dashboard.

Solo usa la librería estándar de Python, así que corre igual en tu PC (para probar) que en el servidor de Oracle.

    python nube/servidor.py

Se configura con nube/nube.json (se crea solo la primera vez, con claves al azar):
    token       la clave con la que Ónix sube eventos y latidos (va en el encabezado Authorization: Bearer ...)
    clave_panel la contraseña del dashboard (el navegador la pide; el usuario puede ser cualquiera)
    puerto      8780 por defecto
También se pueden dar por variables de entorno: ONIX_TOKEN, ONIX_CLAVE_PANEL, ONIX_PUERTO.

Rutas:
    POST /api/eventos   {"eventos": [...]}  (token)
    POST /api/latido    {"dispositivo": "pc", ...}  (token)
    POST /api/pin/wg    {"id", "wg_pub", "vinculando"}, {"accion": "info"} o {"accion": "revocar", "id", "wg_pub"}
                        (token) tu PC da de alta en el túnel un Pin que se vinculó con su código, pregunta lo público
                        de la nube, o quita para siempre una llave que no era de tu Pin (lo atiende el puente)
    POST /pin/alta          {"codigo", "id", "wg_pub"}  (un Pin, sin sesión) entra al túnel con el código de la app
    POST /app/pin/rechazar  {"huella"}  (app) la huella del Pin que se conectó no es la de su pantalla: tu PC lo suelta
    GET  /api/datos?dias=7                  (clave del panel) lo que dibuja el dashboard
    POST /app/reflejo   {"accion": "ver"|"generar", "periodo", "desfase"}  (app) Actividad y uso › Tu reflejo
    GET  /                                  (clave del panel) el dashboard
    GET  /salud                             sin clave: {"ok": true}, para revisar que esté vivo
"""
import base64
import hmac
import json
import math
import gzip
import hashlib
import logging
import os
import re
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse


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


AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "nube.json"
__import__("sys").path.insert(0, str(AQUI)) if str(AQUI) not in __import__("sys").path else None
import seguridad_app as SA  # noqa: E402  sesiones con dispositivo, reautenticación, llaves de acceso, actividad
import seguridad_rutas as SR  # noqa: E402  sus rutas (Tus sesiones, «No fui yo», Face ID, Actividad)
try:                    # Actividad y uso › Tu reflejo: las cuentas y sus filtros de privacidad
    import reflejo as RF  # noqa: E402
except ImportError:     # un panel actualizado con un onix-admin de antes (que no copia reflejo.py) arranca igual
    RF = None
import entrega as EN  # noqa: E402  entrar con Google desde la app de pantalla de inicio (PWA)
try:                    # el segundo paso con app autenticadora (tu nube propia abierta a internet)
    import totp as TOTP  # noqa: E402
except ImportError:     # un panel copiado sin totp.py: desde internet no se puede entrar (se dice en la pantalla)
    TOTP = None


def _S():
    return __import__("sys").modules[__name__]


_candado_config = __import__("threading").RLock()


def _guardar_config(d):
    """nube.json trae el token de tu nube: solo lo puede leer el usuario del servidor (600), nunca los demás. Se
    escribe a un archivo aparte (ya con 600) y se cambia de un jalón: antes, dos peticiones a la vez podían leerlo
    a medio escribir (vacío) y tronar."""
    with _candado_config:
        tmp = CONFIG.with_name(CONFIG.name + f".{os.getpid()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(d, indent=2))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, CONFIG)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        try:
            os.chmod(CONFIG, 0o600)
        except OSError:
            pass

DB = Path(os.environ.get("ONIX_DB") or (AQUI / "nube.db"))
PANEL = AQUI / "panel.html"
APP = AQUI / "app.html"
# la página de Grabaciones de Ónix y el puente del Pin y del iPhone (corren en este mismo servidor). Con varios
# clientes en un servidor cada uno trae sus puertos (nube/clientes.py los pone en puertos.env)
BIBLIOTECA = f"http://127.0.0.1:{int(os.environ.get('ONIX_BIBLIOTECA_PUERTO') or 8768)}"
PUENTE = f"http://127.0.0.1:{int(os.environ.get('ONIX_PUENTE_PUERTO') or 8766)}"
LLAVE_BIBLIOTECA = os.environ.get("ONIX_BIBLIOTECA_LLAVE", "")
# el Walkie (notas de voz Pin con Pin): un conmutador para todo el servidor (nube/walkie_hub.py), solo en 127.0.0.1
WALKIE = (os.environ.get("ONIX_WALKIE_HUB") or "http://127.0.0.1:8770").rstrip("/")
_WALKIE_RUTAS_GET = ("amigos", "bandeja", "audio")
_WALKIE_RUTAS_POST = ("perfil", "invitar", "aceptar", "quitar", "mandar", "oido", "borrar")   # con varios clientes: que uno no lea las del otro
# los Grupos del Walkie (docs/GRUPOS.md), también con lista cerrada: /app|api/walkie/grupos/<accion> -> el hub
_WALKIE_GRUPOS_GET = ("lista", "bandeja", "avisos")           # más blob/<id>, que regresa los bytes cifrados
_WALKIE_GRUPOS_API = ("lista", "avisos")      # tu compu y el Pin (con el token) solo saben si hay algo nuevo
_WALKIE_GRUPOS_POST = ("llaves", "crear", "invitar", "unirse", "paquetes", "aprobar", "rechazar", "quitar", "salir",
                       "mandar", "blob", "ttl", "olvidar", "directo")
_WALKIE_GRUPOS_MAX = 2 * 1048576        # JSON: un Commit y 5 Welcome de 64 KB (o 20 KeyPackages) en base64 caben
_WALKIE_GRUPOS_MAX_BLOB = 6 * 1048576   # el blob (una nota de voz cifrada): el mismo tope que el hub
_RE_WALKIE_BLOB = re.compile(r"[A-Za-z0-9_-]{32}")
# lo que la app le pide a la biblioteca de grabaciones (lectura y cambios), tal cual
_BIB_GET = ("lista", "grabacion", "buscar", "audio", "exportar", "plantillas", "foto", "plantilla_foto", "vista_doc")
# «pulir» faltaba: «Pulir otra vez» caía en las rutas de token, salía «Tu sesión se cerró» y la app se recargaba al Inicio
_BIB_POST = ("editar", "hablante", "favorita", "preguntar", "rehacer", "pulir", "celular", "plantilla", "plantilla_ia", "plantilla_foto", "version", "receta", "borrar_audio", "papelera")

# Cuánto cuerpo se le acepta a cada ruta POST de /app y /api, revisado en el Content-Length ANTES de leer nada. Antes
# todas aceptaban 512 MB y el tope de cada una se revisaba ya con el cuerpo en memoria (auditoría de dic 2026). Una
# ruta que no está aquí queda con el tope normal: si una nueva recibe archivos, se apunta aquí con su tamaño.
_MB = 1048576
TOPE_NORMAL = 256 * 1024                 # un JSON de la app o de tu compu (lo más grande: un texto pegado en el chat)
TOPES_DE_CARGA = {
    # la app (sesión): audio, archivos y fotos
    "/app/grabacion": 512 * _MB,         # una clase o nota de voz grabada en el cel
    "/app/archivo": 50 * _MB,            # una foto o un archivo del + del chat (también las fotos de comida)
    "/app/proyectos": 30 * _MB,          # las fotos de referencia de un proyecto
    "/app/proyectos/pedazo": 8 * _MB,    # un pedazo de un video
    "/app/firma": 2 * _MB,               # tu firma dibujada (PNG)
    "/app/orden": _MB,                   # lo que escribes en el chat
    "/api/plantilla_foto": 8 * _MB,      # la foto de tus apuntes para una plantilla
    "/api/plantilla": 2 * _MB,           # una plantilla con sus bloques y su carátula
    "/api/editar": 2 * _MB,              # las notas de una grabación, corregidas
    # tu compu (token)
    "/api/tunel/respuesta": 90 * _MB,    # lo que tu PC le contesta a la app (una captura, un archivo)
    "/api/grabacion": 512 * _MB,         # un audio de tu PC para resumir
    "/api/grabaciones/subir": 512 * _MB,  # una grabación ya procesada (tar.gz)
    "/api/buzon": 64 * _MB,              # algo que Ónix te manda al cel (su propio tope, BUZON_MAX, avisa con su texto)
    "/api/compartido": 5 * _MB,          # lo que comparten tu PC y la nube (Tu vida crece con los meses)
    "/api/eventos": 5 * _MB,             # el registro de lo que pasó, por tandas
    "/api/privado": 5 * _MB,             # el modo privado: la plática, a veces con una captura
    "/api/actividad": _MB, "/api/latido": _MB, "/api/ajustes_pc": _MB, "/api/push": _MB,
}
TOPE_WALKIE = 8 * _MB                    # una nota de voz del Walkie (el reenvío avisa con su texto arriba de 6 MB)


def tope_de(ruta):
    """Los bytes de cuerpo que acepta esa ruta POST (ver TOPES_DE_CARGA). Lo que no se conoce: TOPE_NORMAL."""
    ruta = "/" + str(ruta or "").strip("/")
    if ruta in TOPES_DE_CARGA:
        return TOPES_DE_CARGA[ruta]
    partes = ruta.strip("/").split("/")
    if len(partes) >= 3 and partes[0] in ("app", "api") and partes[1] == "walkie":
        if partes[2] == "grupos":        # los Grupos: un blob cifrado o un JSON con sus paquetes
            return _WALKIE_GRUPOS_MAX_BLOB if partes[3:4] == ["blob"] else _WALKIE_GRUPOS_MAX
        return TOPE_WALKIE if len(partes) == 3 and partes[2] in _WALKIE_RUTAS_POST else TOPE_NORMAL
    return TOPE_NORMAL


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("onix-nube")

COLUMNAS = ("id", "t", "origen", "texto", "via", "modelo", "herramientas", "acciones", "ms_total", "ms_whisper",
            "respuesta", "pin", "pin_seg", "pin_nivel", "pin_rssi", "dispositivo")


def cargar_config():
    cfg = {}
    if CONFIG.exists():
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        try:
            os.chmod(CONFIG, 0o600)               # si quedó legible para todos (644), se cierra al arrancar
        except OSError:
            pass
    cambio = False
    for k in ("token", "clave_panel", "clave_widget", "clave_mcp"):
        if not cfg.get(k):
            cfg[k] = secrets.token_urlsafe(18)
            cambio = True
    cfg.setdefault("puerto", 8780)
    if cambio:
        _guardar_config(cfg)
        log.info("Creé %s con claves nuevas", CONFIG)
    cfg["token"] = os.environ.get("ONIX_TOKEN") or cfg["token"]
    cfg["clave_panel"] = os.environ.get("ONIX_CLAVE_PANEL") or cfg["clave_panel"]
    cfg["puerto"] = int(os.environ.get("ONIX_PUERTO") or cfg["puerto"])
    return cfg


CFG = cargar_config()


# ------------------------------------------------------------------ Ónix como conector de Claude (MCP)

_VERSIONES = {}


def _version_zip(ruta):
    """La VERSION de Ónix que trae el zip de actualización (leída de su app.py), o None. Se recuerda por fecha."""
    import re
    import zipfile
    try:
        marca = ruta.stat().st_mtime
    except OSError:
        return None
    if _VERSIONES.get(ruta) and _VERSIONES[ruta][0] == marca:
        return _VERSIONES[ruta][1]
    v = None
    try:
        with zipfile.ZipFile(ruta) as z:
            nombre = next((n for n in z.namelist() if n.replace("\\", "/").endswith("onix/app.py")), None)
            if nombre:
                m = re.search(r'^VERSION\s*=\s*"([^"]+)"', z.read(nombre).decode("utf-8", "replace"), re.M)
                v = m.group(1) if m else None
    except Exception:
        v = None
    _VERSIONES[ruta] = (marca, v)
    return v


class _BackendMCP:
    """Lo que piden las herramientas del conector, a la Ónix de este servidor (puente) y a sus grabaciones."""
    def _http(self, url, cuerpo=None, extra=None, espera=90):
        import urllib.request
        h = {"Host": "127.0.0.1", **(extra or {})}
        if url.startswith(BIBLIOTECA) and LLAVE_BIBLIOTECA:
            h["X-Onix-Llave"] = LLAVE_BIBLIOTECA
        if cuerpo is not None:
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=None if cuerpo is None else json.dumps(cuerpo).encode(), headers=h)
        with urllib.request.urlopen(req, timeout=espera) as r:
            datos = r.read().decode("utf-8", "replace")
            return json.loads(datos) if "json" in (r.headers.get("Content-Type") or "") else datos

    def orden(self, texto):
        return self._http(PUENTE + "/cel/texto", {"texto": texto, "desde": "app"},
                          {"Authorization": f"Bearer {CFG['token']}"}, espera=170)

    def lista(self, materia=""):
        from urllib.parse import quote
        return (self._http(BIBLIOTECA + "/api/lista?materia=" + quote(materia)) or {}).get("grabaciones") or []

    def buscar(self, q):
        from urllib.parse import quote
        return (self._http(BIBLIOTECA + "/api/buscar?q=" + quote(q)) or {}).get("resultados") or []

    def grabacion(self, gid):
        import urllib.error
        from urllib.parse import quote
        try:
            return self._http(BIBLIOTECA + "/api/grabacion/" + quote(gid, safe=""))
        except urllib.error.HTTPError:
            return None

    def preguntar(self, pregunta):
        return self._http(BIBLIOTECA + "/api/preguntar", {"q": pregunta}, {"X-Onix": "1"}, espera=150)


def _mcp(mensaje):
    import sys
    try:                                           # junto a este archivo (/opt/onix-nube) o en el código de Ónix
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import mcp_onix
    except ImportError:
        if str(AQUI.parent) not in sys.path:
            sys.path.insert(0, str(AQUI.parent))
        from nucleo import mcp_onix
    nombre = "Ónix"
    try:                                           # cómo se llama el asistente de este cliente
        nombre = json.loads((AQUI / "ajustes_cel.json").read_text(encoding="utf-8")).get("asistente") or nombre
    except Exception:
        pass
    return mcp_onix.manejar(mensaje, _BackendMCP(), nombre)


def url_publica(cabeceras=None):
    """La dirección https de esta nube (la de claude.ai y la del cel sin Tailscale), o None si no tiene."""
    u = (CFG.get("url_publica") or "").strip().rstrip("/")
    if u:
        return u
    h = cabeceras or {}
    if h.get("Tailscale-Funnel-Request") or h.get("X-Forwarded-Proto") == "https":
        return "https://" + (h.get("Host") or "").strip()
    return None
_fallos = []          # intentos de contraseña equivocados (para frenar a quien intente adivinarla)
_codigos_pc = {}      # código para conectar una PC -> hasta cuándo sirve (15 min, una sola vez)
_candado_walkie = threading.Lock()


def _accion_grupos(partes, metodo):
    """La acción de /app/walkie/grupos/<accion> o /api/walkie/grupos/<accion> si está en la lista cerrada (en GET
    también «blob/<id>»); si no, "" y la petición no llega al hub. Por /api (el token de tu compu) solo pasan avisos y
    lista: lo demás solo con la sesión de la app (1 dic 2026, del auditor)."""
    if len(partes) < 4 or partes[0] not in ("app", "api") or partes[1:3] != ["walkie", "grupos"]:
        return ""
    if partes[0] == "api":
        return partes[3] if metodo == "GET" and len(partes) == 4 and partes[3] in _WALKIE_GRUPOS_API else ""
    if metodo == "POST":
        return partes[3] if len(partes) == 4 and partes[3] in _WALKIE_GRUPOS_POST else ""
    if len(partes) == 4 and partes[3] in _WALKIE_GRUPOS_GET:
        return partes[3]
    if len(partes) == 5 and partes[3] == "blob" and _RE_WALKIE_BLOB.fullmatch(partes[4]):
        return "blob/" + partes[4]
    return ""


class _Trozos:
    """Lee a lo más «largo» bytes del cuerpo de la petición, en los pedazos que pida quien lo manda: así un blob de los
    grupos pasa al hub sin juntar 6 MB en memoria."""

    def __init__(self, f, largo):
        self.f, self.queda = f, largo

    def read(self, n=-1):
        if self.queda <= 0:
            return b""
        trozo = self.f.read(self.queda if n is None or n < 0 else min(n, self.queda))
        self.queda = self.queda - len(trozo) if trozo else 0
        return trozo


def cuenta_walkie():
    """La cuenta de esta Ónix en el conmutador del Walkie (se crea sola la primera vez y se guarda en nube.json)."""
    import urllib.request
    with _candado_walkie:
        w = CFG.get("walkie") or {}
        if w.get("id") and w.get("llave"):
            return w
        req = urllib.request.Request(WALKIE + "/registrar", data=b'{"nombre": ""}', method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            w = json.loads(r.read())
        CFG["walkie"] = {"id": w["id"], "llave": w["llave"]}
        guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        guardado["walkie"] = CFG["walkie"]
        _guardar_config(guardado)
        log.info("Walkie: esta Ónix ya tiene su cuenta (%s)", w["id"])
        return CFG["walkie"]
def _nombre_del_dueno():
    """Cómo se llama la persona dueña de esta Ónix (Ajustes › Tú): así sale en el Walkie de sus amigos."""
    for ruta in (AQUI / "ajustes_cel.json", AQUI.parent / "config.json"):
        try:
            n = str(json.loads(ruta.read_text(encoding="utf-8")).get("usuario") or "").strip()
            if n:
                return n[:40]
        except Exception:
            pass
    return ""


def _nombre_en_walkie(w):
    """Antes todas las cuentas salían como «Ónix» (el nombre del asistente): ahora con el nombre de la persona."""
    import urllib.request
    nombre = _nombre_del_dueno()
    if not nombre or w.get("nombre_puesto") == nombre:
        return
    try:
        req = urllib.request.Request(WALKIE + "/perfil", data=json.dumps({"nombre": nombre}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-Walkie-Cuenta": w["id"],
                                              "X-Walkie-Llave": w["llave"]})
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read()
        with _candado_walkie:
            CFG["walkie"] = {**(CFG.get("walkie") or {}), "nombre_puesto": nombre}
            guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
            guardado["walkie"] = CFG["walkie"]
            _guardar_config(guardado)
        log.info("Walkie: tus amigos te ven como %s", nombre)
    except Exception as e:
        log.info("Walkie: no pude poner tu nombre (%s)", e.__class__.__name__)


_fallos_codigo = []   # códigos equivocados de todos: si son muchos, se tiran todos los códigos vivos
_altas_pin = []       # (cuándo, quién) de cada POST /pin/alta: 8 por IP cada 10 minutos


def nombre_para_el_pin():
    """El nombre con que un Pin encuentra esta nube desde cualquier Wi-Fi: «alex» si la app se abre en
    https://alex.onixpin.com. Va pegado al código de conectar («alex-123456») y el Pin le toca él solo a
    https://alex.onixpin.com/pin/alta. "" si esta nube no tiene una dirección de onixpin.com."""
    nombre = r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?"
    h = (urlparse((CFG.get("url_publica") or "").strip()).hostname or "").lower()
    m = re.fullmatch(rf"({nombre})\.onixpin\.com", h)       # exacto: un solo nombre antes de onixpin.com
    if m:
        return m.group(1)
    n = str(CFG.get("slug") or "").strip().lower()
    return n if re.fullmatch(nombre, n) and not h.count("onixpin.com") else ""


def galleta_valida():
    """La galleta de ANTES: se derivaba de la contraseña, era la misma para todas las sesiones y no se podía cerrar
    una sola. Solo se acepta unos días para no sacar a nadie de golpe; al usarla se cambia por una sesión nueva."""
    return hmac.new(CFG["clave_panel"].encode(), b"onix-panel-v1", "sha256").hexdigest()


SESION_DIAS = SA.DIAS_GALLETA      # antes 180: ahora 30 días, 14 sin usarla y cambia sola cada 12 h


def _h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def enviar_codigo(codigo):
    """El código del segundo paso web va SOLO a tu correo: esta Ónix no tiene las llaves del correo (son del portal),
    así que le pide al portal, firmado con su secreto, que lo mande al correo de la cuenta de esta Ónix (el portal
    nunca acepta otro destinatario). Regresa {"ok", "correo" (enmascarado), "error"}."""
    cod, j = SA.al_portal(CFG, "/api/correo/codigo", {"codigo": codigo, "motivo": "entrada"}, firmado=True, espera=20)
    if cod == 200 and j.get("ok"):
        return {"ok": True, "correo": str(j.get("correo") or "")}
    return {"ok": False, "error": j.get("error") or "No se pudo mandar el código por correo. Inténtalo en un momento."}


def verificar_dispositivos():
    """¿Esta Ónix pide el código del correo para cada dispositivo nuevo? Las de los clientes (con portal y sin ser la
    del dueño, que ya entra con su segundo paso). ONIX_VERIFICAR_DISPOSITIVOS=1 lo prende para las pruebas."""
    if os.environ.get("ONIX_VERIFICAR_DISPOSITIVOS") == "1":
        return True
    return bool(CFG.get("portal_url")) and not EN.es_dueno(CFG)


def limite_dispositivos():
    """(en cuántos dispositivos deja tu plan tener la app abierta, nombre del plan) o (None, "") sin tope."""
    v = _plan_para_compus() or {}
    try:
        n = int(v.get("dispositivos"))
    except (TypeError, ValueError):
        n = int(os.environ.get("ONIX_TOPE_DISPOSITIVOS") or 0) if os.environ.get("ONIX_VERIFICAR_DISPOSITIVOS") == "1" else 0
    return (n if n > 0 else None), str(v.get("nombre") or "")


def enviar_codigo_dispositivo(codigo, nombre):
    """El código para confirmar un dispositivo nuevo, al correo de la cuenta (lo manda el portal, como el de entrar)."""
    cod, j = SA.al_portal(CFG, "/api/correo/codigo", {"codigo": codigo, "motivo": "dispositivo", "dispositivo": nombre},
                          firmado=True, espera=20)
    if cod == 200 and j.get("ok"):
        return {"ok": True, "correo": str(j.get("correo") or "")}
    return {"ok": False, "error": j.get("error") or "No se pudo mandar el código por correo. Inténtalo en un momento."}


def nueva_sesion(disp="", ua="", ip="", verificado=False):
    """Una sesión de la app: 256 bits al azar en la galleta; en la base solo su huella (si alguien copia nube.db, no
    le sirve para entrar). Cada una se puede cerrar sola o todas juntas (Ajustes › Tus sesiones). Si es un
    dispositivo que nunca había entrado, a tus otros teléfonos les llega un aviso con «No fui yo».

    En la Ónix de un cliente, ese dispositivo nuevo además queda pendiente hasta poner el código que llega a su
    correo (verificado: ya lo puso al entrar), y si su plan ya tiene la app abierta en todos los dispositivos que
    incluye, tiene que cerrar uno."""
    tope, _ = limite_dispositivos()
    t, sid, nuevo = SA.nueva(con, _candado, disp, ua, ip, verificar=verificar_dispositivos() and not verificado, tope=tope)
    nombre = SA.nombre_dispositivo(ua)
    fila = SA.por_sid(con, sid) or {}
    espera_codigo = bool(fila.get("pendiente")) and not fila.get("cod_ok")
    try:
        SA.anotar(con, _candado, "entrada", f"Entró desde {nombre}" + (" (dispositivo nuevo)" if nuevo else "")
                  + (", falta su código" if espera_codigo else ""))
    except Exception:
        pass
    if nuevo:
        p = _push()
        if p:
            texto = (f"Alguien está entrando a tu Ónix desde {nombre}. Para entrar necesita el código que te llegó al correo: si no "
                     "fuiste tú, no se lo des." if espera_codigo else f"Alguien entró a tu Ónix desde {nombre}. ¿Fuiste tú?")
            p.mandar_fondo({"titulo": "Nuevo inicio de sesión", "texto": texto,
                            "id": "sesion-" + sid, "tema": "onix-sesion-" + sid, "sesion": sid,
                            "abrir": f"/?sesiones=1&nofui={sid}"})
    return t


def sesion_viva(t):
    return SA.buscar(con, t) is not None


def cerrar_sesion(t):
    with _candado, con() as c:
        c.execute("DELETE FROM sesiones_app WHERE h = ?", (_h(t or ""),))


def cerrar_todas_las_sesiones():
    with _candado, con() as c:
        n = c.execute("DELETE FROM sesiones_app").rowcount
    CFG["galleta_vieja_hasta"] = 0                 # y la galleta de antes ya no entra
    try:
        guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
        guardado["galleta_vieja_hasta"] = 0
        _guardar_config(guardado)
    except Exception:
        pass
    log.info("Se cerraron todas las sesiones de la app (%s)", n)
    return n


def _galleta_vieja_vale():
    """La galleta de antes vale 7 días desde que corre esta versión (para cambiarla sin sacar a nadie)."""
    hasta = CFG.get("galleta_vieja_hasta")
    if hasta is None:
        hasta = time.time() + 7 * 86400
        CFG["galleta_vieja_hasta"] = hasta
        try:
            guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
            guardado["galleta_vieja_hasta"] = hasta
            _guardar_config(guardado)
        except Exception:
            pass
    return time.time() < float(hasta or 0)


ENTRAR = """<!doctype html><html lang="es-MX"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="theme-color" content="#FFFFFF" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-status-bar-style" content="default"><meta name="apple-mobile-web-app-title" content="Ónix">
<link rel="manifest" href="/manifest.webmanifest?v=10"><link rel="apple-touch-icon" href="/apple-touch-icon.png?v=10">
<title>Ónix</title>
<style>
:root { --f: #FFFFFF; --t: #0B0B0D; --t2: #6E6E73; --campo: #F2F2F4; --l: rgba(0,0,0,.12); --mal: #C4321C; color-scheme: light; }
@media (prefers-color-scheme: dark) { :root { --f: #000000; --t: #F4F4F6; --t2: #8E8E93; --campo: #141416; --l: rgba(255,255,255,.14); --mal: #FF6B57; color-scheme: dark; } }
* { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
html { touch-action: manipulation; -webkit-text-size-adjust: 100%; }
body { -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }
input { -webkit-user-select: text; user-select: text; -webkit-touch-callout: default; }
a, svg, .ojos { -webkit-user-drag: none; user-drag: none; }
html, body { margin: 0; background: var(--f); color: var(--t); font: 17px/1.45 -apple-system, "SF Pro Text", system-ui, sans-serif; }
main { position: relative; min-height: 100vh; min-height: 100dvh; display: flex; flex-direction: column;
       padding: calc(env(safe-area-inset-top) + 15vh) 28px calc(env(safe-area-inset-bottom) + 32px); }
form { width: 100%; max-width: 360px; margin: 0 auto; }
.ojos { display: flex; gap: 16px; margin: 0 0 32px; }
.ojos i { width: 18px; height: 18px; border-radius: 50%; background: var(--t); transform-origin: center;
          animation: parpadeo 4.2s cubic-bezier(.2,0,0,1) 1.1s 1 both; }
@keyframes parpadeo { 0%, 92%, 100% { transform: scaleY(1); } 95% { transform: scaleY(.1); } }
@media (prefers-reduced-motion: reduce) { .ojos i { animation: none; } }
.campo { display: block; width: 100%; height: 54px; padding: 0 16px; margin: 0 0 10px; border: 1px solid transparent;
         background: var(--campo); color: var(--t); font: inherit; border-radius: 14px; outline: none; -webkit-appearance: none; }
.campo::placeholder { color: var(--t2); }
.campo:focus { border-color: var(--l); }
.btn { display: flex; align-items: center; justify-content: center; gap: 10px; width: 100%; height: 54px; border-radius: 14px;
       font: 600 17px/1 -apple-system, "SF Pro Text", system-ui, sans-serif; text-decoration: none; cursor: pointer; border: 0; }
.btn:active { opacity: .7; }
.entrar { margin-top: 6px; background: var(--t); color: var(--f); }
.otra { background: transparent; color: var(--t); border: 1px solid var(--l); margin-top: 10px; }
.o { display: flex; align-items: center; gap: 14px; color: var(--t2); font-size: 13px; margin: 24px 0 14px; }
.o::before, .o::after { content: ""; flex: 1; border-top: 1px solid var(--l); }
.mal { color: var(--mal); font-size: 14px; margin: 12px 2px 0; }
.mal:empty { display: none; }
.pie { display: flex; justify-content: center; gap: 22px; font-size: 15px; margin: 24px 0 0; }
.pie a { color: var(--t); text-decoration: none; font-weight: 500; }
/* los mismos detalles que los botones de la app: se hunden tantito al tocarlos, vibran suave y no se repiten */
.btn { transition: transform .12s cubic-bezier(.2,.8,.2,1), background-color .12s, opacity .15s; }
.btn:active { opacity: 1; transform: scale(.97); }
.btn[disabled] { opacity: .45; }
.campo { transition: border-color .15s cubic-bezier(.2,0,0,1), background-color .15s; }
.pie a, .atras { transition: opacity .12s; }
.pie a:active, .atras:active { opacity: .45; }
main > form { animation: entra .32s cubic-bezier(.2,0,0,1) both; }
@keyframes entra { from { opacity: 0; transform: translateY(6px); } }
.mal:not(:empty) { animation: entra .2s cubic-bezier(.2,0,0,1) both; }
@media (prefers-reduced-motion: reduce) { .btn:active { transform: none; } main > form, .mal:not(:empty) { animation: none; } }
</style></head><body><main><form method="post" action="/entrar" autocomplete="on">
<div class="ojos" aria-hidden="true"><i></i><i></i></div>
__CAMPOS__
<button class="btn entrar" type="submit">Entrar</button>
<p class="mal" role="alert">__ERROR__</p>
__REDES__
__PIE__
</form></main>
<script>
// en la app de iPhone Google no deja entrar desde adentro: se abre en Safari y regresa a la app con la entrada firmada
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
      if (u.protocol === "onix:" && a.protocol === "https:" && a.hostname === location.hostname) {
        var v = ""; try { v = localStorage.getItem("onix_pkce") || ""; localStorage.removeItem("onix_pkce"); } catch (x) {}
        a.searchParams.set("v", v);
        if (P.Browser) P.Browser.close().catch(function () {});
        location.replace(a.href);
      }
    } catch (e) {}
  });
})();
</script>__ENTREGA__</body></html>"""
CAMPOS_CLAVE = """<input class="campo" id="c" name="clave" type="password" autocomplete="current-password" placeholder="Contraseña" aria-label="Contraseña" required>"""
CAMPO_CODIGO = """<input class="campo" id="k" name="codigo" type="text" inputmode="numeric" pattern="[0-9 ]*" maxlength="7" autocomplete="one-time-code" placeholder="Código de tu app autenticadora" aria-label="Código de tu app autenticadora">"""
CAMPOS_CUENTA = """<input class="campo" id="e" name="correo" type="email" autocomplete="email" placeholder="Correo" aria-label="Correo" required>
<input class="campo" id="c" name="clave" type="password" autocomplete="current-password" placeholder="Contraseña" aria-label="Contraseña" required>"""
G_ICONO = ('<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 13 4 4 13 4 24s9 20 20 20 20-9 20-20c0-1.3-.1-2.4-.4-3.5z"/>'
           '<path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/>'
           '<path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/>'
           '<path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C36.9 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>')
A_ICONO = ('<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M16.4 12.7c0-2.5 2-3.7 2.1-3.8-1.2-1.7-3-1.9-3.6-2-1.5-.2-3 .9-3.8.9-.8 0-2-.9-3.3-.9-1.7 0-3.2 1-4.1 2.5-1.8 3.1-.5 7.6 1.3 10.1.9 1.2 1.9 2.6 3.2 2.5 1.3 0 1.8-.8 3.3-.8 1.6 0 2 .8 3.3.8 1.4 0 2.3-1.2 3.1-2.5 1-1.4 1.4-2.8 1.4-2.9-.1 0-2.9-1.1-2.9-4.9zM13.9 5.2c.7-.8 1.2-2 1-3.2-1 0-2.2.7-2.9 1.5-.6.7-1.2 1.9-1.1 3.1 1.1.1 2.3-.6 3-1.4z"/></svg>')
PIE_CUENTA = """<p class="pie"><a href="__PORTAL__/olvide">Olvidé mi contraseña</a><a href="__PORTAL__/registro">Crear cuenta</a></p>"""
_redes_cache = {"t": 0, "v": {}}


def _redes_del_portal(portal):
    """Qué botones hay (Google, Apple): lo dice el portal; se guarda 10 min para no preguntarle cada vez."""
    import urllib.request
    if time.time() - _redes_cache["t"] < 600:
        return _redes_cache["v"]
    try:
        req = urllib.request.Request(portal + "/api/redes", headers={"User-Agent": SA._UA})
        with urllib.request.urlopen(req, timeout=4) as r:
            v = json.loads(r.read() or b"{}")
    except Exception:
        v = _redes_cache["v"] or {"google": True}
    _redes_cache.update(t=time.time(), v=v)
    return v


def pagina_entrar(error="", paso=None):
    """La pantalla de entrada. Con portal: los botones de Google/Apple (y correo y contraseña de su cuenta si es
    cliente). La tuya (dueño, "entrar_con_clave"): tu contraseña de siempre más Google."""
    import html as H
    portal = (CFG.get("portal_url") or "").rstrip("/")
    slug = CFG.get("slug") or ""
    redes, pie = "", ""
    if portal:
        r = _redes_del_portal(portal)
        botones = ""
        if r.get("google"):
            botones += f'<a class="btn otra" draggable="false" data-red="google" href="{portal}/google?para={slug}">{G_ICONO}Continuar con Google</a>'
        if r.get("apple"):
            botones += f'<a class="btn otra" draggable="false" data-red="apple" href="{portal}/apple?para={slug}">{A_ICONO}Continuar con Apple</a>'
        if botones:
            redes = '<div class="o">o</div>' + botones
    con_cuenta = bool(portal) and not CFG.get("entrar_con_clave")
    if portal:                                      # Face ID primero: la llave de acceso (passkey) de tu cuenta
        redes = '<div class="con-llave">' + SA.BOTON_ENTRAR + '</div>' + redes
    if con_cuenta:
        pie = PIE_CUENTA.replace("__PORTAL__", portal)
    elif portal:                                    # el dueño (por Tailscale): también puede recuperar su cuenta
        pie = f'<p class="pie"><a href="{portal}/olvide">Olvidé mi contraseña</a></p>'

    campos = CAMPOS_CUENTA if con_cuenta else CAMPOS_CLAVE
    if not portal and CFG.get("totp_secreto"):      # tu nube propia: desde internet también va el código de tu app
        campos += "\n" + CAMPO_CODIGO
    return (ENTRAR.replace("__CAMPOS__", campos)
            .replace("__REDES__", redes).replace("__PIE__", pie).replace("__ERROR__", H.escape(error))
            .replace("__ENTREGA__", ((f"<script>window.__onixPaso={json.dumps(paso)};</script>" if paso else "")
                                     # el dueño vuelve a empezar en el portal si su segundo paso se vence
                                     + (f"<script>window.__onixInicio={json.dumps(portal + '/entrar')};</script>"
                                        if EN.es_dueno(CFG) else "")
                                     + f"<script>window.__onixPortal={json.dumps(portal)};</script>"
                                     + EN.PAGINA_JS) if portal else ""))


_sesiones_usadas = {}   # la entrada firmada por el portal sirve una vez: (firma -> cuándo vence)


_pasos_usados = {}


def paso_del_portal(pase):
    """El pase del portal para el dueño (ya puso su contraseña o entró con Google/Apple allá): (correo, via) si lo firmó
    el portal para ESTA Ónix, no ha vencido, no se ha usado y es de tus correos; si no, None. Solo abre el segundo
    paso (el código a tu correo): no es una sesión."""
    secreto = CFG.get("portal_secreto") or ""
    if not secreto or not pase:
        return None
    try:
        crudo = base64.urlsafe_b64decode(pase + "=" * (-len(pase) % 4)).decode()
        correo, via, vence, azar, firma = crudo.rsplit("|", 4)
    except Exception:
        return None
    datos = f"{correo}|{via}|{vence}|{azar}"
    if not _igual(hmac.new((secreto + "|paso").encode(), datos.encode(), "sha256").hexdigest(), firma):
        return None
    ahora = time.time()
    try:
        if ahora > float(vence):
            return None
    except ValueError:
        return None
    for k in [k for k, v in _pasos_usados.items() if v < ahora]:
        _pasos_usados.pop(k, None)
    duenos = [c.lower() for c in (CFG.get("dueno_correos") or [])]
    if firma in _pasos_usados or not duenos or correo.lower() not in duenos:
        return None
    _pasos_usados[firma] = float(vence)
    return correo.lower(), ("google" if via == "google" else "clave")


def sesion_del_portal_ok(sesion):
    """¿La firmó el portal para ESTA Ónix y todavía sirve? (correo|vence|azar|firma, en base64)"""
    secreto = CFG.get("portal_secreto") or ""
    if not secreto or not sesion:
        return False
    try:
        crudo = base64.urlsafe_b64decode(sesion + "=" * (-len(sesion) % 4)).decode()
        correo, vence, azar, firma = crudo.rsplit("|", 3)
    except Exception:
        return False
    datos = f"{correo}|{vence}|{azar}"
    if not _igual(hmac.new(secreto.encode(), datos.encode(), "sha256").hexdigest(), firma):
        return False
    ahora = time.time()
    if ahora > float(vence):
        return False
    for k in [k for k, v in _sesiones_usadas.items() if v < ahora]:
        _sesiones_usadas.pop(k, None)
    if firma in _sesiones_usadas:
        return False
    duenos = [c.lower() for c in (CFG.get("dueno_correos") or [])]
    if duenos and correo.lower() not in duenos:      # tu Ónix: solo tus cuentas, aunque el portal la firme
        log.warning("Entrada del portal con un correo que no es tuyo (%s)", correo)
        return False
    _sesiones_usadas[firma] = float(vence)
    log.info("Entró con su cuenta del portal (%s)", correo)
    return True

# para instalar el dashboard como app en el cel (Agregar a pantalla de inicio): ícono y manifiesto
ICONOS = {180: base64.b64decode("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"), 512: base64.b64decode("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")}
# Android (Chrome) pide 192 y 512 para dejar «Instalar app»; el de 512 también como maskable: los ojos van al centro
ICONOS[192] = base64.b64decode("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")
MANIFIESTO = json.dumps({
    "name": "Ónix", "short_name": "Ónix", "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#000000", "theme_color": "#000000", "lang": "es-MX",
    "icons": [{"src": f"/icono-{n}.png?v=10", "sizes": f"{n}x{n}", "type": "image/png"} for n in (180, 192, 512)]
             + [{"src": "/icono-512.png?v=10", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
}, ensure_ascii=False).encode()
_candado = threading.Lock()


_wal = [False]


def con():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    if not _wal[0]:                                 # lectores y escritores a la vez sin «database is locked»
        try:
            c.execute("PRAGMA journal_mode=WAL")
            _wal[0] = True
        except sqlite3.DatabaseError:
            pass
    c.execute(f"CREATE TABLE IF NOT EXISTS eventos ({', '.join(col + (' TEXT PRIMARY KEY' if col == 'id' else '') for col in COLUMNAS)})")   # sql-seguro: COLUMNAS es una tupla fija
    c.execute("CREATE INDEX IF NOT EXISTS eventos_t ON eventos(t)")
    c.execute("CREATE TABLE IF NOT EXISTS latidos (dispositivo TEXT PRIMARY KEY, t REAL, datos TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS compartido (clave TEXT PRIMARY KEY, t REAL, valor TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS compus (id TEXT PRIMARY KEY, t REAL, datos TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS compu_tokens (h TEXT PRIMARY KEY, compu TEXT, creado REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS atajo_tokens (h TEXT PRIMARY KEY, creado REAL, usado REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS sesiones_app (h TEXT PRIMARY KEY, creada REAL, vence REAL)")
    SA.preparar(c)
    return c


def _push():
    """Los avisos del teléfono (Web Push). Se arma la primera vez que hace falta; None si falta `cryptography`."""
    global _PUSH
    if _PUSH is None:
        try:
            import sys
            if str(AQUI) not in sys.path:
                sys.path.insert(0, str(AQUI))
            try:
                import push_nube
            except ImportError:
                from nube import push_nube

            def guardar_llaves(priv, pub):
                with _candado:
                    guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
                    guardado["vapid_priv"], guardado["vapid_pub"] = priv, pub
                    _guardar_config(guardado)
            _PUSH = push_nube.Push(CFG, guardar_llaves, con, threading.Lock())
        except Exception as e:
            log.warning("Avisos del teléfono apagados: %s", e)
            _PUSH = False
    return _PUSH or None
_PUSH = None


def guardar_eventos(lista):
    filas = []
    for e in lista[:1000]:
        if not isinstance(e, dict) or not e.get("id"):
            continue
        filas.append([e.get(k) for k in COLUMNAS])
    with _candado, con() as c:
        c.executemany(f"INSERT OR IGNORE INTO eventos ({','.join(COLUMNAS)}) VALUES ({','.join('?' * len(COLUMNAS))})",   # sql-seguro: COLUMNAS fija
                      filas)
    return len(filas)


# ------------------------------------------------------------------ grabaciones que subes desde la app
# El audio se guarda aquí 2 días (para poder reintentar si algo falla) y su avance vive en la tabla compartido
# (clave trabajo:<id>), que es donde tu PC o la Ónix de la nube van escribiendo en qué etapa va.
SUBIDAS = DB.parent / "subidas"


# ------------------------------------------------------------------ buzón «Te mandé» de la app
# Lo que Ónix te manda al cel (un PDF, una captura, el Word de una clase): tu PC (o esta nube) lo sube aquí con su
# token y la app lo enseña en Inicio para abrirlo o compartirlo. Se borra solo a los 7 días.
BUZON = DB.parent / "buzon"
BUZON_DIAS = 7
BUZON_MAX = 50 * 1048576


def _buzon_limpiar():
    import shutil
    limite = time.time() - BUZON_DIAS * 86400
    for d in (BUZON.iterdir() if BUZON.exists() else []):
        try:
            if d.is_dir() and d.stat().st_mtime < limite:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def buzon_guardar(nombre, nota, datos):
    import re
    _buzon_limpiar()
    nombre = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(nombre or "archivo")).strip(". ")[:120] or "archivo"
    bid = secrets.token_hex(8)
    d = BUZON / bid
    d.mkdir(parents=True, exist_ok=True)
    (d / "archivo").write_bytes(datos)
    (d / "meta.json").write_text(json.dumps({"id": bid, "nombre": nombre, "nota": str(nota or "")[:500],
                                             "t": time.time(), "bytes": len(datos)}, ensure_ascii=False),
                                 encoding="utf-8")
    log.info("Buzón: llegó %s (%.1f MB)", nombre, len(datos) / 1048576)
    return bid


def buzon_lista():
    _buzon_limpiar()
    salida = []
    for d in (BUZON.iterdir() if BUZON.exists() else []):
        try:
            salida.append(json.loads((d / "meta.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return sorted(salida, key=lambda x: -x.get("t", 0))[:60]


def buzon_ruta(bid):
    import re
    if not re.fullmatch(r"[a-f0-9]{16}", bid or ""):
        return None, None
    d = BUZON / bid
    try:
        return d / "archivo", json.loads((d / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None


def re_trabajo(tid):
    import re
    return bool(re.fullmatch(r"[a-f0-9]{12}", tid or ""))


def poner_trabajo(tid, **cambios):
    with _candado, con() as c:
        r = c.execute("SELECT valor FROM compartido WHERE clave = ?", ("trabajo:" + tid,)).fetchone()
        v = json.loads(r["valor"]) if r else {"id": tid}
        v.update({k: x for k, x in cambios.items()})
        v["t"] = time.time()
        c.execute("INSERT OR REPLACE INTO compartido VALUES (?, ?, ?)", ("trabajo:" + tid, time.time(), json.dumps(v)[:20000]))
    return v


def de_la_biblioteca(ruta, espera=120):
    """Le pide algo a la biblioteca de grabaciones de este servidor. Regresa (bytes, tipo)."""
    import urllib.request
    h = {"Host": "127.0.0.1"}
    if LLAVE_BIBLIOTECA:
        h["X-Onix-Llave"] = LLAVE_BIBLIOTECA
    with urllib.request.urlopen(urllib.request.Request(BIBLIOTECA + ruta, headers=h), timeout=espera) as r:
        return r.read(), r.headers.get("Content-Type") or ""


def volver_a_transcribir(gid):
    """«Volver a transcribir»: el audio guardado de una grabación entra otra vez a la fila, como si lo acabaras de
    subir, y lo hace tu compu (o la nube). Conserva su fecha, su nombre y su plantilla; cuando la nueva queda lista,
    la anterior se va a la papelera (ver reemplazar_si_toca). Regresa el trabajo, o lanza RuntimeError con el porqué."""
    if not re.fullmatch(r"[a-f0-9]{6,16}", gid or ""):
        raise RuntimeError("Esa grabación no aparece")
    for v in trabajos_recientes():
        if v.get("reemplaza") == gid and v.get("etapa") not in ("listo", "error"):
            return v                                    # ya va: no la mandes dos veces
    try:
        d = json.loads(de_la_biblioteca("/api/grabacion/" + gid, 30)[0] or b"null")
    except Exception:
        d = None
    if not d:
        raise RuntimeError("Esa grabación no aparece")
    try:
        audio, tipo = de_la_biblioteca("/api/audio/" + gid, 300)
    except Exception:
        audio, tipo = b"", ""
    if len(audio) < 20000:
        raise RuntimeError("Esa grabación ya no tiene su audio, no hay de dónde transcribirla")
    datos = d.get("datos") or {}
    # el título que ya tiene, no «como se grabó» (que casi siempre es «Grabación» a secas): si las notas nuevas no
    # salen, la nueva se queda al menos con su nombre
    nombre = (d.get("titulo") or datos.get("titulo") or datos.get("grabada_como") or "Grabación")[:80]
    tid = nuevo_trabajo(nombre, audio, tipo or "audio/mp4", reemplaza=gid, otra_vez=True,
                        inicio_original=d.get("inicio") or datos.get("inicio") or 0,
                        plantilla_original=datos.get("plantilla") or "", origen_original=datos.get("origen") or "")
    threading.Thread(target=mandar_a_procesar, args=(tid,), daemon=True).start()
    return poner_trabajo(tid)


def reemplazar_si_toca(v):
    """Un trabajo de «Volver a transcribir» que ya quedó listo: la grabación anterior se va a la papelera (de ahí se
    puede regresar). Solo una vez, y nunca si la nueva cayó en la misma carpeta que la anterior."""
    if not isinstance(v, dict) or v.get("etapa") != "listo" or not v.get("reemplaza") or v.get("reemplazada"):
        return False
    vieja = str(v["reemplaza"])
    if not v.get("gid") or v.get("gid") == vieja or not re.fullmatch(r"[a-f0-9]{6,16}", vieja):
        return False
    if v.get("sin_notas"):                          # la nueva salió sin notas: la anterior vale más, se queda
        log.info("Volver a transcribir: la nueva salió sin notas, la anterior (%s) se queda", vieja)
        return False
    try:
        _BackendMCP()._http(BIBLIOTECA + "/api/papelera", {"id": vieja}, extra={"X-Onix": "1"}, espera=60)
    except Exception as e:
        log.warning("Volver a transcribir: no pude mandar la anterior a la papelera: %s", e)
        return False
    if re_trabajo(str(v.get("id") or "")):
        poner_trabajo(v["id"], reemplazada=True)
    log.info("Volver a transcribir: la anterior (%s) se fue a la papelera", vieja)
    return True


def nuevo_trabajo(nombre, audio, tipo, **extra):
    tid = secrets.token_hex(6)
    SUBIDAS.mkdir(parents=True, exist_ok=True)
    (SUBIDAS / tid).write_bytes(audio)
    (SUBIDAS / (tid + ".json")).write_text(json.dumps({"nombre": nombre, "tipo": tipo}), encoding="utf-8")
    for viejo in SUBIDAS.iterdir():                   # lo de hace más de 2 días se borra
        try:
            if time.time() - viejo.stat().st_mtime > 2 * 86400:
                viejo.unlink()
        except OSError:
            pass
    poner_trabajo(tid, nombre=nombre, etapa="recibido", pct=30, creado=time.time(), mb=round(len(audio) / 1048576, 1),
                  **extra)
    return tid


TOMAS = DB.parent / "tomas"                      # partes de una grabación que se cortó (varias tomas) mientras llegan


def _tipo_ext(tipo):
    t = (tipo or "").lower()
    for clave, ext in (("aac", ".aac"), ("mpeg", ".mp3"), ("mp3", ".mp3"), ("wav", ".wav"), ("ogg", ".ogg"),
                       ("opus", ".opus"), ("flac", ".flac"), ("webm", ".webm"), ("amr", ".amr"), ("caf", ".caf"),
                       ("quicktime", ".mov"), ("video/mp4", ".mp4")):
        if clave in t:
            return ext
    return ".m4a"


def guardar_toma(grupo, parte, de, nombre, audio, tipo):
    """Guarda una toma. Cuando ya llegaron todas, crea el trabajo (etapa «juntando») y las junta en otro hilo.
    Regresa el id del trabajo al llegar la última, o None si faltan."""
    carpeta = TOMAS / grupo
    carpeta.mkdir(parents=True, exist_ok=True)
    for viejo in TOMAS.iterdir():                      # tomas olvidadas de hace más de un día
        try:
            if viejo.is_dir() and time.time() - viejo.stat().st_mtime > 86400:
                for x in viejo.iterdir():
                    x.unlink()
                viejo.rmdir()
        except OSError:
            pass
    (carpeta / f"{parte:02d}{_tipo_ext(tipo)}").write_bytes(audio)
    (carpeta / "meta.json").write_text(json.dumps({"nombre": nombre, "de": de}), encoding="utf-8")
    hay = sorted(x for x in carpeta.iterdir() if x.name[:2].isdigit())
    if len(hay) < de:
        return None
    tid = secrets.token_hex(6)
    SUBIDAS.mkdir(parents=True, exist_ok=True)
    poner_trabajo(tid, nombre=nombre, etapa="juntando", pct=20, creado=time.time(),
                  mb=round(sum(x.stat().st_size for x in hay) / 1048576, 1))
    threading.Thread(target=_juntar_y_procesar, args=(tid, carpeta, hay, nombre), daemon=True).start()
    return tid


def _juntar_y_procesar(tid, carpeta, partes, nombre):
    """Une las tomas en un solo audio (en orden) y lo manda a procesar como una sola grabación."""
    import shutil
    import subprocess
    salida = carpeta / "junto.m4a"
    tipo = "audio/mp4"
    try:
        if shutil.which("ffmpeg"):
            args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y"]
            for x in partes:
                args += ["-i", str(x)]
            filtro = "".join(f"[{i}:a:0]" for i in range(len(partes))) + f"concat=n={len(partes)}:v=0:a=1[a]"
            args += ["-filter_complex", filtro, "-map", "[a]", "-ac", "1", "-ar", "16000", "-c:a", "aac", "-b:a", "64k",
                     str(salida)]
            r = subprocess.run(args, capture_output=True, timeout=1800)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode(errors="ignore")[-200:] or "ffmpeg falló")
            audio = salida.read_bytes()
        elif all(x.suffix in (".aac", ".mp3") for x in partes) and len({x.suffix for x in partes}) == 1:
            audio = b"".join(x.read_bytes() for x in partes)   # AAC (ADTS) y MP3 se pueden pegar tal cual
            tipo = "audio/aac" if partes[0].suffix == ".aac" else "audio/mpeg"
        else:
            raise RuntimeError("falta ffmpeg en el servidor para juntar estos formatos")
        (SUBIDAS / tid).write_bytes(audio)
        (SUBIDAS / (tid + ".json")).write_text(json.dumps({"nombre": nombre, "tipo": tipo}), encoding="utf-8")
        poner_trabajo(tid, etapa="recibido", pct=30, mb=round(len(audio) / 1048576, 1))
        log.info("Tomas: junté %d en %s (%.1f MB)", len(partes), tid, len(audio) / 1048576)
    except Exception as e:
        log.warning("Tomas: no pude juntarlas: %s", e)
        poner_trabajo(tid, etapa="error", pct=0, error="No se pudieron juntar las tomas. Súbelas otra vez.", reintentar=False)
        return
    finally:
        for x in list(carpeta.iterdir()):
            try:
                x.unlink()
            except OSError:
                pass
        try:
            carpeta.rmdir()
        except OSError:
            pass
    mandar_a_procesar(tid)


def mandar_a_procesar(tid):
    """Le pasa el audio al puente (que se lo da a tu PC si está prendida). Regresa {"texto"} o marca el error."""
    import urllib.error
    import urllib.parse
    import urllib.request
    try:
        meta = json.loads((SUBIDAS / (tid + ".json")).read_text(encoding="utf-8"))
        audio = (SUBIDAS / tid).read_bytes()
    except (OSError, ValueError):
        poner_trabajo(tid, etapa="error", pct=0, error="Ese audio ya no está. Súbelo otra vez.", reintentar=False)
        return {"texto": "Ese audio ya no está."}
    url = (PUENTE + "/cel/grabacion?nombre=" + urllib.parse.quote(meta.get("nombre") or "") + "&trabajo=" + tid)
    req = urllib.request.Request(url, data=audio, method="POST", headers={
        "Authorization": f"Bearer {CFG['token']}", "Content-Type": meta.get("tipo") or "audio/mp4"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            texto = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "ignore")[:300]
        poner_trabajo(tid, etapa="error", pct=0, error="Ónix no la aceptó: " + texto)
        return {"texto": texto}
    except Exception as e:
        poner_trabajo(tid, etapa="error", pct=0, error=f"Ónix no contestó ({e.__class__.__name__}). ¿Está prendido?")
        return {"texto": "Ónix no contestó"}
    return {"texto": texto}


def trabajos_recientes():
    with _candado, con() as c:
        filas = c.execute("SELECT valor FROM compartido WHERE clave LIKE 'trabajo:%' AND t > ?",
                          (time.time() - 12 * 3600,)).fetchall()
    out = []
    for f in filas:
        try:
            v = json.loads(f["valor"])
        except ValueError:
            continue
        # si nadie reporta nada en 20 min y no terminó, algo se atoró (casi siempre: la compu que la procesaba se
        # reinició o se apagó a la mitad). La primera vez se vuelve a mandar sola; si se atora otra vez, error con
        # su botón de Reintentar
        if v.get("etapa") not in ("listo", "error", "juntando") and time.time() - float(v.get("t") or 0) > 20 * 60:
            if not v.get("auto_reintento") and (SUBIDAS / v.get("id", "")).exists():
                v = poner_trabajo(v["id"], etapa="recibido", pct=30, error=None, auto_reintento=True)
                threading.Thread(target=mandar_a_procesar, args=(v["id"],), daemon=True).start()
            else:
                v = poner_trabajo(v["id"], etapa="error", pct=0, error="Se atoró y no terminó. Reinténtalo.")
        v["se_puede_reintentar"] = v.get("etapa") == "error" and v.get("reintentar", True) is not False \
            and (SUBIDAS / v.get("id", "")).exists()
        out.append(v)
    return sorted(out, key=lambda v: v.get("creado") or 0, reverse=True)


def _json_o_vacio(texto):
    """El latido guardado; si quedó mal (antes se cortaba a 2000 letras), vacío en vez de tumbar todo."""
    try:
        d = json.loads(texto or "{}")
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def _sin_nan(x):
    """Lo mismo pero con los NaN e infinitos como null (JSON de verdad: el navegador no acepta NaN)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _sin_nan(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_sin_nan(v) for v in x]
    return x


# ---------------------------------------------------------------- modo privado (Venice)
# La PC en modo privado o sin filtros manda aquí lo que le preguntas y la nube le habla a Venice con la llave de GAMZ
# (ONIX_VENICE_LLAVE en secretos.env de cada cliente, o venice.key junto a este archivo en la nube de Alex). La llave
# nunca sale del servidor. De lo que llega y de lo que contesta Venice no se guarda ni se anota nada: el log solo dice
# el modo, el código y cuánto tardó.
VENICE_URL = "https://api.venice.ai/api/v1/chat/completions"
VENICE_MODELOS = {"privado": "kimi-k2-6", "sin_filtros": "deepseek-v4-1-flash-uncensored"}
VENICE_HERRAMIENTAS = {"ver_pantalla"}


VENICE_TOPE_MIN, VENICE_TOPE_MAX = 8000, 16000


def venice_tope(pedido):
    """Cuántos tokens puede usar la respuesta. Estos modelos piensan antes de contestar y lo que piensan cuenta contra
    el tope: con 1,500 un ejercicio largo se gastaba pensando y la respuesta salía cortada o vacía (le pasó a un
    cliente con su tarea). Nunca menos de 8,000 aunque una PC vieja pida menos."""
    try:
        n = int(pedido or 0)
    except (TypeError, ValueError):
        n = 0
    return max(VENICE_TOPE_MIN, min(n, VENICE_TOPE_MAX))


def venice_mensaje(j):
    """El mensaje de Venice para la PC. Si se cortó por largo, lo dice en vez de mandar media respuesta o nada."""
    c = ((j.get("choices") or [{}])[0] or {}) if isinstance(j, dict) else {}
    msg = c.get("message") or {}
    texto, llamadas = msg.get("content") or "", msg.get("tool_calls") or []
    if c.get("finish_reason") == "length" and not llamadas:
        texto = (texto + "\n\n(Se cortó por largo. Dile «sigue» para que continúe.)") if texto.strip() else \
            "La respuesta salió demasiado larga y se cortó. Pídela por partes, por ejemplo un ejercicio a la vez."
    return {"content": texto, "tool_calls": llamadas}


def _llave_venice():
    k = (os.environ.get("ONIX_VENICE_LLAVE") or "").strip()
    if k:
        return k
    try:
        return (AQUI / "venice.key").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


PRIVADO_AL_DIA = 300        # llamadas al modo privado por token y por día: cada una se le paga a Venice
_privado_uso, _candado_privado = {}, threading.Lock()


def privado_cupo(quien, ahora=None):
    """True si ese token todavía puede usar hoy el modo privado (y cuenta la llamada). Antes no había tope: con el
    token de una compu se podía gastar la cuenta de Venice sin límite."""
    dia = time.strftime("%Y-%m-%d", time.gmtime(ahora if ahora is not None else time.time()))
    with _candado_privado:
        for k in [k for k in _privado_uso if k[1] != dia]:
            del _privado_uso[k]
        n = _privado_uso.get((quien, dia), 0)
        if n >= PRIVADO_AL_DIA:
            return False
        _privado_uso[(quien, dia)] = n + 1
        return True


def privado_venice(cuerpo, abrir=None):
    """(respuesta, código). cuerpo: {"modo", "mensajes", "herramientas", "max_tokens"}. abrir: para las pruebas."""
    import urllib.error
    import urllib.request
    if not isinstance(cuerpo, dict):
        return {"error": "json"}, 400
    modo = cuerpo.get("modo")
    modelo = VENICE_MODELOS.get(modo)
    if not modelo:
        return {"error": "Ese modo no existe"}, 400
    mensajes = cuerpo.get("mensajes")
    if not isinstance(mensajes, list) or not mensajes or len(mensajes) > 60:
        return {"error": "Mensajes raros"}, 400
    llave = _llave_venice()
    if not llave:
        return {"error": "El modo privado todavía no está listo en tu nube (falta la llave de Venice)."}, 503
    datos = {"model": modelo, "messages": mensajes, "max_completion_tokens": venice_tope(cuerpo.get("max_tokens")),
             "reasoning_effort": "low",
             "venice_parameters": {"include_venice_system_prompt": False, "strip_thinking_response": True}}
    herramientas = [h for h in (cuerpo.get("herramientas") or []) if isinstance(h, dict)
                    and ((h.get("function") or {}).get("name") in VENICE_HERRAMIENTAS)]
    if herramientas:
        datos["tools"] = herramientas
    req = urllib.request.Request(VENICE_URL, data=json.dumps(datos).encode("utf-8"), method="POST",
                                 headers={"Authorization": f"Bearer {llave}", "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with (abrir or urllib.request.urlopen)(req, timeout=120) as r:
            j = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        log.info("Modo %s: Venice contestó %s en %.1f s", modo, e.code, time.time() - t0)
        if e.code in (401, 403):
            return {"error": "La llave de Venice no sirve o no tiene permiso para ese modelo."}, 502
        if e.code == 402:
            return {"error": "Se acabó el saldo de Venice de este mes."}, 502
        if e.code == 429:
            return {"error": "Venice está ocupado, intenta en un momento."}, 502
        return {"error": f"Venice contestó {e.code}, intenta otra vez."}, 502
    except Exception as e:
        log.info("Modo %s: no pude hablar con Venice (%s)", modo, e.__class__.__name__)
        return {"error": "No pude hablar con Venice, intenta otra vez."}, 502
    log.info("Modo %s: Venice contestó en %.1f s", modo, time.time() - t0)
    return {"mensaje": venice_mensaje(j)}, 200


def guardar_latido(d):
    if d.get("dormida"):
        # una compu que despertó sola sin nadie (el mantenimiento de Windows, Power Nap; 5.92) no cuenta como prendida
        # en ningún lado (/api/pc, Inicio, el widget, tus compus): no se guarda y su último latido de verdad se queda
        return
    disp = str(d.get("dispositivo") or "pc")[:20]
    with _candado, con() as c:
        texto = json.dumps(d)
        if len(texto) > 50000:                      # nunca se corta a la mitad: un JSON cortado tumbaba Inicio
            texto = json.dumps({k: v for k, v in d.items() if len(json.dumps(v)) < 4000})
        c.execute("INSERT OR REPLACE INTO latidos VALUES (?, ?, ?)", (disp, time.time(), texto))


_descargas_codigo = {}   # código -> (ip, cuándo): el instalador «ya conectado» se baja una sola vez (2 min de gracia,
                         # desde el mismo lugar, por si el navegador reintenta); después sale el instalador sin código


def descarga_con_codigo(codigo, ip):
    """¿Este instalador puede salir con el código adentro? Solo la primera vez (o un reintento del mismo lugar)."""
    ahora = time.time()
    for k in [k for k in _descargas_codigo if _codigos_pc.get(k, 0) < ahora]:
        _descargas_codigo.pop(k, None)
    if _codigos_pc.get(codigo, 0) < ahora:
        return False
    previo = _descargas_codigo.get(codigo)
    if previo is None:
        _descargas_codigo[codigo] = (ip, ahora)
        return True
    return previo[0] == ip and ahora - previo[1] < 120


def compus_activas(c):
    """Las compus que cuentan para el límite del plan: todas menos las que quitaste."""
    filas, _ = _compus_ordenadas(c)
    return [x for x in filas if not x["quitada"]]


def limite_compus():
    """(cuántas compus deja tu plan, nombre del plan) o (None, "") sin límite: la Ónix de Alex, o sin saber del portal."""
    v = _plan_para_compus() or {}
    try:
        n = int(v.get("compus"))
    except (TypeError, ValueError):
        return None, ""
    return (n if n > 0 else None), str(v.get("nombre") or "")


def _texto_limite(tope, nombre, n):
    plan = f"Tu plan {nombre}" if nombre else "Tu plan"
    return (f"{plan} incluye {tope} {'compu' if tope == 1 else 'compus'} y ya tienes {n}. Quita una en Tus compus o "
            "cambia de plan en tu cuenta.")


def _plan_para_compus():
    """El plan de esta Ónix (clientes de GAMZ) para sus compus: si pueden pensar y su tope. None en la de Alex."""
    try:
        import sys
        if str(AQUI.parent) not in sys.path:
            sys.path.insert(0, str(AQUI.parent))
        from nucleo import plan as PLAN
        return PLAN.para_compus()
    except Exception:
        return None


# ------------------------------------------------------------------ tus compus (nucleo/compus.py, docs/compus.md)
VIVA_COMPU = 45          # segundos sin latir para darla por apagada (late cada 15)
DORMIDA_COMPU = 20 * 60  # hasta aquí «dormida» (se durmió hace poco); después «apagada»


def _leer_compartido(c, clave, defecto):
    r = c.execute("SELECT valor FROM compartido WHERE clave = ?", (clave,)).fetchone()
    try:
        v = json.loads(r["valor"]) if r else defecto
    except ValueError:
        v = defecto
    return v if isinstance(v, type(defecto)) else defecto


def _poner_compartido(c, clave, valor):
    c.execute("INSERT OR REPLACE INTO compartido VALUES (?, ?, ?)", (clave, time.time(), json.dumps(valor)))


def _conf_compus(c):
    d = _leer_compartido(c, "compus_conf", {})
    for k, v in (("orden", []), ("nombres", {}), ("quitadas", {}), ("grabaciones", "auto"), ("proyectos", "auto")):
        if not isinstance(d.get(k), type(v)):
            d[k] = v
    return d


def _compus_ordenadas(c, ahora=None):
    """Todas las compus que conozco, en el orden de quién atiende: el que pusiste en la app y, para las que no
    acomodaste, Windows primero y luego por antigüedad (como antes: tu PC y luego la Mac)."""
    ahora = ahora or time.time()
    conf = _conf_compus(c)
    filas = [{**_json_o_vacio(r["datos"]), "id": r["id"], "t": r["t"]} for r in c.execute("SELECT * FROM compus")]
    pos = {i: n for n, i in enumerate(i for i in conf["orden"] if isinstance(i, str))}

    def alta(x):
        try:
            return float(x.get("alta") or x["t"] or 0)
        except (TypeError, ValueError):
            return float(x["t"] or 0)
    filas.sort(key=lambda x: (pos.get(x["id"], len(pos)), 0 if x.get("sistema") == "windows" else 1, alta(x)))
    for x in filas:
        x["nombre"] = str(conf["nombres"].get(x["id"]) or x.get("equipo") or "Compu")[:40]
        x["quitada"] = x["id"] in conf["quitadas"]
        x["hace"] = ahora - float(x["t"] or 0)
        x["en_linea"] = x["hace"] < VIVA_COMPU and not x["quitada"]
    return filas, conf


def _quien_atiende(c, ahora=None):
    """El id de la compu que atiende (la primera prendida en el orden), o None. Si tu PC trae Ónix viejo (late como
    «pc» sin decir quién es) ella sigue atendiendo, como antes, hasta que se actualice."""
    ahora = ahora or time.time()
    r = c.execute("SELECT t, datos FROM latidos WHERE dispositivo = 'pc'").fetchone()
    if r and ahora - r["t"] < VIVA_COMPU:
        d = _json_o_vacio(r["datos"])
        if not d.get("compu_id") and not d.get("relevo"):
            return "pc-vieja"
    filas, _ = _compus_ordenadas(c, ahora)
    return next((x["id"] for x in filas if x["en_linea"]), None)


def _version_tupla(v):
    try:
        return tuple(int(p) for p in str(v or "").split(".")[:3])
    except ValueError:
        return ()


# El instalador de Ónix para una Mac (lo baja la app: Tus compus › Agregar › Mac). Sin Homebrew, sin git, sin
# Tailscale: baja su propio Python, Ónix desde tu nube (la misma versión que reciben tus compus), se conecta con tu código (de un solo uso)
# y queda abriendo sola al prender la Mac. El código viaja por https a tu nube; nada se enseña en pantalla.
GUION_MAC = r"""#!/bin/bash
# Ónix para tu Mac. Lo puedes volver a correr: lo que ya está, lo deja.
# Todo va dentro de una función: con «curl ... | bash», bash lee el guion completo antes de correr nada (si no, un
# programa que lee la entrada se podía comer el resto del guion).
instalar() {
set -e
BASE="__BASE__"
CODIGO="${1:-}"
DIR="$HOME/Onix"
PYDIR="$HOME/.onix/python"
echo ""
echo "  ~ Instalando Ónix en tu Mac ~"
echo ""
if [ -z "$CODIGO" ]; then
  printf "El código que te da la app (Ajustes › Tus compus › Agregar): "
  read -r CODIGO </dev/tty
fi
case "$(uname -m)" in arm64) ARQ=aarch64 ;; *) ARQ=x86_64 ;; esac
if [ ! -x "$PYDIR/bin/python3" ]; then
  echo "1/4 Bajando Python (una sola vez)..."
  mkdir -p "$PYDIR"
  curl -fL --progress-bar "https://github.com/astral-sh/python-build-standalone/releases/download/20241016/cpython-3.12.7+20241016-$ARQ-apple-darwin-install_only.tar.gz" \
    | tar -xz -C "$PYDIR" --strip-components 1
fi
PY="$PYDIR/bin/python3"
echo "2/4 Bajando Ónix de tu nube..."
TMP="$(mktemp -d)"
curl -fL --progress-bar "$BASE/descargar/onix-actualizacion.zip?t=$(date +%s)" -o "$TMP/onix.zip"
mkdir -p "$DIR"
"$PY" - "$TMP/onix.zip" "$DIR" <<'PYEOF'
import sys, zipfile, pathlib
zip_, destino = sys.argv[1], pathlib.Path(sys.argv[2]).resolve()
NO_TOCAR = {"config.json", "contactos.json", "nube_conexion.json"}
with zipfile.ZipFile(zip_) as z:
    for n in z.namelist():
        if not n.startswith("onix/") or n.endswith("/"):
            continue
        rel = n[len("onix/"):]
        dest = (destino / rel).resolve()
        if destino not in dest.parents or pathlib.Path(rel).name in NO_TOCAR:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(z.read(n))
PYEOF
rm -rf "$TMP"
cd "$DIR"
echo "3/4 Conectando con tu Ónix..."
"$PY" vincular.py "$BASE" "$CODIGO" </dev/null
echo "4/4 Instalando (la primera vez tarda unos minutos)..."
ONIX_PY="$PY" bash ./INSTALAR_MAC.command </dev/null
}
instalar "$@"
"""

def zip_instalador_mac(base, codigo=""):
    """El .zip de «Instalar Ónix.command»: el mismo guion de /descargar/mac.sh con tu dirección (y tu código de un solo
    uso, si viene). Al terminar deja la ventana abierta para que se lea si quedó."""
    import io
    import zipfile
    codigo = codigo if re.fullmatch(r"\d{6}", codigo or "") else ""
    guion = GUION_MAC.replace("__BASE__", base).replace('instalar "$@"\n',
        # en una subshell y sin «||»: con «instalar || ...» bash apaga el set -e de adentro y seguía aunque algo fallara
        f'clear\n( instalar "{codigo}" )\n'
        'if [ $? -ne 0 ]; then echo ""; echo "  Algo falló. Vuelve a abrir este archivo o pide uno nuevo en la app."; fi\n'
        'echo ""\nread -r -p "  Presiona Enter para cerrar esta ventana. " _ </dev/tty || true\n')
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo("Instalar Ónix.command", date_time=time.localtime()[:6])
        info.external_attr = (0o100755 << 16)        # archivo normal con permiso de ejecutar
        info.create_system = 3                        # Unix: así la Mac respeta el permiso
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, guion.encode("utf-8"))
    return b.getvalue()


_RESERVADAS = ("ajustes_compus", "compus_", "reflejo:")     # lo de «Tus compus» en compartido: solo con el token de la nube


def _hash_token(t):
    return hashlib.sha256(("onix-compu|" + str(t)).encode()).hexdigest()


def nuevo_token_compu(cid):
    """Un token propio para una compu que se vinculó: con él late, sube y abre su túnel. «Quitar» lo borra."""
    t = "c_" + secrets.token_urlsafe(30)
    with _candado, con() as c:
        c.execute("DELETE FROM compu_tokens WHERE compu = ?", (cid,))    # una compu, un token (el último vínculo)
        c.execute("INSERT INTO compu_tokens VALUES (?, ?, ?)", (_hash_token(t), cid, time.time()))
    return t


# Tu nube por Tor (docs/TOR.md): el .onion entra por un oído propio en 127.0.0.1 (nube/PRENDER_TOR.command lo apunta
# aquí), solo en tu panel (el del puerto 8780). Lo que llega por ahí se trata como de internet, no como tu red privada:
# su «IP» es «onion» (nadie escoge otra con X-Forwarded-For) y solo pasa con el token de una compu (revisión 5.99, M2).
ONION_PUERTO_FABRICA = 8781
_ONION_EN = {"puerto": 0}
_ONION_CERRADO = ("/entrar", "/vincular", "/pin/alta", "/atajo")


def regla_onion(ruta, autorizacion):
    """¿Pasa esta petición que llegó por el .onion? Solo con «Authorization: Bearer …» (tus compus; el token lo revisa
    cada ruta como siempre) y nunca a las puertas de entrar con clave, vincular, dar de alta un Pin, atajos, MCP o
    descargas."""
    ruta = urlparse(str(ruta or "")).path
    if not str(autorizacion or "").startswith("Bearer "):
        return False
    return ruta not in _ONION_CERRADO and not ruta.startswith(("/mcp/", "/entrar/", "/descargar/"))


# «Por Tor» en Mensajes (6.00): Cloudflare marca las salidas de Tor con «CF-IPCountry: T1» (si «IP Geolocation» está
# prendido en el dominio). Esa cabecera solo vale si la puso el proxy de esta máquina (cloudflared o Caddy, que llegan
# desde 127.0.0.1/::1): directo desde otra IP la pudo escribir quien pregunta. No se guarda: se calcula en cada petición.
_PROXY_LOCAL = ("127.0.0.1", "::1")


def _cabecera(cabeceras, nombre):
    """El valor de una cabecera sin importar mayúsculas en el nombre ("" si no viene o no se puede leer)."""
    try:
        v = cabeceras.get(nombre)
        if v is None and isinstance(cabeceras, dict):
            v = next((x for k, x in cabeceras.items() if str(k).lower() == nombre.lower()), None)
    except (AttributeError, TypeError):
        return ""
    return str(v or "")


def por_tor(cliente_ip, cabeceras, por_onion=False):
    """¿Esta petición llegó por Tor? Sí si entró por el oído del .onion, o si viene del proxy local y Cloudflare dice
    que la IP de salida es de Tor («CF-IPCountry: T1», en mayúsculas o minúsculas). Cualquier otra cosa: no."""
    if por_onion:
        return True
    if str(cliente_ip or "") not in _PROXY_LOCAL:
        return False
    return _cabecera(cabeceras, "CF-IPCountry").strip().upper() == "T1"


def compu_del_token(t):
    """El id de la compu dueña de ese token, o None."""
    if not t or not str(t).startswith("c_"):
        return None
    with _candado, con() as c:
        r = c.execute("SELECT compu FROM compu_tokens WHERE h = ?", (_hash_token(t),)).fetchone()
    return r["compu"] if r else None


def revocar_compu(c, cid):
    n = c.execute("DELETE FROM compu_tokens WHERE compu = ?", (cid,)).rowcount
    if n:
        log.info("Tus compus: revoqué el token de %s", cid)
    return n


# ---------------------------------------------------------------- el Atajo de Siri (para cualquier cliente)
# El atajo le habla a https://<tu dirección>/atajo con su propia llave («a_…»): sin Tailscale y sin la sesión de la
# app. Solo sirve para mandarle una orden de texto a Ónix (lo arriesgado sigue pidiendo la tarjeta en la app); se
# guarda hasheada, una por Ónix, y «Cambiar la llave» invalida la anterior.
def _hash_atajo(t):
    return hashlib.sha256(("onix-atajo|" + str(t)).encode()).hexdigest()


def nuevo_token_atajo():
    t = "a_" + secrets.token_urlsafe(24)
    with _candado, con() as c:
        c.execute("DELETE FROM atajo_tokens")
        c.execute("INSERT INTO atajo_tokens VALUES (?, ?, NULL)", (_hash_atajo(t), time.time()))
    return t


def dividir(d):
    """App › Tu vida › Dividir gastos. Los grupos viven en el portal (lo comparten todas las Ónix y cualquiera con el
    link). mios / crear / unir / salir van firmados a /api/dividir; lo de un grupo (ver, gasto, pago, quitar...) va a
    /api/dividir/<token>, también firmado para que el portal sepa cuál eres tú. Regresa (dict, código)."""
    d = dict(d) if isinstance(d, dict) else {}
    base = (CFG.get("portal_url") or "").rstrip("/")
    if not base:
        return {"ok": False, "error": "Tu Ónix no está conectada a onixpin.com, así que no puede compartir grupos."}, 503
    m = re.search(r"([A-Za-z0-9_-]{20,40})/?$", str(d.pop("token", "") or "").strip())
    token = m.group(1) if m else ""
    acc = str(d.get("accion") or "mios")
    if acc in ("mios", "crear", "unir", "salir"):
        if acc in ("unir", "salir"):
            if not token:
                return {"ok": False, "error": "Pega el link completo del grupo."}, 400
            d["token"] = token
        if acc in ("crear", "unir") and not d.get("yo"):
            d["yo"] = str(CFG.get("usuario") or "")[:40]
        cod, j = SA.al_portal(CFG, "/api/dividir", d, firmado=True, espera=15)
    else:
        if not token:
            return {"ok": False, "error": "Falta el grupo."}, 400
        cod, j = SA.al_portal(CFG, f"/api/dividir/{token}", d, firmado=True, espera=15, extra={"X-Onix": "1"})
    if isinstance(j, dict):
        for g in j.get("grupos") or []:
            if isinstance(g, dict) and g.get("token"):
                g["url"] = f"{base}/dividir/{g['token']}"
        if j.get("token"):
            j["url"] = f"{base}/dividir/{j['token']}"
        if j.get("link"):
            j["url"] = base + j["link"]
    return (j if isinstance(j, dict) else {"ok": False, "error": "El portal contestó algo raro."}), cod


def atajo_ok(t):
    if not t or not str(t).startswith("a_") or len(str(t)) > 80:
        return False
    with _candado, con() as c:
        r = c.execute("SELECT h FROM atajo_tokens WHERE h = ?", (_hash_atajo(t),)).fetchone()
        if r:
            c.execute("UPDATE atajo_tokens SET usado = ? WHERE h = ?", (time.time(), r["h"]))
    return bool(r)


def atajo_estado():
    with _candado, con() as c:
        r = c.execute("SELECT creado, usado FROM atajo_tokens").fetchone()
    return {"tiene": bool(r), "creado": r["creado"] if r else None, "usado": r["usado"] if r else None}


def quitar_atajo():
    with _candado, con() as c:
        return c.execute("DELETE FROM atajo_tokens").rowcount


_ATAJO_VECES = []                 # límite: 20 órdenes por minuto por Ónix


def atajo_limite():
    ahora = time.time()
    _ATAJO_VECES[:] = [t for t in _ATAJO_VECES if ahora - t < 60]
    if len(_ATAJO_VECES) >= 20:
        return False
    _ATAJO_VECES.append(ahora)
    return True


def registrar_compu(d):
    """POST /api/compu: una compu dice quién es (cada 15 s). Le contesto si atiende, cómo se llama, su lugar en el
    orden y, si le pediste algo desde la app (reiniciar, actualizar), ese comando (una sola vez)."""
    cid = str(d.get("id") or "")
    if not re.fullmatch(r"[a-f0-9]{10}", cid):
        return {"error": "id"}
    datos = {k: d.get(k) for k in ("equipo", "sistema", "version", "alta", "ts_ip", "pin_cerca", "pin_rssi",
                                    "pin_visto", "capacidades") if k in d}
    datos["equipo"] = str(datos.get("equipo") or "Compu")[:40]
    datos["sistema"] = str(datos.get("sistema") or "")[:10]
    datos["version"] = str(datos.get("version") or "")[:12]
    if not isinstance(datos.get("capacidades"), dict):
        datos["capacidades"] = {}
    ahora = time.time()
    with _candado, con() as c:
        viejo = c.execute("SELECT datos FROM compus WHERE id = ?", (cid,)).fetchone()
        if viejo is None and c.execute("SELECT COUNT(*) FROM compus").fetchone()[0] >= 20:
            return {"error": "Ya hay 20 compus: quita alguna en la app"}
        try:
            datos["alta"] = float((_json_o_vacio(viejo["datos"]).get("alta") if viejo is not None else None)
                                  or datos.get("alta") or ahora)
        except (TypeError, ValueError):
            datos["alta"] = ahora
        if not d.get("dormida"):                    # despertó sola sin nadie (5.92): no le gana el turno a otra
            c.execute("INSERT OR REPLACE INTO compus VALUES (?, ?, ?)", (cid, ahora, json.dumps(datos)[:20000]))
        if isinstance(d.get("ajustes"), dict) and d["ajustes"] and len(json.dumps(d["ajustes"])) < 60000:
            aj = dict(d["ajustes"])
            if isinstance(aj.get("nube"), dict):             # el token de la nube no se reparte: cada compu el suyo
                aj["nube"] = {k: v for k, v in aj["nube"].items() if k != "token"}
            _poner_compartido(c, "ajustes_compus", aj)
        filas, conf = _compus_ordenadas(c, ahora)
        atiende = _quien_atiende(c, ahora)
        cmds = _leer_compartido(c, "compus_cmd", {})
        cmd = cmds.pop(cid, None)
        if cmd is not None:
            _poner_compartido(c, "compus_cmd", cmds)
    ids = [x["id"] for x in filas]
    yo = next((x for x in filas if x["id"] == cid), {})
    nom = "tu PC" if atiende == "pc-vieja" else next((x["nombre"] for x in filas if x["id"] == atiende), "")
    comando = cmd.get("cmd") if isinstance(cmd, dict) and ahora - float(cmd.get("t") or 0) < 3600 else None
    return {"ok": True, "atiende": atiende == cid, "atiende_nombre": nom, "nombre": yo.get("nombre"),
            "orden": ids.index(cid) if cid in ids else 0, "quitada": bool(yo.get("quitada")), "comando": comando}


def compus_para_api(c, ahora=None):
    """Lo que ven Ónix en la nube y las compus (GET /api/pc): cada compu con su IP de Tailscale si está prendida,
    quién atiende y a quién le tocan grabaciones y proyectos."""
    ahora = ahora or time.time()
    filas, conf = _compus_ordenadas(c, ahora)
    atiende = _quien_atiende(c, ahora)
    salida = []
    for n, x in enumerate(filas):
        if x["quitada"]:
            continue
        salida.append({"id": x["id"], "nombre": x["nombre"], "sistema": x.get("sistema"), "en_linea": x["en_linea"],
                       "atiende": x["id"] == atiende, "prioridad": n,
                       "ts_ip": x.get("ts_ip") if x["en_linea"] else None,
                       "pin_cerca": bool(x.get("pin_cerca")) and x["en_linea"],
                       "capacidades": x.get("capacidades") or {}, "version": x.get("version")})
    salida.sort(key=lambda x: (0 if x["en_linea"] else 1, x["prioridad"]))
    return {"compus": salida, "atiende_id": atiende, "grabaciones": conf["grabaciones"], "proyectos": conf["proyectos"]}


def compus_para_app():
    """App › Tus compus: todas (también las apagadas), su estado, versión y si está atrasada."""
    ahora = time.time()
    with _candado, con() as c:
        filas, conf = _compus_ordenadas(c, ahora)
        atiende = _quien_atiende(c, ahora)
        lat = {r["dispositivo"]: {"t": r["t"], **_json_o_vacio(r["datos"])} for r in c.execute("SELECT * FROM latidos")}
    nube = lat.get("nube") or {}
    versiones = [x.get("version") for x in filas] + [nube.get("version")]
    nueva = max((v for v in versiones if _version_tupla(v)), key=_version_tupla, default="")
    lista = []
    for n, x in enumerate(filas):
        estado = "quitada" if x["quitada"] else "prendida" if x["en_linea"] else \
            "dormida" if x["hace"] < DORMIDA_COMPU else "apagada"
        lista.append({"id": x["id"], "nombre": x["nombre"], "equipo": x.get("equipo"), "sistema": x.get("sistema"),
                      "estado": estado, "atiende": x["id"] == atiende, "prioridad": n, "visto": x["t"],
                      "version": x.get("version"),
                      "atrasada": bool(_version_tupla(x.get("version"))) and _version_tupla(x.get("version")) < _version_tupla(nueva),
                      "capacidades": x.get("capacidades") or {}, "pin_cerca": bool(x.get("pin_cerca")) and x["en_linea"],
                      "tailscale": bool(x.get("ts_ip"))})
    vieja = lat.get("pc") or {}
    return {"ok": True, "ahora": ahora, "compus": lista, "version_nueva": nueva,
            "atiende": "tu PC" if atiende == "pc-vieja" else next((x["nombre"] for x in lista if x["atiende"]), ""),
            "pc_vieja": {"equipo": vieja.get("equipo"), "version": vieja.get("version")} if atiende == "pc-vieja" else None,
            "nube": {"version": nube.get("version"), "en_linea": bool(nube) and ahora - nube.get("t", 0) < 120},
            "grabaciones": conf["grabaciones"], "proyectos": conf["proyectos"]}


def cambiar_compus(d):
    """POST /app/compus desde la app: renombrar, orden, quitar, volver, olvidar, reiniciar, actualizar, grabaciones,
    proyectos. Reiniciar y actualizar le llegan a esa compu en su siguiente latido (15 s), aunque no tenga Tailscale."""
    accion = str(d.get("accion") or "")
    cid = str(d.get("id") or "")
    with _candado, con() as c:
        conf = _conf_compus(c)
        ids = [r["id"] for r in c.execute("SELECT id FROM compus")]
        if accion in ("renombrar", "quitar", "volver", "reiniciar", "actualizar", "olvidar") and cid not in ids:
            return {"ok": False, "texto": "No conozco esa compu"}
        if accion == "renombrar":
            nombre = " ".join(str(d.get("nombre") or "").split())[:40]
            if not nombre:
                return {"ok": False, "texto": "Ponle un nombre"}
            conf["nombres"][cid] = nombre
            texto = f"Listo, ahora se llama {nombre}"
        elif accion == "orden":
            nuevo = []
            for i in d.get("orden") or []:
                if isinstance(i, str) and i in ids and i not in nuevo:
                    nuevo.append(i)
            conf["orden"] = nuevo + [i for i in conf["orden"] if i in ids and i not in nuevo]
            texto = "Listo, el orden cambió"
        elif accion == "quitar":
            conf["quitadas"][cid] = time.time()
            conf["orden"] = [i for i in conf["orden"] if i != cid]
            revocado = revocar_compu(c, cid)
            texto = ("Listo, ya no atiende ni suena y su llave ya no sirve. Para regresarla, vincúlala otra vez."
                     if revocado else "Listo, ya no atiende ni suena. Si la vuelves a vincular, regresa.")
        elif accion == "volver":
            conf["quitadas"].pop(cid, None)
            texto = "Listo, volvió"
        elif accion == "olvidar":                   # borrarla de la lista del todo (solo si ya estaba quitada)
            if cid not in conf["quitadas"]:
                return {"ok": False, "texto": "Primero quítala"}
            c.execute("DELETE FROM compus WHERE id = ?", (cid,))
            revocar_compu(c, cid)
            conf["nombres"].pop(cid, None)
            texto = "Listo, se quitó de la lista"
        elif accion in ("reiniciar", "actualizar"):
            cmds = _leer_compartido(c, "compus_cmd", {})
            cmds[cid] = {"cmd": accion, "t": time.time()}
            _poner_compartido(c, "compus_cmd", cmds)
            texto = ("Listo: se reinicia en unos segundos" if accion == "reiniciar" else
                     "Listo: se actualiza en unos segundos y se reinicia sola") + " (si está apagada, al prenderla)."
        elif accion in ("grabaciones", "proyectos"):
            v = str(d.get("valor") or "auto")
            if v != "auto" and v not in ids:
                return {"ok": False, "texto": "No conozco esa compu"}
            conf[accion] = v
            texto = "Listo"
        else:
            return {"ok": False, "texto": "No conozco esa acción"}
        _poner_compartido(c, "compus_conf", conf)
    return {**compus_para_app(), "ok": True, "texto": texto}


def _medianoche():
    """Las 00:00 de hoy en la hora del dueño de esta Ónix (México centro, o la zona de su cel), para contar lo de hoy."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        zona = "America/Mexico_City"
        try:                                         # un cliente en otro país: la zona de su cel (Ajustes de su Ónix)
            z = str(json.loads((AQUI.parent / "config.json").read_text(encoding="utf-8")).get("zona_horaria") or "")
            if re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){1,2}", z):
                zona = z
        except Exception:
            pass
        a = datetime.now(ZoneInfo(zona))
        return a.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    except Exception:
        return time.time() - (time.time() - 6 * 3600) % 86400


def widget_datos():
    """Lo poquito que necesita el widget del iPhone. Sin textos de órdenes ni transcripciones."""
    import urllib.request
    ahora = time.time()
    with _candado, con() as c:
        lat = {r["dispositivo"]: {"t": r["t"], **_json_o_vacio(r["datos"])} for r in c.execute("SELECT * FROM latidos")}
        hoy = c.execute("SELECT COUNT(*) FROM eventos WHERE t >= ?", (_medianoche(),)).fetchone()[0]
    pc, nube, seg = lat.get("pc") or {}, lat.get("nube") or {}, lat.get("segunda") or {}
    pc_viva = bool(pc) and ahora - pc["t"] < 60
    pin_seg = bool(seg) and ahora - seg["t"] < 60 and bool(seg.get("pin_cerca"))
    uso = pc.get("uso") or nube.get("uso") or {}
    ultima = None
    try:
        lista = json.loads(urllib.request.urlopen(BIBLIOTECA + "/api/lista", timeout=4).read()).get("grabaciones") or []
        if lista:
            g = max(lista, key=lambda g: g.get("inicio") or 0)
            ultima = {"titulo": g.get("titulo") or "Grabación", "inicio": g.get("inicio"), "duracion": g.get("duracion")}
    except Exception:
        pass
    pct = lambda k: (uso.get(k) or {}).get("usado")
    # el Pin está conectado si le habla a tu PC, o a tu nube por su túnel (aunque tu PC esté apagada)
    pin_nube = bool(nube) and ahora - nube["t"] < 60 and bool(nube.get("pin_cerca"))
    return {"ahora": ahora, "pc": pc_viva, "pin": bool(pc_viva and pc.get("pin_cerca")) or pin_seg or pin_nube, "hoy": hoy,
            "sesion": pct("sesion"), "semana": pct("semana"),
            "reinicia": (uso.get("sesion") or {}).get("reinicia"), "ultima": ultima}


# ------------------------------------------------------------ CSP: qué puede cargar y a dónde puede hablar cada página
# Auditoría del cifrado de los grupos (1 dic 2026, A1): la app guarda en el navegador las llaves de los grupos, y un
# script ajeno que corriera en su mismo origen (un XSS, o algo inyectado en el camino) podría usarlas y mandar afuera
# lo ya descifrado. Por eso cada página HTML que sirve esta nube dice exactamente qué script suyo puede correr (por
# el sha256 de cada <script> en línea, calculado aquí sobre los bytes que de verdad se mandan) y a dónde puede
# conectarse. No protege de quien controle este servidor: ese puede cambiar la página y su hash (docs/GRUPOS.md).
CSP_RESTO = "frame-ancestors 'self'; object-src 'none'; base-uri 'self'"   # lo que no es una página (JSON, archivos)
_RE_SCRIPT = re.compile(rb"<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
_RE_SRC = re.compile(rb"\bsrc\s*=", re.I)
_RE_HOST_CSP = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
PIN_EN_SU_RED = "http://192.168.4.1"     # la red del Pin en modo conectar (app_cel/src/conectar.jsx le habla directo)


def hashes_de_scripts(html):
    """El sha256 de cada <script> en línea de una página, como lo pide la CSP ('sha256-...'). El navegador lo calcula
    sobre el texto del script con los saltos de línea ya normalizados."""
    fuera = []
    for m in _RE_SCRIPT.finditer(html if isinstance(html, bytes) else html.encode("utf-8")):
        if _RE_SRC.search(m.group(1)):
            continue
        texto = m.group(2).replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        h = "'sha256-" + base64.b64encode(hashlib.sha256(texto).digest()).decode("ascii") + "'"
        if h not in fuera:
            fuera.append(h)
    return fuera


def _csp(html, extra=None, formularios=True):
    """La política de una página: solo lo suyo. «extra» agrega orígenes a una directiva ({"connect-src": [...]})."""
    extra = extra or {}
    d = {
        "default-src": ["'self'"],
        "script-src": ["'self'"] + hashes_de_scripts(html),
        # los estilos sí van en línea: el <style> del bundle, el que arma bloqueo.js y los style="" de React y los SVG
        "style-src": ["'self'", "'unsafe-inline'"],
        "img-src": ["'self'", "data:", "blob:"],          # fotos y capturas llegan como data: o se arman como blob:
        "media-src": ["'self'", "blob:"],                # las notas de voz descifradas suenan desde un blob:
        "font-src": ["'self'", "data:"],                 # IBM Plex va dentro del bundle
        "connect-src": ["'self'"],
        "worker-src": ["'self'"],                        # /sw.js (los avisos)
        "manifest-src": ["'self'"],
        "frame-src": ["'self'"],                         # el Análisis (/panel) dentro de la app
        "base-uri": ["'self'"],
        "object-src": ["'none'"],
        "frame-ancestors": ["'self'"],
    }
    if formularios:
        d["form-action"] = ["'self'"]
    for k, v in extra.items():
        d[k] = d.get(k, []) + [x for x in v if x not in d.get(k, [])]
    return "; ".join(f"{k} {' '.join(v)}" for k, v in d.items())


def csp_app(html):
    """La app (app.html): solo su propio script (por hash), solo habla con esta nube y, al conectar un Pin, con el Pin
    en su red. Inventario de lo que carga o conecta fuera de su origen: docs/GRUPOS.md, «La página que sirve la app»."""
    return _csp(html, {"connect-src": [PIN_EN_SU_RED]})


def csp_panel(html, host=""):
    """El panel (/panel): además usa las fuentes de Google y abre el escritorio de la nube (noVNC, puerto 6080 del
    mismo nombre) en un marco."""
    h = (host or "").rsplit(":", 1)[0] if not (host or "").startswith("[") else ""
    marco = [f"http://{h}:6080", f"https://{h}:6080"] if h and _RE_HOST_CSP.match(h) else []
    return _csp(html, {"style-src": ["https://fonts.googleapis.com"], "font-src": ["https://fonts.gstatic.com"],
                       "frame-src": marco})


def csp_html(html):
    """Las páginas chicas que arma esta nube (entrar, avisos): solo sus scripts en línea, por hash. Sin form-action:
    al entrar, el formulario puede terminar en una redirección a tu portal."""
    return _csp(html, formularios=False)


_CSP_APP = {}          # la política de la app, calculada una vez por versión del archivo: (etiqueta, política)


def _csp_de(ruta, etiqueta, crudo):
    c = _CSP_APP.get(ruta)
    if not c or c[0] != etiqueta:
        c = _CSP_APP[ruta] = (etiqueta, csp_app(crudo))
    return c[1]


_PAGINAS = {}          # app.html / panel.html ya leídas y comprimidas: (mtime, etag, crudo, gzip)


def _pagina(ruta):
    """La página tal cual y en gzip, leída una vez (y otra vez solo si cambió el archivo, p. ej. al actualizar)."""
    mt = ruta.stat().st_mtime_ns
    c = _PAGINAS.get(ruta)
    if not c or c[0] != mt:
        crudo = ruta.read_bytes()
        c = (mt, '"' + hashlib.sha256(crudo).hexdigest()[:24] + '"', crudo, gzip.compress(crudo, 6))
        _PAGINAS[ruta] = c
    return c


def datos_panel(dias):
    desde = time.time() - dias * 86400
    with _candado, con() as c:
        ev = [dict(r) for r in c.execute("SELECT * FROM eventos WHERE t >= ? ORDER BY t", (desde,))]
        lat = {r["dispositivo"]: {"t": r["t"], **_json_o_vacio(r["datos"])} for r in c.execute("SELECT * FROM latidos")}
    return {"ahora": time.time(), "dias": dias, "eventos": ev, "latidos": lat}


# ------------------------------------------------------------------ Actividad y uso › Tu reflejo
# El reflejo se genera cuando lo pides («Ver mi reflejo») y se guarda aquí, en tu nube, con su fecha: al volver a
# abrirlo no se gasta otra vez. Las cuentas y lo que se puede enseñar lo decide reflejo.py; aquí solo se leen tus
# eventos (sin la columna respuesta: lo que Ónix te contestó no sale de la tabla), se le piden las observaciones al
# cerebro con puros agregados, y se guarda.
REFLEJO_AL_DIA = 12            # veces que se puede generar por día (cada una es una llamada al modelo)
REFLEJO_MIN_ORDENES = 5        # con menos órdenes no se le pregunta al modelo: salen las cuentas y ya
_REFLEJO_COLUMNAS = ("id", "t", "origen", "texto", "via", "modelo", "herramientas", "acciones", "dispositivo")


def _reflejo_eventos(desde):
    with _candado, con() as c:
        return [dict(r) for r in c.execute(
            f"SELECT {','.join(_REFLEJO_COLUMNAS)} FROM eventos WHERE t >= ? ORDER BY t", (desde,))]   # sql-seguro: tupla fija


def _reflejo_leer(clave):
    with _candado, con() as c:
        fila = c.execute("SELECT valor FROM compartido WHERE clave = ?", (clave,)).fetchone()
    try:
        v = json.loads(fila["valor"]) if fila else None
    except ValueError:
        v = None
    return v if isinstance(v, dict) else None


def _reflejo_guardar(clave, valor):
    with _candado, con() as c:
        c.execute("INSERT OR REPLACE INTO compartido VALUES (?, ?, ?)", (clave, time.time(), json.dumps(valor, ensure_ascii=False)))


def reflejo_app(d, pedir_modelo, ahora=None):
    """POST /app/reflejo. {"accion": "ver" | "generar", "periodo", "desfase", "ajustes"} -> (respuesta, código).
    ver: el que ya está guardado de ese periodo (o None) y cuántas órdenes hay, para el estado vacío.
    generar: lo arma de nuevo y lo guarda. pedir_modelo(datos) le pasa los agregados al cerebro."""
    if RF is None:
        return {"ok": False, "error": "A tu nube le falta una actualización para ver tu reflejo."}, 503
    ahora = ahora or time.time()
    periodo = str(d.get("periodo") or "mes")
    if periodo not in RF.PERIODOS:
        return {"ok": False, "error": "Ese periodo no existe."}, 400
    desfase = d.get("desfase") if isinstance(d.get("desfase"), (int, float)) else 0
    desde, hasta, a_desde, _ = RF.rango(periodo, ahora, desfase)
    clave = "reflejo:" + periodo
    guardado = _reflejo_leer(clave)
    if str(d.get("accion") or "ver") != "generar":
        ordenes = RF.cifras(_reflejo_eventos(desde), desde, hasta, desfase)["total"]
        return {"ok": True, "reflejo": guardado, "ordenes": ordenes}, 200
    eventos = _reflejo_eventos(a_desde)
    datos = RF.para_modelo(eventos, periodo, ahora, desfase)
    del_modelo = None
    if datos["ordenes"] >= REFLEJO_MIN_ORDENES:
        dia = time.strftime("%Y-%m-%d", time.gmtime(ahora))
        uso = _reflejo_leer("reflejo:uso") or {}
        n = uso.get("n", 0) if uso.get("dia") == dia else 0
        if n >= REFLEJO_AL_DIA:
            return {"ok": False, "error": "Hoy ya se generó varias veces. Mañana se puede otra vez.", "reflejo": guardado}, 429
        _reflejo_guardar("reflejo:uso", {"dia": dia, "n": n + 1})
        try:
            r = pedir_modelo(datos)
            del_modelo = r if isinstance(r, dict) and r.get("ok") else None
        except Exception as e:
            log.warning("Reflejo: el cerebro no contestó (%s)", e.__class__.__name__)
    aj = d.get("ajustes") if isinstance(d.get("ajustes"), dict) else {}
    aj = {k: bool(aj.get(k)) for k in ("silencio_activo", "pausa_activa")}
    vuelta = int((guardado or {}).get("vuelta", -1)) + 1
    reflejo = RF.armar(eventos, periodo, ahora, desfase, del_modelo, aj, vuelta)
    reflejo["vuelta"] = vuelta
    _reflejo_guardar(clave, reflejo)
    return {"ok": True, "reflejo": reflejo, "ordenes": reflejo["cifras"]["total"]}, 200


class Manejador(BaseHTTPRequestHandler):
    def do_POST(self):
        return self._seguro(self._do_POST)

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
        self._sesion, self._galleta_rotada = None, None
        self._csp = None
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


    def send_header(self, k, v):
        if str(k).lower() == "cache-control":
            self._con_cache = True
        return super().send_header(k, v)

    def end_headers(self):
        # Las descargas nunca se guardan en Cloudflare: guardaba los .zip y el instalador bajaba la versión de antes
        # (con la firma nueva no cuadraba y el arreglo del 403 no llegaba)
        if str(getattr(self, "path", "") or "").startswith("/descargar") and not getattr(self, "_con_cache", False):
            super().send_header("Cache-Control", "no-store")
        self._con_cache = False
        # Contra clickjacking: la app de una Ónix no se puede meter en un <iframe> de otra página (los subdominios
        # <slug>.onixpin.com son «el mismo sitio» y la galleta Lax sí viajaría dentro del marco)
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        # cada página HTML trae su política completa (self._csp, ver csp_app); lo demás (JSON, archivos), la mínima
        csp = getattr(self, "_csp", None)
        if csp and CFG.get("csp_solo_avisar"):
            # la salida de emergencia: si una página dejó de abrir por la política nueva, con "csp_solo_avisar": true
            # en la config de la nube el navegador solo avisa en su consola y rige la mínima de antes
            self.send_header("Content-Security-Policy-Report-Only", csp)
            csp = None
        self.send_header("Content-Security-Policy", csp or CSP_RESTO)
        self._csp = None
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        # la app usa micrófono (dictado), cámara (fotos) y ubicación solo para sí misma; nada de terceros
        self.send_header("Permissions-Policy", "microphone=(self), camera=(self), geolocation=(self), payment=(), usb=()")
        if (self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("Tailscale-Funnel-Request")
                or self.headers.get("CF-Connecting-IP")):
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        if getattr(self, "_cambiar_galleta", False):   # entró con la galleta de antes: se cambia por una sesión nueva
            self._cambiar_galleta = False
            if not getattr(self, "_galleta_rotada", None):   # (si además rotó, abajo va la nueva con el nombre bueno)
                self._poner_galleta(getattr(self, "_galleta_vigente", None))
        if getattr(self, "_galleta_rotada", None):     # rotación de la sesión (cada 12 h; ya con el nombre __Host-)
            t, self._galleta_rotada = self._galleta_rotada, None
            self._poner_galleta(t)
        super().end_headers()
    server_version = "OnixNube/1"

    def log_message(self, fmt, *args):          # sin una línea por cada petición
        pass

    def _por_onion(self):
        """¿Llegó por el oído del .onion?"""
        try:
            return bool(_ONION_EN["puerto"]) and self.server.server_address[1] == _ONION_EN["puerto"]
        except (AttributeError, IndexError, TypeError):
            return False

    def parse_request(self):
        if not super().parse_request():
            return False
        if self._por_onion() and not regla_onion(self.path, self.headers.get("Authorization")):
            self.send_error(403, "Por el .onion solo entran tus compus con su token")
            return False
        return True

    def handle_one_request(self):
        """Lo que tarde más de 2 s queda en el log, para saber qué hace lenta la app."""
        t0 = time.time()
        super().handle_one_request()
        dt = time.time() - t0
        ruta = urlparse(getattr(self, "path", "") or "").path
        if dt > 2 and ruta and ruta not in ("/app/orden", "/api/orden") and not ruta.endswith(("/bandeja", "/tunel/esperar")):
            log.info("Lento (%.1f s): %s %s", dt, getattr(self, "command", ""), ruta)

    def _gzip(self, datos, tipo):
        """Comprime JSON, texto y HTML si el cel lo acepta (todo el iPhone lo acepta). Regresa (datos, ¿comprimido?)."""
        if (len(datos) > 1400 and "gzip" in (self.headers.get("Accept-Encoding") or "")
                and any(x in (tipo or "") for x in ("json", "text/", "javascript"))):
            return gzip.compress(datos, 5), True
        return datos, False

    def _json(self, obj, codigo=200):
        try:
            texto = json.dumps(obj, ensure_ascii=False, allow_nan=False)
        except ValueError:                          # un NaN o infinito (p. ej. en un latido) rompe el JSON del cel:
            texto = json.dumps(_sin_nan(obj), ensure_ascii=False)   # el iPhone no lo lee y Inicio se queda en «…»
        cuerpo, comprimido = self._gzip(texto.encode("utf-8", "replace"), "json")   # (un emoji partido no la tumba)
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if comprimido:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _texto_plano(self, texto, codigo=200):
        cuerpo = str(texto or "").encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _token_ok(self):
        dado = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        self.compu_auth = None                          # None: el token de la nube; si no, el id de la compu
        if dado and _igual(dado, CFG["token"]):
            return True
        cid = compu_del_token(dado)
        if cid:
            self.compu_auth = cid
            return True
        self._json({"error": "token"}, 401)
        return False

    def _segura(self):
        if self._por_onion():                       # el .onion ya va cifrado de punta a punta y su dirección es la llave
            return True
        return bool(self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("Tailscale-Funnel-Request")
                    or self.headers.get("CF-Connecting-IP"))

    def _galleta(self):
        """La sesión de la app. Por https es «__Host-onix_panel» (sin Domain: otro <cliente>.onixpin.com no la puede
        poner ni tapar); la de antes, «onix_panel», se acepta solo si no viene la nueva y se cambia en esa respuesta."""
        nueva = vieja = ""
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip(" \t").partition("=")   # solo ASCII: .strip() volvía «U+00A0__Host-…» la nuestra
            if k == "__Host-onix_panel" and not nueva:
                nueva = v
            elif k == "onix_panel" and not vieja:
                vieja = v
        if vieja and not nueva and self._segura():
            self._cambiar_galleta = True
        return nueva or vieja

    def _galleta_ok(self):
        v = self._galleta()
        if not v:
            return False
        fila = SA.buscar(con, v)
        if fila:
            self._sesion = fila
            if getattr(self, "_cambiar_galleta", False):
                self._galleta_vigente = v            # la misma sesión, ya con el nombre __Host-
            # en una espera larga no se rota: iOS corta esas respuestas al mandar la app al fondo (2 dic 2026)
            nueva_t = SA.tocar(con, _candado, fila, self._ip(), rotar="espera=" not in (self.path or ""))
            if nueva_t:                                # le tocó cambiar: la nueva va en esta misma respuesta
                self._galleta_rotada = nueva_t
            return True
        self._cambiar_galleta = False
        if _galleta_vieja_vale() and _igual(v, galleta_valida()):
            self._cambiar_galleta = True            # en esta respuesta se le da una sesión nueva
            return True
        return False

    def _poner_galleta(self, t=None, verificado=False):
        if not t:
            disp = self._disp()
            if not disp:                               # este dispositivo nunca había entrado: su marca al azar
                disp = secrets.token_urlsafe(18)
                if self._segura():
                    self.send_header("Set-Cookie", f"__Host-onix_disp={disp}; Max-Age={400 * 86400}; Path=/; HttpOnly; SameSite=Lax; Secure")
                else:
                    self.send_header("Set-Cookie", f"onix_disp={disp}; Max-Age={400 * 86400}; Path=/; HttpOnly; SameSite=Lax")
            t = nueva_sesion(disp, self.headers.get("User-Agent") or "", self._ip(), verificado=verificado)
        valor = t
        if self._segura():
            self.send_header("Set-Cookie", f"__Host-onix_panel={valor}; Max-Age={SESION_DIAS * 86400}; Path=/; "
                                           "HttpOnly; SameSite=Lax; Secure")
            self.send_header("Set-Cookie", "onix_panel=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax; Secure")
        else:                                       # http en tu red (sin https el navegador no acepta __Host-)
            self.send_header("Set-Cookie", f"onix_panel={valor}; Max-Age={SESION_DIAS * 86400}; Path=/; HttpOnly; SameSite=Lax")

    def _disp(self):
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k in ("__Host-onix_disp", "onix_disp") and 10 <= len(v) <= 60:
                return v
        return ""

    def _html(self, cuerpo, codigo=200, extra=()):
        b = cuerpo.encode()
        self._csp = csp_html(b)
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _ip(self):
        """Quién es. Detrás de Caddy (o Funnel) todos llegan como 127.0.0.1: entonces vale el último X-Forwarded-For,
        el que puso el proxy (los anteriores los pudo inventar quien pregunta)."""
        if self._por_onion():                       # por Tor todos llegan como 127.0.0.1 y sin proxy que diga quién es
            return "onion"
        ip = self.client_address[0]
        if ip not in ("127.0.0.1", "::1"):
            return ip
        # el último X-Forwarded-For va primero: CF-Connecting-IP lo puede escribir quien pregunta a través de
        # Tailscale Serve, y con eso cambiaba de «IP» en cada intento y se brincaba el freno
        xff = [x.strip() for x in (self.headers.get("X-Forwarded-For") or "").split(",") if x.strip()]
        return xff[-1] if xff else ((self.headers.get("CF-Connecting-IP") or "").strip() or ip)

    def _entrar(self):
        """La pantalla de entrada: deja una galleta por 180 días (así la app del cel no pide la contraseña cada vez)."""
        ahora = time.time()
        quien = self._ip()              # por dirección: otro no te puede dejar fuera a ti
        _fallos[:] = [(t, q) for t, q in _fallos if ahora - t < 600][-2000:]
        if sum(1 for _, q in _fallos if q == quien) >= 10:   # más de 10 errores en 10 min: se frena un rato
            time.sleep(3)
            return self._html(pagina_entrar("Demasiados intentos, espera unos minutos."), 429)
        largo = self._largo(4000, cortar=True)
        form = parse_qs(self.rfile.read(largo).decode("utf-8", "ignore"))
        clave = (form.get("clave") or [""])[0]
        correo = (form.get("correo") or [""])[0].strip().lower()
        portal = (CFG.get("portal_url") or "").rstrip("/")
        if correo and portal and not CFG.get("entrar_con_clave"):   # con cuenta: el portal revisa correo y contraseña y firma la entrada
            # por SA.al_portal: primero el portal por dentro (127.0.0.1), luego la dirección pública, con su User-Agent.
            # Antes iba directo a https://onixpin.com con el de Python: Cloudflare lo frenaba con su página (sin JSON)
            # y salía «No pude entrar, inténtalo otra vez» con la contraseña buena (le pasó a Valeria)
            cod, d = SA.al_portal(CFG, "/api/entrar", {"correo": correo, "clave": clave, "para": CFG.get("slug") or ""},
                                  ip=quien, espera=20)
            d = d if isinstance(d, dict) else {}
            if d.get("url") and cod < 400:
                self.send_response(303)
                self.send_header("Location", d["url"])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if cod in (401, 403, 429):
                _fallos.append((ahora, quien))
            return self._html(pagina_entrar(d.get("error") or "No se pudo entrar, inténtalo otra vez."),
                              cod if cod in (401, 403, 429) else 502)
        if portal and not clave and not CFG.get("entrar_con_clave"):
            return self._html(pagina_entrar("Escribe tu correo y tu contraseña."), 400)
        if not _igual(clave.encode(), CFG["clave_panel"].encode()):
            _fallos.append((ahora, quien))
            time.sleep(1)
            return self._html(pagina_entrar("Esa no es la contraseña." if (not portal or CFG.get("entrar_con_clave")) else "Correo o contraseña equivocados."), 401)
        if not portal and self._publico():
            # tu nube propia abierta a internet (túnel de Cloudflare): la contraseña sola no basta, también va el
            # código de 6 dígitos de tu app autenticadora (nube/totp.py). Sin él activado, desde internet no se entra.
            secreto = CFG.get("totp_secreto") or ""
            if not secreto or TOTP is None:
                return self._html(pagina_entrar("Para entrar desde internet activa primero tu app autenticadora "
                                                "en tu nube (guía 2, paso 7)."), 403)
            if not TOTP.revisar(secreto, (form.get("codigo") or [""])[0]):
                _fallos.append((ahora, quien))
                time.sleep(1)
                return self._html(pagina_entrar("Ese código no es o ya venció. Escribe el que sale ahorita en tu app."), 401)
        if CFG.get("entrar_con_clave") and portal and self._publico() and "OnixApp" not in (self.headers.get("User-Agent") or ""):
            # tu Ónix desde internet en la web (alex.onixpin.com): la contraseña sola no basta. La web no tiene Face ID:
            # tu segundo paso es el código que te llega a tu correo (o el de tu app autenticadora). Si el correo no
            # salió, la pantalla lo dice y deja intentar otra vez: sin segundo paso no se entra.
            cod, j = SA.al_portal(CFG, "/api/llave/factores", {}, firmado=True, ip=quien, espera=8)
            factores = {"totp": bool(j.get("totp"))} if cod == 200 else {}
            correo = ((CFG.get("dueno_correos") or [""])[0] or "").lower()
            g = EN.nuevo_paso(correo, factores, via="clave")
            que = EN.empezar(g, CFG, enviar_codigo)
            if not que:
                return self._html(pagina_entrar("Algo falló. Inténtalo otra vez."), 500)
            return self._html(pagina_entrar(paso=que), 200, extra=[("Set-Cookie", EN.galleta_set(g))])
        if CFG.get("entrar_con_clave") and portal and self._publico():
            # la app nativa (OnixApp): ahí sí hay Face ID; el portal pide el segundo paso y te regresa firmado.
            cod, j = SA.al_portal(CFG, "/api/llave/segundo_paso", {}, firmado=True, ip=quien)
            if cod == 200 and str(j.get("url") or "").startswith(portal + "/"):
                self.send_response(303)
                self.send_header("Location", j["url"])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            log.warning("Segundo paso: el portal no contestó (%s)", cod)
            return self._html(pagina_entrar("No se pudo pedir tu segundo paso (Face ID). Inténtalo en un momento."), 502)
        segura = "; Secure" if (self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("Tailscale-Funnel-Request")
                                or self.headers.get("CF-Connecting-IP")) else ""
        self.send_response(303)
        self.send_header("Location", "/")
        self._poner_galleta()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _vale_sin_confirmar(self):
        """Lo único que puede pedir una sesión pendiente: la app (el HTML) y confirmar o salir."""
        ruta = urlparse(self.path).path
        if self.command == "GET":
            return ruta in ("/", "/index.html")
        return ruta in ("/app/dispositivo", "/app/salir")

    def _publico(self):
        """¿Llegó desde internet (túnel de Cloudflare, Funnel o el .onion) y no por tu red privada (Tailscale / WireGuard)?"""
        if self._por_onion():
            return True
        return bool(self.headers.get("CF-Connecting-IP") or self.headers.get("Tailscale-Funnel-Request"))

    def _panel_ok(self):
        if self._galleta_ok():
            if (getattr(self, "_sesion", None) or {}).get("pendiente") and not self._vale_sin_confirmar():
                # un dispositivo nuevo que no ha puesto su código (o el tope del plan está lleno): solo abre la app
                # y la pantalla de confirmar; nada de tus datos
                self._json({"ok": False, "verificar_dispositivo": True,
                            "error": "Confirma este dispositivo con el código que llegó a tu correo."}, 403)
                return False
            return True
        h = self.headers.get("Authorization") or ""
        con_segundo_paso = CFG.get("entrar_con_clave") or not CFG.get("portal_url")   # el dueño, o tu nube propia
        if h.startswith("Basic ") and not (con_segundo_paso and self._publico()):   # desde internet: con segundo paso
            ahora, quien = time.time(), self._ip()
            if sum(1 for t, q in _fallos if q == quien and ahora - t < 600) >= 10:
                self._json({"error": "demasiados intentos"}, 429)
                return False
            try:
                _, _, clave = base64.b64decode(h[6:]).decode().partition(":")
                if _igual(clave.encode(), CFG["clave_panel"].encode()):
                    return True
            except Exception:
                pass
            _fallos.append((ahora, quien))
            time.sleep(1)
        if urlparse(self.path).path.startswith("/api/"):
            self._json({"error": "entra de nuevo"}, 401)
        else:
            self._html(pagina_entrar(), 200)
        return False

    def _reenviar_json(self, url, datos, espera=30):
        """Le pasa un JSON al puente de Ónix (con la llave de la app) y regresa lo que contestó, sin responder aún."""
        import urllib.error
        import urllib.request
        req = urllib.request.Request(url, data=json.dumps(datos).encode("utf-8"), method="POST",
                                     headers={"Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=espera) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                return json.loads(e.read() or b"{}")
            except ValueError:
                return {"ok": False, "error": f"HTTP {e.code}"}
        except Exception as e:
            return {"ok": False, "error": f"Ónix no contestó ({e.__class__.__name__})"}

    def _reenviar(self, url, cuerpo=None, extra=None, espera=120):
        """Pasa la petición a otro servicio de este servidor y regresa su respuesta tal cual."""
        import urllib.error
        import urllib.request
        h = {k: v for k, v in (extra or {}).items()}
        if url.startswith(BIBLIOTECA) and LLAVE_BIBLIOTECA:
            h["X-Onix-Llave"] = LLAVE_BIBLIOTECA
        for k in ("Content-Type", "Range"):
            if self.headers.get(k):
                h[k] = self.headers[k]
        req = urllib.request.Request(url, data=cuerpo, headers=h, method="POST" if cuerpo is not None else "GET")
        try:
            r = urllib.request.urlopen(req, timeout=espera)
        except urllib.error.HTTPError as e:
            r = e
        except Exception as e:
            return self._json({"error": f"Ónix no contestó ({e.__class__.__name__}), ¿está corriendo?"}, 502)
        datos = r.read()
        comprimido = False
        if not r.headers.get("Content-Range") and not r.headers.get("Content-Encoding"):
            datos, comprimido = self._gzip(datos, r.headers.get("Content-Type"))
        self.send_response(r.status if hasattr(r, "status") else r.code)
        for k in ("Content-Type", "Content-Range", "Accept-Ranges", "Content-Disposition", "Content-Encoding"):
            if r.headers.get(k):
                self.send_header(k, r.headers[k])
        if comprimido:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(datos)

    def _video_proyecto(self, compu, pid, qs):
        """/app/proyectos/video/<compu>/<id>?v=previa|final|poster&ver=N&bajar=1 -> la Ónix de este servidor, que lo
        pide a esa compu. Se pasa por pedazos (el reproductor del iPhone pide rangos y un original puede pesar GB)."""
        import urllib.error
        import urllib.parse
        import urllib.request
        g = lambda k, n: (qs.get(k) or [""])[0][:n]
        q = urllib.parse.urlencode({"compu": compu, "id": pid, "v": g("v", 10) or "previa", "ver": g("ver", 6),
                                    "bajar": "1" if g("bajar", 2) == "1" else ""})
        h = {"Authorization": f"Bearer {CFG['token']}"}
        if self.headers.get("Range"):
            h["Range"] = self.headers["Range"][:100]
        try:
            r = urllib.request.urlopen(urllib.request.Request(PUENTE + "/cel/proyectos/video?" + q, headers=h), timeout=150)
        except urllib.error.HTTPError as e:
            r = e
        except Exception as e:
            return self._json({"error": f"Ónix no contestó ({e.__class__.__name__})"}, 502)
        with r:
            self.send_response(r.status if hasattr(r, "status") else r.code)
            for k in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition"):
                if r.headers.get(k):
                    self.send_header(k, r.headers[k])
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            tipo = (r.headers.get("Content-Type") or "").split(";")[0]
            if not tipo.startswith(("video/", "audio/", "image/")) and tipo != "application/pdf":
                self.send_header("Content-Security-Policy", "sandbox")
            self.end_headers()
            while True:
                trozo = r.read(262144)
                if not trozo:
                    break
                try:
                    self.wfile.write(trozo)
                except (BrokenPipeError, ConnectionResetError):
                    break

    def _walkie(self, resto, cuerpo=None, largo=None):
        """/app/walkie/<resto> y /api/walkie/<resto> -> el conmutador, con la cuenta de esta Ónix. Los blobs de los
        grupos pasan por pedazos (con «largo», el cuerpo se va leyendo mientras se manda)."""
        try:
            w = cuenta_walkie()
        except Exception as e:
            log.warning("Walkie: el conmutador no contesta (%s)", e.__class__.__name__)
            return self._json({"error": "El Walkie no está prendido en el servidor"}, 503)
        if resto in ("amigos", "invitar", "grupos/lista"):
            _nombre_en_walkie(w)
        q = urlparse(self.path).query
        espera = 40 if resto in ("bandeja", "grupos/bandeja", "grupos/avisos") else 60   # el hub espera hasta 25 s
        url, cab = f"{WALKIE}/{resto}" + (f"?{q}" if q else ""), {"X-Walkie-Cuenta": w["id"], "X-Walkie-Llave": w["llave"]}
        if resto.startswith("grupos/blob"):
            return self._reenviar_por_pedazos(url, cab, largo)
        return self._reenviar(url, cuerpo, cab, espera)

    def _reenviar_por_pedazos(self, url, cab, largo=None):
        """Un blob de los grupos, de ida (con «largo»: el cuerpo de esta petición) o de vuelta, de 64 KB en 64 KB."""
        import urllib.error
        import urllib.request
        datos = None
        if largo is not None:
            datos = _Trozos(self.rfile, largo)
            cab = {**cab, "Content-Length": str(largo), "Content-Type": "application/octet-stream"}
        req = urllib.request.Request(url, data=datos, headers=cab, method="POST" if largo is not None else "GET")
        try:
            r = urllib.request.urlopen(req, timeout=60)
        except urllib.error.HTTPError as e:
            r = e
        except Exception as e:
            return self._json({"error": f"Ónix no contestó ({e.__class__.__name__}), ¿está corriendo?"}, 502)
        with r:
            self.send_response(r.status if hasattr(r, "status") else r.code)
            for k in ("Content-Type", "Content-Length"):
                if r.headers.get(k):
                    self.send_header(k, r.headers[k])
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            while True:
                trozo = r.read(65536)
                if not trozo:
                    break
                self.wfile.write(trozo)

    def _ajustes_cel(self):
        """GET /app/ajustes: se los pide a tu PC y guarda una copia; si la PC no contesta, manda esa copia con
        pc=false para que la app los enseñe (los cambios esperan a que la prendas)."""
        import urllib.request
        copia = AQUI / "ajustes_cel.json"
        try:
            req = urllib.request.Request(PUENTE + "/cel/ajustes", headers={"Authorization": f"Bearer {CFG['token']}"})
            datos = json.loads(urllib.request.urlopen(req, timeout=15).read())   # leer todo en tu PC tarda unos segundos
            if isinstance(datos, dict) and not datos.get("error"):
                if datos.get("pc"):
                    copia.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
                return self._json(datos)                # con la PC apagada, la Ónix de la nube contesta los suyos
        except Exception as e:
            log.info("Ajustes del cel: la PC no contestó (%s)", e.__class__.__name__)
        try:
            datos = json.loads(copia.read_text(encoding="utf-8"))
        except Exception:
            return self._json({"error": "Tu PC está apagada y tus ajustes todavía no llegan a la nube. Préndela una vez."}, 503)
        datos.update(pc=False, pin_cerca=False)
        return self._json(datos)

    def _pin_alta(self):
        """Un Pin pide entrar al túnel de esta nube. No trae sesión ni llave: solo el código de 6 números que copiaste
        de la app (15 minutos, una vez, 5 intentos) y su llave pública. Ónix revisa el código y contesta lo público
        para abrir el túnel; la llave del túnel solo se la da después, por dentro del túnel. Aquí va el freno por IP."""
        ahora, quien = time.time(), self._ip()
        _altas_pin[:] = [(t, q) for t, q in _altas_pin if ahora - t < 600][-2000:]
        if sum(1 for _, q in _altas_pin if q == quien) >= 8:
            return self._json({"ok": False, "error": "Demasiados intentos, espera unos minutos"}, 429)
        _altas_pin.append((ahora, quien))
        try:
            d = _objeto(self.rfile.read(self._largo(1024)))
        except ValueError:
            return self._json({"ok": False, "error": "json"}, 400)
        pasar = {k: str(d.get(k) or "")[:n] for k, n in (("codigo", 16), ("wg_pub", 64), ("id", 32))}
        return self._reenviar(PUENTE + "/cel/pin/alta", json.dumps(pasar).encode("utf-8"),
                              {"Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json"}, 30)

    def _vincular(self):
        """La PC manda el código: si es bueno (y no ha caducado) se le da la dirección y el token de esta nube."""
        ahora, quien = time.time(), self._ip()
        _fallos_codigo[:] = [(t, q) for t, q in _fallos_codigo if ahora - t < 600]
        if sum(1 for _, q in _fallos_codigo if q == quien) >= 8:
            return self._json({"ok": False, "error": "Demasiados intentos, espera unos minutos"}, 429)
        largo = self._largo(2000, cortar=True)
        try:
            d = _objeto(self.rfile.read(largo))
            codigo = "".join(ch for ch in str(d.get("codigo") or "") if ch.isdigit())
        except (ValueError, AttributeError):
            codigo = ""
        vence = _codigos_pc.pop(codigo, 0) if len(codigo) == 6 else 0
        if vence < ahora:
            _fallos_codigo.append((ahora, quien))
            if len(_fallos_codigo) >= 30:              # alguien está probando códigos: ninguno sirve ya
                _codigos_pc.clear()
            time.sleep(1)
            return self._json({"ok": False, "error": "Ese código no sirve o ya caducó. Pide otro en la app."}, 403)
        base = url_publica(self.headers) or ("http://" + (self.headers.get("Host") or ""))
        cid = str(d.get("compu_id") or "") if isinstance(d, dict) else ""
        tope, nombre_plan = limite_compus()
        if tope is not None:                         # el límite del plan, aunque el código sea bueno
            with _candado, con() as c:
                activas = [x["id"] for x in compus_activas(c)]
            if cid not in activas and len(activas) >= tope:
                log.info("Una compu quiso conectarse pero el plan ya está lleno (%s de %s)", len(activas), tope)
                return self._json({"ok": False, "error": _texto_limite(tope, nombre_plan, len(activas))}, 403)
        log.info("Una compu se conectó con código desde %s", quien)
        with _candado, con() as c:
            ajustes = _leer_compartido(c, "ajustes_compus", {})
            if re.fullmatch(r"[a-f0-9]{10}", cid):        # la volviste a vincular: si la habías quitado, regresa
                conf = _conf_compus(c)
                if conf["quitadas"].pop(cid, None) is not None:
                    _poner_compartido(c, "compus_conf", conf)
            n_compus = c.execute("SELECT COUNT(*) FROM compus").fetchone()[0]
        # una compu nueva (4.63+, manda su id) recibe su propio token, que «Quitar» revoca; un instalador viejo, el de
        # la nube como antes
        token = nuevo_token_compu(cid) if re.fullmatch(r"[a-f0-9]{10}", cid) else CFG["token"]
        if isinstance(ajustes.get("nube"), dict):
            ajustes["nube"] = {**{k: v for k, v in ajustes["nube"].items() if k != "token"}, "token": token}
        import getpass
        return self._json({"ok": True, "url": base, "token": token, "ajustes": ajustes,
                           "casa": not getpass.getuser().startswith("onix-"), "primera": n_compus == 0})

    def _conector(self):
        base = url_publica(self.headers)
        with _candado, con() as c:
            r = c.execute("SELECT valor FROM compartido WHERE clave = 'mcp_pc'").fetchone()
        pc = json.loads(r["valor"]) if r else {}
        pc = pc if isinstance(pc, dict) else {}
        return {"url": f"{base}/mcp/{CFG['clave_mcp']}" if base else None,
                "falta": None if base else "Tu nube todavía no tiene dirección pública (https). Mientras, en tu PC "
                                           "funciona con Claude de escritorio y Claude Code.",
                "pc_escritorio": bool(pc.get("escritorio")), "pc_code": bool(pc.get("code"))}

    def _direccion(self, cuerpo):
        """La app pregunta por su dirección (ana.onixpin.com): info, sugerencias, libre, elegir. La decide el portal;
        aquí solo se firma con el secreto de esta Ónix (el portal sabe así que eres tú y de qué Ónix)."""
        portal = (CFG.get("portal_url") or "").rstrip("/")
        secreto = CFG.get("portal_secreto") or ""
        slug = CFG.get("slug") or ""
        if not (portal and secreto and slug):
            return self._json({"ok": False, "sin_portal": True,
                               "direccion": urlparse(CFG.get("url_publica") or "").hostname or ""})
        try:
            d = json.loads(cuerpo or b"{}")
        except ValueError:
            return self._json({"error": "json"}, 400)
        d = {"accion": str(d.get("accion") or "info")[:20], "d": str(d.get("d") or "")[:40]}
        datos = json.dumps(d).encode()               # los mismos bytes que manda SA.al_portal (json.dumps del dict)
        ts = str(int(time.time()))
        firma = hmac.new(secreto.encode(), f"direccion|{slug}|{ts}|{hashlib.sha256(datos).hexdigest()}".encode(),
                         "sha256").hexdigest()
        # por dentro primero (127.0.0.1) y con su User-Agent: directo a onixpin.com Cloudflare lo frenaba
        cod, j = SA.al_portal(CFG, "/api/direccion", d, espera=20,
                              extra={"X-Onix-Slug": slug, "X-Onix-Ts": ts, "X-Onix-Firma": firma})
        return self._json(j if isinstance(j, dict) else {"error": "El portal no contestó bien"}, cod)

    def _misma_pagina(self):
        """Los cambios desde la app solo si vienen de esta misma página (no de otra web con tu galleta)."""
        o = self.headers.get("Origin") or ""
        if o:                                       # exacto: «termina en .onixpin.com» NO basta (otro cliente lo cumple)
            return urlparse(o).netloc == (self.headers.get("Host") or "")
        return (self.headers.get("Sec-Fetch-Site") or "") in ("", "same-origin", "none")

    def _push_app(self, que, cuerpo):
        """Lo que la app (o su service worker) le pide a los avisos del teléfono."""
        p = _push()
        if not p:
            return self._json({"ok": False, "error": "Esta nube no tiene avisos del teléfono (falta cryptography)"})
        if len(cuerpo) > 8192:
            return self._json({"error": "Muy largo"}, 413)
        try:
            d = _objeto(cuerpo)
            d = d if isinstance(d, dict) else {}
        except ValueError:
            d = {}
        if que == "suscribir":
            sub = d.get("sub") or d
            ya = p.tiene(sub.get("endpoint") if isinstance(sub, dict) else "")
            ok = p.suscribir(sub, str(d.get("nota") or "")[:80])
            return self._json({"ok": ok, "nuevo": not ya, "telefonos": p.cuantas()} if ok
                              else {"ok": False, "error": "Suscripción incompleta"})
        if que == "quitar":
            p.quitar(d.get("endpoint") or (d.get("sub") or {}).get("endpoint"))
            return self._json({"ok": True, "telefonos": p.cuantas()})
        if que == "probar":
            n = p.mandar({"titulo": "Ónix", "texto": "Así te van a llegar las alarmas y los avisos.", "id": "prueba",
                          "alarma": True, "tema": "onix-prueba"})
            return self._json({"ok": n > 0, "mandadas": n, "telefonos": p.cuantas()})
        if que == "accion":                           # «Ya» o «10 min más» desde la notificación
            accion, rid = str(d.get("accion") or ""), str(d.get("id") or "")[:80]
            if rid in ("", "prueba") or accion not in ("ok", "p"):
                return self._json({"ok": True})
            paso = {"accion": "quitar" if accion == "ok" else "posponer", "id": rid, "minutos": 10}
            return self._reenviar(PUENTE + "/cel/inicio", json.dumps(paso).encode(),
                                  {"Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json"}, 25)
        return self._json({"error": "no existe"}, 404)

    def _responder_mcp(self):
        largo = self._largo(2_000_000, cortar=True)
        try:
            mensaje = json.loads(self.rfile.read(largo) or b"null")
        except ValueError:
            return self._json({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON mal formado"}}, 400)
        r = _mcp(mensaje)
        if r is None:                              # notificaciones: 202 sin cuerpo
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        return self._json(r)

    def _do_POST(self):
        ruta = urlparse(self.path).path
        if ruta == "/entrar":
            return self._entrar()
        if ruta.startswith("/api/llave/") and SR.atender_publico(self, _S(), ruta, "POST"):   # entrar con Face ID
            return
        if ruta.startswith("/entrar/entrega") and EN.atender(self, _S(), ruta, "POST", SA, enviar_codigo):   # segundo paso web
            return
        if ruta == "/api/actividad":                # tu compu: lo que hizo el agente (solo agrega; nunca lee ni borra)
            if not self._token_ok():
                return
            try:
                d = _objeto(self.rfile.read(self._largo(64000)) or b"{}")
            except ValueError:
                d = {}
            return self._json({"ok": True, "n": SR.anotar_de_compu(_S(), d if isinstance(d, dict) else {},
                                                                  getattr(self, "compu_auth", "") or "")})
        if ruta == "/vincular":                     # el instalador de la PC con el código que le dio la app
            return self._vincular()
        if ruta == "/pin/alta":                     # un Pin, desde cualquier Wi-Fi, con el código que copiaste de la app
            return self._pin_alta()
        if ruta == "/atajo":                        # el Atajo de Siri: «Dictar texto» -> esto -> «Leer en voz alta»
            dado = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            if not atajo_ok(dado):
                time.sleep(1)
                return self._texto_plano("Tu atajo no tiene la llave buena. En la app: Ajustes › Hablarle con el botón.", 401)
            if not atajo_limite():
                return self._texto_plano("Vas muy rápido, espera un minuto.", 429)
            crudo = self.rfile.read(self._largo(16000)) or b""
            try:
                d = json.loads(crudo.decode("utf-8"))
                texto = (d.get("texto") or d.get("text") or "") if isinstance(d, dict) else str(d)
            except (ValueError, UnicodeDecodeError):
                texto = crudo.decode("utf-8", "ignore")
            texto = str(texto or "").strip()[:4000]
            if not texto:
                return self._texto_plano("No se escuchó nada, intenta otra vez.")
            # solo el texto: el atajo no puede decir que viene de la app, de fuera ni pedir nada más
            import urllib.request
            req = urllib.request.Request(PUENTE + "/cel/texto", data=json.dumps({"texto": texto}).encode(), headers={
                "Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json", "Host": "127.0.0.1"})
            try:
                with urllib.request.urlopen(req, timeout=75) as r:
                    resp = r.read(64000).decode("utf-8", "replace")
            except Exception as e:
                log.info("Atajo: no le llegué a Ónix (%s)", e.__class__.__name__)
                return self._texto_plano("No se pudo hablar con Ónix, intenta en un momento.", 502)
            resp = re.sub(r"\[\[[a-z_]+:[^\]]*\]\]", "", resp).strip()      # marcas internas de la app, fuera
            return self._texto_plano(resp or "Listo.")
        if ruta == "/api/cerrar_sesiones":           # el portal: cambiaste contraseña, activaste 2FA o «Cerrar sesiones»
            secreto = CFG.get("portal_secreto") or ""
            ts = self.headers.get("X-Onix-Ts") or ""
            firma = self.headers.get("X-Onix-Firma") or ""
            try:
                fresca = abs(time.time() - float(ts)) < 300
            except ValueError:
                fresca = False
            esperada = hmac.new(secreto.encode(), f"cerrar-sesiones|{ts}".encode(), "sha256").hexdigest() if secreto else ""
            if not (secreto and fresca and _igual(firma.encode(), esperada.encode())):
                time.sleep(1)
                return self._json({"error": "firma"}, 401)
            return self._json({"ok": True, "cerradas": cerrar_todas_las_sesiones()})
        if ruta.startswith("/mcp/"):                # claude.ai: la clave va en la dirección del conector
            if not _igual(ruta[5:].strip("/").encode(), CFG["clave_mcp"].encode()):
                time.sleep(1)
                return self._json({"error": "no existe"}, 404)
            return self._responder_mcp()
        if ruta == "/api/mcp":                      # tu PC (Claude de escritorio y Claude Code), con el token
            if not self._token_ok():
                return
            return self._responder_mcp()
        partes = ruta.strip("/").split("/")
        if partes[0] in ("app", "api") and (partes[0] == "app" or (len(partes) > 1 and partes[1] in _BIB_POST)):
            if not self._panel_ok():
                return
            if not self._misma_pagina() or self.headers.get("X-Onix") != "1":
                return self._json({"error": "solo desde la app"}, 403)
            largo = self._largo(tope_de(ruta))
            if largo > 600_000_000:
                return self._json({"error": "muy grande"}, 413)
            accion_g = _accion_grupos(partes, "POST")
            if accion_g and largo > (_WALKIE_GRUPOS_MAX_BLOB if accion_g == "blob" else _WALKIE_GRUPOS_MAX):
                raise _PeticionMala(413, "Demasiado grande")   # sin leerlo (y se cierra la conexión): el hub no lo aceptaría
            if accion_g == "blob":                    # la nota cifrada pasa al hub por pedazos, sin juntarla aquí
                return self._walkie("grupos/blob", largo=largo)
            cuerpo = self.rfile.read(largo) if largo else b""
            if SR.atender_app(self, _S(), ruta, cuerpo):   # Tus sesiones, Face ID, llaves, Actividad
                return
            if ruta == "/app/salir":                  # cerrar sesión: se borra la galleta y la sesión en la base
                cerrar_sesion(self._galleta())
                self._cambiar_galleta = False
                self.send_response(200)
                self.send_header("Set-Cookie", "onix_panel=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax")
                if self._segura():
                    self.send_header("Set-Cookie", "__Host-onix_panel=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax; Secure")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if ruta == "/app/direccion":              # «Tu dirección» (Ajustes y bienvenida): se la pregunta al portal, firmado
                return self._direccion(cuerpo)
            if ruta == "/app/atajo":                  # Ajustes › Atajo de Siri: crear/cambiar la llave, ver si hay, quitarla
                d = _objeto(cuerpo) if cuerpo else {}
                acc = str((d or {}).get("accion") or "estado")
                host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "").split(",")[0].strip()
                url = f"https://{host}/atajo" if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", host or "") else ""
                if acc == "crear":
                    t = nuevo_token_atajo()
                    log.info("Atajo de Siri: llave nueva")
                    return self._json({"ok": True, "llave": t, "url": url, **atajo_estado()})
                if acc == "quitar":
                    quitar_atajo()
                    return self._json({"ok": True, "url": url, **atajo_estado()})
                return self._json({"ok": True, "url": url, **atajo_estado()})
            if ruta == "/app/suscriptores":           # Inicio › Suscriptores (solo tu Ónix): el portal decide si eres el dueño
                try:
                    d = _objeto(cuerpo) if cuerpo else {}
                except ValueError:
                    d = {}
                d = d if isinstance(d, dict) else {}
                if str(d.get("accion") or "lista") != "lista" and not SR.reauth_ok(self):
                    return SR.pedir_reauth(self)      # cambiar algo de alguien: primero Face ID o tu contraseña
                if not (CFG.get("portal_url") or "").strip():
                    return self._json({"ok": False, "error": "Tu Ónix no está conectada a onixpin.com."}, 503)
                cod, j = SA.al_portal(CFG, "/api/admin", d, firmado=True, espera=40)
                return self._json(j if isinstance(j, dict) else {"ok": False, "error": "El portal contestó algo raro."}, cod)
            if ruta == "/app/dividir":                # Tu vida › Dividir gastos: los grupos viven en el portal (onixpin.com)
                return self._json(*dividir(_objeto(cuerpo) if cuerpo else {}))
            auth = {"Authorization": f"Bearer {CFG['token']}"}
            if ruta == "/app/orden":                  # lo que le dices o escribes en la app
                return self._reenviar(PUENTE + "/cel/texto", cuerpo, {**auth, "Content-Type": "application/json"}, 70)
            if ruta == "/app/orden/progreso":         # cómo va esa orden (cada segundo mientras trabaja): la compu que
                # la hace contesta; la Ónix de la nube sabe cuál es (la que dijo «[[orden:ID]]»)
                return self._reenviar(PUENTE + "/cel/orden/progreso", cuerpo, {**auth, "Content-Type": "application/json"}, 15)
            if ruta == "/app/caratulas":              # qué carátulas trae el Pin (se guarda en tu PC y aquí)
                return self._reenviar(PUENTE + "/cel/caratulas", cuerpo, {**auth, "Content-Type": "application/json"}, 25)
            if ruta == "/app/ajustes":                # cambiar un ajuste: lo aplica tu PC (lista blanca, sin secretos)
                try:                                  # lo que solo pone el servidor (de una compu, su hora) no viene de la app
                    d = _objeto(cuerpo)
                    if isinstance(d, dict) and any(k in d for k in ("_de_compu", "_de_la_pc", "_t")):
                        for k in ("_de_compu", "_de_la_pc", "_t"):
                            d.pop(k, None)
                        cuerpo = json.dumps(d).encode()
                except ValueError:
                    pass
                return self._reenviar(PUENTE + "/cel/ajustes", cuerpo, {**auth, "Content-Type": "application/json"}, 30)
            if ruta == "/app/clave":                  # una clave (token, contraseña de app): va, nunca regresa
                try:
                    d = _objeto(cuerpo)
                    d = d if isinstance(d, dict) else {}
                except ValueError:
                    d = {}
                d.pop("_reauth", None)                # eso solo lo pone este servidor, nunca la app
                d.pop("_de_la_pc", None)
                confirmar = d.pop("confirmar", None)
                if SR.reauth_ok(self):                # ya confirmó con Face ID o su contraseña hace menos de 5 min
                    d["_reauth"] = True
                elif confirmar is not None:             # algo delicado: vuelves a escribir tu clave
                    ahora, quien = time.time(), self._ip()
                    if sum(1 for t, q in _fallos if q == quien and ahora - t < 600) >= 10:
                        return self._json({"ok": False, "error": "Demasiados intentos, espera unos minutos"}, 429)
                    if not _igual(str(confirmar).encode(), CFG["clave_panel"].encode()):
                        _fallos.append((ahora, quien))
                        time.sleep(1)
                        return self._json({"ok": False, "reauth": True, "error": "Esa no es la clave de tu app"})
                    d["_reauth"] = True
                return self._reenviar(PUENTE + "/cel/clave", json.dumps(d).encode(),
                                      {**auth, "Content-Type": "application/json"}, 30)
            if ruta == "/app/compus":                 # App › Tus compus: renombrar, orden, quitar, reiniciar, actualizar
                try:
                    d = _objeto(cuerpo)
                except ValueError:
                    d = {}
                return self._json(cambiar_compus(d if isinstance(d, dict) else {}))
            if ruta == "/app/vincular":               # un código de 6 números para conectar tu PC (dura 15 min)
                if not SR.reauth_ok(self):            # agregar una compu: primero confirma que eres tú
                    return SR.pedir_reauth(self)
                tope, nombre_plan = limite_compus()   # Estudiante 2, Pro 4: si ya está lleno, ni código
                if tope is not None:
                    with _candado, con() as c:
                        n = len(compus_activas(c))
                    if n >= tope:
                        return self._json({"ok": False, "error": _texto_limite(tope, nombre_plan, n), "lleno": True}, 403)
                SA.anotar(con, _candado, "compu", "Pidió un código para agregar una compu")
                ahora = time.time()
                for k in [k for k, v in _codigos_pc.items() if v < ahora]:
                    _codigos_pc.pop(k, None)
                codigo = f"{secrets.randbelow(10 ** 6):06d}"
                try:
                    para_instalador = bool(_objeto(cuerpo).get("instalador"))
                except ValueError:
                    para_instalador = False
                try:
                    para_compu = bool(_objeto(cuerpo).get("compu"))
                except ValueError:
                    para_compu = False
                # el instalador tarda: una hora; «Agregar compu» (ya instalada o con el comando a la mano): 10 min
                _codigos_pc[codigo] = ahora + (3600 if para_instalador else 600 if para_compu else 900)
                base = url_publica(self.headers) or ("http://" + (self.headers.get("Host") or ""))
                direccion = base.split("://", 1)[-1]
                return self._json({"codigo": f"{codigo[:3]} {codigo[3:]}", "direccion": direccion,
                                   "instalador": f"/descargar/OnixSetup_{codigo}_{direccion.encode().hex()}.exe",
                                   "instalador_mac": f"/descargar/Instalar_Onix_{codigo}_{direccion.encode().hex()}.zip"})
            if ruta == "/app/conector":               # hacer otra dirección del conector (la vieja deja de servir)
                CFG["clave_mcp"] = secrets.token_urlsafe(18)
                guardado = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
                guardado["clave_mcp"] = CFG["clave_mcp"]
                _guardar_config(guardado)
                log.info("Conector de Claude: dirección nueva")
                return self._json(self._conector())
            if ruta == "/app/reiniciar":
                return self._reenviar(PUENTE + "/cel/reiniciar", b"{}", {**auth, "Content-Type": "application/json"}, 20)
            if ruta == "/app/actualizar_pc":          # el botón Actualizar de Ajustes › Tu PC
                return self._reenviar(PUENTE + "/cel/actualizar_pc", cuerpo or b"{}", {**auth, "Content-Type": "application/json"}, 20)
            if ruta == "/app/firma":                  # guardar o borrar tu firma (en tu PC, nunca en la nube)
                return self._reenviar(PUENTE + "/cel/firma", cuerpo, {**auth, "Content-Type": "application/json"}, 30)
            if ruta == "/app/sincro":                 # Tu PC y tu nube: archivos, GitHub y actualizar Ónix
                if len(cuerpo) > 8192:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/sincro", cuerpo, {**auth, "Content-Type": "application/json"}, 240)
            if ruta.startswith("/app/push/"):         # avisos del teléfono (Web Push): suscribir, quitar, probar, botones
                return self._push_app(ruta[len("/app/push/"):], cuerpo)
            if ruta == "/app/reflejo":                # Actividad y uso › Tu reflejo: verlo o generarlo
                if len(cuerpo) > 1024:
                    return self._json({"error": "Muy largo"}, 413)
                d = _objeto(cuerpo) if cuerpo else {}
                return self._json(*reflejo_app(d, lambda datos: self._reenviar_json(PUENTE + "/cel/reflejo", datos, 150)))
            if ruta in ("/app/pulso", "/app/tareas"):  # Inicio › Tu Pulso y las Tareas automáticas
                if len(cuerpo) > 8192:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + ruta.replace("/app/", "/cel/"), cuerpo,
                                      {**auth, "Content-Type": "application/json"}, 40)
            if ruta == "/app/vida":                   # Tu vida: perfil, fechas, proyectos, planes, gym, comida y dinero
                if len(cuerpo) > 16384:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/vida", cuerpo, {**auth, "Content-Type": "application/json"}, 25)
            if ruta == "/app/inicio":                 # Inicio: timers, recordatorios y alarmas (y poner o quitar un timer)
                if len(cuerpo) > 4096:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/inicio", cuerpo, {**auth, "Content-Type": "application/json"}, 25)
            if ruta == "/app/proyectos":              # Proyectos: una carpeta de Drive y qué hacer con ella (lo hace tu PC o tu Mac)
                if len(cuerpo) > 30 * 1048576:         # (las fotos de referencia van aquí; los videos van por pedazos)
                    return self._json({"error": "Muy grande: sube los archivos grandes como archivos del proyecto"}, 413)
                return self._reenviar(PUENTE + "/cel/proyectos", cuerpo, {**auth, "Content-Type": "application/json"}, 150)
            if ruta == "/app/proyectos/pedazo":       # un pedazo (8 MB) de un archivo grande: sin límite de tamaño
                if len(cuerpo) > 8 * 1048576:
                    return self._json({"ok": False, "error": "Pedazo de más de 8 MB"}, 413)
                return self._reenviar(PUENTE + "/cel/proyectos/pedazo?" + (urlparse(self.path).query or ""), cuerpo,
                                      {**auth, "Content-Type": "application/octet-stream"}, 180)
            if ruta == "/app/pantalla":               # Tu PC: ver tu pantalla y manejar el mouse y el teclado
                if len(cuerpo) > 65536:                # «Pegar» puede traer un texto largo copiado en el cel
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/pantalla", cuerpo, {**auth, "Content-Type": "application/json"}, 25)
            if ruta == "/app/encontrar":              # que el Pin se haga notar para encontrarlo
                return self._reenviar(PUENTE + "/cel/encontrar", b"{}", {**auth, "Content-Type": "application/json"}, 20)
            if ruta in ("/app/pin/conectar_wifi", "/app/pin/actualizar"):   # el Pin a otro Wi-Fi / su firmware nuevo
                pasar = cuerpo if 0 < len(cuerpo) <= 256 else b"{}"
                return self._reenviar(PUENTE + "/cel/" + ruta[len("/app/"):], pasar, {**auth, "Content-Type": "application/json"}, 40)
            if ruta == "/app/pin/codigo":             # conectar un Pin nuevo: el código
                # {"modo": "nube"}: conectarlo por el túnel de la nube aunque tu PC esté prendida
                try:
                    pide = _objeto(cuerpo) if 0 < len(cuerpo) <= 512 else {}
                except ValueError:
                    pide = {}
                r = self._reenviar_json(PUENTE + "/cel/pin/codigo", pide, 20)
                if isinstance(r, dict) and r.get("ok") and r.get("modo") == "nube" and r.get("codigo") and nombre_para_el_pin():
                    # para pegarlo en la página del Pin: con el nombre de esta nube el Pin la encuentra solo
                    r["pegar"] = f"{nombre_para_el_pin()}-{r['codigo']}"
                return self._json(r if isinstance(r, dict) else {"ok": False, "error": "Ónix contestó algo raro"})
            if ruta == "/app/pin/vinculo":            # cómo va
                return self._reenviar(PUENTE + "/cel/pin/vinculo", b"{}", {**auth, "Content-Type": "application/json"}, 20)
            if ruta == "/app/pin/registrar":          # con tu PC apagada: la llave pública que el Pin le dio a la app
                if len(cuerpo) > 2048:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/pin/registrar", cuerpo, {**auth, "Content-Type": "application/json"}, 30)
            if ruta == "/app/pin/confirmar":          # «sí, dice lo mismo»: el Pin deja de enseñar su huella
                return self._reenviar(PUENTE + "/cel/pin/confirmar", b"{}", {**auth, "Content-Type": "application/json"}, 20)
            if ruta == "/app/pin/rechazar":           # «la huella no es la de mi Pin»: tu PC suelta esa llave y la quita
                if len(cuerpo) > 512:
                    return self._json({"error": "Muy largo"}, 413)
                return self._reenviar(PUENTE + "/cel/pin/rechazar", cuerpo, {**auth, "Content-Type": "application/json"}, 40)
            if partes[0] == "app" and len(partes) == 3 and partes[1] == "walkie" and partes[2] in _WALKIE_RUTAS_POST:
                return self._walkie(partes[2], cuerpo)
            if accion_g:                              # Grupos del Walkie: al hub con la cuenta de esta Ónix
                return self._walkie("grupos/" + accion_g, cuerpo)
            if ruta == "/app/archivo":                # una foto o archivo del + del chat (con lo que le pides, si escribiste)
                if len(cuerpo) > 50 * 1048576:
                    return self._json({"error": "Pesa más de 50 MB"}, 413)
                return self._reenviar(PUENTE + "/cel/archivo?" + (urlparse(self.path).query or ""), cuerpo,
                                      {**auth, "Content-Type": self.headers.get("Content-Type") or "application/octet-stream"}, 180)
            if ruta == "/app/buzon/borrar":           # quitar algo del buzón «Te mandé»
                try:
                    bid = str(_objeto(cuerpo).get("id") or "")
                except ValueError:
                    bid = ""
                ruta_b, _ = buzon_ruta(bid)
                if ruta_b:
                    import shutil
                    shutil.rmtree(ruta_b.parent, ignore_errors=True)
                return self._json({"ok": True, "buzon": buzon_lista()})
            if ruta == "/app/grabacion":              # una clase o nota de voz que subes desde la app
                q = parse_qs(urlparse(self.path).query)
                nombre = (q.get("nombre") or [""])[0][:80]
                grupo = (q.get("grupo") or [""])[0]
                if grupo:                             # varias tomas de la misma grabación: se juntan en una
                    try:
                        parte, de = int((q.get("parte") or ["-1"])[0]), int((q.get("de") or ["0"])[0])
                    except ValueError:
                        parte, de = -1, 0
                    if not re.fullmatch(r"[a-f0-9]{12}", grupo) or not (2 <= de <= 20) or not (0 <= parte < de):
                        return self._json({"error": "Tomas raras, intenta otra vez"}, 400)
                    tid = guardar_toma(grupo, parte, de, nombre, cuerpo, self.headers.get("Content-Type") or "audio/mp4")
                    if not tid:
                        return self._json({"parte": parte, "ok": True})
                    return self._json({"trabajo": tid, "texto": "Ya llegaron todas, las estoy juntando"})
                tid = nuevo_trabajo(nombre, cuerpo, self.headers.get("Content-Type") or "audio/mp4")
                # se contesta en cuanto llega (la app ya sabe cuál es su fila) y se le pasa a Ónix en segundo plano
                threading.Thread(target=mandar_a_procesar, args=(tid,), daemon=True).start()
                return self._json({"trabajo": tid, "texto": "Ya llegó, la estoy procesando"})
            if ruta == "/app/reintentar":             # una que falló: se vuelve a mandar el mismo audio
                try:
                    tid = str(_objeto(cuerpo).get("id") or "")
                except ValueError:
                    tid = ""
                if not re_trabajo(tid):
                    return self._json({"error": "Esa grabación no aparece"}, 404)
                if not (SUBIDAS / tid).exists():
                    return self._json({"error": "Ese audio ya no está (se guarda 2 días). Súbelo otra vez."}, 410)
                poner_trabajo(tid, etapa="recibido", pct=30, error=None, etapa_fallo=None)
                threading.Thread(target=mandar_a_procesar, args=(tid,), daemon=True).start()
                return self._json({"trabajo": tid, "texto": "La vuelvo a procesar"})
            if ruta == "/app/retranscribir":          # «Volver a transcribir» una grabación que ya estaba hecha
                try:
                    gid = str(_objeto(cuerpo).get("id") or "")
                    v = volver_a_transcribir(gid)
                except ValueError:
                    return self._json({"error": "json"}, 400)
                except RuntimeError as e:
                    return self._json({"error": str(e)}, 404)
                return self._json({"trabajo": v.get("id"), "texto": "La estoy transcribiendo otra vez"})
            if partes[0] == "api":
                return self._reenviar(BIBLIOTECA + ruta, cuerpo, {"X-Onix": "1", "Content-Type": "application/json"},
                                      300 if ruta.endswith("/rehacer") else 120)   # rehacer las notas tarda
            return self._json({"error": "no existe"}, 404)
        if not self._token_ok():
            return
        if ruta == "/api/tunel/respuesta":          # tu PC contesta lo que le pidió la app (pantalla, ajustes...)
            largo = self._largo(tope_de(ruta))
            if largo > 90_000_000:
                return self._json({"error": "muy grande"}, 413)
            return self._reenviar(PUENTE + "/cel/tunel/respuesta", self.rfile.read(largo) if largo else b"{}",
                                  {"Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json"}, 30)
        if ruta == "/api/grabacion":                # un audio de tu PC para resumir: lo hace tu Mac o, si no está, la nube
            largo = self._largo(tope_de(ruta))
            if not largo or largo > 600_000_000:
                return self._json({"error": "tamaño"}, 413)
            nombre = (parse_qs(urlparse(self.path).query).get("nombre") or [""])[0][:80]
            tid = nuevo_trabajo(nombre, self.rfile.read(largo), self.headers.get("Content-Type") or "audio/mp4")
            threading.Thread(target=mandar_a_procesar, args=(tid,), daemon=True).start()
            return self._json({"ok": True, "trabajo": tid})
        if ruta == "/api/buzon":                    # algo que Ónix te manda al cel: al buzón «Te mandé» de la app
            largo = self._largo(tope_de(ruta))
            if not largo or largo > BUZON_MAX:
                return self._json({"error": "Pesa más de 50 MB" if largo else "Vacío"}, 413)
            q = parse_qs(urlparse(self.path).query)
            bid = buzon_guardar((q.get("nombre") or [""])[0], (q.get("nota") or [""])[0], self.rfile.read(largo))
            return self._json({"ok": True, "id": bid})
        if ruta == "/api/grabaciones/subir":        # una grabación ya procesada en tu Mac o en una PC (tar.gz)
            largo = self._largo(tope_de(ruta))
            if not largo or largo > 600_000_000:
                return self._json({"error": "tamaño"}, 413)
            q = parse_qs(urlparse(self.path).query)
            return self._reenviar(PUENTE + "/cel/grabaciones/subir?nombre=" + quote((q.get("nombre") or [""])[0][:200], safe=""),
                                  self.rfile.read(largo), {"Authorization": f"Bearer {CFG['token']}",
                                                           "Content-Type": "application/gzip"}, 300)
        if len(partes) == 3 and partes[:2] == ["api", "walkie"] and partes[2] in _WALKIE_RUTAS_POST:
            largo = self._largo(tope_de(ruta))
            if largo > 6 * 1024 * 1024:
                return self._json({"error": "Muy largo: máximo un minuto"}, 413)
            return self._walkie(partes[2], self.rfile.read(largo) if largo else b"")
        largo = self._largo(tope_de(ruta))
        if largo > 5_000_000:
            return self._json({"error": "muy grande"}, 413)
        try:
            cuerpo = _objeto(self.rfile.read(largo))
        except ValueError:
            return self._json({"error": "json"}, 400)
        if ruta == "/api/eventos":
            n = guardar_eventos(cuerpo.get("eventos") or [])
            return self._json({"ok": True, "guardados": n})
        if ruta == "/api/compartido":               # lo que la PC y la nube deben saber las dos (avisos ya mandados)
            clave = str(cuerpo.get("clave") or "")[:80]
            if clave.startswith(_RESERVADAS) and getattr(self, "compu_auth", None):
                return self._json({"error": "token"}, 403)
            texto = json.dumps(cuerpo.get("valor"))
            # antes se cortaba a 200 KB y quedaba un JSON roto que ya nadie podía leer (vida:v1 crece con los meses):
            # mejor no guardarlo y decirlo
            if len(texto) > 2_000_000:
                return self._json({"error": "muy grande", "bytes": len(texto)}, 413)
            with _candado, con() as c:
                c.execute("INSERT OR REPLACE INTO compartido VALUES (?, ?, ?)", (clave, time.time(), texto))
            if clave.startswith("trabajo:"):          # una que se volvió a transcribir y ya quedó: la anterior se va
                threading.Thread(target=reemplazar_si_toca, args=(cuerpo.get("valor"),), daemon=True).start()
            return self._json({"ok": True})
        if ruta == "/api/compu":                    # tus compus: quién es cada una y quién atiende (nucleo/compus.py)
            if not isinstance(cuerpo, dict):
                return self._json({"error": "json"}, 400)
            if getattr(self, "compu_auth", None):         # con su token, solo por sí misma
                cuerpo = {**cuerpo, "id": self.compu_auth}
            r = registrar_compu(cuerpo)
            return self._json(r, 400 if r.get("error") else 200)
        if ruta == "/api/clave_pc":                 # las llaves de Pushover que pegaste en la ventana de Ajustes de tu
            claves = cuerpo.get("claves") if isinstance(cuerpo.get("claves"), dict) else {}   # compu: también aquí
            res = {"ok": True}
            for k in ("pushover_usuario", "pushover_token"):
                if k in claves:
                    r = self._reenviar_json(PUENTE + "/cel/clave", {"clave": k, "valor": str(claves[k])[:80], "_de_la_pc": True})
                    if isinstance(r, dict) and r.get("ok") is False:
                        res = {"ok": False, "error": r.get("error") or "No la aceptó"}
            return self._json(res)
        if ruta == "/api/ajustes_pc":               # tu Mac cambió un ajuste (su ventana, la isla o por voz): si es más
            aj = cuerpo.get("ajustes") if isinstance(cuerpo.get("ajustes"), dict) else {}     # nuevo, la nube lo toma
            ti = cuerpo.get("tiempos") if isinstance(cuerpo.get("tiempos"), dict) else {}
            if len(aj) > 40:
                return self._json({"ok": False, "error": "Demasiados"}, 400)
            return self._json(self._reenviar_json(PUENTE + "/cel/ajustes", {"ajustes": aj, "tiempos": ti, "_de_compu": True})
                              or {"ok": False})
        if ruta == "/api/latido":
            guardar_latido(cuerpo)
            return self._json({"ok": True, "ahora": time.time(), "plan": _plan_para_compus()})
        if ruta == "/api/privado":                  # modo privado o sin filtros de la PC: la nube le habla a Venice
            if not self._segura():
                return self._json({"error": "solo por https"}, 403)
            if not privado_cupo(str(getattr(self, "compu_auth", None) or "nube")):
                log.warning("Modo privado: tope del día alcanzado")
                return self._json({"error": "El modo privado llegó a su tope de hoy. Mañana vuelve a estar."}, 429)
            r, codigo = privado_venice(cuerpo)
            return self._json(r, codigo)
        if ruta == "/api/llave_gamz":               # la compu de un cliente: con qué llave de la API piensa (la de GAMZ)
            # solo a una compu vinculada (su token) o al token de esta nube, y solo por https. En la nube de Alex no hay
            # ONIX_LLAVE_GAMZ: contesta vacío y su compu sigue con su cuenta
            if not self._segura():
                return self._json({"error": "solo por https"}, 403)
            return self._json({"llave": (os.environ.get("ONIX_LLAVE_GAMZ") or "").strip()})
        if ruta == "/api/push":                     # un aviso al teléfono: {"titulo", "texto", "id", "alarma", "tema"}
            p = _push()
            if not p or not isinstance(cuerpo, dict):
                return self._json({"ok": False, "mandadas": 0, "error": "sin avisos del teléfono"})
            carga = {k: cuerpo.get(k) for k in ("titulo", "texto", "id", "alarma", "tema", "insistir", "abrir") if k in cuerpo}
            carga["titulo"] = str(carga.get("titulo") or "Ónix")[:80]
            carga["texto"] = str(carga.get("texto") or "")[:500]
            n = p.mandar(carga, ttl=int(cuerpo.get("ttl") or 1800), urgencia="high" if carga.get("alarma") else "normal")
            return self._json({"ok": n > 0, "mandadas": n, "telefonos": p.cuantas()})
        if ruta == "/api/pin/wg":                   # tu PC da de alta en el túnel a un Pin que se conectó en tu Wi-Fi
            if not isinstance(cuerpo, dict):
                return self._json({"error": "json"}, 400)
            d = {k: cuerpo.get(k) for k in ("id", "wg_pub", "vinculando", "accion")}   # solo eso pasa (cosas públicas)
            return self._reenviar(PUENTE + "/cel/pin/wg", json.dumps(d).encode(),
                                  {"Authorization": f"Bearer {CFG['token']}", "Content-Type": "application/json"}, 30)
        self._json({"error": "no existe"}, 404)

    def _do_GET(self):
        u = urlparse(self.path)
        if u.path == "/salud":
            return self._json({"ok": True})
        if u.path == "/.well-known/apple-app-site-association" and SR.atender_publico(self, _S(), u.path, "GET"):
            return
        if u.path == "/entrar/entrega" and EN.atender(self, _S(), u.path, "GET", SA, enviar_codigo):   # volvió de Google
            return
        if u.path == "/entrar":                       # viene del portal con su cuenta (la entrada firmada) o quiere la pantalla
            sesion = (parse_qs(u.query).get("sesion") or [""])[0]
            # venía de onixpin.com/instalar: la app abre el instalador en cuanto entres (la lee y la borra)
            ir = [("Set-Cookie", "onix_ir=instalar; Path=/; Max-Age=900; SameSite=Lax")] \
                if (parse_qs(u.query).get("ir") or [""])[0] == "instalar" else []
            if sesion and sesion_del_portal_ok(sesion):
                segura = "; Secure" if (self.headers.get("X-Forwarded-Proto") == "https" or self.headers.get("Tailscale-Funnel-Request")
                                        or self.headers.get("CF-Connecting-IP")) else ""
                self.send_response(303)
                self.send_header("Location", "/")
                for k, v in ir:
                    self.send_header(k, v)
                self._poner_galleta()
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if sesion:
                return self._html(pagina_entrar("Ese link ya no sirve. Entra otra vez."), 401)
            pase = (parse_qs(u.query).get("paso") or [""])[0]
            portal_url = (CFG.get("portal_url") or "").rstrip("/")
            if not pase and portal_url and EN.es_dueno(CFG) and self.headers.get("CF-Connecting-IP"):
                # el dueño por internet (alex.onixpin.com): entra en onixpin.com con su contraseña de siempre y de ahí
                # el segundo paso. Aquí le pedía la contraseña vieja del panel (la que no se sabe). Por Tailscale sigue
                # la del panel, por si el portal no contesta
                self.send_response(303)
                self.send_header("Location", portal_url + ("/instalar" if ir else "/entrar"))
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if pase:                                    # el dueño ya probó quién es en el portal: solo el segundo paso
                dato = paso_del_portal(pase)
                if not dato:
                    return self._html(pagina_entrar("Ese link ya no sirve. Entra otra vez."), 401)
                cod, j = SA.al_portal(CFG, "/api/llave/factores", {}, firmado=True, ip=self._ip(), espera=8)
                g = EN.nuevo_paso(dato[0], {"totp": bool(j.get("totp"))} if cod == 200 else {}, via=dato[1])
                que = EN.empezar(g, CFG, enviar_codigo)
                if not que:
                    return self._html(pagina_entrar("Algo falló. Inténtalo otra vez."), 500)
                return self._html(pagina_entrar(paso=que), 200, extra=[("Set-Cookie", EN.galleta_set(g))] + ir)
            vencio = (parse_qs(u.query).get("vencio") or [""])[0] == "1"
            return self._html(pagina_entrar("Se acabó el tiempo para confirmar. Entra otra vez." if vencio else ""), 200, extra=ir)
        descargas = Path(os.environ.get("ONIX_DESCARGAS") or AQUI / "descargas")
        if u.path == "/descargar/hay":                # la app y las PC de clientes: qué hay para bajar
            return self._json({"hay": (descargas / "OnixSetup.exe").is_file(),
                               "actualizacion": _version_zip(descargas / "onix-actualizacion.zip")})
        if u.path == "/descargar/onix-actualizacion.zip":   # la versión nueva para las PC (solo código, nada tuyo)
            ruta = descargas / "onix-actualizacion.zip"
            if not ruta.is_file():
                return self._json({"error": "no hay"}, 404)
            datos = ruta.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path == "/descargar/onix-actualizacion.zip.firma":   # la firma Ed25519 de Alex (la PC la revisa)
            ruta = descargas / "onix-actualizacion.zip.firma"
            if not ruta.is_file():
                return self._json({"error": "no hay"}, 404)
            datos = ruta.read_bytes()[:64 * 1024]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path == "/descargar/mac.sh":             # Ónix en una Mac: curl -fsSL <tu dirección>/descargar/mac.sh | bash -s <código>
            base = url_publica(self.headers) or ("https://" + (self.headers.get("Host") or ""))
            if not re.fullmatch(r"https?://[A-Za-z0-9.\-:]+", base):
                return self._json({"error": "dirección rara"}, 400)
            datos = GUION_MAC.replace("__BASE__", base).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if re.fullmatch(r"/descargar/Instalar_Onix(_\d{6}_[0-9a-f]{6,200})?\.zip", u.path):
            # Ónix para Mac con un botón: un .zip con «Instalar Ónix.command» (doble clic y abre la Terminal). Va en .zip
            # porque así conserva el permiso de ejecutar (un .command suelto llega sin él y la Mac no lo deja abrir).
            # Con _código_dirección ya viene conectado, igual que el .exe: solo si el código está vivo y es de ESTA nube
            base = url_publica(self.headers) or ("https://" + (self.headers.get("Host") or ""))
            if not re.fullmatch(r"https?://[A-Za-z0-9.\-:]+", base):
                return self._json({"error": "dirección rara"}, 400)
            codigo_mac = ""
            if "_" in u.path[len("/descargar/Instalar_Onix"):]:
                _, codigo_mac, hexa = u.path[len("/descargar/"):-4].rsplit("_", 2)
                if not _igual(hexa, base.split("://", 1)[-1].encode().hex()) or not descarga_con_codigo(codigo_mac, self._ip()):
                    codigo_mac = ""                    # caducado, ya bajado o de otra nube: el instalador lo pregunta
            datos = zip_instalador_mac(base, codigo_mac)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="Instalar-Onix-Mac.zip"')
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path == "/descargar/actualizar.py":      # en la PC, con el Python de Ónix (sin PowerShell: McAfee lo bloquea)
            base = url_publica(self.headers) or ("http://" + (self.headers.get("Host") or ""))
            if not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]+", base):   # va dentro de código Python: nada de comillas
                return self._json({"error": "dirección rara"}, 400)
            guion = ("import os, sys, zipfile, tempfile, runpy, urllib.request\n"
                     "zip_ = os.path.join(os.environ['LOCALAPPDATA'], 'onix-actualizacion.zip')\n"
                     "print('Bajando la version nueva de Onix...', flush=True)\n"
                     f"urllib.request.urlretrieve('{base}/descargar/onix-actualizacion.zip?t={int(time.time())}', zip_)\n"
                     "z = zipfile.ZipFile(zip_)\n"
                     "n = [x for x in z.namelist() if x.endswith('onix/aplicar_actualizacion.py')][0]\n"
                     "d = tempfile.mkdtemp()\n"
                     "p = os.path.join(d, 'aplicar_actualizacion.py')\n"
                     "open(p, 'wb').write(z.read(n)); z.close()\n"
                     "print('Instalando (Onix se cierra y se vuelve a abrir)...', flush=True)\n"
                     "sys.argv = [p, '--zip', zip_]\n"
                     "runpy.run_path(p, run_name='__main__')\n")
            datos = guion.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path == "/descargar/actualizar.ps1":     # en la PC: irm <tu dirección>/descargar/actualizar.ps1 | iex
            base = url_publica(self.headers) or ("http://" + (self.headers.get("Host") or ""))
            if not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]+", base):   # va dentro de PowerShell: nada de comillas
                return self._json({"error": "dirección rara"}, 400)
            guion = ("$ErrorActionPreference='Stop'\n"
                     "$ProgressPreference='SilentlyContinue'\n"      # con la barra, PowerShell 5 baja lentísimo
                     "$zip=Join-Path $env:LOCALAPPDATA 'onix-actualizacion.zip'\n"
                     f"Write-Host 'Bajando la version nueva de Onix...'\n"
                     f"Invoke-WebRequest '{base}/descargar/onix-actualizacion.zip?t={int(time.time())}' -OutFile $zip -UseBasicParsing\n"
                     "$tmp=Join-Path $env:TEMP ('onix-boot-'+[guid]::NewGuid().ToString('N').Substring(0,8))\n"
                     "Expand-Archive $zip $tmp -Force\n"
                     "Write-Host 'Instalando (Onix se cierra y se vuelve a abrir)...'\n"
                     "& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $tmp 'onix\\aplicar_actualizacion.ps1') -Zip $zip\n"
                     "$fin = $LASTEXITCODE\n"
                     "Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue\n"
                     "if ($fin -ne 0) { Write-Host 'No se instalo: revisa el mensaje de arriba.' -ForegroundColor Red; return }\n"
                     "Write-Host 'Listo: Onix se esta reiniciando con la version nueva (tarda uno o dos minutos).' -ForegroundColor Green\n")
            datos = guion.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path in ("/descargar", "/descargar/OnixSetup.exe") or re.fullmatch(r"/descargar/OnixSetup_\d{6}_[0-9a-f]{6,200}\.exe", u.path):
            # el instalador de la PC (no trae nada tuyo). Con _código_dirección en el nombre ya viene conectado: el
            # instalador lee su propio nombre (instalador/onix.iss) y la PC se conecta sola
            nombre_exe = u.path.rsplit("/", 1)[-1] if "_" in u.path else "OnixSetup.exe"
            if "_" in nombre_exe:
                # Solo se arma el nombre «ya conectado» si el código está vivo y la dirección es la de ESTA nube.
                # Antes servía cualquier dirección: un link del dominio real dejaba la PC de otro conectada a la nube
                # que el atacante quisiera.
                _, codigo_exe, hexa = nombre_exe[:-4].split("_", 2)
                base = url_publica(self.headers) or ("http://" + (self.headers.get("Host") or ""))
                propia = base.split("://", 1)[-1].encode().hex()
                if not _igual(hexa, propia) or not descarga_con_codigo(codigo_exe, self._ip()):
                    nombre_exe = "OnixSetup.exe"       # caducado, ya bajado o de otra nube: el instalador lo pregunta
            ruta = Path(os.environ.get("ONIX_DESCARGAS") or AQUI / "descargas") / "OnixSetup.exe"
            if not ruta.is_file():
                return self._html("<!doctype html><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
                                  "<body style='font:17px system-ui;padding:24px;max-width:34em'>Todavía no hay instalador "
                                  "para PC aquí. Tu asistente funciona completo desde el cel mientras tanto.</body>", 404)
            instalador = ruta.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.microsoft.portable-executable")
            self.send_header("Content-Disposition", f'attachment; filename="{nombre_exe}"')
            self.send_header("Content-Length", str(len(instalador)))
            self.end_headers()
            self.wfile.write(instalador)
            return
        if u.path.startswith("/mcp/") or u.path == "/api/mcp":   # el conector solo contesta por POST (sin SSE)
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if u.path == "/sw.js":                         # el service worker de la app (solo para los avisos del teléfono)
            p = _push()
            cuerpo = (p.SW if p else "// sin avisos del teléfono\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        if u.path in ("/icono-180.png", "/icono-192.png", "/icono-512.png", "/apple-touch-icon.png", "/manifest.webmanifest"):
            cuerpo = MANIFIESTO if u.path.endswith("webmanifest") else \
                ICONOS[512 if "512" in u.path else 192 if "192" in u.path else 180]
            self.send_response(200)
            self.send_header("Content-Type", "application/manifest+json" if u.path.endswith("webmanifest") else "image/png")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-cache")      # que el cel tome el ícono nuevo cuando cambie
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        if u.path == "/api/compartido":
            if not self._token_ok():
                return
            clave = (parse_qs(u.query).get("clave") or [""])[0][:80]
            if clave.startswith(_RESERVADAS) and getattr(self, "compu_auth", None):
                return self._json({"error": "token"}, 403)
            with _candado, con() as c:
                r = c.execute("SELECT valor FROM compartido WHERE clave = ?", (clave,)).fetchone()
            try:
                valor = json.loads(r["valor"]) if r else None
            except ValueError:                     # uno viejo que se guardó cortado: como si no hubiera
                valor = None
            return self._json({"valor": valor})
        if u.path == "/api/tunel/esperar":          # tu PC pregunta si la app le quiere pedir algo (espera hasta 25 s)
            if not self._token_ok():
                return
            consulta = ("compu=" + self.compu_auth) if getattr(self, "compu_auth", None) else (u.query or "")
            return self._reenviar(PUENTE + "/cel/tunel/esperar?" + consulta, None, {"Authorization": f"Bearer {CFG['token']}"}, 40)
        if u.path == "/api/foto_pc":                # tu PC recién conectada: lo que ya pusiste en la app (con su token)
            if not self._token_ok():
                return
            return self._reenviar(PUENTE + "/cel/foto_pc", None, {"Authorization": f"Bearer {CFG['token']}"}, 30)
        if u.path == "/api/pendientes_pc":          # lo que cambiaste en la app y tu PC no ha recibido (ella pregunta)
            if not self._token_ok():
                return
            p = Path.home() / ".onix" / "pendientes_pc.json"
            cola = []
            with _candado:
                if p.exists():
                    t = p.with_name("pendientes_pc.tomados")
                    try:
                        os.replace(p, t)
                        cola = json.loads(t.read_text(encoding="utf-8") or "[]")
                        t.unlink()
                    except (OSError, ValueError) as e:
                        log.warning("Pendientes de la PC: %s", e)
            return self._json(cola if isinstance(cola, list) else [])
        if u.path == "/api/pc":                     # Ónix en la nube pregunta si tu PC está prendida
            if not self._token_ok():
                return
            with _candado, con() as c:
                r = c.execute("SELECT t, datos FROM latidos WHERE dispositivo = 'pc'").fetchone()
                r2 = c.execute("SELECT t, datos FROM latidos WHERE dispositivo = 'segunda'").fetchone()
                lista = compus_para_api(c)
            hace = time.time() - r["t"] if r else None
            d1 = _json_o_vacio(r["datos"]) if r else {}
            d2 = _json_o_vacio(r2["datos"]) if r2 else {}
            hace2 = time.time() - r2["t"] if r2 else None
            return self._json({"en_linea": hace is not None and hace < 60, "hace": hace, "ts_ip": d1.get("ts_ip"),
                               "relevo": bool(d1.get("relevo")),        # late la Mac en lugar de tu PC
                               "equipo": d1.get("equipo"), "pin_cerca": bool(d1.get("pin_cerca")),
                               "nombre": d1.get("nombre"), "compu_id": d1.get("compu_id"),
                               "segunda": {"en_linea": hace2 is not None and hace2 < 60, "hace": hace2,
                                           "ts_ip": d2.get("ts_ip"), "equipo": d2.get("equipo"),
                                           "pin_cerca": bool(d2.get("pin_cerca"))}, **lista})
        partes_w = u.path.strip("/").split("/")
        accion_g = _accion_grupos(partes_w, "GET")
        if accion_g:                                # Grupos del Walkie: lista, bandeja, avisos y blob/<id>
            if not (self._token_ok() if partes_w[0] == "api" else self._panel_ok()):
                return
            # la galleta (Lax) también viaja si otra página te manda aquí: los GET piden lo mismo que los POST, la
            # cabecera de la app y que vengan de esta misma página (hallazgo del auditor)
            if partes_w[0] == "app" and (not self._misma_pagina() or self.headers.get("X-Onix") != "1"):
                return self._json({"error": "solo desde la app"}, 403)
            return self._walkie("grupos/" + accion_g)
        if len(partes_w) >= 3 and partes_w[1] == "walkie" and partes_w[2] in _WALKIE_RUTAS_GET and partes_w[0] in ("api", "app"):
            if not (self._token_ok() if partes_w[0] == "api" else self._panel_ok()):
                return
            return self._walkie("/".join(partes_w[2:]))
        if u.path == "/api/widget":                 # el widget del iPhone, con su propia clave (solo lee)
            dado = self.headers.get("X-Widget") or ""
            if not (dado and _igual(dado, CFG["clave_widget"])):
                return self._json({"error": "clave del widget equivocada"}, 401)
            return self._json(widget_datos())
        if not self._panel_ok():
            return
        if u.path == "/api/widget/script":          # desde la app ya con sesión: el código para pegar en Scriptable
            plantilla = (AQUI / "widget_scriptable.js").read_text(encoding="utf-8")
            # la misma dirección por la que abriste la app (un cliente entra por https de Tailscale: así se respeta)
            esquema = "https" if (self.headers.get("X-Forwarded-Proto") or "").lower() == "https" else "http"
            base = esquema + "://" + (self.headers.get("Host") or f"127.0.0.1:{CFG['puerto']}")
            if not re.fullmatch(r"https?://[A-Za-z0-9.\-:\[\]]+", base):   # va dentro de JavaScript
                return self._json({"error": "dirección rara"}, 400)
            import getpass
            cliente = getpass.getuser().startswith("onix-")   # un cliente no tiene el Atajo de iCloud: el widget abre la app
            cuerpo = (plantilla.replace("__URL__", base).replace("__CLAVE__", CFG["clave_widget"])
                      .replace("__HABLAR__", base if cliente else "shortcuts://run-shortcut?name=%C3%93nix")).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        if u.path == "/app/voz_muestra":              # cómo suena una voz (la hace la Ónix de este servidor)
            return self._reenviar(PUENTE + "/cel/voz_muestra?" + u.query, None, {"Authorization": f"Bearer {CFG['token']}"}, 40)
        if u.path == "/app/push/clave":               # la clave pública para suscribir este teléfono (y cuántos hay)
            p = _push()
            if not p:
                return self._json({"activo": False})
            return self._json({"activo": True, "clave": p.clave_publica(), "telefonos": p.cuantas()})
        m_v = re.fullmatch(r"/app/proyectos/video/([A-Za-z0-9_-]{1,20})/([A-Za-z0-9_-]{1,20})", u.path)
        if m_v:                                       # Proyectos: ver el resultado en la app (con Range, sin guardarlo aquí)
            return self._video_proyecto(m_v.group(1), m_v.group(2), parse_qs(u.query))
        if u.path == "/app/buzon":                    # lo que Ónix te mandó (7 días)
            return self._json({"buzon": buzon_lista(), "dias": BUZON_DIAS})
        if u.path.startswith("/app/buzon/"):          # bajar o ver uno
            ruta_b, meta = buzon_ruta(u.path.rsplit("/", 1)[-1])
            if not ruta_b or not ruta_b.exists():
                return self._json({"error": "Ya no está (se borran a los 7 días)"}, 404)
            import mimetypes
            from urllib.parse import quote as _q
            tipo = mimetypes.guess_type(meta["nombre"])[0] or "application/octet-stream"
            datos = ruta_b.read_bytes()
            # solo se ven dentro de la app fotos, video, audio, PDF y texto plano; lo demás se baja como archivo (un
            # .atom/.xsl/.svg con script corría con tu sesión de la app)
            seguro = tipo.split("/")[0] in ("image", "video", "audio") and tipo != "image/svg+xml" \
                or tipo in ("application/pdf", "text/plain")
            bajar = "attachment" if ("bajar=1" in (u.query or "") or not seguro) else "inline"
            if not seguro:
                tipo = "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Disposition", f"{bajar}; filename*=UTF-8''{_q(meta['nombre'])}")
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("X-Content-Type-Options", "nosniff")
            if tipo != "application/pdf":
                self.send_header("Content-Security-Policy", "sandbox")   # nada de lo que mande Ónix corre como la app
            self.end_headers()
            self.wfile.write(datos)
            return
        if u.path == "/app/conector":                 # la dirección para claude.ai y si tu PC ya está conectada
            return self._json(self._conector())
        if u.path == "/app/trabajos":                 # cómo van las grabaciones que subiste (las de las últimas 12 h)
            return self._json({"trabajos": trabajos_recientes()})
        if u.path == "/app/caratulas":
            return self._reenviar(PUENTE + "/cel/caratulas", None, {"Authorization": f"Bearer {CFG['token']}"}, 25)
        if u.path == "/app/ajustes":                  # los ajustes viven en tu PC; si está apagada, los últimos que vi
            return self._ajustes_cel()
        if u.path == "/app/firma":                    # tu firma se guarda solo en tu PC: aquí nada más pasa
            return self._reenviar(PUENTE + "/cel/firma", None, {"Authorization": f"Bearer {CFG['token']}"}, 25)
        partes = u.path.strip("/").split("/")
        if partes[0] == "api" and len(partes) > 1 and partes[1] in _BIB_GET:   # grabaciones: a la biblioteca
            return self._reenviar(BIBLIOTECA + self.path)
        if u.path == "/app/red":                      # Mensajes: «Por Tor» si tu conexión con tu nube va por Tor (no se guarda)
            return self._json({"tor": por_tor(self.client_address[0], self.headers, self._por_onion())})
        if u.path == "/app/latidos":                  # solo cómo están tus compus y el Pin (rápido: al abrir la app)
            with _candado, con() as c:
                lat = {r["dispositivo"]: {"t": r["t"], **_json_o_vacio(r["datos"])} for r in c.execute("SELECT * FROM latidos")}
                n_compus = c.execute("SELECT COUNT(*) FROM compus").fetchone()[0]
            return self._json({"ahora": time.time(), "latidos": lat, "n_compus": n_compus})
        if u.path == "/app/compus":                   # App › Tus compus
            return self._json(compus_para_app())
        if u.path == "/api/datos":
            try:
                dias = max(1, min(90, int((parse_qs(u.query).get("dias") or ["7"])[0])))
            except ValueError:
                dias = 7
            return self._json(datos_panel(dias))
        if u.path in ("/", "/index.html", "/panel"):
            # la app pesa ~1 MB: antes se bajaba entera cada vez que la abrías (no-store, sin comprimir). Ahora va
            # comprimida (~400 KB) y el cel se la guarda: al abrirla solo pregunta «¿cambió?» y, si no, la abre de
            # su memoria al instante (304). Cuando actualizas la app, la etiqueta cambia y la baja nueva.
            es_panel = u.path == "/panel" or not APP.exists()
            _, etiqueta, crudo, comprimida = _pagina(PANEL if es_panel else APP)
            # la política va también en el 304: el navegador la toma de la respuesta que valida su copia
            self._csp = csp_panel(crudo, self.headers.get("Host") or "") if es_panel else _csp_de(APP, etiqueta, crudo)
            if etiqueta in (self.headers.get("If-None-Match") or ""):
                self.send_response(304)
                self.send_header("ETag", etiqueta)
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            gz = "gzip" in (self.headers.get("Accept-Encoding") or "")
            cuerpo = comprimida if gz else crudo
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if gz:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("ETag", etiqueta)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
            return
        self._json({"error": "no existe"}, 404)


def _hub_de_mi_cuenta(ruta, espera=40):
    """GET al hub del Walkie con la cuenta de esta Ónix (sin crearla: si nunca usó el Walkie, no hay nada que vigilar)."""
    import urllib.request
    w = CFG.get("walkie") or {}
    if not (w.get("id") and w.get("llave")):
        raise RuntimeError("sin cuenta del Walkie")
    req = urllib.request.Request(f"{WALKIE}/{ruta}", headers={"X-Walkie-Cuenta": w["id"], "X-Walkie-Llave": w["llave"]})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.loads(r.read())


def vigilar_mensajes():
    """Avisos del teléfono cuando te escriben en Mensajes o te llega una nota del Walkie (nube/avisos_mensajes.py)."""
    try:
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parent))
        import avisos_mensajes as AM
    except ImportError as e:
        log.warning("Avisos de Mensajes apagados: %s", e)
        return
    def pedir(ruta):
        if not (CFG.get("walkie") or {}).get("id"):
            time.sleep(60)
            raise RuntimeError("sin cuenta del Walkie")
        return _hub_de_mi_cuenta(ruta)
    AM.Vigia(pedir, _push).correr()


def _cerrar_datos():
    """Lo que escribe este servidor (la base con tus órdenes y respuestas, tus ajustes y contactos, los audios subidos)
    solo lo puede leer su usuario. En el mismo servidor viven las Ónix de los clientes, cada una con su usuario: antes
    estos archivos quedaban 644 y cualquiera de ellos los podía leer."""
    os.umask(0o077)
    for ruta in (DB, Path(str(DB) + "-wal"), Path(str(DB) + "-shm"), AQUI / "ajustes_cel.json", CONFIG):
        try:
            if ruta.exists() and ruta.stat().st_uid == os.getuid():
                os.chmod(ruta, 0o600)
        except OSError:
            pass
    try:
        if SUBIDAS.exists() and SUBIDAS.stat().st_uid == os.getuid():
            os.chmod(SUBIDAS, 0o700)
            for f in SUBIDAS.rglob("*"):
                os.chmod(f, 0o700 if f.is_dir() else 0o600)
    except OSError:
        pass


def main():
    _cerrar_datos()
    con().close()
    # Solo por dentro y por Tailscale (nube/escuchar.py): lo público entra por el túnel de Cloudflare a 127.0.0.1.
    # ONIX_HOST fijo (los clientes: 127.0.0.1) se respeta; ONIX_ESCUCHAR=todas regresa al 0.0.0.0 de antes.
    try:
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parent))
        import escuchar as ES
    except ImportError:                              # un panel copiado sin escuchar.py: como antes
        ES = None
    host = ES.principal() if ES else (os.environ.get("ONIX_HOST") or "0.0.0.0")
    srv = _ServidorLimitado((host, CFG["puerto"]), Manejador, maximo=400)
    if ES and ES.hace_falta_privada():
        ES.en_red_privada(lambda ip: _ServidorLimitado((ip, CFG["puerto"]), Manejador, maximo=400), "Nube")
    log.info("Ónix nube escuchando en %s:%s (dashboard en /)", host, CFG["puerto"])
    onion = int(os.environ.get("ONIX_ONION_PUERTO") or (ONION_PUERTO_FABRICA if CFG["puerto"] == 8780 else 0))
    if onion:                                        # el oído del .onion: solo por dentro, solo tus compus con token
        try:
            srv_onion = _ServidorLimitado(("127.0.0.1", onion), Manejador, maximo=100)
            srv_onion.daemon_threads = True
            _ONION_EN["puerto"] = onion
            threading.Thread(target=srv_onion.serve_forever, daemon=True, name="oido-onion").start()
            log.info("Tu .onion entra por 127.0.0.1:%s (solo tus compus, con su token)", onion)
        except OSError as e:
            log.warning("El oído del .onion (127.0.0.1:%s): %s", onion, e)
    threading.Thread(target=vigilar_mensajes, daemon=True, name="avisos-mensajes").start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
