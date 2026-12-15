"""El conmutador del Walkie de Ónix: pasa notas de voz entre Pins (y la app del cel) de personas que se aceptaron.

Uno solo por servidor, compartido por todos los clientes (cada quien con su Ónix en la nube). Escucha solo en
127.0.0.1: los servidores de cada cliente (nube/servidor.py) le hablan aquí con su cuenta y su llave. Nunca queda
expuesto a internet.

    ~/onix/.venv/bin/python nube/walkie_hub.py         (lo deja corriendo nube/instalar_walkie.sh como servicio)

Qué guarda (en ~/onix-walkie, fuera de la carpeta de Ónix para que las actualizaciones no lo toquen):
  cuentas        una por Ónix (cliente), con su nombre y el color de sus ojos
  invitaciones   un código de 8 letras que dura 24 h y sirve una sola vez (va en el QR y en el link)
  amigos         quién aceptó a quién (siempre de los dos lados)
  mensajes       quién, para quién, cuándo, cuánto dura y si ya lo oyeron. El audio (MP3) se borra 10 min después
                 de que lo oyen, o a las 24 h si nunca llegó.

Rutas (todas con X-Walkie-Cuenta y X-Walkie-Llave, menos /registrar y /salud):
  POST /registrar {"nombre"}           -> {"id", "llave"}        una cuenta nueva (solo desde este servidor)
  POST /perfil {"nombre", "color"}
  GET  /amigos                         -> {"yo": {...}, "amigos": [{"id", "nombre", "color", "visto", "pendientes"}]}
  POST /invitar                        -> {"codigo", "expira"}
  POST /aceptar {"codigo"}             -> {"amigo": {...}}        acepta una invitación (o un texto que la traiga)
  POST /quitar {"id"}
  POST /mandar?para=ID                 cuerpo: el audio (wav, mp3, m4a/mp4, webm, ogg) -> {"id", "dur"}
  GET  /bandeja?desde=T&espera=S       -> {"ahora", "mensajes": [...]}  los de las últimas 24 h con ese amigo o
                                        todos; con espera, se queda hasta S segundos a que llegue uno nuevo para ti
  GET  /audio/ID.mp3                   el audio (solo para quien lo mandó o a quien se lo mandaron)
  POST /oido {"id"}
  POST /borrar {"con": ID}             borra la plática con esa persona solo de tu lado (a ella le queda la suya)

Grupos del Walkie (cifrados de extremo a extremo con MLS; el contrato completo está en docs/GRUPOS.md):
  /grupos/*                            grupos, miembros (admin, activo, pendiente, salió), códigos, KeyPackages por
                                       dispositivo, la bitácora de cada grupo (seq y época), Welcome por dispositivo
                                       y blobs. El hub solo guarda y entrega paquetes cifrados: nunca los abre ni los
                                       escribe en el log.
"""
import base64
import hashlib
import hmac
import io
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


class _ServidorLimitado(ThreadingHTTPServer):
    """Hilos con tope: un montón de conexiones a la vez (o colgadas a propósito) ya no tumba el servidor; las de más
    reciben 503 al instante y se cierran."""
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, *a, maximo=256, **k):
        self._cupo = threading.BoundedSemaphore(maximo)
        super().__init__(*a, **k)

    def process_request(self, request, client_address):
        if not self._cupo.acquire(blocking=False):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 2\r\n"
                                b"Connection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._cupo.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._cupo.release()

class _PeticionMala(ValueError):
    """Algo que mandó el cliente no sirve (cuerpo, tamaño, JSON): se contesta con este código, sin traza. «extra» va
    junto al error en la respuesta (p. ej. {"motivo": "epoca", "epoca": 7} en un 409 de los grupos)."""
    def __init__(self, codigo=400, texto="Petición inválida", extra=None):
        super().__init__(texto)
        self.codigo, self.texto, self.extra = codigo, texto, extra or {}


def _objeto(crudo, defecto=b"{}"):
    """El cuerpo JSON de una petición, que tiene que ser un objeto ({...}); si no, _PeticionMala (400)."""
    v = json.loads(crudo or defecto)
    if not isinstance(v, dict):
        raise _PeticionMala(400, "Se esperaba un objeto JSON")
    return v


def _igual(a, b):
    """Comparación en tiempo constante que nunca revienta: con texto no ASCII (un token raro en una cabecera)
    hmac.compare_digest(str, str) lanzaba TypeError antes de revisar la llave."""
    a = a if isinstance(a, (bytes, bytearray)) else str(a if a is not None else "").encode("utf-8", "surrogatepass")
    b = b if isinstance(b, (bytes, bytearray)) else str(b if b is not None else "").encode("utf-8", "surrogatepass")
    return hmac.compare_digest(a, b)


PUERTO = int(os.environ.get("ONIX_WALKIE_PUERTO") or 8770)
CARPETA = Path(os.environ.get("ONIX_WALKIE_DIR") or (Path.home() / "onix-walkie"))
AUDIOS = CARPETA / "audios"
DB = CARPETA / "walkie.db"
MAX_AUDIO = 6 * 1024 * 1024          # unos 90 s de PCM 16 kHz; el Pin y la app cortan a los 60 s
DURA_INVITACION = 24 * 3600
COLORES = ("#B8A1FF", "#8FB6F4", "#7FD6A4", "#F5D35C", "#F29A8E", "#EDE8DF")
# para la invitación: sin 0/O ni 1/I/L, que se confunden al dictarlo
LETRAS = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"

# Grupos del Walkie (docs/GRUPOS.md, 1 dic 2026)
BLOBS = CARPETA / "grupos_blobs"     # las notas de voz cifradas de los grupos (carpeta 0700, archivos 0600)
MAX_PAQUETE = 64 * 1024              # un paquete MLS: Commit, Welcome, KeyPackage o mensaje de aplicación
MAX_BLOB = 6 * 1024 * 1024           # una nota de voz cifrada (60 s de WAV 16 kHz mono son unos 1.9 MB)
MAX_JSON_GRUPOS = 2 * 1024 * 1024    # 20 KeyPackages, o un Commit y 5 Welcome de 64 KB, en base64, caben de sobra
MAX_LLAVES = 20                      # KeyPackages guardados por dispositivo
MAX_DISPOSITIVOS = 5                 # dispositivos por cuenta
MAX_MIEMBROS = 50                    # por grupo, activos y pendientes
MAX_GRUPOS = 100                     # grupos por cuenta (activa o pendiente): que nadie llene la base creando grupos
MAX_INVITACIONES = 20                # códigos vivos por grupo
MAX_BLOBS_CUENTA = 500 * 1024 * 1024  # blobs vivos por cuenta: unas 250 notas de un minuto
# Lo que el hub olvida («Qué ve tu nube», docs/GRUPOS.md, 2 dic 2026). Quién mandó cada paquete de un grupo solo se
# guarda RECUERDA_REMITENTE segundos, lo justo para no avisarle a nadie de sus propios mensajes; el barrido lo borra
# cada BARRIDO_S, así que dura como mucho RECUERDA_REMITENTE + BARRIDO_S (15 min). Los cels no lo necesitan: saben
# quién mandó cada mensaje por su firma MLS. Y los blobs (fotos y notas de voz) se guardan sin dueño desde el principio.
RECUERDA_REMITENTE = 600
BARRIDO_S = 300
MENSAJES_MIN = 30                    # por minuto por cuenta: mandar, aprobar, quitar, paquetes y blob
COMMITS_MIN = 6                      # Commits aceptados por minuto por grupo (cada uno sube la época)
ACCIONES_MIN = 60                    # por minuto por cuenta: llaves, crear, invitar, unirse, rechazar, salir y ttl
# bytes de paquetes MLS por cuenta por día (UTC): con 30 por minuto de 64 KB una sola cuenta podía guardar unos 19 GB
# en un grupo de 7 días. Un texto pesa unos cientos de bytes y la voz va en blobs, así que 64 MB no estorban a nadie
MAX_BYTES_DIA = 64 * 1024 * 1024
TTLS = (3600, 86400, 604800)         # 1 h, 24 h o 7 días
TTL_FABRICA = 604800
BANDEJA_MAX = 500                    # mensajes por respuesta de la bandeja; con más, "mas": true
BANDEJA_BYTES = 4 * 1024 * 1024      # y bytes de datos por respuesta (en base64 son unos 5.3 MB)
ESPERA_MAX = 25.0                    # segundos que se queda una bandeja o los avisos esperando (la nube corta a 40)
# esperas largas abiertas por cuenta (bandeja y avisos de grupos; aparte, /bandeja del walkie de siempre). Una sola
# cuenta con 200 esperas dejaba sin hilos al hub de todos (hallazgo del auditor). Eran 4 («la app, la compu y el Pin»),
# pero la app sola ocupa 2 (la lista y el chat abierto) y cada compu prendida otra: con la PC, la Mac y el cel ya no
# cabía un segundo dispositivo y le tocaba 429 en cada vuelta (día de la Expo, 4 dic 2026). 8: dos dispositivos con la
# app y hasta cuatro compus
MAX_ESPERAS = 8
GETS_MIN = 120                       # GET de grupos por minuto por cuenta (lista, bandeja, avisos y blob)
TROZO = 64 * 1024                    # los blobs pasan de 64 KB en 64 KB: nada junta 6 MB en memoria
DURA_LLAVE = 30 * 86400              # un KeyPackage sin usar en 30 días se borra (la app publica nuevos)
DURA_DISPOSITIVO = 30 * 86400        # un dispositivo que no se asoma en 30 días deja libre su lugar (y sus llaves)
DURA_SALIDA = 7 * 86400              # la fila de quien salió (y ya lo quitaron) le dice 7 días a su app que salió
DURA_WELCOME = 7 * 86400             # un Welcome que su dispositivo nunca confirma con ack se borra a los 7 días
MAX_ACK = 50                         # Welcome que se confirman en una bandeja

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("onix-walkie")
_candado = threading.RLock()
_nuevo = threading.Condition()        # despierta a quien espera en /bandeja cuando llega un mensaje


def con():
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    # lo que se borra (mensajes, llaves, Welcome vencidos) se sobrescribe con ceros en el archivo: antes seguía en las
    # páginas libres de walkie.db aunque la limpieza ya lo hubiera borrado (1 dic 2026, hallazgo del auditor)
    c.execute("PRAGMA secure_delete = ON")
    return c


def _base_privada():
    """walkie.db y sus archivos de al lado (-journal, -wal, -shm) solo para el dueño (0600), también si ya existían
    con 0644: con umask 022 quedaba legible para otros usuarios del servidor (la carpeta era 0700, el archivo no;
    hallazgo del auditor). SQLite crea el journal con los mismos permisos que la base."""
    DB.parent.mkdir(parents=True, exist_ok=True)
    if not DB.exists():
        os.close(os.open(DB, os.O_WRONLY | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600))   # vacía = base nueva
    for ruta in [DB] + [DB.with_name(DB.name + x) for x in ("-journal", "-wal", "-shm")]:
        try:
            os.chmod(ruta, 0o600)
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning("Walkie: no pude cerrar los permisos de %s: %s", ruta.name, e)


