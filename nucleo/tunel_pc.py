"""Túnel de la nube a tu PC cuando la nube no le puede abrir conexión (la PC de un cliente con Tailscale compartido:
el servidor es de alguien más y solo funciona de la PC hacia el servidor, no al revés).

En vez de que la nube le hable a la PC, la PC le pregunta a su nube todo el tiempo «¿hay algo para mí?» (una petición
que se queda esperando hasta 25 s) y le contesta. Así funciona todo lo que la app le pide a tu PC: ver y manejar tu
pantalla, tus ajustes de la PC, tu firma, actualizar, etc.

- En la nube: un relevo escucha en 127.0.0.2:<puerto del puente>. Para el resto del código es «la IP de tu PC»:
  lo que se le manda ahí se forma, la PC lo recoge, lo hace con su propio puente y regresa la respuesta.
- En la PC: un hilo pregunta a /api/tunel/esperar con su token y contesta a /api/tunel/respuesta.

Nada nuevo queda abierto a internet: la PC sale hacia su nube (como ya hacía con su latido) y el relevo de la nube
solo escucha adentro del servidor.

Tus compus (4.63): cada compu abre su propio túnel con su id (nucleo/compus.py) y la nube le da su propia dirección de
relevo (127.77.x.y), así un cliente sin Tailscale puede tener las compus que quiera. «pc» y «segunda» siguen para las
compus con Ónix viejo. También corre en la Mac, y en las compus del dueño (si la nube les llega directo por Tailscale,
usa eso; el túnel queda de respaldo).
"""
import base64
import ipaddress
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("onix")

RELAY_IP = "127.0.0.2"            # «la PC» vista desde la nube cuando va por el túnel
RELAY_IP_SEGUNDA = "127.0.0.3"    # «tu otra compu» (la segunda PC de un cliente), por el mismo túnel
RELAYS = {"pc": RELAY_IP, "segunda": RELAY_IP_SEGUNDA}
ESPERA_PC = 25                    # cuánto se queda esperando la pregunta de la PC (long-poll)

_cond = threading.Condition()
_pedidos = {"pc": [], "segunda": []}   # lo que la nube le quiere pedir a cada compu, en orden
_respuestas = {}                  # id -> {"ev": Event, "r": respuesta, "tomado": bool}
_ultima_pregunta = {"pc": 0.0, "segunda": 0.0}
_ips = dict(RELAYS)               # compu -> su dirección de relevo (las nuevas: 127.77.x.y)
_de_ip = {v: k for k, v in RELAYS.items()}
_puerto = {"p": None}             # el del puente: el relevo de cada compu escucha ahí mismo
_MAX_COMPUS = 64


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


def _cual(compu):
    """«pc», «segunda» (Ónix viejo) o el id de una compu (10 letras de nucleo/compus.py)."""
    c = str(compu or "")
    if c == "segunda":
        return "segunda"
    if re.fullmatch(r"[a-f0-9]{10}", c):
        return c
    return "pc"


def ip_de(compu, crear=False):
    """La dirección de relevo de esa compu (lo que el resto del código usa como «su IP»). Con crear, la arma (y abre
    su relevo) si todavía no la tiene. None si no hay."""
    c = _cual(compu)
    with _cond:
        ip = _ips.get(c)
        if ip or not crear or _puerto["p"] is None:
            return ip
        if len(_ips) >= _MAX_COMPUS + 2:
            return None
        n = len([k for k in _ips if k not in RELAYS]) + 1
        ip = str(ipaddress.ip_address("127.77.0.0") + n)
        _ips[c], _de_ip[ip] = ip, c
        _pedidos.setdefault(c, [])
        _ultima_pregunta.setdefault(c, 0.0)
    _abrir_relevo(ip, _puerto["p"])
    return ip


def compu_de_ip(ip):
    return _de_ip.get(str(ip))


def puerto(ip, defecto):
    """El puerto para hablarle a esa IP: el del relevo si es una dirección del túnel (en la nube de Alex el relevo va
    en otro puerto, porque su puente escucha en todas las direcciones), si no el de siempre."""
    return _puerto["p"] if _puerto["p"] and str(ip) in _de_ip else defecto


# ------------------------------------------------------------------ en la nube
def vivo(compu="pc"):
    """¿Esa compu está preguntando? (lo hace sin parar mientras está prendida)."""
    return time.time() - _ultima_pregunta.get(_cual(compu), 0.0) < ESPERA_PC + 20


