"""Pulso y Tareas automáticas, sin red ni Claude: horarios (con zonas horarias), una sola vez con dos compus,
pausa, topes, tarjeta de permiso en lo que tiene efecto, Pulso que no se repite y 👎 que esconde."""
import asyncio
import threading
import os
import sys
import tempfile
import time
import types
from datetime import datetime
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
os.environ.setdefault("HOME", tempfile.mkdtemp(prefix="onix-test-"))

from nucleo import pulso as PU  # noqa: E402
from nucleo import tareas_prog as TP  # noqa: E402


class _Nube:
    """La nube de mentiritas: un solo cajón compartido para todas las «compus»."""

    def __init__(self, viva=True):
        self.cajon, self.viva = {}, viva

    def modulo(self):
        ev = types.ModuleType("nucleo.eventos")
        ev.destino = lambda: ("https://nube.prueba", "token") if self.viva else (None, None)

        def compartido(clave, valor=None, espera=5):
            if valor is None:
                return self.cajon.get(clave)
            self.cajon[clave] = valor
            return True
        ev.compartido = compartido
        ev.pedir = lambda ruta, espera=8: {"valor": self.cajon.get(ruta.split("clave=")[-1])}
        return ev


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    nube = _Nube()
    ev = nube.modulo()
    import nucleo
    monkeypatch.setitem(sys.modules, "nucleo.eventos", ev)
    monkeypatch.setattr(nucleo, "eventos", ev, raising=False)   # si otra prueba ya importó el de verdad
    monkeypatch.setattr(TP, "ARCHIVO", tmp_path / "a" / "tareas_prog.json")
    monkeypatch.setattr(TP, "_sincronizar_luego", lambda: None)
    corridas = []
    monkeypatch.setattr(TP, "EJECUTOR", lambda t, prueba=False: corridas.append((t["nombre"], prueba)) or "ok")
    monkeypatch.setattr(PU, "ARCHIVO", tmp_path / "a" / "pulso.json")
    yield types.SimpleNamespace(nube=nube, corridas=corridas, tmp=tmp_path)
    import threading                                   # lo que sube a la nube en segundo plano no se pasa a otra prueba
    for h in threading.enumerate():
        if h.name.startswith(("pulso-", "tareas-", "tarea-")):
            h.join(timeout=5)


def _tarea(**k):
    """Una tarea creada «hace mucho» (para que su primera vez no se salte por recién creada)."""
    t = TP.crear({"nombre": "Prueba", "orden": "dime algo", **k})
    d = TP._leer()
    d["tareas"][t["id"]]["creada"] = 0
    TP._escribir(d)
    return d["tareas"][t["id"]]


# ------------------------------------------------------------------ horarios
def test_diario_laborables_semanal():
    lun = datetime(2026, 11, 2, 7, 0)                       # lunes
    assert TP.proxima({"frecuencia": "diario", "hora": "08:00"}, lun) == datetime(2026, 11, 2, 8, 0)
    assert TP.proxima({"frecuencia": "diario", "hora": "06:00"}, lun) == datetime(2026, 11, 3, 6, 0)
    vie_noche = datetime(2026, 11, 6, 22, 0)
    assert TP.proxima({"frecuencia": "laborables", "hora": "09:00"}, vie_noche) == datetime(2026, 11, 9, 9, 0)
    assert TP.proxima({"frecuencia": "semanal", "dias": [6], "hora": "19:00"}, lun) == datetime(2026, 11, 8, 19, 0)
    assert TP.proxima({"frecuencia": "diario", "hora": "08:00", "activa": False}, lun) is None


def test_mensual_y_ultimo_dia():
    t = {"frecuencia": "mensual", "dia_mes": 1, "hora": "09:00"}
    assert TP.proxima(t, datetime(2026, 11, 4)) == datetime(2026, 12, 1, 9, 0)
    t31 = {"frecuencia": "mensual", "dia_mes": 31, "hora": "09:00"}
    assert TP.proxima(t31, datetime(2026, 11, 4)) == datetime(2026, 11, 30, 9, 0)   # noviembre tiene 30
    assert TP.proxima(t31, datetime(2027, 2, 2)) == datetime(2027, 2, 28, 9, 0)
    ult = {"frecuencia": "mensual", "dia_mes": "ultimo", "hora": "20:00"}
    assert TP.proxima(ult, datetime(2028, 2, 1)) == datetime(2028, 2, 29, 20, 0)     # bisiesto


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="sin tzset en esta plataforma")
@pytest.mark.parametrize("zona", ["America/Mexico_City", "America/Tijuana", "Europe/Madrid", "Asia/Tokyo",
                                  "America/New_York"])
