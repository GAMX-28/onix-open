"""Cobros con Mercado Pago (nube/cobros.py, nube/portal_cobros.py y nucleo/plan.py): suscribirse, el aviso firmado de
Mercado Pago, que se desbloquee solo al pagar, que se acabe cuando no se paga, el tope del mes y que la Ónix de Alex
nunca quede limitada. Mercado Pago es de mentiras (ninguna petición sale a internet)."""
import hashlib
import hmac
import http.client
import importlib
import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
import cobros as CB  # noqa: E402

DIA = 86400
AJ = CB.ajustes("/no/existe")


# ------------------------------------------------------------------ la lógica sola
def _firma_mp(secreto, data_id, req_id, ts):
    texto = f"id:{data_id};request-id:{req_id};ts:{ts};"
    return f"ts={ts},v1=" + hmac.new(secreto.encode(), texto.encode(), hashlib.sha256).hexdigest()


def test_firma_del_aviso():
    ts = str(int(time.time() * 1000))
    buena = _firma_mp("sec", "123", "r-1", ts)
    assert CB.firma_ok("sec", buena, "r-1", "123")
    assert not CB.firma_ok("otro", buena, "r-1", "123")          # otro secreto
    assert not CB.firma_ok("sec", buena, "r-2", "123")           # otra petición
    assert not CB.firma_ok("sec", buena, "r-1", "124")           # otro id
    assert not CB.firma_ok("", buena, "r-1", "123")              # sin secreto no pasa nada
    assert not CB.firma_ok("sec", None, "r-1", "123")
    vieja = str(int((time.time() - 3600) * 1000))
    assert not CB.firma_ok("sec", _firma_mp("sec", "123", "r-1", vieja), "r-1", "123")
    # los ids alfanuméricos van en minúsculas (así firma Mercado Pago)
    assert CB.firma_ok("sec", _firma_mp("sec", "abc9", "r-1", ts), "r-1", "ABC9")


def test_estados():
    ahora = time.time()
    beta = dict(AJ, cobrar=False)
    cobra = dict(AJ, cobrar=True)
    assert CB.estado_de(None, ahora, cobra, dueno=True)["estado"] == "dueno"
    assert CB.estado_de({"plan": "cortesia"}, ahora - 90 * DIA, cobra)["estado"] == "cortesia"
    e = CB.estado_de(None, ahora - 90 * DIA, beta)
    assert e["estado"] == "libre" and not e["limitada"]
    e = CB.estado_de(None, ahora - 2 * DIA, cobra)
    assert e["estado"] == "prueba" and e["tope_usd"] == AJ["planes"]["estudiante"]["tope_usd"]
    e = CB.estado_de(None, ahora - 30 * DIA, cobra)
    assert e["estado"] == "limitada" and e["limitada"]
    # quien ya tenía cuenta: su prueba cuenta desde que empezó el cobro
    e = CB.estado_de(None, ahora - 90 * DIA, dict(cobra, cobrar_desde=time.strftime("%Y-%m-%d")))
    assert e["estado"] == "prueba"
    pagada = {"plan": "pro", "estado_mp": "authorized", "pagado_hasta": ahora + 10 * DIA}
    e = CB.estado_de(pagada, ahora - 90 * DIA, cobra)
    assert e["estado"] == "activa" and e["tope_usd"] == AJ["planes"]["pro"]["tope_usd"]
    e = CB.estado_de(dict(pagada, estado_mp="cancelled"), ahora - 90 * DIA, cobra)
    assert e["estado"] == "cancelada" and not e["limitada"]           # cancelaste: sigues hasta lo que pagaste
    # el cobro del mes no pasó: unos días de gracia y luego se limita
    e = CB.estado_de(dict(pagada, pagado_hasta=ahora - 3 * DIA), ahora - 90 * DIA, cobra)
    assert e["estado"] == "gracia" and not e["limitada"]
    e = CB.estado_de(dict(pagada, pagado_hasta=ahora - 15 * DIA), ahora - 90 * DIA, cobra)
    assert e["estado"] == "limitada"
    e = CB.estado_de(dict(pagada, estado_mp="cancelled", pagado_hasta=ahora - DIA), ahora - 90 * DIA, cobra)
    assert e["estado"] == "limitada"
    # recién suscrito, Mercado Pago aún no enlista el cobro: activa un rato
    e = CB.estado_de({"plan": "estudiante", "estado_mp": "authorized", "creada": ahora - 3600}, ahora - 90 * DIA, cobra)
    assert e["estado"] == "activa"
    e = CB.estado_de({"plan": "estudiante", "estado_mp": "authorized", "creada": ahora - 5 * DIA}, ahora - 90 * DIA, cobra)
    assert e["estado"] == "limitada"
    # una suscripción pendiente (no pagó en el checkout) no da plan
    e = CB.estado_de({"plan": "estudiante", "estado_mp": "pending", "creada": ahora}, ahora - 90 * DIA, cobra)
    assert e["estado"] == "limitada"


