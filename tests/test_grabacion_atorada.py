"""Si la compu que procesaba una grabación se reinicia a la mitad, la nube la vuelve a mandar sola una vez; si se
atora otra vez, queda en error con su botón de Reintentar."""
import json
import pathlib
import sys
import time

RAIZ = pathlib.Path(__file__).parent.parent


def test_atorada_se_reintenta_sola_una_vez(tmp_path, monkeypatch):
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S
    monkeypatch.setattr(S, "SUBIDAS", tmp_path)
    estado = {}
    monkeypatch.setattr(S, "poner_trabajo", lambda tid, **c: estado.setdefault(tid, {"id": tid}).update(c) or estado[tid])
    mandados = []
    monkeypatch.setattr(S, "mandar_a_procesar", lambda tid: mandados.append(tid))
    (tmp_path / "t1").write_bytes(b"audio")
    viejo = {"id": "t1", "etapa": "transcribiendo", "t": time.time() - 30 * 60, "creado": 1}

    class Fila(dict):
        pass

    class Con:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, *a):
            class R:
                def fetchall(_s): return [Fila(valor=json.dumps(viejo))]
            return R()
    monkeypatch.setattr(S, "con", lambda: Con())
    v = S.trabajos_recientes()[0]
    time.sleep(0.05)
    assert v["etapa"] == "recibido" and v["auto_reintento"] is True and mandados == ["t1"]
    viejo.update(auto_reintento=True)
    v = S.trabajos_recientes()[0]
    assert v["etapa"] == "error" and "Reinténtalo" in v["error"]


# ------------------------------------------------------------------ la transcripción sigue donde iba (5.03)
def test_la_transcripcion_sigue_donde_iba_tras_un_reinicio(tmp_path):
    from nucleo import grabadora as G
    assert G.leer_parcial(tmp_path, 5400) == ([], 0.0)                       # sin avance guardado: desde cero
    segs = [{"inicio": 0.0, "fin": 12.5, "texto": "Hola", "dudas": []}, {"inicio": 12.5, "fin": 1800.0, "texto": "Gauss", "dudas": []}]
    G.guardar_parcial(tmp_path, 5400, segs, 1800.0)
    assert G.leer_parcial(tmp_path, 5400) == (segs, 1800.0)                  # mismo audio: sigue en el minuto 30
    assert G.leer_parcial(tmp_path, 5400.4)[1] == 1800.0
    assert G.leer_parcial(tmp_path, 3000) == ([], 0.0)                       # otro audio: no se mezcla
    assert not (tmp_path / "transcripcion_parcial.tmp").exists()
    G.guardar_parcial(tmp_path, 5400, segs, 5400)                            # terminada: no se vuelve a transcribir
    assert G.leer_parcial(tmp_path, 5400)[1] == 5400


def test_un_avance_roto_no_tumba_nada(tmp_path):
    from nucleo import grabadora as G
    (tmp_path / G.PARCIAL).write_text("{no es json", encoding="utf-8")
    assert G.leer_parcial(tmp_path, 100) == ([], 0.0)
    (tmp_path / G.PARCIAL).write_text('{"duracion": 100, "hasta": 50, "segmentos": [{"fin": 90, "texto": "x"}]}', encoding="utf-8")
    assert G.leer_parcial(tmp_path, 100) == ([], 0.0)                        # un segmento más allá de «hasta»: no se confía
    (tmp_path / G.PARCIAL).write_text('{"duracion": 100, "hasta": 500, "segmentos": []}', encoding="utf-8")
    assert G.leer_parcial(tmp_path, 100) == ([], 0.0)


def test_el_proceso_usa_el_avance():
    from pathlib import Path
    fuente = (Path(__file__).resolve().parent.parent / "nucleo" / "grabadora.py").read_text(encoding="utf-8")
    assert "segmentos, desde = leer_parcial(carpeta, duracion)" in fuente
    assert "resto = para_whisper[int(desde * TASA):]" in fuente
    assert '"inicio": round(float(s.start) + desde, 2)' in fuente             # los tiempos siguen siendo los del audio completo
    assert "guardar_parcial(carpeta, duracion, segmentos, duracion)" in fuente
