"""La entrada web con Google y el segundo paso por código al correo (nube/entrega.py): el pase sirve una vez y caduca;
el código es de un solo uso, caduca, aguanta 5 intentos y se reenvía 3 veces como mucho; sin la galleta del paso no
sirve; otra cuenta u otra Ónix no pueden; la web nunca ofrece Face ID; el portal manda al dueño web a su Ónix (no a
llaves). También: el rpId de las llaves es el dominio del portal y los subdominios son origen válido."""
import importlib
import io
import json
import os
import re
import socket
import sys
import tempfile
import time
import types
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
import entrega as EN  # noqa: E402

SECRETO = "s-dueno-de-prueba"


def _n():
    import secrets
    return secrets.token_urlsafe(32)


# ------------------------------------------------------------------ el pase y la entrega
def test_pase_una_vez_y_caduca():
    n = _n()
    pase = EN.firmar(SECRETO, "alex@x.com", EN.huella(n), {"llaves": True})
    d = EN.revisar(SECRETO, pase, ["alex@x.com"])
    assert d and d["h"] == EN.huella(n) and d["factores"]["llaves"] is True
    assert EN.revisar(SECRETO, pase, ["alex@x.com"]) is None                 # una sola vez
    viejo = EN.firmar(SECRETO, "alex@x.com", EN.huella(_n()), {}, ahora=time.time() - 600)
    assert EN.revisar(SECRETO, viejo) is None                                  # caducó


def test_pase_de_otra_onix_o_de_otra_cuenta_no():
    pase = EN.firmar("s-ana", "ana@x.com", EN.huella(_n()), {})
    assert EN.revisar(SECRETO, pase) is None                                  # firmado para la Ónix de Ana
    pase = EN.firmar(SECRETO, "ana@x.com", EN.huella(_n()), {})
    assert EN.revisar(SECRETO, pase, ["alex@x.com"]) is None                  # en la Ónix de Alex solo sus correos
    import hmac
    cuerpo = pase.split(".")[0]                                               # llave derivada: una Ónix vieja no firma igual
    assert pase.split(".")[1] != hmac.new(SECRETO.encode(), cuerpo.encode(), "sha256").hexdigest()
    assert EN.revisar(SECRETO, pase[:-2] + "00") is None                      # firma cambiada


def test_recoger_una_vez_con_el_secreto_y_caduca():
    n = _n()
    assert EN.anotar(EN.revisar(SECRETO, EN.firmar(SECRETO, "alex@x.com", EN.huella(n), {})))
    assert EN.recoger(_n()) is None                                           # otro secreto
    assert EN.recoger(EN.huella(n)) is None                                   # la huella sola no sirve
    g, e = EN.recoger(n)
    assert e["correo"] == "alex@x.com" and EN.paso(g)
    assert EN.recoger(n) is None                                              # una sola vez
    n2 = _n()
    EN.anotar(EN.revisar(SECRETO, EN.firmar(SECRETO, "alex@x.com", EN.huella(n2), {})), ahora=time.time() - EN.TTL_ENTREGA - 5)
    assert EN.recoger(n2) is None                                             # caducó


# ------------------------------------------------------------------ el código (por correo)
def test_codigo_un_solo_uso_atado_a_su_galleta_y_caduca():
    g = EN.nuevo_paso("alex@x.com", {})
    otro = EN.nuevo_paso("alex@x.com", {})
    c, err = EN.nuevo_codigo(g)
    assert c and re.fullmatch(r"\d{6}", c) and not err
    assert not EN.codigo_ok(otro, c)                                          # con otra galleta no sirve
    assert not EN.codigo_ok("", c)
    assert EN.codigo_ok(g, c)
    assert not EN.codigo_ok(g, c)                                             # un solo uso
    g2 = EN.nuevo_paso("alex@x.com", {})
    c2, _ = EN.nuevo_codigo(g2, ahora=time.time() - EN.TTL_CODIGO - 5)
    assert not EN.codigo_ok(g2, c2)                                           # caducó (5 min)
    assert c not in json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "factores"} for k, v in EN._pasos.items()})


