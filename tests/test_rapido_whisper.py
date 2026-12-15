"""Whisper se abre desde el disco sin preguntarle a internet; si no está bajado, lo baja como siempre."""
import pytest

voz = pytest.importorskip("nucleo.voz")


class _Modelo:
    def __init__(self, llamadas, falla_local=None):
        self.llamadas, self.falla_local = llamadas, falla_local

    def __call__(self, nombre, **kw):
        self.llamadas.append(kw.get("local_files_only", False))
        if kw.get("local_files_only") and self.falla_local:
            raise self.falla_local
        return ("modelo", nombre, kw.get("device"))


def test_primero_del_disco():
    llamadas = []
    assert voz._abrir_whisper(_Modelo(llamadas), "small", device="cpu") == ("modelo", "small", "cpu")
    assert llamadas == [True]


def test_si_no_esta_bajado_lo_baja():
    llamadas = []
    m = voz._abrir_whisper(_Modelo(llamadas, RuntimeError("no está en el caché")), "small", device="cpu")
    assert m == ("modelo", "small", "cpu") and llamadas == [True, False]


def test_version_vieja_sin_el_parametro():
    llamadas = []
    m = voz._abrir_whisper(_Modelo(llamadas, TypeError("local_files_only")), "small", device="cpu")
    assert m == ("modelo", "small", "cpu") and llamadas == [True, False]
