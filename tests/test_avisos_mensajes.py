"""Avisos del teléfono para Mensajes y el Walkie (nube/avisos_mensajes.py): un amigo escribía y al teléfono no le
llegaba nada (2 dic 2026). Dicen quién y cuántos, nunca el contenido."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nube"))
import avisos_mensajes as AM  # noqa: E402


class Push:
    def __init__(self, n=1, toma=1):
        self.n, self.toma, self.mandados = n, toma, []

    def cuantas(self):
        return self.n

    def mandar(self, carga, ttl=1800, urgencia="high"):
        self.mandados.append(carga)
        if isinstance(self.toma, Exception):
            raise self.toma
        return self.toma


def _hub(avisos, walkie, pedidas):
    def pedir(ruta):
        pedidas.append(ruta)
        if ruta == "amigos":
            return {"amigos": [{"id": "wosv00000001", "nombre": "Rodrigo"}, {"id": "wana00000004", "nombre": "Ana"}]}
        if ruta == "grupos/lista":
            return {"grupos": [{"grupo": "G_DIRECTO", "tipo": "directo", "amigo": "wosv00000001"}, {"grupo": "G_GRUPO", "tipo": "grupo"}]}
        if ruta.startswith("grupos/avisos"):
            return {"ahora": 2000.0, "grupos": avisos}
        if ruta.startswith("bandeja"):
            return {"ahora": 2001.0, "mensajes": walkie}
        raise AssertionError(ruta)
    return pedir


def test_avisa_quien_y_cuantos_sin_contenido():
    pedidas, p = [], Push()
    v = AM.Vigia(_hub([{"grupo": "G_DIRECTO", "nuevos": 1, "ultimo_t": 1500}, {"grupo": "G_GRUPO", "nuevos": 3, "ultimo_t": 1600}],
                      [{"id": "n1", "de": "wana00000004", "mio": False, "t": 1999, "con": {"nombre": "Ana"}},
                       {"id": "n0", "de": "wana00000004", "mio": True, "t": 1999.5, "con": {"nombre": "Ana"}}], pedidas),
                 lambda: p, reloj=lambda: 1000.0, dormir=lambda s: None)
    v.vuelta()
    assert [(c["titulo"], c["texto"]) for c in p.mandados] == [
        ("Rodrigo", "Mensaje nuevo"), ("Mensajes", "3 mensajes nuevos en un grupo"), ("Ana", "Nota de voz del Walkie")]
    assert p.mandados[0]["abrir"] == "/#mensajes=a:wosv00000001" and p.mandados[1]["abrir"] == "/#mensajes=g:G_GRUPO"
    assert p.mandados[2]["abrir"] == "/#mensajes=a:wana00000004"
    assert all(set(c) == {"titulo", "texto", "tema", "abrir", "id"} for c in p.mandados)    # nada de contenido
    assert "grupos/avisos?desde=1000.0&espera=20" in pedidas and "bandeja?desde=1000.0&espera=0" in pedidas
    assert v.desde_g == 2000.0 and v.desde_w == 2001.0                                      # la siguiente, desde ahí


def test_sin_telefonos_no_le_pregunta_al_hub():
    pedidas, durmio = [], []
    v = AM.Vigia(_hub([], [], pedidas), lambda: Push(0), reloj=lambda: 1000.0, dormir=durmio.append)
    assert v.vuelta() == [] and pedidas == [] and durmio == [30]
    v2 = AM.Vigia(_hub([], [], pedidas), lambda: None, reloj=lambda: 1000.0, dormir=durmio.append)
    assert v2.vuelta() == [] and pedidas == []


def test_lo_viejo_no_suena_al_arrancar():
    pedidas, p = [], Push()
    v = AM.Vigia(_hub([], [{"id": "n1", "de": "wana00000004", "mio": False, "t": 900, "con": {"nombre": "Ana"}}], pedidas),
                 lambda: p, reloj=lambda: 1000.0, dormir=lambda s: None)
    v.vuelta()
    assert p.mandados == []


def test_si_el_hub_falla_reintenta():
    durmio = []

    def pedir(ruta):
        raise OSError("sin red")
    v = AM.Vigia(pedir, lambda: Push(), reloj=lambda: 1000.0, dormir=durmio.append)
    try:
        v.vuelta()
        assert False, "debía lanzar"
    except OSError:
        pass


def _una_vuelta(p, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="onix-nube")
    v = AM.Vigia(_hub([{"grupo": "G_DIRECTO", "nuevos": 1, "ultimo_t": 1500}], [], []), lambda: p,
                 reloj=lambda: 1000.0, dormir=lambda s: None)
    v.vuelta()
    return [(r.levelname, r.getMessage()) for r in caplog.records if "Avisos de Mensajes" in r.getMessage()]


def test_el_log_dice_cuantos_entrego_el_servicio(caplog):
    """3 dic 2026: la nube de Rodrigo decía «1 al teléfono» y a su iPhone no le llegaba nada. Esa cuenta era de los
    avisos armados, no de los que Apple tomó. Ahora dice los dos números y, si no salió ninguno, un warning claro."""
    lineas = _una_vuelta(Push(toma=1), caplog)
    assert ("INFO", "Avisos de Mensajes: 1 al teléfono (1 entregados)") in lineas
    assert not [m for nivel, m in lineas if nivel == "WARNING"]


def test_si_el_servicio_no_toma_ninguno_lo_dice(caplog):
    lineas = _una_vuelta(Push(toma=0), caplog)
    assert ("INFO", "Avisos de Mensajes: 1 al teléfono (0 entregados)") in lineas
    avisos = [m for nivel, m in lineas if nivel == "WARNING"]
    assert len(avisos) == 1 and "no entregó ninguno de 1" in avisos[0] and "Push:" in avisos[0]


def test_si_mandar_truena_cuenta_cero_y_avisa(caplog):
    lineas = _una_vuelta(Push(toma=OSError("sin red")), caplog)
    assert ("INFO", "Avisos de Mensajes: 1 al teléfono (0 entregados)") in lineas
    assert any(nivel == "WARNING" and "no se pudo mandar uno (OSError)" in m for nivel, m in lineas)
    assert any(nivel == "WARNING" and "no entregó ninguno" in m for nivel, m in lineas)
