"""Un autenticador de software (como Face ID, pero en Python) para probar las llaves de acceso sin cel."""
import hashlib
import json
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
import llaves_acceso as L  # noqa: E402


def _cab(tipo, n):
    if n < 24:
        return bytes([tipo << 5 | n])
    if n < 256:
        return bytes([tipo << 5 | 24, n])
    if n < 65536:
        return bytes([tipo << 5 | 25]) + struct.pack(">H", n)
    return bytes([tipo << 5 | 26]) + struct.pack(">I", n)


def cbor(v):
    if isinstance(v, bool):
        return bytes([0xF5 if v else 0xF4])
    if isinstance(v, int):
        return _cab(0, v) if v >= 0 else _cab(1, -1 - v)
    if isinstance(v, bytes):
        return _cab(2, len(v)) + v
    if isinstance(v, str):
        b = v.encode()
        return _cab(3, len(b)) + b
    if isinstance(v, list):
        return _cab(4, len(v)) + b"".join(cbor(x) for x in v)
    if isinstance(v, dict):
        return _cab(5, len(v)) + b"".join(cbor(k) + cbor(x) for k, x in v.items())
    raise TypeError(v)


class Autenticador:
    def __init__(self, alg="es256", rp_id="onixpin.com", uv=True, contador=0):
        self.alg, self.rp_id, self.uv, self.contador = alg, rp_id, uv, contador
        self.cred_id = os.urandom(16)
        self.priv = ec.generate_private_key(ec.SECP256R1()) if alg == "es256" else ed25519.Ed25519PrivateKey.generate()

    def _cose(self):
        if self.alg == "es256":
            n = self.priv.public_key().public_numbers()
            return {1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")}
        from cryptography.hazmat.primitives import serialization
        raw = self.priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return {1: 1, 3: -8, -1: 6, -2: raw}

    def _flags(self, extra=0):
        return 0x01 | (0x04 if self.uv else 0) | extra

    def crear(self, opciones, origen):
        cd = json.dumps({"type": "webauthn.create", "challenge": opciones["challenge"], "origin": origen}).encode()
        rp = hashlib.sha256(opciones["rp"]["id"].encode()).digest()
        ad = (rp + bytes([self._flags(0x40)]) + struct.pack(">I", self.contador) + b"\0" * 16
              + struct.pack(">H", len(self.cred_id)) + self.cred_id + cbor(self._cose()))
        att = cbor({"fmt": "none", "attStmt": {}, "authData": ad})
        return {"id": L.b64u(self.cred_id), "rawId": L.b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": L.b64u(cd), "attestationObject": L.b64u(att)}}

    def firmar(self, opciones, origen, contador=None, reto=None):
        if contador is not None:
            self.contador = contador
        else:
            self.contador += 1
        cd = json.dumps({"type": "webauthn.get", "challenge": reto or opciones["challenge"], "origin": origen}).encode()
        rp = hashlib.sha256((opciones.get("rpId") or self.rp_id).encode()).digest()
        ad = rp + bytes([self._flags()]) + struct.pack(">I", self.contador)
        msg = ad + hashlib.sha256(cd).digest()
        firma = self.priv.sign(msg, ec.ECDSA(hashes.SHA256())) if self.alg == "es256" else self.priv.sign(msg)
        return {"id": L.b64u(self.cred_id), "rawId": L.b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": L.b64u(cd), "authenticatorData": L.b64u(ad), "signature": L.b64u(firma),
                             "userHandle": ""}}
