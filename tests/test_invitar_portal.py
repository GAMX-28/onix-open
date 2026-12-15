"""El portal corre sin root: al invitar a alguien, invitados.json se tiene que quedar legible para onix-portal.
Antes escribir() lo dejaba 600 de root y el portal decía «solo con invitación» aunque ya estuvieras invitado."""
import importlib
import json
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_invitar_deja_el_archivo_para_el_portal(monkeypatch, tmp_path):
    sys.path.insert(0, str(RAIZ / "nube"))
    C = importlib.import_module("clientes")
    monkeypatch.setattr(C, "SECRETOS", tmp_path)
    tocados = []
    monkeypatch.setattr(C, "_para_el_portal", lambda r: tocados.append(Path(r)))

    class Db:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a): return types.SimpleNamespace(fetchone=lambda: None)
    monkeypatch.setattr(C, "_db", lambda: Db())
    C.invitar(types.SimpleNamespace(correo="Ana@Hotmail.com", sin_correo=True))
    assert json.loads((tmp_path / "invitados.json").read_text())["correos"] == ["ana@hotmail.com"]
    assert tocados == [tmp_path / "invitados.json"]
