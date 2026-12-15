"""La Zero no se actualiza por Wi-Fi (no le cabe el firmware dos veces): Ónix ni lo compila ni se lo manda."""
from nucleo import pin as P


class Pin:
    _auto_fw_vuelta = P.Pin._auto_fw_vuelta if hasattr(P, "Pin") else None
    actualizar_pin = None

    def __init__(self, placa):
        self.fw_placa, self.llamadas = placa, []
        self._auto_fw = {"fuente": 0.0, "enviado": 0.0, "fallo": 0.0}
        self.ultimo_uso, self.grabando_pin, self._actualizar, self.bateria, self.cargando = 0, None, None, None, False

    def conf(self): return {}
    def cerca(self): return True
    def _compilar_si_cambio(self): self.llamadas.append("compilar"); return True
    def _estado_firmware(self): self.llamadas.append("estado"); return {"hay": True, "nueva": True, "fecha": 5.0}
    def _firmware_bin(self): self.llamadas.append("bin"); raise AssertionError("no debe leer el firmware")


def _clase():
    return next(v for v in vars(P).values() if isinstance(v, type) and "_auto_fw_vuelta" in vars(v))


def test_la_actualizacion_sola_se_salta_la_zero():
    C = _clase()
    Pin._auto_fw_vuelta = C._auto_fw_vuelta
    p = Pin("onix-zero")
    p._auto_fw_vuelta()
    assert p.llamadas == []                                 # ni compila (estorbaba al SUBIR_AL_PIN) ni manda


def test_actualizar_desde_la_app_dice_que_va_por_cable(monkeypatch):
    C = _clase()
    monkeypatch.delenv("ONIX_NUBE", raising=False)
    Pin.actualizar_pin = C.actualizar_pin
    p = Pin("onix-zero")
    r = p.actualizar_pin({})
    assert r["ok"] is False and "por cable" in r["error"] and "SUBIR_AL_PIN" in r["error"]
    assert "compilar" not in p.llamadas and "bin" not in p.llamadas
    assert p.actualizar_pin({"ver": True})["hay"] is True    # preguntar si hay uno nuevo sigue contestando


def test_las_demas_placas_siguen_igual():
    C = _clase()
    Pin._auto_fw_vuelta = C._auto_fw_vuelta
    Pin.actualizar_pin = lambda self, d=None: (self.llamadas.append("mandar") or {"mensaje": "ok"})
    p = Pin("onix-proto")
    p._auto_fw_vuelta()
    assert p.llamadas == ["compilar", "estado", "mandar"]
