"""La transcripción va en el idioma en que se habló (español, inglés o alemán) y el resumen en español."""
import numpy as np

from nucleo import grabadora as G
from nucleo import notas as NT
from nucleo import pulir as PU


class Modelo:
    """Whisper de mentira: cada ventana «oye» lo que le toque de la lista."""
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), 0

    def detect_language(self, audio=None, **k):
        r = self.respuestas[min(self.llamadas, len(self.respuestas) - 1)]
        self.llamadas += 1
        if isinstance(r, Exception):
            raise r
        return max(r, key=r.get), max(r.values()), list(r.items())


def audio(seg):
    return np.zeros(seg * G.TASA, np.float32)


def test_gana_el_idioma_mas_votado_y_no_solo_el_arranque():
    m = Modelo([{"es": 0.7, "en": 0.3}, {"en": 0.9, "es": 0.1}, {"en": 0.8, "es": 0.2}, {"en": 0.9}, {"en": 0.9}])
    assert G.detectar_idioma(m, audio(600)) == "en"          # saludó en español, la clase fue en inglés
    assert m.llamadas == 5


def test_solo_escoge_entre_los_permitidos():
    m = Modelo([{"nl": 0.6, "de": 0.4}])                      # Whisper confunde alemán con holandés
    assert G.detectar_idioma(m, audio(40)) == "de"
    assert G.detectar_idioma(Modelo([{"ja": 1.0}]), audio(40)) == "es"       # nada permitido: español
    assert G.detectar_idioma(Modelo([RuntimeError("x")]), audio(40)) == "es"  # si Whisper falla, no truena
    assert G.detectar_idioma(Modelo([{"en": 1.0}]), audio(1)) == "es"         # muy corto para saber


def test_fijo_en_ajustes_no_detecta_y_automatico_se_acuerda(tmp_path):
    m = Modelo([{"de": 1.0}])
    assert G.idioma_de({"idioma_grabaciones": "en"}, m, audio(60), tmp_path) == "en" and m.llamadas == 0
    assert G.idioma_de({}, m, audio(60), tmp_path) == "de"                    # ya no va forzado a español
    hechas = m.llamadas
    m.respuestas = [{"es": 1.0}]
    assert G.idioma_de({"idioma_grabaciones": "auto"}, m, audio(60), tmp_path) == "de"   # al seguir tras un reinicio
    assert m.llamadas == hechas


def test_se_transcribe_sin_traducir_y_el_resumen_va_en_espanol():
    import inspect
    fuente = inspect.getsource(G)
    assert 'language=idioma, task="transcribe"' in fuente
    assert 'cfg.get("idioma_grabaciones", "es")' not in fuente
    assert "nunca lo traduzcas" in PU.SISTEMA_PULIR
    for sistema in (G.SISTEMA_RESUMEN, NT.SISTEMA):
        assert "siempre en español" in sistema


def test_el_ajuste_acepta_los_tres_idiomas_y_automatico():
    from nucleo import ajustes_cel as AC
    fuente = open(AC.__file__, encoding="utf-8").read()
    assert '_uno_de("auto", "es", "en", "de")' in fuente
