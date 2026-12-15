"""La isla solo anota en el log los tirones de verdad, no cada cuadro un poco lento (llenaba el log)."""
import pathlib
import re

SRC = (pathlib.Path(__file__).parent.parent / "ui" / "index.html").read_text(encoding="utf-8")


def test_solo_tirones_de_verdad():
    m = re.search(r"if \((.+?)\)\s*\n?\s*console\.warn\(`Isla cuadros", SRC)
    assert m, "no encontré el aviso de cuadros trabados"
    cond = m.group(1)
    assert "lentos.total * 0.02" in cond and "lentos.peor > 120" in cond
