"""Tu nube por Tor (docs/TOR.md, 5.99): si su dirección es un .onion, nube_segura le habla por el Tor de esta compu
(SOCKS5, el nombre lo resuelve Tor) y, sin Tor, no sale nada: nunca se cae sola a la ruta normal."""
import json
import socket
import struct
import threading

import pytest

from nucleo import nube_segura as NS
from nucleo import tor_local as TL

ONION = "a" * 56 + ".onion"


class SocksFalso:
    """Un Tor de mentiras en 127.0.0.1: contesta SOCKS5 y, si deja pasar, responde HTTP como si fuera la nube."""

    def __init__(self, respuesta=0, saludo=b"\x05\x00", corto=False, tipo=1):
        self.respuesta, self.saludo, self.pedidos, self.corto, self.tipo = respuesta, saludo, [], corto, tipo
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.puerto = self.srv.getsockname()[1]
        threading.Thread(target=self._atender, daemon=True).start()

    def _leer(self, c, n):
        d = b""
        while len(d) < n:
            t = c.recv(n - len(d))
            if not t:
                raise EOFError
            d += t
        return d

    def _atender(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            try:
                assert self._leer(c, 3) == b"\x05\x01\x00"
                c.sendall(self.saludo)
                if self.saludo != b"\x05\x00":
                    continue
                ver, cmd, _, tipo = self._leer(c, 4)
                assert (ver, cmd, tipo) == (5, 1, 3)                  # CONNECT por NOMBRE (lo resuelve Tor)
                nombre = self._leer(c, self._leer(c, 1)[0]).decode()
                puerto = struct.unpack(">H", self._leer(c, 2))[0]
                self.pedidos.append((nombre, puerto))
                if self.corto:                                        # el código y luego cierra
                    c.sendall(bytes([5, self.respuesta, 0, self.tipo]))
                    continue
                c.sendall(bytes([5, self.respuesta, 0, self.tipo]) + b"\x00" * 6)
                if self.respuesta:
                    continue
                pedido = b""
                while b"\r\n\r\n" not in pedido:
                    pedido += c.recv(4096)
                self.pedidos.append(pedido.decode())
                c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            except (AssertionError, EOFError, OSError):
                pass
            finally:
                c.close()

    def cerrar(self):
        self.srv.close()


def _puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_reconoce_solo_onion_v3():
    assert NS.es_onion(ONION) and NS.es_onion(ONION.upper())
    assert not NS.es_onion("abc.onion") and not NS.es_onion("a" * 56 + ".onion.com") and not NS.es_onion("")
    assert not NS.url_segura(f"http://{ONION}") and not NS.url_segura("http://abc.onion")   # eso lo decide abrir()
    assert NS.PUERTOS_TOR == (9057,)                                       # solo el Tor de Ónix (M3)


def test_le_habla_a_la_nube_por_tor_con_el_nombre(monkeypatch):
    tor = SocksFalso()
    monkeypatch.setenv("ONIX_TOR_SOCKS", f"{_puerto_libre()},{tor.puerto}")    # el primero no contesta: sigue
    try:
        with NS.abrir(f"http://{ONION}/api/pc?x=1", timeout=5) as r:
            assert r.status == 200 and r.read() == b"ok"
    finally:
        tor.cerrar()
    assert tor.pedidos[0] == (ONION, 80)
    assert f"Host: {ONION}" in tor.pedidos[1] and "GET /api/pc?x=1 " in tor.pedidos[1]


@pytest.mark.parametrize("codigo, dice", [(0xF4, "falta su llave"), (0xF5, "no sirve"), (0xF0, "no encontró"),
                                          (4, "no encontró tu nube")])
def test_lo_que_contesta_tor_se_dice_claro(monkeypatch, codigo, dice):
    tor = SocksFalso(respuesta=codigo)
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(tor.puerto))
    try:
        with pytest.raises(NS.TorApagado, match=dice):
            NS.abrir(f"http://{ONION}/api/pc", timeout=5)
    finally:
        tor.cerrar()


