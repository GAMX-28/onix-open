*[English](README.md)*

# Ónix Lite

La isla de Ónix (la misma gomita, las mismas animaciones y el mismo vidrio) con solo lo de Claude: el uso de tu plan y
cómo van tus sesiones de Claude Code. Es para quien no ocupa todo Ónix: no pide cuenta, no usa la nube, no oye ni
habla, y no carga Whisper ni el cerebro.

## Qué hace

- **Uso de Claude.** La sesión de 5 horas y la semana: los anillos alrededor de la gomita y, al abrir la isla, el
  porcentaje y a qué hora se reinician.
- **Sesiones de Claude Code.** Cuáles trabajan, cuáles terminaron, cuáles están en pausa y cuáles te esperan, con el
  tiempo que llevan. Cada una tiene su × para quitarla de la lista (vuelve sola si trabaja otra vez). La que está
  trabajando no se puede quitar. En el menú del icono hay «Quitar las sesiones que ya acabaron».
- **Permisos.** Cuando Claude Code pide permiso, la isla se abre con Permitir y Negar. La pregunta también sale en la
  terminal y gana la primera respuesta. «Quitar aviso» esconde la tarjeta y deja la pregunta en la terminal. Las
  preguntas con opciones se contestan en la terminal: la isla solo avisa.
- **Avisos.** Cuando una sesión termina o te espera, la gomita cambia de color, la barra lo dice y suena, como en Ónix.

De la isla de Ónix no salen el cuadro de «Escribe una orden», la respuesta, los recordatorios, las notas ni el Walkie.

## Qué no hace

- No guarda ni manda lo que le dices a Claude ni tu código. Del historial de Claude Code lee solo el final de cada
  archivo, para saber si la sesión trabaja, terminó o está en pausa, y se queda con el nombre de la carpeta. Lo que
  pide un permiso (el comando o el archivo) se enseña en su tarjeta y no se guarda.
- No manda nada a ningún servidor: los hooks le hablan a la isla por `127.0.0.1` y ahí se queda. La única salida a
  internet es la consulta de uso a Anthropic, y solo si la prendes (abajo).
- No lee tu token de Claude, a menos que prendas esa consulta.

## Instalar

Ocupa Python 3.9 o más nuevo y Claude Code ya instalado.

- **Mac:** doble clic en `lite/INSTALAR_LITE.command` (o `bash lite/INSTALAR_LITE.command` en la Terminal).
- **Windows:** doble clic en `lite\INSTALAR_LITE.bat`.

El instalador prepara un Python aparte en `lite/.venv` con el Qt de la isla (unos cientos de MB), pone los hooks en
`~/.claude/settings.json` (antes hace un respaldo con fecha junto al archivo) y abre la isla. Si en la carpeta ya está
Ónix instalado, usa su Python y no baja nada. Las sesiones de Claude Code que ya estaban abiertas toman los hooks al
cerrarlas y volver a abrirlas.

Después se abre con `ABRIR_LITE` y se quita con `QUITAR_LITE` (regresa `settings.json` a como estaba, con tu barra de
estado de antes). No se abre sola al prender la compu: eso todavía no está.

## Cuánto pesa

La isla es una página dentro del navegador de Qt, igual que en Ónix: en una prueba sin pantalla, Lite completo usó
unos 300 MB de memoria. Lo que se ahorra frente a Ónix es todo lo demás: el micrófono, Whisper, el cerebro, la nube y
sus avisos.

## De dónde sale el uso

Claude Code le pasa a su barra de estado el uso del plan cada vez que contesta (es lo documentado, y solo en planes
Pro, Max y Ultra). Lite se cuelga de ahí con `barra_lite.py`, así que el número aparece en cuanto Claude Code contesta
algo en una sesión abierta después de instalar. Si ya tenías una barra de estado, se sigue viendo igual.

Si quieres el número aunque Claude Code no esté trabajando, prende **Preguntarle el uso a Anthropic** en el menú del
icono. Eso sí usa el token con el que Claude Code inició sesión en esta compu (en la Mac está en el Llavero y la Mac
te va a preguntar si lo permites) y una consulta que Anthropic no documenta: si la cambian, el uso deja de salir por
ahí y todo lo demás sigue igual. Viene apagado.

## Los menús

- **Los tres puntos de la isla:** moverla de lugar, el color de la gomita, el fondo (vidrio o negro) y las rayas de
  uso.
- **El icono de Ónix** en la barra de menús (Mac) o junto al reloj (Windows): quitar las sesiones que ya acabaron, la
  consulta de uso y salir.

Los ajustes se guardan en `~/.onix-lite/config.json` y la bitácora en `~/.onix-lite/lite.log`. Si el puerto 8775 lo
usa otro programa, cambia `puerto` ahí y corre otra vez el instalador.

## Con Ónix en la misma compu

Se pueden tener los dos: Lite usa otro puerto (8775; Ónix el 8765) y sus propios hooks, y no toca los de Ónix. Las dos
islas salen arriba al centro, así que mueve la de Lite desde sus tres puntos.

## Pasárselo a alguien

`python lite/empaquetar.py` deja `OnixLite-<versión>.zip` en Descargas con solo lo que Lite ocupa (sin config, claves
ni nada tuyo). Quien lo recibe lo descomprime y corre el instalador. Ojo: adentro sí va código de Ónix, el de la isla
(`ui/index.html`, la ventana y los módulos de `nucleo/` que usa).

## Para quien le mueva al código

- `ventana.py`: saca de `app.py` las tres clases de la ventana de la isla (Isla, VidrioMac y VidrioWin) y las carga
  sin el resto de Ónix. No hay otra isla que mantener: si cambia la de Ónix, cambia la de Lite. Una prueba avisa si
  la isla empieza a ocupar algo de `app.py` que Lite no le pone.
- `cerebro.py`: le contesta a la página con los mismos mensajes que el Cerebro de Ónix, solo con lo de Claude, y
  esconde lo que Lite no tiene. `ui/index.html` no se toca.
- `estado.py`: las reglas (sesiones, permisos, uso), sin ventana. Son las mismas de `app.py`; si cambia una allá, hay
  que cambiarla aquí.
- `servidor.py`: oye a los hooks en `127.0.0.1`. `hook_lite.py`, `permiso_lite.py` y `barra_lite.py` son lo que corre
  Claude Code.
- Pruebas: `tests/test_lite_*.py`. La que abre la isla de verdad sin pantalla va aparte:
  `ONIX_LITE_PRUEBA_ISLA=1 python -m pytest tests/test_lite_isla.py -k pagina_de_onix`.
