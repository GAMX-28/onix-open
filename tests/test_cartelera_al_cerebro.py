"""«busca la cartelera en cinepolis mitikah» caía en el atajo de Google (búsqueda corta) y solo abría la página de
resultados. Lo que quieres que te conteste (cartelera, horarios, menú) va al cerebro, que entra al sitio."""
from nucleo import cerebro as C


def _google(texto):
    r = C.rapido(texto)
    return bool(r) and any(a.get("tipo") == "google" for a in r)


def test_cartelera_y_horarios_no_van_a_google():
    for t in ("busca la cartelera en cinepolis mitikah", "busca la cartelera de cinemex", "busca horarios del cine",
              "busca qué películas hay", "busca el menú de la taquería"):
        assert not _google(t), t


def test_busqueda_corta_normal_sigue_en_google():
    assert _google("busca recetas de pozole")
