"""Tus suscriptores (nube/portal_admin.py): solo la Ónix de Alex ve la lista; aceptar y denegar mandan su correo; dar
tiempo, quitarlo, pausar el acceso y cancelar el cobro; nada cambia sin {"seguro": true} y cada firma sirve una vez."""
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
DIA = 86400


@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_suscriptores_"))
    (tmp / "secretos").mkdir()
    (tmp / "clientes.json").write_text(json.dumps({
        "dominio": "onixpin.com",
        "dueno": {"slug": "alex", "portal_secreto": "s-dueno", "host_publico": "alex.onixpin.com"},
        "clientes": {"ana": {"portal_secreto": "s-ana", "host_publico": "ana.onixpin.com", "puerto": 1}},
    }))
    (tmp / "secretos" / "invitados.json").write_text(json.dumps({"correos": ["viejo@x.com"]}))
    os.environ["ONIX_BASE"] = str(tmp)
    os.environ["ONIX_PORTAL_DB"] = str(tmp / "cuentas.db")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    os.environ["ONIX_PORTAL_PUERTO"] = str(puerto)
    sys.path.insert(0, str(RAIZ / "nube"))
    for m in ("portal", "portal_llaves", "portal_cuenta", "portal_cobros", "portal_admin", "portal_dividir"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    correos = []
    P.mandar_correo = lambda para, asunto, texto, html=None: correos.append((para, asunto, texto)) or True
    with P.con() as c:
        for cid, correo, nombre, slug in (("c-alex", "alex@x.com", "Alex", "alex"), ("c-ana", "ana@x.com", "Ana López", "ana")):
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                      (cid, correo, nombre, "x", slug, time.time() - 50 * DIA))
    P.guardar_solicitud("beto@x.com", "Beto Ruiz", "escuela", "Para mis clases", "1.1.1.1")
    P.guardar_solicitud("caro@x.com", "Caro", "trabajo", "", "1.1.1.2")
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, puerto, tmp, correos
    srv.shutdown()


_n = [0, 0]


def _firma(slug="alex", sec="s-dueno"):
    _n[0] += 1
    _n[1] = _n[1] or int(time.time()) + 30
    ts = str(_n[1] - _n[0])                            # cada petición con su propia firma (no se aceptan repetidas)
    return {"X-Onix-Slug": slug, "X-Onix-Ts": ts,
            "X-Onix-Firma": hmac.new(sec.encode(), f"llave|{slug}|{ts}".encode(), "sha256").hexdigest()}


def _post(puerto, datos, h=None):
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/admin", json.dumps(datos).encode(),
                                 {"Content-Type": "application/json", **(h if h is not None else _firma())}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _persona(j, correo):
    return next(g for g in j["gente"] if g["correo"] == correo)


def test_solo_la_onix_del_dueno(portal):
    P, puerto, *_ = portal
    assert _post(puerto, {"accion": "lista"}, {})[0] == 403
    assert _post(puerto, {"accion": "lista"}, _firma("ana", "s-ana"))[0] == 403          # un cliente, bien firmado
    assert _post(puerto, {"accion": "lista"}, _firma("alex", "s-mala"))[0] == 403
    h = _firma()
    assert _post(puerto, {"accion": "lista"}, h)[0] == 200
    assert _post(puerto, {"accion": "lista"}, h)[0] == 403                                # la misma firma otra vez


def test_la_lista(portal):
    P, puerto, *_ = portal
    st, j = _post(puerto, {"accion": "lista"})
    assert st == 200
    assert [e["correo"] for e in j["esperando"]] == ["beto@x.com", "caro@x.com"]          # el que más lleva, primero
    assert j["esperando"][0]["nombre"] == "Beto Ruiz" and j["esperando"][0]["uso"] == "Escuela"
    assert any(i["correo"] == "viejo@x.com" and not i["quitable"] for i in j["invitados"])
    ana = _persona(j, "ana@x.com")
    assert ana["nombre"] == "Ana López" and ana["con_onix"] and not ana["dueno"]
    assert _persona(j, "alex@x.com")["dueno"] is True
    assert j["resumen"]["con_onix"] == 1 and j["resumen"]["esperando"] == 2


