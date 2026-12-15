"""«Volver a transcribir»: el audio guardado entra otra vez a la fila con su fecha y, al quedar, la anterior se va."""
import json
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))

from nucleo import grabadora as G  # noqa: E402


@pytest.fixture
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    import servidor
    db = tmp_path / "t.db"

    @contextmanager
    def con():
        c = sqlite3.connect(db)
        c.row_factory = sqlite3.Row
        c.execute("CREATE TABLE IF NOT EXISTS compartido (clave TEXT PRIMARY KEY, t REAL, valor TEXT)")
        try:
            yield c
            c.commit()
        finally:
            c.close()
    monkeypatch.setattr(servidor, "con", con)
    monkeypatch.setattr(servidor, "SUBIDAS", tmp_path / "subidas")
    servidor.mandados = []
    monkeypatch.setattr(servidor, "mandar_a_procesar", lambda tid: servidor.mandados.append(tid))
    return servidor


def _biblioteca(S, monkeypatch, audio=b"x" * 50000, detalle=True):
    d = {"id": "abc123def0", "titulo": "Tiempo real", "inicio": 1794500000.0,
         "datos": {"grabada_como": "IoT", "plantilla": "clase", "origen": "iphone"}}

    def pedir(ruta, espera=120):
        if ruta.startswith("/api/grabacion/"):
            return json.dumps(d if detalle else None).encode(), "application/json"
        return audio, "audio/mp4"
    monkeypatch.setattr(S, "de_la_biblioteca", pedir)


def test_entra_a_la_fila_con_su_fecha_su_plantilla_y_a_cual_reemplaza(S, monkeypatch):
    _biblioteca(S, monkeypatch)
    v = S.volver_a_transcribir("abc123def0")
    assert v["reemplaza"] == "abc123def0" and v["otra_vez"] is True
    assert v["nombre"] == "Tiempo real"                  # su título, no «como se grabó» (que suele ser «Grabación»)
    assert v["inicio_original"] == 1794500000.0 and v["plantilla_original"] == "clase" and v["origen_original"] == "iphone"
    assert (S.SUBIDAS / v["id"]).read_bytes() == b"x" * 50000
    otra = S.volver_a_transcribir("abc123def0")          # dos toques: no se manda dos veces
    assert otra["id"] == v["id"] and len(list(S.SUBIDAS.glob("*.json"))) == 1


def test_sin_audio_o_sin_grabacion_dice_por_que(S, monkeypatch):
    _biblioteca(S, monkeypatch, audio=b"")
    with pytest.raises(RuntimeError, match="ya no tiene su audio"):
        S.volver_a_transcribir("abc123def0")
    _biblioteca(S, monkeypatch, detalle=False)
    with pytest.raises(RuntimeError, match="no aparece"):
        S.volver_a_transcribir("abc123def0")
    with pytest.raises(RuntimeError):
        S.volver_a_transcribir("../../etc")


def test_la_anterior_se_va_a_la_papelera_solo_cuando_la_nueva_quedo(S, monkeypatch):
    pedidos = []
    monkeypatch.setattr(S._BackendMCP, "_http", lambda self, url, cuerpo=None, extra=None, espera=90: pedidos.append((url, cuerpo)))
    base = {"id": "a" * 12, "reemplaza": "abc123def0", "gid": "fff000aaa1"}
    assert not S.reemplazar_si_toca({**base, "etapa": "transcribiendo"})
    assert not S.reemplazar_si_toca({**base, "etapa": "error"})
    assert not S.reemplazar_si_toca({**base, "etapa": "listo", "gid": "abc123def0"})   # cayó en la misma carpeta
    assert not S.reemplazar_si_toca({**base, "etapa": "listo", "gid": None})
    assert not S.reemplazar_si_toca({"id": "b" * 12, "etapa": "listo", "gid": "fff000aaa1"})   # una grabación normal
    assert not S.reemplazar_si_toca({**base, "etapa": "listo", "sin_notas": "claude"})   # la nueva salió peor
    assert pedidos == []
    assert S.reemplazar_si_toca({**base, "etapa": "listo", "sin_notas": ""})
    assert pedidos == [(S.BIBLIOTECA + "/api/papelera", {"id": "abc123def0"})]
    assert not S.reemplazar_si_toca({**base, "etapa": "listo", "reemplazada": True})   # una sola vez
    assert len(pedidos) == 1


