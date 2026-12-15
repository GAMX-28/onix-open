"""Tu dirección (ana.onixpin.com): validación estricta, nombres apartados y parecidos (UTS #39), sugerencias sin
números corridos, tope y tiempo parejo de «¿está libre?», cambiarla una sola vez, la vieja redirige 30 días y luego
queda retirada, galletas __Host- y que un subdominio de cliente no pueda leer ni poner las del portal."""
import hashlib
import hmac
import http.client
import json
import re
import statistics
import sys
import threading
import time
import types
from argparse import Namespace
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "nube"))
import direcciones as DI   # noqa: E402


# ------------------------------------------------------------------ validación
@pytest.mark.parametrize("d", [
    "Ana", "ANA", "aIex", "anä", "ana lopez", "ana_lopez", "ana.lopez", "ana/x", "",
    "аna",            # la «а» cirílica
    "ａｎａ",               # letras de ancho completo
    "xn--ana-1na", "xn--80ak6aa92e",                 # punycode: nunca
    "ab", "a" * 21, "-ana", "ana-", "an--a", "1ana", "9", "ana\n", " ana",
])
def test_forma_invalida(d):
    assert DI.motivo(d), d
    assert not DI.valida(d)


@pytest.mark.parametrize("d", ["ana", "ana-lopez", "analopez", "a1b", "ana-mx", "mi-ana", "luisa", "x" * 20,
                               "computadora", "essex", "calculo", "claudia", "disputa"])
def test_forma_valida(d):
    assert DI.motivo(d) is None, (d, DI.motivo(d))


@pytest.mark.parametrize("d", [
    "alex", "aiex", "a1ex", "al3x", "aleex", "gamz", "onix", "onlx", "on1x", "onyx", "onixpin", "marbella", "rnarbella",
    "soporte-onix", "onix-soporte", "alex-oficial", "oficial", "soporte", "admin", "adm1n", "root",
    "www", "api", "mail", "mta-sts", "autodiscover", "autoconfig", "portal", "login", "pagos",
    "paypal", "paypa1", "g00gle", "bin4nce", "claude", "anthropic", "sat",
])
def test_apartadas_y_parecidas(d):
    assert DI.motivo(d) == "Esa está apartada.", (d, DI.motivo(d))


def test_mayusculas_se_bajan_y_siguen_apartadas():
    # el portal y el ayudante bajan a minúsculas antes de revisar: aIex -> aiex -> esqueleto de alex
    assert DI.motivo("aIex".lower()) == "Esa está apartada."
    assert DI.esqueleto("aiex") == DI.esqueleto("alex") == DI.esqueleto("a1ex")
    assert DI.esqueleto("onlx") == DI.esqueleto("onix") == DI.esqueleto("0nix")
    assert DI.esqueleto("rnarbella") == DI.esqueleto("marbella")


@pytest.mark.parametrize("d", ["pendejo", "mi-pendeja", "fuck", "verga", "anal"])
def test_groserias(d):
    assert DI.motivo(d) == "Esa no se puede.", (d, DI.motivo(d))


# ------------------------------------------------------------------ sugerencias
def test_sugerencias_ana_lopez():
    ocupadas = {"ana"}
    s = DI.sugerencias("Ana López", "ana.lopez93@gmail.com", ocupada=lambda d: d in ocupadas)
    ds = [d for d, _ in s]
    assert ("ana", False) in s                           # sale tachada (ocupada), sin decir de quién
    assert ("analopez", True) in s and ("ana-lopez", True) in s
    assert all(not any(ch.isdigit() for ch in d) for d in ds)   # nada de ana2 / ana93
    assert all(DI.motivo(d) is None for d in ds)
    assert "anal" not in ds
    assert s[0] == ("ana", False)                        # la de tu nombre, tachada, y luego las libres


def test_sin_numeros_corridos_aunque_todo_este_ocupado():
    ocupadas = set()
    for d, _ in DI.sugerencias("Ana López", ocupada=lambda d: False, n=30):
        ocupadas.add(d)
    d = DI.primera_libre("Ana López", ocupada=lambda x: x in ocupadas)
    assert d not in ocupadas and DI.motivo(d) is None
    assert not any(ch.isdigit() for ch in d)


