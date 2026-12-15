"""Programar a la vista: cada trabajo en su copia del repo (worktree), «¿Lo junto?», deshacer, VS Code, modelos por
quién eres (Opus solo para el dueño), su estilo y las reglas de permisos de los trabajos."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from nucleo import programador as PG  # noqa: E402
from nucleo import rutas  # noqa: E402


def git(repo, *a):
    r = subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Un repo con main y pin-joya, y la regla de juntar en su CLAUDE.md."""
    monkeypatch.setattr(rutas, "DATOS", tmp_path / "datos")
    (tmp_path / "datos").mkdir()
    r = tmp_path / "dev" / "miapp"
    r.mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "g@x")
    git(r, "config", "user.name", "G")
    (r / "app.py").write_text("print('hola')\n")
    (r / "CLAUDE.md").write_text("# Mi app\n\nonix-juntar: main -> pin-joya\n")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "inicio")
    git(r, "branch", "pin-joya")
    return r


def test_slug():
    assert PG.slug("Prográmame una calculadora de resistencias en Python") == "calculadora-resistencias-python"
    assert PG.slug("¿¿??") == "trabajo"
    assert len(PG.slug("x" * 200)) <= 32


def test_reglas_del_claude_md_y_de_config(repo):
    assert PG.reglas_juntar(repo) == ("main", ["pin-joya"])
    assert PG.reglas_juntar(repo, {"ramas_proyecto": {"miapp": "pin-joya"}}) == ("pin-joya", [])
    (repo / "CLAUDE.md").write_text("sin regla")
    assert PG.reglas_juntar(repo) == ("main", [])
    # una rama que no existe no cuenta
    assert PG.reglas_juntar(repo, {"ramas_proyecto": {"miapp": "main -> no-existe"}}) == ("main", [])


def test_nuevo_trabaja_en_su_copia_sin_tocar_tu_rama(repo):
    t = PG.nuevo(repo, "agrega una suma", {})
    ruta = Path(t["ruta"])
    assert t["tipo"] == "git" and t["rama"].startswith("onix/")
    assert ruta.parent.name == ".trabajos-onix" and ruta.parent.parent == repo.parent
    assert ruta.exists() and git(ruta, "rev-parse", "--abbrev-ref", "HEAD") == t["rama"]
    (ruta / "app.py").write_text("print('hola')\nprint(1 + 2)\n")
    t = PG.cerrar(t["id"], "Agregué la suma.\nPRUEBAS: pasaron — python app.py", ["pasaron", "python app.py"])
    assert t["archivos"] == ["app.py"] and "1 file changed" in t["stat"]
    assert (repo / "app.py").read_text() == "print('hola')\n"           # tu rama sigue igual
    assert git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_juntar_sigue_las_reglas_y_deshacer_regresa_todo(repo):
    antes_main, antes_joya = git(repo, "rev-parse", "main"), git(repo, "rev-parse", "pin-joya")
    t = PG.nuevo(repo, "agrega una suma", {})
    (Path(t["ruta"]) / "suma.py").write_text("def suma(a, b):\n    return a + b\n")
    PG.cerrar(t["id"], "listo", ["pasaron", ""])
    r = PG.juntar(t["id"])
    assert r.startswith("Listo, lo junté en main y pin-joya"), r
    assert (repo / "suma.py").exists()                                   # main está abierta: se juntó ahí
    assert git(repo, "show", "pin-joya:suma.py").startswith("def suma")  # pin-joya no: en una copia temporal
    assert not Path(t["ruta"]).exists() and not git(repo, "branch", "--list", t["rama"])
    assert PG.trabajo(t["id"])["estado"] == "juntado"
    assert PG.juntar(t["id"]) == "Ese ya lo junté"
    assert PG.deshacer().startswith("Deshecho en")
    assert git(repo, "rev-parse", "main") == antes_main and git(repo, "rev-parse", "pin-joya") == antes_joya
    assert not (repo / "suma.py").exists()
    assert PG.deshacer() == "No hay nada juntado que deshacer"


def test_juntar_con_choque_no_cambia_nada(repo):
    t = PG.nuevo(repo, "cambia el saludo", {})
    (Path(t["ruta"]) / "app.py").write_text("print('adios')\n")
    PG.cerrar(t["id"], "", ["pasaron", ""])
    (repo / "app.py").write_text("print('buenas')\n")                   # mientras, tú cambiaste lo mismo en main
    git(repo, "commit", "-qam", "otro saludo")
    antes = git(repo, "rev-parse", "main")
    r = PG.juntar(t["id"])
    assert r.startswith("No lo pude juntar") and "app.py" in r
    assert git(repo, "rev-parse", "main") == antes and not git(repo, "status", "--porcelain")
    assert PG.trabajo(t["id"])["estado"] == "listo"                      # sigue esperando: lo puedes descartar


