"""El portal con llaves de acceso de verdad (servidor HTTP en un hilo, base temporal): entrar con Face ID, MFA
obligatorio del dueño, que la llave de A no entre a la Ónix de B, y que un reto no se pueda repetir."""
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

from autenticador_falso import Autenticador

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_portal_llaves_"))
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
    for m in ("portal", "portal_llaves"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    P.mandar_correo = lambda *a, **k: None
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                  ("c-alex", "alex@x.com", "Alex", P.hash_clave("clave-larga-de-prueba-1"), "alex", time.time()))
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                  ("c-ana", "ana@x.com", "Ana", P.hash_clave("clave-larga-de-prueba-2"), "ana", time.time()))
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, puerto
    srv.shutdown()


def _post(puerto, ruta, datos, origen="https://onixpin.com", galleta=""):
    h = {"Content-Type": "application/json", "Origin": origen}
    if galleta:
        h["Cookie"] = f"__Host-onix_portal={galleta}"
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(datos).encode(), h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}"), r.headers.get("Set-Cookie") or ""
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}"), ""


def _registrar(P, puerto, cuenta_id, a, origen="https://onixpin.com"):
    galleta = P.nueva_sesion(cuenta_id)
    st, j, _ = _post(puerto, "/api/llave/registro/opciones", {}, origen, galleta)
    assert st == 200, j
    st, j2, _ = _post(puerto, "/api/llave/registro", {"t": j["t"], "credencial": a.crear(j["opciones"], origen),
                                                       "nombre": "iPhone"}, origen, galleta)
    assert st == 200, j2


def test_dueno_sin_segundo_factor_va_a_mfa(portal):
    P, puerto = portal
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/entrar",
                                 json.dumps({"correo": "alex@x.com", "clave": "clave-larga-de-prueba-1", "para": "alex"}).encode(),
                                 {"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        j = json.loads(r.read())
    assert "/mfa?p=" in j["url"]


def test_mfa_con_pendiente_crea_llave_y_sigue(portal):
    P, puerto = portal
    t = P.nuevo_pendiente("c-alex", "mfa", {}, minutos=15)
    a = Autenticador()
    st, j, _ = _post(puerto, "/api/llave/registro/opciones", {"p": t})
    assert st == 200
    st, j2, _ = _post(puerto, "/api/llave/registro", {"t": j["t"], "credencial": a.crear(j["opciones"], "https://onixpin.com")})
    assert st == 200 and j2["seguir"].startswith("/mfa/listo?p=")
    # ya tiene llave: la contraseña sola ya no lo manda a /mfa
    assert not __import__("portal_llaves").falta_segundo_factor(P, P.cuenta_por_id("c-alex"))


def test_entrar_con_llave_desde_su_app(portal):
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a, "https://ana.onixpin.com")
    st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {"para": "ana"}, "https://ana.onixpin.com")
    st, j2, cookie = _post(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://ana.onixpin.com"),
                                                         "para": "ana"}, "https://ana.onixpin.com")
    assert st == 200 and j2["url"].startswith("https://ana.onixpin.com/entrar?sesion=")
    assert not cookie                                     # desde su app no se pone galleta del portal


def test_entrar_con_face_id_en_onixpin_va_a_tu_cuenta(portal):
    """En onixpin.com, en un navegador, Face ID te deja en Tu cuenta (antes abría tu Ónix directo). La app del
    iPhone sigue yendo a tu Ónix."""
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a)
    for ua, espera in (("Mozilla/5.0 (iPhone) Safari/604.1", "/cuenta"),
                       ("Mozilla/5.0 (iPhone) OnixApp/1.0", "https://ana.onixpin.com/entrar?sesion=")):
        st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {})
        st, j2 = _post_h(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://onixpin.com")},
                         {"User-Agent": ua})
        assert st == 200 and j2["url"].startswith(espera), (ua, j2)


def test_reto_no_se_repite(portal):
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a)
    st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {})
    resp = a.firmar(j["opciones"], "https://onixpin.com")
    st1, _, cookie = _post(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": resp})
    st2, _, _ = _post(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": resp})
    assert st1 == 200 and "__Host-onix_portal=" in cookie and st2 == 401


def test_llave_de_ana_no_entra_a_onix_de_alex(portal):
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a)
    st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {"para": "alex"}, "https://alex.onixpin.com")
    st, j2, _ = _post(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://alex.onixpin.com"),
                                                    "para": "alex"}, "https://alex.onixpin.com")
    assert st == 403


