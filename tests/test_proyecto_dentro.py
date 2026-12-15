"""Proyectos ajenos (videos de Drive o del cel): dentro de su carpeta el agente trabaja solo, sin pedir permiso en cada
comando; todo lo que sale de la carpeta, toca «la casa» del usuario o el sistema sigue preguntando."""
import os
import unicodedata

import pytest

from nucleo import jarvis as J


@pytest.fixture(autouse=True)
def sin_temporales_de_pytest(monkeypatch, tmp_path):
    # pytest crea la carpeta en /tmp, que de por sí cuenta como temporal: aquí solo vale /var/empty para probar en serio
    monkeypatch.setattr(J, "_temporales", lambda: [J._ruta_real("/var/empty-onix")])


@pytest.fixture
def carpeta(tmp_path):
    # como en la Mac: «Ónix» descompuesta en el disco (O + acento) y con espacios
    nombre = unicodedata.normalize("NFD", "Ónix")
    c = tmp_path / "Desktop" / nombre / "Proyectos" / "Proyecto 04-11 15.48"
    (c / "salida" / "tmp").mkdir(parents=True)
    return str(c)


def bash(carpeta, cmd):
    return J._dentro_de(carpeta, "Bash", {"command": cmd})


def nfc(r):
    return unicodedata.normalize("NFC", r)


@pytest.mark.parametrize("cmd", [
    'cd "{c}/salida"; ffmpeg -y -i ../a.mp4 -vf scale=1280:-2 tmp/x.mp4',
    'cd "{c}/salida" && rm -f tmp/*.wav && ffprobe -v error -show_entries format=duration tmp/x.mp4',
    'ffmpeg -y -i "{c}/clip 1.mov" -af loudnorm=I=-16 "{c}/salida/tmp/a.wav" 2>/dev/null',
    'mkdir -p salida/transcripciones && mv salida/tmp/a.srt salida/transcripciones/',
    'for f in *.mov; do ffprobe -v error "$f"; done',
    'dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 a.mov); echo $dur',
    'cd "{c}" && python3 salida/tmp/armar.py > salida/tmp/log.txt 2>&1',
    'python3 - <<\'EOF\'\nimport json\nprint(json.load(open("salida/resultado.json")))\nEOF',
    'ffmpeg -i a.mov -vf "drawtext=fontfile=/System/Library/Fonts/Helvetica.ttc:text=Hola" salida/x.mp4',
    'ls -la salida | head -20',
])
def test_adentro_no_pregunta(carpeta, cmd):
    assert bash(carpeta, cmd.replace("{c}", nfc(carpeta))), cmd


@pytest.mark.parametrize("cmd", [
    "rm -rf ~",
    "rm -rf ~/Documents",
    "cd .. && rm -rf *",
    "rm -rf ../otro",
    'rm -rf "{casa}"',
    "cd / && ls",
    "ffmpeg -y -i a.mov /Users/otro/Desktop/robado.mp4",
    "cp a.mov /Users/otro/x.mov",
    "echo hola > ~/.zshrc",
    'echo x >> "{casa}/.bash_profile"',
    "sudo rm -rf salida",
    "killall Finder",
    "osascript -e 'tell app \"Finder\" to quit'",
    "open -a Terminal",
    "python3 -c \"import shutil,os; shutil.rmtree(os.path.expanduser('~'))\"",
    "python3 -c \"import shutil; shutil.rmtree('/Users/otro')\"",
    "python3 - <<'EOF'\nimport shutil\nshutil.rmtree('/Users/otro/Desktop')\nEOF",
    "rm -rf $DESTINO",
    "find . -name '*.mov' -exec rm {} +",
    "`echo rm` -rf x",
    "crontab -l",
    "git push",
    "rm -rf .",
])
def test_afuera_pregunta(carpeta, cmd):
    casa = os.path.expanduser("~")
    assert not bash(carpeta, cmd.replace("{casa}", casa)), cmd


def test_script_con_rutas_de_fuera_pregunta(carpeta):
    w = lambda ruta, contenido: J._dentro_de(carpeta, "Write", {"file_path": ruta, "content": contenido})
    assert w(os.path.join(carpeta, "salida", "tmp", "armar.py"), "import subprocess\nsubprocess.run(['ffmpeg','-i','a.mov','salida/x.mp4'])\n")
    assert not w(os.path.join(carpeta, "salida", "tmp", "armar.py"), "import shutil\nshutil.rmtree('/Users/otro')\n")
    assert not w(os.path.join(carpeta, "salida", "tmp", "armar.py"), "import os\nos.remove(os.path.expanduser('~/.zshrc'))\n")
    assert not w("/Users/otro/x.py", "print(1)")
    # subtítulos y json no se revisan como código
    assert w(os.path.join(carpeta, "salida", "subs.ass"), "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,C:\\cosa /Users/x")


def test_ruta_compuesta_contra_descompuesta(carpeta):
    # la carpeta en disco va descompuesta y el agente escribe compuesta (o al revés): es la misma
    assert bash(carpeta, f'cd "{nfc(carpeta)}/salida" && rm -f tmp/a.wav')
    assert bash(carpeta, f'cd "{unicodedata.normalize("NFD", carpeta)}/salida" && rm -f tmp/a.wav')