def test_sugerencias_del_dueno_nunca_son_alex():
    for d, _ in DI.sugerencias("Alex Marbella", "alex@onixpin.com", ocupada=lambda d: False):
        assert DI.motivo(d) is None and DI.esqueleto(d) != DI.esqueleto("alex"), d


# ------------------------------------------------------------------ clientes.py: cambiar una vez, viejas, baja
@pytest.fixture()
def cli(tmp_path, monkeypatch):
    import clientes as C
    base = tmp_path / "opt"
    base.mkdir()
    reg = {"portal": True, "dominio": "onixpin.com", "modo": "cloudflare", "dueno": {"slug": "alex"},
           "clientes": {"ana": {"host": "ana.onixpin.com", "puerto": 8711, "elegida": False, "cambios": 0},
                        "beto": {"host": "beto.onixpin.com", "puerto": 8712}}}
    (base / "clientes.json").write_text(json.dumps(reg))
    monkeypatch.setattr(C, "BASE", base)
    monkeypatch.setattr(C, "REGISTRO", base / "clientes.json")
    llamadas, escritos = [], {}
    monkeypatch.setattr(C, "sh", lambda *a, **k: llamadas.append(a) or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    monkeypatch.setattr(C, "escribir", lambda ruta, texto, dueno=None, modo=0o600: escritos.__setitem__(str(ruta), texto))
    monkeypatch.setattr(C, "escribir_tunel", lambda: escritos.__setitem__("tunel", "llamado"))
    return types.SimpleNamespace(C=C, reg=lambda: json.loads((base / "clientes.json").read_text()), llamadas=llamadas,
                                 escritos=escritos)


def test_escoger_y_cambiar_una_sola_vez(cli):
    C = cli.C
    C.direccion(Namespace(nombre="ana", nueva="ana-lopez"))        # la primera vez que la escoge: libre
    k = cli.reg()["clientes"]["ana"]
    assert k["host"] == "ana-lopez.onixpin.com" and k["elegida"] is True and k["cambios"] == 0
    assert [v["d"] for v in k["viejas"]] == ["ana"]
    assert 29 * 86400 < k["viejas"][0]["hasta"] - time.time() <= 30 * 86400
    assert ("cloudflared", "tunnel", "route", "dns", "onix", "ana-lopez.onixpin.com") in cli.llamadas
    C.direccion(Namespace(nombre="ana", nueva="analopez"))         # la única vez que la cambia
    assert cli.reg()["clientes"]["ana"]["cambios"] == 1
    with pytest.raises(SystemExit, match="una vez"):
        C.direccion(Namespace(nombre="ana", nueva="ana-mx"))
    assert cli.reg()["clientes"]["ana"]["host"] == "analopez.onixpin.com"


def test_no_se_puede_tomar_la_de_otro_ni_una_parecida(cli):
    C = cli.C
    for d in ("beto", "bet0", "alex", "onix-soporte", "xn--beto-1na", "Beto"):
        with pytest.raises(SystemExit):
            C.direccion(Namespace(nombre="ana", nueva=d))
    assert cli.reg()["clientes"]["ana"]["host"] == "ana.onixpin.com"


def test_baja_retira_todas_sus_direcciones(cli):
    C = cli.C
    C.direccion(Namespace(nombre="ana", nueva="ana-lopez"))
    r = cli.reg()
    C._retirar(r, "ana")
    assert {"ana", "ana-lopez"} <= set(r["retiradas"])
    assert {"ana", "ana-lopez"} <= C._ocupadas_registro(r)


def test_ingreso_de_la_vieja_va_al_portal_y_luego_se_quita(tmp_path, monkeypatch):
    import clientes as C
    cred = tmp_path / "cf"
    cred.mkdir()
    (cred / "abc.json").write_text(json.dumps({"TunnelID": "abc"}))
    ahora = time.time()
    reg = {"dominio": "onixpin.com", "modo": "cloudflare", "clientes": {
        "ana": {"host": "ana-lopez.onixpin.com", "puerto": 8711,
                "viejas": [{"d": "ana", "hasta": ahora + 86400}, {"d": "anita", "hasta": ahora - 1}]}}}
    monkeypatch.setattr(C, "registro", lambda: reg)
    escritos = {}
    monkeypatch.setattr(C, "escribir", lambda ruta, texto, dueno=None, modo=0o600: escritos.__setitem__("cfg", texto))
    monkeypatch.setattr(C, "sh", lambda *a, **k: types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    real_path = C.Path
    monkeypatch.setattr(C, "Path", lambda x: real_path(str(x).replace("/root/.cloudflared", str(cred))))
    C.escribir_tunel()
    cfg = escritos["cfg"]
    assert f"hostname: ana.onixpin.com\n    service: http://127.0.0.1:{C.PORTAL_PUERTO}" in cfg
    assert "anita.onixpin.com" not in cfg                             # vencida: ya ni llega al portal (404 del túnel)
    assert cfg.rstrip().endswith("service: http_status:404")


# ------------------------------------------------------------------ el portal
@pytest.fixture()
def portal(tmp_path, monkeypatch):
    import portal as PO
    base = tmp_path / "opt"
    (base / "secretos").mkdir(parents=True)
    reg = {"portal": True, "dominio": "onixpin.com", "modo": "cloudflare", "dueno": {"slug": "alex", "portal_secreto": "s-alex"},
           "clientes": {"ana": {"host": "ana-lopez.onixpin.com", "puerto": 8711, "portal_secreto": "s-ana" * 4,
                                "elegida": True, "cambios": 0,
                                "viejas": [{"d": "ana", "hasta": time.time() + 86400 * 20},
                                           {"d": "anita", "hasta": time.time() - 10}]},
                        "beto": {"host": "beto.onixpin.com", "puerto": 8712, "portal_secreto": "s-beto" * 4}},
           "retiradas": ["carla"]}
    (base / "clientes.json").write_text(json.dumps(reg))
    monkeypatch.setattr(PO, "BASE", base)
    monkeypatch.setattr(PO, "DB", base / "cuentas.db")
    monkeypatch.setattr(PO, "SECRETOS", base / "secretos")
    monkeypatch.setattr(PO, "REGISTRO", base / "clientes.json")
    monkeypatch.setattr(PO, "mandar_correo", lambda *a, **k: True)
    PO._ocupadas_cache["t"] = 0
    PO._libre_ip.clear()
    PO._firmas_dir.clear()
    PO.preparar()
    with PO.con() as c:
        for cid, correo, nombre, slug, clave in (("c-ana", "ana@x.mx", "Ana López", "ana", "Clave-de-ana-1"),
                                                 ("c-nueva", "luisa@x.mx", "Luisa Pérez", None, "Clave-de-luisa-1"),
                                                 ("c-alex", "alex@x.mx", "Alex", "alex", "Clave-de-alex-1")):
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?, ?, ?, ?, ?, ?, 1)",
                      (cid, correo, nombre, PO.hash_clave(clave), slug, time.time()))
    srv = PO._ServidorLimitado(("127.0.0.1", 0), PO.Manejador, maximo=50)
    hilo = threading.Thread(target=srv.serve_forever, daemon=True)
    hilo.start()
    ns = types.SimpleNamespace(PO=PO, puerto=srv.server_address[1], base=base)

    def pedir(metodo, ruta, host="onixpin.com", cuerpo=None, cab=None):
        h = http.client.HTTPConnection("127.0.0.1", ns.puerto, timeout=10)
        cabs = {"Host": host, "X-Forwarded-Proto": "https", "CF-Connecting-IP": "203.0.113.9", **(cab or {})}
        if cuerpo is not None and not isinstance(cuerpo, bytes):
            cuerpo = urlencode(cuerpo).encode()
            cabs.setdefault("Content-Type", "application/x-www-form-urlencoded")
        h.request(metodo, ruta, body=cuerpo, headers=cabs)
        r = h.getresponse()
        r.cuerpo = r.read()
        r.galletas = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
        h.close()
        return r
    ns.pedir = pedir
    ns.sesion = lambda cid: PO.nueva_sesion(cid)
    yield ns
    srv.shutdown()
    srv.server_close()


