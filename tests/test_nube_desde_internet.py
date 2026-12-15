"""Tu nube propia abierta a internet con el túnel de Cloudflare (guía 2): desde internet la contraseña sola no basta,
va también el código de 6 dígitos de tu app autenticadora (nube/totp.py). Por dentro (tu red, Tailscale) sigue
entrando solo con la contraseña, y sin la app activada desde internet no se entra."""
import base64
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))

import totp as T  # noqa: E402


class SinSeguir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


ABRIR = urllib.request.build_opener(SinSeguir)


def test_el_codigo_es_el_de_la_rfc():
    # vector de la RFC 6238 (SHA-1, secreto «12345678901234567890»), recortado a 6 dígitos
    s = base64.b32encode(b"12345678901234567890").decode()
    assert T.codigo(s, 59) == "287082" and T.codigo(s, 1111111109) == "081804"


def test_acepta_30_s_de_holgura_y_un_codigo_no_sirve_dos_veces():
    s = T.secreto_nuevo()
    ahora = 1_800_000_000
    assert T.revisar(s, T.codigo(s, ahora - 30), cuando=ahora)
    assert not T.revisar(s, T.codigo(s, ahora - 30), cuando=ahora)        # el mismo otra vez: no
    assert not T.revisar(s, T.codigo(s, ahora - 120), cuando=ahora)       # uno viejo: no
    assert not T.revisar(s, "12a456", cuando=ahora) and not T.revisar("", "123456", cuando=ahora)
    assert T.uri(s).startswith("otpauth://totp/") and f"secret={s}" in T.uri(s)


@pytest.fixture
def nube(monkeypatch):
    import servidor as S
    monkeypatch.setitem(S.CFG, "clave_panel", "clave-larga-de-prueba")
    monkeypatch.setitem(S.CFG, "portal_url", "")
    monkeypatch.setitem(S.CFG, "entrar_con_clave", False)
    monkeypatch.delitem(S.CFG, "totp_secreto", raising=False)
    S._fallos.clear()
    srv = S._ServidorLimitado(("127.0.0.1", 0), S.Manejador, maximo=20)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield S, srv.server_address[1]
    srv.shutdown()


def _entrar(puerto, clave, codigo=None, internet=True):
    datos = {"clave": clave}
    if codigo is not None:
        datos["codigo"] = codigo
    h = {"Content-Type": "application/x-www-form-urlencoded"}
    if internet:                                  # lo que pone cloudflared en cada petición que llega de internet
        h.update({"CF-Connecting-IP": "203.0.113.7", "X-Forwarded-Proto": "https"})
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/entrar", urllib.parse.urlencode(datos).encode(), h)
    try:
        with ABRIR.open(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_por_dentro_basta_la_contrasena(nube):
    S, puerto = nube
    assert _entrar(puerto, "clave-larga-de-prueba", internet=False)[0] == 303


def test_desde_internet_sin_app_activada_no_se_entra(nube):
    S, puerto = nube
    st, html = _entrar(puerto, "clave-larga-de-prueba", "123456")
    assert st == 403 and "app autenticadora" in html


def test_desde_internet_va_la_contrasena_y_el_codigo(nube, monkeypatch):
    S, puerto = nube
    s = T.secreto_nuevo()
    monkeypatch.setitem(S.CFG, "totp_secreto", s)
    assert _entrar(puerto, "clave-larga-de-prueba", "000000" if T.codigo(s) != "000000" else "111111")[0] == 401
    assert _entrar(puerto, "clave-larga-de-prueba")[0] == 401                    # sin código: no
    assert _entrar(puerto, "otra-clave", T.codigo(s))[0] == 401                  # código bueno, contraseña mala: no
    assert _entrar(puerto, "clave-larga-de-prueba", T.codigo(s))[0] == 303
    # la pantalla de entrar enseña el campo del código
    assert 'name="codigo"' in S.pagina_entrar()


def test_desde_internet_la_contrasena_por_basic_no_abre_el_panel(nube):
    S, puerto = nube
    clave = base64.b64encode(b"x:clave-larga-de-prueba").decode()
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/api/eventos",
                                 headers={"Authorization": f"Basic {clave}", "CF-Connecting-IP": "203.0.113.7"})
    try:
        with ABRIR.open(req, timeout=10) as r:
            st = r.status
    except urllib.error.HTTPError as e:
        st = e.code
    assert st == 401
