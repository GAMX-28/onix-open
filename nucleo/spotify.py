"""Spotify con tu cuenta, por la API oficial.

Te conectas una sola vez (login de Spotify en el navegador, método PKCE: sin contraseñas ni secretos
guardados; Ónix solo guarda un permiso que puedes revocar en spotify.com/account/apps). Con eso Ónix
busca la canción exacta y la pone a sonar en tu Spotify de escritorio.

Spotify solo deja que otra app ponga a sonar música en cuentas Premium. Sin Premium, Ónix te abre la
canción exacta para que solo le des play.
"""
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger("onix")

ARCHIVO = Path.home() / ".onix" / "spotify.json"
LOGIN = Path.home() / ".onix" / "spotify_login.json"   # login en curso: sobrevive a un reinicio de Ónix
PERMISOS = ("user-read-playback-state user-modify-playback-state user-read-currently-playing "
            "playlist-read-private playlist-read-collaborative user-library-read user-library-modify")
TABLERO = "https://developer.spotify.com/dashboard"




def _plano(texto):
    import unicodedata
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", t).split()


def _mejor_pista(pistas, busqueda):
    """De los resultados, la que más se parece a lo que pediste (nombre y artista), no nomás la primera:
    Spotify a veces pone arriba otra canción."""
    pedidas = set(_plano(busqueda))
    if not pedidas:
        return pistas[0]

    def puntos(i_t):
        i, t = i_t
        nombre = set(_plano(re.sub(r"\s*[\(\-].*$", "", t.get("name", "")) or t.get("name", "")))
        artistas = set(w for a in t.get("artists", []) for w in _plano(a.get("name")))
        todo_nombre = bool(nombre) and nombre <= pedidas
        return (todo_nombre, len(nombre & pedidas) + len(artistas & pedidas), -i)

    return max(enumerate(pistas), key=puntos)[1]


def _portada_url(item):
    """La portada del álbum (o del podcast) más cercana a 300 px, o ""."""
    imgs = (item.get("album") or {}).get("images") or item.get("images") or (item.get("show") or {}).get("images") or []
    imgs = [x for x in imgs if x.get("url")]
    if not imgs:
        return ""
    return min(imgs, key=lambda x: abs((x.get("width") or 300) - 300))["url"]

