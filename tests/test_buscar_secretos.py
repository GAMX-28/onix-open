"""El buscador de secretos (pre-commit y toda la historia): encuentra llaves nuevas, nunca imprime el valor, y el
repositorio de hoy sale limpio."""
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "herramientas"))
import buscar_secretos as B  # noqa: E402

# armadas en pedazos para que este archivo no se detecte a sí mismo
NUEVAS = ["clave = '" + "sk-ant-api03-" + "Q" * 40 + "'", "AKIA" + "Q7RZ3MXL2PNV8KWT", "x = 'ghp_" + "a1B2" * 9 + "'",
          "-----BEGIN " + "OPENSSH PRIVATE KEY-----", "url = 'https://alex:" + "Sup3rS3cr3t" + "@github.com/x'",
          "token = '" + "q8Zr2Lm9Wp4Tx7Kd1Vb6" + "'"]


def test_detecta_llaves_nuevas():
    for t in NUEVAS:
        assert B.revisar_texto(t, "x.py"), t


def test_no_detecta_ejemplos():
    for t in ["token = os.environ['ONIX_TOKEN']", "clave = 'clave-de-prueba-12'", "url = f'https://{token}@github.com'",
              "api_key: 'sk-ant-…'", "x = 'xxxxxxxxxxxxxxxxxxxx'  # secreto-ok"]:
        assert not B.revisar_texto(t, "x.py"), t


def test_no_imprime_el_valor(tmp_path):
    f = tmp_path / "malo.py"
    f.write_text(NUEVAS[0] + "\n")
    r = subprocess.run([sys.executable, str(RAIZ / "herramientas" / "buscar_secretos.py"), str(f)], capture_output=True, text=True)
    assert r.returncode == 1 and "Anthropic" in r.stdout
    assert "Q" * 40 not in r.stdout + r.stderr


def test_el_codigo_de_hoy_esta_limpio():
    archivos = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True).stdout.split()
    archivos = [str(RAIZ / a) for a in archivos if not B.SALTAR.search(a) and "test_buscar_secretos" not in a]
    r = subprocess.run([sys.executable, str(RAIZ / "herramientas" / "buscar_secretos.py"), *archivos], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:]
