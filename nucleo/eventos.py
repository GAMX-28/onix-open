"""Bitácora de Ónix para la nube y el dashboard.

Cada orden que atiende Ónix queda como un evento: de dónde vino (voz en la PC, el Pin, la app, teclado), qué
dijiste, quién la resolvió (el cerebro rápido sin Claude, o Claude y con qué modelo), cuánto tardó y, si vino del
Pin, cómo llegó el audio (segundos, nivel del micrófono, señal de Wi-Fi).

Se guarda primero aquí, en eventos.db junto a config.json, y un hilo lo sube al servidor de la nube cuando hay uno
configurado (config.json > "nube": {"url": ..., "token": ...}). Si no hay internet o el servidor está apagado, se
queda guardado y se sube después. El mismo hilo manda un latido para que el servidor sepa que la PC está prendida.

No usa Claude ni gasta nada: es solo SQLite y una petición HTTP pequeña.
"""
import json
import logging
import os
import platform
import sqlite3
import threading
import time
import urllib.request
import uuid
from pathlib import Path

from nucleo import nube_segura as NS
from nucleo import rutas

log = logging.getLogger("onix")

_DB = rutas.DATOS / "eventos.db"
DISPOSITIVO = "nube" if os.environ.get("ONIX_NUBE") else "pc"     # la copia del servidor no se hace pasar por tu PC
_candado = threading.Lock()
_COLUMNAS = ("id", "t", "origen", "texto", "via", "modelo", "herramientas", "acciones", "ms_total",
             "ms_whisper", "respuesta", "pin", "pin_seg", "pin_nivel", "pin_rssi", "dispositivo")


def _con():
    c = sqlite3.connect(_DB, timeout=5)
    c.execute("""CREATE TABLE IF NOT EXISTS eventos (
        id TEXT PRIMARY KEY, t REAL, origen TEXT, texto TEXT, via TEXT, modelo TEXT, herramientas TEXT,
        acciones TEXT, ms_total INTEGER, ms_whisper INTEGER, respuesta TEXT, pin INTEGER, pin_seg REAL,
        pin_nivel REAL, pin_rssi INTEGER, dispositivo TEXT, enviado INTEGER DEFAULT 0)""")
    c.execute("CREATE INDEX IF NOT EXISTS eventos_enviado ON eventos(enviado)")
    return c


def registrar(**campos):
    """Guarda un evento. Nunca truena: si algo falla, solo lo anota en el log."""
    try:
        e = {k: campos.get(k) for k in _COLUMNAS}
        e["id"] = e["id"] or uuid.uuid4().hex
        e["t"] = e["t"] or time.time()
        e["dispositivo"] = e["dispositivo"] or DISPOSITIVO
        for k in ("herramientas", "acciones"):
            if isinstance(e[k], (list, tuple)):
                e[k] = ",".join(str(x) for x in e[k] if x)
        e["texto"] = (e["texto"] or "")[:500]
        e["respuesta"] = (e["respuesta"] or "")[:500]
        with _candado, _con() as c:
            c.execute(f"INSERT OR IGNORE INTO eventos ({','.join(_COLUMNAS)}) VALUES ({','.join('?' * len(_COLUMNAS))})",   # sql-seguro: _COLUMNAS fija
                      [e[k] for k in _COLUMNAS])
        _avisar.set()
    except Exception as ex:
        log.debug("eventos.registrar: %s", ex)


def recientes(n=50):
    with _candado, _con() as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM eventos ORDER BY t DESC LIMIT ?", (n,))]


# ------------------------------------------------------------------ subir a la nube
_avisar = threading.Event()


_contestadas = 0                # cuántas veces contestó la nube al hilo que sube: así se sabe si una vuelta habló con ella


def _contesto():
    global _contestadas
    _contestadas += 1


