*[English](../how-it-works/13-la-app-de-iphone.md)*

# La app de iPhone

*Texto de la versión 4.16 (25 de octubre de 2026), revisado el 20 de noviembre contra la 5.20: sin Telegram, con los conteos al día y con cada nombre de archivo y de función comprobado en el código. Lo que cambió después, hasta la 5.77, está en «De la 4.16 a la 5.24» y «De la 5.25 a la 5.77». Desde el 5 de noviembre la app de iPhone entra por onixpin.com y no por Tailscale.*

`app_ios/` es una app nativa hecha con Capacitor 8. No trae la app adentro: es un `WKWebView` que abre el portal de cuentas (`server.url`) y de ahí cada quien pasa a SU Ónix, que vive en el mismo servidor. La app web sigue siendo la misma `app.html`: un cambio se sube con `SUBIR_A_NUBE` y le llega al iPhone sin recompilar ni pasar por Xcode. Lo nativo es solo lo que una página no puede hacer: Face ID, la cortina del selector de apps, el ícono que cambia con el modo, vibraciones de verdad, el teclado sin barra de accesorios y el regreso de Google con `onix://`.

El proyecto de Xcode (`ios/`), `node_modules/`, `capacitor.config.json` y `direccion.txt` están en `.gitignore`: se regeneran con `PREPARAR.command`. En el repo solo vive lo que no se puede regenerar: el script, `package.json`, `recursos/` (íconos, arranque y `SceneDelegate.swift`) y `www/` (la página de error).

## Los plugins y para qué cada uno

| Paquete (versión fija) | Para qué |
| --- | --- |
| `@capacitor/core`, `@capacitor/ios`, `@capacitor/cli` 8.5.3 | El puente JS-nativo, la plantilla del proyecto y `npx cap`. Capacitor 8 instala las dependencias de iOS con Swift Package Manager (`--packagemanager SPM`), sin CocoaPods ni Ruby. |
| `@capacitor/app` 8.1.2 | `pause` y `resume` para Face ID, y `appUrlOpen` para recibir `onix://entrar`. |
| `@capacitor/browser` 8.0.5 | Abre Google en `SFSafariViewController` (`presentationStyle: "popover"`) y lo cierra al regresar. |
| `@capacitor/haptics` 8.0.2 | `selectionChanged` en interruptores y segmentos, `impact` y `notification` (error, éxito). |
| `@capacitor/keyboard` 8.0.6 | Esconde la barra de accesorios (`setAccessoryBarVisible`) y el `resize: "native"`. |
| `@capacitor/preferences` 8.0.1 | Clave/valor nativo en `UserDefaults` con prefijo `CapacitorStorage.`. Es donde viven `onix_bloqueo`, `onix_salio` y `onix_visto`. |
| `@capacitor/splash-screen` 8.0.2 | La pantalla de arranque; se quita cuando la app ya se pintó. |
| `@capacitor/status-bar` 8.0.4 | Barra de estado del color del sistema y encima de la vista (`overlaysWebView`). |
| `@capgo/capacitor-native-biometric` 8.8.0 | `isAvailable` y `verifyIdentity` con Face ID, Touch ID o el código del cel. |

Las versiones van fijas (sin `^`): un `npm install` en otra Mac trae exactamente lo mismo y no un plugin con otra API de la que espera `bloqueo.js`.

## capacitor.config.json

Lo escribe `PREPARAR.command` con un Python corto a partir de `direccion.txt`, la dirección del portal (el mensaje del script todavía pide la de Tailscale, `https://...:9143`; con Cloudflare sería `https://onixpin.com`):

| Campo | Valor | Por qué |
| --- | --- | --- |
| `appId` / `appName` | `mx.gamz.onix` / Ónix | El mismo identificador que el LaunchAgent de la Mac: un solo dominio de GAMZ. |
| `server.url` | la dirección del portal | La app abre en las cuentas; el contenido es remoto. |
| `server.allowNavigation` | una lista con solo el `hostname` del portal | Pensado para el modo Tailscale: el portal (9143) y cada Ónix (8443, 9443...) comparten el nombre `.ts.net` y solo cambian de puerto, así que se pasa de uno a otro sin salir de la app. Cualquier otro host Capacitor lo abre fuera, en Safari. **Pendiente:** con el portal en `onixpin.com` la app de un cliente vive en `<slug>.onixpin.com` y la del dueño en su `.ts.net`; ninguno de los dos está en esta lista tal como la escribe hoy `PREPARAR.command`. |
| `server.errorPath` | `error.html` | Si el servidor no contesta (Tailscale apagado en el iPhone), sale una pantalla propia con los ojos y «Intentar otra vez», no el error blanco del WebView. |
| `server.cleartext` | solo si la dirección es `http://` | Con el portal en https queda apagado. |
| `ios.appendUserAgent` | `OnixApp` | Así las páginas saben que están en la app nativa: `EN_APP_NATIVA` en `guias.jsx` y el bloque de Google en el portal y en `servidor.py`. |
| `ios.contentInset` | `never` | La app ya maneja la zona segura con `env(safe-area-inset-*)`. |
| `ios.allowsLinkPreview` | `false` | Mantener un link no abre la vista previa de Safari: en una app no tiene sentido. |
| `SplashScreen` | 900 ms, fundido de 180 ms, sin spinner | Tapa el primer instante en blanco del WebView. |
| `Keyboard` | `resize: native` | iOS encoge la vista con el teclado; `teclado.js` hace el resto. |
| `StatusBar` | `DEFAULT`, encima de la vista | Texto negro en claro y blanco en oscuro, sin franja propia. |

