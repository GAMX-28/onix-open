"""Grupos del Walkie (docs/GRUPOS.md): el hub solo guarda y entrega paquetes MLS cifrados, revisa quién puede qué y
nunca escribe el contenido en el log; la nube de cada cliente solo reenvía una lista cerrada de acciones.

Se levanta el hub de verdad en 127.0.0.1 (puerto al azar) con su base en una carpeta temporal. Las cuentas son de
mentiras y los paquetes se arman aquí: el hub solo lee los encabezados en claro de MLS (versión, wire_format,
group_id, epoch y content_type), así que lo demás es relleno."""
import base64
import http.client
import io
import json
import logging
import os
import secrets
import socket
import sqlite3
import struct
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
import walkie_hub as WH  # noqa: E402


def _b64(b):
    return base64.b64encode(b).decode()


def _gid():
    return base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode()


def _disp():
    return "cel_" + secrets.token_hex(8)


# ---- paquetes MLS armados a mano: solo los encabezados en claro que el hub lee (RFC 9420); lo demás es relleno
def _vec(b):
    n = len(b)
    if n < 64:
        return bytes([n]) + b
    if n < 16384:
        return struct.pack(">H", 0x4000 | n) + b
    return struct.pack(">I", 0x80000000 | n) + b


def _gbytes(gid):
    return base64.urlsafe_b64decode(gid + "==")


def app(gid, epoca, texto=b"hola"):
    """Un PrivateMessage de aplicación (lo que manda la app al escribir): encabezados en claro y el resto «cifrado»."""
    return (struct.pack(">HH", 1, 2) + _vec(_gbytes(gid)) + struct.pack(">QB", epoca, 1) + _vec(b"")
            + _vec(b"remitente") + _vec(texto))


def commit(gid, epoca, cuerpo=b"commit", privado=False):
    """Un Commit: de fábrica PublicMessage de un miembro (leaf 0); con privado, PrivateMessage."""
    if privado:
        return (struct.pack(">HH", 1, 2) + _vec(_gbytes(gid)) + struct.pack(">QB", epoca, 3) + _vec(b"")
                + _vec(b"remitente") + _vec(cuerpo))
    return struct.pack(">HH", 1, 1) + _vec(_gbytes(gid)) + struct.pack(">QBI", epoca, 1, 0) + _vec(b"") + b"\x03" + cuerpo


def welcome(cuerpo=b"secretos"):
    return struct.pack(">HHH", 1, 3, 1) + _vec(cuerpo) + _vec(b"group-info")


def llave(cuerpo=b"kp"):
    return struct.pack(">HHHH", 1, 5, 1, 1) + cuerpo


