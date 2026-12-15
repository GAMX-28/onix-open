"""El vidrio de la isla en Windows no se reacomoda de gusto (eso era el parpadeo en el escritorio y en algunas apps)."""
import types

from nucleo import vidrio_win as VW

ISLA = (100, 0, 400, 60)


def test_una_ventana_que_no_toca_la_isla_no_cuenta():
    barra = (True, (0, 1040, 1920, 1080))                 # la barra de tareas, abajo
    escondida = (False, (0, 0, 1920, 1080))
    assert VW.nada_en_medio([barra, escondida], ISLA)
    assert not VW.nada_en_medio([(True, (300, 20, 700, 500))], ISLA)


def _vidrio(justo_abajo):
    v = object.__new__(VW.VidrioComp)
    llamadas = []
    u = types.SimpleNamespace(SetWindowPos=lambda *a: llamadas.append(a))
    v.a = {"user32": u, "wt": types.SimpleNamespace(HWND=lambda x: x)}
    v.hwnd = 7
    v._lugar = (0, 0, 460, 860)
    v._justo_abajo = lambda encima: justo_abajo
    v._quien_en_medio = lambda encima: "Algo"
    return v, llamadas


def test_si_ya_esta_abajo_no_lo_toca():
    v, llamadas = _vidrio(True)
    for i in range(10):
        v.colocar(0, 0, 460, 860, encima=5, ahora=1000 + i)
    assert llamadas == []


def test_si_otra_ventana_se_mete_una_y_otra_vez_se_queda_quieto():
    v, llamadas = _vidrio(False)
    for i in range(12):                                   # cada 1.5 s, como el reloj de la isla
        v.colocar(0, 0, 460, 860, encima=5, ahora=1000 + i * 1.5)
    assert len(llamadas) == VW.PELEA_VECES                # 4 reacomodos y luego descansa 90 s
    v.colocar(0, 0, 460, 860, encima=5, ahora=1000 + 12 * 1.5 + VW.PELEA_PAUSA + 1)
    assert len(llamadas) == VW.PELEA_VECES + 1            # pasado el descanso, vuelve a intentar
