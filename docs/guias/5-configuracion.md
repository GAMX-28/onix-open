*[English](../guides/5-settings.md)*

# 5. Configuración

Ónix lee dos archivos y junta lo que traen:

- `config.defaults.json`: los valores de fábrica. Viene en el repo; no lo edites.
- `config.json`: lo tuyo. Vive en tu carpeta de Ónix (`C:\dev\onix\config.json`, `~/dev/onix/config.json`; en la nube, `~/onix/config.json`), lo escribe la ventana de Ajustes y **nunca se sube a git**.

Casi todo se cambia desde **Ajustes** (en la compu) o desde la app del cel, y no hace falta abrir el archivo. Si lo editas a mano, pon solo lo que quieres cambiar, revisa que siga siendo JSON válido (comillas dobles, comas entre valores) y reinicia Ónix:

```powershell
cd C:\dev\onix
.\REINICIAR.bat
```

```bash
cd ~/dev/onix
bash REINICIAR_MAC.command
```

Un ejemplo de `config.json` chico:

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

## Cómo te escucha

| Llave | De fábrica | Qué hace |
| --- | --- | --- |
| `nombre` | `"Ónix"` | Cómo se llama. Si se lo cambias, cambia también `palabras_activacion` |
| `palabras_activacion` | `["onix", "onyx", "ónix", "onis", "unix"]` | Lo que cuenta como su nombre, incluido cómo lo podría escuchar mal |
| `atajo` | `"ctrl+alt+space"` | El atajo para hablarle |
| `silencio_fin` | `0.75` | Segundos de silencio para dar tu orden por terminada. Súbelo si te corta cuando hablas pausado |
| `vad_agresividad` | `2` | Qué tan estricto es para separar tu voz del ruido (de 0 a 3) |
| `interrumpir_hablando` | `true` | Poder callarlo diciendo su nombre mientras habla |
| `followup_automatico` | `true` | Después de contestarte deja el micro abierto unos segundos para seguir sin repetir su nombre |
| `segundos_followup` | `6` | Cuántos segundos deja abierto ese micro |
| `modelo_whisper` | `"auto"` | `large-v3-turbo` con NVIDIA y `small` sin ella; puedes forzar `base`, `small` o `medium` |

## Cómo te habla

| Llave | De fábrica | Qué hace |
| --- | --- | --- |
| `habla` | `"breve"` | `callado` no dice nada (todo queda escrito), `breve` solo dice lo que le preguntas en una frase, `platicador` dice todo. También por voz: «habla menos», «habla más» |
| `voz` | `"es-MX-DaliaNeural"` | La voz de Microsoft: `es-MX-DaliaNeural` o `es-MX-JorgeNeural`. Necesita internet |
| `velocidad_voz` | `"+8%"` | Qué tan rápido habla |
| `tono` | `"casual"` | `respetuoso` (de usted), `casual` o `compa` (bien relajado) |
| `usuario` | `""` | Tu nombre |
| `sobre_mi` | `""` | Algo sobre ti que el cerebro tiene presente |

## El cerebro

| Llave | De fábrica | Qué hace |
| --- | --- | --- |
| `api_key` | `""` | Tu API key de Claude (`sk-ant-api...`) o el token de `claude setup-token` (`sk-ant-oat...`). Vacía, Ónix usa tu sesión de Claude Code |
| `api_key_en_tareas` | `true` | Con `false`, los trabajos largos se quedan con tu plan aunque haya API key |
| `cerebro` | `"auto"` | `auto`: Haiku para órdenes cortas y Sonnet para lo que hay que pensar. `rapido`: siempre Haiku. `potente`: siempre Sonnet |
| `modelo` | `"sonnet"` | El modelo para lo que hay que pensar (`sonnet` u `opus`) |
| `modelo_tareas` | `"opus"` | Con qué hace documentos y tareas largas (`sonnet` u `opus`; Opus gasta más de tu plan) |
| `modelo_corregir` | `"haiku"` | El corrector de ortografía (`haiku` o `sonnet`) |
| `modelo_resumenes` | `"haiku"` | Con qué resume tus grabaciones |
| `estilo_tareas` | un texto | El formato de los documentos que arma (títulos, citas, listas). Cámbialo por el de tu escuela |
| `filtrar_ruido` | `true` | Lo que el micro levanta de una plática y no suena a orden no se manda a Claude |
| `avisos_uso` | `true` | Te avisa cuando tu uso de Claude llega al 80, 90 y 95 % de la semana |
| `pasos_compu` | `150` | Cuántos pasos puede dar cuando usa tu compu en una tarea larga (de 10 a 400) |

## La isla

