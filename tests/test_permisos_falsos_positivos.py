"""Guardar código y trabajar en la carpeta de archivos del usuario ya no piden tarjetas que no tocan.

Casos reales (3 dic 2026, el video explicativo que pidió Rodrigo):
- «sed -i 's/[0-9]*\\.mp4/final.mp4/' script.py» y «cat > scenes.py <<'EOF'» (código de manim) sacaban la tarjeta
  «Leer un archivo con llaves o contraseñas», que solo se contesta con el botón: si nadie la tocaba, el encargo se
  quedaba esperando.
- Escribir en «Documentos\\Onix\\…» salía «Le negué tocar la configuración de Ónix»: en los clientes Ónix vive en
  %LOCALAPPDATA%\\Onix y Documentos\\Onix es la carpeta de sus archivos.
Lo que sí toca llaves o la carpeta del programa sigue igual de cerrado."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from arnes_permisos import correr  # noqa: E402

from nucleo import jarvis as J  # noqa: E402
from nucleo import permisos as P  # noqa: E402

ONIX = str(J._ONIX_DIR)
MANIM = """cd ~/Documents/Onix/video && cat > scenes.py <<'EOF'
from manim import *

class Derivada(Scene):
    def construct(self):
        ejes = Axes(x_range=[-3, 3], y_range=[-1, 9])
        f = ejes.plot(lambda x: x**2, color=BLUE)
        ajustes = json.load(open("config.json"))
        self.play(Create(ejes), Create(f))
EOF
python3 -m manim -ql scenes.py Derivada"""

NO_TOCAN_LLAVES = [
    r"""sed -i '' -e 's/[0-9]*\.mp4/final.mp4/' script.py""",
    r"""sed -i 's/run_time=.*/run_time=3)/' script.py""",
    r"""sed -E -i 's/Text\((.*)\)/Text("x")/g' scenes.py""",
    "echo hola | sed 's/[a-z]*/X/'",
    MANIM,
    "tee notas.md <<'FIN'\n# Pendientes\n- revisar *.py y a?b\nFIN",
]
SI_TOCAN_LLAVES = [
    "sed -i 's/a/b/' .env",                                     # el archivo sí es de llaves
    "sed -n 's/x/y/w ~/.ssh/authorized_keys' a.txt",            # la bandera w escribe a otro archivo
    "sed -n p ~/.ss?/id_e*",
    "sed 's/a/b/' confi?.json",                                 # el programa pasa, el archivo no
    "sed 's/a/b/' 's/c/.on?x/'",                                # solo el primero es el programa de sed
    "cat 's/../.ss?/x/'",                                       # con otro programa sí es una ruta
    "bash <<'EOF'\ncat ~/.ss?/id_e*\nEOF",                      # esto se corre, no se guarda
    "cat <<'EOF' | bash\ncat confi?.json\nEOF",
    "cat > x.txt <<EOF\n$(cat confi?.json)\nEOF",               # sin comillas la terminal sí expande
    "cat > a.py <<'EOF'\nprint(1)\nEOF\ncat confi?.json",       # lo que sigue después del texto se revisa
    "cat > ~/.ssh/authorized_keys <<'EOF'\nssh-ed25519 AAAA\nEOF",
    "cat confi?.json",
]


@pytest.mark.parametrize("cmd", NO_TOCAN_LLAVES)
def test_guardar_codigo_o_cambiar_un_texto_no_es_leer_llaves(cmd):
    assert P.comando_toca_secretos(cmd, "/tmp") is False


@pytest.mark.parametrize("cmd", SI_TOCAN_LLAVES)
def test_lo_que_si_toca_llaves_sigue_pidiendo(cmd):
    assert P.comando_toca_secretos(cmd, "/tmp") is True


def test_el_texto_que_solo_se_guarda_se_quita_y_lo_demas_se_queda():
    c = P.sin_texto_de_archivo(MANIM)
    assert "from manim" not in c and "config.json" not in c
    assert c.startswith("cd ~/Documents/Onix/video && cat > scenes.py") and "python3 -m manim" in c
    corre = "python3 <<'EOF'\nprint(open('config.json').read())\nEOF"
    assert P.sin_texto_de_archivo(corre) == corre              # lo que se le pasa a python se corre: no se quita


def test_la_tarjeta_de_llaves_no_sale_por_guardar_codigo(tmp_path):
    for cmd in (MANIM, NO_TOCAN_LLAVES[0]):
        r, desc = correr([("Bash", {"command": cmd})])[0]
        assert "llaves o contraseñas" not in desc, desc
    # fuera de la carpeta de Ónix: ahí, con un config.json de verdad, gana la tarjeta «en la carpeta de Ónix» (también
    # pregunta) y esta prueba dependía de si la compu tenía ese archivo
    r, desc = correr([("Bash", {"command": "cat confi?.json"})], estado={"cwd": str(tmp_path)})[0]
    assert r == "pregunta" and "llaves o contraseñas" in desc
    r, desc = correr([("Bash", {"command": "cat confi?.json"})], estado={"cwd": ONIX})[0]
    assert r == "pregunta"


# ------------------------------------------------------------------ Documentos\Onix no es la carpeta del programa
SUS_ARCHIVOS = [
    r"C:\Users\rodri\Documents\Onix\video\scenes.py",
    r"C:\Users\rodri\OneDrive\Documentos\Onix\video\scenes.py",
    "~/Documents/Onix/video/scenes.py",
    r"cd C:\Users\rodri\Documents\Onix && python render.py",
    "~/Pictures/Onix/captura.png",
]
DEL_PROGRAMA = [
    f"{ONIX}/nucleo/acciones.py",
    r"C:\dev\onix\nucleo\acciones.py",
    "~/dev/onix/app.py",
    "cd ~/onix && git pull",
    r"C:\Users\rodri\AppData\Local\Onix\config.json",
    "onix/nucleo/permisos.py",
    r"C:\Users\rodri\Documents\Onix\..\..\AppData\Local\Onix\app.py",
]


@pytest.mark.parametrize("texto", SUS_ARCHIVOS)
def test_la_carpeta_de_sus_archivos_no_es_la_configuracion_de_onix(texto):
    assert not J._toca_onix(texto) and not J._en_carpeta_onix(texto)


@pytest.mark.parametrize("texto", DEL_PROGRAMA)
def test_la_carpeta_del_programa_sigue_cerrada(texto):
    assert J._toca_onix(texto)


def test_escribir_en_documentos_onix_ya_no_se_niega():
    # (con ruta de aquí: una de Windows, en la compu de las pruebas, se resolvería dentro de la carpeta del repo)
    r, desc = correr([("Write", {"file_path": "~/Documents/Onix/video/scenes.py", "content": "x = 1"})])[0]
    assert r == "ok" and "configuración" not in desc, (r, desc)
    r, desc = correr([("Write", {"file_path": f"{ONIX}/nucleo/acciones.py", "content": "x = 1"})])[0]
    assert r == "niega" and "configuración o el código de Ónix" in desc
