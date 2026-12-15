*[English](README.md)*

# Colgar el Pin: collar o mosquetón (12 dic 2026)

Idea: que el Pin (caja M6.9) se pueda traer colgado del cuello o enganchado a la mochila, sin dejar de ser un pin.
Es un concepto: nada de esto está impreso ni probado.

## Cómo queda

- **Ranura** de 9 mm en el canto de arriba, pegada a la parte de atrás. El frente (un solo vidrio) y la tapa de atrás
  no cambian.
- **Pasador de acero** de 1.5 mm atravesado dentro de la ranura, hundido 2.8 mm. No va al ras de la esquina: colgado,
  el peso jala hacia arriba y lo que detiene al pasador es el plástico que tiene encima (1.7 mm en sus puntas).
- **Tira de piel** de 5.5 mm de ancho y 1 mm de grueso, doblada sobre el pasador, con puntadas. Entre el Pin y el
  metal siempre va piel: una cadena o un mosquetón directo golpean el casco y el micrófono lo graba.
- **Terminal de metal** (color champán) que muerde la punta de la tira. Arriba trae un tubo de 2.9 mm de hoyo.
- **Collar:** un cordón de piel de 2 mm pasa por el tubo; una cuenta deslizante con dos hoyos ajusta el largo y cada
  cabo acaba en una punta de metal.
- **Mochila:** al mismo tubo se le pasa una argolla y a la argolla un mosquetón. La argolla hace falta: sin ella el
  mosquetón deja al Pin de canto.

## Medidas (las calcula colgar.py)

| Qué | Medida |
|---|---|
| Ranura | 9 mm de ancho, 3.9 mm de adelante hacia atrás |
| Eje del pasador | a 2.8 mm del canto de arriba y a 3.2 mm de la cara de atrás (y = 15.2, z = -4.3 en las medidas de caja.py) |
| Pasador | 1.5 mm x 13 mm (2 mm metido de cada lado) |
| Plástico encima de las puntas del pasador | 1.66 mm |
| Pared entre la ranura y lo de adentro | 1.0 mm |
| Lo que el refuerzo le quita al casco por dentro | 291 mm3: un rincón de 14 x 5.8 x 5.8 mm arriba por atrás (x -7 a 7, y 12.2 a 18, z -7.2 a -1.4) |
| Del pasador al tubo del terminal | 19.2 mm (el tubo queda 16.4 mm arriba del canto del Pin) |
| Micrófonos de arriba | en x = ±7, z = 2.0: a 7 mm de donde sale la tira |

## Lo que falta verificar

1. **Espacio adentro:** el refuerzo no está checado contra la pila ni la placa del M6.9.
2. **Cómo se mete el pasador:** mide 13 mm y la ranura 9, así que no entra por la ranura. Opciones: pausar la
   impresión y dejarlo atrapado, o un barreno por un lado que luego se tapa. Ninguna está probada.
3. **Resistencia:** no hay prueba de jalón. Los 1.66 mm de plástico sobre el pasador son lo que detiene todo.
4. **Ruido:** colgado al pecho, el roce con la ropa es lo que más ensucia una grabación, y la tira sale a 7 mm de los
   micrófonos de arriba. Prueba barata antes de imprimir nada: grabar dos minutos caminando con el Pin colgado de un
   hilo.
5. **Peso:** el Pin armado no se ha pesado. Si cuelga pesado, rebota al caminar.
6. **Agua:** el Pin no es contra agua; al cuello le toca sudor y lluvia.

## Archivos

- `colgar.py`: genera todo a partir de `../Onix-M6.9-caja-STL.zip` (no cambia la caja original).
- `pin_M6.9_casco_colgar.stl` y `.3mf`: el casco con la ranura. Se imprime igual que el casco M6.9.
- `colgar_pasador.stl`, `colgar_tira.stl`, `colgar_terminal.stl`, `colgar_cuenta.stl`, `colgar_punta.stl`: los
  herrajes y la piel, ya en su lugar respecto al casco, para verlos juntos. No son para imprimir.
- `colgar_collar.jpg`, `colgar_mochila.jpg`, `colgar_juego.jpg`, `colgar_ranura.jpg`: renders del concepto, a escala.

```
cd ~/dev/onix-pin/colgar
pip3 install manifold3d trimesh numpy
python3 colgar.py
```