from urllib.parse import urlencode   # noqa: E402


def test_galleta_host_sin_domain():
    import portal as PO
    h = PO.Manejador.__new__(PO.Manejador)
    puestas = []
    h.send_header = lambda k, v: puestas.append((k, v))
    h._poner_galleta("tok")
    g = [v for k, v in puestas if k == "Set-Cookie"]
    assert g[0].startswith("__Host-onix_portal=tok;")
    for parte in ("Path=/", "Secure", "HttpOnly", "SameSite=Lax"):
        assert parte in g[0]
    assert "domain" not in " ".join(g).lower()
    assert any(x.startswith("onix_portal=x; Max-Age=0") for x in g)     # y la vieja se borra


def test_portal_lee_solo_la_galleta_host(portal):
    PO = portal.PO
    vic, atac = portal.sesion("c-ana"), portal.sesion("c-nueva")
    # ana.onixpin.com (o cualquier subdominio) puede aventar «onix_portal» con Domain=onixpin.com: no se usa nunca
    r = portal.pedir("GET", "/cuenta", cab={"Cookie": f"onix_portal={atac}"})
    assert r.status in (302, 303) and "/entrar" in r.getheader("Location")
    assert any(g.startswith("onix_portal=x; Max-Age=0") for g in r.galletas)
    # aunque venga primero la aventada, manda la __Host- (la del navegador de la víctima)
    r = portal.pedir("GET", "/cuenta", cab={"Cookie": f"onix_portal={atac}; __Host-onix_portal={vic}"})
    assert r.status == 200 and "ana@x.mx" in r.cuerpo.decode()
    # y un subdominio no puede poner una __Host- (el navegador la tira si trae Domain): simulado con las reglas de prefijo
    assert not _navegador_acepta("__Host-onix_portal=x; Domain=onixpin.com; Path=/; Secure", "ana.onixpin.com")
    assert not _navegador_acepta("__Host-onix_portal=x; Path=/; Secure", "ana.onixpin.com", para="onixpin.com")
    assert _navegador_acepta(f"__Host-onix_portal={vic}; Path=/; Secure; HttpOnly", "onixpin.com", para="onixpin.com")
    assert PO.GALLETA.startswith("__Host-")


