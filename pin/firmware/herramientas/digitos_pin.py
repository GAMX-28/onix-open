"""Genera include/digitos.h: los números 0-9 y ":" con orillas suaves (8 bits de alfa por pixel), para que el Pin
dibuje la hora, la cuenta de los timers y el tiempo de grabación con la misma letra que las pantallas de Ónix.

Uso: python herramientas/digitos_pin.py carpeta/de/fuentes   (marca/fuentes de Ónix)
Los grandes van en IBM Plex Sans Condensed SemiBold (la de los números grandes de la app) y los chicos, que son el
renglón de estado, en IBM Plex Mono Medium. Cada juego guarda también «abajo»: cuánto bajan de la base las
curvas (0, 3, 6, 8, 9), para que el Pin centre el número por lo que se ve y no por la caja entera (se veía subido).
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CUENTA_TAM, CHICO_TAM, MEDIO_TAM = 56, 13, 27   # en u (igual que pin_pantallas.py); MEDIO: la hora arriba de los ojos
CARACTERES = "0123456789:"


def juego(nombre, ruta, px):
    f = ImageFont.truetype(ruta, px)
    arriba = -min(f.getbbox(c, anchor="ls")[1] for c in "0123456789")   # de lo más alto a la base
    # las curvas (0, 3, 5, 6, 8, 9) bajan uno o dos pixeles de la base: antes se cortaban y el 0 se veía mocho
    abajo = max(0, max(f.getbbox(c, anchor="ls")[3] for c in "0123456789"))
    alto = arriba + abajo
    celda = max(round(f.getlength(c)) for c in "0123456789")
    glifos, datos = [], []
    for c in CARACTERES:
        av = celda if c != ":" else round(f.getlength(":"))
        x0 = -f.getbbox(c, anchor="ls")[0] if c != ":" else 0
        im = Image.new("L", (av + 4, alto + 4), 0)       # la base queda en y = 2 + arriba
        b = f.getbbox(c, anchor="ls")
        ox = (av - (b[2] - b[0])) / 2 - b[0]               # centrado en su celda
        ImageDraw.Draw(im).text((ox + 2, arriba + 2), c, font=f, fill=255, anchor="ls")
        im = im.crop((2, 2, 2 + av, 2 + alto))
        glifos.append((len(datos), av))
        datos.extend(im.tobytes())
        _ = x0
    lineas = [f"static const uint8_t {nombre}_px[] PROGMEM = {{"]
    for i in range(0, len(datos), 24):
        lineas.append("  " + ",".join(str(v) for v in datos[i:i + 24]) + ",")
    lineas.append("};")
    lineas.append(f"static const Glifo {nombre}_g[] = {{" + ",".join(f"{{{o},{w}}}" for o, w in glifos) + "};")
    lineas.append(f"static const Juego {nombre} = {{{nombre}_px, {nombre}_g, {alto}, {abajo}}};")
    return "\n".join(lineas)


def main():
    carpeta = Path(sys.argv[1])
    regular = ligera = str(carpeta / "IBMPlexSansCondensed-SemiBold.ttf")
    medium = str(carpeta / "IBMPlexMono-Medium.ttf")
    partes = ["// Generado por herramientas/digitos_pin.py: no lo edites a mano.",
              "#pragma once", "#include <Arduino.h>",
              "struct Glifo { uint32_t inicio; uint8_t ancho; };",
              "struct Juego { const uint8_t *px; const Glifo *g; uint8_t alto; uint8_t abajo; };   // abajo: lo que baja de la base",
              "// índice: '0'..'9' = 0..9, ':' = 10"]
    for lado in (240, 390):
        u = lado / 240
        partes.append(f"#if LCD_W == {lado}")
        partes.append(juego("DIG_GRANDE", regular, round(CUENTA_TAM * u)))
        partes.append(juego("DIG_CHICO", medium, round(CHICO_TAM * u)))
        partes.append(juego("DIG_MEDIO", ligera, round(MEDIO_TAM * u)))
        partes.append("#endif")
    salida = Path(__file__).resolve().parent.parent / "include" / "digitos.h"
    salida.write_text("\n".join(partes) + "\n", encoding="utf-8")
    print("listo", salida, salida.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
