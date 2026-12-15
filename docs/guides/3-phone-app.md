*[Español](../guias/3-app-del-cel.md)*

# 3. The phone app

The phone app is an installable web page (PWA) served by your own cloud. It doesn't come from any store and there's nothing else to install on your phone: you open it in the browser, add it to your home screen and from there it opens like any app. The code is in `app_cel/`, and already built in `nube/app.html`.

Before you start you need:

- Your cloud running and open with your domain ([guide 2](2-own-cloud.md), steps 6 and 7).
- Your address: `https://onix.tu-dominio.com`.
- Your password: the `clave_panel` from `/opt/onix-nube/nube.json`.
- Your authenticator app with the Ónix account already added (guide 2, step 7). Every time you log in from the internet, it asks you for the 6-digit code that shows up there.

## Opening and installing it

### iPhone

1. Open `https://onix.tu-dominio.com` in **Safari** (not in Chrome: on iPhone only Safari lets you keep it as an app).
2. Log in with your password and the code from your authenticator app. The session lasts 180 days on that phone.
3. Tap **Share** (the little square with the arrow) › **Add to Home Screen** › **Add**.
4. Close it and open it from the new icon. From there on it behaves like an app and can send you notifications.

### Android

1. Open `https://onix.tu-dominio.com` in **Chrome** and log in with your password and the code from your authenticator app.
2. In the three-dot menu, tap **Add to Home screen** (or **Install app**, depending on your version).
3. Open it from the icon.

### On your computer

Open the same address in Chrome or Edge and log in the same way. To the right of the address bar there's the install icon (a little screen with an arrow). It stays as an app in the Start menu or in Launchpad.

## The first time

The first time you log in there's a welcome of a few screens: your name, your city (for the weather), your assistant's name, how it talks to you (respetuoso (formal), casual or de compas (like a buddy)) and with which voice. Each answer is saved when you move on, and you can change everything later in **Ajustes** (Settings).

If at some step it offers to download the installer for your computer, skip it: in a self-hosted install the computer is installed from the repo ([guide 1](1-computer.md)) and connects with a code (below).

## Connecting it to your Ónix

The app already is your Ónix: it talks to your cloud, and your cloud passes what you ask for to whichever computer is on. What's left to connect:

- **Your computer.** In **Ajustes › Tus compus › Agregar compu** (Settings › Your computers › Add computer) ask for a 6-digit code and enter it on your computer, in Ónix › **Ajustes › Cuenta** (Settings › Account) or **General › Mi nube** (General › My cloud), along with your address without `https://`. Your computer talks to your cloud over HTTPS, without installing anything else. The full steps are in [guide 2, step 9](2-own-cloud.md#step-9-connect-your-computer-to-your-cloud).
- **Your Claude for the cloud.** If you didn't log in to Claude Code on the server, go to **Ajustes › Tu cuenta de Claude** (Settings › Your Claude account) and paste the token from `claude setup-token` (it starts with `sk-ant-oat01-`) or an API key. Without that, when all your computers are off the cloud has nothing to think with, and it tells you so.
- **Notifications.** In **Ajustes › Avisos** (Settings › Notifications), turn on **Avisos en este cel** (Notifications on this phone) and tap **Probar un aviso** (Test a notification). On iPhone it only works if you opened the app from the home screen icon.

The keys you paste into the app (Pushover, Gmail, Calendar, Canvas, Spotify, Azure, your Claude) only go one way: the phone sends them and Ónix stores them; they never come back to the phone, the app only knows whether one is already set. Your computers get them on their own within a few minutes.

## What you can do

There are six tabs at the bottom:

| Tab | What's there |
| --- | --- |
| **Inicio** (Home) | What Ónix sends you without you asking: permissions with **Permitir** (Allow) and **Negar** (Deny), ringing alarms with **Ya** (Stop) and **10 min más** (10 more min), «Te mandé» ("I sent you": the files, screenshots, PDFs and audio you ask it to send «al cel» (to your phone), deleted after 7 days), notifications from Claude Code and about your assignments, and your Mensajes (Messages) |
| **Grabaciones** (Recordings) | Your recorded classes and meetings (from the computer, the Pin or the phone), with their transcription, their notes, and the option to download them as Word or PDF |
| **Pin** | Connecting a Pin, choosing its watch faces and their order, and the Walkie (voice notes from Pin to Pin) |
| **Tu vida** (Your life) | Expenses and budget, food, health, habits, reminders and notes |
| **Ónix** | The chat: you type or talk to it the same way as to the island. The first of your computers that's on answers or, if none is, your cloud |
| **Ajustes** | Your assistant and its voice, your keys, notifications, **Tus compus** (order, restart, update, remove), the Pin and app options |

Some things worth turning on:

- **Claude Code permissions on your phone.** If a Claude Code session asks you for permission and you haven't touched the computer for 2 minutes, it reaches the app with **Permitir** and **Negar**. You change this in Ónix, **Ajustes › General** (2 minutes, 5 or never). For it to work while you're out, the computer has to be on and not go to sleep.
- **Daily summary.** Every morning (7:30 by default) you get the weather, your to-dos and how your Claude usage is going. You change the time in Ónix, **Ajustes › Rutinas** (Settings › Routines).
- **Alarms that actually ring.** The app's notifications are normal notifications. For an alarm to ring even with your phone on silent, use Pushover on iPhone or ntfy on Android ([guide 5](5-settings.md#alarms-on-your-phone-pushover-or-ntfy)).

## If you change the app's code

The app is built with React and Vite into a single file (`dist/index.html`). To build it and test it with sample data, without touching anything real:

```bash
cd ~/dev/onix/app_cel
npm install
npm run build
python3 falso.py
```

And open http://127.0.0.1:8790. When it's ready, put it where your cloud serves it:

```bash
cd ~/dev/onix/app_cel
cp dist/index.html ../nube/app.html
```

Then upload the change to your cloud and run `sudo /usr/local/sbin/onix-admin panel` there ([guide 2](2-own-cloud.md#updating-your-cloud)). Before touching any screen, read [docs/DESIGN.md](../DESIGN.md).
