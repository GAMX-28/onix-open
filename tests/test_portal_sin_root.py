"""clientes.py asegurar-portal (la migración del portal a su usuario sin root) y publicar_dueno (tu app por
onixpin.com), con todo lo de root simulado en una carpeta temporal."""
import json
import os
import stat
import sys
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "nube"))
import clientes as C   # noqa: E402


@pytest.fixture()
def nube(tmp_path, monkeypatch):
    base = tmp_path / "opt"
    (base / "secretos").mkdir(parents=True)
    for n in ("correo.json", "google.json", "invitados.json", "otra_cosa.json"):
        (base / "secretos" / n).write_text("{}")
        os.chmod(base / "secretos" / n, 0o600)
    (base / "secretos" / "apple.json").write_text(json.dumps({"key_path": str(tmp_path / "fuera" / "AuthKey.p8")}))
    (tmp_path / "fuera").mkdir()
    (tmp_path / "fuera" / "AuthKey.p8").write_text("llave")
    (base / "cuentas.db").write_bytes(b"base")
    (base / "clientes.json").write_text(json.dumps({"portal": True, "dominio": "onixpin.com", "modo": "cloudflare",
                                                    "clientes": {}, "dueno": {"slug": "alex", "host": "x.ts.net:8443"}}))
    etc = tmp_path / "etc"
    etc.mkdir()
    llamadas = []
    monkeypatch.setattr(C, "BASE", base)
    monkeypatch.setattr(C, "SECRETOS", base / "secretos")
    monkeypatch.setattr(C, "REGISTRO", base / "clientes.json")
    monkeypatch.setattr(C, "PORTAL_DATOS", base / "portal")
    monkeypatch.setattr(C.os, "geteuid", lambda: 0)
    monkeypatch.setattr(C.os, "chown", lambda *a, **k: None)
    monkeypatch.setattr(C.os, "fchown", lambda *a, **k: None)
    monkeypatch.setattr(C, "_gid", lambda n: os.getgid())
    monkeypatch.setattr(C, "sh", lambda *a, **k: llamadas.append(a) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    escritos = {}

    def escribir(ruta, texto, dueno=None, modo=0o600):
        escritos[str(ruta)] = texto
    monkeypatch.setattr(C, "escribir", escribir)
    import pwd
    yo = pwd.getpwuid(os.getuid())
    monkeypatch.setattr(pwd, "getpwnam", lambda n: yo)
    ns = types.SimpleNamespace(base=base, llamadas=llamadas, escritos=escritos, tmp=tmp_path)
    return ns


def test_migra_y_deja_solo_lo_suyo(nube, monkeypatch):
    monkeypatch.setattr(C, "_portal_contesta", lambda espera=25: True)
    assert C.asegurar_portal() is True
    b = nube.base
    assert (b / "portal" / "cuentas.db").read_bytes() == b"base" and not (b / "cuentas.db").exists()
    modo = lambda p: stat.S_IMODE(p.stat().st_mode)
    for n in ("correo.json", "google.json", "invitados.json", "pimienta", "AuthKey.p8"):
        assert modo(b / "secretos" / n) == 0o640, n
    assert modo(b / "secretos" / "otra_cosa.json") == 0o600          # lo que no es del portal sigue solo de root
    assert modo(b / "secretos") == 0o710 and modo(b / "portal") == 0o700
    assert len((b / "secretos" / "pimienta").read_bytes()) == 32
    assert "User=onix-portal" in nube.escritos["/etc/systemd/system/onix-portal.service"]
    assert "onix-portal-ayudante.service" in " ".join(nube.escritos)
    assert C.ruta_cuentas() == b / "portal" / "cuentas.db"


def test_si_no_contesta_regresa_la_de_root(nube, monkeypatch):
    monkeypatch.setattr(C, "_portal_contesta", lambda espera=25: False)
    assert C.asegurar_portal() is False
    assert nube.escritos["/etc/systemd/system/onix-portal.service"] == C.PORTAL_ROOT
    # la base ya quedó en su carpeta y el portal de root también la encuentra ahí
    assert C.ruta_cuentas() == nube.base / "portal" / "cuentas.db"


def test_sin_portal_no_hace_nada(nube, monkeypatch):
    r = json.loads((nube.base / "clientes.json").read_text())
    r["portal"] = False
    (nube.base / "clientes.json").write_text(json.dumps(r))
    assert C.asegurar_portal() is None
    assert (nube.base / "cuentas.db").exists() and not nube.escritos


def test_tu_app_por_tu_dominio(nube, monkeypatch):
    (nube.tmp / "panel").mkdir()
    monkeypatch.setattr(C, "Path", lambda p: nube.tmp / "panel" / "servidor.py" if str(p) == "/opt/onix-nube/servidor.py"
                        else Path(p))
    (nube.tmp / "panel" / "servidor.py").write_text("")
    tunel = []
    monkeypatch.setattr(C, "escribir_tunel", lambda: tunel.append(1))
    C.publicar_dueno()
    r = json.loads((nube.base / "clientes.json").read_text())
    assert r["dueno"]["host_publico"] == "alex.onixpin.com"
    assert ("cloudflared", "tunnel", "route", "dns", "onix", "alex.onixpin.com") in nube.llamadas
    assert tunel == [1]
    C.publicar_dueno()                                   # la segunda vez no reinicia el túnel
    assert tunel == [1]
