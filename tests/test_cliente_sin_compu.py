"""Un cliente con puro iPhone (sin compu ni Pin), en otro país: su Ónix vive en la nube y todo va a SU hora."""
import os
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from nucleo import ajustes_cel as AC  # noqa: E402


@pytest.fixture
def tz_limpio(monkeypatch):
    antes = os.environ.get("TZ")
    yield
    if antes is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = antes
    if hasattr(time, "tzset"):
        time.tzset()


def test_zona_valida_e_invalida():
    assert AC._zona("Europe/Zurich") == "Europe/Zurich"
    assert AC._zona("America/Argentina/Buenos_Aires") == "America/Argentina/Buenos_Aires"
    for mala in ("", "Zurich", "../../etc/passwd", "Europe/NoExiste", "Europe/Zurich; rm -rf /", "x" * 80):
        with pytest.raises(ValueError):
            AC._zona(mala)


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="sin tzset")
def test_aplicar_zona_solo_en_la_nube(monkeypatch, tz_limpio):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    assert AC.aplicar_zona("Europe/Zurich") is False          # en una PC manda la hora de la PC
    monkeypatch.setenv("ONIX_NUBE", "1")
    assert AC.aplicar_zona("Europe/Zurich") is True
    assert os.environ["TZ"] == "Europe/Zurich"
    # 12:00 UTC del 1 de julio son las 14:00 en Zúrich (verano)
    assert time.localtime(1782907200).tm_hour == 14
    assert AC.aplicar_zona("Mars/Olympus") is False


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="sin tzset")
def test_guardar_zona_desde_la_app(monkeypatch, tz_limpio, tmp_path):
    monkeypatch.setenv("ONIX_NUBE", "1")
    sincronizadas = []
    monkeypatch.setattr(AC, "sincronizar_alarmas", lambda c: sincronizadas.append(1))

    class Cerebro:
        def __init__(self):
            self.cfg = {}

        def _guardar_config(self, clave, valor):
            self.cfg[clave] = valor
    c = Cerebro()
    monkeypatch.setattr(AC, "_cfg", lambda cerebro: cerebro.cfg)
    monkeypatch.setattr(AC, "_escribir", lambda cerebro, cfg, clave, valor: cerebro._guardar_config(clave, valor))
    r = AC.guardar(c, {"zona_horaria": "Europe/Zurich"})
    assert r.get("ok") and c.cfg["zona_horaria"] == "Europe/Zurich"
    assert os.environ["TZ"] == "Europe/Zurich" and sincronizadas      # sus alarmas, recalculadas a su hora
    r = AC.guardar(c, {"zona_horaria": "Hacker/../x"})
    assert c.cfg["zona_horaria"] == "Europe/Zurich"


def test_cerebro_solo_iphone(monkeypatch):
    from nucleo import jarvis as J
    monkeypatch.setenv("ONIX_NUBE", "1")
    monkeypatch.setattr(AC, "_es_cliente", lambda: True)
    monkeypatch.setattr(AC, "tiene_pc", lambda: False)
    assert "NO TIENE COMPU" in J._solo_iphone()
    assert "{" not in J._SOLO_IPHONE                           # se pasa por .format() con el resto del prompt
    monkeypatch.setattr(AC, "tiene_pc", lambda: True)
    assert J._solo_iphone() == ""
    monkeypatch.delenv("ONIX_NUBE")
    assert J._solo_iphone() == ""


def test_app_no_le_ensena_lo_de_alex_al_cliente():
    """Las pantallas que ve un cliente sin compu: sin «Tu PC», Pin, Walkie ni Proyectos en Inicio; guía sin Tailscale."""
    pant = (RAIZ / "app_cel/src/pantallas.jsx").read_text(encoding="utf-8")
    assert 'sinCompu ? null : ["Tu PC"' in pant and 'sinPin ? null : ["Walkie"' in pant
    assert "{!sinCompu && <TarjetaProyectos" in pant
    aj = (RAIZ / "app_cel/src/ajustes.jsx").read_text(encoding="utf-8")
    guia_cliente = aj.split("if (a.cliente) return <>", 1)[1].split("return <>", 1)[0]
    assert "tailscale" not in guia_cliente.lower() and "pushover" not in guia_cliente.lower()
    assert "zona_horaria" in aj and "Intl.DateTimeFormat" in aj
    main = (RAIZ / "app_cel/src/main.jsx").read_text(encoding="utf-8")
    assert 'k !== "pin" || !sinPin' in main
