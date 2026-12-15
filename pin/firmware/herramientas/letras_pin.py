"""Genera include/letras.h: las letras de IBM Plex Sans con orillas suaves (8 bits de alfa por pixel) para los
menús y textos que dibuja el Pin mismo. Con las letras de u8g2 (de 1 bit) se veía todo pixeleado; así se ve igual de
fino que las pantallas que dibuja Ónix.

Uso: python herramientas/letras_pin.py carpeta/de/fuentes   (marca/fuentes de Ónix: trae IBMPlexSans-Regular.ttf,
IBMPlexSans-SemiBold.ttf e IBMPlexMono-Medium.ttf)

Plex Sans para leer y Plex Mono solo para el renglón de estado (la pila, «Marcado 12:34») y las claves que se
copian letra por letra (la contraseña de la red del Pin, la huella).
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

CARACTERES = "".join(chr(c) for c in range(32, 127)) + "áéíóúÁÉÍÓÚñÑüÜ¿¡°·…–—«»"
# (nombre, archivo, tamaño en px de la pantalla de 240; en la de 390 crecen en proporción)
JUEGOS = [("LT_CHICA", "IBMPlexSans-Regular", 12), ("LT_CHICA_B", "IBMPlexSans-SemiBold", 12),
          ("LT_NORMAL", "IBMPlexSans-Regular", 15), ("LT_NORMAL_B", "IBMPlexSans-SemiBold", 15),
          ("LT_GRANDE_B", "IBMPlexSans-SemiBold", 18), ("LT_TITULO_B", "IBMPlexSans-SemiBold", 22),
          ("LT_MONO", "IBMPlexMono-Medium", 12), ("LT_MONO_G", "IBMPlexMono-Medium", 19)]


def juego(nombre, ruta, px):
    f = ImageFont.truetype(str(ruta), px)
    arriba = -min(f.getbbox(c, anchor="ls")[1] for c in CARACTERES if c.strip())
    abajo = max(f.getbbox(c, anchor="ls")[3] for c in CARACTERES if c.strip())
    alto = arriba + abajo + 1
    glifos, datos = [], []
    for c in CARACTERES:
        av = max(1, round(f.getlength(c)))
        b = f.getbbox(c, anchor="ls")
        izq = min(0, b[0])                                   # tinta que se sale a la izquierda (la j)
        ancho = max(av, b[2]) - izq
        im = Image.new("L", (ancho, alto), 0)
        ImageDraw.Draw(im).text((-izq, arriba), c, font=f, fill=255, anchor="ls")
        glifos.append((len(datos), ancho, av, izq))
        datos.extend(im.tobytes())
    lineas = [f"static const uint8_t {nombre}_px[] PROGMEM = {{"]
    for i in range(0, len(datos), 32):
        lineas.append("  " + ",".join(str(v) for v in datos[i:i + 32]) + ",")
    lineas.append("};")
    lineas.append(f"static const GlifoL {nombre}_g[] = {{" +
                  ",".join(f"{{{o},{w},{a},{x}}}" for o, w, a, x in glifos) + "};")
    lineas.append(f"static const Letras {nombre} = {{{nombre}_px, {nombre}_g, {alto}, {arriba}}};")
    return "\n".join(lineas), len(datos)


def main():
    carpeta = Path(sys.argv[1])
    codigos = ",".join(str(ord(c)) for c in CARACTERES)
    partes = ["// Generado por herramientas/letras_pin.py: no lo edites a mano.", "#pragma once", "#include <Arduino.h>",
              "struct GlifoL { uint32_t inicio; uint8_t ancho; uint8_t avance; int8_t izq; };",
              "struct Letras { const uint8_t *px; const GlifoL *g; uint8_t alto; uint8_t base; };",
              f"static const uint16_t LETRAS_CODIGOS[] = {{{codigos}}};",
              f"static const int LETRAS_N = {len(CARACTERES)};"]
    total = 0
    for lado in (240, 390):                              # la redonda del prototipo y la AMOLED de la M6.9
        partes.append(f"#if LCD_W == {lado}")
        for nombre, archivo, px in JUEGOS:
            txt, n = juego(nombre, carpeta / f"{archivo}.ttf", round(px * lado / 240))
            partes.append(txt)
            total += n
        partes.append("#define HAY_LETRAS_SUAVES 1")
        partes.append("#endif")
    salida = Path(__file__).resolve().parent.parent / "include" / "letras.h"
    salida.write_text("\n".join(partes) + "\n", encoding="utf-8")
    print("listo", salida, total // 1024, "KB de letras")


if __name__ == "__main__":
    main()
