"""Peticiones firmadas entre el Pin y tu PC (en tu Wi-Fi). Desde el firmware 0.7.7 el token de la casa ya no viaja.

Antes cada petición del Pin llevaba el token de la casa en claro (X-Onix-Token, HTTP en tu Wi-Fi): quien lo copiara
podía mandarle órdenes de voz a Ónix, y alguien que se hiciera pasar por tu PC se lo quedaba. Ahora:

- **Llave del Pin.** HMAC-SHA256(token de la casa, "onix-pin:" + id del Pin). La calculan los dos lados y nunca viaja.
  Sirve solo para /pin/*: no abre /cel/* (la app y el Atajo) aunque alguien la sacara del Pin.
- **Cada petición firmada.** El Pin manda X-Onix-Pin, X-Onix-Ts (hora unix), X-Onix-Nonce (8 bytes al azar) y
  X-Onix-Firma = HMAC(llave, MÉTODO \\n RUTA \\n TS \\n NONCE \\n SHA256(cuerpo)). La ruta va con su query, tal cual.
  Tu PC rechaza firmas malas, horas a más de 5 min (salvo en GET /pin/estado, cuando el Pin aún no sabe la hora; los
  nonces de esas peticiones se guardan en disco, en ~/.onix/pin_sin_hora) y nonces repetidos (no se puede reenviar una
  petición copiada).
- **Las respuestas también.** En lo que contesta tu PC va X-Onix-Firma-R = HMAC(llave, "R" \\n NONCE \\n SHA256(cuerpo)).
  El Pin la revisa en /pin/estado (de ahí salen las órdenes) y, una vez que vio una buena, ya no acepta respuestas sin
  firma: alguien que se haga pasar por tu PC no le puede dar órdenes.
- **El audio y las imágenes** que baja el reproductor del Pin (no puede poner encabezados) llevan la firma en la query:
  ?t=s1.<pin>.<ts>.<nonce>.<firma>, firmada como GET de la ruta sin query.
- **Sin vuelta atrás.** En cuanto tu PC ve una firma buena deja una marca (~/.onix/pin_firma) y desde ahí ya no acepta
  el token de la casa en /pin/* por tu Wi-Fi. Por el túnel de la nube no cambia nada: ahí ya va cifrado (WireGuard)
  y con la llave del túnel de ese Pin.
"""
import hashlib
import hmac
import threading
import time
from pathlib import Path

def _igual(a, b):
    """Comparación en tiempo constante que nunca revienta: con texto no ASCII (un token raro en una cabecera)
    hmac.compare_digest(str, str) lanzaba TypeError antes de revisar la llave."""
    a = a if isinstance(a, (bytes, bytearray)) else str(a if a is not None else "").encode("utf-8", "surrogatepass")
    b = b if isinstance(b, (bytes, bytearray)) else str(b if b is not None else "").encode("utf-8", "surrogatepass")
    return hmac.compare_digest(a, b)


VENTANA = 300                                       # segundos de diferencia de hora que se aceptan
MARCA = Path.home() / ".onix" / "pin_firma"
# Los nonces de las peticiones sin hora (el Pin recién prendido) se guardan en disco: a esas no las cuida la ventana de
# 5 min, y con la lista solo en memoria la misma petición se podía reenviar a los 10 min o después de reiniciar tu PC
SIN_HORA = Path.home() / ".onix" / "pin_sin_hora"
_nonces, _candado = {}, threading.Lock()
_sin_hora = None


def llave(token, pin_id):
    return hmac.new((token or "").encode(), ("onix-pin:" + (pin_id or "")).encode(), hashlib.sha256).digest()


def _sha(cuerpo):
    return hashlib.sha256(cuerpo or b"").hexdigest()


def mensaje(metodo, ruta, ts, nonce, cuerpo):
    return f"{metodo}\n{ruta}\n{ts}\n{nonce}\n{_sha(cuerpo)}".encode()


def firma(k, metodo, ruta, ts, nonce, cuerpo=b""):
    return hmac.new(k, mensaje(metodo, ruta, ts, nonce, cuerpo), hashlib.sha256).hexdigest()


