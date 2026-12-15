"""El paso para colgar el Pin (collar o mosquetón), sobre el casco M6.9 (12 dic 2026). Medidas en mm.

Qué sale (aquí mismo, en .stl; el casco también en .3mf):
    pin_M6.9_casco_colgar      el casco M6.9 con la ranura y su refuerzo por dentro
    colgar_pasador             el pasador de acero, solo para verlo en el modelo (se compra, no se imprime)
    colgar_tira                la tira de piel doblada sobre el pasador (referencia de medidas para cortarla)
    colgar_terminal            el terminal de metal que muerde la tira; su tubo deja pasar el cordon o el mosqueton
    colgar_cuenta, colgar_punta   la cuenta que ajusta el collar y la punta de cada cabo

    cd ~/dev/onix-pin/colgar
    pip3 install manifold3d trimesh numpy
    python3 colgar.py

Por que va asi:
- La ranura va en el canto de arriba, pegada a la parte de atras. El frente (un solo vidrio) y la tapa de atras no
  cambian, y sin nada colgado el Pin sigue siendo un pin.
- El pasador va hundido 2.8 mm, no al ras de la esquina: colgado, el peso jala hacia arriba y lo que detiene al
  pasador es el plastico que tiene encima. Al ras se arrancaria.
- Entre el Pin y el metal va piel: una cadena o un mosqueton directo golpean el casco y el microfono lo graba.
"""
import io
import os
import zipfile

import numpy as np
import trimesh
from manifold3d import CrossSection, JoinType, Manifold, Mesh

AQUI = os.path.dirname(os.path.abspath(__file__))
CAJA_M69 = os.path.join(AQUI, "..", "Onix-M6.9-caja-STL.zip")

H, ZB, RB = 36.0, -7.5, 2.6                 # de caja.py (M6.9): alto del Pin, cara de atras y radio de la esquina de atras
PASADOR_D, PASADOR_L = 1.5, 13.0
PY, PZ = 15.2, -4.3                         # eje del pasador: hundido 2.8 mm del canto y delante de la tapa de atras
RANURA_ANCHO, RANURA_R = 9.0, 1.95          # deja 1.2 mm libres alrededor del pasador: pasa una tira de piel de 1 mm
REFUERZO = 1.0                              # pared que queda entre la ranura y lo de adentro
PIEL_ANCHO, PIEL_GRUESO = 5.5, 1.0
TUBO_U = 19.2                               # del pasador al centro del tubo por donde pasa el cordon
TUBO_R, TUBO_HOYO, TUBO_L = 2.3, 1.45, 6.4  # el hoyo deja pasar un cordon de 2 mm o el alambre de un mosqueton


def del_zip(nombre):
    with zipfile.ZipFile(CAJA_M69) as z:
        t = trimesh.load(io.BytesIO(z.read(nombre)), file_type="stl", process=True)
    return Manifold(Mesh(vert_properties=np.array(t.vertices, np.float32), tri_verts=np.array(t.faces, np.uint32)))


def guardar(m, nombre, tambien_3mf=False):
    me = m.to_mesh()
    t = trimesh.Trimesh(np.asarray(me.vert_properties)[:, :3], np.asarray(me.tri_verts), process=True)
    t.export(f"{AQUI}/{nombre}.stl")
    if tambien_3mf:
        t.export(f"{AQUI}/{nombre}.3mf")
    print(f"{nombre}: {[round(float(x), 2) for x in t.extents]} {'cerrada' if t.is_watertight else 'ABIERTA'}")
    return t


def a_lo_ancho(perfil, ancho):
    """Un perfil dibujado de lado (u hacia arriba del Pin, w hacia el frente) extruido a lo ancho del Pin (x)."""
    return Manifold.extrude(perfil, ancho).translate((0, 0, -ancho / 2)).transform([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]])


def cilindro_x(r, largo, y, z, seg=64):
    return Manifold.cylinder(largo, r, r, seg, True).rotate((0, 90, 0)).translate((0, y, z))


