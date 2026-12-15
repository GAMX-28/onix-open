# Walkie en el Ónix Pin: lo que tiene que hacer el firmware

La nube, el puente (`nucleo/pin.py`) y la app del cel ya están listos y probados. Esto es lo que falta del lado del
Pin. No cambia nada del hardware: usa la corona (girar y apretar), el micrófono, la bocina y la pantalla que ya tiene.

## Cómo se usa (lo que ve y siente la persona)

| Dónde estás | Qué haces | Qué pasa |
|---|---|---|
| Caritas o cualquier tarjeta | Giras la corona | Pasas de tarjeta como siempre; Walkie es una tarjeta más |
| Tarjeta Walkie | Clic corto | Se abre tu lista de contactos |
| Lista de contactos | Giras | Cambias de contacto (su carita con el color de sus ojos, su nombre, puntito verde si está en línea) |
| Lista de contactos | Clic corto | Escoges a esa persona (queda arriba en la tarjeta Walkie) |
| Tarjeta Walkie con alguien escogido | **Mantienes la corona** | Bip de subida, ojos en «escuchando», ondas. Grabas mientras la mantengas (máx. 60 s) |
| Mientras hablas | Sueltas | Bip de bajada y se manda. Ojos en «pensando» hasta que la nube conteste; luego «feliz» un momento |
| Lista de contactos | Giras | El primer giro regresa a la tarjeta Walkie; el siguiente ya sale a la otra tarjeta |
| Dentro del Walkie | Doble clic | Directo a las caritas |
| Dentro del Walkie | 20 s sin tocar nada | Regresa solo a las caritas |
| Cualquier pantalla | Llega una nota de voz | Tono suave, su carita y su nombre, y su voz suena sola |
| Justo después de oírla (30 s) | Mantienes la corona | Le contestas a esa persona sin buscar la tarjeta |
| Mute, o «Silencio» en la app | Llega una nota | No suena nada: la tarjeta Walkie marca un puntito lila hasta que la oigas |

Mantener la corona **fuera** de la tarjeta Walkie y fuera de los 30 s de respuesta sigue haciendo lo de antes
(grabar clase). Doble clic mientras graba una clase sigue siendo «marcar».

## Endpoints (en el puente, el mismo host y token de siempre)

Todos con `X-Onix-Token`, igual que `/pin/voz`.

### Saber qué hay: `GET /pin/estado` (ya lo pides en bucle)

Ahora trae `walkie`:

```json
"walkie": {
  "amigos": [
    {"id": "w34e5a33c8a99", "nombre": "Rodrigo", "color": "#7FD6A4", "pendientes": 1, "en_linea": true}
  ],
  "pendientes": [
    {"id": "ea4ffdf3d42be1e0", "de": "w34e5a33c8a99", "nombre": "Rodrigo", "color": "#7FD6A4",
     "dur": 2.4, "url": "/pin/walkie/audio/ea4ffdf3d42be1e0.mp3"}
  ]
}
```

- `pendientes` va de la más vieja a la más nueva. Cuando aparezca una que no habías visto: tono, su carita y toca su
  `url` (agrega `?t=TOKEN`, igual que `/pin/audio`). Si hay varias, una tras otra.
- `color` es el color de los ojos de esa persona: úsalo en su carita.
- El estado cambia (sube `v`) en cuanto llega una nota, así que tu espera larga de `/pin/estado` se despierta sola.
- También está `GET /pin/walkie/amigos`, que regresa lo mismo, por si lo quieres pedir al entrar a la tarjeta.

### Mandar: `POST /pin/walkie/mandar?para=ID`

- Cuerpo: PCM 16 bits, 16 kHz, mono, crudo, igual que `/pin/voz`. Máximo 60 s (el puente corta a 65).
- Contesta `{"ok": true, "id": "...", "dur": 2.0}` o `{"ok": false, "error": "texto para enseñar"}`.
- Menos de medio segundo regresa `{"ok": false, "error": "Fue muy cortito, mantén la corona mientras hablas"}`:
  enséñalo en la pantalla.
- Por ahora se manda completo al soltar la corona. La fase 2 manda pedacitos mientras hablas, para que al otro le
  empiece a sonar antes (la nube ya está lista para crecer a eso).

### Ya la oíste: `POST /pin/walkie/oido` con `{"id": "..."}`

Mándalo cuando termine de sonar. Se quita de `pendientes` y en la app del otro sale «oído».

### Bajar el audio: `GET /pin/walkie/audio/ID.mp3?t=TOKEN`

MP3 mono a 24 kHz, 48 kbps, sin etiquetas ID3: el mismo formato que las respuestas de Ónix, así que lo toca el mismo
reproductor.

## Sonidos

- Bip al empezar: dos notas subiendo (660 Hz y luego 990 Hz, 80 ms cada una).
- Bip al soltar: las mismas al revés (990 y luego 660).
- Nota nueva: un tono suave, más bajo que la alarma.

## Casos a cuidar

- Sin Wi-Fi o sin nube: al soltar, ojos «triste» y en la pantalla «No se mandó, revisa el Wi-Fi». No se reintenta solo.
- Si llega una nota mientras estás grabando, se espera a que sueltes y luego suena.
- Si está sonando una respuesta de Ónix, la nota espera a que termine.
- Con el modo noche prendido, las notas se tratan como en mute: puntito lila y suenan cuando las abres.
