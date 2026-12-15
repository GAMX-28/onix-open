"""El audio de Windows directo (Core Audio), sin teclas simuladas.

- Volumen exacto: lo pone en el número que pides al instante y sabe en cuánto quedó (con las teclas de
  volumen eran 50 toques y nunca sabías el porcentaje).
- Salida de audio: pasa el sonido a tus audífonos, a tus bocinas o a la tele, como el selector de la barra
  de tareas.

Habla con Windows por COM con ctypes puro (sin instalar nada). Si algo falla, quien llama usa el plan B
(teclas de volumen, o abrir Configuración > Sonido).
"""
import ctypes
import difflib
import logging
import re
import sys
import unicodedata
import uuid
from contextlib import contextmanager
from ctypes import POINTER, byref, c_float, c_uint, c_ulong, c_void_p, wintypes

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    @classmethod
    def de(cls, texto):
        g = cls()
        ctypes.memmove(byref(g), uuid.UUID(texto).bytes_le, 16)
        return g


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("valor", c_void_p), ("extra", c_void_p)]


CLSID_ENUMERADOR = GUID.de("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_ENUMERADOR = GUID.de("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_VOLUMEN = GUID.de("5CDF2C82-841E-4546-9722-0CF74078229A")
CLSID_POLITICA = GUID.de("870AF99C-171D-4F9E-AF0D-E63DF40C2BC9")
IID_POLITICA = GUID.de("F8679F50-850A-41CF-9C72-430F290290C8")      # IPolicyConfig (Windows 7 a 11)
PKEY_NOMBRE = PROPERTYKEY(GUID.de("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)
SALIDA, ACTIVO, CLSCTX_ALL = 0, 1, 23


def _metodo(p, indice, *tipos, res=getattr(ctypes, "HRESULT", ctypes.c_long)):   # HRESULT solo existe en Windows
    """Método número `indice` de la vtable de un objeto COM (HRESULT negativo = OSError)."""
    vtabla = ctypes.cast(p, POINTER(POINTER(c_void_p)))[0]
    return lambda *a: ctypes.WINFUNCTYPE(res, c_void_p, *tipos)(vtabla[indice])(p, *a)


def _soltar(p):
    if p:
        try:
            _metodo(p, 2, res=c_ulong)()
        except Exception:
            pass


@contextmanager
def _com():
    ole = ctypes.windll.ole32
    ole.CoInitializeEx.restype = ctypes.c_long
    hr = ole.CoInitializeEx(None, 0)                 # multihilo; si el hilo ya tenía COM, no pasa nada
    try:
        yield ole
    finally:
        if hr in (0, 1):
            ole.CoUninitialize()


def _crear(ole, clsid, iid):
    p = c_void_p()
    ole.CoCreateInstance.restype = ctypes.HRESULT
    ole.CoCreateInstance(byref(clsid), None, CLSCTX_ALL, byref(iid), byref(p))
    return p


@contextmanager
def _volumen_predeterminado():
    """IAudioEndpointVolume de la salida que estás usando."""
    with _com() as ole:
        enum = _crear(ole, CLSID_ENUMERADOR, IID_ENUMERADOR)
        disp, vol = c_void_p(), c_void_p()
        try:
            _metodo(enum, 4, ctypes.c_int, ctypes.c_int, POINTER(c_void_p))(SALIDA, 1, byref(disp))
            _metodo(disp, 3, POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p))(
                byref(IID_VOLUMEN), CLSCTX_ALL, None, byref(vol))
            yield vol
        finally:
            _soltar(vol)
            _soltar(disp)
            _soltar(enum)


# ---------------------------------------------------------------- volumen
def nivel():
    """(porcentaje 0-100, silenciado) de la salida actual."""
    with _volumen_predeterminado() as v:
        x, mudo = c_float(), wintypes.BOOL()
        _metodo(v, 9, POINTER(c_float))(byref(x))
        _metodo(v, 15, POINTER(wintypes.BOOL))(byref(mudo))
        return round(x.value * 100), bool(mudo.value)


def fijar(pct):
    """Pone el volumen en pct (y le quita el silencio). Regresa el porcentaje final."""
    pct = max(0, min(100, int(round(pct))))
    with _volumen_predeterminado() as v:
        _metodo(v, 7, c_float, c_void_p)(c_float(pct / 100), None)
        if pct > 0:
            _metodo(v, 14, wintypes.BOOL, c_void_p)(False, None)
    return pct


def cambiar(delta):
    """Sube o baja delta puntos. Regresa el porcentaje final."""
    actual, mudo = nivel()
    if mudo and delta > 0:
        silenciar(False)
    return fijar(actual + delta)


def silenciar(si=None):
    """si=None lo alterna. Regresa True si quedó en silencio."""
    with _volumen_predeterminado() as v:
        mudo = wintypes.BOOL()
        _metodo(v, 15, POINTER(wintypes.BOOL))(byref(mudo))
        nuevo = (not mudo.value) if si is None else bool(si)
        _metodo(v, 14, wintypes.BOOL, c_void_p)(nuevo, None)
        return nuevo


# ---------------------------------------------------------------- salidas (audífonos, bocinas, tele)
def _texto_de(ole, p):
    s = ctypes.cast(p, ctypes.c_wchar_p).value or ""
    ole.CoTaskMemFree(p)
    return s


def salidas():
    """[(id, nombre, es_la_actual)] de las salidas de audio conectadas."""
    lista = []
    with _com() as ole:
        enum = _crear(ole, CLSID_ENUMERADOR, IID_ENUMERADOR)
        col, actual = c_void_p(), ""
        try:
            pred = c_void_p()
            try:
                _metodo(enum, 4, ctypes.c_int, ctypes.c_int, POINTER(c_void_p))(SALIDA, 1, byref(pred))
                pid = c_void_p()
                _metodo(pred, 5, POINTER(c_void_p))(byref(pid))
                actual = _texto_de(ole, pid)
            except OSError:
                pass
            finally:
                _soltar(pred)
            _metodo(enum, 3, ctypes.c_int, wintypes.DWORD, POINTER(c_void_p))(SALIDA, ACTIVO, byref(col))
            n = c_uint()
            _metodo(col, 3, POINTER(c_uint))(byref(n))
            for i in range(n.value):
                disp, tienda = c_void_p(), c_void_p()
                try:
                    _metodo(col, 4, c_uint, POINTER(c_void_p))(i, byref(disp))
                    pid = c_void_p()
                    _metodo(disp, 5, POINTER(c_void_p))(byref(pid))
                    ident = _texto_de(ole, pid)
                    _metodo(disp, 4, wintypes.DWORD, POINTER(c_void_p))(0, byref(tienda))      # STGM_READ
                    pv = PROPVARIANT()
                    _metodo(tienda, 5, POINTER(PROPERTYKEY), POINTER(PROPVARIANT))(byref(PKEY_NOMBRE), byref(pv))
                    nombre = ctypes.cast(pv.valor, ctypes.c_wchar_p).value if pv.vt == 31 and pv.valor else ident
                    ole.PropVariantClear(byref(pv))
                    lista.append((ident, nombre, ident == actual))
                except OSError as e:
                    log.debug("Salida de audio %d: %s", i, e)
                finally:
                    _soltar(tienda)
                    _soltar(disp)
        finally:
            _soltar(col)
            _soltar(enum)
    return lista


def _poner_predeterminada(ident):
    with _com() as ole:
        pol = _crear(ole, CLSID_POLITICA, IID_POLITICA)
        try:
            for rol in (0, 1, 2):                      # consola, multimedia y llamadas
                _metodo(pol, 13, wintypes.LPCWSTR, ctypes.c_int)(ident, rol)
        finally:
            _soltar(pol)


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))


