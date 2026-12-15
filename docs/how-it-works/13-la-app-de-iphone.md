*[Español](../como-funciona/13-la-app-de-iphone.md)*

# The iPhone app

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". Since November 5 the iPhone app goes in through onixpin.com and not through Tailscale.*

`app_ios/` is a native app made with Capacitor 8. It does not carry the app inside: it is a `WKWebView` that opens the accounts portal (`server.url`), and from there each person goes on to THEIR Ónix, which lives on the same server. The web app is still the same `app.html`: a change is uploaded with `SUBIR_A_NUBE` and reaches the iPhone without recompiling or going through Xcode. The native part is only what a web page cannot do: Face ID, the curtain in the app switcher, the icon that changes with the mode, real haptics, the keyboard without the accessory bar and the return from Google with `onix://`.

The Xcode project (`ios/`), `node_modules/`, `capacitor.config.json` and `direccion.txt` are in `.gitignore`: they are regenerated with `PREPARAR.command`. The repo only holds what cannot be regenerated: the script, `package.json`, `recursos/` (icons, launch screen and `SceneDelegate.swift`) and `www/` (the error page).

## The plugins and what each one is for

| Package (pinned version) | What for |
| --- | --- |
| `@capacitor/core`, `@capacitor/ios`, `@capacitor/cli` 8.5.3 | The JS-native bridge, the project template and `npx cap`. Capacitor 8 installs the iOS dependencies with Swift Package Manager (`--packagemanager SPM`), without CocoaPods or Ruby. |
| `@capacitor/app` 8.1.2 | `pause` and `resume` for Face ID, and `appUrlOpen` to receive `onix://entrar`. |
| `@capacitor/browser` 8.0.5 | Opens Google in `SFSafariViewController` (`presentationStyle: "popover"`) and closes it on return. |
| `@capacitor/haptics` 8.0.2 | `selectionChanged` on switches and segments, `impact` and `notification` (error, success). |
| `@capacitor/keyboard` 8.0.6 | Hides the accessory bar (`setAccessoryBarVisible`) and the `resize: "native"`. |
| `@capacitor/preferences` 8.0.1 | Native key/value in `UserDefaults` with the `CapacitorStorage.` prefix. This is where `onix_bloqueo`, `onix_salio` and `onix_visto` live. |
| `@capacitor/splash-screen` 8.0.2 | The launch screen; it is removed once the app has been drawn. |
| `@capacitor/status-bar` 8.0.4 | Status bar in the system color and on top of the view (`overlaysWebView`). |
| `@capgo/capacitor-native-biometric` 8.8.0 | `isAvailable` and `verifyIdentity` with Face ID, Touch ID or the phone passcode. |

The versions are pinned (no `^`): an `npm install` on another Mac brings exactly the same thing and not a plugin with a different API from the one `bloqueo.js` expects.

## capacitor.config.json