def test_nada_cambia_sin_confirmar(portal):
    P, puerto, _, correos = portal
    antes = len(correos)
    st, j = _post(puerto, {"accion": "aceptar", "correo": "beto@x.com"})
    assert st == 400 and "confirm" in j["error"]
    assert len(correos) == antes and not P.invitado("beto@x.com")


def test_aceptar_manda_correo_y_ya_puede_registrarse(portal):
    P, puerto, _, correos = portal
    assert not P.invitado("beto@x.com")
    st, j = _post(puerto, {"accion": "aceptar", "correo": "beto@x.com", "dias": 30, "seguro": True})
    assert st == 200 and j["ok"] and "Le llegó el correo" in j["texto"]
    para, asunto, texto = correos[-1]
    assert para == "beto@x.com" and "invitación" in asunto and "Hola Beto" in texto and "un mes" in texto
    assert "/registro" in texto
    assert P.invitado("beto@x.com")
    assert all(e["correo"] != "beto@x.com" for e in j["esperando"])
    assert any(i["correo"] == "beto@x.com" and i["regalo_dias"] == 30 for i in j["invitados"])
    # crea su cuenta: le toca su mes de cortesía
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES "
                  "('c-beto', 'beto@x.com', 'Beto Ruiz', 'x', 'beto', ?, 1)", (time.time(),))
    st, j = _post(puerto, {"accion": "lista"})
    beto = _persona(j, "beto@x.com")
    assert beto["estado"] == "cortesia" and beto["dias_quedan"] in (30, 31)


def test_denegar_manda_correo_y_no_puede_registrarse(portal):
    P, puerto, _, correos = portal
    st, j = _post(puerto, {"accion": "denegar", "correo": "caro@x.com", "seguro": True})
    assert st == 200 and "Denegaste a Caro" in j["texto"]
    para, asunto, texto = correos[-1]
    assert para == "caro@x.com" and "Por ahora no hay acceso disponible" in texto
    assert not P.invitado("caro@x.com")
    assert any(x["correo"] == "caro@x.com" for x in j["denegadas"]) and not j["esperando"]
    # te arrepientes: aceptarla de todos modos
    st, j = _post(puerto, {"accion": "aceptar", "correo": "caro@x.com", "seguro": True})
    assert st == 200 and P.invitado("caro@x.com")


def test_invitar_a_alguien_nuevo_con_tiempo(portal):
    P, puerto, _, correos = portal
    st, j = _post(puerto, {"accion": "invitar", "correo": "Dani@X.com", "nombre": "Dani", "dias": -1, "seguro": True})
    assert st == 200 and P.invitado("dani@x.com")
    assert correos[-1][0] == "dani@x.com" and "sin fecha de fin" in correos[-1][2]
    assert _post(puerto, {"accion": "invitar", "correo": "ana@x.com", "seguro": True})[0] == 409   # ya tiene cuenta
    assert _post(puerto, {"accion": "invitar", "correo": "no es correo", "seguro": True})[0] == 400
    assert _post(puerto, {"accion": "invitar", "correo": "e@x.com", "dias": 3, "seguro": True})[0] == 400
    st, j = _post(puerto, {"accion": "quitar_invitacion", "correo": "dani@x.com", "seguro": True})
    assert st == 200 and not P.invitado("dani@x.com")


