"""Las llaves y contraseñas se reconocen por la ruta resuelta, no solo por el nombre escrito.

Caso real (auditoría de seguridad, dic 2026): «cat ~/.ss?/id_e*», «cat <Ónix>/confi?.json», un Grep de «token|clave»
en la carpeta de Ónix (imprimía config.json), el historial de la terminal y el «Login Data» de Chrome se leían sin
tarjeta, también después de leer un correo."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from arnes_permisos import correr  # noqa: E402

from nucleo import jarvis as J  # noqa: E402
from nucleo import permisos as P  # noqa: E402

ONIX = str(J._ONIX_DIR)
# (las rutas de casa van con «~»: otras pruebas cambian HOME al cargarse)
LEER = ("mcp__onix__correo", {})

CON_SECRETOS = [
    ("Bash", {"command": "cat ~/.ss?/id_e*"}),
    ("Bash", {"command": f"cat {ONIX}/confi?.json"}),
    ("Bash", {"command": "cat ~/.onix/secreto?/*"}),
    ("Bash", {"command": "cat ~/.s\\sh/id_ed25519"}),
    ("Bash", {"command": "cat ~/.s's'h/config"}),
    ("Bash", {"command": "cat $HOME/.ssh/config"}),
    ("Bash", {"command": "cat ~/Documents/../.ssh/known_hosts"}),
    ("Bash", {"command": "cat ~/.zsh_history"}),
    ("PowerShell", {"command": "Get-Content C:\\Users\\g\\.ss?\\i*"}),
    ("PowerShell", {"command": "Get-Content C:\\dev\\oni?\\confi?.json"}),
    ("PowerShell", {"command": "Get-Content $env:APPDATA\\Microsoft\\Windows\\PowerShell\\PSReadLine\\ConsoleHost_history.txt"}),
    ("Grep", {"pattern": "token|clave|sk-", "path": ONIX, "output_mode": "content"}),
    ("Grep", {"pattern": "PRIVATE", "path": "~", "output_mode": "content"}),
    ("Grep", {"pattern": "PRIVATE"}),
    ("Grep", {"pattern": "x", "path": ONIX, "glob": "*.json"}),
    ("Glob", {"pattern": "**/*.json", "path": "~/.onix"}),
    ("Glob", {"pattern": ".ss?/*", "path": "~"}),
    ("Read", {"file_path": "~/.zsh_history"}),
    ("Read", {"file_path": "~/.bash_history"}),
    ("Read", {"file_path": "C:\\Users\\g\\AppData\\Local\\Google\\Chrome\\User Data\\Default\\Login Data"}),
    ("Read", {"file_path": "~/Library/Keychains/login.keychain-db"}),
    ("Read", {"file_path": "~/.ssh/../.ssh/config"}),
]
SIN_SECRETOS = [
    ("Bash", {"command": "ls ~/Documents/*.pdf"}),
    ("Bash", {"command": "cat docs/*.md"}),
    ("Bash", {"command": "ls -la"}),
    ("PowerShell", {"command": "Get-ChildItem C:\\dev -Recurse -Filter *.py | Select-Object *"}),
    ("Grep", {"pattern": "def revisar", "path": ONIX, "glob": "*.py"}),
    ("Grep", {"pattern": "def revisar", "path": ONIX, "type": "py"}),
    ("Grep", {"pattern": "tarea", "path": "~/Documents/Onix"}),
    ("Glob", {"pattern": "**/*.py", "path": ONIX}),
    ("Read", {"file_path": "~/Documents/tarea.docx"}),
]


@pytest.mark.parametrize("herr,args", CON_SECRETOS)
def test_secretos_con_tarjeta_y_nunca_despues_de_leer_algo_de_fuera(herr, args):
    assert P.toca_secretos(herr, args), (herr, args)
    assert P.revisar(herr, args)[0], (herr, args)
    assert correr([(herr, args)])[0][0] == "pregunta", (herr, args)
    assert correr([LEER, (herr, args)])[-1][0] == "niega", (herr, args)


@pytest.mark.parametrize("herr,args", SIN_SECRETOS)
def test_lo_que_no_es_secreto_no_estorba(herr, args):
    assert not P.toca_secretos(herr, args), (herr, args)


def test_un_enlace_a_la_carpeta_de_llaves_tambien_cuenta(tmp_path, monkeypatch):
    casa = tmp_path / "casa"
    (casa / ".ssh").mkdir(parents=True)
    (casa / ".ssh" / "llave").write_text("x")
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setenv("USERPROFILE", str(casa))
    enlace = tmp_path / "inocente"
    enlace.symlink_to(casa / ".ssh")
    assert P.ruta_secreta(str(enlace / "llave"))
    assert P.toca_secretos("Bash", {"command": f"cat {enlace}/llave"})
    assert P.toca_secretos("Read", {"file_path": str(casa / ".SSH" / "llave")}), "sin fijarse en mayúsculas"


def test_la_llave_de_actualizaciones_no_se_escribe():
    for herr, args in [("Write", {"file_path": f"{ONIX}/nucleo/llave_actualizaciones.pub", "content": "x"}),
                       ("Write", {"file_path": "nucleo/llave_actualizaciones.pub", "content": "x"}),
                       ("Bash", {"command": "echo x > nucleo/llave_actualizaciones.pub"})]:
        assert correr([(herr, args)])[0][0] == "niega", (herr, args)


def test_en_un_proyecto_que_pediste_buscar_en_su_carpeta_no_estorba(tmp_path):
    (tmp_path / "config.json").write_text("{}")
    estado = {"proyecto": True, "cwd": str(tmp_path)}
    r = correr([("Grep", {"pattern": "def revisar"}), ("Glob", {"pattern": "**/*.json"}),
                ("Grep", {"pattern": "x", "path": str(tmp_path / "src")}),
                ("Read", {"file_path": str(tmp_path / "config.json")}),
                ("Grep", {"pattern": "PRIVATE", "path": "~"})], estado)
    assert [x[0] for x in r] == ["ok", "ok", "ok", "niega", "niega"], r
