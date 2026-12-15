"""Los correos que manda Ónix (avisos de seguridad, invitaciones) salen de hola@onixpin.com, nunca de un Gmail personal.

Se configura en /opt/onix/secretos/correo.json (lo escribe Alex con nano en el servidor, nunca en el chat):

  Con Resend (recomendado: dominio onixpin.com verificado con SPF y DKIM en Cloudflare):
    {"proveedor": "resend", "clave": "<llave de Resend>", "de": "Ónix <hola@onixpin.com>"}

  Con un SMTP (Brevo, Zoho, Amazon SES, Google Workspace…):
    {"servidor": "smtp-relay.brevo.com", "puerto": 587, "usuario": "...", "clave": "...", "de": "Ónix <hola@onixpin.com>"}

Si el remitente que quedaría no es del dominio de Ónix (p. ej. un @gmail.com de antes), el correo NO se manda: un aviso
de seguridad que llega «de Alex Rivera» parece phishing y enseña tu correo personal a tus clientes.
"""
import json
import logging
import re
import smtplib
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import parseaddr

log = logging.getLogger("onix")
DOMINIOS = ("onixpin.com",)
PREDETERMINADO = "Ónix <hola@onixpin.com>"


def remitente(cfg):
    """El «De:» que se usaría y si es del dominio de Ónix."""
    de = str(cfg.get("de") or "").strip()
    if not de:
        de = PREDETERMINADO if cfg.get("proveedor") == "resend" else f"Ónix <{cfg.get('usuario') or ''}>"
    correo = parseaddr(de)[1].lower()
    dominio = correo.rsplit("@", 1)[-1] if "@" in correo else ""
    bueno = any(dominio == d or dominio.endswith("." + d) for d in DOMINIOS)
    return de, bueno


def _limpio(x, largo=300):
    return re.sub(r"[\r\n]+", " ", str(x or ""))[:largo]


