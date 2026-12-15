"""El script del ensayo de la expo (pruebas/ensayo_expo.py): lee bien por dónde se fue cada orden, las frases «seguras»
de verdad no hacen nada (todas son de solo leer y casi todas salen sin Claude) y la llave nunca sale en lo que imprime."""
import importlib.util
import socket
from pathlib import Path

from nucleo import cerebro as C

RUTA = Path(__file__).resolve().parent.parent / "pruebas" / "ensayo_expo.py"
_spec = importlib.util.spec_from_file_location("ensayo_expo", RUTA)
E = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E)

CFG = {"apps": {"KiCad": "KiCad"}, "modulos": {"escuela": True, "grabaciones": True, "programador": True, "pin": True}}


def test_camino_al_instante():
    assert E.camino(["2026-11-30 INFO Entendido en 0.0 s: [{'tipo': 'clima'}]"]) == "al instante (sin Claude)"


def test_camino_con_claude():
    via = E.camino(["Cerebro: haiku", "Lector seguro: correo, 207 → 702 caracteres",
                    "Jarvis respondió en 9.8 s (usó: correo)"])
    assert via == "Claude haiku · correo · lector ×1"


def test_las_seguras_no_hacen_nada():
    peligrosas = {f for f, *_ in E.CON_PERMISO}
    for frase, _ in E.SEGURAS:
        assert frase not in peligrosas
    locales = [f for f, _ in E.SEGURAS if C.entender_rapido(C.corregir_oido(f), CFG)[0]]
    assert len(locales) == len(E.SEGURAS) - 1            # solo «¿qué dijeron en la última clase?» pasa por Claude


def test_la_llave_no_sale_en_el_error():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    puerto = s.getsockname()[1]
    s.close()                                             # nadie escucha ahí
    segundos, respuesta, error = E.mandar("¿Qué hora es?", puerto, "LLAVE-SECRETA-123", 3)
    assert respuesta == "" and error and "LLAVE-SECRETA-123" not in error
    assert "LLAVE-SECRETA-123" not in E.fila(1, "¿Qué hora es?", segundos, "?", respuesta, error)


def test_manda_la_frase_con_la_llave_y_lee_la_respuesta():
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    visto = {}

    class Falso(BaseHTTPRequestHandler):
        def do_POST(self):
            visto["ruta"] = self.path
            visto["llave"] = self.headers.get("X-Onix-Token")
            visto["cuerpo"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            cuerpo = "Son las 3:15".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Falso)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    segundos, respuesta, error = E.mandar("¿Qué hora es?", srv.server_address[1], "llave-x", 5)
    srv.server_close()
    assert error is None and respuesta == "Son las 3:15" and segundos < 5
    assert visto == {"ruta": "/cel/texto", "llave": "llave-x", "cuerpo": {"texto": "¿Qué hora es?"}}
