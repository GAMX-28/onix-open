"""Conectar el Pin por tu nube pegando un código («alex-123456»): el Pin le toca él solo a /pin/alta desde cualquier
Wi-Fi, sin la app de mensajera ni Tailscale. Después la app enseña la huella para compararla y puede rechazarlo."""
import base64
import json
import sys
from pathlib import Path

import pytest

from nucleo import pin as P
from nucleo import pin_nube as PN

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))

PUB_SERVIDOR = base64.b64encode(bytes(range(32))).decode()
PUB_PIN = base64.b64encode(bytes(range(1, 33))).decode()
PUB_OTRO = base64.b64encode(bytes(range(2, 34))).decode()


@pytest.fixture
def tunel(tmp_path, monkeypatch):
    (tmp_path / "wg.json").write_text(json.dumps({"endpoint": "203.0.113.5:51820", "server_pub": PUB_SERVIDOR}),
                                      encoding="utf-8")
    t = PN.Tunel(tmp_path, ayudante=lambda pares: None)
    monkeypatch.setattr(PN, "tunel", lambda: t)
    return t


@pytest.fixture
def puente(tunel, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE", "1")
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    p = P.PuentePin.__new__(P.PuentePin)
    p._nube_del_pin = lambda: True
    p._a_tu_pc = lambda *a, **k: None                       # tu PC apagada
    return p


def pedir(puente):
    r = puente.codigo_pin({"modo": "nube"})
    assert r["ok"] and r["modo"] == "nube" and len(r["codigo"]) == 6
    return r


def test_el_pin_entra_con_el_codigo_y_recibe_lo_publico(puente):
    c = pedir(puente)
    r, http = puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})
    assert http == 200 and r["ok"]
    assert r["nube"] == {"endpoint": "203.0.113.5:51820", "server_pub": PUB_SERVIDOR, "ip": c["nube"]["ip"]}
    assert "token" not in json.dumps(r)                     # la llave del túnel solo se da por dentro del túnel
    assert puente.vinculo_pin()["estado"] == "registrado"


def test_codigo_equivocado_no_entra_y_al_quinto_se_muere(puente):
    c = pedir(puente)
    malo = "000000" if c["codigo"] != "000000" else "111111"
    for _ in range(4):
        r, http = puente.alta_por_codigo({"codigo": malo, "wg_pub": PUB_PIN, "id": "Onix-7F3A"})
        assert http == 401 and "nube" not in r
    r, http = puente.alta_por_codigo({"codigo": malo, "wg_pub": PUB_PIN, "id": "Onix-7F3A"})
    assert http == 401
    r, http = puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})
    assert http == 410 and "nube" not in r                  # ni el bueno sirve ya


def test_sin_haber_pedido_codigo_no_hay_nada_que_adivinar(puente):
    r, http = puente.alta_por_codigo({"codigo": "123456", "wg_pub": PUB_PIN, "id": "Onix-7F3A"})
    assert http == 410 and "nube" not in r


def test_el_codigo_sirve_para_un_solo_pin(puente):
    c = pedir(puente)
    assert puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})[1] == 200
    assert puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})[1] == 200   # el mismo, otra vez
    r, http = puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_OTRO, "id": "Onix-0001"})
    assert http == 409 and "nube" not in r


def test_datos_raros_no_truenan(puente):
    c = pedir(puente)
    r, http = puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": "no es una llave", "id": "Onix-7F3A"})
    assert http == 400
    assert puente.alta_por_codigo(None)[1] == 401


def test_con_la_nube_apagada_en_ajustes_no_entra(puente):
    c = pedir(puente)
    puente._nube_del_pin = lambda: False
    assert puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})[1] == 403


def test_fuera_de_la_nube_no_existe(puente, monkeypatch):
    monkeypatch.delenv("ONIX_NUBE")
    assert puente.alta_por_codigo({"codigo": "123456"})[1] == 400


def _conectado(puente, tunel):
    c = pedir(puente)
    assert puente.alta_por_codigo({"codigo": c["codigo"], "wg_pub": PUB_PIN, "id": "Onix-7F3A"})[1] == 200
    r, http = tunel.vincular_sesion(c["nube"]["ip"], c["codigo"], "Onix-7F3A", PUB_PIN)
    assert http == 200
    return c


def test_al_quedar_listo_la_app_recibe_la_huella_para_compararla(puente, tunel):
    _conectado(puente, tunel)
    v = puente.vinculo_pin()
    assert v["estado"] == "listo" and v["huella"] == PN.huella_corta(PUB_PIN) and len(v["huella"]) == 19


def test_si_dice_lo_mismo_el_pin_deja_de_ensenar_su_huella(puente, tunel):
    _conectado(puente, tunel)
    assert puente.huella_vista() is False
    assert puente.confirmar_vinculo({}) == ({"ok": True}, 200)
    assert puente.huella_vista() is True                    # la nube lo apunta: el Pin le pregunta a ella por el túnel
    pedir(puente)
    assert puente.huella_vista() is False                   # un código nuevo empieza sin confirmar


