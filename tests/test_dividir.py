"""Dividir gastos: un grupo con link que abre cualquiera (con o sin Ónix), saldos en centavos exactos, quién le paga
a quién para quedar a mano, y que solo una Ónix firmada vea «tus grupos»."""
import hashlib
import hmac
import importlib
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_dividir_"))
    (tmp / "secretos").mkdir()
    (tmp / "clientes.json").write_text(json.dumps({
        "dominio": "onixpin.com",
        "dueno": {"slug": "alex", "portal_secreto": "s-dueno", "host_publico": "alex.onixpin.com"},
        "clientes": {"ana": {"portal_secreto": "s-ana", "host_publico": "ana.onixpin.com", "puerto": 1}},
    }))
    os.environ["ONIX_BASE"] = str(tmp)
    os.environ["ONIX_PORTAL_DB"] = str(tmp / "cuentas.db")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    os.environ["ONIX_PORTAL_PUERTO"] = str(puerto)
    sys.path.insert(0, str(RAIZ / "nube"))
    for m in ("portal", "portal_llaves", "portal_dividir"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    P.mandar_correo = lambda *a, **k: None
    with P.con() as c:
        for cid, correo, nombre, slug in (("c-alex", "alex@x.com", "Alex", "alex"), ("c-ana", "ana@x.com", "Ana", "ana")):
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                      (cid, correo, nombre, "x", slug, time.time()))
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, puerto
    srv.shutdown()


def _firma(slug, sec):
    ts = str(int(time.time()))
    return {"X-Onix-Slug": slug, "X-Onix-Ts": ts,
            "X-Onix-Firma": hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest()}


def _post(puerto, ruta, datos, h=None):
    hs = {"Content-Type": "application/json", "X-Onix": "1", **(h or {})}
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(datos).encode(), hs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_cuentas_exactas():
    sys.path.insert(0, str(RAIZ / "nube"))
    import portal_dividir as PD
    assert PD.centavos("350") == 35000 and PD.centavos("$1,200.50") == 120050 and PD.centavos("0") is None
    assert PD.centavos("abc") is None and PD.centavos("-5") is None
    assert PD.repartir(10000, ["a", "b", "c"]) == {"a": 3334, "b": 3333, "c": 3333}
    s = PD.saldos(["a", "b", "c"], [{"pago": "a", "monto": 30000, "entre": PD.repartir(30000, ["a", "b", "c"])},
                                    {"pago": "b", "monto": 6000, "entre": {"c": 6000}}])
    assert sum(s.values()) == 0 and s == {"a": 20000, "b": -4000, "c": -16000}
    sug = PD.sugerencias(s)
    assert {(x["de"], x["a"], x["monto"]) for x in sug} == {("c", "a", 16000), ("b", "a", 4000)}


def test_grupo_de_punta_a_punta(portal):
    P, puerto = portal
    st, j = _post(puerto, "/api/dividir", {"accion": "crear", "nombre": "Viaje a Tequis", "yo": "Alex"}, _firma("alex", "s-dueno"))
    assert st == 200 and j["ok"], j
    token = j["token"]
    assert j["grupos"][0]["nombre"] == "Viaje a Tequis"
    # alguien sin Ónix abre el link
    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/dividir/{token}", timeout=10) as r:
        html = r.read().decode()
    assert "Viaje a Tequis" in html and "noindex" in html
    st, v = _post(puerto, f"/api/dividir/{token}", {"accion": "miembro", "nombre": "Rodrigo"})
    assert st == 200 and len(v["miembros"]) == 2
    alex = next(m["id"] for m in v["miembros"] if m["nombre"] == "Alex")
    osv = next(m["id"] for m in v["miembros"] if m["nombre"] == "Rodrigo")
    st, v = _post(puerto, f"/api/dividir/{token}", {"accion": "gasto", "que": "Cena", "monto": "600", "pago": alex,
                                                   "entre": [alex, osv]})
    assert st == 200 and v["saldos"] == {alex: 30000, osv: -30000}
    assert v["sugerencias"] == [{"de": osv, "a": alex, "monto": 30000}]
    st, v = _post(puerto, f"/api/dividir/{token}", {"accion": "pago", "de": osv, "a": alex, "monto": "300"})
    assert v["saldos"] == {alex: 0, osv: 0} and v["sugerencias"] == []
    # Ana se une desde su Ónix como Rodrigo... no: como ella misma
    st, j = _post(puerto, "/api/dividir", {"accion": "unir", "token": token, "yo": "Ana"}, _firma("ana", "s-ana"))
    assert st == 200 and j["grupos"][0]["token"] == token
    # el slug de nadie sale en la vista
    st, v = _post(puerto, f"/api/dividir/{token}", {"accion": "ver"})
    assert all(set(m) == {"id", "nombre", "onix"} for m in v["miembros"])
    assert [m["onix"] for m in v["miembros"]] == [True, False, True]


