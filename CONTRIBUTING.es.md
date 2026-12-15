*[English](CONTRIBUTING.md)*

# Cómo contribuir

Gracias por querer meterle mano a Ónix. Aquí va cómo armar tu entorno, correr las pruebas y cómo se escribe el código en este repo, para que tu cambio entre sin vueltas.

## Antes de empezar

- Para algo grande (una pantalla nueva, un módulo, cambiar cómo se habla con la nube), abre primero un issue y cuenta qué quieres hacer. Lo chico y claro, mándalo directo.
- Arregla dentro de la arquitectura que ya existe. Nada de reescribir por gusto.
- Si algo «no funciona», primero lee `onix.log`: muchas veces no es el código.
- Revisa [docs/FALLAS_Y_ARREGLOS.md](docs/FALLAS_Y_ARREGLOS.md) antes de arreglar algo: puede que ya haya pasado.

## Tu entorno

Instala Ónix como dice la [guía 1](docs/guias/1-compu.md). Luego agrega pytest al entorno de Ónix y prende el hook que revisa que no se cuele ninguna llave en tus commits.

En la Mac o Linux:

```bash
cd ~/dev/onix
.venv/bin/python -m pip install pytest
git config core.hooksPath herramientas/git-hooks
```

En Windows:

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -m pip install pytest
git config core.hooksPath herramientas/git-hooks
```

El hook corre `herramientas/buscar_secretos.py --staged` antes de cada commit. Nunca imprime el valor, solo el archivo y la línea. Si marca algo que es de prueba, pon `secreto-ok` en esa misma línea.

## Pruebas

```bash
cd ~/dev/onix
.venv/bin/python -m pytest -q -p no:cacheprovider tests
```

```powershell
cd C:\dev\onix
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests
```

Lo que hay que saber:

- **Las pruebas no tocan tus datos.** `tests/conftest.py` pone `ONIX_DATOS_PRUEBAS` en una carpeta temporal antes de importar nada, así que `config.json`, `onix.log` y lo demás de tu Ónix de verdad no se tocan. No quites eso.
- **Hay unas cuantas fallas del entorno** (pruebas que necesitan red privada, root o un portal). Corre la suite antes y después de tu cambio y compara: tu cambio no debe agregar ninguna. Si una prueba falla en la suite completa pero pasa sola, es de orden y no es tuya.
- **Nunca `pkill -f pytest`**: te mata la terminal. Si algo se colgó, busca su PID y mátalo a él.
- **Nunca dos pytest a la vez.**
- **Todo bug que arregles lleva su prueba** en `tests/`, una que falle sin el arreglo y pase con él.
- **Un archivo por falla o tema**, con un nombre que se lea como frase de lo que protege: `test_la_lluvia_que_ya_paso_no_cuenta.py`. Arriba, un docstring con el caso real.
- **Datos armados en la prueba**: nunca la red real ni la config de nadie. Sincroniza con eventos o barreras, no con `sleep`.
- **Lo visual se revisa viéndolo**: una captura o un render, y la miras antes de mandar el cambio.

## Cómo se escribe el código

### Nombres

- En español, como se dice en México: `hacer_accion`, `buscar_ciudad`, `volver_a_tu_ventana`, `MAX_PASOS`.
- Sin acentos ni ñ en identificadores ni en nombres de archivo: `pestanas.py`, `tamano`, `caratula`.
- Un módulo por tema, de una palabra, en `nucleo/`: `clima.py`, `pantalla.py`, `mac.py`.
- Módulos propios importados con alias de 1 a 3 mayúsculas: `from nucleo import clima as CL`.
- Constantes en MAYÚSCULAS arriba del módulo; lo privado con guion bajo: `_cache`, `_variantes`.
- Llaves de `config.json` en español, en snake_case y que digan qué hacen: `pasos_compu`, `avisar_al_cel_si_no_estoy_min`.

### Comentarios

- Todo en español.
- El comentario dice por qué, no qué: el caso real que lo causó y qué se intentó antes.
- Si cambias una decisión, deja la fecha y lo de antes.
- Una constante lleva su razón a la derecha: `MAX_PASOS = 150  # una PCB completa son más de 100 pasos; con 60 se cortaba`.
- Un docstring corto arriba de cada módulo y de cada función que no sea obvia: qué regresa y cuándo.

### Estructura

