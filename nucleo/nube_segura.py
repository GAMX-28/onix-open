"""Hablarle a tu nube (o a tu PC) por http sin que una llave salga sin cifrar.

Por http solo se le habla a una IP de Tailscale (100.64.0.0/10 o fd7a:115c:a1e0::/48) o a esta misma máquina. Un nombre
(«onix-nube») se busca primero y solo se sigue si TODAS sus IPs son de Tailscale: con Tailscale caído, en Windows un
nombre corto lo puede «contestar» cualquiera de tu Wi-Fi (LLMNR, NetBIOS, mDNS).

Y aunque la IP sea de Tailscale: ya conectado, ANTES de mandar nada, se revisa la dirección de ESTA máquina en esa
conexión. Con Tailscale apagado, Windows manda lo de 100.x por el módem de tu casa, sin cifrar, desde tu IP de siempre
(192.168.x): ahí se cierra la conexión y no sale nada, ni la llave. https va como siempre (lo protege su certificado).

Lo usa todo lo que manda la llave de la nube (o la de la casa) por http: el latido y los eventos, lo compartido, el
Walkie, el túnel del Pin, el MCP, vincular.py y lo que la nube le pasa a tu PC. Solo librería estándar.

Por Tor (docs/TOR.md, 5.99): si la dirección de tu nube es un .onion (http://<56 letras>.onion), se le habla por el
Tor de Ónix en esta compu (SOCKS5 en 127.0.0.1:9057, solo para .onion) y el nombre lo resuelve Tor, nunca esta compu:
cualquier dirección que termine en .onion (con o sin punto final, con cualquier esquema) va por Tor o no va. El .onion
ya va cifrado de punta a punta y la dirección es la llave de la nube, así que no hace falta https. Sin Tor prendido no
sale nada (TorApagado): nunca se cae sola a la ruta normal.
"""
import http.client
import ipaddress
import os
import re
import socket
import struct
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse, urlunparse

