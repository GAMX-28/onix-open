# Cómo suenan las alarmas, timers y recordatorios

## Quién suena

- **Tuyo (Alex):** la agenda es una sola para la PC, la Mac y la nube (`EV.compartido("agenda:v1")`). Suena la compu
  que atiende: la PC si está prendida; si no, la Mac de relevo; si no, la nube. Antes de sonar se aparta en la nube
  (`sono-r:<id>`), así que nunca sale doble aunque se cambie de compu a la mitad.
- **Cliente (Rodrigo):** su nube es `onix-asistente@slug` (su propia carpeta y config en `/home/onix-slug/onix`).
  Si su PC está prendida (latido por el túnel), suena su PC; si no, su nube.

## A dónde llega

| Qué | Dónde |
|---|---|
| Alarma o timer, estás en la PC | Suena en la PC (y en el Pin). Al cel solo si la pediste «en mi cel» o desde la app |
| Alarma o timer, no estás (o en la nube) | Pushover de emergencia (prioridad 2, repite cada 30 s, 15 min) + aviso de la app; en Inicio sale con «Ya» y «10 min más» |
| Recordatorio | Aviso de la app con «10 min más» y «Listo» + Pushover normal (prioridad 0). Se apaga con `"pushover": {"recordatorios": false}` |
| Lo de Tu vida (cumpleaños, medicinas, citas, vencimientos) | Siempre al cel, aunque estés en la PC |

«Ya» en Pushover, en la app, en la isla o en el Pin calla todo (también cancela el recibo de Pushover).

## Las llaves de Pushover

- Puestas en la **app**: se guardan en la nube y de ahí pasan solas a tu PC (y a la PC de un cliente) y a tu Mac,
  sin preguntar (solo hacen sonar tu cel). Antes la PC de un cliente esperaba un «sí» que nadie veía y sus alarmas
  nunca llegaban a Pushover.
- Puestas en la **ventana de Ajustes de la PC**: suben solas a la nube (`/api/clave_pc`, con el token de la compu),
  para que también suene cuando atiende la nube o la Mac.
- Al guardarlas se revisan con Pushover (`users/validate.json`): si una está mal, la app lo dice y no se guarda. Si
  Pushover las acepta, manda un aviso de prueba.
- «Probar alarma» prueba Pushover **y** el aviso de la app (antes, si la app contestaba, Pushover nunca se probaba).

## Hora

La nube está en `America/Mexico_City`. Un cliente en otra zona pone `"zona_horaria": "America/Tijuana"` en su config.

## Pruebas

`python3 tests/test_alarmas.py` (sin red: Pushover y la nube van capturados).
