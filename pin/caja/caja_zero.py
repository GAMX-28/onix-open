# Caja del Ónix Pin chico (ESP32-S3-Zero, sin bocina) para imprimir en FDM / PETG.
#   python3 caja_zero.py [carpeta]
# Ejes: X ancho, Y alto (arriba +), Z grueso. z = 0 es la cara del frente: así se imprime, con el frente en la cama
# texturizada y sin soportes. Al final se revisa solo: que cada pieza quepa adentro sin tocar la caja ni a las demás
# y que cada hueco atraviese la pared.
#
# Cómo va acomodado, de adelante hacia atrás:
#   1. la pantalla, pegada al frente
#   2. la batería acostada sobre la espalda de la pantalla; a su derecha la corona y el micrófono, a su izquierda
#      el switch de encendido y el botón de grabar
#   3. encima de la batería, la Zero arriba (su USB-C sale por arriba) y el cargador abajo (su USB-C sale por abajo)
import sys, math, numpy as np, trimesh, manifold3d as mf
CS, M = mf.CrossSection, mf.Manifold
OUT = sys.argv[1] if len(sys.argv) > 1 else "."

# ---------------- medidas de las piezas (mm). Si alguna no cuadra con la tuya, cámbiala aquí y vuelve a correr.
DISP_D, DISP_GRUESO = 38.0, 4.0                     # pantalla GC9A01 (UNIT Electronics): círculo de la placa, 38 según la tienda, y grueso con el vidrio
TAB_SALE, TAB_ANCHO = 8.5, 23.0                     # la orejita de los 7 pines va ABAJO: cuánto baja del círculo y su ancho (medido en foto)
VENTANA = 34.0                                      # hueco al frente (el área que se ve es de 32.4)
ZERO = (18.0, 23.5, 1.0, 3.2)                       # ESP32-S3-Zero: ancho, largo, placa, alto del USB-C
CARG = (17.5, 28.0, 1.0, 3.2)                       # cargador TP4056 con USB-C: ancho, largo, placa, alto del USB-C
BAT = (7.5, 20.0, 35.0)                             # batería 752035: grueso, ancho, largo
MIC_D, MIC_G = 14.0, 3.5                            # INMP441: plaquita redonda y su grueso
ENC = (12.0, 12.0, 6.5, 7.4, 4.0)                   # encoder EC11: cuerpo ancho, alto, fondo; buje M7; patas atrás
SW = (8.8, 3.8, 4.0)                                # switch deslizable de 3 pines (SS12D00): largo, ancho, fondo
PUSH = (6.0, 5.0)                                   # push 6 x 6: lado, alto con su tecla
PINES = (2.6, 12.0)                                 # tira de 7 pines soldada a la orejita: ancho de la tira y cuánto sale hacia atrás ya con sus cables doblados
CABLES = 6.0                                        # capa libre entre la batería y las placas: ahí se acomodan los cables y el silicón
CLAVIJA = (12.6, 7.0)                               # lo que ocupa la clavija de un cable USB-C (ancho, alto)

# ---------------- la caja
PARED, FRENTE, TAPA = 2.0, 1.6, 1.6
W_IN, H_IN = 55.0, 54.0                             # lo más ancho y lo más alto por dentro
D = 21.0 + CABLES                                   # grueso del casco (la tapa suma 1.6)
W, H = W_IN + 2 * PARED, H_IN + 2 * PARED
CHAF = 2.2                                          # chaflán del frente: la orilla queda redondeada, como dulce de goma
HOLG = 0.20                                         # holgura de la tapa por lado (PETG)
LABIO = 2.2                                         # lo que entra el labio de la tapa

