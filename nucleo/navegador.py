"""El navegador de Ónix: entra a páginas, les da clic, escribe y baja, y tú lo ves moverse.

Dos formas, en este orden:
1. TU navegador (Brave/Chrome) con la extensión de Ónix (carpeta extension/, se carga una vez): usa la ventana que
   ya tienes abierta con tus sesiones, en UNA pestaña. Si no hay navegador abierto, lo abre. Los clics y el tecleo
   son eventos de verdad (depurador del navegador), así que los sitios los toman como tuyos.
2. Si la extensión no está: una ventana propia de Ónix (Playwright, perfil en ~/.onix/navegador).

Todo corre en un hilo propio con su event loop: así el navegador no se pierde entre órdenes (antes abría una
ventana nueva cada vez). Lee la página como texto con una lista numerada de lo que se puede tocar ([3] botón
"Buscar"): Claude decide rápido y gasta poco; la captura solo cuando hace falta.
Lo sensible pregunta: contraseñas, tarjetas, pagar, comprar, borrar, publicar o mandar algo a tu nombre.
"""
import asyncio
import base64
import itertools
import json
import logging
import os
import re
import subprocess
import threading
from pathlib import Path

log = logging.getLogger("onix")

PERFIL = Path.home() / ".onix" / "navegador"
PUERTO_EXT = int(__import__("os").environ.get("ONIX_NAVEGADOR_PUERTO") or 8767)   # con varios clientes, uno cada quien
LILA = "#B7A6FF"
# Un vistazo más corto: el lector seguro lo lee en cada paso y cada carácter de más es tiempo de espera (30 nov 2026;
# antes 3500 de texto y 80 controles, casi siempre menú y pie de página)
MAX_TEXTO = 2500
MAX_ELEMENTOS = 45
# errores de un clic o de escribir que se arreglan viendo la página otra vez: se regresa el aviso CON la página
# nueva, así Ónix decide en el mismo paso en vez de gastar otro en «ver»
_SE_ARREGLA_VIENDO = re.compile(r"hay algo encima|ya no veo el \[|la página cambió|no encontré «|en la lista \[", re.I)

# ------------------------------------------------------------------ lo sensible
_BOTON_SENSIBLE = re.compile(
    r"\b(pagar|paga|comprar|compra(r)? ahora|finalizar compra|realizar (pedido|pago)|confirmar (compra|pedido|pago)|"
    r"place order|buy now|checkout|pay|transferir|enviar dinero|retirar|depositar|suscrib|contratar|"
    r"eliminar|borrar|delete|remove account|vaciar|cancelar (cuenta|suscripci)|"
    r"publicar|post|tweet|twittear|compartir|share|enviar|send|submit|mandar|responder a todos|"
    r"aceptar (t[ée]rminos|y continuar)|i agree|acepto)\b", re.I)
_BOTON_PAGO = re.compile(
    r"\b(pagar|paga ahora|finalizar (la )?compra|realizar (el )?(pedido|pago)|confirmar (la )?(compra|pedido|pago)|"
    r"place (your )?order|pay( now)?|completar (compra|pago)|hacer pedido|proceder al pago|contratar)\b", re.I)
# llevan al carrito o a la pantalla de pago, todavía no cobran
_A_CHECKOUT = re.compile(r"^(comprar( ahora)?|buy now|agregar al carrito|a[nñ]adir al carrito|add to cart|ir a pagar|"
                         r"continuar( con la compra)?|proceder al pago|checkout|ver carrito|siguiente|"
                         r"(comprar|reservar|apartar|elegir|seleccionar|escoger) (boletos?|entradas?|tickets?|asientos?|"
                         r"lugares|funci[oó]n|horario)\b.*|buy tickets?\b.*|select seats?\b.*)$", re.I)
