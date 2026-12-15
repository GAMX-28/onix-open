# Lo que falta en la experiencia (nov 2026)

Lo que la auditoría ([auditoria.md](auditoria.md)) encontró y no se arregló porque necesita una decisión o cambios en el
servidor. En orden de prioridad; cada uno con una línea de por qué.

1. **Que la app siga el tamaño de letra del iPhone.** Hoy todo está en px fijos: si tu mamá tiene la letra grande en el
   iPhone, Ónix se ve igual de chico. Es lo que más ayuda a adultos mayores; es pasar las medidas a `rem` sobre
   `-apple-system-body` y revisar pantalla por pantalla (decisión de diseño, toca todo el CSS).
2. **Deshacer al quitar un recordatorio o alarma en Inicio.** Hoy se borra en el momento; para Deshacer el servidor
   tiene que poder recrearlo idéntico (misma repetición) o borrar con unos segundos de gracia (backend).
3. **Qué ve un cliente en el cuadro «PC · Pin · Nube» de Inicio.** «Nube en espera» no le dice nada a quien no sabe
   qué es; propuesta: solo mostrarlo cuando algo falla y con qué hacer («Tu PC está apagada: préndela») (decisión).
4. **Botones de sugerencia que vengan del servidor.** Los de ahora están en la app y adivinan el tema con palabras; Ónix
   sabe de qué se habló y podría mandar 2–4 «qué sigue» reales con cada respuesta (backend: un campo `sugerencias`).
5. **Dictar sin teclado.** Hoy dictar depende del micrófono del teclado de iOS; un botón de voz propio en el chat
   (mantener para hablar, como WhatsApp) es lo natural para quien no escribe rápido (backend de transcripción + permiso).
6. **Cuáles atajos van en Inicio.** Son 10 en una fila que se desliza y solo se ven 4½; para un cliente conviene
   4–6 fijos según su plan y «Más» para el resto (decisión).
7. **Probarlo con personas reales.** La auditoría automática no ve si la bienvenida se entiende; 20 minutos viendo a la
   hermana y a la mamá usar la app sin ayuda (tareas: poner un recordatorio, apuntar un gasto, encontrar el Pin) dicen
   más que cualquier regla (decisión/tiempo).
8. **Aviso de abajo en vez de arriba.** El aviso con Deshacer sale arriba y tapa «Atrás» unos segundos; abajo, encima
   de la barra, queda al alcance del pulgar (decisión: DISENO.md lo pone arriba).
9. **Marcas de tiempo de la transcripción más grandes.** «0:56» mide 46×22; tocar toda la línea para saltar a ese
   momento sería más fácil (cambio de interacción en el reproductor).
10. **Etiquetas de VoiceOver en íconos de otras pantallas.** axe no encontró botones sin nombre en lo recorrido, pero
    faltó entrar a todas las secciones de Tu vida, Proyectos y Tu PC con VoiceOver real en un iPhone (prueba manual).