ANGOSTO = 0.04                                      # cuánto se cierra el domo arriba (la de la isla usa 0.13: en caja se veía huevo)
DOMO = (2.6, 2.4)                                   # curva del domo, a lo ancho y a lo alto (la de la isla: 2.3 y 2.05)
BASE = (2.9, 3.3)                                   # curva de la base: la misma de la isla, ancha y plana
def gomita(w, h, pts=720):
    """La silueta de la gomita de Ónix, con la fórmula con la que se dibuja en la isla (ui/index.html, forma()):
    domo arriba y base ancha y plana. El domo va más lleno y casi sin cerrarse, para que la caja se vea gomita y
    no huevo."""
    t = np.linspace(0, 2 * math.pi, pts, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    arriba = s > 0
    nx, ny = np.where(arriba, DOMO[0], BASE[0]), np.where(arriba, DOMO[1], BASE[1])
    angosto = np.where(arriba, 1 - ANGOSTO * np.abs(s) ** 1.4, 1.0)
    return np.stack([w / 2 * np.sign(c) * np.abs(c) ** (2 / nx) * angosto, h / 2 * np.sign(s) * np.abs(s) ** (2 / ny)], 1)

perfil = CS([gomita(W, H).tolist()])
perfil_in = perfil.offset(-PARED)
_borde = np.array(max(perfil_in.to_polygons(), key=len))          # la pared por dentro, punto por punto
def ext(cs, z0, z1): return M.extrude(cs, z1 - z0).translate([0, 0, z0])
def cil_z(d, z0, z1, x, y, seg=96): return M.cylinder(z1 - z0, d / 2, d / 2, seg).translate([x, y, z0])
def cil_x(d, x0, x1, y, z, seg=48): return M.cylinder(x1 - x0, d / 2, d / 2, seg).rotate([0, 90, 0]).translate([x0, y, z])
def cil_y(d, y0, y1, x, z, seg=48): return M.cylinder(y1 - y0, d / 2, d / 2, seg).rotate([-90, 0, 0]).translate([x, y0, z])
def caja(x0, x1, y0, y1, z0, z1): return M.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])
cavidad_total = ext(perfil_in, FRENTE, D)

def x_pared_min(y0, y1, lado=1):
    """Dónde está la cara de adentro de la pared lateral en ese tramo de altura (la forma es curva): lo más metido."""
    q = _borde[(_borde[:, 1] >= y0 - 0.3) & (_borde[:, 1] <= y1 + 0.3) & (_borde[:, 0] * lado > 0)]
    return lado * float(np.abs(q[:, 0]).min())
def y_pared_min(x0, x1, lado=1):
    """Lo mismo para la pared de arriba (lado = 1) o la de abajo (lado = -1) en ese tramo de ancho."""
    q = _borde[(_borde[:, 0] >= x0 - 0.3) & (_borde[:, 0] <= x1 + 0.3) & (_borde[:, 1] * lado > 0)]
    return lado * float(np.abs(q[:, 1]).min())

cuerpo = M.hull(ext(perfil.offset(-CHAF), 0, 0.01) + ext(perfil, CHAF, D))
casco = cuerpo - ext(perfil_in, FRENTE, D + 1)

# ================= 1. el frente: solo la pantalla
Y_DISP = -H_IN / 2 + 2.6 + TAB_SALE + DISP_D / 2     # la orejita llega casi a la pared de abajo; la pantalla queda al centro, tantito arriba
casco = casco - cil_z(VENTANA, -1, FRENTE + 1, 0, Y_DISP)
casco = casco - M.cylinder(0.8, VENTANA / 2 + 0.8, VENTANA / 2, 128).translate([0, Y_DISP, -0.001])   # bisel 45°
anillo = cil_z(DISP_D + 2.4, FRENTE - 0.01, FRENTE + 2.5, 0, Y_DISP) - cil_z(DISP_D + 0.6, 0, FRENTE + 3, 0, Y_DISP)
anillo = anillo - caja(-TAB_ANCHO / 2 - 3.0, TAB_ANCHO / 2 + 3.0, -H, Y_DISP - DISP_D / 2 + 7, 0, D)   # pasa la orejita, hacia abajo
casco = casco + (anillo ^ cavidad_total)

Z0 = FRENTE + DISP_GRUESO + 0.6                      # donde empieza la capa de la batería
def repisa(lado, x_hasta, y0, y1, z0, z1):
    """Repisa que sale de la pared lateral con una cuña de 45° abajo: se imprime sin soportes."""
    xp = x_pared_min(y0, y1, lado) + lado * 0.6
    a, b = sorted((xp, x_hasta)); ancho = b - a
    return M.hull(caja(a, b, y0, y1, z0, z1) + caja(min(xp, xp + lado * 0.01), max(xp, xp + lado * 0.01), y0, y1, max(FRENTE + 2.0, z0 - ancho), z1))