def test_dar_y_quitar_tiempo(portal):
    P, puerto, _, correos = portal
    # el correo tiene que coincidir con la cuenta (por si la lista estaba vieja)
    assert _post(puerto, {"accion": "dar", "id": "c-ana", "correo": "otra@x.com", "dias": 30, "seguro": True})[0] == 404
    st, j = _post(puerto, {"accion": "dar", "id": "c-ana", "correo": "ana@x.com", "dias": 30, "seguro": True})
    assert st == 200 and _persona(j, "ana@x.com")["estado"] == "cortesia"
    assert _persona(j, "ana@x.com")["dias_quedan"] in (30, 31)
    assert correos[-1][0] == "ana@x.com" and "sin costo hasta el" in correos[-1][2]
    st, j = _post(puerto, {"accion": "dar", "id": "c-ana", "correo": "ana@x.com", "dias": 7, "seguro": True})
    assert _persona(j, "ana@x.com")["dias_quedan"] in (37, 38)                             # se suma
    st, j = _post(puerto, {"accion": "quitar_tiempo", "id": "c-ana", "correo": "ana@x.com", "seguro": True})
    assert st == 200 and _persona(j, "ana@x.com")["estado"] != "cortesia"
    # a ti no
    assert _post(puerto, {"accion": "dar", "id": "c-alex", "correo": "alex@x.com", "dias": 30, "seguro": True})[0] == 404


def test_pausar_y_regresar_el_acceso(portal):
    P, puerto, _, correos = portal
    st, j = _post(puerto, {"accion": "suspender", "id": "c-ana", "correo": "ana@x.com", "seguro": True})
    assert st == 200 and _persona(j, "ana@x.com")["limitada"] is True
    assert "en pausa" in correos[-1][1]
    # su Ónix lo sabe al preguntar su plan
    ts = str(int(time.time()))
    h = {"X-Onix-Slug": "ana", "X-Onix-Ts": ts,
         "X-Onix-Firma": hmac.new(b"s-ana", f"llave|ana|{ts}".encode(), "sha256").hexdigest(),
         "Content-Type": "application/json"}
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/plan", b"{}", h, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        plan = json.loads(r.read())
    assert plan["estado"] == "suspendida" and plan["limitada"] is True
    st, j = _post(puerto, {"accion": "reactivar", "id": "c-ana", "correo": "ana@x.com", "seguro": True})
    assert st == 200 and _persona(j, "ana@x.com")["limitada"] is False
    assert "otra vez" in correos[-1][1]


def test_cancelar_cobro_sin_cobro(portal):
    P, puerto, *_ = portal
    st, j = _post(puerto, {"accion": "cancelar_cobro", "id": "c-ana", "correo": "ana@x.com", "seguro": True})
    assert st == 400 and "no tiene un cobro activo" in j["error"]


def test_la_app_pide_face_id_para_cambiar_algo():
    sv = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    i = sv.index('if ruta == "/app/suscriptores"')
    bloque = sv[i:i + 900]
    assert "SR.reauth_ok(self)" in bloque and "SR.pedir_reauth(self)" in bloque and '"/api/admin"' in bloque


