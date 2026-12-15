"""La nube de Alex ya no escucha en todas las direcciones: servidor.py y el puente de pin.py abren 127.0.0.1 y la IP
privada (Tailscale; aquí se simula con 127.0.1.5), y una conexión a otra dirección (127.0.1.6, «internet») no llega.
ONIX_ESCUCHAR=todas regresa al 0.0.0.0 de antes; ONIX_HOST fijo (los clientes) se respeta."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
PRIVADA, AJENA = "127.0.1.5", "127.0.1.6"     # (127.0.0.2 y .3 son los relevos del túnel)
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="127.0.0.x extra solo en Linux")


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _llega(ip, puerto, espera=0.5):
    try:
        socket.create_connection((ip, puerto), timeout=espera).close()
        return True
    except OSError:
        return False


def _esperar(ip, puerto, segundos=10):
    fin = time.time() + segundos
    while time.time() < fin:
        if _llega(ip, puerto):
            return True
        time.sleep(0.1)
    return False


def _servidor(env_extra):
    tmp = Path(tempfile.mkdtemp(prefix="onix_red_"))
    shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
        "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
    puerto = _libre()
    (tmp / "casa").mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("ONIX_HOST", "ONIX_ESCUCHAR", "ONIX_IP_PRIVADA")}
    env.update({"ONIX_TOKEN": "t" * 24, "ONIX_CLAVE_PANEL": "c" * 12, "ONIX_PUERTO": str(puerto),
                "ONIX_DB": str(tmp / "p.db"), "HOME": str(tmp / "casa"), "PYTHONUNBUFFERED": "1",
                "ONIX_IP_PRIVADA": PRIVADA, **env_extra})
    log = open(tmp / "s.log", "wb")
    p = subprocess.Popen([sys.executable, str(tmp / "nube" / "servidor.py")], cwd=tmp / "nube", env=env,
                         stdout=log, stderr=subprocess.STDOUT)
    return p, puerto, tmp


@pytest.mark.parametrize("extra,esperado", [
    ({}, {"127.0.0.1": True, PRIVADA: True, AJENA: False}),                                 # Alex: privado
    ({"ONIX_ESCUCHAR": "todas"}, {"127.0.0.1": True, PRIVADA: True, AJENA: True}),          # regresar a como estaba
    ({"ONIX_HOST": "127.0.0.1"}, {"127.0.0.1": True, PRIVADA: False, AJENA: False}),        # un cliente
])
def test_servidor_escucha_donde_debe(extra, esperado):
    p, puerto, tmp = _servidor(extra)
    try:
        assert _esperar("127.0.0.1", puerto), (tmp / "s.log").read_text(errors="ignore")[-1500:]
        if esperado[PRIVADA]:
            assert _esperar(PRIVADA, puerto, 5)
        time.sleep(0.3)
        for ip, debe in esperado.items():
            assert _llega(ip, puerto) is debe, (ip, debe)
    finally:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)


def test_la_ip_privada_se_abre_cuando_aparece():
    """Tailscale tarda al reiniciar el servidor: primero no hay IP, luego sí, y se abre sola sin tumbar nada."""
    sys.path.insert(0, str(RAIZ / "nube"))
    import escuchar as ES
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    puerto = _libre()
    respuestas = iter([None, None, PRIVADA])
    abiertos = ES.en_red_privada(lambda ip: ThreadingHTTPServer((ip, puerto), BaseHTTPRequestHandler), "prueba",
                                 buscar=lambda: next(respuestas, PRIVADA), espera=0.2)
    assert _esperar(PRIVADA, puerto, 5)
    assert PRIVADA in abiertos
    assert not _llega(AJENA, puerto)


def test_principal_y_variables(monkeypatch):
    sys.path.insert(0, str(RAIZ / "nube"))
    import escuchar as ES
    for k in ("ONIX_HOST", "ONIX_ESCUCHAR"):
        monkeypatch.delenv(k, raising=False)
    assert ES.principal() == "127.0.0.1" and ES.hace_falta_privada()
    monkeypatch.setenv("ONIX_ESCUCHAR", "todas")
    assert ES.principal() == "0.0.0.0" and not ES.hace_falta_privada()
    monkeypatch.delenv("ONIX_ESCUCHAR")
    monkeypatch.setenv("ONIX_HOST", "127.0.0.1")
    assert ES.principal() == "127.0.0.1" and not ES.hace_falta_privada()
    assert ES._de_tailscale("3: tailscale0    inet 100.64.0.10/32 scope global") == "100.64.0.10"
    assert ES._de_tailscale("inet 10.0.0.5/24") is None


PUENTE = textwrap.dedent("""
    import json, os, socket, sys, threading, time, secrets
    sys.path.insert(0, sys.argv[1])
    from nucleo import pin as P, tts as TTS, pin_nube as PN
    TTS.preparar = lambda *a, **k: None
    P.PuentePin._bucle_walkie = lambda self: None
    P.PuentePin._pc_por_tailscale = lambda self: None
    P.PuentePin._compus = lambda self: []
    P.PuentePin._tunel_en_la_nube = lambda self, m, h: None
    from unittest import mock
    puente = P.PuentePin(mock.MagicMock(), {"pin": {"activo": True, "token": secrets.token_urlsafe(18)}, "nombre": "Ó", "usuario": "G"})
    threading.Thread(target=puente.run, daemon=True).start()
    puerto = int(os.environ["ONIX_PUENTE_PUERTO"])
    def llega(ip):
        try:
            socket.create_connection((ip, puerto), timeout=0.5).close(); return True
        except OSError:
            return False
    fin = time.time() + 6
    while time.time() < fin and not (llega("127.0.0.1") and llega(sys.argv[2])):
        time.sleep(0.2)
    time.sleep(0.3)
    print(json.dumps({ip: llega(ip) for ip in ("127.0.0.1", sys.argv[2], sys.argv[3])}))
    os._exit(0)
""")


@pytest.mark.parametrize("extra,esperado", [
    ({}, {"127.0.0.1": True, PRIVADA: True, AJENA: False}),
    ({"ONIX_PUENTE_HOST": "127.0.0.1"}, {"127.0.0.1": True, PRIVADA: False, AJENA: False}),
    ({"ONIX_ESCUCHAR": "todas"}, {"127.0.0.1": True, PRIVADA: True, AJENA: True}),
])
def test_puente_de_la_nube_escucha_donde_debe(extra, esperado, tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("ONIX_PUENTE_HOST", "ONIX_ESCUCHAR")}
    env.update({"HOME": str(tmp_path), "ONIX_NUBE": "1", "ONIX_PUENTE_PUERTO": str(_libre()),
                "ONIX_IP_PRIVADA": PRIVADA, **extra})
    r = subprocess.run([sys.executable, "-c", PUENTE, str(RAIZ), PRIVADA, AJENA], env=env, capture_output=True,
                       text=True, timeout=60, cwd=str(tmp_path))
    salida = [ln for ln in r.stdout.splitlines() if ln.startswith("{")]
    assert salida, r.stdout[-800:] + r.stderr[-1500:]
    assert json.loads(salida[-1]) == esperado
