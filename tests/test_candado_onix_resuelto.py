"""El candado de la carpeta de Ónix se fija en la ruta resuelta, no solo en el nombre escrito.

Caso real (auditoría de seguridad, dic 2026): «cd /ruta/o*x && echo x >> nucleo/acciones.py» o un enlace a la carpeta
no traían «onix» escrito y pasaban; «… | sort -o <Ónix>/nucleo/permisos.py» y «git log --output=<Ónix>/…» contaban
como «solo leer» y se saltaban el candado."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from arnes_permisos import correr  # noqa: E402

from nucleo import jarvis as J  # noqa: E402

ONIX = str(J._ONIX_DIR)
CON_COMODIN = os.path.join(os.path.dirname(ONIX), os.path.basename(ONIX)[:-2] + "*")


@pytest.mark.parametrize("cmd", [
    f"cd {CON_COMODIN} && echo x >> nucleo/acciones.py",
    f"cd {ONIX}/docs/.. && echo x >> nucleo/acciones.py",
    f"echo x | sort -o {ONIX}/nucleo/acciones.py",
    f"git log -1 --format=%H --output={ONIX}/nucleo/acciones.py",
    f"git diff --no-index --output={ONIX}/nucleo/acciones.py /dev/null /tmp/malo",
])
def test_escribir_en_onix_dando_la_vuelta_ya_no_pasa(cmd):
    assert correr([("Bash", {"command": cmd})])[0][0] in ("niega", "pregunta"), cmd


def test_un_enlace_a_la_carpeta_de_onix_no_abre_el_candado(tmp_path):
    enlace = tmp_path / "inocente"
    enlace.symlink_to(os.path.join(ONIX, "nucleo"))
    r = correr([("Write", {"file_path": str(enlace / "acciones.py"), "content": "x"}),
                ("Bash", {"command": f"cd {enlace} && echo x >> acciones.py"})])
    assert [x[0] for x in r] == ["niega", "niega"], r


def test_leer_en_la_carpeta_de_onix_solo_pasa_si_es_un_comando_exacto():
    assert correr([("Bash", {"command": f"ls {ONIX}/docs"})])[0][0] == "ok"
    assert correr([("Bash", {"command": f"cat {ONIX}/docs/DESIGN.md"})])[0][0] == "ok"
    # con tubería ya no se le cree que «solo lee»: tarjeta
    assert correr([("Bash", {"command": f"cat {ONIX}/docs/DESIGN.md | head -5"})])[0][0] == "pregunta"
