"""Usar la compu como el computer use de Claude (nucleo/computadora.py): el ciclo, los permisos y las teclas."""
from nucleo import computadora as CU


def _uso(i, nombre, entrada=None, toolset="computer"):
    b = {"type": "tool_use", "id": f"t{i}", "name": nombre, "input": entrada or {}}
    if toolset:
        b["toolset_name"] = toolset
    return b


def _preparar(monkeypatch, respuestas):
    enviados = []
    monkeypatch.setattr(CU, "llave", lambda env=None: "sk-ant-api-prueba")   # secreto-ok
    monkeypatch.setattr(CU, "_permisos_listos", lambda: "")
    import copy
    monkeypatch.setattr(CU, "_llamar", lambda clave, cuerpo, espera=120: (enviados.append(copy.deepcopy(cuerpo)),
                                                                          respuestas.pop(0))[1])
    hechas = []
    monkeypatch.setattr(CU, "hacer_accion", lambda n, d: (hechas.append((n, d)), [{"type": "text", "text": "OK"}])[1])
    import nucleo.pantalla as PA
    monkeypatch.setattr(PA, "volver_a_tu_ventana", lambda: None)
    monkeypatch.setattr(CU, "ASIENTA", 0)                 # sin capturas de verdad ni esperas en las pruebas
    monkeypatch.setattr(CU, "_pantalla", lambda: ([{"type": "image", "source": {
        "type": "base64", "media_type": "image/jpeg", "data": "pantalla"}}], (100, 60)))
    return enviados, hechas


def test_ciclo_completo(monkeypatch):
    enviados, hechas = _preparar(monkeypatch, [
        {"content": [_uso(1, "screenshot")]},
        {"content": [_uso(2, "left_click", {"coordinate": [10, 20]}), _uso(3, "type", {"text": "hola"})]},
        {"content": [{"type": "text", "text": "Listo, escribí hola en Notas."}]}])
    texto, pasos = CU.hacer("escribe hola en Notas")
    assert texto == "Listo, escribí hola en Notas." and pasos == 3
    assert [h[0] for h in hechas] == ["screenshot", "left_click", "type"]
    assert enviados[0]["tools"][0]["type"] == "computer_toolset_20260801"
    ultimo = enviados[-1]["messages"][-1]["content"]
    assert all(r["toolset_name"] == "computer" for r in ultimo)        # la API lo exige en cada resultado


def test_pide_permiso_y_respeta_el_no(monkeypatch):
    enviados, _ = _preparar(monkeypatch, [
        {"content": [_uso(1, "pedir_permiso", {"que": "Mandar el correo"}, toolset=None)]},
        {"content": [{"type": "text", "text": "No lo mandé."}]}])
    preguntas = []
    texto, _ = CU.hacer("manda el correo", pedir_permiso=lambda q: (preguntas.append(q), False)[1])
    assert preguntas == ["Mandar el correo"] and "No lo mandé" in texto
    assert "No" in enviados[-1]["messages"][-1]["content"][0]["content"]


def test_cancelar_corta(monkeypatch):
    _preparar(monkeypatch, [{"content": [_uso(1, "screenshot")]}] * 5)
    llamadas = {"n": 0}

    def cancelado():
        llamadas["n"] += 1
        return llamadas["n"] > 1
    texto, pasos = CU.hacer("algo", cancelado=cancelado)
    assert "dejé" in texto and pasos <= 1        # (desde la 5.82 revisa también al regresar de la API y entre acciones)


def test_sin_api_key_no_hace_nada(monkeypatch):
    monkeypatch.setattr(CU, "llave", lambda env=None: "")
    texto, pasos = CU.hacer("algo")
    assert "API key" in texto and pasos == 0


def test_llave_ignora_el_token_del_plan(monkeypatch):
    import nucleo.llave_gamz as LG
    monkeypatch.setattr(LG, "llave", lambda: "")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert CU.llave({"ANTHROPIC_API_KEY": "sk-ant-oat01-plan"}) == ""         # secreto-ok
    assert CU.llave({"ANTHROPIC_API_KEY": "sk-ant-api03-x"}) == "sk-ant-api03-x"   # secreto-ok


