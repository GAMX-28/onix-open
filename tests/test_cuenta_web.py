"""«Tu cuenta» en la web (nube/portal_cuenta.py): una página completa, con las secciones que trae cualquier servicio."""
import importlib
import json
import os
import re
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


@pytest.fixture(scope="module")
def portal():
    tmp = Path(tempfile.mkdtemp(prefix="onix_cuenta_web_"))
    (tmp / "secretos").mkdir()
    (tmp / "clientes.json").write_text(json.dumps({
        "dominio": "onixpin.com",
        "dueno": {"slug": "alex", "portal_secreto": "s-dueno", "host_publico": "alex.onixpin.com"},
        "clientes": {"ana": {"portal_secreto": "s-ana", "host_publico": "ana.onixpin.com", "puerto": 1}},
    }))
    os.environ["ONIX_BASE"] = str(tmp)
    os.environ["ONIX_PORTAL_DB"] = str(tmp / "cuentas.db")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    os.environ["ONIX_PORTAL_PUERTO"] = str(puerto)
    sys.path.insert(0, str(RAIZ / "nube"))
    for m in ("portal", "portal_llaves", "portal_cuenta"):
        sys.modules.pop(m, None)
    P = importlib.import_module("portal")
    P.preparar()
    P.mandar_correo = lambda *a, **k: None
    with P.con() as c:
        c.execute("INSERT INTO cuentas (id, correo, nombre, hash, slug, creada, verificada) VALUES (?,?,?,?,?,?,1)",
                  ("c-ana", "ana@x.com", "Ana <b>", P.hash_clave("clave-larga-de-prueba-2"), "ana",
                   time.mktime((2026, 10, 3, 12, 0, 0, 0, 0, -1))))
        c.execute("INSERT INTO conexiones (slug, red, refresh, correo, t) VALUES ('ana', 'spotify', 'v1:x', 'ana@musica.com', 1)")
    srv = P._ServidorLimitado(("127.0.0.1", puerto), P.Manejador, maximo=50)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield P, puerto
    srv.shutdown()


def _pide(P, puerto, ruta, galleta, datos=None, origen="https://onixpin.com"):
    cab = {"Cookie": f"{P.GALLETA}={galleta}"}
    cuerpo = None
    if datos is not None:
        cuerpo = urllib.parse.urlencode(datos).encode()
        cab.update({"Content-Type": "application/x-www-form-urlencoded", "Origin": origen})
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", data=cuerpo, headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_la_pagina_trae_todas_las_secciones(portal):
    P, puerto = portal
    g = P.nueva_sesion("c-ana")
    P.nueva_sesion("c-ana")                                  # otra sesión, en otro dispositivo
    st, h = _pide(P, puerto, "/cuenta", g)
    assert st == 200
    for sec in ("informacion", "seguridad", "plan", "conexiones", "privacidad", "eliminar"):
        assert f'<section id="{sec}"' in h and f'href="#{sec}"' in h
    assert "Ana &lt;b&gt;" in h and "Ana <b>" not in h          # el nombre va escapado
    assert "La abriste el 3 de octubre de 2026" in h
    assert "Esta y 1 más en otros dispositivos" in h
    assert "Spotify" in h and "ana@musica.com" in h
    assert "sin costo" in h and "No hay ninguno" in h           # plan: lo que es, sin inventar cobros
    assert 'href="/cuenta/eliminar"' in h and 'href="/privacidad"' in h and 'href="/terminos"' in h
    assert "hola@onixpin.com" in h and "v1:x" not in h          # ni un token en la página


def test_con_la_cara_de_onix_y_sin_relleno(portal):
    P, puerto = portal
    _, h = _pide(P, puerto, "/cuenta", P.nueva_sesion("c-ana"))
    assert "IBM Plex Sans" in h and "#0F1211" in h and "#E9EAE5" in h
    visible = re.sub(r"(?s)<(script|style)\b.*?</\1>", "", h)
    assert not re.search(r"#000000|#FFFFFF|#fff\b|#000\b", h.split("</style>")[0], re.I)
    assert " · " not in visible and "…" not in visible and "→" not in visible
    for boton in ("Guardar nombre", "Cambiar contraseña", "Crear una llave", "Activar dos pasos",
                  "Cerrar las otras sesiones", "Eliminar mi cuenta"):
        assert boton in visible


def test_cambiar_el_nombre(portal):
    P, puerto = portal
    g = P.nueva_sesion("c-ana")
    st, h = _pide(P, puerto, "/cuenta/nombre", g, {"nombre": "  Ana   Sofía\n"})
    assert st == 200 and "Listo, tu nombre quedó guardado." in h and P.cuenta_por_id("c-ana")["nombre"] == "Ana Sofía"
    st, h = _pide(P, puerto, "/cuenta/nombre", g, {"nombre": "   "})
    assert st == 400 and "Escribe tu nombre" in h and P.cuenta_por_id("c-ana")["nombre"] == "Ana Sofía"
    st, _ = _pide(P, puerto, "/cuenta/nombre", g, {"nombre": "x" * 61})
    assert st == 400
    st, _ = _pide(P, puerto, "/cuenta/nombre", g, {"nombre": "Otro"}, origen="https://malo.onixpin.com")
    assert st == 403 and P.cuenta_por_id("c-ana")["nombre"] == "Ana Sofía"     # desde otro sitio no se puede


def test_sin_sesion_te_manda_a_entrar(portal):
    P, puerto = portal

    class NoSigue(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        urllib.request.build_opener(NoSigue).open(f"http://127.0.0.1:{puerto}/cuenta", timeout=10)
        assert False
    except urllib.error.HTTPError as e:
        assert e.code in (302, 303) and "/entrar" in e.headers["Location"]


def test_la_app_en_la_compu_lleva_el_menu_a_la_izquierda():
    css = (RAIZ / "app_cel" / "src" / "marca.css").read_text(encoding="utf-8")
    bloque = css.split("@media (min-width: 1000px) and (hover: hover) {")[1]
    assert ".pila { left: var(--lado); }" in bloque and "flex-direction: column" in bloque and "--barra: 0px" in bloque
    assert "min-width:1000px" in (RAIZ / "nube" / "app.html").read_text(encoding="utf-8")   # la app ya trae el cambio


def test_la_pagina_lleva_a_tu_cuenta_si_ya_entraste():
    portal = (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")
    assert '<a href="/cuenta">Tu cuenta</a>' in portal
    inicio = (RAIZ / "nube" / "web" / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<a href="/entrar">Entrar</a>\s*<a href="/privacidad">', inicio)