_TIPOS = {
    "audifonos": ("auricular", "headphone", "audifono", "airpods", "buds", "cascos", "earphone", "headset"),
    "bocinas": ("altavoz", "altavoces", "speaker", "bocina"),
    "tele": ("tv", "television", "hdmi", "nvidia high definition", "display audio", "monitor"),
}
_SINONIMOS = {"audifonos": "audifonos", "auriculares": "audifonos", "cascos": "audifonos", "headphones": "audifonos",
              "diadema": "audifonos", "headset": "audifonos", "airpods": "audifonos", "bocinas": "bocinas",
              "bocina": "bocinas", "altavoces": "bocinas", "altavoz": "bocinas", "speakers": "bocinas",
              "laptop": "bocinas", "compu": "bocinas", "tele": "tele", "television": "tele", "tv": "tele",
              "monitor": "tele", "pantalla": "tele"}


def nombre_bonito(nombre):
    """'Auriculares (WH-1000XM4 Stereo)' -> 'Auriculares WH-1000XM4 Stereo'."""
    return re.sub(r"\s+", " ", re.sub(r"[()]", " ", nombre or "")).strip()


def elegir(lista, que):
    """La salida que pediste ("audífonos", "bocinas", "la tele", "las JBL"), o la siguiente si no dijiste cuál."""
    if not lista:
        return None
    q = re.sub(r"^(?:los|las|el|la|mis|mi|unos|unas)\s+", "", _n(que).strip())
    if not q:                                   # "cambia el audio": a la siguiente
        i = next((k for k, x in enumerate(lista) if x[2]), -1)
        return lista[(i + 1) % len(lista)]
    tipo = _SINONIMOS.get(q.replace(" ", "")) or _SINONIMOS.get(q.split()[0] if q.split() else "")
    if tipo:
        candidatos = []
        for x in lista:
            n = _n(x[1])
            if any(k in n for k in _TIPOS[tipo]):
                pena = 1 if ("manos libres" in n or "hands free" in n or "headset" in n) and q not in ("headset", "diadema") else 0
                candidatos.append((pena, x[2], x))
        if candidatos:
            candidatos.sort(key=lambda c: (c[0], c[1]))   # los de buena calidad primero, y si ya estás en uno, otro
            return candidatos[0][2]
    # por nombre: "las JBL", "la Realtek", "los Sony"
    nombres = {_n(x[1]): x for x in lista}
    for n, x in nombres.items():
        if q in n:
            return x
    parecido = difflib.get_close_matches(q, nombres, n=1, cutoff=0.45)
    return nombres[parecido[0]] if parecido else None


def usar_salida(que=""):
    """Cambia la salida de audio. Regresa (ok, texto para decirte)."""
    lista = salidas()
    if not lista:
        return False, "No encontré salidas de audio conectadas"
    x = elegir(lista, que)
    if not x:
        nombres = ", ".join(nombre_bonito(n) for _, n, _ in lista)
        return False, f"No encontré {que} conectados. Tienes: {nombres}"
    if x[2]:
        return True, f"Ya estás en {nombre_bonito(x[1])}"
    _poner_predeterminada(x[0])
    return True, f"Audio en {nombre_bonito(x[1])}"


# ---------------------------------------------------------------- en la Mac
if sys.platform == "darwin":                     # el volumen de la Mac con AppleScript (nucleo/mac.py)
    from nucleo.mac import cambiar, fijar, nivel, silenciar  # noqa: F811,E402

    def salidas():
        return []

    def usar_salida(que=""):  # noqa: F811
        return False, "En la Mac cambia la salida en el ícono de sonido de la barra de arriba"
