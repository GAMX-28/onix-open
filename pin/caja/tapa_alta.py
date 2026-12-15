"""Tapa alta: para cuando lo de adentro rebasa el borde del casco. Es la tapa con una pared de ALTO mm antes del labio,
así el casco ya impreso (y con todo pegado) se queda como está. Se imprime con la placa en la cama, sin soportes.
Uso: python3 tapa_alta.py [alto_mm]"""
import sys
ALTO = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
sys.argv = ["x", "/tmp/caja"]
import importlib.util, pathlib
import numpy as np, trimesh
aqui = pathlib.Path(__file__).parent
spec = importlib.util.spec_from_file_location("c", aqui / "caja_zero.py"); C = spec.loader.load_module()
M, ext, caja = C.M, C.ext, C.caja
T, L = C.TAPA, C.LABIO
dentro = C.labio_ext.offset(-1.4)                      # la pared sigue derecha hasta hacerse labio: sin escalones que imprimir al aire
placa = M.hull(ext(C.perfil.offset(-0.6), 0, 0.01) + ext(C.perfil, 0.6, T))
pared = ext(C.perfil, T, T + ALTO) - ext(dentro, T, T + ALTO + 1)
labio = ext(C.labio_ext, T + ALTO, T + ALTO + L) - ext(dentro, T + ALTO - 1, T + ALTO + L + 1)
tapa = placa + pared + labio
RAN = (13.0, 7.0)                                      # ranura para cada USB-C: ancho y cuánto baja desde el borde
for lado in (1, -1):
    y_a, y_b = sorted((lado * (C.H / 2 - 8), lado * (C.H / 2 + 2)))
    tapa = tapa - caja(-RAN[0] / 2, RAN[0] / 2, y_a, y_b, T + ALTO - RAN[1], T + ALTO + L + 1)
# el labio no estorba al micrófono (la tapa va volteada de lado: X cambia de signo)
tapa = tapa - caja(-C.W / 2, -(C.X_MIC - C.MIC_G - 0.6), C.Y_MIC - C.MIC_D / 2 - 0.6, C.Y_MIC + C.MIC_D / 2 + 0.6, T + ALTO, T + ALTO + L + 1)
me = tapa.to_mesh(); t = trimesh.Trimesh(vertices=np.array(me.vert_properties)[:, :3], faces=np.array(me.tri_verts))
assert t.is_watertight and len(t.split()) == 1, "la tapa no salió de una pieza"
nombre = f"onix_zero_tapa_alta_{ALTO:.0f}mm"
t.export(aqui / f"{nombre}.stl")
s = trimesh.Scene(); s.add_geometry(t, node_name=nombre, geom_name=nombre); s.export(aqui / f"{nombre}.3mf")
print(nombre, [round(float(x), 1) for x in t.extents], f"{t.volume / 1000:.1f} cm3, hueco libre adentro {ALTO:.0f} mm")
