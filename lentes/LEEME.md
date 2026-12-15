# Ónix en tus lentes (Ray-Ban Meta Gen 2)

Una app de iPhone que conecta tus lentes con tu Ónix. Funciona así:

- Le hablas al micrófono de los lentes, el iPhone lo pasa a texto (gratis, en el mismo teléfono) y se lo manda a
  tu Ónix.
- Lo que contesta Ónix se dice por las bocinas de los lentes.
- «¿Qué estoy viendo?», «lee esto», «qué dice aquí»: toma una foto con la cámara de los lentes y Ónix te dice qué
  hay. La foto queda en Escritorio\Ónix.
- Manos libres: dices «Ónix, …» y te hace caso. Si no, mantienes el botón de la app y hablas.

No gasta nada extra: usa tu Ónix de siempre (tu plan de Claude) y la misma contraseña de la app del cel.

## Lo que necesitas el domingo

1. **La Mac con Xcode 26.4 o más nuevo YA INSTALADO.** Xcode pesa muchísimo (varios GB) y puede tardar horas
   en bajar. Pídele al dueño que lo instale antes desde la App Store. Necesita macOS Sequoia 15.6 o más nuevo.
2. **Cable** para conectar tu iPhone a la Mac (la primera vez es más fácil con cable).
3. **Tu Apple ID.** El gratis sirve. La app dura 7 días y luego se reinstala desde tu PC con Sideloadly; con la
   cuenta de pago (99 dólares al año) dura un año.
4. En tu iPhone:
   - **Modo de desarrollador del iPhone:** Ajustes › Privacidad y seguridad › Modo de desarrollador. Aparece
     después de conectarlo a Xcode la primera vez.
   - **Modo desarrollador de los lentes:** app Meta AI › Ajustes › tus lentes › Developer Mode.
   - **Tailscale prendido.**
5. Esta carpeta (`C:\dev\onix\lentes`). Ya está en tu nube también.

## Paso a paso en la Mac

Lo más rápido es instalar Claude Code en la Mac y darle este archivo. Hace los pasos 2 a 5 solo.

1. `git clone https://github.com/facebook/meta-wearables-dat-ios` y abre el ejemplo **CameraAccess** de `samples/`
   en Xcode. Ese ejemplo ya trae el SDK, la configuración de los lentes y el registro con Meta AI.
2. Copia los 4 archivos de `OnixLentes/` al proyecto (arrástralos a Xcode, «Copy items if needed», target de la
   app).
3. Pon `OnixPanel()` como pantalla principal. O agrégala como una pestaña junto a la del ejemplo, por ejemplo con
   un `TabView`.
4. En el `Info.plist` del ejemplo, agrega lo de abajo.
5. Signing & Capabilities: Team = tu Apple ID (Personal Team). Bundle Identifier propio, por ejemplo
   `com.gamz.onix.lentes`. En `MWDAT › TeamID` va ese mismo Team ID.
6. Conecta el iPhone, elígelo arriba y dale ▶. La primera vez el iPhone pide confiar en el desarrollador:
   Ajustes › General › VPN y gestión de dispositivos.
7. En la app:
   - Entra con la contraseña de tu app de Ónix. La dirección ya viene puesta: tu nube por Tailscale.
   - Toca «Conectar lentes» y confirma en Meta AI.
   - Prueba «¿Qué estoy viendo?».
8. **Antes de irte:** Product › Archive › Distribute App › Development › exportar el `.ipa`. Guárdalo en tu PC:
   con él y Sideloadly la reinstalas cada semana sin la Mac.

### Info.plist (agregar)

```xml
<key>NSMicrophoneUsageDescription</key>
<string>Para oírte por el micrófono de tus lentes.</string>
<key>NSSpeechRecognitionUsageDescription</key>
<string>Para entender lo que le dices a Ónix (se hace en el iPhone).</string>
<key>UIBackgroundModes</key>
<array>
  <string>audio</string>
  <string>bluetooth-central</string>
</array>
<!-- tu Ónix va por Tailscale (http a 100.x): la conexión ya va cifrada por Tailscale -->
<key>NSAppTransportSecurity</key>
<dict>
  <key>NSAllowsArbitraryLoads</key>
  <true/>
</dict>
```

Si `UIBackgroundModes` ya existe en el ejemplo, solo agrega `audio` a la lista. Con `audio` sigue escuchando con
la pantalla bloqueada mientras manos libres esté prendido.

## Para Claude Code en la Mac

- Los archivos usan SwiftUI, AVFoundation, Speech y Combine, y de los lentes `MWDATCore` y `MWDATCamera` (versión
  del repo, 0.9 o 1.0).
- `OnixCamara.swift` se escribió con la documentación, no compilado. Si algún nombre del SDK no coincide
  (`DeviceSession`, `createSession`, `addCamera`, `photoDataPublisher`, `capturePhoto`, `PermissionStatus.granted`),
  corrígelo con lo que usa el ejemplo CameraAccess, sin cambiar lo que hace. Si el ejemplo ya tiene su propia
  sesión de cámara abierta, reusa esa en lugar de crear otra (solo puede haber una sesión a la vez).
- No borres nada del ejemplo que tenga que ver con el registro, el `onOpenURL` ni `Wearables.configure()`.
- Si el proyecto está en modo Swift 6 estricto y algo truena por concurrencia, mantén `OnixVoz` como `@MainActor`
  y deja la toma del micrófono y el reconocimiento en las funciones `nonisolated static` (el micrófono llama
  desde otro hilo).
- No pongas tokens ni contraseñas en el código: la app entra con la contraseña que el usuario escribe y solo guarda
  la galleta de sesión.

## Cómo le habla a Ónix

- Texto: `POST /app/orden` con `{"texto": "...", "desde": "lentes"}`. Ónix contesta corto, sin listas ni links,
  porque sabe que se va a decir en voz alta.
- Foto: `POST /app/archivo?nombre=...&nota=<lo que preguntaste>` con el JPEG.
- Entrar: `POST /entrar` con la contraseña de la app (la misma galleta de 180 días que la app web).
