"""Tu dieta: las cuentas las hace el código (Mifflin-St Jeor y reglas de la investigación), no Claude; y a quien no
le toca déficit automático (menores, embarazo, TCA, riñón, insulina, peso bajo) se queda en mantener."""
from nucleo import dieta as D

BASE = dict(sexo="hombre", edad=20, peso=75, altura=175, actividad="moderado")


def test_mifflin_y_gasto():
    c = D.calcular({**BASE, "objetivo": "mantener"})
    assert c["bmr"] == 1750                       # 10*75 + 6.25*175 - 5*20 + 5 = 1748.75
    assert c["gasto"] == c["kcal"] == 2700        # 1748.75 * 1.55 = 2710.6
    assert c["proteina"] == 120 and c["fibra"] == round(14 * 2.7)


def test_bajar_medio_por_ciento_con_tope_y_piso():
    c = D.calcular(dict(sexo="mujer", edad=30, peso=95, altura=160, actividad="ligero", objetivo="bajar"))
    assert c["gasto"] - c["kcal"] <= 750 and c["cambio_semana_kg"] < 0
    assert c["proteina"] == round(25 * 1.6 ** 2 * 2.0 / 5) * 5     # IMC > 27: sobre el peso con IMC 25
    chica = D.calcular(dict(sexo="mujer", edad=60, peso=50, altura=150, actividad="sedentario", objetivo="bajar"))
    assert chica["kcal"] >= 1200


def test_subir_con_tope():
    c = D.calcular({**BASE, "objetivo": "subir"})
    assert 0 < c["kcal"] - c["gasto"] <= 350
    assert c["kcal"] == 4 * c["proteina"] + 9 * c["grasa"] + 4 * c["carbs"] or abs(c["kcal"] - (4 * c["proteina"] + 9 * c["grasa"] + 4 * c["carbs"])) < 10


def test_sin_deficit_automatico():
    for extra in (dict(edad=16), dict(cuidados=["embarazo"]), dict(cuidados=["tca"]), dict(cuidados=["renal"]),
                  dict(cuidados=["diabetes_insulina"]), dict(peso=50, altura=180)):
        c = D.calcular({**BASE, "objetivo": "bajar", **extra})
        assert c["objetivo"] == "mantener" and c["avisos"], extra
    assert D.calcular({**BASE, "objetivo": "bajar", "cuidados": ["tca"]})["sin_numeros"]
    assert D.calcular({**BASE, "objetivo": "bajar", "cuidados": ["renal"]})["proteina"] is None


def test_faltan_datos():
    assert "Falta" in D.calcular({"peso": 70})["error"]
    assert "Falta" in D.calcular({**BASE, "objetivo": "bajar", "peso": 900})["error"]


def test_menu_y_super(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    import importlib
    from nucleo import vida as V
    importlib.reload(V)
    monkeypatch.setattr(V, "_sincronizar_luego", lambda: None, raising=False)
    assert "Tu meta" in V.dieta_perfil({**BASE, "objetivo": "subir"})
    assert V._comida(V._leer())["objetivo"]["kcal"] == D.calcular({**BASE, "objetivo": "subir"})["kcal"]
    r = V.dieta_menu([{"nombre": "Desayuno", "opciones": [{"que": "Huevos a la mexicana", "porciones": "2 huevos, 2 tortillas, ½ taza de frijol",
                                                             "kcal": 520, "proteina": 28, "carbs": 50, "grasa": 22}]},
                      {"nombre": "x", "opciones": "basura"}])
    assert "1 comidas" in r
    assert V._dieta(V._leer())["menu"][0]["opciones"][0]["kcal"] == 520
    V.dieta_al_super()
    cosas = [x["que"].lower() for x in V._super(V._leer())["lista"]]
    assert any("huevo" in c for c in cosas) and any("tortilla" in c for c in cosas)
