"""Dividir gastos (como Splitwise o Tricount): un grupo con su link y QR, que abre cualquiera (con o sin Ónix).

Vive en el portal (onixpin.com) porque es lo único que comparten todas las Ónix. El link es la llave del grupo:
quien lo tiene ve los gastos y puede agregar. Las Ónix (firmadas) además ven «tus grupos» y tu saldo en su app.

  GET  /dividir/<token>          la página del grupo (cualquiera con el link)
  POST /api/dividir/<token>      {accion: ver | miembro | gasto | pago | quitar | renombrar}  (cualquiera con el link)
  POST /api/dividir              {accion: mios | crear | unir | salir}  (solo una Ónix, firmada)

Nada mueve dinero: «Saldar» solo apunta que alguien ya le pagó a otro.
"""
import hashlib
import json
import logging
import re
import secrets
import time

log = logging.getLogger("portal")

MAX_MIEMBROS = 30
MAX_GASTOS = 2000
MAX_MONTO = 10_000_000_00          # centavos
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,40}")
_escrituras = []                   # (t, ip) para frenar a quien escribe de más desde una IP


def preparar(P):
    with P.con() as c:
        c.executescript("""
            CREATE TABLE IF NOT EXISTS dividir_grupos (id TEXT PRIMARY KEY, token TEXT UNIQUE, nombre TEXT, moneda TEXT,
                                                       creado REAL, cambiado REAL);
            CREATE TABLE IF NOT EXISTS dividir_miembros (grupo TEXT, id TEXT, nombre TEXT, slug TEXT, t REAL,
                                                         PRIMARY KEY (grupo, id));
            CREATE INDEX IF NOT EXISTS dividir_miembros_slug ON dividir_miembros (slug);
            CREATE TABLE IF NOT EXISTS dividir_gastos (grupo TEXT, id TEXT, tipo TEXT, que TEXT, monto INTEGER, pago TEXT,
                                                       entre TEXT, t REAL, PRIMARY KEY (grupo, id));
        """)


# ------------------------------------------------------------------ cuentas
def _nombre(x, largo=40):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:largo]


def centavos(x):
    """«350», «350.5», «$1,200.00» -> centavos. None si no es un monto válido."""
    s = re.sub(r"[\s$,]", "", str(x if x is not None else ""))
    if not re.fullmatch(r"\d{1,9}(\.\d{1,2})?", s):
        return None
    ent, _, dec = s.partition(".")
    n = int(ent) * 100 + int((dec + "00")[:2])
    return n if 0 < n <= MAX_MONTO else None


