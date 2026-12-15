"""Al decir en la app «Sí, dice lo mismo», el Pin deja de enseñar su huella (antes se quedaba hasta 3 minutos)."""
import time

from nucleo import pin as P


def puente():
    return P.PuentePin.__new__(P.PuentePin)           # sin arrancar nada: solo lo de la huella


def test_sin_confirmar_no_esta_vista():
    assert puente().huella_vista() is False


def test_confirmar_la_marca_vista(monkeypatch):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    p = puente()
    r, codigo = p.confirmar_vinculo({})
    assert r == {"ok": True} and codigo == 200 and p.huella_vista() is True


def test_caduca_a_los_cinco_minutos(monkeypatch):
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    p = puente()
    p.confirmar_vinculo({})
    p._huella_vista = time.time() - 301
    assert p.huella_vista() is False


def test_en_la_nube_se_le_pasa_a_tu_pc(monkeypatch):
    monkeypatch.setenv("ONIX_NUBE", "1")
    p = puente()
    llamadas = []
    p._a_tu_pc = lambda ruta, datos=None, espera=15: llamadas.append(ruta) or {"ok": True}
    r, codigo = p.confirmar_vinculo({})
    assert llamadas == ["/cel/pin/confirmar"] and r == {"ok": True} and codigo == 200
    assert p.huella_vista() is False             # quien lo apunta es tu PC, no la nube


def test_si_tu_pc_no_contesta_no_truena(monkeypatch):
    monkeypatch.setenv("ONIX_NUBE", "1")
    p = puente()

    def falla(*a, **k):
        raise OSError("sin PC")
    p._a_tu_pc = falla
    assert p.confirmar_vinculo({}) == ({"ok": False}, 200)