def test_hasta_cuando_esta_pagado():
    pagos = [{"debit_date": "2026-11-01T10:00:00.000-06:00", "payment": {"status": "approved"}},
             {"debit_date": "2026-12-01T10:00:00.000-06:00", "payment": {"status": "rejected"}}]
    h = CB.pagado_hasta({}, pagos)
    assert h == CB._fecha("2026-11-01T10:00:00.000-06:00") + CB.MES + DIA
    assert CB.pagado_hasta({}, [{"payment": {"status": "rejected"}}]) == 0
    res = {"summarized": {"charged_quantity": 1, "last_charged_date": "2026-11-05T00:00:00.000-06:00"}}
    assert CB.pagado_hasta(res, []) > 0


# ------------------------------------------------------------------ el portal, con un Mercado Pago de mentiras
class MercadoPagoFalso:
    def __init__(self):
        self.pre, self.pagos, self.llamadas = {}, {}, []

    def __call__(self, token, metodo, ruta, datos=None, espera=20):
        assert token == "tok-prueba"
        self.llamadas.append((metodo, ruta, datos))
        u = urllib.parse.urlparse(ruta)
        if metodo == "POST" and u.path == "/preapproval":
            pid = f"pre{len(self.pre) + 1}"
            self.pre[pid] = dict(datos, id=pid, status="pending",
                                 init_point=f"https://www.mercadopago.com.mx/subscriptions/checkout?preapproval_id={pid}")
            self.pagos[pid] = []
            return self.pre[pid]
        if u.path.startswith("/preapproval/"):
            pid = urllib.parse.unquote(u.path.rsplit("/", 1)[1])
            if pid not in self.pre:
                err = CB.Error("Mercado Pago contestó 404: not found"); err.codigo = 404
                raise err
            if metodo == "PUT":
                for k, v in datos.items():
                    if isinstance(v, dict):
                        self.pre[pid].setdefault(k, {}).update(v)
                    else:
                        self.pre[pid][k] = v
            return self.pre[pid]
        if u.path == "/authorized_payments/search":
            pid = urllib.parse.parse_qs(u.query)["preapproval_id"][0]
            return {"results": self.pagos.get(pid, [])}
        if u.path.startswith("/authorized_payments/"):
            pago = u.path.rsplit("/", 1)[1]
            for pid, ps in self.pagos.items():
                if any(str(p["id"]) == pago for p in ps):
                    return {"preapproval_id": pid}
            raise CB.Error("no existe")
        raise AssertionError(ruta)

    def pagar(self, pid, cuando=None):
        cuando = cuando or time.time()
        self.pre[pid]["status"] = "authorized"
        n = sum(len(v) for v in self.pagos.values()) + 1
        self.pagos[pid].append({"id": 9000 + n, "debit_date": time.strftime("%Y-%m-%dT%H:%M:%S.000-06:00",
                                                                          time.localtime(cuando)),
                                "transaction_amount": self.pre[pid].get("auto_recurring", {}).get("transaction_amount", 199),
                                "payment": {"status": "approved"}})
        return 9000 + n


@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_cobros_"))
    (tmp / "secretos").mkdir()
    (tmp / "clientes.json").write_text(json.dumps({
        "dominio": "onixpin.com",
        "dueno": {"slug": "alex", "portal_secreto": "s-dueno", "host_publico": "alex.onixpin.com"},
        "clientes": {"ana": {"portal_secreto": "s-ana", "host_publico": "ana.onixpin.com", "puerto": 1},
                     "beto": {"portal_secreto": "s-beto", "host_publico": "beto.onixpin.com", "puerto": 2}},
    }))
    os.environ["ONIX_BASE"] = str(tmp)
    os.environ["ONIX_PORTAL_DB"] = str(tmp / "cuentas.db")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    os.environ["ONIX_PORTAL_PUERTO"] = str(puerto)
    for m in ("portal", "portal_llaves", "portal_cuenta", "portal_cobros", "portal_dividir"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    correos = []
    P.mandar_correo = lambda para, asunto, texto, html=None: correos.append((para, asunto))
    with P.con() as c:
        for cid, correo, slug, creada in (("c-alex", "alex@x.com", "alex", time.time() - 200 * DIA),
                                          ("c-ana", "ana@x.com", "ana", time.time()),
                                          ("c-beto", "beto@x.com", "beto", time.time() - 40 * DIA)):
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                      (cid, correo, slug.capitalize(), "x", slug, creada))
    mp = MercadoPagoFalso()
    import portal_cobros as PCB
    PCB.CB._pedir = mp
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, puerto, tmp, mp, correos
    srv.shutdown()


def _cobrar(tmp, si=True, **extra):
    (tmp / "planes.json").write_text(json.dumps({"cobrar": si, **extra}))