def repartir(monto, ids):
    """Partes iguales en centavos; lo que sobra (centavos) va a los primeros."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}
    base, resto = divmod(monto, len(ids))
    return {m: base + (1 if i < resto else 0) for i, m in enumerate(ids)}


def saldos(miembros, gastos):
    """Cuánto le deben (+) o debe (-) a cada quien. Un pago de A a B es un «gasto» que A pagó por B."""
    s = {m: 0 for m in miembros}
    for g in gastos:
        s[g["pago"]] = s.get(g["pago"], 0) + g["monto"]
        for m, parte in g["entre"].items():
            s[m] = s.get(m, 0) - parte
    return s


def sugerencias(s):
    """Quién le paga a quién para quedar a mano, con los menos pagos posibles (el que más debe al que más le deben)."""
    deben = sorted(([m, -v] for m, v in s.items() if v < 0), key=lambda x: -x[1])
    cobran = sorted(([m, v] for m, v in s.items() if v > 0), key=lambda x: -x[1])
    out, i, j = [], 0, 0
    while i < len(deben) and j < len(cobran):
        n = min(deben[i][1], cobran[j][1])
        if n > 0:
            out.append({"de": deben[i][0], "a": cobran[j][0], "monto": n})
        deben[i][1] -= n
        cobran[j][1] -= n
        if deben[i][1] == 0:
            i += 1
        if cobran[j][1] == 0:
            j += 1
    return out


# ------------------------------------------------------------------ base
def _grupo(c, token):
    if not TOKEN.fullmatch(str(token or "")):
        return None
    r = c.execute("SELECT * FROM dividir_grupos WHERE token = ?", (token,)).fetchone()
    return dict(r) if r else None


def _miembros(c, gid):
    return [dict(r) for r in c.execute("SELECT id, nombre, slug, t FROM dividir_miembros WHERE grupo = ? ORDER BY t", (gid,))]


def _gastos(c, gid):
    out = []
    for r in c.execute("SELECT * FROM dividir_gastos WHERE grupo = ? ORDER BY t", (gid,)):
        try:
            entre = {str(k): int(v) for k, v in json.loads(r["entre"] or "{}").items()}
        except (ValueError, TypeError, AttributeError):
            entre = {}
        out.append({"id": r["id"], "tipo": r["tipo"], "que": r["que"], "monto": r["monto"], "pago": r["pago"],
                    "entre": entre, "t": r["t"]})
    return out


def vista(c, g, slug=""):
    """Todo lo del grupo para la página o la app. Nunca dice el slug (la dirección de Ónix) de nadie."""
    miembros = _miembros(c, g["id"])
    gastos = _gastos(c, g["id"])
    s = saldos([m["id"] for m in miembros], gastos)
    yo = next((m["id"] for m in miembros if slug and m["slug"] == slug), None)
    return {"ok": True, "nombre": g["nombre"], "moneda": g["moneda"] or "MXN", "link": f"/dividir/{g['token']}",
            "miembros": [{"id": m["id"], "nombre": m["nombre"], "onix": bool(m["slug"])} for m in miembros],
            "gastos": list(reversed(gastos))[:500], "saldos": s, "sugerencias": sugerencias(s), "yo": yo,
            "total": sum(x["monto"] for x in gastos if x["tipo"] == "gasto")}


def _nuevo_miembro(c, gid, nombre, slug=None):
    nombre = _nombre(nombre)
    if not nombre:
        raise ValueError("Escribe un nombre.")
    ms = _miembros(c, gid)
    igual = next((m for m in ms if m["nombre"].lower() == nombre.lower()), None)
    if igual:
        if slug and not igual["slug"]:
            c.execute("UPDATE dividir_miembros SET slug = ? WHERE grupo = ? AND id = ?", (slug, gid, igual["id"]))
        return igual["id"]
    if len(ms) >= MAX_MIEMBROS:
        raise ValueError(f"Un grupo puede tener hasta {MAX_MIEMBROS} personas.")
    mid = secrets.token_hex(4)
    c.execute("INSERT INTO dividir_miembros VALUES (?, ?, ?, ?, ?)", (gid, mid, nombre, slug, time.time()))
    return mid


def crear(c, nombre, yo, slug=None):
    nombre = _nombre(nombre, 60) or "Gastos"
    token = secrets.token_urlsafe(18)
    gid = hashlib.sha256(token.encode()).hexdigest()[:24]
    ahora = time.time()
    c.execute("INSERT INTO dividir_grupos VALUES (?, ?, ?, ?, ?, ?)", (gid, token, nombre, "MXN", ahora, ahora))
    _nuevo_miembro(c, gid, yo or "Yo", slug)
    return token


def accion(c, g, d, slug=""):
    """Una acción sobre el grupo (con el link). Regresa la vista nueva o lanza ValueError con qué corregir."""
    a = str(d.get("accion") or "ver")
    gid = g["id"]
    ids = {m["id"] for m in _miembros(c, gid)}
    if a == "ver":
        return vista(c, g, slug)
    if a == "renombrar":
        n = _nombre(d.get("nombre"), 60)
        if not n:
            raise ValueError("Escribe un nombre para el grupo.")
        c.execute("UPDATE dividir_grupos SET nombre = ? WHERE id = ?", (n, gid))
    elif a == "miembro":
        _nuevo_miembro(c, gid, d.get("nombre"), slug or None)
    elif a in ("gasto", "pago"):
        n = c.execute("SELECT COUNT(*) FROM dividir_gastos WHERE grupo = ?", (gid,)).fetchone()[0]
        if n >= MAX_GASTOS:
            raise ValueError("Este grupo ya tiene muchísimos gastos. Haz uno nuevo.")
        monto = centavos(d.get("monto"))
        if not monto:
            raise ValueError("Escribe cuánto fue (por ejemplo 350 o 350.50).")
        if a == "gasto":
            pago = str(d.get("pago") or "")
            entre = [str(x) for x in (d.get("entre") or []) if str(x) in ids] if isinstance(d.get("entre"), list) else []
            que = _nombre(d.get("que"), 80)
            if pago not in ids:
                raise ValueError("Escoge quién pagó.")
            if not entre:
                raise ValueError("Escoge entre quiénes se divide.")
            if not que:
                raise ValueError("Escribe qué fue (cena, Uber, súper…).")
            partes = repartir(monto, entre)
        else:
            pago, a_quien = str(d.get("de") or ""), str(d.get("a") or "")
            if pago not in ids or a_quien not in ids or pago == a_quien:
                raise ValueError("Escoge quién le pagó a quién.")
            que, partes = "Pago", {a_quien: monto}
        c.execute("INSERT INTO dividir_gastos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                  (gid, secrets.token_hex(5), a, que, monto, pago, json.dumps(partes), time.time()))
    elif a == "quitar":
        c.execute("DELETE FROM dividir_gastos WHERE grupo = ? AND id = ?", (gid, str(d.get("id") or "")[:20]))
    else:
        raise ValueError("No sé hacer eso.")
    c.execute("UPDATE dividir_grupos SET cambiado = ? WHERE id = ?", (time.time(), gid))
    return vista(c, g, slug)


def mios(c, slug):
    """Los grupos de esta Ónix, con su saldo."""
    out = []
    for r in c.execute("SELECT g.*, m.id AS yo FROM dividir_grupos g JOIN dividir_miembros m ON m.grupo = g.id "
                       "WHERE m.slug = ? ORDER BY g.cambiado DESC", (slug,)).fetchall():
        g = dict(r)
        v = vista(c, g, slug)
        out.append({"token": g["token"], "nombre": g["nombre"], "saldo": v["saldos"].get(g["yo"], 0),
                    "personas": len(v["miembros"]), "total": v["total"], "cambiado": g["cambiado"]})
    return out


# ------------------------------------------------------------------ HTTP
def _cuerpo(h):
    largo = h._largo(32000)
    crudo = h.rfile.read(largo) if largo else b"{}"
    try:
        d = json.loads(crudo or b"{}")
    except ValueError:
        d = None
    return d if isinstance(d, dict) else None


def _muchas_escrituras(ip):
    ahora = time.time()
    _escrituras[:] = [(t, q) for t, q in _escrituras if ahora - t < 600][-20000:]
    if sum(1 for _, q in _escrituras if q == ip) >= 120:
        return True
    _escrituras.append((ahora, ip))
    return False


def atender_get(h, P, ruta):
    m = re.fullmatch(r"/dividir/([A-Za-z0-9_-]{20,40})", ruta)
    if not m:
        return False
    with P.con() as c:
        g = _grupo(c, m.group(1))
    if not g:
        h._html(P.pag_aviso("Ese grupo no existe", "Revisa el link o pídele a quien lo hizo que te lo vuelva a pasar.",
                            "/", "Ir a Ónix"), 404)
        return True
    h._html(pagina(P, g["nombre"], m.group(1)))
    return True


def atender_post(h, P, ruta):
    if ruta == "/api/dividir":
        return _firmada(h, P)
    m = re.fullmatch(r"/api/dividir/([A-Za-z0-9_-]{20,40})", ruta)
    if not m:
        return False
    # solo desde la página o una Ónix (un formulario de otro sitio no puede poner este encabezado)
    if h.headers.get("X-Onix") != "1":
        h._json({"ok": False, "error": "Petición inválida"}, 400)
        return True
    d = _cuerpo(h)
    if d is None:
        h._json({"ok": False, "error": "Petición inválida"}, 400)
        return True
    slug = ""
    if h.headers.get("X-Onix-Slug"):                  # lo pide la app de una Ónix: así sabe cuál eres tú
        import portal_llaves as PL
        cuenta = PL._cuenta_firmada(h, P)
        slug = (cuenta or {}).get("slug") or ""
    # el freno va por Ónix (todas llegan desde 127.0.0.1) o por la IP de quien abrió el link
    if d.get("accion", "ver") != "ver" and _muchas_escrituras(("o:" + slug) if slug else h._ip()):
        h._json({"ok": False, "error": "Vas muy rápido. Espera unos minutos."}, 429)
        return True
    with P._candado, P.con() as c:
        g = _grupo(c, m.group(1))
        if not g:
            h._json({"ok": False, "error": "Ese grupo ya no existe."}, 404)
            return True
        try:
            h._json(accion(c, g, d, slug))
        except ValueError as e:
            h._json({"ok": False, "error": str(e)}, 400)
    return True


def _firmada(h, P):
    import portal_llaves as PL
    cuenta = PL._cuenta_firmada(h, P)
    if not cuenta or not cuenta.get("slug"):
        time.sleep(1)
        h._json({"ok": False, "error": "firma"}, 403)
        return True
    d = _cuerpo(h) or {}
    slug, a = cuenta["slug"], str(d.get("accion") or "mios")
    with P._candado, P.con() as c:
        try:
            if a == "crear":
                if c.execute("SELECT COUNT(*) FROM dividir_miembros WHERE slug = ?", (slug,)).fetchone()[0] >= 200:
                    raise ValueError("Ya tienes muchísimos grupos.")
                token = crear(c, d.get("nombre"), _nombre(d.get("yo")) or _nombre(cuenta.get("nombre")) or "Yo", slug)
                return h._json({"ok": True, "token": token, "grupos": mios(c, slug)}) or True
            if a == "unir":
                g = _grupo(c, str(d.get("token") or ""))
                if not g:
                    raise ValueError("Ese link no es de un grupo. Revisa que esté completo.")
                quien = str(d.get("miembro") or "")
                if quien and c.execute("SELECT 1 FROM dividir_miembros WHERE grupo = ? AND id = ? AND slug IS NULL",
                                       (g["id"], quien)).fetchone():
                    c.execute("UPDATE dividir_miembros SET slug = ? WHERE grupo = ? AND id = ?", (slug, g["id"], quien))
                elif not c.execute("SELECT 1 FROM dividir_miembros WHERE grupo = ? AND slug = ?", (g["id"], slug)).fetchone():
                    _nuevo_miembro(c, g["id"], _nombre(d.get("yo")) or _nombre(cuenta.get("nombre")) or "Yo", slug)
                return h._json({"ok": True, "token": g["token"], "grupos": mios(c, slug)}) or True
            if a == "salir":
                g = _grupo(c, str(d.get("token") or ""))
                if g:            # deja de salir en tu app; tus gastos se quedan en el grupo
                    c.execute("UPDATE dividir_miembros SET slug = NULL WHERE grupo = ? AND slug = ?", (g["id"], slug))
                return h._json({"ok": True, "grupos": mios(c, slug)}) or True
            return h._json({"ok": True, "grupos": mios(c, slug)}) or True
        except ValueError as e:
            h._json({"ok": False, "error": str(e)}, 400)
            return True


# ------------------------------------------------------------------ la página del grupo
def pagina(P, nombre, token):
    """La página que abre quien tenga el link: sin cuenta, en el cel. Todo lo que escribió alguien se pinta con
    textContent (nunca como HTML)."""
    css = """<style>
