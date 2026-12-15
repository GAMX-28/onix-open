"""Genera onix.ico (el icono del .exe y del acceso directo). Lo corre CONSTRUIR_EXE.bat antes de empaquetar."""
import sys
from pathlib import Path

from PySide6.QtGui import QGuiApplication

AQUI = Path(__file__).resolve().parent


def main():
    _ = QGuiApplication(sys.argv)          # necesario para dibujar el pixmap
    from app import guardar_ico
    destino = AQUI / "onix.ico"
    guardar_ico(destino)
    print("Icono listo:", destino)


if __name__ == "__main__":
    main()
