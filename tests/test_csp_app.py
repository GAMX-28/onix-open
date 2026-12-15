"""La nube sirve la app con una CSP que solo deja correr su propio script y solo deja hablar con esta nube.

Caso real (auditoría del cifrado de los grupos, 1 dic 2026, A1): la CSP era «frame-ancestors 'self'; object-src 'none';
base-uri 'self'», sin script-src ni connect-src. Un script inyectado en cualquier pantalla del mismo origen podía usar
las llaves de los grupos y mandar afuera lo ya descifrado con un fetch a otro dominio."""
import base64
import hashlib
import http.client
import sys
import threading
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nube"))
RAIZ = Path(__file__).resolve().parents[1]

# un bundle como el de vite-plugin-singlefile: un solo <script> en línea que adentro trae textos «<script src=»,
# saltos de línea de Windows y un <style> en línea
APP_FALSA = ('<!doctype html>\n<html lang="es-MX"><head><meta charset="utf-8"><title>Ónix</title>\r\n'
             '<link rel="manifest" href="/manifest.webmanifest?v=10">\n'
             '<script type="module" crossorigin>const a = \'<script src="\';\r\nconst b = "ñ <style>";\n'
             'fetch("/app/latidos");</script>\n'
             '<style rel="stylesheet" crossorigin>body{margin:0}</style></head>'
             '<body><div id="root"></div></body></html>').encode("utf-8")


