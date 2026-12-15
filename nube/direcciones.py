"""La dirección de cada Ónix: <direccion>.onixpin.com. La escoge el cliente al crear su cuenta (o en la bienvenida, o
en Ajustes) y la puede cambiar una vez.

Reglas (docs/seguridad/subdominios.md):
- Solo a-z, 0-9 y guion en medio, empezando con letra; de 3 a 20; sin guiones dobles ni al inicio o al final; nada de «xn--» (punycode).
- No se parece a nada protegido: lo apartado (técnico, cuentas, soporte, pagos, correo, marcas, lo del dueño) se compara
  por su «esqueleto» (UTS #39 en chiquito: 0→o, 1→l, rn→m, vv→w…), así «a1ex», «onlx» o «s0porte» tampoco pasan.
- Sin groserías (español e inglés), ni dentro de la palabra cuando son claras.
- Las sugerencias salen del nombre (ana, analopez, ana-lopez, alopez, ana-qro) y nunca con números corridos: un «-2»
  delata cuántos clientes hay.
Este módulo no sabe quién tiene qué: recibe una función ocupada(d) -> bool."""
import re
import unicodedata

MIN, MAX = 3, 20
_FORMA = re.compile(r"[a-z](?:[a-z0-9]|-(?=[a-z0-9])){1,18}[a-z0-9]")   # empieza con letra (es su usuario de Linux)

# lo que nadie puede tener: infraestructura, correo, autenticación, soporte, pagos, legal, marcas y lo del dueño
APARTADOS = {
    # infraestructura y nombres que piden los navegadores, el correo y los certificados
    "www", "www1", "www2", "api", "apis", "app", "apps", "admin", "administrador", "administracion", "adm", "root",
    "sistema", "system", "sys", "portal", "panel", "dashboard", "consola", "console", "server", "servidor", "nube",
    "cloud", "host", "hosting", "node", "nodo", "cdn", "static", "estatico", "assets", "media", "img", "imagenes",
    "files", "archivos", "descargas", "download", "downloads", "upload", "uploads", "dev", "devel", "test", "tests",
    "testing", "prueba", "pruebas", "staging", "stage", "beta", "alpha", "demo", "sandbox", "preview", "prod",
    "produccion", "local", "localhost", "internal", "interno", "intranet", "vpn", "proxy", "gateway", "tunel",
    "tunnel", "relay", "relevo", "ns", "ns0", "ns1", "ns2", "ns3", "ns4", "dns", "mx", "mx1", "mx2", "mail", "email",
    "correo", "correos", "smtp", "imap", "pop", "pop3", "webmail", "postmaster", "hostmaster", "webmaster", "abuse",
    "noreply", "no-reply", "autoconfig", "autodiscover", "mta-sts", "dmarc", "dkim", "spf", "bimi", "wpad", "isatap",
    "ftp", "sftp", "ssh", "git", "svn", "ldap", "mqtt", "ws", "wss", "rtc", "turn", "stun", "sip", "voip", "metrics",
    "monitor", "status", "estado", "health", "salud-api", "uptime", "logs", "log", "grafana", "kibana", "jenkins",
    "ci", "cd", "docs", "doc", "documentacion", "wiki", "blog", "news", "noticias", "foro", "forum", "comunidad",
    "community", "well-known", "mcp", "webhook", "webhooks", "hooks", "callback", "callbacks", "oauth", "openid",
    "sso", "saml", "auth", "authz", "autenticacion", "login", "logout", "signin", "signup", "entrar", "salir",
    "registro", "registrar", "registrate", "cuenta", "cuentas", "account", "accounts", "perfil", "profile", "usuario",
    "usuarios", "user", "users", "clave", "claves", "password", "passwords", "contrasena", "contrasenas", "passkey",
    "passkeys", "token", "tokens", "verificar", "verificacion", "verify", "confirmar", "recuperar", "reset",
    "seguridad", "security", "secure", "seguro", "privacidad", "privacy", "legal", "terminos", "terms", "aviso",
    "avisos", "cookies", "gdpr", "lfpdppp", "arco",
    # soporte y ventas
    "soporte", "support", "ayuda", "help", "helpdesk", "contacto", "contact", "hola", "info", "informes", "ventas",
    "sales", "marketing", "prensa", "press", "equipo", "team", "staff", "empleos", "jobs", "careers", "oficial",
    "official", "verificado", "verified", "moderador", "moderator", "mod", "bot", "bots", "asistente", "assistant",
    # pagos y dinero
    "pago", "pagos", "pay", "payment", "payments", "billing", "factura", "facturas", "facturacion", "invoice",
    "cobro", "cobros", "checkout", "tienda", "store", "shop", "precios", "pricing", "planes", "plans", "suscripcion",
    "banco", "bank", "wallet", "cartera", "cripto", "crypto",
    # marcas y lo del dueño (nadie se hace pasar por Ónix, GAMZ ni Alex)
    "onix", "onyx", "onixpin", "pin", "gamz", "gamzcorp", "gamz-corp", "alex", "alex-rivera", "alexrivera",
    "marbella", "anthropic", "claude", "openai", "chatgpt", "gemini", "google", "apple",
    "icloud", "microsoft", "whatsapp", "telegram", "meta", "facebook", "instagram", "tiktok", "amazon", "paypal",
    "mercadopago", "mercadolibre", "binance", "spotify", "netflix", "uber", "sat", "imss", "infonavit", "gob",
    "gobierno", "bbva", "banorte", "santander", "telcel", "cloudflare", "tailscale", "github", "oracle",
}
# también lo que EMPIECE así (onix-soporte, alex-oficial, soporte-onix se atrapan por el esqueleto de cada pedazo)
_PREFIJOS_PROTEGIDOS = ("onix", "onyx", "gamz", "alex", "marbella", "soporte", "support", "admin", "oficial", "official",
                        "seguridad", "security", "login", "verific", "pago", "billing", "anthropic", "claude", "google",
                        "apple", "paypal", "binance", "whatsapp")

