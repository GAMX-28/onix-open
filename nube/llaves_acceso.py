"""Llaves de acceso (passkeys / WebAuthn) para el portal de Ónix: entrar con Face ID, Touch ID o la huella del cel,
sin contraseña y sin que un sitio falso las pueda usar (la llave está amarrada a onixpin.com).

Solo lo necesario, revisado a mano y sin dependencias nuevas (cryptography ya está en el portal):
- CBOR: un lector mínimo (lo que mandan los autenticadores: mapas, arreglos, enteros, bytes, texto, bool).
- Registro: se pide atestación «none»; se guarda la llave pública (COSE) que viene en authenticatorData. No se confía
  en la atestación (no hace falta para entrar: lo que importa es que la llave sea la misma después).
- Entrada: se revisan tipo, reto, origen, hash del rpId, bandera de presencia (UP) y de verificación (UV: Face ID /
  código del cel), el contador (si baja, alguien clonó la llave) y la firma (ES256, EdDSA o RS256).

Funciones puras: el portal guarda los retos y las llaves en su base. Pruebas en tests/test_llaves_acceso.py con un
autenticador de software.
"""
import base64
import hashlib
import json
import struct

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

ES256, EDDSA, RS256 = -7, -8, -257
ALGORITMOS = [ES256, EDDSA, RS256]


class LlaveMala(ValueError):
    """Algo de la llave o la respuesta no cuadra (se le dice al usuario «no se pudo», nunca el detalle)."""


def b64u(datos):
    return base64.urlsafe_b64encode(datos).decode().rstrip("=")


def de_b64u(texto):
    if not isinstance(texto, str) or len(texto) > 20000:
        raise LlaveMala("base64")
    try:
        return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))
    except (ValueError, TypeError) as e:
        raise LlaveMala("base64") from e


# ------------------------------------------------------------------ CBOR mínimo
def _cbor(d, i, prof=0):
    if prof > 16:
        raise LlaveMala("cbor profundo")
    if i >= len(d):
        raise LlaveMala("cbor corto")
    b = d[i]
    tipo, info = b >> 5, b & 0x1F
    i += 1
    if info < 24:
        n = info
    elif info == 24:
        n = d[i]; i += 1
    elif info == 25:
        n = struct.unpack(">H", d[i:i + 2])[0]; i += 2
    elif info == 26:
        n = struct.unpack(">I", d[i:i + 4])[0]; i += 4
    elif info == 27:
        n = struct.unpack(">Q", d[i:i + 8])[0]; i += 8
    else:
        raise LlaveMala("cbor indefinido")
    if tipo == 0:
        return n, i
    if tipo == 1:
        return -1 - n, i
    if tipo in (2, 3):
        if i + n > len(d):
            raise LlaveMala("cbor corto")
        v = d[i:i + n]
        return (bytes(v) if tipo == 2 else v.decode("utf-8")), i + n
    if tipo == 4:
        if n > 1000:
            raise LlaveMala("cbor grande")
        salida = []
        for _ in range(n):
            v, i = _cbor(d, i, prof + 1)
            salida.append(v)
        return salida, i
    if tipo == 5:
        if n > 1000:
            raise LlaveMala("cbor grande")
        salida = {}
        for _ in range(n):
            k, i = _cbor(d, i, prof + 1)
            v, i = _cbor(d, i, prof + 1)
            if isinstance(k, (list, dict)):
                raise LlaveMala("cbor llave rara")
            salida[k] = v
        return salida, i
    if tipo == 7:
        if info == 20:
            return False, i
        if info == 21:
            return True, i
        if info == 22:
            return None, i
    raise LlaveMala("cbor tipo")


def cbor(datos):
    v, i = _cbor(bytes(datos), 0)
    return v, i


# ------------------------------------------------------------------ authenticatorData
def _auth_data(ad, rp_id, pedir_uv=True):
    if len(ad) < 37:
        raise LlaveMala("authData corto")
    if ad[:32] != hashlib.sha256(rp_id.encode()).digest():
        raise LlaveMala("rpId")
    flags = ad[32]
    if not flags & 0x01:
        raise LlaveMala("sin presencia")
    if pedir_uv and not flags & 0x04:
        raise LlaveMala("sin verificación (Face ID o código)")
    contador = struct.unpack(">I", ad[33:37])[0]
    return flags, contador


