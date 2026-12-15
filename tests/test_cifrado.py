"""Tokens de Google/Spotify cifrados en el portal: una llave por cliente envuelta con la maestra (600, en secretos/),
lo de antes se cifra solo, un token copiado a otro cliente no abre y al dar de baja ya no se puede abrir."""
import importlib
import json
import os
import sqlite3
import stat
import sys
import tempfile
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
import cifrado as CI  # noqa: E402


def _db():
    c = sqlite3.connect(":memory:")
    CI.preparar(c)
    return c


def test_ida_y_vuelta(tmp_path):
    c = _db()
    v = CI.cifrar(c, tmp_path, "ana", "google", "1//refresh-de-ana")
    assert v.startswith("v1:") and "refresh-de-ana" not in v
    assert CI.descifrar(c, tmp_path, "ana", "google", v) == "1//refresh-de-ana"
    assert stat.S_IMODE((tmp_path / "llave_maestra").stat().st_mode) == 0o600
    # copiado a otro cliente o a otra red: no abre
    assert CI.descifrar(c, tmp_path, "beto", "google", v) is None
    assert CI.descifrar(c, tmp_path, "ana", "spotify", v) is None
    # la llave de ana en la base va envuelta (no se ve en claro)
    envuelta = c.execute("SELECT envuelta FROM llaves_cliente WHERE dueno = 'ana'").fetchone()[0]
    assert len(envuelta) > 40
    # baja: sin su llave ya no se abre
    CI.olvidar(c, "ana")
    assert CI.descifrar(c, tmp_path, "ana", "google", v) is None


def test_otra_maestra_no_abre(tmp_path):
    c = _db()
    v = CI.cifrar(c, tmp_path / "a", "ana", "google", "x")
    with pytest.raises(Exception):
        CI._llave_de(c, tmp_path / "b", "ana")          # con otra maestra la llave envuelta no se abre
    assert CI.descifrar(c, tmp_path / "b", "ana", "google", v) is None


def test_portal_migra_y_lee(tmp_path):
    (tmp_path / "secretos").mkdir()
    (tmp_path / "clientes.json").write_text(json.dumps({"dominio": "onixpin.com", "clientes": {"ana": {"portal_secreto": "s"}}}))
    os.environ["ONIX_BASE"] = str(tmp_path)
    os.environ["ONIX_PORTAL_DB"] = str(tmp_path / "cuentas.db")
    for m in ("portal", "portal_llaves"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    with P.con() as c:                                  # como estaba antes: en claro
        c.execute("INSERT INTO conexiones VALUES ('ana', 'spotify', 'tok-claro-spotify', 'ana@x.com', ?)", (time.time(),))
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada, google_refresh) "
                  "VALUES ('c1', 'ana@x.com', 'Ana', '', 'ana', ?, 1, 'tok-claro-google')", (time.time(),))
    P.preparar()                                        # al arrancar se cifra
    with P.con() as c:
        fila = c.execute("SELECT refresh FROM conexiones WHERE slug = 'ana'").fetchone()[0]
        g = c.execute("SELECT google_refresh FROM cuentas WHERE id = 'c1'").fetchone()[0]
    assert fila.startswith("v1:") and g.startswith("v1:")
    assert P.conexion("ana", "spotify") == ("tok-claro-spotify", "ana@x.com")
    assert P.conexion("ana", "google")[0] == "tok-claro-google"
    P.guardar_conexion("ana", "google", "tok-nuevo", "ana@x.com")
    assert P.conexion("ana", "google")[0] == "tok-nuevo"
    crudo = (tmp_path / "cuentas.db").read_bytes()
    assert b"tok-nuevo" not in crudo and b"tok-claro" not in crudo
    # la cuenta se borra: su llave también
    P.eliminar_cuenta(P.cuenta_por_id("c1"))
    with P.con() as c:
        assert not c.execute("SELECT 1 FROM llaves_cliente WHERE dueno IN ('ana', 'cuenta:c1')").fetchall()
