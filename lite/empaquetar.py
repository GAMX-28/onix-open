"""Arma el .zip de Ónix Lite para pasárselo a alguien: solo lo que Lite ocupa, sin nada del resto de Ónix.

    python lite/empaquetar.py                 -> OnixLite-<versión>.zip en tu carpeta de Descargas
    python lite/empaquetar.py otra/carpeta    -> lo deja ahí

Adentro va la misma estructura del repo (lite/, los módulos de nucleo/ que usa y la página de la isla, ui/), para que
el código sea el mismo aquí y allá. app.py no viaja: de él solo se copian las tres clases de la ventana de la isla a
lite/_isla_de_onix.py. Quien lo recibe lo descomprime y corre lite/INSTALAR_LITE (.command o .bat).
No lleva config.json, claves ni nada tuyo: solo código y la isla.
"""
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from lite import VERSION  # noqa: E402
from lite import ventana as VE  # noqa: E402

# lo que entra, relativo a la raíz del repo
SUELTOS = ["nucleo/__init__.py", "nucleo/uso.py", "nucleo/claude_sesiones.py", "nucleo/sistema.py",
           # lo que usa la ventana de la isla (lite/ventana.py la saca de app.py; app.py no viaja)
           "nucleo/mac.py", "nucleo/pantalla.py", "nucleo/vidrio_win.py", "nucleo/energia_win.py",
           "ui/index.html", "ui/qwebchannel.js", "marca/logo-onix-512.png"]
DE_LITE = ["__init__.py", "barra_lite.py", "cerebro.py", "estado.py", "hook_lite.py",
           "instalar_hooks.py", "onix_lite.py", "permiso_lite.py", "servidor.py", "ventana.py", "requisitos.txt",
           "LEEME.md", "INSTALAR_LITE.command", "ABRIR_LITE.command", "QUITAR_LITE.command",
           "INSTALAR_LITE.bat", "ABRIR_LITE.bat", "QUITAR_LITE.bat"]
COPIA_DE_LA_ISLA = "lite/_isla_de_onix.py"      # no existe en el repo: se escribe dentro del .zip al empaquetar


def archivos():
    """Las rutas (relativas a la raíz) que lleva el paquete. FileNotFoundError si falta alguna."""
    lista = SUELTOS + [f"lite/{n}" for n in DE_LITE]
    faltan = [r for r in lista if not (RAIZ / r).is_file()]
    if faltan:
        raise FileNotFoundError("Faltan en el repo: " + ", ".join(faltan))
    return lista


def empaquetar(destino):
    """Escribe OnixLite-<versión>.zip en «destino» y regresa su ruta. Todo va dentro de una carpeta OnixLite/."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    salida = destino / f"OnixLite-{VERSION}.zip"
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in archivos():
            info = zipfile.ZipInfo.from_file(RAIZ / ruta, f"OnixLite/{ruta}")
            if ruta.endswith(".command"):
                info.external_attr = (0o755 & 0xFFFF) << 16      # que en la Mac se abran con doble clic
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, (RAIZ / ruta).read_bytes())
        z.writestr(f"OnixLite/{COPIA_DE_LA_ISLA}", VE.copia_para_el_paquete())
    return salida


if __name__ == "__main__":
    carpeta = sys.argv[1] if len(sys.argv) > 1 else Path.home() / "Downloads"
    hecho = empaquetar(carpeta)
    print(f"Listo: {hecho} ({hecho.stat().st_size // 1024} KB)")
