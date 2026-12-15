"""Aislamiento entre clientes: con la sesión, el token o la contraseña de la Ónix de A, la Ónix de B no da NADA más
que a un desconocido, en todas sus rutas (/app, /api, buzón, proyectos, vida, compus, grabaciones, video, llaves,
sesiones, actividad…). Y en el portal (que sí es de todos): el token de relevo de A no saca tokens de B, la
entrada firmada para A no abre la Ónix de B y la sesión del portal de A solo ve lo de A."""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
TOKEN_A, CLAVE_A = "a" * 32, "clave-de-ana-123"
TOKEN_B, CLAVE_B = "b" * 32, "clave-de-beto-456"
EXTRA = ["/app/buzon/abc123", "/app/buzon/abc123/archivo", "/app/proyectos", "/app/proyectos/p1", "/app/vida",
         "/app/vida/lista", "/app/compus", "/app/grabaciones", "/app/grabacion/x1", "/app/video", "/api/video/x1",
         "/api/datos", "/api/datos?dias=1", "/app/ajustes", "/app/latidos", "/app/sesiones", "/app/actividad",
         "/app/llave/lista", "/app/seguridad", "/app/reauth", "/app/clave", "/app/vincular", "/app/orden",
         "/api/actividad", "/api/push", "/app/push/accion", "/app/datos/exportar", "/app/cuenta/borrar"]


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _arrancar(tmp, nombre, token, clave):
    d = tmp / nombre
    shutil.copytree(RAIZ / "nube", d / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", d / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (d / "casa").mkdir()
    puerto = _libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": token, "ONIX_CLAVE_PANEL": clave,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(d / "p.db"), "HOME": str(d / "casa"), "PYTHONUNBUFFERED": "1",
           "ONIX_PUENTE_PUERTO": str(_libre()), "ONIX_BIBLIOTECA_PUERTO": str(_libre())}
    p = subprocess.Popen([sys.executable, "-I", str(d / "nube" / "servidor.py")], cwd=d / "nube", env=env,
                         stdout=open(d / "salida.txt", "wb"), stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    return p, puerto


def _pedir(puerto, metodo, ruta, cab=None, cuerpo=b"{}"):
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
    h = {"X-Onix": "1", "Content-Type": "application/json", **(cab or {})}
    try:
        c.request(metodo, ruta, cuerpo if metodo == "POST" else None, h)
        r = c.getresponse()
        datos = r.read()
        return r.status, datos, r.getheader("Set-Cookie") or ""
    except (ConnectionResetError, http.client.RemoteDisconnected):
        return "corte", b"", ""


@pytest.fixture(scope="module")
def dos_onix():
    tmp = Path(tempfile.mkdtemp(prefix="onix_aislar_"))
    pa, a = _arrancar(tmp, "ana", TOKEN_A, CLAVE_A)
    pb, b = _arrancar(tmp, "beto", TOKEN_B, CLAVE_B)
    yield a, b
    for p in (pa, pb):
        p.terminate()
        p.wait(5)
    for n in ("ana", "beto"):
        assert "Traceback" not in (tmp / n / "salida.txt").read_text(errors="ignore")


def _galleta(puerto, clave):
    st, _, sc = _pedir(puerto, "POST", "/entrar", {"Content-Type": "application/x-www-form-urlencoded"},
                       f"clave={clave}".encode())
    assert st == 303
    return re.search(r"onix_panel=([^;]+)", sc).group(1)


def _rutas():
    fuente = "".join((RAIZ / "nube" / f).read_text(encoding="utf-8") for f in ("servidor.py", "seguridad_rutas.py"))
    rutas = set(re.findall(r'["\'](/(?:app|api|cel|w|walkie|buzon|descargar|mcp)/[A-Za-z0-9_\-/\.]*)["\']', fuente))
    return sorted(r for r in rutas | set(EXTRA) if len(r) < 80)


def _es_dato(st, datos):
    """¿Contestó algo de verdad? (JSON con contenido o un archivo; no la pantalla de entrar ni un error)."""
    if st != 200:
        return False
    if b'name="clave"' in datos or b"<!doctype html" in datos[:200].lower():
        return False
    return True


def test_credenciales_de_a_no_abren_b(dos_onix):
    a, b = dos_onix
    gal_a = _galleta(a, CLAVE_A)
    assert _es_dato(*_pedir(a, "POST", "/app/sesiones", {"Cookie": f"onix_panel={gal_a}"})[:2])   # en A sí sirve
    de_a = {"galleta": {"Cookie": f"onix_panel={gal_a}"}, "token": {"Authorization": "Bearer " + TOKEN_A},
            "basic": {"Authorization": "Basic " + base64.b64encode(f"x:{CLAVE_A}".encode()).decode()},
            "token_cookie": {"Cookie": f"onix_panel={TOKEN_A}; onix_disp=xxxxxxxxxxxxxxxx"}}
    rutas = _rutas()
    assert len(rutas) > 40
    malas = []
    for ruta in rutas:
        for metodo in ("GET", "POST"):
            st0, d0, _ = _pedir(b, metodo, ruta)
            for nombre, cab in de_a.items():
                st, d, _ = _pedir(b, metodo, ruta, cab)
                if _es_dato(st, d) and not _es_dato(st0, d0):
                    malas.append(f"{metodo} {ruta} con {nombre} de A: {st} {d[:80]!r}")
    assert not malas, "\n".join(malas[:20])


def test_entrada_firmada_para_a_no_abre_b(dos_onix):
    a, b = dos_onix
    # la Ónix de B nunca conoce el secreto del portal de A: una entrada «firmada» con otro secreto no sirve
    datos = f"ana@x.com|{time.time() + 60}|azar"
    firma = hmac.new(b"secreto-de-ana", datos.encode(), hashlib.sha256).hexdigest()
    sesion = base64.urlsafe_b64encode(f"{datos}|{firma}".encode()).decode().rstrip("=")
    st, _, sc = _pedir(b, "GET", f"/entrar?sesion={sesion}")
    assert st == 401 and "onix_panel=" not in sc


def test_portal_relevo_y_sesion(tmp_path):
    import importlib
    import threading
    import urllib.error
    import urllib.request
    (tmp_path / "secretos").mkdir()
    (tmp_path / "clientes.json").write_text(json.dumps({"dominio": "onixpin.com", "clientes": {
        "ana": {"portal_secreto": "s-ana", "host_publico": "ana.onixpin.com"},
        "beto": {"portal_secreto": "s-beto", "host_publico": "beto.onixpin.com"}}}))
    os.environ["ONIX_BASE"] = str(tmp_path)
    os.environ["ONIX_PORTAL_DB"] = str(tmp_path / "cuentas.db")
    puerto = _libre()
    os.environ["ONIX_PORTAL_PUERTO"] = str(puerto)
    sys.path.insert(0, str(RAIZ / "nube"))
    for m in ("portal", "portal_llaves"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    P.guardar_conexion("beto", "google", "tok-de-beto", "beto@x.com")
    for cid, slug in (("c-ana", "ana"), ("c-beto", "beto")):
        with P.con() as c:
            c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                      (cid, f"{slug}@x.com", slug, "", slug, time.time()))
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=20)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        tok_a = P.token_de("ana", "s-ana")
        assert P.slug_de_relevo(tok_a) == "ana"
        # el token de A, con el slug de B escrito encima, no es de B
        assert P.slug_de_relevo(tok_a.replace("relay:ana:", "relay:beto:")) is None
        for ruta in ("/api/conexion/token", "/api/conexion/estado", "/api/conexion/quitar"):
            for cuerpo in ({"red": "google"}, {"red": "google", "slug": "beto"}, {"red": "google", "para": "beto"}):
                req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", json.dumps(cuerpo).encode(),
                                             {"Content-Type": "application/json", "Authorization": "Bearer " + tok_a}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=10) as r:
                        texto = r.read().decode()
                except urllib.error.HTTPError as e:
                    texto = e.read().decode()
                assert "tok-de-beto" not in texto and "beto@x.com" not in texto, (ruta, cuerpo, texto[:200])
        for ruta in ("/api/conexion/token", "/api/conexion/estado", "/api/conexion/quitar"):
            for q in ("red=google", "red=google&slug=beto", "red=google&para=beto"):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{puerto}{ruta}?token={tok_a}&{q}", timeout=10) as r:
                        texto = r.read().decode()
                except urllib.error.HTTPError as e:
                    texto = e.read().decode()
                assert "tok-de-beto" not in texto and "beto@x.com" not in texto, (ruta, q, texto[:200])
        assert P.conexion("beto", "google")[0] == "tok-de-beto"        # «Desconectar» de A no tocó lo de B
        # la sesión del portal de A: sus llaves y su actividad, nunca las de B
        g = P.nueva_sesion("c-ana")
        for ruta in ("/api/llave/lista", "/api/llave/registro/opciones"):
            req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", b'{"slug":"beto"}',
                                         {"Content-Type": "application/json", "Origin": "https://onixpin.com",
                                          "Cookie": f"__Host-onix_portal={g}"}, method="POST")
            with urllib.request.urlopen(req, timeout=10) as r:
                texto = r.read().decode()
            assert "beto" not in texto
    finally:
        srv.shutdown()
