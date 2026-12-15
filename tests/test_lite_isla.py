"""Ónix Lite se ve igual que Ónix porque usa su isla: la ventana sale de app.py (lite/ventana.py), la página es
ui/index.html y lite/cerebro.py le contesta con los mismos mensajes que el Cerebro de Ónix, solo con lo de Claude.
Aquí: que la ventana se pueda sacar de app.py, que el cerebro de Lite hable como la página espera, y el paquete."""
import ast
import json
import os
import re
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from lite import empaquetar as EM
from lite import ventana as VE

RAIZ = Path(__file__).resolve().parent.parent
LITE = RAIZ / "lite"
APP = (RAIZ / "app.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------- la ventana sale de app.py
def test_la_isla_de_onix_no_ocupa_nada_que_lite_no_le_ponga():
    """Si la isla de Ónix empieza a usar otra cosa de app.py (una función, una constante), Lite tronaría al abrir:
    hay que ponérsela en lite/ventana.py (DE_PYTHON, DE_QT) o pasarla por CFG."""
    assert VE.lo_que_ocupan(APP) - VE.PUESTOS == set()


def test_lo_unico_que_la_isla_le_pide_al_cerebro_es_lo_que_el_de_lite_tiene():
    fuente = "\n".join(ast.get_source_segment(APP, n) for n in VE.nodos(APP))
    pedido = set(re.findall(r"cerebro\.(\w+)", fuente))
    assert pedido == {"puente", "al_arrancar", "aplicar_apariencia", "vidrio_nativo", "vidrio_tipo"}
    senales = set(re.findall(r"cerebro\.puente\.(\w+)", fuente))
    cerebro = (LITE / "cerebro.py").read_text(encoding="utf-8")
    for s in senales:
        assert re.search(rf"^\s+{s} = Signal\(", cerebro, re.M), s
    assert "_vigilando_claude" in fuente and "self._vigilando_claude = True" in cerebro


def test_los_ajustes_que_lee_la_isla_existen_en_lite_o_tienen_su_valor_de_fabrica():
    import lite
    fuente = "\n".join(ast.get_source_segment(APP, n) for n in VE.nodos(APP))
    sin_defecto = set(re.findall(r'CFG\.get\("(\w+)"\)', fuente)) | set(re.findall(r'CFG\["(\w+)"\]', fuente))
    assert sin_defecto <= {"isla_nivel_mac", "vidrio_tinte_win"}          # opcionales: sin ellos va lo normal
    assert {"posicion", "tamano"} <= set(lite.DE_FABRICA)


def test_la_copia_para_el_paquete_trae_las_tres_clases_letra_por_letra():
    copia = VE.copia_para_el_paquete()
    assert [n.name for n in VE.nodos(copia)] == list(VE.CLASES)
    for original, copiado in zip(VE.nodos(APP), VE.nodos(copia)):
        assert ast.get_source_segment(APP, original) == ast.get_source_segment(copia, copiado)
    assert VE.lo_que_ocupan(copia) - VE.PUESTOS == set()
    assert "class Cerebro" not in copia and "def main" not in copia


def test_si_falta_una_clase_lo_dice_claro():
    with pytest.raises(LookupError, match="Isla"):
        VE.nodos("class VidrioMac: pass\nclass VidrioWin: pass\n")


# ---------------------------------------------------------------------------------- el paquete
def test_el_paquete_lleva_la_isla_y_nada_tuyo(tmp_path):
    salida = EM.empaquetar(tmp_path)
    with zipfile.ZipFile(salida) as z:
        nombres = z.namelist()
        modo = z.getinfo("OnixLite/lite/INSTALAR_LITE.command").external_attr >> 16
        copia = z.read("OnixLite/lite/_isla_de_onix.py").decode("utf-8")
    assert all(n.startswith("OnixLite/") for n in nombres)
    for hace_falta in ("lite/onix_lite.py", "lite/cerebro.py", "lite/ventana.py", "lite/hook_lite.py", "lite/LEEME.md",
                       "lite/INSTALAR_LITE.bat", "lite/_isla_de_onix.py", "ui/index.html", "ui/qwebchannel.js",
                       "nucleo/uso.py", "nucleo/claude_sesiones.py", "nucleo/mac.py", "nucleo/vidrio_win.py",
                       "nucleo/__init__.py", "marca/logo-onix-512.png"):
        assert f"OnixLite/{hace_falta}" in nombres, hace_falta
    assert not [n for n in nombres if re.search(r"config\.json|\.env|nube|contactos|app\.py$|\.venv|jarvis|cerebro_", n)]
    assert modo & 0o111                         # el instalador de la Mac se puede abrir con doble clic
    assert copia == VE.copia_para_el_paquete()


def test_lo_que_importa_lite_va_en_el_paquete():
    """Si Lite (o la ventana de la isla) empieza a usar otro módulo de nucleo/, tiene que entrar al paquete: si no,
    a quien se lo pasen le truena."""
    textos = [p.read_text(encoding="utf-8") for p in LITE.glob("*.py")]
    textos += [(RAIZ / "nucleo" / n).read_text(encoding="utf-8") for n in ("uso.py", "claude_sesiones.py")]
    textos += [ast.get_source_segment(APP, n) for n in VE.nodos(APP)]
    usados = set()
    for t in textos:
        for m in re.findall(r"^\s*from nucleo import (\w+)|^\s*from nucleo\.(\w+) import", t, re.M):
            usados.add(m[0] or m[1])
    usados.discard("al_cel")                    # solo lo usa uso.resumen_para_ti, que Lite no llama
    assert {"mac", "pantalla", "vidrio_win", "energia_win", "uso", "claude_sesiones"} <= usados
    assert {f"nucleo/{m}.py" for m in usados} <= set(EM.archivos())


def test_los_modulos_de_nucleo_que_viajan_no_jalan_a_los_que_no_viajan_al_cargarse():
    """Arriba de cada módulo que va en el paquete solo hay imports de Python: lo demás de Ónix lo piden por dentro,
    en funciones que Lite no llama."""
    for ruta in EM.archivos():
        if ruta.startswith("nucleo/") and ruta.endswith(".py"):
            for n in ast.parse((RAIZ / ruta).read_text(encoding="utf-8")).body:
                if isinstance(n, ast.ImportFrom):
                    assert (n.module or "").split(".")[0] != "nucleo", f"{ruta}: from {n.module} import …"


# ---------------------------------------------------------------------------------- lo que dice
def _lo_que_se_puede_ver(ruta):
    """Los textos del código que no son docstrings (esos son para quien programa, no salen en la isla)."""
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    docstrings = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, (ast.Module, ast.ClassDef, ast.FunctionDef)) and nodo.body \
                and isinstance(nodo.body[0], ast.Expr) and isinstance(nodo.body[0].value, ast.Constant):
            docstrings.add(id(nodo.body[0].value))
    return [n.value for n in ast.walk(arbol)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings and len(n.value) > 3]


