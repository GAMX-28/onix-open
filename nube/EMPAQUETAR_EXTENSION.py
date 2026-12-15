"""Arma el zip de la extensión para subirlo a la Chrome Web Store: python3 nube/EMPAQUETAR_EXTENSION.py
Queda en docs/extension_tienda/onix-extension-<versión>.zip. Pasos y textos de la ficha: docs/EXTENSION_TIENDA.md"""
import json
import pathlib
import zipfile

RAIZ = pathlib.Path(__file__).resolve().parent.parent
EXT = RAIZ / "extension"


def empaquetar(destino=None):
    version = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))["version"]
    destino = pathlib.Path(destino or RAIZ / "docs" / "extension_tienda" / f"onix-extension-{version}.zip")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(EXT.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                z.write(f, f.relative_to(EXT).as_posix())
    return destino


if __name__ == "__main__":
    print(f"Listo: {empaquetar()}")