def repisa_y(lado, x0, x1, fondo, z0, z1):
    """Lo mismo, saliendo de la pared de arriba (lado = 1) o de la de abajo (lado = -1)."""
    y_in = abs(y_pared_min(x0, x1, lado))
    yp = lado * (H / 2)
    a, b = sorted((yp, lado * (y_in - fondo)))
    c, d = sorted((yp, yp - lado * 0.01))
    return M.hull(caja(x0, x1, a, b, z0, z1) + caja(x0, x1, c, d, z0 - fondo - 0.6, z1))

# ================= 2. la batería acostada sobre la pantalla
X_BAT0, Y_BAT0 = -12.0, Y_DISP - DISP_D / 2 + 1.0     # arriba de la orejita: por ahí salen hacia atrás los 7 cables de la pantalla
Z_BAT1 = Z0 + BAT[0]

# ================= 3. encima: la Zero arriba y el cargador abajo, cada uno con su USB-C hacia afuera
Z_PCB = Z_BAT1 + 0.6 + CABLES                            # cara de las dos placas (los componentes miran a la tapa)
Z_USB = Z_PCB + ZERO[2] + ZERO[3] / 2                # centro de los dos USB-C
Y_ZERO1 = y_pared_min(-ZERO[0] / 2, ZERO[0] / 2, 1) - 0.4   # hasta donde el domo deja entrar las esquinas de la placa
Y_ZERO0 = Y_ZERO1 - ZERO[1]
Y_CARG0 = y_pared_min(-CARG[0] / 2, CARG[0] / 2, -1) + 0.4
Y_CARG1 = Y_CARG0 + CARG[1]
Y_BOCA = {1: Y_ZERO1 - 6.5, -1: Y_CARG0 + 6.5}       # hasta dónde entra el hueco de cada clavija
for lado, ancho in ((1, ZERO[0]), (-1, CARG[0])):
    y_a, y_b = sorted((Y_BOCA[lado], lado * (H / 2 + 2)))
    casco = casco - caja(-CLAVIJA[0] / 2, CLAVIJA[0] / 2, y_a, y_b, Z_USB - CLAVIJA[1] / 2, D + 1)   # abierto hasta la orilla: la tapa lo cierra
    if lado == 1:      # solo arriba. Abajo NO: esa repisa salía 3 mm de la pared y por ahí tiene que bajar la orejita de la pantalla con su tira de pines
        casco = casco + (repisa_y(lado, -ancho / 2 - 0.5, ancho / 2 + 0.5, 3.0, Z_PCB - 1.2, Z_PCB) ^ cavidad_total)   # donde descansa la punta de la placa

# ================= izquierda: switch de encendido arriba y botón de grabar abajo
Y_SW, Z_SW = 11.0, Z0 + 6.0
X_SW = x_pared_min(Y_SW - SW[0] / 2, Y_SW + SW[0] / 2, -1)
casco = casco - caja(-W / 2 - 2, X_SW + 1.0, Y_SW - 2.6, Y_SW + 2.6, Z_SW - 1.2, Z_SW + 1.2)    # ventana de la palanca
y0s, y1s = Y_SW - SW[0] / 2 - 0.4, Y_SW + SW[0] / 2 + 0.4
casco = casco + (repisa(-1, X_SW + SW[2], y0s, y1s, Z_SW - SW[1] / 2 - 1.3, Z_SW - SW[1] / 2 - 0.1) ^ cavidad_total)
xw = x_pared_min(y0s, y1s, -1) - 0.6
zt = Z_SW + SW[1] / 2 + 0.1
riel = M.hull(caja(xw, X_SW + 1.5, y0s, y1s, zt, zt + 1.2) + caja(X_SW + SW[2] - 0.01, X_SW + SW[2], y0s, y1s, zt + SW[2] - 1.5, zt + SW[2] - 0.3))
casco = casco + (riel ^ cavidad_total)

