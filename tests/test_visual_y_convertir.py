"""Ónix enseña y convierte (5.02): explicación dibujada, gráfica con datos exactos y videos con ffmpeg."""
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from nucleo import convertir as CV
from nucleo import visual as VI

RAIZ = Path(__file__).resolve().parent.parent
JARVIS = (RAIZ / "nucleo" / "jarvis.py").read_text(encoding="utf-8")


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(VI.A, "carpeta_onix", lambda *a: tmp_path)
    return tmp_path


# ------------------------------------------------------------------ visual
def test_visual_va_en_un_marco_cerrado_y_sin_red(carpeta):
    ruta = VI.visual("Cómo funciona <esto>", '<p>Hola</p><script>fetch("https://x.example")</script>')
    doc = ruta.read_text(encoding="utf-8")
    assert ruta.parent == carpeta and ruta.suffix == ".html"
    assert "default-src 'none'" in doc and "connect-src" not in doc
    assert 'sandbox="allow-scripts"' in doc and "allow-same-origin" not in doc and "allow-top-navigation" not in doc
    assert "allow-popups" not in doc
    assert "Cómo funciona &lt;esto&gt;" in doc
    assert doc.count("<script>fetch(") == 0            # lo de Claude solo vive escapado dentro del marco
    assert "&lt;script&gt;fetch(" in doc


def test_limpiar_quita_lo_que_carga_o_brinca():
    sucio = ('<!doctype html><html><head><title>x</title><meta http-equiv="refresh" content="0;url=https://m.example">'
             '<link rel="stylesheet" href="https://m.example/a.css"><base href="https://m.example/"></head><body>'
             '<iframe src="https://m.example"></iframe><form action="https://m.example"><input></form>'
             '<img src="https://m.example/a.png"><a href="//m.example/x">a</a><p>queda</p></body></html>')
    limpio = VI.limpiar(sucio)
    for malo in ("<meta", "<link", "<base", "<iframe", "<form", "<html", "<body", "<title", "m.example"):
        assert malo not in limpio
    assert "<p>queda</p>" in limpio and 'href="#"' in limpio


def test_visual_vacio_no_se_guarda(carpeta):
    with pytest.raises(ValueError):
        VI.visual("Nada", "  <p> </p> ")
    assert not list(carpeta.iterdir())


# ------------------------------------------------------------------ gráfica
def test_grafica_con_los_numeros_exactos(carpeta):
    ruta = VI.grafica("Gastos <mes>", "barras", ["Jul", "Ago"],
                      [{"nombre": "Comida", "valores": [4200, "4,650.50"]}, {"nombre": "Uber", "valores": ["$1,200", 900]}],
                      "pesos", "Agosto <subió>")
    doc = ruta.read_text(encoding="utf-8")
    assert "4,650.5" in doc and "1,200" in doc and "Ago: Comida 4,650.5 pesos, Uber 900 pesos" in doc
    assert "Agosto &lt;subió&gt;" in doc and "Gastos &lt;mes&gt;" in doc
    assert doc.count("<rect x=") == 4 and 'class="leyenda"' in doc and "<table>" in doc
    assert "sandbox" not in doc                            # la gráfica la dibuja Ónix, no va en marco


def test_grafica_de_lineas_y_negativos(carpeta):
    doc = VI.grafica("Saldo", "líneas", ["a", "b", "c"], [{"valores": [10, -5, 20]}]).read_text(encoding="utf-8")
    assert "<polyline" in doc and "-5" in doc and 'class="leyenda"' not in doc


def test_grafica_dice_claro_que_falta():
    with pytest.raises(ValueError, match="2 valores y hay 3 etiquetas"):
        VI.preparar(["a", "b", "c"], [{"nombre": "X", "valores": [1, 2]}])
    with pytest.raises(ValueError, match="no es número"):
        VI.preparar(["a"], [{"nombre": "X", "valores": ["muchos"]}])
    with pytest.raises(ValueError):
        VI.preparar([], [{"valores": []}])
    assert VI._num("1.234,5") == 1234.5 and VI._num("12,5") == 12.5 and VI._num("1,234") == 1234


# ------------------------------------------------------------------ convertir
def test_tiempos():
    assert CV.segundos("1:30") == 90 and CV.segundos("01:02:03") == 3723 and CV.segundos(45) == 45
    assert CV.segundos("1m30s") == 90 and CV.segundos("2 min") == 120 and CV.segundos("") is None
    with pytest.raises(ValueError):
        CV.segundos("al rato")


