"""Tu reflejo: la fecha de «Generado el …» no deja dos puntos seguidos («3:32 pm..»), y el botón de regresar no parte
su texto en dos renglones («Actividad / y uso»)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "app_cel" / "src"


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_la_fecha_no_deja_dos_puntos():
    linea = next(l for l in (SRC / "reflejo.jsx").read_text(encoding="utf-8").splitlines() if l.startswith("const cuando"))
    js = linea + '\nconsole.log("Generado el " + cuando(1796160000) + ". Puede");'
    salida = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=20).stdout
    assert "Generado el" in salida and ".." not in salida and "p.m" not in salida


def test_el_boton_de_regresar_no_se_parte():
    css = (SRC / "app.css").read_text(encoding="utf-8")
    regla = re.search(r"\.atras > span \{([^}]*)\}", css)
    assert regla and "nowrap" in regla.group(1) and "ellipsis" in regla.group(1)
