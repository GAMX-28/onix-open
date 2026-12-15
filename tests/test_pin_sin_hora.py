"""Una petición firmada del Pin sin hora (recién prendido) no se puede reenviar, y solo vale para pedir su estado.

Caso real (auditoría de seguridad, dic 2026): la excepción de «el Pin aún no sabe la hora» valía en todas las rutas
/pin/* y los nonces vivían 10 min en memoria: una orden de voz copiada se podía reenviar a los 11 min o después de
reiniciar la PC. Además el puente leía hasta 64 MB de cuerpo antes de revisar la firma."""
import re
import time
from pathlib import Path

import pytest

from nucleo import pin_firma as PF

TOKEN, PIN = "tokencasa", "pin01"


@pytest.fixture(autouse=True)
def en_limpio(tmp_path, monkeypatch):
    monkeypatch.setattr(PF, "MARCA", tmp_path / "marca")
    monkeypatch.setattr(PF, "SIN_HORA", tmp_path / "sin_hora")
    monkeypatch.setattr(PF, "_sin_hora", None)
    monkeypatch.setattr(PF, "_nonces", {})


def pedir(metodo, ruta, ts, nonce, cuerpo=b"", sin_hora_ok=False):
    f = PF.firma(PF.llave(TOKEN, PIN), metodo, ruta, ts, nonce, cuerpo)
    return PF.revisar(TOKEN, metodo, ruta, PIN, ts, nonce, f, cuerpo, sin_hora_ok=sin_hora_ok)[1]


def test_sin_hora_no_se_repite_ni_despues_de_un_rato_ni_de_reiniciar(monkeypatch):
    assert pedir("GET", "/pin/estado", "12", "aabbccdd00112233", sin_hora_ok=True) is None
    assert pedir("GET", "/pin/estado", "12", "aabbccdd00112233", sin_hora_ok=True) == "petición repetida"
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 3600)             # una hora después
    ahora = str(int(time.time()))
    assert pedir("GET", "/pin/estado", ahora, "ffffffffffffffff") is None  # (otra petición limpia los nonces viejos)
    assert pedir("GET", "/pin/estado", "12", "aabbccdd00112233", sin_hora_ok=True) == "petición repetida"
    monkeypatch.setattr(PF, "_sin_hora", None)                           # la PC se reinició: la memoria está vacía
    monkeypatch.setattr(PF, "_nonces", {})
    assert pedir("GET", "/pin/estado", "12", "aabbccdd00112233", sin_hora_ok=True) == "petición repetida"
    assert pedir("GET", "/pin/estado", "13", "0011223344556677", sin_hora_ok=True) is None


def test_sin_hora_solo_vale_donde_se_le_permite():
    assert pedir("POST", "/pin/voz", "12", "aabbccdd00112233", b"AUDIO") == "hora fuera de rango"
    assert pedir("POST", "/pin/voz", str(int(time.time())), "aabbccdd00112233", b"AUDIO") is None
    assert pedir("POST", "/pin/voz", str(int(time.time())), "aabbccdd00112233", b"AUDIO") == "petición repetida"


def test_el_puente_solo_perdona_la_hora_en_el_estado_y_no_lee_de_mas():
    fuente = (Path(PF.__file__).parent / "pin.py").read_text(encoding="utf-8")
    assert 'sin_hora_ok = self.command == "GET" and ruta == "/pin/estado"' in fuente
    assert "sin_hora_ok=True" not in fuente
    firma = fuente[fuente.index("def _ok_firma("):fuente.index("def _ok_firma(") + 2600]
    topes = re.findall(r"self\._largo\(([^)]*)\)", firma)
    assert topes == ["64_000_000 if completa and de_audio else 1_000_000"], topes
    assert firma.index("PF.cabeceras_bien(") < firma.index("self.rfile.read(")


def test_las_cabeceras_se_revisan_sin_leer_el_cuerpo():
    ahora = str(int(time.time()))
    assert PF.cabeceras_bien(PIN, ahora, "aabbccdd00112233", "a" * 64) == (True, None)
    assert not PF.cabeceras_bien(PIN, "12", "aabbccdd00112233", "a" * 64)[0]
    assert not PF.cabeceras_bien(PIN, ahora, "aabbccdd 0112233", "a" * 64)[0], "un nonce con espacios ensuciaría el archivo"
    assert not PF.cabeceras_bien(PIN, ahora, "corto", "a" * 64)[0]
    assert not PF.cabeceras_bien(PIN, ahora, "aabbccdd00112233", "corta")[0]
