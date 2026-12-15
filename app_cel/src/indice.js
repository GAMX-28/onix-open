// El índice de la app: cada pantalla, ajuste y atajo que existe, con su nombre, para qué sirve, dónde vive y las
// palabras con las que alguien lo buscaría. De aquí sale el buscador de la lupa (buscar.jsx), y una prueba revisa que
// toda pantalla de main.jsx y toda página de Ajustes tenga su renglón (tests/test_buscador_app.py): si agregas una
// pantalla, agrégala aquí también o la prueba falla. Sin JSX ni React para que la prueba lo pueda leer con node.
//
// Cada renglón:
//   id       único, para Recientes
//   t, s     lo que se lee en el resultado (el mismo nombre que en la pantalla)
//   donde    el camino de siempre («Inicio › Salud»), para que la próxima vez lo encuentres sin buscar
//   grupo    «pantallas» o «ajustes» (así salen agrupados)
//   ico      el nombre del ícono (Ico de ui.jsx o IcoV de vida.jsx)
//   claves   más palabras que lo encuentran (además de los sinónimos de abajo)
//   ir       a dónde lleva: { tab, pila } (las pantallas que se empujan, en orden), { tab, ancla } (una parte de
//            Inicio), { tab, buscar } (una fila suelta de Ajustes), o una acción: timer, pedir, nube, link, hoja,
//            bienvenida
//   si(c)    cuándo existe, con las mismas reglas que la pantalla: c = { cliente, conPin, tienePc, enTuRed, mod(k) }
//            (lo que es solo de la Ónix de Alex va con !c.cliente)

// «Wi-Fi» va con el guion que no se parte (\u2011) (si no, el renglón cortaba «Wi-» y «Fi»).
// Palabras que la gente usa para lo mismo. Basta con que lo que escribes empiece como una de ellas.
export const SINONIMOS = [
  ["alarma", "alarmas", "despertador", "despertar", "despiertame", "levantarme"],
  ["timer", "temporizador", "cronometro", "cuenta regresiva", "pomodoro", "minutos"],
  ["comida", "comer", "calorias", "kcal", "dieta", "proteina", "nutricion", "macros", "desayuno", "cena"],
  ["compu", "computadora", "pc", "laptop", "mac", "ordenador", "windows"],
  ["dinero", "gasto", "gastos", "presupuesto", "lana", "finanzas", "alcanza", "ahorro", "quincena"],
  ["nota", "notas", "apunte", "apuntes", "pendiente", "pendientes", "anotar"],
  ["recordatorio", "recordar", "recuerdame", "aviso", "avisos", "notificacion", "notificaciones", "alerta"],
  ["grabacion", "grabaciones", "grabar", "clase", "clases", "audio", "junta", "transcripcion"],
  ["walkie", "nota de voz", "notas de voz", "mensaje de voz", "radio", "amigos"],
  ["mensajes", "mensaje", "chat", "chats", "whatsapp", "escribirle", "escribirle a", "cifrado", "grupo", "grupos"],
  ["gym", "gimnasio", "ejercicio", "pesas", "entrenar", "rutina de gym"],
  ["medicina", "medicinas", "pastilla", "medicamento", "doctor", "cita", "citas", "dentista"],
  ["salud", "cuerpo", "bienestar"],
  ["super", "supermercado", "mandado", "despensa", "lista de compras", "quehaceres", "casa"],
  ["clima", "tiempo", "lluvia", "temperatura", "paraguas"],
  ["voz", "habla", "hablar", "voces", "acento"],
  ["escuchar", "escucha", "microfono", "oir"],
  ["seguridad", "face id", "contrasena", "sesion", "sesiones", "privacidad"],
  ["actualizar", "actualizacion", "version", "update"],
  ["wifi", "internet", "red"],
  ["cumpleanos", "cumple", "fechas", "aniversario"],
  ["viaje", "viajes", "vuelo", "vuelos", "maleta"],
  ["dividir", "cuentas", "splitwise", "deber", "me deben", "pagar entre"],
  ["habito", "habitos", "racha"],
  ["animo", "diario", "humor", "como me siento"],
  ["caratula", "caratulas", "carátulas", "pantalla del pin", "reloj del pin", "esfera"],
  ["spotify", "musica", "canciones", "playlist"],
  ["correo", "gmail", "mail", "email"],
  ["calendario", "calendar", "agenda", "eventos"],
  ["escuela", "canvas", "tareas del tec", "entregas", "tec", "materias"],
  ["contacto", "contactos", "whatsapp", "telefonos"],
  ["firma", "firmar", "pdf"],
  ["llamada", "llamadas", "llamar", "telefono", "marcar"],
  ["atajo", "siri", "boton de accion", "shortcut"],
  ["plantilla", "plantillas", "formato de notas"],
  ["proyecto", "proyectos", "video", "videos", "drive", "editar video"],
  ["suscriptores", "clientes", "ventas", "cobros"],
  ["nube", "servidor", "captcha", "iniciar sesion en la nube"],
  ["pin", "gafete", "broche", "aparato"],
  ["resumen", "resumenes", "mi dia", "manana", "buenos dias"],
  ["claude", "plan de claude", "uso", "limite", "tokens"],
  ["reflejo", "reflect", "resumen de uso", "wrapped", "tiempo de uso", "estadisticas", "tiempo en pantalla", "bienestar digital"],
  ["silencio", "horas de silencio", "no molestar", "descanso", "callar avisos", "dormir"],
  ["pausa", "recordatorio de pausa", "descansar", "enfoque", "concentrarme"],
  ["memoria", "olvidar", "borrar platica", "borrar chat"],
  ["perfil", "nombre", "ciudad", "quien soy", "conoceme"],
  ["reiniciar", "trabado", "no contesta", "se trabo"],
];

