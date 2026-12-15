*[English](../how-it-works/14-face-id.md)*

# Face ID como en el banco

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Desde el 4 de noviembre hay además llaves de acceso (passkeys) en el portal.*

«Mantener sesión con Face ID»: tu sesión se queda abierta y la app pide Face ID al abrirla. Es el mismo archivo en dos lugares: `app_cel/src/bloqueo.js` (lo importa `main.jsx`) y `nube/bloqueo.js`, que `portal.py` mete en cada página del portal. `servidor.py` no lo necesita en su pantalla de entrada porque ahí aún no hay nada que tapar. Fuera de la app nativa (Safari, la app de la pantalla de inicio) no hace nada: la primera línea revisa `Capacitor.isNativePlatform()` y que exista `Preferences`.

**Por qué Preferences y no localStorage.** El portal y tu Ónix son orígenes distintos (otro puerto del mismo nombre en Tailscale, otro nombre con Cloudflare): cada uno tiene su propio `localStorage`. `Preferences` guarda en `UserDefaults` de la app, que es uno solo para todas las páginas. Así lo que activas en el portal vale en tu Ónix, y `SceneDelegate` puede escribir la misma llave desde Swift.

| Llave (`CapacitorStorage.*`) | Valores | Quién la escribe |
| --- | --- | --- |
| `onix_bloqueo` | `"1"` prendido, `"0"` apagado, vacío = nunca tocado | `activar()`, `apagar()` y `encendido()` la primera vez |
| `onix_salio` | `"1"` la app se fue al fondo, `"0"` ya desbloqueaste | `pause` en JS y `sceneDidEnterBackground` en Swift; `quitar()` la regresa a 0 |
| `onix_visto` | milisegundos de la última vez que la app estuvo a la vista y desbloqueada | `marcar()` cada 10 s con la app visible y sin cortina; `quitar()` |

1. **Encendido de fábrica.** `encendido()` lee `onix_bloqueo`. Si nunca se ha tocado y el cel tiene Face ID, Touch ID o código (`isAvailable({useFallback: true})`), lo guarda en `"1"`. Como los bancos: viene prendido.

2. **Al abrir** (`revisar()` corre al cargar la página): si está prendido y `onix_salio` es `"1"`, o no hay `onix_visto`, o pasaron más de 60 s (`LIM`) desde `onix_visto`, pone la cortina y pide Face ID. Si no, quita la cortina si había. Moverte del portal a tu Ónix dentro de la app recarga la página pero no cuenta como salir: `onix_salio` sigue en 0 y `onix_visto` es de hace segundos.

3. **Al irte** (`pause`): `onix_salio = "1"` y, si está prendido, pone la cortina **sin** pedir Face ID, para que la foto del selector salga tapada. La cortina nativa de `SceneDelegate` hace lo mismo un instante antes.

4. **Al volver** (`resume`): otra vez `revisar()`. Como `onix_salio` quedó en 1, cada vuelta pide Face ID; no hay minuto de gracia después de salir (es acceso a tu compu). Los 60 s solo cuentan cuando no hubo salida registrada, por ejemplo si la app se cerró sin que corriera `pause`.

5. **La cortina** (`mostrar()`): un `div position: fixed; inset: 0` con `z-index` máximo, colgado de `<html>` (no del `<body>` que React controla), fondo blanco o negro según el modo, los dos ojos de 26 px y «Desbloquear». `pedir()` llama `verifyIdentity` con `useFallback: true` (si Face ID falla deja usar el código del cel); una bandera `pidiendo` evita dos diálogos encimados.

6. **Desbloquear** (`quitar()`): la cortina se desvanece en 0.2 s, vibra con `notification(SUCCESS)`, y se guardan `onix_visto = ahora` y `onix_salio = "0"`.

`window.OnixBloqueo` expone `disponible()`, `estado()`, `activar()` y `apagar()`. Lo usan el interruptor «Mantener sesión con Face ID» de las pantallas de entrar y registrarse del portal (solo aparece si el cel tiene biometría; al enviar, si está marcado y no estaba activo, pide Face ID antes de seguir) y la fila «Face ID al abrir» de Tu cuenta. `activar()` siempre pide Face ID primero: no se puede prender sin probar que funciona.

> **Qué protege y qué no.** Protege contra alguien que agarra tu cel desbloqueado y abre Ónix, y contra la foto del selector de apps. **No es criptográfico todavía**: la sesión vive en las galletas del WKWebView (`onix_portal` y `onix_panel`) y `onix_bloqueo` es un valor en `UserDefaults`. Quien pudiera leer el almacenamiento de la app (un respaldo sin cifrar, un cel con jailbreak) tendría la sesión sin pasar por Face ID. Lo correcto, y está en la lista de TestFlight, es guardar un secreto en el llavero con `kSecAccessControlBiometryCurrentSet` y que el servidor lo pida: sin tu cara, el secreto no sale del Secure Enclave.