@pytest.mark.parametrize("raro", ["\xa0", "\x85", " ", "　"])
def test_prefijo_con_espacio_unicode_no_cuenta(portal, raro):
    """PortSwigger «Cookie Chaos»: un subdominio avienta «U+00A0__Host-onix_portal» (el navegador no la ve como __Host-)
    y un servidor que hace .strip() la lee como la de verdad. Aquí no."""
    atac = portal.sesion("c-nueva")
    nombre = raro + "__Host-onix_portal"
    crudo = f"{nombre}={atac}".encode("latin-1" if ord(raro) < 256 else "utf-8")   # Safari deja 0xA0 y 0x85 de un byte
    h = http.client.HTTPConnection("127.0.0.1", portal.puerto, timeout=10)
    h.putrequest("GET", "/cuenta", skip_host=True)
    for k, v in (("Host", "onixpin.com"), ("X-Forwarded-Proto", "https"), ("Cookie", crudo)):
        h.putheader(k, v)
    h.endheaders()
    r = h.getresponse()
    r.read()
    h.close()
    assert r.status in (302, 303) and "/entrar" in r.getheader("Location")


def _navegador_acepta(set_cookie, desde, para=None):
    """Las reglas del navegador (RFC 6265bis §4.1.3.2) para el prefijo __Host-, y si la galleta le llega a «para»."""
    partes = [p.strip() for p in set_cookie.split(";")]
    nombre = partes[0].split("=", 1)[0]
    attrs = {p.split("=", 1)[0].lower(): (p.split("=", 1)[1] if "=" in p else True) for p in partes[1:]}
    if nombre.startswith("__Host-") and (not attrs.get("secure") or "domain" in attrs or attrs.get("path") != "/"):
        return False
    dominio = str(attrs.get("domain", "")).lstrip(".")
    if dominio and not (desde == dominio or desde.endswith("." + dominio)):
        return False
    destino = para or desde
    return destino == desde if not dominio else (destino == dominio or destino.endswith("." + dominio))