def test_pagos_por_fuera_referido_y_comision(portal):
    P, puerto, _, _ = portal
    with P.con() as c:
        c.execute("INSERT OR IGNORE INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                  ("c-luis", "luis@x.com", "Luis", "x", "luis", time.time() - 10 * DIA))
    base = {"id": "c-ana", "correo": "ana@x.com", "seguro": True}
    # sin referido no hay comisión
    cod, j = _post(puerto, {**base, "accion": "pago", "monto": "300", "dias": 30, "comision": 30})
    assert cod == 400 and "referido" in j["texto"]
    cod, j = _post(puerto, {**base, "accion": "referido", "por_cuenta": "c-luis", "pct": 10})
    assert cod == 200 and "Luis" in j["texto"] and _persona(j, "ana@x.com")["referido"]["pct"] == 10
    cod, j = _post(puerto, {**base, "accion": "pago", "monto": "$300", "dias": 30, "comision": 30, "nota": "transferencia"})
    assert cod == 200 and "Tiene acceso hasta" in j["texto"] and "Comisión de $30" in j["texto"]
    ana = _persona(j, "ana@x.com")
    assert ana["total_pagado"] == 300 and ana["pago_fuera_vigente"] and ana["pagos"][0]["referido"] == "Luis"
    assert j["resumen"]["fuera_mes"] >= 300 and j["resumen"]["comisiones_por_pagar"] >= 30
    luis = next(r for r in j["referidores"] if r["nombre"] == "Luis")
    assert luis["por_pagar"] >= 30 and luis["referidos"] >= 1
    # el segundo mes se encadena al primero
    hasta1 = ana["pagado_fuera_hasta"]
    cod, j = _post(puerto, {**base, "accion": "pago", "monto": 300, "dias": 30})
    assert _persona(j, "ana@x.com")["total_pagado"] == 600
    pid = _persona(j, "ana@x.com")["pagos"][-1]["id"]          # el del primer mes (con comisión)
    cod, j = _post(puerto, {**base, "accion": "comision_pagada", "pago": pid})
    assert cod == 200 and next(p for p in _persona(j, "ana@x.com")["pagos"] if p["id"] == pid)["comision_pagada"]
    assert next(r for r in j["referidores"] if r["nombre"] == "Luis")["pagado"] >= 30
    assert _persona(j, "ana@x.com")["pagado_fuera_hasta"] > hasta1
    # cosas que no se pueden
    assert _post(puerto, {**base, "accion": "pago", "monto": "-5", "dias": 30})[0] == 400
    assert _post(puerto, {**base, "accion": "pago", "monto": 100, "dias": 45})[0] == 400
    assert _post(puerto, {**base, "accion": "pago", "monto": 100, "dias": 0, "fecha": "2020-01-01"})[0] == 400
    assert _post(puerto, {**base, "accion": "referido", "por_cuenta": "c-ana", "pct": 10})[0] == 400
    assert _post(puerto, {**base, "accion": "pago", "monto": 100, "dias": 30})[0] == 200
    assert _post(puerto, {"id": "c-ana", "correo": "otro@x.com", "seguro": True, "accion": "pago", "monto": 1, "dias": 0})[0] == 404
    # quitar un pago y el referido
    cod, j = _post(puerto, {**base, "accion": "quitar_pago", "pago": pid})
    assert cod == 200 and all(p["id"] != pid for p in _persona(j, "ana@x.com")["pagos"])
    cod, j = _post(puerto, {**base, "accion": "referido", "por_cuenta": "", "por_nombre": "", "pct": 0})
    assert cod == 200 and _persona(j, "ana@x.com")["referido"] is None


def test_espera_a_que_su_direccion_exista_antes_de_mandarlo(portal):
    """El primer cliente vio «no existe el dominio»: su compu preguntó por su dirección antes de que existiera y su
    internet se quedó con eso 30 minutos. El portal ahora espera a que Cloudflare y Google ya la vean."""
    P = portal[0]
    preguntas, ronda = [], {"n": 0}

    class R:
        def __init__(self, d): self.d = d
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.d).encode()

    def abrir(req, timeout=0):
        preguntas.append(req.full_url)
        if ronda["n"] < 2:
            return R({"Status": 3})                     # NXDOMAIN: todavía no existe
        return R({"Status": 0, "Answer": [{"type": 1, "data": "104.21.47.134"}]})

    def dormir(s):
        ronda["n"] += 1
    assert P.esperar_dns("https://beto.onixpin.com/entrar?x=1", tope=30, cada=3, abrir=abrir, dormir=dormir)
    assert ronda["n"] == 2 and all("beto.onixpin.com" in u for u in preguntas)
    assert any("cloudflare-dns.com" in u for u in preguntas) and any("dns.google" in u for u in preguntas)
    ronda["n"] = -100
    assert not P.esperar_dns("https://nunca.onixpin.com/", tope=9, cada=3, abrir=abrir, dormir=lambda s: None)
    assert P.esperar_dns("https://algo.ts.net:9443/", abrir=lambda *a, **k: 1 / 0)    # por Tailscale no se espera