def test_teclas_estilo_xdotool():
    assert CU.tecla("Return") == "enter"
    assert CU.tecla("ctrl+s") == "ctrl+s"
    assert CU.tecla("super+space") == "cmd+space"
    assert CU.tecla("Page_Down") == "pagedown"
    assert CU.tecla("Escape") == "esc"


def test_solo_viajan_las_ultimas_capturas():
    img = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "x"}}
    msgs = [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": str(i), "content": [dict(img)]}]}
            for i in range(6)]
    CU._recortar_imagenes(msgs, dejar=3)
    tipos = [m["content"][0]["content"][0]["type"] for m in msgs]
    assert tipos == ["text", "text", "text", "image", "image", "image"]


def test_jarvis_la_tiene():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert '@tool("usar_compu"' in src and "usar_compu, pc_y_nube, mostrar_visual" in src


def test_aguanta_tareas_largas_y_el_tope_se_puede_cambiar(monkeypatch):
    assert CU.MAX_PASOS >= 150
    _preparar(monkeypatch, [{"content": [_uso(i, "screenshot")]} for i in range(20)])
    texto, pasos = CU.hacer("haz una PCB", max_pasos=12)
    assert pasos == 12 and "demasiados pasos" in texto


def _marcas(cuerpo):
    return [(i, j) for i, m in enumerate(cuerpo["messages"]) if isinstance(m["content"], list)
            for j, b in enumerate(m["content"]) if isinstance(b, dict) and "cache_control" in b]


def test_cache_en_la_parte_que_ya_no_cambia(monkeypatch):
    enviados, _ = _preparar(monkeypatch, [{"content": [_uso(i, "screenshot")]} for i in range(6)]
                            + [{"content": [{"type": "text", "text": "Listo."}]}])
    img = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "x"}}]
    monkeypatch.setattr(CU, "hacer_accion", lambda n, d: [dict(img[0])])
    CU.hacer("haz el esquemático")
    ultimo = enviados[-1]
    marcas = _marcas(ultimo)
    assert len(marcas) == 1                                          # una sola marca en la plática (más la del tool)
    i = marcas[0][0]
    primera_con_imagen = next(k for k, m in enumerate(ultimo["messages"])
                              if m["role"] == "user" and any(isinstance(r, dict) and isinstance(r.get("content"), list)
                                                             and r["content"][0].get("type") == "image"
                                                             for r in m["content"]))
    assert i == primera_con_imagen - 1                               # justo antes de la captura más vieja que viaja
    anteriores = [_marcas(c) for c in enviados[1:]]
    assert all(len(m) == 1 for m in anteriores)                      # nunca se juntan marcas viejas
    assert [m[0][0] for m in anteriores] == sorted(m[0][0] for m in anteriores)   # solo avanza


def test_si_la_api_no_acepta_el_cache_sigue_sin_el(monkeypatch):
    _preparar(monkeypatch, [])
    respuestas = [{"content": [_uso(1, "screenshot")]}, {"content": [{"type": "text", "text": "Listo."}]}]
    llamadas = []

    def llamar(clave, cuerpo, espera=120):
        import copy
        llamadas.append(copy.deepcopy(cuerpo))
        if len(llamadas) == 2 and _marcas(cuerpo):
            raise RuntimeError("La API contestó 400: messages.2.content.0: cache_control is not allowed here")
        return respuestas.pop(0)
    monkeypatch.setattr(CU, "_llamar", llamar)
    texto, pasos = CU.hacer("algo")
    assert texto == "Listo." and pasos == 1
    assert _marcas(llamadas[2]) == []                                # el reintento va sin marcas


def test_otro_error_de_la_api_no_se_traga(monkeypatch):
    _preparar(monkeypatch, [])
    monkeypatch.setattr(CU, "_llamar", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("La API contestó 529")))
    import pytest
    with pytest.raises(RuntimeError):
        CU.hacer("algo")


def test_jarvis_manda_las_tareas_dentro_de_un_programa_a_usar_compu():
    import pathlib
    src = (pathlib.Path(__file__).parent.parent / "nucleo" / "jarvis.py").read_text(encoding="utf-8")
    assert "DENTRO de un programa de la compu" in src and "KiCad" in src
    assert 'self.cfg.get("pasos_compu")' in src
