"""POST /app/reflejo (nube/servidor.py) y la parte que piensa (nucleo/reflejo.py): se guarda con su fecha, no gasta
de nuevo al abrirlo, al modelo solo le llegan agregados, cada nube ve solo lo suyo y el modelo lo decide la misma
función de siempre."""
import io
import json
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))
sys.path.insert(0, str(RAIZ))

AHORA = time.time()


@pytest.fixture
def S(tmp_path, monkeypatch):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    import servidor
    monkeypatch.setattr(servidor, "DB", tmp_path / "eventos.db")
    monkeypatch.setattr(servidor, "_wal", [False])
    return servidor


def sembrar(S, n=12, texto="pon mi playlist de estudio", **k):
    S.guardar_eventos([{"id": f"{texto[:6]}-{i}-{k.get('origen', 'cel')}", "t": AHORA - 3600 * (i + 1), "origen": "cel",
                        "texto": texto, "via": "rapido", "acciones": "spotify_reproducir",
                        "respuesta": "SECRETO-DE-LA-RESPUESTA", **k} for i in range(n)])


def modelo_ok(vistos):
    def pedir(datos):
        vistos.append(datos)
        return {"ok": True, "se_nota": [{"t": "La música es de lo primero que pides en el periodo", "ejemplo": "«pon mi playlist de estudio»"}] * 3,
                "cuatro_d": {}}
    return pedir


def test_se_guarda_con_su_fecha_y_no_gasta_al_abrirlo(S):
    sembrar(S)
    vistos = []
    r, cod = S.reflejo_app({"accion": "ver", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    assert cod == 200 and r["reflejo"] is None and r["ordenes"] == 12 and vistos == []     # ver no genera
    r, cod = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    assert cod == 200 and r["reflejo"]["generado"] == AHORA and len(vistos) == 1
    assert r["reflejo"]["se_nota"][0]["t"].startswith("La música")
    r2, _ = S.reflejo_app({"accion": "ver", "periodo": "3m"}, modelo_ok(vistos), AHORA + 60)
    assert r2["reflejo"] == r["reflejo"] and len(vistos) == 1                              # abrirlo no vuelve a gastar
    r3, _ = S.reflejo_app({"accion": "ver", "periodo": "6m"}, modelo_ok(vistos), AHORA)
    assert r3["reflejo"] is None                                                           # cada periodo, el suyo


def test_volver_a_generar_cambia_la_pregunta(S):
    sembrar(S)
    a, _ = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok([]), AHORA)
    b, _ = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok([]), AHORA + 5)
    assert a["reflejo"]["pregunta"] != b["reflejo"]["pregunta"] and b["reflejo"]["vuelta"] == 1


def test_al_modelo_solo_le_llegan_agregados(S):
    sembrar(S)
    sembrar(S, 4, "mándale un correo a Ramiro con el contrato", herramientas="correo_mandar", acciones="")
    sembrar(S, 4, "comí tres tacos al pastor", herramientas="vida", acciones="")
    vistos = []
    r, _ = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    crudo = json.dumps(vistos[0], ensure_ascii=False)
    for no in ("SECRETO-DE-LA-RESPUESTA", "Ramiro", "contrato", "tacos", "Salud", '"id"', '"t":'):
        assert no not in crudo, no
    assert "SECRETO-DE-LA-RESPUESTA" not in json.dumps(r, ensure_ascii=False)
    assert "respuesta" not in S._REFLEJO_COLUMNAS                 # lo que Ónix contestó ni se lee de la tabla


def test_sin_modelo_el_reflejo_sale_igual(S):
    sembrar(S)
    def truena(datos):
        raise OSError("sin red")
    r, cod = S.reflejo_app({"accion": "generar", "periodo": "3m"}, truena, AHORA)
    assert cod == 200 and r["reflejo"]["fuente"] == "reglas" and len(r["reflejo"]["se_nota"]) >= 2
    r, cod = S.reflejo_app({"accion": "generar", "periodo": "3m"}, lambda d: {"ok": False, "error": "sin cerebro"}, AHORA)
    assert cod == 200 and r["reflejo"]["fuente"] == "reglas"