def preparar():
    _base_privada()
    AUDIOS.mkdir(parents=True, exist_ok=True)
    BLOBS.mkdir(parents=True, exist_ok=True)
    for carpeta in (CARPETA, BLOBS):
        try:
            os.chmod(carpeta, 0o700)
        except OSError:
            pass
    with con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS cuentas (id TEXT PRIMARY KEY, llave TEXT, nombre TEXT, color TEXT,
                                                visto REAL, creada REAL);
            CREATE TABLE IF NOT EXISTS invitaciones (codigo TEXT PRIMARY KEY, cuenta TEXT, expira REAL);
            CREATE TABLE IF NOT EXISTS amigos (a TEXT, b TEXT, t REAL, PRIMARY KEY (a, b));
            CREATE TABLE IF NOT EXISTS mensajes (id TEXT PRIMARY KEY, de TEXT, para TEXT, t REAL, dur REAL,
                                                 oido REAL, archivo TEXT);
            CREATE INDEX IF NOT EXISTS mensajes_para ON mensajes (para, t);
            CREATE INDEX IF NOT EXISTS mensajes_de ON mensajes (de, t);
            CREATE TABLE IF NOT EXISTS borrados (cuenta TEXT, con TEXT, hasta REAL, PRIMARY KEY (cuenta, con));

            -- Grupos del Walkie (docs/GRUPOS.md): solo paquetes cifrados que el hub nunca abre
            CREATE TABLE IF NOT EXISTS grupos (id TEXT PRIMARY KEY, creado REAL, ttl INTEGER, epoca INTEGER,
                                               ultimo_seq INTEGER);
            CREATE TABLE IF NOT EXISTS grupo_miembros (grupo TEXT, cuenta TEXT, rol TEXT, estado TEXT,
                                                       en_arbol INTEGER, desde_seq INTEGER, t REAL,
                                                       PRIMARY KEY (grupo, cuenta));
            CREATE INDEX IF NOT EXISTS grupo_miembros_cuenta ON grupo_miembros (cuenta, estado);
            CREATE TABLE IF NOT EXISTS grupo_invitaciones (codigo TEXT PRIMARY KEY, grupo TEXT, cuenta TEXT,
                                                           expira REAL);
            CREATE INDEX IF NOT EXISTS grupo_invitaciones_grupo ON grupo_invitaciones (grupo, expira);
            CREATE TABLE IF NOT EXISTS grupo_dispositivos (cuenta TEXT, dispositivo TEXT, visto REAL,
                                                           PRIMARY KEY (cuenta, dispositivo));
            CREATE TABLE IF NOT EXISTS grupo_llaves (id INTEGER PRIMARY KEY AUTOINCREMENT, cuenta TEXT,
                                                     dispositivo TEXT, paquete BLOB, t REAL);
            CREATE INDEX IF NOT EXISTS grupo_llaves_disp ON grupo_llaves (cuenta, dispositivo, id);
            CREATE TABLE IF NOT EXISTS grupo_entregas (grupo TEXT, cuenta TEXT, dispositivo TEXT, paquete BLOB, t REAL,
                                                       PRIMARY KEY (grupo, cuenta, dispositivo));
            CREATE TABLE IF NOT EXISTS grupo_mensajes (grupo TEXT, seq INTEGER, tipo TEXT, epoca INTEGER,
                                                       datos BLOB, de TEXT, t REAL, PRIMARY KEY (grupo, seq));
            CREATE INDEX IF NOT EXISTS grupo_mensajes_t ON grupo_mensajes (grupo, t);
            CREATE TABLE IF NOT EXISTS grupo_welcomes (id TEXT PRIMARY KEY, grupo TEXT, cuenta TEXT,
                                                       dispositivo TEXT, datos BLOB, seq INTEGER, epoca INTEGER,
                                                       t REAL, entregado REAL);
            CREATE INDEX IF NOT EXISTS grupo_welcomes_disp ON grupo_welcomes (cuenta, dispositivo);
            CREATE INDEX IF NOT EXISTS grupo_welcomes_grupo ON grupo_welcomes (grupo, cuenta);
            CREATE TABLE IF NOT EXISTS grupo_blobs (id TEXT PRIMARY KEY, grupo TEXT, cuenta TEXT, tamano INTEGER,
                                                    t REAL);
            CREATE INDEX IF NOT EXISTS grupo_blobs_grupo ON grupo_blobs (grupo, t);
        """)
        # la forma de la nota (64 niveles 0-100, como el waveform de WhatsApp): se saca una vez al llegar y la usan
        # el Pin, la isla y la app sin decodificar el audio otra vez
        if "forma" not in [r[1] for r in c.execute("PRAGMA table_info(mensajes)")]:
            c.execute("ALTER TABLE mensajes ADD COLUMN forma TEXT")
        # la huella (sha256) de cada paquete de un grupo: el mismo paquete no se guarda dos veces (auditoría del
        # cifrado, 1 dic 2026, B10). Es la huella de algo ya cifrado: no dice nada que el paquete no diga.
        if "huella" not in [r[1] for r in c.execute("PRAGMA table_info(grupo_mensajes)")]:
            c.execute("ALTER TABLE grupo_mensajes ADD COLUMN huella BLOB")
        c.execute("CREATE INDEX IF NOT EXISTS grupo_mensajes_huella ON grupo_mensajes (grupo, huella)")
        # «aviso» = 0: un visto o un «borrar para todos» (2 dic 2026). La app lo marca al mandarlo para que no suene
        # como mensaje nuevo en el teléfono de nadie. El hub no lo abre: solo sabe que esa app pidió no avisar.
        if "aviso" not in [r[1] for r in c.execute("PRAGMA table_info(grupo_mensajes)")]:
            c.execute("ALTER TABLE grupo_mensajes ADD COLUMN aviso INTEGER NOT NULL DEFAULT 1")
        # Mensajes (docs/MENSAJES.md): un «directo» es un grupo de dos cuentas amigas. «par» son las dos cuentas
        # ordenadas («wA|wB») y «cerrado» dice que ya salió una (el par puede abrir otro)
        columnas = [r[1] for r in c.execute("PRAGMA table_info(grupos)")]
        if "tipo" not in columnas:
            c.execute("ALTER TABLE grupos ADD COLUMN tipo TEXT NOT NULL DEFAULT 'grupo'")
        if "par" not in columnas:
            c.execute("ALTER TABLE grupos ADD COLUMN par TEXT")
        if "cerrado" not in columnas:
            c.execute("ALTER TABLE grupos ADD COLUMN cerrado INTEGER NOT NULL DEFAULT 0")
        c.execute("CREATE INDEX IF NOT EXISTS grupos_par ON grupos (par)")
        # La cuota de blobs ya no se cuenta blob por blob (2 dic 2026): cada blob se guarda sin dueño y lo de cada cuenta
        # se suma en grupo_cuota por el día en que vence. Los blobs de antes pasan a la cuota y se quedan sin dueño.
        c.execute("CREATE TABLE IF NOT EXISTS grupo_cuota (cuenta TEXT, dia INTEGER, tamano INTEGER, "
                  "PRIMARY KEY (cuenta, dia))")
        for b in c.execute("SELECT b.cuenta, b.t, b.tamano, g.ttl FROM grupo_blobs b LEFT JOIN grupos g ON g.id = b.grupo "
                           "WHERE b.cuenta IS NOT NULL").fetchall():
            _sumar_cuota(c, b["cuenta"], b["t"] + (b["ttl"] or TTL_FABRICA), b["tamano"])
        c.execute("UPDATE grupo_blobs SET cuenta = NULL WHERE cuenta IS NOT NULL")
        c.execute("DROP INDEX IF EXISTS grupo_blobs_cuenta")


def _hash(llave):
    return hashlib.sha256(llave.encode()).hexdigest()


def _publico(fila):
    return {"id": fila["id"], "nombre": fila["nombre"] or "Ónix", "color": fila["color"] or COLORES[0],
            "visto": fila["visto"]}


def limpiar(ahora=None):
    """Borra audios ya oídos hace más de 10 min, los que nunca llegaron en 24 h y las invitaciones vencidas; y de los
    grupos, lo vencido (ver _limpiar_grupos). «ahora» solo lo pasan las pruebas."""
    ahora = time.time() if ahora is None else ahora
    with _candado, con() as c:
        viejos = c.execute("SELECT id, archivo FROM mensajes WHERE archivo != '' AND "
                           "((oido IS NOT NULL AND oido < ?) OR t < ?)", (ahora - 600, ahora - 86400)).fetchall()
        for m in viejos:
            (AUDIOS / m["archivo"]).unlink(missing_ok=True)
            c.execute("UPDATE mensajes SET archivo = '' WHERE id = ?", (m["id"],))
        c.execute("DELETE FROM mensajes WHERE t < ?", (ahora - 7 * 86400,))
        c.execute("DELETE FROM invitaciones WHERE expira < ?", (ahora,))
    _limpiar_grupos(ahora)


# ------------------------------------------------------------------ audio
FORMA_BARRAS = 64


def forma_de(trozos, n=FORMA_BARRAS):
    """La forma de la nota: n niveles 0-100 (volumen promedio de cada pedacito), como el waveform de WhatsApp."""
    import numpy as np
    if not trozos:
        return []
    x = np.concatenate(trozos).astype(np.float32)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    partes = np.array_split(x[: len(x) // n * n], n)
    niveles = np.array([float(np.mean(np.abs(p))) for p in partes])
    tope = float(np.percentile(niveles, 97)) or 1.0
    return [int(round(min(1.0, v / tope) * 100)) for v in niveles]


def a_mp3(datos):
    """Cualquier audio (WAV del Pin, M4A del iPhone, WebM, OGG) a MP3 mono 24 kHz, el que toca el Pin.
    Regresa (mp3, segundos, forma)."""
    import av
    sal = io.BytesIO()
    muestras = 0
    crudo = []
    with av.open(io.BytesIO(datos), "r") as ent, \
            av.open(sal, "w", format="mp3", options={"id3v2_version": "0", "write_xing": "0"}) as out:
        st = out.add_stream("libmp3lame", rate=24000)
        st.layout = "mono"
        st.bit_rate = 48000
        rem = av.AudioResampler(format="s16p", layout="mono", rate=24000)
        for frame in ent.decode(audio=0):
            for f in rem.resample(frame):
                muestras += f.samples
                crudo.append(f.to_ndarray().reshape(-1) / 32768.0)
                for p in st.encode(f):
                    out.mux(p)
        for f in rem.resample(None) or []:
            muestras += f.samples
            crudo.append(f.to_ndarray().reshape(-1) / 32768.0)
            for p in st.encode(f):
                out.mux(p)
        for p in st.encode(None):
            out.mux(p)
    try:
        forma = forma_de(crudo)
    except Exception:
        forma = []
    return sal.getvalue(), round(muestras / 24000, 1), forma


# ------------------------------------------------------------------ lo que hace cada ruta
def registrar(nombre):
    cid, llave = "w" + secrets.token_hex(6), secrets.token_urlsafe(24)
    with _candado, con() as c:
        c.execute("INSERT INTO cuentas VALUES (?, ?, ?, ?, ?, ?)",
                  (cid, _hash(llave), (nombre or "Ónix")[:40], COLORES[0], time.time(), time.time()))
    log.info("Cuenta nueva %s", cid)
    return {"id": cid, "llave": llave}


def amigos(yo):
    with con() as c:
        mia = c.execute("SELECT * FROM cuentas WHERE id = ?", (yo,)).fetchone()
        filas = c.execute("""SELECT c.*, (SELECT COUNT(*) FROM mensajes m WHERE m.de = c.id AND m.para = ? AND
                                    m.oido IS NULL AND m.t > ?) AS pendientes,
                                    (SELECT MAX(t) FROM mensajes m WHERE (m.de = c.id AND m.para = ?) OR
                                    (m.de = ? AND m.para = c.id)) AS ultimo
                             FROM amigos a JOIN cuentas c ON c.id = a.b WHERE a.a = ?
                             ORDER BY ultimo DESC, c.nombre""", (yo, time.time() - 86400, yo, yo, yo)).fetchall()
        con_cifrado = {r[0] for r in c.execute(
            "SELECT DISTINCT d.cuenta FROM grupo_dispositivos d JOIN amigos a ON a.b = d.cuenta WHERE a.a = ?", (yo,))}
    # «cifrado»: ese amigo tiene al menos un dispositivo dado de alta para Mensajes (si no, solo le llega el Walkie)
    return {"yo": _publico(mia), "amigos": [{**_publico(f), "pendientes": f["pendientes"], "ultimo": f["ultimo"],
                                             "cifrado": f["id"] in con_cifrado} for f in filas]}


def invitar(yo):
    with _candado, con() as c:
        for _ in range(20):
            codigo = "".join(secrets.choice(LETRAS) for _ in range(8))
            if not c.execute("SELECT 1 FROM invitaciones WHERE codigo = ?", (codigo,)).fetchone():
                break
        expira = time.time() + DURA_INVITACION
        c.execute("INSERT INTO invitaciones VALUES (?, ?, ?)", (codigo, yo, expira))
    return {"codigo": f"{codigo[:4]}-{codigo[4:]}", "expira": expira}


def _codigo_de(texto):
    """El código dentro de lo que pegaste (el link, el mensaje de WhatsApp completo o nada más el código)."""
    t = re.sub(r"[\s\-]", "", str(texto or "").upper())
    m = re.search(r"WALKIE[=:/]?([%s]{8})" % LETRAS, t) or re.search(r"([%s]{8})" % LETRAS, t)
    return m.group(1) if m else ""


def aceptar(yo, texto):
    codigo = _codigo_de(texto)
    if not codigo:
        return {"error": "Eso no trae un código de Walkie"}, 400
    with _candado, con() as c:
        inv = c.execute("SELECT * FROM invitaciones WHERE codigo = ?", (codigo,)).fetchone()
        if not inv or inv["expira"] < time.time():
            return {"error": "Ese código ya no sirve: pídele uno nuevo"}, 404
        otro = inv["cuenta"]
        if otro == yo:
            return {"error": "Ese es tu propio código: compártelo con quien quieras agregar"}, 400
        c.execute("DELETE FROM invitaciones WHERE codigo = ?", (codigo,))
        ahora = time.time()
        c.execute("INSERT OR IGNORE INTO amigos VALUES (?, ?, ?)", (yo, otro, ahora))
        c.execute("INSERT OR IGNORE INTO amigos VALUES (?, ?, ?)", (otro, yo, ahora))
        fila = c.execute("SELECT * FROM cuentas WHERE id = ?", (otro,)).fetchone()
    with _nuevo:
        _nuevo.notify_all()                          # que al otro le aparezca ya
    log.info("Amigos: %s y %s", yo, otro)
    return {"amigo": _publico(fila)}, 200


def son_amigos(c, a, b):
    return bool(c.execute("SELECT 1 FROM amigos WHERE a = ? AND b = ?", (a, b)).fetchone())


def mandar(yo, para, datos):
    if not datos or len(datos) < 800:
        return {"error": "No se oyó nada"}, 400
    if len(datos) > MAX_AUDIO:
        return {"error": "Muy largo: máximo un minuto"}, 413
    with con() as c:
        if not son_amigos(c, yo, para):
            return {"error": "No tienes a esa persona en tu Walkie"}, 403
    try:
        mp3, dur, forma = a_mp3(datos)
    except Exception as e:
        log.warning("Audio que no pude leer: %s", e)
        return {"error": "Ese audio no se pudo leer"}, 400
    if dur < 0.3:
        return {"error": "Fue muy cortito, mantén apretado mientras hablas"}, 400
    mid = secrets.token_hex(8)
    (AUDIOS / f"{mid}.mp3").write_bytes(mp3)
    with _candado, con() as c:
        c.execute("INSERT INTO mensajes (id, de, para, t, dur, oido, archivo, forma) VALUES (?, ?, ?, ?, ?, NULL, ?, ?)",
                  (mid, yo, para, time.time(), dur, f"{mid}.mp3", json.dumps(forma)))
    with _nuevo:
        _nuevo.notify_all()
    return {"id": mid, "dur": dur}, 200


_esperas_walkie = {}                  # cuenta -> cuántas /bandeja suyas están esperando
_candado_esperas_walkie = threading.Lock()


@contextmanager
def _espera_walkie(cuenta, espera):
    """Tope de esperas largas de /bandeja por cuenta (MAX_ESPERAS; 429 a las demás). Sin espera no cuenta."""
    if espera <= 0:
        yield
        return
    with _candado_esperas_walkie:
        if _esperas_walkie.get(cuenta, 0) >= MAX_ESPERAS:
            raise _PeticionMala(429, "Hay demasiadas esperas abiertas de tu cuenta")
        _esperas_walkie[cuenta] = _esperas_walkie.get(cuenta, 0) + 1
    try:
        yield
    finally:
        with _candado_esperas_walkie:
            _esperas_walkie[cuenta] -= 1
            if not _esperas_walkie[cuenta]:
                del _esperas_walkie[cuenta]


def bandeja(yo, desde=0.0, espera=0.0, con_quien=""):
    """Los mensajes de las últimas 24 h (tuyos y para ti). Con espera, aguanta hasta que llegue uno para ti (máximo
    MAX_ESPERAS esperas abiertas por cuenta, igual que en los grupos)."""
    fin = time.time() + max(0.0, min(espera, 25.0))
    with _espera_walkie(yo, espera):
        while True:
            with con() as c:
                nuevos = c.execute("SELECT COUNT(*) FROM mensajes WHERE para = ? AND t > ?", (yo, desde)).fetchone()[0]
                amistad = c.execute("SELECT MAX(t) FROM amigos WHERE a = ?", (yo,)).fetchone()[0] or 0
            if nuevos or amistad > desde or time.time() >= fin:
                break
            with _nuevo:
                _nuevo.wait(timeout=min(5.0, max(0.1, fin - time.time())))
    filtro, extra = ("", []) if not con_quien else (" AND (m.de = ? OR m.para = ?)", [con_quien, con_quien])
    with con() as c:
        filas = c.execute(f"""SELECT m.*, c.nombre, c.color FROM mensajes m   -- sql-seguro: filtro es uno de dos textos fijos
                              JOIN cuentas c ON c.id = (CASE WHEN m.de = ? THEN m.para ELSE m.de END)
                              WHERE (m.de = ? OR m.para = ?) AND m.t > ?{filtro} ORDER BY m.t""",
                          [yo, yo, yo, time.time() - 86400] + extra).fetchall()
        # lo que borraste de tu lado (por persona): no sale, aunque a la otra persona sí le quede
        borrado = {r["con"]: r["hasta"] for r in c.execute("SELECT con, hasta FROM borrados WHERE cuenta = ?", (yo,))}
    filas = [f for f in filas if f["t"] > borrado.get(f["para"] if f["de"] == yo else f["de"], 0)]
    return {"ahora": time.time(), "mensajes": [
        {"id": f["id"], "de": f["de"], "para": f["para"], "mio": f["de"] == yo, "t": f["t"], "dur": f["dur"],
         "oido": f["oido"], "hay_audio": bool(f["archivo"]), "forma": _forma_guardada(f),
         "con": {"nombre": f["nombre"] or "Ónix", "color": f["color"]}}
        for f in filas]}


def _forma_guardada(f):
    try:
        v = json.loads(f["forma"] or "[]")
        return v if isinstance(v, list) else []
    except (ValueError, TypeError, KeyError, IndexError):
        return []


# ------------------------------------------------------------------ grupos (MLS, docs/GRUPOS.md)
# El hub de los grupos solo guarda y entrega paquetes que no puede abrir: nunca lee «datos», los Commit, los Welcome,
# los KeyPackage ni los blobs, y nunca los escribe en el log (solo ids y tamaños). Quién puede qué se revisa aquí, en
# cada función y contra la base; la nube de cada cliente solo pone su cuenta y su llave.
_RE_DISPOSITIVO = re.compile(r"[A-Za-z0-9_-]{16,64}")
_RE_GRUPO = re.compile(r"[A-Za-z0-9_-]{22}")          # 16 bytes al azar en base64url, sin «=»
_RE_CUENTA = re.compile(r"w[0-9a-f]{12}")              # como las arma registrar()
_RE_BLOB = re.compile(r"[A-Za-z0-9_-]{32}")            # secrets.token_urlsafe(24)
_RE_SEQ = re.compile(r"[0-9]{1,15}")
_RE_WELCOME = re.compile(r"[A-Za-z0-9_-]{16}")         # secrets.token_urlsafe(12)
_veces = {}                                            # (cuenta, tipo) -> momentos del último minuto, para los topes
_bytes_dia = {}                                        # (cuenta, día UTC) -> bytes de paquetes guardados (en memoria)
_candado_veces = threading.Lock()


@contextmanager
def _transaccion():
    """Una conexión con BEGIN IMMEDIATE: lo de adentro se guarda todo junto o nada (si algo truena, rollback)."""
    c = con()
    try:
        c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


@contextmanager
def _lectura():
    c = con()
    try:
        yield c
    finally:
        c.close()


_esperas = {}                                          # cuenta -> Events de sus esperas abiertas (bandeja y avisos)
_candado_esperas = threading.Lock()


@contextmanager
def _esperando(cuenta):
    """Una espera larga de la cuenta: su Event se prende cuando algo le toca (_despertar). Máximo MAX_ESPERAS abiertas
    por cuenta; a las demás, 429. Cada escritura despierta solo a los miembros de su grupo (antes un solo aviso
    despertaba a todas las esperas del hub y cada una revisaba sus 100 grupos; hallazgo del auditor)."""
    ev = threading.Event()
    with _candado_esperas:
        mias = _esperas.get(cuenta, set())
        if len(mias) >= MAX_ESPERAS:
            raise _PeticionMala(429, "Hay demasiadas esperas abiertas de tu cuenta", {"motivo": "esperas"})
        _esperas[cuenta] = mias | {ev}
    try:
        yield ev
    finally:
        with _candado_esperas:
            mias = _esperas.get(cuenta, set()) - {ev}
            if mias:
                _esperas[cuenta] = mias
            else:
                _esperas.pop(cuenta, None)


def _esperar(cuenta, segundos, hay_algo):
    """Espera hasta «segundos» a que hay_algo() diga que sí (o a que se acabe el tiempo). Si ya hay algo, ni ocupa un
    lugar de espera. Se vuelve a revisar al despertar y, por si acaso, cada 5 s."""
    if segundos <= 0 or hay_algo():
        return
    fin = time.monotonic() + segundos
    with _esperando(cuenta) as ev:
        while True:
            ev.clear()                                 # primero se apaga y luego se revisa: ningún aviso se pierde
            if hay_algo():
                return
            resto = fin - time.monotonic()
            if resto <= 0:
                return
            ev.wait(min(5.0, resto))


def _despertar_grupo(grupo):
    """Despierta las esperas de los miembros activos del grupo (después de guardar algo en él)."""
    with _lectura() as c:
        cuentas = [r[0] for r in c.execute("SELECT cuenta FROM grupo_miembros WHERE grupo = ? AND estado = 'activo'",
                                           (grupo,))]
    with _candado_esperas:
        for cta in cuentas:
            for ev in _esperas.get(cta, ()):
                ev.set()


_sal = {"dia": None, "sal": b""}


def _huella(valor):
    """8 caracteres para seguir un grupo dentro del mismo día en el log. La sal es al azar, vive solo en memoria y cambia
    cada día: con la base y el log en la mano no se puede saber de qué grupo es. El log de los grupos no lleva cuentas
    ni quién invitó, aprobó o quitó a quién (1 dic 2026, del auditor), solo conteos, tamaños y esta huella."""
    dia = int(time.time() // 86400)
    with _candado_veces:
        if _sal["dia"] != dia:
            _sal.update(dia=dia, sal=secrets.token_bytes(16))
        sal = _sal["sal"]
    return hmac.new(sal, str(valor).encode(), "sha256").hexdigest()[:8]


# ---- validación: todo lo que llega se revisa antes de tocar la base; lo que no cuadra es 400 o 413, nunca 500
def _texto(v, campo, patron):
    if not isinstance(v, str) or not patron.fullmatch(v):
        raise _PeticionMala(400, f"«{campo}» no es válido")
    return v


def _grupo(v):
    """El id del grupo: 22 caracteres base64url que son exactamente 16 bytes (sin variantes con los bits de sobra)."""
    g = _texto(v, "grupo", _RE_GRUPO)
    crudo = base64.urlsafe_b64decode(g + "==")
    if len(crudo) != 16 or base64.urlsafe_b64encode(crudo).rstrip(b"=").decode("ascii") != g:
        raise _PeticionMala(400, "«grupo» no es válido")
    return g


def _b64(v, campo, maximo=None):
    """Un binario en base64 (estándar, con relleno) de 1 byte hasta maximo (64 KB de fábrica); si no, 400 o 413."""
    maximo = maximo or MAX_PAQUETE
    if not isinstance(v, str) or not v:
        raise _PeticionMala(400, f"Falta «{campo}»")
    if len(v) > (maximo + 2) // 3 * 4:
        raise _PeticionMala(413, f"«{campo}» pesa más de {maximo // 1024} KB")
    try:
        crudo = base64.b64decode(v.encode("ascii"), validate=True)
    except ValueError:                                  # binascii.Error y UnicodeEncodeError son ValueError
        raise _PeticionMala(400, f"«{campo}» no es base64")
    if not crudo:
        raise _PeticionMala(400, f"Falta «{campo}»")
    if len(crudo) > maximo:
        raise _PeticionMala(413, f"«{campo}» pesa más de {maximo // 1024} KB")
    return crudo


def _numero_q(texto, campo, maximo=None):
    """Un número de la dirección (?desde=, ?espera=): finito y >= 0; si no viene, 0."""
    if texto in (None, ""):
        return 0.0
    try:
        v = float(texto)
    except ValueError:
        raise _PeticionMala(400, f"«{campo}» no es válido")
    if not math.isfinite(v) or v < 0:
        raise _PeticionMala(400, f"«{campo}» no es válido")
    return min(v, maximo) if maximo is not None else v


def _desde_mapa(texto):
    """El «desde» de la bandeja: grupo:seq separados por comas («G1:12,G2:40»). Un grupo que no viene empieza desde
    que entraste a él (todo lo que sigue vivo)."""
    mapa = {}
    if not texto:
        return mapa
    if len(texto) > 5000:
        raise _PeticionMala(400, "«desde» no es válido")
    for parte in texto.split(","):
        g, dos_puntos, n = parte.partition(":")
        if not dos_puntos or not _RE_SEQ.fullmatch(n):
            raise _PeticionMala(400, "«desde» no es válido")
        mapa[_grupo(g)] = int(n)
    if len(mapa) > MAX_GRUPOS:
        raise _PeticionMala(400, "«desde» no es válido")
    return mapa


def _frenar(cuenta, tipo, tope, motivo="tope"):
    """Tope por minuto por cuenta («mensaje», «accion»…; o por grupo, «commit»): con más, 429 y no se toca nada."""
    ahora = time.monotonic()
    with _candado_veces:
        recientes = [t for t in _veces.get((cuenta, tipo), ()) if ahora - t < 60]
        if len(recientes) >= tope:
            _veces[(cuenta, tipo)] = recientes
            raise _PeticionMala(429, "Vas muy rápido: espera un momento", {"motivo": motivo})
        recientes.append(ahora)
        _veces[(cuenta, tipo)] = recientes


def _gastar(cuenta, n):
    """Cuenta los bytes de paquetes MLS que guarda la cuenta hoy; si se pasa de MAX_BYTES_DIA, 429. Va en memoria: si
    el hub se reinicia, el día empieza de cero (lo que ya está guardado lo sigue borrando el ttl)."""
    k = (cuenta, int(time.time() // 86400))
    with _candado_veces:
        if _bytes_dia.get(k, 0) + n > MAX_BYTES_DIA:
            raise _PeticionMala(429, "Ya mandaste mucho hoy: espera a mañana", {"motivo": "tope_dia"})
        _bytes_dia[k] = _bytes_dia.get(k, 0) + n


# ---- encabezados en claro de MLS (RFC 9420): lo único que el hub lee de un paquete. Caso del auditor: el hub le creía
# a la app el «tipo» y la «época»; un miembro cualquiera mandaba basura como handshake, la época subía y el grupo quedaba
# inservible. Ahora el tipo sale del content_type, el group_id y el epoch del propio mensaje, y un Commit solo lo manda
# un admin.
MLS10 = 1                                              # ProtocolVersion mls10
WF_PUBLICO, WF_PRIVADO, WF_WELCOME, WF_LLAVE = 1, 2, 3, 5
CT_APP, CT_PROPUESTA, CT_COMMIT = 1, 2, 3
SUITE = 1                                              # MLS_128_DHKEMX25519_AES128GCM_SHA256_Ed25519
REMITENTE_MIEMBRO = 1                                  # SenderType member (sin externos ni entradas por GroupInfo)


class _Lector:
    """El formato de MLS (RFC 9420 §2.1): enteros big-endian y vectores con su longitud en varint de 1, 2 o 4 bytes, la
    mínima (el prefijo 0b11 no vale). Lo que no se puede leer lanza ValueError."""

    def __init__(self, b):
        self.b, self.i = b, 0

    def tomar(self, n):
        if self.i + n > len(self.b):
            raise ValueError("se acabó")
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def entero(self, n):
        return int.from_bytes(self.tomar(n), "big")

    def vector(self):
        primero = self.entero(1)
        prefijo, n = primero >> 6, primero & 0x3F
        if prefijo == 1:
            n = (n << 8) | self.entero(1)
            minimo = 64
        elif prefijo == 2:
            n = (n << 24) | self.entero(3)
            minimo = 16384
        elif prefijo == 3:
            raise ValueError("varint de 8 bytes")
        else:
            minimo = 0
        if n < minimo:
            raise ValueError("varint más largo de lo necesario")
        return self.tomar(n)

    def fin(self):
        if self.i != len(self.b):
            raise ValueError("sobran bytes")


def _mls_mensaje(crudo, campo):
    """(wire_format, group_id, epoch, content_type) de un MLSMessage PublicMessage o PrivateMessage. Del PrivateMessage
    se lee todo (todo lo demás son vectores); del PublicMessage, hasta el content_type, que va después del sender (solo
    member) y de authenticated_data. Si no se puede leer, 400."""
    try:
        r = _Lector(crudo)
        if r.entero(2) != MLS10:
            raise ValueError("versión")
        wf = r.entero(2)
        if wf not in (WF_PUBLICO, WF_PRIVADO):
            raise ValueError("wire_format")
        gid, epoca = r.vector(), r.entero(8)
        if wf == WF_PRIVADO:
            ct = r.entero(1)
            for _ in range(3):                         # authenticated_data, encrypted_sender_data, ciphertext
                r.vector()
            r.fin()
        else:
            if r.entero(1) != REMITENTE_MIEMBRO:
                raise ValueError("sender")
            r.entero(4)                                # leaf_index
            r.vector()                                 # authenticated_data
            ct = r.entero(1)
        if ct not in (CT_APP, CT_PROPUESTA, CT_COMMIT):
            raise ValueError("content_type")
    except ValueError:
        raise _PeticionMala(400, f"«{campo}» no es un mensaje MLS que se pueda leer", {"motivo": "mls"})
    return wf, gid, epoca, ct


def _mls_welcome(crudo):
    """Un MLSMessage Welcome de la ciphersuite del grupo: cipher_suite, secrets<V> y encrypted_group_info<V>, sin que
    sobre nada. Si no, 400."""
    try:
        r = _Lector(crudo)
        if r.entero(2) != MLS10 or r.entero(2) != WF_WELCOME or r.entero(2) != SUITE:
            raise ValueError("encabezado")
        r.vector()
        r.vector()
        r.fin()
    except ValueError:
        raise _PeticionMala(400, "Un Welcome no es un Welcome de MLS que se pueda leer", {"motivo": "mls"})
    return crudo


def _mls_llave(crudo):
    """Un MLSMessage KeyPackage de MLS 1.0 y de la ciphersuite del grupo (solo sus encabezados). Si no, 400."""
    try:
        r = _Lector(crudo)
        if r.entero(2) != MLS10 or r.entero(2) != WF_LLAVE or r.entero(2) != MLS10 or r.entero(2) != SUITE:
            raise ValueError("encabezado")
    except ValueError:
        raise _PeticionMala(400, "Una llave no es un KeyPackage de MLS que se pueda leer", {"motivo": "mls"})
    return crudo


def _revisar_mls(grupo, crudo, campo, solo_commit=False):
    """Lo que el hub exige de un paquete del grupo: que sea de este grupo (group_id = los 16 bytes del id), un mensaje
    de aplicación cifrado (PrivateMessage) o un Commit; nunca una propuesta suelta. Regresa (tipo, época del mensaje)."""
    wf, gid, epoca, ct = _mls_mensaje(crudo, campo)
    if gid != base64.urlsafe_b64decode(grupo + "=="):
        raise _PeticionMala(400, f"«{campo}» es de otro grupo", {"motivo": "mls"})
    if ct == CT_PROPUESTA:
        raise _PeticionMala(400, "Las propuestas no se mandan solas: van dentro del Commit", {"motivo": "mls"})
    if ct == CT_APP and wf != WF_PRIVADO:
        raise _PeticionMala(400, "Un mensaje de aplicación va cifrado (PrivateMessage)", {"motivo": "mls"})
    if solo_commit and ct != CT_COMMIT:
        raise _PeticionMala(400, f"«{campo}» no es un Commit", {"motivo": "mls"})
    return ("handshake" if ct == CT_COMMIT else "app"), epoca


# ---- reglas de quién puede qué
def _usar_dispositivo(c, yo, disp):
    """Da de alta el dispositivo en la cuenta (o lo marca como visto). Con 5 ya dados de alta, 409."""
    ahora = time.time()
    if c.execute("SELECT 1 FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?", (yo, disp)).fetchone():
        c.execute("UPDATE grupo_dispositivos SET visto = ? WHERE cuenta = ? AND dispositivo = ?", (ahora, yo, disp))
        return
    if c.execute("SELECT COUNT(*) FROM grupo_dispositivos WHERE cuenta = ?", (yo,)).fetchone()[0] >= MAX_DISPOSITIVOS:
        raise _PeticionMala(409, f"Tu cuenta ya tiene {MAX_DISPOSITIVOS} dispositivos en los grupos",
                            {"motivo": "dispositivos"})
    c.execute("INSERT INTO grupo_dispositivos (cuenta, dispositivo, visto) VALUES (?, ?, ?)", (yo, disp, ahora))


def _dispositivo_conocido(c, yo, disp):
    """El dispositivo tiene que estar dado de alta en la cuenta (solo POST /grupos/llaves da de alta); lo marca como
    visto. Si no, 404. Antes la bandeja daba de alta lo que llegara: 5 GET con ids inventados llenaban los 5 lugares
    de la cuenta por 30 días (hallazgo del auditor)."""
    if not c.execute("SELECT 1 FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?", (yo, disp)).fetchone():
        raise _PeticionMala(404, "Ese dispositivo no está dado de alta: publica sus llaves primero",
                            {"motivo": "dispositivo"})
    c.execute("UPDATE grupo_dispositivos SET visto = ? WHERE cuenta = ? AND dispositivo = ?", (time.time(), yo, disp))


def _fila_miembro(c, grupo, cuenta):
    return c.execute("SELECT * FROM grupo_miembros WHERE grupo = ? AND cuenta = ?", (grupo, cuenta)).fetchone()


def _exigir(c, grupo, yo, admin=False):
    """La fila de yo si es miembro activo del grupo (y admin, si se pide). Si no existe el grupo o no está en él, 404
    (no se dice cuál de las dos); si está pendiente o no es admin, 403."""
    f = _fila_miembro(c, grupo, yo)
    if f and f["estado"] == "pendiente":
        raise _PeticionMala(403, "Todavía no te aprueban en ese grupo")
    if not f or f["estado"] != "activo":
        raise _PeticionMala(404, "Ese grupo no existe o no estás en él")
    if admin and f["rol"] != "admin":
        raise _PeticionMala(403, "Solo un admin del grupo puede hacer eso")
    return f


def _fila_grupo(c, grupo):
    g = c.execute("SELECT * FROM grupos WHERE id = ?", (grupo,)).fetchone()
    if not g:
        raise _PeticionMala(404, "Ese grupo no existe o no estás en él")
    return g


def _revisar_epoca(g, epoca):
    """Un Commit (o un mensaje) armado en otra época no entra: 409 con la época de ahora, para que la app traiga lo
    nuevo, lo procese y lo vuelva a armar. Así la bitácora de cada grupo siempre se puede leer en orden."""
    if epoca != g["epoca"]:
        raise _PeticionMala(409, "El grupo cambió mientras tanto: trae lo nuevo y vuelve a intentarlo",
                            {"motivo": "epoca", "epoca": g["epoca"]})


def _anotar(c, g, tipo, datos, de, aviso=True):
    """Pone un paquete al final de la bitácora del grupo y regresa (seq, época después). Cada paquete guarda la época
    en la que se armó; un handshake (Commit) sube la época del grupo."""
    # Un paquete idéntico a uno que el grupo ya tiene guardado no entra (B10): reenviarlo tal cual se guardaba con otro
    # seq y a los demás les salía «Un mensaje no se pudo abrir» (MLS ya había gastado esa llave). El hub no lo abre: lo
    # compara por su sha256. Una app honesta nunca manda dos veces los mismos bytes (vuelve a cifrar).
    huella = hashlib.sha256(datos).digest()
    if c.execute("SELECT 1 FROM grupo_mensajes WHERE grupo = ? AND huella = ?", (g["id"], huella)).fetchone():
        raise _PeticionMala(409, "Ese paquete ya está guardado en este grupo", {"motivo": "repetido"})
    seq = g["ultimo_seq"] + 1
    despues = g["epoca"] + (1 if tipo == "handshake" else 0)
    c.execute("INSERT INTO grupo_mensajes (grupo, seq, tipo, epoca, datos, de, t, huella, aviso) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (g["id"], seq, tipo, g["epoca"], datos, de, time.time(), huella, 1 if aviso else 0))
    c.execute("UPDATE grupos SET ultimo_seq = ?, epoca = ? WHERE id = ?", (seq, despues, g["id"]))
    return seq, despues


def _tope_de_grupos(c, yo):
    n = c.execute("SELECT COUNT(*) FROM grupo_miembros WHERE cuenta = ? AND estado IN ('activo', 'pendiente')",
                  (yo,)).fetchone()[0]
    if n >= MAX_GRUPOS:
        raise _PeticionMala(409, f"Ya estás en {MAX_GRUPOS} grupos: sal de alguno primero", {"motivo": "grupos"})


def _pendiente_para_entrar(c, grupo, cuenta):
    """La fila de alguien pendiente que se puede aprobar. Si no está pendiente, 404; si su lugar viejo sigue en el árbol
    MLS (salió y volvió a pedir entrar antes de que un admin lo quitara), 409: primero se quita."""
    t = _fila_miembro(c, grupo, cuenta)
    if not t or t["estado"] != "pendiente":
        raise _PeticionMala(404, "Esa persona no está pendiente en el grupo")
    if t["en_arbol"]:
        raise _PeticionMala(409, "Su lugar anterior sigue en el grupo: quítalo primero", {"motivo": "por_quitar"})
    return t


def _par(a, b):
    return "|".join(sorted((a, b)))


def _otro_del_par(g, yo):
    """La otra cuenta de un directo (o None si la fila no es de un directo)."""
    if g["tipo"] != "directo" or not g["par"]:
        return None
    return next((x for x in g["par"].split("|") if x != yo), None)


def _solo_grupos(c, grupo, que):
    """Lo que no aplica en un directo (invitar, unirse, rechazar, quitar): 400. Un directo nunca pasa de dos cuentas;
    para platicar con alguien más se crea un grupo."""
    g = c.execute("SELECT tipo FROM grupos WHERE id = ?", (grupo,)).fetchone()
    if g and g["tipo"] == "directo":
        raise _PeticionMala(400, f"Un chat de dos no admite {que}: para eso crea un grupo", {"motivo": "directo"})


def _solo_el_par(c, grupo, cuenta):
    """En un directo solo se aprueba (o se le piden llaves) a la otra cuenta del par: una tercera, 400."""
    g = c.execute("SELECT tipo, par FROM grupos WHERE id = ?", (grupo,)).fetchone()
    if g and g["tipo"] == "directo" and cuenta not in (g["par"] or "").split("|"):
        raise _PeticionMala(400, "Un chat de dos no admite a nadie más: para eso crea un grupo", {"motivo": "directo"})


def _cerrar_directo(c, grupo, ahora):
    """Salió una de las dos cuentas (o dejaron de ser amigas): el directo se cierra para las dos. Quien seguía activa
    lo ve en «lista» como «salio» y su app borra las llaves; el par puede abrir otro después."""
    c.execute("DELETE FROM grupo_miembros WHERE grupo = ? AND estado = 'pendiente'", (grupo,))
    c.execute("UPDATE grupo_miembros SET estado = 'salio', rol = 'miembro', en_arbol = 0, t = ? WHERE grupo = ?",
              (ahora, grupo))
    c.execute("DELETE FROM grupo_welcomes WHERE grupo = ?", (grupo,))
    c.execute("DELETE FROM grupo_entregas WHERE grupo = ?", (grupo,))
    c.execute("UPDATE grupos SET cerrado = 1 WHERE id = ?", (grupo,))


def _persona(p):
    return {"cuenta": p["cuenta"], "nombre": p["nombre"] or "Ónix", "color": p["color"] or COLORES[0]}


# ---- lo que hace cada ruta de /grupos
def grupo_llaves(yo, d):
    """Guarda KeyPackages de un dispositivo (se suman; cada uno sale una sola vez) y es la única ruta que da de alta un
    dispositivo en la cuenta. Con la lista vacía solo lo da de alta y dice cuántas tiene."""
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    paquetes = d.get("paquetes")
    if not isinstance(paquetes, list):
        raise _PeticionMala(400, "«paquetes» tiene que ser una lista")
    if len(paquetes) > MAX_LLAVES:
        raise _PeticionMala(413, f"Máximo {MAX_LLAVES} llaves por dispositivo")
    crudos = [_mls_llave(_b64(p, "paquete")) for p in paquetes]
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _usar_dispositivo(c, yo, disp)
        ya = c.execute("SELECT COUNT(*) FROM grupo_llaves WHERE cuenta = ? AND dispositivo = ?",
                       (yo, disp)).fetchone()[0]
        if ya + len(crudos) > MAX_LLAVES:
            raise _PeticionMala(409, f"Ese dispositivo ya tiene {ya} llaves guardadas (máximo {MAX_LLAVES})",
                                {"motivo": "llaves", "total": ya})
        ahora = time.time()
        c.executemany("INSERT INTO grupo_llaves (cuenta, dispositivo, paquete, t) VALUES (?, ?, ?, ?)",
                      [(yo, disp, p, ahora) for p in crudos])
    if crudos:
        log.info("Grupos: %d llaves nuevas de un dispositivo (%d bytes)", len(crudos), sum(map(len, crudos)))
    return {"guardados": len(crudos), "total": ya + len(crudos)}


def _id_nuevo_de_grupo(c):
    """16 bytes al azar en base64url sin «=». Los arma el hub (1 dic 2026; antes los mandaba la app y «crear» con un
    id ajeno contestaba 409, o sea, decía si ese grupo existía). La app usa estos 16 bytes como group_id de MLS."""
    for _ in range(20):
        g = base64.urlsafe_b64encode(secrets.token_bytes(16)).rstrip(b"=").decode("ascii")
        if not c.execute("SELECT 1 FROM grupos WHERE id = ?", (g,)).fetchone():
            return g
    raise _PeticionMala(503, "No se pudo armar el grupo: intenta otra vez")


def grupo_crear(yo, d):
    """Un grupo nuevo, con el id que arma el hub; quien lo crea es admin y está en la época 0."""
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _dispositivo_conocido(c, yo, disp)
        _tope_de_grupos(c, yo)
        grupo = _id_nuevo_de_grupo(c)
        ahora = time.time()
        c.execute("INSERT INTO grupos (id, creado, ttl, epoca, ultimo_seq) VALUES (?, ?, ?, 0, 0)",
                  (grupo, ahora, TTL_FABRICA))
        c.execute("INSERT INTO grupo_miembros (grupo, cuenta, rol, estado, en_arbol, desde_seq, t) "
                  "VALUES (?, ?, 'admin', 'activo', 1, 0, ?)", (grupo, yo, ahora))
    log.info("Grupos: grupo nuevo %s", _huella(grupo))
    return {"grupo": grupo, "rol": "admin", "epoca": 0, "ttl": TTL_FABRICA}


def grupo_directo(yo, d):
    """El chat cifrado de dos (docs/MENSAJES.md): un grupo MLS con «tipo: directo» entre dos cuentas que ya son amigas
    en el Walkie. Es único por pareja: si ya hay uno abierto regresa ese. Quien lo pide queda activo y el amigo
    pendiente, sin código (la amistad ya existe); con sus KeyPackages (paquetes) se arma el Commit y el Welcome y se
    mandan con aprobar. Las dos cuentas son admin: cualquiera de las dos puede mandar Commits."""
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    amigo = _texto(d.get("amigo"), "amigo", _RE_CUENTA)
    if amigo == yo:
        raise _PeticionMala(400, "«amigo» tiene que ser otra cuenta")
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _dispositivo_conocido(c, yo, disp)
        if not son_amigos(c, yo, amigo) or not son_amigos(c, amigo, yo):
            raise _PeticionMala(403, "Solo se puede abrir un chat con alguien que ya es tu amigo en el Walkie",
                                {"motivo": "amigos"})
        g = c.execute("SELECT * FROM grupos WHERE par = ? AND tipo = 'directo' AND cerrado = 0",
                      (_par(yo, amigo),)).fetchone()
        if g:
            f = _fila_miembro(c, g["id"], yo)
            activo = bool(f) and f["estado"] == "activo"
            return {"grupo": g["id"], "tipo": "directo", "amigo": amigo, "rol": "admin", "nuevo": False,
                    "estado": f["estado"] if f else "pendiente", "epoca": g["epoca"] if activo else None,
                    "ttl": g["ttl"]}
        _tope_de_grupos(c, yo)
        _tope_de_grupos(c, amigo)
        grupo = _id_nuevo_de_grupo(c)
        ahora = time.time()
        c.execute("INSERT INTO grupos (id, creado, ttl, epoca, ultimo_seq, tipo, par, cerrado) "
                  "VALUES (?, ?, ?, 0, 0, 'directo', ?, 0)", (grupo, ahora, TTL_FABRICA, _par(yo, amigo)))
        c.execute("INSERT INTO grupo_miembros (grupo, cuenta, rol, estado, en_arbol, desde_seq, t) "
                  "VALUES (?, ?, 'admin', 'activo', 1, 0, ?)", (grupo, yo, ahora))
        c.execute("INSERT INTO grupo_miembros (grupo, cuenta, rol, estado, en_arbol, desde_seq, t) "
                  "VALUES (?, ?, 'admin', 'pendiente', 0, NULL, ?)", (grupo, amigo, ahora))
    log.info("Grupos: directo nuevo %s", _huella(grupo))
    return {"grupo": grupo, "tipo": "directo", "amigo": amigo, "rol": "admin", "nuevo": True, "estado": "activo",
            "epoca": 0, "ttl": TTL_FABRICA}


def grupo_lista(yo):
    """Los grupos de la cuenta. A un pendiente o a quien ya salió solo se le dice eso (ni quién está ni cuánto se
    habla); un admin ve además a los pendientes y a quién falta quitar del árbol MLS (salió solo)."""
    grupos = []
    with _lectura() as c:
        mias = c.execute("SELECT m.grupo, m.rol, m.estado, m.desde_seq, g.ttl, g.epoca, g.ultimo_seq, g.tipo, g.par "
                         "FROM grupo_miembros m JOIN grupos g ON g.id = m.grupo WHERE m.cuenta = ? ORDER BY g.creado",
                         (yo,)).fetchall()
        for f in mias:
            item = {"grupo": f["grupo"], "rol": f["rol"], "estado": f["estado"], "ttl": None, "epoca": None,
                    "ultimo_seq": None, "desde": None, "miembros": [], "tipo": f["tipo"] or "grupo"}
            if item["tipo"] == "directo":         # las dos cuentas ya se conocen (son amigas): se dice con quién es
                item["amigo"] = _otro_del_par(f, yo)
            if f["estado"] == "activo":
                item.update(ttl=f["ttl"], epoca=f["epoca"], ultimo_seq=f["ultimo_seq"], desde=f["desde_seq"])
                item["miembros"] = [{**_persona(p), "rol": p["rol"]} for p in c.execute(
                    "SELECT m.cuenta, m.rol, c.nombre, c.color FROM grupo_miembros m LEFT JOIN cuentas c "
                    "ON c.id = m.cuenta WHERE m.grupo = ? AND m.estado = 'activo' ORDER BY m.desde_seq, m.cuenta",
                    (f["grupo"],)).fetchall()]
                if f["rol"] == "admin":
                    item["pendientes"] = [{**_persona(p), "con_llaves": _con_llaves(c, f["grupo"], p["cuenta"]),
                                           "por_quitar": bool(p["en_arbol"])} for p in c.execute(
                        "SELECT m.cuenta, m.en_arbol, c.nombre, c.color FROM grupo_miembros m "
                        "LEFT JOIN cuentas c ON c.id = m.cuenta WHERE m.grupo = ? AND m.estado = 'pendiente' "
                        "ORDER BY m.t", (f["grupo"],)).fetchall()]
                    item["por_quitar"] = [_persona(p) for p in c.execute(
                        "SELECT m.cuenta, c.nombre, c.color FROM grupo_miembros m LEFT JOIN cuentas c "
                        "ON c.id = m.cuenta WHERE m.grupo = ? AND m.en_arbol = 1 AND m.estado != 'activo' "
                        "ORDER BY m.t", (f["grupo"],)).fetchall()]
            grupos.append(item)
    return {"grupos": grupos}


def grupo_invitar(yo, d):
    """Un código de 8 letras para el grupo (24 h, un solo uso), como los de los amigos. Solo un admin."""
    grupo = _grupo(d.get("grupo"))
    _frenar(yo, "accion", ACCIONES_MIN)
    ahora = time.time()
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        _solo_grupos(c, grupo, "invitaciones")
        vivas = c.execute("SELECT COUNT(*) FROM grupo_invitaciones WHERE grupo = ? AND expira > ?",
                          (grupo, ahora)).fetchone()[0]
        if vivas >= MAX_INVITACIONES:
            raise _PeticionMala(429, "Ese grupo ya tiene muchos códigos vivos: espera a que se usen o venzan",
                                {"motivo": "invitaciones"})
        for _ in range(20):
            codigo = "".join(secrets.choice(LETRAS) for _ in range(8))
            if not c.execute("SELECT 1 FROM grupo_invitaciones WHERE codigo = ?", (codigo,)).fetchone():
                break
        else:
            raise _PeticionMala(503, "No se pudo armar un código: intenta otra vez")
        expira = ahora + DURA_INVITACION
        c.execute("INSERT INTO grupo_invitaciones (codigo, grupo, cuenta, expira) VALUES (?, ?, ?, ?)",
                  (codigo, grupo, yo, expira))
    log.info("Grupos: código nuevo en %s", _huella(grupo))
    return {"codigo": f"{codigo[:4]}-{codigo[4:]}", "expira": expira}


def grupo_unirse(yo, d):
    """Usa un código: la cuenta queda pendiente hasta que un admin la apruebe (nadie entra solo)."""
    texto = d.get("codigo")
    if not isinstance(texto, str) or len(texto) > 2000:
        raise _PeticionMala(400, "«codigo» no es válido")
    codigo = _codigo_de(texto)
    if not codigo:
        raise _PeticionMala(400, "Eso no trae un código de grupo")
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _dispositivo_conocido(c, yo, disp)
        inv = c.execute("SELECT * FROM grupo_invitaciones WHERE codigo = ?", (codigo,)).fetchone()
        if (not inv or inv["expira"] < time.time()
                or not c.execute("SELECT 1 FROM grupos WHERE id = ?", (inv["grupo"],)).fetchone()):
            raise _PeticionMala(404, "Ese código ya no sirve: pide uno nuevo")
        grupo = inv["grupo"]
        _solo_grupos(c, grupo, "códigos")
        quien = _fila_miembro(c, grupo, inv["cuenta"])
        if not quien or quien["estado"] != "activo" or quien["rol"] != "admin":
            # un código vale mientras quien lo sacó siga de admin (antes los de un admin que ya había salido seguían
            # sirviendo; hallazgo del auditor)
            raise _PeticionMala(404, "Ese código ya no sirve: pide uno nuevo")
        f = _fila_miembro(c, grupo, yo)
        if f and f["estado"] == "activo":
            raise _PeticionMala(409, "Ya estás en ese grupo", {"motivo": "ya_estas"})
        if f and f["estado"] == "pendiente":
            return {"grupo": grupo, "estado": "pendiente"}        # ya lo había pedido: el código sigue vivo
        n = c.execute("SELECT COUNT(*) FROM grupo_miembros WHERE grupo = ? AND estado IN ('activo', 'pendiente')",
                      (grupo,)).fetchone()[0]
        if n >= MAX_MIEMBROS:
            raise _PeticionMala(409, "Ese grupo ya está lleno", {"motivo": "lleno"})
        _tope_de_grupos(c, yo)
        c.execute("DELETE FROM grupo_invitaciones WHERE codigo = ?", (codigo,))
        ahora = time.time()
        if f:   # ya había salido: vuelve a pedir entrar (si su lugar viejo sigue en el árbol, un admin lo quita antes)
            c.execute("UPDATE grupo_miembros SET estado = 'pendiente', rol = 'miembro', t = ? "
                      "WHERE grupo = ? AND cuenta = ?", (ahora, grupo, yo))
        else:
            c.execute("INSERT INTO grupo_miembros (grupo, cuenta, rol, estado, en_arbol, desde_seq, t) "
                      "VALUES (?, ?, 'miembro', 'pendiente', 0, NULL, ?)", (grupo, yo, ahora))
    log.info("Grupos: alguien pidió entrar a %s", _huella(grupo))
    return {"grupo": grupo, "estado": "pendiente"}


def _con_llaves(c, grupo, cuenta):
    """Cuántos dispositivos del pendiente tienen una llave para este grupo (ya apartada o todavía en la bolsa)."""
    return len({r[0] for r in c.execute("SELECT dispositivo FROM grupo_llaves WHERE cuenta = ?", (cuenta,))}
               | {r[0] for r in c.execute("SELECT dispositivo FROM grupo_entregas WHERE grupo = ? AND cuenta = ?",
                                          (grupo, cuenta))})


def grupo_paquetes(yo, d):
    """Para aprobar a un pendiente: un KeyPackage por cada dispositivo suyo. Solo un admin. La primera vez lo saca de
    la bolsa (y lo borra de ahí) y lo aparta para ese (grupo, pendiente); si lo vuelven a pedir, regresa el mismo.
    Antes cada llamada sacaba otro y un admin de cualquier grupo donde estuvieras pendiente te vaciaba todas tus
    llaves (hallazgo del auditor)."""
    grupo = _grupo(d.get("grupo"))
    cuenta = _texto(d.get("cuenta"), "cuenta", _RE_CUENTA)
    _frenar(yo, "mensaje", MENSAJES_MIN)
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        _solo_el_par(c, grupo, cuenta)
        _pendiente_para_entrar(c, grupo, cuenta)
        apartadas = {r["dispositivo"]: r["paquete"] for r in c.execute(
            "SELECT dispositivo, paquete FROM grupo_entregas WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))}
        nuevas = 0
        for r in c.execute("SELECT dispositivo, MIN(id) AS id FROM grupo_llaves WHERE cuenta = ? "
                           "GROUP BY dispositivo", (cuenta,)).fetchall():
            if r["dispositivo"] in apartadas:
                continue
            p = c.execute("SELECT paquete FROM grupo_llaves WHERE id = ?", (r["id"],)).fetchone()["paquete"]
            c.execute("DELETE FROM grupo_llaves WHERE id = ?", (r["id"],))
            c.execute("INSERT INTO grupo_entregas (grupo, cuenta, dispositivo, paquete, t) VALUES (?, ?, ?, ?, ?)",
                      (grupo, cuenta, r["dispositivo"], p, time.time()))
            apartadas[r["dispositivo"]] = p
            nuevas += 1
    salen = [{"dispositivo": k, "paquete": base64.b64encode(v).decode("ascii")} for k, v in sorted(apartadas.items())]
    log.info("Grupos: %d llaves para aprobar en %s (%d nuevas)", len(salen), _huella(grupo), nuevas)
    return {"paquetes": salen}


def grupo_aprobar(yo, d):
    """Mete a un pendiente, todo de un golpe o nada: revisa la época del Commit (Add), lo guarda en la bitácora, sube la
    época, guarda un Welcome por dispositivo y lo deja activo. 409 si la época del Commit no es la de ahora."""
    grupo = _grupo(d.get("grupo"))
    cuenta = _texto(d.get("cuenta"), "cuenta", _RE_CUENTA)
    commit = _b64(d.get("commit"), "commit")
    _, epoca = _revisar_mls(grupo, commit, "commit", solo_commit=True)
    welcomes = d.get("welcome")
    if not isinstance(welcomes, list) or not welcomes:
        raise _PeticionMala(400, "Falta «welcome»")
    if len(welcomes) > MAX_DISPOSITIVOS:
        raise _PeticionMala(400, f"Máximo {MAX_DISPOSITIVOS} Welcome, uno por dispositivo")
    por_disp = {}
    for w in welcomes:
        if not isinstance(w, dict):
            raise _PeticionMala(400, "«welcome» no es válido")
        disp = _texto(w.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
        if disp in por_disp:
            raise _PeticionMala(400, "Hay dos Welcome para el mismo dispositivo")
        por_disp[disp] = _mls_welcome(_b64(w.get("datos"), "datos"))
    _frenar(yo, "mensaje", MENSAJES_MIN)
    _gastar(yo, len(commit) + sum(map(len, por_disp.values())))
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        g = _fila_grupo(c, grupo)
        _solo_el_par(c, grupo, cuenta)
        _pendiente_para_entrar(c, grupo, cuenta)
        if c.execute("SELECT COUNT(*) FROM grupo_miembros WHERE grupo = ? AND estado = 'activo'",
                     (grupo,)).fetchone()[0] >= MAX_MIEMBROS:
            raise _PeticionMala(409, "Ese grupo ya está lleno", {"motivo": "lleno"})
        for disp in por_disp:
            if not c.execute("SELECT 1 FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?",
                             (cuenta, disp)).fetchone():
                raise _PeticionMala(400, "Ese dispositivo no es de esa persona")
        _revisar_epoca(g, epoca)
        _frenar(grupo, "commit", COMMITS_MIN, "tope_commits")
        seq, despues = _anotar(c, g, "handshake", commit, yo)
        ahora = time.time()
        c.executemany("INSERT INTO grupo_welcomes (id, grupo, cuenta, dispositivo, datos, seq, epoca, t, entregado) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                      [(secrets.token_urlsafe(12), grupo, cuenta, disp, datos, seq, despues, ahora)
                       for disp, datos in por_disp.items()])
        # en un directo las dos cuentas son admin (cualquiera puede mandar Commits para rotar sus llaves)
        c.execute("UPDATE grupo_miembros SET estado = 'activo', rol = ?, en_arbol = 1, desde_seq = ?, t = ? "
                  "WHERE grupo = ? AND cuenta = ?",
                  ("admin" if g["tipo"] == "directo" else "miembro", seq, ahora, grupo, cuenta))
        c.execute("DELETE FROM grupo_entregas WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))
    _despertar_grupo(grupo)
    log.info("Grupos: alguien entró a %s (seq %d, época %d, Commit de %d bytes, %d Welcome de %d bytes)", _huella(grupo),
             seq, despues, len(commit), len(por_disp), sum(map(len, por_disp.values())))
    return {"seq": seq, "epoca": despues}


def grupo_rechazar(yo, d):
    """No deja entrar a un pendiente. Solo un admin."""
    grupo = _grupo(d.get("grupo"))
    cuenta = _texto(d.get("cuenta"), "cuenta", _RE_CUENTA)
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        _solo_grupos(c, grupo, "rechazos (para cerrarlo, sal del chat)")
        t = _fila_miembro(c, grupo, cuenta)
        if not t or t["estado"] != "pendiente":
            raise _PeticionMala(404, "Esa persona no está pendiente en el grupo")
        if t["en_arbol"]:      # su lugar viejo sigue en el árbol: queda como «salió» para que un admin lo quite
            c.execute("UPDATE grupo_miembros SET estado = 'salio', t = ? WHERE grupo = ? AND cuenta = ?",
                      (time.time(), grupo, cuenta))
        else:
            c.execute("DELETE FROM grupo_miembros WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))
        c.execute("DELETE FROM grupo_entregas WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))
    log.info("Grupos: un pendiente rechazado en %s", _huella(grupo))
    return {"ok": True}


def grupo_quitar(yo, d):
    """Saca a alguien con su Commit (Remove), de un golpe: revisa la época, guarda el Commit, sube la época, lo deja
    fuera y borra sus Welcome sin entregar. Desde ahí ya no recibe nada del grupo. Solo un admin."""
    grupo = _grupo(d.get("grupo"))
    cuenta = _texto(d.get("cuenta"), "cuenta", _RE_CUENTA)
    commit = _b64(d.get("commit"), "commit")
    _, epoca = _revisar_mls(grupo, commit, "commit", solo_commit=True)
    if cuenta == yo:
        raise _PeticionMala(400, "Para salirte del grupo usa «Salir»")
    _frenar(yo, "mensaje", MENSAJES_MIN)
    _gastar(yo, len(commit))
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        _solo_grupos(c, grupo, "quitar a la otra persona (para cerrarlo, sal del chat)")
        g = _fila_grupo(c, grupo)
        t = _fila_miembro(c, grupo, cuenta)
        if not t or not t["en_arbol"]:
            raise _PeticionMala(404, "Esa persona no está en el grupo")
        _revisar_epoca(g, epoca)
        _frenar(grupo, "commit", COMMITS_MIN, "tope_commits")
        seq, despues = _anotar(c, g, "handshake", commit, yo)
        c.execute("UPDATE grupo_miembros SET estado = CASE WHEN estado = 'pendiente' THEN 'pendiente' ELSE 'salio' END, "
                  "rol = 'miembro', en_arbol = 0, t = ? WHERE grupo = ? AND cuenta = ?", (time.time(), grupo, cuenta))
        c.execute("DELETE FROM grupo_welcomes WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))
        c.execute("DELETE FROM grupo_invitaciones WHERE grupo = ? AND cuenta = ?", (grupo, cuenta))   # sus códigos
    _despertar_grupo(grupo)
    log.info("Grupos: alguien salió de %s con su Remove (seq %d, época %d, Commit de %d bytes)", _huella(grupo), seq,
             despues, len(commit))
    return {"seq": seq, "epoca": despues}


def grupo_salir(yo, d):
    """Se sale del grupo: deja de recibir al instante. Su lugar en el árbol MLS lo quita un admin con su Remove (le
    sale en «por_quitar»). Sus códigos de invitación dejan de servir. Si era el único admin, el miembro activo más
    antiguo queda de admin (sin códigos: saca los suyos)."""
    grupo = _grupo(d.get("grupo"))
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        f = _fila_miembro(c, grupo, yo)
        if not f or f["estado"] == "salio":
            raise _PeticionMala(404, "Ese grupo no existe o no estás en él")
        ahora = time.time()
        g = _fila_grupo(c, grupo)
        if g["tipo"] == "directo":
            _cerrar_directo(c, grupo, ahora)
            cerrado = True
        else:
            cerrado = False
        c.execute("DELETE FROM grupo_entregas WHERE grupo = ? AND cuenta = ?", (grupo, yo))
        if cerrado:
            pass
        elif f["estado"] == "pendiente" and not f["en_arbol"]:
            c.execute("DELETE FROM grupo_miembros WHERE grupo = ? AND cuenta = ?", (grupo, yo))
        else:
            c.execute("UPDATE grupo_miembros SET estado = 'salio', rol = 'miembro', t = ? WHERE grupo = ? AND cuenta = ?",
                      (ahora, grupo, yo))
            c.execute("DELETE FROM grupo_welcomes WHERE grupo = ? AND cuenta = ?", (grupo, yo))
            c.execute("DELETE FROM grupo_invitaciones WHERE grupo = ? AND cuenta = ?", (grupo, yo))   # sus códigos
            if f["rol"] == "admin" and not c.execute("SELECT 1 FROM grupo_miembros WHERE grupo = ? AND estado = "
                                                     "'activo' AND rol = 'admin'", (grupo,)).fetchone():
                sig = c.execute("SELECT cuenta FROM grupo_miembros WHERE grupo = ? AND estado = 'activo' "
                                "ORDER BY desde_seq, cuenta LIMIT 1", (grupo,)).fetchone()
                if sig:
                    c.execute("UPDATE grupo_miembros SET rol = 'admin' WHERE grupo = ? AND cuenta = ?",
                              (grupo, sig["cuenta"]))
                    log.info("Grupos: %s tiene admin nuevo", _huella(grupo))
    log.info("Grupos: alguien salió de %s", _huella(grupo))
    return {"ok": True}


def grupo_mandar(yo, d):
    """Un paquete MLS al final de la bitácora. El tipo y la época salen del propio mensaje (el hub ya no le cree a la
    app): un mensaje de aplicación cifrado (texto, voz, nombre) lo manda cualquier miembro activo; un Commit, solo un
    admin, y sube la época. Los dos dan 409 si la época del mensaje no es la de ahora."""
    grupo = _grupo(d.get("grupo"))
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    datos = _b64(d.get("datos"), "datos")
    tipo, epoca = _revisar_mls(grupo, datos, "datos")
    if "aviso" in d and not isinstance(d.get("aviso"), bool):
        raise _PeticionMala(400, "aviso tiene que ser true o false")
    aviso = d.get("aviso") is not False                  # un visto o un borrado: no cuenta como mensaje nuevo
    _frenar(yo, "mensaje", MENSAJES_MIN)
    _gastar(yo, len(datos))
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=(tipo == "handshake"))
        _dispositivo_conocido(c, yo, disp)
        g = _fila_grupo(c, grupo)
        _revisar_epoca(g, epoca)
        if tipo == "handshake":
            _frenar(grupo, "commit", COMMITS_MIN, "tope_commits")
        seq, despues = _anotar(c, g, tipo, datos, yo, aviso=aviso)
    _despertar_grupo(grupo)
    if tipo == "handshake":
        log.info("Grupos: Commit en %s (seq %d, época %d, %d bytes)", _huella(grupo), seq, despues, len(datos))
    return {"seq": seq, "epoca": despues}


def grupo_olvidar(yo, d):
    """Da de baja un dispositivo propio: borra sus llaves y sus Welcome y libera su lugar de los 5. No lo saca de los
    árboles MLS de sus grupos (eso lo hace un admin con quitar, o la cuenta al salir)."""
    disp = _texto(d.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        if not c.execute("SELECT 1 FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?",
                         (yo, disp)).fetchone():
            raise _PeticionMala(404, "Ese dispositivo no está dado de alta", {"motivo": "dispositivo"})
        c.execute("DELETE FROM grupo_llaves WHERE cuenta = ? AND dispositivo = ?", (yo, disp))
        c.execute("DELETE FROM grupo_entregas WHERE cuenta = ? AND dispositivo = ?", (yo, disp))
        c.execute("DELETE FROM grupo_welcomes WHERE cuenta = ? AND dispositivo = ?", (yo, disp))
        c.execute("DELETE FROM grupo_dispositivos WHERE cuenta = ? AND dispositivo = ?", (yo, disp))
    log.info("Grupos: un dispositivo dado de baja")
    return {"ok": True}


def grupo_ttl(yo, d):
    """Cuánto viven los paquetes y blobs del grupo en el hub (1 h, 24 h o 7 días). Solo un admin."""
    grupo = _grupo(d.get("grupo"))
    segundos = d.get("segundos")
    if type(segundos) is not int or segundos not in TTLS:
        raise _PeticionMala(400, "«segundos» tiene que ser 3600, 86400 o 604800")
    _frenar(yo, "accion", ACCIONES_MIN)
    with _candado, _transaccion() as c:
        _exigir(c, grupo, yo, admin=True)
        c.execute("UPDATE grupos SET ttl = ? WHERE id = ?", (segundos, grupo))
    log.info("Grupos: %s ahora dura %d s", _huella(grupo), segundos)
    return {"ttl": segundos}


def _hay_algo(yo, disp, desde, solo):
    """¿Hay un Welcome que este dispositivo todavía no ha visto (sin grupo=) o un paquete nuevo en algún grupo donde la
    cuenta está activa? Un Welcome ya entregado y sin ack sale en cada respuesta, pero no despierta la espera."""
    with _lectura() as c:
        if not solo and c.execute("SELECT 1 FROM grupo_welcomes WHERE cuenta = ? AND dispositivo = ? AND "
                                  "entregado IS NULL LIMIT 1", (yo, disp)).fetchone():
            return True
        for f in c.execute("SELECT grupo, desde_seq FROM grupo_miembros WHERE cuenta = ? AND estado = 'activo'",
                           (yo,)).fetchall():
            if solo and f["grupo"] != solo:
                continue
            base = max(desde.get(f["grupo"], 0), f["desde_seq"] or 0)
            if c.execute("SELECT 1 FROM grupo_mensajes WHERE grupo = ? AND seq > ? LIMIT 1",
                         (f["grupo"], base)).fetchone():
                return True
    return False


def _acks(texto):
    """Los ids de Welcome que el dispositivo ya procesó («ack=id,id»)."""
    if not texto:
        return []
    ids = texto.split(",")
    if len(ids) > MAX_ACK or not all(_RE_WELCOME.fullmatch(i) for i in ids):
        raise _PeticionMala(400, "«ack» no es válido")
    return ids


def grupo_bandeja(yo, q):
    """Lo nuevo de los grupos donde la cuenta está activa (por grupo, después del seq de «desde» y nunca de antes de
    entrar), en orden de grupo y seq, más los Welcome de este dispositivo. Con espera, se queda hasta esos segundos
    (máximo 25) a que llegue algo. Si no cabe todo, «mas»: true y se vuelve a pedir.

    Los Welcome salen con su id hasta que el dispositivo los confirma con «ack» en una bandeja siguiente (antes se
    borraban al entregarse y una respuesta perdida dejaba a la persona fuera). Con «grupo=» no se tocan: ni salen ni se
    confirman (antes esa bandeja entregaba, y borraba, los Welcome de otros grupos; hallazgo del auditor)."""
    disp = _texto(q.get("dispositivo"), "dispositivo", _RE_DISPOSITIVO)
    desde = _desde_mapa(q.get("desde") or "")
    solo = _grupo(q["grupo"]) if q.get("grupo") else None
    acks = _acks(q.get("ack"))
    if solo and acks:
        raise _PeticionMala(400, "«ack» va en una bandeja sin «grupo»")
    espera = _numero_q(q.get("espera"), "espera", ESPERA_MAX)
    with _candado, _transaccion() as c:
        _dispositivo_conocido(c, yo, disp)
        for i in acks:
            c.execute("DELETE FROM grupo_welcomes WHERE id = ? AND cuenta = ? AND dispositivo = ?", (i, yo, disp))
    _esperar(yo, espera, lambda: _hay_algo(yo, disp, desde, solo))
    mensajes, welcomes, peso, mas = [], [], 0, False
    with _candado, _transaccion() as c:
        for f in c.execute("SELECT grupo, desde_seq FROM grupo_miembros WHERE cuenta = ? AND estado = 'activo' "
                           "ORDER BY grupo", (yo,)).fetchall():
            if solo and f["grupo"] != solo:
                continue
            base = max(desde.get(f["grupo"], 0), f["desde_seq"] or 0)
            filas = c.execute("SELECT seq, tipo, epoca, datos, t FROM grupo_mensajes WHERE grupo = ? AND seq > ? "
                              "ORDER BY seq LIMIT ?", (f["grupo"], base, BANDEJA_MAX + 1 - len(mensajes))).fetchall()
            for m in filas:
                if len(mensajes) >= BANDEJA_MAX or (mensajes and peso + len(m["datos"]) > BANDEJA_BYTES):
                    mas = True
                    break
                peso += len(m["datos"])
                mensajes.append({"grupo": f["grupo"], "seq": m["seq"], "tipo": m["tipo"], "epoca": m["epoca"],
                                 "datos": base64.b64encode(m["datos"]).decode("ascii"), "t": m["t"]})
            if mas:
                break
        if not solo:
            ahora = time.time()
            for w in c.execute("SELECT id, grupo, datos, seq, epoca, entregado FROM grupo_welcomes WHERE cuenta = ? "
                               "AND dispositivo = ? ORDER BY t, id", (yo, disp)).fetchall():
                welcomes.append({"id": w["id"], "grupo": w["grupo"], "seq": w["seq"], "epoca": w["epoca"],
                                 "datos": base64.b64encode(w["datos"]).decode("ascii")})
                if w["entregado"] is None:
                    c.execute("UPDATE grupo_welcomes SET entregado = ? WHERE id = ?", (ahora, w["id"]))
    if welcomes:
        log.info("Grupos: %d Welcome para un dispositivo", len(welcomes))
    return {"ahora": time.time(), "mensajes": mensajes, "welcomes": welcomes, "mas": mas}


def _avisos_desde(yo, desde):
    """(ahora, grupos con mensajes de app nuevos desde «desde» que no mandó la propia cuenta). Bajo _candado: todo lo
    que se escribió antes de «ahora» ya está en la base, así que pedir después desde «ahora» no se salta nada."""
    with _candado, _lectura() as c:
        ahora = time.time()
        filas = c.execute("SELECT m.grupo, COUNT(*) AS nuevos, MAX(m.t) AS ultimo_t FROM grupo_mensajes m "
                          "JOIN grupo_miembros gm ON gm.grupo = m.grupo AND gm.cuenta = ? AND gm.estado = 'activo' "
                          "WHERE m.tipo = 'app' AND m.aviso = 1 AND m.de != ? AND m.t > ? AND m.seq > COALESCE(gm.desde_seq, 0) "
                          "GROUP BY m.grupo ORDER BY ultimo_t DESC", (yo, yo, desde)).fetchall()
    return ahora, [{"grupo": f["grupo"], "nuevos": f["nuevos"], "ultimo_t": f["ultimo_t"]} for f in filas]


def grupo_avisos(yo, q):
    """Para la compu y el Pin, que no tienen llaves: cuántos mensajes de app nuevos hay por grupo desde «desde» (un
    momento, el «ahora» de la respuesta anterior), sin datos, sin seq y sin quién los mandó. Con espera, como la
    bandeja."""
    desde = _numero_q(q.get("desde"), "desde")
    espera = _numero_q(q.get("espera"), "espera", ESPERA_MAX)
    _esperar(yo, espera, lambda: bool(_avisos_desde(yo, desde)[1]))
    ahora, grupos = _avisos_desde(yo, desde)
    return {"ahora": ahora, "grupos": grupos}


def _escribir_por_pedazos(ruta, entrada, largo):
    """Copia «largo» bytes de la petición a un archivo nuevo (0600), de TROZO en TROZO. Si llega menos, 400 y no queda
    nada."""
    BLOBS.mkdir(parents=True, exist_ok=True)
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            queda = largo
            while queda > 0:
                trozo = entrada.read(min(TROZO, queda))
                if not trozo:
                    raise _PeticionMala(400, "El archivo llegó incompleto")
                f.write(trozo)
                queda -= len(trozo)
    except BaseException:
        ruta.unlink(missing_ok=True)
        raise


def _dia_de(vence):
    """El día (UTC, contado desde 1970) en que ya venció algo: lo que vence a media tarde cuenta hasta que acaba el día.
    Así la cuota no guarda la hora exacta de cada blob (con ella se podría volver a saber de quién es cada uno)."""
    return int(vence // 86400) + 1


def _sumar_cuota(c, cuenta, vence, tamano):
    c.execute("INSERT INTO grupo_cuota (cuenta, dia, tamano) VALUES (?, ?, ?) ON CONFLICT (cuenta, dia) "
              "DO UPDATE SET tamano = tamano + excluded.tamano", (cuenta, _dia_de(vence), tamano))


def _revisar_espacio(c, yo, n):
    usado = c.execute("SELECT COALESCE(SUM(tamano), 0) FROM grupo_cuota WHERE cuenta = ? AND dia > ?",
                      (yo, time.time() / 86400)).fetchone()[0]
    if usado + n > MAX_BLOBS_CUENTA:
        raise _PeticionMala(413, "Ya hay muchas notas tuyas guardadas: espera a que se borren las viejas",
                            {"motivo": "espacio"})


def grupo_subir_blob(yo, grupo, entrada, largo):
    """Guarda un blob cifrado (la nota de voz) con un id al azar. Solo un miembro activo del grupo. Se revisa antes de
    leer el cuerpo (de fuera o sin espacio, ni un byte llega al disco), se copia por pedazos a un «.parcial» y se
    vuelve a revisar al guardarlo."""
    grupo = _grupo(grupo)
    if not largo:
        raise _PeticionMala(400, "Falta el archivo")
    if largo > MAX_BLOB:
        raise _PeticionMala(413, "El archivo pesa más de 6 MB")
    _frenar(yo, "mensaje", MENSAJES_MIN)
    with _lectura() as c:
        _exigir(c, grupo, yo)
        _revisar_espacio(c, yo, largo)
    bid = secrets.token_urlsafe(24)
    parcial = BLOBS / f"{bid}.parcial"
    _escribir_por_pedazos(parcial, entrada, largo)
    try:
        with _candado, _transaccion() as c:
            _exigir(c, grupo, yo)
            _revisar_espacio(c, yo, largo)
            ahora = time.time()
            ttl = c.execute("SELECT ttl FROM grupos WHERE id = ?", (grupo,)).fetchone()
            _sumar_cuota(c, yo, ahora + ((ttl and ttl["ttl"]) or TTL_FABRICA), largo)
            c.execute("INSERT INTO grupo_blobs (id, grupo, cuenta, tamano, t) VALUES (?, ?, NULL, ?, ?)",
                      (bid, grupo, largo, ahora))
            os.replace(parcial, BLOBS / bid)
    finally:
        parcial.unlink(missing_ok=True)
    log.info("Grupos: blob nuevo de %d bytes en %s", largo, _huella(grupo))
    return {"blob": bid}


def grupo_ruta_blob(yo, bid):
    """Dónde está un blob, solo para un miembro activo de su grupo. Si no está o no es para ti, 404 (sin decir cuál de
    las dos)."""
    if not isinstance(bid, str) or not _RE_BLOB.fullmatch(bid):
        raise _PeticionMala(404, "Ese archivo ya no está")
    with _lectura() as c:
        b = c.execute("SELECT grupo FROM grupo_blobs WHERE id = ?", (bid,)).fetchone()
        f = _fila_miembro(c, b["grupo"], yo) if b else None
    if not f or f["estado"] != "activo":
        raise _PeticionMala(404, "Ese archivo ya no está")
    return BLOBS / bid


_GRUPOS_POST = {"llaves": grupo_llaves, "crear": grupo_crear, "invitar": grupo_invitar, "unirse": grupo_unirse,
                "paquetes": grupo_paquetes, "aprobar": grupo_aprobar, "rechazar": grupo_rechazar,
                "quitar": grupo_quitar, "salir": grupo_salir, "mandar": grupo_mandar, "ttl": grupo_ttl,
                "olvidar": grupo_olvidar, "directo": grupo_directo}


def _limpiar_grupos(ahora):
    """Lo que ya no sirve en los grupos:
      - mensajes (app y handshake) y blobs más viejos que el ttl de su grupo, y Welcome sin ack de más de 7 días;
      - los grupos donde ya no queda nadie activo, con todo lo suyo;
      - invitaciones vencidas;
      - KeyPackages de más de 30 días y dispositivos que no se asoman en 30 días (con sus llaves y sus Welcome);
      - la fila de quien salió (y ya lo quitaron del árbol), a los 7 días;
      - archivos de blob sin su fila (un apagón entre escribirlo y guardarlo), a la hora;
      - quién mandó cada paquete, a los RECUERDA_REMITENTE segundos, y la cuota de los días que ya pasaron."""
    borrar = []
    with _candado, _transaccion() as c:
        for g in [r["id"] for r in c.execute(
                "SELECT id FROM grupos g WHERE NOT EXISTS (SELECT 1 FROM grupo_miembros m WHERE m.grupo = g.id "
                "AND m.estado = 'activo')").fetchall()]:
            borrar += [r["id"] for r in c.execute("SELECT id FROM grupo_blobs WHERE grupo = ?", (g,)).fetchall()]
            c.execute("DELETE FROM grupo_mensajes WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupo_welcomes WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupo_blobs WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupo_invitaciones WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupo_entregas WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupo_miembros WHERE grupo = ?", (g,))
            c.execute("DELETE FROM grupos WHERE id = ?", (g,))
        borrar += [r["id"] for r in c.execute(
            "SELECT id FROM grupo_blobs WHERE t < ? - COALESCE((SELECT g.ttl FROM grupos g "
            "WHERE g.id = grupo_blobs.grupo), 0)", (ahora,)).fetchall()]
        c.execute("DELETE FROM grupo_blobs WHERE t < ? - COALESCE((SELECT g.ttl FROM grupos g "
                  "WHERE g.id = grupo_blobs.grupo), 0)", (ahora,))
        c.execute("DELETE FROM grupo_mensajes WHERE t < ? - COALESCE((SELECT g.ttl FROM grupos g "
                  "WHERE g.id = grupo_mensajes.grupo), 0)", (ahora,))
        c.execute("DELETE FROM grupo_welcomes WHERE t < ?", (ahora - DURA_WELCOME,))
        c.execute("UPDATE grupo_mensajes SET de = NULL WHERE de IS NOT NULL AND t < ?", (ahora - RECUERDA_REMITENTE,))
        c.execute("DELETE FROM grupo_cuota WHERE dia <= ?", (ahora / 86400,))
        c.execute("DELETE FROM grupo_invitaciones WHERE expira < ?", (ahora,))
        c.execute("DELETE FROM grupo_llaves WHERE t < ?", (ahora - DURA_LLAVE,))
        c.execute("DELETE FROM grupo_entregas WHERE t < ?", (ahora - DURA_LLAVE,))
        for d in c.execute("SELECT cuenta, dispositivo FROM grupo_dispositivos WHERE visto < ?",
                           (ahora - DURA_DISPOSITIVO,)).fetchall():
            c.execute("DELETE FROM grupo_llaves WHERE cuenta = ? AND dispositivo = ?", (d["cuenta"], d["dispositivo"]))
            c.execute("DELETE FROM grupo_entregas WHERE cuenta = ? AND dispositivo = ?",
                      (d["cuenta"], d["dispositivo"]))
            c.execute("DELETE FROM grupo_welcomes WHERE cuenta = ? AND dispositivo = ?",
                      (d["cuenta"], d["dispositivo"]))
        c.execute("DELETE FROM grupo_dispositivos WHERE visto < ?", (ahora - DURA_DISPOSITIVO,))
        c.execute("DELETE FROM grupo_miembros WHERE estado = 'salio' AND en_arbol = 0 AND t < ?",
                  (ahora - DURA_SALIDA,))
    for bid in borrar:                             # los archivos, ya guardado lo de la base
        (BLOBS / bid).unlink(missing_ok=True)
    try:
        sueltos = [p for p in BLOBS.iterdir() if p.is_file()]
    except OSError:
        sueltos = []
    if sueltos:
        with _lectura() as c:
            vivos = {r[0] for r in c.execute("SELECT id FROM grupo_blobs")}
        for p in sueltos:
            try:
                if p.name not in vivos and p.stat().st_mtime < ahora - 3600:
                    p.unlink(missing_ok=True)
            except OSError:
                pass
    reloj, hoy = time.monotonic(), int(time.time() // 86400)
    with _candado_veces:
        for k in [k for k, v in _veces.items() if not v or reloj - v[-1] >= 60]:
            del _veces[k]
        for k in [k for k in _bytes_dia if k[1] < hoy]:
            del _bytes_dia[k]
    if borrar:
        log.info("Grupos: limpieza, %d blobs vencidos", len(borrar))


# ------------------------------------------------------------------ HTTP
class Manejador(BaseHTTPRequestHandler):
    def do_POST(self):
        return self._seguro(self._do_POST)

    def do_GET(self):
        return self._seguro(self._do_GET)


    timeout = 60                       # un cliente que manda la petición a cuentagotas (slowloris) se corta solo

    def send_response(self, *a, **k):
        self._respondio = True
        return super().send_response(*a, **k)

    def _largo(self, tope=2_000_000, cortar=False):
        """Content-Length validado: basura o negativo -> 400; más grande que el tope -> 413 (o se corta al tope si
        cortar: se acepta por compatibilidad; antes se leía a medias y el cuerpo llegaba cortado)."""
        crudo = self.headers.get("Content-Length")
        if crudo in (None, ""):
            return 0
        try:
            n = int(str(crudo).strip())
        except ValueError:
            raise _PeticionMala(400, "Content-Length inválido")
        if n < 0:
            raise _PeticionMala(400, "Content-Length inválido")
        if n > tope:                       # más grande que lo que acepta esa ruta: 413 ya, sin esperar
            raise _PeticionMala(413, "Demasiado grande")
        return n

    def _seguro(self, fn):
        """Corre el manejador: nada que mande un cliente deja una traza, una conexión colgada o un 500 sin cuerpo."""
        self._respondio = False
        try:
            return fn()
        except _PeticionMala as e:
            self._error_limpio(e.codigo, e.texto, e.extra)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            ruta = re.sub(r"^/grupos/blob/.*", "/grupos/blob/<id>", str(self.path or "").split("?")[0][:80])
            log.warning("Petición %s %s: %s", self.command, ruta, e.__class__.__name__,
                        exc_info=True)
            self._error_limpio(500, "Error interno")

    def _error_limpio(self, codigo, texto, extra=None):
        self.close_connection = True
        if getattr(self, "_respondio", False):
            return
        try:
            datos = json.dumps({**(extra or {}), "error": texto}, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(datos)
        except OSError:
            pass

    server_version = "OnixWalkie/1"

    def log_message(self, fmt, *args):
        pass

    def _json(self, obj, codigo=200):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _cuenta(self):
        cid = (self.headers.get("X-Walkie-Cuenta") or "").strip()
        llave = (self.headers.get("X-Walkie-Llave") or "").strip()
        if not cid or not llave:
            self._json({"error": "sin cuenta"}, 401)
            return None
        with con() as c:
            fila = c.execute("SELECT llave FROM cuentas WHERE id = ?", (cid,)).fetchone()
            if not fila or not _igual(fila["llave"], _hash(llave)):
                self._json({"error": "cuenta"}, 401)
                return None
            c.execute("UPDATE cuentas SET visto = ? WHERE id = ?", (time.time(), cid))
        return cid

    def _cuerpo(self, maximo=64 * 1024):
        largo = self._largo(512 * 1048576)
        if largo > maximo:
            return None
        return self.rfile.read(largo) if largo else b""

    def _json_cuerpo(self):
        try:
            d = json.loads(self._cuerpo() or b"{}")
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}

    def _json_grupos(self):
        """El cuerpo JSON de una ruta de grupos: un objeto de hasta 2 MB; si no, 400 o 413 (sin traza)."""
        largo = self._largo(MAX_JSON_GRUPOS)
        crudo = self.rfile.read(largo) if largo else b""
        try:
            return _objeto(crudo)
        except _PeticionMala:
            raise
        except (ValueError, RecursionError):      # JSON roto, UTF-8 roto o anidado a propósito
            raise _PeticionMala(400, "JSON inválido")

    def _grupos_GET(self, yo, accion, q):
        _frenar(yo, "get", GETS_MIN)
        if accion == "lista":
            return self._json(grupo_lista(yo))
        if accion == "bandeja":
            return self._json(grupo_bandeja(yo, q))
        if accion == "avisos":
            return self._json(grupo_avisos(yo, q))
        m = re.fullmatch(r"blob/([A-Za-z0-9_-]{32})", accion)
        if m:
            try:
                f = open(grupo_ruta_blob(yo, m.group(1)), "rb")
            except OSError:
                raise _PeticionMala(404, "Ese archivo ya no está")
            with f:                                # por pedazos: 6 MB nunca juntos en memoria
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                while True:
                    trozo = f.read(TROZO)
                    if not trozo:
                        break
                    self.wfile.write(trozo)
            return
        raise _PeticionMala(404, "no existe")

    def _grupos_POST(self, yo, accion, q):
        if accion == "blob":                      # el único con cuerpo crudo: los bytes cifrados, por pedazos
            return self._json(grupo_subir_blob(yo, q.get("grupo"), self.rfile, self._largo(MAX_BLOB)))
        fn = _GRUPOS_POST.get(accion)
        if not fn:
            raise _PeticionMala(404, "no existe")  # (sin leer el cuerpo: la conexión se cierra)
        return self._json(fn(yo, self._json_grupos()))

    def _do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/salud":
            return self._json({"ok": True})
        yo = self._cuenta()
        if not yo:
            return
        if u.path.startswith("/grupos/"):
            return self._grupos_GET(yo, u.path[len("/grupos/"):], q)
        if u.path == "/amigos":
            return self._json(amigos(yo))
        if u.path == "/bandeja":
            try:
                desde, espera = float(q.get("desde") or 0), float(q.get("espera") or 0)
            except ValueError:
                desde, espera = 0.0, 0.0
            return self._json(bandeja(yo, desde, espera, q.get("con", "")[:20]))
        m = re.fullmatch(r"/audio/([0-9a-f]{16})\.mp3", u.path)
        if m:
            with con() as c:
                f = c.execute("SELECT * FROM mensajes WHERE id = ?", (m.group(1),)).fetchone()
            if not f or yo not in (f["de"], f["para"]) or not f["archivo"] or not (AUDIOS / f["archivo"]).exists():
                return self._json({"error": "Ese audio ya no está"}, 404)
            datos = (AUDIOS / f["archivo"]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)
            return
        self._json({"error": "no existe"}, 404)

    def _do_POST(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/registrar":
            return self._json(registrar(str(self._json_cuerpo().get("nombre") or "")))
        yo = self._cuenta()
        if not yo:
            return
        if u.path.startswith("/grupos/"):
            return self._grupos_POST(yo, u.path[len("/grupos/"):], q)
        if u.path == "/mandar":
            datos = self._cuerpo(MAX_AUDIO)
            if datos is None:
                return self._json({"error": "Muy largo: máximo un minuto"}, 413)
            r, codigo = mandar(yo, q.get("para", "")[:20], datos)
            return self._json(r, codigo)
        d = self._json_cuerpo()
        if u.path == "/perfil":
            nombre = str(d.get("nombre") or "").strip()[:40]
            color = d.get("color") if d.get("color") in COLORES else None
            with _candado, con() as c:
                if nombre:
                    c.execute("UPDATE cuentas SET nombre = ? WHERE id = ?", (nombre, yo))
                if color:
                    c.execute("UPDATE cuentas SET color = ? WHERE id = ?", (color, yo))
            return self._json(amigos(yo)["yo"])
        if u.path == "/invitar":
            return self._json(invitar(yo))
        if u.path == "/aceptar":
            r, codigo = aceptar(yo, d.get("codigo"))
            return self._json(r, codigo)
        if u.path == "/quitar":
            otro = str(d.get("id") or "")[:20]
            with _candado, con() as c:
                c.execute("DELETE FROM amigos WHERE (a = ? AND b = ?) OR (a = ? AND b = ?)", (yo, otro, otro, yo))
                # ya no son amigos: su chat de dos se cierra (solo existe entre amigos)
                for g in c.execute("SELECT id FROM grupos WHERE par = ? AND tipo = 'directo' AND cerrado = 0",
                                   (_par(yo, otro),)).fetchall():
                    _cerrar_directo(c, g["id"], time.time())
            return self._json({"ok": True})
        if u.path == "/borrar":
            otro = str(d.get("con") or "")[:20]
            with _candado, con() as c:
                c.execute("INSERT OR REPLACE INTO borrados VALUES (?, ?, ?)", (yo, otro, time.time()))
            return self._json({"ok": True})
        if u.path == "/oido":
            with _candado, con() as c:
                c.execute("UPDATE mensajes SET oido = ? WHERE id = ? AND para = ? AND oido IS NULL",
                          (time.time(), str(d.get("id") or "")[:20], yo))
            return self._json({"ok": True})
        self._json({"error": "no existe"}, 404)


def main():
    os.umask(0o077)               # todo lo que crea el hub (base, journal, audios, blobs) solo para su usuario
    preparar()
    try:
        import av  # noqa: F401  (se carga de una vez: la primera nota de voz no espera unos segundos de más)
    except ImportError:
        log.warning("Falta PyAV: instala los requisitos de nube/requirements-nube.txt")

    def barrer():
        while True:
            try:
                limpiar()
            except Exception as e:
                log.warning("Limpieza: %s", e)
            time.sleep(BARRIDO_S)
    threading.Thread(target=barrer, daemon=True).start()
    srv = _ServidorLimitado(("127.0.0.1", PUERTO), Manejador, maximo=200)
    srv.daemon_threads = True
    log.info("Walkie de Ónix en 127.0.0.1:%s (%s)", PUERTO, CARPETA)
    srv.serve_forever()


if __name__ == "__main__":
    main()
