"""El portal sin root: su ayudante (nube/portal_ayudante.py) solo hace alta y baja, con un slug válido, del usuario del
portal, sin shell, con tope por hora, y nunca toca la Ónix del dueño. Sin red ni root: socket en una carpeta temporal y
un clientes.py falso que anota con qué lo llamaron."""
import importlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
FALSO = """import json, sys, pathlib
entrada = sys.stdin.read() if "baja" in sys.argv else ""
with open(pathlib.Path(__file__).with_name("llamadas.jsonl"), "a") as f:
    f.write(json.dumps({"args": sys.argv[1:], "entrada": entrada}) + "\\n")
sys.exit(1 if "falla" in sys.argv else 0)
"""


@pytest.fixture()
def ayudante(monkeypatch):
    tmp = Path(tempfile.mkdtemp(prefix="onix_ay_"))
    (tmp / "clientes.json").write_text(json.dumps({"clientes": {"bea": {}, "carlos": {}}, "dueno": {"slug": "alex"}}))
    (tmp / "clientes_falso.py").write_text(FALSO)
    monkeypatch.setenv("ONIX_BASE", str(tmp))
    monkeypatch.setenv("ONIX_CLIENTES_PY", str(tmp / "clientes_falso.py"))
    monkeypatch.setenv("ONIX_AYUDANTE_SOCKET", str(tmp / "run" / "ayudante.sock"))
    monkeypatch.setenv("ONIX_AYUDANTE_UIDS", str(os.getuid()))
    monkeypatch.syspath_prepend(str(RAIZ / "nube"))
    AY = importlib.reload(importlib.import_module("portal_ayudante"))
    threading.Thread(target=AY.servir, daemon=True).start()
    for _ in range(50):
        if AY.SOCKET.exists():
            break
        time.sleep(0.05)
    AY._tmp = tmp
    yield AY


def _llamadas(AY):
    f = AY._tmp / "llamadas.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def test_hola_y_permisos_del_socket(ayudante):
    AY = ayudante
    assert AY.pedir({"op": "hola"})["ok"] is True
    assert oct(AY.SOCKET.stat().st_mode & 0o777) == "0o660"


def test_alta_con_y_sin_llave(ayudante):
    AY = ayudante
    assert AY.pedir({"op": "alta", "slug": "ana"})["ok"] is True
    assert AY.pedir({"op": "alta", "slug": "dani", "prestar": True})["ok"] is True
    ll = _llamadas(AY)
    assert ll[0]["args"] == ["alta", "ana", "--portal"]
    assert ll[1]["args"] == ["alta", "dani", "--con-mi-llave", "--portal"]


def test_baja_confirma_el_nombre(ayudante):
    AY = ayudante
    assert AY.pedir({"op": "baja", "slug": "bea"})["ok"] is True
    ll = _llamadas(AY)
    assert ll[-1]["args"] == ["baja", "bea", "--borrar-datos"] and ll[-1]["entrada"] == "bea\n"


@pytest.mark.parametrize("pedido", [
    {"op": "alta", "slug": "../etc"}, {"op": "alta", "slug": "Ana"}, {"op": "alta", "slug": "a;rm -rf /"},
    {"op": "alta", "slug": "ana --con-mi-llave"}, {"op": "alta", "slug": ""}, {"op": "alta", "slug": 5},
    {"op": "alta", "slug": "x" * 40}, {"op": "alta", "slug": "-ana"}, {"op": "alta"},
    {"op": "shell", "slug": "ana"}, {"op": "actualizar"}, {"op": "llave", "slug": "bea"}, ["alta", "ana"], "alta", None,
    {"op": "alta", "slug": "bea"},          # ya existe
    {"op": "baja", "slug": "nadie"},        # no existe
    {"op": "baja", "slug": "alex"},         # la Ónix del dueño, nunca
])
def test_rechaza(ayudante, pedido):
    AY = ayudante
    r = AY.pedir(pedido)
    assert r["ok"] is False and r.get("error")
    assert _llamadas(AY) == []


def test_tope_de_bajas(ayudante):
    AY = ayudante
    reg = {"clientes": {f"c{i:02d}x": {} for i in range(8)}, "dueno": {"slug": "alex"}}
    (AY._tmp / "clientes.json").write_text(json.dumps(reg))
    oks = [AY.pedir({"op": "baja", "slug": f"c{i:02d}x"})["ok"] for i in range(7)]
    assert oks == [True] * 5 + [False] * 2


def test_otro_usuario_no_recibe_nada(ayudante, monkeypatch):
    AY = ayudante
    monkeypatch.setattr(AY, "_uids_permitidos", lambda: {987654})
    r = AY.pedir({"op": "alta", "slug": "eva"}, espera=5)
    assert r["ok"] is False
    assert _llamadas(AY) == []


def test_falla_de_clientes_py_no_es_ok(ayudante):
    AY = ayudante
    reg = {"clientes": {}, "dueno": {}}
    (AY._tmp / "clientes.json").write_text(json.dumps(reg))
    # el clientes.py falso falla si «falla» va en sus argumentos: no se puede con un slug válido, así que se cambia
    (AY._tmp / "clientes_falso.py").write_text("import sys; sys.exit(3)")
    assert AY.pedir({"op": "alta", "slug": "fer"})["ok"] is False


def test_el_portal_sin_root_usa_al_ayudante(ayudante, monkeypatch):
    """portal.py como usuario normal no corre clientes.py: le pide al ayudante."""
    AY = ayudante
    monkeypatch.setenv("ONIX_PORTAL_DB", str(AY._tmp / "portal" / "cuentas.db"))
    P = importlib.reload(importlib.import_module("portal"))
    monkeypatch.setattr(P.os, "geteuid", lambda: 1234)
    assert P._clientes_py("alta", "gus", True) == (True, "")
    assert P._clientes_py("baja", "carlos") == (True, "")
    assert P._clientes_py("baja", "alex")[0] is False
    ll = _llamadas(AY)
    assert ll[0]["args"] == ["alta", "gus", "--con-mi-llave", "--portal"]
    assert ll[1]["args"] == ["baja", "carlos", "--borrar-datos"]


def test_portal_encuentra_su_base(tmp_path, monkeypatch):
    monkeypatch.delenv("ONIX_PORTAL_DB", raising=False)
    monkeypatch.setenv("ONIX_BASE", str(tmp_path))
    monkeypatch.syspath_prepend(str(RAIZ / "nube"))
    P = importlib.reload(importlib.import_module("portal"))
    assert P.DB == tmp_path / "cuentas.db"                    # como antes
    (tmp_path / "portal").mkdir()
    P = importlib.reload(importlib.import_module("portal"))
    assert P.DB == tmp_path / "portal" / "cuentas.db"         # sin root


def test_unidad_del_portal_sin_root():
    sys.path.insert(0, str(RAIZ / "nube"))
    import clientes as C
    u = C.SERVICIOS["onix-portal.service"]
    for linea in ("User=onix-portal", "NoNewPrivileges=yes", "ProtectSystem=strict", "ReadWritePaths=/opt/onix/portal",
                  "ProtectHome=yes", "PrivateDevices=yes", "CapabilityBoundingSet=\n", "SystemCallFilter=@system-service",
                  "RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX"):
        assert linea in u, linea
    assert "User=root" not in u
    a = C.SERVICIOS["onix-portal-ayudante.service"]
    assert "Group=onix-portal" in a and "RuntimeDirectoryMode=0750" in a
    assert "User=root" in C.PORTAL_ROOT                       # la de regreso