`PREPARAR.command` writes it with a short Python snippet from `direccion.txt`, the portal address (the script's message still asks for the Tailscale one, `https://...:9143`; with Cloudflare it would be `https://onixpin.com`):

| Field | Value | Why |
| --- | --- | --- |
| `appId` / `appName` | `mx.gamz.onix` / Ónix | The same identifier as the Mac's LaunchAgent: a single GAMZ domain. |
| `server.url` | the portal address | The app opens on the accounts page; the content is remote. |
| `server.allowNavigation` | a list with only the portal's `hostname` | Meant for Tailscale mode: the portal (9143) and each Ónix (8443, 9443...) share the `.ts.net` name and only change port, so you go from one to another without leaving the app. Capacitor opens any other host outside, in Safari. **Pending:** with the portal on `onixpin.com`, a customer's app lives at `<slug>.onixpin.com` and the owner's at his `.ts.net`; neither of them is on this list the way `PREPARAR.command` writes it today. |
| `server.errorPath` | `error.html` | If the server does not answer (Tailscale off on the iPhone), you get its own screen with the eyes and «Intentar otra vez» ("Try again"), not the WebView's white error. |
| `server.cleartext` | only if the address is `http://` | With the portal on https it stays off. |
| `ios.appendUserAgent` | `OnixApp` | That way the pages know they are inside the native app: `EN_APP_NATIVA` in `guias.jsx` and the Google block in the portal and in `servidor.py`. |
| `ios.contentInset` | `never` | The app already handles the safe area with `env(safe-area-inset-*)`. |
| `ios.allowsLinkPreview` | `false` | Holding a link does not open the Safari preview: in an app it makes no sense. |
| `SplashScreen` | 900 ms, 180 ms fade, no spinner | Covers the first blank instant of the WebView. |
| `Keyboard` | `resize: native` | iOS shrinks the view with the keyboard; `teclado.js` does the rest. |
| `StatusBar` | `DEFAULT`, on top of the view | Black text in light mode and white in dark mode, without its own strip. |

## PREPARAR.command, step by step

It is run on the Mac (`cd ~/dev/onix/app_ios && ./PREPARAR.command`) as many times as you want: each step deletes its own stuff and puts it back.

1. It checks that full Xcode is installed (`xcodebuild -version`); if not, it tells you how to point `xcode-select`.

2. The first time, it asks for the portal address and saves it in `direccion.txt` (without the trailing slash). It only accepts `http://` or `https://`.

3. It writes `capacitor.config.json` (the table above).

4. `npm install --no-audit --no-fund` and, if `ios/` does not exist, `npx cap add ios --packagemanager SPM`.

5. Icons: it deletes the PNGs in `AppIcon.appiconset`, copies `icono-claro.png`, `icono-oscuro.png` and `icono-tintado.png` (1024 × 1024) and writes their `Contents.json` with `appearances luminosity: dark` and `luminosity: tinted`: white in light mode, black in dark mode and the iOS 18 tinted one.

6. Launch screen: the same in `Splash.imageset` with `arranque-claro.png` and `arranque-oscuro.png`.

7. It copies `recursos/SceneDelegate.swift` over Capacitor's (the privacy curtain). That is why it is not edited in `ios/`: it gets replaced every time.

8. It edits `Info.plist` with `PlistBuddy`: it deletes and adds back each key (table below).

9. If the address is http, it adds `NSAllowsArbitraryLoadsInWebContent` and `NSAllowsLocalNetworking`; with https it does not touch App Transport Security.

10. `npx cap sync ios` and `npx cap open ios`: in Xcode you pick your iPhone connected by cable and hit the Play button.

| Info.plist key | Value | What for |
| --- | --- | --- |
| `CFBundleDisplayName` | Ónix | The name under the icon, with the accent. |
| `NSMicrophoneUsageDescription` | record classes and meetings, walkie, talk to it | Without this text iOS kills the app when it asks for the microphone. |
| `NSCameraUsageDescription` | photo of the whiteboard, Pin QR | The same for the camera. |
| `NSPhotoLibraryUsageDescription` | send it photos and files | The + in the chat. |
| `NSLocalNetworkUsageDescription` | talk to your Pin and your computer on your Wi-Fi | Since iOS 14 the local network asks for permission. |
| `NSFaceIDUsageDescription` | open Ónix without typing the password again | Without this `verifyIdentity` crashes. |
| `NSAlarmKitUsageDescription` | so alarms and timers ring in silent or Focus mode | The text of the AlarmKit permission (see "Real alarms"). |
| `ITSAppUsesNonExemptEncryption` | `false` | It only uses the system's encryption (https): that way TestFlight does not ask about cryptography export on every build. |
| `UIBackgroundModes` | `audio` | So a recording or a walkie does not cut off when you lock the screen. |
| `UISupportedInterfaceOrientations` | only `Portrait` | The app is designed vertical. |
| `CFBundleURLTypes` | scheme `onix`, name `mx.gamz.onix` | To come back to the app with `onix://entrar?a=...` after Google in Safari. |

## The privacy curtain: SceneDelegate.swift

When you leave an app, iOS takes a picture of it for the app switcher. Banks cover the screen right before so that picture does not show your stuff, and Ónix does the same natively. `SceneDelegate.swift` has 187 lines: the curtain, `OnixViewController` and the alarms plugin.

- `scene(_:willConnectTo:)` builds the window with `OnixViewController` (a subclass of `CAPBridgeViewController` that registers the custom plugins) and passes everything to `SceneDelegateProxy.shared`, which is what Capacitor expects (including `openURLContexts` for `onix://`).

- `sceneWillResignActive` (you pull down Control Center, you open the app switcher) and `sceneDidEnterBackground` call `taparPantalla()`: a `.systemBackground` view (white in light mode, black in dark mode) with two 26 pt circles 22 pt apart in `.label`. They are the same eyes as the curtain in `bloqueo.js`.

- In `sceneDidEnterBackground` it also writes `UserDefaults.standard.set("1", forKey: "CapacitorStorage.onix_salio")`. It is the same key that `@capacitor/preferences` reads. It is done natively because when going to the background the JavaScript sometimes does not get to run anymore and the mark was lost.

- `sceneDidBecomeActive` removes it with a 0.2 s fade.

## nativa.js: what the page does differently inside the app

`arrancarNativa()` (30 lines) does nothing if it is not `Capacitor.isNativePlatform()`. Inside the app: it puts the `nativa` class on `<html>`; `StatusBar.setStyle(DEFAULT)`; it hides the keyboard's accessory bar (the little arrows and "OK", which do not show up in a native app); and it removes the launch screen with a 180 ms fade one frame after drawing (`requestAnimationFrame` plus 60 ms), so you do not see the empty WebView.

**The haptics policy** copies Apple's: it vibrates only when you flip a switch (`input type=checkbox`, `.interruptor`), when you change option in a segmented control (only if it was not the one already selected) and on things marked with `data-vibra` (start recording, delete). Never when you tap just any button or when you swipe. It listens to `click` and not `pointerdown`, so a finger that only passes over while scrolling does not vibrate. It uses `selectionChanged`, which is the "tick" of pickers; `vibrar()` is left for marked moments with a stronger `impact`.

## Real alarms: AlarmKit

A normal notification does not ring with the phone on silent, and Apple's critical alerts need a permission that Apple only gives to medical or safety apps. Since iOS 26 there is `AlarmKit`: apps can set alarms like the ones in Clock, which ring on silent, in Focus mode and locked, full screen with «Detener» ("Stop"). Ónix uses them with its own plugin, `OnixAlarmasPlugin`, which lives in `recursos/SceneDelegate.swift` (it is the only Swift file that PREPARAR.command copies and that is already in the project) and is registered in `OnixViewController.capacitorDidLoad()`.

1. Inicio (Home) asks for `/app/inicio` when the app opens, when you come back to it, and when you add or remove something. With that list, `sincronizarAlarmas()` (`app_cel/src/alarmas_ios.js`) builds the next 40: the Ónix id, the time corrected for the offset between the server clock and the phone clock, and a title («Se acabó el timer» ("Timer's up"), «Recordatorio: ...» ("Reminder: ...")).

2. If the list did not change since last time, it does nothing. If it changed, it calls `OnixAlarmas.sincronizar({alarmas})`.

3. The plugin asks for permission if it has never been asked (`requestAuthorization`, with the text from `NSAlarmKitUsageDescription`); without permission it schedules nothing. It drops anything less than 2 s away and keeps 40.

4. Each alarm gets a deterministic UUID: the first 16 bytes of the SHA-256 of `onix|<id>|<segundos>` with the version and variant bits of a version 5 UUID (it is not the RFC 4122 v5, which uses SHA-1: here the only thing that matters is that the same id and the same time always give the same UUID). If the time changes it is a different alarm. Whatever the iPhone has and Ónix no longer has is canceled (`AlarmManager.cancel`) and the new ones are scheduled with `.fixed(fecha)`.

5. Ajustes › Avisos y alarmas en tu cel (Settings › Notices and alarms on your phone) shows whether there is permission and asks for it again.

What it does not do yet: an alarm you set from the Pin gets scheduled on the iPhone the next time you open the app. Doing it instantly needs a silent push through APNs, and that requires the Apple Developer account. Meanwhile, Pushover stays on as a backup, so those alarms ring anyway.

## Installing, signing and what is missing for TestFlight

Today it is installed from Xcode with the **free signing** of a personal Apple ID: the provisioning profile lasts 7 days and after that the app will not open until you run it again from Xcode. It works for testing, not for giving it to anyone.

What is missing for TestFlight and the App Store (it is not in the code yet; this is the to-do list):

- **Apple Developer Program** (paid, yearly). Without it there is no TestFlight, no Sign in with Apple and no native push notifications.

- **Sign in with Apple**. App Store rule 4.8 asks you to offer an equivalent option when the app lets you sign in with Google. The portal already has it built (`/apple`, `/apple/vuelta`); it only shows up once its config exists in the secrets folder.

- **Deleting the account from the app** (rule 5.1.1(v)): already done (`/cuenta/eliminar`).

- **Face ID tied to the keychain**. Today Face ID is a curtain (see the next section). The right way is to store the session in the Keychain with a biometric access rule, so it cannot be read without your face.

- **APNs**. Today's notices are Web Push (`push.js`, `/sw.js`) and on iOS they only work with the app added to the home screen from Safari. Inside Capacitor's WKWebView there is no `PushManager`: the native app needs Apple notifications (APNs) with its .p8 key.