def casco_con_ranura():
    casco, tapa = del_zip("onix_pin_M6.9_casco.stl"), del_zip("onix_pin_M6.9_tapa.stl")
    cuerpo = casco.hull()                   # el Pin macizo: el casco es convexo por fuera
    # la ranura: el redondo alrededor del pasador, abierto hacia arriba (por ahi entran y salen las dos patas de la piel)
    abierta = CrossSection.circle(RANURA_R, 96) + CrossSection.square((6.0, 2 * RANURA_R)).translate((0, -RANURA_R))
    ranura = a_lo_ancho(abierta, RANURA_ANCHO).translate((0, PY, PZ))
    refuerzo = (cilindro_x(RANURA_R + REFUERZO, PASADOR_L + 1.0, PY, PZ) ^ cuerpo) - tapa.hull()
    nuevo = casco + refuerzo - ranura - cilindro_x(PASADOR_D / 2, PASADOR_L, PY, PZ)

    dentro = np.asarray((refuerzo - casco).to_mesh().vert_properties)[:, :3]
    canto = (cuerpo ^ Manifold.cube((0.02, 30, 0.02), True).translate((PASADOR_L / 2, 15, PZ))).to_mesh()
    encima = float(np.asarray(canto.vert_properties)[:, 1].max()) - PY - PASADOR_D / 2
    print(f"la ranura toca la tapa de atras: {(ranura ^ tapa).volume():.3f} mm3 (debe ser 0)")
    print(f"el refuerzo le quita a lo de adentro {(refuerzo - casco).volume():.0f} mm3: "
          f"x {dentro[:, 0].min():.1f} a {dentro[:, 0].max():.1f}, y {dentro[:, 1].min():.1f} a {dentro[:, 1].max():.1f}, "
          f"z {dentro[:, 2].min():.1f} a {dentro[:, 2].max():.1f}")
    print(f"plastico encima de las puntas del pasador: {encima:.2f} mm")
    return nuevo


def tira_de_piel():
    """Doblada sobre el pasador; su origen es el eje del pasador y sube hacia +y."""
    r0 = PASADOR_D / 2 + 0.08
    r1 = r0 + PIEL_GRUESO
    media = (CrossSection.circle(r1, 64) - CrossSection.circle(r0, 64)) ^ CrossSection.square((r1 + 1, 2 * r1 + 2)).translate((-r1 - 1, -r1 - 1))
    patas = CrossSection([[(0, r0), (2.0, r0), (6.0, 0.0), (6.0, PIEL_GRUESO), (2.0, r1), (0, r1)]]) \
        + CrossSection([[(0, -r1), (2.0, -r1), (6.0, -PIEL_GRUESO), (6.0, 0.0), (2.0, -r0), (0, -r0)]])
    junta = CrossSection.square((8.5, 2 * PIEL_GRUESO)).translate((6.0, -PIEL_GRUESO))
    return a_lo_ancho(media + patas + junta, PIEL_ANCHO)


def terminal():
    mordida = CrossSection.square((5.4, 4.0)).translate((12.6, -2.0)).offset(-0.5, JoinType.Round, 2.0, 24).offset(0.5, JoinType.Round, 2.0, 24)
    return a_lo_ancho(mordida, TUBO_L) + cilindro_x(TUBO_R, TUBO_L, TUBO_U, 0) - cilindro_x(TUBO_HOYO, TUBO_L + 1, TUBO_U, 0)


def cuenta():
    """La cuenta del collar: los dos cabos del cordon pasan por sus dos hoyos y al deslizarla se ajusta el largo."""
    c = Manifold.revolve(CrossSection([[(0, -3.4), (2.2, -3.4), (2.7, -2.7), (2.7, 2.7), (2.2, 3.4), (0, 3.4)]]), 64)
    for x in (-1.15, 1.15):
        c -= Manifold.cylinder(8, 1.08, 1.08, 32, True).translate((x, 0, 0))
    return c.rotate((90, 0, 0))


def punta():
    return Manifold.revolve(CrossSection([[(0, 0), (1.0, 0), (1.45, 0.5), (1.45, 6.0), (0, 6.0)]]), 48).rotate((-90, 0, 0))


if __name__ == "__main__":
    casco = casco_con_ranura()
    guardar(casco, "pin_M6.9_casco_colgar", tambien_3mf=True)
    guardar(cilindro_x(PASADOR_D / 2 - 0.01, PASADOR_L - 0.2, PY, PZ), "colgar_pasador")
    piel = tira_de_piel()
    print(f"la piel choca con el casco (colgando derecho): {(piel.translate((0, PY, PZ)) ^ casco).volume():.3f} mm3 (debe ser 0)")
    guardar(piel.translate((0, PY, PZ)), "colgar_tira")
    guardar(terminal().translate((0, PY, PZ)), "colgar_terminal")
    guardar(cuenta(), "colgar_cuenta")
    guardar(punta(), "colgar_punta")