def _client_data(cdj, tipo, reto, origenes):
    try:
        c = json.loads(cdj.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise LlaveMala("clientData") from e
    if not isinstance(c, dict) or c.get("type") != tipo:
        raise LlaveMala("tipo")
    if not isinstance(c.get("challenge"), str) or c["challenge"] != reto:
        raise LlaveMala("reto")
    if c.get("origin") not in origenes:
        raise LlaveMala("origen")
    if c.get("crossOrigin") is True:
        raise LlaveMala("crossOrigin")


# ------------------------------------------------------------------ opciones para el navegador
def opciones_registro(rp_id, rp_nombre, usuario_id, correo, nombre, reto, excluir=()):
    return {
        "challenge": reto,
        "rp": {"id": rp_id, "name": rp_nombre},
        "user": {"id": b64u(usuario_id.encode()[:64]), "name": correo, "displayName": nombre or correo},
        "pubKeyCredParams": [{"type": "public-key", "alg": a} for a in ALGORITMOS],
        "timeout": 120000,
        "attestation": "none",
        "authenticatorSelection": {"residentKey": "required", "requireResidentKey": True, "userVerification": "required"},
        "excludeCredentials": [{"type": "public-key", "id": x} for x in excluir][:50],
    }


def opciones_entrada(rp_id, reto, permitidas=()):
    o = {"challenge": reto, "rpId": rp_id, "timeout": 120000, "userVerification": "required"}
    if permitidas:
        o["allowCredentials"] = [{"type": "public-key", "id": x} for x in permitidas][:50]
    return o


# ------------------------------------------------------------------ registro
def revisar_registro(resp, reto, rp_id, origenes):
    """resp: lo que manda el navegador (PublicKeyCredential en JSON). Regresa {id, cose, contador}."""
    if not isinstance(resp, dict) or resp.get("type") != "public-key":
        raise LlaveMala("respuesta")
    r = resp.get("response") or {}
    if not isinstance(r, dict):
        raise LlaveMala("respuesta")
    _client_data(de_b64u(r.get("clientDataJSON", "")), "webauthn.create", reto, origenes)
    att, _ = cbor(de_b64u(r.get("attestationObject", "")))
    if not isinstance(att, dict) or not isinstance(att.get("authData"), bytes):
        raise LlaveMala("attestation")
    ad = att["authData"]
    flags, contador = _auth_data(ad, rp_id)
    if not flags & 0x40 or len(ad) < 55:
        raise LlaveMala("sin llave")
    largo = struct.unpack(">H", ad[53:55])[0]
    if largo < 16 or largo > 1023 or 55 + largo > len(ad):
        raise LlaveMala("id de llave")
    cred_id = ad[55:55 + largo]
    cose, _ = cbor(ad[55 + largo:])
    _llave_publica(cose)                              # que se pueda usar (alg conocido, puntos válidos)
    if b64u(cred_id) != resp.get("id"):
        raise LlaveMala("id distinto")
    fin = 55 + largo + _largo_cbor(ad[55 + largo:])
    return {"id": b64u(cred_id), "cose": b64u(ad[55 + largo:fin]), "contador": contador}


def _largo_cbor(d):
    _, i = cbor(d)
    return i


def _llave_publica(cose):
    if not isinstance(cose, dict):
        raise LlaveMala("cose")
    alg, kty = cose.get(3), cose.get(1)
    try:
        if alg == ES256 and kty == 2 and cose.get(-1) == 1:
            x, y = cose.get(-2), cose.get(-3)
            if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == 32 and len(y) == 32):
                raise LlaveMala("es256")
            return alg, ec.EllipticCurvePublicNumbers(int.from_bytes(x, "big"), int.from_bytes(y, "big"),
                                                      ec.SECP256R1()).public_key()
        if alg == EDDSA and kty == 1 and cose.get(-1) == 6:
            x = cose.get(-2)
            if not isinstance(x, bytes) or len(x) != 32:
                raise LlaveMala("eddsa")
            return alg, ed25519.Ed25519PublicKey.from_public_bytes(x)
        if alg == RS256 and kty == 3:
            n, e = cose.get(-1), cose.get(-2)
            if not (isinstance(n, bytes) and isinstance(e, bytes)) or len(n) < 256:
                raise LlaveMala("rs256")
            return alg, rsa.RSAPublicNumbers(int.from_bytes(e, "big"), int.from_bytes(n, "big")).public_key()
    except LlaveMala:
        raise
    except Exception as e:                             # punto fuera de la curva, etc.
        raise LlaveMala("llave pública") from e
    raise LlaveMala("algoritmo")


# ------------------------------------------------------------------ entrada
def revisar_entrada(resp, reto, rp_id, origenes, cose_b64, contador_guardado):
    """Regresa el contador nuevo. Lanza LlaveMala si algo no cuadra."""
    if not isinstance(resp, dict) or resp.get("type") != "public-key":
        raise LlaveMala("respuesta")
    r = resp.get("response") or {}
    if not isinstance(r, dict):
        raise LlaveMala("respuesta")
    cdj = de_b64u(r.get("clientDataJSON", ""))
    _client_data(cdj, "webauthn.get", reto, origenes)
    ad = de_b64u(r.get("authenticatorData", ""))
    _, contador = _auth_data(ad, rp_id)
    firma = de_b64u(r.get("signature", ""))
    cose, _ = cbor(de_b64u(cose_b64))
    alg, pub = _llave_publica(cose)
    mensaje = ad + hashlib.sha256(cdj).digest()
    try:
        if alg == ES256:
            pub.verify(firma, mensaje, ec.ECDSA(hashes.SHA256()))
        elif alg == EDDSA:
            pub.verify(firma, mensaje)
        else:
            pub.verify(firma, mensaje, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as e:
        raise LlaveMala("firma") from e
    # contador: si los dos son 0 el autenticador no cuenta (las passkeys de iCloud): está bien. Si baja, clonada.
    if (contador or contador_guardado) and contador <= contador_guardado:
        raise LlaveMala("contador")
    return contador