def _pide(P, puerto, ruta, galleta, datos=None):
    """Sin seguir redirecciones (el link de Mercado Pago no se abre)."""
    cab = {"Cookie": f"{P.GALLETA}={galleta}"}
    cuerpo = None
    if datos is not None:
        cuerpo = urllib.parse.urlencode(datos)
        cab.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": "https://onixpin.com"})
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
    c.request("POST" if datos is not None else "GET", ruta, cuerpo, cab)
    r = c.getresponse()
    return r.status, r.read().decode(), r.getheader("Location")


def _firma(slug, sec):
    ts = str(int(time.time()))
    return {"X-Onix-Slug": slug, "X-Onix-Ts": ts,
            "X-Onix-Firma": hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest()}


def _post(puerto, ruta, datos, h=None):
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(datos).encode(),
                                 {"Content-Type": "application/json", **(h or {})}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _aviso(puerto, tipo, data_id, secreto="wh-sec"):
    ts, rid = str(int(time.time() * 1000)), "req-" + str(time.time())
    return _post(puerto, f"/api/mercadopago?type={tipo}&data.id={data_id}", {"type": tipo, "data": {"id": data_id}},
                 {"x-signature": _firma_mp(secreto, data_id, rid, ts), "x-request-id": rid})


def _espera(f, seg=5):
    fin = time.time() + seg
    while time.time() < fin:
        if f():
            return True
        time.sleep(0.05)
    return False


def test_en_beta_no_se_cobra_ni_se_limita(portal):
    P, puerto, tmp, mp, _ = portal
    _cobrar(tmp, False)
    st, h, _ = _pide(P, puerto, "/cuenta", P.nueva_sesion("c-beto"))
    assert st == 200 and "sin costo" in h and "No hay ninguno" in h and "Escoger" not in h
    st, j = _post(puerto, "/api/plan", {"gasto_usd": 1.5}, _firma("beto", "s-beto"))
    assert st == 200 and j["estado"] == "libre" and j["limitada"] is False
    # aunque alguien mande el formulario a mano, en beta no se crea nada en Mercado Pago
    (tmp / "secretos" / "mercadopago.json").write_text(json.dumps({"access_token": "tok-prueba",
                                                                   "secreto_webhook": "wh-sec"}))
    st, _, _ = _pide(P, puerto, "/cuenta/plan/suscribir", P.nueva_sesion("c-beto"), {"plan": "estudiante"})
    assert st == 400 and not mp.llamadas


def test_sin_plan_queda_limitada_y_pagar_la_desbloquea_sola(portal):
    P, puerto, tmp, mp, correos = portal
    _cobrar(tmp, True)
    st, j = _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))
    assert j["estado"] == "limitada" and j["limitada"] is True and j["cuenta_url"].endswith("/cuenta")
    g = P.nueva_sesion("c-beto")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Escoger Estudiante" in h and "Escoger Pro" in h and "$199 al mes" in h
    st, _, ir = _pide(P, puerto, "/cuenta/plan/suscribir", g, {"plan": "estudiante"})
    assert st == 303 and ir.startswith("https://www.mercadopago.com.mx/") and "preapproval_id=pre1" in ir
    metodo, ruta, datos = mp.llamadas[-1]
    assert (metodo, ruta) == ("POST", "/preapproval")
    assert datos["payer_email"] == "beto@x.com" and datos["external_reference"] == "c-beto|estudiante"
    assert datos["auto_recurring"]["transaction_amount"] == 199 and datos["auto_recurring"]["currency_id"] == "MXN"
    assert datos["back_url"].endswith("/cuenta/plan/listo")
    # todavía no paga: sigue limitada
    assert _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))[1]["limitada"] is True
    # paga en Mercado Pago, llega el aviso firmado y se desbloquea solo
    pago = mp.pagar("pre1")
    st, _ = _aviso(puerto, "subscription_authorized_payment", str(pago))
    assert st == 200
    assert _espera(lambda: _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))[1]["estado"] == "activa")
    j = _post(puerto, "/api/plan", {"gasto_usd": 2.5}, _firma("beto", "s-beto"))[1]
    assert j["limitada"] is False and j["tope_usd"] == AJ["planes"]["estudiante"]["tope_usd"]
    assert _espera(lambda: any("está activo" in a for _, a in correos))
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Activa" in h and "Cancelar mi plan" in h and "Cambiar a Pro" in h and "Llevas el 50%" in h


def test_aviso_con_firma_mala_no_hace_nada(portal):
    P, puerto, tmp, mp, _ = portal
    antes = len(mp.llamadas)
    st, _ = _aviso(puerto, "subscription_preapproval", "pre1", secreto="no-es")
    assert st == 401
    st, _ = _post(puerto, "/api/mercadopago?type=subscription_preapproval&data.id=pre1", {})
    assert st == 401
    time.sleep(0.2)
    assert len(mp.llamadas) == antes