TAILSCALE = (ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48"))


class SalidaInsegura(ConnectionError):
    """La conexión iba a salir sin cifrar (Tailscale apagado en esta máquina): se cerró antes de mandar nada."""


class TorApagado(ConnectionError):
    """La nube es un .onion y no hay Tor en esta compu (o Tor no llegó): no salió nada, ni por la ruta normal."""


class _NoEsTor(TorApagado):
    """En ese puerto hay algo, pero no contestó como Tor."""


_ONION = re.compile(r"^[a-z2-7]{56}\.onion$")
# solo el Tor de Ónix (nucleo/tor_local.py): el del sistema (9050) o el de Tor Browser (9150) no traen la llave de tu
# nube, y cualquier otro programa en esos puertos recibiría el token (revisión 5.99, M3)
PUERTOS_TOR = (9057,)
ESPERA_TOR_NUEVO = 6.0                       # segundos que se le espera al Tor de Ónix recién prendido a que abra su puerto
# lo que contesta Tor con ExtendedErrors (tor-spec, SOCKS) y lo de siempre de SOCKS5, dicho para una persona
_POR_QUE = {1: "Tor falló", 2: "Tor no lo permite", 3: "Tor no tiene red", 4: "Tor no encontró tu nube",
            5: "tu nube no contestó por Tor", 6: "Tor tardó demasiado",
            0xF0: "Tor no encontró la dirección de tu nube (¿está prendida?)",
            0xF1: "Tor no pudo leer la información de tu nube (descriptor inválido)", 0xF2: "Tor no pudo presentarse con tu nube",
            0xF3: "Tor no pudo encontrarse con tu nube", 0xF4: "a esta compu le falta su llave de Tor para tu nube",
            0xF5: "la llave de Tor de esta compu no sirve para tu nube (¿la quitaron?)",
            0xF6: "la dirección .onion está mal escrita", 0xF7: "tu nube tardó en contestar por Tor"}


def es_onion(host):
    """¿Es una dirección .onion v3 (56 letras)? Las viejas de 16 ya no existen en Tor."""
    return bool(_ONION.match(str(host or "").lower()))


def parece_onion(host):
    """¿Termina en .onion (bien escrita o no, con punto final o no)? Esas nunca se buscan fuera de Tor."""
    return str(host or "").lower().rstrip(".").endswith(".onion") or str(host or "").lower().rstrip(".") == "onion"


def puertos_tor():
    """Dónde buscar el SOCKS de Tor: el de Ónix, o ONIX_TOR_SOCKS («9057» o «9057,9999», para las pruebas)."""
    p = [x for x in (os.environ.get("ONIX_TOR_SOCKS") or "").replace(" ", "").split(",") if x.isdigit()]
    return tuple(int(x) for x in p) or PUERTOS_TOR


def _leer(sock, n):
    datos = b""
    while len(datos) < n:
        trozo = sock.recv(n - len(datos))
        if not trozo:
            raise TorApagado("Tor cerró la conexión a medio camino")
        datos += trozo
    return datos


def _socks5(sock, host, puerto):
    """CONNECT de SOCKS5 sin usuario, con el NOMBRE (lo resuelve Tor, nunca esta compu)."""
    try:
        sock.sendall(b"\x05\x01\x00")
        saludo = _leer(sock, 2)
    except (OSError, TorApagado):
        raise _NoEsTor("En ese puerto no contestó Tor")
    if saludo != b"\x05\x00":
        raise _NoEsTor("En ese puerto no contestó Tor")
    nombre = host.encode("ascii")
    sock.sendall(b"\x05\x01\x00\x03" + bytes([len(nombre)]) + nombre + struct.pack(">H", puerto))
    ver, rep, _, tipo = _leer(sock, 4)
    if ver != 5:
        raise TorApagado("Tor contestó algo raro")
    if rep != 0:                                  # el código va primero: si Tor cierra después, igual se sabe qué pasó
        raise TorApagado(_POR_QUE.get(rep, f"Tor no pudo llegar a tu nube (código {rep})"))
    if tipo not in (1, 3, 4):
        raise TorApagado("Tor contestó algo raro")
    _leer(sock, {1: 4, 4: 16}.get(tipo) or _leer(sock, 1)[0])
    _leer(sock, 2)


def por_tor(host, puerto, timeout=10):
    """Un socket ya conectado a host:puerto a través del Tor de esta compu. Prueba los puertos de puertos_tor() y usa
    el primero que contesta como Tor. Si ninguno, TorApagado: no se intenta por ningún otro lado."""
    if not es_onion(host):
        raise RuntimeError("Por Tor solo se le habla a un .onion")
    fin = time.monotonic() + ESPERA_TOR_NUEVO
    while True:
        for p in puertos_tor():
            try:
                sock = _conectar(("127.0.0.1", p), timeout)
            except OSError:
                continue
            try:
                _socks5(sock, host, int(puerto))
                return sock
            except _NoEsTor:
                sock.close()
                continue
            except TorApagado:
                sock.close()
                raise
            except Exception:
                sock.close()
                raise
        # ningún puerto contestó. Si el Tor de Ónix se acaba de prender, su puerto todavía no abre: se le espera
        # tantito en vez de decir que está apagado (pasaba en cada arranque). Nunca se sale por otro lado
        if time.monotonic() >= fin or not _tor_recien_prendido():
            break
        time.sleep(0.3)
    raise TorApagado("Tor no está prendido en esta compu: no mandé nada (tu nube va por Tor)")


def _tor_recien_prendido():
    try:
        from nucleo import tor_local as TL
        return TL.recien_prendido()
    except Exception:
        return False


def _ip(x):
    try:
        a = ipaddress.ip_address(str(x or "").split("%")[0])
    except ValueError:
        return None
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return a


def es_tailscale(a):
    """¿Esta IP es de Tailscale? (no cuenta la misma máquina)"""
    a = a if isinstance(a, (ipaddress.IPv4Address, ipaddress.IPv6Address)) else _ip(a)
    return a is not None and any(a in r for r in TAILSCALE)


def _ip_tailscale(a):
    """Una IP de Tailscale (o de la misma máquina): por ahí viaja cifrado aunque el http no lo esté."""
    return a is not None and (a.is_loopback or es_tailscale(a))


def url_segura(url):
    """¿Se le puede mandar la llave de la nube a esta dirección tal cual? Por https sí (con su certificado revisado);
    por http solo si es una IP de Tailscale escrita con números (o la misma máquina). Un nombre por http no: con
    Tailscale caído, en Windows un nombre corto lo puede «contestar» cualquiera de tu Wi-Fi (LLMNR, NetBIOS, mDNS)."""
    u = urlparse(str(url or ""))
    if u.scheme == "https" and u.hostname:
        return True
    if u.scheme != "http" or not u.hostname or parece_onion(u.hostname):
        return False                              # un .onion lo decide abrir() (por Tor), nunca quien solo pregunta
    return _ip_tailscale(_ip(u.hostname))


def destino_seguro(url, resolver=None):
    """(dirección a la que de verdad se conecta, Host original o None). Por https o con una IP de Tailscale: tal cual.
    Por http con un nombre: se busca, TODAS sus IPs tienen que ser de Tailscale y se conecta a esa IP (así nadie de tu
    Wi-Fi se hace pasar por tu nube con ese nombre). Si no se puede, RuntimeError y no se manda nada."""
    url = str(url or "").rstrip("/")
    u = urlparse(url)
    if url_segura(url):
        return url, None
    if u.scheme != "http" or not u.hostname or _ip(u.hostname) is not None:
        raise RuntimeError("La dirección de tu nube no va por Tailscale ni por https: no le mando nada")
    puerto = u.port or 80
    try:
        r = (resolver or socket.getaddrinfo)(u.hostname, puerto, 0, socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise RuntimeError("No encontré la dirección de tu nube")
    ips = [_ip(x[4][0]) for x in r]
    if not ips or not all(_ip_tailscale(a) for a in ips):
        raise RuntimeError("El nombre de tu nube no dio una IP de Tailscale (¿está apagado Tailscale?): no le mando nada")
    a = next((x for x in ips if x.version == 4), ips[0])
    lugar = (str(a) if a.version == 4 else f"[{a}]") + f":{puerto}"
    return urlunparse(u._replace(netloc=lugar)), u.netloc


def revisar_salida(sock, destino):
    """Ya conectado y antes de mandar nada: si el destino es esta máquina, la salida también; si no, la dirección de
    esta máquina en la conexión tiene que ser de Tailscale. Si no, SalidaInsegura (el que llama cierra el socket)."""
    d = _ip(destino)
    try:
        local = _ip(sock.getsockname()[0])
    except (OSError, IndexError, TypeError, AttributeError):
        local = None
    if d is not None and d.is_loopback:
        ok = local is not None and local.is_loopback
    else:
        ok = es_tailscale(local)
    if not ok:
        raise SalidaInsegura("Tailscale no está prendido en esta máquina (iba a salir sin cifrar por tu módem): "
                             "no mandé nada")


UA = "Onix/1.0 (+https://onixpin.com)"
_conectar = socket.create_connection                # las pruebas lo cambian por uno de mentira


class _ConexionTor(http.client.HTTPConnection):
    """http.client por el Tor de esta compu hacia un .onion."""

    def connect(self):
        self.sock = por_tor(self.host, self.port, self.timeout)


class _Conexion(http.client.HTTPConnection):
    """http.client con la revisión de la salida justo después de conectarse (antes del primer byte)."""

    def connect(self):
        sock = _conectar((self.host, self.port), self.timeout)
        try:
            revisar_salida(sock, self.host)
        except Exception:
            sock.close()
            raise
        self.sock = sock


def abrir(req, timeout=10, resolver=None):
    """Como urllib.request.urlopen(req, timeout), pero por http solo a Tailscale (o a esta máquina) y con la salida
    revisada antes de mandar los encabezados. https: urlopen normal. Errores HTTP: urllib.error.HTTPError, igual que
    urlopen. Sin Tailscale: RuntimeError (dirección) o SalidaInsegura (ruta), sin haber mandado nada."""
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if not req.has_header("User-agent"):
        # Cloudflare (los *.onixpin.com) le contesta 403 al «Python-urllib» de siempre: así fallaba vincular la Mac
        req.add_header("User-Agent", UA)
    url = req.full_url
    u = urlparse(url)
    if parece_onion(u.hostname):                  # antes que nada: un .onion nunca llega al DNS ni a urllib
        if u.scheme != "http":
            raise RuntimeError("A tu .onion se le habla por http (Tor ya lo cifra): no le mando nada")
        if not es_onion(u.hostname) or u.hostname.endswith(".") or u.username or u.password:
            raise RuntimeError("La dirección .onion de tu nube está mal escrita: no le mando nada")
    if u.scheme == "https":
        return urllib.request.urlopen(req, timeout=timeout)
    if u.scheme != "http":
        raise RuntimeError("Dirección rara: no le mando nada")
    if parece_onion(u.hostname):
        destino, host, clase = url, u.hostname.lower() + (f":{u.port}" if u.port else ""), _ConexionTor
    else:
        clase = _Conexion
        destino, host = destino_seguro(url, resolver)
    d = urlparse(destino)
    ruta = (d.path or "/") + (f"?{d.query}" if d.query else "")
    encabezados = dict(req.header_items())
    encabezados = {k: v for k, v in encabezados.items() if k.lower() not in ("host", "connection")}
    encabezados["Host"] = host or u.netloc
    encabezados["Connection"] = "close"
    conn = clase(d.hostname, d.port or 80, timeout=timeout)
    try:
        conn.request(req.get_method(), ruta, body=req.data, headers=encabezados)
        r = conn.getresponse()
    except Exception:
        conn.close()
        raise
    if r.status >= 400:
        raise urllib.error.HTTPError(url, r.status, r.reason, r.headers, r)
    return r