# llevan a la pantalla donde se pone la tarjeta, no cobran: "Continuar e ir a pagar", "Ir a pagar", "Proceder al pago"
_IR_A_PAGAR = re.compile(r"^(continuar|seguir|avanzar|proceder|ir)\b.{0,20}\b(a|al|e ir a)\s+(pagar|pago|caja|checkout)$", re.I)
# buscar no compra ni manda nada: "Buscar vuelo", "Buscar hoteles", "Ver disponibilidad" (aunque sean tipo submit)
_BUSCAR = re.compile(r"^(?!.*\b(pagar|pago|comprar|compra|reservar|enviar|confirmar|publicar|borrar|eliminar)\b)"
                     r"(buscar|busca|search|find|consultar|ver|filtrar|aplicar|mostrar)\b.{0,40}$", re.I)
_CAMPO_SENSIBLE = re.compile(r"password|contrase|passwd|card|tarjeta|cvv|cvc|cc-|clabe|cuenta bancaria|iban|"
                             r"nip\b|pin\b|token|otp|c[oó]digo de (seguridad|verificaci)|curp|rfc|ssn", re.I)


# los que están hechos sobre Chromium (Safari y Firefox no se pueden manejar así); el ejecutable sale del Info.plist
_APPS_MAC = ["Google Chrome", "Brave Browser", "Microsoft Edge", "Arc", "Chromium", "Vivaldi", "Opera", "Dia", "Comet",
             "Helium", "Thorium", "Google Chrome Canary"]


_bajando = threading.Lock()


def bajar_chromium(espera=600):
    """Baja el Chromium de Playwright para que Ónix tenga con qué navegar aunque la compu no traiga Chrome.
    True si quedó. Un solo intento a la vez; tarda uno o dos minutos la primera vez."""
    import subprocess
    with _bajando:
        try:
            r = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], capture_output=True,
                               text=True, timeout=espera)
        except (OSError, subprocess.SubprocessError) as e:
            log.warning("No pude bajar el navegador de Ónix: %s", e)
            return False
        if r.returncode != 0:
            log.warning("No pude bajar el navegador de Ónix: %s", (r.stderr or r.stdout or "")[-300:])
            return False
        log.info("Navegador propio de Ónix descargado")
        return True


def _binario_mac(app):
    import plistlib
    for raiz in (Path("/Applications"), Path.home() / "Applications"):
        cont = raiz / f"{app}.app" / "Contents"
        try:
            nombre = plistlib.loads((cont / "Info.plist").read_bytes()).get("CFBundleExecutable") or app
        except (OSError, ValueError, plistlib.InvalidFileException):
            nombre = app
        b = cont / "MacOS" / nombre
        if b.exists():
            return str(b)
    return None


def _ejecutable():
    """El .exe de tu navegador si es Chromium (Brave, Chrome, Edge); si tu predeterminado es Firefox, el primero que haya.
    En la Mac: el de /Applications (Safari no sirve: Ónix maneja navegadores Chromium)."""
    import sys
    if sys.platform == "darwin":
        for app in _APPS_MAC:
            b = _binario_mac(app)
            if b:
                return b
        return None
    try:
        from . import acciones as A
        exe = A.navegador_predeterminado()
    except Exception:
        exe = None
    if exe and Path(exe).name.lower() in ("brave.exe", "chrome.exe", "msedge.exe", "vivaldi.exe", "opera.exe"):
        return exe
    loc, pf, pf86 = os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")
    for p in (rf"{pf}\BraveSoftware\Brave-Browser\Application\brave.exe", rf"{loc}\BraveSoftware\Brave-Browser\Application\brave.exe",
              rf"{pf}\Google\Chrome\Application\chrome.exe", rf"{loc}\Google\Chrome\Application\chrome.exe",
              rf"{pf86}\Microsoft\Edge\Application\msedge.exe", rf"{pf}\Microsoft\Edge\Application\msedge.exe"):
        if p and os.path.exists(p):
            return p
    return None


def _version_extension():
    try:
        src = (Path(__file__).resolve().parent.parent / "extension" / "background.js").read_text(encoding="utf-8")
        return re.search(r'const VERSION = "([^"]+)"', src).group(1)
    except Exception:
        return None


