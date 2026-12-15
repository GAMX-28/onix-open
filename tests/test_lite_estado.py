"""lite/estado.py: lo que Ónix Lite sabe de tus sesiones de Claude Code, los permisos y el uso, sin ventana.

Son las reglas de la isla de Ónix (app.py) en chico. Claude Code es de mentiras: los avisos se le pasan a mano, como
los manda lite/hook_lite.py."""
import threading
import time

import pytest

from lite import estado as ES
from nucleo import claude_sesiones as CS
from nucleo import uso as U


@pytest.fixture
def lite(tmp_path, monkeypatch):
    """Un Estado con su uso guardado en una carpeta temporal y sin historial de Claude Code. Trae .avisos con todo
    lo que le mandó a la isla."""
    monkeypatch.setattr(U, "CACHE", tmp_path / "uso.json")
    monkeypatch.setattr(CS, "CARPETA", tmp_path / "projects")
    monkeypatch.setattr(ES, "PASO_PERMISO", 0.05)           # los mismos tiempos, en chiquito, para no esperar segundos
    monkeypatch.setattr(ES, "GRACIA_PERMISO", 0.1)
    avisos = []
    e = ES.Estado(avisar=lambda tipo, **datos: avisos.append((tipo, datos)))
    e.avisos = avisos
    return e


def _de(avisos, tipo):
    return [d for t, d in avisos if t == tipo]


