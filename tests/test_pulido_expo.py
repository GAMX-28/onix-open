"""Lo que se vio en los logs de la Mac mini (18 al 30 nov 2026) y se arregló antes de la expo."""
import concurrent.futures
import io
import json
import sys
import threading
import time
import types
import urllib.error

import pytest

from nucleo import cerebro as C
from nucleo import computadora as CU
from nucleo import jarvis as J
from nucleo import mac as MAC
from nucleo import notas as N


# ---------------------------------------------------------------- «¿qué tengo pendiente?»: lo de verdad, no solo alarmas
@pytest.mark.parametrize("frase", ["que pendientes tengo hoy", "¿qué tengo pendiente?", "qué tengo pendiente",
                                   "mis pendientes", "¿Qué pendientes tengo?", "¿Qué tengo pendiente hoy?",
                                   "tengo pendientes esta semana?"])
def test_pendientes_es_la_lista_completa(frase):
    acc, resp = C.entender_rapido(frase, {})
    assert resp is None and len(acc) == 1 and acc[0]["tipo"] == "pendientes"
    assert acc[0].get("hoy", False) == ("hoy" in frase.lower())     # (5.82: «hoy» dice solo lo de hoy)


@pytest.mark.parametrize("frase", ["qué recordatorios tengo", "qué alarmas tengo"])
def test_recordatorios_y_alarmas_siguen_igual(frase):
    acciones, _ = C.entender_rapido(frase, {})
    assert acciones[0]["tipo"] == "recordatorio" and acciones[0]["accion"] == "listar"


def test_crear_un_recordatorio_de_pendientes_no_se_confunde():
    acciones, _ = C.entender_rapido("recuérdame mis pendientes a las 5", {})
    assert acciones[0]["tipo"] == "recordatorio" and acciones[0]["accion"] == "crear"


def test_texto_de_pendientes(monkeypatch):
    import os
    sys.path.insert(0, os.path.dirname(__file__))
    import _arnes
    _arnes.preparar()
    import app as APP
    from nucleo import pendientes as PE
    yo = APP.Cerebro.__new__(APP.Cerebro)
    yo.agenda = None
    cosas = [{"que": f"Cosa {i}, mañana a las 11:59 pm"} for i in range(7)]
    monkeypatch.setattr(PE, "lista", lambda cfg, ag, dias, errores=None: cosas)
    t = yo.texto_pendientes_todos()
    assert t.startswith("Tienes 7 pendientes: Cosa 0, mañana a las 11:59 pm;") and t.endswith("y 2 más")

    def sin_canvas(cfg, ag, dias, errores=None):
        errores.append("canvas")
        return []
    monkeypatch.setattr(PE, "lista", sin_canvas)
    assert "Canvas no contestó" in yo.texto_pendientes_todos()
    monkeypatch.setattr(PE, "lista", lambda cfg, ag, dias, errores=None: [])
    assert yo.texto_pendientes_todos() == "Nada pendiente esta semana"


# ---------------------------------------------------------------- «pon Blinding Lights» suena en Spotify
@pytest.mark.parametrize("frase,q", [("pon Blinding Lights", "Blinding Lights"), ("ponme a Bad Bunny", "Bad Bunny"),
                                     ("pon la canción de Blinding Lights", "Blinding Lights")])
def test_pon_una_cancion_va_a_reproducir(frase, q):
    assert C.rapido(frase) == [{"tipo": "reproducir", "q": q}]


@pytest.mark.parametrize("frase", ["pon el video de Blinding Lights", "pon el tráiler de Dune",
                                   "pon Blinding Lights en youtube", "abre youtube y pon lofi",
                                   "pon el capítulo 3 de One Piece"])
def test_lo_que_es_de_youtube_sigue_en_youtube(frase):
    assert C.rapido(frase)[0]["tipo"] == "youtube_reproducir"


def test_pon_en_spotify_sigue_igual():
    assert C.rapido("pon Blinding Lights en Spotify") == [{"tipo": "spotify_reproducir", "q": "Blinding Lights"}]


# ---------------------------------------------------------------- usar la compu: un 529 no tira la PCB
class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _http(codigo, cabeceras=None):
    return urllib.error.HTTPError(CU.API, codigo, "x", cabeceras or {}, io.BytesIO(b'{"error":{"message":"Overloaded"}}'))


def test_compu_reintenta_si_la_api_esta_saturada(monkeypatch):
    llamadas, dormidas = [], []

    def abrir(req, timeout=0):
        llamadas.append(1)
        if len(llamadas) < 3:
            raise _http(529)
        return _Resp(json.dumps({"content": []}).encode())
    monkeypatch.setattr(CU.urllib.request, "urlopen", abrir)
    assert CU._llamar("k", {"a": 1}, dormir=dormidas.append) == {"content": []}
    assert len(llamadas) == 3 and dormidas == [2.0, 5.0]


