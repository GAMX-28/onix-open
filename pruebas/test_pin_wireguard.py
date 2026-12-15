"""Pruebas del túnel del Pin a la nube (WireGuard): registro de Pines, quién entra por el túnel y los códigos.

Todo con cosas de mentira: no toca la red de verdad, ni WireGuard, ni sudo, ni tu nube. Se corre así:
    python -m unittest pruebas.test_pin_wireguard -v      (desde la carpeta de Ónix)
    python pruebas/test_pin_wireguard.py
"""
import base64
import hashlib
import io
import json
import os
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from nucleo import nube_segura as NS  # noqa: E402
from nucleo import pin_nube as PN  # noqa: E402

LLAVE_SERVIDOR = base64.b64encode(b"\x11" * 32).decode()


def llave():
    return base64.b64encode(secrets.token_bytes(32)).decode()


class Reloj:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


class Ayudante:
    """Lo que haría el ayudante de root: aquí solo se apunta la lista que le pasaron."""
    def __init__(self):
        self.listas, self.fallar = [], False

    def __call__(self, pares):
        if self.fallar:
            raise RuntimeError("WireGuard de mentiras falló")
        self.listas.append(list(pares))

    @property
    def ultima(self):
        return dict((pub, ip) for pub, ip in self.listas[-1]) if self.listas else {}


def nube_de_prueba(carpeta, reloj=None, ayudante=None):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "wg.json").write_text(json.dumps({"endpoint": "45.33.10.20:51820", "server_pub": LLAVE_SERVIDOR}),
                                     encoding="utf-8")
    return PN.Tunel(carpeta=carpeta, ayudante=ayudante or Ayudante(), reloj=reloj or Reloj())


# ------------------------------------------------------------------ lo básico
class Revisiones(unittest.TestCase):
    def test_llaves(self):
        self.assertTrue(PN.llave_valida(llave()))
        self.assertFalse(PN.llave_valida(""))
        self.assertFalse(PN.llave_valida(base64.b64encode(b"\x00" * 32).decode()))      # puros ceros
        self.assertFalse(PN.llave_valida(base64.b64encode(b"\x01" * 31).decode()))      # 31 bytes
        self.assertFalse(PN.llave_valida(llave()[:-2] + "!="))
        self.assertFalse(PN.llave_valida(llave() + " x"))

    def test_ips(self):
        self.assertTrue(PN.ip_de_pin("10.77.0.2"))
        self.assertTrue(PN.ip_de_pin("10.77.0.254"))
        for ip in ("10.77.0.1", "10.77.0.0", "10.77.0.255", "10.77.1.2", "192.168.1.2", "basura", ""):
            self.assertFalse(PN.ip_de_pin(ip), ip)
        self.assertTrue(PN.ip_del_tunel("::ffff:10.77.0.9"))

    def test_rutas_del_tunel(self):
        for r in ("/pin/estado?v=3", "/pin/voz", "/pin/audio/abc.mp3?t=x", "/pin/walkie/amigos"):
            self.assertTrue(PN.ruta_del_pin(r), r)
        for r in ("/cel/ajustes", "/cel/texto", "/pin/../cel/ajustes", "/pin//x", "http://x/pin/estado", "/", "/pinx",
                  "/app/orden", "/pin/%2e%2e/cel"):
            self.assertFalse(PN.ruta_del_pin(r), r)

    def test_solo_en_la_nube_hay_tunel(self):
        viejo = os.environ.pop("ONIX_NUBE", None)
        try:
            self.assertFalse(PN.es_del_tunel("10.77.0.5", "10.77.0.1"))      # en tu PC es una red de casa
            os.environ["ONIX_NUBE"] = "1"
            self.assertTrue(PN.es_del_tunel("10.77.0.5", "0.0.0.0"))
            self.assertTrue(PN.es_del_tunel("100.100.1.1", "10.77.0.1"))     # entró por 10.77.0.1
            self.assertFalse(PN.es_del_tunel("127.0.0.1", "127.0.0.1"))
        finally:
            os.environ.pop("ONIX_NUBE", None)
            if viejo is not None:
                os.environ["ONIX_NUBE"] = viejo

    def test_url_segura(self):
        self.assertTrue(PN.url_segura("http://100.64.0.10:8780"))
        self.assertTrue(PN.url_segura("https://cualquiera.com"))
        self.assertTrue(PN.url_segura("http://127.0.0.1:8780"))
        self.assertTrue(PN.url_segura("http://[fd7a:115c:a1e0::1]:8780"))
        # por http un nombre no (con Tailscale caído, en Windows lo «contesta» cualquiera del Wi-Fi: LLMNR/NetBIOS/mDNS)
        self.assertFalse(PN.url_segura("http://onix-nube:8780"))
        self.assertFalse(PN.url_segura("http://onix-nube.tail1234.ts.net:8780"))
        self.assertFalse(PN.url_segura("http://45.33.10.20:8780"))         # http por internet: no
        self.assertFalse(PN.url_segura("http://ejemplo.com"))
        self.assertFalse(PN.url_segura("ftp://100.64.0.10"))

    def test_destino_seguro_busca_el_nombre_y_se_conecta_a_la_ip(self):
        def resolver(ips):
            return lambda host, puerto, *a: [(2, 1, 6, "", (ip, puerto)) for ip in ips]
        url, host = PN.destino_seguro("http://onix-nube:8780", resolver(["100.64.0.10"]))
        self.assertEqual((url, host), ("http://100.64.0.10:8780", "onix-nube:8780"))
        for ips in (["192.168.1.66"], ["100.64.0.10", "192.168.1.66"], []):   # alguien del Wi-Fi contestó: no
            with self.assertRaises(RuntimeError):
                PN.destino_seguro("http://onix-nube:8780", resolver(ips))
        with self.assertRaises(RuntimeError):
            PN.destino_seguro("http://45.33.10.20:8780", resolver(["100.64.0.10"]))
        self.assertEqual(PN.destino_seguro("https://nube.ejemplo.com/"), ("https://nube.ejemplo.com", None))

    def test_huella_corta(self):
        """8 bytes del SHA-256 de la llave (sus 32 bytes), de 4 en 4 (antes eran 4 bytes de la llave tal cual)."""
        crudo = bytes([0xA1, 0xB2, 0xC3, 0xD4]) + b"\x00" * 28
        h = hashlib.sha256(crudo).hexdigest()[:16].upper()
        self.assertEqual(PN.huella_corta(base64.b64encode(crudo).decode()), " ".join(h[i:i + 4] for i in range(0, 16, 4)))
        self.assertEqual(PN.huella_corta(LLAVE_SERVIDOR), "02D4 49A3 1FBB 267C")       # SHA-256 de 32 veces 0x11 (sha256sum)
        self.assertRegex(PN.huella_corta(llave()), r"^[0-9A-F]{4}( [0-9A-F]{4}){3}$")
        for raro in ("", "abc", "@@@@", base64.b64encode(b"x" * 31).decode(), None):
            self.assertEqual(PN.huella_corta(raro), "")
        a, b = llave(), llave()
        self.assertNotEqual(PN.huella_corta(a), PN.huella_corta(b))
        # dos llaves que empiezan igual ya no dan la misma huella (antes sí: solo veía los primeros 4 bytes)
        x, y = b"\xA1\xB2\xC3\xD4" + b"\x01" * 28, b"\xA1\xB2\xC3\xD4" + b"\x02" * 28
        self.assertNotEqual(PN.huella_corta(base64.b64encode(x).decode()), PN.huella_corta(base64.b64encode(y).decode()))

    def test_endpoint(self):
        self.assertTrue(PN.endpoint_valido("45.33.10.20:51820"))
        for ep in ("10.77.0.1:51820", "127.0.0.1:51820", "nube.com:51820", "1.2.3.4", "1.2.3.4:0", "1.2.3.4:99999"):
            self.assertFalse(PN.endpoint_valido(ep), ep)


