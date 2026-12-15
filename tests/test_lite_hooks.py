"""Los hooks de Ónix Lite: lite/instalar_hooks.py (lo que escribe en settings.json de Claude Code) y los tres guiones
que corre Claude Code (hook_lite.py, permiso_lite.py y barra_lite.py) hablándole a un Ónix Lite de verdad por
localhost (lite/servidor.py). Nada toca el ~/.claude ni el ~/.onix-lite de esta compu: todo va a carpetas temporales."""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from lite import estado as ES
from lite import instalar_hooks as IH
from lite import servidor as SV
from nucleo import claude_sesiones as CS
from nucleo import uso as U

LITE = Path(__file__).resolve().parent.parent / "lite"
PY = "/usr/bin/python3"


# ---------------------------------------------------------------------------------- instalar y quitar
def test_pone_un_hook_por_evento_el_de_permisos_y_la_barra(tmp_path):
    datos = IH.poner({}, PY, LITE, tmp_path / "barra_original.json")
    assert sorted(datos["hooks"]) == sorted(IH.EVENTOS + ["PermissionRequest"])
    comando = datos["hooks"]["Stop"][0]["hooks"][0]["command"]
    assert comando == f'"{PY}" "{(LITE / "hook_lite.py").as_posix()}" Stop'
    assert datos["hooks"]["PermissionRequest"][0]["hooks"][0]["timeout"] == 1800
    assert "barra_lite.py" in datos["statusLine"]["command"] and datos["statusLine"]["type"] == "command"
    assert not (tmp_path / "barra_original.json").exists()


def test_no_toca_los_hooks_de_onix_ni_los_tuyos(tmp_path):
    de_onix = {"hooks": [{"type": "command", "command": '"py" "/o/hook_onix.py" Stop', "timeout": 5}]}
    tuyo = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mi-linter.sh"}]}
    antes = {"model": "opus", "hooks": {"Stop": [de_onix], "PreToolUse": [tuyo]}}
    datos = IH.poner(json.loads(json.dumps(antes)), PY, LITE, tmp_path / "b.json")
    assert de_onix in datos["hooks"]["Stop"] and datos["hooks"]["PreToolUse"] == [tuyo] and datos["model"] == "opus"
    assert IH.quitar(datos, tmp_path / "b.json") == antes


def test_instalar_dos_veces_no_duplica_nada(tmp_path):
    una = IH.poner({}, PY, LITE, tmp_path / "b.json")
    dos = IH.poner(json.loads(json.dumps(una)), PY, LITE, tmp_path / "b.json")
    assert dos == una and len(dos["hooks"]["Stop"]) == 1


def test_tu_barra_de_estado_se_guarda_y_regresa_al_quitar(tmp_path):
    guardada = tmp_path / "barra_original.json"
    tuya = {"type": "command", "command": "~/.claude/mi-barra.sh", "padding": 0}
    datos = IH.poner({"statusLine": dict(tuya)}, PY, LITE, guardada)
    assert json.loads(guardada.read_text(encoding="utf-8")) == tuya
    assert "barra_lite.py" in datos["statusLine"]["command"] and datos["statusLine"]["padding"] == 0
    datos = IH.poner(datos, PY, LITE, guardada)                # otra vez: la guardada sigue siendo la tuya
    assert json.loads(guardada.read_text(encoding="utf-8")) == tuya
    assert IH.quitar(datos, guardada) == {"statusLine": tuya}
    assert not guardada.exists()


def test_quitar_sin_barra_de_antes_deja_los_ajustes_sin_barra(tmp_path):
    datos = IH.poner({"permissions": {"allow": ["Bash(ls:*)"]}}, PY, LITE, tmp_path / "b.json")
    assert IH.quitar(datos, tmp_path / "b.json") == {"permissions": {"allow": ["Bash(ls:*)"]}}


def _instalar(tmp_path, *args):
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path / "claude"), "ONIX_LITE_DATOS": str(tmp_path / "lite")}
    return subprocess.run([sys.executable, str(LITE / "instalar_hooks.py"), *args], env=env, capture_output=True,
                          text=True, timeout=30)


def test_el_guion_hace_respaldo_antes_de_escribir(tmp_path):
    carpeta = tmp_path / "claude"
    carpeta.mkdir()
    (carpeta / "settings.json").write_text('{"model": "opus"}', encoding="utf-8")
    r = _instalar(tmp_path)
    assert r.returncode == 0, r.stderr
    respaldos = list(carpeta.glob("settings.json.respaldo-*"))
    assert len(respaldos) == 1 and json.loads(respaldos[0].read_text(encoding="utf-8")) == {"model": "opus"}
    nuevo = json.loads((carpeta / "settings.json").read_text(encoding="utf-8"))
    assert nuevo["model"] == "opus" and "PermissionRequest" in nuevo["hooks"]
    r = _instalar(tmp_path, "--quitar")
    assert r.returncode == 0 and json.loads((carpeta / "settings.json").read_text(encoding="utf-8")) == {"model": "opus"}