def test_sin_tor_no_sale_nada_ni_por_la_ruta_normal(monkeypatch):
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(_puerto_libre()))
    intentos = []
    real = NS._conectar
    monkeypatch.setattr(NS, "_conectar", lambda dir_, t=None: intentos.append(dir_) or real(dir_, t))
    with pytest.raises(NS.TorApagado, match="no está prendido"):
        NS.abrir(f"http://{ONION}/api/pc", timeout=2)
    assert intentos and all(h == "127.0.0.1" for h, _ in intentos)        # solo se buscó al Tor de esta compu


def test_un_puerto_que_no_es_tor_no_cuenta(monkeypatch):
    otro = SocksFalso(saludo=b"HT")                                        # algo que no habla SOCKS
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(otro.puerto))
    try:
        with pytest.raises(NS.TorApagado, match="no está prendido"):
            NS.abrir(f"http://{ONION}/", timeout=2)
    finally:
        otro.cerrar()


def test_un_onion_mal_escrito_no_se_intenta():
    with pytest.raises(RuntimeError, match="mal escrita"):
        NS.abrir("http://abc.onion/api/pc", timeout=2)


def test_el_tor_de_la_compu_es_solo_cliente(tmp_path):
    t = TL.torrc(tmp_path, 9057, dueno=4242)
    assert "SocksPort 127.0.0.1:9057 OnionTrafficOnly ExtendedErrors" in t and "SocksPolicy reject *" in t
    assert f"ClientOnionAuthDir {tmp_path / 'llaves'}" in t and "__OwningControllerProcess 4242" in t
    assert "HiddenService" not in t and "ORPort" not in t                # no publica nada ni hace de relay


def test_tor_solo_se_prende_si_la_nube_es_onion(monkeypatch):
    assert TL.nube_por_tor({"url": f"http://{ONION}"}) and not TL.nube_por_tor({"url": "https://alex.onixpin.com"})
    monkeypatch.setenv("ONIX_NUBE", "1")
    assert TL.arrancar(forzar=True) is False                               # la nube no habla con su propio .onion


def _conexion(tmp_path, **extra):
    ruta = tmp_path / "nube_conexion.json"
    ruta.write_text(json.dumps({"url": "https://alex.onixpin.com", "token": "t" * 42, **extra}))
    llaves = tmp_path / "llaves"
    llaves.mkdir()
    return ruta, llaves


def test_prender_y_apagar_tor_en_esta_compu(tmp_path):
    ruta, llaves = _conexion(tmp_path, url_tor=f"http://{ONION}")
    sin = tmp_path / "sin_config.json"
    ok, msj = TL.cambiar("prender", ruta, llaves, tor=lambda: "/usr/bin/tor", config=sin)
    assert not ok and "PRENDER_TOR" in msj                                 # sin su llave no
    (llaves / TL.LLAVE).write_text("x")
    assert TL.cambiar("prender", ruta, llaves, tor=lambda: None, config=sin) == (False, "Esta compu no tiene Tor: en la Mac, brew install tor")
    ok, _ = TL.cambiar("prender", ruta, llaves, tor=lambda: "/usr/bin/tor", config=sin)
    d = json.loads(ruta.read_text())
    assert ok and d["url"] == f"http://{ONION}" and d["url_normal"] == "https://alex.onixpin.com" and d["token"] == "t" * 42
    assert TL.cambiar("estado", ruta, llaves, tor=lambda: "/usr/bin/tor")[1] == "Va por Tor"
    ok, _ = TL.cambiar("apagar", ruta, llaves, tor=lambda: "/usr/bin/tor")
    assert ok and json.loads(ruta.read_text())["url"] == "https://alex.onixpin.com"


def test_sin_onion_no_se_puede_prender(tmp_path):
    ruta, llaves = _conexion(tmp_path)
    (llaves / TL.LLAVE).write_text("x")
    ok, msj = TL.cambiar("prender", ruta, llaves, tor=lambda: "/usr/bin/tor")
    assert not ok and "PRENDER_TOR" in msj and json.loads(ruta.read_text())["url"] == "https://alex.onixpin.com"


