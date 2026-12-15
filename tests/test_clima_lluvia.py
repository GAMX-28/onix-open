"""La lluvia en la carátula del clima del Pin dice cuándo, no un porcentaje suelto.

Caso real: a las 8 de la mañana decía «Lluvia 100%» y no llovía. Era la probabilidad más alta de todo el día."""
from datetime import datetime

from nucleo import clima as CL

AHORA = datetime(2026, 11, 23, 8, 0)


def datos(probs, codigo=3, manana=None):
    horas = [f"2026-11-23T{h:02d}:00" for h in range(24)] + [f"2026-11-24T{h:02d}:00" for h in range(24)]
    return {"current": {"weather_code": codigo},
            "daily": {"time": ["2026-11-23", "2026-11-24"]},
            "hourly": {"time": horas, "precipitation_probability": list(probs) + list(manana or [0] * 24)}}


def test_la_lluvia_que_ya_paso_no_cuenta():
    d = datos([100] * 6 + [0] * 18)                      # llovió de madrugada, el resto del día seco
    assert CL.texto_lluvia(d, 0, AHORA) == ""


def test_dice_desde_que_hora():
    d = datos([0] * 16 + [80] * 8)
    assert CL.texto_lluvia(d, 0, AHORA) == "Lluvia desde las 4 pm"
    assert CL.texto_lluvia(datos([0] * 13 + [90] * 11), 0, AHORA) == "Lluvia desde la 1 pm"


def test_si_es_en_esta_hora_no_afirma_que_llueve():
    assert CL.texto_lluvia(datos([0] * 8 + [100] * 16), 0, AHORA) == "Puede llover ahorita"


def test_si_esta_lloviendo_lo_dice():
    assert CL.texto_lluvia(datos([0] * 24, codigo=63), 0, AHORA) == "Lloviendo"


def test_poca_probabilidad():
    assert CL.texto_lluvia(datos([0] * 12 + [40] * 12), 0, AHORA) == "Tal vez llueva, 40%"
    assert CL.texto_lluvia(datos([0] * 12 + [20] * 12), 0, AHORA) == ""


def test_manana_cuenta_todo_el_dia():
    d = datos([0] * 24, manana=[0] * 5 + [70] * 19)
    assert CL.texto_lluvia(d, 1, AHORA) == "Lluvia desde las 5 am"


def test_lluvia_por_hora():
    d = datos([0] * 16 + [60, 80] + [0] * 6)
    assert CL.lluvia_por_hora(d, 0, AHORA) == "4 pm 60%, 5 pm 80%"
    assert CL.lluvia_por_hora(datos([0] * 24), 0, AHORA) == ""


def test_la_caratula_pinta_la_frase():
    from nucleo import pin_pantallas as PP
    a = PP.clima(240, "Ciudad", 18, 3, 26, 12, 100, "nublado", lluvia_txt="")
    b = PP.clima(240, "Ciudad", 18, 3, 26, 12, 100, "nublado", lluvia_txt="Lluvia desde las 4 pm")
    assert a[0].tobytes() != b[0].tobytes()                    # con frase vacía no pinta nada de lluvia, aunque el día marque 100
