"""Los avisos del cel vienen prendidos: la app se vuelve a anotar sola y la nube le dice si ya no la tenía."""
import json
import sqlite3
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))


def test_la_nube_dice_si_ya_conocia_ese_cel(tmp_path):
    import push_nube
    db = tmp_path / "p.db"

    @contextmanager
    def con():
        c = sqlite3.connect(db)
        try:
            yield c
            c.commit()
        finally:
            c.close()

    p = push_nube.Push({}, lambda c: None, con, threading.RLock())
    with con() as c:
        c.execute("CREATE TABLE IF NOT EXISTS push_subs (endpoint TEXT PRIMARY KEY, t REAL, sub TEXT, nota TEXT)")
    sub = {"endpoint": "https://web.push.apple.com/abc", "keys": {"p256dh": "x", "auth": "y"}}
    assert not p.tiene(sub["endpoint"])
    assert p.suscribir(sub)
    assert p.tiene(sub["endpoint"]) and p.suscribir(sub) and p.cuantas() == 1   # volver a anotarse no duplica


def test_la_app_se_anota_sola_y_respeta_si_los_apagas():
    js = (RAIZ / "app_cel" / "src" / "push.js").read_text(encoding="utf-8")
    main = (RAIZ / "app_cel" / "src" / "main.jsx").read_text(encoding="utf-8")
    assert "export function mantenerAvisos()" in js and "mantenerAvisos();" in main
    assert 'if (r.ok && vieja && r.nuevo)' in js                       # suscripción muerta: saca una nueva
    assert 'guardar(APAGADOS, "1")' in js and 'Notification.permission === "denied"' in js
    assert 'document.addEventListener("click", alTocar, true)' in js  # el permiso se pide con un toque (iPhone)
    servidor = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    assert '"nuevo": not ya' in servidor


def test_la_migracion_prende_los_avisos_una_vez():
    app = (RAIZ / "app.py").read_text(encoding="utf-8")
    assert 'for clave in ("pulso", "resumen_manana", "resumen_noche", "notificaciones"):' in app
    assert 'tuyo["config_version"] = 11' in app and "if version >= 11:" in app


def test_tu_vida_en_inicio_se_llena_con_lo_que_sigue(monkeypatch):
    """La tarjeta de Inicio no se queda vacía si lo guardado falta más de dos semanas: sale lo más cercano."""
    from datetime import date
    sys.path.insert(0, str(RAIZ))
    from nucleo import vida as V
    hoy = date(2026, 11, 14)
    d = {}
    monkeypatch.setattr(V, "_vivos", lambda d, sec: {
        "fechas": {"a": {"que": "Cumpleaños de Ana", "dia": 20, "mes": 12, "anual": True}},
        "vencimientos": {"b": {"que": "Spotify", "tipo": "suscripcion", "dia_cobro": 16}},
    }.get(sec, {}))
    monkeypatch.setattr(V, "_salud", lambda d, hoy: {"citas": [{"nombre": "Dentista", "fecha": "2027-01-10"}]})
    monkeypatch.setattr(V, "_viajes", lambda d, hoy: [])
    at = V.atencion(d, hoy)
    pr = V.proximos(d, hoy)
    assert [x["que"] for x in at] == ["Cobro de Spotify"]                          # lo urgente, como antes
    assert [x["que"] for x in pr] == ["Cobro de Spotify", "Cumpleaños de Ana", "Dentista"]
    jsx = (RAIZ / "app_cel" / "src" / "vida.jsx").read_text(encoding="utf-8")
    assert "(v && v.proximos)" in jsx


def test_inicio_manda_los_recordatorios_aunque_falten_semanas():
    """Inicio › Notas: «cancelar Amazon Prime» a 23 días no llegaba porque /cel/inicio cortaba en 36 h."""
    pin = (RAIZ / "nucleo" / "pin.py").read_text(encoding="utf-8")
    assert '"recordatorios": [{"id": r["id"], "tipo": "recordatorio"' in pin
    assert 'r["tipo"] == "recordatorio" and r["cuando"] > ahora - 5]' in pin
    jsx = (RAIZ / "app_cel" / "src" / "vida.jsx").read_text(encoding="utf-8")
    assert "viene.recordatorios || viene.pendientes" in jsx
