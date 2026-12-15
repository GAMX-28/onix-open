"""Usar la compu más rápido: la pantalla va pegada después de cada acción (sin la vuelta de «screenshot») y desde el
principio, y las capturas viejas se quitan también la del principio."""
from nucleo import computadora as CU

IMG = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "pantalla"}}


def _uso(i, nombre, entrada=None):
    return {"type": "tool_use", "id": f"t{i}", "name": nombre, "input": entrada or {}, "toolset_name": "computer"}


def _preparar(monkeypatch, respuestas, foto=True):
    enviados, hechas = [], []
    import copy
    monkeypatch.setattr(CU, "llave", lambda env=None: "sk-ant-api-prueba")   # secreto-ok
    monkeypatch.setattr(CU, "_permisos_listos", lambda: "")
    monkeypatch.setattr(CU, "_llamar", lambda clave, cuerpo, espera=120: (enviados.append(copy.deepcopy(cuerpo)),
                                                                          respuestas.pop(0))[1])
    monkeypatch.setattr(CU, "hacer_accion", lambda n, d: (hechas.append(n), [{"type": "text", "text": "OK"}])[1])
    monkeypatch.setattr(CU, "ASIENTA", 0)
    capturas = []

    def pantalla():
        capturas.append(1)
        if not foto:
            raise OSError("sin permiso de pantalla")
        return [dict(IMG)], (100, 60)
    monkeypatch.setattr(CU, "_pantalla", pantalla)
    import nucleo.pantalla as PA
    monkeypatch.setattr(PA, "volver_a_tu_ventana", lambda: None)
    return enviados, hechas, capturas


def _imagenes(contenido):
    return [c for c in contenido if isinstance(c, dict) and c.get("type") == "image"]


def test_la_pantalla_va_desde_el_principio(monkeypatch):
    enviados, _, _ = _preparar(monkeypatch, [{"content": [{"type": "text", "text": "Listo."}]}])
    CU.hacer("abre Notas")
    primero = enviados[0]["messages"][0]["content"]
    assert primero[0] == {"type": "text", "text": "abre Notas"} and _imagenes(primero)


def test_despues_del_clic_ya_va_la_pantalla(monkeypatch):
    enviados, hechas, _ = _preparar(monkeypatch, [
        {"content": [_uso(1, "left_click", {"coordinate": [10, 20]})]},
        {"content": [{"type": "text", "text": "Listo."}]}])
    texto, pasos = CU.hacer("da clic")
    assert texto == "Listo." and pasos == 1 and hechas == ["left_click"]          # sin vuelta de screenshot
    res = enviados[-1]["messages"][-1]["content"][0]
    assert res["type"] == "tool_result" and res["content"][0]["text"] == "OK" and _imagenes(res["content"])


def test_varias_acciones_seguidas_solo_la_ultima_lleva_pantalla(monkeypatch):
    enviados, _, capturas = _preparar(monkeypatch, [
        {"content": [_uso(1, "left_click", {"coordinate": [1, 2]}), _uso(2, "type", {"text": "hola"})]},
        {"content": [{"type": "text", "text": "Listo."}]}])
    CU.hacer("escribe hola")
    clic, escribir = enviados[-1]["messages"][-1]["content"]
    assert not _imagenes(clic["content"]) and _imagenes(escribir["content"])
    assert len(capturas) == 2                                    # la del principio y una después de escribir


def test_si_ya_pidio_screenshot_no_se_repite(monkeypatch):
    enviados, _, capturas = _preparar(monkeypatch, [
        {"content": [_uso(1, "left_click", {"coordinate": [1, 2]}), _uso(2, "screenshot")]},
        {"content": [{"type": "text", "text": "Listo."}]}])
    CU.hacer("algo")
    clic, _foto = enviados[-1]["messages"][-1]["content"]
    assert not _imagenes(clic["content"]) and len(capturas) == 1      # solo la del principio


def test_mover_el_mouse_o_ver_no_toman_captura_de_mas(monkeypatch):
    enviados, _, capturas = _preparar(monkeypatch, [
        {"content": [_uso(1, "mouse_move", {"coordinate": [1, 2]}), _uso(2, "cursor_position")]},
        {"content": [{"type": "text", "text": "Listo."}]}])
    CU.hacer("algo")
    assert len(capturas) == 1


def test_sin_permiso_de_pantalla_sigue_como_antes(monkeypatch):
    enviados, _, _ = _preparar(monkeypatch, [
        {"content": [_uso(1, "key", {"text": "Return"})]},
        {"content": [{"type": "text", "text": "Listo."}]}], foto=False)
    texto, _ = CU.hacer("aprieta enter")
    assert texto == "Listo."
    assert enviados[0]["messages"][0]["content"] == [{"type": "text", "text": "aprieta enter"}]
    assert enviados[-1]["messages"][-1]["content"][0]["content"] == [{"type": "text", "text": "OK"}]


def test_la_captura_del_principio_tambien_se_quita_cuando_es_vieja():
    msgs = [{"role": "user", "content": [{"type": "text", "text": "tarea"}, dict(IMG)]}]
    for i in range(3):
        msgs += [{"role": "assistant", "content": [{"type": "text", "text": "."}]},
                 {"role": "user", "content": [{"type": "tool_result", "tool_use_id": str(i), "content": [dict(IMG)]}]}]
    CU._recortar_imagenes(msgs, dejar=3)
    assert msgs[0]["content"][1]["type"] == "text"
    assert all(m["content"][0]["content"][0]["type"] == "image" for m in msgs[2::2])


def test_el_sistema_ya_no_pide_screenshot_en_cada_paso():
    assert "Empieza con screenshot" not in CU.SISTEMA and "te" in CU.SISTEMA and "regreso la pantalla" in CU.SISTEMA
