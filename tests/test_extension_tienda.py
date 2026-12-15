"""La extensión lista para la Chrome Web Store: íconos, resumen de 132 caracteres o menos y el zip con todo."""
import importlib.util
import json
import pathlib
import zipfile

RAIZ = pathlib.Path(__file__).parent.parent


def test_manifest_listo_para_la_tienda():
    m = json.loads((RAIZ / "extension" / "manifest.json").read_text(encoding="utf-8"))
    assert m["manifest_version"] == 3 and len(m["description"]) <= 132
    for n in ("16", "48", "128"):
        assert (RAIZ / "extension" / m["icons"][n]).is_file()


def test_el_zip_trae_el_manifest_en_la_raiz(tmp_path):
    spec = importlib.util.spec_from_file_location("emp", RAIZ / "nube" / "EMPAQUETAR_EXTENSION.py")
    emp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(emp)
    z = emp.empaquetar(tmp_path / "x.zip")
    nombres = zipfile.ZipFile(z).namelist()
    assert "manifest.json" in nombres and "background.js" in nombres and "iconos/onix-128.png" in nombres


def test_baja_su_navegador_si_no_hay_ninguno():
    src = (RAIZ / "nucleo" / "navegador.py").read_text(encoding="utf-8")
    assert "def bajar_chromium" in src and "asyncio.to_thread(bajar_chromium)" in src
