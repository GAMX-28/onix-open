"""Vigilar precios: "avísame si el chip baja de 150" / "vigila el precio de esto".

Lee el precio de la página (los datos de producto que traen casi todas las tiendas: JSON-LD, metadatos o el
precio de Amazon) cada 6 horas y te avisa en la app cuando baja de lo que pusiste o, si no pusiste un monto,
cuando baja 5% o más de lo que te avisé la última vez. Sin Claude: no gasta créditos.

Algunas tiendas no dejan leer la página sin navegador; en esas te lo dice al agregarla.
"""
import gzip
import html as H
import json
import logging
import re
import time
import urllib.request
import uuid
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "precios.json"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
       "Chrome/129.0 Safari/537.36")


def _cargar():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except Exception:
        return []


def _guardar(lista):
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVO.write_text(json.dumps(lista, ensure_ascii=False, indent=1), encoding="utf-8")


def _num(t):
    t = str(t).strip().replace("$", "").replace("MXN", "").replace(" ", "")
    if re.match(r"^\d{1,3}(\.\d{3})+(,\d{1,2})?$", t):           # 1.299,00 (formato europeo)
        t = t.replace(".", "").replace(",", ".")
    t = t.replace(",", "")
    try:
        v = float(t)
        return v if 0 < v < 10_000_000 else None
    except ValueError:
        return None