def test_la_grabadora_toma_la_fecha_del_trabajo_y_la_recuerda(tmp_path):
    trabajo = {"otra_vez": True, "reemplaza": "abc123def0", "inicio_original": 1794500000.0, "plantilla_original": "clase",
               "etapa": "recibido", "nombre": "IoT"}
    veces = []

    def pedir(clave):
        veces.append(clave)
        return trabajo
    otra = G.datos_de_otra_vez(tmp_path, "a" * 12, pedir)
    assert otra == {"reemplaza": "abc123def0", "inicio_original": 1794500000.0, "plantilla_original": "clase"}
    assert G.datos_de_otra_vez(tmp_path, "a" * 12, lambda c: 1 / 0) == otra and len(veces) == 1   # tras un reinicio, del archivo


def test_una_grabacion_normal_no_cambia(tmp_path):
    assert G.datos_de_otra_vez(tmp_path, "", lambda c: 1 / 0) == {}
    assert G.datos_de_otra_vez(tmp_path, "a" * 12, lambda c: {"etapa": "recibido"}) == {}
    assert G.datos_de_otra_vez(tmp_path, "a" * 12, lambda c: None) == {}
    assert not (tmp_path / "otra_vez.json").exists()


def test_la_app_lo_ofrece_solo_si_hay_audio():
    fuente = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "pantallas.jsx").read_text(encoding="utf-8")
    assert 'api("/app/retranscribir", { id: g.id })' in fuente
    assert 'g && g.audio && <div className="lista" style={{ marginTop: 18 }}>\n          <Fila t="Volver a transcribir"' in fuente


def test_si_las_notas_nuevas_no_salen_se_queda_con_las_de_antes(tmp_path):
    vieja = tmp_path / "2026-11-13 09.00 - Tiempo real"
    vieja.mkdir()
    (vieja / "datos.json").write_text(json.dumps({"titulo": "Tiempo real", "resumen": "Se vio soft, firm y hard.",
                                                  "pendientes": [{"que": "tarea"}], "fotos": ["a.jpg"], "sin_notas": True}),
                                      encoding="utf-8")
    datos = G.notas_de_la_anterior("abc123def0", {"carpeta": str(vieja)})
    assert datos["titulo"] == "Tiempo real" and datos["resumen"] and datos["notas_de_antes"] is True
    assert "fotos" not in datos and "sin_notas" not in datos
    assert G.notas_de_la_anterior("abc123def0", {"carpeta": str(tmp_path / "no-existe")}) is None
    (vieja / "datos.json").write_text("{}", encoding="utf-8")            # la anterior tampoco tenía notas
    assert G.notas_de_la_anterior("abc123def0", {"carpeta": str(vieja)}) is None
    fuente = Path(G.__file__).read_text(encoding="utf-8")
    assert 'datos.get("pendientes") and not datos.get("notas_de_antes")' in fuente     # no duplica pendientes


def test_una_etapa_larga_sigue_avisando_para_que_la_nube_no_la_mande_dos_veces():
    import threading
    from nucleo import trabajos_cel as TC

    class Gr:
        _latido = None
    g, ultima, dichos, listo = Gr(), {"e": "voces", "pct": 75}, [], threading.Event()

    def dormir(s):
        if len(dichos) >= 2:
            ultima["e"] = "listo"
            listo.set()

    assert G.latir(g, "", ultima) is None                          # una grabación de la compu no avisa a nadie
    G.latir(g, "a" * 12, ultima, cada=300, reportar=lambda t, e, p: dichos.append((t, e, p)), dormir=dormir)
    assert listo.wait(3) and dichos == [("a" * 12, "voces", 75)] * 2
    TC._ultimo["b" * 12] = ("voces", 75)                           # lo mismo que ya se mandó: sigo() lo manda igual
    visto = []
    original, TC.reportar = TC.reportar, lambda t, e, p=None, **k: visto.append((t, e, p, "b" * 12 in TC._ultimo))
    try:
        TC.sigo("b" * 12, "voces", 75)
    finally:
        TC.reportar = original
    assert visto == [("b" * 12, "voces", 75, False)]               # borró el «ya lo mandé» antes de reportar
