"""Inicio y Proyectos no se congelan por una compu que no contesta (5.92).

Caso real (1 dic 2026, log de la nube): «Proyectos en Alex's MacBook Air: TimeoutError», «Puente lento: POST
/cel/proyectos en 20288 ms», «Puente lento: POST /cel/inicio en 18067 ms». La nube le preguntaba a cada compu en
fila: Proyectos con 20 s de espera a cada una; Inicio 12 s a la que atiende y luego, aparte, a las demás. Una compu
dormida (o que despertó un rato y se volvió a dormir) congelaba la app."""
import threading
import time
import types

import pytest

from nucleo import pin as PN

TOPE = 0.3


@pytest.fixture
def puente(monkeypatch):
    monkeypatch.setenv("ONIX_NUBE", "1")
    monkeypatch.setattr(PN, "ESPERA_COMPUS_S", TOPE, raising=False)
    monkeypatch.setattr(PN, "ESPERA_OTRAS_S", TOPE, raising=False)
    P = PN.PuentePin.__new__(PN.PuentePin)
    P.cerebro = types.SimpleNamespace()
    P.puerto, P.token = 8766, ""
    suelta = threading.Event()
    yield P, suelta
    suelta.set()                                          # las que se quedaron «colgadas» terminan ya


def _compus(suelta, dormidas, contesta, respeta_espera=True):
    """_a_la_pc de mentiras: las IPs dormidas no contestan. respeta_espera=False: ni siquiera respeta su tiempo límite
    (un DNS o un túnel colgado), así que solo el tope de la nube la corta. Hasta 3 s, para que nada se cuelgue."""
    pedidos = []

    def a_la_pc(ip, metodo, ruta, datos=None, espera=12):
        pedidos.append((ip, ruta, espera))
        if ip in dormidas:
            suelta.wait(min(espera, 3) if respeta_espera else 3)
            raise TimeoutError("timed out")
        return contesta(ip, ruta)
    return a_la_pc, pedidos


def test_proyectos_no_espera_a_la_compu_dormida(puente):
    P, suelta = puente
    P._compus_de_trabajo = lambda: [("mac", "Mac mini", "100.64.0.7"), ("air", "Alex's MacBook Air", "100.64.0.8")]
    P._a_la_pc, pedidos = _compus(suelta, {"100.64.0.8"}, lambda ip, ruta: {
        "proyectos": [{"id": "p1", "nombre": "Boda", "t": 5}], "herramientas": {"ffmpeg": True}}, respeta_espera=False)
    t0 = time.monotonic()
    r = P.proyectos({"accion": "lista"})
    tardo = time.monotonic() - t0
    assert tardo < TOPE + 1.0, tardo                      # antes: lo que tardara la dormida (en la vida real, 20 s)
    assert [p["id"] for p in r["proyectos"]] == ["p1"] and r["proyectos"][0]["compu"] == "mac"
    assert r["sin"] == ["Alex's MacBook Air"]             # la que no contestó sale aparte
    assert sorted(ip for ip, _, _ in pedidos) == ["100.64.0.7", "100.64.0.8"]
    assert all(e <= TOPE for _, _, e in pedidos)          # y a cada una con el tope corto, no 20 s


def test_inicio_no_espera_a_las_compus_dormidas(puente):
    P, suelta = puente
    # la que atiende (la MacBook) se acaba de dormir y la nube todavía la ve en línea; la PC de relevo, igual
    P._pc_por_tailscale = lambda: "100.64.0.8"
    P._compus = lambda: [{"id": "pc", "compu_id": "air", "nombre": "MacBook Air", "ip": "100.64.0.8"},
                         {"id": "mini", "compu_id": "mini", "nombre": "Mac mini", "ip": "100.64.0.7"},
                         {"id": "pcw", "compu_id": "pcw", "nombre": "PC", "ip": "100.64.0.9"}]
    P._a_la_pc, pedidos = _compus(suelta, {"100.64.0.8", "100.64.0.9"}, lambda ip, ruta: {
        "avisos": [{"id": 7, "texto": "Tu render terminó", "t": 1}], "permisos": []})
    t0 = time.monotonic()
    r = P.inicio({})
    tardo = time.monotonic() - t0
    assert tardo < TOPE + 1.0, tardo                      # antes: 12 s a la que atiende y luego 4 s a las demás
    assert r["pc"] is False                               # la que atiende no contestó: lo de la nube
    assert [a["id"] for a in r["avisos"]] == ["mini~7"]   # y lo de la Mac mini sí llega
    assert [e for ip, _, e in pedidos if ip == "100.64.0.8"] == [TOPE]


def test_una_accion_en_inicio_conserva_su_espera(puente):
    """Permitir un permiso o poner un timer sigue esperando 12 s a la compu que atiende: si se cortara antes, la nube
    lo haría por su lado."""
    P, suelta = puente
    P._pc_por_tailscale = lambda: "100.64.0.7"
    P._compus = lambda: [{"id": "pc", "compu_id": "mini", "nombre": "Mac mini", "ip": "100.64.0.7"}]
    P._a_la_pc, pedidos = _compus(suelta, set(), lambda ip, ruta: {"ok": True, "texto": "Permitido", "pc": True})
    r = P.inicio({"accion": "permiso", "id": 3, "ok": True})
    assert r["texto"] == "Permitido"
    assert pedidos == [("100.64.0.7", "/cel/inicio", 12)]
