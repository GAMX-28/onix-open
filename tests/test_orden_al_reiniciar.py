"""«Actualízate y reiníciate» desde la app: al regresar, la orden queda «Hecho» con un «ya me reinicié»."""
import time

from nucleo import progreso as PR


def test_la_orden_regresa_como_hecha(tmp_path, monkeypatch):
    monkeypatch.setattr(PR, "_archivo_reinicio", lambda: tmp_path / "orden.json")
    PR._reiniciar()
    oid = PR.nueva("actualízate")
    PR.paso(oid, "p1", "Bash", {"command": "git fetch origin"})
    PR.fin_paso(oid, "p1")
    assert PR.guardar_para_reinicio(oid)
    PR._reiniciar()                                   # se murió el proceso
    assert PR.leer(oid) is None
    assert PR.al_arrancar("Listo, ya me reinicié") == oid
    d = PR.leer(oid)
    assert d["estado"] == "listo" and "ya me reinicié" in d["respuesta"] and d["pasos"] >= 1
    assert not (tmp_path / "orden.json").exists()


def test_vieja_no_se_retoma(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(PR, "_archivo_reinicio", lambda: tmp_path / "orden.json")
    (tmp_path / "orden.json").write_text(json.dumps({"id": "x", "inicio": 1, "t": time.time() - 3600}))
    assert PR.al_arrancar("hola") is None
