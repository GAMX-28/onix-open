"""Usar la compu: lo que encontró la revisión independiente antes de la expo (30 nov 2026)."""
import asyncio
import os
import sys
import types

sys.path.insert(0, os.path.dirname(__file__))
from test_computadora import _preparar, _uso  # noqa: E402

from nucleo import computadora as CU  # noqa: E402
from nucleo import control_pc as CP  # noqa: E402


def test_cancelado_mientras_espera_a_la_api_no_hace_lo_que_trajo(monkeypatch):
    _, hechas = _preparar(monkeypatch, [{"content": [_uso(1, "left_click", {"coordinate": [10, 20]})]}])
    vueltas = {"n": 0}

    def cancelado():                      # todavía no al empezar; ya sí cuando regresa la API
        vueltas["n"] += 1
        return vueltas["n"] > 1
    texto, _ = CU.hacer("algo", cancelado=cancelado)
    assert "dejé" in texto and hechas == []


def test_un_no_frena_lo_que_venia_en_la_misma_respuesta(monkeypatch):
    enviados, hechas = _preparar(monkeypatch, [
        {"content": [_uso(1, "pedir_permiso", {"que": "Mandar el correo"}, toolset=None),
                     _uso(2, "left_click", {"coordinate": [10, 20]})]},
        {"content": [{"type": "text", "text": "No lo mandé."}]}])
    texto, _ = CU.hacer("manda el correo", pedir_permiso=lambda q: False)
    assert hechas == [] and "No lo mandé" in texto
    resultados = enviados[-1]["messages"][-1]["content"]
    assert any("el usuario dijo que no" in str(r.get("content")) for r in resultados)


def test_el_mouse_apretado_se_suelta_al_terminar(monkeypatch):
    _preparar(monkeypatch, [{"content": [{"type": "text", "text": "Listo."}]}])
    sueltos = []
    monkeypatch.setattr(CP, "soltar_mouse", lambda: (sueltos.append(1), True)[1])
    CU.hacer("algo")
    assert sueltos == [1]


def test_soltar_mouse_en_mac(monkeypatch):
    monkeypatch.setattr(CP, "ES_MAC", True)
    botones = []
    monkeypatch.setattr(CP, "boton_mac", lambda abajo: (botones.append(abajo), CP._mac_abajo.update(izq=bool(abajo))))
    CP._mac_abajo["izq"] = True
    assert CP.soltar_mouse() is True and botones == [False] and CP._mac_abajo["izq"] is False
    assert CP.soltar_mouse() is False


def test_clic_de_en_medio_en_windows_es_de_en_medio(monkeypatch):
    clics = []
    monkeypatch.setattr(CU, "ES_MAC", False)
    monkeypatch.setattr(CU.time, "sleep", lambda s: None)
    monkeypatch.setattr(CP, "bloqueada", lambda: False)
    monkeypatch.setattr(CP, "de_imagen_a_pantalla", lambda x, y: (x, y))
    monkeypatch.setattr(CP, "_clic", lambda *a: clics.append(a))
    CU.hacer_accion("middle_click", {"coordinate": [5, 6]})
    assert clics and clics[0][2] == "medio"


def test_scroll_con_shift_en_mac_lleva_la_tecla(monkeypatch):
    ruedas = []
    monkeypatch.setattr(CU, "ES_MAC", True)
    monkeypatch.setattr(CU.time, "sleep", lambda s: None)
    monkeypatch.setattr(CP, "bloqueada", lambda: False)
    monkeypatch.setattr(CP, "_rueda", lambda c, mods=None: ruedas.append((c, mods)))
    r = CU.hacer_accion("scroll", {"scroll_direction": "down", "scroll_amount": 2, "text": "shift"})
    assert r[0]["text"] == "OK" and ruedas == [(-2, ["shift"])]
    monkeypatch.setattr(CU, "ES_MAC", False)
    r = CU.hacer_accion("scroll", {"scroll_direction": "down", "text": "shift"})
    assert "no está disponible" in r[0]["text"]


def test_usar_compu_viejo_se_para_si_lo_interrumpes():
    from nucleo import jarvis as J
    fuente = open(J.__file__, encoding="utf-8").read()
    assert "self._corte = getattr(self, \"_corte\", 0) + 1" in fuente
    i = fuente.index("mi_corte = getattr(self, \"_corte\", 0)")
    tramo = fuente[i:i + 1400]
    assert "return self.cancelado or getattr(self, \"_corte\", 0) != mi_corte" in tramo
    assert "self._larga_hasta = time.time() + 120" in tramo


def test_interrumpir_sube_el_corte_aunque_no_haya_pregunta():
    from nucleo import jarvis as J
    j = types.SimpleNamespace(ocupado=False, cliente=None, _corte=3)
    assert J.Jarvis.interrumpir(j) is False and j._corte == 4