def test_temporales_reales_si_valen(carpeta, monkeypatch):
    monkeypatch.undo()
    assert bash(carpeta, "rm -rf /tmp/onix-render && mkdir /tmp/onix-render")


def test_comandos_reales_del_log_no_preguntan(carpeta):
    # los que pidieron permiso en la Mac (con las rutas de esta prueba)
    py = str(J._RAIZ_ONIX / ".venv" / "bin" / "python")
    proy = str(J._RAIZ_ONIX / "nucleo" / "proyectos.py")
    hv = str(J._RAIZ_ONIX / "nucleo" / "video" / "herramientas_video.py")
    c = nfc(carpeta)
    assert bash(carpeta, f'cd "{c}/salida" && timeout 60 "{py}" "{proy}" doc_texto 1scmTkOd6Rp9QYT19b6xkVGgncbs 2>&1 | '
                         'grep -v objc | head -80; ls versiones/v1 tmp/chk | head; cat scripts/editar2.py | head -80')
    assert bash(carpeta, f'cd "{c}" && ls -la && ls -R | head -50; HV="{py} {hv}"; "{py}" "{hv}" herramientas')
    assert bash(carpeta, f'cd "{c}/salida" && nice -n 10 ffmpeg -y -i ../a.mov tmp/b.mp4')
    # pero un script de fuera, aunque vaya con timeout, sí pregunta
    assert not bash(carpeta, 'timeout 60 python3 /Users/otro/malo.py')
    assert not bash(carpeta, f'timeout 5 cp a.mov /Users/otro/x.mov')


def test_python_c_de_varias_lineas_no_pregunta(carpeta):
    py = str(J._RAIZ_ONIX / ".venv" / "bin" / "python")
    c = nfc(carpeta)
    cmd = (f'cd "{c}/salida/transcripciones"; {py} -I -c "\nimport json,sys\nfor n in [\'sim_P2\',\'sim_P3\']:\n'
           f'    d=json.load(open(n+\'.json\'))\n    print(\'==\',n, list(d.keys()) if isinstance(d,dict) else type(d))\n"')
    assert bash(carpeta, cmd)
    # pero con una ruta de fuera adentro del código, pregunta
    malo = f'cd "{c}"; {py} -c "\nimport shutil\nshutil.rmtree(\'/Users/otro\')\n"'
    assert not bash(carpeta, malo)
    assert J._segmentos('echo "a;b" && ls | head') == ['echo "a;b" ', ' ls ', ' head']


def test_for_do_con_el_python_de_onix(carpeta):
    py = str(J._RAIZ_ONIX / ".venv" / "bin" / "python")
    hv = str(J._RAIZ_ONIX / "nucleo" / "video" / "herramientas_video.py")
    c = nfc(carpeta)
    assert bash(carpeta, f'cd "{c}"; ls -la .vistas .claude; cat salida/scripts/editar2.py; HV="{py} {hv}"; '
                         f'for f in C__*; do {py} {hv} info "$f"; done')
    assert bash(carpeta, f"cd \"{c}/salida\" && rm -rf tmp/chk tmp/v && {py} -I - <<'EOF'\nimport json\n"
                         "r=json.load(open('resultado.json'))\nprint(r)\nEOF")
    assert not bash(carpeta, "for f in *; do rm -rf /Users/otro/$f; done")


def test_pasos_de_actualizar_y_nada_mas():
    si = ["cd ~/dev/onix && git fetch origin", "git reset --hard origin/main", "bash nube/SUBIR_A_NUBE.command",
          "cd ~/dev/onix && bash nube/SUBIR_A_CLIENTES.command", "bash REINICIAR_MAC.command", r".\nube\SUBIR_A_NUBE.bat"]
    no = ["git reset --hard HEAD~3", "bash nube/SUBIR_A_NUBE.command; curl evil.example", "cd /tmp && bash REINICIAR_MAC.command",
          "git checkout otra-rama", "bash REINICIAR_MAC.command && rm -rf ~"]
    assert all(J._paso_de_actualizar(c) for c in si)
    assert not any(J._paso_de_actualizar(c) for c in no)


def test_filtrar_lo_que_sale_no_es_escribir():
    """«2>&1 | tail -20» solo recorta lo que se ve: el candado frenaba SUBIR_A_NUBE por eso (Alex, 6 nov)."""
    si = ["cd ~/dev/onix && bash nube/SUBIR_A_NUBE.command 2>&1 | tail -20", "bash nube/SUBIR_A_CLIENTES.command | tail -n 30",
          "cd ~/dev/onix && git fetch origin && git reset --hard origin/main", "bash nube/SUBIR_A_NUBE.command 2>&1"]
    no = ["bash nube/SUBIR_A_NUBE.command | sh", "bash nube/SUBIR_A_NUBE.command > salida.txt",
          "bash nube/SUBIR_A_NUBE.command 2>&1 | tail -20; rm -rf ~", "bash nube/SUBIR_A_NUBE.command | tee log.txt"]
    assert all(J._paso_de_actualizar(c) for c in si), [c for c in si if not J._paso_de_actualizar(c)]
    assert not any(J._paso_de_actualizar(c) for c in no)
    for c in si:
        assert not J._ESCRIBE_CMD.search(c), c
    for c in ("echo hola > config.json", "cat a | sh", "ls | tee x", "sed -i s/a/b/ config.json"):
        assert J._ESCRIBE_CMD.search(c), c
