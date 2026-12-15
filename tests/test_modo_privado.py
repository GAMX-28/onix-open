"""Modo privado y sin filtros: piensa Venice (por la nube), ve la pantalla y contesta, no actúa y no guarda nada."""
import io
import json
import logging
import sys
import types
from pathlib import Path

import pytest

from nucleo import platica as PL
from nucleo import privado as PV

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def limpio():
    PV.poner_modo("onix")
    PV.olvidar()
    yield
    PV.poner_modo("onix")
    PV.olvidar()


def test_de_fabrica_es_onix_y_no_hace_nada():
    assert PV.modo() == "onix" and not PV.activo() and not PV.no_guardar()
    assert PV.preguntar("hola", {}) == ""


def test_contesta_y_ve_la_pantalla_cuando_la_pide():
    PV.poner_modo("privado")
    pedidos = []

    def pedir(cuerpo):
        pedidos.append(cuerpo)
        if len(pedidos) == 1:
            return {"mensaje": {"content": "", "tool_calls": [
                {"id": "t1", "type": "function", "function": {"name": "ver_pantalla", "arguments": "{}"}}]}}
        return {"mensaje": {"content": "Es un error de sintaxis en la línea 3.", "tool_calls": []}}

    r = PV.preguntar("qué es este error", {"usuario": "Alex"}, ver=lambda todas: "QUJD", pedir=pedir)
    assert r == "Es un error de sintaxis en la línea 3."
    assert pedidos[0]["modelo"] == "kimi-k2-6" and pedidos[0]["modo"] == "privado"
    assert [h["function"]["name"] for h in pedidos[0]["herramientas"]] == ["ver_pantalla"]   # nada que actúe
    foto = pedidos[1]["mensajes"][-1]["content"][1]["image_url"]["url"]
    assert foto == "data:image/jpeg;base64,QUJD"
    assert "No puedes actuar" in pedidos[0]["mensajes"][0]["content"]


def test_sin_filtros_usa_su_modelo_y_cambiar_de_modo_olvida():
    PV.poner_modo("sin_filtros")
    vistos = []
    PV.preguntar("hola", {}, pedir=lambda c: vistos.append(c) or {"mensaje": {"content": "qué onda"}})
    assert vistos[0]["modelo"] == "deepseek-v4-1-flash-uncensored"
    PV.preguntar("y tú", {}, pedir=lambda c: vistos.append(c) or {"mensaje": {"content": "bien"}})
    assert len(vistos[1]["mensajes"]) == 4                # sistema + lo de antes + esta
    PV.poner_modo("privado")
    PV.preguntar("hola", {}, pedir=lambda c: vistos.append(c) or {"mensaje": {"content": "hola"}})
    assert len(vistos[2]["mensajes"]) == 2                # al cambiar de modo empezó de cero


def test_no_guarda_en_la_bitacora(tmp_path, monkeypatch):
    monkeypatch.setattr(PL, "ARCHIVO", tmp_path / "platica.jsonl")
    PV.poner_modo("privado")
    PL.agregar("tú", "algo muy privado")
    assert not PL.ARCHIVO.exists()
    PV.poner_modo("onix")
    PL.agregar("tú", "algo normal")
    assert "algo normal" in PL.ARCHIVO.read_text(encoding="utf-8")


def test_el_log_no_lleva_lo_que_dijiste():
    salida = io.StringIO()
    h = logging.StreamHandler(salida)
    h.addFilter(PV.FiltroLog())
    lg = logging.getLogger("prueba-privado")
    lg.addHandler(h)
    lg.setLevel(logging.INFO)
    PV.poner_modo("privado")
    PV.anotar("mi contraseña del banco es tal")
    lg.info("Whisper 0.4 s: %s", "mi contraseña del banco es tal")
    lg.info("Otra línea normal")
    texto = salida.getvalue()
    assert "contraseña" not in texto and "línea sin su texto" in texto and "Otra línea normal" in texto