class Cuenta:
    def __init__(self, puerto, nombre):
        r = WH.registrar(nombre)
        self.puerto, self.id, self.llave, self.disp = puerto, r["id"], r["llave"], _disp()
        assert self.post("llaves", dispositivo=self.disp, paquetes=[])[0] == 200    # da de alta su cel

    def pedir(self, metodo, ruta, cuerpo=None, crudo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=60)
        datos = crudo if crudo is not None else (json.dumps(cuerpo).encode() if cuerpo is not None else None)
        c.request(metodo, ruta, body=datos, headers={"X-Walkie-Cuenta": self.id, "X-Walkie-Llave": self.llave})
        r = c.getresponse()
        cuerpo_r = r.read()
        c.close()
        return r.status, (json.loads(cuerpo_r) if "json" in (r.getheader("Content-Type") or "") else cuerpo_r)

    def solo_cabeceras(self, ruta, largo):
        """Anuncia un cuerpo de «largo» bytes sin mandarlo: el hub tiene que contestar 413 sin esperarlo."""
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=60)
        c.putrequest("POST", ruta)
        for k, v in (("X-Walkie-Cuenta", self.id), ("X-Walkie-Llave", self.llave), ("Content-Length", str(largo))):
            c.putheader(k, v)
        c.endheaders()
        r = c.getresponse()
        cuerpo = json.loads(r.read())
        c.close()
        return r.status, cuerpo

    def post(self, accion, **d):
        return self.pedir("POST", "/grupos/" + accion, d)

    def get(self, accion, **q):
        return self.pedir("GET", "/grupos/" + accion + ("?" + urlencode(q) if q else ""))

    def mandar(self, gid, epoca, texto=b"hola"):
        return self.post("mandar", grupo=gid, dispositivo=self.disp, datos=_b64(app(gid, epoca, texto)))

    def commit(self, gid, epoca, cuerpo=b"update"):
        return self.post("mandar", grupo=gid, dispositivo=self.disp, datos=_b64(commit(gid, epoca, cuerpo)))

    def blob(self, gid, datos):
        return self.pedir("POST", f"/grupos/blob?grupo={gid}", crudo=datos)

    def bandeja(self, **q):
        st, r = self.get("bandeja", dispositivo=self.disp, **q)
        assert st == 200, r
        return r


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setattr(WH, "CARPETA", tmp_path)
    monkeypatch.setattr(WH, "AUDIOS", tmp_path / "audios")
    monkeypatch.setattr(WH, "BLOBS", tmp_path / "grupos_blobs")
    monkeypatch.setattr(WH, "DB", tmp_path / "walkie.db")
    WH.preparar()
    WH._veces.clear()
    WH._bytes_dia.clear()
    srv = WH._ServidorLimitado(("127.0.0.1", 0), WH.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    class Hub:
        puerto = srv.server_address[1]
        carpeta = tmp_path

        def cuenta(self, nombre="Ana"):
            return Cuenta(self.puerto, nombre)

        def base(self):
            c = sqlite3.connect(tmp_path / "walkie.db")
            c.row_factory = sqlite3.Row
            return c
    yield Hub()
    srv.shutdown()
    srv.server_close()


def crear(admin):
    st, r = admin.post("crear", dispositivo=admin.disp)
    assert st == 200, r
    return r["grupo"]


def pedir_entrar(admin, gid, otro):
    """otro publica una llave de su dispositivo y usa un código que sacó el admin: queda pendiente."""
    assert otro.post("llaves", dispositivo=otro.disp, paquetes=[_b64(llave(b"kp-" + otro.id.encode()))])[0] == 200
    st, inv = admin.post("invitar", grupo=gid)
    assert st == 200, inv
    assert otro.post("unirse", codigo=inv["codigo"], dispositivo=otro.disp) == (200, {"grupo": gid,
                                                                                      "estado": "pendiente"})


def aprobar(admin, gid, otro, epoca, cuerpo=b"add"):
    st, r = admin.post("aprobar", grupo=gid, cuenta=otro.id, commit=_b64(commit(gid, epoca, cuerpo)),
                       welcome=[{"dispositivo": otro.disp, "datos": _b64(welcome(b"w-" + otro.id.encode()))}])
    assert st == 200, r
    return r["epoca"]


def quitar(admin, gid, otro, epoca):
    st, r = admin.post("quitar", grupo=gid, cuenta=otro.id, commit=_b64(commit(gid, epoca, b"remove")))
    assert st == 200, r
    return r["epoca"]


def meter(admin, gid, otro, epoca):
    pedir_entrar(admin, gid, otro)
    return aprobar(admin, gid, otro, epoca)


def lista_de(cuenta, gid):
    st, r = cuenta.get("lista")
    assert st == 200
    return next((g for g in r["grupos"] if g["grupo"] == gid), None)


# ------------------------------------------------------------------ crear, invitar, unirse
def test_crear_lo_deja_de_admin_en_la_epoca_cero(hub):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    g = lista_de(ana, gid)
    assert g["rol"] == "admin" and g["estado"] == "activo" and g["epoca"] == 0 and g["ultimo_seq"] == 0
    assert g["ttl"] == 604800 and g["pendientes"] == [] and g["por_quitar"] == []
    assert g["miembros"] == [{"cuenta": ana.id, "nombre": "Ana", "color": WH.COLORES[0], "rol": "admin"}]
    assert len(base64.urlsafe_b64decode(gid + "==")) == 16       # 16 bytes: el group_id de MLS


def test_crear_no_deja_saber_si_un_grupo_existe(hub):
    """Caso del auditor: «crear» con el id de un grupo ajeno daba 409 «existe». Ahora el id lo arma el hub y el que
    mande la app ni se lee."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    st, r = beto.post("crear", grupo=gid, dispositivo=beto.disp)
    assert st == 200 and r["grupo"] != gid and r["rol"] == "admin" and r["epoca"] == 0
    assert lista_de(beto, gid) is None


@pytest.mark.parametrize("accion, cuerpo", [
    ("invitar", {"grupo": "corto"}),
    ("invitar", {"grupo": "A" * 21 + "B"}),                      # bits de sobra: no es canónico
    ("invitar", {"grupo": ["A" * 22]}),
    ("crear", {"dispositivo": "corto"}),
    ("crear", {"dispositivo": "cel/../../etc/passwd!!"}),
    ("mandar", {"grupo": "A" * 22, "dispositivo": "cel_0123456789abcdef", "datos": "no*b64"}),
    ("mandar", {"grupo": "A" * 22, "dispositivo": "cel_0123456789abcdef", "datos": "ñ"}),
    ("mandar", {"grupo": "A" * 22, "dispositivo": "cel_0123456789abcdef", "datos": ""}),
    ("mandar", {"grupo": "A" * 22, "dispositivo": "cel_0123456789abcdef", "datos": ["aGk="]}),
    ("mandar", {"grupo": "A" * 22, "dispositivo": "cel_0123456789abcdef", "datos": "aGk="}),     # no es MLS
    ("llaves", {"dispositivo": "cel_0123456789abcdef", "paquetes": "aGk="}),
    ("llaves", {"dispositivo": "cel_0123456789abcdef", "paquetes": ["aGk="]}),                   # no es KeyPackage
    ("aprobar", {"grupo": "A" * 22, "cuenta": "w000000000000", "commit": "aGk=", "welcome": []}),
    ("unirse", {"codigo": {"x": 1}, "dispositivo": "cel_0123456789abcdef"}),
    ("ttl", {"grupo": "A" * 22, "segundos": 100}),
])
def test_campos_raros_dan_400(hub, caplog, accion, cuerpo):
    st, r = hub.cuenta().post(accion, **cuerpo)
    assert st == 400 and r["error"]
    assert "Traceback" not in caplog.text


@pytest.mark.parametrize("crudo", [b"{", b"[]", b"\xff\xfe", b"[" * 100000 + b"]" * 100000, b'"x"'])
def test_un_cuerpo_que_no_es_objeto_da_400(hub, caplog, crudo):
    st, r = hub.cuenta().pedir("POST", "/grupos/crear", crudo=crudo)
    assert st == 400 and r["error"]
    assert "Traceback" not in caplog.text


def test_sin_llave_o_ruta_que_no_existe(hub):
    ana = hub.cuenta()
    ana.llave = "otra"
    assert ana.post("crear", dispositivo=_disp())[0] == 401
    beto = hub.cuenta()
    assert beto.post("registrar")[0] == 404 and beto.get("nada")[0] == 404
    assert beto.get("blob/../../walkie.db")[0] == 404


def test_la_bandeja_no_da_de_alta_dispositivos(hub):
    """Caso del auditor: 5 GET a la bandeja con ids inventados llenaban los 5 lugares de la cuenta por 30 días y el cel
    de verdad ya no podía entrar a ningún grupo. Ahora solo «llaves» da de alta."""
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    for _ in range(6):
        st, r = ana.get("bandeja", dispositivo=_disp())
        assert st == 404 and r["motivo"] == "dispositivo"
    otro = _disp()
    assert ana.post("crear", dispositivo=otro)[1]["motivo"] == "dispositivo"
    assert ana.post("mandar", grupo=gid, dispositivo=otro, datos=_b64(app(gid, 0)))[1]["motivo"] == "dispositivo"
    assert ana.post("unirse", codigo="ABCD-EFGH", dispositivo=otro)[1]["motivo"] == "dispositivo"
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_dispositivos").fetchone()[0] == 1
    assert ana.post("llaves", dispositivo=otro, paquetes=[])[0] == 200
    assert ana.post("crear", dispositivo=otro)[0] == 200 and ana.get("bandeja", dispositivo=otro)[0] == 200


def test_olvidar_un_dispositivo_propio(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    meter(ana, gid, beto, 0)                                      # su Welcome sigue sin entregar
    otros = [_disp() for _ in range(4)]
    for d in otros:
        assert beto.post("llaves", dispositivo=d, paquetes=[_b64(llave())])[0] == 200
    assert beto.post("llaves", dispositivo=_disp(), paquetes=[])[1]["motivo"] == "dispositivos"
    assert ana.post("olvidar", dispositivo=otros[0])[0] == 404     # el de otra cuenta no
    assert beto.post("olvidar", dispositivo=otros[0]) == (200, {"ok": True})
    assert beto.post("olvidar", dispositivo=beto.disp) == (200, {"ok": True})
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_llaves WHERE cuenta = ?", (beto.id,)).fetchone()[0] == 3
        assert c.execute("SELECT COUNT(*) FROM grupo_welcomes").fetchone()[0] == 0
    assert beto.post("olvidar", dispositivo=beto.disp)[0] == 404
    assert beto.post("llaves", dispositivo=_disp(), paquetes=[])[0] == 200   # su lugar quedó libre


def test_solo_un_admin_invita_y_quien_se_une_queda_pendiente(hub):
    ana, beto, caro, dani = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro"), hub.cuenta("Dani")
    gid = crear(ana)
    assert dani.post("invitar", grupo=gid)[0] == 404              # de fuera: ni sabe si existe
    meter(ana, gid, beto, 0)
    assert beto.post("invitar", grupo=gid)[0] == 403              # miembro, pero no admin
    pedir_entrar(ana, gid, caro)
    assert caro.post("invitar", grupo=gid)[0] == 403              # pendiente
    g = lista_de(ana, gid)
    assert [p["cuenta"] for p in g["pendientes"]] == [caro.id] and g["pendientes"][0]["con_llaves"] == 1
    assert [m["cuenta"] for m in g["miembros"]] == [ana.id, beto.id]
    assert "pendientes" not in lista_de(beto, gid)                # solo los admin ven a los pendientes
    g = lista_de(caro, gid)                                       # el pendiente no ve quién está ni cuánto se habla
    assert g["estado"] == "pendiente" and g["miembros"] == [] and g["epoca"] is None and g["ultimo_seq"] is None


def test_el_codigo_sirve_una_vez_y_vence(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    st, inv = ana.post("invitar", grupo=gid)
    assert st == 200 and len(inv["codigo"]) == 9 and inv["expira"] > time.time() + 23 * 3600
    assert beto.post("unirse", codigo=f"Únete a mi grupo: {inv['codigo']}", dispositivo=beto.disp)[0] == 200
    assert caro.post("unirse", codigo=inv["codigo"], dispositivo=caro.disp)[0] == 404   # un solo uso
    st, inv = ana.post("invitar", grupo=gid)
    with hub.base() as c:
        c.execute("UPDATE grupo_invitaciones SET expira = ?", (time.time() - 1,))
    assert caro.post("unirse", codigo=inv["codigo"], dispositivo=caro.disp)[0] == 404   # vencido
    assert caro.post("unirse", codigo="hola, ¿qué tal?", dispositivo=caro.disp)[0] == 400


# ------------------------------------------------------------------ llaves y aprobar
def test_paquetes_da_una_llave_por_dispositivo_y_la_recuerda(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid, otro = crear(ana), crear(caro)
    pedir_entrar(ana, gid, beto)                                  # ya publicó una llave de beto.disp
    ipad = _disp()
    st, r = beto.post("llaves", dispositivo=beto.disp, paquetes=[_b64(llave(b"kp-2"))])
    assert (st, r) == (200, {"guardados": 1, "total": 2})
    assert beto.post("llaves", dispositivo=ipad, paquetes=[_b64(llave(b"kp-ipad"))])[0] == 200
    assert beto.post("paquetes", grupo=gid, cuenta=beto.id)[0] == 403        # solo un admin las saca
    assert lista_de(ana, gid)["pendientes"][0]["con_llaves"] == 2
    st, r = ana.post("paquetes", grupo=gid, cuenta=beto.id)
    primeras = sorted((p["dispositivo"], base64.b64decode(p["paquete"])) for p in r["paquetes"])
    assert st == 200 and primeras == sorted([(beto.disp, llave(b"kp-" + beto.id.encode())), (ipad, llave(b"kp-ipad"))])
    for _ in range(3):                                            # otra vez: las mismas, ni una más
        st, r = ana.post("paquetes", grupo=gid, cuenta=beto.id)
        assert sorted((p["dispositivo"], base64.b64decode(p["paquete"])) for p in r["paquetes"]) == primeras
    assert lista_de(ana, gid)["pendientes"][0]["con_llaves"] == 2
    pedir_entrar(caro, otro, beto)                                # (publica otra de beto.disp)
    st, r = caro.post("paquetes", grupo=otro, cuenta=beto.id)     # otro grupo: nunca le toca una ya apartada
    assert [base64.b64decode(p["paquete"]) for p in r["paquetes"]] == [llave(b"kp-2")]
    aprobar(ana, gid, beto, 0)
    with hub.base() as c:                                         # al aprobar, las apartadas ya se usaron
        assert c.execute("SELECT COUNT(*) FROM grupo_entregas WHERE grupo = ?", (gid,)).fetchone()[0] == 0
    assert ana.post("paquetes", grupo=gid, cuenta=ana.id)[0] == 404          # no está pendiente


def test_un_admin_no_te_vacia_las_llaves(hub):
    """Caso del auditor: el admin de un grupo donde estabas pendiente pedía «paquetes» una y otra vez y se llevaba todas
    tus KeyPackages (que sirven para cualquier grupo)."""
    malo, vic = hub.cuenta("Malo"), hub.cuenta("Víctima")
    ipad = _disp()
    vic.post("llaves", dispositivo=vic.disp, paquetes=[_b64(llave(b"kp%d" % i)) for i in range(20)])
    vic.post("llaves", dispositivo=ipad, paquetes=[_b64(llave(b"kq%d" % i)) for i in range(20)])
    gm = crear(malo)
    inv = malo.post("invitar", grupo=gm)[1]
    vic.post("unirse", codigo=inv["codigo"], dispositivo=vic.disp)
    vistas = set()
    for _ in range(25):
        st, r = malo.post("paquetes", grupo=gm, cuenta=vic.id)
        if st == 200:
            vistas |= {p["paquete"] for p in r["paquetes"]}
    assert len(vistas) == 2                                       # una por dispositivo, siempre la misma
    assert vic.post("llaves", dispositivo=vic.disp, paquetes=[])[1]["total"] == 19
    assert vic.post("llaves", dispositivo=ipad, paquetes=[])[1]["total"] == 19
    assert malo.post("rechazar", grupo=gm, cuenta=vic.id)[0] == 200
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_entregas").fetchone()[0] == 0


def test_aprobar_guarda_todo_junto_y_el_welcome_sale_hasta_el_ack(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    assert ana.mandar(gid, 0, b"antes")[0] == 200
    pedir_entrar(ana, gid, beto)
    st, r = ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 0, b"add")),
                     welcome=[{"dispositivo": beto.disp, "datos": _b64(welcome(b"w-beto"))}])
    assert (st, r) == (200, {"seq": 2, "epoca": 1})
    g = lista_de(beto, gid)
    assert g["estado"] == "activo" and g["rol"] == "miembro" and g["epoca"] == 1 and g["desde"] == 2
    r = beto.bandeja()
    assert [(w["grupo"], base64.b64decode(w["datos"]), w["seq"], w["epoca"]) for w in r["welcomes"]] == [
        (gid, welcome(b"w-beto"), 2, 1)]
    assert r["mensajes"] == []                                    # ni lo de antes de entrar ni su propio Commit
    wid = r["welcomes"][0]["id"]
    assert [w["id"] for w in beto.bandeja()["welcomes"]] == [wid]   # sin ack sigue ahí (por si se perdió la respuesta)
    t0 = time.monotonic()
    assert [w["id"] for w in beto.bandeja(espera=0.3)["welcomes"]] == [wid]
    assert time.monotonic() - t0 > 0.25                           # pero ya entregado no despierta la espera
    assert beto.bandeja(ack=wid)["welcomes"] == []                # el ack lo borra
    assert ana.get("bandeja", dispositivo=ana.disp, ack=wid)[0] == 200
    for malo in ("corto", ",".join([wid] * 51), "x" * 16 + "!"):
        assert beto.get("bandeja", dispositivo=beto.disp, ack=malo)[0] == 400
    r = ana.bandeja()
    assert [(m["seq"], m["tipo"], m["epoca"], base64.b64decode(m["datos"])) for m in r["mensajes"]] == [
        (1, "app", 0, app(gid, 0, b"antes")), (2, "handshake", 0, commit(gid, 0, b"add"))]
    assert all("de" not in m for m in r["mensajes"])             # quién lo mandó no se reparte (5.98)


def test_aprobar_es_todo_o_nada(hub):
    """Si algo truena a medio aprobar (aquí, guardar los Welcome), no queda ni el Commit ni la época nueva."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    pedir_entrar(ana, gid, beto)
    with hub.base() as c:
        c.execute("CREATE TRIGGER falla BEFORE INSERT ON grupo_welcomes BEGIN SELECT RAISE(ABORT, 'disco'); END")
    st, r = ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 0)),
                     welcome=[{"dispositivo": beto.disp, "datos": _b64(welcome())}])
    assert st == 500 and r == {"error": "Error interno"}
    with hub.base() as c:
        assert c.execute("SELECT epoca, ultimo_seq FROM grupos").fetchone()[:] == (0, 0)
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 0
        assert c.execute("SELECT estado FROM grupo_miembros WHERE cuenta = ?", (beto.id,)).fetchone()[0] == "pendiente"
        c.execute("DROP TRIGGER falla")
    assert aprobar(ana, gid, beto, 0) == 1


