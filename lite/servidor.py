"""El oído de Ónix Lite: un servidor en 127.0.0.1 al que le hablan los hooks de Claude Code.

    POST /hook     {"evento": "Stop", "datos": {...}}    -> 204
    POST /permiso  {lo que manda PermissionRequest}      -> {"decision", "mensaje", "entrada"} cuando contestes
    GET  /lite                                           -> {"onix_lite": true}

Solo oye a esta compu. Una página web no puede hablarle: no puede mandar JSON con su tipo sin pedir permiso antes (y
aquí nadie se lo da) ni hacerse pasar por 127.0.0.1 en el Host (DNS rebinding). Son las mismas reglas de Ónix.
"""
import json
import logging
import select
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("onix-lite")
CUERPO_MAXIMO = 2_000_000        # un plan largo de Claude Code pesa unos KB; más que esto no es un hook


class _Peticion(BaseHTTPRequestHandler):
    estado = None                # el lite.estado.Estado que atiende (lo pone arrancar)
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):   # sin el registro de http.server en la terminal
        pass

    def _de_claude_code(self):
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        return (host in ("127.0.0.1", "localhost") and tipo == "application/json"
                and not self.headers.get("Origin") and self.client_address[0] in ("127.0.0.1", "::1"))

    def _contestar(self, codigo, datos=None):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8") if datos is not None else b""
        try:
            self.send_response(codigo)
            if cuerpo:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(cuerpo)
        except OSError:
            pass                 # Claude Code ya cortó el hook: no hay a quién contestarle

    def _sigue(self):
        """¿El hook sigue ahí? Si contestaste en la terminal, Claude Code lo cortó y la conexión se cerró."""
        try:
            listo, _, _ = select.select([self.connection], [], [], 0)
            return not listo or bool(self.connection.recv(1, socket.MSG_PEEK))
        except Exception:
            return False

    def do_GET(self):
        if self.path == "/lite" and self.client_address[0] in ("127.0.0.1", "::1"):
            return self._contestar(200, {"onix_lite": True})     # para saber si el puerto ocupado es otro Ónix Lite
        self._contestar(404)

    def do_POST(self):
        if not self._de_claude_code():
            log.warning("Hooks: se rechazó una petición rara (Host %r, Origin %r)", self.headers.get("Host"),
                        self.headers.get("Origin"))
            return self._contestar(403)
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if largo < 0 or largo > CUERPO_MAXIMO:
            return self._contestar(413)
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8") or "{}") if largo else {}
        except Exception:
            datos = {}
        if not isinstance(datos, dict):
            datos = {}
        if self.path.startswith("/permiso"):
            try:
                decision, mensaje, entrada = self.estado.pedir_permiso(datos, self._sigue)
            except Exception as e:
                log.warning("Permiso de Claude Code: %s", e)
                decision = mensaje = entrada = None
            return self._contestar(200, {"decision": decision, "mensaje": mensaje, "entrada": entrada})
        if self.path.startswith("/hook"):
            try:
                self.estado.hook(datos.get("evento"), datos.get("datos") or {})
            except Exception as e:
                log.warning("Hook: %s", e)
            return self._contestar(204)
        self._contestar(404)


def ya_hay_un_lite(puerto):
    """True si en ese puerto ya contesta otro Ónix Lite (y no otro programa cualquiera)."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{int(puerto)}/lite", timeout=1.5) as r:
            return bool(json.loads(r.read().decode("utf-8")).get("onix_lite"))
    except Exception:
        return False


def arrancar(estado, puerto, pulso=0.5):
    """Abre el servidor en 127.0.0.1:puerto y lo deja atendiendo en otro hilo. Regresa el servidor (para cerrarlo
    con .shutdown(), que tarda hasta «pulso» segundos). OSError si el puerto ya está ocupado: casi siempre es otro
    Ónix Lite que ya estaba abierto."""
    clase = type("Peticion", (_Peticion,), {"estado": estado})
    servidor = ThreadingHTTPServer(("127.0.0.1", int(puerto)), clase)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, args=(pulso,), name="lite-hooks", daemon=True).start()
    return servidor