def test_origen_falso(portal):
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a)
    for origen in ("https://onixpin.com.evil.mx", "http://onixpin.com", "https://evilonixpin.com"):
        st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {}, origen)
        st, _, _ = _post(puerto, "/api/llave/entrar", {"t": j["t"], "credencial": a.firmar(j["opciones"], origen)}, origen)
        assert st == 401, origen


def test_registrar_sin_sesion_no(portal):
    P, puerto = portal
    st, j, _ = _post(puerto, "/api/llave/registro/opciones", {"slug": "ana", "correo": "ana@x.com"})
    assert st == 401


def test_quitar_ultima_llave_del_dueno_no(portal):
    P, puerto = portal
    g = P.nueva_sesion("c-alex")
    st, j, _ = _post(puerto, "/api/llave/lista", {}, galleta=g)
    assert st == 200 and j["dueno"]
    for ll in j["llaves"][:-1]:
        _post(puerto, "/api/llave/quitar", {"id": ll["id"]}, galleta=g)
    st, j, _ = _post(puerto, "/api/llave/lista", {}, galleta=g)
    st, j2, _ = _post(puerto, "/api/llave/quitar", {"id": j["llaves"][-1]["id"]}, galleta=g)
    assert st == 400


def test_aasa(portal):
    P, puerto = portal
    os.environ["ONIX_APPLE_APP_ID"] = "ABCDE12345.mx.gamz.onix"
    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/.well-known/apple-app-site-association", timeout=5) as r:
        assert json.loads(r.read()) == {"webcredentials": {"apps": ["ABCDE12345.mx.gamz.onix"]}}
    os.environ["ONIX_APPLE_APP_ID"] = "x; rm -rf"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(f"http://127.0.0.1:{puerto}/.well-known/apple-app-site-association", timeout=5)


def _firmados(slug, secreto):
    import hashlib
    import hmac
    ts = str(int(time.time()))
    return {"X-Onix-Slug": slug, "X-Onix-Ts": ts,
            "X-Onix-Firma": hmac.new(secreto.encode(), f"llave|{slug}|{ts}".encode(), hashlib.sha256).hexdigest()}


def _post_h(puerto, ruta, datos, extra, origen="https://onixpin.com"):
    h = {"Content-Type": "application/json", "Origin": origen, **extra}
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(datos).encode(), h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


