"""«Tu Pulso» dice cuáles son tus pendientes, no cuántos.

Le salió a Alex (27 nov, 7:30): «• Para hoy: Hoy tienes 2 pendientes», sin decir cuáles (eran las 2 alarmas de la
pastilla, que en la lista salían como «Alarma a las 9:30 pm»), el clima en un renglón larguísimo de robot y
«Ábrelo en Inicio para ver el detalle» en la tarjeta de Avisos, que ya está en Inicio."""
import os
import sys
import types
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
from nucleo import al_cel as AC, clima as CL, digest as DG, escuela as ES, pendientes as PE  # noqa: E402
from nucleo import pulso as PU, vida as V  # noqa: E402

AHORA = datetime(2026, 11, 27, 7, 30)               # viernes


def _ts(h, m, dias=0):
    return (AHORA.replace(hour=h, minute=m) + timedelta(days=dias)).timestamp()


def _clima(codigo=61, lluvia=None):
    lluvia = lluvia if lluvia is not None else [90] * 24
    return {"daily": {"time": ["2026-11-27", "2026-11-28"], "temperature_2m_max": [11.2, 14],
                      "temperature_2m_min": [8.6, 7], "precipitation_probability_max": [max(lluvia), 20],
                      "weather_code": [codigo, 3], "uv_index_max": [2, 3]},
            "current": {"temperature_2m": 9.1, "apparent_temperature": 8.4, "weather_code": codigo},
            "hourly": {"time": [f"2026-11-27T{h:02d}:00" for h in range(24)], "precipitation_probability": lluvia}}


def _mundo(monkeypatch, recordatorios, entregas=True, canvas_falla=False):
    monkeypatch.setattr(ES, "conectado", lambda cfg: True)

    def entregas_(cfg, dias):
        if canvas_falla:
            raise OSError("sin internet")
        if not entregas:
            return []
        return [{"titulo": "Ejercicios 3 al 9", "curso": "Física II", "todo_el_dia": False,
                 "vence": (AHORA + timedelta(days=3)).replace(hour=23, minute=59).astimezone()},
                {"titulo": "Reporte de práctica 4", "curso": "Química", "todo_el_dia": False,
                 "vence": (AHORA + timedelta(days=1)).replace(hour=23, minute=59).astimezone()}]
    monkeypatch.setattr(ES, "entregas", entregas_)
    frase = ES.frase
    monkeypatch.setattr(ES, "frase", lambda e: frase(e, AHORA.astimezone()))
    monkeypatch.setattr(V, "_leer", lambda: {})
    monkeypatch.setattr(V, "_notas", lambda d: [])
    monkeypatch.setattr(DG, "_grabaciones", lambda desde: [])
    monkeypatch.setattr(DG, "fechas_proximas", lambda dias: [
        ((AHORA + timedelta(days=4)).strftime("%Y-%m-%d"), "13:00", "Examen parcial", "Física II", 0)])
    monkeypatch.setattr(CL, "pronostico", lambda c: _clima())
    monkeypatch.setattr(CL, "datetime", type("D", (datetime,), {"now": classmethod(lambda cls, tz=None: AHORA)}))
    monkeypatch.setattr(PU, "_ciudad", lambda cfg: {"nombre": "Querétaro", "lat": 20.6, "lon": -100.4})
    return types.SimpleNamespace(agenda=types.SimpleNamespace(pendientes=lambda: recordatorios), cfg={})


PASTILLA = [
    {"tipo": "alarma", "texto": "tomarte la pastilla", "cuando": _ts(13, 30)},
    {"tipo": "alarma", "texto": "tomarte la pastilla", "cuando": _ts(21, 30)},
    {"tipo": "alarma", "texto": "tomarte la pastilla", "cuando": _ts(7, 0, 1)},
    {"tipo": "recordatorio", "texto": "¿ya cumpliste con «tomarte la pastilla»? Si apagaste la alarma sin hacerlo, "
     "es ahorita", "cuando": _ts(7, 40), "origen": "seguimiento", "seguimiento": "a1"},
    {"tipo": "alarma", "texto": "Alarma", "cuando": _ts(8, 0)},
    {"tipo": "timer", "texto": "", "cuando": _ts(7, 45)},
]


def _tarjetas(cer):
    return {t["tipo"]: t for t in PU.generar(cer, {}, AHORA)}


def test_cada_pendiente_por_su_nombre_y_lo_mas_urgente_primero(monkeypatch):
    cer = _mundo(monkeypatch, PASTILLA + [{"tipo": "recordatorio", "texto": "llamar a mi mamá", "cuando": _ts(18, 0)}])
    p = _tarjetas(cer)["pendientes"]
    assert p["titulo"] == "Pendientes"
    assert [p["texto"]] + p["lineas"] == [
        "Llamar a mi mamá, hoy a las 6:00 pm",
        "Reporte de práctica 4 de Química, mañana a las 11:59 pm",
        "Ejercicios 3 al 9 de Física II, el lunes 30 a las 11:59 pm",
        "Examen parcial (Física II), el martes 1 a la 1:00 pm"]
    assert p["pedir"] == "¿Qué tengo pendiente?"