# ------------------------------------------------------------------ registro en la nube
class Registro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reloj, self.ayudante = Reloj(), Ayudante()
        self.t = nube_de_prueba(self.tmp.name, self.reloj, self.ayudante)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sin_instalar_no_registra(self):
        t = PN.Tunel(carpeta=Path(self.tmp.name) / "vacia", ayudante=self.ayudante)
        self.assertFalse(t.disponible())
        with self.assertRaises(RuntimeError):
            t.registrar("Onix-0001", llave())

    def test_alta_ips_y_peers(self):
        a, b = llave(), llave()
        ra = self.t.registrar("Onix-AAAA", a)
        rb = self.t.registrar("Onix-BBBB", b)
        self.assertEqual((ra["ip"], rb["ip"]), ("10.77.0.2", "10.77.0.3"))
        self.assertEqual(ra["server_pub"], LLAVE_SERVIDOR)
        self.assertEqual(ra["endpoint"], "45.33.10.20:51820")
        self.assertEqual(self.ayudante.ultima, {a: "10.77.0.2", b: "10.77.0.3"})
        # el registro no guarda la llave del túnel, solo su huella, y solo lo lee tu usuario
        texto = self.t.archivo_pines.read_text(encoding="utf-8")
        self.assertNotIn(ra["token"], texto)
        self.assertIn(PN.huella(ra["token"]), texto)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.t.archivo_pines.stat().st_mode), 0o600)

    def test_token_amarrado_a_su_ip(self):
        ra = self.t.registrar("Onix-AAAA", llave())
        rb = self.t.registrar("Onix-BBBB", llave())
        self.assertEqual(self.t.autorizar(ra["ip"], ra["token"])["id"], "Onix-AAAA")
        self.assertIsNone(self.t.autorizar(rb["ip"], ra["token"]))            # la llave de A desde la IP de B: no
        self.assertIsNone(self.t.autorizar(ra["ip"], rb["token"]))
        self.assertIsNone(self.t.autorizar("10.77.0.9", ra["token"]))         # IP sin Pin
        self.assertIsNone(self.t.autorizar("192.168.1.5", ra["token"]))
        self.assertIsNone(self.t.autorizar(ra["ip"], ""))
        self.assertIsNone(self.t.autorizar(ra["ip"], ra["token"] + "x"))

    def test_volver_a_registrar_cambia_la_llave_del_tunel(self):
        pub = llave()
        r1 = self.t.registrar("Onix-AAAA", pub)
        r2 = self.t.registrar("Onix-AAAA", pub)
        self.assertEqual(r1["ip"], r2["ip"])
        self.assertIsNone(self.t.autorizar(r1["ip"], r1["token"]))            # la vieja ya no sirve
        self.assertIsNotNone(self.t.autorizar(r2["ip"], r2["token"]))
        nueva = llave()                                                     # el mismo Pin con llaves nuevas
        r3 = self.t.registrar("Onix-AAAA", nueva)
        self.assertEqual(r3["ip"], r1["ip"])
        self.assertEqual(self.ayudante.ultima, {nueva: r1["ip"]})

    def test_si_wireguard_falla_no_cambia_nada(self):
        r = self.t.registrar("Onix-AAAA", llave())
        self.ayudante.fallar = True
        with self.assertRaises(RuntimeError):
            self.t.registrar("Onix-BBBB", llave())
        self.assertEqual([p["id"] for p in self.t.lista()], ["Onix-AAAA"])
        self.assertIsNotNone(self.t.autorizar(r["ip"], r["token"]))

    def test_datos_raros(self):
        with self.assertRaises(ValueError):
            self.t.registrar("Onix AAAA; rm -rf /", llave())
        with self.assertRaises(ValueError):
            self.t.registrar("Onix-AAAA", "no-es-llave")
        with self.assertRaises(ValueError):
            self.t.registrar("Onix-AAAA", LLAVE_SERVIDOR)                     # la del servidor
        with self.assertRaises(ValueError):
            self.t.registrar("Onix-AAAA", llave(), ip="10.77.0.1")

    def test_quitar(self):
        a, b = llave(), llave()
        ra = self.t.registrar("Onix-AAAA", a)
        rb = self.t.registrar("Onix-BBBB", b)
        self.assertEqual(self.t.quitar("Onix-AAAA"), [{"id": "Onix-AAAA", "ip": ra["ip"]}])
        self.assertIsNone(self.t.autorizar(ra["ip"], ra["token"]))
        self.assertIsNotNone(self.t.autorizar(rb["ip"], rb["token"]))
        self.assertEqual(self.ayudante.ultima, {b: rb["ip"]})
        self.assertEqual(self.t.quitar(rb["ip"]), [{"id": "Onix-BBBB", "ip": rb["ip"]}])   # también por IP
        self.assertEqual(self.ayudante.ultima, {})
        self.assertEqual(self.t.quitar("Onix-ZZZZ"), [])
        # tu PC no lo revive sola; conectándolo otra vez (con código) sí
        with self.assertRaises(PermissionError):
            self.t.registrar("Onix-AAAA", a, explicito=False)
        self.assertTrue(self.t.registrar("Onix-AAAA", a, explicito=True)["ok"])

    def test_sin_codigo_no_entra_nada(self):
        """Lo que tu PC pide sola (por /pin/nube, con el token de la casa) no da de alta llaves ni nombres nuevos, no
        corre al Pin de verdad, no cambia su llave del túnel y no llena las IPs."""
        a = llave()
        ra = self.t.registrar("Onix-AAAA", a)                              # se vinculó con su código
        llamadas = len(self.ayudante.listas)
        for pin_id, pub in (("Onix-AAAA", llave()), ("Onix-NUEVO", llave()), ("Onix-NUEVO", a)):
            with self.assertRaises(PN.NoEsta):                          # no está (y nadie lo quitó): nada que dar
                self.t.registrar(pin_id, pub, explicito=False)
        self.assertEqual([(p["id"], p["pub"]) for p in self.t.lista()], [("Onix-AAAA", a)])
        self.assertEqual(len(self.ayudante.listas), llamadas)                 # WireGuard ni se tocó
        r = self.t.registrar("Onix-AAAA", a, explicito=False)                # el mismo par: solo lo público
        self.assertNotIn("token", r)
        self.assertEqual((r["ip"], r["endpoint"]), (ra["ip"], "45.33.10.20:51820"))
        self.assertIsNotNone(self.t.autorizar(ra["ip"], ra["token"]))          # su llave del túnel no cambió
        for i in range(30):                                                 # no se pueden llenar las IPs sin códigos
            with self.assertRaises(PN.NoEsta):
                self.t.registrar(f"Onix-X{i}", llave(), explicito=False)
        self.assertEqual(len(self.t.lista()), 1)

    def test_quitado_solo_si_se_revoco(self):
        """N4: «quitado» (tu PC y el Pin olvidan el túnel) solo si esa llave se quitó a propósito. Si el registro es
        nuevo o se perdió, «no está» (y el nombre ocupado por otra llave se avisa); si está dañado, error para reintentar."""
        a, b = llave(), llave()
        self.t.registrar("Onix-AAAA", a)
        self.t.registrar("Onix-BBBB", b)
        self.t.quitar("Onix-AAAA")
        with self.assertRaises(PermissionError):                         # lo quitaste: sí es «quitado»
            self.t.registrar("Onix-AAAA", a, explicito=False)
        with self.assertRaises(PN.NoEsta) as e:                          # nunca estuvo
            self.t.registrar("Onix-CCCC", llave(), explicito=False)
        self.assertFalse(e.exception.id_ocupado)
        with self.assertRaises(PN.NoEsta) as e:                          # ese nombre ya es de otra llave
            self.t.registrar("Onix-BBBB", llave(), explicito=False)
        self.assertTrue(e.exception.id_ocupado)
        self.t.archivo_pines.unlink()                                    # la nube se reinstaló: registro vacío
        with self.assertRaises(PN.NoEsta):
            self.t.registrar("Onix-BBBB", b, explicito=False)
        self.t.archivo_pines.write_text("{dañado", encoding="utf-8")     # dañado: ni «quitado» ni «no está»
        with self.assertRaises(RuntimeError):
            self.t.registrar("Onix-BBBB", b, explicito=False)

    def test_revocar_una_llave(self):
        """«No era mi Pin»: la llave sale del registro y de WireGuard, y queda revocada (sin código ya no entra)."""
        a, b = llave(), llave()
        ra = self.t.registrar("Onix-AAAA", a)
        rb = self.t.registrar("Onix-BBBB", b)
        self.assertTrue(self.t.revocar("Onix-AAAA", a))
        self.assertIsNone(self.t.autorizar(ra["ip"], ra["token"]))
        self.assertIsNotNone(self.t.autorizar(rb["ip"], rb["token"]))
        self.assertEqual(self.ayudante.ultima, {b: rb["ip"]})
        with self.assertRaises(PermissionError):
            self.t.registrar("Onix-AAAA", a, explicito=False)
        self.assertFalse(self.t.revocar("Onix-ZZZZ", llave()))             # una que no estaba: queda revocada igual
        with self.assertRaises(ValueError):
            self.t.revocar("Onix-AAAA", "no-es-llave")
        self.assertTrue(self.t.registrar("Onix-AAAA", a, explicito=True)["ok"])   # con un código nuevo, sí

    def test_quitar_aunque_wireguard_falle_ya_no_entra(self):
        r = self.t.registrar("Onix-AAAA", llave())
        self.ayudante.fallar = True
        with self.assertRaises(RuntimeError):
            self.t.quitar("Onix-AAAA")
        self.assertIsNone(self.t.autorizar(r["ip"], r["token"]))

    def test_registro_danado_no_borra_a_nadie(self):
        self.t.registrar("Onix-AAAA", llave())
        self.t.archivo_pines.write_text("{esto no es json", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            self.t.registrar("Onix-BBBB", llave())
        self.assertEqual(self.t.archivo_pines.read_text(encoding="utf-8"), "{esto no es json")
        self.assertIsNone(self.t.autorizar("10.77.0.2", "x" * 43))


# ------------------------------------------------------------------ conectar con tu PC apagada (la app de mensajera)
class Sesion(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reloj, self.ayudante = Reloj(), Ayudante()
        self.t = nube_de_prueba(self.tmp.name, self.reloj, self.ayudante)

    def tearDown(self):
        self.tmp.cleanup()

    def malo(self, codigo):
        return "000000" if codigo != "000000" else "111111"

    def test_camino_completo(self):
        s = self.t.nueva_sesion()
        self.assertRegex(s["codigo"], r"^\d{6}$")
        self.assertEqual(s["dura"], 15 * 60)
        self.assertEqual(s["nube"]["server_pub"], LLAVE_SERVIDOR)
        ip, pub = s["nube"]["ip"], llave()
        self.assertEqual(self.t.estado_sesion()["estado"], "esperando")
        r, c = self.t.registrar_sesion(s["codigo"], pub, "Onix-7F3A")
        self.assertEqual((c, r["ip"]), (200, ip))
        self.assertEqual(self.ayudante.ultima, {pub: ip})                    # el peer ya existe...
        self.assertIsNone(self.t.autorizar(ip, "cualquier-cosa-de-20-letras"))  # ...pero sin llave del túnel todavía
        self.assertEqual(self.t.estado_sesion()["estado"], "registrado")
        r, c = self.t.vincular_sesion(ip, s["codigo"], "Onix-7F3A", pub)
        self.assertEqual(c, 200)
        self.assertEqual(self.t.autorizar(ip, r["token"])["id"], "Onix-7F3A")
        self.assertEqual(self.t.estado_sesion()["estado"], "listo")
        r2, c2 = self.t.vincular_sesion(ip, s["codigo"], "Onix-7F3A", pub)  # el código sirve una sola vez
        self.assertEqual(c2, 401)

    def test_desde_otra_ip_no_y_no_gasta_intentos(self):
        s = self.t.nueva_sesion()
        pub = llave()
        self.t.registrar_sesion(s["codigo"], pub, "Onix-7F3A")
        for _ in range(8):
            r, c = self.t.vincular_sesion("10.77.0.200", s["codigo"], "Onix-7F3A")
            self.assertEqual(c, 403)
        r, c = self.t.vincular_sesion(s["nube"]["ip"], s["codigo"], "Onix-7F3A")
        self.assertEqual(c, 200)

    def test_otro_pin_con_el_mismo_codigo(self):
        s = self.t.nueva_sesion()
        pub = llave()
        self.assertEqual(self.t.registrar_sesion(s["codigo"], pub, "Onix-7F3A")[1], 200)
        self.assertEqual(self.t.registrar_sesion(s["codigo"], pub, "Onix-7F3A")[1], 200)        # la app repitió
        self.assertEqual(self.t.registrar_sesion(s["codigo"], llave(), "Onix-9999")[1], 409)
        r, c = self.t.vincular_sesion(s["nube"]["ip"], s["codigo"], "Onix-7F3A", llave())       # otra llave
        self.assertEqual(c, 403)

    def test_cinco_intentos_malos_matan_el_codigo(self):
        s = self.t.nueva_sesion()
        for i in range(4):
            r, c = self.t.registrar_sesion(self.malo(s["codigo"]), llave(), "Onix-7F3A")
            self.assertEqual(c, 401)
        r, c = self.t.registrar_sesion(self.malo(s["codigo"]), llave(), "Onix-7F3A")
        self.assertEqual(c, 401)
        self.assertIn("Muchos intentos", r["error"])
        r, c = self.t.registrar_sesion(s["codigo"], llave(), "Onix-7F3A")    # ni el bueno sirve ya
        self.assertEqual(c, 410)
        self.assertEqual(self.t.estado_sesion()["estado"], "vencido")

    def test_los_intentos_del_pin_tambien_cuentan(self):
        s = self.t.nueva_sesion()
        pub = llave()
        self.t.registrar_sesion(s["codigo"], pub, "Onix-7F3A")
        for _ in range(5):
            self.assertEqual(self.t.vincular_sesion(s["nube"]["ip"], self.malo(s["codigo"]), "Onix-7F3A")[1], 401)
        self.assertEqual(self.t.vincular_sesion(s["nube"]["ip"], s["codigo"], "Onix-7F3A")[1], 401)

    def test_vence_a_los_15_minutos(self):
        s = self.t.nueva_sesion()
        self.reloj.t += 15 * 60 + 1
        r, c = self.t.registrar_sesion(s["codigo"], llave(), "Onix-7F3A")
        self.assertEqual(c, 410)
        self.assertEqual(self.t.estado_sesion()["estado"], "vencido")

    def test_pedir_otro_cancela_el_anterior(self):
        s1 = self.t.nueva_sesion()
        s2 = self.t.nueva_sesion()
        if s1["codigo"] != s2["codigo"]:
            self.assertEqual(self.t.registrar_sesion(s1["codigo"], llave(), "Onix-7F3A")[1], 401)
        self.assertEqual(self.t.registrar_sesion(s2["codigo"], llave(), "Onix-7F3A")[1], 200)

    def test_los_que_nunca_entraron_se_limpian(self):
        s = self.t.nueva_sesion()
        self.t.registrar_sesion(s["codigo"], llave(), "Onix-7F3A")
        self.reloj.t += 40 * 60
        self.t.nueva_sesion()
        self.assertEqual(self.t.lista(), [])
        self.assertEqual(self.ayudante.ultima, {})

    def test_la_ip_apartada_no_se_le_da_a_otro(self):
        s = self.t.nueva_sesion()
        r = self.t.registrar("Onix-PCPC", llave())                          # tu PC da de alta otro mientras tanto
        self.assertNotEqual(r["ip"], s["nube"]["ip"])


# ------------------------------------------------------------------ tu PC
class EnLaPC(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.reloj = Reloj()
        self.nube = nube_de_prueba(Path(self.tmp.name) / "nube", self.reloj)
        self.llamadas = []

    def tearDown(self):
        self.tmp.cleanup()

    def pc(self, pedir=None):
        return PN.EnLaPC({}, archivo=Path(self.tmp.name) / "pc" / "nube.json", pedir=pedir or self.pedir, reloj=self.reloj)

    def pedir(self, datos, espera):
        """Lo que haría la nube con lo que manda tu PC (como registrar_en_nube de pin.py)."""
        self.llamadas.append(dict(datos))
        if datos.get("accion") == "info":
            i = self.nube.info()
            return {"ok": True, "endpoint": i["endpoint"], "server_pub": i["server_pub"]}
        if datos.get("accion") == "revocar":
            return {"ok": True, "quitado": self.nube.revocar(datos.get("id"), datos["wg_pub"])}
        return self.nube.registrar(datos["id"], datos["wg_pub"], explicito=datos.get("vinculando") is True)

    def alta(self, pin_id="Onix-AAAA"):
        pc, pub = self.pc(), llave()
        pc.al_vincular(pin_id, pub, en_segundo_plano=False)
        self.assertTrue(pc.dar_de_alta(pin_id))
        return pc, pub

    def test_registro_perdido_no_olvida_y_se_vuelve_a_dar_de_alta(self):
        """N4: la nube se reinstaló (registro vacío): tu PC no le dice «quitado» al Pin; como ese par se amarró con un
        código, lo vuelve a dar de alta (llave del túnel nueva) y el Pin la recoge."""
        pc, pub = self.alta()
        viejo = pc.para_el_pin("Onix-AAAA", pub)["nube"]
        self.nube.archivo_pines.unlink()
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r["ok"] and not r.get("quitado"))
        self.assertNotEqual(r["nube"]["token"], viejo["token"])
        self.assertIsNotNone(self.nube.autorizar(r["nube"]["ip"], r["nube"]["token"]))
        self.assertEqual([(p["id"], p["pub"]) for p in self.nube.lista()], [("Onix-AAAA", pub)])

    def test_registro_perdido_sin_nube_queda_pendiente(self):
        pc, pub = self.alta()
        self.nube.archivo_pines.unlink()
        cuantas = {"n": 0}

        def solo_la_primera(datos, espera):                             # contesta «no está» y luego se cae
            cuantas["n"] += 1
            if cuantas["n"] > 1:
                raise OSError("sin red")
            return self.pedir(datos, espera)
        pc.pedir = solo_la_primera
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertEqual((r["ok"], r.get("pendiente"), r.get("quitado")), (False, True, None))
        self.assertIn("Onix-AAAA", pc.pendientes())                      # sigue amarrado, se reintenta solo
        pc.pedir = self.pedir
        self.assertEqual(pc.reintentar(), 1)
        self.assertTrue(pc.para_el_pin("Onix-AAAA", pub)["ok"])

    def test_registro_danado_no_olvida(self):
        pc, pub = self.alta()
        self.nube.archivo_pines.write_text("{dañado", encoding="utf-8")
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r["ok"] and r.get("viejo"))                     # lo guardado; nada se olvida
        self.assertEqual(self.nube.archivo_pines.read_text(encoding="utf-8"), "{dañado")
        self.assertIn("Onix-AAAA", pc._leer()["pines"])

    def test_nombre_de_otra_llave_no_se_pisa(self):
        pc, pub = self.alta()
        self.nube.archivo_pines.unlink()
        otra = self.nube.registrar("Onix-AAAA", llave())                 # alguien lo conectó por la nube con otra llave
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r["ok"] and r.get("viejo"))
        self.assertIsNotNone(self.nube.autorizar(otra["ip"], otra["token"]))   # no se la quitó

    def test_rechazar_suelta_y_revoca(self):
        """N1: «no era mi Pin»: tu PC suelta el par y la nube quita esa llave para siempre."""
        pc, pub = self.alta()
        r = pc.rechazar("Onix-AAAA", pub)
        self.assertEqual(r, {"revocado": True, "pendiente": False})
        self.assertEqual(self.nube.lista(), [])
        self.assertTrue(pc.para_el_pin("Onix-AAAA", pub).get("sin_alta"))
        with self.assertRaises(PermissionError):
            self.nube.registrar("Onix-AAAA", pub, explicito=False)

    def test_rechazar_con_la_nube_caida_se_reintenta(self):
        pc, pub = self.alta()

        def no_contesta(*a):
            raise OSError("sin red")
        pc.pedir = no_contesta
        self.assertEqual(pc.rechazar("Onix-AAAA", pub), {"revocado": False, "pendiente": True})
        self.assertTrue(pc.para_el_pin("Onix-AAAA", pub).get("sin_alta"))   # ya no se le da nada a esa llave
        self.assertEqual([x["pub"] for x in pc.por_revocar()], [pub])
        pc.pedir = self.pedir
        self.assertEqual(pc.revocar_pendientes(), 1)
        self.assertEqual((pc.por_revocar(), self.nube.lista()), ([], []))

    def test_rechazar_mientras_se_da_de_alta(self):
        """Si dices «no era mi Pin» justo mientras tu PC lo da de alta, la llave termina fuera de la nube igual."""
        pc, pub = self.pc(), llave()
        pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
        listo = threading.Event()

        def nube_lenta(datos, espera):
            if datos.get("vinculando"):
                listo.wait(5)                                          # el alta llega a la nube DESPUÉS del rechazo
            return self.pedir(datos, espera)
        pc.pedir = nube_lenta
        h = threading.Thread(target=pc.dar_de_alta, args=("Onix-AAAA",))
        h.start()
        time.sleep(0.2)
        pc.rechazar("Onix-AAAA", pub)                                    # se revoca (todavía no estaba) …
        listo.set()                                                     # … y luego llega el alta
        h.join(5)
        self.assertEqual(self.nube.lista(), [])                         # tu PC la volvió a quitar
        self.assertEqual(pc.por_revocar(), [])
        with self.assertRaises(PermissionError):
            self.nube.registrar("Onix-AAAA", pub, explicito=False)

    def test_pedir_http_traduce_lo_que_contesta_la_nube(self):
        """El _pedir_http de verdad contra un servidor en 127.0.0.1: «quitado», «no está» y otros errores."""
        from http.server import BaseHTTPRequestHandler
        respuestas, vistos = [], []

        class Nube(BaseHTTPRequestHandler):
            def do_POST(self):
                vistos.append((self.headers.get("Authorization"), self.headers.get("Host")))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                codigo, cuerpo = respuestas.pop(0)
                b = json.dumps(cuerpo).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Nube)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}"
            pc = PN.EnLaPC({"nube": {"url": url, "token": "llave-de-prueba"}}, archivo=Path(self.tmp.name) / "h" / "n.json")
            respuestas[:] = [(200, {"ok": True}), (403, {"quitado": True, "error": "fuera"}),
                             (409, {"no_esta": True, "id_ocupado": True}), (409, {"no_esta": True}), (503, {"error": "x"})]
            self.assertEqual(pc._pedir_http({"accion": "info"}, 3), {"ok": True})
            with self.assertRaises(PermissionError):
                pc._pedir_http({}, 3)
            with self.assertRaises(PN.NoEsta) as e:
                pc._pedir_http({}, 3)
            self.assertTrue(e.exception.id_ocupado)
            with self.assertRaises(PN.NoEsta) as e:
                pc._pedir_http({}, 3)
            self.assertFalse(e.exception.id_ocupado)
            with self.assertRaises(RuntimeError):
                pc._pedir_http({}, 3)
            self.assertEqual(vistos[0], ("Bearer llave-de-prueba", f"127.0.0.1:{srv.server_address[1]}"))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_al_vincular_amarra_el_par_y_da_de_alta(self):
        pc, pub = self.pc(), llave()
        self.assertTrue(pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False))
        self.assertIn("Onix-AAAA", pc.pendientes())
        self.assertTrue(pc.dar_de_alta("Onix-AAAA"))
        self.assertEqual(self.llamadas[-1], {"id": "Onix-AAAA", "wg_pub": pub, "vinculando": True})
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r["ok"])
        self.assertIsNotNone(self.nube.autorizar(r["nube"]["ip"], r["nube"]["token"]))
        self.assertIs(self.llamadas[-1]["vinculando"], False)               # después solo pregunta lo público
        r2 = pc.para_el_pin("Onix-AAAA", pub)                               # y la llave del túnel no cambia
        self.assertEqual(r2["nube"]["token"], r["nube"]["token"])
        self.assertIsNotNone(self.nube.autorizar(r["nube"]["ip"], r["nube"]["token"]))

    def test_con_el_token_de_la_casa_no_se_mete_otra_llave(self):
        """Ataque: alguien con el token de la casa (copiado del Wi-Fi o de un Pin robado) pide /pin/nube con SU llave."""
        pc, pub = self.pc(), llave()
        pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
        pc.dar_de_alta("Onix-AAAA")
        antes = len(self.llamadas)
        for pin_id, otra in (("Onix-AAAA", llave()), ("Onix-OTRO", llave()), ("Onix-OTRO", pub)):
            r = pc.para_el_pin(pin_id, otra)
            self.assertFalse(r["ok"])
            self.assertTrue(r.get("sin_alta"))
        self.assertEqual(len(self.llamadas), antes)                         # ni le preguntó a la nube
        self.assertEqual([(p["id"], p["pub"]) for p in self.nube.lista()], [("Onix-AAAA", pub)])

    def test_si_la_nube_no_contesta_queda_pendiente_y_se_reintenta(self):
        def no_contesta(*a):
            raise OSError("sin red")
        pc, pub = self.pc(no_contesta), llave()
        pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertEqual((r["ok"], r.get("pendiente")), (False, True))
        pc.pedir = self.pedir                                               # ya contesta
        self.assertEqual(pc.reintentar(), 1)
        self.assertEqual(pc.pendientes(), {})
        self.assertTrue(pc.para_el_pin("Onix-AAAA", pub)["ok"])
        pc.pedir = no_contesta                                              # se cae otra vez: lo guardado
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r["ok"] and r.get("viejo"))

    def test_alta_pendiente_vieja_se_olvida(self):
        def no_contesta(*a):
            raise OSError("sin red")
        pc = self.pc(no_contesta)
        pc.al_vincular("Onix-AAAA", llave(), en_segundo_plano=False)
        self.reloj.t += PN.PENDIENTE_CADUCA + 1
        self.assertEqual(pc.reintentar(), 0)
        self.assertEqual(pc.pendientes(), {})

    def test_respuesta_rara_no_se_le_pasa_al_pin(self):
        for raro in ({"ok": True, "ip": "10.77.0.1", "endpoint": "1.2.3.4:51820", "server_pub": LLAVE_SERVIDOR, "token": "x" * 30},
                     {"ok": True, "ip": "10.77.0.4", "endpoint": "1.2.3.4:51820", "server_pub": "raro", "token": "x" * 30},
                     {"ok": True, "ip": "10.77.0.4", "endpoint": "1.2.3.4:51820", "server_pub": LLAVE_SERVIDOR}):
            pc, pub = self.pc(lambda *a, r=raro: r), llave()
            pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
            self.assertFalse(pc.para_el_pin("Onix-AAAA", pub)["ok"])

    def test_pin_quitado_no_se_revive_solo(self):
        pc, pub = self.pc(), llave()
        pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
        pc.dar_de_alta("Onix-AAAA")
        self.nube.quitar("Onix-AAAA")

        def como_la_nube(datos, espera):                                    # registrar_en_nube contesta «quitado»
            try:
                return self.pedir(datos, espera)
            except PermissionError as e:
                raise PermissionError(str(e))
        pc.pedir = como_la_nube
        r = pc.para_el_pin("Onix-AAAA", pub)
        self.assertTrue(r.get("quitado"))
        self.assertTrue(pc.para_el_pin("Onix-AAAA", pub).get("sin_alta"))   # y ya no está amarrado
        self.assertEqual(self.nube.lista(), [])

    def test_ip_nueva_de_la_nube(self):
        pc, pub = self.pc(), llave()
        pc.al_vincular("Onix-AAAA", pub, en_segundo_plano=False)
        pc.dar_de_alta("Onix-AAAA")
        (self.nube.carpeta / "wg.json").write_text(json.dumps({"endpoint": "45.33.10.99:51820", "server_pub": LLAVE_SERVIDOR}))
        self.assertEqual(pc.actualizar_info()["endpoint"], "45.33.10.99:51820")
        self.assertEqual(pc.info_guardada()["endpoint"], "45.33.10.99:51820")
        guardado = pc._leer()["pines"]["Onix-AAAA"]["nube"]
        self.assertEqual(guardado["endpoint"], "45.33.10.99:51820")
        self.assertIsNotNone(self.nube.autorizar(guardado["ip"], guardado["token"]))   # sin cambiar su llave del túnel

    def test_no_manda_la_llave_de_la_nube_por_internet_sin_cifrar(self):
        for url in ("http://45.33.10.20:8780", "http://onix-nube.ejemplo.com:8780"):
            pc = PN.EnLaPC({"nube": {"url": url, "token": "secreto"}}, archivo=Path(self.tmp.name) / "pc2" / "nube.json")
            with self.assertRaises(RuntimeError):
                pc._pedir_http({"id": "Onix-AAAA", "wg_pub": llave()}, 1)