def test_deshacer_no_pisa_lo_que_pusiste_encima(repo):
    t = PG.nuevo(repo, "x", {})
    (Path(t["ruta"]) / "x.py").write_text("x = 1\n")
    PG.cerrar(t["id"], "", ["pasaron", ""])
    PG.juntar(t["id"])
    (repo / "y.py").write_text("y = 2\n")
    git(repo, "add", "y.py")
    git(repo, "commit", "-qm", "mío")
    r = PG.deshacer()
    assert "main (ya tiene cambios encima)" in r
    assert (repo / "y.py").exists()


def test_descartar_borra_la_copia_y_la_rama(repo):
    t = PG.nuevo(repo, "algo que no quiero", {})
    (Path(t["ruta"]) / "basura.py").write_text("1\n")
    PG.cerrar(t["id"], "", ["pasaron", ""])
    assert PG.descartar(t["id"]).startswith("Descartado")
    assert not Path(t["ruta"]).exists() and not git(repo, "branch", "--list", t["rama"])
    assert not (repo / "basura.py").exists()


def test_carpeta_sin_git_se_respalda_y_se_regresa(tmp_path, monkeypatch):
    monkeypatch.setattr(rutas, "DATOS", tmp_path / "datos")
    (tmp_path / "datos").mkdir()
    c = tmp_path / "sin_git"
    c.mkdir()
    (c / "a.txt").write_text("viejo")
    t = PG.nuevo(c, "cambia a.txt", {})
    assert t["tipo"] == "carpeta" and Path(t["respaldo"]).exists()
    (c / "a.txt").write_text("nuevo")
    (c / "b.txt").write_text("creado")
    t = PG.cerrar(t["id"], "", ["no hay", ""])
    assert sorted(t["archivos"]) == ["a.txt", "b.txt"]
    PG.descartar(t["id"])
    assert (c / "a.txt").read_text() == "viejo" and not (c / "b.txt").exists()


def test_programa_nuevo_en_su_carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(rutas, "DATOS", tmp_path / "datos")
    (tmp_path / "datos").mkdir()
    t = PG.nuevo_programa("Calculadora de resistencias", "hazme una calculadora", tmp_path / "Programas")
    assert t["tipo"] == "programa" and Path(t["ruta"]).name == "calculadora-resistencias"
    (Path(t["ruta"]) / "calc.py").write_text("print(1)\n")
    t = PG.cerrar(t["id"], "", ["pasaron", ""])
    assert t["archivos"] == ["calc.py"] and t["estado"] == "hecho"
    t2 = PG.nuevo_programa("Calculadora de resistencias", "otra", tmp_path / "Programas")
    assert Path(t2["ruta"]).name == "calculadora-resistencias-2"        # no pisa la que ya tiene algo


def test_estado_honesto_de_las_pruebas():
    assert PG.estado_pruebas("Hice X.\nPRUEBAS: fallaron — test_suma: 3 != 4") == ["fallaron", "test_suma: 3 != 4"]
    assert PG.estado_pruebas("sin línea") == ["sin comprobar", ""]
    t = {"proyecto": "miapp", "tipo": "git", "archivos": ["a.py"], "stat": "1 file changed, 2 insertions(+)",
         "resumen": "Hice X.\nPRUEBAS: fallaron — test_suma", "pruebas": ["fallaron", "test_suma"]}
    titulo, renglones, principal = PG.tarjeta(t)
    assert "listo" not in titulo.lower() and "fallan" in titulo and principal is False
    assert "PRUEBAS:" not in renglones[0] and "1 archivo · +2 −0" in renglones
    t["pruebas"] = ["pasaron", "pytest"]
    assert PG.tarjeta(t)[0] == "miapp: listo para juntar" and PG.tarjeta(t)[2] is True
    t["pruebas"] = ["error", "se cayó"]
    assert PG.tarjeta(t)[2] is False and "listo" not in PG.tarjeta(t)[0]


