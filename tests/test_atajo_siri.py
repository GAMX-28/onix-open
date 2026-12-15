"""Atajo de Siri para cualquier cliente: llave propia «a_…» (hasheada, una por Ónix), /atajo solo manda texto."""
import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))


@pytest.fixture
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    import servidor
    importlib.reload(servidor) if False else None
    monkeypatch.setattr(servidor, "con", _con_de(tmp_path, servidor))
    servidor._ATAJO_VECES.clear()
    return servidor


def _con_de(tmp_path, servidor):
    import sqlite3
    from contextlib import contextmanager
    db = tmp_path / "t.db"

    @contextmanager
    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS atajo_tokens (h TEXT PRIMARY KEY, creado REAL, usado REAL)")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    return con


def test_llave_nueva_invalida_la_anterior(S):
    a = S.nuevo_token_atajo()
    assert a.startswith("a_") and S.atajo_ok(a)
    b = S.nuevo_token_atajo()
    assert S.atajo_ok(b) and not S.atajo_ok(a)
    assert S.atajo_estado()["tiene"]
    S.quitar_atajo()
    assert not S.atajo_ok(b) and not S.atajo_estado()["tiene"]


def test_llaves_raras_no(S):
    S.nuevo_token_atajo()
    for t in ("", "c_algo", "a_" + "x" * 200, "Bearer a_x"):
        assert not S.atajo_ok(t)


def test_limite_por_minuto(S):
    assert all(S.atajo_limite() for _ in range(20))
    assert not S.atajo_limite()


def _peticion(S, ruta, cuerpo, llave):
    import io
    import json as _j
    h = S.Manejador.__new__(S.Manejador)
    crudo = _j.dumps(cuerpo).encode() if isinstance(cuerpo, dict) else cuerpo
    h.path, h.rfile, h.wfile = ruta, io.BytesIO(crudo), io.BytesIO()
    h.headers = {"Content-Length": str(len(crudo)), "Authorization": llave, "Host": "vero.onixpin.com"}
    h.request_version, h.requestline, h.command = "HTTP/1.1", "POST " + ruta, "POST"
    h.client_address = ("127.0.0.1", 1)
    salida = {"codigo": None}
    h.send_response = lambda c, *a: salida.__setitem__("codigo", c)
    h.send_header = lambda *a: None
    h.end_headers = lambda: None
    h._do_POST()
    return salida["codigo"], h.wfile.getvalue().decode()


def test_ruta_atajo_manda_solo_el_texto(S, monkeypatch):
    import urllib.request
    import json as _j
    S.CFG.setdefault("token", "t-nube")
    llave = S.nuevo_token_atajo()
    vistos = []

    class R:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return "Listo, te lo anoté. [[orden:abc123]]".encode()

    def abrir(req, timeout=0):
        vistos.append((req.full_url, _j.loads(req.data)))
        return R()
    monkeypatch.setattr(urllib.request, "urlopen", abrir)
    codigo, texto = _peticion(S, "/atajo", {"texto": "anótame comprar pilas", "desde": "app", "fuera": True}, llave)
    assert codigo == 200 and texto == "Listo, te lo anoté."
    assert vistos[0][0].endswith("/cel/texto") and vistos[0][1] == {"texto": "anótame comprar pilas"}
    # texto plano (como el atajo viejo) también
    codigo, _ = _peticion(S, "/atajo", "qué tengo hoy".encode(), "Bearer " + llave)
    assert codigo == 200 and vistos[-1][1] == {"texto": "qué tengo hoy"}
    # llave mala
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    codigo, texto = _peticion(S, "/atajo", {"texto": "hola"}, "a_mala")
    assert codigo == 401 and "Atajo de Siri" in texto or "llave" in texto
