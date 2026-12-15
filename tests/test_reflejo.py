"""Tu reflejo (nube/reflejo.py): las cuentas y, sobre todo, lo que NO puede salir de ahí."""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
import reflejo as R  # noqa: E402

AHORA = dt.datetime(2026, 11, 20, 18, 0, tzinfo=dt.timezone.utc).timestamp()
DIA = 86400


def ev(i, texto, hace_dias=1.0, origen="cel", via="claude", **k):
    return {"id": f"e{i}", "t": AHORA - hace_dias * DIA, "origen": origen, "texto": texto, "via": via, **k}


def base():
    return [
        ev(1, "pon mi playlist de estudio", 1, "pin", "rapido", acciones="spotify_reproducir"),
        ev(2, "pon mi playlist de estudio", 2, "pin", "rapido", acciones="spotify_reproducir"),
        ev(3, "pon mi playlist de estudio", 3, "pin", "rapido", acciones="spotify_reproducir"),
        ev(4, "abre vs code y el proyecto de la escuela", 3, "voz", herramientas="abrir_app"),
        ev(5, "qué entregas tengo esta semana", 4, "cel", herramientas="entregas_tec"),
    ]


def todo(x):
    return json.dumps(x, ensure_ascii=False)


# ------------------------------------------------------------------ periodos
def test_los_cinco_periodos_y_su_tramo_anterior():
    for p in R.PERIODOS:
        desde, hasta, a_desde, a_hasta = R.rango(p, AHORA)
        assert a_desde < a_hasta <= desde < hasta <= AHORA
    desde, hasta, a_desde, a_hasta = R.rango("mes", AHORA)
    assert dt.datetime.fromtimestamp(desde, dt.timezone.utc).day == 1
    assert round((hasta - desde) - (a_hasta - a_desde)) == 0          # mismos días del mes pasado: comparación pareja
    desde, hasta, _, _ = R.rango("mes_pasado", AHORA)
    assert dt.datetime.fromtimestamp(desde, dt.timezone.utc).month == 10
    assert dt.datetime.fromtimestamp(hasta, dt.timezone.utc).month == 11


def test_periodo_desconocido_no_pasa():
    try:
        R.rango("siempre", AHORA)
    except ValueError:
        return
    raise AssertionError("aceptó un periodo que no existe")


# ------------------------------------------------------------------ cuentas
def test_cifras_del_periodo():
    desde, hasta, _, _ = R.rango("mes", AHORA)
    c = R.cifras(base(), desde, hasta)
    assert c["total"] == 5 and c["dias_activos"] == 4 and c["racha"] == 4
    assert c["canales"][0] == {"n": "Pin", "v": 3, "pct": 60}
    assert c["hora_pico"] == 18 and c["dia_mas_activo"] in R.DIAS
    assert sum(x["n"] for x in c["serie"]) == 5 and c["paso"] == "dia"


def test_la_grafica_se_agrupa_en_periodos_largos():
    desde, hasta, _, _ = R.rango("12m", AHORA)
    c = R.cifras(base(), desde, hasta)
    assert c["paso"] == "mes" and 12 <= len(c["serie"]) <= 13


def test_periodo_vacio_no_truena():
    r = R.armar([], "3m", AHORA)
    assert r["cifras"]["total"] == 0 and r["se_nota"] == [] and r["cuatro_d"] == [] and r["sugerencias"] == []
    assert r["antes"] is None and r["pregunta"]


# ------------------------------------------------------------------ privacidad
def test_lo_del_modo_privado_no_entra():
    privados = [
        ev(10, "algo muy privado uno", via="privado"),
        ev(11, "algo muy privado dos", modelo="kimi-k2-6"),
        ev(12, "algo muy privado tres", modelo="deepseek-v4-1-flash-uncensored"),
        ev(13, "algo muy privado cuatro", privado=1),
    ]
    r = R.armar(base() + privados, "mes", AHORA)
    assert r["cifras"]["total"] == 5
    assert "muy privado" not in todo(r) and "muy privado" not in todo(R.para_modelo(base() + privados, "mes", AHORA))


