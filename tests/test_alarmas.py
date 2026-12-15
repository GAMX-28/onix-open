"""Alarmas, timers y recordatorios de punta a punta, sin red: qué le llega a Pushover y a la app.

    python3 tests/test_alarmas.py          (o: python3 -m pytest tests/test_alarmas.py)

Cubre lo tuyo (PC con o sin ti enfrente, la nube con tus compus apagadas) y lo de un cliente (sus llaves puestas
desde la app llegan a su PC sin preguntar, y las que pegó en la ventana de su PC llegan a su nube)."""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(__file__))
import _arnes as A  # noqa: E402

A.preparar()
import app  # noqa: E402
from unittest.mock import MagicMock  # noqa: E402

from nucleo import celular as CEL  # noqa: E402
from nucleo import claves_cel as CC  # noqa: E402
from nucleo.al_cel import AlCel  # noqa: E402


class _TimerDemonio(threading.Timer):            # que un «callar en 2 min» no detenga el final de las pruebas
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.daemon = True


app.threading.Timer = _TimerDemonio
LLAVES = {"usuario": "u" * 30, "token": "t" * 30, "cada": 30}


def _cerebro(cfg=None, junto_a_la_pc=False):
    app.CFG.clear()
    app.CFG.update(cfg if cfg is not None else {"pushover": dict(LLAVES)})
    c = app.Cerebro.__new__(app.Cerebro)
    c.puente, c.voz, c.oido, c.pin, c.sonando, c._ultimo_sonado = MagicMock(), None, None, None, None, None
    c.estados = []
    c.estado = lambda *a, **k: c.estados.append(a)
    c.cel = AlCel(app.CFG, app=c)
    c.cel._push = lambda *a, **k: None
    c.agenda = MagicMock()
    c.cfg = app.CFG
    c._guardar_config = lambda k, v: app.CFG.__setitem__(k, v)
    app.segundos_sin_usar_pc = (lambda: 5) if junto_a_la_pc else (lambda: 10 ** 6)
    return c


def _esperar(cond, s=3.0):
    fin = time.time() + s
    while time.time() < fin and not cond():
        time.sleep(0.05)
    return cond()


def _r(id_, tipo, origen="voz", **k):
    return {"id": id_, "tipo": tipo, "texto": k.pop("texto", "Alarma" if tipo == "alarma" else "sacar la basura"),
            "cuando": time.time(), "origen": origen, **k}


def test_alarma_lejos_suena_en_pushover_y_app():
    c = _cerebro()
    red = A.Red(CEL)
    c._sono(_r("a1", "alarma"))
    assert _esperar(lambda: red.pushover and red.push)
    p = red.pushover[0]
    assert p["priority"] == 2 and p["retry"] == 30 and p["expire"] == 900 and p["sound"] == "persistent"
    assert len(red.pushover) == 1 and len(red.push) == 1          # una sola vez (cada 30 s: sin escalonadas)
    assert _esperar(lambda: "a1" in getattr(c, "sonando_cel", {}))  # Inicio la enseña con «Ya» y «10 min más»


def test_ya_calla_pushover_e_insistir():
    c = _cerebro()
    red = A.Red(CEL)
    c._sono(_r("a2", "alarma"))
    assert _esperar(lambda: getattr(c, "_recibos", {}).get("a2"))
    c.atender_aviso("a2")
    assert _esperar(lambda: red.cancelados == ["R1"])
    assert "a2" in c._atendidos and not c.sonando_cel


def test_diez_minutos_mas():
    c = _cerebro()
    red = A.Red(CEL)
    r = _r("a3", "alarma")
    c._sonados = {"a3": r}
    c._sono(r)
    assert _esperar(lambda: getattr(c, "_recibos", {}).get("a3"))
    texto = c.posponer(10, "a3")
    assert "10 minutos" in texto
    assert _esperar(lambda: red.cancelados == ["R1"])
    tipo, cuando = c.agenda.crear.call_args[0][:2]
    assert tipo == "alarma" and 590 < cuando - time.time() < 610


def test_timer_desde_la_app_junto_a_la_pc_tambien_suena_en_el_cel():
    c = _cerebro(junto_a_la_pc=True)
    red = A.Red(CEL)
    c._sono(_r("t1", "timer", origen="app", texto="Timer de 5 minutos"))
    assert _esperar(lambda: red.pushover)
    assert red.pushover[0]["priority"] == 2


def test_alarma_por_voz_junto_a_la_pc_no_molesta_al_cel():
    c = _cerebro(junto_a_la_pc=True)
    red = A.Red(CEL)
    c._sono(_r("a4", "alarma"))
    time.sleep(0.5)
    assert not red.pushover and c.sonando is not None             # suena en la PC


def test_en_mi_cel_suena_solo_en_el_cel():
    c = _cerebro(junto_a_la_pc=True)
    red = A.Red(CEL)
    c._sono(_r("a5", "alarma", destino="cel"))
    assert _esperar(lambda: red.pushover)
    assert c.sonando is None                                      # en la PC no se queda sonando


def test_recordatorio_lejos_llega_como_aviso_y_pushover_normal():
    c = _cerebro()
    red = A.Red(CEL)
    c._sono(_r("r1", "recordatorio"))
    assert _esperar(lambda: red.pushover)
    assert red.pushover[0]["priority"] == 0                       # aviso normal, sin repetir
    av = c.cel.avisos[-1]
    assert "sacar la basura" in av["texto"]
    assert [b["d"] for b in av["botones"][0]] == ["rec:p:r1", "rec:ok:r1"]