def mandar(cfg, para, asunto, texto, html=None):
    """Manda un correo de texto (y en HTML si viene). Regresa True si salió. Nunca deja llaves ni el texto en el log."""
    cfg = cfg or {}
    de, bueno = remitente(cfg)
    if not bueno:
        log.warning("Correo sin mandar («%s»): el remitente no es de onixpin.com; configura correo.json con "
                    "hola@onixpin.com (ver nube/correo_salida.py)", _limpio(asunto, 80))
        return False
    para, asunto = _limpio(para, 200), _limpio(asunto)
    if cfg.get("proveedor") == "resend":
        if not cfg.get("clave"):
            log.warning("Correo sin mandar: falta la llave de Resend en correo.json")
            return False
        datos = json.dumps({"from": de, "to": [para], "subject": asunto, "text": str(texto or ""),
                            **({"html": html} if html else {})}).encode()
        req = urllib.request.Request("https://api.resend.com/emails", data=datos, method="POST", headers={
            "Authorization": f"Bearer {cfg['clave']}", "Content-Type": "application/json",
            "User-Agent": "onix-portal/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return 200 <= r.status < 300
        except urllib.error.HTTPError as e:
            log.warning("Resend no mandó el correo (%s)", e.code)
        except Exception as e:
            log.warning("Resend no contestó (%s)", e.__class__.__name__)
        return False
    if not cfg.get("usuario") or not cfg.get("clave"):
        log.warning("No hay correo configurado (correo.json): no mandé «%s»", _limpio(asunto, 80))
        return False
    m = EmailMessage()
    m["From"] = de
    m["To"] = para
    m["Subject"] = asunto
    m.set_content(str(texto or ""))
    if html:
        m.add_alternative(html, subtype="html")
    servidor, puerto = cfg.get("servidor") or "smtp.gmail.com", int(cfg.get("puerto") or 465)
    try:
        if puerto == 465:
            with smtplib.SMTP_SSL(servidor, puerto, timeout=20) as s:
                s.login(cfg["usuario"], cfg["clave"])
                s.send_message(m)
        else:
            with smtplib.SMTP(servidor, puerto, timeout=20) as s:
                s.starttls()
                s.login(cfg["usuario"], cfg["clave"])
                s.send_message(m)
        return True
    except Exception as e:
        log.warning("No pude mandar el correo: %s", e.__class__.__name__)
        return False


# ------------------------------------------------------------------ cómo se ven
# Lo que funciona en Gmail, Outlook y Apple Mail: tablas con estilos en línea, 560 px de ancho como máximo, imágenes PNG/JPG
# en https://onixpin.com/web/ con width, height y alt (Gmail no enseña SVG ni data:), y modo oscuro con
# prefers-color-scheme (Apple Mail, Outlook) y [data-ogsc] (Outlook.com/Android). Gmail en el cel invierte los colores
# por su cuenta: por eso el fondo claro es casi blanco y el logo es un cuadro negro con borde tenue, que se ve en los dos.
# El código va como texto (se puede copiar y el iPhone lo detecta para autollenarlo), nunca como imagen.
WEB = "https://onixpin.com/web/"
CONTACTO = "hola@onixpin.com"
_LETRA = "'IBM Plex Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
_ESTILO = """
:root{color-scheme:light dark;supported-color-schemes:light dark}
body{margin:0;padding:0;width:100%!important;-webkit-text-size-adjust:100%;-ms-text-size-adjust:100%}
table{border-collapse:collapse}
img{border:0;outline:none;text-decoration:none;-ms-interpolation-mode:bicubic}
a[x-apple-data-detectors]{color:inherit!important;text-decoration:none!important;font:inherit!important}
.oc-fondo{background-color:#f6f2ea}
@media (max-width:600px){
 .oc-afuera{padding:20px 12px!important}
 .oc-adentro{padding:28px 22px 30px!important}
 .oc-titulo{font-size:20px!important}
 .oc-codigo{font-size:34px!important;letter-spacing:6px!important;padding-left:6px!important}
}
@media (prefers-color-scheme:dark){
 .oc-fondo{background-color:#0b0b0a!important}
 .oc-tarjeta{background-color:#161514!important;border-color:#2a2825!important}
 .oc-texto{color:#ede8df!important}
 .oc-tenue{color:#a29d94!important}
 .oc-raya{border-color:#2a2825!important}
 .oc-caja{background-color:#1a1f1d!important;border-color:#2b302e!important}
 .oc-codigo{color:#ffffff!important}
 .oc-liga{color:#ede8df!important}
 .oc-boton{background-color:#ede8df!important}
 .oc-boton a{color:#000000!important}
}
[data-ogsc] .oc-texto{color:#ede8df!important}
[data-ogsc] .oc-tenue{color:#a29d94!important}
[data-ogsc] .oc-codigo{color:#ffffff!important}
[data-ogsc] .oc-liga{color:#ede8df!important}
[data-ogsb] .oc-fondo{background-color:#0b0b0a!important}
[data-ogsb] .oc-tarjeta{background-color:#161514!important}
[data-ogsb] .oc-caja{background-color:#1a1f1d!important}
"""


def _e(x):
    import html as H
    return H.escape(str(x or ""), quote=True)


def _parrafos(x):
    """Texto (los párrafos separados por una línea en blanco) o lista de párrafos → lista sin vacíos."""
    if isinstance(x, (list, tuple)):
        return [str(p).strip() for p in x if str(p or "").strip()]
    return [p.strip() for p in str(x or "").split("\n\n") if p.strip()]


def _con_ligas(texto):
    """Escapa el texto y vuelve ligas las direcciones https:// que trae (sin el punto o paréntesis del final)."""
    out, ultimo = [], 0
    for m in re.finditer(r"https://[^\s<>\"'«»]+", str(texto)):
        url = m.group(0).rstrip(".,;:)!?")
        fin = m.start() + len(url)
        out.append(_e(texto[ultimo:m.start()]))
        out.append(f'<a href="{_e(url)}" class="oc-liga" style="color:#141312;text-decoration:underline">{_e(url)}</a>')
        ultimo = fin
    out.append(_e(texto[ultimo:]))
    return "".join(out)


def _p(texto, tenue=False, abajo=16):
    color, clase = ("#6f6b64", "oc-tenue") if tenue else ("#141312", "oc-texto")
    tam = "15px;line-height:1.55" if tenue else "16px;line-height:1.55"
    return (f'<p class="{clase}" style="margin:0 0 {abajo}px;font-family:{_LETRA};font-size:{tam};color:{color}">'
            f"{_con_ligas(texto).replace(chr(10), '<br>')}</p>")


def _marco(previa, cuerpo, por_que, foto=False):
    """El correo completo: logo, tarjeta (con la foto del Pin arriba si foto=True) y pie con el contacto."""
    relleno = "&#847;&zwnj;&nbsp;" * 60          # que la vista previa del buzón no se coma el resto del correo
    portada = (f'<tr><td bgcolor="#141312" style="background-color:#141312;border-radius:15px 15px 0 0;font-size:0;line-height:0">'
               f'<img src="{WEB}correo-portada.jpg" width="560" height="240" alt="El Ónix Pin con sus dos ojos encendidos" '
               f'style="display:block;width:100%;max-width:560px;height:auto;border-radius:15px 15px 0 0;color:#ede8df;'
               f'font-family:{_LETRA};font-size:14px"></td></tr>') if foto else ""
    pie = (f'<p class="oc-tenue" style="margin:0 0 6px;font-family:{_LETRA};font-size:13px;line-height:1.5;color:#6f6b64">'
           f'<a href="https://onixpin.com" class="oc-tenue" style="color:#6f6b64;text-decoration:none;font-weight:600">Ónix</a>'
           f' &nbsp;·&nbsp; <a href="mailto:{CONTACTO}" class="oc-tenue" style="color:#6f6b64;text-decoration:underline">'
           f'{CONTACTO}</a></p>'
           + (f'<p class="oc-tenue" style="margin:0;font-family:{_LETRA};font-size:12px;line-height:1.5;color:#8a857d">'
              f'{_e(por_que)}</p>' if por_que else ""))
    return (
        '<!doctype html><html lang="es-MX" xmlns="http://www.w3.org/1999/xhtml"><head>'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="X-UA-Compatible" content="IE=edge">'
        '<meta name="color-scheme" content="light dark"><meta name="supported-color-schemes" content="light dark">'
        '<meta name="format-detection" content="telephone=no,date=no,address=no,email=no">'
        f'<title>Ónix</title><style>{_ESTILO}</style></head>'
        '<body class="oc-fondo" style="margin:0;padding:0;background-color:#f6f2ea">'
        f'<div style="display:none;max-height:0;max-width:0;overflow:hidden;opacity:0;mso-hide:all;font-size:1px;'
        f'line-height:1px;color:#f6f2ea">{_e(previa)}{relleno}</div>'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="oc-fondo" '
        'bgcolor="#f6f2ea" style="background-color:#f6f2ea"><tr>'
        '<td align="center" class="oc-afuera" style="padding:36px 16px 40px">'
        '<!--[if mso]><table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px">'
        # logo
        '<tr><td style="padding:0 4px 20px">'
        f'<a href="https://onixpin.com" style="text-decoration:none"><img src="{WEB}correo-logo.png" width="44" height="44" '
        f'alt="Ónix" style="display:block;width:44px;height:44px;border-radius:10px;font-family:{_LETRA};font-size:16px;'
        'font-weight:600;color:#141312"></a></td></tr>'
        # tarjeta
        '<tr><td><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="oc-tarjeta" '
        'bgcolor="#ffffff" style="border-collapse:separate;background-color:#ffffff;border:1px solid #e9e3d8;border-radius:16px">'
        f'{portada}<tr><td class="oc-adentro" style="padding:36px 40px 38px">{cuerpo}</td></tr></table></td></tr>'
        # pie
        f'<tr><td style="padding:22px 4px 0">{pie}</td></tr>'
        '</table><!--[if mso]></td></tr></table><![endif]--></td></tr></table></body></html>')


def _titulo(texto):
    """Sin una palabra sola en la última línea («es:» colgando en el cel)."""
    a, _, b = str(texto or "").strip().rpartition(" ")
    return (f'<h1 class="oc-texto oc-titulo" style="margin:0 0 18px;font-family:{_LETRA};font-size:22px;line-height:1.3;'
            f'font-weight:600;color:#141312;letter-spacing:-0.2px">{(_e(a) + "&nbsp;" + _e(b)) if a else _e(b)}</h1>')


PIE_SEGURIDAD = "Te llegó porque es un aviso de seguridad de tu cuenta de Ónix."
PIE_CUENTA = "Te llegó porque tienes cuenta de Ónix con este correo."
PIE_CODIGO = "Te llegó porque alguien pidió un código para la cuenta de Ónix de este correo. Nadie de Ónix te va a pedir este código."


def con_codigo(intro, codigo, despues, por_que=PIE_CODIGO):
    """Un correo con un código: texto plano (el código en su propia línea, sin sangría) y HTML con el logo y el
    código grande en una caja gris piedra (sin foto), como texto que se puede copiar. Regresa (texto, html)."""
    codigo = re.sub(r"\D", "", str(codigo))
    texto = f"{intro}\n\n{codigo}\n\n{despues}\n\nÓnix · {CONTACTO}"
    resto = _parrafos(despues)
    cuerpo = (
        _titulo(intro)
        + '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;margin:0 0 22px">'
          '<tr><td align="center" class="oc-caja" bgcolor="#eef0eb" style="background-color:#eef0eb;border:1px solid #dcdfd8;'
          'border-radius:12px;padding:22px 12px">'
          f'<p class="oc-codigo" style="margin:0;padding-left:10px;font-family:{_LETRA};font-size:40px;line-height:1.1;'
          'font-weight:600;letter-spacing:10px;color:#141312;font-variant-numeric:tabular-nums;'
          f'mso-line-height-rule:exactly">{codigo}</p>'
          '</td></tr></table>'
        + "".join(_p(x, tenue=True, abajo=12 if n < len(resto) - 1 else 0) for n, x in enumerate(resto)))
    return texto, _marco(f"{intro} {codigo}", cuerpo, por_que)   # el código va solo, sin la foto del Pin


def con_marco(titulo, parrafos, boton=None, por_que=None, foto=False):
    """Cualquier otro correo (avisos de seguridad, invitaciones) con el mismo marco: título, párrafos (texto con líneas
    en blanco o lista), un botón opcional (texto, https://…) y el pie. Las https:// del texto se vuelven ligas.
    Regresa (texto, html); el texto plano trae el link del botón en su propia línea."""
    ps = _parrafos(parrafos)
    texto = "\n\n".join(ps)
    boton_html = ""
    if boton:
        etiqueta, url = str(boton[0]), _limpio(boton[1], 2000)
        texto += f"\n\n{etiqueta}:\n{url}"
    if boton and not url.startswith("https://"):     # sin https (el portal en pruebas): el link va como texto
        boton_html = _p(f"{etiqueta}: {url}", abajo=0)
    elif boton:
        boton_html = (
            '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:8px 0 18px"><tr>'
            '<td class="oc-boton" bgcolor="#141312" style="background-color:#141312;border-radius:10px">'
            f'<a href="{_e(url)}" style="display:inline-block;padding:14px 24px;font-family:{_LETRA};font-size:16px;'
            f'line-height:1.2;font-weight:600;color:#ffffff;text-decoration:none;border-radius:10px">{_e(etiqueta)}</a>'
            '</td></tr></table>'
            + _p(f"Si el botón no abre, copia esta dirección: {url}", tenue=True, abajo=0))
    texto += f"\n\nÓnix · {CONTACTO}"
    cuerpo = (_titulo(titulo)
              + "".join(_p(x, abajo=0 if (n == len(ps) - 1 and not boton_html) else 14) for n, x in enumerate(ps))
              + boton_html)
    return texto, _marco(ps[0] if ps else titulo, cuerpo, por_que, foto=foto)