def test_las_ordenes_de_invitados_no_se_mezclan():
    ajenas = [
        ev(20, "pon reguetón a todo volumen", origen="invitado", acciones="spotify_reproducir"),
        ev(21, "pon reguetón a todo volumen", origen="walkie", acciones="spotify_reproducir"),
        ev(22, "pon reguetón a todo volumen", invitado="ana", acciones="spotify_reproducir"),
        ev(23, "pon reguetón a todo volumen", de="ana", acciones="spotify_reproducir"),
    ]
    r = R.armar(base() + ajenas, "mes", AHORA)
    assert r["cifras"]["total"] == 5 and "reguet" not in todo(r)
    assert not any(c["n"] not in ("Pin", "Cel", "Voz en la compu") for c in r["cifras"]["canales"])


def test_salud_solo_como_categoria_sin_numero_y_nunca_arriba():
    salud = [ev(30 + i, t, 1 + i / 10, herramientas="vida") for i, t in enumerate(
        ["comí tres tacos y un refresco", "hoy fui al gym, hice pierna", "ya me tomé la pastilla de la presión",
         "me siento triste hoy", "anota 600 calorías de la cena", "cuánta proteína llevo"])]
    eventos = base() + salud
    r = R.armar(eventos, "mes", AHORA)
    filas = r["temas"]["filas"]
    fila = [f for f in filas if f["id"] == "salud"][0]
    assert fila == {"id": "salud", "nombre": "Salud", "sensible": True}      # ni cuenta ni porcentaje
    assert filas[0]["id"] != "salud" and filas[-1]["id"] == "salud"          # aunque sea de lo que más hay
    assert sum(f["pct"] for f in filas if "pct" in f) in (99, 100, 101)      # lo demás suma 100 sin contarla
    assert not any("n" in f for f in filas)                                  # sin cuentas: no se puede deducir
    for palabra in ("tacos", "gym", "pastilla", "triste", "calorías", "proteína"):
        assert palabra not in todo(r) and palabra not in todo(R.para_modelo(eventos, "mes", AHORA))
    assert "Salud" not in todo(R.para_modelo(eventos, "mes", AHORA))         # al modelo ni el nombre


def test_si_solo_hubo_temas_personales_no_se_desglosa():
    solo = [ev(40 + i, "comí dos tacos", 1 + i, herramientas="vida") for i in range(3)]
    r = R.armar(solo, "mes", AHORA)
    assert r["temas"] == {"filas": [], "solo_personales": True}


def test_no_sale_contenido_de_correos_ni_mensajes():
    correo = [
        ev(50, "mándale un correo a Ramiro diciéndole que el contrato se firma el lunes", herramientas="correo_mandar",
           respuesta="Listo, le escribí a ramiro@empresa.mx: «El contrato se firma el lunes»"),
        ev(51, "qué correos tengo sin contestar", herramientas="sin_contestar",
           respuesta="Tienes 3: el banco te cobra 4,500 de anualidad, tu mamá pregunta por el sábado…"),
        ev(52, "dile a Paula por whatsapp que llego tarde", herramientas="whatsapp_mensaje"),
        ev(53, "léeme el último mail del banco", via="claude"),               # sin herramienta, pero habla de correo
    ]
    eventos = base() + correo
    r, m = todo(R.armar(eventos, "mes", AHORA)), todo(R.para_modelo(eventos, "mes", AHORA))
    for palabra in ("Ramiro", "contrato", "anualidad", "ramiro@", "Paula", "llego tarde", "banco"):
        assert palabra not in r and palabra not in m
    assert "Correo" in r                                                      # la categoría sí cuenta


def test_la_respuesta_de_onix_nunca_sale():
    eventos = base() + [ev(60, "qué tengo mañana", herramientas="agenda", respuesta="Mañana: cita con el notario a las 9")]
    assert "notario" not in todo(R.armar(eventos, "mes", AHORA))
    assert "notario" not in todo(R.para_modelo(eventos, "mes", AHORA))


