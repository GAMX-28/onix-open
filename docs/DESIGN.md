# Diseño de Ónix

La cara de la app del cel (app_cel) y de onixpin.com. Los valores viven arriba de `app_cel/src/marca.css`, que se carga al
final y le gana a app.css, ios.css y vida.css. Si algo de este archivo y el CSS no cuadran, se arregla el CSS para que cuadre.

## Colores (paleta «Obsidiana», nov 2026)

Negro verdoso como la piedra y gris piedra claro. Lujo callado: casi sin color.

| Token | Oscuro | Claro | Para qué |
|---|---|---|---|
| --fondo | #0F1211 | #E9EAE5 | fondo |
| --hoja | #151918 | #F4F5F1 | hojas que suben, barra de abajo, lo poco que va en caja |
| --campo | #232826 | #DADCD6 | círculos, botones secundarios, campos, chips sin escoger |
| --tinta | #E6E7E2 | #171B19 | texto (15.2:1 y 14.4:1) y el botón principal (tinta sobre piedra) |
| --tinta-3 | #999A97 | #5C605D | texto secundario (6.7:1 y 5.6:1) |
| --cempa | #D9A04A | #D9A04A | el único acento: la rayita de la pestaña activa y «escuchando» |
| --acento | #D9A04A | #7E561A | ligas (en claro, el cempasúchil oscuro, 5.4:1) |
| --ojo | = --tinta | = --tinta | los ojos van del color del texto, como el ícono |
| --mal | #DB6D60 | #A8372E | errores y borrar |
| --verde / --amarillo / --azul | #97BBAA / #BEAF91 / #98B6CB | #386652 / #6A5832 / #3A5F79 | jade, latón y pizarra muy apagados: Salud / Dinero y casa / Tu día a día |

Nunca #000 ni #fff. Nada de morado, lila ni índigo. El botón principal no lleva color. El color aparece casi nada: el tema
de cada pendiente, la rayita de la pestaña y las ligas. Los colores de la gomita no pueden ser el acento ni el rojo.

## Letra

IBM Plex, la misma de onixpin.com (fontsource, solo latín):
- Plex Sans 400/500/600 para todo.
- Plex Sans Condensed 600 para los números grandes (calorías, kilos, montos), con números tabulares.
- Plex Mono 500 solo en el estado del Pin en Inicio (pc, pin, nube).
- Sin etiquetas en mayúsculas ni letra espaciada encima de las secciones.

## Forma

- Listas en renglones con línea fina, sin tarjeta. Solo lleva caja lo que se toca.
- Radios: chip 10, botón 12, lo de primer nivel 16, hoja que sube 24 arriba. Círculo solo para el micrófono y los ojos.
- Cada cosa lleva una sola de: borde, sombra o fondo.
- Botones de 44 pt o más, con relleno o borde visible. Nunca «…» ni textos cortados: si no cabe, baja de renglón. Los
  placeholders caben completos.
- Lo que va en un mismo renglón (campo y botón, dos fechas) mide lo mismo: 50 de alto, columnas parejas.
- La barra de pestañas va pegada abajo, sin vidrio.

## Movimiento

Solo lo que responde a lo que hiciste (apretar un botón 120 ms, abrir una hoja 300 ms) y los ojos. Curva
cubic-bezier(.2, .8, .2, 1). Nada de entradas animadas por sección. Con «reducir movimiento» no se escala nada.

## Ambiente

Nada decorativo: ni retícula, ni degradados, ni vidrio.

## Reglas para Claude

Pegar o leer este bloque antes de tocar la interfaz:

<onix_aesthetics>
This is a LOCKED theme for an existing product. Do not vary fonts, palette or themes between tasks. Preserve existing patterns unless this block says otherwise.

PRODUCT
Ónix is a personal voice assistant: an iPhone web app (app_cel, React + Vite PWA) and the landing onixpin.com. Main audience: Mexican university students (classes, recordings, Canvas deadlines), then Claude users and programmers. All UI copy is Mexican Spanish, "tú", short, sentence case. Target feel: elegant, minimal, a little cute; never kawaii, never anime eyes, never "AI product".

SOURCE OF TRUTH
docs/DESIGN.md and app_cel/src/marca.css (the tokens live at the top of marca.css). Use only those tokens. Never write a raw hex, font or shadow inline. If you need a new token, propose it first and explain why.

SIGNATURE (spend boldness only here)
The Ónix mark: two round white dot eyes, and the gomita (slime) on the island. The eyes are the only element with personality motion and the brightest thing on screen (--ojo). Everything else stays quiet and consistent.

