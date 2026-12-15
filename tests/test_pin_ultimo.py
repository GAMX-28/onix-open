"""Carátula «Lo último» del Pin: lo último que contestó Ónix se puede volver a leer (su pantalla se quita sola)."""
import threading
import time
from collections import deque

from nucleo import pin as P


def puente():
    p = P.PuentePin.__new__(P.PuentePin)
    p.respuestas, p._listas, p._forzar = deque(maxlen=5), {}, set()
    p._candado_resp, p._ultima_resp = threading.Lock(), ("", 0)
    p.estado, p.lista_app, p.fuente_tarjetas = {}, None, None
    p.mostradas = []
    p.mostrar = lambda tipo, **k: p.mostradas.append((tipo, k))
    p._pregunta_nueva("¿qué tengo hoy?")
    return p


def test_esta_en_las_caratulas_y_sale_prendida_aunque_ya_hayas_escogido():
    assert "ultimo" in P.TARJETAS and "ultimo" in P.DEFECTO_TARJETAS and "ultimo" in P.NUEVAS
    orden, elegidas = P.orden_y_elegidas({"orden": ["hora", "clima"], "tarjetas": ["hora"], "conocidas": ["hora", "clima"]})
    assert "ultimo" in elegidas and orden.index("ultimo") == orden.index("hora") + 1
    _, elegidas = P.orden_y_elegidas({"orden": ["hora"], "tarjetas": ["hora"], "conocidas": list(P.TARJETAS)})
    assert "ultimo" not in elegidas                      # si ya la viste y la apagaste, se queda apagada


def test_sin_respuestas_no_sale():
    assert puente()._armar("ultimo") is None


def test_guarda_lo_que_contesta_y_lo_ensena_completo():
    p = puente()
    p._respuesta_en_pantalla("Tienes [Cálculo](https://x.mx/c) a las 11.\n\nFuentes: x.mx")
    assert [x[1] for x in p.respuestas] == ["Tienes Cálculo a las 11."]
    assert "ultimo" in p._forzar                         # la carátula se redibuja luego luego
    tipo, datos, resumen, dig = p._armar("ultimo")
    assert tipo == "texto" and datos == {"titulo": "Lo último", "texto": "Tienes Cálculo a las 11."} and dig is None
    assert "Cálculo" in resumen


def test_la_misma_respuesta_por_dos_caminos_se_guarda_una_vez():
    p = puente()
    p._respuesta_en_pantalla("Listo, ya quedó.")
    p._respuesta_en_pantalla("Listo, ya quedó.")
    assert len(p.respuestas) == 1


def test_se_guarda_aunque_otra_pantalla_la_tape():
    p = puente()
    p.estado["pantalla"] = {"hasta": time.time() + 60}
    p._t_pantalla_propia = time.time()
    p._respuesta_en_pantalla("Aquí está el clima.")
    assert not p.mostradas and [x[1] for x in p.respuestas] == ["Aquí está el clima."]


def test_solo_las_ultimas_cinco_y_la_mas_nueva_arriba():
    p = puente()
    for i in range(7):
        p.respuestas.append((time.time(), f"Respuesta número {i}", f"Pregunta número {i}"))
    r = p.app_de("ultimo")
    assert r["titulo"] == "Lo último" and len(r["items"]) == 5
    assert "Pregunta número 6" in r["items"][0] and "Pregunta número 2" in r["items"][4]
    assert all(len(x) <= 90 for x in r["items"])


def test_clic_en_un_renglon_la_ensena_completa():
    p = puente()
    larga = "Una respuesta larga. " * 30
    p.respuestas.append((time.time(), larga.strip(), "cuéntame algo"))
    p.app_de("ultimo")
    p.elegir("ultimo", 0)
    tipo, k = p.mostradas[-1]
    assert tipo == "texto" and k["texto"] == larga.strip() and k["titulo"] == ""
    assert len(p.respuestas) == 1                        # volver a leerla no cuenta como respuesta nueva


def test_se_guarda_aunque_solo_lo_diga_con_voz_y_por_frases():
    p = puente()
    p._recordar_respuesta("Hola, muy bien.")
    p._recordar_respuesta("¿Y tú cómo estás?")
    p._recordar_respuesta("Hola, muy bien.")                # repetida: no se duplica
    assert [x[1] for x in p.respuestas] == ["Hola, muy bien. ¿Y tú cómo estás?"]
    p._recordar_respuesta("Hola,  muy bien. ¿Y tú cómo estás? [[orden:abc]]")   # llega completa al final
    assert len(p.respuestas) == 1 and "[[" not in p.respuestas[0][1]


def test_una_entrada_por_pregunta_aunque_sean_seguidas():
    p = puente()
    p._recordar_respuesta("Tienes Cálculo a las 11.")
    p._pregunta_nueva("¿y mañana?")
    p._recordar_respuesta("Mañana no tienes clases.")
    assert [(x[2], x[1]) for x in p.respuestas] == [("¿qué tengo hoy?", "Tienes Cálculo a las 11."),
                                                    ("¿y mañana?", "Mañana no tienes clases.")]


def test_lo_que_dice_sin_que_le_pregunten_no_se_guarda():
    p = puente()
    p._turno = None
    p._recordar_respuesta("Tu grabación: listo el resumen.")
    assert not p.respuestas
    p._pregunta_nueva("hola")
    p._turno["t"] -= 200                                   # la pregunta fue hace rato: esto ya no es su respuesta
    p._recordar_respuesta("Se acabó tu timer.")
    assert not p.respuestas
