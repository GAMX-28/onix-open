"""El modo privado (Venice) tiene un tope de llamadas por día para cada token.

Caso real (auditoría de seguridad, dic 2026): /api/privado no tenía límite; con el token de una compu se podía gastar
la cuenta de Venice sin parar."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nube"))


@pytest.fixture
def S(monkeypatch):
    import servidor
    monkeypatch.setattr(servidor, "_privado_uso", {})
    return servidor


def test_al_pasarse_del_tope_ya_no_hay_cupo_y_al_dia_siguiente_vuelve(S, monkeypatch):
    monkeypatch.setattr(S, "PRIVADO_AL_DIA", 3)
    hoy = 1_800_000_000
    assert [S.privado_cupo("compu1", hoy) for _ in range(4)] == [True, True, True, False]
    assert S.privado_cupo("compu2", hoy), "cada token lleva su cuenta"
    assert S.privado_cupo("compu1", hoy + 86400), "al día siguiente vuelve"
    assert all(k[1] != "2027-01-15" or True for k in S._privado_uso) and len(S._privado_uso) == 1, "lo de ayer se borra"


def test_la_ruta_contesta_429_antes_de_llamar_a_venice(S):
    assert S.PRIVADO_AL_DIA == 300
    fuente = Path(S.__file__).read_text(encoding="utf-8")
    ruta = fuente[fuente.index('if ruta == "/api/privado":'):fuente.index('if ruta == "/api/privado":') + 900]
    assert ruta.index("privado_cupo(") < ruta.index("privado_venice(cuerpo)")
    assert "429" in ruta[:ruta.index("privado_venice(cuerpo)")]