def firma_respuesta(k, nonce, cuerpo):
    return hmac.new(k, f"R\n{nonce}\n{_sha(cuerpo)}".encode(), hashlib.sha256).hexdigest()


def _nonce_nuevo(nonce):
    ahora = time.time()
    with _candado:
        if len(_nonces) > 5000 or (_nonces and min(_nonces.values()) < ahora - 2 * VENTANA):
            for n in [n for n, t in _nonces.items() if t < ahora - 2 * VENTANA]:
                del _nonces[n]
        if nonce in _nonces:
            return False
        _nonces[nonce] = ahora
        return True


def _nonce_sin_hora_nuevo(nonce):
    """Como _nonce_nuevo, pero para siempre y en disco (una línea por cada vez que el Pin prende sin saber la hora)."""
    global _sin_hora
    with _candado:
        if _sin_hora is None:
            try:
                _sin_hora = set(SIN_HORA.read_text(encoding="utf-8").split())
            except (OSError, UnicodeDecodeError):
                _sin_hora = set()
        if nonce in _sin_hora:
            return False
        _sin_hora.add(nonce)
        try:
            SIN_HORA.parent.mkdir(parents=True, exist_ok=True)
            with open(SIN_HORA, "a", encoding="utf-8") as archivo:
                archivo.write(nonce + "\n")
        except OSError:
            pass                                    # sin disco queda en memoria: mejor eso que dejar al Pin fuera
        return True


def cabeceras_bien(pin_id, ts, nonce, f, sin_hora_ok=False):
    """Lo que se puede revisar sin leer el cuerpo: que la firma venga completa y con una hora aceptable. No dice que la
    firma sea buena (eso necesita el cuerpo): sirve para no leer un cuerpo grande de quien ni siquiera lo intenta."""
    if not (pin_id and 3 <= len(pin_id) <= 40 and nonce and 8 <= len(nonce) <= 64 and f and len(f) == 64):
        return False, "firma incompleta"
    if not nonce.isascii() or not nonce.replace("-", "").replace("_", "").isalnum():
        return False, "firma incompleta"
    try:
        t = int(ts)
    except (TypeError, ValueError):
        return False, "hora mala"
    if abs(time.time() - t) > VENTANA and not (sin_hora_ok and t < 1_000_000_000):
        return False, "hora fuera de rango"
    return True, None


def revisar(token, metodo, ruta, pin_id, ts, nonce, f, cuerpo=b"", sin_hora_ok=False):
    """(llave, None) si la firma es buena; (None, por qué) si no. sin_hora_ok: se acepta una hora de «recién prendido»
    (el Pin aún no la sabe); quien llama lo da solo en GET /pin/estado, y ese nonce no se vuelve a aceptar nunca."""
    if not token:
        return None, "sin token en esta compu"
    bien, por_que = cabeceras_bien(pin_id, ts, nonce, f, sin_hora_ok)
    if not bien:
        return None, por_que
    sin_hora = abs(time.time() - int(ts)) > VENTANA
    k = llave(token, pin_id)
    if not _igual(firma(k, metodo, ruta, ts, nonce, cuerpo), f.lower()):
        return None, "firma equivocada"
    if not (_nonce_sin_hora_nuevo(nonce) if sin_hora else _nonce_nuevo(nonce)):
        return None, "petición repetida"
    marcar()
    return k, None


def revisar_query(token, metodo, ruta_sin_query, t):
    """La firma que va en ?t=s1.<pin>.<ts>.<nonce>.<firma> (audio e imágenes)."""
    partes = (t or "").split(".")
    if len(partes) != 5 or partes[0] != "s1":
        return None, "sin firma"
    _, pin_id, ts, nonce, f = partes
    return revisar(token, metodo, ruta_sin_query, pin_id, ts, nonce, f)


def ya_firma():
    return MARCA.exists()


def marcar():
    if not MARCA.exists():
        try:
            MARCA.parent.mkdir(parents=True, exist_ok=True)
            MARCA.write_text(str(int(time.time())))
        except OSError:
            pass
