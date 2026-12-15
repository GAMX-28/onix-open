"""Los hooks de React nunca van después de un «return» temprano: con un dato distinto (algo en el buzón, la PC recién
agregada) React truena y toda la app se queda en negro. Corre la regla de ESLint si está a la mano; si no, se salta."""
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app_cel"


def _eslint():
    exe = APP / "node_modules" / ".bin" / "eslint"
    if exe.exists() and (APP / "node_modules" / "eslint-plugin-react-hooks").exists():
        return exe
    return None


def test_hooks_en_orden():
    exe = _eslint()
    if not exe or not shutil.which("node"):
        pytest.skip("ESLint con eslint-plugin-react-hooks no está instalado aquí")
    r = subprocess.run([str(exe), "-c", str(APP / "eslint.config.mjs"), "src"], cwd=APP, capture_output=True,
                       text=True, timeout=180)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-1000:]


def test_el_buzon_no_llama_hooks_despues_de_regresar():
    texto = (APP / "src" / "avisos_app.jsx").read_text(encoding="utf-8")
    buzon = texto[texto.index("export function Buzon"):]
    buzon = buzon[:buzon.index("\nexport function", 10) if "\nexport function" in buzon[10:] else len(buzon)]
    corte = buzon.index("if (!lista || !lista.length) return null;")
    assert "useState(" not in buzon[corte:] and "useEffect(" not in buzon[corte:]


def test_una_pantalla_que_truena_no_tumba_la_app():
    main = (APP / "src" / "main.jsx").read_text(encoding="utf-8")
    assert "getDerivedStateFromError" in main and "<Red>{raizDe(k)}</Red>" in main