def test_en_lo_que_dice_lite_onix_no_habla_en_primera_persona():
    textos = [t for n in ("cerebro.py", "estado.py", "onix_lite.py") for t in _lo_que_se_puede_ver(LITE / n)]
    assert "Salir de Ónix Lite" in textos and "Claude terminó en " in textos       # sí está leyendo lo que se ve
    for t in textos:
        assert not re.search(r"\b(te aviso|te mando|te pregunto|no pude|puedo|estoy|soy)\b", t.lower()), t


# ---------------------------------------------------------------------------------- el cerebro de Lite, con Qt de verdad
@pytest.fixture(scope="module")
def qt_de_verdad():
    """Otras pruebas (tests/_arnes.py) cambian PySide6 por uno de mentiras para toda la corrida: aquí se quita mientras
    duran estas pruebas y se regresa tal cual al acabar. Si esta compu no tiene PySide6, se saltan."""
    falsos = [f for f in sys.meta_path if type(f).__name__ == "_Falso"]
    de_mentiras = {k: v for k, v in sys.modules.items() if k.split(".")[0] in ("PySide6", "shiboken6", "lite")}
    for f in falsos:
        sys.meta_path.remove(f)
    for k in de_mentiras:
        del sys.modules[k]
    try:
        try:
            from PySide6.QtCore import QObject  # noqa: F401
            from lite import cerebro as CE
        except Exception as e:                  # sin PySide6, o uno que no carga en esta compu
            pytest.skip(f"sin Qt de verdad en esta compu: {e}")
        yield CE
    finally:
        for k in [k for k in sys.modules if k.split(".")[0] in ("PySide6", "shiboken6", "lite")]:
            del sys.modules[k]
        sys.modules.update(de_mentiras)
        for f in reversed(falsos):
            sys.meta_path.insert(0, f)


