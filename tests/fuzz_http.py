"""Fuzzing de los servidores HTTP de la nube (servidor.py, portal.py, walkie_hub.py) con datos de mentira.

Levanta cada servidor en 127.0.0.1 desde una copia temporal (con config falsa: nunca toca la de verdad), le manda
miles de peticiones malformadas a todas sus rutas, con y sin llave, y revisa que:
  - ninguna respuesta sea 500 ni se corte sin responder,
  - el servidor no deje trazas (Traceback) en su salida,
  - siga contestando al final (no se colgó).

    python tests/fuzz_http.py          # corto (unos segundos por servidor)
    python tests/fuzz_http.py --largo  # muchas más combinaciones
"""
import base64
import concurrent.futures as cf
import http.client
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TOKEN, CLAVE = "tok_fake_123", "clave_fake_456"


def _libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _rutas(fuente):
    """Las rutas que el código compara (ruta == "/x", startswith("/x"), u.path == ...)."""
    rutas = set(re.findall(r'["\'](/(?:app|api|cel|pin|entrar|vincular|salir|descargar|w|mcp|walkie|google|apple|'
                           r'spotify|cuenta|registro|verificar|dos-pasos|continuar|conectar|invitacion|comentario|'
                           r'privacidad|terminos|panel|salud|perfil|amigos|bandeja|audio|mandar|oido|borrar|quitar|'
                           r'aceptar|invitar|registrar)[A-Za-z0-9_\-/\.]*)["\']', fuente))
    return sorted(r for r in rutas if len(r) < 80) or ["/"]


CUERPOS = [b"", b"{", b"[]", b"null", b'"x"', b"1", b"{}", b'{"a":1}', b"\xff\xfe\x00", b'{"accion":null,"id":[1]}',
           b'{"id":"../../etc/passwd","nombre":"..\\\\..\\\\x","codigo":"\xc3\xb1","texto":"' + b"A" * 3000 + b'"}',
           "{\"t\":\"‮​﻿\"}".encode(), b"a=1&b=%00&c=%ff", b"\x00" * 64]
RUTAS_EXTRA = ["/", "/../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "/app/..%2f..%2fnube.json", "/api/%00",
               "/" + "a" * 4000, "/app/buzon/../../nube.json", "/app/buzon/%2e%2e%2fnube.json"]


def _auths(nombre):
    base = {"ninguna": {}, "rara": {"Authorization": "Bearer ñé", "X-Onix-Token": "ñ"},
            "basura": {"Authorization": "Basic %%%", "Cookie": "onix_panel=ñ; onix_portal=x"}}
    if nombre == "servidor":
        base["token"] = {"Authorization": "Bearer " + TOKEN}
        base["panel"] = {"Authorization": "Basic " + base64.b64encode(f"x:{CLAVE}".encode()).decode(), "X-Onix": "1",
                         "Origin": "http://127.0.0.1"}
    return base


def _una(puerto, metodo, ruta, cab, cuerpo, largo_raro=None):
    try:
        c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=30)
        c.putrequest(metodo, ruta, skip_accept_encoding=True, skip_host=random.random() < 0.1)
        for k, v in cab.items():
            c.putheader(k, v.encode("utf-8"))
        if metodo in ("POST", "PUT"):
            c.putheader("Content-Type", random.choice(["application/json", "text/plain", "application/x-www-form-urlencoded"]))
            c.putheader("Content-Length", largo_raro if largo_raro is not None else str(len(cuerpo)))
        if random.random() < 0.05:
            c.putheader("X-Repetida", "1")
            c.putheader("X-Repetida", "2")
        c.endheaders(cuerpo if metodo in ("POST", "PUT") and largo_raro is None else None)
        r = c.getresponse()
        r.read(4096)
        return r.status
    except (ConnectionResetError, BrokenPipeError, http.client.RemoteDisconnected) as e:
        # cerrar la conexión ante un Content-Length basura está bien (se responde 400 y se cierra); con cuerpo normal no
        return "corte" if largo_raro is None else 400
    except socket.timeout:
        return "colgado"
    except Exception as e:
        return "exc " + e.__class__.__name__