def test_vscode_segun_el_sistema():
    nada = lambda *_: None
    assert PG.editor_cmd("darwin", which=lambda c: "/usr/local/bin/code" if c == "code" else None,
                         existe=lambda p: False) == (["/usr/local/bin/code"], True)
    mac_app = "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code"
    assert PG.editor_cmd("darwin", which=nada, existe=lambda p: p == mac_app) == ([mac_app], True)
    assert PG.editor_cmd("darwin", which=nada, existe=lambda p: p == "/Applications/Visual Studio Code.app") == (
        ["open", "-a", "Visual Studio Code"], False)
    assert PG.editor_cmd("darwin", which=nada, existe=lambda p: False) is None
    win = PG.editor_cmd("win32", which=nada, existe=lambda p: p.endswith("Microsoft VS Code\\bin\\code.cmd")
                        or p.endswith("Microsoft VS Code/bin/code.cmd"),
                        entorno={"LOCALAPPDATA": "C:\\Users\\g\\AppData\\Local"})
    assert win and win[0][0].endswith("code.cmd") and win[1]
    cursor = PG.editor_cmd("win32", which=lambda c: "C:\\cursor.cmd" if c == "cursor" else None, existe=lambda p: False,
                           entorno={})
    assert cursor == (["C:\\cursor.cmd"], True)
    assert PG.editor_cmd("linux", which=nada, existe=lambda p: False) is None


