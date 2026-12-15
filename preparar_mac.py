"""Acomoda tus datos de Ónix en la Mac. Lo corre INSTALAR_MAC.command.

- Si aquí no hay config.json pero en Descargas sí (lo pasaste desde tu PC con Tailscale), lo mueve aquí con
  permisos solo para tu usuario. Igual contactos.json y nube_conexion.json.
  Nunca imprime lo que traen (ahí van tus claves).
- La Mac arranca como «segunda compu»: el Pin y la nube siguen con tu PC (ver SEGUNDA_COMPU en app.py).
"""
import json
import os
import shutil
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DESCARGAS = Path.home() / "Downloads"


def mover(nombre, carpeta=AQUI):
    destino = carpeta / nombre
    carpeta.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        print(f"  {nombre}: ya estaba")
        return True
    origen = DESCARGAS / nombre
    if not origen.exists():
        print(f"  {nombre}: no lo encontré en Descargas")
        return False
    try:
        json.loads(origen.read_text(encoding="utf-8-sig"))      # que sea JSON de verdad (sin enseñarlo)
    except Exception:
        print(f"  {nombre}: el de Descargas no se pudo leer, no lo moví")
        return False
    shutil.move(str(origen), str(destino))
    os.chmod(destino, 0o600)
    print(f"  {nombre}: listo (lo moví de Descargas)")
    return True


def main():
    print("Tus datos de Ónix:")
    if not mover("config.json"):
        print("  Sin config.json Ónix arranca sin tus claves. Pásalo desde tu PC con Tailscale "
              "(C:\\dev\\onix\\config.json) y vuelve a correr INSTALAR_MAC.command.")
    mover("contactos.json")
    if not mover("nube_conexion.json"):          # con esto la Mac atiende la app del cel cuando tu PC está apagada
        print("  Sin nube_conexion.json la app del cel solo funciona con tu PC prendida.")
    for nombre in ("config.json", "contactos.json", "nube_conexion.json"):
        ruta = AQUI / nombre
        if ruta.exists():
            os.chmod(ruta, 0o600)


if __name__ == "__main__":
    main()
