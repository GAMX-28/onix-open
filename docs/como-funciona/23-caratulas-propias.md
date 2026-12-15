# Las carátulas propias del Pin

La pantalla de inicio son los ojos, de fábrica con la hora arriba y el clima abajo (con Tu carátula, lo que escojas y un aro opcional). Girando la perilla pasas por el carrusel: primero las carátulas que manda Ónix, en el orden de la app, y al final las cuatro propias del Pin (`NATIVAS = 4`). Un clic entra; mantener sale y te regresa a la carátula de donde entraste (`app_origen`), no a los ojos. En la 0.9.0 se quitaron los juegos: ya no existe `include/juegos.h`.

|: 27 23 50
| Carátula | De dónde sale | Al darle clic |
| Timer (si corre uno), Grabación, Música | Ónix, solo mientras aplican | Música: siguiente, anterior, pausa y volumen de la PC (cada paso es 2%; girando rápido, de 3 en 3) |
| Hora, Clima, Agenda, Entregas, Notificaciones | Ónix, las que escogiste en la app | La lista completa; clic en un renglón enseña su detalle y al cerrarlo regresas a la lista, en el mismo renglón |
| Walkie | Ónix (el conmutador de la nube) | Las notas de voz que no has oído y a quién hablarle |
| Uso de Claude, Monedas | Ónix | Sesión y semana con cuándo vuelven a cero; cuánto vale cada moneda que escogiste |
| Correo, Pendientes, Acciones | Ónix, apagadas de fábrica | Sin leer y de quién; recordatorios que vienen; precio y cambio del día |
| Timer | Pin (`app_timer`) | Giras los minutos (pasos de 1 a 120, `TIMER_PASOS`), clic, giras los segundos de 5 en 5, clic y arranca |
| Alarma | Pin (`app_alarma`) | Giras la hora, clic, giras los minutos de 5 en 5, clic y queda |
| Timers y alarmas | Pin y Ónix (`avisos`) | Los que tienes puestos; un clic pide otro para cancelar («Clic otra vez para cancelar») |
| Configuración | Pin (`app_config`) | Las 22 filas de abajo |

[[esferas imagenes/pin | 5 | nativa_timer_corre: Timer, con uno corriendo ; nativa_alarma_puesta: Alarma, con una puesta ; nativa_avisos_dos: Timers y alarmas ; nativa_config: Configuración ; app_timer: Poner un timer ; app_alarma: Poner una alarma ; app_cancelar: Cancelar pide otro clic ; config_valor: El valor abajo del nombre ; config_ojos: Escoger los ojos ; reinicio: Reiniciar]]

^ Renders del firmware 0.9.0 en un simulador de la pantalla de 240 × 240.

## Cómo está hecho

- `AppModo` dice en qué carátula estás por dentro: `APP_NADA`, `APP_LISTA`, `APP_TIMER`, `APP_ALARMA` o `APP_CONFIG`.
- `abrir_app()`, `clic_app()`, `salir_app()` y `paso_corona()` reparten el clic y el giro a la que toca. Sin tocarla 30 s, se sale sola.
- `dibujar_nativa()` pinta la carátula por fuera: su nombre en `LT_TITULO_B` y, si hay algo corriendo, el dato vivo arriba en Plex Mono. Para Timer es lo que le queda, para Alarma la hora de la que sigue y para Timers y alarmas cuántos hay («Nada puesto», «1 puesto», «2 puestos»).
- Las listas de Ónix llegan por `/pin/app` y se guardan en `cache_apps`: la segunda vez salen al instante y se actualizan por detrás. Las de cancelar siempre se piden frescas, para que no salga un timer que ya sonó.
- **Las listas se abren con un clic** (0.7.9, 0.8.0 y 0.9.2). En las carátulas que tienen una lista detrás (`carat_con_lista()`: tareas, agenda, pendientes y entregas) girar pasa a la siguiente carátula, como en las demás; un clic abre la lista, la perilla la recorre y al pasar del último renglón sigues a la carátula que sigue. Hasta la 0.9.1 girar entraba a la lista y había que recorrerla completa para llegar a la de al lado. Al elegir un renglón, Ónix enseña su detalle y el Pin guarda de dónde venías (`regresar_lista`, `regresar_idx`, 3 minutos) para regresarte a ese renglón al cerrarlo.
- Timer y Alarma no hablan con Claude: el Pin manda `{"tipo": "timer", "min": 1, "seg": 30}` o `{"tipo": "alarma_nueva", "h": 7, "m": 0}` y el puente lo vuelve una orden que Ónix resuelve con sus patrones locales.
- Elegir un renglón manda `{"tipo": "elegir", "app", "i"}`; cerrar una pantalla manda `{"tipo": "cerrar", "id"}` y, si era el timer o la alarma que suena, Ónix la apaga.
- Poner la hora o el tiempo usa `numeros_campos()`: los dos campos con los números grandes, el que estás moviendo claro y con una rayita abajo, y el otro apagado. Sin parpadeos.

## Configuración, fila por fila

Es una lista de filas (`FilaConfig` en `include/configuracion.h`). Lo que cambias aquí se guarda en el Pin y le gana a lo que diga Ónix en Ajustes. Girar recorre la lista o cambia el valor que estás editando; un clic prende, apaga o entra a editar, y otro clic guarda.

|: 30 70
| Fila | Qué hace |
| Salir | Regresa al carrusel |
| Ojos, Color de los ojos | Cinco formas y seis colores; girando ves cómo quedan, en grande |
| Brillo | De 1 a 10; se ve al instante |
| Manos libres | Oír todo el tiempo y contestar a «Ónix» sin apretar nada |
| Respuestas en pantalla | Vive en Ónix: el Pin le avisa con un evento `config` |
| Hora, Clima, Modo noche | Qué va arriba y abajo de los ojos, y si baja el brillo de noche |
| Volver a los ojos | 5, 10, 30, 60 o 300 s (`VOLVER_OPC`) |
| Dormir | 1, 5 o 10 minutos, o nunca (`DORMIR_OPC`) |
| Voltear pantalla, Invertir perilla | Para como quedó armado el Pin |
| Centrar pantalla | Corre la imagen hasta 12 px de lado y de arriba abajo, con un aro y una cruz de guía |
| Switch de mute | Normal, al revés o sin switch |
| Wi-Fi, IP | Solo se ven: la señal en dBm y la dirección del Pin |
| Conectado a | Con qué compu habla, o «tu nube» por el túnel; «nadie» si lleva un minuto sin contestar |
| Batería | El porcentaje, o «sin medidor» |
| Nube | El túnel a tu nube: sí, no, conectada, sin conectar o no incluida |
| Conectar a otro Wi-Fi, Reiniciar el Pin | Piden un segundo clic en 4 s para confirmar |
