# Ónix · diseñado por Gael Méndez, México · Licencia AGPL-3.0
"""Ónix en la nube: el mismo código de tu PC, corriendo en el servidor de Oracle cuando tu PC está apagada.

Arranca el cerebro de Ónix sin la isla, sin micrófono y sin nada que sea solo de Windows. Solo atiende cuando tu
PC no se ha reportado en el último minuto (el latido que manda nucleo/eventos.py); cuando tu PC está prendida se
queda quieto y le deja todo a ella.

    python3 nube_onix.py

Lo que necesita tu PC (abrir apps, tu pantalla, el micrófono) se queda apuntado y al prenderla te pregunta si lo
hace (nucleo/sincro.py). Si ya conectaste tu PC y tu nube, tus archivos también están aquí y te los puede mandar.
"""
import contextlib
import json
import os
import sys
import threading
import time
import types
import urllib.request
from pathlib import Path

os.environ["ONIX_NUBE"] = "1"
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))


# ------------------------------------------------------------------ Qt de mentiras (aquí no hay pantalla)
def _qt_falso():
    class _Cualquiera:
        """Acepta lo que sea: se puede llamar, heredar, conectar y pedirle atributos."""
        def __init__(self, *a, **k): pass
        def __call__(self, *a, **k): return _Cualquiera()
        def __getattr__(self, n): return _Cualquiera()
        def __or__(self, o): return self
        __ror__ = __and__ = __invert__ = __or__

    class Signal:
        def __init__(self, *a, **k): self._f = []
        def __set_name__(self, dueno, nombre): self._n = nombre
        def __get__(self, obj, tipo=None):
            if obj is None:
                return self
            s = obj.__dict__.get("_senal_" + self._n)
            if s is None:
                s = obj.__dict__["_senal_" + self._n] = _Instancia()
            return s

    class _Instancia:
        def __init__(self): self._f = []
        def connect(self, f, *a): self._f.append(f)
        def emit(self, *a):
            for f in list(self._f):
                try:
                    f(*a)
                except Exception:
                    pass

    def Slot(*a, **k):
        return lambda f: f

    class QObject:
        def __init__(self, *a, **k): pass

    class _Modulo(types.ModuleType):
        def __getattr__(self, n): return _Cualquiera

    raiz = _Modulo("PySide6")
    for sub in ("QtCore", "QtGui", "QtWidgets", "QtWebChannel", "QtWebEngineCore", "QtWebEngineWidgets", "QtNetwork"):
        m = _Modulo(f"PySide6.{sub}")
        setattr(raiz, sub, m)
        sys.modules[f"PySide6.{sub}"] = m
    sys.modules["PySide6"] = raiz
    core = sys.modules["PySide6.QtCore"]
    core.QObject, core.Signal, core.Slot = QObject, Signal, Slot


_qt_falso()

# ------------------------------------------------------------------ ¿está prendida tu PC?
_NUBE = json.loads((AQUI / "nube_conexion.json").read_text(encoding="utf-8-sig")) if (AQUI / "nube_conexion.json").exists() else {}
_estado = {"pc": True, "t": 0.0}


def pc_en_linea():
    """Pregunta al servidor de la nube (aquí mismo) cuándo latió tu PC por última vez. Si no se puede saber,
    asume que sí está, para no contestar dos veces."""
    if time.time() - _estado["t"] < 5:
        return _estado["pc"]
    try:
        from nucleo import nube_segura as NS
        url = (_NUBE.get("url_local") or "http://127.0.0.1:8780").rstrip("/") + "/api/pc"
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {_NUBE.get('token', '')}"})
        with NS.abrir(req, timeout=3) as r:          # la llave no sale de esta máquina sin cifrar
            d = json.loads(r.read())
        _estado["pc"] = bool(d.get("en_linea"))
        _estado["relevo"] = bool(d.get("relevo"))
    except Exception as e:
        # sin saber: como estaba la última vez (antes era «sí está», y si el panel fallaba la nube ya no sonaba nada
        # nunca). Las alarmas no salen dobles: cada una se aparta en la nube antes de sonar.
        log.warning("¿Tu PC está prendida? No pude saberlo (%s); sigo como estaba", e.__class__.__name__)
        _estado["pc"] = bool(_estado.get("pc_sabido"))
    _estado["pc_sabido"] = _estado["pc"]
    _estado["t"] = time.time()
    return _estado["pc"]