main { padding-top: calc(env(safe-area-inset-top) + 28px); }
.caja { max-width: 520px; }
.ojos { margin-bottom: 20px; }
h2 { font-size: 15px; font-weight: 500; color: var(--t2); margin: 28px 0 8px; }
.tarjeta { background: var(--campo); border-radius: 16px; padding: 4px 16px; }
.r { display: flex; justify-content: space-between; align-items: center; gap: 12px; min-height: 52px; padding: 8px 0;
     border-top: 1px solid var(--l); }
.r:first-child { border-top: 0; }
.r .n { min-width: 0; }
.r .n div:first-child { font-weight: 500; overflow-wrap: anywhere; }
.r .n div + div { color: var(--t2); font-size: 14px; }
.r .v { font-variant-numeric: tabular-nums; font-weight: 500; white-space: nowrap; }
.mas { color: var(--bien); } .menos { color: var(--mal); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 4px 0 12px; }
.chip { display: inline-flex; align-items: center; height: 38px; padding: 0 14px; border-radius: 19px; border: 1px solid var(--l); background: transparent;
        color: var(--t); font: 500 15px -apple-system, system-ui, sans-serif; cursor: pointer; }
.chip[aria-pressed="true"] { background: var(--t); color: var(--f); border-color: var(--t); }
.mini { height: 34px; padding: 0 12px; border-radius: 10px; border: 1px solid var(--l); background: transparent; color: var(--t);
        font: 500 14px -apple-system, system-ui, sans-serif; cursor: pointer; white-space: nowrap; }
