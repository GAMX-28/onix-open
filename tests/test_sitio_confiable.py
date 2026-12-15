"""onixpin.com se ve y es confiable: quién es responsable en cada página, el contacto sin el script de Cloudflare,
security.txt, la dirección canónica y nada personal de Alex en lo que se sirve o se manda a las compus de los clientes.

Avira marcó onixpin.com como phishing (27 nov 2026): dominio de un mes, pantalla de entrar con contraseña, el correo de
contacto escondido por Cloudflare («[email protected]») y sin decir de quién es la página."""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "nube" / "web"
PAGINAS = ["index", "compu", "clases", "cel", "claude", "pin"]
PERSONAL = ("alexriverademo", "A00000000", "Rivera Solís", "Rivera Solis", "55 0101", "0101 2020")


def test_cada_pagina_dice_de_quien_es_y_su_direccion():
    for p in PAGINAS:
        h = (WEB / f"{p}.html").read_text(encoding="utf-8")
        assert '<html lang="es-MX">' in h, p                               # Chrome sabe que es español
        assert "Ónix es de GAMZ, México." in h, p
        ruta = "/" if p == "index" else f"/{p}"
        assert f'<link rel="canonical" href="https://onixpin.com{ruta}">' in h, p
        assert '<a class="logo" href="/" translate="no"' in h, p              # el traductor no le cambia el nombre
        assert 'href="/privacidad"' in h and 'href="/terminos"' in h, p


def test_el_correo_de_contacto_no_lo_esconde_cloudflare():
    for p in PAGINAS:
        h = (WEB / f"{p}.html").read_text(encoding="utf-8")
        for m in re.finditer(r"hola@onixpin\.com", h):
            antes = h[:m.start()]
            assert antes.rfind("<!--email_off-->") > antes.rfind("<!--/email_off-->"), (p, h[m.start() - 80:m.start()])


def test_las_pantallas_del_portal_llevan_el_pie_y_security_txt():
    sys.path.insert(0, str(RAIZ / "nube"))
    import portal as P
    entrar = P.pag_entrar()
    assert "Ónix es de GAMZ, México." in entrar and 'href="/privacidad"' in entrar and 'href="/terminos"' in entrar
    assert 'action="/entrar"' in entrar                                       # el formulario se queda en onixpin.com
    for h in (entrar, P.pag_privacidad(), P.pag_terminos()):
        for m in re.finditer(r"hola@onixpin\.com", h):
            antes = h[:m.start()]
            assert antes.rfind("<!--email_off-->") > antes.rfind("<!--/email_off-->")
    txt = P.SEGURIDAD_TXT.decode()
    assert "Contact: mailto:hola@onixpin.com" in txt and re.search(r"^Expires: \d{4}-\d\d-\d\dT", txt, re.M)
    assert 'if ruta == "/.well-known/security.txt":' in (RAIZ / "nube" / "portal.py").read_text(encoding="utf-8")


def test_nada_personal_en_lo_que_se_sirve_ni_en_lo_que_va_a_los_clientes():
    servido = [*WEB.glob("*.html"), RAIZ / "nube" / "portal.py", RAIZ / "nube" / "portal_cuenta.py",
               RAIZ / "nube" / "correo_salida.py", RAIZ / "nube" / "app.html", RAIZ / "app.py"]
    for f in servido:
        t = f.read_text(encoding="utf-8")
        for x in PERSONAL:
            assert x not in t, (f.name, x)


def test_una_compu_nueva_no_recibe_los_datos_de_alex(tmp_path):
    """vincular.py crea config.json sin config_version; al arrancar, la migración le escribía a esa compu el nombre,
    la matrícula y la nube de Alex."""
    import json
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    inicio = app.index("def _migrar_config():")
    fin = app.index("\n_migrar_config()", inicio)
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"segunda_compu": True}), encoding="utf-8")

    class Rutas:
        CONFIG = cfg
    espacio = {"json": json, "rutas": Rutas}
    exec(app[inicio:fin], espacio)
    espacio["_migrar_config"]()
    nuevo = json.loads(cfg.read_text(encoding="utf-8"))
    assert nuevo["config_version"] == 11
    for clave in ("usuario", "sobre_mi", "escuela", "negocio", "nube", "estilo_tareas", "ciudad"):
        assert clave not in nuevo, clave
