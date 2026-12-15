"""Modo enfoque / estudio: "Ónix, modo estudio 50 minutos". Todo sin Claude.

- Prende No molestar de Windows (y lo regresa como estaba al acabar).
- Lo que te llega (WhatsApp, Discord...) no sale en la isla ni en la app: se junta para el final.
- Si te vas a YouTube, TikTok, Instagram, Netflix... te avisa una vez, y si a los 20 s sigues ahí, cierra esa
  pestaña (o minimiza la app). "Déjame usar YouTube" lo deja libre en esa sesión.
- Sale en la isla como timer. Al acabar te dice quién te escribió y qué tienes que entregar pronto en Canvas.
- Cada sesión queda en Escritorio\\Ónix\\Horas.xlsx (hoja Enfoque).
"""
import logging
import re
import threading
import time
import unicodedata

log = logging.getLogger("onix")
NAVEGADORES = ("brave", "chrome", "msedge", "firefox", "opera", "vivaldi", "arc", "zen")
# nombre bonito -> patrón sobre el título de la ventana (normalizado, sin acentos)
DISTRACCIONES = {
    "YouTube": r"\byoutube\b",
    "TikTok": r"\btiktok\b",
    "Instagram": r"\binstagram\b",
    "Facebook": r"\bfacebook\b",
    "X": r"(?:\s/\sx\b|\btwitter\b|^x\b)",
    "Reddit": r"\breddit\b",
    "Netflix": r"\bnetflix\b",
    "Twitch": r"\btwitch\b",
    "Disney+": r"\bdisney\+",
    "Prime Video": r"\bprime video\b",
    "Kick": r"\bkick\b",
}


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def distraccion(titulo, permitidas=(), bloquear=None):
    """El nombre del sitio que distrae en ese título, o None."""
    t = _n(titulo)
    for nombre, patron in DISTRACCIONES.items():
        if nombre in permitidas or (bloquear is not None and nombre.lower() not in bloquear):
            continue
        if re.search(patron, t):
            return nombre
    return None