def test_una_sesion_trabaja_al_escribirle_y_termina_con_stop(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/Users/x/dev/onix"})
    assert lite.lista()[0]["proyecto"] == "onix" and lite.lista()[0]["estado"] == "trabajando"
    lite.hook("Stop", {"session_id": "a", "cwd": "/Users/x/dev/onix"})
    assert lite.lista()[0]["estado"] == "terminó"
    assert _de(lite.avisos, "aviso")[-1] == {"clase": "listo", "texto": "Claude terminó en onix", "corto": "Claude terminó"}


def test_si_dejo_algo_corriendo_no_dice_que_termino(lite):
    lite.hook("Stop", {"session_id": "a", "cwd": "/x/bot", "background_tasks": [{"type": "shell", "status": "running"}]})
    s = lite.lista()[0]
    assert s["estado"] == "en segundo plano" and s["fondo"] == "un comando"
    assert not _de(lite.avisos, "aviso")


def test_lo_que_ya_acabo_en_segundo_plano_no_cuenta(lite):
    lite.hook("Stop", {"session_id": "a", "cwd": "/x/bot", "background_tasks": [{"type": "shell", "status": "completed"}]})
    assert lite.lista()[0]["estado"] == "terminó"


def test_pararla_con_esc_la_deja_en_pausa(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    lite.hook("Notification", {"session_id": "a", "cwd": "/x/onix", "notification_type": "idle_prompt"})
    assert lite.lista()[0]["estado"] == "en pausa"
    assert not _de(lite.avisos, "aviso")


def test_el_sigo_esperando_despues_de_terminar_no_es_que_te_necesite(lite):
    lite.hook("Stop", {"session_id": "a", "cwd": "/x/onix"})
    lite.hook("Notification", {"session_id": "a", "cwd": "/x/onix", "message": "Claude is waiting for your input"})
    assert lite.lista()[0]["estado"] == "terminó"


def test_un_aviso_de_permiso_la_pone_en_te_espera(lite):
    lite.hook("Notification", {"session_id": "a", "cwd": "/x/onix", "message": "Claude needs your permission to use Bash"})
    assert lite.lista()[0]["estado"] == "te necesita"
    assert _de(lite.avisos, "aviso")[-1]["texto"] == "onix te espera"


def test_al_cerrar_la_sesion_sale_de_la_lista(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    lite.hook("SessionEnd", {"session_id": "a", "cwd": "/x/onix"})
    assert lite.lista() == []


def test_la_que_trabaja_no_se_puede_quitar_y_la_que_termino_si(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    lite.hook("Stop", {"session_id": "b", "cwd": "/x/marbella"})
    assert lite.quitar_sesion("a") is False
    assert lite.quitar_sesion("b") is True
    assert [s["id"] for s in lite.lista()] == ["a"]


def test_la_que_dejo_algo_corriendo_tampoco_se_quita(lite):
    lite.hook("Stop", {"session_id": "a", "cwd": "/x/bot", "background_tasks": [{"type": "subagent"}]})
    assert lite.quitar_sesion("a") is False


def test_la_que_lleva_12_minutos_sin_senales_ya_se_puede_quitar(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    lite.sesiones["a"]["t"] = time.time() - ES.SESION_SIN_ACTIVIDAD - 5
    assert lite.quitar_sesion("a") is True


def test_quitar_las_que_acabaron_deja_solo_las_que_trabajan(lite):
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    lite.hook("Stop", {"session_id": "b", "cwd": "/x/marbella"})
    lite.hook("Stop", {"session_id": "c", "cwd": "/x/bot"})
    assert lite.quitar_las_que_acabaron() == 2
    assert [s["id"] for s in lite.lista()] == ["a"]


def test_la_que_quitaste_no_regresa_del_historial_pero_si_cuando_vuelve_a_trabajar(lite, monkeypatch):
    lite.hook("Stop", {"session_id": "a", "cwd": "/x/onix"})
    lite.quitar_sesion("a")
    viejo = {"a": {"proyecto": "onix", "estado": "terminó", "t": time.time() - 30, "desde": time.time() - 90}}
    monkeypatch.setattr(CS, "escanear", lambda *a, **k: {k2: dict(v) for k2, v in viejo.items()})
    monkeypatch.setattr(CS, "claude_code_abiertos", lambda pid: None)
    lite.revisar_sesiones()
    assert lite.lista() == []
    lite.hook("UserPromptSubmit", {"session_id": "a", "cwd": "/x/onix"})
    assert lite.lista()[0]["estado"] == "trabajando"


def test_las_sesiones_que_ya_estaban_abiertas_salen_del_historial(lite, monkeypatch):
    ahora = time.time()
    monkeypatch.setattr(CS, "escanear", lambda *a, **k: {
        "v": {"proyecto": "mi-proyecto", "estado": "trabajando", "t": ahora - 20, "desde": ahora - 300}})
    monkeypatch.setattr(CS, "claude_code_abiertos", lambda pid: None)
    assert lite.revisar_sesiones() == 1
    assert lite.lista()[0]["proyecto"] == "mi-proyecto" and lite.lista()[0]["estado"] == "trabajando"


def test_sin_ningun_claude_code_abierto_la_que_trabajaba_queda_fuera(lite, monkeypatch):
    ahora = time.time()
    monkeypatch.setattr(CS, "escanear", lambda *a, **k: {
        "v": {"proyecto": "bot", "estado": "trabajando", "t": ahora - 20, "desde": ahora - 300}})
    monkeypatch.setattr(CS, "claude_code_abiertos", lambda pid: 0)       # en Windows sí se sabe cuántos hay
    lite.revisar_sesiones()
    assert lite.lista() == []


def test_solo_ensena_las_seis_mas_recientes(lite):
    for i in range(9):
        lite.hook("Stop", {"session_id": f"s{i}", "cwd": f"/x/p{i}"})
        lite.sesiones[f"s{i}"]["t"] = time.time() - 100 + i
    assert [s["id"] for s in lite.lista()] == ["s8", "s7", "s6", "s5", "s4", "s3"]


# ---------------------------------------------------------------------------------- permisos
def _pedir(lite, datos, sigue=None, espera=4):
    """Pide un permiso en otro hilo, como el hook. Regresa (hilo, caja con la respuesta)."""
    caja = {}
    hilo = threading.Thread(target=lambda: caja.update(r=lite.pedir_permiso(datos, sigue, espera=espera)))
    hilo.start()
    for _ in range(100):
        if lite.permisos():
            break
        time.sleep(0.02)
    return hilo, caja


BASH = {"session_id": "a", "cwd": "/Users/x/dev/onix", "tool_name": "Bash", "tool_input": {"command": "git   status\n--short"}}


def test_permitir_en_la_isla_le_contesta_allow_a_claude_code(lite):
    hilo, caja = _pedir(lite, BASH)
    tarjeta = lite.permisos()[0]
    assert tarjeta["titulo"] == "Claude Code en onix quiere usar Bash" and tarjeta["detalle"] == "git status --short"
    assert lite.lista()[0]["estado"] == "te necesita"
    assert lite.contestar_permiso(tarjeta["id"], True) is True
    hilo.join(5)
    assert caja["r"] == ("allow", "Aprobado en la isla de Ónix Lite", None)
    assert lite.permisos() == []


def test_negar_en_la_isla_le_contesta_deny(lite):
    hilo, caja = _pedir(lite, BASH)
    lite.contestar_permiso(lite.permisos()[0]["id"], False)
    hilo.join(5)
    assert caja["r"][0] == "deny"


def test_si_lo_contestas_en_la_terminal_la_tarjeta_se_va_sin_decidir_nada(lite):
    hilo, caja = _pedir(lite, BASH, sigue=lambda: False)       # Claude Code ya cortó el hook
    hilo.join(5)
    assert caja["r"] == (None, None, None)
    assert lite.permisos() == []


def test_si_claude_siguio_trabajando_el_permiso_ya_no_espera(lite):
    hilo, caja = _pedir(lite, BASH, espera=8)
    time.sleep(0.15)                            # el primer instante no cuenta: el aviso de permiso llega enseguida
    lite.hook("PostToolUse", {"session_id": "a", "cwd": "/Users/x/dev/onix", "tool_name": "Bash"})
    hilo.join(5)
    assert caja["r"] == (None, None, None)


def test_el_aviso_que_llega_junto_con_el_permiso_no_lo_da_por_contestado(lite, monkeypatch):
    monkeypatch.setattr(ES, "GRACIA_PERMISO", 30)
    hilo, caja = _pedir(lite, BASH, espera=0.4)
    lite.hook("PostToolUse", {"session_id": "a", "cwd": "/Users/x/dev/onix", "tool_name": "Bash"})
    assert lite.permisos()                      # sigue esperando: ese aviso era de antes de la pregunta
    hilo.join(5)


def test_sin_respuesta_se_acaba_el_tiempo_y_no_decide(lite):
    hilo, caja = _pedir(lite, BASH, espera=0.3)
    hilo.join(5)
    assert caja["r"] == (None, None, None)


def test_quitar_aviso_esconde_la_tarjeta_y_la_pregunta_sigue_en_la_terminal(lite):
    hilo, caja = _pedir(lite, BASH, espera=0.6)
    pid = lite.permisos()[0]["id"]
    assert lite.quitar_permiso(pid) is True
    assert lite.permisos() == []
    assert hilo.is_alive()                      # el hook sigue esperando: Claude Code pregunta en la terminal
    hilo.join(5)
    assert caja["r"] == (None, None, None)


def test_un_plan_aprobado_regresa_el_mismo_plan(lite):
    plan = {"session_id": "a", "cwd": "/x/onix", "tool_name": "ExitPlanMode", "tool_input": {"plan": "1. Leer\n2. Arreglar"}}
    hilo, caja = _pedir(lite, plan)
    tarjeta = lite.permisos()[0]
    assert tarjeta["plan"] is True and "terminó su plan" in tarjeta["titulo"] and tarjeta["detalle"] == "1. Leer\n2. Arreglar"
    lite.contestar_permiso(tarjeta["id"], True)
    hilo.join(5)
    assert caja["r"] == ("allow", None, {"plan": "1. Leer\n2. Arreglar"})


def test_una_pregunta_con_opciones_solo_avisa_y_no_deja_tarjeta(lite):
    r = lite.pedir_permiso({"session_id": "a", "cwd": "/x/onix", "tool_name": "AskUserQuestion",
                            "tool_input": {"questions": [{"question": "¿Cuál?", "options": [{"label": "A"}]}]}})
    assert r == (None, None, None) and lite.permisos() == []
    assert lite.lista()[0]["estado"] == "te necesita"
    assert _de(lite.avisos, "aviso")[-1]["texto"] == "onix: Claude te hizo una pregunta"


def test_quitar_la_sesion_se_lleva_su_permiso(lite):
    hilo, caja = _pedir(lite, BASH, espera=8)
    time.sleep(0.15)
    assert lite.quitar_sesion("a") is True
    hilo.join(5)
    assert caja["r"] == (None, None, None) and lite.permisos() == []


def test_el_aviso_de_permiso_no_sale_dos_veces(lite):
    hilo, _ = _pedir(lite, BASH, espera=3)
    antes = len(_de(lite.avisos, "aviso"))
    lite.hook("Notification", {"session_id": "a", "cwd": "/Users/x/dev/onix", "message": "Claude needs your permission"})
    assert len(_de(lite.avisos, "aviso")) == antes
    lite.contestar_permiso(lite.permisos()[0]["id"], True)
    hilo.join(5)


# ---------------------------------------------------------------------------------- uso
def test_el_uso_llega_por_la_barra_de_estado_de_claude_code(lite):
    reinicia = time.time() + 3600
    lite.hook("StatusLine", {"rate_limits": {"five_hour": {"used_percentage": 41.6, "resets_at": reinicia},
                                             "seven_day": {"used_percentage": 12, "resets_at": reinicia + 86400}}})
    uso = lite.uso()
    assert uso["sesion"] == {"usado": 42, "reinicia": reinicia} and uso["semana"]["usado"] == 12
    assert _de(lite.avisos, "uso")[-1]["datos"]["sesion"]["usado"] == 42


def test_un_dato_mas_bajo_en_la_misma_ventana_no_pisa_al_bueno_y_pide_confirmar(lite):
    reinicia = time.time() + 3600
    lite.uso_al_dia({"five_hour": (60, reinicia)})
    lite.uso_al_dia({"five_hour": (20, reinicia)})          # otra sesión con un dato viejo
    assert lite.uso()["sesion"]["usado"] == 60
    assert lite.uso_urgente is True and lite.refrescar_uso.is_set()


def test_una_ventana_nueva_si_puede_empezar_mas_abajo(lite):
    lite.uso_al_dia({"five_hour": (90, time.time() + 600)})
    lite.uso_al_dia({"five_hour": (3, time.time() + 5 * 3600)})
    assert lite.uso()["sesion"]["usado"] == 3


def test_la_ventana_que_ya_se_reinicio_sale_en_cero(lite):
    lite.uso_al_dia({"five_hour": (80, time.time() + 600)})
    guardado = U.leer_cache()
    guardado["sesion"]["reinicia"] = time.time() - 120
    U.guardar_cache(guardado)
    assert lite.uso()["sesion"]["usado"] == 0


def test_sin_permiso_no_se_le_pregunta_el_uso_a_anthropic(lite, monkeypatch):
    llamadas = []
    monkeypatch.setattr(U, "leer_uso", lambda: llamadas.append(1) or {"sesion": None, "semana": None, "error": "x"})
    parar = threading.Event()
    hilo = threading.Thread(target=lite.bucle_uso, args=(parar,))
    monkeypatch.setattr(parar, "wait", lambda t=None: parar.is_set())      # sin esperar los 15 s del arranque
    lite.refrescar_uso.wait = lambda t=None: parar.set() or True
    hilo.start()
    hilo.join(5)
    assert llamadas == [] and lite.consultar_uso is False


def test_con_la_consulta_prendida_un_429_deja_el_ultimo_dato_bueno(lite, monkeypatch):
    lite.uso_al_dia({"five_hour": (55, time.time() + 3600)})
    monkeypatch.setattr(U, "leer_uso", lambda: {"sesion": None, "semana": None, "error": "Límite de consultas",
                                                "reintentar": 240})
    assert lite.consultar_uso_una_vez() == 240
    ultimo = _de(lite.avisos, "uso")[-1]["datos"]
    assert ultimo["sesion"]["usado"] == 55 and ultimo["error"] is None


def test_si_no_hay_sesion_de_claude_code_la_isla_dice_que_hacer(lite, monkeypatch):
    monkeypatch.setattr(U, "leer_uso", lambda: {"sesion": None, "semana": None, "error": "Inicia sesión en Claude Code"})
    assert lite.consultar_uso_una_vez() is None
    assert _de(lite.avisos, "uso")[-1]["datos"]["error"] == "Inicia sesión en Claude Code"
