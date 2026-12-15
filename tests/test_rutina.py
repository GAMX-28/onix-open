"""La rutina la arma el código con el cuestionario (no Claude): split por días, ejercicios que tu equipo permite,
nada de la zona lesionada, modo ligero con un «sí» del PAR-Q+, y se guarda en Tu vida › Gym."""
from nucleo import rutina as R

BASE = dict(dias=["lunes", "miercoles", "viernes"], minutos=60, nivel="intermedio", objetivo="musculo", equipo="gym_completo")


def test_split_por_dias():
    assert R.generar(BASE)["split"].startswith("Cuerpo completo, 3")
    assert R.generar({**BASE, "dias": ["lunes", "martes", "jueves", "viernes"]})["split"].startswith("Torso y pierna")
    assert len(R.generar({**BASE, "dias": [], "n_dias": 6})["sesiones"]) == 6
    # principiante con 6 días: tope de 4 al inicio
    g = R.generar({**BASE, "dias": [], "n_dias": 6, "nivel": "principiante"})
    assert len(g["sesiones"]) == 4 and g["notas"]


def test_dias_de_la_semana_en_orden():
    g = R.generar(BASE)
    assert [s["dia"] for s in g["sesiones"]] == ["lunes", "miercoles", "viernes"]


def test_equipo_y_lesiones():
    casa = R.generar({**BASE, "equipo": "casa_mancuernas"})
    ids = {e["id"] for s in casa["sesiones"] for e in s["ejercicios"]}
    assert not ids & {"sentadilla", "banca", "jalon", "prensa", "remo_polea"}
    rodilla = R.generar({**BASE, "lesiones": ["rodilla"]})
    zonas = {R.EJERCICIOS[[x["id"] for x in R.EJERCICIOS].index(e["id"])]["zona"] for s in rodilla["sesiones"] for e in s["ejercicios"]}
    assert not any("rodilla" in z for z in zonas)


def test_cada_musculo_grande_al_menos_dos_veces():
    g = R.generar({**BASE, "dias": ["lunes", "martes", "jueves", "viernes"]})
    veces = {}
    for s in g["sesiones"]:
        for m in {e["musculo"] for e in s["ejercicios"]}:
            veces[m] = veces.get(m, 0) + 1
    for m in ("Pecho", "Espalda", "Cuádriceps"):
        assert veces.get(m, 0) >= 2, (m, veces)


def test_minutos_mandan():
    corto = R.generar({**BASE, "minutos": 30})
    largo = R.generar({**BASE, "minutos": 75})
    assert max(len(s["ejercicios"]) for s in corto["sesiones"]) == 4
    assert max(len(s["ejercicios"]) for s in largo["sesiones"]) > 4


def test_parq_y_menores_van_ligero():
    g = R.generar({**BASE, "parq": True})
    assert all(e["rir"] == "3-4" for s in g["sesiones"] for e in s["ejercicios"]) and g["notas"]
    m = R.generar({**BASE, "edad": 16})
    assert all(e["rir"] == "3" for s in m["sesiones"] for e in s["ejercicios"])


def test_faltan_respuestas():
    assert "Falta" in R.generar({"minutos": 60})["error"]