def _sin_repetidos(texto):
    """El texto sin renglones repetidos (el menú dos veces, «Comprar» en cada tarjeta) ni huecos de más."""
    vistos, salida = set(), []
    for linea in (texto or "").splitlines():
        x = " ".join(linea.split())
        if not x:
            if salida and salida[-1]:
                salida.append("")
            continue
        k = x.lower()
        # solo renglones largos sin números ni precios: los horarios («16:00»), precios («$85.00») y estados
        # («Agotado») se repiten de tarjeta en tarjeta y son justo lo que importa (antes se borraban)
        if len(x) >= 25 and not re.search(r"[\d$€]", x) and k in vistos:
            continue
        vistos.add(k)
        salida.append(x)
    return "\n".join(salida).strip()


def formatear(d, completo=False):
    lineas = [f"Página: {d['titulo'][:100]}", f"URL: {d['url'][:160]}",
              f"Vas en {d['y']} de {max(d['alto'] - d['vista'], 0)} px de scroll"]
    if d.get("cerradas"):
        lineas.append("Cerré solo unos avisos que estorbaban (cookies/promos): " + " | ".join(d["cerradas"]))
    if d.get("ventana"):
        lineas.append(f"Hay una ventana abierta encima de la página: «{d['ventana']}». Mientras esté abierta solo se puede tocar "
                      "lo de adentro (abajo va nada más eso). Si trae buscador, escribe ahí lo que buscas; marca la opción "
                      "y confirma con su botón. Para salir sin elegir: tecla Escape.")
    for v in ([] if d.get("ventana") else d.get("encima") or []):
        lineas.append(f"OJO, hay una ventanita encima de la página (resuélvela primero, no la ignores): “{v}”")
    lineas += ["", "Lo que se puede tocar:"]
    for e in d["elementos"]:
        q = {"a": "link", "button": "botón", "select": "lista", "textarea": "cuadro de texto", "opcion": "opción"}.get(e["t"], e["t"])
        if e["t"] == "input":
            q = {"checkbox": "casilla", "radio": "opción", "submit": "botón", "button": "botón", "search": "buscador",
                 "password": "contraseña"}.get(e["tipo"], f"campo {e['tipo'] or 'texto'}")
        extra = f" = “{e['valor']}”" if e.get("valor") else ""
        if e.get("opciones"):
            extra += " (opciones: " + " | ".join(e["opciones"]) + ")"
        lineas.append(f"[{e['n']}] {q} “{e['txt'] or e['campo'][:40]}”{extra}")
    texto = _sin_repetidos(d["texto"])
    lim = MAX_TEXTO * (3 if completo else 1)
    lineas += ["", "Texto de la página:", texto[:lim] + (" …(sigue, usa bajar o ver completo)" if len(texto) > lim else "")]
    return "\n".join(lineas)


_ID_EXT = Path.home() / ".onix" / "extension_id.txt"


def _extension_conocida(origen):
    """Solo TU extensión: la primera que se conecta se recuerda y después ya no entra otra (otra extensión o un
    programa podrían hacerse pasar por ella y recibir lo que lees en tus páginas). Si reinstalas la extensión y le
    cambia el ID, borra ~/.onix/extension_id.txt."""
    ext = origen.split("://", 1)[-1].strip("/")
    if not re.fullmatch(r"[a-p]{32}", ext):
        return False
    try:
        conocida = _ID_EXT.read_text(encoding="utf-8").strip()
    except OSError:
        conocida = ""
    if not conocida:
        try:
            _ID_EXT.parent.mkdir(parents=True, exist_ok=True)
            _ID_EXT.write_text(ext, encoding="utf-8")
            log.info("Navegador: recordé tu extensión (%s)", ext)
        except OSError:
            pass
        return True
    return conocida == ext


