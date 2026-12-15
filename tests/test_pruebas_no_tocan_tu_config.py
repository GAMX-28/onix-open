"""Las pruebas no escriben en la carpeta del proyecto: ahí vive tu Ónix de verdad (config.json, onix.log)."""
import pathlib


def test_los_datos_de_las_pruebas_van_aparte():
    from nucleo import rutas
    proyecto = pathlib.Path(__file__).resolve().parent.parent
    assert rutas.DATOS != proyecto and rutas.CONFIG.parent != proyecto and rutas.LOG.parent != proyecto