def test_aviso_con_la_clave_del_modo_de_prueba(portal):
    P, puerto, tmp, mp, _ = portal
    ruta = tmp / "secretos" / "mercadopago.json"
    antes = ruta.read_text()
    ruta.write_text(json.dumps({**json.loads(antes), "secreto_webhook_prueba": "wh-prueba"}))
    try:
        assert _aviso(puerto, "subscription_preapproval", "pre1", secreto="wh-prueba")[0] == 200
        assert _aviso(puerto, "subscription_preapproval", "pre1", secreto="wh-sec")[0] == 200
        assert _aviso(puerto, "subscription_preapproval", "pre1", secreto="otra")[0] == 401
        time.sleep(0.5)                       # que terminen los avisos de fondo antes de la siguiente prueba
    finally:
        ruta.write_text(antes)


def test_cambiar_de_plan_y_cancelar(portal):
    P, puerto, tmp, mp, correos = portal
    g = P.nueva_sesion("c-beto")
    st, h, _ = _pide(P, puerto, "/cuenta/plan/cambiar", g, {"plan": "pro"})
    assert st == 200 and "ya tienes Pro" in h
    assert mp.pre["pre1"]["auto_recurring"]["transaction_amount"] == 399
    assert mp.pre["pre1"]["external_reference"] == "c-beto|pro"
    assert _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))[1]["tope_usd"] == AJ["planes"]["pro"]["tope_usd"]
    st, h, _ = _pide(P, puerto, "/cuenta/plan/cancelar", g, {})
    assert st == 200 and "cancelé tu plan" in h and "Sigues con tu plan hasta el" in h
    assert mp.pre["pre1"]["status"] == "cancelled"
    j = _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))[1]
    assert j["estado"] == "cancelada" and j["limitada"] is False       # ya pagó este mes
    # se acaba lo pagado: queda limitada (la revisión de cada 6 horas lo ve sola, sin aviso de Mercado Pago)
    with P.con() as c:
        c.execute("UPDATE cobros SET pagado_hasta = ? WHERE cuenta = 'c-beto'", (time.time() - DIA,))
    assert _post(puerto, "/api/plan", {}, _firma("beto", "s-beto"))[1]["limitada"] is True


def test_cobro_que_no_pasa_da_gracia_y_luego_limita(portal):
    P, puerto, tmp, mp, _ = portal
    import portal_cobros as PCB
    with P.con() as c:
        c.execute("INSERT OR REPLACE INTO cobros (cuenta, plan, mp_id, estado_mp, pagado_hasta, creada) VALUES "
                  "('c-ana', 'estudiante', 'pre-x', 'authorized', ?, ?)", (time.time() - 2 * DIA, time.time() - 40 * DIA))
    assert _post(puerto, "/api/plan", {}, _firma("ana", "s-ana"))[1]["estado"] == "gracia"
    with P.con() as c:
        c.execute("UPDATE cobros SET pagado_hasta = ? WHERE cuenta = 'c-ana'", (time.time() - 20 * DIA,))
    with P.con() as c:
        c.execute("UPDATE cuentas SET creada = ? WHERE id = 'c-ana'", (time.time() - 60 * DIA,))
    assert PCB.estado(P, P.cuenta_por_id("c-ana"))["estado"] == "limitada"


def test_dueno_y_cortesia_nunca_quedan_limitados(portal):
    P, puerto, tmp, mp, _ = portal
    _cobrar(tmp, True)
    j = _post(puerto, "/api/plan", {}, _firma("alex", "s-dueno"))[1]
    assert j["estado"] == "dueno" and j["limitada"] is False and j["tope_usd"] is None
    st, h, _ = _pide(P, puerto, "/cuenta", P.nueva_sesion("c-alex"))
    assert "Escoger" not in h
    import portal_cobros as PCB
    PCB.poner_cortesia(P, "c-ana")
    j = _post(puerto, "/api/plan", {}, _firma("ana", "s-ana"))[1]
    assert j["estado"] == "cortesia" and j["limitada"] is False


def test_api_plan_sin_firma(portal):
    P, puerto, *_ = portal
    assert _post(puerto, "/api/plan", {})[0] == 403
    assert _post(puerto, "/api/plan", {}, _firma("ana", "s-mala"))[0] == 403


def test_las_llaves_de_mercado_pago_no_salen(portal):
    P, puerto, tmp, *_ = portal
    st, h, _ = _pide(P, puerto, "/cuenta", P.nueva_sesion("c-beto"))
    assert "tok-prueba" not in h and "wh-sec" not in h
    clientes = (RAIZ / "nube" / "clientes.py").read_text(encoding="utf-8")
    assert '"mercadopago.json"' in clientes                      # el portal (sin root) la puede leer