# ================================================================== tu navegador, por la extensión
class Extension:
    def __init__(self):
        self.ws = None
        self.ids = itertools.count(1)
        self.pend = {}
        self.conectada = asyncio.Event()

    async def servir(self):
        import websockets

        async def manejar(ws, *_):
            hdrs = getattr(getattr(ws, "request", None), "headers", None) or getattr(ws, "request_headers", {})
            origen = (hdrs.get("Origin") or "") if hdrs else ""
            if not origen.startswith("chrome-extension://") or not _extension_conocida(origen):
                log.warning("Navegador: conexión rechazada de %r", origen)
                await ws.close()
                return
            self.ws = ws
            log.info("Extensión de Ónix conectada (%s)", origen)
            try:
                async for crudo in ws:
                    m = json.loads(crudo)
                    if "hola" in m:                     # ¿trae la versión que está en disco? si no, que se recargue sola
                        en_disco = _version_extension()
                        if en_disco and str(m.get("version")) != en_disco:
                            log.info("Extensión vieja (%s), la recargo a %s", m.get("version"), en_disco)
                            await ws.send(json.dumps({"id": 0, "cmd": "recargar"}))
                        else:
                            self.conectada.set()
                        continue
                    f = self.pend.pop(m.get("id"), None)
                    if f and not f.done():
                        f.set_result(m)
            except Exception as e:
                log.debug("extensión: %s", e)
            finally:
                if self.ws is ws:
                    self.ws = None
                    self.conectada.clear()
                    log.info("Extensión de Ónix desconectada")

        await websockets.serve(manejar, "127.0.0.1", PUERTO_EXT, max_size=16 * 1024 * 1024)
        log.info("Navegador: esperando la extensión en 127.0.0.1:%s", PUERTO_EXT)

    async def pedir(self, cmd, timeout=40, **args):
        if not self.ws:
            raise ConnectionError("sin extensión")
        i = next(self.ids)
        f = asyncio.get_running_loop().create_future()
        self.pend[i] = f
        await self.ws.send(json.dumps({"id": i, "cmd": cmd, **args}))
        r = await asyncio.wait_for(f, timeout)
        if not r.get("ok"):
            raise RuntimeError(r.get("error") or "falló")
        return r.get("r")


# ================================================================== la ventana propia (si no hay extensión)
_JS_LEER = None   # se toma de la extensión para que las dos lean igual


def _js_extension(nombre):
    src = (Path(__file__).resolve().parent.parent / "extension" / "background.js").read_text(encoding="utf-8")
    i = src.index(f"function {nombre}(")
    d, j = 0, src.index("{", i)
    for k in range(j, len(src)):
        d += src[k] == "{"
        d -= src[k] == "}"
        if d == 0:
            return src[i:k + 1]


