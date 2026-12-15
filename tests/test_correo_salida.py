"""Los correos de Ónix salen de hola@onixpin.com: nunca de un Gmail personal (llegaba «de Alex Rivera»)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
import correo_salida as CS  # noqa: E402


def test_gmail_personal_no_se_usa(monkeypatch):
    llamado = []
    monkeypatch.setattr(CS.smtplib, "SMTP_SSL", lambda *a, **k: llamado.append(1))
    cfg = {"usuario": "alguien@gmail.com", "clave": "x"}  # secreto-ok (de prueba)
    assert CS.remitente(cfg) == ("Ónix <alguien@gmail.com>", False)
    assert CS.mandar(cfg, "a@b.com", "Aviso", "hola") is False
    assert not llamado


def test_resend_sale_de_hola(monkeypatch):
    visto = {}

    class R:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def abrir(req, timeout=0):
        visto["url"], visto["datos"], visto["h"] = req.full_url, json.loads(req.data), dict(req.header_items())
        return R()
    monkeypatch.setattr(CS.urllib.request, "urlopen", abrir)
    cfg = {"proveedor": "resend", "clave": "re_prueba"}  # secreto-ok (de prueba)
    assert CS.mandar(cfg, "cliente@x.com", "Nueva llave\r\nBcc: otro@x.com", "texto") is True
    assert visto["url"] == "https://api.resend.com/emails"
    assert visto["datos"]["from"] == "Ónix <hola@onixpin.com>"
    assert visto["datos"]["to"] == ["cliente@x.com"]
    assert "\n" not in visto["datos"]["subject"]          # sin cabeceras inyectadas


def test_smtp_del_dominio_si(monkeypatch):
    enviados = []

    class S:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, m): enviados.append(m)
    monkeypatch.setattr(CS.smtplib, "SMTP", S)
    cfg = {"servidor": "smtp-relay.brevo.com", "puerto": 587, "usuario": "u", "clave": "c",  # secreto-ok (de prueba)
           "de": "Ónix <hola@onixpin.com>"}
    assert CS.mandar(cfg, "a@b.com", "Aviso", "hola") is True
    assert "hola@onixpin.com" in enviados[0]["From"]


def test_codigo_sin_sangria_y_en_html():
    texto, html = CS.con_codigo("Tu código para entrar a Ónix es:", "568620", "Vence en 5 minutos.\n\nSi no fuiste tú, cambia tu contraseña.")
    assert "\n568620\n" in texto and "    568620" not in texto
    assert ">568620</p>" in html and "&lt;" not in html.split("568620")[0][-50:]


def test_codigo_bonito_pero_como_texto():
    """El HTML trae el logo (PNG en https://onixpin.com/web/, con tamaño y alt), sin la foto del Pin, modo oscuro y el
    código como texto que se puede copiar; nunca como imagen."""
    _, html = CS.con_codigo("Tu código para entrar a Ónix es:", "568620", "Vence en 5 minutos.")
    assert 'src="https://onixpin.com/web/correo-logo.png" width="44" height="44" alt="Ónix"' in html
    assert "correo-portada" not in html                                      # el código va solo, sin la foto
    assert "f5f1ff" not in html and "1e1a2b" not in html                      # ni la caja lila de antes
    assert "data:" not in html and ".svg" not in html                         # Gmail no enseña ni data: ni SVG
    assert '<meta name="color-scheme" content="light dark">' in html and "prefers-color-scheme:dark" in html
    assert html.count("568620") == 2                                         # en la vista previa y en la caja
    assert "<img" not in html.split(">568620</p>")[0].rsplit("<p", 1)[-1]    # el código es texto, no imagen
    assert "hola@onixpin.com" in html and "Nadie de Ónix te va a pedir este código" in html
    for prohibido in ("Querétaro", "gmail.com", "@alex", "+52"):
        assert prohibido not in html


def test_codigo_escapa_lo_que_viene_de_fuera():
    texto, html = CS.con_codigo("Hola <b>Ana</b>, tu código es:", "12a34<5>6", "Vence <script>x</script>")
    assert "<b>Ana" not in html and "&lt;b&gt;Ana" in html and "<script>x" not in html
    assert "\n123456\n" in texto and ">123456</p>" in html               # solo los dígitos


def test_marco_con_boton_y_ligas():
    texto, html = CS.con_marco("Ponte una contraseña nueva", "Hola Ana,\n\nSi no fuiste tú, entra a https://onixpin.com/cuenta.",
                               boton=("Poner contraseña nueva", "https://onixpin.com/restablecer?t=abc"),
                               por_que="Te llegó porque tienes cuenta.")
    assert texto.startswith("Hola Ana,\n\nSi no fuiste tú")
    assert "\nPoner contraseña nueva:\nhttps://onixpin.com/restablecer?t=abc\n" in texto   # el link solo, en su línea
    assert texto.rstrip().endswith("Ónix · hola@onixpin.com")
    assert '<a href="https://onixpin.com/restablecer?t=abc"' in html and ">Poner contraseña nueva</a>" in html
    assert '<a href="https://onixpin.com/cuenta" class="oc-liga"' in html     # sin el punto final
    assert "Ponte una contraseña&nbsp;nueva</h1>" in html and "Te llegó porque tienes cuenta." in html
    assert "correo-logo.png" in html and "correo-portada" not in html          # la foto solo si se pide


def test_marco_escapa_y_no_acepta_ligas_raras():
    _, html = CS.con_marco("<img src=x>", ["Llave «<script>alert(1)</script>»"],
                           boton=("Entrar", "javascript:alert(1)"), foto=True)
    assert "<img src=x" not in html and "&lt;img&nbsp;src=x&gt;</h1>" in html
    assert "<script>alert" not in html
    assert 'href="javascript:' not in html                                     # sin https no hay botón, solo texto
    assert "correo-portada.jpg" in html


def test_imagenes_del_correo_existen_y_se_sirven():
    """Las imágenes del correo viven en nube/web, que el portal sirve en /web/ (nombres sencillos, .png y .jpg)."""
    import re
    nube = Path(CS.__file__).resolve().parent
    fuente = (nube / "portal.py").read_text()
    assert '".png": "image/png"' in fuente and '".jpg": "image/jpeg"' in fuente
    for nombre, (ancho, alto) in {"correo-logo.png": (192, 192), "correo-portada.jpg": (1120, 480)}.items():
        datos = (nube / "web" / nombre).read_bytes()
        assert re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", nombre)
        assert 2000 < len(datos) < 60_000                                    # liviana para el correo
        if nombre.endswith(".png"):
            assert datos[:8] == b"\x89PNG\r\n\x1a\n"
            assert int.from_bytes(datos[16:20], "big") == ancho and int.from_bytes(datos[20:24], "big") == alto
        else:
            assert datos[:2] == b"\xff\xd8"