def test_pagar_con_la_tarjeta_en_la_pagina(portal):
    P, puerto, tmp, mp, correos = portal
    _cobrar(tmp, True)
    (tmp / "secretos" / "mercadopago.json").write_text(json.dumps({
        "access_token": "tok-prueba", "secreto_webhook": "wh-sec", "public_key": "TEST-1234abcd-5678-efgh"}))
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-dora', 'dora@x.com', 'Dora', 'x', 'dora', ?, 1)", (time.time() - 30 * DIA,))
    g = P.nueva_sesion("c-dora")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert 'href="/cuenta/plan/pagar?plan=estudiante"' in h and "nunca la ve ni la guarda" in h
    st, h, _ = _pide(P, puerto, "/cuenta/plan/pagar?plan=estudiante", g)
    assert st == 200 and "sdk.mercadopago.com/js/v2" in h and "TEST-1234abcd-5678-efgh" in h and "cardPayment" in h
    assert "tok-prueba" not in h and "wh-sec" not in h                  # solo la llave pública va en la página
    assert _pide(P, puerto, "/cuenta/plan/pagar?plan=oro", g)[0] == 400
    # el formulario manda el card_token (nunca la tarjeta)
    st, j, _ = _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "estudiante", "token": "abc"})
    assert st == 400
    antes = len(mp.llamadas)
    st, cuerpo, _ = _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "estudiante", "token": "a" * 32, "correo": "dora.pagos@x.com"})
    j = json.loads(cuerpo)
    metodo, ruta, datos = mp.llamadas[antes]
    assert (metodo, ruta) == ("POST", "/preapproval") and datos["card_token_id"] == "a" * 32
    assert datos["status"] == "authorized" and datos["payer_email"] == "dora.pagos@x.com"
    assert datos["external_reference"] == "c-dora|estudiante"
    # el Mercado Pago de mentiras la deja pendiente: «está revisando tu tarjeta»
    assert st == 202 and j["revision"] is True
    # desde otro sitio no se puede (el portal revisa de dónde viene)
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=10)
    c.request("POST", "/cuenta/plan/tarjeta", urllib.parse.urlencode({"plan": "estudiante", "token": "b" * 32}),
              {"Cookie": f"{P.GALLETA}={g}", "Content-Type": "application/x-www-form-urlencoded",
               "Origin": "https://malo.com"})
    assert c.getresponse().status == 403
    # aprobada: queda activa
    pid = next(k for k, v in mp.pre.items() if v.get("card_token_id") == "a" * 32)
    mp.pre[pid]["status"] = "authorized"
    st, h, _ = _pide(P, puerto, "/cuenta?plan=listo", g)
    assert "tu plan quedó activo" in h


def test_con_cortesia_tambien_puede_escoger_plan(portal):
    """Con cortesía salen los planes; el primer cobro es el día que se acaba la cortesía y, mientras Mercado Pago no
    autorice, la cortesía no se pierde."""
    P, puerto, tmp, mp, _ = portal
    _cobrar(tmp, True)
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-gabi', 'gabi@x.com', 'Gabi', 'x', 'gabi', ?, 1)", (time.time() - 30 * DIA,))
    hasta = time.time() + 7 * DIA
    P.PCB._guardar(P, "c-gabi", plan="cortesia", pagado_hasta=hasta)
    g = P.nueva_sesion("c-gabi")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Cortesía sin costo hasta el" in h and "Escoger Estudiante" in h and "el primer cobro es ese día" in h
    st, h, _ = _pide(P, puerto, "/cuenta/plan/pagar?plan=estudiante", g)
    assert st == 200 and "ese día es el primer cobro" in h
    antes = len(mp.llamadas)
    st, cuerpo, _ = _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "estudiante", "token": "e" * 32})
    datos = mp.llamadas[antes][2]
    assert datos["auto_recurring"]["start_date"].startswith(time.strftime("%Y-%m-%d", time.localtime(hasta)))
    # Mercado Pago la dejó pendiente: sigue con su cortesía
    assert st == 202 and P.PCB.estado(P, P.cuenta_por_id("c-gabi"))["estado"] == "cortesia"
    # la autoriza: queda con su plan y no paga nada hasta que se acabe la cortesía
    pid = next(k for k, v in mp.pre.items() if v.get("card_token_id") == "e" * 32)
    mp.pre[pid]["status"] = "authorized"
    P.PCB.refrescar(P, pid)
    e = P.PCB.estado(P, P.cuenta_por_id("c-gabi"))
    assert e["estado"] == "activa" and e["plan"] == "estudiante" and abs(e["hasta"] - hasta) < 2
    # en beta y sin estar en probar_con, a una cortesía no se le ofrecen planes
    _cobrar(tmp, False)
    P.PCB._guardar(P, "c-gabi", plan="cortesia", pagado_hasta=hasta, mp_id="", estado_mp="")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Escoger Estudiante" not in h
    _cobrar(tmp, True)


def test_tarjeta_rechazada(portal):
    P, puerto, tmp, mp, _ = portal
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-eli', 'eli@x.com', 'Eli', 'x', 'eli', ?, 1)", (time.time() - 30 * DIA,))
    g = P.nueva_sesion("c-eli")
    original = mp.__class__.__call__

    def rechaza(self, token, metodo, ruta, datos=None, espera=20):
        if metodo == "POST" and datos and datos.get("card_token_id"):
            err = CB.Error("Mercado Pago contestó 400: card rejected"); err.codigo = 400
            raise err
        return original(self, token, metodo, ruta, datos, espera)
    mp.__class__.__call__ = rechaza
    try:
        st, cuerpo, _ = _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "pro", "token": "c" * 32})
    finally:
        mp.__class__.__call__ = original
    assert st == 402 and "no aceptó la tarjeta" in json.loads(cuerpo)["error"]
    assert (P.PCB.fila(P, "c-eli") or {}).get("mp_id") in (None, "")


