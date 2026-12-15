"""Se carga antes que los tests: el SDK de Claude de verdad (si está instalado) va primero, para que las pruebas de
permisos (tests/test_inyeccion.py) usen sus clases reales aunque otro archivo de pruebas instale módulos de mentiras.

Y antes de cualquier import de Ónix: lo que las pruebas guardan (config.json, onix.log, ajustes_tiempos.json…) va a
una carpeta temporal, no a la del proyecto, donde está tu Ónix de verdad (ver nucleo/rutas.py)."""
import os
import tempfile

os.environ["ONIX_DATOS_PRUEBAS"] = tempfile.mkdtemp(prefix="onix-pruebas-")
try:
    import claude_agent_sdk  # noqa: F401
except Exception:
    pass

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

_RAIZ = Path(__file__).resolve().parent.parent
# Lo de verdad de esta compu que ninguna prueba debe tocar. El 1 dic 2026 una corrida dejó nube_conexion.json
# apuntando a http://127.0.0.1:1 con token «x» y la Mac dejó de llegar a tu nube (salía «Apagada» estando prendida;
# docs/FALLAS_Y_ARREGLOS.md, 5.98). Solo lo escribe vincular.py, nunca Ónix andando, así que regresarlo no pisa nada.
_INTOCABLES = ("nube_conexion.json",)


def _foto(raiz=None):
    raiz = raiz or _RAIZ
    return {n: ((raiz / n).read_bytes() if (raiz / n).exists() else None) for n in _INTOCABLES}


def _regresar(antes, raiz=None):
    """Regresa como estaban los intocables que cambiaron desde la foto «antes»; dice cuáles."""
    raiz = raiz or _RAIZ
    tocados = [n for n, v in _foto(raiz).items() if v != antes[n]]
    for n in tocados:
        ruta = raiz / n
        if antes[n] is None:
            ruta.unlink(missing_ok=True)
        else:
            ruta.write_bytes(antes[n])
            try:
                os.chmod(ruta, 0o600)
            except OSError:
                pass
    return tocados


@pytest.fixture(autouse=True)
def _no_tocar_lo_de_verdad():
    """Si una prueba cambia o borra un intocable, se regresa como estaba en ese momento y esa prueba truena diciendo
    cuál: así se sabe quién fue y la compu sigue conectada."""
    antes = _foto()
    yield
    tocados = _regresar(antes)
    if tocados:
        pytest.fail(f"Esta prueba tocó {', '.join(tocados)} de verdad (en {_RAIZ}); ya se regresó como estaba.")
