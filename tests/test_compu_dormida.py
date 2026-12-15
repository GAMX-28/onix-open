"""Una compu dormida que despierta sola no se hace pasar por prendida (5.92).

Caso real (1 dic 2026): la nube decía «Tu PC está apagada: la nube atiende la app» y a los 13 min «Tu PC está en
línea», y así cada 15 o 20 min. La compu estaba dormida y despertaba sola 3 o 4 min (el mantenimiento de Windows,
Power Nap en la Mac); en ese rato latía como «pc», la app se iba con ella y, al volverse a dormir, lo pendiente se
perdía: a Alex le llegó la notificación de un permiso pero la tarjeta nunca salió en el chat del cel.

Relojes falsos: la espera de 10 s del hilo de la nube «tarda» lo que diga la prueba (900 s = estuvo dormida)."""
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from nucleo import eventos as EV  # noqa: E402

T0 = 1_800_000_000.0


class _Basta(BaseException):
    """Para salir del ciclo del hilo (no la atrapa ningún except Exception)."""


class _Reloj:
    def __init__(self):
        self.t = T0

    def time(self):
        return self.t


class _Espera:
    """El _avisar del hilo: cada wait() avanza el reloj lo que diga la lista; al acabarse, termina la prueba."""
    def __init__(self, reloj, saltos, al_despertar=None):
        self.reloj, self.saltos, self.al_despertar = reloj, list(saltos), al_despertar

    def wait(self, timeout=None):
        if not self.saltos:
            raise _Basta()
        self.reloj.t += self.saltos.pop(0)
        if self.al_despertar:
            self.al_despertar(self.reloj.t)
        return False

    def set(self):
        pass

    def clear(self):
        pass


def _correr(monkeypatch, saltos, ultimo_toque, al_despertar=None, atiende=True, dormir_en=None):
    """Corre el hilo de la nube de una compu con los saltos de reloj dados. Regresa [(t, ruta, dispositivo)] de lo que
    mandó, y el hilo (para ver dormida / puede_sonar). dormir_en: en esa petición (su número) se duerme 15 min y, al
    despertar, la petición falla como en la vida real."""
    reloj = _Reloj()
    mandado = []
    monkeypatch.setattr(EV, "time", reloj)
    monkeypatch.setattr(EV, "DISPOSITIVO", "pc")
    monkeypatch.setattr(EV, "_ip_tailscale", lambda: "100.64.0.5")
    monkeypatch.setattr(EV, "_avisar", _Espera(reloj, saltos, al_despertar))

    def post(url, token, ruta, datos, espera=8):
        mandado.append((reloj.t, ruta, (datos or {}).get("dispositivo")))
        if dormir_en is not None and len(mandado) == dormir_en:
            reloj.t += 900
            raise OSError("timed out")
        if ruta == "/api/compu":
            return {"ok": True, "atiende": atiende, "nombre": "PC", "orden": 0, "quitada": False}
        return {"ok": True}
    monkeypatch.setattr(EV, "_post", post)
    sub = EV.Subidor({"nube": {"url": "http://100.64.0.1:8780", "token": "x" * 32}})
    sub._llave_gamz = lambda url, token: None
    sub._subir = lambda url, token: None
    sub.sin_usar = lambda: reloj.t - ultimo_toque[0]
    with pytest.raises(_Basta):
        sub.run()
    return mandado, sub


def _latidos(mandado, desde):
    return [(t - T0, ruta, d) for t, ruta, d in mandado if t > T0 + desde and ruta in ("/api/compu", "/api/latido")]


def test_desperto_sola_sin_nadie_no_late_como_pc(monkeypatch):
    toque = [T0 - 600]                                    # nadie la toca desde antes de dormirse
    mandado, sub = _correr(monkeypatch, [10, 900, 10, 10, 10, 10], toque)
    assert ("/api/latido" in [r for _, r, _ in mandado])  # antes de dormirse sí latía
    assert _latidos(mandado, 10) == []                   # despierta sola: ni /api/compu ni latido
    assert sub.dormida is True
    assert sub.puede_sonar() is False                     # tampoco suena aquí: la que atiende o la nube