class VentanaOnix:
    def __init__(self):
        self._pw = self.ctx = self.pagina = None

    async def _asegurar(self):
        if self.ctx:
            try:
                if self.pagina and not self.pagina.is_closed():
                    return
                vivas = [p for p in self.ctx.pages if not p.is_closed()]
                self.pagina = vivas[-1] if vivas else await self.ctx.new_page()
                return
            except Exception:
                self.ctx = None
        from playwright.async_api import async_playwright
        if not self._pw:
            self._pw = await async_playwright().start()
        PERFIL.mkdir(parents=True, exist_ok=True)
        exe = _ejecutable()
        op = dict(headless=False, no_viewport=True, args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
                  ignore_default_args=["--enable-automation"])
        if exe:
            op["executable_path"] = exe
        else:
            op["channel"] = "chrome"
        try:
            self.ctx = await self._pw.chromium.launch_persistent_context(str(PERFIL), **op)
        except Exception as e:
            if exe:
                raise
            # sin Chrome, Brave ni Edge instalados (pasó en la Mac): el Chromium que trae Playwright, si está
            op.pop("channel", None)
            try:
                self.ctx = await self._pw.chromium.launch_persistent_context(str(PERFIL), **op)
            except Exception:
                # tampoco está: Ónix se baja el suyo (una sola vez, unos 150 MB) y vuelve a intentar
                if not await asyncio.to_thread(bajar_chromium):
                    raise RuntimeError("Para navegar por ti necesito Chrome, Brave, Edge u otro navegador Chromium "
                                       "instalado en esta compu (Safari no se deja manejar), y no pude bajar el "
                                       "mío; revisa tu internet") from e
                self.ctx = await self._pw.chromium.launch_persistent_context(str(PERFIL), **op)
        self.ctx.on("page", lambda p: setattr(self, "pagina", p))
        self.pagina = self.ctx.pages[0] if self.ctx.pages else await self.ctx.new_page()
        log.info("Ventana propia de Ónix abierta (%s)", exe or "chrome")

    async def _quieto(self, ms=8000):
        try:
            await self.pagina.wait_for_load_state("domcontentloaded", timeout=ms)
            await self.pagina.wait_for_load_state("networkidle", timeout=2500)
        except Exception:
            pass

    async def pedir(self, cmd, **m):
        await self._asegurar()
        p = self.pagina
        await p.bring_to_front()
        if cmd == "abrir":
            if p.url not in ("about:blank", "") and m.get("nueva"):
                p = self.pagina = await self.ctx.new_page()
            await p.goto(m["url"], wait_until="domcontentloaded", timeout=30000)
            await self._quieto()
            return {}
        if cmd == "leer":
            await self._quieto(4000)
            return await p.evaluate(f"({_js_extension('LEER')})({int(m.get('max') or MAX_ELEMENTOS)}, '{LILA}')")
        if cmd == "buscar_texto":
            return await p.evaluate(f"({_js_extension('BUSCAR_TEXTO')})({json.dumps(m.get('texto', ''))})")
        if cmd == "clic_texto":
            r = await p.evaluate(f"(() => {{ {_js_extension('APUNTAR')}\n{_js_extension('POR_TEXTO')}\n return POR_TEXTO({json.dumps(m.get('texto', ''))}, '{LILA}') ? APUNTAR('t', '{LILA}') : null; }})()")
            if not r:
                raise LookupError(f"No encontré «{m.get('texto')}» en la página")
            await asyncio.sleep(0.4)
            await p.mouse.click(r["x"], r["y"])
            await self._quieto()
            return r
        if cmd in ("clic", "escribir", "elegir"):
            r = await p.evaluate(f"({_js_extension('APUNTAR')})({int(m['n'])}, '{LILA}')")
            if not r:
                raise LookupError(f"Ya no veo el [{m['n']}]: la página cambió, vuelve a ver")
            await asyncio.sleep(0.4)
            el = p.locator(f'[data-onix="{int(m["n"])}"]').first
            if cmd == "elegir":
                await el.select_option(label=m.get("texto", ""))
            else:
                await p.mouse.click(r["x"], r["y"])
                if cmd == "escribir":
                    try:
                        await el.fill("")
                    except Exception:
                        pass
                    await p.keyboard.type(m.get("texto", ""), delay=25)
                    if m.get("enter"):
                        await p.keyboard.press("Enter")
                    else:
                        await asyncio.sleep(0.9)
            await self._quieto()
            return r
        if cmd == "tecla":
            await p.keyboard.press(m.get("tecla") or "Enter")
            await self._quieto(4000)
            return True
        if cmd == "bajar":
            await p.mouse.wheel(0, m.get("dy", 700))
            await asyncio.sleep(0.6)
            return True
        if cmd == "atras":
            await p.go_back(wait_until="domcontentloaded")
            await self._quieto()
            return True
        if cmd == "captura":
            return "data:image/jpeg;base64," + base64.b64encode(await p.screenshot(type="jpeg", quality=60)).decode()
        if cmd == "pestanas":
            return [{"id": i, "titulo": await x.title(), "url": x.url, "activa": x == p, "onix": True}
                    for i, x in enumerate(self.ctx.pages) if not x.is_closed()]
        if cmd in ("ir_pestana", "cerrar_pestana"):
            vivas = [x for x in self.ctx.pages if not x.is_closed()]
            x = vivas[int(m["tab"])]
            if cmd == "cerrar_pestana":
                await x.close()
                self.pagina = None
            else:
                self.pagina = x
                await x.bring_to_front()
            return True
        raise ValueError(cmd)


class _Regresa(Exception):
    """Una acción que contesta algo propio (pestañas, captura, Docs) en vez de la página."""
    def __init__(self, valor):
        super().__init__("regresa")
        self.valor = valor


class SinExtension(RuntimeError):
    """En tu PC o tu Mac la extensión no contestó: la tarea web va con usar la compu en tu navegador de siempre."""


