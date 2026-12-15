"""El modo privado desde el chat de la app (8 dic 2026).

Caso real: Alex tenía el modo privado en su compu, pero en el chat de la app no lo podía cambiar ahí mismo, y al
reiniciarse su nube el chat contestaba con Claude aunque el ajuste dijera privado (main() de app.py lo ponía al
arrancar y la Ónix de la nube no corre main()).

- «Igual en tus compus» prendido (como venía): el chat piensa con el modo de tus compus.
- Apagado: el chat tiene su propio modo (cerebro_modo_chat) y tus compus siguen con el suyo. Vale solo en el hilo de
  la orden del chat, con su propia memoria; una tarea automática nunca lo toma.
- En privado, la nube no se queda con la plática ni se la pasa a tu compu.
- La nube pone el modo al arrancar."""
import json
import os
import sys
import threading
import time
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402

from nucleo import ajustes_cel as AC  # noqa: E402
from nucleo import pin as PN  # noqa: E402
from nucleo import platica as PL  # noqa: E402
from nucleo import privado as PV  # noqa: E402
from nucleo import progreso as PR  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"


@pytest.fixture(autouse=True)
def limpio(tmp_path, monkeypatch):
    PV.poner_modo("onix")
    PV.olvidar()
    PR._reiniciar()
    monkeypatch.setattr(PL, "ARCHIVO", tmp_path / "platica.jsonl")
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    yield
    PV.poner_modo("onix")
    PV.olvidar()
    PR._reiniciar()


APARTE_PRIVADO = {"cerebro_chat_aparte": True, "cerebro_modo_chat": "privado"}


# ------------------------------------------------------------------ cuál modo le toca al chat
def test_el_chat_va_igual_que_tus_compus_si_no_lo_separas():
    assert PV.modo_del_chat({}) is None
    assert PV.modo_del_chat(None) is None
    assert PV.modo_del_chat({"cerebro_chat_aparte": False, "cerebro_modo_chat": "privado"}) is None


def test_aparte_el_chat_tiene_su_modo_y_sin_filtros_pide_aceptar():
    assert PV.modo_del_chat(APARTE_PRIVADO) == "privado"
    assert PV.modo_del_chat({"cerebro_chat_aparte": True, "cerebro_modo_chat": "claude-opus"}) == "onix"
    assert PV.modo_del_chat({"cerebro_chat_aparte": True, "cerebro_modo_chat": "sin_filtros"}) == "privado"
    assert PV.modo_del_chat({"cerebro_chat_aparte": True, "cerebro_modo_chat": "sin_filtros",
                             "sin_filtros_acepto": 1765000000}) == "sin_filtros"


# ------------------------------------------------------------------ solo en el hilo del chat
def test_el_modo_del_chat_solo_vale_en_su_hilo():
    dentro, listo, visto = threading.Event(), threading.Event(), {}

    def chat():
        with PV.en_hilo("privado"):
            visto["chat"] = (PV.modo(), PV.activo(), PV.no_guardar())
            dentro.set()
            listo.wait(2)
        visto["despues"] = PV.modo()

    h = threading.Thread(target=chat)
    h.start()
    assert dentro.wait(2)
    visto["otro"] = (PV.modo(), PV.activo())            # la isla o el Pin, mientras el chat va en privado
    listo.set()
    h.join(2)
    assert visto["chat"] == ("privado", True, True)
    assert visto["otro"] == ("onix", False)
    assert visto["despues"] == "onix"


def test_tus_compus_en_privado_y_el_chat_aparte_en_onix_piensa_con_claude():
    PV.poner_modo("privado")
    with PV.en_hilo("onix"):
        assert not PV.activo() and not PV.no_guardar()
    with PV.en_hilo(None):                               # None: igual que tus compus
        assert PV.activo()


def test_el_chat_privado_lleva_su_propia_memoria():
    PV.poner_modo("privado")
    vistos = []
    pedir = lambda c: vistos.append(c) or {"mensaje": {"content": "va"}}  # noqa: E731
    PV.preguntar("lo que platico en la isla", {}, pedir=pedir)
    with PV.en_hilo("privado"):
        PV.preguntar("lo que escribo en el chat", {}, pedir=pedir)
        PV.preguntar("y otra en el chat", {}, pedir=pedir)
    assert len(vistos[1]["mensajes"]) == 2               # el chat no ve lo de la isla
    assert "isla" not in json.dumps(vistos[2]["mensajes"], ensure_ascii=False)
    assert len(vistos[2]["mensajes"]) == 4               # pero sí lo suyo
    PV.olvidar_chat()                                    # cambiaste el modo del chat: se olvida solo lo del chat
    with PV.en_hilo("privado"):
        PV.preguntar("de nuevo", {}, pedir=pedir)
    PV.preguntar("en la isla", {}, pedir=pedir)
    assert len(vistos[3]["mensajes"]) == 2
    assert len(vistos[4]["mensajes"]) == 4               # lo de la isla sigue


def test_en_privado_aparte_el_chat_no_guarda_en_la_bitacora():
    with PV.en_hilo("privado"):
        PL.agregar("tú", "algo muy privado del chat")
    PL.agregar("tú", "algo normal de la isla")
    texto = PL.ARCHIVO.read_text(encoding="utf-8")
    assert "algo normal de la isla" in texto and "privado del chat" not in texto


