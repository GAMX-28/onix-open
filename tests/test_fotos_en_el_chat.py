"""Fotos en el chat de la app: se ve la foto (no «Foto: 33794436-C914-….jpeg» ni un puntito), en la vista previa y
en tu burbuja, y a tu compu llegan con un nombre que se entiende."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
JSX = (RAIZ / "app_cel" / "src" / "pantallas.jsx").read_text(encoding="utf-8")
CSS = (RAIZ / "app_cel" / "src" / "app.css").read_text(encoding="utf-8")


def test_la_miniatura_no_sale_de_un_pixel():
    # fs.map(miniatura) le pasaba el número de la foto como «lado»: la primera salía de 1 px (el puntito)
    sin_comentarios = re.sub(r"//[^\n]*", "", JSX)
    assert not re.search(r"\.map\(\s*miniatura\s*\)", sin_comentarios)
    assert "Promise.all(fs.map((f) => miniatura(f)))" in JSX
    cuerpo = JSX[JSX.index("export function miniatura("):JSX.index("// Los nombres que pone el iPhone")]
    assert 'Number(lado) > 32 ? Number(lado) : 480' in cuerpo
    assert "w >= 8 && h >= 8" in cuerpo               # una foto que Safari no pudo leer no da miniatura


def test_la_burbuja_ensena_la_foto_y_se_abre_en_grande():
    assert 'className="yo con-fotos"' in JSX and 'className="yo-foto"' in JSX
    assert "createPortal(<Visor" in JSX                 # encima de la barra de abajo, con Cerrar y Compartir
    assert "u.length > 1500" in JSX                    # las miniaturas de 1 px que ya estaban guardadas no se enseñan
    # tamaño fijo, no max-width en %: en Safari una imagen suelta en el globo se encogía a nada
    assert re.search(r"\.yo-fotos \{[^}]*grid-template-columns: 220px", CSS)


def test_la_vista_previa_es_la_foto_y_no_su_nombre():
    assert "adjunto.name" not in JSX and "f.name).join" not in JSX
    assert 'className="adj-mini"' in JSX and "URL.createObjectURL(f)" in JSX
    assert "etiquetaAdjuntos(adjuntos)" in JSX


def test_con_el_teclado_abierto_no_se_enciman_los_chips():
    assert "body.con-teclado .chips-onix { display: none; }" in CSS
    assert "body.con-teclado .componer::after" in CSS


def test_la_app_compilada_trae_el_arreglo():
    html = (RAIZ / "nube" / "app.html").read_text(encoding="utf-8")
    for clase in ("adj-mini", "yo-foto", "con-fotos"):
        assert clase in html, f"falta compilar la app (npm run build y copiar dist/index.html a nube/app.html): {clase}"


def _ayudantes():
    a = JSX.index("export const esFoto")
    b = JSX.index("export function miniatura(")
    c = JSX.index("// Los nombres que pone el iPhone")
    d = JSX.index("const pesoTxt")
    return (JSX[a:b] + JSX[c:d]).replace("export ", "")


@pytest.mark.skipif(not shutil.which("node"), reason="sin node")
def test_nombres_que_se_entienden():
    casos = """
    const F = (name, type) => ({ name, type });
    const d = new Date(2026, 10, 27, 7, 31);
    const r = {
      foto_uuid: nombreBonito(F("33794436-C914-4812-9C6D-FC99C0B8B3DA.jpeg", "image/jpeg")),
      pdf_uuid: nombreBonito(F("A1B2C3D4-E5F6-4711-8899-AABBCCDDEEFF.pdf", "application/pdf")),
      pdf_bueno: nombreBonito(F("Tarea 3.pdf", "application/pdf")),
      guardar_uuid: nombreParaGuardar(F("33794436-C914-4812-9C6D-FC99C0B8B3DA.jpeg", "image/jpeg"), 0, d),
      guardar_2: nombreParaGuardar(F("image.png", "image/png"), 1, d),
      guardar_img: nombreParaGuardar(F("IMG_1778.PNG", "image/png"), 0, d),
      guardar_captura: nombreParaGuardar(F("Captura 07.31.12.png", "image/png"), 0, d),
      varias: etiquetaAdjuntos([F("a.jpg", "image/jpeg"), F("b.jpg", "image/jpeg")]),
      mezcla: etiquetaAdjuntos([F("a.jpg", "image/jpeg"), F("x.pdf", "application/pdf")]),
    };
    console.log(JSON.stringify(r));
    """
    out = subprocess.run(["node", "-e", _ayudantes() + casos], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    r = json.loads(out.stdout)
    assert r["foto_uuid"] == "Foto"
    assert r["pdf_uuid"] == "Archivo PDF"
    assert r["pdf_bueno"] == "Tarea 3.pdf"
    assert r["guardar_uuid"] == "Foto 27 nov 07.31.jpeg"
    assert r["guardar_2"] == "Foto 27 nov 07.31 (2).png"
    assert r["guardar_img"] == "IMG_1778.PNG"
    assert r["guardar_captura"] == "Captura 07.31.12.png"
    assert r["varias"] == "2 fotos" and r["mezcla"] == "2 archivos"
