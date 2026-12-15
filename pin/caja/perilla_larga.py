"""Perilla larga con faldón (tapa la rosca y la tuerca del encoder), tuercas de plástico y las teclas de grabar, todo en
una placa. Se imprime tal cual, sin soportes: la perilla con su cara cerrada en la cama."""
import math, pathlib
import numpy as np, trimesh, manifold3d as m3
M = m3.Manifold
aqui = pathlib.Path(__file__).parent
caja = lambda x0, x1, y0, y1, z0, z1: M.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

R, TAPA, HONDO = 7.5, 1.0, 16.0          # radio de la perilla, su cara cerrada, y cuánto entra el eje
LARGO = TAPA + HONDO
per = M.cylinder(LARGO, R, R, 96)
per = per ^ M.hull(M.cylinder(0.01, R - 0.8, R - 0.8, 96) + M.cylinder(LARGO - 0.8, R, R, 96).translate([0, 0, 0.8]))      # canto matado en la cara
eje_d = M.cylinder(7.0, 3.1, 3.1, 48) - caja(1.6, 4, -4, 4, -1, 10)                        # los últimos 7 mm: eje en D (igual que la perilla corta, que ya entra)
eje_o = M.cylinder(HONDO - 7.0 + 0.01, 3.2, 3.2, 48)                                       # el resto del eje es redondo
faldon = M.cylinder(4.6, 6.25, 6.25, 72)                                                   # ahí caben la tuerca (11.6 entre puntas) y la rosca
per = per - eje_d.translate([0, 0, TAPA]) - eje_o.translate([0, 0, TAPA + 7.0]) - faldon.translate([0, 0, LARGO - 4.6 + 0.01])
for k in range(30):
    a = 2 * math.pi * k / 30
    per = per - M.cylinder(LARGO + 1, 0.42, 0.42, 12).translate([R * math.cos(a), R * math.sin(a), 1.2])

def tuerca(hueco, alto=2.6, llave=10.0):
    hexa = M.cylinder(alto, llave / 2 / math.cos(math.pi / 6), llave / 2 / math.cos(math.pi / 6), 6)
    t = hexa - M.cylinder(alto + 2, hueco / 2, hueco / 2, 64).translate([0, 0, -1])
    for k in range(k_marca := {6.5: 1, 6.7: 2, 6.9: 3}[hueco]):          # rayitas para distinguirlas: 1, 2 o 3
        t = t - caja(-0.3, 0.3, 3.9, 6, alto - 0.4, alto + 1).rotate([0, 0, 60 * k])
    return t
tecla = lambda l: M.cylinder(l, 2.4, 2.4, 48) + M.cylinder(0.9, 4.0, 4.0, 48)

placa = per
for i, h in enumerate((6.5, 6.7, 6.9)):
    placa = placa + tuerca(h).translate([16 + 13.5 * i, 0, 0])
for i, l in enumerate((5.0, 6.0, 7.0, 8.0)):
    placa = placa + tecla(l).translate([i * 11.0, 15.5, 0])

import grapa                              # las grapas que tapan los USB-C y abrazan la tapa: dos para la tapa alta de 16 y dos para la plana
for i, alto in enumerate((16, 16, 0, 0)):
    placa = placa + grapa.grapa(alto).translate([54 + 9.0 * i, -6.0, 0])

def guardar(m, n):
    me = m.to_mesh(); t = trimesh.Trimesh(vertices=np.array(me.vert_properties)[:, :3], faces=np.array(me.tri_verts))
    assert t.is_watertight
    t.export(aqui / f"{n}.stl"); s = trimesh.Scene(); s.add_geometry(t, node_name=n, geom_name=n); s.export(aqui / f"{n}.3mf")
    print(n, [round(float(x), 1) for x in t.extents], "piezas:", len(t.split()))
guardar(placa, "onix_zero_perilla_tuercas_teclas")
guardar(per, "onix_zero_perilla_larga")