def test_compu_respeta_retry_after(monkeypatch):
    dormidas = []
    vez = iter([_http(429, {"retry-after": "7"})])

    def abrir(req, timeout=0):
        e = next(vez, None)
        if e:
            raise e
        return _Resp(b'{"ok": true}')
    monkeypatch.setattr(CU.urllib.request, "urlopen", abrir)
    assert CU._llamar("k", {}, dormir=dormidas.append) == {"ok": True}
    assert dormidas == [7.0]


def test_compu_no_reintenta_un_400(monkeypatch):
    llamadas = []

    def abrir(req, timeout=0):
        llamadas.append(1)
        raise _http(400)
    monkeypatch.setattr(CU.urllib.request, "urlopen", abrir)
    with pytest.raises(RuntimeError, match="400"):
        CU._llamar("k", {}, dormir=lambda s: None)
    assert len(llamadas) == 1


def test_compu_sin_internet_reintenta_y_luego_lo_dice(monkeypatch):
    llamadas = []

    def abrir(req, timeout=0):
        llamadas.append(1)
        raise urllib.error.URLError("sin red")
    monkeypatch.setattr(CU.urllib.request, "urlopen", abrir)
    with pytest.raises(RuntimeError, match="No hubo conexión con la API"):
        CU._llamar("k", {}, intentos=3, dormir=lambda s: None)
    assert len(llamadas) == 3


# ---------------------------------------------------------------- una orden larga no se corta a los 10 min
def test_la_orden_espera_mientras_usa_la_compu():
    f = concurrent.futures.Future()
    hasta = time.time() + 5
    threading.Timer(0.4, lambda: f.set_result("listo")).start()
    assert J.esperar_orden(f, 0.1, lambda: hasta) == "listo"


def test_sin_tarea_larga_si_se_corta():
    f = concurrent.futures.Future()
    with pytest.raises(concurrent.futures.TimeoutError):
        J.esperar_orden(f, 0.1, lambda: 0)


# ---------------------------------------------------------------- notas de una clase larga aunque el JSON venga mal
def test_notas_con_json_cortado():
    d = N._json('{"titulo": "Sistemas de tiempo real", "tipo": "clase", "resumen": [{"texto": "uno"}, {"texto": "do')
    assert d == {"titulo": "Sistemas de tiempo real", "tipo": "clase", "resumen": [{"texto": "uno"}]}


def test_notas_con_comas_de_mas_y_saltos_crudos():
    assert N._json('```json\n{"a": 1, "b": [1, 2,],}\n```') == {"a": 1, "b": [1, 2]}
    assert N._json('{"a": "linea\nrota", "b": 2}') == {"a": "linea\nrota", "b": 2}


def test_notas_sin_json():
    assert N._json("no hay nada") is None and N._json("") is None


# ---------------------------------------------------------------- la isla sin App Nap en la Mac
def test_sin_app_nap(monkeypatch):
    pedidas = []

    class Info:
        def beginActivityWithOptions_reason_(self, opciones, motivo):
            pedidas.append((opciones, motivo))
            return object()
    fake = types.ModuleType("Foundation")
    fake.NSProcessInfo = types.SimpleNamespace(processInfo=lambda: Info())
    monkeypatch.setitem(sys.modules, "Foundation", fake)
    monkeypatch.setattr(MAC.sys, "platform", "darwin")
    monkeypatch.setattr(MAC, "_actividad", None)
    assert MAC.sin_app_nap() and MAC.sin_app_nap()
    assert len(pedidas) == 1 and pedidas[0][0] == 0x00EFFFFF


def test_sin_app_nap_fuera_de_la_mac(monkeypatch):
    monkeypatch.setattr(MAC.sys, "platform", "win32")
    monkeypatch.setattr(MAC, "_actividad", None)
    assert MAC.sin_app_nap() is False


# ---------------------------------------------------------------- el «sí» dicho al Pin con la perilla no es ruido
@pytest.mark.parametrize("texto,ruido", [("Sí.", False), ("no", False), ("Va", False), ("ok", False),
                                         ("y", True), ("a.", True), ("eh", True), ("", True), ("Gracias.", False)])
def test_el_si_del_pin_no_es_ruido(texto, ruido):
    import os
    sys.path.insert(0, os.path.dirname(__file__))
    import _arnes
    _arnes.preparar()
    from nucleo import pin as P
    assert P.es_ruido(texto) is ruido