# ------------------------------------------------------------------ la orden del chat en tu compu
def _cerebro():
    c = app.Cerebro.__new__(app.Cerebro)
    c.puente, c.voz, c.oido, c.pin, c.cel, c.jarvis = MagicMock(), None, None, None, None, None
    c.permiso_evento, c.permiso_respuesta, c._permiso_abierto = {}, {}, None
    c.estado = lambda *a, **k: None
    c.cancelar, c.ocupado = threading.Event(), threading.Lock()
    c.vistos = []
    c._procesar = lambda texto, origen: c.vistos.append((texto, PV.modo(), PV.no_guardar()))
    return c


def test_la_orden_del_chat_toma_su_modo_y_las_demas_no(monkeypatch):
    for k, v in APARTE_PRIVADO.items():
        monkeypatch.setitem(app.CFG, k, v)
    c = _cerebro()
    c.orden_del_cel("cuéntame algo", desde="app")
    c.orden_del_cel("resumen de mis correos", desde="app", programada=True)   # tarea automática: modo de tus compus
    c.orden_del_cel("pon música", desde="")                                    # el Atajo del iPhone: igual
    assert c.vistos == [("cuéntame algo", "privado", True), ("resumen de mis correos", "onix", False),
                        ("pon música", "onix", False)]


def test_la_orden_del_chat_con_progreso_tambien(monkeypatch):
    for k, v in APARTE_PRIVADO.items():
        monkeypatch.setitem(app.CFG, k, v)
    c = _cerebro()
    c.orden_del_cel("explícame esto", desde="app", progreso=True)
    fin = time.time() + 3
    while not c.vistos and time.time() < fin:
        time.sleep(0.02)
    assert c.vistos == [("explícame esto", "privado", True)]
    assert PV.modo() == "onix"                           # y tus compus siguen igual


def test_cambiar_el_modo_del_chat_olvida_lo_del_chat(monkeypatch):
    PV.poner_modo("privado")
    with PV.en_hilo("privado"):
        PV.preguntar("algo", {}, pedir=lambda c: {"mensaje": {"content": "va"}})
    c = _cerebro()
    c.cambio_ajuste("cerebro_modo_chat", "onix")
    vistos = []
    with PV.en_hilo("privado"):
        PV.preguntar("otra", {}, pedir=lambda x: vistos.append(x) or {"mensaje": {"content": "va"}})
    assert len(vistos[0]["mensajes"]) == 2


# ------------------------------------------------------------------ la nube
def test_en_privado_la_nube_no_se_queda_ni_pasa_la_platica(monkeypatch):
    monkeypatch.setenv("ONIX_NUBE", "1")
    PL.agregar("tú", "búscame vuelos a Madrid")
    P = PN.PuentePin.__new__(PN.PuentePin)
    P.cerebro = types.SimpleNamespace()
    P.puerto, P.token, P.cfg = 8766, "", dict(APARTE_PRIVADO)
    P._archivo_pendiente = None

    def la_mac():
        P._pc_actual = "mac"
        return "100.64.0.7"
    P._pc_por_tailscale = la_mac
    mandado = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return "Te explico: es una función que se llama a sí misma.".encode("utf-8")

    def abrir(req, timeout=0):
        mandado.update(json.loads(req.data.decode("utf-8")))
        return R()
    monkeypatch.setattr(PN.NS, "abrir", abrir)
    P.texto_del_cel("algo personal", "app", progreso=True)
    assert mandado["texto"] == "algo personal" and mandado["contexto"] == []
    assert not getattr(P, "_relevadas", [])              # ni tu orden ni lo que contestó se quedan en la nube
    P.cfg = {}                                           # con «Igual en tus compus» (Ónix normal) sí, como siempre
    P.texto_del_cel("algo normal", "app", progreso=True)
    assert [x["quien"] for x in mandado["contexto"]] == ["tú"]
    assert [x["quien"] for x in P._relevadas] == ["tú", "Ónix"]


def test_la_nube_pone_el_modo_al_arrancar(monkeypatch):
    fuente = (RAIZ / "nube_onix.py").read_text(encoding="utf-8")
    assert fuente.index("onix.aplicar_cerebro()") < fuente.index("cerebro = onix.Cerebro()")
    monkeypatch.setitem(app.CFG, "cerebro_modo", "privado")
    app.aplicar_cerebro()
    assert PV.modo() == "privado"


def test_la_llave_de_venice_de_la_nube_solo_en_la_nube(monkeypatch):
    assert PV._llave_de_la_nube() == ""                 # en una PC nunca


# ------------------------------------------------------------------ los ajustes y la app
def test_los_ajustes_del_chat_pasan_por_la_lista_blanca():
    assert AC.CLAVES["cerebro_chat_aparte"][0] == "cerebro_chat_aparte"
    valida = AC.CLAVES["cerebro_modo_chat"][2]
    assert valida("privado") == "privado"
    with pytest.raises(ValueError):
        valida("claude-opus")


def test_la_app_cambia_el_modo_desde_el_chat():
    aj = (SRC / "ajustes.jsx").read_text(encoding="utf-8")
    assert "export function ModoChat" in aj and "Igual en tus compus" in aj and "Con qué piensa este chat" in aj
    assert 'poner(aparte ? "cerebro_modo_chat" : "cerebro_modo", v)' in aj
    chat = (SRC / "pantallas.jsx").read_text(encoding="utf-8")
    assert "<ModoChat a={ajustesChat} poner={ponerAjuste} alCambiar={avisoModo} />" in chat
    assert "const modoChat = modoDelChat(ajustesChat);" in chat
    assert 'if (privado) { guardar("onix-platica", []); return; }' in chat     # en privado no se guarda en el cel