BEFORE WRITING UI CODE
State in at most 6 lines: the screen and its single primary action, the tokens and type roles you will use, the components you will touch, and how empty / loading / error states look. Then check that plan against the BANNED list. If any part looks like the default you would produce for any iOS app or any AI landing page, change it and say what you changed and why.

TYPOGRAPHY
IBM Plex only, self-hosted WOFF2, Latin subset.
- Text and controls: IBM Plex Sans 400/600.
- Big numbers (calories, kg, money): IBM Plex Sans Condensed 600, font-variant-numeric: tabular-nums. Size jumps are large (a number around 56-64px next to 15px text), contrast comes from size, not hairline weights.
- IBM Plex Mono: ONE role only, the Pin-style status line (time, recording length, "Escuchando"). Normal case.
- No all-caps labels, no letter-spaced eyebrows above sections, no labels that repeat the heading.

COLOR
Palette "Obsidiana": green-black and pale stone, quiet luxury, never #000 or #FFF on any surface or text. Almost no color: the muted cempasúchil (#D9A04A) only for the active-tab mark and the listening state; category tints (jade, brass, slate: Salud, Dinero y casa, Tu día a día) are very low-chroma, text only. The primary button is ink on stone, no color. Red (--chile) is only for destructive actions and errors. Gomita color options must never include the accent or the error red. No gradients on text or buttons. Dark mode is not an inversion: depth comes from lighter surfaces, not shadows.

SHAPE AND SURFACES
- Only tappable things get a container. Content goes in rows with hairline dividers, not cards. Never nest a container in a container.
- Radius by role (see DESIGN.md). Perfect circles only for the mic/record button and the eyes.
- Each element gets ONE of: border, shadow or tint. Never all three.
- No glassmorphism, no large backdrop-filter, no glow except the halo behind the eyes while listening.

CONTROLS
- Buttons must look like buttons: filled or clearly bordered, minimum 44x44 hit area, visible pressed state, visible focus ring.
- One primary (filled ink) button per screen. Secondary = surface fill with hairline. Destructive = red text.
- NEVER truncate: no text-overflow: ellipsis, no line-clamp, no "…" on buttons, chips, tabs or placeholders. Fields and buttons on one row share one height (50px). If text does not fit, wrap to two lines or reflow the grid. Test with the longest real Spanish strings.
- Labels are specific verbs: "Guardar comida", "Dividir gasto", "Empezar a grabar". Never "Enviar", "Continuar", "Saber más". No arrows appended to labels.
- Icons: one consistent set, one stroke weight. No emoji as icons or decoration.

MOTION
- Motion answers user actions or real state. No entrance animations on sections, no hover effects on cards, no scroll reveals.
- Allowed: eye states (idle blink, open wide on listening, scan while thinking, nod on success, gray sleeping eyes), recording waveform only while recording, 120ms press feedback, sheets 300ms.
- Easing: ease-out cubic-bezier(0.2, 0.8, 0.2, 1). Spring/bounce only for the eyes and gomita.
- Animate only transform and opacity. Pause ambient motion when document.hidden. Everything non-essential inside @media (prefers-reduced-motion: no-preference); with reduced motion, eye states switch instantly.
- Haptics via web-haptics only on: start/stop recording, save food, save a gym set. Respect the haptics toggle in Ajustes.

ATMOSPHERE
Nothing decorative: no dot grid, no gradients, no glass.

COPY
Write like a person, not a product. No "Desbloquea", "Potencia", "Impulsa", "Descubre", no invented numbers, no em dashes, no exclamation-heavy cheerfulness. Errors say what happened and what to do, without apologizing. The same verb runs through a flow ("Guardar" → "Guardado").

BANNED
Purple, violet, lilac or indigo anywhere, with one exception decided by Alex (13-nov-2026): the gomita keeps its lilac default and its own color options, in the app and wherever the landing shows it. Pure #000/#FFF. Inter, Roboto, Arial, Space Grotesk, Satoshi, Outfit, Plus Jakarta, Poppins, Montserrat, serif display faces. Cream #F4F1EA with terracotta #D97757. Near-black with acid green or vermilion. Identical card grids, three-card rows, icon-in-colored-circle tiles, one radius for everything, the same soft shadow everywhere. Big number + small label + gradient hero treatment. Emoji. Fake phone frames on the landing (use real screenshots).

DONE MEANS
Screenshots at 390x844 in light and dark, with the longest Spanish strings and with reduced motion on. Critique each screenshot against this block ("what still looks generic?"), fix, repeat up to 3 rounds. Brand test: hide the eyes and the name; if the screen could belong to any iOS app, it is not done.
</onix_aesthetics>