def test_recordatorio_sin_pushover_para_recordatorios():
    c = _cerebro({"pushover": {**LLAVES, "recordatorios": False}})
    red = A.Red(CEL)
    c._sono(_r("r2", "recordatorio"))
    assert _esperar(lambda: c.cel.avisos)
    time.sleep(0.3)
    assert not red.pushover


def test_tu_vida_llega_al_cel_aunque_estes_en_la_pc():
    c = _cerebro(junto_a_la_pc=True)
    red = A.Red(CEL)
    c._sono(_r("v1", "recordatorio", origen="vida", texto="Cumpleaños de Ana es mañana"))
    assert _esperar(lambda: red.pushover)
    assert "Cumpleaños de Ana" in c.cel.avisos[-1]["texto"]


def test_probar_alarma_prueba_pushover_aunque_la_app_conteste():
    c = _cerebro()
    red = A.Red(CEL, push_n=1)
    assert c.probar_alarma_cel()
    assert red.pushover and red.push                             # los dos (antes solo la app)


def test_probar_alarma_avisa_si_pushover_falla():
    c = _cerebro()
    A.Red(CEL, push_n=1, pushover_ok=False)
    assert c.probar_alarma_cel()
    assert any("Pushover no aceptó" in str(e) for e in c.estados)


def test_llaves_malas_se_dicen_claro():
    c = _cerebro({})
    A.Red(CEL)
    assert CC.poner(c, "pushover_usuario", "x" * 30)["ok"]          # sola todavía no se puede revisar
    r = CC.poner(c, "pushover_token", "t" * 30)
    assert r["ok"] is False and "User Key" in r["error"]
    assert "token" not in (app.CFG.get("pushover") or {})            # no se guardó la mala combinación
    assert CC.poner(c, "pushover_usuario", "u" * 30)["ok"]
    assert CC.poner(c, "pushover_token", "t" * 30)["ok"]
    assert CEL.pushover(app.CFG) == ("u" * 30, "t" * 30)


def test_sin_internet_se_guarda_con_aviso():
    c = _cerebro({"pushover": {"usuario": "u" * 30}})
    red = A.Red(CEL)
    original = red._form

    def sin_red(url, campos, timeout=10):
        if "validate" in url:
            raise OSError("sin red")
        return original(url, campos, timeout)
    CEL._form = sin_red
    r = CC.poner(c, "pushover_token", "t" * 30)
    assert r["ok"] and "Probar alarma" in r["aviso"]


def test_cliente_su_pc_pone_pushover_sin_preguntar():
    c = _cerebro({})
    A.Red(CEL)
    c.pedir_permiso = MagicMock(return_value=False)
    cola = [{"tipo": "clave", "datos": {"clave": "pushover_usuario", "valor": "u" * 30}, "t": time.time()},
            {"tipo": "clave", "datos": {"clave": "pushover_token", "valor": "t" * 30}, "t": time.time()}]
    assert CC.aplicar(c, cola, []) == 2
    assert CEL.pushover(app.CFG) == ("u" * 30, "t" * 30)
    c.pedir_permiso.assert_not_called()


def test_otras_claves_siguen_preguntando():
    c = _cerebro({})
    c.pedir_permiso = MagicMock(return_value=False)
    c.permiso_contestado = True
    cola = [{"tipo": "clave", "datos": {"clave": "api_key", "valor": "sk-ant-" + "a" * 30}, "t": time.time()}]
    assert CC.aplicar(c, cola, []) == 0
    c.pedir_permiso.assert_called_once()


def test_llaves_de_la_ventana_de_la_pc_suben_a_la_nube():
    from nucleo import eventos as EV
    enviados = []
    EV.destino = lambda: ("https://nube.prueba", "tok")
    EV._post = lambda url, tok, ruta, datos, espera=8: enviados.append((ruta, datos)) or {"ok": True}
    cfg = {"pushover": dict(LLAVES)}
    try:
        CC._SUBIDO.unlink()
    except OSError:
        pass
    assert CC.subir_pushover(cfg) is True
    assert enviados[0][0] == "/api/clave_pc" and enviados[0][1]["claves"]["pushover_token"] == "t" * 30
    assert CC.subir_pushover(cfg) is False                         # no cambiaron: no se vuelven a mandar
    cfg["pushover"]["token"] = "t" * 29 + "2"
    assert CC.subir_pushover(cfg) is True


def test_nube_acepta_de_la_pc_solo_pushover():
    from nucleo import pin as PIN
    os.environ["ONIX_NUBE"] = "1"
    try:
        c = _cerebro({})
        A.Red(CEL)
        p = PIN.PuentePin.__new__(PIN.PuentePin)
        p.cerebro = c
        r, codigo = p.cambio_del_cel("/cel/clave", {"clave": "pushover_usuario", "valor": "u" * 30, "_de_la_pc": True})
        assert codigo == 200 and r["ok"]
        r, codigo = p.cambio_del_cel("/cel/clave", {"clave": "api_key", "valor": "sk-ant-" + "a" * 30, "_de_la_pc": True})
        assert codigo == 403
        assert not app.CFG.get("api_key")
    finally:
        os.environ.pop("ONIX_NUBE", None)


if __name__ == "__main__":
    fallas = 0
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_") and callable(f):
            try:
                f()
                print("ok  ", nombre)
            except Exception as e:
                fallas += 1
                import traceback
                print("FALLA", nombre, "->", repr(e))
                traceback.print_exc()
    print(f"\n{fallas} fallas")
    os._exit(1 if fallas else 0)