.r.toca { cursor: pointer; }
.vacio { color: var(--t2); padding: 14px 0; }
label.e { display: block; color: var(--t2); font-size: 14px; margin: 10px 2px 6px; }
select.campo { -webkit-appearance: none; }
[hidden] { display: none !important; }
</style>"""
    cuerpo = f"""{css}
<h1 id="nombre">{P.E(nombre)}</h1>
<p class="sub" id="resumen">Cargando el grupo</p>
<div id="quien" hidden>
  <h2>¿Quién eres?</h2>
  <div class="chips" id="quienes"></div>
  <input class="campo" id="nuevo" maxlength="40" placeholder="O escribe tu nombre" autocomplete="name">
  <button class="btn otra" id="agregar-yo" type="button">Soy yo, agregarme</button>
</div>
<div id="todo" hidden>
  <h2>Cómo van</h2>
  <div class="tarjeta" id="saldos"></div>
  <div id="saldar-caja"><h2>Para quedar a mano</h2><div class="tarjeta" id="saldar"></div></div>
  <h2>Agregar un gasto</h2>
  <input class="campo" id="que" maxlength="80" placeholder="Qué fue (cena, Uber, súper)">
  <input class="campo" id="monto" inputmode="decimal" placeholder="Cuánto ($)">
  <label class="e">Pagó</label>
  <div class="chips" id="pago"></div>
  <label class="e">Se divide entre</label>
  <div class="chips" id="entre"></div>
  <button class="btn solido" id="guardar" type="button">Agregar gasto</button>
  <p class="mal" id="error"></p>
  <h2>Gastos</h2>
  <div class="tarjeta" id="gastos"></div>
  <p class="sub" id="tip" hidden style="font-size:14px;margin:8px 2px 0">Para quitar un gasto, tócalo.</p>
  <h2>Personas</h2>
  <div class="chips" id="personas"></div>
  <input class="campo" id="otra" maxlength="40" placeholder="Agregar a alguien más">
  <button class="btn otra" id="agregar-otra" type="button">Agregar persona</button>
  <button class="btn texto" id="cambiar-yo" type="button">No soy yo</button>
  <p class="sub" style="margin-top:24px;font-size:14px">Cualquiera con este link ve y agrega gastos. Ónix no mueve dinero: «Ya le pagó» solo lo apunta.</p>
