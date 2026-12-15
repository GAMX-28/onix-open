"""Web: lo que encontró la revisión independiente (30 nov 2026), lo que se puede revisar sin Chrome. Lo que corre
dentro de la página se prueba en un Chrome de verdad en tests/test_web_rapida_pagina.py."""
from pathlib import Path

from nucleo import navegador as N

JS = (Path(N.__file__).resolve().parents[1] / "extension" / "background.js").read_text(encoding="utf-8")


def test_las_cookies_solo_se_rechazan_y_lo_que_tiene_campos_no_se_toca():
    i = JS.index("function DESPEJAR()")
    tramo = JS[i:i + 5000]
    assert "privacidad" not in tramo.split("const molesta")[1].split(";")[0], "un login con «Aviso de privacidad» se cerraba"
    assert "c.querySelector(conCampos)" in tramo
    assert "cookie ? rechazar : ahoraNo" in tramo and '"entendido"' not in tramo and '"bloquear"' not in tramo


def test_spinner_solo_si_se_ve_en_pantalla():
    i = JS.index("function QUIETO(")
    assert "enPantalla" in JS[i:i + 1500]


def test_buscar_dice_si_no_pudo_bajar():
    fuente = Path(N.__file__).read_text(encoding="utf-8")
    assert '"(no pude bajar hasta ahí)"' in fuente and "bajo = true" in JS


def test_manifest_nuevo():
    import json
    m = json.loads((Path(N.__file__).resolve().parents[1] / "extension" / "manifest.json").read_text(encoding="utf-8"))
    assert m["version"] == "1.13"