@pytest.fixture
def lite(qt_de_verdad, tmp_path, monkeypatch):
    """(cerebro, estado, mensajes): un cerebro de Lite sin ventana; mensajes es todo lo que le mandó a la página."""
    import lite as L
    from lite import estado as ES
    from nucleo import claude_sesiones as CS
    from nucleo import uso as U
    monkeypatch.setattr(U, "CACHE", tmp_path / "uso.json")
    monkeypatch.setattr(CS, "CARPETA", tmp_path / "projects")
    monkeypatch.setattr(L, "CARPETA", tmp_path / "lite")
    monkeypatch.setattr(ES, "PASO_PERMISO", 0.05)
    estado = ES.Estado()
    monkeypatch.setattr(estado, "bucle_sesiones", lambda parar: None)      # sin hilos de fondo en estas pruebas
    monkeypatch.setattr(estado, "bucle_uso", lambda parar: None)
    cerebro = qt_de_verdad.Cerebro(estado, dict(L.DE_FABRICA))
    mensajes = []
    cerebro.puente.a_js.connect(lambda texto: mensajes.append(json.loads(texto)))
    return cerebro, estado, mensajes


def _de(mensajes, tipo):
    return [m for m in mensajes if m["tipo"] == tipo]


def test_al_cargar_la_pagina_le_dice_como_verse_y_esconde_lo_que_no_es_de_lite(lite, qt_de_verdad):
    cerebro, _, mensajes = lite
    corrido = []
    cerebro.correr_js = corrido.append
    cerebro.puente.desde_js(json.dumps({"tipo": "listo"}))
    assert corrido == [qt_de_verdad.ESCONDER] and "#secResp" in corrido[0] and "#secClaude" not in corrido[0]
    config = _de(mensajes, "config")[0]
    assert config["atajo"] and config["posicion"] == "arriba-centro"      # con «atajo» vacío la página truena
    apariencia = _de(mensajes, "apariencia")[0]
    assert apariencia["uso"] is True and apariencia["fondo"] == "vidrio" and apariencia["color"] == "lila"
    assert apariencia["mostrar"] == "siempre" and apariencia["vidrio"] is False
    assert cerebro._vigilando_claude is True    # así la ventana de la isla sabe que ya arrancó


def test_las_sesiones_van_con_el_formato_de_la_isla_y_cuatro_a_lo_mas(lite):
    cerebro, estado, mensajes = lite
    for i in range(6):
        estado.hook("Stop", {"session_id": f"s{i}", "cwd": f"/x/p{i}"})
    lista = _de(mensajes, "sesiones")[-1]["lista"]
    assert len(lista) == 4 and set(lista[0]) >= {"id", "proyecto", "estado", "t"}
    assert _de(mensajes, "estado")[-1] == {"tipo": "estado", "valor": "feliz", "texto": "Claude terminó en p5"}
    assert _de(mensajes, "aviso")[-1]["clase"] == "listo"


def test_la_equis_de_la_isla_quita_la_sesion(lite):
    cerebro, estado, mensajes = lite
    estado.hook("Stop", {"session_id": "a", "cwd": "/x/onix"})
    cerebro.puente.desde_js(json.dumps({"tipo": "sesion_quitar", "id": "a"}))
    assert estado.lista() == [] and _de(mensajes, "sesiones")[-1]["lista"] == []