def test_comprador_de_prueba(portal):
    """Con credenciales de prueba, lo que va a Mercado Pago es el correo del comprador de prueba (solo en probar_con)."""
    P, puerto, tmp, mp, _ = portal
    _cobrar(tmp, False, probar_con=["fer@x.com"], correo_pago_prueba="test_user_123@testuser.com")
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-fer', 'fer@x.com', 'Fer', 'x', 'fer', ?, 1)", (time.time() - 30 * DIA,))
    g = P.nueva_sesion("c-fer")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Escoger Estudiante" in h                                   # en beta, pero está en probar_con
    antes = len(mp.llamadas)
    _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "estudiante", "token": "d" * 32, "correo": "fer@x.com"})
    assert mp.llamadas[antes][2]["payer_email"] == "test_user_123@testuser.com"
    _cobrar(tmp, True)


# ------------------------------------------------------------------ la Ónix del cliente
def test_bloqueo_en_la_onix(monkeypatch):
    from nucleo import plan as PLAN
    monkeypatch.setattr(PLAN, "gasto_total", lambda: 1.0)
    monkeypatch.setattr(PLAN, "estado", lambda: None)
    assert PLAN.bloqueo() is None                                 # sin saber nada (o la de Alex): piensa
    monkeypatch.setattr(PLAN, "estado", lambda: {"limitada": True, "cuenta_url": "https://onixpin.com/cuenta"})
    assert "no tiene un plan activo" in PLAN.bloqueo() and PLAN.bloqueo(pesado=False)
    plan = {"estado": "activa", "plan": "estudiante", "tope_usd": 5.0, "limitada": False, "gasto_usd": 0,
            "cuenta_url": "https://onixpin.com/cuenta"}
    monkeypatch.setattr(PLAN, "estado", lambda: plan)
    assert PLAN.bloqueo() is None
    monkeypatch.setattr(PLAN, "gasto_total", lambda: 5.2)
    assert "Ya usaste lo que incluye tu plan" in PLAN.bloqueo() and "Pro" in PLAN.bloqueo()
    assert PLAN.bloqueo(pesado=False) is None                    # lo ligero (resúmenes de clases) sigue
    plan["plan"] = "pro"
    assert "Pro" not in PLAN.bloqueo()
    # en una compu: lo que mandó la nube cuenta aunque aquí se haya gastado poco
    monkeypatch.setattr(PLAN, "gasto_total", lambda: 0.1)
    plan["gasto_usd"] = 6.0
    assert PLAN.bloqueo()


def test_la_compu_guarda_el_plan_del_latido(tmp_path, monkeypatch):
    from nucleo import plan as PLAN
    from nucleo import rutas
    monkeypatch.setattr(rutas, "DATOS", tmp_path)
    monkeypatch.setattr(rutas, "RECURSOS", tmp_path)
    monkeypatch.setitem(PLAN._cache, "v", None)
    monkeypatch.setitem(PLAN._cache, "t", 0.0)
    PLAN.poner({"estado": "limitada", "limitada": True, "tope_usd": None, "cuenta_url": "https://onixpin.com/cuenta"})
    assert json.loads((tmp_path / "plan.json").read_text())["limitada"] is True
    monkeypatch.setitem(PLAN._cache, "v", None)
    assert PLAN.guardado()["estado"] == "limitada"
    # algo viejo (más de 3 días sin saber del portal) ya no limita
    v = json.loads((tmp_path / "plan.json").read_text())
    v["t"] = time.time() - 4 * DIA
    (tmp_path / "plan.json").write_text(json.dumps(v))
    assert PLAN.guardado() is None


def test_jarvis_y_latido_revisan_el_plan():
    j = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    # cada trabajo pesado revisa el plan antes de gastar (los trabajos de programar son el cuarto)
    assert j.count("_PLAN.bloqueo(pesado=True)") == 4 and j.count("_PLAN.bloqueo(pesado=False)") == 2
    ev = (RAIZ / "nucleo" / "eventos.py").read_text(encoding="utf-8")
    assert ev.count('_post(url, token, "/api/latido"') == 1 and "PLAN.poner" in ev
    sv = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    assert '"plan": _plan_para_compus()' in sv


def test_todos_los_correos_con_el_marco_de_onix():
    """Los correos de Ónix (planes, invitaciones, avisos) salen con el marco (logo, tarjeta y pie), no en texto pelón."""
    pc = (RAIZ / "nube" / "portal_cobros.py").read_text(encoding="utf-8")
    po = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    assert "P.mandar_correo" not in pc and "target=P.mandar_aviso" in pc
    assert "target=mandar_correo" not in po


