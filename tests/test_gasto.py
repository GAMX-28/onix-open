"""Límite de gasto: un clic en «Pagar» siempre pregunta y, arriba del límite, el «sí» solo vale desde la app del cel
(no la isla, el Pin ni la voz). Y lo que hace el agente con efecto afuera llega a la Actividad."""
import sys
import threading
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402
from nucleo import gasto as G  # noqa: E402


class _Nav:
    url = "https://www.tienda.mx/checkout"
    elementos = {1: {"txt": "Realizar pedido"}, 2: {"txt": "Ver carrito"}, 3: {"txt": "Pay now"}}


def test_es_pago():
    n = _Nav()
    assert G.es_pago({"accion": "clic", "n": 1}, n)
    assert G.es_pago({"accion": "clic", "n": 3}, n)
    assert not G.es_pago({"accion": "clic", "n": 2}, n)
    assert G.es_pago({"accion": "clic_texto", "texto": "Finalizar compra"}, n)
    assert not G.es_pago({"accion": "clic_texto", "texto": "Agregar al carrito"}, n)
    assert not G.es_pago({"accion": "ver"}, n)
    assert not G.es_pago({"accion": "clic", "n": "x"}, n)


def test_limite():
    assert G.solo_desde_el_cel({}, 100)                                      # sin límite: siempre desde el cel
    cfg = {"compras": {"aprobar_cel_desde": 500}}
    assert not G.solo_desde_el_cel(cfg, 200)
    assert G.solo_desde_el_cel(cfg, 800)
    assert G.solo_desde_el_cel(cfg, None)                                    # sin monto: desde el cel


def _cerebro_falso():
    yo = types.SimpleNamespace(permiso_evento={}, permiso_respuesta={}, _permiso_solo_cel={7}, cel=None, _cc_isla={})
    yo.permiso_evento[7] = threading.Event()
    return yo


def test_si_desde_la_isla_no_vale():
    yo = _cerebro_falso()
    responder = app.Cerebro.responder_permiso
    assert responder(yo, 7, True) is False                                   # la isla
    assert responder(yo, 7, True, canal="voz") is False                      # la voz o el Pin
    assert not yo.permiso_evento[7].is_set()
    assert responder(yo, 7, True, canal="cel") is True                       # la app del cel
    assert yo.permiso_respuesta[7] is True


def test_no_desde_la_isla_si_vale():
    yo = _cerebro_falso()
    assert app.Cerebro.responder_permiso(yo, 7, False) is True
    assert yo.permiso_respuesta[7] is False


def test_tipos_de_actividad():
    assert G.tipo_de("correo_mandar", {}) == "correo"
    assert G.tipo_de("compra", {"accion": "lista"}) == "compra"
    assert G.tipo_de("compra", {"accion": "estado"}) is None
    assert G.tipo_de("clima", {}) is None