def test_salir_borra_la_host(portal):
    t = portal.sesion("c-ana")
    r = portal.pedir("GET", "/salir", cab={"Cookie": f"__Host-onix_portal={t}"})
    assert any(g.startswith("__Host-onix_portal=x; Max-Age=0; Path=/") and "Secure" in g for g in r.galletas)


def test_hsts_include_subdomains_solo_en_el_dominio(portal):
    r = portal.pedir("GET", "/entrar")
    assert r.getheader("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
    assert "preload" not in r.getheader("Strict-Transport-Security")


def test_vieja_redirige_30_dias_y_luego_no_existe(portal):
    r = portal.pedir("GET", "/app/algo?x=1", host="ana.onixpin.com")
    assert r.status == 301 and r.getheader("Location") == "https://ana-lopez.onixpin.com/app/algo?x=1"
    r = portal.pedir("POST", "/entrar", host="ana.onixpin.com", cuerpo={"a": "b"})
    assert r.status == 308
    r = portal.pedir("GET", "/", host="anita.onixpin.com")              # ya pasaron los 30 días
    assert r.status == 404 and "ya no existe" in r.cuerpo.decode()
    r = portal.pedir("GET", "/", host="nadie.onixpin.com")              # no es de nadie: tampoco se inventa nada
    assert r.status == 404
    assert portal.PO.redireccion_vieja("onixpin.com") is None
    assert portal.PO.redireccion_vieja("www.onixpin.com") is None


def test_libre_con_sesion_y_con_tope(portal):
    r = portal.pedir("GET", "/api/direccion/libre?d=luisa")
    assert r.status == 401                                                 # sin sesión no sirve para listar
    t = portal.sesion("c-nueva")
    cab = {"Cookie": f"__Host-onix_portal={t}"}
    vistos = []
    for i in range(45):
        r = portal.pedir("GET", f"/api/direccion/libre?d=luisa{chr(97 + i % 26)}x", cab=cab)
        vistos.append(r.status)
    assert vistos[:40] == [200] * 40 and 429 in vistos[40:]


def test_libre_no_dice_de_quien_es(portal):
    t = portal.sesion("c-nueva")
    cab = {"Cookie": f"__Host-onix_portal={t}"}
    for d, libre in (("beto", False), ("ana", False), ("carla", False), ("ana-lopez", False), ("luisa-p", True)):
        r = portal.pedir("GET", f"/api/direccion/libre?d={d}", cab=cab)
        j = json.loads(r.cuerpo)
        assert set(j) == {"libre", "motivo"} and j["libre"] is libre, (d, j)
        assert "@" not in r.cuerpo.decode() and "Beto" not in r.cuerpo.decode()
    # la de alguien, una retirada y una vieja dan exactamente la misma respuesta
    resp = {portal.pedir("GET", f"/api/direccion/libre?d={d}", cab=cab).cuerpo for d in ("beto", "carla", "anita")}
    assert len(resp) == 1


def test_ocupada_sin_fuga_de_tiempo(portal):
    PO = portal.PO
    PO.direcciones_ocupadas()                                              # llena la memoria (como en uso normal)

    def medir(d, n=3000):
        ts = []
        for _ in range(n):
            t0 = time.perf_counter_ns()
            PO.direccion_ocupada(d)
            ts.append(time.perf_counter_ns() - t0)
        return statistics.median(ts)
    a, b = medir("beto"), medir("zzqx-libre")
    assert abs(a - b) < max(a, b) * 0.6 + 4000, (a, b)                     # conjunto (hash): sin diferencia útil


def test_registro_paso_tu_direccion(portal):
    t = portal.sesion("c-nueva")
    cab = {"Cookie": f"__Host-onix_portal={t}"}
    r = portal.pedir("GET", "/direccion", cab=cab)
    html = r.cuerpo.decode()
    assert r.status == 200 and "Tu dirección" in html and "luisa" in html and "Ahorita no" in html
    # desde otro subdominio (mismo sitio para SameSite): no
    r = portal.pedir("POST", "/direccion", cuerpo={"d": "luisa-p"},
                     cab={**cab, "Origin": "https://beto.onixpin.com", "Sec-Fetch-Site": "same-site"})
    assert r.status == 403
    r = portal.pedir("POST", "/direccion", cuerpo={"d": "a1ex"}, cab={**cab, "Origin": "https://onixpin.com"})
    assert r.status == 400 and "apartada" in r.cuerpo.decode()
    # Safari/Chrome con Referrer-Policy no-referrer mandan «Origin: null» desde esta misma página: eso sí pasa
    r = portal.pedir("POST", "/direccion", cuerpo={"d": "a1ex"}, cab={**cab, "Origin": "null", "Sec-Fetch-Site": "same-origin"})
    assert r.status == 400 and "apartada" in r.cuerpo.decode()
    # «null» sin que Sec-Fetch-Site diga same-origin (un iframe con sandbox en otro sitio, por ejemplo): no
    for sitio in ({"Sec-Fetch-Site": "cross-site"}, {}):
        r = portal.pedir("POST", "/direccion", cuerpo={"d": "luisa-p"}, cab={**cab, "Origin": "null", **sitio})
        assert r.status == 403
    portal.PO.invitado = lambda correo: False                              # que no intente crear la Ónix de verdad
    r = portal.pedir("POST", "/direccion", cuerpo={"d": "luisa-p"}, cab={**cab, "Origin": "https://onixpin.com"})
    c = portal.PO.cuenta_por_id("c-nueva")
    assert c["direccion"] == "luisa-p" and c["direccion_elegida"] == 1


def test_cambiar_pide_contrasena_y_solo_una_vez(portal, monkeypatch):
    PO = portal.PO
    pedidos = []

    def falso(op, slug, prestar=False, nueva=None, elegida=False):
        pedidos.append((op, slug, nueva))
        r = json.loads(PO.REGISTRO.read_text())
        k = r["clientes"][slug]
        k["cambios"] = int(k.get("cambios") or 0) + 1
        k["host"] = f"{nueva}.onixpin.com"
        PO.REGISTRO.write_text(json.dumps(r))
        return True, ""
    monkeypatch.setattr(PO, "_clientes_py", falso)
    t = portal.sesion("c-ana")
    cab = {"Cookie": f"__Host-onix_portal={t}", "Origin": "https://onixpin.com", "Sec-Fetch-Site": "same-origin"}
    r = portal.pedir("POST", "/cuenta/direccion", cuerpo={"d": "analopez", "actual": "mala"}, cab=cab)
    assert r.status == 401 and not pedidos
    r = portal.pedir("POST", "/cuenta/direccion", cuerpo={"d": "analopez", "actual": "Clave-de-ana-1"}, cab=cab)
    assert r.status == 200 and pedidos == [("direccion", "ana", "analopez")], re.findall(r"class=.(?:mal|bien).[^<]*", r.cuerpo.decode())
    r = portal.pedir("GET", "/cuenta/direccion", cab=cab)
    assert "Ya la cambiaste una vez" in r.cuerpo.decode()
    r = portal.pedir("POST", "/cuenta/direccion", cuerpo={"d": "ana-mx", "actual": "Clave-de-ana-1"}, cab=cab)
    assert r.status == 400 and len(pedidos) == 1


def test_el_dueno_no_la_cambia(portal):
    t = portal.sesion("c-alex")
    r = portal.pedir("GET", "/cuenta/direccion", cab={"Cookie": f"__Host-onix_portal={t}"})
    html = r.cuerpo.decode()
    assert "alex" in html and "no se cambia" in html and 'action="/cuenta/direccion"' not in html


def _firmado(portal, slug, secreto, cuerpo, ts=None):
    datos = json.dumps(cuerpo).encode()
    ts = str(int(ts or time.time()))
    f = hmac.new(secreto.encode(), f"direccion|{slug}|{ts}|{hashlib.sha256(datos).hexdigest()}".encode(), "sha256").hexdigest()
    return portal.pedir("POST", "/api/direccion", cuerpo=datos,
                        cab={"Content-Type": "application/json", "X-Onix-Slug": slug, "X-Onix-Ts": ts, "X-Onix-Firma": f})


def test_api_de_la_app_firmada(portal):
    r = _firmado(portal, "ana", "s-ana" * 4, {"accion": "info"})
    j = json.loads(r.cuerpo)
    assert r.status == 200 and j["direccion"] == "ana-lopez" and j["elegida"] is True and j["puede"] is True
    assert _firmado(portal, "ana", "s-beto" * 4, {"accion": "info"}).status == 403      # con el secreto de otro
    assert _firmado(portal, "ana", "s-ana" * 4, {"accion": "info"}, ts=time.time() - 900).status == 403   # vieja
    # la misma firma dos veces no sirve
    datos = json.dumps({"accion": "info", "n": 2}).encode()
    ts = str(int(time.time()))
    f = hmac.new(("s-ana" * 4).encode(), f"direccion|ana|{ts}|{hashlib.sha256(datos).hexdigest()}".encode(), "sha256").hexdigest()
    cab = {"Content-Type": "application/json", "X-Onix-Slug": "ana", "X-Onix-Ts": ts, "X-Onix-Firma": f}
    assert portal.pedir("POST", "/api/direccion", cuerpo=datos, cab=cab).status == 200
    assert portal.pedir("POST", "/api/direccion", cuerpo=datos, cab=cab).status == 403
    # ya la escogió: cambiarla otra vez es en el portal (con contraseña), no desde la app
    r = _firmado(portal, "ana", "s-ana" * 4, {"accion": "elegir", "d": "analopez"})
    assert r.status == 403 and json.loads(r.cuerpo).get("reautenticar")
    r = _firmado(portal, "alex", "s-alex", {"accion": "info"})
    assert json.loads(r.cuerpo)["dueno"] is True and json.loads(r.cuerpo)["puede"] is False


# ------------------------------------------------------------------ servidor: galleta __Host- y Origin exacto
def test_servidor_galleta_host_y_origin_exacto():
    src = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    assert "__Host-onix_panel={valor}; Max-Age=" in src and "Secure" in src
    assert "endswith(\".onixpin.com\")" not in src and "endswith('.onixpin.com')" not in src
    import ast
    arbol = ast.parse(src)
    fn = next(n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef) and n.name == "_misma_pagina")
    cuerpo = ast.unparse(fn)
    assert "netloc ==" in cuerpo and "Sec-Fetch-Site" in cuerpo


