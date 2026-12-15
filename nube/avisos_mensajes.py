"""Avisos del teléfono para Mensajes y el Walkie (2 dic 2026: un amigo escribía y no llegaba nada).

La nube de cada quien vigila al hub con la cuenta de su Ónix y, cuando llega algo, manda un aviso al teléfono (Web
Push). El aviso dice quién (el nombre de un amigo) o que fue en un grupo, y cuántos. Nunca lleva contenido: la nube
no tiene las llaves de los chats cifrados, y de las notas del Walkie tampoco dice nada más que «nota de voz».

- Mensajes: GET /grupos/avisos (espera larga). El hub ya no cuenta lo propio, los Commits ni lo que la app mandó con
  aviso: false (vistos y «borrar para todos»).
- Walkie: GET /bandeja sin espera después de cada vuelta (no aparta otra espera larga en el hub).
- Si el teléfono no tiene avisos prendidos, no se le pregunta nada al hub (no aparta esperas de la cuenta).
- Tocar el aviso abre ese chat: /#mensajes=a:<amigo> o /#mensajes=g:<grupo>.
"""
import logging
import time

log = logging.getLogger("onix-nube")

ESPERA = 20          # segundos que el hub aguanta la pregunta de avisos (su tope es 25)
NOMBRES_CADA = 60    # cada cuánto se vuelve a pedir quién es quién (amigos y qué grupo es un chat de dos)


def _cuantos(n, uno, varios):
    return uno if n == 1 else varios.format(n=n)


class Vigia:
    """pedir(ruta) -> el JSON del hub con la cuenta de esta Ónix (o lanza); push() -> el objeto de avisos o None.
    Cada llamada a vuelta() es una espera del hub; correr() las repite para siempre."""

    def __init__(self, pedir, push, reloj=time.time, dormir=time.sleep):
        self.pedir, self.push, self.reloj, self.dormir = pedir, push, reloj, dormir
        self.desde_g = None              # el «ahora» de la última respuesta de avisos
        self.desde_w = None              # el «ahora» de la última bandeja del Walkie
        self.amigos, self.directos, self.nombres_t = {}, {}, 0

    def _nombres(self):
        if self.reloj() - self.nombres_t < NOMBRES_CADA:
            return
        try:
            self.amigos = {a.get("id"): a.get("nombre") or "Alguien" for a in (self.pedir("amigos").get("amigos") or [])}
            self.directos = {g.get("grupo"): g.get("amigo") for g in (self.pedir("grupos/lista").get("grupos") or [])
                             if g.get("tipo") == "directo" and g.get("amigo")}
            self.nombres_t = self.reloj()
        except Exception as e:
            log.debug("Avisos de Mensajes: no se pudieron pedir los nombres (%s)", e.__class__.__name__)

    def avisos_de_mensajes(self, grupos):
        """Lo que se manda por cada grupo con algo nuevo (sin contenido)."""
        cargas = []
        for g in grupos or []:
            gid, n = g.get("grupo"), int(g.get("nuevos") or 0)
            if not gid or n <= 0:
                continue
            amigo = self.directos.get(gid)
            if amigo:
                titulo = self.amigos.get(amigo) or "Mensajes"
                texto = _cuantos(n, "Mensaje nuevo", "{n} mensajes nuevos")
                abrir = "/#mensajes=a:" + amigo
            else:
                titulo = "Mensajes"
                texto = _cuantos(n, "Mensaje nuevo en un grupo", "{n} mensajes nuevos en un grupo")
                abrir = "/#mensajes=g:" + gid
            cargas.append({"titulo": titulo[:80], "texto": texto, "tema": "onix-mj-" + gid, "abrir": abrir,
                           "id": f"mj-{gid}-{int(float(g.get('ultimo_t') or 0))}"})
        return cargas

    def avisos_del_walkie(self, mensajes, desde):
        por_quien = {}
        for m in mensajes or []:
            if m.get("mio") or float(m.get("t") or 0) <= desde:
                continue
            q = por_quien.setdefault(m.get("de"), {"n": 0, "nombre": (m.get("con") or {}).get("nombre") or "Alguien", "t": 0})
            q["n"] += 1
            q["t"] = max(q["t"], float(m.get("t") or 0))
        return [{"titulo": q["nombre"][:80], "texto": _cuantos(q["n"], "Nota de voz del Walkie", "{n} notas de voz del Walkie"),
                 "tema": "onix-wk-" + str(de), "abrir": "/#mensajes=a:" + str(de), "id": f"wk-{de}-{int(q['t'])}"}
                for de, q in por_quien.items() if de]

    def vuelta(self):
        p = self.push()
        if not p or not p.cuantas():
            self.desde_g = self.desde_w = None           # sin teléfonos: al prender avisos se empieza desde ese momento
            self.dormir(30)
            return []
        ahora = self.reloj()
        if self.desde_g is None:
            self.desde_g = self.desde_w = ahora           # lo de antes de arrancar no suena
        self._nombres()
        r = self.pedir(f"grupos/avisos?desde={self.desde_g}&espera={ESPERA}")
        self.desde_g = float(r.get("ahora") or ahora)
        cargas = self.avisos_de_mensajes(r.get("grupos"))
        try:
            b = self.pedir(f"bandeja?desde={self.desde_w}&espera=0")
            cargas += self.avisos_del_walkie(b.get("mensajes"), self.desde_w)
            self.desde_w = float(b.get("ahora") or self.desde_w)
        except Exception as e:
            log.debug("Avisos del Walkie: %s", e.__class__.__name__)
        # «entregados»: cuántas veces el servicio de avisos (Apple o Google) dijo que sí. Antes el log solo contaba los
        # avisos armados («1 al teléfono») y no se sabía si alguno había salido (3 dic 2026, a Rodrigo no le llegaban)
        entregados = 0
        for c in cargas:
            try:
                n = p.mandar(c, ttl=3600, urgencia="high")
                entregados += n if isinstance(n, int) and n > 0 else 0
            except Exception as e:
                log.warning("Avisos de Mensajes: no se pudo mandar uno (%s)", e.__class__.__name__)
        if cargas:
            log.info("Avisos de Mensajes: %d al teléfono (%d entregados)", len(cargas), entregados)
            if not entregados:
                log.warning("Avisos de Mensajes: el servicio de avisos no entregó ninguno de %d. Revisa las líneas «Push:» "
                            "de arriba (qué contestó Apple o Google) y, en el cel, que Ónix tenga permiso de "
                            "notificaciones (docs/FALLAS_Y_ARREGLOS.md)", len(cargas))
        return cargas

    def correr(self):
        while True:
            try:
                self.vuelta()
            except Exception as e:
                log.info("Avisos de Mensajes: el hub no contestó (%s); otra vez en 15 s", e.__class__.__name__)
                self.dormir(15)