GROSERIAS = {
    "puta", "puto", "putas", "putos", "pendejo", "pendeja", "pendejos", "verga", "vergas", "chinga", "chingada",
    "chingado", "chingar", "chingon", "culero", "culera", "culo", "mierda", "pinche", "cabron", "cabrona", "joto",
    "maricon", "marica", "zorra", "perra", "mamada", "mamadas", "mamon", "pito", "panocha", "pucha", "coger",
    "cogida", "naco", "nazi", "hitler", "estupido", "idiota", "imbecil", "malparido", "gonorrea", "pija", "concha",
    "fuck", "fucker", "fucking", "shit", "bitch", "bitches", "cunt", "dick", "cock", "pussy", "asshole", "bastard",
    "whore", "slut", "nigger", "nigga", "faggot", "fag", "retard", "porn", "porno", "xxx", "sex", "sexo", "nsfw",
    "rape", "violar", "violacion", "kill", "matar", "anal", "anus", "semen", "pene", "vagina",
}
# las que se buscan también DENTRO (son largas o inequívocas; «sex» o «culo» dentro de otras palabras dan falsos
# positivos: «essex», «calculo», «computadora»)
_GROSERIAS_DENTRO = {"pendej", "verga", "chingad", "culero", "mierda", "pinche", "cabron", "maricon",
                     "fuck", "shit", "bitch", "cunt", "asshole", "nigger", "nigga", "faggot", "whore", "porno",
                     "malparid", "gonorrea", "hitler"}

# UTS #39 en chiquito: lo que a la vista se confunde, al mismo «esqueleto». Primero los pares de letras.
_PARES = (("rn", "m"), ("vv", "w"), ("cl", "d"), ("nn", "m"))
_UNO = str.maketrans({"0": "o", "1": "l", "i": "l", "j": "l", "!": "l", "|": "l", "3": "e", "4": "a", "5": "s",
                      "7": "t", "8": "b", "9": "g", "6": "g", "2": "z", "y": "i", "-": "", "_": "", ".": ""})


