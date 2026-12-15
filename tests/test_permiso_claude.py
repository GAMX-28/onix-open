"""El aviso de permiso de Claude Code en la isla se quita solo cuando lo contestas en la terminal (el hook se corta),
cuando llega un plan nuevo de la misma sesión o cuando la sesión se queda esperando que le escribas; y «Quitar aviso»
lo quita sin contestar. Antes se quedaba pegado hasta media hora y no había cómo quitarlo."""
import sys
import threading
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402


class _Puente:
    def __init__(self):
        self.enviados = []

    def enviar(self, **m):
        self.enviados.append(m)


def _cerebro():
    yo = types.SimpleNamespace(puente=_Puente(), sesiones={}, cel=None, _permiso_seq=0, _candado_sesiones=threading.Lock(),
                               estados=[])
    yo.estado = lambda *a, **k: yo.estados.append(a)
    yo._mandar_sesiones = lambda: None
    return yo


def _pedir(yo, datos, sigue=None):
    """Corre permiso_claude en un hilo, como cuando llega el hook. Regresa (hilo, salida)."""
    salida = {}
    h = threading.Thread(target=lambda: salida.update(r=app.Cerebro.permiso_claude(yo, datos, sigue)), daemon=True)
    h.start()
    for _ in range(100):                                   # hasta que el aviso llegó a la isla
        if any(m.get("tipo") == "permiso" for m in yo.puente.enviados):
            break
        time.sleep(0.02)
    return h, salida


PLAN = {"session_id": "s1", "cwd": "/x/revision-m2", "tool_name": "ExitPlanMode", "tool_input": {"plan": "1. hacer algo"}}


def _fin(yo):
    return [m["id"] for m in yo.puente.enviados if m.get("tipo") == "permiso_fin"]


def test_se_quita_cuando_claude_code_corta_el_hook():
    yo = _cerebro()
    vivo = {"si": True}
    h, salida = _pedir(yo, PLAN, lambda: vivo["si"])
    aviso = next(m for m in yo.puente.enviados if m.get("tipo") == "permiso")
    assert aviso["cc"] and "terminó su plan" in aviso["texto"] and not _fin(yo)
    vivo["si"] = False                                     # contestaste en la terminal: Claude Code soltó el hook
    h.join(6)
    assert not h.is_alive() and _fin(yo) == [aviso["id"]]
    assert salida["r"] == (None, None)                     # ni sí ni no: Claude Code ya tiene su respuesta
    assert not yo._cc_pendientes


def test_un_plan_nuevo_quita_el_aviso_del_anterior():
    yo = _cerebro()
    h1, _ = _pedir(yo, PLAN)
    primero = next(m for m in yo.puente.enviados if m.get("tipo") == "permiso")
    h2, _ = _pedir(yo, {**PLAN, "tool_input": {"plan": "1. otra cosa"}})
    h1.join(6)
    assert not h1.is_alive() and primero["id"] in _fin(yo)
    assert len(yo._cc_pendientes) == 1                     # solo queda el plan nuevo
    for p in list(yo._cc_pendientes.values()):             # y se suelta para acabar la prueba
        p["en_pc"] = True
        p["ev"].set()
    h2.join(6)


def test_quitar_aviso_no_contesta_y_lo_deja_en_la_terminal():
    yo = _cerebro()
    h, salida = _pedir(yo, {**PLAN, "tool_name": "Bash", "tool_input": {"command": "ls"}})
    aviso = next(m for m in yo.puente.enviados if m.get("tipo") == "permiso")
    assert app.Cerebro.quitar_permiso(yo, aviso["id"]) is True
    h.join(6)
    assert not h.is_alive() and aviso["id"] in _fin(yo) and salida["r"] == (None, None)
    # y uno que ya no existe solo se despinta
    assert app.Cerebro.quitar_permiso(yo, aviso["id"], True) is False
    assert _fin(yo).count(aviso["id"]) == 2


def test_la_sesion_parada_esperando_que_le_escribas_suelta_sus_avisos():
    yo = _cerebro()
    h, _ = _pedir(yo, PLAN)
    time.sleep(1.1)                                        # (un aviso de menos de 1 s es el del propio permiso)
    app.Cerebro._soltar_permisos_claude(yo, "otra")        # otra sesión: no toca nada
    assert h.is_alive()
    app.Cerebro._soltar_permisos_claude(yo, "s1")
    h.join(6)
    assert not h.is_alive() and len(_fin(yo)) == 1


def test_termino_solo_si_no_dejo_nada_corriendo():
    """Claude Code avisa «Stop» al acabar cada respuesta, aunque haya dejado un comando en segundo plano que la va a
    despertar: eso todavía no es «terminó»."""
    assert app._que_dejo_corriendo(None) == "" and app._que_dejo_corriendo([]) == ""
    assert app._que_dejo_corriendo([{"id": "t1", "type": "shell", "status": "running", "command": "pytest"}]) == "un comando"
    assert app._que_dejo_corriendo([{"type": "subagent", "status": "running"}, {"type": "shell", "status": "running"}]) == "2 tareas"
    assert app._que_dejo_corriendo([{"type": "shell", "status": "completed"}]) == ""
    fuente = Path(app.__file__).read_text(encoding="utf-8")
    assert 's["estado"], s["fondo"] = "en segundo plano", fondo' in fuente


def test_un_plan_llega_en_un_solo_aviso_que_se_abre_solo(tmp_path, monkeypatch):
    from nucleo import al_cel as AC
    monkeypatch.setattr(AC, "ARCHIVO", tmp_path / "avisos.json")
    cel = AC.AlCel.__new__(AC.AlCel)
    cel.cfg, cel.captura, cel.avisos, cel._candado = {}, None, [], threading.RLock()
    mandados = []
    cel._push = lambda titulo, texto, id_, tema=None, abrir="/": mandados.append((titulo, abrir))
    plan = "<b>Claude Code</b> en <b>revision-m2</b> terminó su plan y quiere empezar:\n\n" + "paso largo. " * 900
    aid = cel.mandar(plan, html=True, botones=[[("Aprobar plan", "cc:si:1")]], largo=40000)
    assert mandados == [("Claude Code", f"/#aviso-{aid}")]                 # tocar la notificación lleva a ese aviso
    assert len(cel.avisos) == 1 and len(cel.avisos[0]["texto"]) > 9000     # entero, no cortado a 4000
    fuente = Path(app.__file__).read_text(encoding="utf-8")
    assert "largo=40000" in fuente and "({i + 1}/{len(partes)})" not in fuente