def test_con_pocas_ordenes_no_se_le_pregunta_al_modelo(S):
    sembrar(S, 3)
    vistos = []
    r, cod = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    assert cod == 200 and vistos == [] and r["reflejo"]["cifras"]["total"] == 3


def test_tope_de_veces_al_dia(S):
    sembrar(S)
    vistos = []
    for i in range(S.REFLEJO_AL_DIA):
        assert S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA + i)[1] == 200
    r, cod = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA + 99)
    assert cod == 429 and len(vistos) == S.REFLEJO_AL_DIA and r["reflejo"] is not None    # el guardado se sigue viendo
    assert "Mañana" in r["error"]


def test_periodo_raro_400(S):
    assert S.reflejo_app({"accion": "generar", "periodo": "'; DROP TABLE eventos"}, modelo_ok([]), AHORA)[1] == 400


def test_un_cliente_solo_ve_lo_suyo(S, tmp_path, monkeypatch):
    """Cada cliente tiene su propia nube (su usuario de Linux, su base). El reflejo sale de la base de ESA nube."""
    sembrar(S, 12, "ensaya la presentación de la expo")
    de_ana, _ = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok([]), AHORA)
    monkeypatch.setattr(S, "DB", tmp_path / "otra_nube.db")
    monkeypatch.setattr(S, "_wal", [False])
    vistos = []
    de_beto, _ = S.reflejo_app({"accion": "ver", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    assert de_beto["reflejo"] is None and de_beto["ordenes"] == 0
    de_beto, _ = S.reflejo_app({"accion": "generar", "periodo": "3m"}, modelo_ok(vistos), AHORA)
    assert de_beto["reflejo"]["cifras"]["total"] == 0 and "expo" not in json.dumps(de_beto, ensure_ascii=False)
    assert de_ana["reflejo"]["cifras"]["total"] == 12


def test_el_guardado_no_se_lee_con_el_token_de_una_compu(S):
    assert "reflejo:uso".startswith(S._RESERVADAS) and "reflejo:mes".startswith(S._RESERVADAS)


def _peticion(S, ruta, cuerpo, cabeceras):
    h = S.Manejador.__new__(S.Manejador)
    crudo = json.dumps(cuerpo).encode()
    h.path, h.rfile, h.wfile = ruta, io.BytesIO(crudo), io.BytesIO()
    h.headers = {"Content-Length": str(len(crudo)), "Host": "ana.onixpin.com", **cabeceras}
    h.request_version, h.requestline, h.command = "HTTP/1.1", "POST " + ruta, "POST"
    h.client_address = ("203.0.113.9", 1)
    salida = {"codigo": None}
    h.send_response = lambda c, *a: salida.__setitem__("codigo", c)
    h.send_header = lambda *a: None
    h.end_headers = lambda: None
    h._do_POST()
    return salida["codigo"], h.wfile.getvalue().decode()


def test_la_ruta_pide_la_sesion_de_la_app(S, monkeypatch):
    sembrar(S)
    S.CFG.setdefault("token", "t-nube")
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    codigo, texto = _peticion(S, "/app/reflejo", {"accion": "ver", "periodo": "3m"}, {})
    # sin sesión contesta la página de entrar (o un 401/403), nunca datos
    assert '"reflejo"' not in texto and '"ordenes"' not in texto and "playlist" not in texto
    assert codigo in (401, 403) or "<html" in texto.lower()
    # ni con el token con el que las compus suben eventos: es solo de la app, con su sesión
    codigo, texto = _peticion(S, "/app/reflejo", {"accion": "ver"}, {"Authorization": "Bearer t-nube"})
    assert '"reflejo"' not in texto and '"ordenes"' not in texto
    # y con sesión pero desde otra página (otra web con tu galleta), tampoco
    monkeypatch.setattr(S.Manejador, "_panel_ok", lambda self: True)
    codigo, texto = _peticion(S, "/app/reflejo", {"accion": "ver"}, {"Origin": "https://beto.onixpin.com", "X-Onix": "1"})
    assert codigo == 403 and '"reflejo"' not in texto
    codigo, texto = _peticion(S, "/app/reflejo", {"accion": "ver", "periodo": "3m"}, {"Origin": "https://ana.onixpin.com", "X-Onix": "1"})
    assert codigo == 200 and json.loads(texto)["ordenes"] == 12


# ------------------------------------------------------------------ la parte que piensa (nucleo/reflejo.py)
class Jarvis:
    def __init__(self, texto):
        self.texto, self.vistos = texto, []

    def redactar(self, prompt, sistema, modelo=None, timeout=300, imagen_b64=None):
        self.vistos.append({"prompt": prompt, "sistema": sistema, "modelo": modelo})
        return self.texto


def test_el_modelo_lo_decide_la_funcion_de_siempre():
    from nucleo import programador as PG
    from nucleo import reflejo as RN
    cfg_raro = {"modelo": "opus", "modelo_programa": "opus", "modelos_subagentes": {"mecanico": "opus"}}
    assert RN.modelo(cfg_raro, es_dueno=False) == PG.para_cliente(PG.modelos(cfg_raro, None, False))["mecanico"]
    assert RN.modelo(cfg_raro, es_dueno=False) in ("sonnet", "haiku")       # cliente o invitado: aunque su config diga Opus
    assert RN.modelo({}, es_dueno=True) == PG.modelos({}, None, True)["mecanico"]


def test_observar_manda_solo_lo_permitido_y_entiende_el_json():
    from nucleo import reflejo as RN
    j = Jarvis('Claro:\n{"se_nota": [{"t": "Pides música al empezar a estudiar", "ejemplo": "«pon mi playlist»"}], "cuatro_d": {}}')
    datos = {"ordenes": 20, "temas": {"Música y videos": 100}, "eventos": [{"texto": "NO-DEBE-SALIR"}], "respuesta": "NO-DEBE-SALIR"}
    r = RN.observar(j, {}, datos, es_dueno=False)
    assert r["ok"] and r["se_nota"][0]["ejemplo"] == "«pon mi playlist»"
    assert "NO-DEBE-SALIR" not in j.vistos[0]["prompt"] and j.vistos[0]["modelo"] in ("sonnet", "haiku")
    assert "costo" not in json.dumps(r) and "modelo" not in r               # a nadie se le enseña con qué ni cuánto


def test_observar_falla_sin_tronar():
    from nucleo import reflejo as RN
    assert RN.observar(None, {}, {"ordenes": 9}, es_dueno=False) == {"ok": False, "error": "sin cerebro"}
    assert not RN.observar(Jarvis("no pude"), {}, {"ordenes": 9}, es_dueno=False)["ok"]
    assert not RN.observar(Jarvis(None), {}, {"ordenes": 9}, es_dueno=False)["ok"]
    assert not RN.observar(Jarvis("{}"), {}, {"ordenes": 0}, es_dueno=False)["ok"]


def test_si_falta_reflejo_py_la_nube_arranca_y_lo_dice(S, monkeypatch):
    """Una nube actualizada con un onix-admin de antes no trae reflejo.py: no debe dar Error 502, solo avisar."""
    monkeypatch.setattr(S, "RF", None)
    r, cod = S.reflejo_app({"accion": "ver"}, modelo_ok([]), AHORA)
    assert cod == 503 and "actualización" in r["error"]
    fuente = (RAIZ / "nube" / "servidor.py").read_text(encoding="utf-8")
    assert "except ImportError" in fuente.split("import reflejo as RF", 1)[1][:200]
