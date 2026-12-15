*[Español](../guias/5-configuracion.md)*

# 5. Settings

Ónix reads two files and merges what's in them:

- `config.defaults.json`: the factory defaults. It comes in the repo; don't edit it.
- `config.json`: your settings. It lives in your Ónix folder (`C:\dev\onix\config.json`, `~/dev/onix/config.json`; on the cloud, `~/onix/config.json`), the **Ajustes** (Settings) window writes it and it **never gets pushed to git**.

Almost everything can be changed from **Ajustes** (on the computer) or from the phone app, and you don't need to open the file. If you edit it by hand, put in only what you want to change, check that it's still valid JSON (double quotes, commas between values) and restart Ónix:

```powershell
cd C:\dev\onix
.\REINICIAR.bat
```

```bash
cd ~/dev/onix
bash REINICIAR_MAC.command
```

An example of a small `config.json`:

```json
{
  "usuario": "Ana",
  "habla": "breve",
  "voz": "es-MX-JorgeNeural",
  "modelo_tareas": "sonnet",
  "carpetas_proyectos": ["C:/dev"],
  "apps": { "notion": "https://www.notion.so" }
}
```

## How it listens to you

| Key | Default | What it does |
| --- | --- | --- |
| `nombre` | `"Ónix"` | Its name. If you change it, also change `palabras_activacion` |
| `palabras_activacion` | `["onix", "onyx", "ónix", "onis", "unix"]` | What counts as its name, including how it might mishear it |
| `atajo` | `"ctrl+alt+space"` | The shortcut to talk to it |
| `silencio_fin` | `0.75` | Seconds of silence before your command counts as finished. Raise it if it cuts you off when you talk slowly |
| `vad_agresividad` | `2` | How strict it is at separating your voice from noise (from 0 to 3) |
| `interrumpir_hablando` | `true` | Being able to cut it off by saying its name while it's talking |
| `followup_automatico` | `true` | After answering you, it leaves the mic open for a few seconds so you can keep going without repeating its name |
| `segundos_followup` | `6` | How many seconds it leaves that mic open |
| `modelo_whisper` | `"auto"` | `large-v3-turbo` with NVIDIA and `small` without it; you can force `base`, `small` or `medium` |

## How it talks to you

| Key | Default | What it does |
| --- | --- | --- |
| `habla` | `"breve"` | `callado` (quiet) says nothing (everything stays in writing), `breve` (brief) only says what you asked in one sentence, `platicador` (chatty) says everything. Also by voice: «habla menos» ("talk less"), «habla más» ("talk more") |
| `voz` | `"es-MX-DaliaNeural"` | The Microsoft voice: `es-MX-DaliaNeural` or `es-MX-JorgeNeural`. Needs internet |
| `velocidad_voz` | `"+8%"` | How fast it talks |
| `tono` | `"casual"` | `respetuoso` (respectful, uses the formal «usted»), `casual` or `compa` (very relaxed, like a buddy) |
| `usuario` | `""` | Your name |
| `sobre_mi` | `""` | Something about you that the brain keeps in mind |

## The brain

| Key | Default | What it does |
| --- | --- | --- |
| `api_key` | `""` | Your Claude API key (`sk-ant-api...`) or the token from `claude setup-token` (`sk-ant-oat...`). If it's empty, Ónix uses your Claude Code session |
| `api_key_en_tareas` | `true` | With `false`, long jobs stay on your plan even if there's an API key |
| `cerebro` | `"auto"` | `auto`: Haiku for short commands and Sonnet for things that need thinking. `rapido` (fast): always Haiku. `potente` (strong): always Sonnet |
| `modelo` | `"sonnet"` | The model for things that need thinking (`sonnet` or `opus`) |
| `modelo_tareas` | `"opus"` | What it uses for documents and long tasks (`sonnet` or `opus`; Opus uses more of your plan) |
| `modelo_corregir` | `"haiku"` | The spell checker (`haiku` or `sonnet`) |
| `modelo_resumenes` | `"haiku"` | What it uses to summarize your recordings |
| `estilo_tareas` | a text | The format of the documents it makes (headings, citations, lists). Change it to your school's |
| `filtrar_ruido` | `true` | What the mic picks up from a conversation and doesn't sound like a command isn't sent to Claude |
| `avisos_uso` | `true` | Lets you know when your Claude usage reaches 80, 90 and 95 % of the week |
| `pasos_compu` | `150` | How many steps it can take when it uses your computer in a long task (from 10 to 400) |

