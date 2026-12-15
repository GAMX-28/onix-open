"""Firmas Ed25519 (RFC 8032) en Python puro, para no depender de «cryptography» en la PC.

Es la implementación de referencia de la sección 6 del RFC 8032, con las coordenadas reducidas mod p. No es de
tiempo constante: aquí solo se usa para VERIFICAR actualizaciones (datos públicos) y para firmar en la Mac de Alex,
donde nadie mide cuánto tarda. Firmar o verificar tarda unos milisegundos.
"""
import hashlib

p = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, p - 2, p) % p
_RAIZ_M1 = pow(2, (p - 1) // 4, p)


def _sha512(b):
    return hashlib.sha512(b).digest()


def _inv(x):
    return pow(x, p - 2, p)


def _sumar(P, Q):
    a = (P[1] - P[0]) * (Q[1] - Q[0]) % p
    b = (P[1] + P[0]) * (Q[1] + Q[0]) % p
    c = 2 * P[3] * Q[3] * d % p
    dd = 2 * P[2] * Q[2] % p
    e, f, g, h = b - a, dd - c, dd + c, b + a
    return (e * f % p, g * h % p, f * g % p, e * h % p)


def _por(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _sumar(Q, P)
        P = _sumar(P, P)
        s >>= 1
    return Q


def _iguales(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % p == 0


def _x_de(y, signo):
    if y >= p:
        return None
    x2 = (y * y - 1) * _inv(d * y * y + 1) % p
    if x2 == 0:
        return None if signo else 0
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p:
        x = x * _RAIZ_M1 % p
    if (x * x - x2) % p:
        return None
    if (x & 1) != signo:
        x = p - x
    return x


_GY = 4 * _inv(5) % p
_GX = _x_de(_GY, 0)
G = (_GX, _GY, 1, _GX * _GY % p)


def _comprimir(P):
    zi = _inv(P[2])
    x, y = P[0] * zi % p, P[1] * zi % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")


def _descomprimir(b):
    if len(b) != 32:
        return None
    y = int.from_bytes(b, "little")
    signo = y >> 255
    y &= (1 << 255) - 1
    x = _x_de(y, signo)
    return None if x is None else (x, y, 1, x * y % p)


def _expandir(semilla):
    h = _sha512(semilla)
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def _modL(b):
    return int.from_bytes(_sha512(b), "little") % L


def publica(semilla: bytes) -> bytes:
    """La llave pública (32 bytes) de una llave privada (semilla de 32 bytes)."""
    if len(semilla) != 32:
        raise ValueError("La llave privada debe ser de 32 bytes")
    a, _ = _expandir(semilla)
    return _comprimir(_por(a, G))


def firmar(semilla: bytes, mensaje: bytes) -> bytes:
    """Firma de 64 bytes (R || S)."""
    a, prefijo = _expandir(semilla)
    A = _comprimir(_por(a, G))
    r = _modL(prefijo + mensaje)
    R = _comprimir(_por(r, G))
    s = (r + _modL(R + A + mensaje) * a) % L
    return R + int.to_bytes(s, 32, "little")


def verificar(pub: bytes, mensaje: bytes, firma: bytes) -> bool:
    """True solo si la firma es de esa llave sobre ese mensaje. Nunca lanza excepción."""
    try:
        if len(pub) != 32 or len(firma) != 64:
            return False
        A = _descomprimir(pub)
        R = _descomprimir(firma[:32])
        if A is None or R is None:
            return False
        s = int.from_bytes(firma[32:], "little")
        if s >= L:
            return False
        h = _modL(firma[:32] + pub + mensaje)
        return _iguales(_por(s, G), _sumar(R, _por(h, A)))
    except Exception:
        return False
