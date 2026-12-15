"""Los clientes de GAMZ piensan con la llave de la API de Alex (en su nube y en sus compus); su sesión de Claude Code
solo sirve para ver su uso. La llave llega a la compu desde su nube y vive en memoria."""
import os
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_poner_y_entorno(monkeypatch):
    from nucleo import llave_gamz as LG
    monkeypatch.delenv(LG.VAR, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    v0 = LG.version
    LG.poner("sk-ant-oat01-token-del-cliente")                 # un token de plan no es llave de la API: no entra
    assert not LG.llave() and LG.version == v0
    LG.poner("sk-ant-api03-de-gamz")
    assert LG.llave() == "sk-ant-api03-de-gamz" and os.environ["ANTHROPIC_API_KEY"] == "sk-ant-api03-de-gamz"
    assert LG.version == v0 + 1
    env = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-x"}
    assert LG.entorno(env) and env["ANTHROPIC_API_KEY"] == "sk-ant-api03-de-gamz" and env["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    LG.poner("")                                                # se la quitaron
    assert not LG.llave() and "ANTHROPIC_API_KEY" not in os.environ and LG.version == v0 + 2
    assert not LG.entorno({})


def test_jarvis_prefiere_la_llave_de_gamz_sobre_la_cuenta_del_cliente(monkeypatch):
    from nucleo import llave_gamz as LG
    from nucleo import jarvis as J
    monkeypatch.setenv(LG.VAR, "sk-ant-api03-de-gamz")
    yo = types.SimpleNamespace(cfg={"api_key": "sk-ant-oat01-plan-del-cliente"})   # secreto-ok
    env = J.Jarvis._entorno(yo)
    assert env["ANTHROPIC_API_KEY"] == "sk-ant-api03-de-gamz" and env["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    # sin créditos o llave mala: un cliente no regresa a «su plan» (no tiene uno en Ónix)
    assert J.Jarvis._se_acabaron_creditos(yo, "credit balance is too low") is False
    monkeypatch.delenv(LG.VAR)
    env = J.Jarvis._entorno(yo)
    assert env.get("CLAUDE_CODE_OAUTH_TOKEN") == "sk-ant-oat01-plan-del-cliente"   # Alex o quien no es cliente: como antes


def test_secretos_del_cliente_llevan_la_llave_de_gamz(monkeypatch, tmp_path):
    sys.path.insert(0, str(RAIZ / "nube"))
    import clientes as C
    monkeypatch.setattr(C, "SECRETOS", tmp_path)
    (tmp_path / "groq.key").write_text("gsk_x")
    (tmp_path / "anthropic.key").write_text("sk-ant-api03-compartida\n")
    escritos = {}
    monkeypatch.setattr(C, "escribir", lambda ruta, texto, dueno=None, modo=0o600: escritos.__setitem__(str(ruta), texto))
    C.poner_secretos("ana")
    env = escritos["/home/onix-ana/onix/secretos.env"]
    assert "GROQ_API_KEY=gsk_x" in env and "ANTHROPIC_API_KEY=sk-ant-api03-compartida" in env
    assert "ONIX_LLAVE_GAMZ=sk-ant-api03-compartida" in env
    (tmp_path / "anthropic-ana.key").write_text("sk-ant-api03-solo-ana\n")   # una llave propia le gana
    C.poner_secretos("ana")
    assert "ONIX_LLAVE_GAMZ=sk-ant-api03-solo-ana" in escritos["/home/onix-ana/onix/secretos.env"]
    C.poner_secretos("ana", con_llave=False)                                    # --quitar: sin llave de Claude
    assert "ANTHROPIC" not in escritos["/home/onix-ana/onix/secretos.env"]
    # el servidor del cliente también lee secretos.env (da la llave a sus compus)
    assert "EnvironmentFile=-/home/onix-%i/onix/secretos.env" in C.SERVICIOS["onix-servidor@.service"]


def test_gasto_se_anota_solo_con_api(monkeypatch, tmp_path):
    from nucleo import gasto_claude as GC, rutas
    monkeypatch.setattr(rutas, "dato", lambda n: tmp_path / n)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    GC.anotar(types.SimpleNamespace(total_cost_usd=0.5), "platica")
    assert not (tmp_path / GC.ARCHIVO).exists()                                 # con un plan no es dinero
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-x")
    GC.anotar(types.SimpleNamespace(total_cost_usd=0.5), "platica")
    GC.anotar(types.SimpleNamespace(total_cost_usd=0.25), "tarea")
    GC.anotar(types.SimpleNamespace(total_cost_usd=None), "tarea")
    assert GC.del_mes() == 0.75