def test_la_nube_solo_deja_sus_modelos_y_no_manda_la_llave(monkeypatch):
    sys.path.insert(0, str(RAIZ / "nube"))
    monkeypatch.setenv("ONIX_VENICE_LLAVE", "llave-de-prueba")
    import importlib
    servidor = importlib.import_module("servidor")
    enviado = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(req, timeout=0):
        enviado["url"] = req.full_url
        enviado["datos"] = json.loads(req.data)
        enviado["auth"] = req.headers.get("Authorization")
        return Resp(json.dumps({"choices": [{"message": {"content": "hola", "tool_calls": None}}]}).encode())

    r, codigo = servidor.privado_venice({"modo": "privado", "mensajes": [{"role": "user", "content": "hola"}],
                                         "herramientas": [{"type": "function", "function": {"name": "ver_pantalla"}},
                                                          {"type": "function", "function": {"name": "mandar_correo"}}]},
                                        abrir=abrir)
    assert codigo == 200 and r["mensaje"]["content"] == "hola" and "llave" not in json.dumps(r)
    assert enviado["datos"]["model"] == "kimi-k2-6"
    assert [t["function"]["name"] for t in enviado["datos"]["tools"]] == ["ver_pantalla"]
    assert enviado["datos"]["venice_parameters"] == {"include_venice_system_prompt": False, "strip_thinking_response": True}
    assert servidor.privado_venice({"modo": "claude-opus", "mensajes": [{"role": "user", "content": "x"}]})[1] == 400
    monkeypatch.delenv("ONIX_VENICE_LLAVE")
    monkeypatch.setattr(servidor, "AQUI", Path("/no/existe"))
    assert servidor.privado_venice({"modo": "privado", "mensajes": [{"role": "user", "content": "x"}]})[1] == 503


def test_los_ajustes_y_el_cel():
    jsx = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert "Sí, acepto los riesgos" in jsx and "EN_APP_NATIVA && modo !== \"sin_filtros\"" in jsx
    chat = (RAIZ / "app_cel" / "src" / "pantallas.jsx").read_text(encoding="utf-8")
    assert 'if (privado) { guardar("onix-platica", []); return; }' in chat


def test_venice_tiene_espacio_para_pensar_y_avisa_si_se_corta():
    """Un ejercicio largo en modo privado salía cortado o vacío: lo que piensa el modelo contaba contra 1,500 tokens."""
    import importlib, sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
    S = importlib.import_module("servidor")
    assert S.venice_tope(1500) == 8000 and S.venice_tope(None) == 8000 and S.venice_tope(99999) == 16000
    enviado = {}

    class R:
        def __init__(self, cuerpo): self.c = cuerpo
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.c).encode()

    def abrir(req, timeout=0):
        enviado.update(json.loads(req.data))
        return R({"choices": [{"finish_reason": "length", "message": {"content": "", "tool_calls": []}}]})
    import os
    os.environ["ONIX_VENICE_LLAVE"] = "x"
    try:
        r, cod = S.privado_venice({"modo": "privado", "mensajes": [{"role": "user", "content": "hola"}],
                                   "max_tokens": 1500}, abrir=abrir)
    finally:
        os.environ.pop("ONIX_VENICE_LLAVE", None)
    assert cod == 200 and "se cortó" in r["mensaje"]["content"]
    assert enviado["max_completion_tokens"] == 8000 and enviado["reasoning_effort"] == "low"
    assert enviado["venice_parameters"]["strip_thinking_response"] is True and "max_tokens" not in enviado
    m = S.venice_mensaje({"choices": [{"finish_reason": "length", "message": {"content": "La x vale 3"}}]})
    assert m["content"].startswith("La x vale 3") and "sigue" in m["content"]
    assert S.venice_mensaje({"choices": [{"finish_reason": "stop", "message": {"content": "Listo"}}]})["content"] == "Listo"
