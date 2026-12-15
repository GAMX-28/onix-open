"""Notificaciones web (Web Push, RFC 8291 + VAPID) sin librerías raras: solo «cryptography».

La app del cel (instalada en la pantalla de inicio, en iPhone desde iOS 16.4) se suscribe con la clave pública
de esta nube y de ahí en adelante las alarmas y avisos le llegan como notificación del teléfono, sin Pushover ni ntfy.

    llaves = llaves_vapid(nube_json)          # las crea la primera vez y las guarda en nube.json
    codigo = mandar(suscripcion, {"titulo": ..., "texto": ...}, llaves, "mailto:x@y")   # 201 si Apple/Google la tomó
"""
import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def _b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def llaves_vapid(cfg, guardar=None):
    """{"priv": ..., "pub": ...} (base64url). Si cfg no las trae, se crean y se guardan con `guardar(cfg)`."""
    if cfg.get("vapid_priv") and cfg.get("vapid_pub"):
        return {"priv": cfg["vapid_priv"], "pub": cfg["vapid_pub"]}
    k = ec.generate_private_key(ec.SECP256R1())
    priv = _b64u(k.private_numbers().private_value.to_bytes(32, "big"))
    pub = _b64u(k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    cfg["vapid_priv"], cfg["vapid_pub"] = priv, pub
    if guardar:
        guardar(cfg)
    return {"priv": priv, "pub": pub}


def _llave_privada(priv_b64):
    return ec.derive_private_key(int.from_bytes(_unb64u(priv_b64), "big"), ec.SECP256R1())


def _jwt_vapid(origen, llaves, contacto):
    cab = _b64u(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    cuerpo = _b64u(json.dumps({"aud": origen, "exp": int(time.time()) + 12 * 3600, "sub": contacto}).encode())
    firma_der = _llave_privada(llaves["priv"]).sign(f"{cab}.{cuerpo}".encode(), ec.ECDSA(hashes.SHA256()))
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    r, s = decode_dss_signature(firma_der)
    return f"{cab}.{cuerpo}." + _b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))


def _cifrar(sub, datos):
    """El cuerpo cifrado como aes128gcm (RFC 8291 / 8188) para esa suscripción."""
    ua_pub = _unb64u(sub["keys"]["p256dh"])
    auth = _unb64u(sub["keys"]["auth"])
    efimera = ec.generate_private_key(ec.SECP256R1())
    ef_pub = efimera.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub)
    secreto = efimera.exchange(ec.ECDH(), ua)
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth, info=b"WebPush: info\x00" + ua_pub + ef_pub).derive(secreto)
    sal = os.urandom(16)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=sal, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=sal, info=b"Content-Encoding: nonce\x00").derive(ikm)
    cifrado = AESGCM(cek).encrypt(nonce, datos + b"\x02", None)       # \x02: último registro
    cabecera = sal + struct.pack(">I", 4096) + bytes([len(ef_pub)]) + ef_pub
    return cabecera + cifrado


def mandar(sub, carga, llaves, contacto="mailto:hola@onixpin.com", ttl=3600, urgencia="high", tema=None):
    """Manda una notificación. Regresa el código HTTP (201 bien; 404/410: la suscripción ya no sirve, bórrala)."""
    endpoint = sub["endpoint"]
    u = urllib.parse.urlparse(endpoint)
    origen = f"{u.scheme}://{u.netloc}"
    cuerpo = _cifrar(sub, json.dumps(carga, ensure_ascii=False).encode("utf-8"))
    cab = {"Content-Type": "application/octet-stream", "Content-Encoding": "aes128gcm", "TTL": str(int(ttl)),
           "Urgency": urgencia, "Authorization": f"vapid t={_jwt_vapid(origen, llaves, contacto)}, k={llaves['pub']}"}
    if tema:
        cab["Topic"] = str(tema)[:32]
    req = urllib.request.Request(endpoint, data=cuerpo, method="POST", headers=cab)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


import urllib.parse  # noqa: E402  (abajo para no estorbar la lectura de arriba)
