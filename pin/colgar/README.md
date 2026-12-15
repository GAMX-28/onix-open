*[Español](LEEME-colgar.md)*

# Hanging the Pin: necklace or carabiner (Dec 12, 2026)

Idea: that the Pin (M6.9 case) can be worn hanging from your neck or clipped to your backpack, while still being a pin.
It's a concept: none of this is printed or tested.

## How it looks

- **Slot** 9 mm wide in the top edge, right against the back. The front (a single glass) and the back cover don't
  change.
- **Steel pin** 1.5 mm, going across inside the slot, sunk 2.8 mm. It doesn't sit flush with the corner: when it
  hangs, the weight pulls up and what holds the pin in is the plastic above it (1.7 mm at its ends).
- **Leather strap** 5.5 mm wide and 1 mm thick, folded over the pin, stitched. There is always leather between the
  Pin and the metal: a chain or a carabiner straight on would hit the shell and the microphone records it.
- **Metal end cap** (champagne color) that crimps onto the end of the strap. On top it has a tube with a 2.9 mm hole.
- **Necklace:** a 2 mm leather cord goes through the tube; a sliding bead with two holes adjusts the length and each
  end finishes in a metal tip.
- **Backpack:** a ring goes through the same tube and a carabiner goes on the ring. The ring is needed: without it
  the carabiner leaves the Pin sideways.

## Measurements (colgar.py calculates them)

| What | Measurement |
|---|---|
| Slot | 9 mm wide, 3.9 mm from front to back |
| Pin axis | 2.8 mm from the top edge and 3.2 mm from the back face (y = 15.2, z = -4.3 in the caja.py measurements) |
| Pin | 1.5 mm x 13 mm (2 mm inserted on each side) |
| Plastic above the ends of the pin | 1.66 mm |
| Wall between the slot and the inside | 1.0 mm |
| What the reinforcement takes from the inside of the shell | 291 mm3: a corner of 14 x 5.8 x 5.8 mm at the top in the back (x -7 to 7, y 12.2 to 18, z -7.2 to -1.4) |
| From the pin to the end cap's tube | 19.2 mm (the tube sits 16.4 mm above the Pin's edge) |
| Top microphones | at x = ±7, z = 2.0: 7 mm from where the strap comes out |

## What still needs checking

1. **Space inside:** the reinforcement hasn't been checked against the M6.9's battery or board.
2. **How the pin goes in:** it's 13 mm long and the slot is 9, so it doesn't go in through the slot. Options: pause
   the print and leave it trapped inside, or a drilled hole on one side that gets plugged later. Neither one is tested.
3. **Strength:** there's no pull test. The 1.66 mm of plastic above the pin is what holds everything.
4. **Noise:** hanging on your chest, rubbing against clothes is what dirties a recording the most, and the strap comes
   out 7 mm from the top microphones. Cheap test before printing anything: record two minutes walking with the Pin
   hanging from a string.
5. **Weight:** the assembled Pin hasn't been weighed. If it hangs heavy, it bounces when you walk.
6. **Water:** the Pin is not water-resistant; around your neck it gets sweat and rain.

## Files

- `colgar.py`: generates everything from `../Onix-M6.9-caja-STL.zip` (it doesn't change the original case).
- `pin_M6.9_casco_colgar.stl` and `.3mf`: the shell with the slot. It prints the same as the M6.9 shell.
- `colgar_pasador.stl`, `colgar_tira.stl`, `colgar_terminal.stl`, `colgar_cuenta.stl`, `colgar_punta.stl`: the
  metal parts and the leather, already in place relative to the shell, so you can see them together. They are not
  for printing.
- `colgar_collar.jpg`, `colgar_mochila.jpg`, `colgar_juego.jpg`, `colgar_ranura.jpg`: renders of the concept, to scale.

```
cd ~/dev/onix-pin/colgar
pip3 install manifold3d trimesh numpy
python3 colgar.py
```
