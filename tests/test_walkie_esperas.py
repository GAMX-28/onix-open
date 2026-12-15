"""Las esperas largas del Walkie alcanzan para tus compus y dos dispositivos con la app.

Día de la Expo (4 dic 2026): el log de la Mac dice «Walkie: Hay demasiadas esperas abiertas de tu cuenta» 26 veces
entre las 15:12 y las 18:51. El hub daba 4 esperas por cuenta; la app ocupa 2 (la lista y el chat abierto) y cada
compu prendida otra, aunque no tuviera al Pin. Al dispositivo que llegaba después le tocaba 429 en cada vuelta."""
import sys
import types
from pathlib import Path

import pytest

from nucleo import eventos as EV
from nucleo import pin as P

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "nube"))


class _Sub:
    def __init__(self, atiende, registro=True):
        self.registro, self.atiende, self.yo = registro, atiende, {"orden": 0 if atiende else 1}


def _puente(cerca=False, segunda=False):
    p = P.PuentePin.__new__(P.PuentePin)
    p.segunda = segunda
    p.cerca = types.MethodType(lambda self: cerca, p)
    return p


def test_la_compu_de_relevo_no_ocupa_una_espera(monkeypatch):
    monkeypatch.setattr(EV, "_subidor", _Sub(False))
    assert _puente()._espera_walkie() == 0
    assert _puente(cerca=True)._espera_walkie() == P.ESPERA_WALKIE       # con el Pin cerca sí: a él se le avisa al momento


def test_la_que_atiende_si_espera(monkeypatch):
    monkeypatch.setattr(EV, "_subidor", _Sub(True))
    assert _puente()._espera_walkie() == P.ESPERA_WALKIE


def test_sin_lista_de_compus_tu_otra_compu_no_espera(monkeypatch):
    for sub in (None, _Sub(None, registro=False)):
        monkeypatch.setattr(EV, "_subidor", sub)
        assert _puente(segunda=True)._espera_walkie() == 0
        assert _puente(segunda=False)._espera_walkie() == P.ESPERA_WALKIE


class _Fin(BaseException):
    pass


def test_si_las_esperas_estan_ocupadas_sigue_preguntando_sin_esperar(monkeypatch):
    """Antes, con 429, se dormía 30 s y volvía a pedir con espera: el Pin no se enteraba de sus notas."""
    monkeypatch.setattr(EV, "_subidor", _Sub(True))
    p = _puente()
    pedidas, al_dia, dormidas = [], [], []
    p._nube_walkie = lambda: ("https://nube", "tok")

    def walkie(metodo, resto, *a, **k):
        pedidas.append(resto)
        if resto.startswith("bandeja") and "espera=20" in resto:
            e = RuntimeError("Hay demasiadas esperas abiertas de tu cuenta")
            e.codigo = 429
            raise e
        if len(pedidas) > 8:
            raise _Fin()
        return {"ahora": 5.0, "mensajes": [], "amigos": []}
    p.walkie = walkie
    p._walkie_al_dia = lambda amigos, mensajes: al_dia.append(1)
    monkeypatch.setattr(P.time, "sleep", dormidas.append)
    with pytest.raises(_Fin):
        p._bucle_walkie()
    assert pedidas[0].endswith("espera=20")                              # lo intenta con espera
    assert all(r.endswith("espera=0") for r in pedidas[1:] if r.startswith("bandeja"))
    assert len(al_dia) >= 2                                              # y el Pin sí se pone al día
    assert P.PAUSA_WALKIE in dormidas                                    # sin espera no pregunta en seco


def test_el_walkie_dice_el_codigo_del_error(monkeypatch):
    import io
    import urllib.error
    p = _puente()
    p._nube_walkie = lambda: ("https://nube", "tok")

    def abrir(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {}, io.BytesIO(
            b'{"error": "Hay demasiadas esperas abiertas de tu cuenta"}'))
    monkeypatch.setattr(P.NS, "abrir", abrir)
    with pytest.raises(RuntimeError) as e:
        p.walkie("GET", "bandeja?desde=0&espera=20")
    assert e.value.codigo == 429 and "demasiadas esperas" in str(e.value)


def test_el_hub_da_esperas_para_dos_dispositivos_y_cuatro_compus():
    import walkie_hub as H
    assert H.MAX_ESPERAS == 8
    cinco = [H._espera_walkie("cuenta-x", 20) for _ in range(5)]
    for a in cinco:
        a.__enter__()                                                    # la quinta ya cabe (antes: 429)
    for a in cinco:
        a.__exit__(None, None, None)
    abiertas = [H._espera_walkie("cuenta-y", 20) for _ in range(H.MAX_ESPERAS)]
    for a in abiertas:
        a.__enter__()
    try:
        with pytest.raises(H._PeticionMala):
            with H._espera_walkie("cuenta-y", 20):
                pass
        with H._espera_walkie("cuenta-y", 0):                            # sin espera nunca se rechaza
            pass
    finally:
        for a in abiertas:
            a.__exit__(None, None, None)


def test_la_app_no_se_queda_pidiendo_con_espera_tras_un_429():
    import subprocess
    r = subprocess.run(["node", "--test", str(RAIZ / "app_cel" / "src" / "escucha.test.mjs")], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
    src = RAIZ / "app_cel" / "src"
    for rel in ("mensajes/tienda.js", "mensajes/hilo.jsx", "walkie.jsx", "grupos/mls.js"):
        t = (src / rel).read_text(encoding="utf-8")
        assert "siguienteEscucha(" in t and "espera=20" not in t and "espera = 20" not in t, rel