def test_las_alarmas_no_son_pendientes_y_la_medicina_va_en_medicinas(monkeypatch):
    t = _tarjetas(_mundo(monkeypatch, PASTILLA))
    todo = " ".join([t["pendientes"]["texto"]] + t["pendientes"]["lineas"])
    assert "pastilla" not in todo and "Alarma" not in todo and "cumpliste" not in todo
    assert t["salud"]["texto"] == "Tomarte la pastilla a la 1:30 pm y a las 9:30 pm"   # solo las que faltan hoy


def test_el_aviso_no_cuenta_ni_manda_a_inicio(monkeypatch):
    d = {"tarjetas": PU.ordenar(PU.generar(_mundo(monkeypatch, PASTILLA), {}, AHORA), {"votos": {}, "ocultos": []})}
    texto = PU.aviso(d)
    assert texto.startswith("<b>Tu Pulso</b>\nPendientes\n• Reporte de práctica 4 de Química, mañana a las 11:59 pm\n")
    assert "Ábrelo" not in texto and "Para hoy" not in texto and "Hoy tienes" not in texto
    assert "• Tomarte la pastilla a la 1:30 pm y a las 9:30 pm" in texto
    assert "Clima en Querétaro\n• 9° con lluvia ligera, máx 11 y mín 9, lluvia todo el día" in texto
    assert not any(r.endswith(".") for r in texto.split("\n"))          # todos los renglones igual, sin punto
    titulo, cuerpo = AC._titulo_y_cuerpo(texto)                          # en la app: título «Tu Pulso»
    assert titulo == "Tu Pulso" and cuerpo.startswith("Pendientes\n")


def test_la_notificacion_dice_los_primeros_y_cuantos_mas(monkeypatch):
    extra = [{"tipo": "recordatorio", "texto": f"cosa {i}", "cuando": _ts(9 + i, 0)} for i in range(5)]
    d = {"tarjetas": PU.ordenar(PU.generar(_mundo(monkeypatch, PASTILLA + extra), {}, AHORA), {"votos": {}, "ocultos": []})}
    corto = PU.aviso_corto(d)
    assert len(corto) <= 300
    assert corto.startswith("• Cosa 0, hoy a las 9:00 am\n• Cosa 1, hoy a las 10:00 am\n• Cosa 2, hoy a las 11:00 am, y 5 más")
    assert "Ábrelo" not in corto and "idea" not in corto.lower()
    renglones = corto.split("\n")
    assert all(r.startswith("• ") for r in renglones)                    # nada cortado a la mitad


def test_sin_pendientes_lo_dice_pero_no_si_canvas_no_contesto(monkeypatch):
    cer = _mundo(monkeypatch, PASTILLA, entregas=False)
    monkeypatch.setattr(DG, "fechas_proximas", lambda dias: [])
    assert _tarjetas(cer)["pendientes"]["texto"] == "Nada pendiente esta semana"
    cer = _mundo(monkeypatch, PASTILLA, canvas_falla=True)
    monkeypatch.setattr(DG, "fechas_proximas", lambda dias: [])
    assert "pendientes" not in _tarjetas(cer)                            # no dice «nada» si no pudo leer Canvas


def test_la_voz_nombra_los_primeros(monkeypatch):
    cer = _mundo(monkeypatch, PASTILLA)
    voz = PU.texto_voz({"tarjetas": PU.ordenar(PU.generar(cer, {}, AHORA), {"votos": {}, "ocultos": []})})
    assert "Pendientes: Reporte de práctica 4 de Química, mañana a las 11:59 pm. Ejercicios 3 al 9" in voz
    assert " más" not in voz.split("Pendientes:")[1].split("Tomarte")[0]          # son 3: no dice «y N más»


def test_clima_en_un_renglon(monkeypatch):
    monkeypatch.setattr(CL, "pronostico", lambda c: _clima())
    assert CL.pulso(None, AHORA) == "9° con lluvia ligera, máx 11 y mín 9, lluvia todo el día"
    seco = [0] * 16 + [70] * 8
    monkeypatch.setattr(CL, "pronostico", lambda c: _clima(codigo=2, lluvia=seco))
    assert CL.pulso(None, AHORA) == "9° y medio nublado, máx 11 y mín 9, lluvia desde las 4 pm"
    monkeypatch.setattr(CL, "pronostico", lambda c: _clima(codigo=0, lluvia=[0] * 24))
    assert CL.pulso(None, AHORA) == "9° y despejado, máx 11 y mín 9, sin lluvia"
    para = [90] * 11 + [0] * 13
    monkeypatch.setattr(CL, "pronostico", lambda c: _clima(codigo=61, lluvia=para))
    assert CL.pulso(None, AHORA) == "9° con lluvia ligera, máx 11 y mín 9, lluvia hasta las 11 am"


def test_la_notificacion_lleva_su_propio_texto(tmp_path, monkeypatch):
    monkeypatch.setattr(AC, "ARCHIVO", tmp_path / "avisos_app.json")
    cel = AC.AlCel({}, app=None)
    mandados = []
    cel._push = lambda titulo, texto, id_, tema=None, abrir="/": mandados.append((titulo, texto))
    aid = cel.mandar("<b>Tu Pulso</b>\nPendientes\n• A\n• B\n• C", directo=True, push="• A, y 2 más")
    assert mandados == [("Tu Pulso", "• A, y 2 más")]
    aviso = next(a for a in cel.estado()["avisos"] if a["id"] == aid)
    assert aviso["titulo"] == "Tu Pulso" and aviso["texto"] == "Pendientes\n• A\n• B\n• C"     # la app, completo
