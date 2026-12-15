"""Avisos del teléfono (Web Push) para la app de Ónix: la parte del servidor de la nube.

La app, instalada en la pantalla de inicio, pide permiso de notificaciones y se suscribe con la clave pública de
esta nube (VAPID, se crea sola la primera vez y queda en nube.json). Cada suscripción se guarda en la base; cuando
tu PC (o esta nube) manda una alarma o un aviso, se cifra y se le entrega a Apple/Google y el teléfono la muestra,
con botones «Ya» y «10 min más» en las alarmas. Si tocas un botón, el service worker (sw.js) le avisa a esta nube y
ella se lo pasa a tu PC (quitar o posponer), igual que los botones de la app.

Sin Pushover ni ntfy: no hay que instalar ninguna app ni pegar llaves.
"""
import json
import logging
import threading
import time

try:
    from . import push_web as PW
except ImportError:          # corriendo como script suelto (python3 servidor.py desde nube/)
    import push_web as PW

log = logging.getLogger("onix-nube")

SW = r"""// Service worker de la app de Ónix: solo para los avisos del teléfono (la app sigue bajando del servidor)
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener('push', function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (err) { d = { texto: e.data ? e.data.text() : '' }; }
  var opciones = {
    body: d.texto || '',
    tag: d.tema || ('onix-' + (d.id || Date.now())),
    renotify: !!d.insistir,
    requireInteraction: !!d.alarma,
    data: { id: d.id || '', alarma: !!d.alarma, abrir: d.abrir || '/' },
    icon: '/icono-180.png?v=10',
    badge: '/icono-180.png?v=10',
  };
  if (d.alarma && d.id) {
    opciones.actions = [{ action: 'ok', title: 'Ya' }, { action: 'p', title: '10 min más' }];
  }
  if (d.sesion) {               // alguien entró desde un dispositivo nuevo: «No fui yo» la cierra desde el aviso
    opciones.data.sesion = d.sesion;
    opciones.requireInteraction = true;
    opciones.actions = [{ action: 'nofui', title: 'No fui yo' }, { action: 'si', title: 'Fui yo' }];
  }
  e.waitUntil(self.registration.showNotification(d.titulo || 'Ónix', opciones));
});

self.addEventListener('notificationclick', function (e) {
  var n = e.notification, d = n.data || {};
  n.close();
  if (e.action === 'si') return;
  if (e.action === 'nofui' && d.sesion) {
    e.waitUntil(fetch('/app/sesiones/no_fui_yo', {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-Onix': '1' },
      body: JSON.stringify({ id: d.sesion }),
    }).catch(function () {}).then(function () {
      if (self.clients.openWindow) return self.clients.openWindow('/?sesiones=1&nofui=listo');
    }));
    return;
  }
  if (e.action === 'ok' || e.action === 'p') {
    e.waitUntil(fetch('/app/push/accion', {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-Onix': '1' },
      body: JSON.stringify({ accion: e.action, id: d.id }),
    }).catch(function () {}));
    return;
  }
  var destino = d.abrir || '/';
  function abrirla() { return self.clients.openWindow ? self.clients.openWindow(destino) : null; }
  // en el iPhone la app instalada solo viene al frente abriéndola (focus no la despierta)
  if (/iPhone|iPad|iPod/.test((self.navigator && self.navigator.userAgent) || '')) { e.waitUntil(abrirla()); return; }
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (lista) {
    for (var i = 0; i < lista.length; i++) {
      var c = lista[i];
      if (!('focus' in c)) continue;
      // la app ya abierta: que vaya a lo que dice el aviso («Te mandé» abre el buzón), luego al frente. Si no se
      // deja traer al frente (el iPhone con la app dormida no deja), se abre: antes ahí no pasaba nada al tocarlo
      var ir = (d.abrir && 'navigate' in c)
        ? c.navigate(destino).then(function (w) { return (w || c).focus(); }, function () { return c.focus(); })
        : c.focus();
      return Promise.resolve(ir).then(function (w) { return w || abrirla(); }, abrirla);
    }
    return abrirla();
  }));
});
"""


class Push:
    SW = SW

    def __init__(self, cfg, guardar_llaves, con, candado, contacto="mailto:hola@onixpin.com"):
        """cfg: la configuración viva de la nube (nube.json); guardar_llaves(priv, pub): la escribe en disco."""
        self.cfg, self.guardar_llaves, self.con, self.candado, self.contacto = cfg, guardar_llaves, con, candado, contacto
        self._candado_llaves = threading.Lock()
        with con() as c:
            c.execute("CREATE TABLE IF NOT EXISTS push_subs (endpoint TEXT PRIMARY KEY, t REAL, sub TEXT, nota TEXT)")

    # ---------------------------------------------------------------- llaves
    def llaves(self):
        def guardar(cfg):
            try:
                self.guardar_llaves(cfg["vapid_priv"], cfg["vapid_pub"])
            except Exception as e:
                log.warning("Push: no pude guardar las llaves (%s)", e)
        with self._candado_llaves:
            return PW.llaves_vapid(self.cfg, guardar)

    def clave_publica(self):
        return self.llaves()["pub"]

    # ---------------------------------------------------------------- suscripciones
    def suscribir(self, sub, nota=""):
        if not isinstance(sub, dict) or not str(sub.get("endpoint") or "").startswith("https://"):
            return False
        k = sub.get("keys") or {}
        if not (k.get("p256dh") and k.get("auth")):
            return False
        with self.candado, self.con() as c:
            c.execute("INSERT OR REPLACE INTO push_subs VALUES (?, ?, ?, ?)",
                      (sub["endpoint"], time.time(), json.dumps(sub), str(nota or "")[:80]))
        log.info("Push: un teléfono se suscribió a los avisos")
        return True

    def tiene(self, endpoint):
        """¿Esta nube ya conoce ese cel? Si no, la app sabe que su suscripción vieja se murió y saca una nueva."""
        with self.con() as c:
            return c.execute("SELECT 1 FROM push_subs WHERE endpoint = ?", (str(endpoint or ""),)).fetchone() is not None

    def quitar(self, endpoint):
        with self.candado, self.con() as c:
            n = c.execute("DELETE FROM push_subs WHERE endpoint = ?", (str(endpoint or ""),)).rowcount
        return n > 0

    def cuantas(self):
        with self.con() as c:
            return c.execute("SELECT COUNT(*) FROM push_subs").fetchone()[0]

    def _todas(self):
        with self.con() as c:
            return [json.loads(r["sub"]) for r in c.execute("SELECT sub FROM push_subs")]

    # ---------------------------------------------------------------- mandar
    def mandar(self, carga, ttl=1800, urgencia="high"):
        """A todos los teléfonos suscritos. Regresa cuántos la tomaron. Las suscripciones muertas se borran."""
        subs = self._todas()
        if not subs:
            return 0
        llaves = self.llaves()
        bien = 0
        for s in subs:
            try:
                codigo = PW.mandar(s, carga, llaves, self.contacto, ttl=ttl, urgencia=urgencia,
                                   tema=carga.get("tema"))
            except Exception as e:
                log.warning("Push: %s", e)
                continue
            if codigo in (200, 201, 202):
                bien += 1
            elif codigo in (404, 410):
                self.quitar(s["endpoint"])
                log.info("Push: una suscripción ya no sirve, la quité")
            else:
                log.warning("Push: el servicio contestó %s", codigo)
        return bien

    def mandar_fondo(self, carga, **kw):
        threading.Thread(target=self.mandar, args=(carga,), kwargs=kw, daemon=True).start()