def test_los_ejemplos_van_recortados_y_sin_datos():
    assert R.recorte("mi contraseña del banco es gato123") == ""
    assert "@" not in R.recorte("avísale a pepe@correo.mx que ya")
    assert "5512345678" not in R.recorte("márcale al 55 1234 5678 ahorita") and "(número)" in R.recorte("márcale al 55 1234 5678 ahorita")
    largo = R.recorte("abre el documento de la presentación de la expo y ponle las tres capturas nuevas del reflejo que tomamos", 60)
    assert len(largo) <= 60 and not largo.endswith(("…", " "))


def test_al_modelo_solo_van_agregados_y_recortes():
    m = R.para_modelo(base(), "mes", AHORA)
    assert set(m) == {"periodo", "ordenes", "dias_activos", "hora_pico", "dia_mas_activo", "racha", "canales",
                      "resueltas_sin_modelo_pct", "temas", "palabras_por_orden", "ordenes_que_corrigen",
                      "ordenes_que_piden_revisar", "repetidas", "ejemplos"}
    assert all(len(t) <= 80 for ts in m["ejemplos"].values() for t in ts)
    assert sum(len(ts) for ts in m["ejemplos"].values()) <= 3 * len(R.CATEGORIAS)


# ------------------------------------------------------------------ observaciones y sugerencias
def test_lo_del_modelo_se_filtra():
    datos = R.para_modelo(base(), "mes", AHORA)
    malo = {"se_nota": [{"t": "Noté que me pides música casi diario", "ejemplo": "x"},
                        {"t": "Siempre pides lo mismo en las mañanas", "ejemplo": ""},
                        {"t": "El 60% de tus órdenes son de música", "ejemplo": ""}],
            "cuatro_d": {"delegacion": {"t": "Yo veo que delegas mucho", "ejemplo": ""}}}
    o = R.observaciones(malo, datos)
    assert o["fuente"] == "reglas" and len(o["se_nota"]) >= 3 and set(o["cuatro_d"]) == {k for k, _, _ in R.CUATRO_D}
    bueno = {"se_nota": [{"t": "La música es lo primero que pides al sentarte a estudiar", "ejemplo": "«pon mi playlist de estudio»"}] * 3,
             "cuatro_d": {k: {"t": "Una observación corta y concreta sobre cómo pides", "ejemplo": "«abre vs code»"} for k, _, _ in R.CUATRO_D}}
    o = R.observaciones(bueno, datos)
    assert o["fuente"] == "modelo" and o["se_nota"][0]["ejemplo"].startswith("«")


def test_sin_modelo_hay_reflejo_completo_y_sin_calificaciones():
    r = R.armar(base(), "mes", AHORA)
    assert 3 <= len(r["se_nota"]) <= 5 and [d["id"] for d in r["cuatro_d"]] == [k for k, _, _ in R.CUATRO_D]
    assert not any(k in d for d in r["cuatro_d"] for k in ("puntos", "calificacion", "nivel", "score"))


def test_sugerencias_llevan_a_pantallas_que_existen():
    clima = [ev(70 + i, "cómo va a estar el clima", i + 0.45, "pin", "rapido", acciones="clima") for i in range(5)]
    desde, hasta, _, _ = R.rango("mes", AHORA)
    s = R.sugerencias(base() + clima, desde, hasta)
    assert s[0]["id"] == "clima" and s[0]["ir"] == {"ajuste": "manana", "titulo": "Resumen de la mañana y la noche"}
    ajustes = (Path(__file__).resolve().parent.parent / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    for x in R.sugerencias(base() + clima + [ev(90 + i, "riega las plantas del balcón", i + 0.1) for i in range(6)], desde, hasta):
        if "ajuste" in x["ir"]:
            assert f"\n  {x['ir']['ajuste']}: (" in ajustes, x["ir"]
        else:
            assert x["ir"]["que"] in ("tareas", "proyectos")
        assert x["boton"].startswith("Abrir ")


def test_la_pregunta_cambia_al_volver_a_generar():
    a, b = R.pregunta("mes", AHORA, 0), R.pregunta("mes", AHORA, 1)
    assert a != b and a in R.PREGUNTAS and R.pregunta("mes", AHORA, 0) == a
    assert R.pregunta("mes", AHORA + 8 * DIA, 0) in R.PREGUNTAS
