*[Español](../como-funciona/14-face-id.md)*

# Face ID like a bank app

*Text from version 4.16 (October 25, 2026), checked on November 20 against 5.20: without Telegram, with the counts up to date and with every file name and function name checked in the code. What changed after that, up to 5.77, is in "From 4.16 to 5.24" and "From 5.25 to 5.77". Since November 4 there are also passkeys in the portal.*

«Mantener sesión con Face ID» ("Keep me signed in with Face ID"): your session stays open and the app asks for Face ID when you open it. It is the same file in two places: `app_cel/src/bloqueo.js` (imported by `main.jsx`) and `nube/bloqueo.js`, which `portal.py` puts in every portal page. `servidor.py` does not need it on its sign-in screen because there is nothing to cover there yet. Outside the native app (Safari, the home screen app) it does nothing: the first line checks `Capacitor.isNativePlatform()` and that `Preferences` exists.

**Why Preferences and not localStorage.** The portal and your Ónix are different origins (another port on the same name with Tailscale, another name with Cloudflare): each one has its own `localStorage`. `Preferences` stores in the app's `UserDefaults`, which is a single one for all pages. That way what you turn on in the portal works in your Ónix, and `SceneDelegate` can write the same key from Swift.

| Key (`CapacitorStorage.*`) | Values | Who writes it |
| --- | --- | --- |
| `onix_bloqueo` | `"1"` on, `"0"` off, empty = never touched | `activar()`, `apagar()` and `encendido()` the first time |
| `onix_salio` | `"1"` the app went to the background, `"0"` you already got past the lock | `pause` in JS and `sceneDidEnterBackground` in Swift; `quitar()` sets it back to 0 |
| `onix_visto` | milliseconds of the last time the app was on screen and not locked | `marcar()` every 10 s with the app visible and no curtain; `quitar()` |

1. **On by default.** `encendido()` reads `onix_bloqueo`. If it has never been touched and the phone has Face ID, Touch ID or a passcode (`isAvailable({useFallback: true})`), it saves it as `"1"`. Like banks: it comes turned on.

2. **On open** (`revisar()` runs when the page loads): if it is on and `onix_salio` is `"1"`, or there is no `onix_visto`, or more than 60 s (`LIM`) have passed since `onix_visto`, it puts up the curtain and asks for Face ID. If not, it removes the curtain if there was one. Moving from the portal to your Ónix inside the app reloads the page but does not count as leaving: `onix_salio` stays at 0 and `onix_visto` is from a few seconds ago.

3. **When you leave** (`pause`): `onix_salio = "1"` and, if it is on, it puts up the curtain **without** asking for Face ID, so the picture in the app switcher comes out covered. The native curtain in `SceneDelegate` does the same an instant earlier.

4. **When you come back** (`resume`): `revisar()` again. Since `onix_salio` was left at 1, every return asks for Face ID; there is no grace minute after leaving (it is access to your computer). The 60 s only count when no exit was recorded, for example if the app was closed without `pause` running.

5. **The curtain** (`mostrar()`): a `div position: fixed; inset: 0` with the maximum `z-index`, hung from `<html>` (not from the `<body>` that React controls), white or black background depending on the mode, the two 26 px eyes and «Desbloquear» (the button that lifts the lock). `pedir()` calls `verifyIdentity` with `useFallback: true` (if Face ID fails it lets you use the phone passcode); a `pidiendo` flag prevents two dialogs on top of each other.

6. **Lifting the lock** (`quitar()`): the curtain fades out in 0.2 s, it vibrates with `notification(SUCCESS)`, and `onix_visto = ahora` and `onix_salio = "0"` are saved.

`window.OnixBloqueo` exposes `disponible()`, `estado()`, `activar()` and `apagar()`. They are used by the «Mantener sesión con Face ID» switch on the portal's sign-in and sign-up screens (it only shows up if the phone has biometrics; on submit, if it is checked and was not already on, it asks for Face ID before going on) and by the «Face ID al abrir» ("Face ID on open") row in Tu cuenta (Your account). `activar()` always asks for Face ID first: you cannot turn it on without proving it works.

> **What it protects and what it does not.** It protects against someone who grabs your phone while it is not locked and opens Ónix, and against the picture in the app switcher. **It is not cryptographic yet**: the session lives in the WKWebView cookies (`onix_portal` and `onix_panel`) and `onix_bloqueo` is a value in `UserDefaults`. Whoever could read the app's storage (an unencrypted backup, a jailbroken phone) would have the session without going through Face ID. The right way, and it is on the TestFlight list, is to store a secret in the keychain with `kSecAccessControlBiometryCurrentSet` and have the server ask for it: without your face, the secret does not leave the Secure Enclave.