const INICIO = "Inicio";
const AJ = "Ajustes";
export const vida = (id, t) => ({ tab: "hoy", pila: [{ que: "vida" }, { que: "vida_sec", id, titulo: t, de: "Tu vida" }] });
const salud = (id, t) => ({ tab: "hoy", pila: [{ que: "salud", de: INICIO }, { que: "vida_sec", id, titulo: t, de: "Salud" }] });
const aj = (id, titulo) => ({ tab: "ajustes", pila: [{ que: "ajuste", id, titulo }] });
const siempre = () => true;
const dueno = (c) => !c.cliente;

export const INDICE = [
  // ---------------------------------------------------------------- las pestañas
  { id: "tab_inicio", t: "Inicio", s: "Cómo está todo, tus atajos y lo que viene hoy", donde: "Barra de abajo", grupo: "pantallas", ico: "hoy",
    claves: "principal pantalla de inicio hoy", ir: { tab: "hoy" } },
  { id: "tab_grabaciones", t: "Grabaciones", s: "Tus clases y juntas con resumen, transcripción y repaso", donde: "Barra de abajo", grupo: "pantallas",
    ico: "grab", claves: "biblioteca subir audio preguntar a tus clases", ir: { tab: "grabaciones" } },
  { id: "tab_pin", t: "Ónix Pin", s: "Cómo está tu Pin, Walkie, carátulas y Wi\u2011Fi", donde: "Barra de abajo", grupo: "pantallas", ico: "pin",
    claves: "pin", ir: { tab: "pin" }, si: (c) => c.conPin },
  { id: "tab_onix", t: "Hablar con Ónix", s: "La plática: escríbele, mándale fotos o archivos", donde: "Barra de abajo › Ónix", grupo: "pantallas",
    ico: "onix", claves: "chat platica preguntar escribir mensaje asistente", ir: { tab: "onix" } },
  { id: "tab_ajustes", t: "Ajustes", s: "Voz, avisos, cuentas, el Pin y tu PC", donde: "Barra de abajo", grupo: "pantallas", ico: "ajustes",
    claves: "configuracion opciones preferencias", ir: { tab: "ajustes" } },

  // ---------------------------------------------------------------- Inicio: atajos y lo que vive ahí
  { id: "timer", t: "Poner un timer", s: "De 1 minuto a 2 horas, con nombre si quieres", donde: "Inicio › Timer", grupo: "pantallas", ico: "timer",
    ir: { tab: "hoy", accion: "timer" } },
  { id: "alarmas", t: "Alarmas y timers", s: "Tus alarmas, cuándo suenan y dónde (Pin, cel o PC)", donde: "Inicio › Alarmas", grupo: "pantallas",
    ico: "alarma", ir: { tab: "hoy", pila: [{ que: "ajuste", id: "alarmas", titulo: "Alarmas y timers", de: INICIO }] } },
  { id: "mi_dia", t: "Mi día", s: "Ónix te cuenta tu día: agenda, pendientes y clima", donde: "Inicio › Mi día", grupo: "pantallas", ico: "dia",
    claves: "resumen del dia agenda de hoy", ir: { accion: "pedir", texto: "Dame el resumen del día" } },
  { id: "clima", t: "El clima de hoy", s: "Ónix te dice cómo va a estar el día", donde: "Inicio › Clima", grupo: "pantallas", ico: "clima",
    ir: { accion: "pedir", texto: "Cómo va a estar el clima hoy" } },
  { id: "salud", t: "Salud", s: "Comida y dieta, gym, medicinas, hábitos y ánimo", donde: "Inicio › Salud", grupo: "pantallas", ico: "salud",
    ir: { tab: "hoy", pila: [{ que: "salud", de: INICIO }] } },
  { id: "pc", t: "Tu PC", s: "Ves la pantalla de tu compu y la manejas desde el cel", donde: "Inicio › Tu PC", grupo: "pantallas", ico: "pc",
    claves: "escritorio pantalla control remoto ver mi compu", ir: { tab: "hoy", pila: [{ que: "pc", de: INICIO }] }, si: (c) => c.tienePc },
  { id: "nube_escritorio", t: "Tu nube", s: "El escritorio de tu nube: inicia sesión, resuelve un captcha o paga lo que Ónix dejó listo",
    donde: "Inicio › Tu nube", grupo: "pantallas", ico: "nube", claves: "escritorio de la nube tailscale pagar", ir: { accion: "nube" },
    si: (c) => c.enTuRed && !c.cliente },
  { id: "suscriptores", t: "Suscriptores", s: "Quién tiene Ónix, quién paga y quién espera", donde: "Inicio › Suscriptores", grupo: "pantallas",
    ico: "gente", ir: { tab: "hoy", pila: [{ que: "suscriptores", de: INICIO }] }, si: dueno },
  // Mensajes: chats cifrados con amigos y grupos (los grupos vivían en el Walkie). Le sale también a quien solo tiene su iPhone
  { id: "mensajes", t: "Mensajes", s: "Chats cifrados con tus amigos y tus grupos: texto y notas de voz", donde: "Inicio › Mensajes", grupo: "pantallas",
    ico: "onix", claves: "chat chats mensaje whatsapp grupo grupos cifrado escribirle a platicar amigos signal imessage dm no leidos",
    ir: { tab: "hoy", pila: [{ que: "mensajes" }] } },
  { id: "mensajes_nuevo", t: "Nuevo chat", s: "Escríbele a un amigo: lo que mandes va cifrado de extremo a extremo", donde: "Inicio › Mensajes › Nuevo", grupo: "pantallas",
    ico: "onix", claves: "chat mensaje whatsapp escribirle a mandar mensaje cifrado amigo agregar amigo", ir: { tab: "hoy", pila: [{ que: "mensajes", nuevo: "nuevo" }] } },
  { id: "mensajes_grupo", t: "Nuevo grupo", s: "Arma un grupo cifrado e invita con un código", donde: "Inicio › Mensajes › Nuevo › Nuevo grupo", grupo: "pantallas",
    ico: "gente", claves: "grupo grupos chat cifrado crear grupo whatsapp equipo", ir: { tab: "hoy", pila: [{ que: "mensajes", nuevo: "grupo" }] } },
  { id: "mensajes_unirme", t: "Unirme con código", s: "Entra a un grupo con el código o el QR que te pasaron", donde: "Inicio › Mensajes › Nuevo › Unirme con un código", grupo: "pantallas",
    ico: "gente", claves: "grupo grupos unirme codigo qr invitacion entrar chat cifrado", ir: { tab: "hoy", pila: [{ que: "mensajes", nuevo: "unirme" }] } },
  { id: "walkie", t: "Walkie", s: "Notas de voz de Pin a Pin con tus amigos", donde: "Inicio › Walkie, o Pin › Walkie", grupo: "pantallas",
    ico: "walkie", claves: "amigos radio pin", ir: { tab: "hoy", pila: [{ que: "walkie" }] }, si: (c) => c.conPin },
  { id: "proyectos", t: "Proyectos", s: "Videos de una carpeta de Drive o tuyos, y lo que quieres que haga con ellos", donde: "Inicio › Proyectos",
    grupo: "pantallas", ico: "clip", claves: "nuevo proyecto", ir: { tab: "hoy", pila: [{ que: "proyectos" }] }, si: (c) => c.tienePc },
  { id: "vida", t: "Tu vida", s: "Lo que Ónix sabe de ti: fechas, gym, comida, dinero, súper y más", donde: "Inicio › Tu vida › Ver todo",
    grupo: "pantallas", ico: "conoceme", ir: { tab: "hoy", pila: [{ que: "vida" }] } },
  { id: "lo_que_viene", t: "Lo que viene", s: "Los timers que corren y tus próximas alarmas", donde: "Inicio", grupo: "pantallas", ico: "timer",
    claves: "corriendo proximas", ir: { tab: "hoy", ancla: "viene" } },
  { id: "resumen_hoy", t: "Resumen de hoy", s: "Tus tarjetas de la mañana: pendientes, agenda, fechas y clima", donde: "Inicio", grupo: "pantallas",
    ico: "dia", claves: "pulso tarjetas", ir: { tab: "hoy", ancla: "resumen" } },
  // «Hoy le pediste» y «Tu plan de Claude» eran bloques de Inicio; desde dic 2026 viven adentro de Actividad y uso
  { id: "pediste", t: "Hoy le pediste", s: "Lo que le has pedido a Ónix, en Últimas órdenes", donde: "Inicio › Actividad y uso", grupo: "pantallas",
    ico: "onix", claves: "historial ordenes", ir: { tab: "hoy", pila: [{ que: "panel" }] } },
  { id: "plan_claude", t: "Tu plan de Claude", s: "Cuánto llevas de la sesión de 5 horas y de la semana", donde: "Inicio › Actividad y uso",
    grupo: "pantallas", ico: "grafica", ir: { tab: "hoy", pila: [{ que: "panel" }] } },
  { id: "panel", t: "Actividad y uso", s: "Lo que le has pedido, tu plan de Claude, por dónde y qué tan rápido contesta", donde: "Inicio, hasta abajo",
    grupo: "pantallas", ico: "grafica", claves: "analisis estadisticas graficas", ir: { tab: "hoy", pila: [{ que: "panel" }] } },
  { id: "reflejo", t: "Tu reflejo", s: "Qué le dejas a Ónix, cuándo y cómo se lo pides, por mes o hasta 12 meses", donde: "Inicio › Actividad y uso › Tu reflejo",
    grupo: "pantallas", ico: "grafica", claves: "reflect resumen de uso wrapped tiempo de uso estadisticas habitos racha hora pico cuatro d fluidez",
    ir: { tab: "hoy", pila: [{ que: "panel" }, { que: "reflejo" }] } },

  // ---------------------------------------------------------------- Tu vida
  { id: "v_notas", t: "Notas", s: "Lo que le pides que anote y tus recordatorios", donde: "Inicio › Notas", grupo: "pantallas", ico: "notas",
    ir: vida("notas", "Notas") },
  { id: "v_comida", t: "Comida", s: "Calorías, proteína y tu dieta; foto de tu comida", donde: "Inicio › Salud › Comida", grupo: "pantallas",
    ico: "comida", ir: salud("comida", "Comida") },
  { id: "v_gym", t: "Gym", s: "Tu rutina, cargas y series", donde: "Inicio › Salud › Gym", grupo: "pantallas", ico: "gym", ir: salud("gym", "Gym") },
  { id: "v_salud", t: "Medicinas y citas", s: "Avisos para tomarlas y tus citas con el doctor", donde: "Inicio › Salud › Medicinas y citas",
    grupo: "pantallas", ico: "salud", ir: salud("salud", "Medicinas y citas") },
  { id: "v_habitos", t: "Hábitos", s: "Por semana, sin culpa", donde: "Inicio › Salud › Hábitos", grupo: "pantallas", ico: "habitos",
    ir: salud("habitos", "Hábitos") },
  { id: "v_animo", t: "Ánimo y diario", s: "Cómo va tu día, en un toque", donde: "Inicio › Salud › Ánimo y diario", grupo: "pantallas", ico: "animo",
    ir: salud("animo", "Ánimo y diario") },
  { id: "v_dinero", t: "Dinero", s: "Cuánto te queda, gastos por categoría y presupuesto", donde: "Inicio › Tu vida › Dinero", grupo: "pantallas",
    ico: "dinero", ir: vida("dinero", "Dinero") },
  { id: "v_dividir", t: "Dividir gastos", s: "Con amigos, por link o QR", donde: "Inicio › Tu vida › Dividir gastos", grupo: "pantallas",
    ico: "dividir", ir: vida("dividir", "Dividir gastos") },
  { id: "v_vencimientos", t: "Vencimientos", s: "INE, licencia, pasaporte, suscripciones", donde: "Inicio › Tu vida › Vencimientos", grupo: "pantallas",
    ico: "vence", claves: "ine licencia pasaporte renovar", ir: vida("vencimientos", "Vencimientos") },
  { id: "v_super", t: "Súper y casa", s: "La lista del súper y los quehaceres", donde: "Inicio › Tu vida › Súper y casa", grupo: "pantallas",
    ico: "super", ir: vida("super", "Súper y casa") },
  { id: "v_fechas", t: "Fechas importantes", s: "Cumpleaños y fechas con aviso días antes", donde: "Inicio › Tu vida › Fechas", grupo: "pantallas",
    ico: "fechas", ir: vida("fechas", "Fechas importantes") },
  // los nombres de antes van en claves para que la lupa los siga encontrando (dic 2026)
  { id: "v_proyectos", t: "Personas y pendientes", s: "Quién está en qué y lo que quedó pendiente con cada quien",
    donde: "Inicio › Tu vida › Personas y pendientes", grupo: "pantallas", ico: "proyectos",
    claves: "proyectos y personas equipo pendientes con", ir: vida("proyectos", "Personas y pendientes") },
  { id: "v_aprender", t: "Aprender", s: "Planes paso a paso y tu racha", donde: "Inicio › Tu vida › Aprender", grupo: "pantallas", ico: "aprender",
    claves: "curso idioma ingles estudiar", ir: vida("aprender", "Aprender") },
  { id: "v_viajes", t: "Viajes", s: "Checklist y fechas de tus viajes", donde: "Inicio › Tu vida › Viajes", grupo: "pantallas", ico: "viajes",
    ir: vida("viajes", "Viajes") },
  { id: "v_conoceme", t: "Conóceme", s: "Preguntas rápidas para que Ónix sepa de ti", donde: "Inicio › Tu vida › Conóceme", grupo: "pantallas",
    ico: "conoceme", claves: "test preguntas", ir: vida("conoceme", "Conóceme") },

  // ---------------------------------------------------------------- Grabaciones
  { id: "plantillas", t: "Plantillas de notas", s: "Cómo se hacen las notas de tus clases y juntas", donde: "Grabaciones › Plantillas",
    grupo: "pantallas", ico: "plantilla", ir: { tab: "grabaciones", pila: [{ que: "plantillas" }] }, si: (c) => c.mod("grabaciones") },

  // ---------------------------------------------------------------- Pin
  { id: "encontrar_pin", t: "Encontrar mi Pin", s: "Lo hace sonar para que lo encuentres", donde: "Pin", grupo: "pantallas", ico: "pin",
    claves: "buscar pin perdi sonar donde esta", ir: { tab: "pin" }, si: (c) => c.conPin },
  { id: "caratulas", t: "Carátulas", s: "Cuáles trae el Pin, en qué orden y qué se ve", donde: "Pin › Carátulas", grupo: "pantallas", ico: "caratulas",
    ir: { tab: "pin", pila: [{ que: "caratulas" }] }, si: (c) => c.conPin },
  { id: "conectar_pin", t: "Conectar el Pin a otro Wi\u2011Fi", s: "O conectar un Pin nuevo", donde: "Pin › Conectar a otro Wi\u2011Fi", grupo: "pantallas",
    ico: "wifi", claves: "pin nuevo configurar", ir: { tab: "pin", pila: [{ que: "conectar_pin" }] }, si: (c) => c.conPin },
  { id: "actualizar_pin", t: "Actualizar el Pin", s: "Mandarle la versión nueva desde tu PC", donde: "Pin › Actualizar el Pin", grupo: "pantallas",
    ico: "descarga", claves: "firmware", ir: { tab: "pin" }, si: (c) => c.conPin },

  // ---------------------------------------------------------------- Ajustes
  { id: "a_direccion", t: "Tu dirección", s: "La dirección de tu Ónix en internet", donde: "Ajustes › Cuenta", grupo: "ajustes", ico: "nube",
    claves: "url link dominio onixpin", ir: aj("direccion", "Tu dirección"), si: (c) => c.cliente },
  { id: "a_guia", t: "Instrucciones paso a paso", s: "Todo para dejar tu Ónix listo", donde: AJ, grupo: "ajustes", ico: "check",
    claves: "ayuda guia como se usa configurar tutorial", ir: aj("guia", "Instrucciones") },
  { id: "a_actualizar", t: "Actualización de software", s: "Qué versión tienen tu nube, tu PC y tu Pin, y actualizarlos", donde: AJ,
    grupo: "ajustes", ico: "descarga", ir: aj("actualizar", "Actualización de software"), si: (c) => !(c.cliente && !c.tienePc) },
  { id: "a_seguridad", t: "Seguridad", s: "Face ID, tus sesiones, el historial y tus datos", donde: AJ, grupo: "ajustes", ico: "check",
    claves: "descargar mis datos borrar mi cuenta", ir: { tab: "ajustes", pila: [{ que: "seguridad" }] } },
  { id: "a_sesiones", t: "Tus sesiones", s: "Dónde está abierta tu Ónix y cerrarlas", donde: "Ajustes › Seguridad", grupo: "ajustes", ico: "pc",
    claves: "dispositivos cerrar sesion", ir: { tab: "ajustes", pila: [{ que: "seguridad" }, { que: "sesiones" }] } },
  { id: "a_actividad", t: "Historial de tu cuenta", s: "Entradas, llaves, compus y lo que hizo Ónix por ti", donde: "Ajustes › Seguridad",
    grupo: "ajustes", ico: "hoy", claves: "actividad registro entradas", ir: { tab: "ajustes", pila: [{ que: "seguridad" }, { que: "actividad" }] } },
  { id: "a_tu", t: "Tú y tu asistente", s: "Tu nombre, tu ciudad y cómo se llama tu asistente", donde: AJ, grupo: "ajustes", ico: "perfil",
    claves: "nombre del asistente apodo", ir: aj("tu", "Tú y tu asistente") },
  { id: "a_modulos", t: "Qué puede hacer", s: "Prender o apagar escuela, negocio, compras y más", donde: AJ, grupo: "ajustes", ico: "widget",
    claves: "modulos funciones prender apagar", ir: aj("modulos", "Qué puede hacer") },
  { id: "a_cuenta_claude", t: "Tu cuenta de Claude", s: "Para que Ónix piense con tu plan", donde: AJ, grupo: "ajustes", ico: "terminal",
    claves: "claude pro api key", ir: aj("cuenta_claude", "Tu cuenta de Claude") },
  { id: "a_llamadas", t: "Llamadas", s: "Que llame por ti y conteste tu número", donde: AJ, grupo: "ajustes", ico: "telefono",
    ir: aj("llamadas", "Llamadas"), si: (c) => c.mod("llamadas") },
  { id: "a_voz", t: "Voz y respuestas", s: "Qué tanto habla, su voz y qué cerebro usa", donde: AJ, grupo: "ajustes", ico: "onix",
    claves: "cerebro modelo haiku sonnet opus modo privado", ir: aj("voz", "Voz y respuestas") },
  { id: "a_escucha", t: "Cómo te escucha", s: "Solo tu voz, interrumpirlo, seguir sin repetir su nombre", donde: AJ, grupo: "ajustes", ico: "micro",
    ir: aj("escucha", "Cómo te escucha") },
  { id: "a_rutinas", t: "Rutinas", s: "«Buenos días», «modo estudio» y las tuyas", donde: AJ, grupo: "ajustes", ico: "rutinas",
    claves: "modo estudio automatizar", ir: aj("rutinas", "Rutinas") },
  { id: "a_tareas", t: "Tareas automáticas", s: "Cosas que Ónix hace solo a una hora", donde: AJ, grupo: "ajustes", ico: "rutinas",
    claves: "programadas cada dia a una hora automatizar revisar entregas renta", ir: { tab: "ajustes", pila: [{ que: "tareas" }] } },
  { id: "a_grabaciones", t: "Ajustes de grabaciones", s: "Separar quién habla en tus clases", donde: "Ajustes › Clases y grabaciones",
    grupo: "ajustes", ico: "grab", claves: "hablantes personas quien habla", ir: aj("grabaciones", "Ajustes de grabaciones"), si: (c) => c.mod("grabaciones") },
  { id: "a_manana", t: "Resumen de la mañana y la noche", s: "A qué hora te llegan y qué traen", donde: "Ajustes › Clases y grabaciones",
    grupo: "ajustes", ico: "hoy", claves: "resumenes del dia hora del resumen", ir: aj("manana", "Resumen de la mañana y la noche") },
  { id: "a_estudio", t: "Estudio y semana", s: "Repasos antes de examen y tu semana del domingo", donde: "Ajustes › Clases y grabaciones",
    grupo: "ajustes", ico: "escuela", claves: "examen repaso", ir: aj("estudio", "Estudio y semana"), si: (c) => c.mod("escuela") },
  { id: "a_contesta_pin", t: "Cómo te contesta el Pin", s: "Cuánto habla el Pin cuando le hablas", donde: "Ajustes › Ónix Pin", grupo: "ajustes",
    ico: "boton", ir: aj("contesta_pin", "Cómo te contesta"), si: (c) => c.conPin },
  { id: "a_pantalla_pin", t: "Pantalla y modo noche", s: "Brillo del Pin y sus horas de noche", donde: "Ajustes › Ónix Pin", grupo: "ajustes",
    ico: "pin", claves: "brillo dormir noche", ir: aj("pantalla_pin", "Pantalla y modo noche"), si: (c) => c.conPin },
  { id: "a_conexion", t: "Conexión del Pin", s: "Con tu PC, o por la nube si está apagada", donde: "Ajustes › Ónix Pin", grupo: "ajustes", ico: "nube",
    ir: aj("conexion", "Conexión del Pin"), si: (c) => c.conPin },
  { id: "a_silencio", t: "Horas de silencio", s: "Un horario en el que los avisos que pueden esperar no llegan al cel", donde: "Ajustes › Avisos › Tiempo y enfoque",
    grupo: "ajustes", ico: "timer", claves: "no molestar descanso noche callar avisos tiempo y enfoque",
    ir: { tab: "ajustes", pila: [{ que: "ajuste", id: "enfoque", titulo: "Tiempo y enfoque", resaltar: "Horas de silencio" }] } },
  { id: "a_pausa", t: "Recordatorio de pausa", s: "Un aviso que se quita con un toque cuando llevas un rato largo en la app", donde: "Ajustes › Avisos › Tiempo y enfoque",
    grupo: "ajustes", ico: "timer", claves: "descansar tiempo de uso limite enfoque tiempo y enfoque",
    ir: { tab: "ajustes", pila: [{ que: "ajuste", id: "enfoque", titulo: "Tiempo y enfoque", resaltar: "Recordatorio de pausa" }] } },
  { id: "a_avisos_cel", t: "Avisos y alarmas en tu cel", s: "Notificaciones con «Ya» y «10 min más»", donde: "Ajustes › Avisos", grupo: "ajustes",
    ico: "campana", ir: aj("avisos_cel", "Avisos en tu cel") },
  { id: "a_respuestas_cel", t: "Respuestas en audio", s: "Si Ónix te contesta también con audio en el cel", donde: "Ajustes › Avisos",
    grupo: "ajustes", ico: "onix", ir: aj("respuestas_cel", "Respuestas en audio") },
  { id: "a_notif", t: "Notificaciones de Windows", s: "Las de tu PC, en la isla y al cel", donde: "Ajustes › Avisos", grupo: "ajustes", ico: "pc",
    ir: aj("notif", "Notificaciones de Windows"), si: (c) => c.tienePc },
  { id: "a_google", t: "Gmail y Calendar", s: "Conectar tu correo y tu calendario", donde: "Ajustes › Cuentas", grupo: "ajustes", ico: "correo",
    claves: "google", ir: aj("google", "Gmail y Calendar") },
  { id: "a_canvas", t: "Escuela (Canvas)", s: "Tus entregas, con aviso un día antes", donde: "Ajustes › Cuentas", grupo: "ajustes", ico: "escuela",
    ir: aj("canvas", "Escuela (Canvas)"), si: (c) => c.mod("escuela") },
  { id: "a_spotify", t: "Spotify", s: "Para que ponga tu música", donde: "Ajustes › Cuentas", grupo: "ajustes", ico: "musica",
    ir: aj("spotify", "Spotify") },
  { id: "a_contactos", t: "Contactos", s: "A quién le puede escribir por WhatsApp", donde: "Ajustes › Personal", grupo: "ajustes", ico: "contactos",
    ir: aj("contactos", "Contactos") },
  { id: "a_firma", t: "Tu firma", s: "Para que firme tus PDF y Word cuando le digas «fírmalo»", donde: "Ajustes › Personal", grupo: "ajustes",
    ico: "firma", claves: "word documento", ir: aj("firma", "Tu firma") },
  { id: "a_compras", t: "Compras", s: "Tus topes por compra y al mes", donde: "Ajustes › Personal", grupo: "ajustes", ico: "carrito",
    claves: "comprar tope amazon mercado libre", ir: aj("compras", "Compras"), si: (c) => c.mod("compras") },
  { id: "a_gamz", t: "Tu negocio", s: "Seguimientos de prospectos y cotizaciones", donde: "Ajustes › Tus módulos", grupo: "ajustes", ico: "gamz",
    claves: "gamz prospectos cotizaciones", ir: aj("gamz", "Tu negocio"), si: (c) => c.mod("negocio") },
  { id: "a_claude_code", t: "Claude Code", s: "Permisos al cel cuando no estás", donde: "Ajustes › Tus módulos", grupo: "ajustes", ico: "terminal",
    claves: "programar permisos", ir: aj("claude", "Claude Code"), si: (c) => c.mod("programador") },
  { id: "a_pedidos", t: "Pedidos y precios", s: "Rastreo de paquetes y alertas de precio", donde: "Ajustes › Tus módulos", grupo: "ajustes",
    ico: "etiqueta", claves: "paquete rastrear envio", ir: aj("pedidos", "Pedidos y precios"), si: (c) => c.mod("pedidos") },
  { id: "a_conector", t: "Conectar con Claude", s: "Usa a tu asistente desde claude.ai y la app de Claude", donde: "Ajustes › Conectar", grupo: "ajustes",
    ico: "terminal", claves: "mcp conector claude.ai escritorio", ir: aj("conector", "Conectar con Claude") },
  { id: "a_pc_nube", t: "Tu PC y tu nube", s: "Tus archivos y proyectos iguales en las dos", donde: "Ajustes › Conectar", grupo: "ajustes", ico: "nube",
    claves: "sincronizar archivos", ir: { tab: "ajustes", pila: [{ que: "pc_nube", de: AJ }] }, si: (c) => c.tienePc && !c.cliente },
  { id: "a_compus", t: "Tus compus", s: "Cuál te atiende, en qué orden, agregar otra", donde: "Ajustes › Conectar", grupo: "ajustes", ico: "pcnube",
    claves: "agregar compu orden mac mini", ir: { tab: "ajustes", pila: [{ que: "compus", de: AJ }] }, si: dueno },
  { id: "a_pc", t: "Ónix en tu PC", s: "Si está prendida, abrir al prender la PC, la isla", donde: "Ajustes › Conectar", grupo: "ajustes", ico: "pc",
    claves: "isla gomita instalar agregar tu pc", ir: aj("pc", "Ónix en tu PC") },
  { id: "a_bienvenida", t: "Volver a ver la bienvenida", s: "Para cambiar todo de una vez", donde: "Ajustes › Esta app", grupo: "ajustes",
    ico: "onix", claves: "empezar de nuevo inicio", ir: { accion: "bienvenida" } },
  { id: "a_widget", t: "Widget del iPhone", s: "Tu día y la última grabación en tu pantalla de inicio", donde: "Ajustes › Esta app", grupo: "ajustes",
    ico: "widget", claves: "scriptable pantalla de inicio", ir: { tab: "ajustes", accion: "hoja", hoja: "widget" } },
  { id: "a_atajo", t: "Hablarle con el botón", s: "El Botón de acción del iPhone o «Oye Siri, Ónix»", donde: "Ajustes › Esta app", grupo: "ajustes",
    ico: "clip", ir: { tab: "ajustes", accion: "hoja", hoja: "atajo" } },
  { id: "a_atajo_clases", t: "Añadir el Atajo de clases", s: "Comparte un audio y le llega a Grabaciones", donde: "Ajustes › Esta app",
    grupo: "ajustes", ico: "grab", claves: "compartir audio notas de voz", ir: { accion: "link", url: "https://www.icloud.com/shortcuts/8f4473fdf2914ab7813767732b0a73d6" },
    si: dueno },
  { id: "a_borrar", t: "Borrar la memoria de Ónix", s: "Los últimos 10 mensajes o toda su memoria", donde: AJ, grupo: "ajustes", ico: "reiniciar",
    ir: { tab: "ajustes", buscar: "Borrar" } },
  { id: "a_reiniciar", t: "Reiniciar Ónix", s: "Si se trabó o no contesta", donde: "Ajustes, hasta abajo", grupo: "ajustes", ico: "reiniciar",
    ir: { tab: "ajustes", buscar: "Reiniciar Ónix" } },
  { id: "a_regresar", t: "Regresar los ajustes a como venían", s: "Voz, avisos, Pin e isla como cuando instalaste Ónix", donde: "Ajustes, hasta abajo",
    grupo: "ajustes", ico: "reiniciar", claves: "restablecer predeterminados reset", ir: { tab: "ajustes", buscar: "Regresar los ajustes" } },
  { id: "a_salir", t: "Cerrar sesión", s: "En este cel", donde: "Ajustes › Esta app", grupo: "ajustes", ico: "salir", claves: "salir logout",
    ir: { tab: "ajustes", buscar: "Cerrar sesión" } },
];