# ------------------------------------------------------------------ N3: nada sale sin Tailscale
class _SocketFalso:
    """Un socket de mentira: dice desde qué dirección salió y apunta lo que le mandan."""
    def __init__(self, local, respuesta=None):
        self.local, self.mandado, self.cerrado = local, b"", False
        self.respuesta = respuesta or (b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 11\r\n"
                                       b"Connection: close\r\n\r\n{\"ok\":true}")

    def getsockname(self):
        return self.local

    def sendall(self, d):
        self.mandado += bytes(d)

    def makefile(self, *a, **k):
        return io.BytesIO(self.respuesta)

    def close(self):
        self.cerrado = True


class NubeSegura(unittest.TestCase):
    def setUp(self):
        self.viejo = NS._conectar
        self.conexiones = []

    def tearDown(self):
        NS._conectar = self.viejo

    def falso(self, local, respuesta=None):
        s = _SocketFalso(local, respuesta)

        def conectar(direccion, timeout=None):
            self.conexiones.append(direccion)
            return s
        NS._conectar = conectar
        return s

    def pedido(self, url="http://100.64.0.10:8780/api/latido"):
        return urllib.request.Request(url, data=b"{}", method="POST",
                                      headers={"Authorization": "Bearer llave-de-la-nube", "Content-Type": "application/json"})

    def test_revisar_salida(self):
        casos = [("100.64.0.10", ("100.90.1.2", 1), True), ("100.64.0.10", ("192.168.1.66", 1), False),
                 ("100.64.0.10", ("10.77.0.1", 1), False), ("100.64.0.10", ("127.0.0.1", 1), False),
                 ("127.0.0.1", ("127.0.0.1", 1), True), ("127.0.0.1", ("192.168.1.66", 1), False),
                 ("fd7a:115c:a1e0::1", ("fd7a:115c:a1e0::9", 1, 0, 0), True),
                 ("fd7a:115c:a1e0::1", ("2806:1000::5", 1, 0, 0), False)]
        for destino, local, ok in casos:
            s = _SocketFalso(local)
            if ok:
                NS.revisar_salida(s, destino)
            else:
                with self.assertRaises(NS.SalidaInsegura, msg=(destino, local)):
                    NS.revisar_salida(s, destino)

    def test_con_tailscale_apagado_no_sale_la_llave(self):
        """Tailscale caído en Windows: lo de 100.x sale por el módem desde 192.168.x. Se corta antes del primer byte."""
        s = self.falso(("192.168.1.66", 50000))
        with self.assertRaises(NS.SalidaInsegura):
            NS.abrir(self.pedido(), timeout=2)
        self.assertEqual(s.mandado, b"")
        self.assertTrue(s.cerrado)
        self.assertEqual(self.conexiones, [("100.64.0.10", 8780)])

    def test_con_tailscale_prendido_si_sale(self):
        s = self.falso(("100.90.1.2", 50000))
        with NS.abrir(self.pedido(), timeout=2) as r:
            self.assertEqual((r.status, json.loads(r.read())), (200, {"ok": True}))
        self.assertIn(b"Authorization: Bearer llave-de-la-nube", s.mandado)
        self.assertIn(b"Host: 100.64.0.10:8780", s.mandado)

    def test_nombre_envenenado_que_da_una_ip_100(self):
        """Un nombre que alguien de tu Wi-Fi «contestó» (LLMNR) con una IP 100.x: pasa la búsqueda, pero la salida no
        es de Tailscale y no se manda nada. Con Tailscale prendido va a la IP con el Host original."""
        resolver = lambda h, p, *a: [(2, 1, 6, "", ("100.64.0.10", p))]
        s = self.falso(("192.168.1.66", 50000))
        with self.assertRaises(NS.SalidaInsegura):
            NS.abrir(self.pedido("http://onix-nube:8780/api/latido"), timeout=2, resolver=resolver)
        self.assertEqual(s.mandado, b"")
        s = self.falso(("100.90.1.2", 50000))
        NS.abrir(self.pedido("http://onix-nube:8780/api/latido"), timeout=2, resolver=resolver).read()
        self.assertEqual(self.conexiones[-1], ("100.64.0.10", 8780))
        self.assertIn(b"Host: onix-nube:8780", s.mandado)

    def test_errores_como_urlopen(self):
        self.falso(("100.90.1.2", 50000), b"HTTP/1.1 409 Conflict\r\nContent-Length: 16\r\nConnection: close\r\n\r\n"
                                          b"{\"no_esta\":true}")
        with self.assertRaises(urllib.error.HTTPError) as e:
            NS.abrir(self.pedido(), timeout=2)
        self.assertEqual((e.exception.code, json.loads(e.exception.read())), (409, {"no_esta": True}))
        self.conexiones.clear()
        s = self.falso(("100.90.1.2", 50000))
        with self.assertRaises(RuntimeError):
            NS.abrir(self.pedido("http://45.33.10.20:8780/api/latido"), timeout=2)   # http por internet: ni conecta
        self.assertEqual((self.conexiones, s.mandado), ([], b""))

    def test_de_verdad_en_esta_maquina(self):
        """127.0.0.1 → 127.0.0.1 con un servidor de verdad (como el de la nube hablándose a sí misma)."""
        from http.server import BaseHTTPRequestHandler
        vistos = []

        class Aqui(BaseHTTPRequestHandler):
            def do_GET(self):
                vistos.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Aqui)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/pc",
                                         headers={"Authorization": "Bearer x"})
            with NS.abrir(req, timeout=3) as r:
                self.assertEqual(r.read(), b"{}")
            self.assertEqual(vistos, ["Bearer x"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_todo_lo_que_manda_la_llave_de_la_nube(self):
        """Cada lugar que manda la llave de la nube por http usa la revisión: el latido y los eventos, el túnel del Pin,
        el MCP y vincular.py. Con la salida fuera de Tailscale ninguno manda un solo byte."""
        from nucleo import eventos as EV
        sys.path.insert(0, str(RAIZ))
        import onix_mcp as MCP
        import vincular as VIN
        url = "http://100.64.0.99:8780"                                 # una IP de Tailscale inventada
        s = self.falso(("192.168.1.66", 50000))
        de_verdad = socket.create_connection                           # si algo se saltara la revisión, ni así sale

        def prohibido(*a, **k):
            raise AssertionError("se intentó una conexión de verdad sin pasar por nube_segura")
        socket.create_connection = prohibido
        self.addCleanup(setattr, socket, "create_connection", de_verdad)
        with self.assertRaises(NS.SalidaInsegura):
            EV._post(url, "llave-de-la-nube", "/api/latido", {"dispositivo": "pc"})
        pc = PN.EnLaPC({"nube": {"url": url, "token": "llave-de-la-nube"}},  # secreto-ok (valores de prueba)
                       archivo=Path(tempfile.gettempdir()) / f"onix-prueba-{secrets.token_hex(4)}.json")
        with self.assertRaises(NS.SalidaInsegura):
            pc._pedir_http({"accion": "info"}, 2)
        dormir = MCP.time.sleep
        MCP.time.sleep = lambda *a: None
        try:
            r = MCP._a_la_nube({"jsonrpc": "2.0", "id": 1, "method": "tools/call"}, url, "llave-de-la-nube")
        finally:
            MCP.time.sleep = dormir
        self.assertIn("error", json.dumps(r))
        ok, texto = VIN.vincular(url, "123456")
        self.assertFalse(ok)
        self.assertIn("Tailscale", texto)
        self.assertEqual(s.mandado, b"")
        self.assertGreaterEqual(len(self.conexiones), 4)


# ------------------------------------------------------------------ el puente de verdad (nucleo/pin.py) con IPs de mentira
class _ServidorFalso(ThreadingHTTPServer):
    """Hace como que la petición llegó de otra IP (la que diga la prueba), para probar el túnel sin WireGuard."""
    ip = "127.0.0.1"

    def finish_request(self, request, client_address):
        self.RequestHandlerClass(request, (_ServidorFalso.ip, client_address[1]), self)


class _Puente:
    pass


class _Cerebro:
    def __init__(self):
        self.puente = _Puente()
        self.puente.enviar = lambda **d: None
        self.voz = None
        self.config = {}

    def _guardar_config(self, clave, valor):
        self.config[clave] = valor


def _puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class PuenteDeVerdad(unittest.TestCase):
    """Levanta el puente de nucleo/pin.py en 127.0.0.1 y le habla por HTTP como si viniera del túnel o de la app."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.casa = Path(cls.tmp.name)
        cls.antes = {k: os.environ.get(k) for k in ("HOME", "ONIX_NUBE", "ONIX_PUENTE_PUERTO", "ONIX_PUENTE_HOST")}
        os.environ["HOME"] = str(cls.casa)
        os.environ["ONIX_NUBE"] = "1"
        cls.puerto = _puerto_libre()
        os.environ["ONIX_PUENTE_PUERTO"] = str(cls.puerto)
        os.environ["ONIX_PUENTE_HOST"] = "127.0.0.1"
        from nucleo import pin as P
        from nucleo import tts as TTS
        cls.P = P
        cls._parches = [(TTS, "preparar", TTS.preparar), (P, "_Servidor", P._Servidor),
                        (P.PuentePin, "_bucle_walkie", P.PuentePin._bucle_walkie),
                        (P.PuentePin, "_pc_por_tailscale", P.PuentePin._pc_por_tailscale),
                        (P.PuentePin, "_compus", P.PuentePin._compus),
                        (P.PuentePin, "token_app", P.PuentePin.token_app),
                        (P.PuentePin, "_tunel_en_la_nube", P.PuentePin._tunel_en_la_nube),
                        (PN, "_tunel", PN._tunel), (PN, "_carpeta", PN._carpeta)]
        TTS.preparar = lambda *a, **k: None                       # nada de bajar voces
        P._Servidor = _ServidorFalso                                 # pin.py ahora arma su propio _Servidor
        P.PuentePin._bucle_walkie = lambda self: None              # nada de hablar con el Walkie de la nube
        P.PuentePin._pc_por_tailscale = lambda self: None          # tu PC «apagada»: nunca se busca de verdad
        P.PuentePin._compus = lambda self: []                       # ni tu PC ni tu otra compu prendidas
        cls.llave_app = secrets.token_urlsafe(18)
        P.PuentePin.token_app = lambda self: cls.llave_app
        P.PuentePin._tunel_en_la_nube = lambda self, m, h: None
        PN._carpeta = lambda: cls.casa / ".onix"                    # nada se escribe en tu ~/.onix de verdad (Windows)
        cls.ayudante = Ayudante()
        PN._tunel = nube_de_prueba(cls.casa / ".onix", ayudante=cls.ayudante, reloj=time.time)
        cls.cfg = {"pin": {"activo": True, "token": secrets.token_urlsafe(18), "nube": True}, "nombre": "Ónix", "usuario": "Alex"}
        cls.puente = P.PuentePin(_Cerebro(), cls.cfg)
        threading.Thread(target=cls.puente.run, daemon=True).start()
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", cls.puerto), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        cls.pin_a = PN._tunel.registrar("Onix-AAAA", llave())
        cls.pin_b = PN._tunel.registrar("Onix-BBBB", llave())

    @classmethod
    def tearDownClass(cls):
        for obj, nombre, valor in cls._parches:
            setattr(obj, nombre, valor)
        for k, v in cls.antes.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        cls.tmp.cleanup()

    def setUp(self):
        os.environ["ONIX_NUBE"] = "1"
        self.cfg["pin"]["nube"] = True
        self.P._fallos.clear()                                    # cada prueba empieza sin intentos malos
        self.P._bloqueados.clear()

    def pedir(self, ruta, desde="127.0.0.1", metodo="GET", cuerpo=None, token=None, app=False, extra=None):
        _ServidorFalso.ip = desde
        h = dict(extra or {})
        if token:
            h["X-Onix-Token"] = token
        if app:
            h["Authorization"] = "Bearer " + self.llave_app
        datos = None
        if cuerpo is not None:
            datos = json.dumps(cuerpo).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(f"http://127.0.0.1:{self.puerto}{ruta}", data=datos, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                texto = r.read()
                if r.headers.get("Content-Type", "").startswith("image/"):
                    return r.status, ("imagen", len(texto))
                return r.status, (json.loads(texto) if texto[:1] in (b"{", b"[") else texto)
        except urllib.error.HTTPError as e:
            texto = e.read()
            try:
                return e.code, json.loads(texto)
            except ValueError:
                return e.code, texto

    def test_el_pin_entra_con_su_llave_desde_su_ip(self):
        c, r = self.pedir("/pin/walkie/amigos", self.pin_a["ip"], token=self.pin_a["token"])
        self.assertEqual(c, 200)
        self.assertIn("amigos", r)

    def test_la_llave_de_otro_pin_no_sirve(self):
        c, _ = self.pedir("/pin/walkie/amigos", self.pin_a["ip"], token=self.pin_b["token"])
        self.assertEqual(c, 401)

    def test_el_token_de_la_casa_no_sirve_por_el_tunel(self):
        c, _ = self.pedir("/pin/walkie/amigos", self.pin_a["ip"], token=self.cfg["pin"]["token"])
        self.assertEqual(c, 401)

    def test_ip_del_tunel_sin_pin(self):
        c, _ = self.pedir("/pin/walkie/amigos", "10.77.0.99", token=self.pin_a["token"])
        self.assertEqual(c, 401)

    def test_nunca_cel_por_el_tunel(self):
        for ruta, metodo, cuerpo in (("/cel/caratulas", "GET", None), ("/cel/ajustes", "GET", None),
                                     ("/cel/texto", "POST", {"texto": "apaga la pc"}), ("/cel/pin/codigo", "POST", {}),
                                     ("/cel/pin/wg", "POST", {}), ("/pin/../cel/ajustes", "GET", None)):
            c, _ = self.pedir(ruta, self.pin_a["ip"], metodo, cuerpo, token=self.pin_a["token"], app=True)
            self.assertEqual(c, 403, ruta)
            c, _ = self.pedir(ruta, self.pin_a["ip"], metodo, cuerpo, token=self.cfg["pin"]["token"])
            self.assertEqual(c, 403, ruta)

    def test_con_la_nube_apagada_en_ajustes_no_entra(self):
        self.cfg["pin"]["nube"] = False
        c, _ = self.pedir("/pin/walkie/amigos", self.pin_a["ip"], token=self.pin_a["token"])
        self.assertEqual(c, 403)

    def test_registrar_solo_con_la_llave_de_la_app(self):
        c, _ = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"id": "Onix-CCCC", "wg_pub": llave()},
                          token=self.cfg["pin"]["token"])
        self.assertEqual(c, 403)
        c, _ = self.pedir("/cel/pin/registrar", "127.0.0.1", "POST", {"codigo": "123456", "wg_pub": llave(), "id": "x"},
                          token=self.cfg["pin"]["token"])
        self.assertEqual(c, 403)
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"id": "Onix-CCCC", "wg_pub": llave(), "vinculando": True},
                          app=True)
        self.assertEqual(c, 200)
        c, _ = self.pedir("/pin/walkie/amigos", r["ip"], token=r["token"])
        self.assertEqual(c, 200)
        PN._tunel.quitar("Onix-CCCC")
        c, _ = self.pedir("/pin/walkie/amigos", r["ip"], token=r["token"])
        self.assertEqual(c, 401)

    def test_conectar_con_la_pc_apagada(self):
        c, s = self.pedir("/cel/pin/codigo", "127.0.0.1", "POST", {}, app=True)
        self.assertEqual(c, 200)
        self.assertEqual(s["modo"], "nube")
        ip, pub = s["nube"]["ip"], llave()
        # sin la llave de la app no se abre el túnel aunque la PC esté apagada
        c, s_otro = self.pedir("/cel/pin/codigo", "127.0.0.1", "POST", {}, token=self.cfg["pin"]["token"])
        self.assertFalse(s_otro.get("ok"))
        # el Pin intenta entrar antes de que la app avise: no hay peer, así que ni llega; y si llegara, no hay alta
        c, r = self.pedir("/pin/vincular", ip, "POST", {"codigo": s["codigo"], "id": "Onix-7F3A"})
        self.assertEqual(c, 403)
        c, r = self.pedir("/cel/pin/registrar", "127.0.0.1", "POST", {"codigo": s["codigo"], "wg_pub": pub, "id": "Onix-7F3A"},
                          app=True)
        self.assertEqual((c, r["ip"]), (200, ip))
        c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
        self.assertEqual(v["estado"], "registrado")
        c, r = self.pedir("/pin/vincular", ip, "POST", {"codigo": s["codigo"], "id": "Onix-7F3A", "wg_pub": pub})
        self.assertEqual(c, 200)
        self.assertNotIn("token", r)                                     # nunca el token de la casa por el túnel
        self.assertNotIn(self.cfg["pin"]["token"], json.dumps(r))
        self.assertEqual(r["nube"]["ip"], ip)
        c, _ = self.pedir("/pin/walkie/amigos", ip, token=r["nube"]["token"])
        self.assertEqual(c, 200)
        c, _ = self.pedir("/pin/vincular", ip, "POST", {"codigo": s["codigo"], "id": "Onix-7F3A"})
        self.assertEqual(c, 401)                                         # una sola vez
        c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
        self.assertEqual(v["estado"], "listo")

    def test_la_nube_no_inventa_el_token_de_la_casa(self):
        viejo_token, viejo_cfg = self.puente.token, dict(self.cfg["pin"])
        try:
            self.puente.token = ""
            self.cfg["pin"].pop("token", None)
            c, s = self.pedir("/cel/pin/codigo", "127.0.0.1", "POST", {"modo": "nube"}, app=True)
            ip, pub = s["nube"]["ip"], llave()
            self.pedir("/cel/pin/registrar", "127.0.0.1", "POST", {"codigo": s["codigo"], "wg_pub": pub, "id": "Onix-SINT"}, app=True)
            c, r = self.pedir("/pin/vincular", ip, "POST", {"codigo": s["codigo"], "id": "Onix-SINT", "wg_pub": pub})
            self.assertEqual(c, 200)
            self.assertNotIn("token", r)
            self.assertEqual(self.puente.token, "")                     # no se inventó uno que tu PC no conoce
            self.assertNotIn("token", self.cfg["pin"])
        finally:
            self.puente.token = viejo_token
            self.cfg["pin"].clear()
            self.cfg["pin"].update(viejo_cfg)

    def _en_la_pc(self, pedir):
        """Corre el puente como tu PC (sin ONIX_NUBE) con una nube de mentira para /api/pin/wg."""
        os.environ.pop("ONIX_NUBE", None)
        self._viejo_pedir = PN.EnLaPC._pedir_http
        PN.EnLaPC._pedir_http = pedir

    def _de_vuelta(self):
        PN.EnLaPC._pedir_http = self._viejo_pedir
        os.environ["ONIX_NUBE"] = "1"

    @staticmethod
    def _nube_contesta(self_, datos, espera):
        if datos.get("accion") == "info":
            i = PN._tunel.info()
            return {"ok": True, "endpoint": i["endpoint"], "server_pub": i["server_pub"]}
        if datos.get("accion") == "revocar":
            return {"ok": True, "quitado": PN._tunel.revocar(datos.get("id"), datos["wg_pub"])}
        try:
            return PN._tunel.registrar(datos["id"], datos["wg_pub"], explicito=datos.get("vinculando") is True)
        except PermissionError as e:
            raise PermissionError(str(e))

    def _esperar_alta(self, pin_id, segundos=8):
        pc = PN.EnLaPC(self.cfg)
        t0 = time.time()
        while pin_id in pc.pendientes() and time.time() - t0 < segundos:
            time.sleep(0.1)
        return pin_id not in pc.pendientes()

    def test_en_tu_pc_vincular_no_espera_a_la_nube(self):
        def nube_lenta(self_, datos, espera):                        # la nube tarda más de lo que espera el Pin (12 s)
            time.sleep(4)
            return PuenteDeVerdad._nube_contesta(self_, datos, espera)
        self._en_la_pc(nube_lenta)
        try:
            codigo = self.puente.codigo_pin()["codigo"]
            pub = llave()
            t0 = time.time()
            c, r = self.pedir("/pin/vincular", "192.168.1.30", "POST", {"codigo": codigo, "id": "Onix-LENT", "wg_pub": pub})
            self.assertLess(time.time() - t0, 2.5)                    # contesta luego luego (antes esperaba a la nube)
            self.assertEqual(c, 200)
            self.assertEqual(r["token"], self.cfg["pin"]["token"])
            self.assertTrue(r.get("nube_pendiente"))
            self.assertTrue(self._esperar_alta("Onix-LENT"))           # y la nube lo dio de alta en segundo plano
            c, r2 = self.pedir("/pin/nube", "192.168.1.30", "POST", {"id": "Onix-LENT", "wg_pub": pub}, token=self.cfg["pin"]["token"])
            self.assertEqual(c, 200)
            self.assertTrue(r2["ok"])
            self.assertTrue(PN.ip_de_pin(r2["nube"]["ip"]))
            os.environ["ONIX_NUBE"] = "1"                              # y con eso entra por el túnel
            c, _ = self.pedir("/pin/walkie/amigos", r2["nube"]["ip"], token=r2["nube"]["token"])
            self.assertEqual(c, 200)
        finally:
            self._de_vuelta()

    def test_en_tu_pc_el_pin_se_conecta_aunque_la_nube_no_conteste(self):
        def no_contesta(self_, *a):
            raise OSError("sin red")
        self._en_la_pc(no_contesta)
        try:
            codigo = self.puente.codigo_pin()["codigo"]
            pub = llave()
            c, r = self.pedir("/pin/vincular", "192.168.1.30", "POST", {"codigo": codigo, "id": "Onix-DDDD", "wg_pub": pub})
            self.assertEqual(c, 200)
            self.assertEqual(r["token"], self.cfg["pin"]["token"])
            self.assertTrue(r.get("nube_pendiente"))
            c, r2 = self.pedir("/pin/nube", "192.168.1.30", "POST", {"id": "Onix-DDDD", "wg_pub": pub}, token=self.cfg["pin"]["token"])
            self.assertEqual((c, r2["ok"], r2.get("pendiente")), (200, False, True))
        finally:
            self._de_vuelta()

    def test_pin_nube_solo_para_el_par_amarrado(self):
        """Ataque: con el token de la casa, /pin/nube con una llave del atacante (o el nombre del Pin de verdad)."""
        self._en_la_pc(PuenteDeVerdad._nube_contesta)
        try:
            codigo = self.puente.codigo_pin()["codigo"]
            pub = llave()
            self.pedir("/pin/vincular", "192.168.1.30", "POST", {"codigo": codigo, "id": "Onix-AMAR", "wg_pub": pub})
            self.assertTrue(self._esperar_alta("Onix-AMAR"))
            antes = [(p["id"], p["pub"]) for p in PN._tunel.lista()]
            for pin_id, otra in (("Onix-AMAR", llave()), ("Onix-AJEN", llave()), ("Onix-AAAA", llave())):
                c, r = self.pedir("/pin/nube", "192.168.1.66", "POST", {"id": pin_id, "wg_pub": otra}, token=self.cfg["pin"]["token"])
                self.assertEqual(c, 200)
                self.assertFalse(r["ok"])
                self.assertTrue(r.get("sin_alta"))
            self.assertEqual([(p["id"], p["pub"]) for p in PN._tunel.lista()], antes)   # la nube no cambió nada
            c, _ = self.pedir("/pin/nube", "192.168.1.30", "POST", {"id": "Onix-AMAR", "wg_pub": pub}, token="malo")
            self.assertEqual(c, 401)
            # el par de verdad sí, y su llave del túnel no cambia de una vez a otra
            c, r1 = self.pedir("/pin/nube", "192.168.1.30", "POST", {"id": "Onix-AMAR", "wg_pub": pub}, token=self.cfg["pin"]["token"])
            c, r2 = self.pedir("/pin/nube", "192.168.1.30", "POST", {"id": "Onix-AMAR", "wg_pub": pub}, token=self.cfg["pin"]["token"])
            self.assertEqual(r1["nube"]["token"], r2["nube"]["token"])
        finally:
            self._de_vuelta()

    def test_la_nube_contesta_lo_publico_y_quitado(self):
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"accion": "info"}, app=True)
        self.assertEqual((c, r["endpoint"], r["server_pub"]), (200, "45.33.10.20:51820", LLAVE_SERVIDOR))
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"id": "Onix-NADIE", "wg_pub": llave()}, app=True)
        self.assertEqual(c, 409)                                       # no está, pero nadie lo quitó: NO es «quitado»
        self.assertTrue(r.get("no_esta") and r.get("reintenta") and not r.get("quitado"))
        pub = llave()
        PN._tunel.registrar("Onix-REVO", pub)
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"accion": "revocar", "id": "Onix-REVO", "wg_pub": pub}, app=True)
        self.assertEqual((c, r["ok"], r["quitado"]), (200, True, True))
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"id": "Onix-REVO", "wg_pub": pub}, app=True)
        self.assertEqual(c, 403)
        self.assertTrue(r.get("quitado"))                              # esa sí se quitó a propósito
        self.cfg["pin"]["nube"] = False
        c, r = self.pedir("/cel/pin/wg", "127.0.0.1", "POST", {"id": "Onix-AAAA", "wg_pub": llave()}, app=True)
        self.assertEqual(c, 403)
        self.assertTrue(r.get("apagado") and not r.get("quitado"))    # apagado no es «quitado»: tu PC no lo olvida

    def _vincular_en_la_pc(self, pin_id, pub=None):
        codigo = self.puente.codigo_pin()["codigo"]
        cuerpo = {"codigo": codigo, "id": pin_id}
        if pub:
            cuerpo["wg_pub"] = pub
        c, r = self.pedir("/pin/vincular", "192.168.1.30", "POST", cuerpo)
        self.assertEqual(c, 200)
        return r

    def test_vinculo_trae_la_huella_de_la_llave_que_llego(self):
        """N1: la app pregunta «¿ya se conectó?» y tu PC contesta la huella de la llave que llegó con tu código."""
        self._en_la_pc(PuenteDeVerdad._nube_contesta)
        try:
            pub = llave()
            self._vincular_en_la_pc("Onix-HUEL", pub)
            c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
            self.assertEqual((c, v["estado"], v["pin"], v["huella"]), (200, "listo", "Onix-HUEL", PN.huella_corta(pub)))
            self._vincular_en_la_pc("Onix-SINL")                       # sin llave (firmware viejo o nube apagada)
            c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
            self.assertEqual((v["estado"], v["huella"]), ("listo", ""))
            self._esperar_alta("Onix-HUEL")
        finally:
            self._de_vuelta()

    def test_no_era_mi_pin_lo_suelta_y_lo_quita_de_la_nube(self):
        """N1, ataque: alguien de tu Wi-Fi contestó el «ONIX?» del Pin, se quedó con el código y conectó SU llave con tu
        PC. La app enseña su huella, no coincide con la pantalla del Pin, dices que no: tu PC la suelta y la nube la quita."""
        self._en_la_pc(PuenteDeVerdad._nube_contesta)
        try:
            del_atacante = llave()
            self._vincular_en_la_pc("Onix-7F3A", del_atacante)
            self.assertTrue(self._esperar_alta("Onix-7F3A"))
            self.assertIn(del_atacante, [p["pub"] for p in PN._tunel.lista()])
            c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
            c, r = self.pedir("/cel/pin/rechazar", "127.0.0.1", "POST", {"huella": "0000 0000 0000 0000"}, app=True)
            self.assertEqual(c, 409)                                   # otra huella: no toca nada
            self.assertIn(del_atacante, [p["pub"] for p in PN._tunel.lista()])
            c, r = self.pedir("/cel/pin/rechazar", "127.0.0.1", "POST", {"huella": v["huella"]}, token=self.cfg["pin"]["token"])
            self.assertEqual(c, 403)                                   # con el token de la casa no: solo la app
            c, r = self.pedir("/cel/pin/rechazar", "127.0.0.1", "POST", {"huella": v["huella"]}, app=True)
            self.assertEqual((c, r["ok"], r["revocado"]), (200, True, True))
            self.assertNotIn(del_atacante, [p["pub"] for p in PN._tunel.lista()])
            with self.assertRaises(PermissionError):                   # revocada: nunca se da de alta sola
                PN._tunel.registrar("Onix-7F3A", del_atacante, explicito=False)
            c, r = self.pedir("/pin/nube", "192.168.1.66", "POST", {"id": "Onix-7F3A", "wg_pub": del_atacante},
                              token=self.cfg["pin"]["token"])
            self.assertTrue(r.get("sin_alta"))
            c, v = self.pedir("/cel/pin/vinculo", "127.0.0.1", "POST", {}, app=True)
            self.assertEqual(v["estado"], "rechazado")
            c, r = self.pedir("/cel/pin/rechazar", "127.0.0.1", "POST", {}, app=True)
            self.assertEqual(c, 409)                                   # ya no hay nada que quitar
        finally:
            self._de_vuelta()

    def test_rechazar_en_la_nube_sin_pc(self):
        c, r = self.pedir("/cel/pin/rechazar", "127.0.0.1", "POST", {"huella": "x"}, app=True)
        self.assertEqual(c, 400)

    def test_la_llave_de_la_casa_no_sale_sin_tailscale(self):
        """N3: el Walkie y lo que la nube le pasa a tu PC no mandan nada si la conexión no sale por Tailscale."""
        P = self.P
        falso = _SocketFalso(("192.168.1.66", 50000))
        viejo, de_verdad = NS._conectar, socket.create_connection
        NS._conectar = lambda direccion, timeout=None: falso

        def prohibido(*a, **k):
            raise AssertionError("se intentó una conexión de verdad sin pasar por nube_segura")
        socket.create_connection = prohibido
        self.addCleanup(setattr, socket, "create_connection", de_verdad)
        try:
            nube = type("N", (), {"_nube_walkie": lambda s: ("http://100.64.0.99:8780", "llave-de-la-nube")})()
            with self.assertRaises(Exception):
                P.PuentePin.walkie(nube, "GET", "amigos")
            pc = type("N", (), {"token": "de-la-casa", "puerto": 8766, "token_app": lambda s: "de-la-app"})()
            with self.assertRaises(NS.SalidaInsegura):
                P.PuentePin._a_la_pc(pc, "100.101.2.3", "POST", "/cel/caratulas", {})
            self.assertEqual(falso.mandado, b"")
            self.assertTrue(falso.cerrado)
        finally:
            NS._conectar = viejo

    # ---- con tu PC apagada: el Pin de verdad funciona por el túnel
    def _pin_en_el_tunel(self, rssi=-61):
        c, r = self.pedir("/pin/estado?v=-1", self.pin_a["ip"], token=self.pin_a["token"], extra={"X-Onix-Rssi": str(rssi)})
        self.assertEqual(c, 200)
        return r

    def test_encontrar_un_pin_que_habla_por_el_tunel(self):
        """«¿Dónde está mi Pin?» con tu PC apagada: la nube pone «Aquí estoy» y le llega al Pin en su consulta de siempre
        (/pin/estado), con las páginas bajando por el túnel."""
        self._pin_en_el_tunel()
        self.assertEqual(self.puente.encontrar(), "Listo, tu Pin está sonando. Dale clic a la perilla para callarlo.")
        r = self._pin_en_el_tunel()
        self.assertEqual((r["ojos"], r["texto"]), ("feliz", "Aquí estoy"))
        self.assertTrue(r["buscar"])                                    # el Pin suena (como «Buscar» del iPhone)
        self.assertEqual(r["pantalla"]["titulo"], "Aquí estoy")
        self.assertGreater(r["pantalla"]["segundos"], 0)
        for pagina in r["pantalla"]["paginas"]:                      # las páginas también bajan por el túnel
            self.assertTrue(pagina.startswith("/pin/imagen/"))
            c, cuerpo = self.pedir(pagina, self.pin_a["ip"], token=self.pin_a["token"])
            self.assertEqual((c, cuerpo[0]), (200, "imagen"))
            c, _ = self.pedir(pagina, self.pin_b["ip"], token=self.pin_a["token"])   # la llave de otro Pin no
            self.assertEqual(c, 401)

    def test_encontrar_sin_pin_ni_pc(self):
        self.puente.visto_tunel = 0.0
        self.assertEqual(self.puente.encontrar(), "Tu Pin no está conectado. Revisa que esté encendido y con Wi-Fi.")

    def test_encontrar_con_tu_pc_prendida_va_por_tailscale(self):
        """Si el Pin no está en el túnel y tu PC está prendida, se le pasa a ella, por nube_segura (y con Tailscale caído
        no sale la llave de la casa). Si el Pin sí está en el túnel, ni se le pregunta a tu PC."""
        falso = _SocketFalso(("192.168.1.66", 50000))
        viejo = NS._conectar
        conexiones = []
        NS._conectar = lambda d, timeout=None: conexiones.append(d) or falso
        self.puente._compus = lambda: [{"id": "pc", "nombre": "Tu PC", "ip": "100.101.2.3", "pin": False}]
        try:
            self.puente.visto_tunel = 0.0
            self.assertEqual(self.puente.encontrar(), "No pude buscar tu Pin. Intenta otra vez en un momento.")
            self.assertEqual((conexiones, falso.mandado), ([("100.101.2.3", self.puerto)], b""))
            conexiones.clear()
            self._pin_en_el_tunel()
            self.assertEqual(self.puente.encontrar(), "Listo, tu Pin está sonando. Dale clic a la perilla para callarlo.")
            self.assertEqual(conexiones, [])
        finally:
            del self.puente._compus
            NS._conectar = viejo

    def test_latido_de_la_nube_dice_si_el_pin_esta_en_el_tunel(self):
        """latidos.nube: pin_cerca solo con el Pin hablando por el túnel (y su señal); un /pin/* que no llegó por el
        túnel no cuenta."""
        self.puente.visto_tunel = 0.0
        self.assertEqual(self.puente.latido_pin()["pin_cerca"], False)
        self.pedir("/pin/estado?v=-1", "127.0.0.1", token=self.cfg["pin"]["token"], extra={"X-Onix-Rssi": "-40"})
        self.assertFalse(self.puente.latido_pin()["pin_cerca"])          # no vino por el túnel
        antes = time.time()
        self._pin_en_el_tunel(rssi=-67)
        lat = self.puente.latido_pin()
        self.assertEqual((lat["pin_cerca"], lat["pin_rssi"]), (True, -67))
        self.assertGreaterEqual(lat["pin_visto"], antes)
        self.puente.visto_tunel = time.time() - 80                       # se fue hace más de 75 s
        self.assertFalse(self.puente.latido_pin()["pin_cerca"])

    def test_latido_de_tu_pc(self):
        os.environ.pop("ONIX_NUBE", None)
        try:
            self.puente.conectado, self.puente.visto_tunel = 0.0, time.time()
            self.assertFalse(self.puente.latido_pin()["pin_cerca"])     # en tu PC el túnel no cuenta (no lo hay)
            self.pedir("/pin/estado?v=-1", "192.168.1.30", token=self.cfg["pin"]["token"], extra={"X-Onix-Rssi": "-55"})
            lat = self.puente.latido_pin()
            self.assertEqual((lat["pin_cerca"], lat["pin_rssi"]), (True, -55))
        finally:
            os.environ["ONIX_NUBE"] = "1"

    def test_el_latido_de_app_py_usa_latido_pin(self):
        """app.py _estado_nube (el latido de la PC y el de la nube): sin Qt, solo esa función con un Ónix de mentira."""
        import ast
        fuente = (RAIZ / "app.py").read_text(encoding="utf-8")
        f = next(n for n in ast.walk(ast.parse(fuente)) if isinstance(n, ast.FunctionDef) and n.name == "_estado_nube")
        espacio = {"VERSION": "prueba"}
        exec(compile(ast.Module([f], []), "app.py", "exec"), espacio)
        self._pin_en_el_tunel(rssi=-70)
        lat = espacio["_estado_nube"](type("O", (), {"pin": self.puente})())
        self.assertEqual((lat["pin_cerca"], lat["pin_rssi"]), (True, -70))
        self.assertIn("pin_visto", lat)
        lat = espacio["_estado_nube"](type("O", (), {"pin": None})())
        self.assertEqual((lat["pin_cerca"], lat["pin_rssi"], lat["pin_visto"]), (False, None, None))

    def test_conectar_sin_pc_explica_que_si_se_puede(self):
        viejo = "Prende tu PC: el Pin se conecta con ella."
        r = self.puente.codigo_pin({}, es_app=False)
        self.assertIn("app", r["error"])
        self.assertNotIn(viejo, r["error"])
        self.cfg["pin"]["nube"] = False
        r = self.puente.codigo_pin({}, es_app=True)
        self.assertIn("Usar la nube si mi PC está apagada", r["error"])
        self.cfg["pin"]["nube"] = True
        wg = PN._tunel.archivo_wg
        wg.rename(wg.with_suffix(".aparte"))
        try:
            r = self.puente.codigo_pin({}, es_app=True)
            self.assertIn("INSTALAR_TUNEL_PIN", r["error"])
        finally:
            wg.with_suffix(".aparte").rename(wg)

    def test_nada_le_habla_a_tu_pc_sin_nube_segura(self):
        """Todo lo que la nube le pasa a tu PC (texto, voz, archivos, grabaciones, encontrar) va por nube_segura.abrir."""
        fuente = (RAIZ / "nucleo" / "pin.py").read_text(encoding="utf-8")
        self.assertNotIn("urllib.request.urlopen(", fuente)
        self.assertNotIn("Tu PC está apagada y el Pin solo le hace caso a ella", fuente)

    def test_listas_de_confianza_no_incluyen_el_tunel(self):
        P = self.P
        self.assertFalse(P._de_confianza("10.77.0.5"))           # nunca los poderes de Tailscale / la app
        self.assertFalse(P._de_la_red("10.77.0.5"))              # en la nube no es «tu Wi-Fi»
        self.assertTrue(P._de_confianza("100.64.0.10"))
        os.environ.pop("ONIX_NUBE", None)
        try:
            self.assertTrue(P._de_la_red("10.77.0.5"))           # en tu PC, una red de casa con esas IPs sí lo es
            self.assertFalse(P._de_confianza("10.77.0.5"))
        finally:
            os.environ["ONIX_NUBE"] = "1"

    def test_cinco_llaves_malas_y_fuera(self):
        for _ in range(5):
            c, _ = self.pedir("/pin/walkie/amigos", "10.77.0.50", token="x" * 43)
            self.assertEqual(c, 401)
        c, _ = self.pedir("/pin/walkie/amigos", "10.77.0.50", token="x" * 43)
        self.assertEqual(c, 429)

    def test_estado_dice_si_puede_usar_la_nube(self):
        c, r = self.pedir("/pin/estado?v=-1", self.pin_a["ip"], token=self.pin_a["token"])
        self.assertEqual(c, 200)
        self.assertIs(r["nube"], True)
        self.assertEqual((r["nube_ep"], r["nube_srv"]), ("45.33.10.20:51820", LLAVE_SERVIDOR[:8]))   # dónde está la nube

    def test_media_con_la_llave_en_el_encabezado(self):
        c, _ = self.pedir("/pin/imagen/nada.jpg", self.pin_a["ip"], token=self.pin_a["token"])
        self.assertEqual(c, 404)                                      # pasó la revisión (solo no existe la imagen)


# ------------------------------------------------------------------ los scripts
@unittest.skipUnless(shutil.which("bash"), "sin bash (en Windows se prueban en la nube)")
class Scripts(unittest.TestCase):
    def test_sintaxis(self):
        for s in ("nube/instalar_wireguard.sh", "nube/onix-wg-pin"):
            r = subprocess.run(["bash", "-n", str(RAIZ / s)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{s}: {r.stderr}")

    @unittest.skipUnless(os.name == "posix", "el ayudante es de Linux")
    def test_ayudante_revisa_lo_que_le_pasan(self):
        """El ayudante de root con rutas de mentira y un wg/ip de mentira: solo acepta llaves e IPs del túnel."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            texto = (RAIZ / "nube/onix-wg-pin").read_text(encoding="utf-8")
            texto = (texto.replace("/etc/wireguard/wg-pin-pines.conf", str(d / "pines.conf"))
                     .replace("/run/onix-wg-pin.lock", str(d / "lock"))
                     .replace("/etc/wireguard/.wg-pin-pines.XXXXXX", str(d / ".pines.XXXXXX")))
            (d / "ayudante").write_text(texto, encoding="utf-8")
            bin_ = d / "bin"
            bin_.mkdir()
            vieja = llave()
            (bin_ / "ip").write_text("#!/bin/sh\nexit 0\n")
            (bin_ / "wg").write_text(f"#!/bin/sh\necho \"$@\" >> {d}/wg.log\n"
                                     f"[ \"$1 $3\" = \"show peers\" ] && echo {vieja}\nexit 0\n")
            for f in ("ip", "wg"):
                (bin_ / f).chmod(0o755)
            entorno = {**os.environ, "PATH": f"{bin_}:{os.environ.get('PATH', '')}"}

            def correr(entrada):
                return subprocess.run(["bash", str(d / "ayudante"), "sincronizar"], input=entrada, capture_output=True,
                                      text=True, env=entorno)
            a, b = llave(), llave()
            for malo in (f"{a} 10.77.0.1\n", f"{a} 10.77.1.2\n", f"{a} 10.77.0.2; rm -rf /\n", "hola 10.77.0.2\n",
                         f"{a} 10.77.0.2\n{b} 10.77.0.2\n", f"{a} 10.77.0.2\n{a} 10.77.0.3\n", f"$(id) 10.77.0.2\n"):
                r = correr(malo)
                self.assertEqual(r.returncode, 2, malo)
                self.assertFalse((d / "pines.conf").exists(), malo)
            r = correr(f"{a} 10.77.0.2\n{b} 10.77.0.3\n")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            conf = (d / "pines.conf").read_text()
            self.assertIn(f"PublicKey = {a}\nAllowedIPs = 10.77.0.2/32", conf)
            self.assertIn(f"PublicKey = {b}\nAllowedIPs = 10.77.0.3/32", conf)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE((d / "pines.conf").stat().st_mode), 0o600)
            log = (d / "wg.log").read_text()
            self.assertIn(f"set wg-pin peer {vieja} remove", log)            # el que ya no está, fuera
            self.assertIn(f"set wg-pin peer {a} allowed-ips 10.77.0.2/32", log)
            r = correr("")                                                   # lista vacía: todos fuera
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((d / "pines.conf").read_text(), "")



# ------------------------------------------------------------------ la huella y la contraseña: Pin, app y nube iguales
def _firmware():
    """La carpeta del firmware del Pin (para compilar include/huella.h). ONIX_FIRMWARE=<carpeta> si está en otro lado."""
    for c in (os.environ.get("ONIX_FIRMWARE"), RAIZ.parent / "fw" / "proto", RAIZ.parent / "proto", RAIZ.parent / "onix-pin"):
        if c and (Path(c) / "include" / "huella.h").is_file():
            return Path(c)
    return None


ORIGENES = [("http://100.64.0.10:8780", True), ("http://100.64.0.1", True), ("http://100.127.255.255:80", True),
            ("http://onix-nube", True), ("http://onix-nube:8780", True), ("http://ONIX-NUBE:8780", True),
            ("http://100.63.1.1:8780", False), ("http://100.128.0.1", False), ("http://192.168.1.66:8780", False),
            ("http://45.33.10.20:8780", False), ("http://onix-nube.tail1234.ts.net:8780", False),
            ("http://otra.ts.net", False), ("http://evil.com", False), ("https://100.64.0.10", False),
            ("https://onix-nube", False), ("http://[fd7a:115c:a1e0::1]:8780", False), ("http://onix_nube", False),
            ("http://localhost.", False)]
# solo los entiende el Pin (un navegador nunca los manda así en Origin)
ORIGENES_RAROS = [("http://user@onix-nube", False), ("http://onix-nube/x", False), ("http://onix-nube:", False),
                  ("http://onix-nube:123456", False), ("http://100.64.1", False), ("http://100.64.1.1.1", False),
                  ("http://100.064.1.1", True), ("http://1000.64.1.1", False), ("http://", False), ("ftp://onix-nube", False),
                  ("", False), ("http://onix-nube:80a", False), ("http://100.64.1.256", False)]


@unittest.skipUnless(shutil.which("g++") and _firmware(), "sin g++ o sin el firmware del Pin a un lado")
class HuellaEnElPin(unittest.TestCase):
    """Compila include/huella.h del firmware y lo compara con pin_nube y con lo que se espera."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "prueba.cpp").write_text(r"""
#include <stdio.h>
#include <stdlib.h>
#include "huella.h"
int main(int argc, char **argv) {
  char linea[512];
  while (fgets(linea, sizeof linea, stdin)) {
    linea[strcspn(linea, "\n")] = 0;
    if (!strncmp(linea, "H ", 2)) { char h[24]; puts(huella_corta(linea + 2, h, sizeof h) ? h : "-"); }
    else if (!strncmp(linea, "S ", 2)) {             // SHA-256 de unos bytes en hexadecimal
      uint8_t b[256], h[32]; size_t n = 0; const char *p = linea + 2;
      while (p[0] && p[1] && n < sizeof b) { char x[3] = {p[0], p[1], 0}; b[n++] = (uint8_t)strtol(x, 0, 16); p += 2; }
      huella_sha256(b, n, h);
      for (int i = 0; i < 32; i++) printf("%02x", h[i]);
      puts("");
    }
    else if (!strncmp(linea, "O ", 2)) puts(origen_de_tu_nube(linea + 2) ? "si" : "no");
    else if (!strncmp(linea, "C ", 2)) {             // bytes en hexadecimal
      uint8_t b[256]; size_t n = 0; const char *p = linea + 2;
      while (p[0] && p[1] && n < sizeof b) { char x[3] = {p[0], p[1], 0}; b[n++] = (uint8_t)strtol(x, 0, 16); p += 2; }
      char c[12]; puts(clave_ap(b, n, c, sizeof c) ? c : "-");
    }
  }
  return 0;
}
""", encoding="utf-8")
        cls.prog = d / "prueba"
        r = subprocess.run(["g++", "-std=c++17", "-Wall", "-Werror", "-I", str(_firmware() / "include"),
                            str(d / "prueba.cpp"), "-o", str(cls.prog)], capture_output=True, text=True)
        if r.returncode:
            raise AssertionError("no compiló huella.h: " + r.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def correr(self, lineas):
        r = subprocess.run([str(self.prog)], input="".join(x + "\n" for x in lineas), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        return r.stdout.splitlines()

    def test_huella_igual_que_la_nube(self):
        llaves = [llave() for _ in range(40)] + [base64.b64encode(b"\xff" * 32).decode(), base64.b64encode(b"\x00" * 32).decode()]
        salida = self.correr(["H " + k for k in llaves])
        self.assertEqual(salida, [PN.huella_corta(k) for k in llaves])
        self.assertEqual(self.correr(["H ", "H abc", "H ****AAAAAA", "H " + llave()[:43], "H " + llave()[:-1] + "A"]),
                         ["-"] * 5)

    def test_sha256(self):
        datos = [secrets.token_bytes(n) for n in (0, 1, 31, 32, 55, 56, 63, 64, 65, 119, 120, 127)]
        self.assertEqual(self.correr(["S " + d.hex() for d in datos]), [hashlib.sha256(d).hexdigest() for d in datos])

    def test_origen_de_la_app(self):
        casos = ORIGENES + ORIGENES_RAROS
        self.assertEqual(self.correr(["O " + o for o, _ in casos]), ["si" if ok else "no" for _, ok in casos])

    def test_clave_de_la_red(self):
        letras = "abcdefghjkmnpqrstuvwxyz"
        for _ in range(30):
            azar = secrets.token_bytes(64)
            (c,) = self.correr(["C " + azar.hex()])
            buenos = [b for b in azar if b < 230][:10]
            self.assertEqual(c, "".join(letras[b % 23] for b in buenos))
            self.assertEqual(len(c), 10)
            self.assertTrue(set(c) <= set(letras))
        self.assertEqual(self.correr(["C " + bytes([230, 255, 0, 231, 1, 2, 3, 4, 5, 6, 7, 8, 9]).hex()]), ["abcdefghjk"])
        self.assertEqual(self.correr(["C " + (bytes([250]) * 60 + bytes(9)).hex()]), ["-"])   # no alcanzó: otra vez


@unittest.skipUnless(shutil.which("node"), "sin node")
class HuellaEnLaApp(unittest.TestCase):
    """app_cel/src/huella.js con node: la misma huella que la nube y el Pin, y los mismos orígenes que el Pin acepta."""
    def node(self, codigo):
        js = (RAIZ / "app_cel" / "src" / "huella.js").resolve().as_uri()
        r = subprocess.run(["node", "--input-type=module", "-e", f"import * as H from {json.dumps(js)};\n{codigo}"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_huella(self):
        llaves = [llave() for _ in range(40)] + ["", "abc", "@@@@"]
        r = self.node(f"console.log(JSON.stringify({json.dumps(llaves)}.map(H.huellaCorta)))")
        self.assertEqual(r, [PN.huella_corta(k) for k in llaves])

    def test_sha256(self):
        datos = [secrets.token_bytes(n) for n in (0, 1, 31, 32, 55, 56, 63, 64, 65, 119, 120, 1000)]
        r = self.node(f"console.log(JSON.stringify({json.dumps([d.hex() for d in datos])}.map(h => "
                      "Array.from(H.sha256(Uint8Array.from(h.match(/../g) || [], x => parseInt(x, 16))), "
                      "b => b.toString(16).padStart(2, '0')).join(''))))")
        self.assertEqual(r, [hashlib.sha256(d).hexdigest() for d in datos])

    def test_origen(self):
        r = self.node(f"console.log(JSON.stringify({json.dumps([o for o, _ in ORIGENES])}.map(o => "
                      "{ const u = new URL(o); return H.origenParaElPin({protocol: u.protocol, hostname: u.hostname}); })))")
        self.assertEqual(r, [ok for _, ok in ORIGENES])


# ------------------------------------------------------------------ el instalador, con todo de mentira
_FALSO_IPTABLES = r"""#!/usr/bin/env python3
# iptables de mentira: guarda las reglas en un JSON y se queja como el de verdad (cadena que no existe, etc.)
import json, os, sys
nombre = os.path.basename(sys.argv[0])
ruta = os.path.join(os.environ["FAKE_ESTADO"], nombre + ".json")
fijas = {"filter": ["INPUT", "FORWARD", "OUTPUT"], "raw": ["PREROUTING", "OUTPUT"],
         "mangle": ["PREROUTING", "INPUT", "FORWARD", "OUTPUT", "POSTROUTING"]}
try:
    e = json.load(open(ruta))
except Exception:
    e = {t: {c: [] for c in cs} for t, cs in fijas.items()}
a = sys.argv[1:]
tabla = "filter"
if a[:1] == ["-t"]:
    tabla, a = a[1], a[2:]
t = e[tabla]
op, cadena, resto = a[0], a[1], a[2:]
def objetivo_ok(r):
    if "-j" in r:
        j = r[r.index("-j") + 1]
        return j in ("ACCEPT", "DROP", "RETURN", "REJECT") or j in t
    return True
def guardar():
    json.dump(e, open(ruta, "w"))
if op == "-N":
    if cadena in t: sys.exit(1)
    t[cadena] = []; guardar()
elif op == "-F":
    if cadena not in t: sys.exit(1)
    t[cadena] = []; guardar()
elif op == "-C":
    sys.exit(0 if cadena in t and " ".join(resto) in t[cadena] else 1)
elif op in ("-A", "-I"):
    if cadena not in t: sys.exit(1)
    pos = 0
    if op == "-I" and resto and resto[0].isdigit():
        pos, resto = int(resto[0]) - 1, resto[1:]
    if not objetivo_ok(resto): sys.exit(2)
    regla = " ".join(resto)
    if op == "-A": t[cadena].append(regla)
    else: t[cadena].insert(pos, regla)
    guardar()
else:
    sys.exit(2)
"""

_FALSO_NFP = r"""#!/usr/bin/env python3
# netfilter-persistent de mentira: «save» escribe rules.v4/rules.v6 como iptables-save
import json, os, sys
if os.environ.get("FAKE_NFP_FALLA"): sys.exit(1)
if sys.argv[1:] != ["save"]: sys.exit(2)
d = os.path.join(os.environ["ONIX_WG_RAIZ"], "etc", "iptables")
os.makedirs(d, exist_ok=True)
for nombre, archivo in (("iptables", "rules.v4"), ("ip6tables", "rules.v6")):
    try:
        e = json.load(open(os.path.join(os.environ["FAKE_ESTADO"], nombre + ".json")))
    except Exception:
        e = {}
    with open(os.path.join(d, archivo), "w") as f:
        if os.environ.get("FAKE_NFP_VACIO"): continue
        for tabla, cadenas in e.items():
            f.write("*" + tabla + "\n")
            for c in cadenas: f.write(":" + c + " - [0:0]\n")
            for c, reglas in cadenas.items():
                for r in reglas: f.write("-A " + c + " " + r + "\n")
            f.write("COMMIT\n")
"""

_FALSOS_SH = {
    # sudo de mentira: corre lo que le pidan como tu usuario, pero NUNCA toca rutas de verdad del sistema
    "sudo": 'while [ "${1:-}" = -n ]; do shift; done\n'
            'for a in "$@"; do case "$a" in /usr/local/sbin/*|/etc/*|/run/*) echo "sudo de mentira: no toco $a" >&2; exit 97;; esac; done\n'
            'exec env "$@"\n',
    "id": 'case "${1:-}" in -u) [ -n "${FAKE_ROOT:-}" ] && echo 0 || echo 1000;; -un) echo ubuntu;; *) echo "uid=1000(ubuntu)";; esac\n',
    "wg": 'case "${1:-}" in genkey) echo "$FAKE_PRIVADA";; pubkey) cat >/dev/null; echo "$FAKE_PUB";; *) exit 0;; esac\n',
    "systemctl": 'echo "$*" >> "$FAKE_ESTADO/systemctl.log"\n[ "${1:-}" = start ] && : > "$FAKE_ESTADO/arriba"\nexit 0\n',
    "ip": 'case "$*" in\n'
          '  "-4 route show default") echo "default via 10.0.0.1 dev ens3 proto dhcp src 10.0.0.5 metric 100";;\n'
          '  "link show wg-pin") [ -e "$FAKE_ESTADO/arriba" ] || exit 1; echo "9: wg-pin: <POINTOPOINT,UP>";;\n'
          '  *) echo "wg-pin UNKNOWN 10.77.0.1/24";;\nesac\n',
    "sysctl": 'echo 0\n',
    "curl": 'case "$*" in *169.254.169.254*) exit 22;; *ipify*) echo 45.33.10.20;; *) exit 6;; esac\n',
    "ss": 'exit 0\n',
    "apt-get": 'echo "apt-get de mentira: no debía instalar nada" >&2; exit 1\n',
}


@unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("visudo", path=os.environ.get("PATH", "") + ":/usr/sbin:/sbin"),
                     "el instalador es de Linux (y usa visudo)")
class Instalador(unittest.TestCase):
    """Corre nube/instalar_wireguard.sh entero con sudo, iptables, wg, etc. de mentira y todo en una carpeta aparte."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.raiz, self.casa, self.estado, bin_ = d / "raiz", d / "casa", d / "estado", d / "bin"
        for x in (self.raiz, self.casa, self.estado, bin_):
            x.mkdir()
        instalar, stat_ = shutil.which("install"), shutil.which("stat")
        visudo = shutil.which("visudo", path=os.environ.get("PATH", "") + ":/usr/sbin:/sbin")
        falsos = dict(_FALSOS_SH)
        # install/stat: sin cambiar de dueño (aquí no somos root de verdad) y diciendo «root:root» como en la nube
        falsos["install"] = None                                             # va en Python, abajo
        falsos["stat"] = (f'if [ "${{1:-}}" = -c ] && [ "${{2:-}}" = "%U:%G %a" ]; then echo "root:root $({stat_} -c %a "$3")"; '
                          f'else exec {stat_} "$@"; fi\n')
        falsos["visudo"] = f'exec {visudo} "$@"\n'
        for nombre, cuerpo in falsos.items():
            if cuerpo is not None:
                (bin_ / nombre).write_text("#!/bin/sh\n" + cuerpo)
        (bin_ / "install").write_text(
            "#!/usr/bin/env python3\nimport os, sys\na, salida, i = sys.argv[1:], [], 0\n"
            "while i < len(a):\n    if a[i] in ('-o', '-g'):\n        i += 2\n        continue\n    salida.append(a[i])\n    i += 1\n"
            f"os.execv({instalar!r}, [{instalar!r}] + salida)\n")
        for nombre, cuerpo in (("iptables", _FALSO_IPTABLES), ("ip6tables", _FALSO_IPTABLES), ("netfilter-persistent", _FALSO_NFP)):
            (bin_ / nombre).write_text(cuerpo)
        for f in bin_.iterdir():
            f.chmod(0o755)
        # antes había un enlace al ayudante en ~/onix: el instalador debe dejar una copia de root, no seguir el enlace
        viejo = d / "ayudante_viejo"
        viejo.write_text("#!/bin/sh\necho viejo\n")
        (self.raiz / "usr/local/sbin").mkdir(parents=True)
        (self.raiz / "usr/local/sbin/onix-wg-pin").symlink_to(viejo)
        self.viejo = viejo
        self.privada = "PRIVADA-DE-MENTIRA-" + secrets.token_hex(8)
        self.pub = llave()
        self.entorno = {k: v for k, v in os.environ.items() if not k.startswith(("ONIX_", "FAKE_"))}
        self.entorno.update({"PATH": f"{bin_}:{os.environ.get('PATH', '/usr/bin:/bin')}", "HOME": str(self.casa),
                             "ONIX_WG_RAIZ": str(self.raiz), "FAKE_ESTADO": str(self.estado),
                             "FAKE_PRIVADA": self.privada, "FAKE_PUB": self.pub})

    def tearDown(self):
        self.tmp.cleanup()

    def correr(self, **extra):
        r = subprocess.run(["bash", str(RAIZ / "nube" / "instalar_wireguard.sh")], capture_output=True, text=True,
                           env={**self.entorno, **extra}, timeout=120)
        self.assertNotIn(self.privada, r.stdout + r.stderr)                 # la llave privada nunca se imprime
        return r

    def reglas(self, nombre="iptables"):
        return json.loads((self.estado / f"{nombre}.json").read_text())

    def test_instala_todo_y_otra_vez_no_cambia_nada(self):
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("FALTA UN PASO", r.stdout)
        self.assertIn("Reserved public IPs", r.stdout)
        # la llave: de root, 600, y en wg-pin.conf solo su ruta
        llave_srv = self.raiz / "etc/wireguard/wg-pin.key"
        self.assertEqual(llave_srv.read_text().strip(), self.privada)
        self.assertEqual(stat.S_IMODE(llave_srv.stat().st_mode), 0o600)
        conf = (self.raiz / "etc/wireguard/wg-pin.conf").read_text()
        self.assertNotIn(self.privada, conf)
        self.assertIn("Address = 10.77.0.1/24", conf)
        # el ayudante: un archivo de verdad (no el enlace de antes), 755, igual que nube/onix-wg-pin
        ayudante = self.raiz / "usr/local/sbin/onix-wg-pin"
        self.assertFalse(ayudante.is_symlink())
        self.assertEqual(stat.S_IMODE(ayudante.stat().st_mode), 0o755)
        self.assertEqual(ayudante.read_text(), (RAIZ / "nube/onix-wg-pin").read_text().replace("\r\n", "\n"))
        self.assertEqual(self.viejo.read_text(), "#!/bin/sh\necho viejo\n")       # lo de ~/onix ni se tocó
        # sudo: solo esas dos órdenes del ayudante, archivo 440
        sudoers = self.raiz / "etc/sudoers.d/onix-wg-pin"
        self.assertEqual(stat.S_IMODE(sudoers.stat().st_mode), 0o440)
        lineas = [x for x in sudoers.read_text().splitlines() if x.strip() and not x.startswith("#")]
        self.assertEqual(lineas, ["ubuntu ALL=(root) NOPASSWD: /usr/local/sbin/onix-wg-pin sincronizar, "
                                  "/usr/local/sbin/onix-wg-pin estado"])
        # el firewall
        v4, v6 = self.reglas(), self.reglas("ip6tables")
        self.assertEqual(v4["raw"]["PREROUTING"][0], "-d 10.77.0.0/24 -j ONIX-WG-RAW")
        self.assertEqual(v4["raw"]["ONIX-WG-RAW"], ["-i wg-pin -j RETURN", "-i lo -j RETURN", "-j DROP"])
        self.assertIn("-i wg-pin -j ONIX-WG-PIN", v4["mangle"]["PREROUTING"])
        self.assertEqual(v4["mangle"]["ONIX-WG-PIN"][-1], "-j DROP")
        self.assertIn("-d 10.77.0.1/32 -p tcp --dport 8766 -j RETURN", v4["mangle"]["ONIX-WG-PIN"])
        self.assertEqual(sorted(v4["mangle"]["FORWARD"]), ["-i wg-pin -j DROP", "-o wg-pin -j DROP"])
        self.assertEqual(sorted(v4["filter"]["FORWARD"]), ["-i wg-pin -j DROP", "-o wg-pin -j DROP"])
        self.assertIn("-i ens3 -p udp --dport 51820 -j ACCEPT", v4["filter"]["INPUT"])
        self.assertFalse([x for x in v4["filter"]["INPUT"] if "51820" in x and "-i ens3" not in x])   # solo la pública
        self.assertIn("-i wg-pin -j DROP", v6["filter"]["INPUT"])
        self.assertEqual(sorted(v6["filter"]["FORWARD"]), ["-i wg-pin -j DROP", "-o wg-pin -j DROP"])
        self.assertIn("ONIX-WG-RAW", (self.raiz / "etc/iptables/rules.v4").read_text())
        # lo público para Ónix
        wg = json.loads((self.casa / ".onix/wg.json").read_text())
        self.assertEqual((wg["endpoint"], wg["server_pub"]), ("45.33.10.20:51820", self.pub))
        self.assertNotIn(self.privada, json.dumps(wg))
        log = (self.estado / "systemctl.log").read_text()
        self.assertIn("start wg-quick@wg-pin", log)
        # otra vez: todo igual, sin reglas repetidas ni reinicios de WireGuard
        r = self.correr()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.reglas(), v4)
        self.assertEqual(self.reglas("ip6tables"), v6)
        self.assertEqual(llave_srv.read_text().strip(), self.privada)          # la llave no cambia
        self.assertNotIn("restart", (self.estado / "systemctl.log").read_text())

    def test_si_no_se_guarda_el_firewall_para(self):
        r = self.correr(FAKE_NFP_FALLA="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("No pude guardar el firewall", r.stdout)
        self.assertFalse((self.casa / ".onix/wg.json").exists())               # no sigue como si nada

    def test_si_lo_guardado_no_trae_las_reglas_para(self):
        r = self.correr(FAKE_NFP_VACIO="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no trae ONIX-WG-PIN", r.stdout)

    def test_con_sudo_no(self):
        r = self.correr(FAKE_ROOT="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sin sudo", r.stdout)
        self.assertFalse((self.raiz / "etc").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