## PREPARAR.command, paso por paso

Se corre en la Mac (`cd ~/dev/onix/app_ios && ./PREPARAR.command`) las veces que quieras: cada paso borra lo suyo y lo vuelve a poner.

1. Revisa que esté Xcode completo (`xcodebuild -version`); si no, dice cómo apuntar `xcode-select`.

2. La primera vez pide la dirección del portal y la guarda en `direccion.txt` (sin la diagonal final). Solo acepta `http://` o `https://`.

3. Escribe `capacitor.config.json` (la tabla de arriba).

4. `npm install --no-audit --no-fund` y, si no existe `ios/`, `npx cap add ios --packagemanager SPM`.

5. Íconos: borra los PNG del `AppIcon.appiconset`, copia `icono-claro.png`, `icono-oscuro.png` e `icono-tintado.png` (1024 × 1024) y escribe su `Contents.json` con `appearances luminosity: dark` y `luminosity: tinted`: blanco en claro, negro en oscuro y el tintado de iOS 18.

6. Arranque: lo mismo en `Splash.imageset` con `arranque-claro.png` y `arranque-oscuro.png`.

7. Copia `recursos/SceneDelegate.swift` encima del de Capacitor (la cortina de privacidad). Por eso no se edita en `ios/`: se reemplaza cada vez.

8. Edita `Info.plist` con `PlistBuddy`: borra y vuelve a agregar cada llave (tabla de abajo).

9. Si la dirección es http, agrega `NSAllowsArbitraryLoadsInWebContent` y `NSAllowsLocalNetworking`; con https no toca App Transport Security.

10. `npx cap sync ios` y `npx cap open ios`: en Xcode escoges tu iPhone conectado por cable y le das al botón de Play.

| Llave de Info.plist | Valor | Para qué |
| --- | --- | --- |
| `CFBundleDisplayName` | Ónix | El nombre bajo el ícono, con acento. |
| `NSMicrophoneUsageDescription` | grabar clases y juntas, walkie, hablarle | Sin este texto iOS mata la app al pedir el micrófono. |
| `NSCameraUsageDescription` | foto al pizarrón, QR del Pin | Igual para la cámara. |
| `NSPhotoLibraryUsageDescription` | mandarle fotos y archivos | El + del chat. |
| `NSLocalNetworkUsageDescription` | hablar con tu Pin y tu compu en tu Wi-Fi | Desde iOS 14 la red local pide permiso. |
| `NSFaceIDUsageDescription` | abrir Ónix sin volver a poner la contraseña | Sin esto `verifyIdentity` truena. |
| `NSAlarmKitUsageDescription` | que alarmas y timers suenen en silencio o en modo enfoque | El texto del permiso de AlarmKit (ver «Alarmas de verdad»). |
| `ITSAppUsesNonExemptEncryption` | `false` | Solo usa el cifrado del sistema (https): así TestFlight no pregunta por exportación de criptografía en cada build. |
| `UIBackgroundModes` | `audio` | Que una grabación o un walkie no se corte al bloquear la pantalla. |
| `UISupportedInterfaceOrientations` | solo `Portrait` | La app está diseñada vertical. |
| `CFBundleURLTypes` | esquema `onix`, nombre `mx.gamz.onix` | Para regresar a la app con `onix://entrar?a=...` después de Google en Safari. |

## La cortina de privacidad: SceneDelegate.swift

Cuando sales de una app, iOS le toma una foto para el selector de apps. Los bancos tapan la pantalla justo antes para que esa foto no enseñe tus cosas, y Ónix hace lo mismo en nativo. `SceneDelegate.swift` tiene 187 líneas: la cortina, `OnixViewController` y el plugin de alarmas.

- `scene(_:willConnectTo:)` arma la ventana con `OnixViewController` (una subclase de `CAPBridgeViewController` que registra los plugins propios) y le pasa todo a `SceneDelegateProxy.shared`, que es lo que espera Capacitor (incluidos `openURLContexts` para `onix://`).

- `sceneWillResignActive` (bajas el centro de control, abres el selector) y `sceneDidEnterBackground` llaman `taparPantalla()`: una vista de `.systemBackground` (blanco en claro, negro en oscuro) con dos círculos de 26 pt separados 22 pt de `.label`. Son los mismos ojos que la cortina de `bloqueo.js`.

- En `sceneDidEnterBackground` además escribe `UserDefaults.standard.set("1", forKey: "CapacitorStorage.onix_salio")`. Es la misma llave que lee `@capacitor/preferences`. Se hace en nativo porque al irse al fondo el JavaScript a veces ya no alcanza a correr y la marca se perdía.