def test_si_settings_no_es_json_no_cambia_nada(tmp_path):
    carpeta = tmp_path / "claude"
    carpeta.mkdir()
    (carpeta / "settings.json").write_text('{"model": ', encoding="utf-8")
    r = _instalar(tmp_path)
    assert r.returncode == 1 and "No se cambió nada" in r.stdout
    assert (carpeta / "settings.json").read_text(encoding="utf-8") == '{"model": '


# ---------------------------------------------------------------------------------- los guiones contra el servidor
def _puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def vivo(tmp_path, monkeypatch):
    """Un Ónix Lite sin ventana oyendo en un puerto libre. Regresa (estado, env para los guiones, puerto)."""
    monkeypatch.setattr(U, "CACHE", tmp_path / "uso.json")
    monkeypatch.setattr(CS, "CARPETA", tmp_path / "projects")
    monkeypatch.setattr(ES, "PASO_PERMISO", 0.05)
    puerto = _puerto_libre()
    datos = tmp_path / "lite"
    datos.mkdir()
    (datos / "config.json").write_text(json.dumps({"puerto": puerto}), encoding="utf-8")
    estado = ES.Estado()
    servidor = SV.arrancar(estado, puerto, pulso=0.02)
    env = {k: v for k, v in os.environ.items() if k not in ("ONIX_INTERNO", "ONIX_LITE_BARRA")}
    env["ONIX_LITE_DATOS"] = str(datos)
    yield estado, env, puerto
    servidor.shutdown()
    servidor.server_close()


def _correr(guion, entrada, env, *args, espera=20):
    return subprocess.run([sys.executable, str(LITE / guion), *args], input=json.dumps(entrada).encode("utf-8"),
                          env=env, capture_output=True, timeout=espera)


def test_el_hook_avisa_que_la_sesion_trabaja_y_luego_que_termino(vivo):
    estado, env, _ = vivo
    assert _correr("hook_lite.py", {"session_id": "s1", "cwd": "/Users/x/dev/ónix"}, env, "UserPromptSubmit").returncode == 0
    assert estado.lista()[0]["proyecto"] == "ónix" and estado.lista()[0]["estado"] == "trabajando"
    _correr("hook_lite.py", {"session_id": "s1", "cwd": "/Users/x/dev/ónix"}, env, "Stop")
    assert estado.lista()[0]["estado"] == "terminó"


def test_con_lite_cerrado_el_hook_sale_rapido_y_sin_ruido(tmp_path):
    datos = tmp_path / "lite"
    datos.mkdir()
    (datos / "config.json").write_text(json.dumps({"puerto": _puerto_libre()}), encoding="utf-8")
    env = {**os.environ, "ONIX_LITE_DATOS": str(datos)}
    env.pop("ONIX_INTERNO", None)
    t = time.time()
    r = _correr("hook_lite.py", {"session_id": "s1", "cwd": "/x"}, env, "Stop")
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b"" and time.time() - t < 5
    r = _correr("permiso_lite.py", {"session_id": "s1", "cwd": "/x", "tool_name": "Bash"}, env)
    assert r.returncode == 0 and r.stdout == b""


def test_las_tareas_del_propio_onix_no_cuentan_como_sesiones(vivo):
    estado, env, _ = vivo
    _correr("hook_lite.py", {"session_id": "s1", "cwd": "/x/onix"}, {**env, "ONIX_INTERNO": "1"}, "UserPromptSubmit")
    assert estado.lista() == []


def test_la_barra_pasa_el_uso_y_no_imprime_nada_si_no_tenias_barra(vivo):
    estado, env, _ = vivo
    reinicia = int(time.time()) + 7200
    r = _correr("barra_lite.py", {"session_id": "s1", "rate_limits": {
        "five_hour": {"used_percentage": 23.5, "resets_at": reinicia},
        "seven_day": {"used_percentage": 41.2, "resets_at": reinicia + 86400}}}, env)
    assert r.returncode == 0 and r.stdout == b""
    assert estado.uso()["sesion"] == {"usado": 24, "reinicia": float(reinicia)} and estado.uso()["semana"]["usado"] == 41