def test_editor_va_al_renglon_y_no_spamea(tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(PG.subprocess, "Popen", lambda args, **k: llamadas.append(args))
    monkeypatch.setattr(PG.sys, "platform", "darwin")
    ed = PG.Editor(tmp_path, cmd=(["code"], True))
    assert ed.abrir() and llamadas[-1] == ["code", "-n", str(tmp_path)]
    f = tmp_path / "a.py"
    f.write_text("uno\ndos\ntres = 3\n")
    gancho = PG.gancho_editor(ed)
    asyncio.run(gancho({"tool_name": "Edit", "tool_input": {"file_path": str(f), "new_string": "tres = 3"}}))
    assert llamadas[-1] == ["code", "-r", "-g", f"{f}:3"]
    n = len(llamadas)
    asyncio.run(gancho({"tool_name": "Edit", "tool_input": {"file_path": str(f), "new_string": "uno"}}))
    assert len(llamadas) == n                                            # el mismo archivo enseguida: no otra vez
    asyncio.run(gancho({"tool_name": "Write", "tool_input": {"file_path": "/etc/hosts", "content": "x"}}))
    assert len(llamadas) == n                                            # fuera de la copia del trabajo: nada
    assert PG.Editor(tmp_path, cmd=None).abrir() is False                # sin VS Code: en silencio


def test_modelos_opus_solo_para_el_dueno():
    m = PG.modelos({}, "onix", dueno=True)
    assert (m["principal"], m["esfuerzo"], m["buscador"], m["mecanico"], m["rapido"], m["revisor"]) == (
        "opus", "high", "sonnet", "sonnet", "haiku", "opus")
    assert m["esfuerzo_revisor"] == "medium"
    assert PG.modelos({"modelo_por_proyecto": {"onix": "claude-fable-5-2"}}, "onix", True)["principal"] == "claude-fable-5-2"
    # un cliente (o invitado) nunca: aunque su config pida Opus o Fable
    pide = {"modelo_programa": "opus", "modelo_por_proyecto": {"x": "claude-fable-5-2"},
            "modelos_subagentes": {"revisor": "opus"}}
    c = PG.para_cliente(PG.modelos(pide, "x", dueno=False))
    assert c["principal"] == "sonnet" and c["revisor"] == "sonnet" and c["buscador"] == "haiku"
    assert c["mecanico"] == "sonnet" and c["rapido"] == "haiku"
    assert not any("opus" in str(v) or "fable" in str(v) for v in c.values())
    assert PG.para_cliente({"principal": "opus", "esfuerzo": "high"}) == {"principal": "sonnet", "esfuerzo": "high"}


def test_dueno_lo_decide_la_instalacion_no_la_config(monkeypatch):
    from nucleo import llave_gamz as LG
    monkeypatch.setattr(LG, "es_cliente", lambda: True)
    assert PG.es_dueno() is False
    monkeypatch.setattr(LG, "es_cliente", lambda: False)
    assert PG.es_dueno() is True


def test_estilo_del_dueno_y_del_cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(rutas, "DATOS", tmp_path)
    onix = tmp_path / "onix"
    (onix / "docs").mkdir(parents=True)
    (onix / "nucleo").mkdir()
    (onix / "nucleo" / "jarvis.py").write_text("")
    (onix / "docs" / "ESTILO_PROGRAMACION.md").write_text("Comas, no puntos.")
    otro = tmp_path / "otro"
    otro.mkdir()
    assert PG.estilo(True, onix) == "Comas, no puntos."                  # sin copia propia: el del repo de Ónix
    assert PG.estilo(True, otro) == ""                                   # otro repo: nada inventado
    (tmp_path / "estilo_programacion.md").write_text("Mi estilo.")
    assert PG.estilo(True, otro) == "Mi estilo."                         # su copia gana siempre
    (tmp_path / "estilo_programacion.md").unlink()
    assert PG.estilo(False, onix) == ""                                  # un cliente no recibe el de Alex
    assert (tmp_path / "estilo_programacion.md").exists()                # y le queda el suyo, vacío
    assert PG.guardar_correccion("usa f-strings", "otro") == "Anotado para la próxima"
    assert "(otro): usa f-strings" in PG.estilo(False, onix)


def test_el_cerebro_sabe_cuando_programar():
    from nucleo import jarvis as J
    from nucleo import modulos as M
    from nucleo import permisos as P
    assert {"programar", "trabajo_programa", "programa_nota"} <= M.HERRAMIENTAS["programador"]
    assert {"programar", "trabajo_programa", "programa_nota"} <= P._ONIX_LIBRES
    assert '-> programar (sin proyecto)' in J.SISTEMA and "abre Visual y" in J.SISTEMA
    assert "trabajo_programa" in J._PROGRAMADA_PREGUNTA                  # una tarea automática no junta sola


def test_permisos_dentro_de_la_copia_del_trabajo(tmp_path):
    from arnes_permisos import correr
    carpeta = str(tmp_path / "copia")
    Path(carpeta).mkdir()
    estado = {"proyecto": True, "programa": True, "carpeta": carpeta, "subagentes": 0}
    r = correr([("Write", {"file_path": f"{carpeta}/calc.py", "content": "print(2 + 2)\n"}),
                ("Bash", {"command": "python3 calc.py"}),
                ("Bash", {"command": "git push origin main"})], estado=estado)
    assert r[0][0] == "ok" and r[1][0] == "ok" and r[2][0] == "pregunta"
    # subagentes: solo en un trabajo de programar y con tope
    assert correr([("Task", {"description": "x", "prompt": "y"})], estado={})[0][0] == "niega"
    pasos = [("Task", {"description": "x", "prompt": "y"})] * 7
    r = correr(pasos, estado=estado)
    assert [x[0] for x in r] == ["ok"] * 6 + ["niega"]


def _falso_cerebro(cfg):
    import types
    from claude_agent_sdk import ClaudeAgentOptions
    j = types.SimpleNamespace(cfg=cfg)
    j._opciones = lambda parciales=True, modelo=None, tarea=False: ClaudeAgentOptions(
        model=modelo, disallowed_tools=["Task", "Agent", "NotebookEdit", "TodoWrite", "AskUserQuestion"])
    j._permisor = lambda estado: ("permisor", estado)
    return j


@pytest.mark.parametrize("dueno", [True, False])
def test_opciones_del_agente_de_codigo(tmp_path, monkeypatch, dueno):
    from nucleo import jarvis as J
    monkeypatch.setattr(rutas, "DATOS", tmp_path)
    (tmp_path / "estilo_programacion.md").write_text("Comas, no puntos.")
    (tmp_path / "CLAUDE.md").write_text("Reglas del repo.")
    t = {"id": "1", "tipo": "git", "ruta": str(tmp_path), "repo": str(tmp_path), "proyecto": "onix",
         "rama": "onix/x", "base": "main"}
    cfg = {"usuario": "Alex", "modelo_programa": "opus", "modelo_por_proyecto": {"onix": "claude-fable-5-2"}}
    ed = PG.Editor(tmp_path, cmd=(["code"], True))
    op, m = J.Jarvis._opciones_programa(_falso_cerebro(cfg), t, dueno, ed)
    assert op.cwd == str(tmp_path) and "Task" not in op.disallowed_tools and "Agent" not in op.disallowed_tools
    assert "AskUserQuestion" in op.disallowed_tools
    assert op.can_use_tool[1]["programa"] and op.can_use_tool[1]["carpeta"] == str(tmp_path)
    assert set(op.agents) == {"buscador", "mecanico", "rapido", "revisor"}
    assert "PostToolUse" in op.hooks
    append = op.system_prompt["append"]
    assert "Reglas del repo." in append and "PRUEBAS: pasaron" in append and "revisor" in append
    if dueno:
        assert op.model == "claude-fable-5-2" and op.effort == "high" and op.agents["revisor"].model == "opus"
        assert "Comas, no puntos." in append
    else:
        assert op.model == "sonnet" and op.agents["revisor"].model == "sonnet"
        assert op.agents["buscador"].model == "haiku" and op.agents["mecanico"].model == "sonnet"
        assert all("opus" not in str(a.model) and "fable" not in str(a.model) for a in op.agents.values())
    # sin VS Code no hay gancho
    op2, _ = J.Jarvis._opciones_programa(_falso_cerebro(cfg), t, dueno, PG.Editor(tmp_path, cmd=None))
    assert op2.hooks is None