def _pagina(url):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept-Language": "es-MX,es;q=0.9",
                                               "Accept": "text/html,application/xhtml+xml", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=25) as r:
        datos = r.read(4_000_000)
        if r.headers.get("Content-Encoding") == "gzip":
            datos = gzip.decompress(datos)
        return datos.decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def _de_jsonld(html):
    for bloque in re.findall(r'(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html):
        try:
            datos = json.loads(bloque.strip())
        except ValueError:
            continue
        pila = [datos]
        while pila:
            x = pila.pop()
            if isinstance(x, list):
                pila += x
            elif isinstance(x, dict):
                tipo = str(x.get("@type", ""))
                if "Offer" in tipo:
                    for k in ("price", "lowPrice"):
                        v = _num(x.get(k, ""))
                        if v:
                            return v, None
                if "Product" in tipo or "offers" in x:
                    nombre = x.get("name")
                    of = x.get("offers")
                    for o in (of if isinstance(of, list) else [of]):
                        if isinstance(o, dict):
                            for k in ("price", "lowPrice"):
                                v = _num(o.get(k, ""))
                                if v:
                                    return v, nombre
                pila += [v for v in x.values() if isinstance(v, (dict, list))]
    return None, None


def leer(url):
    """(precio, nombre del producto) o lanza RuntimeError con la frase para el usuario."""
    try:
        html = _pagina(url)
    except Exception as e:
        raise RuntimeError(f"la tienda no me dejó abrir la página ({str(e)[:80]})")
    nombre = None
    m = re.search(r'(?i)<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html) or \
        re.search(r"(?is)<title>(.*?)</title>", html)
    if m:
        nombre = H.unescape(m.group(1)).strip()[:120]
    precio, n2 = _de_jsonld(html)
    nombre = n2 or nombre
    if precio is None:
        for pat in (r'(?i)<meta[^>]+(?:property|itemprop|name)=["\'](?:product:price:amount|og:price:amount|price)["\'][^>]+content=["\']([\d.,]+)',
                    r'(?i)itemprop=["\']price["\'][^>]+content=["\']([\d.,]+)',
                    r'(?i)class="a-offscreen">\s*\$\s*([\d,]+\.\d{2})',             # Amazon
                    r'(?i)"priceAmount"\s*:\s*([\d.]+)',
                    r'(?i)andes-money-amount__fraction[^>]*>([\d,.]+)<'):            # Mercado Libre
            m = re.search(pat, html)
            if m and _num(m.group(1)):
                precio = _num(m.group(1))
                break
    if precio is None:
        if re.search(r"(?i)captcha|robot check|access denied|are you a human", html):
            raise RuntimeError("la tienda me pidió comprobar que no soy robot, ahí no puedo vigilar el precio")
        raise RuntimeError("no encontré el precio en la página")
    return precio, nombre


def agregar(url, objetivo=None, nombre=""):
    url = (url or "").strip()
    if not url.startswith("http"):
        return "Necesito el link del producto"
    precio, n = leer(url)
    lista = _cargar()
    for v in lista:
        if v["url"] == url:
            v["objetivo"] = objetivo or v.get("objetivo")
            _guardar(lista)
            return f"Ya lo vigilaba; ahora está en ${precio:,.2f}" + (f", te aviso si baja de ${objetivo:,.2f}" if objetivo else "")
    lista.append({"id": uuid.uuid4().hex[:6], "url": url, "nombre": (nombre or n or url)[:100], "objetivo": objetivo,
                  "precio": precio, "minimo": precio, "avisado": precio, "t": time.time(),
                  "historial": [[int(time.time()), precio]]})
    _guardar(lista)
    meta = f"te aviso si baja de ${objetivo:,.2f}" if objetivo else "te aviso si baja 5% o más"
    return f"Listo, vigilo {(nombre or n or 'ese producto')[:60]}: ahorita está en ${precio:,.2f}, {meta}"


def quitar(clave):
    lista = _cargar()
    c = (clave or "").lower()
    quedan = [v for v in lista if v["id"] != c and c not in v["nombre"].lower()]
    _guardar(quedan)
    return len(lista) - len(quedan)


def revisar():
    """Vuelve a leer todos. Regresa [(vigilado, precio_anterior)] de los que hay que avisar."""
    lista = _cargar()
    avisos = []
    for v in lista:
        try:
            precio, _ = leer(v["url"])
        except Exception as e:
            v["error"] = str(e)[:120]
            continue
        v.pop("error", None)
        antes = v.get("precio")
        v["precio"] = precio
        v["minimo"] = min(precio, v.get("minimo") or precio)
        v["historial"] = (v.get("historial") or [])[-60:] + [[int(time.time()), precio]]
        ref = v.get("avisado") or antes or precio
        if v.get("objetivo"):
            if precio <= v["objetivo"] and (v.get("avisado") is None or precio < v["avisado"] or v["avisado"] > v["objetivo"]):
                avisos.append((dict(v), ref))
                v["avisado"] = precio
        elif precio <= ref * 0.95:
            avisos.append((dict(v), ref))
            v["avisado"] = precio
        elif precio > ref * 1.05:
            v["avisado"] = precio                  # subió: la siguiente baja se mide desde aquí
        time.sleep(2)
    _guardar(lista)
    return avisos


def lista():
    return _cargar()


def tg_lista():
    from html import escape as E
    ls = _cargar()
    if not ls:
        return "<b>Precios que vigilo</b>\nNinguno. Mándame el link y dime <i>avísame si baja de 500</i>.", []
    lineas = ["<b>Precios que vigilo</b>"]
    for v in ls:
        meta = f" · aviso abajo de ${v['objetivo']:,.0f}" if v.get("objetivo") else ""
        err = f"\n   <i>{E(v['error'])}</i>" if v.get("error") else ""
        lineas.append(f'• <a href="{E(v["url"])}">{E(v["nombre"][:60])}</a>\n   ${v["precio"]:,.2f} (el más bajo ${v["minimo"]:,.2f}){meta}{err}')
    botones = [[(f"Dejar de vigilar {v['nombre'][:28]}", f"ext:precio:quitar:{v['id']}")] for v in ls[:8]]
    return "\n".join(lineas), botones


def tg_aviso(v, antes):
    from html import escape as E
    return (f"<b>Bajó de precio</b>\n{E(v['nombre'][:90])}\n${antes:,.2f} → <b>${v['precio']:,.2f}</b>"
            + (f" (querías abajo de ${v['objetivo']:,.2f})" if v.get("objetivo") else "")
            + f'\n<a href="{E(v["url"])}">Abrir</a>')