def test_aprobar_con_un_dispositivo_ajeno_o_un_welcome_raro_no_cambia_nada(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    pedir_entrar(ana, gid, beto)
    for w in ([{"dispositivo": caro.disp, "datos": _b64(welcome())}],                  # de otra cuenta
              [{"dispositivo": beto.disp, "datos": _b64(welcome())}] * 2,             # repetido
              [{"dispositivo": beto.disp, "datos": _b64(app(gid, 0))}],               # no es un Welcome
              [{"dispositivo": beto.disp, "datos": _b64(welcome() + b"x")}],          # le sobra algo
              [{"dispositivo": beto.disp, "datos": _b64(struct.pack(">HHH", 1, 3, 2) + welcome()[6:])}]):  # otra suite
        assert ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 0)), welcome=w)[0] == 400
    assert ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(app(gid, 0)),
                    welcome=[{"dispositivo": beto.disp, "datos": _b64(welcome())}])[1]["motivo"] == "mls"
    assert beto.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 0)),
                     welcome=[{"dispositivo": beto.disp, "datos": _b64(welcome())}])[0] == 403   # nadie se aprueba solo
    with hub.base() as c:
        assert c.execute("SELECT epoca, ultimo_seq FROM grupos").fetchone()[:] == (0, 0)
        assert c.execute("SELECT COUNT(*) FROM grupo_welcomes").fetchone()[0] == 0
    assert lista_de(beto, gid)["estado"] == "pendiente"


# ------------------------------------------------------------------ lo que el hub lee de MLS
def test_un_miembro_no_puede_subir_la_epoca(hub):
    """Caso del auditor (alto): un miembro normal mandaba basura como «handshake», la época subía y el admin ya no podía
    aprobar ni quitar. Ahora el tipo y la época salen del propio mensaje y un Commit solo lo manda un admin."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    st, r = beto.post("mandar", grupo=gid, dispositivo=beto.disp, tipo="handshake", epoca=e, datos=_b64(os.urandom(50)))
    assert st == 400 and r["motivo"] == "mls"                     # basura
    assert beto.commit(gid, e)[0] == 403                          # un Commit de verdad, pero no es admin
    st, r = beto.post("mandar", grupo=gid, dispositivo=beto.disp, tipo="app", epoca=e, datos=_b64(commit(gid, e)))
    assert st == 403                                              # el «tipo» del JSON ya no cuenta
    assert beto.mandar(gid, e, b"hola") == (200, {"seq": 2, "epoca": e})
    with hub.base() as c:
        assert c.execute("SELECT epoca, ultimo_seq FROM grupos").fetchone()[:] == (e, 2)
    assert quitar(ana, gid, beto, e) == e + 1                     # el admin sigue pudiendo


def test_lo_que_el_hub_lee_de_mls(hub):
    ana = hub.cuenta("Ana")
    gid, otro = crear(ana), crear(ana)
    g = base64.urlsafe_b64decode(gid + "==")
    malos = {
        "de otro grupo": app(otro, 0),
        "versión que no es mls10": struct.pack(">H", 2) + app(gid, 0)[2:],
        "un Welcome por mandar": struct.pack(">HH", 1, 3) + app(gid, 0)[4:],
        "cortado": app(gid, 0)[:-3],
        "le sobra algo": app(gid, 0) + b"x",
        "aplicación en claro": struct.pack(">HH", 1, 1) + _vec(g) + struct.pack(">QBI", 0, 1, 0) + _vec(b"")
        + bytes([1]) + _vec(b"texto en claro"),
        "una propuesta suelta": struct.pack(">HH", 1, 2) + _vec(g) + struct.pack(">QB", 0, 2) + _vec(b"") * 3,
        "remitente externo": struct.pack(">HH", 1, 1) + _vec(g) + struct.pack(">QBI", 0, 2, 0) + _vec(b"")
        + bytes([3]) + b"commit",
        "content_type raro": struct.pack(">HH", 1, 2) + _vec(g) + struct.pack(">QB", 0, 9) + _vec(b"") * 3,
        "varint más largo de lo necesario": struct.pack(">HHH", 1, 2, 0x4000 | 16) + g + app(gid, 0)[21:],
        "varint de 8 bytes": struct.pack(">HH", 1, 2) + bytes([0xC0]) + app(gid, 0)[5:],
    }
    for que, datos in malos.items():
        st, r = ana.post("mandar", grupo=gid, dispositivo=ana.disp, datos=_b64(datos))
        assert (st, r.get("motivo")) == (400, "mls"), que
    st, r = ana.post("mandar", grupo=gid, dispositivo=ana.disp, datos=_b64(commit(gid, 0, privado=True)))
    assert (st, r) == (200, {"seq": 1, "epoca": 1})               # un Commit cifrado (PrivateMessage) también vale
    largo = secrets.token_bytes(20000)                            # vectores con varint de 2 y de 4 bytes
    assert ana.mandar(gid, 1, largo)[0] == 200
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 2


def test_tope_de_commits_por_grupo(hub, monkeypatch):
    ana = hub.cuenta("Ana")
    gid, otro = crear(ana), crear(ana)
    monkeypatch.setattr(WH, "COMMITS_MIN", 2)
    assert ana.commit(gid, 0)[0] == 200 and ana.commit(gid, 1)[0] == 200
    st, r = ana.commit(gid, 2)
    assert st == 429 and r["motivo"] == "tope_commits"
    assert ana.mandar(gid, 2)[0] == 200                           # los mensajes siguen
    assert ana.commit(otro, 0)[0] == 200                          # es por grupo


def test_epoca_que_no_es_la_actual_da_409(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    assert e == 1
    pedir_entrar(ana, gid, caro)
    st, r = ana.post("aprobar", grupo=gid, cuenta=caro.id, commit=_b64(commit(gid, 0)),
                     welcome=[{"dispositivo": caro.disp, "datos": _b64(welcome())}])
    assert st == 409 and r["motivo"] == "epoca" and r["epoca"] == 1
    assert lista_de(caro, gid)["estado"] == "pendiente"
    st, r = beto.mandar(gid, 0, b"viejo")
    assert st == 409 and r["epoca"] == 1
    assert ana.commit(gid, 1) == (200, {"seq": 2, "epoca": 2})    # un Commit sube la época
    st, r = ana.commit(gid, 1)
    assert st == 409 and r["epoca"] == 2                          # dos Commit en la misma época: solo entra uno
    st, r = ana.post("quitar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 1)))
    assert st == 409 and lista_de(beto, gid)["estado"] == "activo"
    with hub.base() as c:
        assert c.execute("SELECT epoca, ultimo_seq FROM grupos").fetchone()[:] == (2, 2)


# ------------------------------------------------------------------ mandar y la bandeja
def test_mandar_y_la_bandeja_en_orden_por_grupo(hub, monkeypatch):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    g1, g2 = crear(ana), crear(ana)
    e1, e2 = meter(ana, g1, beto, 0), meter(ana, g2, beto, 0)
    beto.bandeja()                                                # (se lleva los Welcome)
    seqs = []
    for i, (g, e) in enumerate([(g1, e1), (g2, e2), (g1, e1), (g1, e1)]):
        st, r = ana.mandar(g, e, b"m%d" % i)
        assert st == 200
        seqs.append(r["seq"])
    assert seqs == [2, 2, 3, 4]                                   # el seq crece por grupo
    r = beto.bandeja()
    por_grupo = {}
    for m in r["mensajes"]:
        assert m["tipo"] == "app" and set(m) == {"grupo", "seq", "tipo", "epoca", "datos", "t"}
        por_grupo.setdefault(m["grupo"], []).append((m["seq"], base64.b64decode(m["datos"])))
    assert por_grupo == {g1: [(2, app(g1, 1, b"m0")), (3, app(g1, 1, b"m2")), (4, app(g1, 1, b"m3"))],
                         g2: [(2, app(g2, 1, b"m1"))]} and not r["mas"]
    r = beto.bandeja(desde=f"{g1}:3,{g2}:2")
    assert [(m["grupo"], m["seq"]) for m in r["mensajes"]] == [(g1, 4)]
    r = beto.bandeja(grupo=g2)
    assert [(m["grupo"], m["seq"]) for m in r["mensajes"]] == [(g2, 2)]
    monkeypatch.setattr(WH, "BANDEJA_MAX", 2)                     # lo que no cabe sale en la siguiente
    r = beto.bandeja(grupo=g1)
    assert [m["seq"] for m in r["mensajes"]] == [2, 3] and r["mas"]
    r = beto.bandeja(grupo=g1, desde=f"{g1}:3")
    assert [m["seq"] for m in r["mensajes"]] == [4] and not r["mas"]
    for malo in ("x", f"{g1}", f"{g1}:-1", f"{g1}:²", "corto:1"):
        assert beto.get("bandeja", dispositivo=beto.disp, desde=malo)[0] == 400
    for malo in ("nan", "-1", "inf", "x"):
        assert beto.get("bandeja", dispositivo=beto.disp, espera=malo)[0] == 400
    assert beto.get("bandeja")[0] == 400                          # sin dispositivo


class _EspiaEsperas:
    """Envuelve una espera del hub (WH._esperando o WH._espera_walkie) y prende un Event cuando ya hay n adentro: así
    las pruebas no dependen de un sleep."""

    def __init__(self, monkeypatch, n=1, nombre="_esperando"):
        self.real, self.n, self.adentro = getattr(WH, nombre), n, 0
        self.listo, self.candado = threading.Event(), threading.Lock()
        monkeypatch.setattr(WH, nombre, self._espiar)

    @contextmanager
    def _espiar(self, *a):
        with self.real(*a) as algo:
            if nombre_cuenta_espera(a):
                with self.candado:
                    self.adentro += 1
                    if self.adentro >= self.n:
                        self.listo.set()
            yield algo


def nombre_cuenta_espera(a):
    """¿Esta entrada de verdad espera? (_espera_walkie recibe los segundos; _esperando siempre espera)."""
    return len(a) < 2 or a[1] > 0


def test_la_bandeja_espera_hasta_que_llega_algo(hub, monkeypatch):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    beto.bandeja()
    espia = _EspiaEsperas(monkeypatch)
    salida = {}

    def esperar():
        t0 = time.monotonic()
        salida["r"] = beto.bandeja(desde=f"{gid}:1", espera=20)
        salida["dt"] = time.monotonic() - t0
    hilo = threading.Thread(target=esperar)
    hilo.start()
    assert espia.listo.wait(10)
    assert ana.mandar(gid, e, b"ya")[0] == 200
    hilo.join(15)
    assert not hilo.is_alive()
    assert [base64.b64decode(m["datos"]) for m in salida["r"]["mensajes"]] == [app(gid, e, b"ya")]
    assert salida["dt"] < 10


def test_con_grupo_no_se_tocan_los_welcomes(hub):
    """Caso del auditor: una bandeja con grupo=G1 entregaba (y borraba) también el Welcome de G2, y la app que solo
    miraba G1 lo perdía."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    g1, g2 = crear(ana), crear(ana)
    meter(ana, g1, beto, 0)
    wid = beto.bandeja()["welcomes"][0]["id"]
    beto.bandeja(ack=wid)
    meter(ana, g2, beto, 0)
    assert beto.bandeja(grupo=g1)["welcomes"] == []
    assert beto.get("bandeja", dispositivo=beto.disp, grupo=g1, ack=wid)[0] == 400
    assert [w["grupo"] for w in beto.bandeja()["welcomes"]] == [g2]


