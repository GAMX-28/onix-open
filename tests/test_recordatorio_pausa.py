"""Recordatorio de pausa (app_cel/src/pausa.js) y la pantalla Tu reflejo: apagado si no lo prendes, avisa tras N
minutos seguidos o N órdenes en una hora, se quita con un toque y nunca bloquea."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / "app_cel" / "src"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="sin node")


def _node(codigo):
    r = subprocess.run(["node", "--input-type=module", "-e", 'import * as P from "./src/pausa.js";\n' + codigo],
                       capture_output=True, text=True, timeout=30, cwd=str(RAIZ / "app_cel"))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


MIN = 60000
T0 = 1_800_000_000_000


def test_apagado_no_avisa_nunca():
    r = _node(f"""
      let e = P.nuevo({T0});
      for (let i = 0; i < 400; i++) e = P.orden(e, {T0} + i * 30000);
      console.log(JSON.stringify([P.toca(e, {{}}, {T0} + 200 * {MIN}), P.toca(e, {{ pausa_activa: false, pausa_minutos: 15, pausa_ordenes: 15 }}, {T0} + 200 * {MIN}), P.toca(e, null, {T0})]));""")
    assert r == [None, None, None]


def test_avisa_tras_n_minutos_seguidos():
    r = _node(f"""
      const a = {{ pausa_activa: true, pausa_minutos: 30, pausa_ordenes: 0 }};
      let e = P.nuevo({T0}), fuera = [];
      for (let m = 1; m <= 31; m++) {{ e = P.latido(e, {T0} + m * {MIN}); fuera.push(!!P.toca(e, a, {T0} + m * {MIN})); }}
      console.log(JSON.stringify({{ primero: fuera.indexOf(true) + 1, aviso: P.toca(e, a, {T0} + 31 * {MIN}) }}));""")
    assert r["primero"] == 30 and r["aviso"]["motivo"] == "minutos" and "31 minutos" in r["aviso"]["texto"]


def test_salir_de_la_app_cinco_minutos_empieza_de_nuevo():
    r = _node(f"""
      const a = {{ pausa_activa: true, pausa_minutos: 30, pausa_ordenes: 0 }};
      let e = P.nuevo({T0});
      for (let m = 1; m <= 25; m++) e = P.latido(e, {T0} + m * {MIN});
      e = P.latido(e, {T0} + 32 * {MIN});                      // 7 min fuera: ya no es «seguido»
      const corto = P.toca(e, a, {T0} + 32 * {MIN});
      let f = P.nuevo({T0});
      for (let m = 1; m <= 25; m++) f = P.latido(f, {T0} + m * {MIN});
      f = P.latido(f, {T0} + 29 * {MIN}); f = P.latido(f, {T0} + 31 * {MIN});   // 4 min fuera: sigue contando
      console.log(JSON.stringify([corto, !!P.toca(f, a, {T0} + 31 * {MIN})]));""")
    assert r == [None, True]


def test_avisa_por_ordenes_en_una_hora_y_las_viejas_no_cuentan():
    r = _node(f"""
      const a = {{ pausa_activa: true, pausa_minutos: 90, pausa_ordenes: 15 }};
      let e = P.nuevo({T0});
      for (let i = 0; i < 14; i++) e = P.orden(e, {T0} + i * {MIN});
      const antes = P.toca(e, a, {T0} + 14 * {MIN});
      e = P.orden(e, {T0} + 14 * {MIN});
      const ya = P.toca(e, a, {T0} + 14 * {MIN});
      let v = P.nuevo({T0});
      for (let i = 0; i < 20; i++) v = P.orden(v, {T0} + i * 1000);
      v = P.latido(v, {T0} + 3 * {MIN});
      const sinContar = P.toca(v, {{ ...a, pausa_ordenes: 0 }}, {T0} + 3 * {MIN});
      console.log(JSON.stringify([antes, ya, sinContar]));""")
    assert r[0] is None and r[1]["motivo"] == "ordenes" and r[1]["n"] == 15 and r[2] is None


def test_se_descarta_y_hoy_ya_no():
    r = _node(f"""
      const a = {{ pausa_activa: true, pausa_minutos: 15, pausa_ordenes: 0 }};
      let e = P.nuevo({T0});
      e = P.latido(e, {T0} + 4 * {MIN}); e = P.latido(e, {T0} + 8 * {MIN}); e = P.latido(e, {T0} + 12 * {MIN}); e = P.latido(e, {T0} + 16 * {MIN});
      const avisa = !!P.toca(e, a, {T0} + 16 * {MIN});
      const va = P.descartar(e, {T0} + 16 * {MIN});
      const trasVa = P.toca(va, a, {T0} + 17 * {MIN});
      let luego = va; for (let m = 20; m <= 32; m += 4) luego = P.latido(luego, {T0} + m * {MIN});
      const otraVez = !!P.toca(luego, a, {T0} + 32 * {MIN});
      let hoy = P.hoyNo(e, {T0} + 16 * {MIN}); for (let m = 20; m <= 60; m += 4) hoy = P.latido(hoy, {T0} + m * {MIN});
      console.log(JSON.stringify([avisa, trasVa, otraVez, P.toca(hoy, a, {T0} + 60 * {MIN}), hoy.callado > {T0}]));""")
    assert r == [True, None, True, None, True]


def test_el_aviso_no_tapa_ni_bloquea():
    jsx, css = (SRC / "reflejo.jsx").read_text(encoding="utf-8"), (SRC / "reflejo.css").read_text(encoding="utf-8")
    aviso = jsx[jsx.index("export function AvisoPausa"):]
    assert "Hoja" not in aviso and "velo" not in aviso and 'role="status"' in aviso      # ni hoja modal ni velo
    assert ">Va<" in aviso and "Hoy ya no" in aviso                                      # dos formas de quitarlo
    regla = re.search(r"\.pausa-aviso \{[^}]+\}", css).group(0)
    assert "inset: 0" not in regla and "left: 12px" in regla                             # una tira, no toda la pantalla


def test_textos_de_tu_reflejo_sin_primera_persona_ni_promesas():
    jsx = (SRC / "reflejo.jsx").read_text(encoding="utf-8")
    textos = " ".join(re.findall(r">([^<>{}]{12,})<", jsx) + re.findall(r'"([^"]{20,})"', jsx))
    assert not re.search(r"\b(te ayudo|puedo|noté|mi análisis|estoy|voy a)\b", textos, re.I)
    assert not re.search(r"\b(siempre|nunca|garantiz\w+|100 ?%)\b", textos, re.I)
    for debe in ("Ver mi reflejo", "Volver a generar", "Platicarlo con Ónix", "Puede tener imprecisiones", "AI Fluency de Anthropic",
                 "Lo del modo privado no entra"):
        assert debe in jsx, debe
    for t, v in re.findall(r'\["([^"]+)", "(mes|mes_pasado|3m|6m|12m)"\]', jsx):
        assert t
    assert len(re.findall(r'"(mes|mes_pasado|3m|6m|12m)"\]', jsx)) == 5                  # los cinco periodos


def test_sugerencias_de_la_nube_abren_pantallas_que_main_conoce():
    main = (SRC / "main.jsx").read_text(encoding="utf-8")
    for que in ("reflejo", "tareas", "proyectos", "ajuste"):
        assert f'p.que === "{que}"' in main, que
    indice = (SRC / "indice.js").read_text(encoding="utf-8")
    for nombre in ("Tu reflejo", "Horas de silencio", "Recordatorio de pausa"):
        assert f't: "{nombre}"' in indice, nombre
    for sin in ("reflect", "resumen de uso", "wrapped", "tiempo de uso", "estadisticas"):
        assert sin in indice, sin