def test_la_llave_de_tor_es_secreta_para_el_asistente():
    from nucleo import jarvis as J
    from nucleo import permisos as P
    for orden in ("cat ~/.onix-tor/llaves/onix.auth_private", "cp /Users/alex/.onix-tor/llaves/x ~/Desktop"):
        assert P._SECRETO.search(orden), orden
        assert J._SECRETO_DURO.search(orden), orden
    assert not P._SECRETO.search("ls ~/proyectos/onix-toria")


@pytest.mark.parametrize("url", [f"https://{ONION}/api/pc", f"http://{ONION}./api/pc", f"http://x@{ONION}/api/pc",
                                 "http://abc.onion/", "https://abc.onion./"])
def test_un_onion_nunca_llega_al_dns(monkeypatch, url):
    """Revisión 5.99 (M1): https://<onion> y <onion>. (con punto final) se iban a urlopen o a getaddrinfo."""
    vistos = []

    def dns(*a, **k):
        vistos.append(a[0])
        raise AssertionError("un .onion llegó al DNS")
    monkeypatch.setattr(socket, "getaddrinfo", dns)
    with pytest.raises(RuntimeError):
        NS.abrir(url, timeout=2)
    assert vistos == []


def test_el_host_va_sin_usuario_y_con_su_puerto(monkeypatch):
    tor = SocksFalso()
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(tor.puerto))
    try:
        with NS.abrir(f"http://{ONION}:8080/x", timeout=5) as r:
            r.read()
    finally:
        tor.cerrar()
    assert tor.pedidos[0] == (ONION, 8080) and f"Host: {ONION}:8080" in tor.pedidos[1]


def test_el_codigo_de_tor_se_lee_aunque_cierre_luego(monkeypatch):
    tor = SocksFalso(respuesta=0xF4, corto=True)
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(tor.puerto))
    try:
        with pytest.raises(NS.TorApagado, match="falta su llave"):
            NS.abrir(f"http://{ONION}/", timeout=5)
    finally:
        tor.cerrar()


def test_una_respuesta_rara_de_tor_no_se_adivina(monkeypatch):
    tor = SocksFalso(tipo=9)
    monkeypatch.setenv("ONIX_TOR_SOCKS", str(tor.puerto))
    try:
        with pytest.raises(NS.TorApagado, match="raro"):
            NS.abrir(f"http://{ONION}/", timeout=5)
    finally:
        tor.cerrar()


def test_el_socks_de_onix_solo_sirve_para_onion(tmp_path):
    assert "OnionTrafficOnly" in TL.torrc(tmp_path, 9057)


def test_nube_conexion_se_escribe_solo_para_ti(tmp_path):
    import os
    import stat
    ruta = tmp_path / "nube_conexion.json"
    TL._escribir(ruta, {"url": "x", "token": "t"})
    if os.name == "posix":
        assert stat.S_IMODE(ruta.stat().st_mode) == 0o600


def test_no_se_prende_si_config_json_le_gana(tmp_path):
    """Revisión 5.99 (A2): config.json › nube.url le gana a nube_conexion.json en eventos, celular, Pin y MCP."""
    ruta, llaves = _conexion(tmp_path, url_tor=f"http://{ONION}")
    (llaves / TL.LLAVE).write_text("x")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"nube": {"url": "https://alex.onixpin.com", "token": "t"}}))
    ok, msj = TL.cambiar("prender", ruta, llaves, tor=lambda: "/usr/bin/tor", config=config)
    assert not ok and "nube.url" in msj and json.loads(ruta.read_text())["url"] == "https://alex.onixpin.com"


def test_el_onion_solo_deja_pasar_a_tus_compus_con_token():
    """Revisión 5.99 (M2): lo que llega por el .onion no tiene la confianza de tu red privada."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nube"))
    import servidor as S
    assert S.regla_onion("/api/latido", "Bearer abc")
    assert not S.regla_onion("/api/latido", "")
    assert not S.regla_onion("/api/latido", "Basic Z2FlbDp4")                # nada de la clave del panel
    for ruta in ("/entrar", "/vincular", "/pin/alta", "/atajo", "/mcp/xyz", "/descargar/mac.sh", "/entrar/entrega"):
        assert not S.regla_onion(ruta, "Bearer abc"), ruta
