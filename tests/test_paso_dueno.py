"""El dueño ya puso su contraseña en el portal (o entró con Google/Apple): su Ónix no le vuelve a pedir contraseña, solo
el segundo paso. El pase que manda el portal sirve una vez, vence, es solo de tus correos y nunca vale como sesión."""
import importlib
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _modulos(monkeypatch, tmp_path):
    monkeypatch.setenv("ONIX_NUBE_DATOS", str(tmp_path))
    monkeypatch.setenv("ONIX_BASE", str(tmp_path))
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S
    P = importlib.import_module("portal")
    monkeypatch.setattr(S, "CFG", {"portal_secreto": "s-dueno", "dueno_correos": ["alex@x.com"]})
    S._pasos_usados.clear()
    return S, P


def test_pase_del_portal_abre_el_segundo_paso_una_vez(monkeypatch, tmp_path):
    S, P = _modulos(monkeypatch, tmp_path)
    pase = P.firmar_paso("s-dueno", "alex@x.com", "clave")
    assert S.paso_del_portal(pase) == ("alex@x.com", "clave")
    assert S.paso_del_portal(pase) is None                          # un solo uso
    assert S.paso_del_portal(P.firmar_paso("s-dueno", "alex@x.com", "google")) == ("alex@x.com", "google")


def test_pase_ajeno_vencido_o_de_otro_correo_no_sirve(monkeypatch, tmp_path):
    S, P = _modulos(monkeypatch, tmp_path)
    assert S.paso_del_portal(P.firmar_paso("otro-secreto", "alex@x.com", "clave")) is None
    assert S.paso_del_portal(P.firmar_paso("s-dueno", "intruso@x.com", "clave")) is None
    assert S.paso_del_portal(P.firmar_paso("s-dueno", "alex@x.com", "clave", ahora=time.time() - 600)) is None
    assert S.paso_del_portal("basura") is None and S.paso_del_portal("") is None


def test_el_pase_nunca_vale_como_sesion(monkeypatch, tmp_path):
    S, P = _modulos(monkeypatch, tmp_path)
    monkeypatch.setattr(S, "CFG", {"portal_secreto": "s-dueno"})    # aunque no haya lista de correos
    assert not S.sesion_del_portal_ok(P.firmar_paso("s-dueno", "alex@x.com", "clave"))