| Llave | De fábrica | Qué hace |
| --- | --- | --- |
| `mostrar` | `"siempre"` | `siempre`, `hover` (al pasar el mouse) u `oculto` |
| `tamano` | `"mediano"` | `chico`, `mediano` o `grande` |
| `tema` | `"oscuro"` | `sistema`, `claro` u `oscuro` |
| `posicion` | `"arriba-centro"` | Dónde sale |
| `segunda_compu` | `false` en Windows, `true` en la Mac | Si esta compu es de respaldo de otra. Ponlo en `false` si la Mac es tu compu principal |

## Tus cosas

| Llave | De fábrica | Qué hace |
| --- | --- | --- |
| `apps` | YouTube, WhatsApp, Spotify... | Atajos propios: nombre como se lo dices, y el programa o el enlace |
| `carpetas_proyectos` | `[]` | Carpetas donde viven tus proyectos; cada subcarpeta cuenta como proyecto (para Claude Code, la terminal y tus horas). Por ejemplo `["C:/dev"]` |
| `importantes` | `[]` | Contactos que van primero en «¿quién me escribió?» |
| `contar_horas` | `true` | Cuenta tus horas por proyecto en `Escritorio\Ónix\Horas.xlsx`. Solo guarda tiempos, no lo que ves |
| `enfoque_bloquear` | YouTube, TikTok, Instagram... | Lo que el modo estudio te cierra si lo abres |
| `grabar_max_horas` | `4` | Una grabación se para sola a esta hora |
| `idioma_grabaciones` | `"es"` | El idioma de tus grabaciones |
| `avisar_al_cel_si_no_estoy_min` | `3` | Minutos sin tocar la compu para que los avisos te lleguen al cel |
| `audio_al_cel` | `"pedido"` | Cuando le escribes desde la app, si además te contesta con audio: `pedido` (si se lo pides) o `siempre` |
| `segundos_para_cancelar_mensaje` | `3` | El tiempo para cancelar un WhatsApp o un correo antes de que salga |
| `puerto` | `8765` | El puerto local de Ónix (avisos de Claude Code, Spotify). No lo cambies si no sabes para qué |
| `pin` | `{"activo": false, "puerto": 8766}` | El puente del Pin. `"firmware_dir"` dice dónde está el firmware para que Ónix lo compile ([guía 4](4-pin.md)) |
| `plan_semana` | prendido | Los domingos a las 7 pm reparte tus entregas de Canvas en los huecos de tu calendario. `entre_semana` y `fin_de_semana` son tus horarios para estudiar |
| `gamz.seguimiento` | `true` | Recordatorios de seguimiento a prospectos de un negocio, entre semana a las 10. Si no lo usas, ponlo en `false` |
| `compras`, `pedidos` | apagados | Módulos que vienen apagados |

No toques `config_version` ni `bienvenida_hecha`: los maneja Ónix.

## Contactos de WhatsApp

`contactos.json` vive junto a `config.json` y tampoco se sube a git. Es el nombre como se lo vas a decir y el número con lada, sin `+` ni espacios (en México, `52` y los 10 dígitos):

```json
{
  "mamá": "524420000001",
  "Rodrigo": "525500000002"
}
```

También se llena en **Ajustes › Cuenta › Contactos de WhatsApp**, desde la app, o por voz: «guarda a Ana, 442 000 0001».

## Tu nube: `nube.json`

El servidor de tu nube tiene su propio archivo, `/opt/onix-nube/nube.json`. Lo crea el panel la primera vez con claves al azar, solo lo lee el usuario `onix` y **nunca se sube a git**. Para verlo: `sudo cat /opt/onix-nube/nube.json`.

| Llave | Qué es |
| --- | --- |
| `token` | Con lo que tus compus y la Ónix de la nube le hablan al panel. Tus compus lo reciben solas al conectarlas con un código |
| `clave_panel` | La contraseña de tu app y del panel |
| `url_publica` | Tu dirección en internet (`https://onix.tu-dominio.com`). La pone `publicar_cloudflare.sh` |
| `totp_secreto` | La clave de tu app autenticadora. La pone `totp.py activar` y la quita `totp.py quitar`. Sin ella, desde internet no se puede entrar |
| `puerto` | `8780`, el puerto por dentro del panel. El túnel de Cloudflare apunta ahí |

Si lo cambias a mano, reinicia el panel con `sudo systemctl restart onix-nube`.

## Variables de entorno

Casi nunca hacen falta. Las que sí se usan:

| Variable | Dónde | Qué hace |
| --- | --- | --- |
| `ZONA_HORARIA` | al correr `instalar_servidor.sh` | La zona del servidor (de fábrica `America/Mexico_City`) |
| `CON_TAILSCALE=1` | al correr `instalar_servidor.sh` | Instala además Tailscale (opcional, [guía 2](2-nube-propia.md#opcional-tailscale)) |
| `ONIX_NUBE_HOST` | en tus compus | La IP pública de tu nube, si no la guardaste en `~/.onix/nube_host` |
| `ONIX_NUBE_SSH` | en tus compus | Con qué `usuario@host` entra Ónix por SSH a tu nube (de fábrica `ubuntu@` y tu IP) |
| `SERVIDOR` | en los `.command` de la Mac | Con qué `usuario@host` entra ese script (de fábrica `dueno@` y tu IP) |
| `ONIX_MULTIUSUARIO=1` | en la nube y las compus | Solo si hosteas la Ónix de otras personas en tu servidor. En tu propia Ónix no la pongas: con ella, una compu conectada por token se toma como de otra persona |

## Servicios opcionales

Nada de esto es necesario para que Ónix funcione. Cada uno se conecta desde **Ajustes › Cuenta** en tu compu o desde **Ajustes** en la app, donde cada clave trae su guía paso a paso. La contraseña de app de Gmail no se guarda en `config.json`: va al Administrador de credenciales de Windows, al Llavero de la Mac o, en la nube, a un archivo que solo tu usuario lee. Las demás claves (Pushover, Azure, tu API key) sí quedan en `config.json`, y por eso ese archivo nunca se sube a git.

### Alarmas en tu cel (Pushover o ntfy)

Las notificaciones de la app son normales. Para que una alarma suene como alarma, aunque tengas el cel en silencio:

- **iPhone, Pushover** (30 días gratis y luego un solo pago de unos 5 dólares). Instala Pushover y crea tu cuenta; tu *User Key* sale en la app. En https://pushover.net/apps/build crea una app «Ónix» y copia su *API Token*. Pega las dos en Ajustes (se guardan en `pushover.usuario` y `pushover.token`). En los ajustes de Pushover prende **Critical Alerts** y toca **Probar alarma**.
- **Android, ntfy** (gratis). Instala ntfy, toca **+** y suscríbete al tema que sale en **Ajustes › Cuenta** (Ónix lo crea al azar en `ntfy.tema`). En los ajustes de ntfy prende que siga sonando en prioridad máxima y toca **Probar alarma**.

Un «Ya» (en el cel, en la app, en la isla o diciéndolo) calla todas las alarmas que estén sonando.

### Voces de Azure

Las voces de Microsoft salen gratis por Edge, pero con una clave de Azure Speech van por tu propia cuenta. Crea un recurso de Voz en https://portal.azure.com con el plan gratis (F0), copia **KEY 1** y la región (por ejemplo `eastus`), y pégalas en Ajustes. Quedan en `azure_voz.clave` y `azure_voz.region`.

### Canvas

Ónix lee Canvas con el feed del calendario, sin token (muchas escuelas no dejan crearlos): en Canvas entra a **Calendario**, abajo a la derecha **Feed del calendario**, y copia el enlace. Pégalo en **Ajustes › Cuenta › Tec (Canvas)** (queda en `canvas.ical`). Con eso Ónix te dice qué tienes que entregar, te avisa un día antes de cada entrega y lo agrega al resumen de la mañana. No gasta nada de Claude.

### Gmail y Google Calendar

- **Gmail:** necesitas la verificación en dos pasos prendida. En https://myaccount.google.com/apppasswords crea una contraseña de app llamada «Ónix» y pégala en Ajustes con tu correo (`gmail.correo`). Ónix ve tus correos sin leer sin marcarlos como leídos, busca en tu correo y puede mandar correos con 3 segundos para cancelar.
- **Calendar:** en Google Calendar (en la compu), **Configuración › tu calendario › Integrar el calendario**, copia la **Dirección secreta en formato iCal** y pégala en Ajustes (`calendario.ical`). No la compartas: con ella se ve tu calendario.

### Spotify

1. En https://developer.spotify.com/dashboard crea una app.
2. En **Redirect URIs** agrega `http://127.0.0.1:8765/spotify`.
3. Palomea **Web API** y guarda.
4. Copia el **Client ID** y pégalo en Ajustes (`spotify.client_id`).
5. Dile a Ónix «conecta Spotify» y entra con tu cuenta.

### Otros

- **Separar voces en tus grabaciones:** un token de Hugging Face (empieza con `hf_`) con acceso al modelo `pyannote/speaker-diarization-community-1`.
- **Llamadas por teléfono:** una clave de Bland (`bland.clave`). Bland cobra por minuto.
