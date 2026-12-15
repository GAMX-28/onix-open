"""Las herramientas de Ónix van completas desde el primer mensaje (sin la vuelta de más de «ToolSearch»)."""
import types

from nucleo import jarvis as J


def test_las_herramientas_van_completas(monkeypatch):
    from nucleo import llave_gamz as LG
    monkeypatch.delenv(LG.VAR, raising=False)
    yo = types.SimpleNamespace(cfg={})
    assert J.Jarvis._entorno(yo)["ENABLE_TOOL_SEARCH"] == "auto:50"


def test_tambien_con_la_llave_de_gamz_o_el_plan(monkeypatch):
    from nucleo import llave_gamz as LG
    monkeypatch.setenv(LG.VAR, "sk-ant-api03-de-gamz")                         # secreto-ok
    assert J.Jarvis._entorno(types.SimpleNamespace(cfg={}))["ENABLE_TOOL_SEARCH"] == "auto:50"
    monkeypatch.delenv(LG.VAR)
    yo = types.SimpleNamespace(cfg={"api_key": "sk-ant-oat01-plan"})            # secreto-ok
    assert J.Jarvis._entorno(yo)["ENABLE_TOOL_SEARCH"] == "auto:50"


def test_se_puede_apagar(monkeypatch):
    from nucleo import llave_gamz as LG
    monkeypatch.delenv(LG.VAR, raising=False)
    yo = types.SimpleNamespace(cfg={"herramientas_al_frente": False})
    assert "ENABLE_TOOL_SEARCH" not in J.Jarvis._entorno(yo)
