"""Compus por plan (nube/servidor.py): Estudiante 2 y Pro 4. Sin lugar no sale código ni se acepta uno; el instalador con
el código adentro se baja una sola vez (después sale el que pregunta el código) y el código sirve una sola vez."""
import http.client
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
TOKEN, CLAVE = "t" * 32, "clave-de-prueba-12"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture(scope="module")
def nube():
    tmp = Path(tempfile.mkdtemp(prefix="onix_compus_plan_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "casa").mkdir()
    # la Ónix de un cliente con plan Estudiante (lo que su portal le dijo, guardado en plan.json)
    (tmp / "plan.json").write_text(json.dumps({"estado": "activa", "plan": "estudiante", "nombre": "Estudiante",
                                               "compus": 2, "limitada": False, "t": time.time()}))
    puerto = _libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": TOKEN, "ONIX_CLAVE_PANEL": CLAVE,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"),
           "PYTHONUNBUFFERED": "1", "ONIX_PUENTE_PUERTO": str(_libre()), "ONIX_BIBLIOTECA_PUERTO": str(_libre()),
           "ONIX_LLAVE_GAMZ": "sk-ant-api-de-prueba"}
    env.pop("ONIX_NUBE", None)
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
    try:
        j = json.loads(datos or b"{}")
    except ValueError:
        j = {}
    return r.status, j, nuevas, datos


def _entrar(puerto):
    st, _, nuevas, _ = _pedir(puerto, "POST", "/entrar", f"clave={CLAVE}".encode(), None,
                              {"Content-Type": "application/x-www-form-urlencoded", "User-Agent": IPHONE})
    assert st == 303, st
    return {"onix_panel": nuevas["onix_panel"], "onix_disp": nuevas.get("onix_disp")}


def _compus(tmp, ids, quitadas=()):
    with sqlite3.connect(tmp / "p.db") as db:
        db.execute("DELETE FROM compus")
        for i in ids:
            db.execute("INSERT INTO compus VALUES (?, ?, ?)", (i, time.time(), json.dumps({"equipo": i})))
        db.execute("INSERT OR REPLACE INTO compartido VALUES ('compus_conf', ?, ?)",
                   (time.time(), json.dumps({"quitadas": {q: time.time() for q in quitadas}})))


def test_estudiante_no_pasa_de_dos_compus(nube):
    puerto, tmp = nube
    a = _entrar(puerto)
    _compus(tmp, ["a1b2c3d4e5", "f6a7b8c9d0"])
    st, j, _, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    assert st == 403 and j.get("lleno") and "incluye 2 compus y ya tienes 2" in j["error"]
    # quitas una en Tus compus: ya hay lugar
    _compus(tmp, ["a1b2c3d4e5", "f6a7b8c9d0"], quitadas=["f6a7b8c9d0"])
    st, j, _, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    assert st == 200 and j["codigo"]


def test_el_codigo_no_entra_si_el_plan_esta_lleno_y_sirve_una_vez(nube):
    puerto, tmp = nube
    a = _entrar(puerto)
    _compus(tmp, ["a1b2c3d4e5"])
    st, j, _, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    codigo = j["codigo"].replace(" ", "")
    # mientras, otra compu ocupó el segundo lugar: el código ya no deja entrar a una tercera
    _compus(tmp, ["a1b2c3d4e5", "b1b2b3b4b5"])
    st, j, _, _ = _pedir(puerto, "POST", "/vincular", json.dumps({"codigo": codigo, "compu_id": "c1c2c3c4c5"}).encode())
    assert st == 403 and "incluye 2 compus" in j["error"]
    # una de las que ya están (volver a instalar) sí puede
    _compus(tmp, ["a1b2c3d4e5"])
    st, j, _, _ = _pedir(puerto, "POST", "/app/vincular", b"{}", a)
    codigo = j["codigo"].replace(" ", "")
    st, j, _, _ = _pedir(puerto, "POST", "/vincular", json.dumps({"codigo": codigo, "compu_id": "a1b2c3d4e5"}).encode())
    assert st == 200 and j["ok"] and j["token"]
    # el mismo código otra vez: ya no
    st, j, _, _ = _pedir(puerto, "POST", "/vincular", json.dumps({"codigo": codigo, "compu_id": "a1b2c3d4e5"}).encode())
    assert st == 403


def test_el_instalador_con_codigo_se_baja_una_sola_vez(nube):
    puerto, tmp = nube
    a = _entrar(puerto)
    _compus(tmp, [])
    st, j, _, _ = _pedir(puerto, "POST", "/app/vincular", b'{"instalador": true}', a)
    ruta, codigo = j["instalador_mac"], j["codigo"].replace(" ", "")

    def trae_codigo(ip):
        st, _, _, datos = _pedir(puerto, "GET", ruta, extra={"X-Forwarded-For": ip})
        assert st == 200
        z = zipfile.ZipFile(io.BytesIO(datos))
        return any(codigo in z.read(n).decode("utf-8", "ignore") for n in z.namelist())

    assert trae_codigo("200.1.1.1")                 # la primera descarga: ya viene conectado a tu cuenta
    assert trae_codigo("200.1.1.1")                 # el navegador reintenta desde el mismo lugar: también
    assert not trae_codigo("201.2.2.2")             # alguien más con el mismo link: el instalador pregunta el código