def test_la_bandeja_sin_nada_regresa_al_vencer_la_espera(hub):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    t0 = time.monotonic()
    r = ana.bandeja(desde=f"{gid}:0", espera=0.3)
    assert r["mensajes"] == [] and r["welcomes"] == [] and 0.25 < time.monotonic() - t0 < 5


def test_una_cuenta_no_acapara_las_esperas(hub, monkeypatch):
    """Caso del auditor: una sola cuenta abría 200 esperas largas (25 s cada una) y dejaba sin hilos al hub de todos.
    Ahora hay un tope por cuenta (MAX_ESPERAS: eran 4 y no alcanzaban para la app y dos compus, 6.15) y cada
    escritura despierta solo a los de su grupo."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    beto.bandeja(ack=beto.bandeja()["welcomes"][0]["id"])
    n = WH.MAX_ESPERAS
    espia = _EspiaEsperas(monkeypatch, n)
    salidas = []
    hilos = [threading.Thread(target=lambda: salidas.append(
        beto.get("bandeja", dispositivo=beto.disp, desde=f"{gid}:1", espera=20)[0])) for _ in range(n)]
    for h in hilos:
        h.start()
    assert espia.listo.wait(10)
    st, r = beto.get("bandeja", dispositivo=beto.disp, desde=f"{gid}:1", espera=20)
    assert st == 429 and r["motivo"] == "esperas"
    assert beto.get("avisos", espera=20)[1]["motivo"] == "esperas"            # bandeja y avisos cuentan juntos
    assert beto.get("bandeja", dispositivo=beto.disp, desde=f"{gid}:1")[0] == 200   # sin espera, sí
    assert ana.get("avisos", espera=0.2)[0] == 200                # otra cuenta, sí
    assert ana.mandar(gid, e)[0] == 200                           # despierta a todas
    for h in hilos:
        h.join(10)
    assert salidas == [200] * n


def test_el_walkie_de_siempre_tambien_tiene_tope_de_esperas(hub, monkeypatch):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    n = WH.MAX_ESPERAS
    espia = _EspiaEsperas(monkeypatch, n, "_espera_walkie")
    desde = time.time()
    salidas = []
    hilos = [threading.Thread(target=lambda: salidas.append(ana.pedir("GET", f"/bandeja?desde={desde}&espera=20")[0]))
             for _ in range(n)]
    for h in hilos:
        h.start()
    assert espia.listo.wait(10)
    assert ana.pedir("GET", f"/bandeja?desde={desde}&espera=20")[0] == 429
    assert ana.pedir("GET", f"/bandeja?desde={desde}")[0] == 200
    WH.aceptar(ana.id, WH.invitar(beto.id)["codigo"])             # un amigo nuevo despierta a todas
    for h in hilos:
        h.join(10)
    assert salidas == [200] * n


def test_tope_de_gets_por_minuto(hub, monkeypatch):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    bid = ana.blob(gid, b"nota")[1]["blob"]
    monkeypatch.setattr(WH, "GETS_MIN", 3)
    assert [ana.get("lista")[0] for _ in range(3)] == [200] * 3
    st, r = ana.get("lista")
    assert st == 429 and r["motivo"] == "tope"
    assert ana.get(f"blob/{bid}")[0] == 429 and ana.get("avisos")[0] == 429
    assert ana.get("bandeja", dispositivo=ana.disp)[0] == 429
    assert hub.cuenta("Beto").get("lista")[0] == 200              # es por cuenta


def test_los_blobs_pasan_por_pedazos(hub, monkeypatch):
    """Caso del auditor: cada nota se leía y se mandaba entera (6 MB en memoria por petición). Ahora va de 64 KB en
    64 KB, de ida y de vuelta."""
    lecturas, escrituras = [], []
    setup = WH.Manejador.setup

    def espiar(self):
        setup(self)
        rf, wf = self.rfile, self.wfile

        class Lee:
            def read(self_, n=-1):
                lecturas.append(n)
                return rf.read(n)

            def __getattr__(self_, k):
                return getattr(rf, k)

        class Escribe:
            def write(self_, b):
                escrituras.append(len(b))
                return wf.write(b)

            def __getattr__(self_, k):
                return getattr(wf, k)
        self.rfile, self.wfile = Lee(), Escribe()
    monkeypatch.setattr(WH.Manejador, "setup", espiar)
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    nota = secrets.token_bytes(1024 * 1024)
    lecturas.clear()
    st, r = ana.blob(gid, nota)
    assert st == 200 and lecturas and max(lecturas) <= WH.TROZO
    escrituras.clear()
    assert ana.get(f"blob/{r['blob']}") == (200, nota)
    assert max(escrituras) <= WH.TROZO


def test_un_blob_que_llega_a_medias_no_queda(hub):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    s = socket.create_connection(("127.0.0.1", hub.puerto), timeout=20)
    s.sendall(f"POST /grupos/blob?grupo={gid} HTTP/1.1\r\nHost: x\r\nX-Walkie-Cuenta: {ana.id}\r\n"
              f"X-Walkie-Llave: {ana.llave}\r\nContent-Length: 200000\r\n\r\n".encode() + b"x" * 1000)
    s.shutdown(socket.SHUT_WR)                                    # y se corta
    respuesta = b""
    while b"\r\n\r\n" not in respuesta:
        trozo = s.recv(4096)
        if not trozo:
            break
        respuesta += trozo
    s.close()
    assert respuesta.split(b"\r\n")[0].split(b" ")[1] == b"400"
    assert list((hub.carpeta / "grupos_blobs").iterdir()) == []


# ------------------------------------------------------------------ quién ve qué
def test_solo_los_miembros_ven_mandan_y_bajan_blobs(hub):
    ana, beto, dani = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Dani")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    assert ana.mandar(gid, e, b"hola")[0] == 200
    nota = secrets.token_bytes(5000)
    st, r = ana.blob(gid, nota)
    assert st == 200 and len(r["blob"]) == 32
    bid = r["blob"]
    assert beto.get(f"blob/{bid}") == (200, nota)
    assert dani.get(f"blob/{bid}") == (404, {"error": "Ese archivo ya no está"})
    assert dani.get(f"blob/{'A' * 32}") == (404, {"error": "Ese archivo ya no está"})   # igual que uno que no existe
    assert dani.bandeja()["mensajes"] == [] and lista_de(dani, gid) is None
    assert dani.mandar(gid, e)[0] == 404
    assert dani.blob(gid, b"x")[0] == 404
    assert dani.post("ttl", grupo=gid, segundos=3600)[0] == 404
    modo = os.stat(hub.carpeta / "grupos_blobs").st_mode & 0o777
    assert modo == 0o700 and os.stat(hub.carpeta / "grupos_blobs" / bid).st_mode & 0o777 == 0o600


def test_un_pendiente_no_ve_mensajes(hub):
    ana, caro = hub.cuenta("Ana"), hub.cuenta("Caro")
    gid = crear(ana)
    ana.mandar(gid, 0, b"secreto")
    bid = ana.blob(gid, b"nota")[1]["blob"]
    pedir_entrar(ana, gid, caro)
    r = caro.bandeja()
    assert r["mensajes"] == [] and r["welcomes"] == []
    assert caro.mandar(gid, 0)[0] == 403
    assert caro.get(f"blob/{bid}")[0] == 404
    assert caro.get("avisos")[1]["grupos"] == []


def test_al_quitado_ya_no_le_llega_nada(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    e = meter(ana, gid, caro, e)                                  # el Welcome de Caro sigue sin entregar
    bid = ana.blob(gid, b"nota vieja")[1]["blob"]
    assert beto.post("quitar", grupo=gid, cuenta=caro.id, commit=_b64(commit(gid, e)))[0] == 403   # no es admin
    assert ana.post("quitar", grupo=gid, cuenta=ana.id, commit=_b64(commit(gid, e)))[0] == 400     # a sí misma no
    st, r = ana.post("quitar", grupo=gid, cuenta=caro.id, commit=_b64(commit(gid, e, b"remove")))
    assert (st, r) == (200, {"seq": 3, "epoca": 3})
    e = r["epoca"]
    assert caro.bandeja()["welcomes"] == []                       # su Welcome sin entregar se borró
    ana.mandar(gid, e, b"ya sin Caro")
    assert caro.bandeja()["mensajes"] == [] and caro.get("avisos")[1]["grupos"] == []
    assert caro.get(f"blob/{bid}")[0] == 404
    assert caro.mandar(gid, e)[0] == 404
    g = lista_de(caro, gid)
    assert g["estado"] == "salio" and g["miembros"] == []
    assert [m["seq"] for m in beto.bandeja(desde=f"{gid}:2")["mensajes"]] == [3, 4]
    assert ana.post("quitar", grupo=gid, cuenta=caro.id, commit=_b64(commit(gid, e)))[0] == 404   # ya no está


def test_salir_y_el_admin_lo_quita_del_arbol(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    assert beto.post("salir", grupo=gid) == (200, {"ok": True})
    ana.mandar(gid, e)
    assert beto.bandeja(desde=f"{gid}:1")["mensajes"] == []       # salió: ya no recibe (el seq 2 es nuevo)
    assert beto.post("salir", grupo=gid)[0] == 404
    g = lista_de(ana, gid)
    assert [p["cuenta"] for p in g["por_quitar"]] == [beto.id] and [m["cuenta"] for m in g["miembros"]] == [ana.id]
    pedir_entrar(ana, gid, beto)                                  # vuelve a pedir entrar antes de que lo quiten
    assert lista_de(ana, gid)["pendientes"][0]["por_quitar"] is True
    st, r = ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, e)),
                     welcome=[{"dispositivo": beto.disp, "datos": _b64(welcome())}])
    assert st == 409 and r["motivo"] == "por_quitar"              # su lugar viejo sigue en el árbol
    e = quitar(ana, gid, beto, e)
    g = lista_de(ana, gid)
    assert g["por_quitar"] == [] and g["pendientes"][0]["por_quitar"] is False
    assert aprobar(ana, gid, beto, e) == e + 1


def test_si_sale_el_unico_admin_queda_el_mas_antiguo(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    meter(ana, gid, caro, e)
    ana.post("salir", grupo=gid)
    assert lista_de(beto, gid)["rol"] == "admin" and lista_de(caro, gid)["rol"] == "miembro"
    assert beto.post("invitar", grupo=gid)[0] == 200


def test_los_codigos_de_un_admin_que_sale_dejan_de_servir(hub):
    """Caso del auditor: los códigos que sacó un admin seguían sirviendo después de que se salió (o lo quitaban)."""
    ana, beto, caro, dani = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro"), hub.cuenta("Dani")
    gid = crear(ana)
    meter(ana, gid, beto, 0)
    codigos = [ana.post("invitar", grupo=gid)[1]["codigo"] for _ in range(2)]
    assert ana.post("salir", grupo=gid)[0] == 200                 # era la única admin: Beto queda de admin
    assert lista_de(beto, gid)["rol"] == "admin"
    assert caro.post("unirse", codigo=codigos[0], dispositivo=caro.disp)[0] == 404
    assert ana.post("unirse", codigo=codigos[1], dispositivo=ana.disp)[0] == 404   # ni ella para volver a la fila
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_invitaciones").fetchone()[0] == 0
    nuevo = beto.post("invitar", grupo=gid)[1]["codigo"]          # el admin nuevo saca los suyos
    with hub.base() as c:                                         # y si deja de ser admin por otro lado, tampoco
        c.execute("UPDATE grupo_miembros SET rol = 'miembro' WHERE cuenta = ?", (beto.id,))
    assert caro.post("unirse", codigo=nuevo, dispositivo=caro.disp)[0] == 404
    with hub.base() as c:
        c.execute("UPDATE grupo_miembros SET rol = 'admin' WHERE cuenta = ?", (beto.id,))
    assert dani.post("unirse", codigo=nuevo, dispositivo=dani.disp)[0] == 200


def test_rechazar(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    pedir_entrar(ana, gid, beto)
    assert beto.post("rechazar", grupo=gid, cuenta=beto.id)[0] == 403
    assert ana.post("rechazar", grupo=gid, cuenta=beto.id) == (200, {"ok": True})
    assert lista_de(beto, gid) is None and lista_de(ana, gid)["pendientes"] == []
    assert ana.post("rechazar", grupo=gid, cuenta=beto.id)[0] == 404


# ------------------------------------------------------------------ ttl, limpiar y topes
def test_ttl_solo_admin_y_valores_fijos(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    meter(ana, gid, beto, 0)
    assert beto.post("ttl", grupo=gid, segundos=3600)[0] == 403
    for malo in (100, 3600.0, "3600", True):
        assert ana.post("ttl", grupo=gid, segundos=malo)[0] == 400
    assert ana.post("ttl", grupo=gid, segundos=3600) == (200, {"ttl": 3600})
    assert lista_de(beto, gid)["ttl"] == 3600


def test_limpiar_borra_lo_vencido(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    ana.post("ttl", grupo=gid, segundos=3600)
    ana.mandar(gid, e, b"viejo")
    bid = ana.blob(gid, b"nota")[1]["blob"]
    ana.post("invitar", grupo=gid)
    caro.post("llaves", dispositivo=caro.disp, paquetes=[_b64(llave())])
    solo = crear(caro)                                            # Caro sale: su grupo se queda sin nadie
    caro.post("salir", grupo=solo)
    ahora = time.time()
    WH.limpiar(ahora + 1800)                                      # media hora: todo sigue
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes WHERE grupo = ?", (gid,)).fetchone()[0] == 2
        assert c.execute("SELECT COUNT(*) FROM grupos WHERE id = ?", (solo,)).fetchone()[0] == 0
    assert (hub.carpeta / "grupos_blobs" / bid).exists()
    WH.limpiar(ahora + 3700)                                      # pasó la hora del ttl
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_blobs").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_llaves").fetchone()[0] == 2   # las de Beto y Caro siguen
    assert not (hub.carpeta / "grupos_blobs" / bid).exists()
    assert beto.bandeja()["mensajes"] == []
    suelto = hub.carpeta / "grupos_blobs" / ("B" * 32)            # un archivo sin su fila (apagón a medias)
    suelto.write_bytes(b"x")
    WH.limpiar(ahora + 86400 * 2)                                 # el código venció
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_invitaciones").fetchone()[0] == 0
    assert not suelto.exists()
    WH.limpiar(ahora + 86400 * 31)                                # llaves y dispositivos sin asomarse en 30 días
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_llaves").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_dispositivos").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_miembros WHERE estado = 'salio'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupos").fetchone()[0] == 1


def test_lo_borrado_no_queda_en_la_base(hub, monkeypatch):
    """Caso del auditor: lo que la limpieza borraba podía seguir en walkie.db (páginas libres de SQLite). El SQLite de
    Ubuntu trae secure_delete prendido de fábrica, pero no todos (macOS, otras compilaciones): aquí se simula uno que
    lo trae apagado y el hub lo tiene que prender en cada conexión."""
    conectar = sqlite3.connect

    def apagado(*a, **k):
        c = conectar(*a, **k)
        c.execute("PRAGMA secure_delete = OFF")
        return c
    monkeypatch.setattr(sqlite3, "connect", apagado)
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    marca = b"MARCA-" + secrets.token_hex(8).encode()
    assert ana.mandar(gid, 0, marca * 1500)[0] == 200            # unos 33 KB: varias páginas de la base
    assert marca in (hub.carpeta / "walkie.db").read_bytes()
    WH.limpiar(time.time() + 604800 + 60)
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 0
    assert marca not in (hub.carpeta / "walkie.db").read_bytes()
    with WH.con() as c:
        assert c.execute("PRAGMA secure_delete").fetchone()[0] == 1


def test_la_base_queda_solo_para_el_dueno(tmp_path, monkeypatch):
    """Caso del auditor: con umask 022 walkie.db quedaba 0644 (la carpeta era 0700, el archivo no). Ahora 0600 al
    crearla, y se cierra al arrancar si ya existía abierta, igual que sus -journal, -wal y -shm."""
    anterior = os.umask(0o022)
    try:
        for nombre in ("nueva", "vieja"):
            carpeta = tmp_path / nombre
            for k, v in (("CARPETA", carpeta), ("DB", carpeta / "walkie.db"), ("AUDIOS", carpeta / "audios"),
                         ("BLOBS", carpeta / "grupos_blobs")):
                monkeypatch.setattr(WH, k, v)
            if nombre == "vieja":
                carpeta.mkdir()
                sqlite3.connect(carpeta / "walkie.db").close()
                for lado in ("-journal", "-wal", "-shm"):
                    (carpeta / ("walkie.db" + lado)).write_bytes(b"")
                assert os.stat(carpeta / "walkie.db").st_mode & 0o777 == 0o644
            WH.preparar()
            archivos = sorted(carpeta.glob("walkie.db*"))
            assert archivos and (carpeta / "walkie.db") in archivos
            for ruta in archivos:
                assert os.stat(ruta).st_mode & 0o777 == 0o600, ruta.name
    finally:
        os.umask(anterior)


def test_un_welcome_sin_ack_se_va_a_los_7_dias(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    ana.post("ttl", grupo=gid, segundos=3600)
    meter(ana, gid, beto, 0)
    ahora = time.time()
    WH.limpiar(ahora + 7200)                                      # el ttl del grupo no cuenta para los Welcome
    assert len(beto.bandeja()["welcomes"]) == 1
    WH.limpiar(ahora + 7 * 86400 + 60)
    beto.post("llaves", dispositivo=beto.disp, paquetes=[])       # (la limpieza también olvidó su cel)
    assert beto.bandeja()["welcomes"] == []


def test_topes_de_tamano(hub):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    assert ana.solo_cabeceras(f"/grupos/blob?grupo={gid}", 6 * 1024 * 1024 + 1)[0] == 413
    assert ana.blob(gid, b"x" * (6 * 1024 * 1024))[0] == 200
    assert ana.blob(gid, b"")[0] == 400
    assert ana.mandar(gid, 0, b"x" * (64 * 1024))[0] == 413       # con sus encabezados pasa de 64 KB
    assert ana.mandar(gid, 0, b"x" * (64 * 1024 - 100))[0] == 200
    assert ana.solo_cabeceras("/grupos/crear", 2 * 1024 * 1024 + 1)[0] == 413
    assert ana.solo_cabeceras("/grupos/nada", 10)[0] == 404


def test_topes_de_cuantos(hub, monkeypatch):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    paquetes = [_b64(llave(b"kp%d" % i)) for i in range(21)]
    assert ana.post("llaves", dispositivo=ana.disp, paquetes=paquetes)[0] == 413
    assert ana.post("llaves", dispositivo=ana.disp, paquetes=paquetes[:20])[0] == 200
    st, r = ana.post("llaves", dispositivo=ana.disp, paquetes=paquetes[:1])
    assert st == 409 and r["total"] == 20
    for _ in range(4):
        assert ana.post("llaves", dispositivo=_disp(), paquetes=[])[0] == 200
    st, r = ana.post("llaves", dispositivo=_disp(), paquetes=[])
    assert st == 409 and r["motivo"] == "dispositivos"            # el sexto dispositivo de la cuenta
    monkeypatch.setattr(WH, "MAX_MIEMBROS", 2)
    pedir_entrar(ana, gid, beto)
    st, inv = ana.post("invitar", grupo=gid)
    caro = hub.cuenta("Caro")
    st, r = caro.post("unirse", codigo=inv["codigo"], dispositivo=caro.disp)
    assert st == 409 and r["motivo"] == "lleno"
    monkeypatch.setattr(WH, "MAX_INVITACIONES", 2)
    assert ana.post("invitar", grupo=gid)[0] == 200
    assert ana.post("invitar", grupo=gid)[0] == 429
    monkeypatch.setattr(WH, "MAX_GRUPOS", 1)
    assert beto.post("crear", dispositivo=beto.disp)[1]["motivo"] == "grupos"   # ya es pendiente en uno


def test_tope_de_mensajes_por_minuto(hub, monkeypatch):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    monkeypatch.setattr(WH, "MENSAJES_MIN", 3)
    for i in range(3):
        assert ana.mandar(gid, 0, b"hola %d" % i)[0] == 200       # distintos: el mismo paquete dos veces da 409 (B10)
    st, r = ana.mandar(gid, 0, b"el cuarto")
    assert st == 429 and r["motivo"] == "tope"
    assert ana.blob(gid, b"nota")[0] == 429                      # los blobs cuentan igual
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 3
    beto = hub.cuenta("Beto")
    assert beto.post("crear", dispositivo=beto.disp)[0] == 200    # es por cuenta


def test_el_mismo_paquete_no_se_guarda_dos_veces(hub):
    """Caso real (auditoría del cifrado, 1 dic 2026, B10): reenviar un «datos» idéntico se guardaba con otro seq y a los
    demás les salía «Un mensaje no se pudo abrir» (MLS ya había gastado esa llave). El hub no abre nada: lo reconoce
    por su sha256, por grupo."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    meter(ana, gid, beto, 0)
    st, r = beto.mandar(gid, 1, b"uno")
    assert st == 200
    st2, r2 = beto.mandar(gid, 1, b"uno")                        # el mismo paquete, byte por byte
    assert st2 == 409 and r2["motivo"] == "repetido", r2
    assert ana.mandar(gid, 1, b"uno")[0] == 409                  # tampoco si lo reenvía otra cuenta del grupo
    assert beto.mandar(gid, 1, b"dos")[0] == 200                 # uno distinto sí entra
    with hub.base() as c:
        filas = c.execute("SELECT seq, huella FROM grupo_mensajes WHERE grupo = ? AND tipo = 'app'", (gid,)).fetchall()
    assert len(filas) == 2 and all(len(f["huella"]) == 32 for f in filas)
    assert [m["seq"] for m in ana.bandeja(desde=f"{gid}:0")["mensajes"] if m["tipo"] == "app"] == [r["seq"], r["seq"] + 1]
    # es por grupo: el mismo paquete (bytes distintos, porque lleva el id del grupo) entra en otro grupo
    otro = crear(ana)
    assert ana.mandar(otro, 0, b"uno")[0] == 200
    # un Commit repetido tampoco: ya subió la época, así que sale 409 por época antes que por repetido
    assert ana.commit(gid, 1, b"renovar")[0] == 200
    st, r = ana.commit(gid, 1, b"renovar")
    assert st == 409 and r["motivo"] == "epoca"