def _pedir(estado, espera):
    """Pide un permiso en otro hilo, como el hook de Claude Code. Regresa (hilo, caja con la respuesta)."""
    caja = {}
    pedido = {"session_id": "a", "cwd": "/x/onix", "tool_name": "Bash", "tool_input": {"command": "git status"}}
    hilo = threading.Thread(target=lambda: caja.update(r=estado.pedir_permiso(pedido, espera=espera)))
    hilo.start()
    for _ in range(100):
        if estado.permisos():
            break
        time.sleep(0.02)
    return hilo, caja


def test_un_permiso_sale_como_tarjeta_y_permitir_en_la_isla_le_contesta_a_claude_code(lite):
    cerebro, estado, mensajes = lite
    hilo, caja = _pedir(estado, 5)
    cerebro.llego("permisos", {"lista": estado.permisos()})       # en la app esto llega solo, por la señal
    tarjeta = _de(mensajes, "permiso")[-1]
    assert tarjeta["texto"] == "Claude Code en onix quiere usar Bash: git status" and tarjeta["cc"] is True
    cerebro.puente.desde_js(json.dumps({"tipo": "permiso", "id": tarjeta["id"], "ok": True}))
    hilo.join(5)
    assert caja["r"][0] == "allow"
    cerebro.llego("permisos", {"lista": estado.permisos()})
    assert _de(mensajes, "permiso_fin")[-1]["id"] == tarjeta["id"]


def test_quitar_aviso_deja_la_pregunta_en_la_terminal(lite):
    cerebro, estado, mensajes = lite
    hilo, _ = _pedir(estado, 0.6)
    cerebro.llego("permisos", {"lista": estado.permisos()})
    n = _de(mensajes, "permiso")[-1]["id"]
    cerebro.puente.desde_js(json.dumps({"tipo": "permiso_quitar", "id": n, "cc": True}))
    assert estado.permisos() == [] and hilo.is_alive()
    assert _de(mensajes, "estado")[-1]["texto"] == "Claude te espera en onix"
    hilo.join(5)
    cerebro.puente.desde_js(json.dumps({"tipo": "permiso_quitar", "id": 999}))      # uno que ya no existe
    assert _de(mensajes, "permiso_fin")[-1]["id"] == 999


def test_el_comando_largo_se_recorta_como_en_la_tarjeta_de_onix_y_el_plan_va_sin_detalle(lite, qt_de_verdad):
    cerebro, _, _ = lite
    largo = {"titulo": "Claude Code en onix quiere usar Bash", "detalle": "x" * 500, "plan": False}
    assert cerebro._texto(largo) == "Claude Code en onix quiere usar Bash: " + "x" * qt_de_verdad.DETALLE_MAXIMO
    plan = {"titulo": "Claude Code en onix terminó su plan y quiere empezar", "detalle": "1. Leer", "plan": True}
    assert cerebro._texto(plan) == "Claude Code en onix terminó su plan y quiere empezar"


def test_el_uso_llega_a_la_isla_con_una_nota_que_si_aplica_a_lite(lite):
    cerebro, estado, mensajes = lite
    cerebro.llego("uso", {"datos": estado.uso()})
    assert _de(mensajes, "uso")[-1]["error"] == "Se ve en cuanto Claude Code conteste algo en una sesión nueva"
    estado.uso_al_dia({"five_hour": (42, time.time() + 3600), "seven_day": (12, time.time() + 86400)})
    ultimo = _de(mensajes, "uso")[-1]
    assert ultimo["sesion"]["usado"] == 42 and ultimo["semana"]["usado"] == 12 and ultimo["error"] is None
    viejo = cerebro._uso_para_la_isla({**estado.uso(), "t": time.time() - 3900})
    assert viejo["error"] == "Dato de hace 1 h 05 min, se pone al día cuando Claude Code conteste"
    estado.consultar_uso = True                 # con la consulta prendida, la nota de la página es la que aplica
    assert cerebro._uso_para_la_isla({**estado.uso(), "t": time.time() - 3900})["error"] is None


