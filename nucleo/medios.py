"""Controla lo que suena por app: "dale play a mi video" va al video del navegador, "pausa la canción" va a
Spotify. La tecla de play de Windows se va a lo último que sonó (por eso le picaba a Spotify); esto usa los
controles de medios de Windows (los mismos del panel de volumen), que saben qué app es cada cosa.

Necesita los paquetes winrt (requirements.txt). Si no están, controlar() regresa None y Ónix usa la tecla.
"""
import asyncio
import logging
import sys

log = logging.getLogger("onix")
ES_WINDOWS = sys.platform == "win32"
NAVEGADORES = ("brave", "chrome", "msedge", "edge", "firefox", "opera", "vivaldi", "arc", "zen")
REPRODUCIENDO, EN_PAUSA = 4, 5


def _de(destino, app):
    a = (app or "").lower()
    if destino == "navegador":
        return any(n in a for n in NAVEGADORES)
    if destino == "spotify":
        return "spotify" in a
    return True


async def _sesiones():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    manager = await Manager.request_async()
    salida = []
    for s in manager.get_sessions():
        try:
            estado = int(s.get_playback_info().playback_status)
        except Exception:
            estado = 0
        titulo = artista = ""
        try:
            p = await s.try_get_media_properties_async()
            titulo, artista = (p.title or ""), (p.artist or "")
        except Exception:
            pass
        salida.append({"s": s, "app": s.source_app_user_model_id or "", "estado": estado,
                       "titulo": titulo, "artista": artista})
    return salida


def _correr(coro):
    bucle = asyncio.new_event_loop()
    try:
        return bucle.run_until_complete(asyncio.wait_for(coro, 6))
    finally:
        bucle.close()


def sesiones():
    """[{"app", "estado", "titulo", "artista"}] de lo que tiene controles de medios ahorita (o [] si no se puede)."""
    if not ES_WINDOWS:
        return []
    try:
        return [{k: v for k, v in x.items() if k != "s"} for x in _correr(_sesiones())]
    except Exception as e:
        log.info("Controles de medios no disponibles: %s", e)
        return []


def controlar(accion, destino):
    """accion: play | pausa | alternar | siguiente | anterior. destino: navegador | spotify.
    Regresa la frase para el usuario, o None si no se pudo (sin winrt o no hay nada de esa app)."""
    if not ES_WINDOWS:
        return None

    async def hacer():
        todas = [x for x in await _sesiones() if _de(destino, x["app"])]
        if not todas:
            return "nada"
        # play: la que está en pausa (la que tiene título primero); pausa: la que suena
        if accion == "play":
            todas.sort(key=lambda x: (x["estado"] != EN_PAUSA, not x["titulo"]))
        elif accion == "pausa":
            todas.sort(key=lambda x: (x["estado"] != REPRODUCIENDO, not x["titulo"]))
        else:
            todas.sort(key=lambda x: (x["estado"] not in (REPRODUCIENDO, EN_PAUSA), not x["titulo"]))
        x = todas[0]
        s = x["s"]
        if accion == "play":
            ok = await s.try_play_async()
        elif accion == "pausa":
            ok = await s.try_pause_async()
        elif accion == "siguiente":
            ok = await s.try_skip_next_async()
        elif accion == "anterior":
            ok = await s.try_skip_previous_async()
        else:
            ok = await s.try_toggle_play_pause_async()
        log.info("Medios: %s a %s (%s) -> %s", accion, x["app"], x["titulo"][:50], ok)
        return x if ok else "fallo"

    try:
        r = _correr(hacer())
    except Exception as e:
        log.info("Controles de medios: %s", e)
        return None
    if r in ("nada", "fallo"):
        return None
    que = "el video" if destino == "navegador" else "Spotify"
    return {"play": f"Le di play a {que}", "pausa": f"Pausé {que}", "siguiente": "Siguiente",
            "anterior": "Anterior"}.get(accion, "Listo")
