"""«¿Qué tengo pendiente?» junta todo lo pendiente sin clima, y las fechas se dicen con su día."""
import types
from datetime import date, datetime, timedelta


def test_pendientes_junta_todo_sin_clima(monkeypatch):
    from nucleo import pendientes as PE, escuela as ES, vida as V, digest as DG
    manana = datetime.now() + timedelta(days=3)
    monkeypatch.setattr(ES, "conectado", lambda cfg: True)
    monkeypatch.setattr(ES, "entregas", lambda cfg, dias: [{"titulo": "Tarea 2.4", "curso": "TC1004B", "vence": manana}])
    monkeypatch.setattr(ES, "frase", lambda e: f"{e['titulo']} de {e['curso']}, el martes 10")
    monkeypatch.setattr(V, "_leer", lambda: {})
    monkeypatch.setattr(V, "_notas", lambda d: [{"id": "n1", "texto": "comprar pan"}, {"id": "n2", "texto": "ya", "hecho": True}])
    monkeypatch.setattr(DG, "_grabaciones", lambda desde: [({"materia": "Sensores", "titulo": "", "inicio": datetime.now().timestamp()},
                                                            {"pendientes": [{"que": "Mandar la presentación", "quien": "Rodrigo", "cuando": "el lunes"}]})])
    monkeypatch.setattr(DG, "fechas_proximas", lambda dias: [])
    agenda = types.SimpleNamespace(pendientes=lambda: [{"tipo": "recordatorio", "texto": "llamar a mi mamá",
                                                        "cuando": datetime.now().timestamp() + 3600}])
    t = PE.para_claude({}, agenda)
    for esperado in ("Tarea 2.4 de TC1004B", "llamar a mi mamá", "comprar pan", "Mandar la presentación (le toca a Rodrigo), el lunes"):
        assert esperado in t, esperado
    assert "ya" not in t.split("Notas sin tachar:")[1].split("\n\n")[0].replace("- comprar pan", "")
    assert "grados" not in t and "Clima" not in t


def test_pulso_dice_el_dia_no_en_n_dias():
    from nucleo import pulso as PU
    hoy = date(2026, 11, 7)                                    # sábado
    assert PU._cuando(date(2026, 11, 9), hoy) == "el lunes 9"
    assert PU._cuando(hoy, hoy) == "hoy" and PU._cuando(date(2026, 11, 8), hoy) == "mañana"
    assert PU._cuando(date(2026, 11, 23), hoy) == "el 23/11"


def test_el_calendario_va_en_las_notas():
    from nucleo import notas as N
    assert "{calendario}" in N.SISTEMA