def test_portal_nunca_confia_en_terminar_en_el_dominio():
    src = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    for malo in ('endswith(".onixpin.com")', "endswith('.' + dominio())", 'endswith("." + dominio())'):
        assert malo not in src, malo


def test_onixpin_con_sesion_enseña_la_pagina(portal):
    # antes, con sesión, onixpin.com te aventaba a tu Ónix y no dejaba ver la página
    t = portal.sesion("c-ana")
    cab = {"Cookie": f"__Host-onix_portal={t}"}
    r = portal.pedir("GET", "/", cab=cab)
    assert r.status == 200 and "Abrir mi Ónix".encode() in r.cuerpo and b'href="/entrar">Entrar<' not in r.cuerpo
    # sin sesión, como siempre
    r = portal.pedir("GET", "/")
    assert r.status == 200 and b'href="/entrar">Entrar<' in r.cuerpo
    # «Abrir mi Ónix» y la app del iPhone sí van directo a tu Ónix
    assert portal.pedir("GET", "/?ir=1", cab=cab).status in (302, 303)
    assert portal.pedir("GET", "/", cab={**cab, "User-Agent": "OnixApp/1.0"}).status in (302, 303)


def test_crear_cuenta_otra_vez_con_su_contrasena_entra(portal):
    """Valeria: ya tenía cuenta, volvió a «Crear cuenta» con su misma contraseña y caía en la pantalla de código de
    mentiritas (la que protege que nadie averigüe quién tiene cuenta): el código nunca le llegaba. Con SU contraseña
    entra normal; con otra, todo sigue igual que antes."""
    PO = portal.PO
    PO.invitado = lambda correo: True
    PO._fallos.clear()
    r = portal.pedir("POST", "/registro", cuerpo={"nombre": "Luisa", "correo": "luisa@x.mx", "clave": "Clave-de-luisa-1", "acepto": "1"})
    assert r.status in (302, 303) and r.getheader("Location", "").endswith("/direccion") and r.galletas
    r = portal.pedir("POST", "/registro", cuerpo={"nombre": "Luisa", "correo": "luisa@x.mx", "clave": "Otra-clave-larga-9", "acepto": "1"})
    assert r.status == 200 and not r.galletas and "/direccion" not in (r.getheader("Location") or "")


