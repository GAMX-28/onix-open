# Dibuja las vistas de la caja (vistas.png) y arma el 3MF con las piezas ya acomodadas en la cama.
#   python3 vistas.py
import math, numpy as np, trimesh
from PIL import Image, ImageDraw, ImageFont
import caja_zero as C

def rot(yaw, pitch):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    return np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])

def pintar(mallas, R, tam=620, escala=7.4, fondo=(244, 241, 235)):
    """Trazado sencillo con z-buffer: cada malla con su color, luz fija."""
    img = np.full((tam, tam, 3), fondo, np.float32); zb = np.full((tam, tam), -1e9, np.float32)
    luz = np.array([-0.35, 0.55, 0.76]); luz /= np.linalg.norm(luz)
    for m, color in mallas:
        v = m.vertices @ R.T
        n = m.face_normals @ R.T
        for f, nn in zip(m.faces, n):
            if nn[2] <= 0: continue
            p = v[f]; x = p[:, 0] * escala + tam / 2; y = tam / 2 - p[:, 1] * escala
            x0, x1 = max(int(x.min()), 0), min(int(x.max()) + 1, tam - 1); y0, y1 = max(int(y.min()), 0), min(int(y.max()) + 1, tam - 1)
            if x0 > x1 or y0 > y1: continue
            d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(d) < 1e-9: continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / d
            b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / d
            c = 1 - a - b
            z = a * p[0, 2] + b * p[1, 2] + c * p[2, 2]
            ok = (a >= -1e-4) & (b >= -1e-4) & (c >= -1e-4) & (z > zb[y0:y1 + 1, x0:x1 + 1])
            brillo = 0.38 + 0.62 * max(0.0, float(nn @ luz))
            zb[y0:y1 + 1, x0:x1 + 1][ok] = z[ok]
            img[y0:y1 + 1, x0:x1 + 1][ok] = np.array(color) * brillo
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))

GRAFITO, HUESO, AMBAR = (62, 58, 54), (214, 206, 192), (217, 160, 74)
PIEZA = {"pantalla": (40, 44, 52), "pines de la pantalla": (20, 20, 22), "bateria": (150, 156, 164), "zero": (38, 70, 120), "cargador": (46, 92, 150),
         "switch": (190, 186, 178), "push": (190, 186, 178), "encoder": (120, 124, 130), "microfono": (140, 110, 60)}
m = C.malla
casco, tapa = m(C.espejo(C.casco)), m(C.espejo(C.tapa_en_su_lugar))
perilla = m(C.espejo(C.per.rotate([0, 90, 0]).translate([C.W / 2 + 1.0, C.Y_ENC, C.Z_ENC])))
tecla = m(C.espejo(C.tecla.rotate([0, 90, 0]).translate([-C.W / 2 - 0.9, C.Y_PB, C.Z_PB])))
piezas = [(m(C.espejo(p)), PIEZA[n]) for n, p in C.piezas.items()]
cerrada = [(casco, GRAFITO), (tapa, GRAFITO), (perilla, HUESO), (tecla, AMBAR)] + piezas[1:] + [(piezas[0][0], (16, 16, 18))]

# la caja se dibujó con el frente en z = 0 mirando a -z: para verla de frente se gira media vuelta
FRENTE = rot(math.pi, 0)
vistas = [
    ("De frente", pintar(cerrada, FRENTE)),
    ("Tres cuartos", pintar(cerrada, rot(-0.55, 0.35) @ FRENTE)),
    ("Por atrás, sin tapa: cómo va todo", pintar([(casco, GRAFITO), (perilla, HUESO), (tecla, AMBAR)] + piezas, rot(0, 0))),
    ("Costado de la corona y el micrófono", pintar(cerrada, rot(-math.pi / 2, 0) @ FRENTE)),
    ("Costado del switch y grabar", pintar(cerrada, rot(math.pi / 2, 0) @ FRENTE)),
    ("Por arriba: USB-C de la Zero", pintar(cerrada, rot(0, math.pi / 2) @ FRENTE)),
    ("Por abajo: USB-C para cargar", pintar(cerrada, rot(0, -math.pi / 2) @ FRENTE)),
    ("Tres cuartos por atrás", pintar(cerrada, rot(math.pi - 0.6, 0.35) @ FRENTE)),
]
tam, col = 620, 4
hoja = Image.new("RGB", (tam * col, (tam + 56) * 2 + 70), (244, 241, 235))
d = ImageDraw.Draw(hoja)
try:
    f1 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30); f2 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
except OSError:
    f1 = f2 = ImageFont.load_default()
d.text((40, 20), f"Caja del Ónix Pin chico: {C.W:.0f} x {C.H:.0f} x {C.D + C.TAPA:.1f} mm", fill=(30, 28, 26), font=f1)
for i, (t, im) in enumerate(vistas):
    x, y = (i % col) * tam, 70 + (i // col) * (tam + 56)
    hoja.paste(im, (x, y + 44)); d.text((x + 40, y + 8), t, fill=(74, 66, 59), font=f2)
hoja.save("vistas.png")

# ---- el 3MF con todo acomodado en la cama: casco con el frente abajo, tapa con la placa abajo
escena = trimesh.Scene()
def poner(malla_, nombre, x, y):
    t = malla_.copy(); t.apply_translation([x - t.bounds[:, 0].mean(), y - t.bounds[:, 1].mean(), -t.bounds[0, 2]])
    escena.add_geometry(t, node_name=nombre, geom_name=nombre)
poner(m(C.espejo(C.casco)), "casco", 100, 128)
poner(m(C.espejo(C.tapa)), "tapa", 160, 128)
poner(m(C.per), "perilla", 128, 80)
poner(m(C.tecla), "tecla_grabar", 146, 80)
escena.export("onix_zero_completa.3mf")
print("vistas.png y onix_zero_completa.3mf listos")