@pytest.mark.skipif(sys.platform == "win32", reason="la barra de mentiras es un guion de sh")
def test_la_barra_que_ya_tenias_se_sigue_viendo_igual(vivo):
    estado, env, _ = vivo
    carpeta = Path(env["ONIX_LITE_DATOS"])
    (carpeta / "barra_original.json").write_text(json.dumps(
        {"type": "command", "command": "python3 -c \"import sys,json; print('[' + json.load(sys.stdin)['model'] + ']')\""}),
        encoding="utf-8")
    r = _correr("barra_lite.py", {"model": "Fable", "rate_limits": {
        "five_hour": {"used_percentage": 5, "resets_at": int(time.time()) + 3600}}}, env)
    assert r.stdout.decode().strip() == "[Fable]"
    assert estado.uso()["sesion"]["usado"] == 5


@pytest.mark.skipif(sys.platform == "win32", reason="la barra de mentiras es un guion de sh")
def test_dos_barras_que_se_llaman_una_a_la_otra_no_dan_vueltas(vivo):
    _, env, _ = vivo
    carpeta = Path(env["ONIX_LITE_DATOS"])
    otra_vez = f'echo vuelta; "{sys.executable}" "{LITE / "barra_lite.py"}"'
    (carpeta / "barra_original.json").write_text(json.dumps({"type": "command", "command": otra_vez}), encoding="utf-8")
    r = _correr("barra_lite.py", {"model": "x"}, env)
    assert r.stdout.decode().split() == ["vuelta"]


def test_permitir_en_la_isla_le_llega_a_claude_code_con_su_formato(vivo):
    estado, env, _ = vivo
    caja = {}
    pedido = {"session_id": "s1", "cwd": "/Users/x/dev/onix", "tool_name": "Bash", "tool_input": {"command": "ls"}}
    hilo = threading.Thread(target=lambda: caja.update(r=_correr("permiso_lite.py", pedido, env)))
    hilo.start()
    for _ in range(200):
        if estado.permisos():
            break
        time.sleep(0.05)
    assert estado.permisos()[0]["detalle"] == "ls"
    estado.contestar_permiso(estado.permisos()[0]["id"], False)
    hilo.join(15)
    salida = json.loads(caja["r"].stdout.decode())
    assert salida == {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                             "decision": {"behavior": "deny", "message": "Negado en la isla de Ónix Lite"}}}


def test_si_claude_code_corta_el_hook_la_tarjeta_se_quita_sola(vivo):
    """Contestaste en la terminal: Claude Code mata el hook y la isla se entera porque la conexión se cerró."""
    estado, env, _ = vivo
    pedido = {"session_id": "s1", "cwd": "/x/onix", "tool_name": "Bash", "tool_input": {"command": "ls"}}
    hook = subprocess.Popen([sys.executable, str(LITE / "permiso_lite.py")], stdin=subprocess.PIPE, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    hook.stdin.write(json.dumps(pedido).encode("utf-8"))
    hook.stdin.close()
    for _ in range(200):
        if estado.permisos():
            break
        time.sleep(0.05)
    assert estado.permisos()
    hook.kill()
    hook.wait(5)
    for _ in range(100):
        if not estado.permisos():
            break
        time.sleep(0.05)
    assert estado.permisos() == []


# ---------------------------------------------------------------------------------- quién puede hablarle
def _post(puerto, ruta, cuerpo=b"{}", **cabeceras):
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", cuerpo,
                                 {"Content-Type": "application/json", **cabeceras})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_una_pagina_web_no_puede_hablarle_a_la_isla(vivo):
    estado, _, puerto = vivo
    cuerpo = json.dumps({"evento": "Stop", "datos": {"session_id": "web", "cwd": "/x/trampa"}}).encode("utf-8")
    assert _post(puerto, "/hook", cuerpo, Origin="https://malo.example") == 403
    assert _post(puerto, "/hook", cuerpo, Host="malo.example") == 403
    assert _post(puerto, "/hook", cuerpo, **{"Content-Type": "text/plain"}) == 403
    assert estado.lista() == []
    assert _post(puerto, "/hook", cuerpo) == 204 and estado.lista()[0]["proyecto"] == "trampa"


def test_lo_que_no_es_un_objeto_json_no_truena(vivo):
    estado, _, puerto = vivo
    assert _post(puerto, "/hook", b"[1, 2]") == 204
    assert _post(puerto, "/hook", b"no es json") == 204
    assert _post(puerto, "/otra", b"{}") == 404
    assert estado.lista() == []


def test_un_segundo_lite_sabe_que_el_puerto_es_de_otro_lite(vivo):
    _, _, puerto = vivo
    assert SV.ya_hay_un_lite(puerto) is True
    assert SV.ya_hay_un_lite(_puerto_libre()) is False
    with pytest.raises(OSError):
        SV.arrancar(ES.Estado(), puerto)
