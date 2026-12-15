"""Llaves de acceso (passkeys): registro y entrada con un autenticador de software."""
import pytest

from autenticador_falso import Autenticador, L

ORIGENES = {"https://onixpin.com", "https://alex.onixpin.com"}


def _registrar(a, reto="reto-1"):
    op = L.opciones_registro("onixpin.com", "Ónix", "c1", "a@x.com", "Ana", reto)
    return L.revisar_registro(a.crear(op, "https://onixpin.com"), reto, "onixpin.com", ORIGENES)


@pytest.mark.parametrize("alg", ["es256", "eddsa"])
def test_registro_y_entrada(alg):
    a = Autenticador(alg)
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "reto-2")
    c = L.revisar_entrada(a.firmar(op, "https://alex.onixpin.com"), "reto-2", "onixpin.com", ORIGENES, g["cose"], g["contador"])
    assert c == 1


def test_reto_equivocado():
    a = Autenticador()
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "reto-2")
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(a.firmar(op, "https://onixpin.com", reto="otro"), "reto-2", "onixpin.com", ORIGENES, g["cose"], 0)


def test_sitio_falso():
    a = Autenticador()
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "r")
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(a.firmar(op, "https://onixpin.com.evil.mx"), "r", "onixpin.com", ORIGENES, g["cose"], 0)


def test_rpid_de_otro():
    a = Autenticador(rp_id="evil.mx")
    g = _registrar(Autenticador())
    op = {"challenge": "r", "rpId": "evil.mx"}
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(a.firmar(op, "https://onixpin.com"), "r", "onixpin.com", ORIGENES, g["cose"], 0)


def test_firma_de_otra_llave():
    a, b = Autenticador(), Autenticador()
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "r")
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(b.firmar(op, "https://onixpin.com"), "r", "onixpin.com", ORIGENES, g["cose"], 0)


def test_sin_face_id():
    a = Autenticador()
    g = _registrar(a)
    a.uv = False
    op = L.opciones_entrada("onixpin.com", "r")
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(a.firmar(op, "https://onixpin.com"), "r", "onixpin.com", ORIGENES, g["cose"], 0)


def test_contador_que_baja_es_clon():
    a = Autenticador()
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "r")
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(a.firmar(op, "https://onixpin.com", contador=3), "r", "onixpin.com", ORIGENES, g["cose"], 5)


def test_contador_cero_icloud():
    a = Autenticador()
    g = _registrar(a)
    op = L.opciones_entrada("onixpin.com", "r")
    assert L.revisar_entrada(a.firmar(op, "https://onixpin.com", contador=0), "r", "onixpin.com", ORIGENES, g["cose"], 0) == 0


@pytest.mark.parametrize("basura", [None, {}, {"type": "public-key"}, {"type": "public-key", "response": "x"},
                                    {"type": "public-key", "response": {"clientDataJSON": "!!!", "attestationObject": ""}}])
def test_basura_no_revienta(basura):
    with pytest.raises(L.LlaveMala):
        L.revisar_registro(basura, "r", "onixpin.com", ORIGENES)
    with pytest.raises(L.LlaveMala):
        L.revisar_entrada(basura, "r", "onixpin.com", ORIGENES, "", 0)


def test_cbor_profundo_no_revienta():
    with pytest.raises(L.LlaveMala):
        L.cbor(b"\x81" * 100 + b"\x00")