// ---------------------------------------------------------------- buscar
// sin acentos, en minúsculas y sin guiones («Wi-Fi» se encuentra escribiendo «wifi»)
export const normalizar = (x) => String(x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
  .replace(/[-\u2010\u2011]/g, "").replace(/\s+/g, " ").trim();
// una palabra (o frase) que empieza donde empieza una palabra del texto: «red» no sale de «predeterminados»
const enPalabra = (texto, x) => ` ${texto}`.includes(` ${x}`);

// «alarmas» también encuentra «alarma»; «despertador» encuentra todo el grupo de alarma
function variantes(w) {
  const v = new Set([w]);
  if (w.length > 5 && w.endsWith("es")) v.add(w.slice(0, -2));
  if (w.length > 4 && w.endsWith("s")) v.add(w.slice(0, -1));
  return [...v];
}
function sinonimosDe(w) {
  if (w.length < 3) return [];
  const out = new Set();
  for (const g of SINONIMOS) {
    const n = g.map(normalizar);
    // con tres letras tiene que ser la palabra completa («mac» no es «macros»); con más, basta el principio
    const le = (x) => x === w || (w.length >= 4 && x.startsWith(w)) || (w.length >= 5 && x.length >= 4 && w.startsWith(x));
    if (n.some(le)) n.forEach((x) => x !== w && out.add(x));
  }
  return [...out];
}

// Qué tan bien le queda la búsqueda a un renglón: 0 si no le queda. Cada palabra que escribiste tiene que salir (en el
// nombre, en lo de abajo, en el camino o en sus claves), directo o por un sinónimo. El nombre pesa más.
export function puntaje(e, q) {
  const qn = normalizar(q);
  if (!qn) return 0;
  const t = normalizar(e.t), resto = normalizar(`${e.s || ""} ${e.donde || ""} ${e.claves || ""}`);
  const palabrasT = t.split(/[\s(),«»]+/);
  const palabras = qn.split(" ");
  if (qn.length === 1) return palabrasT.some((p) => p.startsWith(qn)) ? 2 : 0;    // una letra: solo el principio de una palabra
  let total = 0;
  for (const w of palabras) {
    let mejor = 0;
    for (const x of variantes(w)) {
      // con menos de cuatro letras solo vale al principio de una palabra («ine» no es «dinero»)
      const corta = x.length < 4;
      if (palabrasT.some((p) => p.startsWith(x))) mejor = Math.max(mejor, 3);
      else if (!corta && t.includes(x)) mejor = Math.max(mejor, 2);
      else if (corta ? enPalabra(resto, x) : resto.includes(x)) mejor = Math.max(mejor, 1.5);
    }
    // un sinónimo cuenta menos que la palabra que escribiste, y solo al principio de una palabra
    for (const x of sinonimosDe(w)) {
      if (enPalabra(t, x)) mejor = Math.max(mejor, 1.4);
      else if (enPalabra(resto, x)) mejor = Math.max(mejor, 0.6);
    }
    if (!mejor) return 0;
    total += mejor;
  }
  if (t.startsWith(qn)) total += 3;
  else if (t.includes(qn)) total += 1;
  else if (enPalabra(normalizar(e.claves), qn)) total += 2;     // un nombre de antes escrito completo («resúmenes del día»)
  return total;
}

// Los renglones que existen para esta persona, del que mejor le queda al que menos (y en el orden del índice si empatan)
export function buscarIndice(q, c, indice = INDICE) {
  return indice
    .map((e, i) => ({ e, i, p: (e.si || siempre)(c) ? puntaje(e, q) : 0 }))
    .filter((x) => x.p > 0)
    .sort((a, b) => b.p - a.p || a.i - b.i)
    .map((x) => x.e);
}

export const porId = (id, indice = INDICE) => indice.find((e) => e.id === id) || null;
