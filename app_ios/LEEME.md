# App de Ónix para iPhone (Capacitor)

`./PREPARAR.command` arma o actualiza el proyecto de Xcode. Lo puedes correr las veces que quieras.

## Identidad de la app: un solo lugar

| Qué | Dónde vive | Quién lo usa |
|---|---|---|
| Bundle ID `mx.gamz.onix` | `PREPARAR.command` (el `appId` de Capacitor; Xcode lo hereda) | Xcode, el Associated Domains y el AASA del portal |
| Team ID (10 letras/números, developer.apple.com › Membership) | `app_ios/team_id.txt` (una línea) | PREPARAR lo pone como `DEVELOPMENT_TEAM` en el proyecto |
| App ID para las llaves = `<TeamID>.mx.gamz.onix` | en el servidor: `/opt/onix/portal/apple_app_id` (o la variable `ONIX_APPLE_APP_ID`) | el portal lo publica en `/.well-known/apple-app-site-association` (`nube/portal_llaves.py`) |
| Dominio de las llaves | `app_ios/direccion.txt` (la dirección del portal) | PREPARAR escribe `App.entitlements` con `webcredentials:<dominio>` y `webcredentials:*.<dominio>` |

PREPARAR imprime al final la línea exacta que va en `/opt/onix/portal/apple_app_id`.

## Face ID

- **Al abrir Ónix.** Ajustes › Seguridad › «Pedir Face ID al abrir Ónix». Lo hace `app_cel/src/bloqueo.js` con el
  plugin nativo `@capgo/capacitor-native-biometric` (LocalAuthentication). Pide Face ID al abrir la app y al volver
  de segundo plano después de 1 minuto. Si el teléfono tiene Face ID o Touch ID, viene prendido.
  `NSFaceIDUsageDescription` lo pone PREPARAR.
- **Acciones delicadas (reautenticación).** Es la misma hoja en la web y en la app: `app_cel/src/seguridad.jsx`
  (`conFaceId`) usa la llave de acceso (WebAuthn) del portal. En el iPhone esa llave se firma con Face ID, y el
  servidor recibe una prueba criptográfica. Una verificación biométrica solo local no le prueba nada al servidor,
  por eso las acciones delicadas no la usan. Dentro de la app, la llave necesita el Associated Domains de arriba.
  Si no hay llave, la hoja pide la contraseña.

## Lo que se hace a mano en Xcode / Apple Developer (una vez)

1. Pon tu Team ID en `app_ios/team_id.txt` y corre `./PREPARAR.command`.
2. En developer.apple.com › Identifiers › `mx.gamz.onix`, prende la capacidad **Associated Domains**. Si Xcode
   firma en automático, la prende solo al ver `App.entitlements`.
3. En el servidor del portal, pon en `/opt/onix/portal/apple_app_id` la línea que imprimió PREPARAR.
4. Revisa que `https://<dominio>/.well-known/apple-app-site-association` responda con ese App ID. Apple lo baja
   por su CDN, así que puede tardar un rato en tomarlo.
