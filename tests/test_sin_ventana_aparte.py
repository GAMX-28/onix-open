"""5.77: en tu PC o tu Mac ya no se abre un navegador aparte. Sin la extensión, la tarea web va con usar la compu en tu
navegador de siempre; la nube (sin pantalla) sigue con su ventana propia."""
import asyncio
from pathlib import Path

from nucleo import navegador as N


def test_solo_la_nube_usa_ventana_aparte(monkeypatch):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    monkeypatch.delenv("ONIX_NAVEGADOR_APARTE", raising=False)
    monkeypatch.setattr(N.sys if hasattr(N, "sys") else __import__("sys"), "platform", "darwin")
    assert N.ventana_aparte_permitida() is False
    monkeypatch.setenv("ONIX_NUBE", "1")
    assert N.ventana_aparte_permitida() is True


def test_sin_extension_avisa_en_vez_de_abrir_otra_ventana(monkeypatch):
    import sys
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    monkeypatch.delenv("ONIX_NAVEGADOR_APARTE", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(N, "_ejecutable", lambda: None)
    nav = N.Navegador()

    class Ext:
        ws = None
        conectada = asyncio.Event()
    nav.ext, nav.propia = Ext(), object()

    async def probar():
        Ext.conectada = asyncio.Event()
        try:
            await nav._backend()
        except N.SinExtension:
            return "sin"
        return "ventana"
    assert asyncio.run(asyncio.wait_for(probar(), 5)) == "sin"


def test_el_cerebro_lo_pasa_a_usar_compu():
    src = (Path(__file__).resolve().parent.parent / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert "isinstance(e, SinExtension)" in src and "Haz TODA esta tarea web con usar_compu" in src
