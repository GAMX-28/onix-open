"""«Por Tor» en Mensajes (6.00, docs/TOR.md): Alex y Rodrigo usan la app con Orbot y la app les avisa cuando su
conexión con su nube va por Tor. La nube lo sabe por «CF-IPCountry: T1», que Cloudflare pone a las salidas de Tor,
pero solo le cree si la petición viene del proxy de esta máquina (cloudflared o Caddy, desde 127.0.0.1/::1): directo
desde otra IP esa cabecera la puede inventar cualquiera. No se guarda nada: se calcula en cada petición."""
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, os.path.dirname(__file__))
from test_sesiones_app import IPHONE, _entrar, _pedir, nube  # noqa: E402,F401  (nube: la nube de prueba, un fixture)


@pytest.fixture(scope="module")
def S():
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor
    return servidor


@pytest.mark.parametrize("ip", ["127.0.0.1", "::1"])
def test_t1_por_el_proxy_si_va_por_tor(S, ip):
    assert S.por_tor(ip, {"CF-IPCountry": "T1"}) is True
    assert S.por_tor(ip, {"cf-ipcountry": " t1 "}) is True               # sin importar mayúsculas ni espacios


def test_otro_pais_o_sin_cabecera_no(S):
    assert S.por_tor("127.0.0.1", {"CF-IPCountry": "MX"}) is False
    assert S.por_tor("127.0.0.1", {"CF-IPCountry": "XX"}) is False      # «XX»: Cloudflare no sabe de dónde es
    assert S.por_tor("127.0.0.1", {}) is False
    assert S.por_tor("127.0.0.1", {"CF-IPCountry": ""}) is False
    assert S.por_tor("127.0.0.1", None) is False


@pytest.mark.parametrize("ip", ["203.0.113.9", "100.64.0.10", "192.168.1.20", "::ffff:203.0.113.9", "", None])
def test_t1_desde_una_ip_directa_no_cuenta(S, ip):
    """Sin el proxy de por medio, «CF-IPCountry» la escribió quien pregunta."""
    assert S.por_tor(ip, {"CF-IPCountry": "T1"}) is False


def test_por_el_onion_si(S):
    assert S.por_tor("127.0.0.1", {}, por_onion=True) is True
    assert S.por_tor("203.0.113.9", {}, por_onion=True) is True


def test_la_cabecera_de_verdad_de_http_server(S):
    """En el servidor las cabeceras llegan como http.client.HTTPMessage (nombres sin importar mayúsculas)."""
    import email.parser
    import http.client
    msg = email.parser.Parser(_class=http.client.HTTPMessage).parsestr("cf-ipcountry: T1\r\n\r\n")
    assert S.por_tor("127.0.0.1", msg) is True


def test_la_ruta_dice_tor_con_la_sesion_y_sin_guardar(nube):
    puerto, tmp = nube
    cel = _entrar(puerto, IPHONE)
    # la prueba habla desde 127.0.0.1: es como si viniera de cloudflared o Caddy
    st, j, _ = _pedir(puerto, "GET", "/app/red", b"", cel, {"CF-IPCountry": "T1"})
    assert (st, j) == (200, {"tor": True})
    st, j, _ = _pedir(puerto, "GET", "/app/red", b"", cel, {"CF-IPCountry": "MX"})
    assert (st, j) == (200, {"tor": False})
    st, j, _ = _pedir(puerto, "GET", "/app/red", b"", cel)
    assert (st, j) == (200, {"tor": False})
    # sin sesión, la pantalla de entrar (como cualquier otra ruta GET de la app): nada de «tor»
    st, j, _ = _pedir(puerto, "GET", "/app/red", b"", None, {"CF-IPCountry": "T1"})
    assert j == {}


def test_la_ruta_no_se_guarda_en_cache(nube):
    import http.client
    puerto, _ = nube
    cel = _entrar(puerto, IPHONE)
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=20)
    c.request("GET", "/app/red", headers={"X-Onix": "1", "CF-IPCountry": "T1",
                                          "Cookie": "; ".join(f"{k}={v}" for k, v in cel.items() if v)})
    r = c.getresponse()
    r.read()
    assert r.status == 200 and r.getheader("Cache-Control") == "no-store"


def test_no_se_guarda_ni_se_escribe_en_el_log():
    """Se calcula y se contesta: «por_tor» no toca la base ni el log."""
    srv = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    cuerpo = srv[srv.index("def por_tor("):srv.index("\n\n\n", srv.index("def por_tor("))]
    for malo in ("con()", "execute(", "log.", "_candado"):
        assert malo not in cuerpo, malo
    ruta = srv[srv.index('if u.path == "/app/red":'):]
    ruta = ruta[:ruta.index("\n        if ")]
    assert "por_tor(self.client_address[0], self.headers, self._por_onion())" in ruta and "log." not in ruta
