# Auditoría de UX de la app (nov 2026)

Cómo se hizo: `app_cel/falso.py` con datos falsos, recorrido automático con Playwright por **69 pantallas** (bienvenida,
las 5 pestañas, cada fila de Inicio, Grabaciones y Ajustes, Tu vida › Conóceme y Súper, los 10 atajos redondos de Inicio y
el chat con una respuesta). En cada pantalla: captura, **axe-core 4.10.2** (reglas WCAG 2.0/2.1/2.2 A y AA) y medida de
todo lo que se toca. Viewports: iPhone 390×844 en claro y oscuro, y 375×667 con texto al 130 %.
Lo que no se arregló: [que_falta.md](que_falta.md).

## Resultado de axe

| Recorrido | Antes | Después |
|---|---|---|
| Claro 390×844 (69–70 pantallas; después incluye Tu Pulso) | **978 fallas** (902 contraste, 69 zoom bloqueado, 3 campos sin etiqueta, 2 ARIA no permitido, 1 ARIA prohibido, 1 tamaño de toque) | **0** |
| Oscuro 390×844 (32–33 pantallas) | **36 fallas** (33 zoom bloqueado, 2 ARIA no permitido, 1 ARIA prohibido) | **0** |
| 7 pantallas clave (Inicio, Ónix vacío y con respuesta, Ajustes, Grabaciones, Súper, Súper tras quitar) | claro 69, 375×667 con texto 130 % 50 | **0** en claro, oscuro y 130 % |

En medio salieron 3 fallas nuevas que también se arreglaron: el «Deshacer» del aviso a 1.2:1 en oscuro, el grupo de
versiones con `role=tablist` sin pestañas y el rojo de «vence» que otra hoja de estilos le ganaba.

Objetivos de menos de 44 pt que quedan medidos por su dibujo: «Ver todo/todas» (33 de alto, área real 45 con el
pseudo‑elemento), chips y «Quitar/Editar» (36 de alto, área real 44–46), marcas de tiempo de la transcripción (46×22)
y días del calendario (40×44).

## Problemas encontrados

Severidad: **alta** = alguien no técnico se atora o no puede usarlo (o VoiceOver/zoom no sirven); **media** = cuesta trabajo o confunde; **baja** = detalle.