def test_zonas_horarias(zona, monkeypatch, entorno):
    """La hora es la de la compu que la corre (tu hora local), aunque cambie el horario de verano."""
    monkeypatch.setenv("TZ", zona)
    time.tzset()
    try:
        t = _tarea(frecuencia="diario", hora="08:00")
        # 1 nov 2026: termina el horario de verano en EE. UU.
        assert TP.proxima(t, datetime(2026, 11, 1, 0, 30)) == datetime(2026, 11, 1, 8, 0)
        assert TP.slot_pendiente(t, datetime(2026, 11, 1, 7, 59), {}) is None
        assert TP.slot_pendiente(t, datetime(2026, 11, 1, 8, 0), {}) == datetime(2026, 11, 1, 8, 0)
        assert TP.slot_pendiente(t, datetime(2026, 11, 1, 9, 30), {}) == datetime(2026, 11, 1, 8, 0)
        assert TP.slot_pendiente(t, datetime(2026, 11, 1, 10, 1), {}) is None              # fuera de la ventana (2 h)
        assert "8:00 am" in TP.frase_cuando(t)
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()


def test_recien_creada_no_corre_la_de_hace_rato(entorno):
    t = TP.crear({"orden": "x", "frecuencia": "diario", "hora": "08:00"})
    ahora = datetime.fromtimestamp(t["creada"])
    hace_rato = ahora.replace(hour=8, minute=0) if ahora.hour >= 8 else None
    if hace_rato and hace_rato < ahora:
        assert TP.slot_pendiente(t, ahora, {}) is None


# ------------------------------------------------------------------ correr una vez
def test_corre_una_sola_vez_aunque_revise_seguido(entorno):
    _tarea(frecuencia="diario", hora="08:00")
    ahora = datetime.now().replace(hour=8, minute=1, second=0, microsecond=0)
    assert TP.revisar(ahora, en_hilo=False) == 1
    assert TP.revisar(ahora, en_hilo=False) == 0
    assert TP.revisar(ahora.replace(minute=30), en_hilo=False) == 0
    assert len(entorno.corridas) == 1


def test_dos_compus_la_corre_solo_una(entorno, monkeypatch):
    """Las dos compus tienen la tarea (vino por la nube); la que llega primero la aparta en la nube."""
    t = _tarea(frecuencia="laborables", hora="09:00")
    copia = TP._leer()
    ahora = datetime(2026, 11, 4, 9, 0, 30)                 # miércoles
    assert TP.revisar(ahora, en_hilo=False) == 1             # compu A
    monkeypatch.setattr(TP, "ARCHIVO", entorno.tmp / "b" / "tareas_prog.json")
    TP._escribir({"tareas": copia["tareas"], "hechas": {}, "cuenta": {}})
    assert TP.revisar(ahora, en_hilo=False) == 0             # compu B: ya estaba apartada
    assert len(entorno.corridas) == 1
    assert any(k.startswith("tp:" + t["id"]) for k in entorno.nube.cajon)


def test_sin_nube_corre_en_la_compu(entorno):
    entorno.nube.viva = False
    _tarea(frecuencia="diario", hora="21:00")
    assert TP.revisar(datetime.now().replace(hour=21, minute=5), en_hilo=False) == 1


def test_pausa_no_corre_y_reanudar_si(entorno):
    t = _tarea(frecuencia="diario", hora="08:00")
    TP.pausar(t["id"], True)
    ahora = datetime.now().replace(hour=8, minute=2, second=0, microsecond=0)
    assert TP.revisar(ahora, en_hilo=False) == 0
    TP.pausar(t["id"], False)
    d = TP._leer(); d["tareas"][t["id"]]["creada"] = 0; TP._escribir(d)
    assert TP.revisar(ahora, en_hilo=False) == 1
    assert [x["activa"] for x in TP.lista()] == [True]


def test_borrar_y_sincronizar(entorno):
    t = _tarea(frecuencia="diario", hora="08:00")
    assert TP.sincronizar()
    assert t["id"] in entorno.nube.cajon[TP.CLAVE_NUBE]
    assert TP.borrar(t["id"])
    assert TP.sincronizar()
    assert entorno.nube.cajon[TP.CLAVE_NUBE][t["id"]].get("borrado")
    assert TP.lista() == []


