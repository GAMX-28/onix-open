"""Lo que una Ónix le pregunta al portal va por SA.al_portal (primero 127.0.0.1, con su User-Agent). Directo a
https://onixpin.com con el User-Agent de Python, Cloudflare lo frenaba con su página: a Valeria le salía «No pude
entrar» con la contraseña buena."""
import re
from pathlib import Path

FUENTE = (Path(__file__).resolve().parent.parent / "nube" / "servidor.py").read_text(encoding="utf-8")
FUENTE_APP = Path(__file__).resolve().parent.parent / "app_cel" / "src"


def test_entrar_y_direccion_van_por_al_portal():
    for ruta in ("/api/entrar", "/api/direccion"):
        assert re.search(r'SA\.al_portal\(CFG, "' + re.escape(ruta) + '"', FUENTE), ruta
        assert not re.search(r'portal \+ "' + re.escape(ruta) + '"', FUENTE), ruta


def test_nada_sale_al_portal_con_el_user_agent_de_python():
    for m in re.finditer(r'urlopen\(portal \+ "', FUENTE):
        raise AssertionError("urlopen directo al portal sin User-Agent: " + FUENTE[m.start():m.start() + 80])


def test_lo_que_la_app_le_pide_a_la_biblioteca_pasa_por_la_nube():
    """Cada /api/x que la app usa con la biblioteca tiene que estar en _BIB_GET o _BIB_POST: si no, cae en las rutas de
    token, sale «Tu sesión se cerró» y la app se recarga («Pulir otra vez», 7 nov)."""
    app = "".join(p.read_text(encoding="utf-8") for p in (FUENTE_APP).glob("*.jsx"))
    biblioteca = (Path(__file__).resolve().parent.parent / "nucleo" / "biblioteca_web.py").read_text(encoding="utf-8")
    de_la_biblioteca = set(re.findall(r'que == "([a-z_]+)"', biblioteca))
    usadas = set(re.findall(r'["`]/api/([a-z_]+)', app)) & de_la_biblioteca
    rutas = set(re.findall(r'"([a-z_]+)"', re.search(r"_BIB_GET = \(([^)]*)\)", FUENTE).group(1))) | \
        set(re.findall(r'"([a-z_]+)"', re.search(r"_BIB_POST = \(([^)]*)\)", FUENTE).group(1)))
    assert not usadas - rutas, usadas - rutas