class _Scripts(HTMLParser):
    """Los <script> en línea de una página, sacados con el lector de HTML de Python (otro camino que el del servidor)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.dentro, self.textos = False, []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and "src" not in dict(attrs):
            self.dentro = True
            self.textos.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self.dentro = False

    def handle_data(self, data):
        if self.dentro:
            self.textos[-1] += data


def _hashes(cuerpo):
    p = _Scripts()
    p.feed(cuerpo.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"))   # como normaliza el navegador
    return ["'sha256-" + base64.b64encode(hashlib.sha256(t.encode("utf-8")).digest()).decode() + "'" for t in p.textos]


def _directivas(csp):
    return {p.split()[0]: p.split()[1:] for p in csp.split(";") if p.strip()}


@pytest.fixture
def S():
    import servidor
    return servidor


@pytest.fixture
def nube(S, monkeypatch, tmp_path):
    app = tmp_path / "app.html"
    app.write_bytes(APP_FALSA)
    monkeypatch.setattr(S, "APP", app)
    monkeypatch.setitem(S.CFG, "token", "tokendeprueba")
    monkeypatch.setattr(S.Manejador, "_panel_ok", lambda self: True)     # como con la sesión de la app ya abierta
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Manejador)
    except OSError:
        pytest.skip("aquí no se puede abrir un puerto local")
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def pedir(ruta, cab=None):
        c = http.client.HTTPConnection(*srv.server_address, timeout=10)
        c.request("GET", ruta, headers={"Authorization": "Bearer tokendeprueba", **(cab or {})})
        r = c.getresponse()
        cuerpo = r.read()
        c.close()
        return r, cuerpo
    yield pedir
    srv.shutdown()
    srv.server_close()


def test_el_hash_es_el_del_script_que_se_sirve(S):
    assert S.hashes_de_scripts(APP_FALSA) == _hashes(APP_FALSA)
    assert len(S.hashes_de_scripts(APP_FALSA)) == 1                 # un solo script: lo de adentro son textos
    assert S.hashes_de_scripts(b'<script src="/x.js"></script><p>hola</p>') == []


def test_la_app_sale_con_su_csp_y_el_hash_coincide_con_lo_servido(nube):
    r, cuerpo = nube("/")
    assert r.status == 200 and cuerpo == APP_FALSA
    csp = r.getheaders()
    politicas = [v for k, v in csp if k.lower() == "content-security-policy"]
    assert len(politicas) == 1, politicas
    d = _directivas(politicas[0])
    assert d["default-src"] == ["'self'"]
    assert d["script-src"] == ["'self'"] + _hashes(cuerpo)          # el script servido, y nada más
    assert "'unsafe-inline'" not in d["script-src"] and "'unsafe-eval'" not in d["script-src"]
    assert d["connect-src"] == ["'self'", "http://192.168.4.1"]     # esta nube y el Pin en su red (conectar.jsx)
    assert d["img-src"] == ["'self'", "data:", "blob:"]
    assert d["media-src"] == ["'self'", "blob:"]
    assert d["worker-src"] == ["'self'"] and d["form-action"] == ["'self'"] and d["base-uri"] == ["'self'"]
    assert d["object-src"] == ["'none'"] and d["frame-ancestors"] == ["'self'"]
    for directiva, valores in d.items():                            # ningún comodín ni dominio de fuera
        for v in valores:
            assert v in ("'self'", "'none'", "data:", "blob:", "'unsafe-inline'", "http://192.168.4.1") \
                or v.startswith("'sha256-"), (directiva, v)
        if directiva != "style-src":
            assert "'unsafe-inline'" not in valores, directiva


def test_el_304_trae_la_misma_politica(nube):
    r, _ = nube("/")
    csp = r.getheader("Content-Security-Policy")
    r2, cuerpo = nube("/", {"If-None-Match": r.getheader("ETag")})
    assert r2.status == 304 and cuerpo == b""
    assert r2.getheader("Content-Security-Policy") == csp


def test_si_la_app_cambia_cambia_el_hash(S, nube, monkeypatch, tmp_path):
    r, _ = nube("/")
    otra = tmp_path / "app2.html"
    otra.write_bytes(APP_FALSA.replace(b"/app/latidos", b"https://malo.example/robar"))
    monkeypatch.setattr(S, "APP", otra)
    r2, cuerpo = nube("/")
    assert r2.getheader("Content-Security-Policy") != r.getheader("Content-Security-Policy")
    assert _directivas(r2.getheader("Content-Security-Policy"))["script-src"] == ["'self'"] + _hashes(cuerpo)


def test_la_entrada_tambien_sale_con_sus_scripts_por_hash(nube):
    r, cuerpo = nube("/entrar")
    assert r.status == 200 and b"<script" in cuerpo
    d = _directivas(r.getheader("Content-Security-Policy"))
    assert d["script-src"] == ["'self'"] + list(dict.fromkeys(_hashes(cuerpo)))
    assert d["connect-src"] == ["'self'"] and d["default-src"] == ["'self'"]
    assert "form-action" not in d                                    # entrar puede terminar en una redirección al portal


def test_el_panel_con_lo_suyo(nube):
    r, cuerpo = nube("/panel", {"Host": "mi-nube.ts.net:8790"})
    assert r.status == 200
    d = _directivas(r.getheader("Content-Security-Policy"))
    assert d["script-src"] == ["'self'"] + list(dict.fromkeys(_hashes(cuerpo)))
    assert "https://fonts.googleapis.com" in d["style-src"] and "https://fonts.gstatic.com" in d["font-src"]
    assert d["frame-src"] == ["'self'", "http://mi-nube.ts.net:6080", "https://mi-nube.ts.net:6080"]
    assert d["connect-src"] == ["'self'"]
    r, _ = nube("/panel", {"Host": "malo.example/;script-src *"})    # un Host raro no se cuela en la política
    assert _directivas(r.getheader("Content-Security-Policy"))["frame-src"] == ["'self'"]


def test_lo_que_no_es_pagina_conserva_la_minima(S, nube):
    r, _ = nube("/salud")
    assert r.getheader("Content-Security-Policy") == S.CSP_RESTO


def test_la_salida_de_emergencia_solo_avisa(S, nube, monkeypatch):
    estricta = nube("/")[0].getheader("Content-Security-Policy")
    monkeypatch.setitem(S.CFG, "csp_solo_avisar", True)
    r, _ = nube("/")
    assert r.getheader("Content-Security-Policy") == S.CSP_RESTO
    assert r.getheader("Content-Security-Policy-Report-Only") == estricta


def test_la_app_compilada_trae_un_solo_script_en_linea(S):
    """El build es de un solo archivo: si algún día trae otro script en línea, que se note aquí."""
    html = (RAIZ / "nube" / "app.html").read_bytes()
    assert len(S.hashes_de_scripts(html)) == 1
    assert S.hashes_de_scripts(html) == _hashes(html)
    assert b"<script src=\"http" not in html.split(b"<script", 1)[0]
