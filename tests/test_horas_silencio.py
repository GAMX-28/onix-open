"""Horas de silencio y Recordatorio de pausa: apagados si no los prendes; en silencio lo que puede esperar se queda
en la app sin notificación y lo urgente (alarmas, permisos, avisos con botones) sigue llegando."""
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import silencio as SI  # noqa: E402


def hora(h):
    return time.struct_time((2026, 12, 1, h, 0, 0, 1, 335, 0))


def test_apagado_por_defecto():
    assert not SI.conf({})["activo"]
    assert not any(SI.ahora({}, hora(h)) for h in range(24))
    assert not SI.espera({}, "Proyecto listo", cuando=hora(3))


def test_el_horario_cruza_la_medianoche():
    cfg = {"silencio": {"activo": True, "desde": 22, "hasta": 7}}
    assert [h for h in range(24) if SI.ahora(cfg, hora(h))] == [0, 1, 2, 3, 4, 5, 6, 22, 23]
    cfg = {"silencio": {"activo": True, "desde": 13, "hasta": 15}}
    assert [h for h in range(24) if SI.ahora(cfg, hora(h))] == [13, 14]
    assert not SI.en_horario(23, 23, 23)                     # mismo inicio y fin: horario vacío, no «todo el día»


def test_lo_urgente_no_espera():
    cfg = {"silencio": {"activo": True, "desde": 22, "hasta": 7}}
    noche = hora(2)
    assert SI.espera(cfg, "<b>Proyecto listo</b> · ya quedó tu video", cuando=noche)
    assert not SI.espera(cfg, "<b>Proyecto listo</b> · ya quedó tu video", cuando=hora(12))      # fuera del horario
    assert not SI.espera(cfg, "<b>Alarma</b> · Son las 6", cuando=noche)
    assert not SI.espera(cfg, "🚨 Urgente. Te llamó tu mamá", cuando=noche)
    assert not SI.espera(cfg, "¿Mando este correo?", botones=[[("Mandar", "x")]], cuando=noche)   # espera una decisión
    assert not SI.espera(cfg, "tu contraseña", efimero=True, cuando=noche)
    assert not SI.espera(cfg, "lo que sea", urgente=True, cuando=noche)
    assert SI.espera(cfg, "Recordatorio de tu resumen semanal", urgente=False, cuando=noche)     # quien avisa decide


@pytest.fixture
def cel(tmp_path, monkeypatch):
    from nucleo import al_cel as AL
    monkeypatch.setattr(AL, "ARCHIVO", tmp_path / "avisos.json")
    c = AL.AlCel({"silencio": {"activo": True, "desde": 0, "hasta": 0}})
    c.mandados = []
    monkeypatch.setattr(c, "_push", lambda titulo, texto, id_, **k: c.mandados.append(titulo))
    return c


def test_en_silencio_el_aviso_se_queda_en_la_app_sin_notificacion(cel, monkeypatch):
    monkeypatch.setattr(SI, "ahora", lambda cfg, cuando=None: True)
    aid = cel.mandar("<b>Proyecto listo</b> · ya quedó tu video")
    assert aid and cel.mandados == [] and cel.avisos[-1]["titulo"] == "Proyecto listo"      # está en Inicio
    cel.mandar("<b>Alarma</b> · Son las 6")
    cel.mandar("¿Mando este correo?", botones=[[("Mandar", "ext:x")]])
    cel.permiso("p1", "Borrar 3 archivos")
    assert cel.mandados == ["Alarma", "Ónix", "¿Te parece?"]


def test_fuera_del_horario_todo_llega(cel, monkeypatch):
    monkeypatch.setattr(SI, "ahora", lambda cfg, cuando=None: False)
    cel.mandar("<b>Proyecto listo</b> · ya quedó tu video")
    assert cel.mandados == ["Proyecto listo"]


def test_si_revisar_el_horario_falla_el_aviso_se_manda(cel, monkeypatch):
    def truena(*a, **k):
        raise RuntimeError("config rota")
    monkeypatch.setattr(SI, "espera", truena)
    cel.mandar("<b>Proyecto listo</b> · ya quedó tu video")
    assert cel.mandados == ["Proyecto listo"]


def test_las_alarmas_no_pasan_por_el_filtro():
    """Alarmas, timers y recordatorios van por celular.push_web(alarma=True): ese camino no revisa el horario."""
    fuente = (Path(__file__).resolve().parent.parent / "nucleo" / "celular.py").read_text(encoding="utf-8")
    assert "silencio" not in fuente.split("def push_web", 1)[1].split("\ndef ", 1)[0]


def test_el_modo_noche_del_pin_sigue_igual():
    from nucleo import pin as P
    class Falso:
        conf = lambda self: {"noche_activa": True, "noche_desde": 23, "noche_hasta": 7}   # noqa: E731
    assert [h for h in range(24) if P.PuentePin.es_noche(Falso(), hora(h))] == [0, 1, 2, 3, 4, 5, 6, 23]


def test_ajustes_de_tiempo_y_enfoque_apagados_y_validados():
    from nucleo import ajustes_cel as AC
    for k in ("silencio_activo", "silencio_desde", "silencio_hasta", "pausa_activa", "pausa_minutos", "pausa_ordenes"):
        assert k in AC.CLAVES, k
    assert AC.CLAVES["silencio_desde"][2]("22") == 22 and AC.CLAVES["pausa_minutos"][2](45) == 45
    for malo in (24, -1, "x"):
        with pytest.raises(ValueError):
            AC.CLAVES["silencio_hasta"][2](malo)
    with pytest.raises(ValueError):
        AC.CLAVES["pausa_minutos"][2](1)                     # nada de «cada minuto»
