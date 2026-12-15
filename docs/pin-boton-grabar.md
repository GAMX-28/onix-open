# El botón del puntito lila graba la clase, y el silencio pasa a la app

Antes el botón del costado (el que sobresale, con el puntito lila) era el de silencio. Ahora graba la clase, porque
es lo principal del Pin y en el salón no vas a decir «Ónix, graba» en voz alta. El silencio se escoge en la app.
El switch de mute no cambia: sigue cortando los micrófonos por hardware.

El puente (`nucleo/pin.py`) y la app ya están listos. Esto es lo que le toca al firmware.

## El botón

| Qué haces | Cuándo | Qué pasa | Qué manda el Pin |
|---|---|---|---|
| Un toque | No está grabando | Bip corto (si no está en silencio), el puntito lila se queda prendido y sale la carátula «Grabando» | `POST /pin/evento` `{"tipo": "grabacion", "accion": "empezar", "de": "boton"}` y empieza la grabación larga de siempre (`/pin/grabacion/trozo` cada 10 s) |
| Un toque | Grabando | El puntito parpadea dos veces y la pantalla dice «Marcado 12:34» un segundo | `{"tipo": "grabacion", "accion": "marcar", "de": "boton"}` |
| Mantener 2 s | Grabando | Al segundo ya enseña «Suelta para seguir · mantén para parar» con una barrita que se llena; a los 2 s, bip de bajada, se apaga el puntito y sale «Resumiendo tu grabación» | `{"tipo": "grabacion", "accion": "parar", "de": "boton"}` y `/pin/grabacion/fin` |
| Mantener 2 s | No está grabando | Nada (para que no empiece sola en la bolsa) | |

- El botón funciona aunque la pantalla esté dormida y aunque no haya Wi-Fi: la grabación se guarda en la memoria
  del Pin y se sube cuando regresa la red, como ya hace la grabación por voz.
- Si el switch de mute está puesto, un toque no graba: la pantalla dice «Quita el mute para grabar» y el puntito
  parpadea una vez.
- El doble clic de la corona mientras graba sigue marcando. Los dos caminos mandan lo mismo.
- El título de la grabación lo pone Ónix solo (por tu horario o por lo que se dice al principio), como con «graba
  la clase».
- El LED del puntito: prendido fijo mientras graba, apagado si no. Brillo bajo en modo noche.

Hecho en el firmware v0.5. En el prototipo el botón es el del GPIO 38 y el puntito es el LED RGB de la placa (lila).
Los toques cuentan al soltar (menos de 0.7 s). La marca manda también `"seg"` (segundos desde que empezó) y `"t"`
(la hora del Pin), y el puente la pone en ese segundo aunque el aviso llegue tarde; los avisos van en orden y se
reintentan hasta que Ónix los recibe.

## Cómo te contesta

El puente manda en `/pin/estado`, dentro de `esfera`, el campo `contesta`:

| Valor | Qué hace el Pin |
|---|---|
| `silencio` | No toca ningún sonido: ni la voz de Ónix, ni bips, ni el tono del Walkie. Todo sale en la pantalla. Las notas del Walkie se quedan con el puntito lila hasta que las abras. |
| `poco` (el de fábrica) | Bips normales. La voz de Ónix ya llega cortada a una frase (lo hace el puente); el resto está en la pantalla. |
| `habla` | Todo con voz. |

Las alarmas y los timers suenan en los tres. El modo noche gana sobre los tres (de noche no suena nada más que las
alarmas).

El puente ya no manda `audio` cuando `contesta` es `silencio` o es de noche, así que el firmware solo tiene que
respetarlo para sus propios sonidos (bips, tono del Walkie, bip de grabar).

Se cambia en la app: Ajustes › Ónix Pin › Cómo te contesta. Se guarda en `config.json` como `pin.contesta`.
