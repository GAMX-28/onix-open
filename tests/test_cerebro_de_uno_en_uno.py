"""El cerebro contesta una orden a la vez: dos respuestas ya no se revuelven en la misma burbuja.

Caso real (3 dic 2026): mientras un encargo largo seguía contestando llegaron «ábrelo» y «¿cómo vas?». Las dos
órdenes leían del mismo cliente de Claude, cada una se quedaba con pedazos de la otra y en la isla salía el texto
mezclado letra por letra."""
import asyncio

from nucleo import jarvis as J


def test_dos_ordenes_al_cerebro_no_se_enciman():
    j = J.Jarvis.__new__(J.Jarvis)
    pasos = []

    async def una_vez(texto, al_trozo, al_frase):
        pasos.append(("empieza", texto))
        for letra in texto:                              # contesta letra por letra, soltando el turno en cada una
            al_trozo(letra)
            await asyncio.sleep(0)
        pasos.append(("acaba", texto))
        return texto.upper()
    j._preguntar_una_vez = una_vez
    vivo = []

    async def correr():
        return await asyncio.gather(j._preguntar("hazme un video", vivo.append, lambda f: None),
                                    j._preguntar("como vas", vivo.append, lambda f: None))
    assert asyncio.run(correr()) == ["HAZME UN VIDEO", "COMO VAS"]
    assert pasos == [("empieza", "hazme un video"), ("acaba", "hazme un video"),
                     ("empieza", "como vas"), ("acaba", "como vas")]
    assert "".join(vivo) == "hazme un videocomo vas"     # antes: las letras de las dos, intercaladas
    assert j.ocupado is False


def test_si_la_primera_truena_la_segunda_si_pasa():
    j = J.Jarvis.__new__(J.Jarvis)
    j.cancelado = False
    n = [0]

    async def una_vez(texto, al_trozo, al_frase):
        n[0] += 1
        if texto == "mala":
            j.cancelado = True                           # como si la hubieras parado: no se reintenta
            raise RuntimeError("se cayó")
        return "bien"
    j._preguntar_una_vez = una_vez

    async def correr():
        return await asyncio.gather(j._preguntar("mala", lambda t: None, lambda f: None),
                                    j._preguntar("buena", lambda t: None, lambda f: None))
    assert asyncio.run(correr()) == ["", "bien"] and n[0] == 2
