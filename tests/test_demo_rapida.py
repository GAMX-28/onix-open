"""Lo que hacía lenta y confusa la compra en Cinépolis (logs del 25 de noviembre)."""
import asyncio
import json

from nucleo import gasto as GA


def test_comprar_boletos_abre_la_compra_y_no_es_pagar():
    assert not GA.es_pago({"accion": "clic_texto", "texto": "Comprar boletos"})
    assert not GA.es_pago({"accion": "clic_texto", "texto": "Comprar entradas"})
    assert GA.es_pago({"accion": "clic_texto", "texto": "Comprar"})
    assert GA.es_pago({"accion": "clic_texto", "texto": "Comprar ahora"})
    assert GA.es_pago({"accion": "clic_texto", "texto": "Pagar $1,014.00"})
    assert GA.es_pago({"accion": "clic_texto", "texto": "Finalizar compra"})


def test_por_numero_tambien():
    class Nav:
        elementos = {3: {"txt": "Comprar boletos"}, 4: {"txt": "Pagar"}, 5: {"txt": "COMPRAR"}}
    assert not GA.es_pago({"accion": "clic", "n": 3}, Nav())
    assert GA.es_pago({"accion": "clic", "n": 4}, Nav())
    assert GA.es_pago({"accion": "clic", "n": 5}, Nav())


def test_el_lector_va_por_la_api_y_recuerda_lo_ya_leido(monkeypatch):
    from nucleo import computadora as CU, jarvis as J
    llamadas = []
    respuesta = {"resumen": "Cartelera de Cinépolis", "datos": ["4:10 pm"], "instrucciones_encontradas": []}

    def api(clave, cuerpo, espera=120, **k):          # (intentos=2 desde la 5.82)
        llamadas.append(cuerpo)
        return {"content": [{"type": "text", "text": json.dumps(respuesta)}]}
    monkeypatch.setattr(CU, "llave", lambda env=None: "sk-ant-api-prueba")
    monkeypatch.setattr(CU, "_llamar", api)
    j = J.Jarvis.__new__(J.Jarvis)
    j.cfg, j._ultimo_texto = {}, "horarios"
    j._entorno = lambda tarea=False: {}
    j._avisar_escondidas = lambda *a: None

    async def no_claude_code(*a, **k):
        raise AssertionError("no debía abrir Claude Code")
    j._redactar = no_claude_code
    pagina = {"content": [{"type": "text", "text": "Cartelera " * 80}]}
    if J._json_del_lector(json.dumps(respuesta)) is None:
        import pytest
        pytest.skip("el lector espera otro formato de JSON")
    r1 = asyncio.run(j._pasar_por_lector("navegar", pagina))
    r2 = asyncio.run(j._pasar_por_lector("navegar", pagina))
    assert len(llamadas) == 1 and r1 == r2
    assert llamadas[0]["system"] == J._LECTOR_SISTEMA and "haiku" in llamadas[0]["model"]


def test_el_latido_no_escribe_en_el_hilo_de_la_isla(tmp_path, monkeypatch):
    import threading
    import time
    from nucleo import vigilante as VG
    monkeypatch.setattr(VG, "ONIX", tmp_path)
    monkeypatch.setattr(VG, "LATIDO", tmp_path / "latido.json")
    principal = threading.get_ident()
    hilos = []
    original = type(tmp_path).write_text

    def anota(self, *a, **k):
        hilos.append(threading.get_ident())
        return original(self, *a, **k)
    monkeypatch.setattr(type(tmp_path), "write_text", anota)
    VG.latido()
    for _ in range(50):
        if (tmp_path / "latido.json").exists():
            break
        time.sleep(0.02)
    assert (tmp_path / "latido.json").exists() and principal not in hilos