# ------------------------------------------------------------------ arrancar
import app as onix                                   # noqa: E402  (después del Qt falso)

log = onix.log
SOLO_PC = {
    "abrir_app", "audio_salida", "bloquear", "brillo", "captura", "cerrar_app", "claude_code_terminal",
    "claude_escribir", "claude_nuevo", "claude_trabajo", "copiar", "copiar_ruta", "dictado", "enfoque", "escribir",
    "escuchar", "grabar", "horas", "listar_archivos", "mandar_archivo", "medios", "notificaciones", "ocr",
    "pestana", "portapapeles", "seleccion", "spotify", "spotify_reproducir", "reproducir", "suspender", "teclas",
    "terminal_proyecto", "ventana", "ventanas", "volumen", "wa_archivo", "wa_audio", "apagar_pc",
    "whatsapp_llamar", "youtube_buscar", "youtube_reproducir", "tarea_pc", "ruta_de",
}
_ejecutar_pc = onix.Cerebro._ejecutar


# con tu PC y tu nube conectadas, tus archivos también viven aquí: buscarlos y mandártelos sí se puede
CON_TUS_ARCHIVOS = {"mandar_archivo", "listar_archivos"}


def _sin_compu(self, acc, origen):
    """Lo de la compu que la nube sí puede resolver sola (o al menos dejarte a un toque en el cel)."""
    import urllib.parse
    tipo = acc.get("tipo")
    if tipo in ("spotify_reproducir", "reproducir", "spotify", "medios"):
        sp = getattr(self, "spotify", None)
        try:
            if sp and sp.conectado():                 # la API de Spotify: suena en tu cel o donde lo tengas abierto
                return _ejecutar_pc(self, acc, origen)
        except Exception as e:
            log.info("Nube, Spotify: %s", e)
    if tipo in ("youtube_reproducir", "youtube_buscar"):
        q = acc.get("q") or ""
        return "Aquí lo tienes en YouTube: https://www.youtube.com/results?search_query=" + urllib.parse.quote(q)
    if tipo == "whatsapp_llamar":
        from nucleo import llamadas as LL
        hay = LL.buscar_contacto(acc.get("contacto") or "")
        if len(hay) == 1 and hay[0][1]:
            num = "".join(ch for ch in hay[0][1] if ch.isdigit())
            return f"Toca para llamarle a {hay[0][0]} por WhatsApp: https://wa.me/{num}"
    return None


def _ejecutar_nube(self, acc, origen):
    # WhatsApp (mandar, leer, contestar) en la nube va por WhatsApp Web: nucleo/wa_web.py
    from nucleo import sincro as SI
    conectadas = SI.activo()
    if acc.get("tipo") in SOLO_PC and not (conectadas and acc.get("tipo") in CON_TUS_ARCHIVOS):
        texto = (getattr(self, "_orden_actual", None) or ("", 0))[0]
        # 1) ¿hay una compu prendida (tu PC o tu Mac)? que ella lo haga
        pin = getattr(self, "pin", None)
        if pin and texto:
            try:
                r = pin.orden_en_compu(texto)
                if r:
                    return r[1] if r[0] == "tu PC" else f"(En {r[0]}) {r[1]}"
            except Exception as e:
                log.warning("Nube, pasarlo a tu compu: %s", e)
        # 2) lo que se puede sin compu
        r = _sin_compu(self, acc, origen)
        if r:
            return r
        # 3) de plano necesita una compu
        if not conectadas:
            from nucleo import ajustes_cel as AC
            if AC._es_cliente() and not AC.tiene_pc():  # solo tiene su iPhone: no le hables de «tu PC»
                return ("Eso se hace en una compu (abrir programas o archivos de tu computadora) y tu Ónix vive en tu "
                        "iPhone y en la nube. Si quieres, dime de otra forma qué necesitas y lo resuelvo desde aquí.")
            return "Eso necesita una compu prendida (tu PC o tu Mac) y ahorita no hay ninguna. Pídemelo cuando prendas una."
        SI.nuevo_encargo(acc, texto)
        return "Tus compus están apagadas. Te lo dejé apuntado: cuando prendas tu PC te pregunto si lo hago."
    return _ejecutar_pc(self, acc, origen)


onix.Cerebro._ejecutar = _ejecutar_nube
# en la nube nadie está frente a la PC: las alarmas y timers siempre van al celular (la app, Pushover o ntfy)
onix.segundos_sin_usar_pc = lambda: 10 ** 6


