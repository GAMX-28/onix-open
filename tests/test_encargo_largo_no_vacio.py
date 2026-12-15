"""Un encargo largo ya no contesta vacío: si pasa del tiempo de una orden y el cerebro sigue trabajando, se queda de
fondo y avisa al terminar.

Caso real (3 dic 2026): Rodrigo pidió un video explicativo (manim + voz). A los 10 min `Jarvis.preguntar` tronó con
TimeoutError, Ónix cayó al modo simple y la respuesta salió vacía («Entendido en 660.2 s: None»), aunque el trabajo
siguió y nadie le avisó cuando acabó."""
import asyncio
import threading
import time
import types

import pytest

from nucleo import jarvis as J
from nucleo import platica as PL
from nucleo import progreso as PR


@pytest.fixture
def bucle():
    b = asyncio.new_event_loop()
    h = threading.Thread(target=b.run_forever, daemon=True)
    h.start()
    yield b
    b.call_soon_threadsafe(b.stop)
    h.join(2)


@pytest.fixture(autouse=True)
def limpio(tmp_path, monkeypatch):
    PR._reiniciar()
    monkeypatch.setattr(PL, "ARCHIVO", tmp_path / "platica.jsonl")
    monkeypatch.setattr(J._PLAN, "bloqueo", lambda pesado=True: None)
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    yield
    PR._reiniciar()


def _jarvis(bucle, trabajo):
    """Un Jarvis sin Claude: su cerebro es la corrutina `trabajo` (tarda lo que la prueba quiera)."""
    j = J.Jarvis.__new__(J.Jarvis)
    j.cfg, j.bucle, j.cancelado = {}, bucle, False
    j.listo = threading.Event()
    j.listo.set()
    j._estado_principal = {"fuera": False}
    j.inicios, j.fines, j.aviso = [], [], threading.Event()
    j.app = types.SimpleNamespace(
        tarea_inicio=lambda titulo: j.inicios.append(titulo),
        tarea_fin=lambda titulo, r, origen: (j.fines.append((titulo, r, origen)), j.aviso.set()))

    async def _preguntar(texto, al_trozo, al_frase):
        return await trabajo()
    j._preguntar = _preguntar
    return j


def test_el_encargo_que_pasa_de_su_tiempo_sigue_de_fondo_y_avisa(bucle):
    soltar = asyncio.Event()

    async def trabajo():
        await soltar.wait()
        return "Quedó el video en tu Escritorio, dura 2 minutos."
    j = _jarvis(bucle, trabajo)
    r = j.preguntar("hazme un video explicativo de las derivadas con manim y voz", "cel", timeout=0.2)
    assert r == J.SIGUE_DE_FONDO                        # antes: TimeoutError y respuesta vacía
    assert j.inicios == ["hazme un video explicativo de las derivadas con manim y voz"]
    assert j.fines == []                                # todavía no acaba
    # mientras sigue, otra orden para el cerebro no se mezcla con esa: dice que sigue con lo anterior
    dichas = []
    otra = j.preguntar("¿cómo vas?", "cel", al_frase=dichas.append, timeout=0.2)
    assert "Sigo trabajando en lo anterior" in otra and "video explicativo" in otra and dichas == [otra]
    bucle.call_soon_threadsafe(soltar.set)
    assert j.aviso.wait(3)
    titulo, resultado, origen = j.fines[0]
    assert resultado == "Quedó el video en tu Escritorio, dura 2 minutos." and origen == "cel"
    assert ("Ónix", resultado) in [(x["quien"], x["texto"]) for x in PL._leer()]   # y queda en la plática


def test_ya_que_acabo_la_siguiente_orden_va_normal(bucle):
    soltar, n = asyncio.Event(), [0]

    async def trabajo():
        n[0] += 1
        if n[0] == 1:
            await soltar.wait()
            return "Listo el primero."
        return "Son las 3."
    j = _jarvis(bucle, trabajo)
    assert j.preguntar("un encargo largo", "teclado", timeout=0.2) == J.SIGUE_DE_FONDO
    bucle.call_soon_threadsafe(soltar.set)
    assert j.aviso.wait(3)
    assert j.preguntar("qué hora es", "teclado", timeout=2) == "Son las 3."


def test_desde_el_chat_de_la_app_la_burbuja_sigue_abierta_y_ahi_sale(bucle):
    soltar = asyncio.Event()

    async def trabajo():
        await soltar.wait()
        return "Quedó el video."
    j = _jarvis(bucle, trabajo)
    oid = PR.nueva("hazme un video explicativo")       # la orden del chat de la app (queda en este hilo)
    assert j.preguntar("hazme un video explicativo", "cel", timeout=0.2) == J.SIGUE_DE_FONDO
    PR.fin(oid, J.SIGUE_DE_FONDO)
    PR.soltar_hilo()
    assert PR.con_fondo(oid) and PR.leer(oid)["estado"] == "trabajando"    # la burbuja no se cierra
    bucle.call_soon_threadsafe(soltar.set)
    assert j.aviso.wait(3)
    x = PR.leer(oid)
    assert x["estado"] == "listo" and "Quedó el video." in x["respuesta"]
    assert j.fines[0][2] == "silencio"                  # la app lo está viendo: no llega además como aviso


def test_si_el_encargo_de_fondo_truena_lo_dice(bucle):
    soltar = asyncio.Event()

    async def trabajo():
        await soltar.wait()
        raise RuntimeError("se cayó el cerebro")
    j = _jarvis(bucle, trabajo)
    assert j.preguntar("algo largo", "cel", timeout=0.2) == J.SIGUE_DE_FONDO
    bucle.call_soon_threadsafe(soltar.set)
    assert j.aviso.wait(3)
    assert j.fines[0][1].startswith("No pude terminar")


def test_una_orden_que_acaba_a_tiempo_sigue_igual(bucle):
    async def trabajo():
        return "Hola."
    j = _jarvis(bucle, trabajo)
    assert j.preguntar("hola", "teclado", timeout=2) == "Hola."
    assert j.inicios == [] and j.fines == []


def test_el_titulo_no_corta_palabras():
    t = J._titulo_de("hazme un video explicativo de las derivadas parciales con manim y con voz en español de México")
    assert len(t) <= 60 and t == "hazme un video explicativo de las derivadas parciales con"
    assert J._titulo_de("  ") == "Tu encargo"


def test_la_guia_manda_los_videos_a_segundo_plano_y_no_rehace_lo_que_ya_existe():
    """3 dic 2026: el video se atendió como orden normal (por eso pasó de los 10 min) y, otra vez, Ónix rehízo en otra
    carpeta y por pedazos un video que ya existía (el de video_secuencia) en vez de usarlo o preguntar."""
    from pathlib import Path
    guia = (Path(J.__file__)).read_text(encoding="utf-8")
    assert "presentaciones, videos explicativos o animados, código" in guia
    assert "ya hay uno de lo mismo" in guia and "¿uso ese, lo mejoro o hago otro?" in guia