def test_una_base_de_antes_gana_la_columna_de_la_huella(hub):
    """walkie.db ya existe en los hubs prendidos: la columna nueva se agrega sola y los paquetes viejos (sin huella) no
    estorban."""
    if sqlite3.sqlite_version_info < (3, 35):
        pytest.skip("este SQLite no sabe quitar una columna (hace falta para armar la base de antes)")
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    assert ana.mandar(gid, 0, b"viejo")[0] == 200
    with hub.base() as c:
        c.execute("DROP INDEX grupo_mensajes_huella")
        c.execute("ALTER TABLE grupo_mensajes DROP COLUMN huella")
        c.commit()
    WH.preparar()                                                 # lo que corre el hub al arrancar
    assert ana.mandar(gid, 0, b"nuevo")[0] == 200
    assert ana.mandar(gid, 0, b"nuevo")[0] == 409
    assert ana.mandar(gid, 0, b"viejo")[0] == 200                # el de antes no tenía huella: no se reconoce (pasa una vez)
    assert ana.mandar(gid, 0, b"viejo")[0] == 409


def test_tope_de_bytes_por_dia(hub, monkeypatch):
    """Con 30 por minuto de 64 KB una cuenta podía llenar el disco del hub: hay un tope de bytes al día."""
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    monkeypatch.setattr(WH, "MAX_BYTES_DIA", len(app(gid, 0, b"x" * 90)) + 10)
    assert ana.mandar(gid, 0, b"x" * 90)[0] == 200
    st, r = ana.mandar(gid, 0, b"x" * 11)
    assert st == 429 and r["motivo"] == "tope_dia"
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 1