def test_reenvio_limitado():
    g = EN.nuevo_paso("alex@x.com", {})
    t = time.time()
    assert EN.nuevo_codigo(g, ahora=t)[0]
    c, err = EN.nuevo_codigo(g, ahora=t + 5)
    assert not c and "Espera" in err                                          # 30 s entre uno y otro
    viejo = EN.nuevo_codigo(g, ahora=t + 31)[0]
    nuevo = EN.nuevo_codigo(g, ahora=t + 62)[0]
    assert viejo and nuevo
    c, err = EN.nuevo_codigo(g, ahora=t + 100)
    assert not c and "3 códigos" in err                                       # 3 envíos como mucho
    assert not EN.codigo_ok(g, viejo, ahora=t + 63)                           # el anterior ya no sirve
    assert EN.codigo_ok(g, nuevo, ahora=t + 63)


def test_opciones_web_sin_face_id_y_sin_bajar_el_mfa():
    p = {"factores": {"llaves": True, "totp": True, "clave": True}, "mail": True, "mail_a": "a•••@x.com", "via": "google"}
    o = EN.opciones(p, True, True)
    assert o == {"correo": True, "a": "a•••@x.com", "aviso": "", "codigo": True, "clave": True}
    assert "faceid" not in o and "libre" not in o                             # nadie entra sin segundo paso
    assert EN.opciones({"factores": {"clave": True}, "via": "clave"}, True, True)["clave"] is False     # ya la puso


# ------------------------------------------------------------------ las rutas, con un manejador de mentiras
class _H:
    def __init__(self, ruta, metodo="POST", cuerpo=None, galleta="", x_onix=True):
        self.path = ruta
        crudo = json.dumps(cuerpo or {}).encode()
        self.rfile = io.BytesIO(crudo)
        self.headers = {"Content-Length": str(len(crudo)), "Origin": "https://alex.onixpin.com"}
        if x_onix:
            self.headers["X-Onix"] = "1"
        if galleta:
            self.headers["Cookie"] = f"{EN.GALLETA}={galleta}"
        self.wfile = io.BytesIO()
        self.estado, self.cab, self._j, self.html, self.entro = None, [], None, None, False

    @property
    def json(self):
        return self._j if self._j is not None else json.loads(self.wfile.getvalue() or b"{}")

    def _largo(self, tope):
        return int(self.headers.get("Content-Length") or 0)

    def _ip(self):
        return "203.0.113.9"

    def _json(self, obj, codigo=200):
        self.estado, self._j = codigo, obj

    def _html(self, cuerpo, codigo=200, extra=()):
        self.estado, self.html = codigo, cuerpo

    def send_response(self, c):
        self.estado = c

    def send_header(self, k, v):
        self.cab.append((k, v))

    def end_headers(self):
        pass

    def _poner_galleta(self, verificado=False):
        self.entro = True
        self.verificado = verificado          # con el código del correo: ese dispositivo ya quedó confirmado

    def galleta_paso(self):
        for k, v in self.cab:
            if k == "Set-Cookie" and v.startswith(EN.GALLETA + "=") and "Max-Age=0" not in v:
                return v.split(";")[0].split("=", 1)[1]
        return ""


def _servidor(dueno=True, clave="clave-panel-de-prueba"):
    S = types.SimpleNamespace(CFG={"portal_secreto": SECRETO, "slug": "alex", "portal_url": "https://onixpin.com",
                                   "entrar_con_clave": dueno, "dueno_correos": ["alex@x.com"] if dueno else [],
                                   "clave_panel": clave if dueno else ""},
                              _fallos=[], con=None, _candado=None, _igual=lambda a, b: a == b)
    llamadas = []

    def al_portal(cfg, ruta, datos, firmado=False, origen="", ip="", espera=20):
        llamadas.append(ruta)
        if ruta == "/api/llave/codigo":
            return (200, {"ok": True}) if datos.get("codigo") == "111222" else (401, {"ok": False})
        if ruta == "/api/llave/clave":                                       # la contraseña de su cuenta de onixpin.com
            return (200, {"ok": True}) if datos.get("clave") == "clave-de-su-cuenta" else (401, {"ok": False})
        return 401, {"ok": False}
    SA = types.SimpleNamespace(al_portal=al_portal, anotar=lambda *a, **k: None)
    return S, SA, llamadas


