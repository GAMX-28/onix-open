"""Mandaste una foto sin escribir nada y luego «léelo»: Ónix contestaba «no me llegó ninguna foto». Ahora el
siguiente mensaje del chat se lleva la foto (hasta 15 minutos, una vez)."""
import types

from nucleo import pin as P


def _puente(tmp_path, monkeypatch):
    from nucleo import acciones as A
    monkeypatch.setattr(A, "carpeta_recibidos", lambda: tmp_path)
    pu = object.__new__(P.PuentePin)
    pu.cerebro = types.SimpleNamespace()
    pu.token, pu.puerto = "t", 8766
    pu._pc_por_tailscale = lambda: None
    return pu


def test_la_foto_sin_mensaje_la_usa_el_siguiente(tmp_path, monkeypatch):
    pu = _puente(tmp_path, monkeypatch)
    r = pu.archivo_del_cel(b"\x89PNG....", nombre="Captura 08.55.37.png", tipo="image/png")
    assert "Ya tengo la foto" in r and "Dime qué hago" in r
    texto = pu.con_archivo_pendiente("Léelo, son mis pastillas")
    assert texto.startswith("Léelo, son mis pastillas") and str(tmp_path / "Captura 08.55.37.png") in texto
    assert pu.con_archivo_pendiente("otra cosa") == "otra cosa"            # una sola vez


def test_la_foto_vieja_ya_no_se_cuela(tmp_path, monkeypatch):
    pu = _puente(tmp_path, monkeypatch)
    pu.archivo_del_cel(b"datos", nombre="recibo.pdf", tipo="application/pdf")
    t0 = pu._archivo_pendiente[1]
    assert pu.con_archivo_pendiente("hola", ahora=t0 + P.ARCHIVO_PENDIENTE_SEG + 1) == "hola"
    assert pu._archivo_pendiente is None


def test_borrar_la_platica_olvida_la_foto(tmp_path, monkeypatch):
    pu = _puente(tmp_path, monkeypatch)
    pu.archivo_del_cel(b"\x89PNG", nombre="a.png", tipo="image/png")
    assert pu.con_archivo_pendiente(P.BORRAR_PLATICA) == P.BORRAR_PLATICA
    assert pu._archivo_pendiente is None


def test_el_chat_de_la_app_la_trae():
    fuente = open(P.__file__, encoding="utf-8").read()
    assert 'if desde == "app":                          # la foto que mandaste antes sin escribir nada' in fuente
