"""El aviso «Hay una versión nueva» lleva a donde está el botón.

Antes la notificación abría Inicio y el aviso con «Actualizar ahora» quedaba hasta abajo (o ni salía si te
atendía otra compu). Ahora abre /#actualizar (Ajustes › Actualización de software) y la app lo sabe abrir."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
from nucleo import al_cel as AC  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent


def _cel(tmp_path, monkeypatch):
    monkeypatch.setattr(AC, "ARCHIVO", tmp_path / "avisos_app.json")
    cel = AC.AlCel({}, app=None)
    mandados = []
    cel._push = lambda titulo, texto, id_, tema=None, abrir="/": mandados.append(abrir)
    return cel, mandados


def test_un_aviso_normal_abre_inicio(tmp_path, monkeypatch):
    """En Inicio, y en ese mismo aviso (/#aviso-<id>): la app lo busca y lo abre completo."""
    cel, mandados = _cel(tmp_path, monkeypatch)
    aid = cel.mandar("Tu resumen del día", directo=True)
    assert mandados == [f"/#aviso-{aid}"]


def test_el_aviso_de_version_abre_actualizacion(tmp_path, monkeypatch):
    cel, mandados = _cel(tmp_path, monkeypatch)
    aid = cel.mandar("Hay una versión nueva de Ónix: <b>5.17</b> (tienes 5.16).", html=True,
                     botones=[[("Actualizar ahora", "upd:si")]], directo=True, abrir="/#actualizar")
    assert mandados == ["/#actualizar"]
    aviso = next(a for a in cel.estado()["avisos"] if a["id"] == aid)
    assert aviso["botones"][0][0]["d"] == "upd:si"           # y en Avisos sigue con su botón


def test_app_py_manda_el_aviso_a_actualizacion():
    fuente = (RAIZ / "app.py").read_text(encoding="utf-8")
    bloque = fuente[fuente.index("def _vigilar_actualizaciones"):fuente.index("def actualizar_desde_app")]
    assert 'abrir="/#actualizar"' in bloque


def test_la_app_abre_actualizacion_con_el_hash():
    main = (RAIZ / "app_cel" / "src" / "main.jsx").read_text(encoding="utf-8")
    assert '"#actualizar"' in main and 'id: "actualizar"' in main and "hashchange" in main
    ajustes = (RAIZ / "app_cel" / "src" / "ajustes.jsx").read_text(encoding="utf-8")
    assert re.search(r"^\s*actualizar: \(", ajustes, re.M)      # la página existe con ese id
    inicio = (RAIZ / "app_cel" / "src" / "pantallas.jsx").read_text(encoding="utf-8")
    assert "<HayVersion" in inicio                             # y en Inicio sale arriba con su botón
    app_html = (RAIZ / "nube" / "app.html").read_text(encoding="utf-8")
    assert "#actualizar" in app_html and "Versión nueva" in app_html   # la app armada ya lo trae