def pedir_a_la_pc(metodo, ruta, headers, cuerpo, espera=170, compu="pc"):
    """Forma la petición para la PC y espera su respuesta. None si la PC no la recogió o no contestó a tiempo."""
    id_ = secrets.token_hex(8)
    ev = threading.Event()
    with _cond:
        fila = _pedidos.setdefault(_cual(compu), [])
    with _cond:
        fila.append({"id": id_, "metodo": metodo, "ruta": ruta, "headers": headers,
                     "cuerpo": base64.b64encode(cuerpo).decode() if cuerpo else ""})
        _respuestas[id_] = {"ev": ev, "r": None}
        _cond.notify_all()
    limite = time.time() + espera
    while time.time() < limite:
        if ev.wait(1):
            break
        with _cond:                                   # nadie la recogió en 30 s: la PC no está preguntando
            sigue_en_fila = any(p["id"] == id_ for p in fila)
            if sigue_en_fila and time.time() > limite - espera + 30:
                fila[:] = [p for p in fila if p["id"] != id_]
                _respuestas.pop(id_, None)
                return None
    with _cond:
        x = _respuestas.pop(id_, None)
    return (x or {}).get("r")


def esperar_pedidos(seg=ESPERA_PC, compu="pc"):
    """Una compu preguntando: lo que haya para ella (espera hasta `seg` si no hay nada)."""
    c = _cual(compu)
    if c not in RELAYS:
        ip_de(c, crear=True)                       # una compu nueva preguntando: su dirección de relevo
    with _cond:
        fila = _pedidos.setdefault(c, [])
    _ultima_pregunta[c] = time.time()
    with _cond:
        if not fila:
            _cond.wait(seg)
        lista, fila[:] = list(fila), []
    _ultima_pregunta[c] = time.time()
    return lista


def respuesta(d):
    """La PC contestó uno de los pedidos."""
    if not isinstance(d, dict):
        return
    with _cond:
        x = _respuestas.get(str(d.get("id") or ""))
    if x is not None:
        x["r"] = d
        x["ev"].set()


class _Relevo(BaseHTTPRequestHandler):

    timeout = 60                       # un cliente que manda la petición a cuentagotas (slowloris) se corta solo

    def send_response(self, *a, **k):
        self._respondio = True
        return super().send_response(*a, **k)

    def _largo(self, tope=2_000_000, cortar=False):
        """Content-Length validado: basura o negativo -> 400; más grande que el tope -> 413 (o se corta al tope si
        cortar, como hacían las rutas viejas que leían min(largo, tope))."""
        crudo = self.headers.get("Content-Length")
        if crudo in (None, ""):
            return 0
        try:
            n = int(str(crudo).strip())
        except ValueError:
            raise _PeticionMala(400, "Content-Length inválido")
        if n < 0:
            raise _PeticionMala(400, "Content-Length inválido")
        if n > tope:
            if cortar:
                return tope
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

    def log_message(self, *a):
        pass

    def _todo(self):
        largo = self._largo(64 * 1048576)
        cuerpo = self.rfile.read(largo) if largo else b""
        hs = {k: self.headers[k] for k in ("Content-Type", "Authorization") if self.headers.get(k)}
        compu = compu_de_ip(self.server.server_address[0]) or "pc"
        r = pedir_a_la_pc(self.command, self.path, hs, cuerpo if self.command != "GET" else b"", compu=compu)
        if r is None:
            datos, estado, tipo = json.dumps({"pc": False, "error": "Tu compu no contestó"}).encode(), 504, "application/json"
        else:
            datos = base64.b64decode(r.get("cuerpo") or "")
            estado, tipo = int(r.get("estado") or 200), r.get("tipo") or "application/json"
        self.send_response(estado)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        return self._seguro(self._todo)

    do_POST = do_GET


def _abrir_relevo(ip, puerto):
    try:
        srv = ThreadingHTTPServer((ip, int(puerto)), _Relevo)
        srv.daemon_threads = True
    except OSError as e:
        log.info("Túnel: no abrí el relevo %s (%s)", ip, e)
        return False
    threading.Thread(target=srv.serve_forever, daemon=True, name="tunel-relevo-" + ip).start()
    return True


