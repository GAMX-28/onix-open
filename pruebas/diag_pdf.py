"""Diagnóstico: qué bloques salen en el PDF de la última grabación y por qué. Solo lee, no cambia nada."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import biblioteca as BI, hoja_notas as HN, notas as NT
f = BI.lista()[0]
carpeta = Path(f["carpeta"])
d = json.loads((carpeta / "datos.json").read_text(encoding="utf-8"))
print("Grabación:", f["titulo"], "| plantilla:", d.get("plantilla"))
print("Trae: mapa", bool((d.get("mapa") or {}).get("ramas")), "| preguntas", len(d.get("preguntas") or []),
      "| tarjetas", len(d.get("tarjetas") or []), "| dudas", len(d.get("dudas") or []))
print("Archivos:", sorted(x.name for x in carpeta.iterdir()))
p = NT.plantillas().get(d.get("plantilla") or "") or {}
print("Bloques de la plantilla:", [(b["tipo"], b.get("titulo", ""), b["on"]) for b in NT.bloques_de(p)])
bl, _ = HN.contenido(d, "x")
print("Lo que sale en el PDF:", [x[0] for x in bl])
try:
    import pymupdf
    ruta = BI.documento(f["id"], "pdf")
    doc = pymupdf.open(ruta)
    texto = "".join(p.get_text() for p in doc)
    print("PDF de verdad:", len(doc), "hojas | trae Mapa:", "Mapa" in texto, "| Preguntas:", "Preguntas de repaso" in texto,
          "| Transcripción:", "Transcripción" in texto)
    doc.close()
    Path(ruta).unlink(missing_ok=True)
except Exception as e:
    print("PDF falló:", e.__class__.__name__, e)
