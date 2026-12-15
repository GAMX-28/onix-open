"""«¿Qué mails tengo de Apple?» contestaba con los 3 sin leer más nuevos (28 nov 2026).

El cerebro (Haiku) usaba «correo», que solo cuenta los sin leer, porque la guía decía «Correo -> correo». Ahora la
guía y las descripciones mandan las preguntas por correos de alguien a correo_buscar, y la búsqueda prueba la palabra
sola si el from: no trae nada.
"""
from nucleo import google as G
from nucleo import jarvis as J


def test_la_guia_manda_correos_de_alguien_a_correo_buscar():
    assert "Correo -> correo;" not in J.SISTEMA
    i = J.SISTEMA.index("¿qué mails")
    tramo = J.SISTEMA[i - 300:i + 400]
    assert "correo_buscar" in tramo and "nunca correo" in tramo
    assert "nunca «tengo»" in J.SISTEMA


def test_la_descripcion_de_correo_dice_que_no_busca():
    fuente = open(J.__file__, encoding="utf-8").read()
    i = fuente.index('@tool("correo", ')
    assert "NO busca" in fuente[i:i + 300] and "correo_buscar" in fuente[i:i + 300]


def test_los_sin_leer_avisan_que_no_es_una_busqueda(monkeypatch):
    monkeypatch.setattr(G, "correos_sin_leer", lambda cfg, maximo=5: (47886, [
        {"de": "Rue La La", "asunto": "Ofertas"}, {"de": "Sandra", "asunto": "Hola"}, {"de": "Kipling", "asunto": "Bolsas"}]))
    texto = G.resumen_correo({})
    assert texto.startswith("Tienes 47,886 correos sin leer")
    assert "correo_buscar" in texto


def test_si_from_no_trae_nada_busca_la_palabra_sola(monkeypatch):
    pedidas = []

    def buscar(cfg, consulta, maximo=10):
        pedidas.append(consulta)
        if consulta == "apple":
            return [{"de": "Apple", "correo": "no_reply@email.apple.com", "para": "yo", "asunto": "Tu recibo",
                     "fecha": "Fri, 27 Nov 2026 10:00", "extracto": "Gracias por tu compra"}]
        return []

    monkeypatch.setattr(G, "buscar_correos", buscar)
    texto = G.resumen_busqueda({}, "from:apple")
    assert pedidas == ["from:apple", "apple"]
    assert "Encontré 1 correo con «apple»" in texto and "Tu recibo" in texto


def test_sin_from_no_repite_la_busqueda(monkeypatch):
    pedidas = []
    monkeypatch.setattr(G, "buscar_correos", lambda cfg, c, maximo=10: pedidas.append(c) or [])
    assert G.resumen_busqueda({}, "subject:recibo") == "No encontré correos con «subject:recibo»"
    assert pedidas == ["subject:recibo"]


def test_mas_amplia():
    assert G._mas_amplia("from:apple newer_than:30d") == "apple newer_than:30d"
    assert G._mas_amplia("to:profe@tec.mx") == "profe@tec.mx"
    assert G._mas_amplia("subject:recibo") is None
    assert G._mas_amplia("") is None


class _GmailAlReves:
    """IMAP falso que contesta el FETCH con el TEXT antes que las cabeceras, como lo puede mandar Gmail."""
    literal = None

    def __init__(self, al_reves=True):
        self.al_reves = al_reves

    def list(self): return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/All Mail"']
    def select(self, *a, **k): return "OK", [b"1"]
    def search(self, charset, *crit): return "OK", [b"7"]
    def logout(self): pass

    def fetch(self, i, que):
        cab = (b"From: Apple <no_reply@email.apple.com>\r\nTo: yo@x.com\r\nSubject: Tu recibo de Apple\r\n"
               b"Date: Fri, 27 Nov 2026 10:00:00 -0600\r\n\r\n")
        txt = b"Gracias por tu compra"
        partes = [(b"7 (BODY[HEADER.FIELDS (FROM TO SUBJECT DATE)] {%d}" % len(cab), cab),
                  (b" BODY[TEXT]<0> {%d}" % len(txt), txt), b")"]
        if self.al_reves:
            partes = [(b"7 (BODY[TEXT]<0> {%d}" % len(txt), txt),
                      (b" BODY[HEADER.FIELDS (FROM TO SUBJECT DATE)] {%d}" % len(cab), cab), b")"]
        return "OK", partes


def test_gmail_con_el_texto_primero_no_pierde_asunto_ni_fecha(monkeypatch):
    """«¿Qué correos tengo de Apple?» decía «(sin asunto)» () en todos: se leía el texto como si fueran las cabeceras
    (ensayo de la expo, 2 dic 2026)."""
    for al_reves in (True, False):
        f = _GmailAlReves(al_reves)
        monkeypatch.setattr(G, "_por_app", lambda cfg: True)
        monkeypatch.setattr(G, "_imap", lambda cfg, f=f: (f, "yo@x.com"))
        G._ULTIMOS_DE.clear()
        [c] = G.buscar_correos({}, "from:apple", 6)
        assert c["asunto"] == "Tu recibo de Apple" and c["correo"] == "no_reply@email.apple.com"
        assert c["fecha"].startswith("Fri, 27 Nov 2026") and c["extracto"] == "Gracias por tu compra"
        texto = G.resumen_de({}, "Apple")
        assert "«Tu recibo de Apple» (27 nov)" in texto and "sin asunto" not in texto


def test_sin_fecha_no_dice_parentesis_vacios(monkeypatch):
    monkeypatch.setattr(G, "correos_de", lambda cfg, quien, maximo=6: ("from:x", [
        {"asunto": "Hola", "fecha": ""}, {"asunto": "Otro", "fecha": "Fri, 27 Nov 2026 10:00:00 -0600"}]))
    texto = G.resumen_de({}, "x")
    assert "()" not in texto and "«Hola»" in texto and "«Otro» (27 nov)" in texto


def test_partes_del_fetch_sin_etiqueta_van_en_orden():
    assert G._partes_del_fetch([(b"7 (X {3}", b"cab"), (b" Y {3}", b"txt"), b")"]) == (b"cab", b"txt")
    assert G._partes_del_fetch([]) == (b"", b"")