class Enfoque:
    def __init__(self, cerebro):
        self.c = cerebro                     # el Cerebro de app.py
        self.activo = None                   # {"inicio", "fin", "minutos", "que", "timer", "dnd_antes"}
        self.notifs = []
        self.permitidas = set()
        self.bloqueos = 0
        self._hilo = None

    # ------------------------------------------------------------ prender / apagar
    def empezar(self, minutos=50, que="estudio", origen="voz"):
        from nucleo import controles as W
        if self.activo:
            falta = max(0, int((self.activo["fin"] - time.time()) // 60))
            return f"Ya estás en modo {self.activo['que']}, te quedan {falta} min"
        minutos = max(5, min(int(minutos or 50), 240))
        ahora = time.time()
        dnd_antes, silencio = None, False
        try:
            dnd_antes = W.no_molestar_activo()
            if dnd_antes is True:
                silencio = True
            elif dnd_antes is False:
                silencio = str(W.no_molestar(True)).startswith(("Listo", "No molestar ya"))
        except Exception as e:
            log.debug("Enfoque, no molestar: %s", e)
        timer = None
        if self.c.agenda:
            timer = self.c.agenda.crear("timer", ahora + minutos * 60, f"Modo {que}", origen, minutos * 60,
                                        extra={"enfoque": True})
        self.activo = {"inicio": ahora, "fin": ahora + minutos * 60, "minutos": minutos, "que": que,
                       "timer": timer["id"] if timer else None, "dnd_antes": dnd_antes}
        self.notifs, self.permitidas, self.bloqueos = [], set(), 0
        self._hilo = threading.Thread(target=self._vigilar, daemon=True)
        self._hilo.start()
        log.info("Modo %s: %d min", que, minutos)
        if silencio:
            return f"Modo {que} por {minutos} minutos. Silencié tus notificaciones y te cuido de las distracciones"
        return (f"Modo {que} por {minutos} minutos. No pude prender No molestar, pero lo que te llegue te lo digo "
                f"al final y te cuido de las distracciones")

    def terminar(self, se_acabo=False):
        """se_acabo=True: sonó el timer. Regresa la frase de cierre (quién te escribió, qué entregas)."""
        from nucleo import controles as W
        a, self.activo = self.activo, None
        if not a:
            return "No estabas en modo estudio"
        if not se_acabo and a.get("timer") and self.c.agenda:
            self.c.agenda.cancelar(id_=a["timer"])
        if a.get("dnd_antes") is False:
            threading.Thread(target=lambda: _seguro(W.no_molestar, False), daemon=True).start()
        minutos = max(1, int(round((time.time() - a["inicio"]) / 60)))
        if getattr(self.c, "horas", None):
            self.c.horas.anotar_enfoque({"inicio": a["inicio"], "minutos": minutos, "que": a["que"],
                                         "bloqueos": self.bloqueos})
        partes = [f"Se acabó tu modo {a['que']}: {minutos} min" if se_acabo else f"Listo, {minutos} min de {a['que']}"]
        quienes = {}
        for n in self.notifs:
            quien = f"{n['titulo']}" if n["app"] in ("WhatsApp", "Messenger", "Instagram") else n["app"]
            quienes[quien] = quienes.get(quien, 0) + 1
        if quienes:
            lista = [f"{q} ({k})" if k > 1 else q for q, k in sorted(quienes.items(), key=lambda x: -x[1])[:5]]
            partes.append("te escribieron " + _y(lista))
        try:
            from nucleo import escuela as ES
            if ES.conectado(self.c.cfg):
                pronto = [e for e in ES.entregas(self.c.cfg, 2)]
                if pronto:
                    partes.append("pronto entregas " + _y([ES.frase(e) for e in pronto[:3]]))
        except Exception as e:
            log.debug("Enfoque, Canvas: %s", e)
        self.notifs = []
        return ", ".join(partes)

    def permitir(self, sitio):
        s = _n(sitio)
        for nombre in DISTRACCIONES:
            if _n(nombre) in s or s in _n(nombre):
                self.permitidas.add(nombre)
                return f"Va, {nombre} queda libre en este modo {self.activo['que'] if self.activo else 'estudio'}"
        return "Ese sitio no lo estaba bloqueando"

    def guardar_notificacion(self, n):
        """True si se la quedó (estás en enfoque): no sale en la isla ni en la app."""
        if not self.activo:
            return False
        self.notifs.append(n)
        return True

    def queda(self):
        if not self.activo:
            return None
        return max(0, int((self.activo["fin"] - time.time()) // 60))

    # ------------------------------------------------------------ distracciones
    def _vigilar(self):
        from nucleo import acciones as A
        from nucleo import pantalla as PA
        bloquear = [s.lower() for s in (self.c.cfg.get("enfoque_bloquear") or [])] or None
        visto = {}                            # (hwnd, sitio) -> cuándo lo vi por primera vez
        while self.activo:
            time.sleep(2)
            a = self.activo
            if a and time.time() > a["fin"] + 90:      # el timer no sonó (lo quitaste): se acaba solo
                log.info("Modo %s: se acabó el tiempo", a["que"])
                self.terminar(se_acabo=True)
                break
            try:
                hwnd = PA._al_frente_hwnd()
                titulo, exe = PA.ventana_activa(hwnd)
                sitio = distraccion(titulo, self.permitidas, bloquear)
                if not sitio or "onix" in _n(exe):
                    visto = {k: v for k, v in visto.items() if time.time() - v < 600}
                    continue
                clave = (hwnd, sitio)
                if clave not in visto:
                    visto[clave] = time.time()
                    self.c.estado("alerta", f"Andas en modo {self.activo['que']}, te quedan {self.queda()} min. "
                                            f"Si sigues en {sitio} lo cierro")
                    self.c.puente.enviar(tipo="aviso", clase="aviso")
                    continue
                if time.time() - visto[clave] < 20:
                    continue
                es_navegador = any(b in (exe or "").lower() for b in NAVEGADORES)
                if es_navegador:
                    A.combinacion([0x11, 0x57])                       # Ctrl+W: cierra esa pestaña
                else:
                    import ctypes
                    ctypes.windll.user32.ShowWindow(hwnd, 6)          # SW_MINIMIZE
                self.bloqueos += 1
                visto.pop(clave, None)
                log.info("Enfoque: cerré %s", sitio)
                self.c.estado("idle", f"Cerré {sitio}, sigue con lo tuyo")
            except Exception as e:
                log.debug("Enfoque vigilar: %s", e)


def _seguro(f, *a):
    try:
        return f(*a)
    except Exception as e:
        log.debug("Enfoque: %s", e)


def _y(lista):
    lista = [x for x in lista if x]
    if len(lista) <= 1:
        return "".join(lista)
    return ", ".join(lista[:-1]) + " y " + lista[-1]