Y_PB, Z_PB = -19.0, Z0 + 6.0                        # abajo del círculo de la pantalla: su soporte nace del frente
X_PB = x_pared_min(Y_PB - 4, Y_PB + 4, -1)
casco = casco - cil_x(5.2, -W / 2 - 2, X_PB + 1.0, Y_PB, Z_PB)
X_TRAS = X_PB + 0.9 + PUSH[1] + 0.2
# su nido sale de la pared en cuña de 45° (la pantalla ocupa casi todo el frente: nada puede nacer del piso junto a
# ella). El push entra por atrás y queda entre dos cachetes, con una pared a su espalda para que la tecla lo apriete.
xw, zt = X_PB - 0.6, Z_PB + PUSH[0] / 2 + 1.5
nido = M.hull(caja(xw, X_TRAS + 1.6, Y_PB - 4.5, Y_PB + 4.5, zt - 0.2, zt) + caja(xw, xw + 0.01, Y_PB - 4.5, Y_PB + 4.5, FRENTE - 0.01, zt))
nido = nido - caja(X_PB + 0.3, X_TRAS, Y_PB - PUSH[0] / 2 - 0.3, Y_PB + PUSH[0] / 2 + 0.3, Z_PB - PUSH[0] / 2 - 0.2, D + 1)
nido = nido - caja(X_TRAS - 0.1, X_TRAS + 2, Y_PB - 1.6, Y_PB + 1.6, Z_PB - 1.0, D + 1)      # por aquí salen sus dos cables
casco = casco + (nido ^ cavidad_total)
casco = casco - cil_x(5.2, -W / 2 - 2, X_PB + 1.0, Y_PB, Z_PB)       # el paso de la tecla, otra vez (el nido lo tapaba)
casco = casco - (cil_x(8.8, X_PB - 0.01, X_PB + 1.0, Y_PB, Z_PB) + caja(X_PB - 0.01, X_PB + 1.0, Y_PB - 4.4, Y_PB + 4.4, Z_PB, D + 1))   # y su ala, que entra por atrás

# ================= derecha: la corona (EC11 suelto, se aprieta con su tuerca por fuera) y abajo de ella el micrófono
Y_ENC, Z_ENC = 7.5, Z0 + 0.4 + ENC[1] / 2
X_ENC = x_pared_min(Y_ENC - ENC[0] / 2, Y_ENC + ENC[0] / 2, 1)
casco = casco - cil_x(ENC[3], X_ENC - 1.0, W / 2 + 2, Y_ENC, Z_ENC)

Y_MIC, Z_MIC = Y_ENC - ENC[0] / 2 - 0.6 - MIC_D / 2, Z0 + 0.3 + MIC_D / 2   # abajo de la corona, donde la pared es más plana
X_MIC = x_pared_min(Y_MIC - MIC_D / 2, Y_MIC + MIC_D / 2, 1) - 0.2        # asiento plano: ahí se pega la plaquita
asiento = caja(X_MIC, W / 2, Y_MIC - MIC_D / 2, Y_MIC + MIC_D / 2, FRENTE - 0.01, Z_MIC + MIC_D / 2)
casco = casco + (asiento ^ cavidad_total)
casco = casco - cil_x(1.6, X_MIC - 1, W / 2 + 2, Y_MIC, Z_MIC, 24)        # el agujerito por donde oye

# ================= tapa: placa + labio que entra a presión (se imprime con la placa en la cama)
labio_ext = perfil_in.offset(-HOLG)
labio = ext(labio_ext, 0, LABIO) - ext(labio_ext.offset(-1.4), -1, LABIO + 1)
placa = M.hull(ext(perfil, 0, TAPA - 0.6) + ext(perfil.offset(-0.6), TAPA - 0.01, TAPA))
tapa = placa + labio.translate([0, 0, TAPA])
for lado in (1, -1):                                 # el labio no estorba a las clavijas, y una uña para abrirla abajo
    y_a, y_b = sorted((Y_BOCA[lado], lado * (H / 2 + 2)))
    tapa = tapa - caja(-CLAVIJA[0] / 2 - 0.3, CLAVIJA[0] / 2 + 0.3, y_a, y_b, TAPA, TAPA + LABIO + 1)