class Spotify:
    def __init__(self, cfg, abrir):
        self.cfg = cfg
        self.abrir = abrir             # abre un link o un spotify: en la PC
        self.local = not os.environ.get("ONIX_NUBE")    # corre en una compu con su propia app de Spotify
        self._login = None             # (verificador, state) del login en curso

    # ------------------------------------------------------------ conexión
    def client_id(self):
        return str((self.cfg.get("spotify") or {}).get("client_id", "")).strip()

    def redirect(self):
        return f"http://127.0.0.1:{int(self.cfg.get('puerto', 8765))}/spotify"

    def _leer(self):
        try:
            return json.loads(ARCHIVO.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _guardar(self, datos):
        ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO.write_text(json.dumps(datos), encoding="utf-8")

    def _del_portal(self):
        """Clientes: Spotify de un toque con la app de GAMZ (el portal guarda el permiso y da tokens cortos)."""
        if self.client_id() and self._leer().get("refresh_token"):
            return None                        # la forma de siempre (tu propio Client ID) va primero
        try:
            from nucleo import claves_cel as CC
            return CC.conexion_token("spotify")
        except Exception:
            return None

    def conectado(self):
        return bool(self.client_id() and self._leer().get("refresh_token")) or bool(self._del_portal())

    def url_login(self):
        verificador = secrets.token_urlsafe(64)[:96]
        reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).decode().rstrip("=")
        estado = secrets.token_urlsafe(16)
        self._login = (verificador, estado)
        try:
            LOGIN.parent.mkdir(parents=True, exist_ok=True)
            LOGIN.write_text(json.dumps({"v": verificador, "s": estado, "t": time.time()}), encoding="utf-8")
        except Exception:
            pass
        log.info("Spotify: abrí el login en el navegador (client %s…)", self.client_id()[:6])
        return "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
            "client_id": self.client_id(), "response_type": "code", "redirect_uri": self.redirect(),
            "code_challenge_method": "S256", "code_challenge": reto, "state": estado, "scope": PERMISOS})

    def recibir_codigo(self, codigo, estado):
        """La página de regreso del login. True si quedó conectado."""
        login = self._login
        if not login:                                   # Ónix se reinició a la mitad: lo recupero del disco
            d = self.estado_login()
            if d.get("v") and time.time() - d.get("t", 0) < 900:
                login = (d["v"], d["s"])
        if not login or estado != login[1] or not codigo:
            log.warning("Spotify: regreso del login que no corresponde a uno iniciado por Ónix")
            return False
        verificador = login[0]
        self._login = None
        datos = self._pedir_token({"grant_type": "authorization_code", "code": codigo,
                                   "redirect_uri": self.redirect(), "code_verifier": verificador})
        return bool(datos)

    def estado_login(self):
        """El login en curso ({v, s, t}) o cómo terminó el último ({fin, ok, mensaje})."""
        try:
            return json.loads(LOGIN.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def terminar_login(self, ok, mensaje):
        """Marca el login como terminado (ya no se puede reusar) y deja el resultado para Ajustes."""
        self._login = None
        try:
            LOGIN.write_text(json.dumps({"fin": time.time(), "ok": bool(ok), "mensaje": mensaje}),
                             encoding="utf-8")
        except Exception:
            pass

    def resumen(self):
        """(texto, tono) para la etiqueta de Ajustes."""
        if not self.conectado():
            return "Sin conectar", "gris"
        if self._leer().get("cuenta") == "rechazada":
            return "Falta User Management", "amarillo"
        if not self.tiene_permiso("user-library-modify"):
            return "Reconecta para dar like", "amarillo"
        return "Conectado", "verde"

    def tiene_permiso(self, scope):
        """¿El login guardado incluye ese permiso? (los logins viejos no tienen el de dar like)"""
        dado = self._leer().get("scope")
        return dado is None or scope in dado.split()

    def desconectar(self):
        try:
            ARCHIVO.unlink()
        except OSError:
            pass

    def _pedir_token(self, campos):
        campos = {**campos, "client_id": self.client_id()}
        req = urllib.request.Request("https://accounts.spotify.com/api/token",
                                     urllib.parse.urlencode(campos).encode(),
                                     {"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                nuevo = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            log.warning("Spotify token: %s %s", e.code, e.read().decode("utf-8", "ignore")[:300])
            return None
        except Exception as e:
            self._sin_red(e, "token")
            return None
        datos = self._leer()
        datos["access_token"] = nuevo["access_token"]
        datos["vence"] = time.time() + int(nuevo.get("expires_in", 3600)) - 60
        if nuevo.get("refresh_token"):
            datos["refresh_token"] = nuevo["refresh_token"]
        if nuevo.get("scope") is not None:
            datos["scope"] = nuevo["scope"]          # para saber si hay que reconectar por un permiso nuevo
        self._guardar(datos)
        return datos

    def _sin_red(self, e, que):
        """Sin internet (o Spotify no contesta): un minuto sin volver a preguntar y un solo aviso en el log. Antes
        repetía la pregunta cada 20 s y llenaba el log mientras no había red."""
        self._pausa_red = time.time() + 60
        if not getattr(self, "_dijo_red", False):
            self._dijo_red = True
            log.warning("Spotify %s: %s (me espero un minuto)", que, e)

    def _token(self):
        if time.time() < getattr(self, "_pausa_red", 0):
            return None
        datos = self._leer()
        if not datos.get("refresh_token"):
            return self._del_portal()
        if datos.get("access_token") and time.time() < datos.get("vence", 0):
            return datos["access_token"]
        nuevo = self._pedir_token({"grant_type": "refresh_token", "refresh_token": datos["refresh_token"]})
        return nuevo and nuevo["access_token"]

    def _api(self, metodo, ruta, params=None, cuerpo=None):
        """(código HTTP, json) de la API de Spotify."""
        token = self._token()
        if not token:
            return 401, {}
        url = "https://api.spotify.com/v1" + ruta + ("?" + urllib.parse.urlencode(params) if params else "")
        req = urllib.request.Request(url, json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                                     method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                texto = r.read().decode("utf-8")
                self._dijo_red = False
                return r.status, (json.loads(texto) if texto.strip() else {})
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8") or "{}")
            except Exception:
                return e.code, {}
        except Exception as e:
            self._sin_red(e, f"{metodo} {ruta}")
            return 0, {}

    def _marcar_cuenta(self, cuenta):
        datos = self._leer()
        if datos:
            datos["cuenta"] = cuenta
            self._guardar(datos)

    def revisar_cuenta(self):
        """Después de conectar: ¿Spotify deja usar la app y la cuenta es Premium? Regresa el texto a mostrar."""
        codigo, yo = self._api("GET", "/me")
        if codigo == 403:
            log.warning("Spotify /me 403: %s", yo)
            self._marcar_cuenta("rechazada")
            return ("Spotify rechazó a Ónix: en la app de developer.spotify.com, entra a User Management y "
                    "agrega el correo de tu cuenta de Spotify. Luego dale Conectar otra vez.")
        if codigo != 200:
            self._marcar_cuenta("ok")
            return "Conectado, pero Spotify no contestó bien. Prueba pedir una canción."
        plan = (yo or {}).get("product")       # desde feb 2026 Spotify ya no lo manda a apps en modo desarrollo
        log.info("Spotify: conectado como %s (%s)", (yo or {}).get("display_name", "?"), plan or "plan no informado")
        self._marcar_cuenta("ok")
        if plan and plan != "premium":         # sin el dato no adivino: si no es Premium, lo sabré al dar play
            return ("Spotify conectado, pero tu cuenta no es Premium: Spotify no deja que otra app ponga música "
                    "a sonar, así que te abriré la canción exacta para que le des play.")
        return "Spotify conectado. Ya puedo poner tus canciones."

    # ------------------------------------------------------------ música
    def _dispositivo(self, esperar=0):
        """El Spotify donde sonará: el que ya está activo, si no tu PC. Espera a que aparezca si lo acabo de abrir."""
        fin = time.time() + esperar
        while True:
            _, datos = self._api("GET", "/me/player/devices")
            disp = datos.get("devices", []) if isinstance(datos, dict) else []
            elegido = (next((d for d in disp if d.get("is_active")), None)
                       or next((d for d in disp if d.get("type") == "Computer"), None)
                       or (disp[0] if disp else None))
            if elegido or time.time() >= fin:
                return elegido
            time.sleep(1)

    def reproducir(self, busqueda):
        """Pone a sonar la canción. Regresa el texto para contestarte, o None si Spotify no está conectado."""
        if not self.conectado():
            return None
        # "la canción de Déjalo", "una rola de El Tri": lo que se busca es lo de después
        limpio = re.sub(r"^(?:la\s+|una\s+|el\s+)?(?:canci[oó]n|rola|tema|m[uú]sica)(?:\s+(?:de|que\s+se\s+llama|llamada))?\s+",
                        "", busqueda.strip(), flags=re.I)
        busqueda = limpio or busqueda
        codigo, datos = self._api("GET", "/search", {"q": busqueda, "type": "track", "limit": 10})
        if codigo == 401:
            return None
        if codigo == 403:
            log.warning("Spotify /search 403: %s", datos)
            self.abrir("spotify:search:" + urllib.parse.quote(busqueda))
            return ("Te dejé la búsqueda en Spotify. Spotify está rechazando a Ónix: agrega tu correo en User "
                    "Management de tu app en developer.spotify.com (y la app necesita que tu cuenta sea Premium)")
        pistas = (datos.get("tracks") or {}).get("items", []) if isinstance(datos, dict) else []
        if not pistas:
            return f"No encontré {busqueda} en Spotify"
        t = _mejor_pista(pistas, busqueda)
        nombre = f'{t["name"]} de {", ".join(a["name"] for a in t.get("artists", []))}'
        if self.local:                                 # en esta compu: directo en su app, no en otro aparato
            try:
                from nucleo import acciones as A
                if A.spotify_instalado() and A.tocar_cancion(t["uri"], t["name"]) == "sonando":
                    return f"Poniendo {nombre}"
            except Exception as e:
                log.info("Spotify local: %s", e)
        disp = self._dispositivo()
        if not disp:                                   # Spotify cerrado: ábrelo y espera a que se conecte
            self.abrir("spotify:")
            disp = self._dispositivo(esperar=12)
        if not disp:
            self.abrir(t["uri"])
            return f"Abrí {nombre} en Spotify; no se conectó a tiempo, dale play"
        codigo, datos = self._api("PUT", "/me/player/play", {"device_id": disp["id"]}, {"uris": [t["uri"]]})
        if codigo in (200, 202, 204):
            return f"Poniendo {nombre}"
        razon = ((datos or {}).get("error") or {}).get("reason", "") if isinstance(datos, dict) else ""
        self.abrir(t["uri"])                           # al menos te la dejo abierta
        if codigo == 403 or razon == "PREMIUM_REQUIRED":
            return (f"Te abrí {nombre}; Spotify solo deja que otra app la ponga a sonar con Premium, "
                    "así que dale play tú")
        return f"Te abrí {nombre} en Spotify, dale play"

    def buscar_link(self, busqueda):
        """Sin cuenta conectada: la canción exacta con el token de la app de GAMZ (solo buscar). (nombre, link, uri, titulo) o None."""
        try:
            from nucleo import claves_cel as CC
            token = CC.conexion_token("spotify_app")
        except Exception:
            token = None
        if not token:
            return None
        limpio = re.sub(r"^(?:la\s+|una\s+|el\s+)?(?:canci[oó]n|rola|tema|m[uú]sica)(?:\s+(?:de|que\s+se\s+llama|llamada))?\s+",
                        "", busqueda.strip(), flags=re.I) or busqueda
        url = "https://api.spotify.com/v1/search?" + urllib.parse.urlencode({"q": limpio, "type": "track", "limit": 10, "market": "MX"})
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}), timeout=12) as r:
                datos = json.loads(r.read() or b"{}")
        except Exception as e:
            log.info("Spotify (buscar con la app): %s", e)
            return None
        pistas = (datos.get("tracks") or {}).get("items", [])
        if not pistas:
            return None
        t = _mejor_pista(pistas, limpio)
        nombre = f'{t["name"]} de {", ".join(a["name"] for a in t.get("artists", []))}'
        return (nombre, (t.get("external_urls") or {}).get("spotify") or f"https://open.spotify.com/track/{t['id']}",
                t["uri"], t["name"])

    # ------------------------------------------------------------ más control
    def _sin_conexion(self):
        return ("Spotify no está conectado; conéctalo en Ajustes > Cuenta" if not self.client_id() or not
                self.conectado() else None)

    def _error_player(self, codigo, datos, que="eso"):
        razon = ((datos or {}).get("error") or {}).get("reason", "") if isinstance(datos, dict) else ""
        if codigo == 404 or razon == "NO_ACTIVE_DEVICE":
            return "No hay ningún Spotify sonando ahorita; ábrelo o ponle play primero"
        if codigo == 403 or razon == "PREMIUM_REQUIRED":
            return f"Spotify solo deja hacer {que} desde otra app con Premium"
        if codigo == 401:
            return "Se venció la conexión con Spotify; vuelve a conectarlo en Ajustes > Cuenta"
        return f"Spotify no me dejó hacer {que} ({codigo})"

    def actual(self):  # noqa: D401
        """{"nombre", "artistas", "uri", "sonando", "album"} de lo que suena en tu Spotify, o None."""
        if not self.conectado():
            return None
        codigo, datos = self._api("GET", "/me/player/currently-playing")
        if codigo != 200 or not isinstance(datos, dict) or not datos.get("item"):
            return None
        t = datos["item"]
        return {"nombre": t.get("name", "?"), "artistas": ", ".join(a["name"] for a in t.get("artists", [])) or
                (t.get("show") or {}).get("name", ""), "uri": t.get("uri", ""), "sonando": bool(datos.get("is_playing")),
                "album": (t.get("album") or {}).get("name", ""), "portada": _portada_url(t)}

    def control(self, que):
        """siguiente / anterior / pausa (pausa o sigue) en el Spotify que esté sonando. True si Spotify lo hizo."""
        if not self.conectado():
            return False
        if que == "siguiente":
            codigo, _ = self._api("POST", "/me/player/next")
        elif que == "anterior":
            codigo, _ = self._api("POST", "/me/player/previous")
        elif que == "pausa":
            a = self.actual()
            codigo, _ = self._api("PUT", "/me/player/pause" if a and a["sonando"] else "/me/player/play")
        else:
            return False
        return codigo in (200, 202, 204)

    def me_gusta(self):
        """Guarda la canción que suena en tus Me gusta."""
        falta = self._sin_conexion()
        if falta:
            return falta
        if not self.tiene_permiso("user-library-modify"):
            return ("Para darle like necesito un permiso nuevo: en Ajustes > Cuenta dale Conectar a Spotify otra vez "
                    "(es un clic)")
        a = self.actual()
        if not a or not a["uri"].startswith("spotify:track:"):
            return "No hay ninguna canción sonando en tu Spotify"
        codigo, datos = self._api("PUT", "/me/library?" + urllib.parse.urlencode({"uris": a["uri"]}))
        if codigo in (200, 201, 204):
            return f"Le di like a {a['nombre']}"
        if codigo == 403:
            return ("Spotify no me dejó: en Ajustes > Cuenta dale Conectar a Spotify otra vez para darle el permiso "
                    "de guardar canciones")
        return self._error_player(codigo, datos, "like")

    def aleatorio(self, si=True):
        falta = self._sin_conexion()
        if falta:
            return falta
        codigo, datos = self._api("PUT", "/me/player/shuffle?state=" + ("true" if si else "false"))
        if codigo in (200, 202, 204):
            return "Aleatorio activado" if si else "Quité el aleatorio"
        return self._error_player(codigo, datos, "el aleatorio")

    def repetir(self, modo="track"):
        """modo: track (esta canción), context (la lista) u off."""
        falta = self._sin_conexion()
        if falta:
            return falta
        codigo, datos = self._api("PUT", "/me/player/repeat?state=" + modo)
        if codigo in (200, 202, 204):
            return {"track": "Repitiendo esta canción", "context": "Repitiendo la lista", "off": "Ya no se repite"}[modo]
        return self._error_player(codigo, datos, "repetir")

    def _buscar_pista(self, busqueda):
        codigo, datos = self._api("GET", "/search", {"q": busqueda, "type": "track", "limit": 1})
        pistas = (datos.get("tracks") or {}).get("items", []) if isinstance(datos, dict) else []
        return pistas[0] if pistas else None

    def a_la_cola(self, busqueda):
        falta = self._sin_conexion()
        if falta:
            return falta
        t = self._buscar_pista(busqueda)
        if not t:
            return f"No encontré {busqueda} en Spotify"
        nombre = f'{t["name"]} de {", ".join(a["name"] for a in t.get("artists", []))}'
        codigo, datos = self._api("POST", "/me/player/queue?" + urllib.parse.urlencode({"uri": t["uri"]}))
        if codigo in (200, 202, 204):
            return f"Formé {nombre} para después de esta"
        return self._error_player(codigo, datos, "la cola")

    def _mis_playlists(self):
        todas, url = [], "/me/playlists"
        for offset in range(0, 200, 50):
            codigo, datos = self._api("GET", url, {"limit": 50, "offset": offset})
            items = (datos or {}).get("items", []) if codigo == 200 and isinstance(datos, dict) else []
            todas += [p for p in items if p]
            if len(items) < 50:
                break
        return todas

    def playlist(self, nombre):
        """Pone una playlist tuya (o tus Me gusta, o una pública si no tienes una con ese nombre)."""
        import difflib
        import unicodedata

        def n(t):
            t = unicodedata.normalize("NFD", (t or "").lower())
            return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn" and (c.isalnum() or c == " ")).split())

        falta = self._sin_conexion()
        if falta:
            return falta
        q = n(nombre)
        contexto, titulo = None, None
        if q in ("me gusta", "mis me gusta", "canciones que me gustan", "favoritas", "mis favoritas", "liked",
                 "liked songs", "tus me gusta", "mis canciones", "mis canciones favoritas"):
            codigo, yo = self._api("GET", "/me")
            if codigo == 200 and yo.get("id"):
                contexto, titulo = f"spotify:user:{yo['id']}:collection", "tus Me gusta"
        if not contexto:
            mias = self._mis_playlists()
            nombres = {n(p.get("name")): p for p in mias}
            elegida = nombres.get(q) or next((p for k, p in nombres.items() if q and q in k), None)
            if not elegida:
                parecido = difflib.get_close_matches(q, nombres, n=1, cutoff=0.6)
                elegida = nombres[parecido[0]] if parecido else None
            if elegida:
                contexto, titulo = elegida["uri"], f"tu playlist {elegida['name']}"
        if not contexto:                              # no es tuya: una pública que se llame así
            codigo, datos = self._api("GET", "/search", {"q": nombre, "type": "playlist", "limit": 5})
            pls = [p for p in ((datos or {}).get("playlists") or {}).get("items", []) if p] if codigo == 200 else []
            if pls:
                contexto, titulo = pls[0]["uri"], f"la playlist {pls[0]['name']}"
        if not contexto:
            return f"No encontré la playlist {nombre}"
        disp = self._dispositivo()
        if not disp:
            self.abrir("spotify:")
            disp = self._dispositivo(esperar=12)
        if not disp:
            self.abrir(contexto)
            return f"Te abrí {titulo} en Spotify, dale play"
        codigo, datos = self._api("PUT", "/me/player/play", {"device_id": disp["id"]}, {"context_uri": contexto})
        if codigo in (200, 202, 204):
            return f"Poniendo {titulo}"
        self.abrir(contexto)
        return f"Te abrí {titulo}; " + self._error_player(codigo, datos, "ponerla").lower()