def _arrancar(nombre, copia, puerto):
    env = {**os.environ, "ONIX_HOST": "127.0.0.1", "ONIX_TOKEN": TOKEN, "ONIX_CLAVE_PANEL": CLAVE,
           "ONIX_PUERTO": str(puerto), "ONIX_DB": str(copia / "prueba.db"), "PYTHONUNBUFFERED": "1",
           "HOME": str(copia / "casa"), "ONIX_PORTAL_PUERTO": str(puerto), "ONIX_WALKIE_PUERTO": str(puerto),
           "ONIX_BASE": str(copia / "base"), "ONIX_WALKIE_DIR": str(copia / "walkie"),
           "ONIX_PUENTE_PUERTO": str(_libre()), "ONIX_BIBLIOTECA_PUERTO": str(_libre())}
    (copia / "casa").mkdir(exist_ok=True)
    log = open(copia / f"{nombre}.log", "wb")
    p = subprocess.Popen([sys.executable, "-I", str(copia / "nube" / f"{nombre}.py")], cwd=copia / "nube", env=env,
                         stdout=log, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
            return p
        except OSError:
            time.sleep(0.1)
            if p.poll() is not None:
                break
    p.kill()
    raise RuntimeError(f"{nombre} no arrancó:\n" + (copia / f"{nombre}.log").read_text(errors="ignore")[-2000:])


def fuzz(nombre, largo=False):
    tmp = Path(tempfile.mkdtemp(prefix="onix_fuzz_"))
    try:
        shutil.copytree(RAIZ / "nube", tmp / "nube", ignore=shutil.ignore_patterns(
            "nube.json", "*.db", "*.db-*", "secretos", "__pycache__", "clientes.json"))
        shutil.copytree(RAIZ / "nucleo", tmp / "nucleo", ignore=shutil.ignore_patterns("__pycache__"))
        puerto = _libre()
        # portal.py y walkie_hub.py leen su puerto de constantes: si no aceptan el de entorno, se salta
        fuente = (tmp / "nube" / f"{nombre}.py").read_text(encoding="utf-8")
        proc = _arrancar(nombre, tmp, puerto)
        rutas = _rutas(fuente) + RUTAS_EXTRA
        trabajos = []
        for ruta in rutas:
            for an, cab in _auths(nombre).items():
                trabajos.append(("GET", ruta + random.choice(["", "?id=..%2F..%2Fx&n=%00&q=" + "z" * 300]), cab, b"", None))
                for c in (CUERPOS if largo else random.sample(CUERPOS, 4)):
                    trabajos.append(("POST", ruta, cab, c, None))
                trabajos.append(("POST", ruta, cab, b"{}", random.choice(["abc", "-5", "99999999999999999999", "1 2"])))
                if largo:
                    trabajos.append(("PUT", ruta, cab, b"{}", None))
                    trabajos.append(("DELETE", ruta, cab, b"", None))
        random.shuffle(trabajos)
        with cf.ThreadPoolExecutor(16) as ex:
            res = list(ex.map(lambda t: (t, _una(puerto, *t)), trabajos))
        vivo = _una(puerto, "GET", "/", {}, b"")
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        salida = (tmp / f"{nombre}.log").read_text(errors="ignore")
        # 501 = método que el servidor no maneja (PUT/DELETE): es la respuesta estándar, no una falla.
        # 502/503/504 = la compu de atrás no está (en la prueba no hay ninguna) o el tope de conexiones.
        malas = [(t[0], t[1][:60], t[3][:20], t[4], s) for t, s in res
                 if not isinstance(s, int) or (s >= 500 and s not in (502, 503, 504) and not (s == 501 and t[0] in ("PUT", "DELETE")))]
        trazas = salida.count("Traceback")
        return {"servidor": nombre, "peticiones": len(res), "malas": malas[:15], "n_malas": len(malas), "trazas": trazas,
                "vivo": isinstance(vivo, int), "muestra_traza": salida[salida.find("Traceback"):][:1500] if trazas else ""}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_fuzz_corto():
    for nombre in ("servidor", "portal", "walkie_hub"):
        r = fuzz(nombre)
        assert r["vivo"], r
        assert r["n_malas"] == 0, r
        assert r["trazas"] == 0, r


if __name__ == "__main__":
    largo = "--largo" in sys.argv
    mal = False
    for nombre in ("servidor", "portal", "walkie_hub"):
        r = fuzz(nombre, largo)
        print(f"{nombre}: {r['peticiones']} peticiones, {r['n_malas']} malas, {r['trazas']} trazas, vivo={r['vivo']}")
        for m in r["malas"]:
            print("   ", m)
        if r["muestra_traza"]:
            print(r["muestra_traza"])
        mal = mal or r["n_malas"] or r["trazas"] or not r["vivo"]
    sys.exit(1 if mal else 0)
