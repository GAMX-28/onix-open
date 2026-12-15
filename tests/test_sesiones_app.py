"""Sesiones de la app (servidor.py + seguridad_app.py): dispositivo, Tus sesiones, «No fui yo», reautenticar antes
de lo delicado, rotación de la galleta y la Actividad (que tu compu solo puede agregar)."""
import http.client
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
import seguridad_app as SA  # noqa: E402

TOKEN, CLAVE = "t" * 32, "clave-de-prueba-12"


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def nube():
    tmp = Path(tempfile.mkdtemp(prefix="onix_sesiones_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "casa").mkdir()
    puerto = _libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": TOKEN, "ONIX_CLAVE_PANEL": CLAVE,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"),
           "PYTHONUNBUFFERED": "1", "ONIX_PUENTE_PUERTO": str(_libre()), "ONIX_BIBLIOTECA_PUERTO": str(_libre())}
    log = open(tmp / "s.salida", "wb")
    p = subprocess.Popen([sys.executable, "-I", str(tmp / "nube" / "servidor.py")], cwd=tmp / "nube", env=env,
                         stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield puerto, tmp
    p.terminate()
    p.wait(5)
    salida = (tmp / "s.salida").read_text(errors="ignore")
    assert "Traceback" not in salida, salida[-3000:]


def _pedir(puerto, metodo, ruta, cuerpo=b"", galletas=None, extra=None):
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=20)
    h = {"X-Onix": "1", "Content-Type": "application/json", **(extra or {})}
    if galletas:
        h["Cookie"] = "; ".join(f"{k}={v}" for k, v in galletas.items())
    c.request(metodo, ruta, cuerpo, h)
    r = c.getresponse()
    datos = r.read()
    nuevas = {}
    for k, v in r.getheaders():
        if k.lower() == "set-cookie":
            n, _, resto = v.partition("=")
            nuevas[n] = resto.split(";")[0]
    import json
    try:
        j = json.loads(datos or b"{}")
    except ValueError:
        j = {}
    return r.status, j, nuevas


def _entrar(puerto, ua, disp=None):
    g = {"onix_disp": disp} if disp else None
    st, _, nuevas = _pedir(puerto, "POST", "/entrar", f"clave={CLAVE}".encode(), g,
                           {"Content-Type": "application/x-www-form-urlencoded", "User-Agent": ua})
    assert st == 303, st
    return {"onix_panel": nuevas["onix_panel"], "onix_disp": nuevas.get("onix_disp") or disp}


IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"


def test_tus_sesiones_y_cerrar_otra(nube):
    puerto, _ = nube
    a = _entrar(puerto, IPHONE)
    assert a["onix_disp"]                                    # el dispositivo recibe su marca
    b = _entrar(puerto, MAC)
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", a)
    assert st == 200
    nombres = {s["nombre"]: s for s in j["sesiones"]}
    assert "iPhone · Safari" in nombres and "Mac · Chrome" in nombres
    assert nombres["iPhone · Safari"]["actual"] and not nombres["Mac · Chrome"]["actual"]
    assert all("onix_panel" not in str(s) and len(s["id"]) == 16 for s in j["sesiones"])   # nunca la galleta
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones/cerrar", ('{"id":"%s"}' % nombres["Mac · Chrome"]["id"]).encode(), a)
    assert st == 200 and j["cerradas"] == 1
    st, jj, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", b)
    assert "sesiones" not in jj and st in (200, 401)            # la Mac quedó fuera (le sale la pantalla de entrar)


def test_no_fui_yo_cierra_todo_y_pide_confirmar(nube):
    puerto, _ = nube
    a = _entrar(puerto, IPHONE)
    intruso = _entrar(puerto, MAC)
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", a)
    sid = next(s["id"] for s in j["sesiones"] if s["nombre"] == "Mac · Chrome")
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones/no_fui_yo", ('{"id":"%s"}' % sid).encode(), a)
    assert st == 200 and j["cambia_clave"]
    assert "sesiones" not in _pedir(puerto, "POST", "/app/sesiones", b"{}", intruso)[1]
    # aquí sigue la sesión, pero lo delicado pide confirmar otra vez
    st, j, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    assert st == 403 and j["reauth"]
    st, j, _ = _pedir(puerto, "POST", "/app/reauth", b'{"clave":"otra-cosa"}', a)
    assert st == 401
    st, j, _ = _pedir(puerto, "POST", "/app/reauth", ('{"clave":"%s"}' % CLAVE).encode(), a)
    assert st == 200 and j["ok"]
    st, j, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    assert st == 200 and j["codigo"]