def test_topes(entorno, monkeypatch):
    monkeypatch.setattr(TP, "MAX_TAREAS", 3)
    for i in range(3):
        TP.crear({"orden": f"cosa {i}"})
    with pytest.raises(ValueError):
        TP.crear({"orden": "una más"})
    monkeypatch.setattr(TP, "MAX_TAREAS", 20)
    monkeypatch.setattr(TP, "MAX_DIA", 2)
    for t in TP.lista():
        d = TP._leer(); d["tareas"][t["id"]].update(creada=0, hora="08:00", frecuencia="diario"); TP._escribir(d)
    assert TP.revisar(datetime.now().replace(hour=8, minute=1), en_hilo=False) == 2
    assert not TP.probar(TP.lista()[0]["id"], en_hilo=False)["ok"]


def test_validacion_y_plantillas(entorno):
    with pytest.raises(ValueError):
        TP.crear({"orden": ""})
    with pytest.raises(ValueError):
        TP.crear({"orden": "x", "hora": "25:00"})
    for p in TP.PLANTILLAS:
        TP.de_plantilla(p["id"])
    r = TP.para_app("haiku")
    assert len(r["tareas"]) == len(TP.PLANTILLAS) and all(x["costo_vez"] > 0 for x in r["tareas"])
    assert all("costo_vez" in x for x in r["plantillas"])
    assert TP.accion_app({"accion": "crear", "plantilla": "nope"})["ok"] is False


def test_probar_ahora_marca_prueba(entorno):
    t = _tarea(nombre="Gastos")
    assert TP.probar(t["id"], en_hilo=False)["ok"]
    assert entorno.corridas == [("Gastos", True)]


# ------------------------------------------------------------------ lo que tiene efecto pregunta
def _permitir(nombre, args, programada):
    from claude_agent_sdk import PermissionResultAllow
    from nucleo import jarvis as J
    preguntas = []
    app = types.SimpleNamespace(pedir_permiso=lambda desc, origen: preguntas.append(desc) or False)
    j = types.SimpleNamespace(app=app, origen="app", _estado_principal={}, _en_programada=programada)
    r = asyncio.run(J.Jarvis._permitir(j, nombre, args, None, j._estado_principal))
    return "pregunta" if preguntas else ("ok" if isinstance(r, PermissionResultAllow) else "niega")


@pytest.mark.parametrize("nombre,args", [
    ("mcp__onix__whatsapp_mensaje", {"contacto": "mamá", "texto": "ya pagué la renta"}),
    ("Bash", {"command": "echo hola > ~/x.txt"}),
    ("mcp__onix__teclas", {"teclas": "ctrl+s"}),
    ("mcp__onix__tareas_automaticas", {"accion": "crear", "orden": "x"}),
])
def test_tarea_automatica_con_efecto_llega_como_tarjeta(nombre, args):
    pytest.importorskip("claude_agent_sdk")
    assert _permitir(nombre, args, True) == "pregunta"


@pytest.mark.parametrize("nombre,args", [
    ("mcp__onix__pulso", {"accion": "ver"}), ("mcp__onix__gastos", {}), ("Bash", {"command": "ls ~"})])
def test_tarea_automatica_que_solo_lee_no_pregunta(nombre, args):
    pytest.importorskip("claude_agent_sdk")
    assert _permitir(nombre, args, True) == "ok"


# ------------------------------------------------------------------ Pulso
def _tarjetas_falsas(monkeypatch, cuenta):
    def generar(cerebro=None, cfg=None, ahora=None):
        cuenta.append(1)
        return [PU._t("agenda", "3 cosas hoy"), PU._t("clima", "19° y nublado"), PU._t("idea", "Llama a Ana"),
                PU._t("correo", "2 correos importantes")]
    monkeypatch.setattr(PU, "generar", generar)


def test_pulso_no_se_repite(entorno, monkeypatch):
    cuenta = []
    _tarjetas_falsas(monkeypatch, cuenta)
    d = PU.hoy(None, {})
    assert d["total"] == 4 and len(d["tarjetas"]) == 4 and not d["fin"]
    PU.hoy(None, {})
    assert len(cuenta) == 1                                    # el mismo día no se vuelve a armar
    for x in d["tarjetas"]:
        PU.visto(x["id"])
    time.sleep(0.05)
    d2 = PU.hoy(None, {})
    assert d2["tarjetas"] == [] and d2["fin"]                  # «Eso es todo por hoy»
    assert PU.aviso(d2) == ""