class _SinSeguir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def test_dueno_con_llave_confirma_con_face_id(portal):
    P, puerto = portal
    PL = __import__("portal_llaves")
    a = Autenticador()
    _registrar(P, puerto, "c-alex", a)
    paso = PL.paso_del_dueno(P, P.cuenta_por_id("c-alex"), {})
    p = paso.split("p=")[1]
    # con la contraseña sola NO se puede agregar otra llave (el ladrón de contraseñas no se mete su propia llave)
    st, _, _ = _post(puerto, "/api/llave/registro/opciones", {"p": p})
    assert st == 401
    # la llave de otra cuenta no sirve para el paso del dueño
    b = Autenticador()
    _registrar(P, puerto, "c-ana", b)
    st, j, _ = _post(puerto, "/api/llave/paso/opciones", {"p": p})
    st, _, _ = _post(puerto, "/api/llave/paso", {"t": j["t"], "credencial": b.firmar(j["opciones"], "https://onixpin.com")})
    assert st == 401
    st, j, _ = _post(puerto, "/api/llave/paso/opciones", {"p": p})
    assert st == 200 and j["opciones"]["allowCredentials"]
    st, j2, _ = _post(puerto, "/api/llave/paso", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://onixpin.com")})
    assert st == 200 and j2["seguir"].startswith("/mfa/listo?p=")
    # /mfa/listo con el pendiente viejo («mfa») no termina la entrada: solo con el pase nuevo
    abridor = urllib.request.build_opener(_SinSeguir)
    try:
        r = abridor.open(f"http://127.0.0.1:{puerto}/mfa/listo?p={p}", timeout=5)
        loc = r.headers.get("Location") or ""
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") or ""
    assert loc.endswith("/entrar")
    # en la web termina en Tu cuenta (con sesión); desde la app del iPhone, en su Ónix
    for ua, espera in (("Mozilla/5.0 (Macintosh) Safari/605.1.15", "/cuenta"),
                       ("Mozilla/5.0 (iPhone) OnixApp/1.0", "https://alex.onixpin.com/entrar?sesion=")):
        paso = PL.paso_del_dueno(P, P.cuenta_por_id("c-alex"), {})
        pp = paso.split("p=")[1]
        st, j, _ = _post(puerto, "/api/llave/paso/opciones", {"p": pp})
        st, j3, _ = _post(puerto, "/api/llave/paso", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://onixpin.com")})
        req = urllib.request.Request(f"http://127.0.0.1:{puerto}{j3['seguir']}", headers={"User-Agent": ua})
        try:
            r = abridor.open(req, timeout=5)
            loc, galleta = r.headers.get("Location") or "", r.headers.get("Set-Cookie") or ""
        except urllib.error.HTTPError as e:
            loc, galleta = e.headers.get("Location") or "", e.headers.get("Set-Cookie") or ""
        assert loc.startswith(espera), (ua, loc)
        if espera == "/cuenta":
            assert P.GALLETA in galleta


def test_firmadas_de_su_onix(portal):
    P, puerto = portal
    a = Autenticador()
    _registrar(P, puerto, "c-ana", a, "https://ana.onixpin.com")
    # sin firma o con la firma de otra Ónix: nada
    st, _ = _post_h(puerto, "/api/llave/actividad", {}, {})
    assert st == 401
    st, _ = _post_h(puerto, "/api/llave/actividad", {}, _firmados("ana", "s-dueno"))
    assert st == 401
    st, j = _post_h(puerto, "/api/llave/actividad", {}, _firmados("ana", "s-ana"))
    assert st == 200 and any("llave" in x["texto"] for x in j["actividad"])
    # reautenticar con Face ID: la llave de ana sirve para ana, no para alex
    st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {}, "https://ana.onixpin.com")
    st, r = _post_h(puerto, "/api/llave/verificar", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://ana.onixpin.com")},
                    _firmados("alex", "s-dueno"), "https://ana.onixpin.com")
    assert st == 401
    st, j, _ = _post(puerto, "/api/llave/entrar/opciones", {}, "https://ana.onixpin.com")
    st, r = _post_h(puerto, "/api/llave/verificar", {"t": j["t"], "credencial": a.firmar(j["opciones"], "https://ana.onixpin.com")},
                    _firmados("ana", "s-ana"), "https://ana.onixpin.com")
    assert st == 200 and r["ok"]
    st, r = _post_h(puerto, "/api/llave/clave", {"clave": "otra"}, _firmados("ana", "s-ana"))
    assert st == 401
    st, r = _post_h(puerto, "/api/llave/clave", {"clave": "clave-larga-de-prueba-2"}, _firmados("ana", "s-ana"))
    assert st == 200 and r["ok"]
    # el segundo paso es solo del dueño
    st, r = _post_h(puerto, "/api/llave/segundo_paso", {}, _firmados("ana", "s-ana"))
    assert st == 403
    st, r = _post_h(puerto, "/api/llave/segundo_paso", {}, _firmados("alex", "s-dueno"))
    assert st == 200 and "/mfa?p=" in r["url"]


def test_baja_con_gracia_y_mis_datos(portal):
    P, puerto = portal
    PL = __import__("portal_llaves")
    st, r = _post_h(puerto, "/api/llave/mis_datos", {}, _firmados("ana", "s-ana"))
    assert st == 200 and r["datos"]["cuenta"]["correo"] == "ana@x.com"
    assert "hash" not in r["datos"]["cuenta"] and "totp" not in r["datos"]["cuenta"]
    st, r = _post_h(puerto, "/api/llave/baja", {"accion": "pedir"}, _firmados("alex", "s-dueno"))
    assert st == 403                                             # la Ónix del dueño no se borra desde la app
    st, r = _post_h(puerto, "/api/llave/baja", {"accion": "pedir"}, _firmados("ana", "s-ana"))
    assert st == 200 and r["vence"] > time.time() + 6.9 * 86400
    assert PL.revisar_bajas(P) == 0 and P.cuenta_por_id("c-ana")  # todavía no: 7 días
    st, r = _post_h(puerto, "/api/llave/baja", {"accion": "cancelar"}, _firmados("ana", "s-ana"))
    assert st == 200 and r["vence"] is None
    st, r = _post_h(puerto, "/api/llave/baja", {"accion": "pedir"}, _firmados("ana", "s-ana"))
    with P.con() as c:                                           # pasaron los 7 días
        c.execute("UPDATE bajas SET vence = ? WHERE cuenta = 'c-ana'", (time.time() - 1,))
    borradas = []
    original = P.eliminar_cuenta
    P.eliminar_cuenta = lambda c: borradas.append(c["id"])
    try:
        assert PL.revisar_bajas(P) == 1 and borradas == ["c-ana"]
    finally:
        P.eliminar_cuenta = original