def test_llaves_piden_confirmar(nube):
    puerto, _ = nube
    a = _entrar(puerto, IPHONE)
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones/no_fui_yo", b"{}", a)   # deja la sesión sin confirmar
    st, j, _ = _pedir(puerto, "POST", "/app/llave/opciones", b"{}", a)
    assert st == 403 and j["reauth"]
    st, j, _ = _pedir(puerto, "POST", "/app/llave/quitar", b'{"id":"x"}', a)
    assert st == 403


def test_actividad_la_compu_solo_agrega(nube):
    puerto, _ = nube
    st, j, _ = _pedir(puerto, "POST", "/api/actividad",
                      b'{"tipo":"correo","texto":"Mand\\u00f3 un correo a juan.perez@gmail.com y llam\\u00f3 al 55 1234 5678"}',
                      extra={"Authorization": "Bearer " + TOKEN})
    assert st == 200 and j["n"] == 1
    assert _pedir(puerto, "POST", "/api/actividad", b'{"texto":"x"}', extra={"Authorization": "Bearer malo"})[0] == 401
    # con el token (la compu) no se puede LEER la actividad
    assert "actividad" not in _pedir(puerto, "POST", "/app/actividad", b"{}", extra={"Authorization": "Bearer " + TOKEN})[1]
    a = _entrar(puerto, IPHONE)
    st, j, _ = _pedir(puerto, "POST", "/app/actividad", b"{}", a)
    assert st == 200
    textos = " ".join(x["texto"] for x in j["actividad"])
    assert "juan.perez@gmail.com" not in textos and "j***@gmail.com" in textos
    assert "1234 5678" not in textos
    assert "Entró desde iPhone · Safari" in textos


def test_sesion_cae_sin_usarse_y_rota(tmp_path):
    db = tmp_path / "s.db"

    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS sesiones_app (h TEXT PRIMARY KEY, creada REAL, vence REAL)")
        SA.preparar(c)
        return c
    cand = threading.Lock()
    t, sid, nuevo = SA.nueva(con, cand, "disp-1234567890", IPHONE, "201.10.20.30")
    assert not nuevo                                     # el primero no es «nuevo»
    _, _, nuevo2 = SA.nueva(con, cand, "otro-1234567890", MAC, "201.10.20.31")
    assert nuevo2
    fila = SA.buscar(con, t)
    assert fila and fila["ip"] == "201.10.20.…" and SA.reauth_ok(fila)
    # 13 h después: la galleta cambia; la vieja sirve 2 minutos más y luego ya no
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ?, reauth = 0 WHERE sid = ?", (time.time() - 13 * 3600, sid))
    nueva = SA.tocar(con, cand, SA.buscar(con, t), "201.10.20.30")
    assert nueva and SA.buscar(con, nueva) and SA.buscar(con, t)
    assert not SA.reauth_ok(SA.buscar(con, nueva))
    # el cel ya usó la nueva: la anterior solo vale la gracia de 2 minutos
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 200, sid))
    assert SA.buscar(con, t) is None and SA.buscar(con, nueva)
    # 15 días sin usarla: fuera
    with con() as c:
        c.execute("UPDATE sesiones_app SET ultima = ? WHERE sid = ?", (time.time() - 15 * 86400, sid))
    assert SA.buscar(con, nueva) is None


@pytest.mark.parametrize("texto,no_debe", [
    ("correo a ana@x.com", "ana@x.com"), ("tel +52 55 1234 5678", "1234"), ("https://x.mx/pago?token=abc123", "abc123"),
    ("llave sk-ant-api03-AAAAAAAAAAAAAAAA", "AAAAAAAAAAAAAAAA"), ("tarjeta 4111 1111 1111 1111", "4111 1111"),
])
def test_tapar(texto, no_debe):
    assert no_debe not in SA.tapar(texto)


