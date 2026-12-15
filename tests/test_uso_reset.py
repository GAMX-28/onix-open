"""Uso de Claude: tras un reinicio del límite (o cuando ya pasó la hora de reinicio) la isla no se queda con lo de antes."""
import json
import time

from nucleo import uso as U


def test_ventana_vencida_va_en_cero(tmp_path, monkeypatch):
    monkeypatch.setattr(U, "CACHE", tmp_path / "uso.json")
    U.guardar_cache({"sesion": {"usado": 9, "reinicia": time.time() - 3600},
                     "semana": {"usado": 84, "reinicia": time.time() + 86400}})
    d = U.leer_cache()
    assert d["sesion"]["usado"] == 0 and d["semana"]["usado"] == 84


def test_la_hora_de_reinicio_se_redondea_al_minuto_como_anthropic():
    """La API manda «…19:09:59Z» y la página de Anthropic dice 1:10 p.m.; la isla decía 1:09. Se sube al minuto."""
    from nucleo import uso as U
    b = U._bloque({"utilization": 16.4, "resets_at": "2026-11-07T19:09:59Z"})
    assert b["usado"] == 16 and b["reinicia"] == 1794078600          # 19:10:00Z
    assert U._bloque({"utilization": 0, "resets_at": "2026-11-07T19:10:00Z"})["reinicia"] == 1794078600   # ya cerrado: igual
    assert U._bloque({"utilization": 0})["reinicia"] is None