def test_comando_a_720_no_agranda_y_no_pisa(tmp_path):
    o = tmp_path / "Viaje.mov"
    o.write_bytes(b"x")
    d = CV.salida(o, "mp4", 720)
    assert d.name == "Viaje 720p.mp4"
    d.write_bytes(b"x")
    assert CV.salida(o, "mp4", 720).name == "Viaje 720p 2.mp4"
    c = CV.comando("ffmpeg", o, d, "mp4", 720)
    assert "scale=-2:'min(720,ih)'" in c and "libx264" in c and c[-1] == str(d) and "-nostdin" in c
    assert c[c.index("-i") + 1] == str(o)


def test_comando_audio_gif_y_recorte(tmp_path):
    o = tmp_path / "a.mp4"
    assert "-vn" in CV.comando("f", o, o.with_suffix(".mp3"), "mp3")
    g = CV.comando("f", o, o.with_suffix(".gif"), "gif", desde=5.0, hasta=10.0)
    assert g[g.index("-ss") + 1] == "5" and g[g.index("-t") + 1] == "5" and any("palettegen" in x for x in g)
    assert g.index("-ss") < g.index("-i")
    assert "-an" in CV.comando("f", o, o, "mp4", sin_audio=True)
    assert CV.salida(o, "mp4", None, True, True, True).name == "a ligero sin audio recorte.mp4"


def test_convertir_de_punta_a_punta_sin_ffmpeg_real(tmp_path, monkeypatch):
    o = tmp_path / "Clase.mp4"
    o.write_bytes(b"x" * 3_000_000)
    monkeypatch.setattr(CV, "ffmpeg", lambda: "/bin/ffmpeg")
    vistos = []

    def falso(args):
        vistos.append(args)
        Path(args[-1]).write_bytes(b"y" * 500_000)
        return SimpleNamespace(returncode=0, stderr="")
    ruta, frase = CV.convertir(o, "720p", "", correr=falso, medir=lambda e, r: 1080)
    assert ruta.name == "Clase 720p.mp4" and "junto al original" in frase and "2.9 MB" in frase
    assert o.read_bytes()[:1] == b"x"                       # el original no se toca

    igual, dicho = CV.convertir(o, "4k", "mov", correr=falso, medir=lambda e, r: 1080)
    assert igual.name == "Clase.mov" and "Ya venía en 1080p, no lo agrandé" in dicho

    def truena(args):
        Path(args[-1]).write_bytes(b"")
        return SimpleNamespace(returncode=1, stderr="aviso\nInvalid data found")
    with pytest.raises(ValueError, match="Invalid data found"):
        CV.convertir(o, "480", "webm", correr=truena)
    assert not (tmp_path / "Clase 480p.webm").exists()      # lo que quedó a medias se borra

    def lento(args):
        raise subprocess.TimeoutExpired(args, 1)
    with pytest.raises(ValueError, match="tardó demasiado"):
        CV.convertir(o, correr=lento)


def test_convertir_dice_claro_lo_que_no_se_puede(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="No encontré"):
        CV.convertir(tmp_path / "no.mp4")
    doc = tmp_path / "a.pdf"
    doc.write_bytes(b"x")
    with pytest.raises(ValueError, match="no es un video ni un audio"):
        CV.convertir(doc)
    v = tmp_path / "a.mp4"
    v.write_bytes(b"x")
    with pytest.raises(ValueError, match="calidad"):
        CV.convertir(v, "999")
    with pytest.raises(ValueError, match="No convierto"):
        CV.convertir(v, formato="exe")
    with pytest.raises(ValueError, match="antes que el principio"):
        CV.convertir(v, desde="2:00", hasta="1:00")
    a = tmp_path / "a.mp3"
    a.write_bytes(b"x")
    with pytest.raises(ValueError, match="puro audio"):
        CV.convertir(a, formato="mp4")
    monkeypatch.setattr(CV, "ffmpeg", lambda: None)
    with pytest.raises(ValueError, match="Falta ffmpeg"):
        CV.convertir(v)


# ------------------------------------------------------------------ en Ónix
def test_las_tres_herramientas_estan_puestas_en_todos_lados():
    from nucleo import permisos as PE
    from nucleo import progreso as PR
    fuente_pr = (RAIZ / "nucleo" / "progreso.py").read_text(encoding="utf-8")
    for h in ("mostrar_visual", "grafica", "convertir_video"):
        assert f'@tool("{h}"' in JARVIS and h in PE._ONIX_LIBRES and f'"{h}":' in fuente_pr
    assert "usar_compu, pc_y_nube, mostrar_visual, grafica, convertir_video]" in JARVIS
    assert PR is not None


