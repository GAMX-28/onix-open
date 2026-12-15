"""El túnel cifrado entre el Pin y tu nube (WireGuard), para cuando tu PC está apagada o andas fuera de casa.

Cómo va (docs/pin-nube-wireguard.md):
  - En la nube, nube/instalar_wireguard.sh deja la interfaz wg-pin (10.77.0.1/24, UDP 51820) y escribe lo público del
    servidor en ~/.onix/wg.json. Por esa interfaz solo entra TCP 8766 a 10.77.0.1 (el puente del Pin), nada más.
  - Cada Pin hace sus llaves él mismo y solo manda la pública. Aquí se le aparta una IP (10.77.0.X/32) y una llave del
    túnel (un token solo para él) que únicamente sirve si la petición viene de SU IP del túnel. WireGuard ya garantiza
    que de esa IP solo puede llegar quien tiene la llave privada de ese Pin.
  - Lo que llega por el túnel solo puede pedir /pin/*: nunca /cel/* ni nada de la app.

Un Pin (o una llave nueva) solo entra al túnel con un código de la app de por medio. Dos maneras:
  - Con tu PC prendida: el Pin se vincula en tu Wi-Fi con el código y le manda su llave pública; tu PC amarra ese par
    (nombre, llave), le contesta al Pin al instante y lo da de alta en la nube en segundo plano por Tailscale (POST
    /api/pin/wg con la llave de la nube, igual que el latido). Después /pin/nube solo le contesta a ESE par: con el
    token de la casa no se puede meter otra llave, y tu PC nunca da de alta sola a un Pin que quitaste. La app enseña
    la huella de la llave que llegó y tú la comparas con la pantalla del Pin; si no es, tu PC la suelta y la nube la
    revoca (EnLaPC.rechazar, Tunel.revocar).
  - «Quitado» (tu PC y el Pin olvidan el túnel) solo si la llave está revocada. Si la nube simplemente no lo tiene
    (registro nuevo o perdido) contesta «no está» y tu PC lo vuelve a dar de alta (ese par se amarró con un código).
  - Con tu PC apagada: la app pide un código a la nube y se lo pasa al Pin por su red Onix-XXXX (con contraseña que
    sale en su pantalla) junto con lo público del servidor; el Pin contesta su llave pública, tú confirmas que la huella
    que enseña la app es la de la pantalla del Pin, la app se la pasa a la nube y el Pin entra por el túnel a
    /pin/vincular con el código. Por ahí solo recibe su llave del túnel (nunca el token de la casa). El código dura
    15 min, sirve una vez y muere a los 5 intentos malos.

Archivos:
  ~/.onix/wg.json         (nube) lo público del servidor: llave pública, IP:puerto pública y la red
  ~/.onix/wg_pines.json   (nube) los Pines dados de alta: id, llave pública, IP y la huella (sha256) de su llave del
                           túnel; la llave en sí no se guarda
  ~/.onix/pin/nube.json   (PC) el par amarrado de cada Pin y lo que contestó la nube, para dárselo cuando lo pida

Ninguna llave privada pasa por aquí: la del servidor se queda en /etc/wireguard y la de cada Pin, en el Pin.
"""
import base64
import binascii
import copy
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

from .nube_segura import _ip_tailscale, abrir, destino_seguro, url_segura  # noqa: F401  (por http, solo Tailscale)

try:
    import fcntl
except ImportError:                  # Windows (tu PC): ahí no se toca el registro de la nube
    fcntl = None

log = logging.getLogger("onix.pin.nube")

def _igual(a, b):
    """Comparación en tiempo constante que nunca revienta: con texto no ASCII (un token raro en una cabecera)
    hmac.compare_digest(str, str) lanzaba TypeError antes de revisar la llave."""
    a = a if isinstance(a, (bytes, bytearray)) else str(a if a is not None else "").encode("utf-8", "surrogatepass")
    b = b if isinstance(b, (bytes, bytearray)) else str(b if b is not None else "").encode("utf-8", "surrogatepass")
    return hmac.compare_digest(a, b)


RED = ipaddress.ip_network("10.77.0.0/24")
IP_NUBE = "10.77.0.1"
PUERTO_WG = 51820
INTERFAZ = "wg-pin"
AYUDANTE = "/usr/local/sbin/onix-wg-pin"     # lo instala nube/instalar_wireguard.sh (root, solo acepta llaves e IPs)
SESION_DURA = 15 * 60
SESION_INTENTOS = 5
SESION_RECHAZO = 30 * 60               # cuánto después de «listo» la app puede decir «no era mi Pin»
_RE_LLAVE = re.compile(r"^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw480]=$")
_RE_ID = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_RE_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,100}$")
_RE_RUTA = re.compile(r"^/pin/[A-Za-z0-9_.\-/]*$")


def _carpeta():
    return Path.home() / ".onix"


# ------------------------------------------------------------------ revisar lo que llega
def llave_valida(k):
    """Una llave pública de WireGuard: base64 de 32 bytes (44 caracteres, con un = al final)."""
    k = str(k or "").strip()
    if not _RE_LLAVE.match(k):
        return False
    try:
        crudo = base64.b64decode(k, validate=True)
    except (binascii.Error, ValueError):
        return False
    return len(crudo) == 32 and any(crudo)


def id_valido(pin_id):
    return bool(_RE_ID.match(str(pin_id or "")))


def token_valido(t):
    return bool(_RE_TOKEN.match(str(t or "")))


