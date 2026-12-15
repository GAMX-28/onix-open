"""Cada ruta POST de la nube acepta solo el cuerpo que de verdad recibe, y lo revisa antes de leerlo.

Caso real (auditoría de seguridad, dic 2026): todas las rutas de /app y /api aceptaban 512 MB y el tope de cada una se
revisaba con el cuerpo ya en memoria: un POST gigante a una ruta de puro JSON se leía entero."""
import re
import socket
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nube"))
RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def S():
    import servidor
    return servidor


def test_una_ruta_sin_tope_explicito_queda_con_el_chico(S):
    assert S.TOPE_NORMAL <= 1048576
    for ruta in ("/app/una_nueva", "/api/una_nueva", "/app/ajustes", "/app/vida", "/api/compu", "/app/walkie/nueva",
                 "/api/preguntar", "/app/pin/registrar"):
        assert S.tope_de(ruta) == S.TOPE_NORMAL, ruta


def test_las_cargas_de_verdad_conservan_su_tope(S):
    mb = 1048576
    for ruta, minimo in [("/app/grabacion", 500 * mb), ("/api/grabacion", 500 * mb), ("/api/grabaciones/subir", 500 * mb),
                         ("/app/archivo", 50 * mb), ("/api/buzon", S.BUZON_MAX), ("/app/proyectos", 30 * mb),
                         ("/app/proyectos/pedazo", 8 * mb), ("/api/tunel/respuesta", 90_000_000),
                         ("/app/walkie/mandar", 6 * mb), ("/api/walkie/mandar", 6 * mb),
                         ("/app/walkie/grupos/blob", S._WALKIE_GRUPOS_MAX_BLOB),
                         ("/app/walkie/grupos/mandar", S._WALKIE_GRUPOS_MAX), ("/api/plantilla_foto", 4 * mb),
                         ("/api/compartido", 2_500_000), ("/api/privado", 4 * mb), ("/app/firma", mb)]:
        assert S.tope_de(ruta) >= minimo, ruta


def test_ninguna_ruta_post_lee_el_cuerpo_con_un_tope_escrito_a_mano(S):
    fuente = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    post = fuente[fuente.index("    def _do_POST(self):"):fuente.index("    def _do_GET(self):")]
    topes = re.findall(r"self\._largo\((tope_de\(ruta\)|[\d_]+)\)", post)
    assert topes and len(topes) == post.count("self._largo("), "un _largo con un tope que no es el de la ruta"
    for t in topes:                       # el tope de la ruta, o uno fijo y chico (entrar, el MCP): nunca 512 MB a mano
        assert t == "tope_de(ruta)" or int(t.replace("_", "")) <= 2_000_000, t
    lecturas = len(re.findall(r"self\.rfile\.read\(", post))
    assert lecturas <= len(topes), "una lectura del cuerpo sin pasar por _largo"


def test_un_post_gigante_a_una_ruta_normal_se_corta_sin_leerlo(S, monkeypatch):
    monkeypatch.setitem(S.CFG, "token", "tokendeprueba")
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Manejador)
    except OSError:
        pytest.skip("aquí no se puede abrir un puerto local")
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    try:
        with socket.create_connection(srv.server_address, timeout=10) as c:
            # dice que manda 300 MB y solo manda 1 KB: si el servidor quisiera leerlo entero, se quedaría esperando
            c.sendall(b"POST /api/latido HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer tokendeprueba\r\n"
                      b"Content-Type: application/json\r\nContent-Length: 300000000\r\n\r\n" + b"x" * 1024)
            c.settimeout(10)
            respuesta = c.recv(4096)
        assert respuesta.split(b"\r\n")[0].split()[1] == b"413", respuesta[:200]
    finally:
        srv.shutdown()
        srv.server_close()