# ------------------------------------------------------------------ diagrama acomodado por Ónix
DIAG = {"filas": [[{"id": "bat", "titulo": "Batería", "detalle": "Paquete de litio"},
                   {"id": "inv", "titulo": "Inversor", "detalle": "Corriente directa a alterna"},
                   {"id": "mot", "titulo": "Motor <b>", "detalle": "Gira las ruedas"}],
                  [{"id": "reg", "titulo": "Frenado regenerativo", "detalle": "Al frenar, el motor regresa energía a la batería"}]],
        "flechas": [{"de": "bat", "a": "inv", "texto": "energía"}, {"de": "inv", "a": "mot"},
                    {"de": "mot", "a": "reg", "punteada": True}, {"de": "reg", "a": "nadie"}]}


def test_diagrama_sin_cajas_encimadas_ni_texto_fuera():
    import re
    svg = VI.svg_diagrama(DIAG)
    cajas = [tuple(float(x) for x in m) for m in re.findall(
        r'<rect class="d-caja" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)]
    assert len(cajas) == 4
    for i, (x, y, w, h) in enumerate(cajas):
        assert x >= 0 and x + w <= VI.DIAG_ANCHO
        for (x2, y2, w2, h2) in cajas[i + 1:]:
            assert x + w + 40 <= x2 or x2 + w2 + 40 <= x or y + h + 40 <= y2 or y2 + h2 + 40 <= y    # con aire entre todas
    assert svg.count('class="d-fl') == 3 and svg.count('d-fl d-punt') == 1        # la flecha a una caja que no existe no sale
    assert "Motor &lt;b&gt;" in svg and "markerWidth=\"7\"" in svg           # puntas chicas, texto escapado
    largo = max(len(t) for t in re.findall(r'<text class="d-s"[^>]*>([^<]*)</text>', svg))
    assert largo <= 38                                                       # el detalle largo se partió en renglones


def test_visual_con_diagrama_y_sin_titulo_repetido(carpeta):
    ruta = VI.visual("Cómo funciona un Tesla", "<h2>Cómo funciona un Tesla (eléctrico)</h2><p>Entrada</p><!--diagrama--><ol><li>Uno</li></ol>", DIAG)
    doc = ruta.read_text(encoding="utf-8")
    assert doc.count("Cómo funciona un Tesla (eléctrico)") == 0 and "overflow-y:hidden" in doc
    adentro = doc.split('srcdoc="')[1]
    assert adentro.index("Entrada") < adentro.index("class=&quot;d-caja") < adentro.index("Uno")
    assert VI.sin_titulo_repetido("<h2>Otra cosa</h2><p>x</p>", "Tesla").startswith("<h2>")
    with pytest.raises(ValueError):
        VI.svg_diagrama({"filas": []})


def test_el_dibujo_y_la_grafica_solo_si_los_pide():
    """Un «explícame» o «cómo se hace» se contesta hablando: nada de abrir un diagrama por su cuenta."""
    assert "SOLO cuando lo pida con esas palabras" in JARVIS and "se contesta hablando, sin abrir nada" in JARVIS
    assert "NO abras un dibujo ni una gráfica por tu cuenta" in JARVIS
    assert "o cuando un tema se entienda mejor viéndolo" not in JARVIS
    assert "se entiende mejor viéndolo («explícame esta" not in JARVIS
    assert "SOLO cuando pida la gráfica con esas palabras" in JARVIS


def test_buscar_correo_con_acentos_va_en_utf8(monkeypatch):
    """«pidió invitación» tronaba en imaplib (ASCII) y Ónix contestaba con lo más reciente."""
    from nucleo import google as G

    class Falso:
        literal = None
        def list(self): return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/All Mail"']
        def select(self, *a, **k): return "OK", [b"1"]
        def search(self, charset, *crit):
            self.visto = (charset, crit, self.literal)
            return "OK", [b""]
        def logout(self): pass
    f = Falso()
    monkeypatch.setattr(G, "_por_app", lambda cfg: True)
    monkeypatch.setattr(G, "_imap", lambda cfg: (f, "yo@x.com"))
    assert G.buscar_correos({}, "from:hola@onixpin.com subject:invitación") == []
    assert f.visto == ("UTF-8", ("X-GM-RAW",), "from:hola@onixpin.com subject:invitación".encode("utf-8"))
    assert "from:hola@onixpin.com subject:invitación" in JARVIS