def _ip(x):
    try:
        a = ipaddress.ip_address(str(x or "").split("%")[0])
    except ValueError:
        return None
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return a


def ip_del_tunel(ip):
    """¿Es de la red del túnel (10.77.0.0/24)?"""
    a = _ip(ip)
    return bool(a and a.version == 4 and a in RED)


def ip_de_pin(ip):
    """Una IP que se le puede dar a un Pin: de 10.77.0.2 a 10.77.0.254."""
    a = _ip(ip)
    return bool(a and a.version == 4 and a in RED and a not in (RED.network_address, RED.broadcast_address)
                and str(a) != IP_NUBE)


def es_del_tunel(ip, local=""):
    """¿Esta petición llegó por el túnel? Solo en la nube: viene de 10.77.0.0/24 o entró por 10.77.0.1.
    En tu PC nunca (ahí no hay túnel, y una red de casa con esas IPs es una red de casa)."""
    if not os.environ.get("ONIX_NUBE"):
        return False
    return ip_del_tunel(ip) or ip_del_tunel(local)


def ruta_del_pin(ruta):
    """Por el túnel solo se piden cosas del Pin (/pin/...): nada de la app y nada raro en la ruta."""
    r = str(ruta or "").split("?", 1)[0]
    return bool(_RE_RUTA.match(r)) and ".." not in r and "//" not in r