def test_tope_de_espacio_en_blobs(hub, monkeypatch):
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    monkeypatch.setattr(WH, "MAX_BLOBS_CUENTA", 10)
    assert ana.blob(gid, b"x" * 8)[0] == 200
    st, r = ana.blob(gid, b"x" * 3)
    assert st == 413 and r["motivo"] == "espacio"
    assert len(list((hub.carpeta / "grupos_blobs").iterdir())) == 1


def test_los_blobs_se_guardan_sin_dueno(hub, monkeypatch):
    """«Qué ve tu nube» (5.98): la foto o la nota de voz se guarda sin quién la subió; la cuota de cada cuenta se suma
    aparte, por el día en que vence (sin la hora exacta, que la volvería a ligar con su blob)."""
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    monkeypatch.setattr(WH, "MAX_BLOBS_CUENTA", 10)
    assert ana.blob(gid, b"x" * 8)[0] == 200
    with hub.base() as c:
        assert [tuple(r) for r in c.execute("SELECT cuenta, tamano FROM grupo_blobs")] == [(None, 8)]
        assert [tuple(r) for r in c.execute("SELECT cuenta, tamano FROM grupo_cuota")] == [(ana.id, 8)]
        assert c.execute("SELECT name FROM sqlite_master WHERE name = 'grupo_blobs_cuenta'").fetchone() is None
    assert ana.blob(gid, b"x" * 3)[1]["motivo"] == "espacio"      # la cuota sigue contando
    WH.limpiar(time.time() + WH.TTL_FABRICA + 2 * 86400)          # el blob venció y su día también
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_cuota").fetchone()[0] == 0
    assert ana.blob(gid, b"x" * 8)[0] == 200


def test_los_blobs_de_antes_pierden_su_dueno(hub, monkeypatch):
    """Al actualizar, los blobs que ya tenían dueño pasan a la cuota y se quedan sin él."""
    ana = hub.cuenta("Ana")
    gid = crear(ana)
    with hub.base() as c:
        c.execute("INSERT INTO grupo_blobs (id, grupo, cuenta, tamano, t) VALUES ('viejo', ?, ?, 9, ?)",
                  (gid, ana.id, time.time()))
        c.commit()
    WH.preparar()
    with hub.base() as c:
        assert c.execute("SELECT cuenta FROM grupo_blobs WHERE id = 'viejo'").fetchone()[0] is None
        assert [tuple(r) for r in c.execute("SELECT cuenta, tamano FROM grupo_cuota")] == [(ana.id, 9)]
    monkeypatch.setattr(WH, "MAX_BLOBS_CUENTA", 10)
    assert ana.blob(gid, b"xx")[1]["motivo"] == "espacio"


