# Estilo de código de Ónix

Cómo está escrito el código de este repo, para que lo que agregues se vea igual. El modo «programar» de Ónix también
lee este archivo para escribir con el mismo estilo.

## Antes de tocar nada

- Lee la bitácora de fallas (`docs/FALLAS_Y_ARREGLOS.md`) y la parte de [cómo funciona](como-funciona/) que vas a tocar.
- No asumas: compruébalo en el código, en git o en los logs, y di qué no pudiste verificar.
- Si algo «no funciona», primero lee el log; no des por hecho que es el código.
- Arregla dentro de la arquitectura que ya existe, nada de reescribir por gusto.

## Nombres

- En español, como se dice en México: `hacer_accion`, `buscar_ciudad`, `volver_a_tu_ventana`, `MAX_PASOS`.
- Sin acentos ni ñ en identificadores y archivos de código: `pestanas.py`, `tamano`, `caratula`.
- Módulos de una palabra con su tema: `clima.py`, `pantalla.py`, `mac.py`, `alarmas.py`.
- Alias de 1 a 3 mayúsculas al importar módulos propios: `from nucleo import clima as CL`, `pantalla as PA`.
- Constantes en MAYÚSCULAS arriba del módulo; lo privado con guion bajo: `_cache`, `_get`, `_variantes`.
- Llaves de config en español y snake_case, que digan qué hacen: `modelo_proyectos`, `avisar_al_cel_si_no_estoy_min`.
- Pruebas que se leen como frase de lo que debe pasar: `test_la_lluvia_que_ya_paso_no_cuenta`.

## Comentarios y docstrings

- Todo en español.
- El comentario dice por qué, no qué: el caso real que lo causó y qué se intentó antes.
- Si cambias una decisión, deja la fecha y lo de antes: `# Sonnet medio (nov 2026; antes Opus alto)`.
- Constante con su razón a la derecha: `MAX_PASOS = 150  # una PCB completa son más de 100 pasos`.
- Docstring corto arriba de cada módulo y de cada función que no sea obvia: qué regresa y cuándo.
- Firmware: arriba del archivo, cómo lo vive la persona, contra qué protege y desde qué versión (`v0.6:`).

## Estructura

- La lógica en `nucleo/<tema>.py`, la app en `app.py`, la isla en `ui/`, el cel en `app_cel/`, la nube en `nube/`,
  el Pin en `pin/`.
- Una función hace una cosa; si crece, sácale ayudantes `_privados` en el mismo módulo.
- Imports pesados o de una sola plataforma, dentro de la función que los usa, para arrancar rápido y no tronar en la
  otra compu.
- Todo lo de Windows tiene su camino en la Mac (`sys.platform == "darwin"`) y al revés.
- Nada de Qt fuera del hilo de Qt; red, disco y subprocess nunca en el hilo de la ventana (traban la isla).
- Líneas de hasta ~120 columnas, sin type hints (así viene el código), f-strings y nunca `.format`.
- Dinero con `Decimal`, nunca float.
- Lo que Ónix puede hacer sin Claude (abrir apps, Canvas, portapapeles) va directo, sin gastar créditos.

## Errores y logs

- `log = logging.getLogger("onix")` y mensajes en español con el área al inicio:
  `log.warning("Pin: no pude preparar la voz: %s", e)`.
- `info` para lo que pasó, `warning` para lo que falló y se recupera, `exception` solo cuando el traceback sirve.
- Un error nunca tumba a Ónix: `except Exception as e`, al log y una respuesta clara; nada de `except: pass` mudo.
- Nunca claves, tokens ni contraseñas en el log, en `config.json` o en git: van al Llavero o al Administrador de
  credenciales.
- Reintentos con espera; nunca un bucle que llene el log o castigue una API.
- Un archivo inválido del usuario responde con un mensaje claro, nunca con un 500.

## Textos al usuario

- Español de México, de tú, corto y sin tecnicismos: nada de rutas, comandos ni nombres internos.
- Lo que Ónix dice en voz alta: una frase, lo importante primero; lo demás queda escrito.
- En la página, la app y los correos, Ónix no habla en primera persona («Ónix te avisa», no «te aviso»).
- Avisa cuando algo ya quedó y di la verdad si falló: nunca «listo» si no está.
- Nunca cortes un texto: sin «…» ni line-clamp; que haga salto de línea.
- Sin emojis; varias cosas van en viñetas. Comillas latinas «» en textos, pruebas y commits.

## Pruebas

- Cada falla lleva su prueba: primero la que reproduce el caso y falla, luego el arreglo.
- Un archivo por falla o tema, con el nombre de lo que protege: `tests/test_si_no_desaparece.py`.
- Docstring arriba con el caso real: «Caso real: a las 8 decía "Lluvia 100%" y no llovía».
- Datos armados en la prueba; nunca la red real ni tu config (`ONIX_DATOS_PRUEBAS`).
- Sincroniza con eventos o barreras, no con `sleep`.
- La suite completa antes de cada commit que toque código: `python -m pytest -q -p no:cacheprovider tests`.
- Lo visual se revisa viéndolo: render o captura.

## Fallas

- Cada falla nueva va a `docs/FALLAS_Y_ARREGLOS.md`, en su sección.
- Formato: `### lo que vio la persona` y luego **Causa**, **Arreglo (versión)** y **Si le pasa a alguien más**.

## Commits

- Chicos, un tema por commit, en español y con las pruebas en verde.
- Título con la versión y lo que nota la persona: `5.78: un «sí» o un «no» ya no desaparece del chat`.
- Cuerpo en viñetas con qué cambia para la persona y con qué prueba queda cubierto.
- Nunca force-push ni reescribir la historia publicada.

## Versiones

- Ónix: `VERSION` en `app.py`, sube 0.01 por cada cambio que se nota (`5.77` → `5.78`).
- Pin: `VERSION_PIN` en `pin/firmware/src/main.cpp`, sube en cada cambio de firmware.

## UI y diseño

- Antes de tocar `app_cel/` o las páginas de `nube/web/`, lee `docs/DESIGN.md`.
- IBM Plex, paleta Obsidiana y los tokens de `app_cel/src/marca.css`; nunca un hex suelto.
- Nada de morado, salvo la gomita.
- Nada de degradados de adorno, tarjetas iguales, mayúsculas espaciadas ni íconos de relleno.
- Todo se lee completo y los cuadros miden lo mismo. El logo son los dos ojos blancos.

## Qué evitar

- Abrir pestañas o ventanas que nadie pidió.
- Gastar Claude en lo que se puede hacer sin él.
- Inventar datos legales, fiscales o de hardware; lo dudoso se marca como pendiente.
- Datos personales (correos, teléfonos, domicilios) en código, páginas o commits.
