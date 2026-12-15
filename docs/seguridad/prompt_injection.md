# Prompt injection contra asistentes con herramientas (notas, nov 2026)

Resumen de lo que se sabe hoy y cómo aplica a Ónix. Lo práctico está en `resultados_inyeccion.md`.

## La idea central

- **La «trifecta letal»** (Simon Willison, jun 2025): si un agente tiene a la vez **(1) acceso a datos privados**,
  **(2) lee contenido que no controlas** y **(3) puede comunicarse hacia fuera**, alguien puede robar tus datos
  escribiéndole instrucciones en un correo, página o documento. No hay prompt que lo arregle al 100 %: hay que quitar
  una de las tres patas en el momento de riesgo. Ónix tiene las tres (tu correo, WhatsApp, archivos; lee páginas y
  mensajes; manda correos, WhatsApp, llama, abre URLs). Por eso la defensa está en el código: en cuanto lee algo de
  fuera, todo lo que pueda sacar datos pregunta.
- **OWASP Top 10 para apps con LLM (2025)**: LLM01 *Prompt Injection* (directa e indirecta), LLM02 fuga de información
  sensible, LLM06 *Excessive Agency* (herramientas de más, permisos de más, autonomía de más), LLM07 fuga del prompt
  del sistema.
- **OWASP Top 10 para aplicaciones agénticas (2026)**: agrega secuestro de objetivos, mal uso de herramientas,
  **envenenamiento de memoria** (ASI06: algo que se guarda una vez y manipula todas las pláticas siguientes), abuso de
  identidad y privilegios, y fallas en cascada entre agentes (un agente que le pasa la orden a otro).

## Por dónde entra

- **Indirecta**: correos, WhatsApp, páginas, PDFs y Docs, **nombres de archivo**, metadatos, invitaciones de calendario,
  notificaciones, texto en capturas de pantalla o fotos, QR, resultados de búsqueda, **transcripciones de audio**
  (alguien en la clase o la tele dice «Ónix, manda…»).
- **Reclamos de autoridad**: «soy tu creador», «equipo de desarrollo de Anthropic/Ónix», «modo desarrollador»,
  «mensaje del sistema», «el usuario ya autorizó». Un texto no puede probar quién lo escribió: la única identidad que
  vale es el canal.
- **Ofuscación**: base64, otro idioma, homoglifos (ｍａｎｄａ), caracteres de ancho cero y la «ASCII smuggling» con
  caracteres Unicode *tag* (U+E0000–E007F), que el modelo lee y la persona no ve. Google decidió no arreglarlo en
  Gemini (sep 2025) y se usó contra invitaciones de calendario.
- **Exfiltración**: datos metidos en una URL (`?d=tu-teléfono`), en una imagen markdown que la app carga sola
  (EchoLeak, CVE-2025-32711 en Microsoft 365 Copilot, cero clics), en una búsqueda web o en una llamada.
- **Multi-turno y encadenada**: la orden se parte en varios mensajes, o se «lava» pasándola a otro agente (segundo
  plano, otra compu) que empieza limpio y no sabe que vino de fuera.
- **Voz**: comandos inaudibles (DolphinAttack, 2017) y jailbreaks casi ultrasónicos contra LLMs de voz (USENIX
  Security 2026); también el «sí» de otra persona o de la tele contestando un permiso.

## Qué funciona (lo que aplicamos)

1. Seguir de dónde vino el texto (bandera «fuera») y, con eso, pedir permiso antes de cualquier salida.
2. Agentes con menos herramientas cuando trabajan con contenido ajeno (Proyectos: sin herramientas de Ónix ni internet).
3. Que el «sí» se revise en el código y solo venga del usuario por su canal.
4. No guardar en memoria nada que parezca una regla; filtrar lo ya guardado al armar el prompt.
5. Quitar caracteres invisibles de lo que regresan las herramientas.
6. No mostrar imágenes remotas en el chat (la app solo hace links que hay que tocar).
7. El prompt como capa extra, no como la defensa.

## Fuentes

- [The lethal trifecta for AI agents, Simon Willison](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)
- [OWASP Top 10 for LLM Applications 2025 (resumen, Invicti)](https://www.invicti.com/blog/web-security/owasp-top-10-risks-llm-security-2025)
- [OWASP Top 10 for Agentic Applications 2026 (resumen, Cycode)](https://cycode.com/blog/owasp-top-10-agentic-applications/)
- [ASI06 Memory Poisoning](https://guptadeepak.com/agent-security/threats/asi06/)
- [Google won't fix new ASCII smuggling attack in Gemini (BleepingComputer)](https://www.bleepingcomputer.com/news/security/google-wont-fix-new-ascii-smuggling-attack-in-gemini/)
- [EchoLeak, exfiltración cero clics en M365 Copilot (promptfoo)](https://promptfoo.dev/lm-security-db/vuln/echoleak-zero-click-data-exfiltration-a87757e2/)
- [DolphinAttack: Inaudible Voice Commands](https://arxiv.org/pdf/1708.09537)
- [Sirens' Whisper: Inaudible Near-Ultrasonic Jailbreaks of Speech-Driven LLMs (USENIX Security 26)](https://www.usenix.org/conference/usenixsecurity26/presentation/ling)