def _post(url, token, ruta, datos, espera=8):
    req = urllib.request.Request(url.rstrip("/") + ruta, data=json.dumps(datos).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    # por http solo por Tailscale, y revisado ya conectado: con Tailscale apagado no sale la llave sin cifrar
    with NS.abrir(req, timeout=espera) as r:
        return json.loads(r.read() or b"{}")


def _latido(url, token, datos):
    """POST /api/latido. La nube de un cliente contesta con su plan (si puede pensar y su tope): se guarda aquí."""
    r = _post(url, token, "/api/latido", datos)
    _contesto()
    if isinstance(r, dict) and r.get("plan"):
        try:
            from nucleo import plan as PLAN
            PLAN.poner(r["plan"])
        except Exception:
            pass
    return r


def _ip_tailscale():
    """La dirección de esta PC en Tailscale (100.x), para que la nube le pase las órdenes del iPhone."""
    import shutil
    import socket
    import subprocess
    import sys
    if sys.platform == "darwin":
        from nucleo import mac as MAC
        return MAC.ip_tailscale()
    exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try:
        r = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ip = (r.stdout or "").split()[0] if (r.stdout or "").strip() else ""
        if ip.startswith("100."):
            return ip
    except Exception:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            a, b = (int(x) for x in ip.split(".")[:2])
            if a == 100 and 64 <= b <= 127:
                return ip
    except Exception:
        pass
    return None


class Subidor(threading.Thread):
    """Sube lo pendiente cada pocos segundos y manda el latido de la PC. estado_extra() da lo que se quiera
    reportar en el latido (Pin conectado, su señal, uso de Claude)."""

    AVISAR_TRAS = 15 * 60              # si la nube no contesta en 15 min (y sí hay internet), te avisa en la app
    # Despertar de mantenimiento (5.92): una compu dormida despierta sola unos 3 o 4 min cada 15 o 20 (el mantenimiento
    # de Windows; la Mac con Power Nap). Si en ese rato latía como «pc», la nube y la app le pasaban todo y lo perdían
    # al volverse a dormir: la app cambiaba de la compu a la nube cada rato y una tarjeta de permiso nunca apareció
    DORMIDA_S = 60                     # una espera de 10 s que tardó más que esto: estuvo dormida (como el vigilante)
    DORMIDA_VUELTA_S = 300             # una vuelta entera sin marcar: se durmió a media petición. Despierta no pasa (a
                                       # los 5 min el vigilante reinicia a Ónix por el aviso a la nube atorado)
    MARGEN_TOCADA_S = 15               # lo que el sistema cuente como «uso» al despertar (segundos después) no es alguien
    MANTENIMIENTO_MAX_S = 10 * 60      # los del log duraban 3 a 5 min: más sin que nadie la toque, late normal

    def __init__(self, cfg, estado_extra=lambda: {}, avisar=None, relevo=False):
        super().__init__(daemon=True, name="onix-nube")
        # relevo (tu segunda compu, la Mac): solo late como «tu PC» cuando tu PC no está latiendo. Así la app del cel
        # y el Pin funcionan con la compu que esté prendida; cuando tu PC regresa, la Mac se hace a un lado.
        self.relevo = relevo
        # cuándo mandé yo el último latido. Se guarda en disco: al reiniciar Ónix, el latido que la nube tenía era el
        # de esta misma compu y se confundía con el de tu PC (tardaba ~45 s en volver a atender la app del cel)
        self._mi_latido = self._leer_mi_latido() if relevo else 0.0
        self._atiendo = None           # True / False: para avisar en el log solo cuando cambia
        self.cfg = cfg
        self.estado_extra = estado_extra
        self.avisar = avisar           # función (texto) que te manda un aviso a la app (solo en la PC)
        self.ultimo_ok = None          # cuándo contestó bien el servidor por última vez
        self.error = None
        self.caida_desde = None        # desde cuándo no contesta
        self.avisada = False
        self.ultima_vuelta = time.time()   # el vigilante revisa que este hilo no se quede atorado
        # Tus compus (nucleo/compus.py): con una nube que ya las conoce, ELLA decide quién atiende (el orden que
        # pongas en la app); con una nube vieja (sin /api/compu) se queda la regla de antes: PC primero, Mac relevo
        self.registro = None           # None: no sé todavía; False: nube vieja; True: la nube lleva la lista
        self.atiende = None            # lo que dijo la nube: ¿esta compu atiende la app, el Pin y las alarmas?
        self.yo = None                 # {"id", "nombre", "orden"}: cómo me conoce la nube
        self.quitada = False           # la quitaste en App › Tus compus: no atiende ni suena
        self.al_comando = None         # función (comando) para «reiniciar» / «actualizar» desde App › Tus compus
        self.ajustes_para_subir = None  # función () -> dict: lo compartible de tu config (solo la compu principal)
        self._ajustes_subidos = (None, 0.0)
        self.sin_usar = None           # función () -> segundos sin teclado ni mouse (app.py: segundos_sin_usar_pc)
        self._desperto = None          # cuándo noté que despertó (None: no se ha dormido, o ya la usaron)
        self.dormida = False           # despertó sola y nadie la ha tocado: no late ni suena

    @staticmethod
    def _hay_internet():
        import socket
        for host in (("1.1.1.1", 443), ("8.8.8.8", 443)):
            try:
                socket.create_connection(host, timeout=4).close()
                return True
            except OSError:
                pass
        return False

    def _revisar_caida(self, ok):
        """Te avisa una vez si la nube se cae (con tu internet bien) y otra cuando regresa."""
        if DISPOSITIVO != "pc" or not self.avisar:
            return
        if ok:
            if self.avisada:
                mins = int((time.time() - (self.caida_desde or time.time())) // 60)
                self._mandar(f"La nube de Ónix ya volvió (estuvo sin contestar unos {mins} min).")
            self.caida_desde, self.avisada = None, False
            return
        if self.caida_desde is None:
            self.caida_desde = time.time()
        if not self.avisada and time.time() - self.caida_desde >= self.AVISAR_TRAS and self._hay_internet():
            self.avisada = True
            self._mandar("La nube de Ónix no contesta desde hace 15 minutos. Mientras, la app del cel y el Atajo no "
                         "van a funcionar. " + self._que_revisar())

    def _que_revisar(self):
        """Qué revisar cuando la nube no contesta, según por dónde le habla esta compu (Tor o Tailscale)."""
        url = self._destino()[0] or ""
        from urllib.parse import urlparse
        try:
            onion = NS.es_onion(urlparse(url).hostname)
        except ValueError:
            onion = False
        if onion:
            return ("Esta compu le habla por Tor: si en el log dice que Tor no encontró su dirección, el servidor o su "
                    "Tor están apagados. Para volver a la ruta normal: bash TOR_MAC.command apagar.")
        if url.startswith("https://"):
            return "Revisa tu internet; si está bien, el servidor puede estar apagado."
        return "Revisa que Tailscale esté prendido en tu PC; si sí, el servidor de Oracle puede estar apagado."

    def _mandar(self, texto):
        try:
            self.avisar(texto)
        except Exception as ex:
            log.debug("aviso de la nube: %s", ex)

    def _extras(self, limite=5):
        """Lo extra del latido (Pin, uso de Claude) con tiempo límite: si algo de eso se atora, el latido sale
        igual (si no, tu nube creía que tu PC estaba apagada)."""
        caja = {}

        def sacar():
            try:
                caja["d"] = self.estado_extra() or {}
            except Exception as ex:
                log.debug("latido extra: %s", ex)
        h = threading.Thread(target=sacar, daemon=True, name="latido-extra")
        h.start()
        h.join(limite)
        if h.is_alive():
            if not getattr(self, "_extra_trabado", False):
                log.warning("Latido: lo del Pin/uso de Claude se atoró; mando el latido sin eso")
            self._extra_trabado = True
            return {}
        self._extra_trabado = False
        return dict(caja.get("d") or {})

    _ARCHIVO_RELEVO = Path.home() / ".onix" / "relevo.json"

    def _leer_mi_latido(self):
        try:
            return float(json.loads(self._ARCHIVO_RELEVO.read_text(encoding="utf-8")).get("t") or 0)
        except (OSError, ValueError, AttributeError):
            return 0.0

    def _guardar_mi_latido(self):
        try:
            self._ARCHIVO_RELEVO.parent.mkdir(parents=True, exist_ok=True)
            self._ARCHIVO_RELEVO.write_text(json.dumps({"t": self._mi_latido}), encoding="utf-8")
        except OSError:
            pass

    def _me_toca(self, url, token):
        """Relevo: ¿late esta compu? Sí, si nadie más ha latido como tu PC en los últimos 45 s."""
        try:
            req = urllib.request.Request(url.rstrip("/") + "/api/pc", headers={"Authorization": f"Bearer {token}"})
            with NS.abrir(req, timeout=5) as r:
                hace = json.loads(r.read() or b"{}").get("hace")
        except Exception as ex:
            log.debug("relevo: %s", ex)
            return bool(self._atiendo)              # sin saber: como estaba
        ahora = time.time()
        if hace is None or float(hace) > 45:
            toca = True                             # tu PC no está latiendo
        else:
            ultimo = ahora - float(hace)           # cuándo fue el último latido de «tu PC»
            toca = self._mi_latido > 0 and ultimo <= self._mi_latido + 2   # ese último fue el mío: sigo yo
        if toca != self._atiendo:
            log.info("Relevo: %s", "tu PC no está; esta compu atiende la app del cel y el Pin" if toca
                     else "tu PC está prendida; ella atiende la app del cel y el Pin")
            self._atiendo = toca
        return toca

    def puede_sonar(self):
        """¿Suenan aquí las alarmas y recordatorios? Con la lista de compus: solo en la que atiende. Con una nube vieja,
        la regla de antes (la PC siempre; la Mac solo de relevo). Sin nube: aquí sí (es la única). Despierta sola sin
        nadie (mantenimiento): no, la que atiende o la nube (como una compu de relevo, con su respaldo)."""
        if self.quitada or self.dormida:
            return False
        if self.registro and self.atiende is not None:
            return bool(self.atiende)
        if self.relevo:
            return bool(self._atiendo)
        return True

    def _notar_si_durmio(self, antes_espera, ahora):
        """Como el vigilante: si la espera de 10 s tardó más de un minuto, la compu estuvo dormida. También si la vuelta
        entera pasó de 5 min (se durmió a media petición a la nube). Guarda cuándo despertó."""
        if DISPOSITIVO != "pc":
            return
        if ahora - antes_espera > self.DORMIDA_S or ahora - self.ultima_vuelta > self.DORMIDA_VUELTA_S:
            self._desperto = ahora
            log.info("Nube: la compu despertó (estuvo dormida unos %d min)", int((ahora - self.ultima_vuelta) // 60))

    def _segundos_sin_usar(self):
        """Segundos sin teclado ni mouse, o None si no se sabe (entonces late normal, como antes)."""
        if self.sin_usar is None:
            return None
        try:
            return float(self.sin_usar())
        except Exception as ex:
            log.debug("sin usar: %s", ex)
            return None

    def _dormida_sin_nadie(self, ahora=None):
        """¿Despertó sola (mantenimiento de Windows, Power Nap) y nadie la ha tocado desde entonces? Sí mientras lleve
        sin teclado ni mouse al menos lo que lleva despierta (con margen). En cuanto alguien la usa, o si ya lleva
        10 min despierta, vuelve a lo normal. Una compu que nunca se durmió (la Mac mini de servidor) nunca entra aquí,
        aunque nadie la toque en horas."""
        ahora = time.time() if ahora is None else ahora
        if self._desperto is None:
            return self._poner_dormida(False)
        desde = ahora - self._desperto
        if desde > self.MANTENIMIENTO_MAX_S:
            self._desperto = None
            return self._poner_dormida(False, "lleva 10 min despierta")
        sin_usar = self._segundos_sin_usar()
        if sin_usar is None or sin_usar + self.MARGEN_TOCADA_S < desde:
            self._desperto = None
            return self._poner_dormida(False, "alguien la está usando")
        return self._poner_dormida(True)

    def _poner_dormida(self, dormida, por=""):
        if dormida != self.dormida:
            if dormida:
                log.info("Nube: la compu despertó sola y nadie la usa; no late como prendida (así no se lleva la app)")
            else:
                log.info("Nube: %s; vuelve a latir normal", por)
        self.dormida = dormida
        return dormida

    def _registrar(self, url, token, extra):
        """Late en /api/compu. Regresa True/False (¿atiendo?) o None si la nube es vieja (no conoce /api/compu)."""
        import hashlib
        import urllib.error
        from nucleo import compus as CO
        cuerpo = CO.registro(extra)
        if self.ajustes_para_subir:
            try:
                aj = self.ajustes_para_subir() or {}
            except Exception as ex:
                log.debug("ajustes compartidos: %s", ex)
                aj = {}
            h = hashlib.sha256(json.dumps(aj, sort_keys=True, default=str).encode()).hexdigest()
            if aj and (h != self._ajustes_subidos[0] or time.time() - self._ajustes_subidos[1] > 6 * 3600):
                cuerpo["ajustes"] = aj                     # solo cuando cambian (o cada 6 h): no en cada latido
                self._ajustes_pend = h
        try:
            r = _post(url, token, "/api/compu", cuerpo)
            _contesto()
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                _contesto()                                # contestó (que no conoce la ruta): la nube está viva
                if self.registro is not False:
                    log.info("Compus: tu nube todavía no tiene la lista de compus (versión vieja); sigo como antes")
                self.registro = False
                return None
            raise
        if "ajustes" in cuerpo:
            self._ajustes_subidos = (getattr(self, "_ajustes_pend", None), time.time())
        if not isinstance(r, dict) or "atiende" not in r:
            self.registro = False
            return None
        if self.registro is not True:
            log.info("Compus: tu nube lleva la lista de compus; ella decide quién atiende")
        self.registro = True
        self.quitada = bool(r.get("quitada"))
        self.yo = {"id": cuerpo["id"], "nombre": r.get("nombre") or cuerpo.get("equipo"), "orden": r.get("orden")}
        toca = bool(r.get("atiende")) and not self.quitada
        if toca != self.atiende:
            log.info("Compus: %s", "esta compu atiende la app, el Pin y las alarmas" if toca else
                     f"atiende {r.get('atiende_nombre') or 'otra compu'}; esta queda de relevo")
        self.atiende = toca
        self._atiendo = toca                      # lo de antes lo sigue leyendo (Pin, app.py)
        cmd = r.get("comando")
        if cmd in ("reiniciar", "actualizar") and self.al_comando:
            log.info("Compus: me pidieron «%s» desde la app", cmd)
            threading.Thread(target=self.al_comando, args=(cmd,), daemon=True, name="compu-comando").start()
        return toca

    def _llave_gamz(self, url, token):
        """La compu de un cliente piensa con la llave de la API de Alex (viene de su nube, solo en memoria): se pide
        al arrancar y cada 6 horas; si la nube ya no la da (se la quitaron), deja de usarla. La nube de Alex no da
        ninguna y aquí no pasa nada."""
        if DISPOSITIVO != "pc" or time.time() < getattr(self, "_llave_t", 0):
            return
        self._llave_t = time.time() + 6 * 3600
        try:
            r = _post(url, token, "/api/llave_gamz", {})
        except Exception as e:
            self._llave_t = time.time() + 300           # sin red o nube vieja: se vuelve a intentar en 5 min
            log.debug("llave gamz: %s", e)
            return
        from nucleo import llave_gamz as LG
        tenia = bool(LG.llave())
        LG.poner((r or {}).get("llave") or "")
        if bool(LG.llave()) != tenia:
            log.info("Claude de esta compu: %s", "la API de GAMZ (por tu nube)" if LG.llave() else "tu propia cuenta")

    def _destino(self):
        n = self.cfg.get("nube") or {}
        if not n.get("url"):                      # o en nube_conexion.json, junto a config.json
            try:
                n = json.loads((rutas.DATOS / "nube_conexion.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                n = {}
        return (n.get("url") or "").strip(), (n.get("token") or "").strip()

    def run(self):
        siguiente_latido = 0
        ts_ip, ts_cuando = None, 0
        primera = True
        while True:
            if not primera:                        # la primera vuelta va de inmediato: la app ve a esta compu ya
                antes_espera = time.time()
                _avisar.wait(timeout=10)
                self._notar_si_durmio(antes_espera, time.time())
            primera = False
            _avisar.clear()
            self.ultima_vuelta = time.time()
            url, token = self._destino()
            if not url or not token:
                continue
            antes = _contestadas
            try:
                self._llave_gamz(url, token)
                # despierta sola sin nadie: no late, ni en /api/compu (ahí le ganaría el turno a la compu que sí está
                # prendida) ni como «segunda» (pisaría el latido de la otra). La nube ya la da por dormida
                dormida = DISPOSITIVO == "pc" and self._dormida_sin_nadie()
                if (not dormida and time.time() >= siguiente_latido and DISPOSITIVO == "pc"
                        and self.registro is not False):
                    if time.time() - ts_cuando > (600 if ts_ip else 30):
                        ts_ip, ts_cuando = _ip_tailscale(), time.time()
                    extra = self._extras()
                    if ts_ip:
                        extra["ts_ip"] = ts_ip
                    toca = self._registrar(url, token, {**extra, "version": extra.get("version", "")})
                    if toca is not None:
                        yo = self.yo or {}
                        marca = {"compu_id": yo.get("id"), "nombre": yo.get("nombre"), "equipo": nombre_equipo()}
                        if toca:
                            # late como «pc»: la app, el Pin y el Atajo le llegan a esta. relevo = no es la primera del
                            # orden (la app enseña «Mac mini atendiendo» en vez de «PC en línea»)
                            _latido(url, token, {"dispositivo": "pc", **extra, **marca,
                                                               "relevo": (yo.get("orden") or 0) > 0})
                            self._mi_latido = time.time()
                            if self.relevo:
                                self._guardar_mi_latido()
                        else:
                            _latido(url, token, {"dispositivo": "segunda", **extra, **marca})
                        siguiente_latido = time.time() + 15
                if not dormida and time.time() >= siguiente_latido and self.relevo and not self._me_toca(url, token):
                    siguiente_latido = time.time() + 15     # tu PC está: no me hago pasar por ella
                    # ...pero sí digo que estoy, como «segunda» (con mi IP de Tailscale): si el Pin le habla a esta
                    # compu la app lo ve cerca, y desde App › Tu PC puedes escoger ver esta pantalla
                    if time.time() - ts_cuando > 600:
                        ts_ip, ts_cuando = _ip_tailscale(), time.time()
                    _latido(url, token, {"dispositivo": "segunda", "equipo": nombre_equipo(), "ts_ip": ts_ip,
                                                       **self._extras()})
                if not dormida and time.time() >= siguiente_latido:
                    extra = self._extras()
                    # la IP de Tailscale: cada 10 min, o cada 30 s si no la encontré (Tailscale apagado un rato)
                    if DISPOSITIVO == "pc" and time.time() - ts_cuando > (600 if ts_ip else 30):
                        ts_ip, ts_cuando = _ip_tailscale(), time.time()
                        if self.relevo:
                            log.info("Relevo: mi IP de Tailscale es %s", ts_ip or "(no la encontré: la app no me va a llegar)")
                    if ts_ip:
                        extra["ts_ip"] = ts_ip
                    if self.relevo:
                        extra["relevo"] = True                  # la app enseña «Mac atendiendo», no «PC en línea»
                    _latido(url, token, {"dispositivo": DISPOSITIVO, "equipo": nombre_equipo(), **extra})
                    self._mi_latido = time.time()
                    if self.relevo:
                        self._guardar_mi_latido()
                    siguiente_latido = time.time() + 15
                self._subir(url, token)
                if self.error and _contestadas == antes:
                    # venía fallando y en esta vuelta no tocaba latir ni había nada que subir: no se sabe si la nube
                    # ya volvió. Antes esto contaba como «otra vez en línea»: con la nube caída el log decía que
                    # volvía cada 30 s y el aviso de «tu nube no contesta desde hace 15 minutos» nunca salía, porque
                    # cada vuelta vacía reiniciaba la cuenta (visto el 4 y el 8 dic 2026). Se sabrá en el siguiente latido
                    continue
                if self.error:
                    log.info("Nube: otra vez en línea")
                self.ultimo_ok, self.error = time.time(), None
                self._revisar_caida(True)
            except Exception as ex:
                if str(ex) != self.error:
                    log.info("Nube: no pude subir (%s), lo guardo y reintento", ex)
                self.error = str(ex)
                siguiente_latido = time.time() + 30
                self._revisar_caida(False)

    def _subir(self, url, token):
        while True:
            self.ultima_vuelta = time.time()       # cada lote cuenta como vuelta: mucho atraso no es estar trabado
            with _candado, _con() as c:
                c.row_factory = sqlite3.Row
                filas = [dict(r) for r in c.execute(
                    "SELECT * FROM eventos WHERE enviado = 0 ORDER BY t LIMIT 200")]
            if not filas:
                return
            for f in filas:
                f.pop("enviado", None)
            _post(url, token, "/api/eventos", {"eventos": filas}, espera=15)
            _contesto()
            with _candado, _con() as c:
                c.executemany("UPDATE eventos SET enviado = 1 WHERE id = ?", [(f["id"],) for f in filas])
            if len(filas) < 200:
                return


_subidor = None


def arrancar(cfg, estado_extra=lambda: {}, avisar=None, relevo=False):
    global _subidor
    if _subidor is None:
        _subidor = Subidor(cfg, estado_extra, avisar, relevo=relevo)
        _subidor.start()
    return _subidor


def destino():
    """(url, token) de la nube de esta PC, o ("", "")."""
    return Subidor({"nube": {}}, None)._destino() if _subidor is None else _subidor._destino()


def pedir(ruta, espera=10):
    """GET a tu nube con el token de esta PC. El JSON que conteste, o None si no hay nube o no contestó."""
    try:
        url, token = destino()
        if not url or not token:
            return None
        req = urllib.request.Request(url.rstrip("/") + ruta, headers={"Authorization": f"Bearer {token}"})
        with NS.abrir(req, timeout=espera) as r:
            return json.loads(r.read() or b"null")
    except Exception as ex:
        log.info("Nube %s: %s", ruta, ex)
        return None


def nube_por_ssh():
    """¿Esta PC también entra por SSH al servidor (la instalación de Alex)? Ahí las grabaciones y los pendientes
    viajan por SSH. Una PC de cliente no tiene esa llave: habla con SU nube solo por HTTP con su token.
    Se puede forzar con "nube_ssh": true/false en config.json; si no, la de Alex es la que usa el puerto 8780."""
    try:
        cfg = json.loads(rutas.CONFIG.read_text(encoding="utf-8"))
        if "nube_ssh" in cfg:
            return bool(cfg["nube_ssh"])
    except (OSError, ValueError):
        pass
    from urllib.parse import urlparse
    url, _ = destino()
    try:
        return bool(url) and urlparse(url).port == 8780
    except ValueError:
        return False


_NOMBRE_EQUIPO = None


def nombre_equipo():
    """El nombre de esta compu como la conoces: Ajustes pin.nombre_pc si lo pusiste; en la Mac el de Compartir
    («Mac mini de Alex»); en Windows el nombre del equipo. La app y el Pin lo enseñan («Conectado a ...»)."""
    global _NOMBRE_EQUIPO
    if _NOMBRE_EQUIPO:
        return _NOMBRE_EQUIPO
    nombre = ""
    try:
        cfg = json.loads(rutas.CONFIG.read_text(encoding="utf-8"))
        nombre = str((cfg.get("pin") or {}).get("nombre_pc") or "").strip()
    except (OSError, ValueError, AttributeError):
        pass
    if not nombre and platform.system() == "Darwin":
        try:
            import subprocess
            nombre = subprocess.run(["scutil", "--get", "ComputerName"], capture_output=True, text=True,
                                    timeout=5).stdout.strip()
        except Exception:
            nombre = ""
    if not nombre:
        nombre = os.environ.get("COMPUTERNAME") or platform.node().split(".")[0]
    _NOMBRE_EQUIPO = (nombre or "tu PC")[:28]
    return _NOMBRE_EQUIPO


# ------------------------------------------------------------------ cosas que la PC y la nube comparten
def compartido(clave, valor=None, espera=5):
    """Sin valor: lo que hay guardado en la nube para esa clave (o None si no hay nube o no contesta).
    Con valor: lo guarda. Sirve para que la PC y la nube no te avisen dos veces lo mismo."""
    try:
        url, token = destino()
        if not url or not token:
            return None
        if valor is None:
            from urllib.parse import quote
            req = urllib.request.Request(url.rstrip("/") + "/api/compartido?clave=" + quote(clave),
                                         headers={"Authorization": f"Bearer {token}"})
            with NS.abrir(req, timeout=espera) as r:
                return json.loads(r.read() or b"{}").get("valor")
        _post(url, token, "/api/compartido", {"clave": clave, "valor": valor}, espera=espera)
        return True
    except Exception as ex:
        log.debug("compartido %s: %s", clave, ex)
        return None