tapa = tapa - caja(-W / 2, -(X_MIC - MIC_G - 0.6), Y_MIC - MIC_D / 2 - 0.6, Y_MIC + MIC_D / 2 + 0.6, TAPA, TAPA + LABIO + 1)   # ni al micrófono (la tapa se voltea de lado: X cambia de signo)
tapa_en_su_lugar = tapa.rotate([0, 180, 0]).translate([0, 0, D + TAPA])   # la gomita no es igual arriba que abajo: se voltea de lado

# ================= perilla (eje D de 6 mm) y tecla de grabar
per = M.cylinder(8, 6, 6, 64) - (M.cylinder(7, 3.1, 3.1, 48).translate([0, 0, -0.01]) - caja(1.6, 4, -4, 4, -1, 10))
for k in range(24):
    a = 2 * math.pi * k / 24
    per = per - M.cylinder(10, 0.4, 0.4, 12).translate([6 * math.cos(a), 6 * math.sin(a), -0.5])
tecla = M.cylinder(PARED + 1.0 + 0.9, 2.4, 2.4, 40) + M.cylinder(0.9, 4.0, 4.0, 48)
prueba = casco ^ caja(-W, W, -H, H, -1, FRENTE + 2.5)

# ================= las piezas de verdad, en su lugar (solo para revisar)
y_tab = Y_DISP - DISP_D / 2 - TAB_SALE
piezas = {
    "pantalla": cil_z(DISP_D, FRENTE, FRENTE + DISP_GRUESO, 0, Y_DISP) + caja(-TAB_ANCHO / 2, TAB_ANCHO / 2, y_tab, Y_DISP - DISP_D / 2 + 6, FRENTE, FRENTE + DISP_GRUESO),
    "pines de la pantalla": caja(-TAB_ANCHO / 2 + 2, TAB_ANCHO / 2 - 2, y_tab + 0.5, y_tab + 0.5 + PINES[0], FRENTE + DISP_GRUESO, FRENTE + DISP_GRUESO + PINES[1]),
    "bateria": caja(X_BAT0, X_BAT0 + BAT[1], Y_BAT0, Y_BAT0 + BAT[2], Z0, Z_BAT1),
    "zero": caja(-ZERO[0] / 2, ZERO[0] / 2, Y_ZERO0, Y_ZERO1, Z_PCB, Z_PCB + ZERO[2])
            + caja(-4.5, 4.5, Y_ZERO1 - 6, Y_ZERO1 + 1.3, Z_PCB + ZERO[2], Z_PCB + ZERO[2] + ZERO[3]),
    "cargador": caja(-CARG[0] / 2, CARG[0] / 2, Y_CARG0, Y_CARG1, Z_PCB, Z_PCB + CARG[2])
                + caja(-4.5, 4.5, Y_CARG0 - 1.3, Y_CARG0 + 6, Z_PCB + CARG[2], Z_PCB + CARG[2] + CARG[3]),
    "switch": caja(X_SW, X_SW + SW[2], Y_SW - SW[0] / 2, Y_SW + SW[0] / 2, Z_SW - SW[1] / 2, Z_SW + SW[1] / 2),
    "push": caja(X_PB + 0.9, X_PB + 0.9 + PUSH[1], Y_PB - PUSH[0] / 2, Y_PB + PUSH[0] / 2, Z_PB - PUSH[0] / 2, Z_PB + PUSH[0] / 2),
    "encoder": caja(X_ENC - ENC[2] - ENC[4], X_ENC, Y_ENC - ENC[0] / 2, Y_ENC + ENC[0] / 2, Z_ENC - ENC[1] / 2, Z_ENC + ENC[1] / 2),
    "microfono": cil_x(MIC_D, X_MIC - MIC_G, X_MIC, Y_MIC, Z_MIC),
}

