"""Un «sí» (o «no», «va», «dale») ya no desaparece: queda en la plática con lo que Ónix contestó, en la isla sale
«Escuché: sí» con la respuesta, y si un recordatorio te preguntó algo, tu «sí» contesta eso.

Antes: escrito en la isla sin nada pendiente no salía nada (ni respuesta), el «sí» que contestaba un permiso no
quedaba en la plática de ninguna compu, y el «sí» a «¿ya cumpliste con «tomarte la pastilla»?» salía «No tenía nada
esperando tu respuesta» (le pasó a Alex el 27 de noviembre a las 7:10)."""
import os
import sys
import threading
import time
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402

from nucleo import platica as PL  # noqa: E402


def _cerebro(tmp_path):
    PL.ARCHIVO = tmp_path / "platica.jsonl"
    c = app.Cerebro.__new__(app.Cerebro)
    c.puente, c.voz, c.oido, c.pin, c.cel, c.jarvis = MagicMock(), None, None, None, None, None
    c.sonando, c._ultimo_sonado, c.agenda = None, None, MagicMock()
    c.permiso_evento, c.permiso_respuesta, c._permiso_abierto = {}, {}, None
    c.estados = []
    c.estado = lambda *a, **k: c.estados.append(a)
    c.procesadas = []
    c._procesar = lambda texto, origen: c.procesadas.append((texto, origen))
    c.cancelar, c.ocupado = threading.Event(), threading.Lock()
    return c


def _platica():
    return [(x["quien"], x["texto"]) for x in PL._leer()]


def _oidos(c):
    return [k.kwargs.get("texto") for k in c.puente.enviar.call_args_list if k.kwargs.get("tipo") == "oido"]


def _esperar(cond, s=2.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.02)
    return cond()


def test_si_escrito_en_la_isla_sin_nada_pendiente_se_ve_y_queda(tmp_path):
    c = _cerebro(tmp_path)
    c.a_la_orden("si", "teclado")
    respuesta = "No tenía nada esperando tu respuesta, así que no hice nada. Dime qué quieres."
    assert ("feliz", respuesta) in c.estados            # antes: nada en la isla
    assert _oidos(c) == ["si"]                          # «Escuché: si»
    assert _platica() == [("tú", "si"), ("Ónix", respuesta)]
    assert c.procesadas == []                           # y sigue sin repetir lo último


def test_si_que_contesta_un_permiso_queda_en_la_platica(tmp_path):
    c = _cerebro(tmp_path)
    contestados = []
    c.responder_permiso = lambda pid, ok, canal=None: contestados.append((pid, ok, canal))
    c.permiso_evento = {5: threading.Event()}
    c._permiso_abierto = (5, "Apago la compu", None)
    c.a_la_orden("Sí", "teclado")
    assert contestados == [(5, True, "teclado")]        # el permiso se contesta como siempre
    assert _platica() == [("tú", "Sí")]                 # y tu «sí» ya no desaparece
    assert _oidos(c) == ["Sí"]


def test_si_desde_el_cel_con_permiso_pendiente_queda_en_la_platica(tmp_path):
    c = _cerebro(tmp_path)
    c.responder_permiso = lambda pid, ok, canal=None: None
    c.permiso_evento = {7: threading.Event()}
    c._permiso_abierto = (7, "Le mando el mensaje a Juan", None)
    r = c.orden_del_cel("dale", desde="app", progreso=True)
    assert r == "Va."
    assert _platica() == [("tú", "dale")]


def test_si_a_un_recordatorio_que_pregunta_va_a_claude_con_contexto(tmp_path, monkeypatch):
    c = _cerebro(tmp_path)
    monkeypatch.setattr(app, "segundos_sin_usar_pc", lambda: 5)
    texto = "¿ya cumpliste con «tomarte la pastilla»? Si apagaste la alarma sin hacerlo, es ahorita"
    c._sono({"id": "r1", "tipo": "recordatorio", "texto": texto, "cuando": time.time(), "origen": "seguimiento"})
    assert _platica() == [("Ónix", "Oye, " + texto)]   # lo que te preguntó queda en la plática
    assert c._contestar_permiso("sí", "teclado") is None    # ya no es «No tenía nada esperando tu respuesta»
    c.a_la_orden("sí", "teclado")
    assert _esperar(lambda: c.procesadas == [("sí", "teclado")])   # se atiende como orden (_procesar lo anota)
    nota = c._nota_aviso("sí")
    assert "tomarte la pastilla" in nota and "no repitas" in nota   # Claude sabe qué contesta ese «sí»
    assert c._nota_aviso("sí") == ""                    # una sola vez


def test_la_nota_del_recordatorio_no_se_pega_a_otra_cosa(tmp_path, monkeypatch):
    c = _cerebro(tmp_path)
    monkeypatch.setattr(app, "segundos_sin_usar_pc", lambda: 5)
    c._sono({"id": "r2", "tipo": "recordatorio", "texto": "¿ya llamaste a tu mamá?", "cuando": time.time(),
             "origen": "voz"})
    assert c._nota_aviso("pon música") == ""            # no es un sí / no
    PL.agregar("Ónix", "Ya suena Coldplay")             # después ya platicaron de otra cosa
    assert c._nota_aviso("sí") == ""


def test_si_por_voz_a_una_pregunta_no_es_ruido(tmp_path):
    c = _cerebro(tmp_path)
    assert not c._contesta_pregunta("sí")               # sin pregunta: el filtro de ruido sigue igual
    PL.agregar("Ónix", "¿Le marco a Juan?")
    assert c._contesta_pregunta("Sí.") and c._contesta_pregunta("no") and c._contesta_pregunta("va")
    assert not c._contesta_pregunta("pon música")