def ventana_aparte_permitida():
    """La ventana propia (Playwright) solo en la nube, que no tiene pantalla, o si se pide con ONIX_NAVEGADOR_APARTE=1.
    En tu compu era «un navegador aparte»: sin tus sesiones, lento al abrir y te confundía (27 nov 2026)."""
    import sys
    return bool(os.environ.get("ONIX_NUBE")) or os.environ.get("ONIX_NAVEGADOR_APARTE") == "1" or \
        sys.platform not in ("darwin", "win32")


# ================================================================== lo que usa el cerebro
class Navegador:
    def __init__(self):
        self.loop = None
        self.ext = None
        self.propia = None
        self.elementos = {}
        self.url = ""
        self._listo = threading.Event()

    def _arrancar(self):
        if self.loop:
            return
        def correr():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.ext = Extension()
            self.propia = VentanaOnix()
            self._candado = asyncio.Lock()
            try:
                self.loop.run_until_complete(self.ext.servir())
            except Exception as e:
                log.warning("Navegador: no pude abrir el puerto %s para la extensión: %s", PUERTO_EXT, e)
            self._listo.set()
            self.loop.run_forever()
        threading.Thread(target=correr, daemon=True, name="navegador").start()
        self._listo.wait(10)

    def iniciar(self):
        """Prende el servidor de la extensión al arrancar Ónix (para que se conecte sola)."""
        self._arrancar()

    def fondo(self, cmd, espera=60, **kw):
        """Para lo que Ónix vigila solo (el seguimiento de un envío): una pestaña de fondo en TU navegador, con tu
        sesión, que no se pasa al frente. Se llama desde cualquier hilo. cmd: fondo_leer (url, tab) o fondo_cerrar
        (tab). Sin la extensión conectada truena con ConnectionError: aquí no sirve la ventana aparte, no trae tu
        sesión."""
        self._arrancar()
        if not self.ext or not self.ext.ws:
            raise ConnectionError("La extensión de Ónix no está conectada al navegador")
        f = asyncio.run_coroutine_threadsafe(self.ext.pedir(cmd, timeout=espera, **kw), self.loop)
        return f.result(espera + 5)

    async def hacer(self, accion, **kw):
        """Para llamarlo desde cualquier event loop (el del cerebro): corre en el hilo del navegador."""
        self._arrancar()
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(self._hacer(accion, **kw), self.loop))

    async def _backend(self):
        if self.ext.ws:
            return self.ext, True
        exe, espera = _ejecutable(), 1.5
        if exe and not _corriendo(Path(exe).name):     # no hay navegador abierto: ábrelo (con TU perfil) y espera a la extensión
            if ".app/Contents/MacOS/" in exe:             # en la Mac se abre como app (con tu perfil de siempre)
                subprocess.Popen(["open", "-a", exe.split(".app/")[0] + ".app"])
            else:
                subprocess.Popen([exe], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            log.info("Abrí tu navegador para que Ónix lo maneje")
            espera = 10
        try:
            await asyncio.wait_for(self.ext.conectada.wait(), espera)
            return self.ext, True
        except asyncio.TimeoutError:
            if not ventana_aparte_permitida():
                raise SinExtension("La extensión de Ónix no está conectada en tu navegador") from None
            return self.propia, False

    async def _hacer(self, accion, url="", n=None, texto="", enter=False, tecla="", completo=False, nueva=False,
                     numero=""):
        aviso = ""
        if accion in ("wa_enviar", "wa_leer"):            # WhatsApp Web (en la nube): su propia pestaña
            if not self.ext.ws:
                try:
                    await asyncio.wait_for(self.ext.conectada.wait(), 10)
                except asyncio.TimeoutError:
                    raise RuntimeError("La extensión de Ónix no está conectada al navegador")
            return await self.ext.pedir(accion, timeout=90, numero=numero, texto=texto, n=n or 15)
        async with self._candado:
            b, tuyo = await self._backend()
            nota = "" if tuyo else "\n(Sin la extensión de Ónix: usé una ventana aparte. Que el usuario la cargue para usar su navegador.)"
            if accion == "buscar":                         # buscar un texto en toda la página, no solo en el vistazo
                r = await b.pedir("buscar_texto", texto=texto) or {}
                if not r.get("total"):
                    return f"«{texto}» no sale en esta página ({self.url[:120] or 'la pestaña de Ónix'})." + nota
                bajo = r.get("bajo", True)               # (la extensión vieja no lo dice: antes siempre bajaba o lo decía)
                return (f"«{texto}» sale {r['total']} {'vez' if r['total'] == 1 else 'veces'} en la página "
                        + ("(ya bajé hasta la primera)" if bajo else "(no pude bajar hasta ahí)")
                        + ". Alrededor de donde sale:\n" + "\n".join(f"- …{x}…" for x in r.get("trozos") or []) + nota)
            try:
                await self._accion(b, tuyo, accion, url, n, texto, enter, tecla, nueva)
            except _Regresa as r:
                return r.valor
            except (RuntimeError, LookupError) as e:
                if not _SE_ARREGLA_VIENDO.search(str(e)):
                    raise
                aviso = f"OJO, no se pudo: {e}. Así está la página ahora (con números nuevos):\n\n"
                log.info("navegar %s: %s (regreso la página nueva)", accion, str(e)[:160])
            d = await b.pedir("leer", max=MAX_ELEMENTOS)
            self.elementos = {e["n"]: e for e in d["elementos"]}
            self.url = d["url"]
            if d.get("cerradas"):
                log.info("Navegador: cerré solo %s", " | ".join(d["cerradas"])[:200])
            return aviso + formatear(d, completo) + nota

    async def _accion(self, b, tuyo, accion, url, n, texto, enter, tecla, nueva):
        """Hace la acción en la página. Las que contestan algo propio (pestañas, captura, Docs) lo avientan con
        _Regresa; las demás terminan y _hacer lee la página como quedó."""
        nota = "" if tuyo else "\n(Sin la extensión de Ónix: usé una ventana aparte. Que el usuario la cargue para usar su navegador.)"
        if accion == "abrir":
            if not re.match(r"^[a-z]+://", url):
                url = "https://" + url if "." in url and " " not in url else "https://www.google.com/search?q=" + url
            await b.pedir("abrir", url=url, nueva=nueva)
        elif accion == "clic_texto":
            await b.pedir("clic_texto", texto=texto)
        elif accion in ("clic", "escribir", "elegir"):
            await b.pedir(accion, n=int(n), texto=texto, enter=enter)
        elif accion == "tecla":
            await b.pedir("tecla", tecla=tecla or "Enter")
        elif accion in ("bajar", "subir"):
            await b.pedir("bajar", dy=700 if accion == "bajar" else -700)
        elif accion == "atras":
            await b.pedir("atras")
        elif accion == "captura":
            raise _Regresa(await b.pedir("captura"))
        elif accion == "pestanas":
            ts = await b.pedir("pestanas")
            self._pestanas = ts
            raise _Regresa("\n".join(f"{i + 1}. {t['titulo'] or t['url']}" + ("  ← Ónix" if t.get("onix") else "") +
                                     ("  (al frente)" if t.get("activa") else "") for i, t in enumerate(ts)) + nota)
        elif accion in ("ir_pestana", "cerrar_pestana"):
            ts = getattr(self, "_pestanas", None) or await b.pedir("pestanas")
            if not n or not 1 <= int(n) <= len(ts):
                raise _Regresa("Esa pestaña no existe; usa pestanas para ver la lista")
            await b.pedir(accion, tab=ts[int(n) - 1]["id"] if tuyo else int(n) - 1)
        elif accion in ("docs_nuevo", "docs_pegar"):          # Google Docs en vivo (nucleo/gdocs.py)
            if not tuyo:
                raise RuntimeError("Para escribir en Google Docs hace falta la extensión de Ónix en tu navegador")
            r = await b.pedir(accion, texto=texto, timeout=60)
            if accion == "docs_nuevo":
                self.url = (r or {}).get("url", "")
                raise _Regresa(f"Documento abierto: {self.url}")
            raise _Regresa("ok")
        elif accion == "docs_pdf":
            if not tuyo:
                raise RuntimeError("Para sacar el PDF hace falta la extensión de Ónix en tu navegador")
            raise _Regresa(await b.pedir("docs_pdf", timeout=120))
        elif accion == "pestana_actual":                  # lo que él tiene al frente, completo
            if not tuyo:
                raise _Regresa("No puedo leer tu pestaña sin la extensión de Ónix; usa ver_pantalla")
            d = await b.pedir("leer_activa")
            self.elementos = {e["n"]: e for e in d["elementos"]}
            self.url = d["url"]
            extra = ""
            if d.get("archivos"):
                extra = "\n\nArchivos en la página:\n" + "\n".join(f"- {a['txt'] or 'archivo'}: {a['href']}" for a in d["archivos"])
            from .escuela import avisos_ia
            aviso = avisos_ia(d["texto"])
            d["texto"] = d["texto"][:MAX_TEXTO * 6]
            raise _Regresa(((aviso + "\n\n") if aviso else "") +
                           formatear(d, completo=True).replace("…(sigue, usa bajar o ver completo)", "") + extra)
        elif accion != "ver":
            raise _Regresa(f"No sé hacer «{accion}» en el navegador")


    async def captura(self):
        dato = await self.hacer("captura")
        return dato.split(",", 1)[1]

    def es_pago(self, n=None, texto=""):
        """¿Es el botón que cobra? (eso va por la herramienta compra, que revisa el presupuesto)."""
        if n is not None:
            e = self.elementos.get(n) or {}
            texto = e.get("txt") or ""
        if texto and _A_CHECKOUT.search(texto.strip()) and "amazon." in (self.url or ""):
            return True                                  # en Amazon "Comprar ahora" puede cobrar de un clic
        if texto and _IR_A_PAGAR.search(texto.strip()):
            return False                                 # solo lleva a poner la tarjeta
        return bool(texto and len(texto) < 60 and _BOTON_PAGO.search(texto))

    def sensible(self, accion, n=None, texto="", url=""):
        """Descripción para pedir permiso, o None si es inofensivo."""
        try:
            from . import permisos as P
            if url and P._DINERO.search(url):
                return f"Abrir {url[:80]} (es de dinero)"
        except Exception:
            pass
        txt = texto if accion == "clic_texto" else ((self.elementos.get(n) or {}).get("txt") or "")
        if accion in ("clic", "clic_texto") and txt and _A_CHECKOUT.search(txt.strip()):
            return None                                  # solo avanza al pago; el cobro lo cuida la herramienta compra
        if accion in ("clic", "clic_texto") and txt and _IR_A_PAGAR.search(txt.strip()):
            return None                                  # lleva a la pantalla de pago; ahí se detiene
        if accion in ("clic", "clic_texto") and txt and _BUSCAR.search(txt.strip()):
            return None                                  # buscar es inofensivo, no pidas permiso
        if accion == "clic_texto":
            return f"Darle clic a «{texto[:50]}» en {self.url[:60]}" if _BOTON_SENSIBLE.search(texto or "") else None
        e = self.elementos.get(n) if n is not None else None
        if not e:
            return None
        nombre = f"{e.get('txt') or ''} {e.get('campo') or ''}"
        if accion == "escribir" and (_CAMPO_SENSIBLE.search(nombre) or e.get("tipo") == "password"):
            return f"Escribir en «{(e.get('txt') or e.get('campo'))[:40]}» (dato sensible)"
        if accion == "clic" and (_BOTON_SENSIBLE.search(e.get("txt") or "") or e.get("tipo") == "submit"):
            return f"Darle clic a «{(e.get('txt') or 'enviar')[:50]}» en {self.url[:60]}"
        return None


def _corriendo(exe):
    if os.name != "nt":
        try:                                           # en la Mac: ¿hay un proceso con ese nombre?
            return subprocess.run(["pgrep", "-x", exe], capture_output=True, timeout=5).returncode == 0
        except Exception:
            return False
    try:
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH"], capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return exe.lower() in r.stdout.lower()
    except Exception:
        return True


NAV = Navegador()
