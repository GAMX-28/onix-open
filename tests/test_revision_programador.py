"""Trabajos de programar: lo que encontró la revisión independiente antes de la expo (30 nov 2026)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import pytest  # noqa: E402
from test_programador import git, repo  # noqa: E402,F401

from nucleo import programador as PG  # noqa: E402


def _trabajo_listo(repo, nombre="suma.py"):
    t = PG.nuevo(repo, "agrega una suma", {})
    (Path(t["ruta"]) / nombre).write_text("def suma(a, b):\n    return a + b\n")
    PG.cerrar(t["id"], "listo", ["pasaron", ""])
    return t


def test_no_aborta_tu_merge_a_medias(repo):
    t = _trabajo_listo(repo)
    (repo / "otro.txt").write_text("x\n")
    git(repo, "add", "otro.txt")
    gd = Path(git(repo, "rev-parse", "--absolute-git-dir"))
    (gd / "MERGE_HEAD").write_text(git(repo, "rev-parse", "HEAD") + "\n")   # tu merge a medias
    r = PG.juntar(t["id"])
    assert "merge a medias" in r
    assert (gd / "MERGE_HEAD").exists(), "no se toca tu merge"


def test_no_junta_si_tienes_cambios_sin_guardar(repo):
    t = _trabajo_listo(repo)
    (repo / "app.py").write_text("print('cambio mío')\n")
    r = PG.juntar(t["id"])
    assert "cambios sin guardar" in r and (repo / "app.py").read_text() == "print('cambio mío')\n"


def test_juntar_no_pierde_lo_que_arreglaste_en_la_copia(repo):
    t = _trabajo_listo(repo)
    (Path(t["ruta"]) / "arreglo.py").write_text("x = 1\n")        # lo arreglaste a mano en la copia, sin commit
    r = PG.juntar(t["id"])
    assert r.startswith("Listo"), r
    assert (repo / "arreglo.py").read_text() == "x = 1\n"


def test_juntar_repetido_y_deshacer_no_mienten(repo):
    t = _trabajo_listo(repo)
    joya = repo.parent / "joya"
    git(repo, "worktree", "add", "-q", str(joya), "pin-joya")
    (joya / "app.py").write_text("print('en joya')\n")              # pin-joya va a chocar
    git(joya, "commit", "-qam", "joya")
    (Path(t["ruta"]) / "app.py").write_text("print('del trabajo')\n")
    PG.cerrar(t["id"], "", ["pasaron", ""])
    t = PG.trabajo(t["id"])
    t["estado"] = "listo"
    PG._poner(t)
    r = PG.juntar(t["id"])
    assert "pero no en la siguiente" in r, r
    main_juntado = git(repo, "rev-parse", "main")
    r2 = PG.juntar(t["id"])                                         # otra vez: main ya lo tiene
    assert "main" in r2 and git(repo, "rev-parse", "main") == main_juntado
    hist = PG._leer()["historial"]
    assert all(h_ramas[1] != h_ramas[2] for h in hist for h_ramas in h["ramas"]), "no anota juntadas vacías"


def test_deshacer_no_regresa_lo_que_ya_subiste(repo, tmp_path):
    t = _trabajo_listo(repo)
    PG.juntar(t["id"])
    remoto = tmp_path / "remoto.git"
    git(tmp_path, "init", "-q", "--bare", str(remoto))
    git(repo, "remote", "add", "origin", str(remoto))
    git(repo, "push", "-q", "origin", "main")
    r = PG.deshacer()
    assert "subido a GitHub" in r and (repo / "suma.py").exists()


def test_sin_rama_no_empieza(repo):
    (repo / "CLAUDE.md").write_text("sin regla de juntar\n")
    git(repo, "commit", "-qam", "sin regla")
    git(repo, "checkout", "-q", "--detach")
    with pytest.raises(RuntimeError, match="ninguna rama"):
        PG.nuevo(repo, "algo", {})


def test_commit_frenado_por_un_gancho_se_guarda_igual(repo):
    t = PG.nuevo(repo, "agrega algo", {})
    gd = Path(git(Path(t["ruta"]), "rev-parse", "--git-common-dir"))
    if not gd.is_absolute():
        gd = Path(t["ruta"]) / gd
    gancho = gd / "hooks" / "pre-commit"
    gancho.parent.mkdir(parents=True, exist_ok=True)
    gancho.write_text("#!/bin/sh\nexit 1\n")
    gancho.chmod(0o755)
    (Path(t["ruta"]) / "algo.py").write_text("a = 1\n")
    t = PG.cerrar(t["id"], "listo", ["pasaron", ""])
    assert t["archivos"] == ["algo.py"] and not t["resumen"].startswith("Ojo")


def test_el_error_de_git_es_la_linea_util():
    import types
    r = types.SimpleNamespace(stderr="hint: x\nerror: Your local changes would be overwritten\nAborting\n", stdout="")
    assert PG._error_git(r).startswith("error: Your local changes")


def test_build_y_dist_se_respaldan(tmp_path, monkeypatch):
    from nucleo import rutas
    monkeypatch.setattr(rutas, "DATOS", tmp_path / "datos")
    carpeta = tmp_path / "proy"
    (carpeta / "build").mkdir(parents=True)
    (carpeta / "build" / "salida.txt").write_text("viejo\n")
    destino = PG._respaldar(carpeta, "123")
    assert (Path(destino) / "build" / "salida.txt").read_text() == "viejo\n"
