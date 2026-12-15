"""Que la cuenta no se preste: un dispositivo nuevo en la Ónix de un cliente se confirma con un código al correo, y
cada plan deja tener la app abierta en cierto número de dispositivos (para entrar en otro, cierras uno)."""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from test_sesiones_app import _pedir, _entrar, _libre, IPHONE, MAC, TOKEN, CLAVE  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
import seguridad_app as SA  # noqa: E402

WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"


def _base(tmp_path):
    db = tmp_path / "s.db"

    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS sesiones_app (h TEXT PRIMARY KEY, creada REAL, vence REAL)")
        SA.preparar(c)
        return c
    return con, threading.Lock()


def test_el_codigo_confirma_el_dispositivo_nuevo(tmp_path):
    con, cand = _base(tmp_path)
    _, s1, _ = SA.nueva(con, cand, "disp-iphone-0001", IPHONE, "201.1.1.1", verificar=True)
    assert not SA.por_sid(con, s1)["pendiente"]                 # el primero de la cuenta no pide código
    _, s2, nuevo = SA.nueva(con, cand, "disp-mac-000002", MAC, "201.1.1.2", verificar=True)
    f = SA.por_sid(con, s2)
    assert nuevo and f["pendiente"] and not f["cod_ok"]
    assert SA.activar(con, cand, s2) == "falta_codigo"
    assert SA.contar_activos(con) == 1                          # el pendiente no cuenta
    codigo, _ = SA.nuevo_codigo(con, cand, s2)
    assert len(codigo) == 6 and codigo not in str(SA.por_sid(con, s2))   # en la base solo su huella
    assert SA.nuevo_codigo(con, cand, s2)[0] == ""              # otro hasta dentro de un minuto
    malo = "000000" if codigo != "000000" else "111111"
    assert SA.revisar_codigo(con, cand, s2, malo) == "mal"
    assert SA.revisar_codigo(con, cand, s2, codigo) == "ok"
    assert SA.activar(con, cand, s2) == "ok" and not SA.por_sid(con, s2)["pendiente"]
    # ya es conocido: la próxima vez que entre desde ahí, sin código
    _, s3, nuevo3 = SA.nueva(con, cand, "disp-mac-000002", MAC, "201.1.1.2", verificar=True)
    assert not nuevo3 and not SA.por_sid(con, s3)["pendiente"]


def test_cinco_intentos_y_el_codigo_se_cae(tmp_path):
    con, cand = _base(tmp_path)
    SA.nueva(con, cand, "disp-iphone-0001", IPHONE, verificar=True)
    _, s2, _ = SA.nueva(con, cand, "disp-otro-00002", MAC, verificar=True)
    codigo, _ = SA.nuevo_codigo(con, cand, s2)
    malo = "000000" if codigo != "000000" else "111111"
    r = [SA.revisar_codigo(con, cand, s2, malo) for _ in range(5)]
    assert r[-1] == "intentos" and SA.revisar_codigo(con, cand, s2, codigo) == "vencido"   # ya ni el bueno sirve
    with con() as c:                                            # 15 minutos después, tampoco
        c.execute("UPDATE sesiones_app SET cod_mandado = 0 WHERE sid = ?", (s2,))
    codigo, _ = SA.nuevo_codigo(con, cand, s2)
    with con() as c:
        c.execute("UPDATE sesiones_app SET cod_vence = ? WHERE sid = ?", (time.time() - 1, s2))
    assert SA.revisar_codigo(con, cand, s2, codigo) == "vencido"


def test_tope_lleno_cierras_uno_para_entrar(tmp_path):
    con, cand = _base(tmp_path)
    _, a, _ = SA.nueva(con, cand, "disp-iphone-0001", IPHONE, tope=2)
    _, b, _ = SA.nueva(con, cand, "disp-mac-000002", MAC, tope=2)
    _, c3, _ = SA.nueva(con, cand, "disp-win-000003", WINDOWS, tope=2)
    f = SA.por_sid(con, c3)
    assert f["pendiente"] and f["cod_ok"]                       # sin código que pedir, pero no cabe
    assert SA.activar(con, cand, c3, 2) == "lleno"
    lista = SA.dispositivos_activos(con, c3)
    assert {x["id"] for x in lista} == {a, b}
    assert SA.cerrar_dispositivo(con, cand, c3, c3) == 0        # a sí mismo no
    assert SA.cerrar_dispositivo(con, cand, b, c3) == 1
    assert SA.activar(con, cand, c3, 2) == "ok" and SA.por_sid(con, b) is None
    # el mismo dispositivo con dos sesiones cuenta una vez
    SA.nueva(con, cand, "disp-iphone-0001", IPHONE, tope=2)
    assert SA.contar_activos(con) == 2