def arrancar_relevo(puerto, puerto_relevo=None):
    """En la nube: el relevo en 127.0.0.2 (tu PC), 127.0.0.3 (tu otra compu) y uno por cada compu nueva que pregunte
    (127.77.x.y), en el puerto del puente (o en puerto_relevo si el puente escucha en todas las direcciones). Si no se
    puede abrir, la nube sigue como antes (sin túnel)."""
    _puerto["p"] = int(puerto_relevo or puerto)
    if not _abrir_relevo(RELAY_IP, _puerto["p"]):
        _puerto["p"] = None
        return False
    _abrir_relevo(RELAY_IP_SEGUNDA, _puerto["p"])
    log.info("Túnel a tus compus: listo (cada compu pregunta, la nube contesta)")
    return True


# ------------------------------------------------------------------ en la PC
def arrancar_en_pc(puerto_local, token_local, compu="pc", token_app=None):
    """En la compu (PC o Mac): pregunta a su nube sin parar y hace lo que le pidan con su propio puente. compu: su id
    (nucleo/compus.py), o "pc"/"segunda" con una nube vieja. token_app: la llave con la que esta compu acepta lo de la
    app (lo que llega por el túnel ya viene de su nube, que entró con el token de esta compu)."""
    if os.environ.get("ONIX_NUBE") or sys.platform not in ("win32", "darwin"):
        return
    from nucleo import eventos as EV

    def preguntar():
        dicho = None
        while True:
            try:
                url, token = EV.destino()
                if not url or not token:
                    time.sleep(30)
                    continue
                from nucleo import nube_segura as NS
                cual = _cual(compu() if callable(compu) else compu)
                req = urllib.request.Request(url.rstrip("/") + "/api/tunel/esperar?compu=" + cual,
                                             headers={"Authorization": f"Bearer {token}"})
                with NS.abrir(req, timeout=ESPERA_PC + 15) as r:
                    lista = json.loads(r.read() or b"[]")
                if dicho != "ok":
                    dicho = "ok"
                    log.info("Túnel con tu nube: conectado (la app ya puede ver y manejar esta PC)")
                for p in lista if isinstance(lista, list) else []:
                    threading.Thread(target=_atender, args=(p, url, token, puerto_local, token_local, token_app),
                                     daemon=True).start()
            except Exception as e:
                if dicho != str(e)[:60]:
                    dicho = str(e)[:60]
                    log.info("Túnel con tu nube: %s (reintento)", e)
                time.sleep(5)

    threading.Thread(target=preguntar, daemon=True, name="tunel-pc").start()


def _atender(p, url, token, puerto_local, token_local, token_app=None):
    estado, tipo, datos = 502, "application/json", b'{"error": "No pude"}'
    try:
        hs = {k: v for k, v in dict(p.get("headers") or {}).items() if k in ("Content-Type", "Authorization")}
        hs["X-Onix-Token"] = token_local() if callable(token_local) else (token_local or "")
        app = token_app() if callable(token_app) else token_app
        if app:                                    # lo pidió su nube (por el túnel que abrió esta compu con su token)
            hs["Authorization"] = "Bearer " + app
        cuerpo = base64.b64decode(p.get("cuerpo") or "")
        metodo = p.get("metodo") or "GET"
        req = urllib.request.Request(f"http://127.0.0.1:{int(puerto_local)}{p.get('ruta') or '/'}",
                                     data=cuerpo if metodo != "GET" else None, method=metodo, headers=hs)
        try:
            with urllib.request.urlopen(req, timeout=170) as r:
                estado, tipo, datos = r.status, r.headers.get("Content-Type") or tipo, r.read()
        except urllib.error.HTTPError as e:
            estado, tipo, datos = e.code, e.headers.get("Content-Type") or tipo, e.read()
    except Exception as e:
        datos = json.dumps({"pc": False, "error": f"Tu PC no pudo ({e.__class__.__name__})"}).encode()
    try:
        from nucleo import nube_segura as NS
        req = urllib.request.Request(url.rstrip("/") + "/api/tunel/respuesta", method="POST",
                                     data=json.dumps({"id": p.get("id"), "estado": estado, "tipo": tipo,
                                                      "cuerpo": base64.b64encode(datos).decode()}).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with NS.abrir(req, timeout=60) as r:
            r.read()
    except Exception as e:
        log.info("Túnel con tu nube: no pude contestar %s (%s)", p.get("ruta"), e)