def test_instalar_pide_cuenta_y_te_lleva_al_instalador_de_tu_onix(portal):
    """onixpin.com/instalar: sin cuenta, a entrar (y se acuerda a qué venías); con cuenta, a tu Ónix con ir=instalar."""
    PO = portal.PO
    r = portal.pedir("GET", "/instalar")
    assert r.status == 200 and "Ónix en tu compu" in r.cuerpo.decode()
    assert any(g.startswith("onix_ir=instalar;") and "HttpOnly" in g for g in r.galletas)
    # entró después: la entrada a su Ónix lleva ir=instalar y la galleta se borra
    PO.invitado = lambda correo: True
    PO._fallos.clear()
    r = portal.pedir("POST", "/entrar", cuerpo={"correo": "ana@x.mx", "clave": "Clave-de-ana-1"},
                     cab={"Cookie": "onix_ir=instalar"})
    loc = r.getheader("Location", "")
    assert loc.startswith("https://ana-lopez.onixpin.com/entrar?sesion=") and loc.endswith("&ir=instalar"), loc
    assert any(g.startswith("onix_ir=; Path=/; Max-Age=0") for g in r.galletas)
    # sin la galleta, entrar es normal
    r = portal.pedir("POST", "/entrar", cuerpo={"correo": "ana@x.mx", "clave": "Clave-de-ana-1"})
    assert "ir=" not in r.getheader("Location", "")
    # ya con sesión en onixpin.com: directo
    t = portal.sesion("c-ana")
    r = portal.pedir("GET", "/instalar", cab={"Cookie": f"__Host-onix_portal={t}"})
    assert r.getheader("Location", "").endswith("&ir=instalar")


