"""El lector de reserva que tarda en arrancar ya no deja un Claude Code huérfano (auditoría, 1 dic 2026).

Caso: el lector seguro sin llave de la API usa un Claude Code de reserva ya conectado; si la reserva tardaba más de
20 s en conectar, se usaba uno nuevo y la reserva seguía arrancando por su lado (shield): cuando por fin conectaba,
nadie la soltaba y quedaba un proceso de Claude Code abierto.
"""
import asyncio
import types

from nucleo import jarvis as J


def _lector():
    creados, soltados = [], []

    async def nuevo(modelo):
        c = types.SimpleNamespace(_onix_modelo=modelo, id=f"nuevo{len(creados)}")
        creados.append(c)
        return c

    async def respuesta(c, prompt):
        return '{"resumen": "ok"}'

    async def soltar(c):
        soltados.append(c.id)
    return types.SimpleNamespace(_lector_nuevo=nuevo, _respuesta_de=respuesta, _lector_soltar=soltar), soltados


def test_la_reserva_que_llega_tarde_se_suelta(monkeypatch):
    monkeypatch.setattr(J, "ESPERA_RESERVA", 0)
    j, soltados = _lector()

    async def correr():
        reserva = asyncio.get_running_loop().create_future()       # sigue conectando
        j._lector_reserva = reserva
        assert await J.Jarvis._lector_caliente(j, "página", "haiku") == '{"resumen": "ok"}'   # con uno nuevo
        reserva.set_result(types.SimpleNamespace(_onix_modelo="haiku", id="tarde"))
        for _ in range(3):
            await asyncio.sleep(0)
        j._lector_reserva.cancel()
    asyncio.run(correr())
    assert "tarde" in soltados, "la reserva que llegó tarde se quedó abierta"
    assert "nuevo0" in soltados


def test_la_reserva_que_falla_no_se_suelta_dos_veces(monkeypatch):
    monkeypatch.setattr(J, "ESPERA_RESERVA", 0)
    j, soltados = _lector()

    async def correr():
        reserva = asyncio.get_running_loop().create_future()
        j._lector_reserva = reserva
        await J.Jarvis._lector_caliente(j, "página", "haiku")
        reserva.set_exception(RuntimeError("no conectó"))
        for _ in range(3):
            await asyncio.sleep(0)
        j._lector_reserva.cancel()
    asyncio.run(correr())
    assert soltados == ["nuevo0"]