def espejo(m):
    """Todo se dibujó mirando la caja desde atrás. Viéndola de frente, izquierda y derecha se invierten, así que al
    final se refleja en X: la corona y el micrófono quedan a la derecha, y el switch y grabar a la izquierda."""
    return m.mirror([1, 0, 0])

def revisar():
    malos = 0
    adentro = cuerpo + tapa_en_su_lugar
    adentro = adentro - casco - tapa_en_su_lugar                # el aire que queda adentro con la tapa puesta
    for n, p in piezas.items():
        fuera = (p - adentro).volume()
        if fuera > 0.05:
            print(f"  CHOCA  {n}: {fuera:.1f} mm3 contra la caja o la tapa"); malos += 1
    nombres = list(piezas)
    for i in range(len(nombres)):
        for j in range(i + 1, len(nombres)):
            v = (piezas[nombres[i]] ^ piezas[nombres[j]]).volume()
            if v > 0.05:
                print(f"  CHOCA  {nombres[i]} con {nombres[j]}: {v:.1f} mm3"); malos += 1
    # la pantalla entra derecha desde atrás: en todo su camino (su silueta con la orejita, hasta la boca) no debe haber plástico
    camino = cil_z(DISP_D, FRENTE, D, 0, Y_DISP) + caja(-TAB_ANCHO / 2, TAB_ANCHO / 2, y_tab, Y_DISP, FRENTE, D)
    v = (camino ^ casco).volume()
    if v > 0.05:
        print(f"  ESTORBA algo al meter la pantalla: {v:.1f} mm3 de plástico en su camino"); malos += 1
    huecos = {                                              # una varita de 0.4 mm que no debe tocar plástico
        "USB-C de la Zero (arriba)": caja(-0.2, 0.2, Y_ZERO1, H / 2 + 2, Z_USB - 0.2, Z_USB + 0.2),
        "USB-C para cargar (abajo)": caja(-0.2, 0.2, -H / 2 - 2, Y_CARG0, Z_USB - 0.2, Z_USB + 0.2),
        "corona": caja(X_ENC - 0.5, W / 2 + 2, Y_ENC - 0.2, Y_ENC + 0.2, Z_ENC - 0.2, Z_ENC + 0.2),
        "grabar": caja(-W / 2 - 2, X_PB + 0.5, Y_PB - 0.2, Y_PB + 0.2, Z_PB - 0.2, Z_PB + 0.2),
        "switch": caja(-W / 2 - 2, X_SW + 0.5, Y_SW - 0.2, Y_SW + 0.2, Z_SW - 0.2, Z_SW + 0.2),
        "micrófono": caja(X_MIC - 0.5, W / 2 + 2, Y_MIC - 0.2, Y_MIC + 0.2, Z_MIC - 0.2, Z_MIC + 0.2),
        "ventana pantalla": caja(-0.2, 0.2, Y_DISP - 0.2, Y_DISP + 0.2, -1, FRENTE + 1),
    }
    for n, h in huecos.items():
        v = (h ^ (casco + tapa_en_su_lugar)).volume()
        if v > 0.001:
            print(f"  TAPADO hueco {n}: {v:.3f} mm3"); malos += 1
    print("  todo cabe, nada choca y todos los huecos atraviesan" if not malos else f"  {malos} problemas")
    return malos

def malla(m):
    me = m.to_mesh(); return trimesh.Trimesh(me.vert_properties[:, :3], me.tri_verts)

def guardar(m, nombre):
    t = malla(m)
    t.export(f"{OUT}/{nombre}.stl")
    print(f"{nombre:28s} {'cerrada' if t.is_watertight else 'ABIERTA'}  {t.extents.round(1)} mm  {t.volume / 1000:.1f} cm3")
    return t

if __name__ == "__main__":
    print(f"caja {W:.0f} x {H:.0f} x {D + TAPA:.1f} mm")
    malos = revisar()
    guardar(espejo(casco), "onix_zero_casco")
    guardar(espejo(tapa), "onix_zero_tapa")
    guardar(per, "onix_zero_perilla")
    guardar(tecla, "onix_zero_tecla_grabar")
    guardar(espejo(prueba), "onix_zero_prueba_frente")
    sys.exit(1 if malos else 0)