def test_recordatorios_de_renovacion_y_de_fin_de_prueba(portal):
    """Lo que prometen los términos: un correo antes de cada renovación y otro antes de que acabe la prueba, una vez."""
    P, puerto, tmp, mp, correos = portal
    _cobrar(tmp, True)
    import portal_cobros as PCB
    ahora = time.time()
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-hugo', 'hugo@x.com', 'Hugo Paz', 'x', 'hugo', ?, 1)", (ahora - 60 * DIA,))
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-ines', 'ines@x.com', 'Inés', 'x', 'ines', ?, 1)", (ahora - 6 * DIA,))     # su prueba acaba mañana
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-juan', 'juan@x.com', 'Juan', 'x', 'juan', ?, 1)", (ahora - 60 * DIA,))
    PCB._guardar(P, "c-hugo", plan="pro", mp_id="pre-h", estado_mp="authorized", pagado_hasta=ahora + 2 * DIA)
    # Juan se acaba de suscribir (sin cobro todavía): nada de «se renueva»
    PCB._guardar(P, "c-juan", plan="estudiante", mp_id="pre-j", estado_mp="authorized", pagado_hasta=0, creada=ahora)
    antes = len(correos)
    PCB.recordar(P, ahora)
    nuevos = correos[antes:]
    assert ("hugo@x.com", f"Tu plan de Ónix se renueva el {CB.dia(ahora + 2 * DIA)}") in nuevos
    assert any(para == "ines@x.com" and "Tu prueba de Ónix termina" in asunto for para, asunto in nuevos)
    assert not any(para == "juan@x.com" for para, _ in nuevos)
    # una sola vez por fecha
    antes = len(correos)
    PCB.recordar(P, ahora + 3600)
    assert not [x for x in correos[antes:] if x[0] in ("hugo@x.com", "ines@x.com")]


def test_cancelar_una_suscripcion_que_mercado_pago_ya_no_conoce(portal):
    """De cuando eran llaves de prueba: con las reales Mercado Pago contesta 404 y se da por cancelada aquí."""
    P, puerto, tmp, mp, _ = portal
    import portal_cobros as PCB
    PCB._guardar(P, "c-juan", plan="estudiante", mp_id="pre-de-prueba", estado_mp="authorized",
                 pagado_hasta=time.time() + 5 * DIA)
    PCB.cancelar_o_ya_no_existe(P, "pre-de-prueba")                     # el falso dice «no existe» (como un 404)
    assert PCB.fila(P, "c-juan")["estado_mp"] == "cancelled"
    assert PCB.estado(P, P.cuenta_por_id("c-juan"))["estado"] == "cancelada"


def test_cortesia_a_todas_las_cuentas_de_la_beta():
    import sqlite3
    sys.path.insert(0, str(RAIZ / "nube"))
    import clientes as CL
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE cuentas (id TEXT, correo TEXT, slug TEXT)")
    c.execute("CREATE TABLE cobros (cuenta TEXT PRIMARY KEY, plan TEXT, mp_id TEXT, estado_mp TEXT, pagado_hasta REAL, "
              "creada REAL, actualizada REAL)")
    c.executemany("INSERT INTO cuentas VALUES (?,?,?)", [("1", "alex@x.com", "alex"), ("2", "ana@x.com", "ana"),
                                                          ("3", "paga@x.com", "paga"), ("4", "regalo@x.com", "regalo")])
    c.execute("INSERT INTO cobros (cuenta, plan, estado_mp, pagado_hasta) VALUES ('3', 'pro', 'authorized', 9e9)")
    c.execute("INSERT INTO cobros (cuenta, plan, pagado_hasta) VALUES ('4', 'cortesia', 1e9)")
    puestas = CL.cortesia_a_todos(c, "alex")
    assert sorted(puestas) == ["ana@x.com", "regalo@x.com"]           # ni tú ni el que ya paga
    filas = {cid: (plan, float(h or 0)) for cid, plan, h in c.execute("SELECT cuenta, plan, pagado_hasta FROM cobros")}
    assert filas["2"] == ("cortesia", 0.0) and filas["4"] == ("cortesia", 0.0) and filas["3"][0] == "pro"


def test_la_pagina_y_los_terminos_dicen_que_es_beta_sin_costo():
    """26 nov 2026: los términos también quedaron en beta (sección 15 «Costo»), sin precios ni prueba de 7 días."""
    web = (RAIZ / "nube" / "web" / "_fuente.html").read_text(encoding="utf-8")
    po = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    aw = (RAIZ / "nube" / "armar_web.py").read_text(encoding="utf-8")
    assert "Gratis por ahora" not in web and "gratis por ahora" not in aw
    assert "$199" not in web and "7 días gratis" not in web and "7 días gratis" not in aw   # la página está en beta
    assert "<h2>15. Costo</h2>" in po and "En beta, sin costo." in po
    assert "Estudiante cuesta $199 al mes" not in po and "7 días de prueba" not in po