- La lógica en `nucleo/<tema>.py`, la app de escritorio en `app.py`, la isla en `ui/`, el cel en `app_cel/`, la nube en `nube/`.
- Una función hace una cosa; si crece, sácale ayudantes privados en el mismo módulo.
- Imports pesados o de una sola plataforma, dentro de la función que los usa.
- Todo lo de Windows tiene su camino en la Mac (`sys.platform == "darwin"`) y al revés.
- Nada de Qt fuera del hilo de Qt; red, disco y subprocesos nunca en el hilo de la ventana (traban la isla).
- Líneas de hasta unas 120 columnas. Sin type hints. f-strings, nunca `.format`. Dinero con `Decimal`, nunca float.
- Lo que Ónix puede hacer sin Claude (abrir apps, Canvas, el portapapeles) va directo, sin gastar nada.

### Errores y logs

- `log = logging.getLogger("onix")` y mensajes en español con el área al inicio: `log.warning("Pin: no pude preparar la voz: %s", e)`.
- `info` para lo que pasó, `warning` para lo que falló y se recupera, `exception` solo cuando el traceback sirve.
- Un error nunca tumba a Ónix: al log y una respuesta clara. Nada de `except: pass` mudo en lo importante.
- En lo que mueve dinero, ante la duda no se hace nada.
- Nunca claves, tokens ni contraseñas en el log ni en git. Una contraseña nueva va al Llavero de la Mac o al Administrador de credenciales de Windows, como la de Gmail.
- Reintentos con espera; nunca un bucle que llene el log o castigue una API.

### Textos que ve la persona

- Español de México, de tú, corto y sin tecnicismos: nada de rutas, comandos ni nombres internos.
- Lo que Ónix dice en voz alta: una frase, lo importante primero.
- **En los textos de la interfaz (la isla, la app, la página, los correos), Ónix nunca habla en primera persona**: «Ónix te avisa», no «te aviso».
- **Nunca se corta un texto con «…»**: ni ellipsis ni line-clamp. Si no cabe, baja de renglón o se pagina.
- Sin emojis. Comillas latinas «». Nada que suene a anuncio o a IA.
- Di la verdad: nunca «listo» si no quedó.

### Diseño

Antes de tocar cualquier pantalla de `app_cel/` lee [docs/DESIGN.md](docs/DESIGN.md) completo, incluido el bloque `<onix_aesthetics>` del final.

- **Solo IBM Plex**: Sans para todo, Sans Condensed para los números grandes y Mono únicamente para la línea de estado.
- **Paleta Obsidiana**: los colores y la letra salen de los tokens de `app_cel/src/marca.css`. Nunca un hex suelto.
- **Nada morado**, salvo la gomita.
- Nada decorativo: sin degradados, sin vidrio, sin tarjetas iguales en fila.
- Botones de 44 pt o más, que se vean como botones. Lo que va en un mismo renglón mide lo mismo.

## Fallas

Cada falla nueva que encuentres y arregles va en [docs/FALLAS_Y_ARREGLOS.md](docs/FALLAS_Y_ARREGLOS.md), en su sección, con el estilo de las que ya están: un título con las palabras de quien la vio, y abajo **Causa**, **Arreglo (versión)** y qué hacer si le pasa a alguien.

## Commits y pull requests

- **Chicos y en español**, uno por cambio que se entienda solo, con las pruebas en verde.
- **El título dice lo que cambia para la persona**, no lo técnico: `6.16: un «sí» o un «no» ya no desaparece del chat`. Sin versión, el área primero: `Pin: ...`, `Nube: ...`, `Fallas: ...`.
- **Abajo, en viñetas**, el detalle y con qué prueba queda cubierto.
- **Si cambia lo que hace Ónix**, sube `VERSION` en `app.py` (6.15 → 6.16) en el mismo commit. Si cambia el firmware, sube `VERSION_PIN` en `pin/firmware/src/main.cpp`.
- **Agrega solo tus archivos** con `git add <rutas>`. Nunca `git add -A` ni `git add .`: en una carpeta de Ónix andando hay `config.json`, respaldos y archivos de la Mac sueltos.
- Nada de force-push ni de reescribir historia ya publicada.

Para mandar tu cambio: haz un fork, una rama con tu cambio y abre un pull request contra `main`. Cuenta qué cambia para quien usa Ónix, cómo lo probaste y qué no pudiste probar.

## Lo que nunca va en un commit

`config.json`, `contactos.json`, `nube_conexion.json`, `.env`, `*.key`, `*.pem`, `pin/firmware/include/config_local.h` y `pin/firmware/include/llave_firma.h`. Tampoco datos personales (nombres reales, correos, teléfonos, IPs, direcciones de servidores) en código, pruebas, docs ni commits. Más en [SECURITY.es.md](SECURITY.es.md).