def test_sin_firma_no_hay_grupos_y_sin_encabezado_no_escribe(portal):
    P, puerto = portal
    st, j = _post(puerto, "/api/dividir", {"accion": "mios"})
    assert st == 403
    st, j = _post(puerto, "/api/dividir", {"accion": "mios"}, _firma("ana", "s-mala"))
    assert st == 403
    # un formulario de otro sitio no puede poner X-Onix
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/dividir/" + "a" * 24, b"{}",
                                 {"Content-Type": "application/json"}, method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=10)
    assert e.value.code == 400


def test_link_inventado_no_existe(portal):
    P, puerto = portal
    st, j = _post(puerto, "/api/dividir/" + "x" * 24, {"accion": "ver"})
    assert st == 404
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(f"http://127.0.0.1:{puerto}/dividir/" + "x" * 24, timeout=10)
    assert e.value.code == 404


def test_nombres_no_se_pintan_como_html(portal):
    P, puerto = portal
    st, j = _post(puerto, "/api/dividir", {"accion": "crear", "nombre": "<img src=x onerror=alert(1)>", "yo": "G"},
                  _firma("alex", "s-dueno"))
    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/dividir/{j['token']}", timeout=10) as r:
        html = r.read().decode()
    assert "<img src=x" not in html and "&lt;img" in html


def test_gasto_mal_hecho_dice_que_corregir(portal):
    P, puerto = portal
    st, j = _post(puerto, "/api/dividir", {"accion": "crear", "nombre": "Casa", "yo": "Alex"}, _firma("alex", "s-dueno"))
    st, v = _post(puerto, f"/api/dividir/{j['token']}", {"accion": "ver"})
    yo = v["miembros"][0]["id"]
    for malo, texto in (({"monto": "abc", "que": "x", "pago": yo, "entre": [yo]}, "cuánto"),
                        ({"monto": "10", "que": "x", "pago": "nadie", "entre": [yo]}, "quién pagó"),
                        ({"monto": "10", "que": "x", "pago": yo, "entre": []}, "entre quiénes")):
        st, e = _post(puerto, f"/api/dividir/{j['token']}", {"accion": "gasto", **malo})
        assert st == 400 and texto in e["error"].lower(), e


def test_tu_onix_pasa_al_portal_firmado(monkeypatch, tmp_path):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S
    vistos = []
    monkeypatch.setattr(S, "CFG", {"portal_url": "https://onixpin.com", "usuario": "Alex", "slug": "alex", "portal_secreto": "x"})

    def al_portal(cfg, ruta, datos, firmado=False, espera=20, extra=None, **k):
        vistos.append((ruta, dict(datos), firmado, extra))
        return 200, {"ok": True, "token": "T" * 24, "grupos": [{"token": "T" * 24, "nombre": "Casa"}]}
    monkeypatch.setattr(S.SA, "al_portal", al_portal)
    j, cod = S.dividir({"accion": "crear", "nombre": "Casa"})
    assert cod == 200 and j["url"] == "https://onixpin.com/dividir/" + "T" * 24
    assert vistos[-1][0] == "/api/dividir" and vistos[-1][2] and vistos[-1][1]["yo"] == "Alex"
    # pegar el link completo también sirve
    S.dividir({"accion": "gasto", "token": "https://onixpin.com/dividir/" + "A" * 24, "monto": "10"})  # secreto-ok (de prueba)
    assert vistos[-1][0] == "/api/dividir/" + "A" * 24 and vistos[-1][3] == {"X-Onix": "1"} and vistos[-1][2]
    j, cod = S.dividir({"accion": "unir", "token": "basura"})
    assert cod == 400