@pytest.fixture(scope="module")
def nube_cliente():
    tmp = Path(tempfile.mkdtemp(prefix="onix_disp_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp / "casa").mkdir()
    puerto = _libre()
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": TOKEN, "ONIX_CLAVE_PANEL": CLAVE,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"),
           "PYTHONUNBUFFERED": "1", "ONIX_PUENTE_PUERTO": str(_libre()), "ONIX_BIBLIOTECA_PUERTO": str(_libre()),
           "ONIX_VERIFICAR_DISPOSITIVOS": "1", "ONIX_TOPE_DISPOSITIVOS": "2"}
    log = open(tmp / "s.salida", "wb")
    p = subprocess.Popen([sys.executable, "-I", str(tmp / "nube" / "servidor.py")], cwd=tmp / "nube", env=env,
                         stdout=log, stderr=subprocess.STDOUT)
    import socket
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


def _codigo_ok(tmp, galletas, puerto):
    """(El correo no sale en la prueba.) Se marca el código como puesto, como si lo hubiera escrito."""
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", galletas)
    with sqlite3.connect(tmp / "p.db") as c:
        c.execute("UPDATE sesiones_app SET cod_ok = 1 WHERE pendiente = 1")


def test_la_nube_solo_deja_confirmar(nube_cliente):
    puerto, tmp = nube_cliente
    cel = _entrar(puerto, IPHONE)                                # el primero: entra directo
    assert _pedir(puerto, "POST", "/app/sesiones", b"{}", cel)[0] == 200
    mac = _entrar(puerto, MAC)                                   # uno nuevo: nada de tus datos sin el código
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", mac)
    assert st == 403 and j["verificar_dispositivo"]
    st, j, _ = _pedir(puerto, "GET", "/api/datos?dias=1", b"", mac)
    assert st == 403 and j["verificar_dispositivo"]
    st, _, _ = _pedir(puerto, "GET", "/", b"", mac)              # la app sí abre (para enseñar la pantalla)
    assert st == 200
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", b'{"accion":"estado"}', mac)
    assert st == 200 and j["pendiente"] and not j["codigo_ok"] and j.get("error")   # (sin portal, el correo no sale)
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", b'{"accion":"verificar","codigo":"123456"}', mac)
    assert st == 400
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", b'{"accion":"cerrar","id":"x"}', mac)
    assert st == 403                                             # sin código no cierra nada de nadie
    # en tu cel se ve como «sin confirmar»
    st, j, _ = _pedir(puerto, "POST", "/app/sesiones", b"{}", cel)
    assert any(s["sin_confirmar"] for s in j["sesiones"])
    _codigo_ok(tmp, mac, puerto)
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", b'{"accion":"estado"}', mac)
    assert j["pendiente"] is False
    assert _pedir(puerto, "POST", "/app/sesiones", b"{}", mac)[0] == 200
    # tope 2: la PC de alguien más no cabe; para entrar tendría que cerrar uno de los tuyos
    pc = _entrar(puerto, WINDOWS)
    _codigo_ok(tmp, pc, puerto)
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", b'{"accion":"estado"}', pc)
    assert j["lleno"] and j["tope"] == 2 and len(j["dispositivos"]) == 2
    mac_sid = next(x["id"] for x in j["dispositivos"] if "Mac" in x["nombre"])
    st, j, _ = _pedir(puerto, "POST", "/app/dispositivo", ('{"accion":"cerrar","id":"%s"}' % mac_sid).encode(), pc)
    assert st == 200 and j["pendiente"] is False and j["cerradas"] == 1
    assert _pedir(puerto, "POST", "/app/sesiones", b"{}", pc)[0] == 200
    assert _pedir(puerto, "POST", "/app/sesiones", b"{}", mac)[0] in (401, 200) and \
        "sesiones" not in _pedir(puerto, "POST", "/app/sesiones", b"{}", mac)[1]   # la Mac quedó fuera