def test_desperto_y_la_tocaron_si_late(monkeypatch):
    toque = [T0 - 600]

    def alguien(t):
        if t >= T0 + 950:                                 # a los 30 s de despertar alguien mueve el mouse
            toque[0] = t - 2
    mandado, sub = _correr(monkeypatch, [10, 900, 10, 10, 10, 10, 10], toque, alguien)
    lat = _latidos(mandado, 10)
    assert lat and lat[0][0] == 950                       # de inmediato, en la primera vuelta después del toque
    assert ("/api/latido" in [r for _, r, _ in lat]) and all(d in (None, "pc") for _, _, d in lat)
    assert not any(t < 950 for t, _, _ in lat)            # mientras nadie la tocaba, no
    assert sub.dormida is False and sub.puede_sonar() is True


def test_nunca_se_durmio_y_nadie_la_toca_si_late(monkeypatch):
    """La Mac mini de servidor: prendida siempre, sin nadie enfrente en horas. Sigue latiendo normal."""
    toque = [T0 - 6 * 3600]
    mandado, sub = _correr(monkeypatch, [10] * 12, toque)
    lat = [x for x in _latidos(mandado, 0) if x[1] == "/api/latido"]
    assert len(lat) >= 5 and all(d == "pc" for _, _, d in lat)
    assert getattr(sub, "dormida", False) is False


def test_despierta_mucho_rato_sin_nadie_vuelve_a_latir(monkeypatch):
    """Si despertó sola pero se quedó prendida más de 10 min (no era mantenimiento, o una vuelta muy lenta), late."""
    toque = [T0 - 600]
    mandado, sub = _correr(monkeypatch, [10, 900] + [60] * 11, toque)
    lat = _latidos(mandado, 10)
    assert lat and min(t for t, _, _ in lat) > 910 + 10 * 60
    assert sub.dormida is False


def test_dormida_a_media_peticion_tambien_cuenta(monkeypatch):
    """Si se durmió a media petición a la nube (no en la espera de 10 s), la vuelta entera tardó de más: también."""
    toque = [T0 - 600]
    mandado, sub = _correr(monkeypatch, [10, 10, 10, 10, 10, 10, 10, 10], toque, dormir_en=3)
    assert [r for _, r, _ in mandado[:3]] == ["/api/compu", "/api/latido", "/api/compu"]   # se durmió en la 3a
    assert _latidos(mandado, 30) == []                    # ya despierta (a los 920 s), sin nadie: no late
    assert sub.dormida is True


def test_la_nube_ignora_un_latido_dormida(monkeypatch, tmp_path):
    sys.path.insert(0, str(RAIZ / "nube"))
    import servidor as S
    monkeypatch.setattr(S, "DB", tmp_path / "nube.db")
    S.guardar_latido({"dispositivo": "pc", "equipo": "PC", "dormida": True})
    with S._candado, S.con() as c:
        assert c.execute("SELECT * FROM latidos WHERE dispositivo = 'pc'").fetchone() is None   # /api/pc: apagada
    S.guardar_latido({"dispositivo": "pc", "equipo": "PC"})
    with S._candado, S.con() as c:
        visto = c.execute("SELECT t FROM latidos WHERE dispositivo = 'pc'").fetchone()["t"]
    S.guardar_latido({"dispositivo": "pc", "equipo": "PC", "dormida": True})
    with S._candado, S.con() as c:                        # el latido de verdad se queda como estaba
        assert c.execute("SELECT t FROM latidos WHERE dispositivo = 'pc'").fetchone()["t"] == visto
    # en la lista de compus: una que late «dormida» no le gana el turno a la que sí está prendida
    monkeypatch.setattr(S, "DB", tmp_path / "compus.db")
    mac, pc = "a" * 10, "b" * 10
    assert S.registrar_compu({"id": pc, "equipo": "PC", "sistema": "windows"})["atiende"] is True   # va primero
    with S._candado, S.con() as c:                        # se durmió hace 15 min
        c.execute("UPDATE compus SET t = t - 900 WHERE id = ?", (pc,))
    assert S.registrar_compu({"id": mac, "equipo": "Mac mini", "sistema": "mac"})["atiende"] is True
    r = S.registrar_compu({"id": pc, "equipo": "PC", "sistema": "windows", "dormida": True})
    assert r["atiende"] is False
    assert S.registrar_compu({"id": mac, "equipo": "Mac mini", "sistema": "mac"})["atiende"] is True
    with S._candado, S.con() as c:
        assert S._quien_atiende(c) == mac
        assert [x["id"] for x in S.compus_para_api(c)["compus"] if x["en_linea"]] == [mac]