def test_descargar_mis_datos(nube):
    import io
    import zipfile
    puerto, _ = nube
    a = _entrar(puerto, IPHONE)
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=20)
    c.request("POST", "/app/datos/exportar", b"{}", {"X-Onix": "1", "Content-Type": "application/json",
                                                       "Cookie": f"onix_panel={a['onix_panel']}"})
    r = c.getresponse()
    datos = r.read()
    assert r.status == 200 and r.getheader("Content-Type") == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(datos))
    assert {"LEEME.txt", "sesiones.json", "actividad.json"} <= set(z.namelist())
    todo = b"".join(z.read(n) for n in z.namelist())
    assert TOKEN.encode() not in todo and CLAVE.encode() not in todo and a["onix_panel"].encode() not in todo
    # sin confirmar que eres tú, no
    _pedir(puerto, "POST", "/app/sesiones/no_fui_yo", b"{}", a)
    st, j, _ = _pedir(puerto, "POST", "/app/datos/exportar", b"{}", a)
    assert st == 403 and j["reauth"]
    st, j, _ = _pedir(puerto, "POST", "/app/cuenta/borrar", b"{}", a)
    assert st == 403 and j["reauth"]


def test_espera_larga_no_rota_y_la_galleta_perdida_no_saca(tmp_path):
    """Me sacó de la nada (2 dic 2026): la galleta rotaba en una espera larga que iOS cortaba y a los 2 min ya no
    servía la de antes."""
    db = tmp_path / "s.db"

    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS sesiones_app (h TEXT PRIMARY KEY, creada REAL, vence REAL)")
        SA.preparar(c)
        return c
    cand = threading.Lock()
    t, sid, _ = SA.nueva(con, cand, "disp-1234567890", IPHONE, "201.10.20.30")
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 13 * 3600, sid))
    assert SA.tocar(con, cand, SA.buscar(con, t), "201.10.20.30", rotar=False) is None   # en la espera no
    assert SA.buscar(con, t)["h"] == SA._h(t)
    perdida = SA.tocar(con, cand, SA.buscar(con, t), "201.10.20.30")                     # aquí sí, pero se pierde
    assert perdida
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 3 * 3600, sid))
    vieja = SA.buscar(con, t)                                                            # 3 h después sigue adentro
    assert vieja and vieja["_por_previa"]
    assert SA.tocar(con, cand, vieja, "201.10.20.30", rotar=False) is None
    otra = SA.tocar(con, cand, vieja, "201.10.20.30")                                    # y se le da otra nueva
    assert otra and otra != perdida and SA.buscar(con, perdida) is None
    assert SA.buscar(con, otra) and SA.buscar(con, t)                                    # ya llegó: la vieja, 2 min
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 200, sid))
    assert SA.buscar(con, t) is None and SA.buscar(con, otra)


def test_varias_peticiones_juntas_con_la_galleta_de_antes_no_se_pisan(tmp_path):
    """Al volver a la app salen varias peticiones a la vez con la galleta de antes: solo una da la nueva."""
    db = tmp_path / "s.db"

    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS sesiones_app (h TEXT PRIMARY KEY, creada REAL, vence REAL)")
        SA.preparar(c)
        return c
    cand = threading.Lock()
    t, sid, _ = SA.nueva(con, cand, "disp-1234567890", IPHONE, "201.10.20.30")
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 13 * 3600, sid))
    assert SA.tocar(con, cand, SA.buscar(con, t), "201.10.20.30")                        # la nueva, que se pierde
    with con() as c:
        c.execute("UPDATE sesiones_app SET rotada = ? WHERE sid = ?", (time.time() - 600, sid))
    a, b = SA.buscar(con, t), SA.buscar(con, t)                                           # dos que llegan juntas
    nueva = SA.tocar(con, cand, a, "201.10.20.30")
    assert nueva and SA.tocar(con, cand, b, "201.10.20.30") is None
    assert SA.buscar(con, nueva) and SA.buscar(con, t)