</div>
<script>
(function () {{
  var T = {json.dumps(token)}, API = "/api/dividir/" + T, LLAVE = "onix-dividir-" + T.slice(0, 10);
  var d = null, pago = null, entre = {{}};
  var $ = function (i) {{ return document.getElementById(i); }};
  var yo = function () {{ try {{ return localStorage.getItem(LLAVE); }} catch (e) {{ return null; }} }};
  var ponerYo = function (v) {{ try {{ v ? localStorage.setItem(LLAVE, v) : localStorage.removeItem(LLAVE); }} catch (e) {{}} }};
  var dinero = function (c) {{ return "$" + (Math.abs(c) / 100).toLocaleString("es-MX", {{ minimumFractionDigits: c % 100 ? 2 : 0, maximumFractionDigits: 2 }}); }};
  var nombre = function (id) {{ var m = (d.miembros || []).find(function (x) {{ return x.id === id; }}); return m ? m.nombre : "Alguien"; }};
  var el = function (tag, clase, texto) {{ var e = document.createElement(tag); if (clase) e.className = clase; if (texto != null) e.textContent = texto; return e; }};
  function fila(t, s, v, clase, boton) {{
    var r = el("div", "r"), n = el("div", "n");
    n.appendChild(el("div", "", t)); if (s) n.appendChild(el("div", "", s));
    r.appendChild(n);
    if (v != null) r.appendChild(el("div", "v " + (clase || ""), v));
    if (boton) r.appendChild(boton);
    return r;
  }}
  function api(cuerpo) {{
    return fetch(API, {{ method: "POST", headers: {{ "Content-Type": "application/json", "X-Onix": "1" }}, body: JSON.stringify(cuerpo) }})
      .then(function (r) {{ return r.json().then(function (j) {{ if (!r.ok || j.ok === false) throw new Error(j.error || "No se pudo"); return j; }}); }});
  }}
  function chipsDe(caja, sel, multi, alTocar) {{
    caja.textContent = "";
    d.miembros.forEach(function (m) {{
      var b = el("button", "chip", m.nombre); b.type = "button";
      b.setAttribute("aria-pressed", multi ? (sel[m.id] ? "true" : "false") : (sel === m.id ? "true" : "false"));
      b.onclick = function () {{ alTocar(m.id); }};
      caja.appendChild(b);
    }});
  }}
  function pintar() {{
    $("nombre").textContent = d.nombre; document.title = d.nombre;
    var mio = yo() && d.miembros.some(function (m) {{ return m.id === yo(); }});
    $("quien").hidden = !!mio; $("todo").hidden = !mio;
    $("resumen").textContent = d.miembros.length + (d.miembros.length === 1 ? " persona" : " personas") + " · " + dinero(d.total) + " en total";
    if (!mio) {{ chipsDe($("quienes"), null, false, function (id) {{ ponerYo(id); pintar(); }}); return; }}
    if (!pago) pago = yo();
    if (!Object.keys(entre).length) d.miembros.forEach(function (m) {{ entre[m.id] = true; }});
    chipsDe($("pago"), pago, false, function (id) {{ pago = id; pintar(); }});
    chipsDe($("entre"), entre, true, function (id) {{ entre[id] = !entre[id]; pintar(); }});
    var s = $("saldos"); s.textContent = "";
    d.miembros.forEach(function (m) {{
      var v = d.saldos[m.id] || 0;
      s.appendChild(fila(m.nombre + (m.id === yo() ? " (tú)" : ""), v > 0 ? "le deben" : v < 0 ? "debe" : "a mano",
                         v ? dinero(v) : "—", v > 0 ? "mas" : v < 0 ? "menos" : ""));
    }});
    var q = $("saldar"); q.textContent = "";
    $("saldar-caja").hidden = !d.sugerencias.length;
    d.sugerencias.forEach(function (x) {{
      var b = el("button", "mini", "Ya le pagó"); b.type = "button";
      b.onclick = function () {{ api({{ accion: "pago", de: x.de, a: x.a, monto: (x.monto / 100).toFixed(2) }}).then(listo, mal); }};
      q.appendChild(fila(nombre(x.de) + " le paga a " + nombre(x.a), dinero(x.monto), null, "", b));
    }});
    var g = $("gastos"); g.textContent = "";
    if (!d.gastos.length) g.appendChild(el("div", "vacio", "Todavía no hay gastos. Agrega el primero arriba."));
    else $("tip").hidden = false;
    d.gastos.slice(0, 200).forEach(function (x) {{
      var s2 = x.tipo === "pago" ? nombre(x.pago) + " le pagó a " + nombre(Object.keys(x.entre)[0])
        : "Pagó " + nombre(x.pago) + " · entre " + Object.keys(x.entre).length;
      var r = fila(x.que, s2 + " · " + new Date(x.t * 1000).toLocaleDateString("es-MX", {{ day: "numeric", month: "short" }}), dinero(x.monto), "");
      r.classList.add("toca"); r.onclick = function () {{ if (confirm("¿Quitar «" + x.que + "» de " + dinero(x.monto) + "?")) api({{ accion: "quitar", id: x.id }}).then(listo, mal); }};
      g.appendChild(r);
    }});
    var p = $("personas"); p.textContent = "";
    d.miembros.forEach(function (m) {{ p.appendChild(el("span", "chip", m.nombre + (m.onix ? " · Ónix" : ""))); }});
  }}
  function listo(j) {{ d = j; $("error").textContent = ""; pintar(); }}
  function mal(e) {{ $("error").textContent = e.message; }}
  $("agregar-yo").onclick = function () {{
    var n = $("nuevo").value.trim(); if (!n) return;
    api({{ accion: "miembro", nombre: n }}).then(function (j) {{
      var m = j.miembros.find(function (x) {{ return x.nombre.toLowerCase() === n.toLowerCase(); }});
      if (m) ponerYo(m.id); entre = {{}}; listo(j);
    }}, function (e) {{ alert(e.message); }});
  }};
  $("agregar-otra").onclick = function () {{
    var n = $("otra").value.trim(); if (!n) return;
    api({{ accion: "miembro", nombre: n }}).then(function (j) {{ $("otra").value = ""; entre = {{}}; listo(j); }}, mal);
  }};
  $("cambiar-yo").onclick = function () {{ ponerYo(null); pago = null; pintar(); scrollTo(0, 0); }};
  $("guardar").onclick = function () {{
    var ids = Object.keys(entre).filter(function (k) {{ return entre[k]; }});
    api({{ accion: "gasto", que: $("que").value, monto: $("monto").value, pago: pago, entre: ids }}).then(function (j) {{
      $("que").value = ""; $("monto").value = ""; listo(j);
    }}, mal);
  }};
  api({{ accion: "ver" }}).then(listo, function (e) {{ $("resumen").textContent = e.message; }});
}})();
</script>"""
    return P.pagina(nombre, cuerpo).replace("<meta charset=\"utf-8\">",
                                            "<meta charset=\"utf-8\"><meta name=\"robots\" content=\"noindex\">", 1)