def normal(texto):
    """Lo que escribió, en minúsculas, sin acentos ni espacios a los lados (Ana López -> ana lopez)."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return t.lower().strip()


def esqueleto(d):
    """onlx, 0nix, onix -> «onlx»; a1ex, alex -> «alex»…: dos direcciones con el mismo esqueleto se ven igual."""
    s = str(d or "").lower()
    for a, b in _PARES:
        s = s.replace(a, b)
    s = s.translate(_UNO)
    # y las letras dobles cuentan como una (gaaael, onnix)
    return re.sub(r"(.)\1+", r"\1", s)


_ESQ_APARTADOS = {esqueleto(x) for x in APARTADOS}
_ESQ_PREFIJOS = tuple(esqueleto(x) for x in _PREFIJOS_PROTEGIDOS)


def motivo(d):
    """None si la dirección se puede usar (falta revisar que esté libre); si no, por qué no, para mostrárselo."""
    d = str(d or "")
    if d != d.strip().lower() or any(ord(ch) > 127 for ch in d):
        return "Solo letras minúsculas sin acentos, números y guiones."
    if len(d) < MIN:
        return f"Muy corta: mínimo {MIN}."
    if len(d) > MAX:
        return f"Muy larga: máximo {MAX}."
    if d.startswith("xn--") or "--" in d:
        return "Sin guiones dobles."
    if not _FORMA.fullmatch(d):
        return "Empieza con letra; solo letras, números y guiones en medio (sin guion al final)."
    pedazos = [d] + d.split("-")
    if d in APARTADOS or any(esqueleto(p) in _ESQ_APARTADOS for p in pedazos if len(p) >= 3):
        return "Esa está apartada."
    esq = esqueleto(d)
    if any(esq.startswith(p) for p in _ESQ_PREFIJOS) or any(esqueleto(p).startswith(_ESQ_PREFIJOS) for p in pedazos):
        return "Esa está apartada."
    if any(p in GROSERIAS for p in pedazos) or any(g in d.replace("-", "") for g in _GROSERIAS_DENTRO):
        return "Esa no se puede."
    return None


def valida(d):
    return motivo(d) is None


def _limpio(texto):
    return re.sub(r"[^a-z0-9]+", "", normal(texto))


def sugerencias(nombre, correo="", ciudad="", ocupada=lambda d: False, n=6):
    """[(direccion, libre)] a partir del nombre: ana, analopez, ana-lopez, alopez, ana-l, ana-qro… Sin números
    corridos. Las ocupadas también salen (tachadas en la app) para que se entienda por qué no aparece «ana».
    ocupada(d) debe tardar lo mismo para libres y ocupadas (no revela quién la tiene)."""
    partes = [p for p in re.split(r"\s+", normal(nombre)) if _limpio(p)]
    partes = [_limpio(p) for p in partes]
    if not partes and correo:
        partes = [x for x in re.split(r"[._+\-]+", normal(correo).split("@")[0]) if x and not x.isdigit()][:2]
        partes = [re.sub(r"\d+", "", _limpio(p)) for p in partes]
        partes = [p for p in partes if len(p) >= 2]
    pila = []
    if partes:
        a = partes[0]
        b = partes[1] if len(partes) > 1 else ""
        c = partes[2] if len(partes) > 2 else ""
        cd = _limpio(ciudad)[:8]
        pila += [a]
        if b:
            pila += [a + b, f"{a}-{b}", a[0] + b, f"{a}{b[0]}"]   # nada de «ana-l»: se lee como «ana-1»
        if c:
            pila += [a + c, f"{a}-{c}", f"{a}-{b}-{c}", a[0] + b[0] + c]
        if cd:
            pila += [f"{a}-{cd}"]
        pila += [f"{a}-mx", f"mi-{a}"]
    vistos, salida = set(), []
    for d in pila:
        d = d[:MAX].strip("-")
        if d in vistos or not valida(d):
            continue
        vistos.add(d)
        salida.append((d, not ocupada(d)))
    # primero las libres, en el orden en que se ven mejor; máximo n, con al menos una ocupada si «ana» lo estaba
    libres = [x for x in salida if x[1]]
    ocupadas = [x for x in salida if not x[1]]
    elegidas = libres[:n]
    if ocupadas and salida and not salida[0][1]:
        elegidas = [salida[0]] + elegidas[: n - 1]
    return elegidas


def primera_libre(nombre, correo="", ciudad="", ocupada=lambda d: False):
    """La que se queda si no escoge: la primera sugerencia libre. Si todas están ocupadas, una con sílabas al azar
    (nunca un número corrido)."""
    for d, libre in sugerencias(nombre, correo, ciudad, ocupada, n=20):
        if libre:
            return d
    import secrets
    base = (_limpio(normal(nombre).split()[0]) if normal(nombre).split() else "onix")[:10] or "hola"
    for _ in range(50):
        d = f"{base}-{''.join(secrets.choice('bcdfghjkmnprstvz') + secrets.choice('aeiou') for _ in range(2))}"
        if valida(d) and not ocupada(d):
            return d
    raise RuntimeError("No hay una dirección libre")