## The island

| Key | Default | What it does |
| --- | --- | --- |
| `mostrar` | `"siempre"` | `siempre` (always), `hover` (when you move the mouse over it) or `oculto` (hidden) |
| `tamano` | `"mediano"` | `chico` (small), `mediano` (medium) or `grande` (large) |
| `tema` | `"oscuro"` | `sistema` (system), `claro` (light) or `oscuro` (dark) |
| `posicion` | `"arriba-centro"` | Where it shows up |
| `segunda_compu` | `false` on Windows, `true` on the Mac | Whether this computer is a backup for another one. Set it to `false` if the Mac is your main computer |

## Your things

| Key | Default | What it does |
| --- | --- | --- |
| `apps` | YouTube, WhatsApp, Spotify... | Your own shortcuts: the name the way you say it, and the program or the link |
| `carpetas_proyectos` | `[]` | Folders where your projects live; each subfolder counts as a project (for Claude Code, the terminal and your hours). For example `["C:/dev"]` |
| `importantes` | `[]` | Contacts that go first in «¿quién me escribió?» ("who wrote to me?") |
| `contar_horas` | `true` | Counts your hours per project in `Escritorio\Ónix\Horas.xlsx` (on your Desktop). It only saves times, not what you look at |
| `enfoque_bloquear` | YouTube, TikTok, Instagram... | What study mode closes if you open it |
| `grabar_max_horas` | `4` | A recording stops on its own after this many hours |
| `idioma_grabaciones` | `"es"` | The language of your recordings |
| `avisar_al_cel_si_no_estoy_min` | `3` | Minutes without touching the computer before notifications go to your phone |
| `audio_al_cel` | `"pedido"` | When you write to it from the app, whether it also answers with audio: `pedido` (if you ask for it) or `siempre` (always) |
| `segundos_para_cancelar_mensaje` | `3` | The time you have to cancel a WhatsApp or an email before it goes out |
| `puerto` | `8765` | Ónix's local port (Claude Code notifications, Spotify). Don't change it unless you know why |
| `pin` | `{"activo": false, "puerto": 8766}` | The Pin bridge. `"firmware_dir"` says where the firmware is so Ónix can build it ([guide 4](4-pin.md)) |
| `plan_semana` | on | On Sundays at 7 pm it spreads your Canvas assignments across the free gaps in your calendar. `entre_semana` (weekdays) and `fin_de_semana` (weekend) are your study hours |
| `gamz.seguimiento` | `true` | Follow-up reminders for a business's prospects, on weekdays at 10. If you don't use it, set it to `false` |
| `compras`, `pedidos` | off | Modules (purchases, orders) that come turned off |

Don't touch `config_version` or `bienvenida_hecha`: Ónix handles them.

## WhatsApp contacts

`contactos.json` lives next to `config.json` and doesn't get pushed to git either. It's the name the way you're going to say it and the number with the country code, without `+` or spaces (in Mexico, `52` and the 10 digits):

```json
{
  "mamá": "524420000001",
  "Rodrigo": "525500000002"
}
```

You can also fill it in from **Ajustes › Cuenta › Contactos de WhatsApp** (Settings › Account › WhatsApp contacts), from the app, or by voice: «guarda a Ana, 442 000 0001» ("save Ana, 442 000 0001").

## Your cloud: `nube.json`

Your cloud's server has its own file, `/opt/onix-nube/nube.json`. The panel creates it the first time with random secrets, only the `onix` user can read it and it **never gets pushed to git**. To see it: `sudo cat /opt/onix-nube/nube.json`.

| Key | What it is |
| --- | --- |
| `token` | What your computers and the cloud's Ónix use to talk to the panel. Your computers get it on their own when you connect them with a code |
| `clave_panel` | The password for your app and the panel |
| `url_publica` | Your address on the internet (`https://onix.tu-dominio.com`). `publicar_cloudflare.sh` sets it |
| `totp_secreto` | Your authenticator app's key. `totp.py activar` sets it and `totp.py quitar` removes it. Without it, nobody can get in from the internet |
| `puerto` | `8780`, the panel's internal port. The Cloudflare tunnel points there |

If you change it by hand, restart the panel with `sudo systemctl restart onix-nube`.

## Environment variables