def test_se_guarda_en_tu_vida(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    import importlib
    from nucleo import vida as V
    importlib.reload(V)
    monkeypatch.setattr(V, "_sincronizar_luego", lambda: None, raising=False)
    V.gym_rutina("viejo", "4x8 sentadilla")
    plan = V.gym_cuestionario(BASE)
    rut = V._vivos(V._leer(), "gym_rutina")
    assert len(rut) == 3 and all(r["nombre"].startswith(("Lunes", "Miércoles", "Viernes")) for r in rut.values())
    assert V.para_app_extras(V._leer(), __import__("datetime").date.today())["gym_plan"]["split"] == plan["split"]
    assert "Tu rutina" in V.gym_plan_texto(plan)


def test_rodilla_no_deja_sin_cuadriceps():
    g = R.generar({**BASE, "dias": ["lunes", "martes", "jueves", "viernes"], "lesiones": ["rodilla"]})
    assert g["volumen"].get("Cuádriceps", 0) >= 4


def test_dias_seguidos_avisan():
    g = R.generar({**BASE, "dias": ["lunes", "martes", "miercoles"]})
    assert any("seguidos" in n for n in g["notas"])


CASA = dict(BASE, equipo="peso_corporal", nivel="principiante")


def _ids(g):
    return [e["id"] for s in g["sesiones"] for e in s["ejercicios"]]


def test_solo_mi_peso_no_trae_maquinas_ni_objetos_que_no_tienes():
    for casa in ([], ["mesa"], ["silla", "toalla", "mochila", "puerta", "escalon", "ligas"]):
        g = R.generar({**CASA, "casa": casa})
        tiene = R.EQUIPOS["peso_corporal"] | set(casa)
        for i in _ids(g):
            assert set(R.POR_ID[i]["equipo"]) & tiene, (i, casa)
            assert not set(R.POR_ID[i]["equipo"]) & tiene & R.PESADO, i
    assert "remo_mesa" not in _ids(R.generar(CASA)) and "remo_mesa" in _ids(R.generar({**CASA, "casa": ["mesa"]}))
    # en el gym no cuentan los objetos de la casa
    assert "remo_mesa" not in _ids(R.generar({**BASE, "casa": ["mesa"]}))


def test_sin_nada_para_jalar_avisa():
    assert any("jalar" in n for n in R.generar(CASA)["notas"])
    assert not any("jalar" in n for n in R.generar({**CASA, "casa": ["puerta"]})["notas"])


def test_escalera_de_lagartijas():
    cero = R.generar({**CASA, "lagartijas": "0", "casa": ["mesa"]})
    empujes = [i for i in _ids(cero) if R.POR_ID[i]["patron"] == "empuje_h"]
    assert empujes and set(empujes) <= {"lagartijas_rodillas", "lagartijas_inclinadas"}
    muchas = R.generar({**CASA, "lagartijas": "15+", "casa": ["silla"]})
    assert "lagartijas_rodillas" not in _ids(muchas) and "lagartijas_declinadas" in _ids(muchas)


def test_que_usa_y_como_hacerlo():
    g = R.generar({**CASA, "casa": ["mesa"]})
    remo = next(e for s in g["sesiones"] for e in s["ejercicios"] if e["id"] == "remo_mesa")
    assert "mesa" in remo["usa"] and remo["que"] and len(remo["pasos"]) >= 3 and remo["ojo"] and remo["anim"]
    gym = R.generar(BASE)
    assert all(not e["usa"] for s in gym["sesiones"] for e in s["ejercicios"] if R.POR_ID[e["id"]]["equipo"][0] in R.PESADO)


def test_todos_los_ejercicios_tienen_guia():
    from nucleo import guia_ejercicios as G
    assert {e["id"] for e in R.EJERCICIOS} <= set(G.GUIA), {e["id"] for e in R.EJERCICIOS} - set(G.GUIA)
    for eid, (que, pasos, ojo, anim) in G.GUIA.items():
        assert que and 2 <= len(pasos) <= 4 and 1 <= len(ojo) <= 2 and anim, eid
        assert not any("—" in t or "…" in t for t in [que, *pasos, *ojo]), eid


def test_cada_animacion_existe_en_la_figura():
    import pathlib
    from nucleo import guia_ejercicios as G
    fig = (pathlib.Path(__file__).parent.parent / "app_cel" / "src" / "figura.jsx").read_text(encoding="utf-8")
    for anim in {g[3] for g in G.GUIA.values()}:
        assert f"{anim}:" in fig, anim


def test_variedad():
    poca = R.generar({**CASA, "variedad": "poca", "casa": ["mesa", "silla"]})
    ids = lambda l: [e["id"] for e in l]
    assert ids(poca["sesiones"][0]["ejercicios"]) == ids(poca["sesiones"][2]["ejercicios"])
    normal = R.generar({**CASA, "casa": ["mesa", "silla"]})
    a, a2 = normal["sesiones"][0]["ejercicios"], normal["sesiones"][2]["ejercicios"]
    comp = lambda l: [e["id"] for e in l if R.POR_ID[e["id"]]["patron"] in R.COMPUESTOS]
    assert comp(a) == comp(a2) and [e["id"] for e in a] != [e["id"] for e in a2]


def test_cambiar_un_ejercicio():
    g = R.generar(BASE)
    e = g["sesiones"][0]["ejercicios"][0]
    otro = e["alternativas"][0]["id"]
    g2 = R.generar({**BASE, "cambios": {e["clave"]: otro}})
    assert g2["sesiones"][0]["ejercicios"][0]["id"] == otro
    assert R.generar({**BASE, "cambios": {e["clave"]: "inventado"}})["sesiones"][0]["ejercicios"][0]["id"] == e["id"]