class _Correo:
    """El portal de mentiras: guarda los códigos que le pidieron mandar."""
    def __init__(self, sale=True, error="Falta configurar el correo de Ónix (Resend)."):
        self.codigos, self.sale, self.error = [], sale, error

    def __call__(self, codigo):
        self.codigos.append(codigo)
        return {"ok": True, "correo": "a•••@x.com"} if self.sale else {"ok": False, "error": self.error}

    def codigo(self):
        return self.codigos[-1]


def _hasta_paso(S, SA, factores, cel, correo="alex@x.com"):
    n = _n()
    pase = EN.firmar(SECRETO, correo, EN.huella(n), factores)
    h = _H(f"/entrar/entrega?e={pase}", "GET")
    assert EN.atender(h, S, "/entrar/entrega", "GET", SA, cel) and h.estado == 200
    h = _H("/entrar/entrega/recoger", cuerpo={"n": n})
    EN.atender(h, S, "/entrar/entrega/recoger", "POST", SA, cel)
    return h


def test_codigo_por_correo_da_sesion_y_recoger_no(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    S, SA, _ = _servidor()
    cel = _Correo()
    h = _hasta_paso(S, SA, {"llaves": True}, cel)
    j, g = h.json, h.galleta_paso()
    assert j["listo"] and j["pasos"]["correo"] and j["pasos"]["a"] == "a•••@x.com" and not h.entro and g
    assert "faceid" not in j["pasos"]                                          # la web no ofrece Face ID
    assert len(cel.codigos) == 1 and re.fullmatch(r"\d{6}", cel.codigo())    # al portal solo va el código
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": cel.codigo()})            # sin la galleta del paso: nada
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
    assert h.estado == 401 and not h.entro
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": "000000" if cel.codigo() != "000000" else "111111"}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
    assert h.estado == 401 and not h.entro
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": cel.codigo()}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
    assert h.estado == 200 and h.entro and h.verificado                     # el código del correo ya confirma el dispositivo
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": cel.codigo()}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
    assert h.estado == 401 and not h.entro                                    # el paso ya se cerró


def test_cinco_intentos_y_se_acaba(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    S, SA, _ = _servidor()
    cel = _Correo()
    h = _hasta_paso(S, SA, {}, cel)
    g, bueno = h.galleta_paso(), cel.codigo()
    malo = "000000" if bueno != "000000" else "111111"
    for _ in range(EN.MAX_INTENTOS):
        h = _H("/entrar/entrega/correo", cuerpo={"codigo": malo}, galleta=g)
        EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
        assert h.estado == 401
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": bueno}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, cel)
    assert h.estado == 401 and not h.entro                                    # 5 errores: ese paso se acabó


def test_reenviar_por_la_ruta(monkeypatch):
    S, SA, _ = _servidor()
    cel = _Correo()
    g = _hasta_paso(S, SA, {}, cel).galleta_paso()
    h = _H("/entrar/entrega/reenviar", galleta=g)
    EN.atender(h, S, "/entrar/entrega/reenviar", "POST", SA, cel)
    assert h.estado == 429 and "Espera" in h.json["error"] and len(cel.codigos) == 1


def test_correo_no_salio_lo_dice_y_deja_alternativas(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    S, SA, llamadas = _servidor()
    sin = _Correo(sale=False)
    h = _hasta_paso(S, SA, {"totp": True}, sin)
    p, g = h.json["pasos"], h.galleta_paso()
    assert p["correo"] is False and "Resend" in p["aviso"] and p["codigo"] and p["clave"] and not h.entro
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": sin.codigo()}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, sin)
    assert h.estado == 400 and not h.entro                                   # no salió: ese código no vale
    h = _H("/entrar/entrega/codigo", cuerpo={"codigo": "111222"}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/codigo", "POST", SA, sin)
    assert h.estado == 200 and h.entro and "/api/llave/codigo" in llamadas
    h = _hasta_paso(S, SA, {}, sin)                                           # dueño sin correo ni código: su contraseña
    p, g = h.json["pasos"], h.galleta_paso()
    assert p["correo"] is False and p["clave"] and not p["codigo"] and not h.entro
    # con portal es la de su cuenta (antes le revisaba la vieja del panel y la suya salía «No es correcto»)
    h = _H("/entrar/entrega/clave", cuerpo={"clave": "clave-panel-de-prueba"}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/clave", "POST", SA, sin)
    assert h.estado == 401 and not h.entro
    h = _H("/entrar/entrega/clave", cuerpo={"clave": "clave-de-su-cuenta"}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/clave", "POST", SA, sin)
    assert h.estado == 200 and h.entro and "/api/llave/clave" in llamadas


def test_reintentar_cuando_el_correo_ya_salio_cambia_la_pantalla(monkeypatch):
    S, SA, _ = _servidor()
    envio = _Correo(sale=False)
    g = _hasta_paso(S, SA, {}, envio).galleta_paso()
    envio.sale = True
    EN._pasos[EN._k(g)]["envios"] = [time.time() - 40]                        # ya pasaron los 30 s
    h = _H("/entrar/entrega/reenviar", galleta=g)
    EN.atender(h, S, "/entrar/entrega/reenviar", "POST", SA, envio)
    assert h.estado == 200 and h.json["correo"] == "a•••@x.com"
    h = _H("/entrar/entrega/correo", cuerpo={"codigo": envio.codigo()}, galleta=g)
    EN.atender(h, S, "/entrar/entrega/correo", "POST", SA, envio)
    assert h.estado == 200 and h.entro


def test_cliente_siempre_da_segundo_paso():
    S, SA, _ = _servidor(dueno=False)
    h = _hasta_paso(S, SA, {}, _Correo(sale=False), correo="ana@x.com")
    assert not h.entro and not h.json.get("entro")                            # ya no entra solo con Google
    h = _hasta_paso(S, SA, {}, _Correo(), correo="ana@x.com")
    assert h.json["pasos"]["correo"] and not h.entro


def test_sin_encabezado_o_de_otra_cuenta():
    S, SA, _ = _servidor()
    h = _H("/entrar/entrega/recoger", cuerpo={"n": _n()}, x_onix=False)
    EN.atender(h, S, "/entrar/entrega/recoger", "POST", SA, _Correo())
    assert h.estado == 403                                                    # otra página no puede preguntar
    pase = EN.firmar(SECRETO, "ana@x.com", EN.huella(_n()), {"llaves": True})
    h = _H(f"/entrar/entrega?e={pase}", "GET")
    EN.atender(h, S, "/entrar/entrega", "GET", SA, _Correo())
    assert h.estado == 401                                                    # otra cuenta en la Ónix de Alex


def test_la_web_nunca_ofrece_face_id():
    import seguridad_app as SA
    import portal_llaves as PL
    assert "/OnixApp/.test(navigator.userAgent)" in SA.BOTON_ENTRAR           # el botón solo en la app nativa
    assert "/OnixApp/.test(navigator.userAgent)" in PL.JS_ENTRAR
    js = EN.PAGINA_JS
    assert "credentials.get" not in js and "faceid" not in js.lower() and "passkey" not in js.lower()
    assert 'autocomplete="one-time-code"' in js and "Mandar otro código" in js and "Se mandó un código a tu correo" in js


def test_el_segundo_paso_ya_no_usa_el_cel():
    srv = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    pin = (RAIZ / "nucleo" / "pin.py").read_text(encoding="utf-8")
    ent = (RAIZ / "nube" / "entrega.py").read_text(encoding="utf-8")
    assert "/cel/codigo_entrada" not in srv and "/cel/codigo_entrada" not in pin
    assert "/api/correo/codigo" in srv and "pushover" not in ent.lower() and "push_web" not in ent


# ------------------------------------------------------------------ el portal: el dueño web va a su Ónix, no a llaves
@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_portal_entrega_"))
    (tmp / "secretos").mkdir()
    (tmp / "clientes.json").write_text(json.dumps({
        "dominio": "onixpin.com", "modo": "cloudflare",
        "dueno": {"slug": "alex", "portal_secreto": SECRETO, "host_publico": "alex.onixpin.com", "correos": ["alex@x.com"]},
        "clientes": {}}))
    os.environ["ONIX_BASE"] = str(tmp)
    os.environ["ONIX_PORTAL_DB"] = str(tmp / "cuentas.db")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    os.environ["ONIX_PORTAL_PUERTO"] = str(s.getsockname()[1])
    s.close()
    for m in ("portal", "portal_llaves"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    P.mandar_correo = lambda *a, **k: None
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                  ("c-alex", "alex@x.com", "Alex", P.hash_clave("clave-larga-de-prueba-1"), "alex", time.time()))
    yield P


def _manejador(P):
    m = P.Manejador.__new__(P.Manejador)
    m._ir = lambda url, galleta=None: ("ir", url)
    m._json = lambda obj, codigo=200: ("json", obj)
    m._html = lambda cuerpo, codigo=200, galleta=None: ("html", cuerpo)
    return m


def test_portal_dueno_web_va_a_su_onix_sin_llaves(portal):
    P = portal
    c = P.cuenta_por_id("c-alex")
    n = _n()
    que, url = _manejador(P)._despues_de_clave(c, entrega=EN.huella(n), social=True)
    assert que == "ir" and url.startswith("https://alex.onixpin.com/entrar/entrega?e=")
    from urllib.parse import unquote
    d = EN.revisar(SECRETO, unquote(url.split("e=", 1)[1]), ["alex@x.com"])
    assert d and d["h"] == EN.huella(n) and d["factores"] == {"llaves": False, "clave": True, "totp": False}
    # Google o contraseña en onixpin.com: el segundo paso aquí (crear o usar su llave) y de ahí a Tu cuenta. Sin su
    # llave a la mano, «entrar a mi Ónix con un código a mi correo» lo manda a su Ónix con un pase (no otra contraseña)
    import base64
    import portal_llaves as PL
    def _pase(u):
        assert u.startswith("https://alex.onixpin.com/entrar?paso=")
        crudo = u.split("paso=", 1)[1]
        return base64.urlsafe_b64decode(crudo + "=" * (-len(crudo) % 4)).decode().split("|")
    for social, como in ((True, "google"), (False, "clave")):
        que, url = _manejador(P)._despues_de_clave(c, social=social)
        assert que == "ir" and url.startswith("/mfa?p=")
        assert "/mfa/onix?p=" in PL.pag_mfa(P, url.split("p=", 1)[1], "crear")
        m, vistos = _manejador(P), []
        m._ir = lambda u, galleta=None: vistos.append(u)
        m.path = "/mfa/onix?" + url.split("?", 1)[1]
        assert PL.atender(m, P, "/mfa/onix", "GET")
        assert _pase(vistos[0])[:2] == ["alex@x.com", como]
        vistos.clear()
        PL.atender(m, P, "/mfa/onix", "GET")                  # el pase de /mfa sirve una sola vez
        assert vistos == ["/entrar"]
    # /mfa/onix con el paso de alguien que no es el dueño: no
    t = P.nuevo_pendiente("c-ana", "mfa", {}, minutos=15) if P.cuenta_por_id("c-ana") else None
    if t:
        m, vistos = _manejador(P), []
        m._ir = lambda u, galleta=None: vistos.append(u)
        m.path = f"/mfa/onix?p={t}"
        PL.atender(m, P, "/mfa/onix", "GET")
        assert vistos == ["/entrar"]
    que, j = _manejador(P)._despues_de_clave(c, api=True)                      # la app nativa sigue con su MFA
    assert "/mfa?p=" in j["url"]


def test_rp_id_y_origenes(portal):
    P = portal
    import portal_llaves as PL
    assert PL.rp_id(P) == "onixpin.com"
    assert PL.origen_valido(P, "https://alex.onixpin.com")
    assert not PL.origen_valido(P, "https://evilonixpin.com")
    assert not PL.origen_valido(P, "http://alex.onixpin.com")


# ------------------------------------------------------------------ al_portal: por dentro primero y errores que dicen algo
def test_al_portal_errores_con_sentido(monkeypatch):
    import urllib.error
    import seguridad_app as SA
    vistos = []

    class Cab(dict):
        def get(self, k, d=None):
            return {"content-type": "text/html", "server": "cloudflare"}.get(k.lower(), d)

    def abrir(req, timeout=0):
        vistos.append((req.full_url, req.get_header("Host"), req.get_header("User-agent")))
        if req.full_url.startswith("http://127.0.0.1"):
            raise urllib.error.URLError("refused")
        raise urllib.error.HTTPError(req.full_url, 403, "x", Cab(), io.BytesIO(b"<html>verificando</html>"))
    monkeypatch.setattr(SA.urllib.request, "urlopen", abrir)
    cod, j = SA.al_portal({"portal_url": "https://onixpin.com"}, "/api/llave/codigo", {})
    assert cod == 502 and "Cloudflare" in j["error"]
    assert vistos[0][0] == "http://127.0.0.1:8700/api/llave/codigo" and vistos[0][1] == "onixpin.com"
    assert vistos[1][0] == "https://onixpin.com/api/llave/codigo" and "Python" not in (vistos[1][2] or "")


# ------------------------------------------------------------------ el servidor de verdad contesta las rutas nuevas
def test_servidor_atiende_la_entrega():
    import http.client
    import shutil
    import subprocess
    tmp = Path(tempfile.mkdtemp(prefix="onix_entrega_srv_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "casa").mkdir()

    def libre():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        return p
    puerto = libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": "t" * 32, "ONIX_CLAVE_PANEL": "clave-de-prueba-12",
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"), "PYTHONUNBUFFERED": "1",
           "ONIX_PUENTE_PUERTO": str(libre()), "ONIX_BIBLIOTECA_PUERTO": str(libre())}
    salida = open(tmp / "s.salida", "wb")
    p = subprocess.Popen([sys.executable, "-I", str(tmp / "nube" / "servidor.py")], cwd=tmp / "nube", env=env,
                         stdout=salida, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

        def pedir(metodo, ruta, cuerpo=b"", extra=None):
            c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=20)
            c.request(metodo, ruta, cuerpo, {"Content-Type": "application/json", **(extra or {})})
            r = c.getresponse()
            return r.status, r.read()
        st, b = pedir("POST", "/entrar/entrega/recoger", json.dumps({"n": _n()}).encode(), {"X-Onix": "1"})
        assert st == 200 and json.loads(b) == {"listo": False}
        st, _ = pedir("POST", "/entrar/entrega/correo", b'{"codigo":"123456"}', {"X-Onix": "1"})
        assert st == 401                                                      # sin el paso de Google no hay nada
        st, b = pedir("GET", "/entrar/entrega?e=abc.def")
        assert st == 401 and "ya no sirve" in b.decode()
    finally:
        p.terminate()
        p.wait(5)
    assert "Traceback" not in (tmp / "s.salida").read_text(errors="ignore")


# ------------------------------------------------------------------ el portal manda el código: solo al correo de la cuenta
@pytest.fixture()
def portal_http(portal, monkeypatch):
    import threading
    import portal_llaves as PL
    P = portal
    mandados = []
    monkeypatch.setattr(P, "mandar_correo", lambda para, asunto, texto, html=None: mandados.append((para, asunto, texto)) or True)
    cfg = {"proveedor": "resend", "clave": "re_prueba", "de": "Ónix <hola@onixpin.com>"}
    monkeypatch.setattr(P, "secreto", lambda nombre: dict(cfg) if nombre == "correo.json" else {})
    PL._correos_slug.clear()
    srv = P._ServidorLimitado(("127.0.0.1", 0), P.Manejador, maximo=20)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, srv.server_address[1], mandados, cfg
    srv.shutdown()


def _pedir_codigo(puerto, datos, secreto=SECRETO, slug="alex"):
    import hmac as H
    import urllib.error
    import urllib.request
    ts = str(int(time.time()))
    cab = {"Content-Type": "application/json", "X-Onix-Slug": slug, "X-Onix-Ts": ts,
           "X-Onix-Firma": H.new(secreto.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest()}
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/correo/codigo", json.dumps(datos).encode(), cab, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def test_portal_manda_solo_al_correo_de_la_cuenta(portal_http):
    P, puerto, mandados, _ = portal_http
    st, j = _pedir_codigo(puerto, {"codigo": "482913", "motivo": "entrada", "para": "malo@evil.com", "correo": "malo@evil.com"})
    assert st == 200 and j == {"ok": True, "correo": "a•••@x.com"}
    assert len(mandados) == 1 and mandados[0][0] == "alex@x.com"               # nunca al que viene en la petición
    assert mandados[0][1] == "482913 es tu código para entrar a Ónix" and "482913" in mandados[0][2] and "5 minutos" in mandados[0][2]
    assert "Tus sesiones" in mandados[0][2]


def test_portal_codigo_para_confirmar_un_dispositivo(portal_http):
    """El código de un dispositivo nuevo: al correo de la cuenta, con el nombre del dispositivo (sin cosas raras)."""
    P, puerto, mandados, _ = portal_http
    st, j = _pedir_codigo(puerto, {"codigo": "482913", "motivo": "dispositivo", "dispositivo": "Windows · Chrome<script>"})
    assert st == 200 and mandados[-1][0] == "alex@x.com"
    asunto, texto = mandados[-1][1], mandados[-1][2]
    assert asunto == "482913 es tu código para confirmar Windows con Chromescript en Ónix"
    assert "15 minutos" in texto and "personal" in texto and "<" not in asunto


def test_portal_firma_mala_y_codigo_raro(portal_http, monkeypatch):
    P, puerto, mandados, _ = portal_http
    monkeypatch.setattr(time, "sleep", lambda s: None)
    st, _ = _pedir_codigo(puerto, {"codigo": "482913", "motivo": "entrada"}, secreto="otro-secreto")
    assert st == 403 and not mandados
    st, _ = _pedir_codigo(puerto, {"codigo": "<b>hola</b>", "motivo": "entrada"})
    assert st == 400 and not mandados                                         # solo 6 dígitos


def test_portal_limite_por_onix(portal_http):
    P, puerto, mandados, _ = portal_http
    for _ in range(3):
        assert _pedir_codigo(puerto, {"codigo": "111111", "motivo": "entrada"})[0] == 200
    st, j = _pedir_codigo(puerto, {"codigo": "111111", "motivo": "entrada"})
    assert st == 429 and len(mandados) == 3


def test_portal_sin_correo_configurado(portal_http):
    P, puerto, mandados, cfg = portal_http
    cfg.clear()
    st, j = _pedir_codigo(puerto, {"codigo": "111111", "motivo": "entrada"})
    assert st == 503 and "Falta configurar el correo de Ónix (Resend)" in j["error"] and not mandados
    cfg.update({"servidor": "smtp.gmail.com", "usuario": "alguien@gmail.com", "clave": "x"})
    st, j = _pedir_codigo(puerto, {"codigo": "111111", "motivo": "entrada"})
    assert st == 503 and not mandados                                         # un Gmail personal no cuenta