def test_lo_que_cambias_en_el_menu_de_la_isla_se_guarda(lite, tmp_path):
    cerebro, _, mensajes = lite
    cerebro.puente.desde_js(json.dumps({"tipo": "color", "color": "chicle"}))
    cerebro.puente.desde_js(json.dumps({"tipo": "fondo", "fondo": "negro"}))
    cerebro.puente.desde_js(json.dumps({"tipo": "uso_isla", "prender": False}))
    movidas = []
    cerebro.puente.pedir_mover.connect(movidas.append)
    cerebro.puente.desde_js(json.dumps({"tipo": "mover", "pos": "abajo-derecha"}))
    guardado = json.loads((tmp_path / "lite" / "config.json").read_text(encoding="utf-8"))
    assert guardado == {"color_isla": "chicle", "fondo_isla": "negro", "uso_isla": False, "posicion": "abajo-derecha"}
    assert movidas == ["abajo-derecha"] and cerebro.cfg["posicion"] == "abajo-derecha"
    ultima = _de(mensajes, "apariencia")[-1]
    assert ultima["color"] == "chicle" and ultima["fondo"] == "negro" and ultima["uso"] is False


def test_lo_que_no_es_de_lite_no_hace_nada_y_lo_raro_no_truena(lite, tmp_path):
    cerebro, estado, mensajes = lite
    for mensaje in ('{"tipo": "orden", "texto": "abre spotify"}', '{"tipo": "escuchar"}', '{"tipo": "ajustes"}',
                    '{"tipo": "color", "color": "morado"}', '{"tipo": "mover", "pos": "en-la-luna"}',
                    '{"tipo": "permiso", "id": "x", "ok": true}', "no es json", "[1, 2]"):
        cerebro.puente.desde_js(mensaje)
    assert mensajes == [] and not (tmp_path / "lite" / "config.json").exists() and estado.lista() == []


def test_picarle_a_la_gomita_pide_el_uso_ya(lite):
    cerebro, estado, _ = lite
    cerebro.puente.desde_js(json.dumps({"tipo": "refrescar_uso", "urgente": True}))
    assert estado.uso_urgente is True and estado.refrescar_uso.is_set()


# ---------------------------------------------------------------------------------- la isla completa (a pedido)
@pytest.mark.skipif(not os.environ.get("ONIX_LITE_PRUEBA_ISLA"),
                    reason="abre el navegador de la isla sin pantalla (tarda): ONIX_LITE_PRUEBA_ISLA=1 para correrla")
def test_la_pagina_de_onix_carga_con_el_cerebro_de_lite_y_esconde_lo_demas(lite, monkeypatch):
    """La isla de verdad (ui/index.html en QtWebEngine) con el cerebro de Lite. En Linux hay que hacerse pasar por la
    Mac para que la ventana meta su qwebchannel.js, como hace allá."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu --disable-dev-shm-usage")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    import logging
    from PySide6.QtWidgets import QApplication
    from lite import ventana
    cerebro, estado, _ = lite
    app = QApplication.instance() or QApplication([])
    if sys.platform.startswith("linux"):
        monkeypatch.setattr(sys, "platform", "darwin")
    isla = ventana.cargar(cerebro.cfg, logging.getLogger("onix-lite"))(cerebro)
    cerebro.correr_js = lambda js: isla.vista.page().runJavaScript(js)
    isla.show()

    def espera(segundos, hasta=lambda: False):
        fin = time.time() + segundos
        while time.time() < fin and not hasta():
            app.processEvents()
            time.sleep(0.01)
    espera(15, lambda: cerebro._vigilando_claude)
    assert cerebro._vigilando_claude, "la página no le habló a Python"
    estado.hook("Stop", {"session_id": "a", "cwd": "/x/marbella"})
    visto = {}
    js = ("(function(){var v=function(id){return getComputedStyle(document.getElementById(id)).display};"
          "return JSON.stringify({resp:v('secResp'),pend:v('secPend'),notas:v('secNotas'),uso:v('secUso'),"
          "claude:v('secClaude'),ses:document.getElementById('sesiones').innerText})})()")
    espera(1.5)
    isla.vista.page().runJavaScript(js, 0, lambda r: visto.update(json.loads(r)))
    espera(5, lambda: bool(visto))
    assert visto["resp"] == visto["pend"] == visto["notas"] == "none" and visto["uso"] != "none" != visto["claude"]
    assert "marbella" in visto["ses"]
    isla.timer.stop()
    isla.close()