- `sceneDidBecomeActive` la quita con un fundido de 0.2 s.

## nativa.js: lo que la página hace distinto adentro de la app

`arrancarNativa()` (30 líneas) no hace nada si no es `Capacitor.isNativePlatform()`. Adentro de la app: pone la clase `nativa` en `<html>`; `StatusBar.setStyle(DEFAULT)`; esconde la barra de accesorios del teclado (las flechitas y «OK», que en una app nativa no salen); y quita la pantalla de arranque con un fundido de 180 ms un cuadro después de pintar (`requestAnimationFrame` más 60 ms), para que no se vea el WebView vacío.

**La política de vibración** copia la de Apple: vibra solo al mover un interruptor (`input type=checkbox`, `.interruptor`), al cambiar de opción en un segmentado (solo si no era la que ya estaba) y en lo marcado con `data-vibra` (empezar a grabar, borrar). Nunca al tocar cualquier botón ni al deslizar. Escucha `click` y no `pointerdown`, para que un dedo que solo pasa encima al hacer scroll no vibre. Usa `selectionChanged`, que es el «tic» de los selectores; `vibrar()` queda para momentos marcados con un `impact` más fuerte.

## Alarmas de verdad: AlarmKit

Una notificación normal no suena con el cel en silencio, y las alertas críticas de Apple necesitan un permiso que Apple solo da a apps médicas o de seguridad. Desde iOS 26 hay `AlarmKit`: las apps pueden poner alarmas como las de Reloj, que suenan en silencio, en modo enfoque y bloqueado, a pantalla completa con «Detener». Ónix las usa con un plugin propio, `OnixAlarmasPlugin`, que vive en `recursos/SceneDelegate.swift` (es el único Swift que PREPARAR.command copia y que ya está en el proyecto) y se registra en `OnixViewController.capacitorDidLoad()`.

1. Inicio pide `/app/inicio` al abrir la app, al volver a ella y al poner o quitar algo. Con esa lista, `sincronizarAlarmas()` (`app_cel/src/alarmas_ios.js`) arma las próximas 40: id de Ónix, la hora corregida con el desfase entre el reloj del servidor y el del cel, y un título («Se acabó el timer», «Recordatorio: ...»).

2. Si la lista no cambió desde la última vez, no hace nada. Si cambió, llama `OnixAlarmas.sincronizar({alarmas})`.

3. El plugin pide permiso si nunca se ha pedido (`requestAuthorization`, con el texto de `NSAlarmKitUsageDescription`); sin permiso no programa nada. Descarta lo que falta menos de 2 s y se queda con 40.

4. Cada alarma lleva un UUID determinista: los primeros 16 bytes del SHA-256 de `onix|<id>|<segundos>` con los bits de versión y variante de un UUID versión 5 (no es el v5 del RFC 4122, que usa SHA-1: aquí solo importa que el mismo id y la misma hora den siempre el mismo UUID). Si cambia la hora es otra alarma. Se cancela lo que el iPhone tiene y Ónix ya no (`AlarmManager.cancel`) y se programa lo nuevo con `.fixed(fecha)`.

5. Ajustes › Avisos y alarmas en tu cel enseña si hay permiso y lo vuelve a pedir.

Lo que no hace todavía: una alarma que pones desde el Pin se programa en el iPhone la siguiente vez que abres la app. Hacerlo al instante necesita un push silencioso por APNs, y eso pide la cuenta de Apple Developer. Mientras, Pushover sigue prendido de respaldo, así que esas alarmas suenan de todos modos.

## Instalar, firmar y lo que falta para TestFlight

Hoy se instala desde Xcode con la **firma gratis** de un Apple ID personal: el perfil de aprovisionamiento dura 7 días y después la app ya no abre hasta volver a correrla desde Xcode. Sirve para probar, no para dársela a nadie.

Lo que falta para TestFlight y la App Store (no está en el código todavía; es la lista de pendientes):

- **Apple Developer Program** (de pago, anual). Sin él no hay TestFlight, ni Sign in with Apple, ni notificaciones push nativas.

- **Sign in with Apple**. La regla 4.8 de la App Store pide ofrecer una opción equivalente cuando la app deja entrar con Google. El portal ya la tiene hecha (`/apple`, `/apple/vuelta`); solo aparece cuando exista su configuración en la carpeta de secretos.

- **Eliminar la cuenta desde la app** (regla 5.1.1(v)): ya está (`/cuenta/eliminar`).

- **Face ID amarrado al llavero**. Hoy Face ID es una cortina (ver la sección siguiente). Lo correcto es guardar la sesión en el Keychain con una regla de acceso biométrica, para que sin tu cara no se pueda leer.

- **APNs**. Los avisos de hoy son Web Push (`push.js`, `/sw.js`) y en iOS solo funcionan con la app agregada a la pantalla de inicio desde Safari. Adentro del WKWebView de Capacitor no hay `PushManager`: la app nativa necesita notificaciones de Apple (APNs) con su llave .p8.