You almost never need them. The ones that are used:

| Variable | Where | What it does |
| --- | --- | --- |
| `ZONA_HORARIA` | when running `instalar_servidor.sh` | The server's time zone (default `America/Mexico_City`) |
| `CON_TAILSCALE=1` | when running `instalar_servidor.sh` | Also installs Tailscale (optional, [guide 2](2-own-cloud.md#optional-tailscale)) |
| `ONIX_NUBE_HOST` | on your computers | Your cloud's public IP, if you didn't save it in `~/.onix/nube_host` |
| `ONIX_NUBE_SSH` | on your computers | Which `usuario@host` Ónix uses to log in to your cloud over SSH (default `ubuntu@` and your IP) |
| `SERVIDOR` | in the Mac `.command` scripts | Which `usuario@host` that script logs in as (default `dueno@` and your IP) |
| `ONIX_MULTIUSUARIO=1` | on the cloud and the computers | Only if you host other people's Ónix on your server. Don't set it on your own Ónix: with it, a computer connected by token is treated as someone else's |

## Optional services

None of this is needed for Ónix to work. Each one is connected from **Ajustes › Cuenta** (Settings › Account) on your computer or from **Ajustes** in the app, where each key comes with its own step-by-step guide. The Gmail app password isn't saved in `config.json`: it goes to the Windows Credential Manager, the Mac Keychain or, on the cloud, a file only your user can read. The other keys (Pushover, Azure, your API key) do stay in `config.json`, and that's why that file never gets pushed to git.

### Alarms on your phone (Pushover or ntfy)

The app's notifications are normal notifications. For an alarm to ring like an alarm, even with your phone on silent:

- **iPhone, Pushover** (30 days free and then a one-time payment of about 5 dollars). Install Pushover and create your account; your *User Key* shows up in the app. At https://pushover.net/apps/build create an app called «Ónix» and copy its *API Token*. Paste both into Ajustes (they're saved in `pushover.usuario` and `pushover.token`). In Pushover's settings turn on **Critical Alerts** and tap **Probar alarma** (Test alarm).
- **Android, ntfy** (free). Install ntfy, tap **+** and subscribe to the topic shown in **Ajustes › Cuenta** (Ónix creates it at random in `ntfy.tema`). In ntfy's settings turn on the option to keep ringing at max priority and tap **Probar alarma**.

A «Ya» ("stop"), on the phone, in the app, in the island or said out loud, silences all the alarms that are ringing.

### Azure voices

The Microsoft voices are free through Edge, but with an Azure Speech key they go through your own account. Create a Speech resource at https://portal.azure.com with the free plan (F0), copy **KEY 1** and the region (for example `eastus`), and paste them into Ajustes. They're saved in `azure_voz.clave` and `azure_voz.region`.

### Canvas

Ónix reads Canvas through the calendar feed, without a token (many schools don't let you create one): in Canvas go to **Calendar**, at the bottom right **Calendar Feed**, and copy the link. Paste it into **Ajustes › Cuenta › Tec (Canvas)** (Settings › Account › Tec (Canvas)) (it's saved in `canvas.ical`). With that, Ónix tells you what you have to turn in, reminds you a day before each due date and adds it to the morning summary. It doesn't use any Claude.

### Gmail and Google Calendar

- **Gmail:** you need 2-Step Verification turned on. At https://myaccount.google.com/apppasswords create an app password called «Ónix» and paste it into Ajustes with your email address (`gmail.correo`). Ónix sees your unread emails without marking them as read, searches your email and can send emails with 3 seconds to cancel.
- **Calendar:** in Google Calendar (on the computer), **Settings › your calendar › Integrate calendar**, copy the **Secret address in iCal format** and paste it into Ajustes (`calendario.ical`). Don't share it: anyone with it can see your calendar.

### Spotify

1. At https://developer.spotify.com/dashboard create an app.
2. In **Redirect URIs** add `http://127.0.0.1:8765/spotify`.
3. Check **Web API** and save.
4. Copy the **Client ID** and paste it into Ajustes (`spotify.client_id`).
5. Tell Ónix «conecta Spotify» ("connect Spotify") and log in with your account.

### Other

- **Separating voices in your recordings:** a Hugging Face token (it starts with `hf_`) with access to the `pyannote/speaker-diarization-community-1` model.
- **Phone calls:** a Bland key (`bland.clave`). Bland charges per minute.