def main():
    log.info("Ónix nube arrancando")
    # la nube está en hora de Ciudad de México; un cliente en otra zona pone "zona_horaria" (p. ej. "America/Tijuana")
    # en su config y sus alarmas y recordatorios («a las 7») son a SU hora
    zona = str(onix.CFG.get("zona_horaria") or "").strip()
    import re
    if zona and re.fullmatch(r"[A-Za-z_]+(/[A-Za-z0-9_+-]+){0,2}", zona) and hasattr(time, "tzset") \
            and Path("/usr/share/zoneinfo", zona).is_file():
        os.environ["TZ"] = zona
        time.tzset()
        log.info("Zona horaria: %s", zona)
    # recordatorios y alarmas: con tu PC prendida los maneja ella (el archivo se copia entre las dos y así no
    # suenan dos veces ni se pisan). Va antes de crear el cerebro: su agenda arranca adentro y si no, al reiniciar la
    # nube sonaba lo atrasado aunque tu PC estuviera prendida
    from nucleo import recordatorios as R
    R.PUEDE_SONAR = lambda: not pc_en_linea()
    R.RESPALDO_SEG = 90                  # con una compu prendida: si en 90 s ninguna la sonó, la suena la nube
    # el modo privado: en tu compu lo pone main() de app.py, que aquí no corre. Sin esto, al reiniciarse la nube
    # contestaba el chat de la app con Claude aunque estuviera en privado (8 dic 2026)
    onix.aplicar_cerebro()
    cerebro = onix.Cerebro()
    cerebro.iniciar_servicios()
    if cerebro.cel:
        tg = cerebro.cel
        tg.pausado = lambda: pc_en_linea()              # con una compu prendida (tu PC o la Mac), los avisos los manda ella
        # lo que pides tú desde la app (mándame el PDF, el quiz, un pedazo del audio) sí sale aunque tu PC esté prendida
        hilo = threading.local()

        @contextlib.contextmanager
        def a_peticion():
            hilo.si = True
            try:
                yield
            finally:
                hilo.si = False
        tg.a_peticion = a_peticion
        for nombre in ("mandar", "mandar_foto", "mandar_archivo", "mandar_voz", "permiso"):
            original = getattr(tg, nombre, None)
            if original:                                # con tu PC prendida, los avisos los manda ella, no yo
                setattr(tg, nombre, (lambda f: lambda *a, **k: None if (pc_en_linea() and getattr(tg, "captura", None) is None
                                                                        and not getattr(hilo, "si", False))
                                 else f(*a, **k))(original))
    if cerebro.cel:                                      # cómo salió una actualización de la nube (bien o mal)
        def vigilar_actualizacion():
            from nucleo import desde_nube as DN
            while True:
                time.sleep(20)
                try:
                    DN.avisar_si_se_actualizo(cerebro.cel)
                except Exception as e:
                    log.info("Aviso de actualización: %s", e)
        threading.Thread(target=vigilar_actualizacion, daemon=True).start()
    try:
        from nucleo import ajustes_cel as AC
        _sincronizar = AC.sincronizar_alarmas
        AC.sincronizar_alarmas = lambda c: None if pc_en_linea() else _sincronizar(c)
    except Exception as e:
        log.warning("Alarmas en la nube: %s", e)
    try:
        cerebro.al_arrancar()
    except Exception as e:
        log.warning("Arranque de la nube: %s", e)
    antes = None
    while True:
        ahora = pc_en_linea()
        if ahora != antes:
            log.info("Tu PC %s: %s", "está en línea" if ahora else "está apagada",
                     "la nube se queda quieta" if ahora else "la nube atiende la app")
            if antes and not ahora:
                _avisar_apagada(cerebro)
            antes = ahora
        time.sleep(10)


def _avisar_apagada(cerebro):
    """Le pediste desde el cel que la apagara: en cuanto deja de reportarse, te avisa que ya quedó."""
    from nucleo import eventos as EV
    try:
        v = EV.compartido("avisar_apagado", espera=6)
        if v and str(v).isdigit() and 0 < time.time() - int(v) < 15 * 60:
            EV.compartido("avisar_apagado", "0", espera=4)
            if cerebro.cel:
                cerebro.cel.mandar("Listo, tu PC ya está apagada.")
    except Exception as e:
        log.info("Aviso de PC apagada: %s", e)


if __name__ == "__main__":
    main()