def huella(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def huella_corta(pub):
    """Lo que enseñan la pantalla del Pin y la app para comparar a ojo la llave del Pin: los primeros 8 bytes del
    SHA-256 de la llave pública (los 32 bytes), en hexadecimal de 4 en 4, «A1B2 C3D4 E5F6 0718». Igual en el firmware
    (include/huella.h) y en la app (app_cel/src/huella.js). "" si la llave no es de 32 bytes."""
    try:
        crudo = base64.b64decode(str(pub or "").strip(), validate=True)
    except (binascii.Error, ValueError):
        return ""
    if len(crudo) != 32:
        return ""
    h = hashlib.sha256(crudo).digest()[:8].hex().upper()
    return " ".join(h[i:i + 4] for i in range(0, 16, 4))


def endpoint_valido(ep):
    """«IP:puerto» con una IPv4 de verdad (no la del túnel, ni la de la misma máquina)."""
    host, _, puerto = str(ep or "").rpartition(":")
    a = _ip(host)
    try:
        p = int(puerto)
    except ValueError:
        return False
    return bool(a and a.version == 4 and not a.is_loopback and not a.is_unspecified and not a.is_multicast
                and a not in RED and str(a) == host) and 0 < p < 65536


class NoEsta(LookupError):
    """Ese Pin no está en el registro de la nube, pero tampoco se quitó a propósito (registro nuevo o perdido): no se
    olvida nada; tu PC lo vuelve a dar de alta si ese par se amarró con un código."""
    def __init__(self, msg, id_ocupado=False):
        super().__init__(msg)
        self.id_ocupado = id_ocupado


def _escribir(ruta, datos, modo=0o600):
    """Guarda de un jalón (nunca queda un archivo a medias) y solo lo puede leer tu usuario."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(tmp, modo)
    except OSError:
        pass
    os.replace(tmp, ruta)


class _CandadoArchivo:
    """Un solo escritor a la vez: Ónix y el comando para quitar Pines pueden tocar el registro al mismo tiempo."""
    def __init__(self, ruta):
        self.ruta = ruta.with_name(ruta.name + ".lock")
        self.f = None

    def __enter__(self):
        if fcntl:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.f = open(self.ruta, "a")
            fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        if self.f:
            fcntl.flock(self.f, fcntl.LOCK_UN)
            self.f.close()
            self.f = None


def _ayudante_sudo(pares):
    """Le pasa al ayudante de root (nube/onix-wg-pin) la lista completa de Pines: solo llaves públicas e IPs."""
    entrada = "".join(f"{pub} {ip}\n" for pub, ip in pares)
    try:
        r = subprocess.run(["sudo", "-n", AYUDANTE, "sincronizar"], input=entrada, capture_output=True, text=True,
                           timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"No pude hablar con WireGuard ({e.__class__.__name__}). ¿Ya corriste instalar_wireguard.sh?")
    if r.returncode != 0:
        raise RuntimeError("WireGuard no aceptó la lista de Pines: " + ((r.stdout or "") + (r.stderr or "")).strip()[:200])


# ------------------------------------------------------------------ la nube
class Tunel:
    """El lado de la nube: el registro de Pines, la sesión para conectar uno con tu PC apagada y quién puede entrar."""

    def __init__(self, carpeta=None, ayudante=None, reloj=None):
        self.carpeta = Path(carpeta) if carpeta else _carpeta()
        self.ayudante = ayudante or _ayudante_sudo
        self.reloj = reloj or time.time
        self._candado = threading.RLock()          # escrituras y la sesión
        self._candado_cache = threading.Lock()     # solo para leer rápido en cada petición
        self._cache = (None, None)
        self._sesion = None
        self._vistos = {}

    @property
    def archivo_wg(self):
        return self.carpeta / "wg.json"

    @property
    def archivo_pines(self):
        return self.carpeta / "wg_pines.json"

    # ---- lo público del servidor (lo escribe instalar_wireguard.sh)
    def info(self):
        try:
            d = json.loads(self.archivo_wg.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict):
            return None
        ep, pub = str(d.get("endpoint") or ""), str(d.get("server_pub") or "")
        if not endpoint_valido(ep) or not llave_valida(pub):
            return None
        return {"endpoint": ep, "server_pub": pub, "ip_nube": IP_NUBE, "red": str(RED)}

    def disponible(self):
        return self.info() is not None

    def puerto_puente(self):
        """El puerto del puente que el firewall deja pasar por el túnel (8766 si no dice otro)."""
        try:
            p = int(json.loads(self.archivo_wg.read_text(encoding="utf-8")).get("puerto_puente") or 8766)
        except (OSError, ValueError, TypeError, AttributeError):
            p = 8766
        return p if 0 < p < 65536 else 8766

    # ---- el registro de Pines
    def _leer(self, estricto=False):
        """{"pines": [...], "revocados": [...]}. Si el archivo está dañado: vacío para leer (nadie entra) y error para
        escribir (para no borrar a todos sin querer)."""
        try:
            st = self.archivo_pines.stat()
        except OSError:
            return {"pines": [], "revocados": []}
        clave = (st.st_mtime_ns, st.st_size)
        with self._candado_cache:
            if self._cache[0] == clave:
                return copy.deepcopy(self._cache[1])
        try:
            d = json.loads(self.archivo_pines.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise ValueError("no es un objeto")
        except (OSError, ValueError) as e:
            if estricto:
                raise RuntimeError(f"El registro de Pines de la nube está dañado ({e.__class__.__name__}); no lo toqué")
            log.warning("Pines de la nube: el registro está dañado, nadie entra hasta arreglarlo")
            return {"pines": [], "revocados": []}
        pines = [p for p in (d.get("pines") or []) if isinstance(p, dict) and ip_de_pin(p.get("ip"))
                 and llave_valida(p.get("pub")) and id_valido(p.get("id"))]
        revocados = [k for k in (d.get("revocados") or []) if llave_valida(k)][-200:]
        datos = {"pines": pines, "revocados": revocados}
        with self._candado_cache:
            self._cache = (clave, datos)
        return copy.deepcopy(datos)

    def _guardar(self, d):
        _escribir(self.archivo_pines, {"v": 1, "pines": d["pines"], "revocados": d.get("revocados") or []})
        with self._candado_cache:
            self._cache = (None, None)

    def _aplicar(self, pines):
        self.ayudante([(p["pub"], p["ip"]) for p in pines])

    @staticmethod
    def _ip_libre(ocupadas):
        for n in range(2, 255):
            ip = f"10.77.0.{n}"
            if ip not in ocupadas:
                return ip
        raise RuntimeError("Ya no caben más Pines en tu nube")

    def _reservada(self):
        s = self._sesion_viva()
        return {s["ip"]} if s and s["estado"] in ("esperando", "registrado") else set()

    def registrar(self, pin_id, wg_pub, ip=None, con_token=True, pendiente=False, explicito=True):
        """Da de alta (o pone al día) un Pin: su llave pública queda como peer de wg-pin con su IP /32. Regresa lo que el
        Pin necesita: {"ok", "ip", "endpoint", "server_pub", "token"}; el token solo sale aquí (se guarda su huella).

        explicito=True solo cuando hubo un código de por medio (el Pin se vinculó con tu PC en tu Wi-Fi, o la app con
        una sesión de la nube). Con explicito=False (tu PC lo pide sola, p. ej. por /pin/nube) NO se da de alta nada:
        solo se contesta lo público (IP, endpoint, llave del servidor) de un par (nombre, llave) que ya existe igualito,
        sin tocar su llave del túnel. Una llave o un nombre nuevos, o un Pin quitado, solo entran con un código."""
        info = self.info()
        if not info:
            raise RuntimeError("Tu nube todavía no tiene el túnel del Pin (falta correr nube/instalar_wireguard.sh)")
        if not id_valido(pin_id):
            raise ValueError("Ese Pin trae un nombre raro")
        if not llave_valida(wg_pub) or wg_pub == info["server_pub"]:
            raise ValueError("Esa llave del Pin no es válida")
        if ip is not None and not ip_de_pin(ip):
            raise ValueError("Esa IP no es del túnel")
        if not explicito:
            d = self._leer(estricto=True)          # dañado: RuntimeError («reintenta»), nunca «quitado» por error
            p = next((x for x in d["pines"] if x["id"] == pin_id and x["pub"] == wg_pub), None)
            if p and not p.get("pendiente") and p.get("token_sha"):
                return {"ok": True, "ip": p["ip"], "endpoint": info["endpoint"], "server_pub": info["server_pub"]}
            if wg_pub in d["revocados"]:           # solo esto es «quitado»: lo quitaste tú (o dijiste que no era tu Pin)
                raise PermissionError("Ese Pin ya no puede entrar a tu nube. Conéctalo otra vez desde la app.")
            otro = any(x["id"] == pin_id and x["pub"] != wg_pub for x in d["pines"])
            raise NoEsta("Ese Pin no está en el registro de tu nube", id_ocupado=otro or bool(p))
        token = secrets.token_urlsafe(32) if con_token else ""
        ahora = self.reloj()
        with self._candado, _CandadoArchivo(self.archivo_pines):
            antes = self._leer(estricto=True)
            pines = [dict(p) for p in antes["pines"]]
            mio = next((p for p in pines if p["pub"] == wg_pub), None) or next((p for p in pines if p["id"] == pin_id), None)
            # el mismo Pin con llaves nuevas o la misma llave con otro nombre: queda un solo registro
            pines = [p for p in pines if p is mio or (p["id"] != pin_id and p["pub"] != wg_pub)]
            ocupadas = {p["ip"] for p in pines if p is not mio}
            if ip and ip in ocupadas:
                raise ValueError("Esa IP ya es de otro Pin")
            ip_final = ip or (mio["ip"] if mio else self._ip_libre(ocupadas | self._reservada()))
            if mio is None:
                mio = {"alta": ahora}
                pines.append(mio)
            mio.update(id=pin_id, pub=wg_pub, ip=ip_final, cambio=ahora)
            if con_token:
                mio["token_sha"] = huella(token)
                mio.pop("pendiente", None)
            elif pendiente:
                mio["pendiente"] = True
                mio.pop("token_sha", None)
            nuevo = {"pines": pines, "revocados": [k for k in antes["revocados"] if k != wg_pub]}
            self._guardar(nuevo)
            try:
                self._aplicar(pines)
            except Exception:
                self._guardar(antes)              # WireGuard no la tomó: todo se queda como estaba
                raise
        log.info("Túnel del Pin: %s quedó en %s%s", pin_id, ip_final, " (falta que entre con su código)" if pendiente else "")
        r = {"ok": True, "ip": ip_final, "endpoint": info["endpoint"], "server_pub": info["server_pub"]}
        if con_token:
            r["token"] = token
        return r

    def quitar(self, quien):
        """Quita un Pin (por su nombre, su IP o su llave pública). Primero del registro (su llave del túnel deja de servir
        al instante) y luego de WireGuard. Regresa [{"id", "ip"}] de lo que quitó."""
        quien = str(quien or "").strip()
        if not quien:
            return []
        with self._candado, _CandadoArchivo(self.archivo_pines):
            d = self._leer(estricto=True)
            fuera = [p for p in d["pines"] if quien in (p["id"], p["ip"], p["pub"])]
            if not fuera:
                return []
            quedan = [p for p in d["pines"] if p not in fuera]
            revocados = (d["revocados"] + [p["pub"] for p in fuera])[-200:]
            self._guardar({"pines": quedan, "revocados": revocados})
            s = self._sesion
            if s and s.get("pub") in {p["pub"] for p in fuera}:
                s.update(estado="vencido", codigo="")
        try:
            self._aplicar(quedan)
        except Exception as e:
            raise RuntimeError(f"Ya no entra (lo quité del registro), pero WireGuard no se actualizó: {e}. "
                               "Corre otra vez el comando.")
        log.info("Túnel del Pin: quité %s", ", ".join(f"{p['id']} ({p['ip']})" for p in fuera))
        return [{"id": p["id"], "ip": p["ip"]} for p in fuera]

    def revocar(self, pin_id, wg_pub):
        """Tu PC dice que esa llave NO es de tu Pin (no coincidió la huella): se quita si está y la llave queda en
        «revocados» (así nunca se da de alta sola). Solo un código nuevo la deja entrar otra vez. True si quitó algo."""
        wg_pub = str(wg_pub or "").strip()
        if not llave_valida(wg_pub):
            raise ValueError("Esa llave del Pin no es válida")
        with self._candado, _CandadoArchivo(self.archivo_pines):
            d = self._leer(estricto=True)
            fuera = [p for p in d["pines"] if p["pub"] == wg_pub]
            quedan = [p for p in d["pines"] if p["pub"] != wg_pub]
            revocados = ([k for k in d["revocados"] if k != wg_pub] + [wg_pub])[-200:]
            self._guardar({"pines": quedan, "revocados": revocados})
            s = self._sesion
            if s and s.get("pub") == wg_pub:
                s.update(estado="vencido", codigo="")
        if fuera:
            try:
                self._aplicar(quedan)
            except Exception as e:
                raise RuntimeError(f"Ya no entra (lo quité del registro), pero WireGuard no se actualizó: {e}")
            log.warning("Túnel del Pin: quité la llave de %s (%s): no era tu Pin", pin_id or fuera[0]["id"], fuera[0]["ip"])
        return bool(fuera)

    def lista(self):
        """Los Pines dados de alta (sin huellas): para el comando de la nube."""
        d = self._leer()
        return [{"id": p["id"], "ip": p["ip"], "pub": p["pub"], "alta": p.get("alta"), "pendiente": bool(p.get("pendiente")),
                 "visto": self._vistos.get(p["ip"])} for p in d["pines"]]

    def sincronizar(self):
        """Deja WireGuard igual que el registro (al arrancar, o si alguien lo movió a mano). Limpia los Pines que se
        dieron de alta con un código pero nunca entraron."""
        with self._candado, _CandadoArchivo(self.archivo_pines):
            d = self._leer(estricto=True)
            limite = self.reloj() - SESION_DURA - 60
            s = self._sesion_viva()
            pines = [p for p in d["pines"] if not (p.get("pendiente") and p.get("cambio", 0) < limite
                                                    and not (s and s.get("pub") == p["pub"]))]
            if len(pines) != len(d["pines"]):
                self._guardar({"pines": pines, "revocados": d["revocados"]})
            self._aplicar(pines)
        return len(pines)

    def autorizar(self, ip, token):
        """¿Puede entrar esta petición del túnel? Solo si su IP es de un Pin dado de alta y trae LA llave de ese Pin
        (la de otro Pin no sirve). Regresa {"id", "ip"} o None."""
        if not token or len(str(token)) > 200 or not ip_de_pin(ip):
            return None
        ip = str(_ip(ip))
        p = next((x for x in self._leer()["pines"] if x["ip"] == ip), None)
        if not p or p.get("pendiente") or not p.get("token_sha"):
            return None
        if not _igual(huella(token), str(p["token_sha"])):
            return None
        self._vistos[ip] = self.reloj()
        return {"id": p["id"], "ip": ip}

    # ---- conectar un Pin con tu PC apagada (la app hace de mensajera)
    def _sesion_viva(self):
        s = self._sesion
        if s and s["estado"] in ("esperando", "registrado") and self.reloj() > s["vence"]:
            s.update(estado="vencido", codigo="")
        return s

    def nueva_sesion(self):
        """Un código de 6 números para conectar un Pin por la nube. Dura 15 min; pedir otro cancela el anterior.
        Regresa también lo público que el Pin necesita para abrir el túnel y la IP que se le apartó."""
        info = self.info()
        if not info:
            raise RuntimeError("Tu nube todavía no tiene el túnel del Pin")
        with self._candado:
            self._sesion = None
            try:
                self.sincronizar()                 # de paso se limpian los que nunca entraron
            except Exception as e:
                log.info("Túnel del Pin: no pude limpiar el registro (%s)", e)
            ocupadas = {p["ip"] for p in self._leer()["pines"]}
            ip = self._ip_libre(ocupadas)
            ahora = self.reloj()
            self._sesion = {"codigo": f"{secrets.randbelow(10 ** 6):06d}", "vence": ahora + SESION_DURA, "intentos": 0,
                            "estado": "esperando", "ip": ip, "pub": "", "id": "", "t": ahora}
            codigo = self._sesion["codigo"]
        log.info("Conectar un Pin por la nube: código nuevo (dura %d min)", SESION_DURA // 60)
        return {"codigo": codigo, "dura": SESION_DURA,
                "nube": {"endpoint": info["endpoint"], "server_pub": info["server_pub"], "ip": ip}}

    def estado_sesion(self):
        with self._candado:
            s = self._sesion_viva()
            if not s:
                return None
            r = {"estado": s["estado"], "pin": s["id"], "quedan": max(0, int(s["vence"] - self.reloj())), "modo": "nube"}
            if s["estado"] == "listo" and s.get("pub"):
                r["huella"] = huella_corta(s["pub"])       # la app te pide compararla con la de la pantalla del Pin
            return r

    def rechazar_sesion(self, huella_vista=""):
        """La app: «la huella no es la de mi Pin» (se conectó con el código de tu nube). Esa llave se quita del túnel
        y queda revocada. Regresa (respuesta, código HTTP)."""
        with self._candado:
            s = self._sesion
            if not s or s["estado"] != "listo" or not s.get("pub") or self.reloj() - s["t"] > SESION_RECHAZO:
                return {"ok": False, "error": "Ya no hay un Pin recién conectado para quitar"}, 409
            if huella_vista and str(huella_vista) != huella_corta(s["pub"]):
                return {"ok": False, "error": "Ese ya no es el Pin que se conectó"}, 409
            pin_id, pub = s["id"], s["pub"]
            try:
                self.revocar(pin_id, pub)
            except ValueError as e:
                return {"ok": False, "error": str(e)}, 400
            except (RuntimeError, OSError) as e:
                log.warning("Túnel del Pin: no pude quitar esa llave (%s)", e)
                return {"ok": False, "error": str(e)}, 503
            s.update(estado="rechazado", codigo="")
        return {"ok": True, "revocado": True, "pendiente": False}, 200

    def _codigo_ok(self, s, codigo):
        """Revisa el código en tiempo constante. Cada intento malo cuenta (de la app o del Pin); a los 5 se muere."""
        codigo = "".join(ch for ch in str(codigo or "") if ch.isdigit())[:6]
        if s["codigo"] and len(codigo) == 6 and _igual(codigo, s["codigo"]):
            return True, ""
        s["intentos"] += 1
        if s["intentos"] >= SESION_INTENTOS:
            s.update(estado="vencido", codigo="")
            return False, "Muchos intentos. Pide otro código en la app."
        return False, "Código equivocado"

    def registrar_sesion(self, codigo, wg_pub, pin_id):
        """La app (ya con internet) trae la llave pública que le dio el Pin: queda como peer con la IP apartada, pero
        sin llave del túnel hasta que el Pin entre por el túnel con el código. Regresa (respuesta, código HTTP)."""
        with self._candado:
            s = self._sesion_viva()
            if not s or s["estado"] not in ("esperando", "registrado"):
                return {"ok": False, "error": "Ese código ya no sirve. Pide otro en la app."}, 410
            bueno, razon = self._codigo_ok(s, codigo)
            if not bueno:
                return {"ok": False, "error": razon}, 401
            wg_pub, pin_id = str(wg_pub or "").strip(), str(pin_id or "").strip()
            if not llave_valida(wg_pub) or not id_valido(pin_id):
                return {"ok": False, "error": "El Pin mandó datos raros. Intenta otra vez."}, 400
            if s["estado"] == "registrado":
                if s["pub"] == wg_pub:
                    return {"ok": True, "ip": s["ip"]}, 200          # la app lo mandó dos veces
                return {"ok": False, "error": "Ese código ya se usó con otro Pin. Pide otro."}, 409
            try:
                self.registrar(pin_id, wg_pub, ip=s["ip"], con_token=False, pendiente=True)
            except PermissionError as e:
                return {"ok": False, "error": str(e)}, 403
            except (RuntimeError, ValueError) as e:
                return {"ok": False, "error": str(e)}, 503
            s.update(estado="registrado", pub=wg_pub, id=pin_id)
            return {"ok": True, "ip": s["ip"]}, 200

    def vincular_sesion(self, ip, codigo, pin_id="", wg_pub=""):
        """El Pin, ya por el túnel, manda el código. Si viene de la IP apartada (WireGuard ya lo dejó entrar con la llave
        que pasó la app) se le da su llave del túnel y el código muere. Regresa (respuesta, código HTTP)."""
        with self._candado:
            s = self._sesion_viva()
            if not s or s["estado"] not in ("esperando", "registrado"):
                return {"ok": False, "error": "Ese código ya no sirve. Pide otro en la app."}, 401
            if str(_ip(ip)) != s["ip"] or s["estado"] != "registrado":
                return {"ok": False, "error": "Este no es el Pin que estás conectando"}, 403
            if (pin_id and pin_id != s["id"]) or (wg_pub and wg_pub != s["pub"]):
                return {"ok": False, "error": "Este no es el Pin que estás conectando"}, 403
            bueno, razon = self._codigo_ok(s, codigo)
            if not bueno:
                return {"ok": False, "error": razon}, 401
            try:
                r = self.registrar(s["id"], s["pub"], ip=s["ip"], con_token=True)
            except (RuntimeError, ValueError, PermissionError) as e:
                return {"ok": False, "error": str(e)}, 503
            s.update(estado="listo", codigo="", t=self.reloj())
        log.info("Conectar un Pin por la nube: listo (%s en %s)", r["ip"], s["id"])
        return r, 200


# ------------------------------------------------------------------ tu PC
def conexion_nube(cfg):
    """(url, token) del servidor de tu nube, los mismos del latido: Ajustes o nube_conexion.json (vincular.py)."""
    n = (cfg or {}).get("nube") or {}
    con = {}
    try:
        from . import rutas
        con = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8-sig"))
    except Exception:
        pass
    url = str(n.get("url") or con.get("url") or "").rstrip("/")
    return url, str(n.get("token") or con.get("token") or "")


def limpiar_respuesta(r, con_token=True):
    """De lo que contestó la nube, solo lo que el Pin necesita y solo si se ve bien. con_token=False: solo lo público
    (la nube no cambia la llave del túnel cuando tu PC nada más pregunta)."""
    if not isinstance(r, dict) or not r.get("ok"):
        return None
    nube = {"endpoint": str(r.get("endpoint") or ""), "server_pub": str(r.get("server_pub") or ""),
            "ip": str(r.get("ip") or "")}
    if not (endpoint_valido(nube["endpoint"]) and llave_valida(nube["server_pub"]) and ip_de_pin(nube["ip"])):
        return None
    if con_token:
        nube["token"] = str(r.get("token") or "")
        if not token_valido(nube["token"]):
            return None
    return nube


_candado_pc = threading.Lock()                # el archivo de tu PC lo tocan varias tareas a la vez
_en_curso = set()                             # Pines dándose de alta ahorita (para no pedirlo dos veces)
PENDIENTE_CADUCA = 7 * 86400                  # un alta que la nube nunca contestó se olvida a la semana


class EnLaPC:
    """El lado de tu PC.

    Cuando un Pin se vincula en tu Wi-Fi (con el código de la app), tu PC amarra su par (nombre, llave pública), le
    contesta al Pin al instante (sin esperar a la nube) y lo da de alta en la nube en segundo plano. Después el Pin pide
    lo de su túnel con /pin/nube y tu PC solo contesta si es EXACTAMENTE ese par amarrado: el token de la casa no basta
    para meter otra llave al túnel. Una llave nueva solo entra vinculándose otra vez con un código."""

    def __init__(self, cfg, archivo=None, pedir=None, reloj=None):
        self.cfg = cfg
        self.archivo = Path(archivo) if archivo else _carpeta() / "pin" / "nube.json"
        self.pedir = pedir or self._pedir_http        # pedir(datos, espera) -> dict; PermissionError si lo quitaste
        self.reloj = reloj or time.time

    def _pedir_http(self, datos, espera):
        import urllib.error
        import urllib.request
        url, token = conexion_nube(self.cfg)
        if not url or not token:
            raise RuntimeError("Tu PC no está conectada a tu nube")
        req = urllib.request.Request(url.rstrip("/") + "/api/pin/wg", data=json.dumps(datos).encode("utf-8"),
                                     method="POST", headers={"Authorization": f"Bearer {token}",
                                                             "Content-Type": "application/json"})
        try:
            with abrir(req, timeout=espera) as r:     # por http solo por Tailscale, revisado antes de mandar la llave
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                d = json.loads(e.read() or b"{}")
            except ValueError:
                d = {}
            d = d if isinstance(d, dict) else {}
            msg = d.get("error") or f"La nube contestó {e.code}"
            if d.get("quitado"):                      # solo «quitado» (llave revocada) olvida al Pin aquí
                raise PermissionError(msg)
            if d.get("no_esta"):                      # la nube no lo tiene, pero nadie lo quitó: no se olvida nada
                raise NoEsta(msg, id_ocupado=bool(d.get("id_ocupado")))
            raise RuntimeError(msg)

    def _leer(self):
        try:
            d = json.loads(self.archivo.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("pines"), dict):
                return d
        except (OSError, ValueError):
            pass
        return {"pines": {}}

    def _guardar(self, d):
        _escribir(self.archivo, d)

    def ligar(self, pin_id, wg_pub):
        """El Pin se acaba de vincular con su código: su par queda amarrado y pendiente de darse de alta en la nube."""
        with _candado_pc:
            d = self._leer()
            d["pines"][pin_id] = {"wg_pub": wg_pub, "ligado": True, "pendiente": True, "t": self.reloj()}
            self._guardar(d)

    def al_vincular(self, pin_id, wg_pub, en_segundo_plano=True):
        """Desde /pin/vincular (ya revisado el código): amarra el par y lo da de alta en la nube sin hacer esperar al
        Pin. False si los datos vienen raros (el Pin se conecta igual, solo sin túnel)."""
        if not id_valido(pin_id) or not llave_valida(wg_pub):
            return False
        self.ligar(pin_id, wg_pub)
        if en_segundo_plano:
            threading.Thread(target=self.dar_de_alta, args=(pin_id, 15), daemon=True, name="pin-nube-alta").start()
        return True

    def dar_de_alta(self, pin_id, espera=10):
        """Da de alta en la nube un par amarrado que quedó pendiente (con código de por medio). True si ya quedó."""
        with _candado_pc:
            e = self._leer()["pines"].get(pin_id) or {}
            if not e.get("ligado"):
                return False
            if not e.get("pendiente"):
                return bool(e.get("nube"))
            if pin_id in _en_curso:
                return False
            _en_curso.add(pin_id)
        try:
            r = self.pedir({"id": pin_id, "wg_pub": e["wg_pub"], "vinculando": True}, espera)
            nube = limpiar_respuesta(r, con_token=True)
            if not nube:
                raise RuntimeError((r or {}).get("error") or "La nube contestó algo raro")
        except Exception as ex:
            log.info("Túnel del Pin: la nube no dio de alta a %s (%s); lo intento más tarde", pin_id, ex.__class__.__name__)
            return False
        finally:
            with _candado_pc:
                _en_curso.discard(pin_id)
        with _candado_pc:
            d = self._leer()
            if (d["pines"].get(pin_id) or {}).get("wg_pub") != e["wg_pub"]:
                rechazada = e["wg_pub"] in (d.get("rechazados") or [])
                if rechazada:                         # dijiste que no era tu Pin mientras se daba de alta: fuera otra vez
                    d["revocar"] = [x for x in (d.get("revocar") or []) if x.get("pub") != e["wg_pub"]] + [
                        {"id": pin_id, "pub": e["wg_pub"], "t": self.reloj()}]
                    self._guardar(d)
            else:
                rechazada = None
                d["pines"][pin_id] = {"wg_pub": e["wg_pub"], "ligado": True, "nube": nube, "t": self.reloj()}
                self._guardar(d)
        if rechazada is not None:                     # mientras tanto se vinculó con otra llave o la rechazaste
            if rechazada:
                self.revocar_pendientes(espera)
            return False
        log.info("Túnel del Pin: %s quedó dado de alta en tu nube", pin_id)
        return True

    def para_el_pin(self, pin_id, wg_pub, espera=6):
        """/pin/nube: lo del túnel, solo para el par amarrado al vincular. Le pregunta a la nube lo público (por si
        cambió su IP) sin tocar la llave del túnel; si la nube no contesta, lo guardado."""
        if not id_valido(pin_id) or not llave_valida(wg_pub):
            return {"ok": False, "error": "El Pin mandó datos raros"}
        with _candado_pc:
            e = self._leer()["pines"].get(pin_id) or {}
        if not e.get("ligado") or e.get("wg_pub") != wg_pub:
            return {"ok": False, "sin_alta": True, "error": "Conecta este Pin otra vez desde la app para darle su túnel"}
        if e.get("pendiente"):
            if self.dar_de_alta(pin_id, espera):
                with _candado_pc:
                    e = self._leer()["pines"].get(pin_id) or {}
                return {"ok": True, "nube": e["nube"]}
            return {"ok": False, "pendiente": True, "error": "Tu nube no contestó; lo vuelvo a intentar solo"}
        try:
            r = self.pedir({"id": pin_id, "wg_pub": wg_pub, "vinculando": False}, espera)
            publico = limpiar_respuesta(r, con_token=False)
            if not publico:
                raise RuntimeError((r or {}).get("error") or "La nube contestó algo raro")
        except PermissionError as ex:                 # lo quitaste de la nube: aquí también se olvida
            with _candado_pc:
                d = self._leer()
                d["pines"].pop(pin_id, None)
                self._guardar(d)
            return {"ok": False, "quitado": True, "error": str(ex)}
        except NoEsta as ex:
            if ex.id_ocupado:                         # en la nube ese nombre ya es de otra llave: no la piso
                return {"ok": True, "nube": e["nube"], "viejo": True}
            # la nube no lo tiene (registro nuevo o perdido) pero nadie lo quitó: este par se amarró con un código, así
            # que se vuelve a dar de alta. El Pin se queda con su llave y reintenta
            log.info("Túnel del Pin: tu nube no tiene a %s (y nadie lo quitó); lo vuelvo a dar de alta", pin_id)
            with _candado_pc:
                d = self._leer()
                act = d["pines"].get(pin_id) or {}
                if act.get("wg_pub") == wg_pub:
                    act.update(pendiente=True, t=self.reloj())
                    self._guardar(d)
            if self.dar_de_alta(pin_id, espera):
                with _candado_pc:
                    e = self._leer()["pines"].get(pin_id) or {}
                if e.get("nube"):
                    return {"ok": True, "nube": e["nube"]}
            return {"ok": False, "pendiente": True, "reintenta": True,
                    "error": "Tu nube no tenía a este Pin; lo estoy dando de alta otra vez"}
        except Exception as ex:
            log.info("Túnel del Pin: la nube no contestó (%s); le doy lo guardado", ex.__class__.__name__)
            return {"ok": True, "nube": e["nube"], "viejo": True}
        nube = {**e["nube"], **publico}               # la llave del túnel se queda igual
        with _candado_pc:
            d = self._leer()
            act = d["pines"].get(pin_id) or {}
            if act.get("wg_pub") == wg_pub and act.get("nube"):
                act.update(nube=nube, t=self.reloj())
                self._guardar(d)
        return {"ok": True, "nube": nube}

    def rechazar(self, pin_id, wg_pub, espera=8):
        """No era tu Pin (la huella de la app no es la de su pantalla): se suelta ese par y se le pide a la nube que
        quite esa llave para siempre. Si la nube no contesta, se reintenta solo cada 10 min hasta que quede.
        Regresa {"revocado": bool, "pendiente": bool}."""
        wg_pub = str(wg_pub or "").strip()
        if not llave_valida(wg_pub):
            return {"revocado": False, "pendiente": False}
        with _candado_pc:
            d = self._leer()
            if (d["pines"].get(pin_id) or {}).get("wg_pub") == wg_pub:
                d["pines"].pop(pin_id, None)
            d["rechazados"] = ([k for k in (d.get("rechazados") or []) if k != wg_pub] + [wg_pub])[-50:]
            d["revocar"] = ([x for x in (d.get("revocar") or []) if x.get("pub") != wg_pub]
                            + [{"id": str(pin_id or "")[:32], "pub": wg_pub, "t": self.reloj()}])[-50:]
            self._guardar(d)
        log.warning("Túnel del Pin: dijiste que %s no era tu Pin; quito su llave de tu nube", pin_id or "ese Pin")
        self.revocar_pendientes(espera)
        with _candado_pc:
            queda = any(x.get("pub") == wg_pub for x in (self._leer().get("revocar") or []))
        return {"revocado": not queda, "pendiente": queda}

    def por_revocar(self):
        with _candado_pc:
            return list(self._leer().get("revocar") or [])

    def revocar_pendientes(self, espera=10):
        """Las llaves rechazadas que la nube todavía no quita: cuántas ya quedaron."""
        hechos = 0
        for x in self.por_revocar():
            if not llave_valida(x.get("pub")):
                continue
            try:
                r = self.pedir({"accion": "revocar", "id": str(x.get("id") or ""), "wg_pub": x["pub"]}, espera)
                if not (isinstance(r, dict) and r.get("ok")):
                    raise RuntimeError((r or {}).get("error") or "La nube contestó algo raro")
            except Exception as ex:
                log.info("Túnel del Pin: la nube todavía no quita una llave rechazada (%s)", ex.__class__.__name__)
                continue
            with _candado_pc:
                d = self._leer()
                d["revocar"] = [y for y in (d.get("revocar") or []) if y.get("pub") != x["pub"]]
                self._guardar(d)
            hechos += 1
        return hechos

    def pendientes(self):
        with _candado_pc:
            return {k: v for k, v in self._leer()["pines"].items() if v.get("ligado") and v.get("pendiente")}

    def reintentar(self, espera=10):
        """Los que quedaron pendientes (la nube no contestó cuando se vincularon): cuántos ya quedaron."""
        n, ahora = 0, self.reloj()
        for pin_id, e in self.pendientes().items():
            if ahora - float(e.get("t") or 0) > PENDIENTE_CADUCA:
                with _candado_pc:
                    d = self._leer()
                    d["pines"].pop(pin_id, None)
                    self._guardar(d)
                log.info("Túnel del Pin: olvidé el alta pendiente de %s (una semana sin que la nube contestara)", pin_id)
                continue
            n += bool(self.dar_de_alta(pin_id, espera))
        return n

    def actualizar_info(self, espera=10):
        """Lo público de tu nube (IP:puerto y llave del servidor), por si cambió su IP pública: se guarda para que el
        Pin lo compare en /pin/estado, y se pone al día en lo guardado de cada Pin (sin tocar sus llaves del túnel)."""
        r = self.pedir({"accion": "info"}, espera)
        if not (isinstance(r, dict) and r.get("ok") and endpoint_valido(r.get("endpoint")) and llave_valida(r.get("server_pub"))):
            raise RuntimeError("La nube contestó algo raro")
        info = {"endpoint": r["endpoint"], "server_pub": r["server_pub"], "t": self.reloj()}
        with _candado_pc:
            d = self._leer()
            cambio = (d.get("info") or {}).get("endpoint") != info["endpoint"]
            d["info"] = info
            for e in d["pines"].values():
                if isinstance(e, dict) and e.get("nube"):
                    e["nube"].update(endpoint=info["endpoint"], server_pub=info["server_pub"])
            self._guardar(d)
        if cambio:
            log.info("Túnel del Pin: tu nube está en %s", info["endpoint"])
        return info

    def info_guardada(self):
        """Lo último que se supo de tu nube (para /pin/estado), o None."""
        with _candado_pc:
            i = self._leer().get("info") or {}
        return i if isinstance(i, dict) and endpoint_valido(i.get("endpoint")) and llave_valida(i.get("server_pub")) else None


_tunel = None
_candado_tunel = threading.Lock()


def tunel():
    """El registro de la nube de esta máquina (uno solo por proceso)."""
    global _tunel
    with _candado_tunel:
        if _tunel is None:
            _tunel = Tunel()
        return _tunel
