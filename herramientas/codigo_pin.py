"""Pide a la Ónix de ESTA compu un código para conectar un Pin, sin pasar por la app ni por la nube.

    .venv\\Scripts\\python.exe herramientas\\codigo_pin.py      (o doble clic a CODIGO_PIN.bat)

Sirve cuando tienes dos compus con Ónix (la de la casa y una laptop) y quieres que el Pin se quede con ESTA: el
código de la app lo da la compu de la casa, y un Pin que está en el Wi-Fi de la laptop no la encuentra.
Ónix tiene que estar abierto aquí. La llave de la casa se lee de config.json y solo viaja a esta misma compu
(127.0.0.1); nunca se imprime.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


def _config():
    from nucleo import rutas
    cfg = {}
    for nombre in ("config.defaults.json", "config.json"):
        try:
            cfg.update(json.loads(rutas.dato(nombre).read_text(encoding="utf-8")))
        except Exception:
            pass
    pin = cfg.get("pin") or {}
    return int(pin.get("puerto") or 8766), str(pin.get("token") or "")


def _pedir(puerto, token, ruta, espera=10):
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}{ruta}", data=b"{}", method="POST",
                                 headers={"X-Onix-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=espera) as r:
        d = json.loads(r.read() or b"{}")
    return d if isinstance(d, dict) else {}


def codigo(puerto, token):
    """El código de 6 números (y cuánto dura), o RuntimeError con el porqué."""
    try:
        r = _pedir(puerto, token, "/cel/pin/codigo")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Ónix contestó {e.code}. Revisa que sea la Ónix de esta compu y que esté al día.")
    except OSError:
        raise RuntimeError("Ónix no está abierto en esta compu (o su puente del Pin está apagado en Ajustes).")
    if not r.get("ok") or not r.get("codigo"):
        raise RuntimeError(r.get("error") or "Ónix no dio el código.")
    return str(r["codigo"]), int(r.get("dura") or 900)


def esperar(puerto, token, dura, cada=2.5, avisar=lambda quedan: None):
    """Espera a que el Pin llegue con el código. Regresa el estado final: {"estado": "listo", "pin", "huella"} o
    {"estado": "vencido"}."""
    fin = time.time() + dura
    while time.time() < fin:
        try:
            v = _pedir(puerto, token, "/cel/pin/vinculo", espera=5)
        except (OSError, ValueError):
            v = {}
        if v.get("estado") in ("listo", "vencido"):
            return v
        avisar(int(fin - time.time()))
        time.sleep(cada)
    return {"estado": "vencido"}


def main():
    puerto, token = _config()
    if not token:
        print("Esta Ónix no tiene puesta la llave del Pin. Abre Ónix una vez y vuelve a intentar.")
        return 1
    try:
        c, dura = codigo(puerto, token)
    except RuntimeError as e:
        print(e)
        return 1
    print()
    print(f"   Código para la página del Pin:   {c[:3]} {c[3:]}")
    print()
    print(f"Dura {dura // 60} minutos y sirve una vez.")
    print("1. En el Pin: Configuración, Conectar a otro Wi-Fi.")
    print("2. Con tu cel, apunta la cámara al QR del Pin (o entra a su red con la contraseña de abajo del QR).")
    print("3. En la página del Pin escoge el Wi-Fi donde está ESTA compu, pon su contraseña y escribe el código.")
    print()
    print("Esperando al Pin (Ctrl+C para salir, el código sigue sirviendo)")
    try:
        v = esperar(puerto, token, dura)
    except KeyboardInterrupt:
        return 0
    if v.get("estado") != "listo":
        print("El código se venció sin que llegara el Pin. Vuelve a correr esto para pedir otro.")
        return 1
    print()
    print(f"Listo, se conectó {v.get('pin') or 'el Pin'} con esta compu.")
    if v.get("huella"):
        print(f"Huella de la llave que se conectó:   {v['huella']}")
        print("Tiene que ser la misma que sale en la pantalla del Pin. Con un clic a la perilla se quita.")
        print("Si no es la misma, no fue tu Pin: desconéctalo en la app, en Pin.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