def test_la_pagina_esta_en_beta_sin_planes_ni_precios():
    idx = (RAIZ / "nube" / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="planes"' not in idx and "$199" not in idx and "$399" not in idx and 'href="/#planes"' not in idx
    assert '<span class="beta">Beta</span>' in idx and "En beta, por invitación" in idx
    assert (RAIZ / "nube" / "web" / "plex-condensed-semibold.woff2").stat().st_size > 1000
    assert CB.PLANES["estudiante"]["precio"] == 199 and CB.PLANES["pro"]["precio"] == 399   # lo mismo que dice la página


def test_tarjeta_pagos_y_facturacion_en_tu_cuenta(portal):
    """Tu cuenta › Plan y facturación: la tarjeta (marca y últimos 4), cambiarla, cada pago y pedir su factura."""
    P, puerto, tmp, mp, correos = portal
    _cobrar(tmp, True)
    (tmp / "secretos" / "mercadopago.json").write_text(json.dumps({
        "access_token": "tok-prueba", "secreto_webhook": "wh-sec", "public_key": "TEST-1234abcd-5678-efgh"}))
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-kari', 'kari@x.com', 'Kari', 'x', 'kari', ?, 1)", (time.time() - 30 * DIA,))
    g = P.nueva_sesion("c-kari")
    st, cuerpo, _ = _pide(P, puerto, "/cuenta/plan/tarjeta", g, {"plan": "estudiante", "token": "f" * 32,
                                                                 "marca": "visa", "ultimos": "3764"})
    pid = next(k for k, v in mp.pre.items() if v.get("card_token_id") == "f" * 32)
    mp.pagar(pid)
    P.PCB.refrescar(P, pid)
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "Visa terminación 3764" in h and "Cambiar tarjeta" in h and "Pagado" in h and "Poner mis datos" in h
    # cambiar la tarjeta: va a Mercado Pago con el card_token nuevo y se guarda la marca
    st, h, _ = _pide(P, puerto, "/cuenta/plan/tarjeta-nueva", g)
    assert st == 200 and "Guardar tarjeta" in h and "no se te cobra nada" in h
    st, cuerpo, _ = _pide(P, puerto, "/cuenta/plan/cambiar-tarjeta", g, {"token": "g" * 32, "marca": "master",
                                                                         "ultimos": "0366"})
    assert st == 200 and json.loads(cuerpo)["ir"].startswith("/cuenta?plan=tarjeta")
    assert mp.pre[pid]["card_token_id"] == "g" * 32
    assert "Mastercard terminación 0366" in _pide(P, puerto, "/cuenta", g)[1]
    # datos de facturación: se validan
    st, h, _ = _pide(P, puerto, "/cuenta/plan/facturacion", g, {"rfc": "XXXX", "razon": "Kari", "regimen": "605",
                                                                "cp": "76000", "uso": "G03"})
    assert st == 400 and "RFC no se ve bien" in h
    st, h, ir = _pide(P, puerto, "/cuenta/plan/facturacion", g, {"rfc": "kaxk900101ab1", "razon": "Karina Pérez",
                                                                 "regimen": "626", "cp": "76000", "uso": "G03"})
    assert st == 303 and ir.endswith("plan=facturacion#plan")
    st, h, _ = _pide(P, puerto, "/cuenta", g)
    assert "KAXK900101AB1" in h and "KARINA PÉREZ" in h and "Pedir factura" in h
    pago = P.PCB.pagos_de(P, "c-kari")[0]["id"]
    antes = len(correos)
    st, h, _ = _pide(P, puerto, "/cuenta/plan/factura", g, {"pago": pago})
    assert st == 200 and "tu factura quedó pedida" in h
    assert any("piden factura (KAXK900101AB1)" in a for _, a in correos[antes:])
    st, h, _ = _pide(P, puerto, "/cuenta/plan/factura", g, {"pago": pago})
    assert "ya la pediste" in h
    assert "Factura pedida" in _pide(P, puerto, "/cuenta", g)[1]
    # un pago que no es tuyo: no
    assert _pide(P, puerto, "/cuenta/plan/factura", g, {"pago": "999999"})[0] == 400


def test_el_plan_dice_cuantas_compus(portal):
    P, puerto, tmp, mp, _ = portal
    _cobrar(tmp, True)
    a = CB.ajustes(tmp)
    assert CB.estado_de({"plan": "estudiante", "estado_mp": "authorized", "pagado_hasta": time.time() + DIA}, 0, a)["compus"] == 2
    assert CB.estado_de({"plan": "pro", "estado_mp": "authorized", "pagado_hasta": time.time() + DIA}, 0, a)["compus"] == 4
    assert CB.estado_de(None, 0, a, dueno=True)["compus"] is None
    st, j = _post(puerto, "/api/plan", {"compus": 1}, _firma("beto", "s-beto"))
    assert "compus" in j
    assert P.PCB.fila(P, "c-beto")["compus_n"] == 1