| Pantalla | Problema | Sev. | Arreglo |
|---|---|---|---|
| Ónix (chat vacío) | Todo dependía de escribir: «¿Qué hacemos?» y una caja de texto, sin un solo botón. | Alta | 7 botones de inicio (Mi día, ¿Qué tengo pendiente?, Recuérdame…, Ponme una alarma…, Apunta un gasto…, ¿Me alcanza?…, Que me conozcas). Los que llevan «…» dejan el principio escrito para completar; los demás mandan directo. Se ordenan por lo que más usa esa persona. **Arreglado** |
| Ónix (después de responder) | Tras cada respuesta no había qué tocar para seguir. | Media | Botones «qué sigue» según el tema (recordatorio → Cámbiale la hora…; gasto → ¿Cuánto llevo este mes?; súper → Ver la lista; clase → Hazme un repaso) más Explícame más / Más corto / Mándaselo a…. **Arreglado** |
| Todas (modo claro) | Texto gris secundario (subtítulos de filas, fechas, «Tu PC está prendida…») a **3.1–3.3:1**; WCAG pide 4.5:1. 902 nodos en 65 pantallas. | Alta | `--tinta-3` de iOS de 58 % a 74 % de opacidad (4.7–5.0:1). En oscuro ya pasaba. **Arreglado** |
| Todas | Zoom con los dedos bloqueado (`maximum-scale=1, user-scalable=no`). | Alta | Se quitó del viewport; los campos que medían 15 px pasan a 16 px para que iOS no acerque solo al escribir. **Arreglado** |
| Todas | Lo que se toca era chico: chips de 30–32 pt, «Quitar»/«Editar» de 30 pt, tache de Tu vida 36 pt, tache de avisos 30 pt, «Ver todo» 33 pt (HIG pide 44). | Alta | Chips y botones chicos a 36 pt visibles con área invisible de 44 (pseudo‑elemento), taches a 44×44, «Ver todo» con área de 45. El diseño de líneas no cambia. **Arreglado** |
| Pantallas apiladas (detalle encima de lista) | VoiceOver leía y podía activar la pantalla de abajo (tapada) porque seguía en el árbol de accesibilidad. | Alta | La pantalla tapada queda `inert` mientras haya otra encima (se recalcula al entrar y al terminar de salir). **Arreglado** |
| Tu vida › Súper y Conóceme | «Quitar» borraba sin forma de regresar. | Media | Aviso «Quité croquetas del gato · **Deshacer**» (6 s) que lo vuelve a poner. **Arreglado** |
| Inicio › Lo que viene | «Quitar» un recordatorio tampoco tiene Deshacer. | Media | Necesita que el servidor pueda recrearlo igual (id, repetición). **Pendiente** → que_falta |
| Grabaciones (sin grabaciones) | Estado vacío solo con texto. | Media | Texto que explica qué sale + botón «Subir una grabación». **Arreglado** |
| Tu vida › Dinero (sin gastos) | Estado vacío solo con texto. | Media | Botón «Apuntar un gasto» que abre a Ónix con opciones para escoger. **Arreglado** |
| Ajustes › Instrucciones | El subtítulo le decía «Tailscale» a clientes. | Media | Para clientes: «la app, tus alarmas y tu compu». **Arreglado** |
| Ajustes › Tu cuenta de Claude | «token» / «API». | Media | «El código de tu Claude Pro o Max (o una llave de la API)». **Arreglado** |
| Ajustes | «Módulos» no dice nada a quien no programa. | Media | «Qué puede hacer» (fila y título). **Arreglado** |
| Ajustes › Resúmenes del día, Tú y tu asistente, Alarmas | Campos de hora, ciudad y textos sin etiqueta: VoiceOver decía solo «campo de texto». | Media | `aria-label` en cada uno. **Arreglado** |
| Proyecto › Versiones | Chips con `role=tab` y `aria-pressed` (combinación inválida). | Media | Grupo de botones con `aria-pressed`. **Arreglado** |
| Pin | La señal del Pin (rayitas) tenía etiqueta en un `span` sin rol. | Baja | `role="img"`. **Arreglado** |
| Ajustes › Cerrar sesión, Regresar ajustes, Tu vida (vence) | Rojo de peligro a 3.5–3.7:1 en claro. | Media | Rojo #D70015 en claro (5.2:1); en oscuro se queda el de antes. **Arreglado** |
| Aviso con Deshacer (oscuro) | El botón nuevo tomaba el color del botón y no del aviso (1.2:1). | Media | Hereda el color del aviso. **Arreglado** |
| Todas | Anillo de foco solo en algunos botones (teclado o Switch Control). | Baja | Anillo lila de 2 px en botones y enlaces (no en campos de texto). **Arreglado** |
| Navegación | «Atrás» siempre visible y gesto de deslizar desde el borde. | — | Ya existía en todas las pantallas empujadas; el botón tiene 44 de alto y ahora mínimo 44 de ancho. **Bien** |
| Confirmaciones | Lo irreversible (cerrar sesión, bajar riesgo en GAMZ) usa hoja con un botón claro y «Cancelar»; no hay `confirm()` del navegador. | — | **Bien** |
| Inicio | Fila de 10 atajos redondos con scroll horizontal: se ven 4½. El corte invita a deslizar, pero los de la derecha casi no se descubren. | Baja | **Pendiente** (decidir cuáles van) → que_falta |
| Inicio | «PC en línea · Pin con tu PC · Nube en espera»: estado técnico para un cliente. | Media | **Pendiente** (decidir qué ve un cliente) → que_falta |
| Grabación › detalle | Marcas de tiempo (0:56) de 46×22 dentro de la transcripción. | Baja | Excepción de texto en línea de WCAG; **Pendiente** → que_falta |
| Todas (texto grande) | La app usa tamaños fijos en px: no sigue el tamaño de letra del iPhone (Ajustes › Pantalla › Tamaño del texto). | Alta | **Pendiente** (cambio de diseño amplio) → que_falta |
| Súper (aviso arriba) | El aviso sale arriba y tapa «Atrás» unos segundos. | Baja | **Pendiente** (DISENO.md lo pone arriba) → que_falta |

## Notas del recorrido

- El recorredor no entró a todas las secciones de Tu vida (las celdas se esconden al regresar); Súper y Dinero se
  revisaron aparte.
- El 130 % se simuló con `zoom` de CSS; tapa la barra de pestañas en 375×667, cosa que no pasa en el iPhone (ahí la app
  ni siquiera crece, ver arriba).
- axe marcaba `target-size` en el «Atrás» de la pantalla de abajo (tapada); con `inert` ya no cuenta.