def test_no_dice_lo_mismo_se_le_quita_la_llave(puente, tunel):
    _conectado(puente, tunel)
    assert any(p["pub"] == PUB_PIN for p in tunel._leer()["pines"])
    r, http = puente.rechazar_vinculo({"huella": PN.huella_corta(PUB_PIN)})
    assert http == 200 and r["ok"] and r["revocado"]
    d = tunel._leer()
    assert not any(p["pub"] == PUB_PIN for p in d["pines"]) and PUB_PIN in d["revocados"]
    assert puente.rechazar_vinculo({})[1] == 409            # ya no hay a quién quitar


def test_rechazar_con_otra_huella_no_quita_a_nadie(puente, tunel):
    _conectado(puente, tunel)
    assert puente.rechazar_vinculo({"huella": PN.huella_corta(PUB_OTRO)})[1] == 409
    assert any(p["pub"] == PUB_PIN for p in tunel._leer()["pines"])


# ------------------------------------------------------------------ el servidor de la nube
@pytest.fixture
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    import servidor
    servidor._altas_pin.clear()
    return servidor


@pytest.mark.parametrize("cfg, nombre", [
    ({"url_publica": "https://alex.onixpin.com"}, "alex"),
    ({"url_publica": "https://Ana-2.OnixPin.com/", "slug": "otro"}, "ana-2"),
    ({"slug": "pepe"}, "pepe"),
    ({"url_publica": "https://nube.ejemplo.mx", "slug": "pepe"}, "pepe"),
    ({"url_publica": "https://nube.ejemplo.mx"}, ""),
    ({"slug": "con espacios"}, ""),
    ({"slug": "-malo"}, ""),
    ({"url_publica": "https://a.b.onixpin.com"}, ""),
    ({}, ""),
])
def test_el_nombre_que_va_pegado_al_codigo(S, monkeypatch, cfg, nombre):
    monkeypatch.setattr(S, "CFG", cfg)
    assert S.nombre_para_el_pin() == nombre


class _Pedido:
    """Lo mínimo de una petición para probar _pin_alta sin abrir un puerto."""

    def __init__(self, S, cuerpo, ip="198.51.100.7"):
        self.S, self.cuerpo, self.ip = S, cuerpo, ip
        self.contesto, self.reenviado = None, None
        import io
        self.rfile = io.BytesIO(cuerpo)
        self.headers = {"Content-Length": str(len(cuerpo))}

    def _ip(self):
        return self.ip

    def _json(self, obj, codigo=200):
        self.contesto = (obj, codigo)

    def _reenviar(self, url, cuerpo=None, extra=None, espera=120):
        self.reenviado = (url, json.loads(cuerpo), extra)


def _clase(S):
    return next(v for v in vars(S).values() if isinstance(v, type) and hasattr(v, "_pin_alta"))


def test_pin_alta_pasa_solo_lo_necesario_con_la_llave_de_la_nube(S, monkeypatch):
    monkeypatch.setattr(S, "CFG", {"token": "t" * 40})
    K = _clase(S)
    p = _Pedido(S, json.dumps({"codigo": "123456", "wg_pub": PUB_PIN, "id": "Onix-7F3A", "version": "0.10.0",
                               "accion": "revocar"}).encode())
    p._largo = lambda tope=2_000_000, cortar=False: K._largo(p, tope, cortar)
    K._pin_alta(p)
    url, pasado, extra = p.reenviado
    assert url.endswith("/cel/pin/alta") and pasado == {"codigo": "123456", "wg_pub": PUB_PIN, "id": "Onix-7F3A"}
    assert extra["Authorization"] == "Bearer " + "t" * 40


def test_pin_alta_frena_a_quien_insiste(S, monkeypatch):
    monkeypatch.setattr(S, "CFG", {"token": "t" * 40})
    K = _clase(S)

    def toca(ip):
        p = _Pedido(S, b'{"codigo": "000000"}', ip)
        p._largo = lambda tope=2_000_000, cortar=False: K._largo(p, tope, cortar)
        K._pin_alta(p)
        return p
    for _ in range(8):
        assert toca("198.51.100.7").reenviado
    p = toca("198.51.100.7")
    assert p.reenviado is None and p.contesto[1] == 429
    assert toca("198.51.100.8").reenviado                   # otro, desde otra IP, sí pasa


def test_pin_alta_con_basura_contesta_400(S, monkeypatch):
    monkeypatch.setattr(S, "CFG", {"token": "t" * 40})
    K = _clase(S)
    p = _Pedido(S, b"no es json")
    p._largo = lambda tope=2_000_000, cortar=False: K._largo(p, tope, cortar)
    K._pin_alta(p)
    assert p.reenviado is None and p.contesto[1] == 400