def test_el_hub_olvida_quien_mando_cada_mensaje(hub):
    """«Qué ve tu nube» (5.98): quién mandó cada paquete solo se guarda unos minutos, para no avisarle a nadie de lo
    suyo; luego el barrido lo borra. Nadie más lo necesita: los cels lo saben por la firma MLS."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    ana.mandar(gid, e, b"hola")
    assert [g["nuevos"] for g in beto.get("avisos")[1]["grupos"]] == [1]
    assert ana.get("avisos")[1]["grupos"] == []                   # lo suyo no le suena
    antes = beto.bandeja()["mensajes"]
    ahora = time.time()
    WH.limpiar(ahora + 60)                                        # al minuto todavía lo sabe
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes WHERE de IS NOT NULL").fetchone()[0] == 2
    WH.limpiar(ahora + WH.RECUERDA_REMITENTE + 1)
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes WHERE de IS NOT NULL").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes").fetchone()[0] == 2   # los paquetes siguen
    assert beto.bandeja()["mensajes"] == antes                    # y se entregan igual


def test_lo_que_dice_la_app_cuadra_con_lo_que_olvida_el_hub():
    """La app promete «menos de 15 minutos»: el recuerdo más un barrido completo no pueden pasarse de eso."""
    assert WH.RECUERDA_REMITENTE + WH.BARRIDO_S <= 15 * 60
    texto = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "mensajes" / "logica.js").read_text(
        encoding="utf-8")
    assert "menos de 15 minutos" in texto


# ------------------------------------------------------------------ avisos (la compu y el Pin, sin llaves)
def test_los_avisos_cuentan_sin_contenido_ni_lo_propio(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    pedir_entrar(ana, gid, caro)
    for texto in (b"uno", b"dos"):
        beto.mandar(gid, e, texto)
    ana.commit(gid, e)
    st, r = ana.get("avisos")
    assert st == 200 and set(r) == {"ahora", "grupos"} and [g["grupo"] for g in r["grupos"]] == [gid]
    g = r["grupos"][0]
    assert set(g) == {"grupo", "nuevos", "ultimo_t"} and g["nuevos"] == 2
    assert beto.get("avisos")[1]["grupos"] == []                  # ni lo suyo ni el Commit de Ana
    assert caro.get("avisos")[1]["grupos"] == []                  # pendiente
    assert ana.get("avisos", desde=r["ahora"])[1]["grupos"] == []
    assert ana.get("avisos", desde="mañana")[0] == 400


def test_un_visto_o_un_borrado_no_avisa(hub):
    """Los vistos y los «borrar para todos» van con aviso: false: no suenan como mensaje nuevo (2 dic 2026)."""
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    desde = ana.get("avisos")[1]["ahora"]
    st, r = beto.post("mandar", grupo=gid, dispositivo=beto.disp, datos=_b64(app(gid, e, b"visto")), aviso=False)
    assert st == 200, r
    assert ana.get("avisos", desde=desde)[1]["grupos"] == []                 # no avisa
    assert len(ana.bandeja()["mensajes"]) >= 1                               # pero sí llega
    beto.mandar(gid, e, b"hola")
    assert ana.get("avisos", desde=desde)[1]["grupos"][0]["nuevos"] == 1     # lo normal, sí
    assert beto.post("mandar", grupo=gid, dispositivo=beto.disp, datos=_b64(app(gid, e, b"x")), aviso="no")[0] == 400


def test_los_avisos_esperan(hub, monkeypatch):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = crear(ana)
    e = meter(ana, gid, beto, 0)
    desde = ana.get("avisos")[1]["ahora"]
    espia = _EspiaEsperas(monkeypatch)
    salida = {}
    hilo = threading.Thread(target=lambda: salida.update(r=ana.get("avisos", desde=desde, espera=20)[1]))
    hilo.start()
    assert espia.listo.wait(10)
    beto.mandar(gid, e, b"hola")
    hilo.join(15)
    assert not hilo.is_alive() and salida["r"]["grupos"][0]["nuevos"] == 1


# ------------------------------------------------------------------ el log
def test_el_log_no_lleva_el_contenido_ni_quien(hub, caplog):
    caplog.set_level(logging.INFO, logger="onix-walkie")
    marca = b"CONTENIDO-SECRETO-" + secrets.token_hex(8).encode()
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    caplog.clear()                                                # («Cuenta nueva» es del walkie de siempre, al registrar)
    gid = crear(ana)
    paquetes = {
        "kp": llave(marca + b"-kp"), "commit": commit(gid, 0, marca + b"-commit"), "welcome": welcome(marca + b"-w"),
        "texto": app(gid, 1, marca + b"-texto"), "update": commit(gid, 1, marca + b"-update"),
        "viejo": app(gid, 0, marca + b"-409"), "remove": commit(gid, 2, marca + b"-remove"), "voz": marca + b"-voz"}
    beto.post("llaves", dispositivo=beto.disp, paquetes=[_b64(paquetes["kp"])])
    inv = ana.post("invitar", grupo=gid)[1]
    beto.post("unirse", codigo=inv["codigo"], dispositivo=beto.disp)
    ana.post("paquetes", grupo=gid, cuenta=beto.id)
    st, r = ana.post("aprobar", grupo=gid, cuenta=beto.id, commit=_b64(paquetes["commit"]),
                     welcome=[{"dispositivo": beto.disp, "datos": _b64(paquetes["welcome"])}])
    assert st == 200
    beto.bandeja()
    for k in ("texto", "update", "viejo"):
        ana.post("mandar", grupo=gid, dispositivo=ana.disp, datos=_b64(paquetes[k]))
    bid = ana.blob(gid, paquetes["voz"])[1]["blob"]
    beto.get(f"blob/{bid}")
    beto.bandeja()
    assert ana.post("quitar", grupo=gid, cuenta=beto.id, commit=_b64(paquetes["remove"]))[0] == 200
    texto = caplog.text
    assert "Grupos:" in texto and "bytes" in texto                # sí quedan conteos y tamaños
    assert marca.decode() not in texto
    for quien in (ana.id, beto.id, gid, bid, beto.disp):          # ni quién aprobó o quitó a quién, ni ids
        assert quien not in texto, quien
    for k, v in paquetes.items():
        assert _b64(v) not in texto and _b64(v)[8:40] not in texto, k


# ------------------------------------------------------------------ el directo: el chat cifrado de dos (docs/MENSAJES.md)
def amigos(a, b):
    r, codigo = WH.aceptar(b.id, WH.invitar(a.id)["codigo"])
    assert codigo == 200, r


def directo(quien, amigo):
    return quien.post("directo", dispositivo=quien.disp, amigo=amigo.id)


def abrir_directo(ana, beto):
    """Ana abre el directo con Beto y lo mete con su Commit y su Welcome (lo que hace la app)."""
    amigos(ana, beto)
    assert beto.post("llaves", dispositivo=beto.disp, paquetes=[_b64(llave(b"kp-beto"))])[0] == 200
    st, r = directo(ana, beto)
    assert st == 200, r
    st, p = ana.post("paquetes", grupo=r["grupo"], cuenta=beto.id)
    assert st == 200 and [x["dispositivo"] for x in p["paquetes"]] == [beto.disp]
    aprobar(ana, r["grupo"], beto, 0)
    return r["grupo"]


def test_el_directo_solo_entre_amigos(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    st, r = directo(ana, beto)
    assert st == 403 and r["motivo"] == "amigos"                      # no son amigos: no dispara
    assert directo(ana, ana)[0] == 400 and ana.post("directo", dispositivo=ana.disp, amigo="x y")[0] == 400
    assert ana.post("directo", dispositivo=_disp(), amigo=beto.id)[0] == 404     # un cel sin dar de alta
    amigos(ana, beto)
    st, r = directo(ana, beto)                                        # ya son amigos: sí
    assert st == 200 and r["tipo"] == "directo" and r["amigo"] == beto.id and r["nuevo"] is True
    assert r["estado"] == "activo" and r["rol"] == "admin" and r["epoca"] == 0
    assert directo(ana, caro)[0] == 403 and directo(caro, ana)[0] == 403
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupos").fetchone()[0] == 1


def test_el_directo_es_unico_por_pareja(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    amigos(ana, beto)
    amigos(ana, caro)
    gid = directo(ana, beto)[1]["grupo"]
    st, r = directo(ana, beto)                                        # pedirlo otra vez: el mismo
    assert st == 200 and r["grupo"] == gid and r["nuevo"] is False and r["estado"] == "activo"
    st, r = directo(beto, ana)                                        # y desde el otro lado, también
    assert st == 200 and r["grupo"] == gid and r["nuevo"] is False and r["estado"] == "pendiente"
    assert r["amigo"] == ana.id and r["epoca"] is None
    otro = directo(ana, caro)[1]                                      # con otra persona sí es otro
    assert otro["grupo"] != gid and otro["nuevo"] is True


def test_el_directo_en_la_lista_y_los_dos_son_admin(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    amigos(ana, beto)
    assert beto.post("llaves", dispositivo=beto.disp, paquetes=[_b64(llave())])[0] == 200
    gid = directo(ana, beto)[1]["grupo"]
    g = lista_de(ana, gid)
    assert g["tipo"] == "directo" and g["amigo"] == beto.id and g["rol"] == "admin"
    assert [(p["cuenta"], p["con_llaves"]) for p in g["pendientes"]] == [(beto.id, 1)]
    b = lista_de(beto, gid)                                           # el amigo, pendiente sin código: sabe con quién
    assert b["estado"] == "pendiente" and b["tipo"] == "directo" and b["amigo"] == ana.id and b["miembros"] == []
    assert beto.commit(gid, 0)[0] == 403                              # todavía no entra: no manda nada
    assert ana.post("paquetes", grupo=gid, cuenta=beto.id)[0] == 200
    aprobar(ana, gid, beto, 0)
    assert [w["grupo"] for w in beto.bandeja()["welcomes"]] == [gid]
    for quien, otro in ((ana, beto), (beto, ana)):
        g = lista_de(quien, gid)
        assert g["tipo"] == "directo" and g["amigo"] == otro.id and g["rol"] == "admin"
        assert sorted((m["cuenta"], m["rol"]) for m in g["miembros"]) == sorted([(ana.id, "admin"), (beto.id, "admin")])
    assert beto.commit(gid, 1)[0] == 200                              # los dos pueden mandar Commits
    assert ana.commit(gid, 2)[0] == 200
    assert ana.mandar(gid, 3)[0] == 200 and beto.mandar(gid, 3, b"de beto")[0] == 200
    # un grupo normal no cambia: quien entra es miembro y no manda Commits
    caro = hub.cuenta("Caro")
    normal = crear(ana)
    meter(ana, normal, caro, 0)
    assert lista_de(caro, normal)["tipo"] == "grupo" and "amigo" not in lista_de(caro, normal)
    assert lista_de(caro, normal)["rol"] == "miembro" and caro.commit(normal, 1)[0] == 403


def test_el_directo_nunca_pasa_de_dos(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = abrir_directo(ana, beto)
    amigos(ana, caro)
    assert caro.post("llaves", dispositivo=caro.disp, paquetes=[_b64(llave())])[0] == 200
    for quien in (ana, beto):
        st, r = quien.post("invitar", grupo=gid)                      # sin códigos
        assert st == 400 and r["motivo"] == "directo"
        st, r = quien.post("paquetes", grupo=gid, cuenta=caro.id)     # una tercera cuenta: 400
        assert st == 400 and r["motivo"] == "directo"
        st, r = quien.post("aprobar", grupo=gid, cuenta=caro.id, commit=_b64(commit(gid, 1)),
                           welcome=[{"dispositivo": caro.disp, "datos": _b64(welcome())}])
        assert st == 400 and r["motivo"] == "directo"
        assert quien.post("rechazar", grupo=gid, cuenta=caro.id)[0] == 400
    st, r = ana.post("quitar", grupo=gid, cuenta=beto.id, commit=_b64(commit(gid, 1)))
    assert st == 400 and r["motivo"] == "directo"                     # para cerrarlo se sale
    # un código de un grupo que se volvió directo en la base (defensa): tampoco deja entrar
    with hub.base() as c:
        c.execute("INSERT INTO grupo_invitaciones VALUES ('ABCDEFGH', ?, ?, ?)", (gid, ana.id, time.time() + 600))
    st, r = caro.post("unirse", codigo="ABCD-EFGH", dispositivo=caro.disp)
    assert st == 400 and r["motivo"] == "directo"
    with hub.base() as c:
        assert c.execute("SELECT COUNT(*) FROM grupo_miembros WHERE grupo = ?", (gid,)).fetchone()[0] == 2
        assert c.execute("SELECT epoca FROM grupos WHERE id = ?", (gid,)).fetchone()[0] == 1
    # en un grupo normal todo eso sí se puede
    normal = crear(ana)
    assert ana.post("invitar", grupo=normal)[0] == 200
    meter(ana, normal, caro, 0)
    quitar(ana, normal, caro, 1)


def test_si_sale_uno_el_directo_se_cierra(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    gid = abrir_directo(ana, beto)
    assert ana.mandar(gid, 1)[0] == 200
    assert beto.post("salir", grupo=gid) == (200, {"ok": True})
    for quien in (ana, beto):                                         # cerrado para los dos
        g = lista_de(quien, gid)
        assert g["estado"] == "salio" and g["tipo"] == "directo" and g["miembros"] == []
        assert quien.mandar(gid, 1)[0] == 404
        assert quien.bandeja(desde=f"{gid}:0")["mensajes"] == []        # ni lo que ya se había mandado
    assert ana.post("salir", grupo=gid)[0] == 404
    st, r = directo(ana, beto)                                        # el par puede abrir otro, que ya es otro grupo
    assert st == 200 and r["nuevo"] is True and r["grupo"] != gid
    WH.limpiar(time.time())
    with hub.base() as c:                                             # del cerrado no queda nada
        assert c.execute("SELECT COUNT(*) FROM grupos WHERE id = ?", (gid,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupo_mensajes WHERE grupo = ?", (gid,)).fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM grupos WHERE id = ?", (r["grupo"],)).fetchone()[0] == 1
    # en un grupo normal, salir uno no lo cierra
    caro = hub.cuenta("Caro")
    normal = crear(ana)
    meter(ana, normal, caro, 0)
    assert caro.post("salir", grupo=normal)[0] == 200
    assert lista_de(ana, normal)["estado"] == "activo" and ana.mandar(normal, 1)[0] == 200


def test_el_pendiente_de_un_directo_tambien_lo_cierra(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    amigos(ana, beto)
    gid = directo(ana, beto)[1]["grupo"]
    assert beto.post("salir", grupo=gid)[0] == 200                    # Beto no quiso: se cierra también para Ana
    assert lista_de(beto, gid) is None and lista_de(ana, gid)["estado"] == "salio"
    assert directo(beto, ana)[1]["nuevo"] is True


def test_dejar_de_ser_amigos_cierra_el_directo(hub):
    ana, beto, caro = hub.cuenta("Ana"), hub.cuenta("Beto"), hub.cuenta("Caro")
    gid = abrir_directo(ana, beto)
    amigos(ana, caro)
    otro = directo(ana, caro)[1]["grupo"]
    assert ana.pedir("POST", "/quitar", {"id": beto.id})[0] == 200
    assert lista_de(ana, gid)["estado"] == "salio" and lista_de(beto, gid)["estado"] == "salio"
    assert directo(ana, beto)[0] == 403 and directo(beto, ana)[0] == 403
    assert lista_de(ana, otro)["estado"] == "activo"                  # el de Caro no se toca


def test_amigos_dice_quien_tiene_cifrado(hub):
    ana, beto = hub.cuenta("Ana"), hub.cuenta("Beto")
    solo_pin = WH.registrar("Pin de Luis")                            # una cuenta que nunca abrió la app nueva
    amigos(ana, beto)
    assert WH.aceptar(solo_pin["id"], WH.invitar(ana.id)["codigo"])[1] == 200
    quien = {a["id"]: a["cifrado"] for a in WH.amigos(ana.id)["amigos"]}
    assert quien == {beto.id: True, solo_pin["id"]: False}


# ------------------------------------------------------------------ el reenvío de la nube (nube/servidor.py)
@pytest.fixture
def nube(monkeypatch):
    import servidor as S
    monkeypatch.setattr(S, "cuenta_walkie", lambda: {"id": "w0123456789ab", "llave": "llave-de-la-nube"})
    monkeypatch.setattr(S, "_nombre_en_walkie", lambda w: None)
    return S


def _por_la_nube(S, metodo, ruta, cuerpo=b"", reenviar=None, cabeceras=None):
    h = S.Manejador.__new__(S.Manejador)
    h.path, h.rfile, h.wfile = ruta, io.BytesIO(cuerpo), io.BytesIO()
    h.headers = {"Content-Length": str(len(cuerpo)), "Host": "ana.onixpin.com", "X-Onix": "1",
                 "Content-Type": "application/json", **(cabeceras or {})}
    h.request_version, h.requestline, h.command = "HTTP/1.1", f"{metodo} {ruta}", metodo
    h.client_address = ("127.0.0.1", 1)
    salida = {"codigo": None, "cabeceras": {}}
    h.send_response = lambda c, *a: salida.__setitem__("codigo", c)
    h.send_header = lambda k, v: salida["cabeceras"].__setitem__(k, v)
    h.end_headers = lambda: None
    h._panel_ok = h._token_ok = lambda: True
    if reenviar is not None:
        h._reenviar = lambda url, cuerpo=None, extra=None, espera=120: reenviar.append((url, cuerpo, extra, espera))
        h._reenviar_por_pedazos = lambda url, cab, largo=None: reenviar.append((url, largo, cab, "pedazos"))
    (h.do_POST if metodo == "POST" else h.do_GET)()
    return salida["codigo"], h.wfile.getvalue()


def test_la_nube_reenvia_solo_la_lista_cerrada(nube):
    S = nube
    bid = "a" * 32
    todas = [("GET", "lista"), ("GET", "bandeja"), ("GET", "avisos"), ("GET", f"blob/{bid}")] + [
        ("POST", a) for a in ("llaves", "crear", "invitar", "unirse", "paquetes", "aprobar", "rechazar", "quitar",
                              "salir", "mandar", "blob", "ttl", "olvidar", "directo")]
    for metodo, accion in todas:
        for raiz in ("app", "api") if accion in ("lista", "avisos") else ("app",):
            pasados = []
            _por_la_nube(S, metodo, f"/{raiz}/walkie/grupos/{accion}?dispositivo=x", b"{}" if metodo == "POST" else b"",
                         pasados)
            assert len(pasados) == 1, (metodo, raiz, accion)
            url, cuerpo, extra, espera = pasados[0]
            assert url == f"{S.WALKIE}/grupos/{accion}?dispositivo=x"
            assert extra == {"X-Walkie-Cuenta": "w0123456789ab", "X-Walkie-Llave": "llave-de-la-nube"}
            assert (cuerpo is None) == (metodo == "GET")
            assert espera == ("pedazos" if accion.startswith("blob") else 40 if accion in ("bandeja", "avisos") else 60)
    for metodo, ruta in [("POST", "/app/walkie/grupos/registrar"), ("POST", "/app/walkie/grupos/lista"),
                         ("GET", "/app/walkie/grupos/mandar"), ("GET", "/app/walkie/grupos/blob/corto"),
                         ("GET", "/app/walkie/grupos/blob/../../registrar"), ("POST", "/api/walkie/grupos/perfil"),
                         ("GET", f"/api/walkie/grupos/blob/{bid}/x"), ("POST", "/app/walkie/grupos/mandar/x"),
                         ("GET", "/app/walkie/grupos/%2e%2e/amigos"), ("POST", "/app/walkie/grupos")] + [
            (m, f"/api/walkie/grupos/{a}") for m, a in todas if a not in ("lista", "avisos")]:
        pasados = []
        _por_la_nube(S, metodo, ruta, b"{}" if metodo == "POST" else b"", pasados)
        assert not any("/grupos" in p[0] or "registrar" in p[0] for p in pasados), ruta


def test_los_get_de_la_app_piden_la_cabecera_y_la_misma_pagina(nube):
    """Caso del auditor: la galleta Lax viaja si otra página te manda a /app/walkie/grupos/bandeja?dispositivo=...
    y la nube lo reenviaba. Ahora los GET piden X-Onix y que vengan de esta misma página, como los POST."""
    S = nube
    for cab in ({"X-Onix": ""}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "https://malo.example"},
                {"X-Onix": "", "Sec-Fetch-Site": "same-origin"}):
        pasados = []
        codigo, _ = _por_la_nube(S, "GET", "/app/walkie/grupos/bandeja?dispositivo=x", b"", pasados, cabeceras=cab)
        assert codigo == 403 and pasados == [], cab
    for cab in ({"Sec-Fetch-Site": "same-origin"}, {"Origin": "https://ana.onixpin.com"}, {}):
        pasados = []
        _por_la_nube(S, "GET", "/app/walkie/grupos/lista", b"", pasados, cabeceras=cab)
        assert len(pasados) == 1, cab


def test_por_la_compu_solo_avisos_y_lista(nube):
    """Del auditor: con el token de la compu se podía hacer todo en los grupos (mandar, aprobar, quitar...). La compu y
    el Pin no tienen llaves: solo necesitan saber si hay algo nuevo."""
    S = nube
    for metodo, accion in [("POST", "mandar"), ("POST", "aprobar"), ("POST", "blob"), ("GET", "bandeja"),
                           ("GET", "blob/" + "a" * 32), ("POST", "olvidar")]:
        pasados = []
        _por_la_nube(S, metodo, f"/api/walkie/grupos/{accion}", b"{}" if metodo == "POST" else b"", pasados)
        assert pasados == [], accion
    for accion in ("avisos", "lista"):
        pasados = []
        _por_la_nube(S, "GET", f"/api/walkie/grupos/{accion}", b"", pasados)
        assert len(pasados) == 1


def test_la_nube_frena_cuerpos_grandes_sin_reenviar(nube):
    S = nube
    for raiz in ("app",):
        pasados = []
        codigo, _ = _por_la_nube(S, "POST", f"/{raiz}/walkie/grupos/mandar", b"x" * (2 * 1048576 + 1), pasados)
        assert codigo == 413 and pasados == []
        codigo, _ = _por_la_nube(S, "POST", f"/{raiz}/walkie/grupos/blob?grupo=x", b"x" * (6 * 1048576 + 1), pasados)
        assert codigo == 413 and pasados == []
        _por_la_nube(S, "POST", f"/{raiz}/walkie/grupos/blob?grupo=x", b"x" * (3 * 1048576), pasados)
        assert len(pasados) == 1 and pasados[0][1] == 3 * 1048576 and pasados[0][3] == "pedazos"


def test_de_punta_a_punta_por_la_nube(hub, nube, monkeypatch):
    """La app habla con su nube y su nube con el hub (de verdad), con la cuenta de esa Ónix."""
    S = nube
    ana = hub.cuenta("Ana")
    monkeypatch.setattr(S, "WALKIE", f"http://127.0.0.1:{hub.puerto}")
    monkeypatch.setattr(S, "cuenta_walkie", lambda: {"id": ana.id, "llave": ana.llave})
    codigo, datos = _por_la_nube(S, "POST", "/app/walkie/grupos/crear", json.dumps({"dispositivo": ana.disp}).encode())
    assert codigo == 200 and json.loads(datos)["rol"] == "admin"
    gid = json.loads(datos)["grupo"]
    codigo, datos = _por_la_nube(S, "GET", "/app/walkie/grupos/lista")
    assert codigo == 200 and [g["grupo"] for g in json.loads(datos)["grupos"]] == [gid]
    nota = secrets.token_bytes(3000)
    codigo, datos = _por_la_nube(S, "POST", f"/app/walkie/grupos/blob?grupo={gid}", nota,
                                 cabeceras={"Content-Type": "application/octet-stream"})
    assert codigo == 200
    bid = json.loads(datos)["blob"]
    assert _por_la_nube(S, "GET", f"/app/walkie/grupos/blob/{bid}") == (200, nota)
    codigo, datos = _por_la_nube(S, "GET", "/api/walkie/grupos/avisos")
    assert codigo == 200 and json.loads(datos)["grupos"] == []
    codigo, datos = _por_la_nube(S, "POST", "/app/walkie/grupos/mandar", json.dumps(
        {"grupo": gid, "dispositivo": ana.disp, "datos": _b64(app(gid, 9))}).encode())
    assert codigo == 409 and json.loads(datos)["epoca"] == 0     # el error del hub llega tal cual
