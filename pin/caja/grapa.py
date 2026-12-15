"""Grapa para el casco de 21 mm: tapa el hueco del USB-C (arriba o abajo) y abraza casco y tapa para que no se abra.
Es una C: una uña en el frente, una lengüeta que llena el hueco y una uña con rampa que truena sobre la tapa.
Se imprime acostada de lado, sin soportes. Uso: python3 grapa.py  (hace las de tapa plana, alta de 12 y alta de 16)"""
import pathlib
import numpy as np, trimesh, manifold3d as m3
aqui = pathlib.Path(__file__).parent
D, TAPA = 21.0, 1.6                    # casco ya impreso (el primero) y placa de la tapa
CORTE_Z, CORTE_ANCHO, PARED = 13.4, 12.6, 2.0
G = 0.25                               # holgura
ANCHO = CORTE_ANCHO - 0.4
BARRA, UNA = 1.8, 1.4

def grapa(alto_tapa):
    T = D + TAPA + alto_tapa           # del frente a la espalda de la tapa
    z_l1 = D - G if alto_tapa == 0 else D + 7.0 - G     # la tapa alta trae una ranura de 7 mm que también hay que llenar
    P = lambda pts: m3.CrossSection([pts])
    perfil = (P([(-G - BARRA, -G - UNA), (-G, -G - UNA), (-G, T + G + UNA), (-G - BARRA, T + G + UNA)])          # la barra, por fuera de la pared
              + P([(-G - 0.01, -G - UNA), (4.2, -G - UNA), (4.2, -G), (-G - 0.01, -G)])                          # uña del frente
              + P([(-G - 0.01, CORTE_Z + G), (PARED, CORTE_Z + G), (PARED, z_l1), (-G - 0.01, z_l1)])             # lengüeta que llena el hueco
              + P([(-G - 0.01, T + G), (2.0, T + G), (0.5, T + G + UNA), (-G - 0.01, T + G + UNA)]))             # uña de la tapa, con rampa para que entre tronando
    return m3.Manifold.extrude(perfil, ANCHO)

def malla(m):
    me = m.to_mesh(); t = trimesh.Trimesh(vertices=np.array(me.vert_properties)[:, :3], faces=np.array(me.tri_verts)); assert t.is_watertight and len(t.split()) == 1; return t
def par(alto):                         # las dos (arriba y abajo), una junto a otra
    g = grapa(alto); return g + g.translate([9.0, 0, 0])
if __name__ == "__main__":
    for alto, nombre in ((0, "tapa_plana"), (12, "tapa_alta_12mm"), (16, "tapa_alta_16mm")):
        m = par(alto); me = m.to_mesh(); t = trimesh.Trimesh(vertices=np.array(me.vert_properties)[:, :3], faces=np.array(me.tri_verts))
        n = f"onix_zero_grapas_{nombre}"
        t.export(aqui / f"{n}.stl"); s = trimesh.Scene(); s.add_geometry(t, node_name=n, geom_name=n); s.export(aqui / f"{n}.3mf")
        print(n, [round(float(x), 1) for x in t.extents], "piezas:", len(t.split()), malla(grapa(alto)).is_watertight)
