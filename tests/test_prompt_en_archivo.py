"""El prompt de Ónix ya no cabe en la línea de comando de Windows (32 767 caracteres): Windows contestaba WinError 206
y el SDK lo reportaba como «Claude Code not found» aunque Claude Code estuviera bien. Ahora va en un archivo."""
from pathlib import Path

from nucleo import jarvis as J


def test_largo_va_en_archivo(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    texto = "Eres Ónix. " * 4000
    sp = J._sistema_seguro(texto)
    assert sp["type"] == "file"
    assert Path(sp["path"]).read_text(encoding="utf-8") == texto
    assert J._sistema_seguro(texto) == sp          # el mismo prompt, el mismo archivo


def test_corto_sigue_en_linea():
    assert J._sistema_seguro("Corrige el texto.") == "Corrige el texto."


def test_el_sistema_de_onix_solo_ya_es_largo():
    # solo la plantilla, sin memoria ni plática: por eso en Windows tronaba
    assert len(J.SISTEMA) > J._LARGO_EN_LINEA


def test_la_linea_de_comando_queda_corta(monkeypatch, tmp_path):
    import subprocess

    from claude_agent_sdk import ClaudeAgentOptions
    from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    op = ClaudeAgentOptions(system_prompt=J._sistema_seguro("x" * 60000), setting_sources=[])
    t = SubprocessCLITransport(prompt="hola", options=op)
    t._cli_path = r"C:\Users\alguien\.local\bin\claude.exe"
    assert len(subprocess.list2cmdline(t._build_command())) < 8000