def test_pulso_vistas_de_otra_compu(entorno, monkeypatch):
    _tarjetas_falsas(monkeypatch, [])
    from datetime import date
    clima = PU._t("clima", "19° y nublado")["id"]
    entorno.nube.cajon["pulso:vistas:" + date.today().isoformat()] = [clima]
    assert "clima" not in [x["tipo"] for x in PU.hoy(None, {})["tarjetas"]]


def test_ver_si_hay_algo_nuevo(entorno, monkeypatch):
    # ya viste todo; al «Ver si hay algo nuevo» lo que cambió vuelve a salir y lo igual no
    textos = {"clima": "19° y nublado"}
    monkeypatch.setattr(PU, "generar", lambda cerebro=None, cfg=None, ahora=None: [
        PU._t("agenda", "3 cosas hoy"), PU._t("clima", textos["clima"])])
    for x in PU.hoy(None, {})["tarjetas"]:
        PU.visto(x["id"])
    time.sleep(0.05)
    assert PU.accion_app({"accion": "actualizar"})["tarjetas"] == []
    textos["clima"] = "25° y soleado"
    d = PU.accion_app({"accion": "actualizar"})
    assert [x["tipo"] for x in d["tarjetas"]] == ["clima"]


def test_pulgar_abajo_esconde_ese_tipo(entorno, monkeypatch):
    _tarjetas_falsas(monkeypatch, [])
    PU.votar("clima", -1)
    d = PU.hoy(None, {})
    assert "clima" not in [x["tipo"] for x in d["tarjetas"]]
    assert {"tipo": "clima", "titulo": "Clima"} in d["ocultos"]
    PU.votar("clima", 1); PU.accion_app({"accion": "voto", "tipo": "clima", "valor": 1})
    assert "clima" in [x["tipo"] for x in PU.hoy(None, {})["tarjetas"]]


def test_no_me_muestres_esto_y_volver(entorno, monkeypatch):
    _tarjetas_falsas(monkeypatch, [])
    PU.accion_app({"accion": "ocultar", "tipo": "idea"})
    assert "idea" not in [x["tipo"] for x in PU.hoy(None, {})["tarjetas"]]
    r = PU.accion_app({"accion": "mostrar", "tipo": "idea"})
    assert "idea" in [x["tipo"] for x in r["tarjetas"]]


def test_voz_no_lee_detalles_del_correo(entorno, monkeypatch):
    monkeypatch.setattr(PU, "generar", lambda *a, **k: [
        PU._t("correo", "2 correos importantes sin leer", ["De: banco@x.com · Tu NIP es 1234"])])
    texto = PU.texto_voz(PU.hoy(None, {}))
    assert "2 correos" in texto and "banco" not in texto and "NIP" not in texto


def test_pulso_ordena_por_gusto(entorno, monkeypatch):
    _tarjetas_falsas(monkeypatch, [])
    for _ in range(3):
        PU.votar("idea", 1)
    orden = [x["tipo"] for x in PU.ordenar(PU.generar())]
    assert orden.index("idea") < orden.index("clima")


def test_cambiar_de_ciudad_rehace_el_clima_de_hoy(entorno, monkeypatch):
    """Valeria puso Sankt Moritz y el Resumen de hoy seguía con Querétaro: las tarjetas se arman una vez al día."""
    import json
    from nucleo import clima as CL, rutas
    conf = entorno.tmp / "config.json"
    monkeypatch.setattr(rutas, "dato", lambda n: entorno.tmp / n)
    monkeypatch.setattr(CL, "pulso", lambda c, ahora=None: f"En {c['nombre']} hay 10 grados")
    cfg = {}
    assert PU.hoy(cfg=cfg)["tarjetas"][0]["texto"] == "En Querétaro hay 10 grados"
    cfg["ciudad"] = {"nombre": "Sankt Moritz", "lat": 46.50, "lon": 9.84}      # el cfg en memoria ya cambió
    assert [t["texto"] for t in PU.hoy(cfg=cfg)["tarjetas"] if t["tipo"] == "clima"] == ["En Sankt Moritz hay 10 grados"]
    PU.hoy(cfg={}, nuevo=True)
    conf.write_text(json.dumps({"ciudad": cfg["ciudad"]}))                      # o solo el archivo (cfg viejo)
    cfg = {}
    assert [t["texto"] for t in PU.hoy(cfg=cfg)["tarjetas"] if t["tipo"] == "clima"] == ["En Sankt Moritz hay 10 grados"]