def test_entrar_en_la_web_te_lleva_a_tu_cuenta(portal):
    """En onixpin.com, al entrar caes en Tu cuenta (de ahí abres tu Ónix); la app del iPhone sigue directo a tu Ónix."""
    PO = portal.PO
    PO.invitado = lambda correo: True
    PO._fallos.clear()
    r = portal.pedir("POST", "/entrar", cuerpo={"correo": "ana@x.mx", "clave": "Clave-de-ana-1"})
    assert r.status == 303 and r.getheader("Location") == "/cuenta"
    PO._fallos.clear()
    r = portal.pedir("POST", "/entrar", cuerpo={"correo": "ana@x.mx", "clave": "Clave-de-ana-1"},
                     cab={"User-Agent": "Mozilla/5.0 OnixApp/1.0"})
    assert "/entrar?sesion=" in r.getheader("Location", "")
    # ya con sesión: /entrar te manda a tu cuenta, y la página dice «Tu cuenta» y «Abrir mi Ónix»
    t = portal.sesion("c-ana")
    cab = {"Cookie": f"__Host-onix_portal={t}"}
    r = portal.pedir("GET", "/entrar", cab=cab)
    assert r.getheader("Location") == "/cuenta"
    r = portal.pedir("GET", "/", cab=cab)
    assert b'href="/cuenta">Tu cuenta</a>' in r.cuerpo and b'href="/?ir=1">Abrir mi \xc3\x93nix</a>' in r.cuerpo
    assert b'class="boton chico" href="#invitacion"' not in r.cuerpo
    r = portal.pedir("GET", "/cuenta", cab=cab)
    cuerpo = r.cuerpo.decode()
    assert '<section id="onix"' in cuerpo and 'href="/instalar">Descargar</a>' in cuerpo and "una sola vez" in cuerpo
