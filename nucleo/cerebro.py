"""Entiende lo que le dices y decide qué hacer.

Primero intenta con patrones rápidos (instantáneo, sin gastar uso de Claude).
Si no entiende, le pregunta a Claude (modelo rápido) qué acciones tocan.
"""
import json
import re
import urllib.parse

from . import acciones as A

A_ = r"[aá]"
E_ = r"[eé]"
I_ = r"[ií]"
O_ = r"[oó]"
U_ = r"[uú]"
N_ = r"[nñ]"

# "a mi teléfono", "al cel": lo que pidas va a tu app de Ónix, siempre
AL_CEL = re.compile(rf"\b(?:a|al|en|para)\s+(?:mi\s+)?(?:tel{E_}fono|cel(?:ular)?|m{O_}vil)\b", re.I)

PATRONES = [
    # ruido o algo que se escuchó a medias ("nada", "e a", "mmm"): no se lo mando a Claude, solo se calla
    (rf"^(?:nada(?:\s+nada)*|no\s+nada|nada,?\s+c{A_}llate|ninguna|e+|a+|e\s+a|m+|mm+|eh+|ah+|este|o\s+sea)$", "detener"),
    # grabar y resumir clases o juntas
    (rf"^(?:gr{A_}ba(?:me|la|lo)?|empieza\s+a\s+grabar|ponte\s+a\s+grabar|grabemos|inicia\s+(?:la\s+)?grabaci{O_}n)"
     rf"(?:\s+(?:la|el|esta|este|mi|una|un))?(?:\s+(?P<n>clase|junta|reuni{O_}n|llamada|sesi{O_}n|pl{A_}tica|conferencia|"
     rf"meet|zoom|teams|esto|exposici{O_}n|asesor{I_}a))?(?:\s+(?P<de>(?:de|con|del)\s+.+))?$", "grabar"),
    (rf"^(?:ya\s+)?(?:termin{O_}|acab{O_}|se\s+acab{O_})\s+(?:la\s+|el\s+)?(?:clase|junta|reuni{O_}n|llamada|grabaci{O_}n|"
     rf"sesi{O_}n|conferencia|exposici{O_}n|asesor{I_}a)$|^(?:deja\s+de\s+grabar|para\s+(?:de\s+grabar|la\s+grabaci{O_}n)|"
     rf"det{E_}n\s+la\s+grabaci{O_}n|termina\s+(?:la\s+)?grabaci{O_}n|corta\s+la\s+grabaci{O_}n|ya\s+no\s+grabes|"
     rf"(?:ya\s+)?puedes\s+dejar\s+de\s+grabar)$", "grabar_parar"),
    # marcar el momento mientras graba: «marca esto», «esto es importante», «marca esto, viene en el examen»
    (rf"^(?:m{A_}rca(?:lo)?\s+(?:esto|eso|aqu{I_}|este\s+momento)(?:\s+como\s+importante)?|m{A_}rca(?:lo)?\s+como\s+importante|"
     rf"(?:esto|eso)\s+(?:es\s+(?:muy\s+)?importante|va\s+(?:a\s+venir\s+)?en\s+el\s+examen|viene\s+en\s+el\s+examen)|"
     rf"(?:anota|guarda)\s+este\s+momento)(?:\s*[,:]?\s+(?:que\s+)?(?P<nota>.+))?$", "grabar_marca"),
    # copiar el texto de una imagen o de lo que ves (OCR de Windows)
    (rf"^(?:c{O_}pia(?:me)?|saca(?:me)?|s{A_}came|p{A_}same|extrae(?:me)?|recorta\s+y\s+c{O_}pia(?:me)?)\s+"
     rf"(?:el\s+texto|lo\s+que\s+dice|las\s+letras)(?:\s+(?:de|del|en)\s*)?\s*(?P<de>(?:esta|la|esa|mi)\s+(?:imagen|foto|captura|"
     rf"diapositiva)|(?:la\s+)?imagen\s+que\s+copi{E_}|lo\s+que\s+copi{E_}|(?:esta|la|mi)\s+ventana|(?:la|mi|esta)\s+pantalla|"
     rf"aqu{I_}|ac{A_}|esto|eso)$|^recorta\s+y\s+c{O_}pia(?:me)?(?:\s+el\s+texto)?$", "ocr"),
    # modo enfoque / estudio
    (rf"^(?:pon(?:me|te)?\s+(?:el\s+|un\s+)?|activa(?:me)?\s+(?:el\s+|un\s+)?|empieza\s+(?:el\s+|un\s+)?|inicia\s+(?:el\s+|un\s+)?|"
     rf"entra\s+(?:en|a)\s+(?:el\s+)?)?(?:modo\s+(?P<que>estudio|enfoque|concentraci{O_}n|tarea|examen)|(?P<pomo>pomodoro))"
     rf"(?:\s+(?:de|por|para|durante))?(?:\s+(?P<dur>.+))?$", "enfoque"),
    (rf"^(?:ya\s+)?(?:termin{E_}|acab{E_})\s+de\s+(?:estudiar|concentrarme|hacer\s+la\s+tarea)$|"
     rf"^(?:quita(?:me)?|apaga|termina|cancela|sal(?:te)?\s+del?|det{E_}n|ya\s+no\s+quiero(?:\s+el)?)\s+(?:el\s+)?"
     rf"(?:modo\s+(?:estudio|enfoque|concentraci{O_}n|tarea|examen)|pomodoro)$", "enfoque_fin"),
    (rf"^(?:d{E_}jame|perm{I_}teme|quiero)\s+(?:usar|ver|entrar\s+a|abrir)\s+(?P<sitio>youtube|tiktok|instagram|facebook|x|twitter|"
     rf"reddit|netflix|twitch|kick)(?:\s+(?:tantito|un\s+rato|poquito))?$", "enfoque_permitir"),
    (rf"^cu{A_}nto\s+(?:me\s+)?(?:falta|queda)\s+(?:de|del)\s+(?:modo\s+)?(?:estudio|enfoque|pomodoro|concentraci{O_}n)$", "enfoque_cuanto"),
    # horas por proyecto
    (rf"^(?:empec{E_}\s+a\s+trabajar|estoy\s+trabajando|me\s+pongo\s+a\s+trabajar|me\s+puse\s+a\s+trabajar|"
     rf"cuenta(?:me)?\s+(?:mis\s+)?(?:las\s+)?horas)\s+(?:en|con|para|de)\s+(?:lo\s+de\s+|el\s+proyecto\s+(?:de\s+)?)?(?P<p>.{{2,40}})$", "horas_empezar"),
    (rf"^(?:ya\s+)?(?:termin{E_}|acab{E_})\s+de\s+trabajar(?:\s+en\s+.+)?$|^(?:deja|para)\s+de\s+contar(?:\s+(?:mis\s+)?(?:las\s+)?horas)?$", "horas_terminar"),
    (rf"^(?:cu{A_}nt[oa]s?\s+(?:horas|tiempo)\b.*\b(?:met|trabaj|llevo|dedi|invert)|en\s+qu{E_}\s+se\s+me\s+(?:fue|va|ha\s+ido)\s+el\s+tiempo|"
     rf"(?:mis\s+)?horas\s+(?:por\s+proyecto|de\s+(?:hoy|ayer|esta\s+semana|la\s+semana|este\s+mes))|mis\s+horas$|cu{A_}nto\s+(?:he\s+)?trabaj{E_}).*$", "horas_ver"),
    # gastos
    (rf"^(?:cu{A_}nto\s+(?:llevo\s+)?(?:he\s+)?(?:gastado|gast{E_}|llevo\s+gastado|llevo\s+de\s+gastos|me\s+he\s+gastado)|"
     rf"(?:mis|los)\s+gastos|en\s+qu{E_}\s+(?:se\s+me\s+ha\s+ido|se\s+me\s+fue|he\s+gastado|gast{E_})(?:\s+el\s+dinero|\s+la\s+lana)?).*$", "gastos_ver"),
    (rf"^(?:borra|quita|elimina)\s+(?:el\s+)?(?:{U_}ltimo\s+gasto|gasto\s+que\s+(?:apuntaste|anotaste))$", "gastos_borrar"),
    (rf"^(?:me\s+)?(?:gast{E_}|pagu{E_}|compr{E_})\s+(?P<t>.+)$|^(?:apunta(?:me)?|an{O_}ta(?:me)?|registra(?:me)?)\s+(?:un\s+)?gasto\s+(?:de\s+)?(?P<t2>.+)$", "gastos_apuntar"),
    # lo que no has contestado
    (rf"^(?:qui{E_}n(?:es)?\s+me\s+(?:escribi{O_}|escribieron|mand{O_}\s+mensaje|mandaron\s+mensaje|ha\s+escrito|han\s+escrito)\s+(?:y\s+)?(?:que\s+)?no\s+(?:le\s+|les\s+)?(?:he\s+)?contest(?:ado|{E_})|"
     rf"qu{E_}\s+(?:me\s+)?(?:falta|tengo\s+(?:pendiente\s+)?(?:de|por|que))\s+contestar|qu{E_}\s+no\s+he\s+contestado|"
     rf"(?:mis\s+)?(?:mensajes|correos|chats)\s+sin\s+(?:contestar|responder)|a\s+qui{E_}n(?:es)?\s+(?:le\s+|les\s+)?(?:debo|tengo\s+que|me\s+falta)\s+contestar|"
     rf"pendientes\s+de\s+contestar|qu{E_}\s+(?:mensajes\s+)?(?:tengo|hay)\s+sin\s+contestar)$", "sin_contestar"),
    (rf"^(?:pon|agrega|a{N_}ade|mete)\s+a\s+(?P<n>.+?)\s+(?:en|a)\s+(?:mis\s+)?importantes$", "importantes"),
    (rf"^(?:quita|saca)\s+a\s+(?P<n>.+?)\s+de\s+(?:mis\s+)?importantes$", "importantes_quitar"),
    # actualizarse
    # («actualiza Ónix en la PC / en la Mac / aquí» es ESTA compu: antes se iba a Claude, que lo mandaba a otra)
    (rf"^(?:actual{I_}zate|actualizar(?:te)?|actualiza(?:\s+(?:a\s+)?{O_}nix)?|instala\s+la\s+actualizaci{O_}n)"
     rf"(?:\s+(?:aqu{I_}|ya|ahora|en\s+(?:la|esta|mi)\s+(?:pc|mac|compu|computadora|laptop)))?$", "actualizar"),
    # qué versión tiene: lo sabe sin preguntarle a nadie
    (rf"^(?:(?:en\s+)?qu{E_}\s+versi{O_}n\s+(?:tienes|eres|traes|est{A_}s|es|tengo|traigo)|cu{A_}l\s+es\s+tu\s+versi{O_}n|"
     rf"(?:dime\s+)?tu\s+versi{O_}n|versi{O_}n\s+de\s+{O_}nix)$", "version"),
    # atajos de teclado en la ventana donde estás
    (rf"^(?:p{E_}ga(?:lo|la|me)?|pegar)(?:\s+lo\s+que\s+(?:tengo|copi{E_}))?(?:\s+(?:en|del?)\s+(?:el\s+|mi\s+)?portapapeles)?(?:\s+aqu{I_})?$", "k_pegar"),
    (rf"^(?:c{O_}pia(?:lo|la)?|copiar)\s+todo$", "k_copiar_todo"),
    (rf"^(?:c{O_}pia(?:lo|la)?|copiar)(?:\s+(?:esto|eso|lo\s+seleccionado|el\s+texto))?$", "k_copiar"),
    (rf"^(?:c{O_}rta(?:lo|la)?|cortar)(?:\s+(?:esto|eso))?$", "k_cortar"),
    (rf"^(?:deshaz(?:lo)?|deshacer|control\s*z|ctrl\s*z)$", "k_deshacer"),
    (rf"^(?:rehaz(?:lo)?|rehacer)$", "k_rehacer"),
    (rf"^selecciona(?:r)?\s+todo$", "k_seleccionar_todo"),
    (rf"^gu{A_}rda(?:lo|la|r)?(?:\s+(?:el\s+|los\s+)?(?:archivo|documento|cambios))?$", "k_guardar"),
    (rf"^(?:dale\s+)?enter$", "k_enter"),
    (rf"^ci{E_}rra(?:me)?\s+(?:la\s+|esta\s+)?pesta[nñ]a$", "k_cerrar_pestana"),
    # Claude: "abre una nueva sesión en Claude", "abre un chat nuevo en Claude y pregúntale...", "tarea en Claude"
    (rf"^(?:abre(?:me)?|{A_}breme|inicia|empieza|arranca|crea)\s+(?:una\s+|un\s+|otra\s+|otro\s+)?(?:nuev[ao]\s+)?"
     rf"(?P<que>sesi{O_}n|chat|conversaci{O_}n|pl{A_}tica|tarea)\s+(?:nuev[ao]\s+)?(?:de|en|con)\s+(?:la\s+app\s+de\s+)?claude(?P<code>\s+code)?"
     rf"(?:\s+(?:en|para|del?)\s+(?:el\s+proyecto\s+(?:de\s+)?)?(?P<p>(?:(?!\b(?:y|que|dile|p{I_}dele)\b)[\w\-\.]+)(?:\s+(?:(?!\b(?:y|que|dile|p{I_}dele)\b)[\w\-\.]+))?))?"
     rf"(?:\s*,?\s+(?:y\s+)?(?:dile|p{I_}dele|preg{U_}ntale|escr{I_}bele|que)\s+(?P<t>.+))?$", "claude_nuevo"),
    # terminal sola en un proyecto: "abre la terminal en mi-proyecto"
    (rf"^(?:abre(?:me)?|{A_}breme|abro)\s+(?:la\s+|una\s+|mi\s+)?(?:terminal|consola|powershell|cmd)\s+(?:en|de|del)\s+"
     rf"(?:el\s+proyecto\s+(?:de\s+)?)?(?P<p>[\w\-\. ]{{2,40}})$", "terminal_proyecto"),
    # copiar la ruta de un archivo o carpeta por su nombre: "copia la ruta de la carpeta del pdf del panel del bot"
    (rf"^(?:c{O_}pia(?:me)?|p{A_}same|dame)\s+(?:la\s+)?(?:ruta|direcci{O_}n|path)\s+(?P<carpeta>de\s+la\s+carpeta\s+)?(?:del?|de\s+la|de\s+los)\s+"
     rf"(?!(?:esta|mi|la)\s+(?:carpeta|ventana)$|donde\s+estoy$|aqu{I_}$)(?P<q>.{{3,80}})$", "ruta_de"),
    # copiar la ruta de la carpeta del Explorador
    (rf"^(?:c{O_}pia(?:me)?|p{A_}same)\s+(?:la\s+)?(?:ruta|direcci{O_}n|path)\s+(?:de\s+|del\s+)?(?:(?:esta|la|mi)\s+)?"
     rf"(?P<que>carpeta|archivo|ventana|donde\s+estoy|aqu{I_})(?:\s+(?:en\s+(?:el|mi)\s+portapapeles|al\s+portapapeles))?$", "copiar_ruta"),
    # Claude Code en la terminal: "abre claude code en mi-proyecto (y dile que...)"
    (rf"^(?:abre(?:me)?|{A_}breme|inicia|arranca)\s+claude\s+code\s+(?:en|para|del?)\s+(?:el\s+proyecto\s+(?:de\s+)?)?"
     rf"(?P<p>(?:(?!\b(?:y|que|dile|p{I_}dele)\b)[\w\-\.]+)(?:\s+(?:(?!\b(?:y|que|dile|p{I_}dele)\b)[\w\-\.]+))?)"
     rf"(?:\s*,?\s+(?:y\s+)?(?:dile|p{I_}dele|escr{I_}bele|que)\s+(?P<t>.+))?$", "claude_code_terminal"),
    # pestañas del navegador: "abre mi pestaña que tengo abierta de YouTube", "ve a la pestaña de Gmail"
    (rf"^(?:abre|{A_}breme|ve(?:\s+a)?|vete\s+a|vamos\s+a|ir\s+a|entra\s+a|m{E_}tete\s+a|p{A_}sate\s+a|pasa(?:me)?\s+a|c{A_}mbia(?:te|me)?\s+a|cambia\s+a|ponme|pon|mu{E_}strame|"
     rf"regr{E_}same\s+a|regresa\s+a|vuelve\s+a|ll{E_}vame\s+a|cierra|ci{E_}rrame)\s+(?:a\s+)?(?:mi|la|esa)\s+(?P<cual>{U_}ltima\s+|primera\s+)?pesta[nñ]a\s+"
     rf"(?:que\s+tengo\s+(?:abierta\s+)?)?(?:de(?:l)?|con|donde\s+(?:est{A_}|tengo))\s+(?P<q>.+?)(?:\s+que\s+tengo(?:\s+abierta)?)?$", "pestana"),
    (rf"^qu{E_}\s+pesta[nñ]as\s+tengo(?:\s+abiertas)?$|^(?:mis|las)\s+pesta[nñ]as$", "pestanas_listar"),
    # lo que escribiste: corregir, mejorar, traducir (en el cuadro donde está tu cursor)
    (rf"^(?:corr{I_}ge(?:me|le)?|arr{E_}gla(?:me|le)?|quita(?:le)?)\s+(?:todas\s+)?(?:las\s+|mis\s+)?(?:faltas|errores)(?:\s+de\s+ortograf{I_}a)?"
     rf"(?:\s+(?:que\s+tengo|que\s+tiene|de\s+(?:esto|aqu{I_}|lo\s+que\s+escrib{I_}|mi\s+mensaje|este\s+mensaje|lo\s+que\s+tengo)|del\s+(?:mensaje|texto|borrador)))?$|"
     rf"^(?:corr{I_}ge(?:me|le)?|arr{E_}gla(?:me|le)?)\s+(?:la\s+ortograf{I_}a|lo\s+que\s+(?:escrib{I_}|tengo\s+escrito|llevo)|(?:el|este|mi)\s+(?:texto|mensaje|borrador))(?:[\s,.;:]+.*)?$|"
     rf"^ponle\s+(?:los\s+|las\s+)?(?:acentos|comas|signos|puntos)(?:[\s,.;:]+.*)?$|"
     rf"^(?:corr{I_}ge(?:me|le)?|arr{E_}gla(?:me|le)?|revisa(?:me|le)?)\s+(?:la\s+puntuaci{O_}n|(?:mi|la|tu)\s+ortograf{I_}a|"
     rf"(?:mi|la)\s+redacci{O_}n\s+y\s+ortograf{I_}a)(?:[\s,.;:]+.*)?$",
     "texto_corregir"),
    # "mejóralo", "tradúcelo" solos pueden ser de lo que Ónix te acaba de decir: esos los decide el cerebro
    (rf"^(?:mejora(?:me)?|arregla(?:me)?)\s+(?:la\s+redacci{O_}n\s+de\s+)?(?:lo\s+que\s+escrib{I_}|el\s+mensaje|mi\s+mensaje|el\s+texto|el\s+borrador)$", "texto_mejorar"),
    (rf"^(?:trad{U_}ce(?:me)?|p{A_}sa(?:me)?)\s+(?:lo\s+que\s+escrib{I_}|el\s+mensaje|mi\s+mensaje|el\s+texto|el\s+borrador)\s+(?:al|en)\s+"
     rf"(?P<idioma>ingl{E_}s|franc{E_}s|portugu{E_}s|alem{A_}n|italiano|espa{N_}ol|japon{E_}s|coreano|chino)$", "texto_traducir"),
    # chat nuevo con Claude o ChatGPT
    (rf"^(?:abre\s+|{A_}breme\s+)?(?:un\s+|otro\s+)?(?:nuevo\s+)?chat\s+(?:nuevo\s+)?(?:con|de|en)\s+(?P<ia>claude|chat\s*gpt|gemini)$", "chat_ia"),
    # cuánto habla Ónix: callado / breve / platicador
    (rf"^(?:habla(?:me)?|h{A_}blame)\s+menos$|^no\s+hables\s+tanto$", "habla_menos"),
    (rf"^(?:no\s+hables|c{A_}llate\s+un\s+rato|qu{E_}date\s+callad[oa]|modo\s+callado|ya\s+no\s+hables)$", "habla_callado"),
    (rf"^(?:habla(?:me)?|h{A_}blame)\s+m{A_}s$|^(?:ya\s+puedes\s+hablar|vuelve\s+a\s+hablar|puedes\s+hablar)$", "habla_mas"),
    (rf"^(?:modo\s+platicador|habla\s+todo|dime\s+todo\s+en\s+voz\s+alta)$", "habla_platicador"),
    (rf"^(?:modo\s+breve|habla\s+(?:poco|corto))$", "habla_breve"),
    # parar / cancelar: corta y cierra sin ponerse a platicar
    (rf"^(?:cancel\w*|canc{E_}l\w*|det(?:e|{E_})n(?:te|lo)?|p{A_}rale|parale|para|alto|ya|ya\s+estuvo|ya\s+qued{O_}|ya\s+est{A_}|olv{I_}dalo|olvidalo|d{E_}jalo|dejalo|stop|c{A_}llate|callate|c{A_}llese|ap{A_}gala|ap{A_}galo|ya\s+despert{E_}|ya\s+lo\s+encontr{E_}|ya\s+(?:apareci{O_}|lo\s+tengo))$", "detener"),
    # hora y fecha, al instante
    (rf"^(?:qu{E_}\s+hora(?:\s+\w+)?|qu{E_}\s+horas\s+son|(?:me\s+)?(?:dices|das)\s+la\s+hora|la\s+hora|hora|tienes\s+(?:la\s+)?hora)(?:\s+por\s+favor)?$", "hora"),
    (rf"^(?:qu{E_}\s+(?:d{I_}a|fecha)\s+es(?:\s+hoy)?|a\s+qu{E_}\s+estamos(?:\s+hoy)?|qu{E_}\s+d{I_}a\s+estamos|la\s+fecha)$", "fecha"),
    # volumen y música
    (rf"^(?:s{U_}bele|sube|subir)\s+(?P<todo>todo\s+)?(?:el\s+|al\s+)?(?:volumen|sonido)(?P<max>\s+al\s+(?:m{A_}ximo|tope|cien))?$", "vol_subir"),
    (rf"^(?:b{A_}jale|baja|bajar)\s+(?P<todo>todo\s+)?(?:el\s+|al\s+)?(?:volumen|sonido)(?P<max>\s+al\s+m{I_}nimo)?$", "vol_bajar"),
    (rf"^(?:pon\s+(?:el\s+)?)?volumen\s+(?:al|a|en)\s+(?P<n>\d{{1,3}})(?:\s*%|\s+por\s*ciento)?$", "vol_fijar"),
    (rf"^(?:silencia|silencio|mutea|quita\s+el\s+sonido|mute)(?:\s+todo)?$", "vol_silencio"),
    (rf"^(?P<v>pausa|pon\s+pausa|p{A_}usale|p{A_}usalo|p{A_}usala|det{E_}n|reanuda|reanudalo|(?:dale|darle|da|d{A_}le|ponle)\s+(?:re)?play|"
     rf"dale\s+pausa|play|replay|contin{U_}a|sigue\s+con)"
     rf"(?:\s+(?:a\s+|al\s+|con\s+)?(?:el\s+|la\s+|mi\s+|tu\s+)?(?P<que>v{I_}deo|canci{O_}n|m{U_}sica|rola|spotify|youtube))?"
     rf"(?:\s+(?:de|en)\s+(?P<donde>youtube|spotify))?$", "pausa"),
    (rf"^(?:siguiente|la\s+que\s+sigue|salta(?:te)?\s+(?:la\s+|el\s+)?(?P<que>canci{O_}n|v{I_}deo)|siguiente\s+(?P<que2>canci{O_}n|v{I_}deo)|"
     rf"cambia\s+(?:de\s+)?(?P<que3>canci{O_}n|v{I_}deo))$", "siguiente"),
    (rf"^(?:anterior|la\s+anterior|(?P<que>canci{O_}n|v{I_}deo)\s+anterior|regresa\s+(?:la\s+|el\s+)(?P<que2>canci{O_}n|v{I_}deo))$", "anterior"),
    (rf"^(?:bloquea|bloquear)\s+(?:la\s+)?(?:pc|computadora|compu|pantalla)$", "bloquear"),
    # spotify: qué suena, like, aleatorio, repetir, cola, playlists
    (rf"^(?:qu{E_}\s+(?:canci{O_}n|rola|tema)\s+(?:es(?:\s+(?:esta|esa))?|est{A_}\s+sonando|suena|sonando)|"
     rf"c{O_}mo\s+se\s+llama\s+(?:esta\s+|esa\s+)?(?:canci{O_}n|rola)|qu{E_}\s+(?:est{A_}\s+sonando|suena|es\s+lo\s+que\s+suena)|"
     rf"de\s+qui{E_}n\s+es\s+(?:esta\s+)?(?:canci{O_}n|rola)|qui{E_}n\s+canta(?:\s+esta(?:\s+canci{O_}n|\s+rola)?)?)$", "sp_que_suena"),
    (rf"^(?:dale\s+like|ponle\s+like|like|dale\s+coraz{O_}n|me\s+gusta\s+esta(?:\s+canci{O_}n|\s+rola)?|"
     rf"gu{A_}rda(?:la|me)?(?:\s+(?:esta\s+)?(?:canci{O_}n|rola)(?:\s+en\s+(?:mis\s+)?me\s+gusta)?|\s+en\s+(?:mis\s+)?me\s+gusta)|"
     rf"agr{E_}ga(?:la)?\s+a\s+(?:mis\s+)?me\s+gusta)(?:\s+a\s+esta(?:\s+canci{O_}n|\s+rola)?)?(?:\s+en\s+spotify)?$", "sp_like"),
    (rf"^(?:(?:pon(?:lo|la|le)?|activa|prende)\s+(?:el\s+|en\s+)?(?:modo\s+)?(?:aleatorio|shuffle|random)|"
     rf"revu{E_}lve(?:las|la|lo)?|mezcla(?:las)?|(?:modo\s+)?aleatorio)(?:\s+en\s+spotify)?$", "sp_aleatorio"),
    (rf"^(?:quita|desactiva|apaga)\s+(?:el\s+)?(?:modo\s+)?(?:aleatorio|shuffle|random)$", "sp_no_aleatorio"),
    (rf"^(?:repite|pon\s+(?:en\s+)?repetir|repetir)\s+(?:esta\s+|la\s+)?(?:canci{O_}n|rola)$", "sp_repetir"),
    (rf"^(?:quita|ya\s+no)\s+(?:el\s+)?(?:repetir|repitas)(?:\s+la\s+canci{O_}n)?$", "sp_no_repetir"),
    (rf"^(?:agrega|a{N_}ade|pon|mete|forma)\s+(?P<q>.+?)\s+(?:a|en)\s+la\s+(?:cola|fila)(?:\s+de\s+spotify)?$", "sp_cola"),
    (rf"^pon(?:me)?\s+(?P<q>.+?)\s+(?:despu{E_}s(?:\s+de\s+esta)?|al\s+terminar\s+esta|cuando\s+acabe\s+esta)$", "sp_cola"),
    (rf"^(?:pon(?:me)?|reproduce|p{O_}n|toca)\s+(?:mis\s+(?:me\s+gusta|canciones\s+(?:favoritas|que\s+me\s+gustan)|favoritas))(?:\s+en\s+spotify)?$", "sp_megusta"),
    (rf"^(?:pon(?:me)?|reproduce|p{O_}n|toca)\s+(?:mi\s+|la\s+|una\s+)?(?:playlist|lista(?:\s+de\s+reproducci{O_}n)?)\s+(?:de\s+|que\s+se\s+llama\s+)?(?P<q>.+?)(?:\s+en\s+spotify)?$", "sp_playlist"),
    # windows: brillo, no molestar, salida de audio, ventanas, suspender
    (rf"^(?:s{U_}bele|sube|subir|aumenta)\s+(?:el\s+|al\s+)?brillo(?P<max>\s+al\s+(?:m{A_}ximo|tope|cien))?(?:\s+de\s+la\s+pantalla)?$", "br_subir"),
    (rf"^(?:b{A_}jale|baja|bajar|disminuye)\s+(?:el\s+|al\s+)?brillo(?P<max>\s+al\s+m{I_}nimo)?(?:\s+de\s+la\s+pantalla)?$", "br_bajar"),
    (rf"^(?:pon\s+)?(?:el\s+)?brillo\s+(?:al|a|en)\s+(?P<n>\d{{1,3}})(?:\s*%|\s+por\s*ciento)?$", "br_fijar"),
    (rf"^(?:activa|pon|prende|enciende|act{I_}vame)\s+(?:el\s+)?(?:modo\s+)?no\s+molestar$|^no\s+molestar$|^modo\s+no\s+molestar$", "dnd_si"),
    (rf"^(?:quita|desactiva|apaga|quitame)\s+(?:el\s+)?(?:modo\s+)?no\s+molestar$", "dnd_no"),
    (rf"^(?:cambia|pasa|pon|manda|mueve)\s+(?:el\s+)?(?:audio|sonido)(?:\s+(?:a|en|por)\s+(?:los\s+|las\s+|el\s+|la\s+|mis\s+)?(?P<d>.+))?$", "salida"),
    (rf"^(?:usa|cambia\s+a|pon|con[EeÉé]ctate\s+a)\s+(?:los\s+|las\s+|mis\s+|la\s+|el\s+)?(?P<d>aud{I_}fonos|auriculares|cascos|bocinas|bocina|altavoces|tele|televisi{O_}n|diadema)$", "salida"),
    (rf"^(?:minimiza(?:r)?|esconde|oculta)\s+(?:todo|todas\s+las\s+ventanas|las\s+ventanas)$|^(?:mu{E_}strame\s+el|ve\s+al|ll{E_}vame\s+al)\s+escritorio$", "minimizar"),
    (rf"^(?:restaura|regresa|devu{E_}lveme)\s+(?:las\s+|mis\s+)?ventanas$", "restaurar"),
    (rf"^(?:suspende|duerme|apaga\s+la\s+pantalla\s+y\s+duerme|pon\s+a\s+dormir|manda\s+a\s+dormir|dormir)\s*(?:(?:la|mi|tu|el)\s+)?(?:pc|computadora|compu|laptop|m{A_}quina|equipo)?(?:\s+(?:ya|ahorita|porfa|por\s+favor))?$|^suspender(?:\s+(?:la|mi)\s+(?:pc|compu|computadora))?$", "suspender"),
    # «apaga mi compu en 30 minutos», «apágala en una hora», «apaga la mac en media hora»
    (rf"^(?:apaga|ap{A_}game|apagar|ap{A_}gala|ap{A_}galo)\s+(?:(?:la|mi|tu|el)\s+)?(?:(?:pc|computadora|compu|laptop|mac|m{A_}quina|equipo)\s+)?(?:en|dentro\s+de)\s+(?P<n>\d+|una?|media)\s*(?P<u>minutos?|mins?|horas?|hrs?|h)(?P<ym>\s+y\s+media)?(?:\s+(?:porfa|por\s+favor))?$", "pc_apagar_en"),
    (rf"^(?:apaga|ap{A_}game|apagar|ap{A_}gala|ap{A_}galo)\s+(?:(?:la|mi|tu|el)\s+)?(?:pc|computadora|compu|laptop|mac|m{A_}quina|equipo)(?:\s+(?:ya|ahorita|porfa|por\s+favor))?$|^ap{A_}gala$", "pc_apagar"),
    (rf"^(?:reinicia|rein{I_}ciame|reiniciar|rein{I_}ciala)\s+(?:(?:la|mi|tu|el)\s+)?(?:pc|computadora|compu|laptop|m{A_}quina|equipo)(?:\s+(?:ya|ahorita|porfa|por\s+favor))?$", "pc_reiniciar"),
    (rf"^(?:cancela|det{E_}n|para)\s+(?:el\s+)?(?:apagado|reinicio)(?:\s+de\s+(?:la|mi)\s+(?:pc|compu|computadora))?$|^no\s+(?:la\s+)?apagues$|^no\s+(?:la\s+)?reinicies$", "pc_cancelar"),
    # clima y resumen del día
    (rf"^(?:c{O_}mo\s+(?:est{A_}|va\s+a\s+estar|anda)|qu{E_}\s+tal\s+(?:est{A_}|va\s+a\s+estar))\s+el\s+(?:clima|tiempo)(?:\s+(?P<dia>hoy|ma{N_}ana))?(?:\s+en\s+(?P<c>.+?))?(?:\s+(?P<dia2>hoy|ma{N_}ana))?$", "clima"),
    (rf"^(?:el\s+)?(?:clima|pron{O_}stico)(?:\s+(?:de\s+)?(?P<dia>hoy|ma{N_}ana))?(?:\s+(?:en|de)\s+(?P<c>.+?))?$", "clima"),
    (rf"^(?:va\s+a\s+llover|llover{A_}|lloverá)(?:\s+(?P<dia>hoy|ma{N_}ana))?(?:\s+en\s+(?P<c>.+?))?(?:\s+(?P<dia2>hoy|ma{N_}ana))?$", "clima"),
    (rf"^(?:qu{E_}\s+temperatura\s+(?:hace|hay|tenemos)|cu{A_}ntos\s+grados\s+(?:hace|hay)|hace\s+(?:fr{I_}o|calor))(?:\s+(?:afuera|hoy))?(?:\s+en\s+(?P<c>.+))?$", "clima"),
    (rf"^qu{E_}\s+(?:clima|tiempo)\s+(?:hace|va\s+a\s+hacer)(?:\s+(?P<dia>hoy|ma{N_}ana))?(?:\s+en\s+(?P<c>.+?))?(?:\s+(?P<dia2>hoy|ma{N_}ana))?$", "clima"),
    (rf"^(?:dame\s+(?:el\s+|mi\s+)?resumen(?:\s+del\s+d{I_}a|\s+de\s+hoy|\s+de\s+la\s+ma{N_}ana)?|resumen\s+del\s+d{I_}a|"
     rf"qu{E_}\s+tengo\s+(?:para\s+)?hoy|c{O_}mo\s+(?:est{A_}|viene|pinta)\s+mi\s+d{I_}a|buenos\s+d{I_}as)$", "resumen"),
    # audio de whatsapp: con la voz de Ónix (si dices qué) o con la tuya
    (rf"^(?:m{A_}ndale|manda|env{I_}ale|env{I_}a|gr{A_}bale|graba)\s+(?:un\s+)?(?:audio|nota\s+de\s+voz|mensaje\s+de\s+voz)\s+(?:a\s+|para\s+)?(?P<c>.+?)\s+(?:que|diciendo|dici{E_}ndo(?:le|la|lo))\s+(?P<t>.+)$", "wa_audio_tts"),
    (rf"^(?:m{A_}ndale|manda|env{I_}ale|env{I_}a|gr{A_}bale|graba(?:me)?)\s+(?:un\s+)?(?:audio|nota\s+de\s+voz|mensaje\s+de\s+voz)\s+(?:a\s+|para\s+)?(?P<c>(?:(?!\bdici{E_}ndo).)+?)(?:\s+con\s+mi\s+voz)?$", "wa_audio_mio"),
    # ¿dónde está mi cel? (lo hace sonar)
    (rf"^(?:d{O_}nde\s+(?:est{A_}|dej{E_})\s+mi\s+(?:cel(?:ular|da)?|tel{E_}fono|iphone|m{O_}vil)|"
     rf"(?:busca|encuentra|haz\s+sonar|suena|timbra)\s+(?:mi|el)\s+(?:cel(?:ular)?|tel{E_}fono|iphone|m{O_}vil)|"
     rf"no\s+encuentro\s+mi\s+(?:cel(?:ular)?|tel{E_}fono|iphone))$", "buscar_cel"),
    # dólar
    (rf"^(?:a\s+)?c{O_}mo\s+est{A_}\s+el\s+d{O_}lar(?:\s+hoy)?$|^(?:en\s+)?cu{A_}nto\s+est{A_}\s+el\s+d{O_}lar(?:\s+hoy)?$|"
     rf"^(?:el\s+)?(?:precio|tipo\s+de\s+cambio)\s+del\s+d{O_}lar(?:\s+hoy)?$|^d{O_}lar$", "dolar"),
    (rf"^(?:cu{A_}nto\s+(?:son|es)\s+|convi{E_}rte\s+)(?P<n>[\d.,]+)\s*(?P<de>d{O_}lares|d{O_}lar|usd|pesos|mxn)(?:\s+(?:a|en)\s+(?P<a>pesos|d{O_}lares|mxn|usd))?$", "convertir"),
    # memoria
    (rf"^(?:acu{E_}rdate|recuerda|recu{E_}rdalo|aprende|apunta|guarda\s+en\s+tu\s+memoria)\s+(?:de\s+)?que\s+(?P<t>.+)$", "memoria_guardar"),
    (rf"^(?:olv{I_}da(?:te)?|olvida(?:te)?|borra\s+de\s+tu\s+memoria)\s+(?:de\s+)?(?:lo\s+del?\s+|lo\s+que\s+|que\s+)(?P<t>.+)$", "memoria_olvidar"),
    (rf"^qu{E_}\s+(?:sabes|recuerdas)\s+de\s+m{I_}$|^qu{E_}\s+tienes\s+en\s+(?:tu\s+)?memoria$", "memoria_ver"),
    # ventanas
    (rf"^(?:pon|manda|mueve|p{O_}n)\s+(?:esto|esta\s+ventana|la\s+ventana)?\s*(?:a\s+la\s+|al\s+lado\s+)?(?P<lado>izquierda|derecha)$", "ventana_lado"),
    (rf"^(?:pon|manda|mueve)\s+(?P<app>[\w\s\.]{{2,25}}?)\s+(?:a\s+la\s+|al\s+lado\s+)(?P<lado>izquierda|derecha)$", "ventana_lado"),
    (rf"^(?:maximiza|agranda|pantalla\s+completa)(?:\s+(?:esto|esta\s+ventana|la\s+ventana|(?P<app>[\w\s\.]{{2,25}})))?$", "ventana_max"),
    (rf"^(?:minimiza)\s+(?:esto|esta\s+ventana|la\s+ventana)$", "ventana_min"),
    (rf"^(?:manda|mueve|pasa|pon)\s+(?:esto|esta\s+ventana|la\s+ventana|(?P<app>[\w\s\.]{{2,25}}?))\s+(?:al|a\s+la)\s+otr[ao]\s+(?:monitor|pantalla)$", "ventana_monitor"),
    (rf"^(?:c{O_}mo\s+(?:va|anda|est{A_})\s+)?(?:mi|el)\s+uso\s+de\s+claude(?:\s+code)?$|"
     rf"^(?:cu{A_}nto|qu{E_}\s+tanto)\s+(?:llevo|he\s+usado|me\s+queda|me\s+falta)\s+(?:de|del\s+plan\s+de)\s+claude(?:\s+code)?(?:\s+(?:hoy|esta\s+semana))?$",
     "uso_claude"),
    # correo y agenda (Google)
    # «¿qué correos tengo de Apple?», «checa los mails de Banorte»: búsqueda en su Gmail sin Claude (solo de quién, asunto
    # y fecha; nadie lee el texto de los correos). Lo que no es un remitente («de esta semana», «del profe de física»)
    # se queda para Claude (30 nov 2026)
    (rf"^(?:(?:qu{E_}|cu{A_}les|cu{A_}ntos)\s+)?(?:correos?|mails?|e-?mails?)\s+(?:me\s+han\s+llegado\s+|me\s+llegaron\s+|"
     rf"tengo\s+|hay\s+|nuevos?\s+)?(?:de|del)\s+(?P<q>[\w\.@&\-]+(?:\s+[\w\.@&\-]+){{0,2}})$|"
     rf"^(?:checa|revisa|busca|b{U_}scame|ve|v{E_})\s+(?:qu{E_}\s+|los\s+|mis\s+)?(?:correos?|mails?|e-?mails?)\s+(?:tengo\s+|hay\s+)?"
     rf"(?:de|del)\s+(?P<q2>[\w\.@&\-]+(?:\s+[\w\.@&\-]+){{0,2}})$|"
     rf"^(?:tengo|me\s+lleg{O_}|me\s+mandaron|hay)\s+(?:alg{U_}n\s+)?(?:correo|mail)\s+(?:de|del)\s+(?P<q3>[\w\.@&\-]+(?:\s+[\w\.@&\-]+){{0,2}})$",
     "correo_de"),
    (rf"^(?:tengo\s+)?(?:correos?|mails?|emails?)\s+(?:nuevos?|sin\s+leer)$|^(?:tengo|hay)\s+(?:correos?|mails?)(?:\s+nuevos?)?$|"
     rf"^(?:revisa|checa|lee(?:me)?)\s+(?:mi\s+|el\s+|mis\s+|los\s+)?(?:correos?|gmail|mails?|bandeja)$|"
     rf"^(?:cu{A_}ntos|qu{E_})\s+(?:correos?|mails?|e-?mails?)\s+(?:nuevos?\s+|sin\s+leer\s+)?(?:tengo|hay|me\s+llegaron)(?:\s+(?:nuevos?|sin\s+leer|hoy))?$",
     "correo"),
    (rf"^qu{E_}\s+tengo\s+(?P<dia>hoy|ma{N_}ana|pasado\s+ma{N_}ana)(?:\s+en\s+(?:el\s+|mi\s+)?(?:calendario|agenda))?$|"
     rf"^(?:mi\s+)?(?:agenda|calendario)(?:\s+de\s+(?P<dia2>hoy|ma{N_}ana))?$|^qu{E_}\s+(?:sigue|tengo\s+despu{E_}s)$", "agenda"),
    # notificaciones de Windows
    (rf"^qu{E_}\s+(?:me\s+)?(?:lleg{O_}|ha\s+llegado|me\s+ha\s+llegado|notificaciones\s+tengo)(?:\s+(?:de\s+)?(?P<app>whatsapp|discord|outlook|teams|instagram|messenger|slack|correo))?$|"
     rf"^(?:mis\s+|las\s+)?notificaciones$|^(?:tengo|hay)\s+(?:notificaciones|mensajes)(?:\s+nuev[oa]s)?$", "notificaciones"),
    # Claude Code desde aquí: "dile a Claude en mi-proyecto que revise los logs"
    (rf"^(?:dile|p{I_}dele|encarga(?:le)?)\s+a\s+claude(?:\s+code)?\s+(?:en|del?)\s+(?P<p>[\w\-\. ]{{2,40}}?)\s+que\s+(?P<t>.+)$", "claude_trabajo"),
    # listar archivos: "qué pdfs tengo en el escritorio"
    (rf"^(?:qu{E_}|cu{A_}les)\s+(?P<tipo>pdfs?|archivos(?:\s+pdf)?|documentos|words?|excels?|fotos|im{A_}genes|videos|presentaciones|zips?)"
     rf"\s+(?:tengo|hay)(?:\s+en\s+(?:mi\s+|el\s+|la\s+|mis\s+)?(?P<donde>escritorio|descargas|documentos|im{A_}genes|fotos))?(?:\W.*)?$", "listar_archivos"),
    # cerrar una app
    (rf"^(?:cierra|ci{E_}rrame|cerrar|m{A_}ta|quita)\s+(?:la\s+app\s+|la\s+aplicaci{O_}n\s+|el\s+programa\s+|la\s+|el\s+)?(?P<a>[\w\s\.]{{2,30}})$", "cerrar"),
    # spotify explícito (poner/reproducir una canción)
    (rf"^(?:pon(?:me)?|reproduce|reprod{U_}ceme|p{O_}n)\s+(?P<q>.+?)\s+(?:en|por)\s+spotify$", "spotify"),
    (rf"^(?:reproduce|reprod{U_}ceme|toca(?:me)?)\s+(?P<q>(?!.*\b(?:youtube|v{I_}deo)\b).+)$", "reproducir"),
    # youtube
    (rf"^(?:abre\s+youtube\s+y\s+)?(?:pon(?:me)?|abre|{A_}breme|reproduce|busca(?:me)?|ahora)\s+(?:el\s+)?(?:{U_}ltimo|nuevo)\s+v{I_}deo\s+de\s+(?:el\s+)?(?P<q>.+?)(?:\s+(?:en|por)\s+youtube)?$", "yt_reciente"),
    (rf"^(?:abre|{A_}breme|reproduce|pon(?:me)?)\s+(?:un|el)\s+v{I_}deo\s+de\s+(?P<q>.+?)(?:\s+en\s+youtube)?$", "yt_poner"),
    (rf"^(?:abre\s+youtube\s+y\s+)?pon(?:me)?\s+(?:el\s+v{I_}deo\s+(?:de\s+)?|la\s+canci{O_}n\s+(?:de\s+)?)?(?P<q>.+?)(?:\s+en\s+youtube)?$", "yt_poner"),
    (rf"^(?:abre\s+youtube\s+y\s+)?busca\s+(?:a\s+)?(?P<q>.+?)\s+en\s+youtube$", "yt_buscar"),
    (rf"^abre\s+youtube\s+y\s+busca\s+(?:a\s+)?(?P<q>.+)$", "yt_buscar"),
    # whatsapp
    (rf"^(?:m{A_}ndale|manda|env{I_}a|env{I_}ale|escr{I_}bele)\s+(?:un\s+)?(?:mensaje\s+|whats\s+|wasap\s+|whatsapp\s+)?a\s+(?P<c>.+?)\s+(?:que|diciendo|dici{E_}ndole)\s+(?P<t>.+)$", "wa_mensaje"),
    (rf"^(?:ll{A_}male|llama|m{A_}rcale|marca|haz\s+una\s+llamada)\s+a\s+(?P<c>.+)$", "wa_llamar"),
    # captura de pantalla
    (rf"^(?:m{A_}ndame|mandame|toma|t{O_}mame|dame|saca|s{A_}came|env{I_}ame|p{A_}same|pasame|ens{E_}{N_}ame|ensename)\b"
     rf"(?:(?!\b(?:pdf|archivo|documento|word|excel)\b).)*\b(?:captura|screenshot|pantallazo|pantalla)\b", "captura"),
    # correo: "mándale un correo a mi profe Padilla diciendo que no voy a poder ir"
    (rf"^(?:m{A_}ndale|manda(?:le)?|env{I_}ale|env{I_}a|escr{I_}bele|escribe)\s+(?:un\s+)?(?:correo|mail|email|e-mail|gmail)\s+(?:a\s+|para\s+)"
     rf"(?P<c>.+?)(?:\s+con\s+(?:el\s+)?asunto\s+(?P<a>.+?))?\s+(?:que|diciendo|dici{E_}ndo(?:le|la)?|y\s+dile(?:\s+que)?)\s+(?P<t>.+)$", "correo_mandar"),
    # WhatsApp: lo que te mandaron / dijeron, y contestar
    (rf"^(?P<v>abre(?:me)?|{A_}breme|resuelve(?:me)?|resu{E_}lve(?:me|lo|la)|haz(?:me)?|desc{A_}rga(?:me)?|descarga(?:me)?|"
     rf"m{A_}nda(?:me)?|p{A_}sa(?:me)?|ens{E_}{N_}a(?:me)?|mu{E_}stra(?:me)?)\s+(?:el\s+|la\s+|lo\s+)?(?:archivo|documento|pdf|tarea|word|excel|"
     rf"foto|imagen|presentaci{O_}n|ejercicio|lo)?\s*(?:que\s+)?me\s+(?:acaba\s+de\s+|acab{O_}\s+de\s+)?"
     rf"(?:mand{O_}|mandaron|envi{O_}|enviaron|pas{O_}|pasaron|mandar|enviar|pasar)(?:\s+(?P<c>(?:(?!\b(?:por|y|a\s+mi)\b)[\w\.áéíóúñÁÉÍÓÚÑ])+(?:\s+(?!\b(?:por|y|a)\b)[\w\.áéíóúñÁÉÍÓÚÑ]+){{0,2}}))?"
     rf"(?:\s+por\s+(?:whats(?:app)?|wasap|wats))?(?P<cel>\s+a\s+mi\s+(?:cel(?:ular)?|tel{E_}fono))?"
     rf"(?:\s+y\s+(?P<y>resu{E_}lve(?:lo|la)|h{A_}z(?:lo|la)|contesta(?:lo|la)|contéstalo|ábre(?:lo|la)|abre(?:lo|la)|resu{E_}lvelos))?$", "wa_archivo"),
    (rf"^(?:(?:qu{E_}\s+(?:fue\s+)?)?lo\s+{U_}ltimo\s+que\s+me\s+(?:dijo|escribi{O_}|mand{O_}|contest{O_})|"
     rf"qu{E_}\s+(?:me\s+)?(?:dijo|escribi{O_}|mand{O_}|contest{O_}|respondi{O_}|dice)|l{E_}eme\s+(?:lo\s+que\s+me\s+(?:mand{O_}|escribi{O_})|"
     rf"los\s+mensajes\s+de|el\s+mensaje\s+de))\s+(?P<c>(?!\b(?:por|en)\b)[\w\.áéíóúñÁÉÍÓÚÑ]+(?:\s+(?!\b(?:por|en)\b)[\w\.áéíóúñÁÉÍÓÚÑ]+){{0,2}})(?:\s+por\s+(?:whats(?:app)?|wasap))?$|"
     rf"^(?:qu{E_}\s+me\s+(?:dijeron|escribieron|mandaron)|l{E_}eme\s+(?:mis|los)\s+mensajes|(?:tengo|hay)\s+(?:mensajes|whats(?:apps?)?)(?:\s+nuevos)?)"
     rf"(?:\s+(?:por|en)\s+(?:whats(?:app)?|wasap))?$", "wa_leer"),
    (rf"^(?:cont{E_}st(?:a|ale)|resp{O_}nde(?:le)?|resp{O_}ndele|dile)(?:\s+a\s+(?P<c>(?!\bque\b)[\w\.áéíóúñÁÉÍÓÚÑ]+(?:\s+(?!\bque\b)[\w\.áéíóúñÁÉÍÓÚÑ]+){{0,2}}))?"
     rf"\s+(?:que\s+|diciendo\s+|dici{E_}ndole\s+)?(?P<t>.+)$", "wa_contestar"),
    # mandar un archivo: "mándame el pdf de panel del bot a mi celular"
    (rf"^(?:m{A_}ndame|mandame|p{A_}same|pasame|env{I_}ame|enviame)\s+(?P<q>.*?\b(?:archivo|pdf|documento|word|excel|presentaci{O_}n|foto|imagen|video|zip)\b.*?)"
     rf"(?P<d>\s+(?:a\s+mi\s+cel(?:ular)?|al\s+cel(?:ular)?|a\s+mi\s+tel{E_}fono|al\s+tel{E_}fono|por\s+aqu{I_}|aqu{I_}))?$", "archivo"),
    # lo que tienes seleccionado (o la página): explícame, resume, léeme, tradúceme
    (rf"^(?P<v>expl{I_}ca(?:me)?|expl{I_}came|qu{E_}\s+(?:significa|quiere\s+decir)|res{U_}me(?:me)?|res{U_}meme|resume(?:me)?|"
     rf"haz(?:me)?\s+un\s+resumen\s+de|l{E_}e(?:me)?|lee(?:me)?|trad{U_}ce(?:me)?)\s+"
     rf"(?:esto|eso|lo\s+que\s+(?:seleccion{E_}|tengo\s+seleccionado|marqu{E_})|(?:esta|la)\s+(?:p{A_}gina|nota|noticia)|"
     rf"(?:este|el)\s+(?:art{I_}culo|texto|p{A_}rrafo|correo|mensaje)\s+(?:que\s+(?:estoy\s+viendo|tengo\s+abierto)))$", "seleccion"),
    # semana, estudio, pedidos, precios, GAMZ y el Pin: todo local, sin Claude
    (rf"^(?:pl{A_}n{E_}a(?:me)?|organ{I_}za(?:me)?|arma(?:me)?|haz(?:me)?\s+(?:el\s+)?plan\s+de)\s+(?:la\s+|mi\s+|esta\s+)?semana$|"
     rf"^(?:mi\s+semana|(?:el\s+)?plan\s+de\s+(?:la|esta)\s+semana|ap{A_}rta(?:me)?\s+(?:tiempo|horas)\s+(?:para|pa)\s+(?:mis\s+)?"
     rf"(?:tareas|entregas|estudiar|la\s+escuela))$", "extra_semana"),
    (rf"^(?:mis\s+(?:pedidos|paquetes|env{I_}os)|(?:ya\s+)?lleg{O_}\s+mi\s+(?:pedido|paquete)|(?:d{O_}nde|en\s+qu{E_})\s+va\s+mi\s+"
     rf"(?:pedido|paquete)|qu{E_}\s+(?:pedidos|paquetes)\s+tengo(?:\s+en\s+camino)?|cu{A_}ndo\s+llega\s+mi\s+(?:pedido|paquete)|"
     rf"qu{E_}\s+tengo\s+en\s+camino)(?:\s+de\s+(?P<q>.+))?$", "extra_pedidos"),
    (rf"^(?:mis\s+precios|qu{E_}\s+precios\s+(?:vigilas|est{A_}s\s+vigilando|tienes))$", "extra_precios"),
    (rf"^(?:hazme|dame|m{A_}ndame|ponme|arma(?:me)?)\s+(?:unas\s+|un\s+)?(?:preguntas|quiz|examen(?:\s+de\s+pr{A_}ctica)?)"
     rf"(?:\s+de\s+repaso)?(?:\s+(?:de|sobre|del)\s+(?:la\s+clase\s+de\s+|lo\s+de\s+)?(?P<q>.+))?$", "extra_estudiar"),
    (rf"^(?:rep{A_}same|qu{E_}\s+me\s+toca\s+repasar(?:\s+hoy)?|(?:pregúntame|preg{U_}ntame|rep{A_}same)\s+lo\s+que\s+fall{E_}|"
     rf"lo\s+que\s+fall{E_}|mis\s+repasos|c{O_}mo\s+voy\s+(?:con\s+(?:el|mis)\s+repaso(?:s)?|en\s+mis\s+clases))$", "extra_repasar"),
    (rf"^(?:hazme|dame|m{A_}ndame)\s+(?:un\s+)?repaso(?:\s+en\s+audio)?(?:\s+(?:de|sobre|del)\s+(?:la\s+clase\s+de\s+|lo\s+de\s+)?"
     rf"(?P<q>.+))?$", "extra_repaso"),
    (rf"^(?:mis\s+(?:prospectos|clientes)(?:\s+de\s+gamz)?|c{O_}mo\s+va\s+gamz)$", "extra_gamz"),
    (rf"^(?:(?:a\s+)?qui{E_}n\s+le\s+toca\s+seguimiento(?:\s+hoy)?|(?:mis\s+)?seguimientos(?:\s+de\s+hoy)?|a\s+qui{E_}n\s+le\s+"
     rf"tengo\s+que\s+escribir(?:\s+hoy)?)$", "extra_seguimiento"),
    (rf"^(?:c{O_}mo\s+est{A_}\s+(?:el|mi)\s+pin|est{A_}\s+conectado\s+(?:el|mi)\s+pin)$", "extra_pin"),
    (rf"^(?:(?:abre|{A_}breme|ens{E_}{N_}ame|mu{E_}strame|ve\s+a)\s+)?(?:mis\s+)?(?:grabaciones|clases\s+grabadas|juntas\s+grabadas)$",
     "extra_grabaciones"),
    (rf"^(?:abre|{A_}breme|ve\s+a)\s+(?:mi\s+)?canvas(?:\s+(?:para\s+ver\s+)?(?:qu{E_}\s+tengo\s+de\s+tarea|mis\s+tareas))?$", "extra_canvas"),
    (rf"^(?:tengo|hay)\s+(?:que\s+entregar\s+algo(?:\s+de\s+tarea)?|algo\s+(?:que|para)\s+entregar|tarea|alguna\s+tarea|entregas?)"
     rf"(?:\s+(?:hoy|ma{N_}ana|esta\s+semana))?(?:\s+o\s+algo(?:\s+as{I_})?)?$", "entregas"),
    # entregas del Tec (Canvas)
    (rf"^(?:qu{E_}\s+(?:tengo\s+que\s+entregar|tareas\s+tengo|entregas\s+tengo|tengo\s+de\s+tarea|tareas\s+hay|me\s+toca\s+entregar)|"
     rf"(?:mis\s+)?(?:entregas|tareas)(?:\s+del\s+tec|\s+de\s+canvas|\s+pendientes)?|(?:cu{A_}ndo|para\s+cu{A_}ndo)\s+(?:son|es)\s+(?:mis\s+)?(?:entregas|tareas))"
     rf"(?:\s+(?P<c>hoy|ma{N_}ana|esta\s+semana|para\s+ma{N_}ana|para\s+hoy|en\s+la\s+semana))?(?:\s+(?:en\s+canvas|del\s+tec))?$", "entregas"),
    # historial del portapapeles
    (rf"^(?:qu{E_}\s+(?:fue\s+lo\s+que\s+)?(?:copi{E_}|he\s+copiado|hab{I_}a\s+copiado)(?:\s+(?:hace\s+rato|antes|hoy|{U_}ltimo|al\s+final))?|"
     rf"(?:mi\s+)?historial\s+del\s+portapapeles|qu{E_}\s+tengo\s+en\s+(?:el\s+|mi\s+)?portapapeles)$", "pp_ver"),
    (rf"^(?:pega(?:me)?|p{E_}game)\s+(?:lo\s+que\s+copi{E_}\s+(?P<antes>antes|hace\s+rato|primero|al\s+principio)|"
     rf"lo\s+pen{U_}ltimo\s+que\s+copi{E_}|(?:el|la|lo)\s+(?P<que>link|liga|enlace|url|correo|mail|email|n{U_}mero|tel{E_}fono)\s+que\s+copi{E_}(?:\s+(?:antes|hace\s+rato))?)$", "pp_pegar"),
    # registrar tu huella de voz (para «Solo mi voz»), con el micrófono de la PC
    (rf"^(?:registra|graba|aprende(?:te)?|ap{U_}ntate)\s+(?:mi\s+voz|c{O_}mo\s+suena\s+mi\s+voz)$", "registrar_voz"),
    # dictado largo: escribe todo lo que digas donde está el cursor hasta "ya"
    (rf"^(?:dicta(?:do)?|modo\s+dictado|activa\s+(?:el\s+)?dictado|voy\s+a\s+dictar(?:te)?|vamos\s+a\s+dictar|empieza\s+a\s+dictar|"
     rf"d{I_}ctame|te\s+voy\s+a\s+dictar(?:\s+algo)?|escribe\s+(?:todo\s+)?lo\s+que\s+(?:te\s+)?(?:diga|dicte|vaya\s+diciendo))$", "dictado"),
    # teclear
    (rf"^escr{I_}be(?:me|le)?\s+(?:(?:aqu{I_}|ah{I_}|ac{A_}|(?:en\s+)?donde\s+(?:estoy|est{A_}\s+el\s+cursor|tengo\s+el\s+cursor))\s*,?\s+(?:que\s+)?)?(?P<t>.+)$", "escribir"),
    # abrir
    (rf"^(?!.*\sy\s)(?:abre|{A_}breme|abrir|pon)\s+(?:el\s+|la\s+)?(?P<a>[\w\s\.]{{2,30}})$", "abrir"),
    # buscar en google
    (rf"^(?:busca(?:me)?|b{U_}scame|googlea|investiga)\s+(?:en\s+google\s+)?(?:sobre\s+)?(?P<q>.+?)"
     rf"(?:\s+en\s+(?:google|internet|la\s+web|(?:el\s+)?(?P<nav>navegador|brave|google\s+chrome|chrome|edge|firefox|opera)))?$", "google"),
]

_NAVEGAR = re.compile(
    r"\ben\s+(?:la\s+(?:pagina|app)\s+de\s+)?(?:mercado\s*libre|amazon|liverpool|walmart|coppel|shein|temu|ebay|aliexpress|"
    r"booking|airbnb|expedia|despegar|kayak|viva\s*aerobus|volaris|aeromexico|ticketmaster|uber\s*eats|rappi|didi|"
    r"cinepolis|cinemex|"
    r"linkedin|indeed|occ|computrabajo|canvas|el\s+sat|imss|[\w-]+\.(?:com|mx|net|org))\b|"
    r"\b(?:que\s+cuest|menos\s+de\s+\$?\d|menos\s+de\s+(?:mil|cien|quinientos|dos\s+mil)|mas\s+barat|el\s+mejor|la\s+mejor|"
    r"compar|precio|vuelos?\b|hotel(?:es)?\b|boletos?\b|disponib|"
    # lo que quieres que te CONTESTE (no una página de resultados): la cartelera, a qué hora, el menú
    r"cartelera|funciones|pelicula|horarios?\b|a\s+que\s+hora|menu\b|cinepolis|cinemex)")

AFIRMACIONES = {"si", "si hazlo", "hazlo", "dale", "confirmo", "si confirmo", "adelante", "va", "si dale"}


def _periodo(texto):
    """("semana" | "hoy" | "ayer" | "mes" | "mes_pasado" | "semana_pasada", el texto sin eso)."""
    t = A.normal(texto)
    for patron, nombre in ((r"\b(?:el\s+)?mes\s+pasado\b", "mes_pasado"), (r"\b(?:la\s+)?semana\s+pasada\b", "semana_pasada"),
                           (r"\b(?:en\s+)?(?:este|el)\s+mes\b", "mes"), (r"\bhoy\b", "hoy"), (r"\bayer\b", "ayer"),
                           (r"\b(?:en\s+)?(?:esta|la)\s+semana\b", "semana")):
        m = re.search(patron, t)
        if m:
            return nombre, re.sub(r"\s+", " ", t[:m.start()] + " " + t[m.end():]).strip()
    return "semana", t


def limpiar(texto, nombres):
    t = texto.strip().strip("¡¿.,!? ")
    for n in nombres:
        t = re.sub(rf"^(?:oye\s+|hey\s+|ey\s+)?{re.escape(n)}\W*", "", t, flags=re.I)
    return t.strip().strip("¡¿.,!? ")


# lo que solo tiene sentido en YouTube: «pon el video de…», «pon el tráiler de…», «pon el capítulo 3 de…»
_SOLO_YOUTUBE = (r"\b(?:youtube|videos?|trailers?|trailer|capitulos?|episodios?|documental|tutorial|clip|en vivo|"
                 r"pel[ií]culas?|series?|partidos?|noticias|netflix)\b")
# «pon la siguiente», «pon otra», «pon la que sigue»: cambiar de canción, no buscar una que se llame así
_PON_SIGUIENTE = re.compile(r"^(?:pon(?:me|le)?\s+)(?:la\s+siguiente|otra(?:\s+canci[oó]n|\s+rola)?|la\s+que\s+sigue|"
                            r"la\s+otra)$")


_NO_REMITENTE = re.compile(r"\b(?:hoy|ayer|semana|mes|a[nñ]o|ma[nñ]ana|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|"
                           r"domingo|profe|profesor|profesora|maestro|maestra|trabajo|escuela|clase|tarea|nuevos?|sin|leer|"
                           r"importantes?|spam|todos?)\b", re.I)


def _remitente(q):
    """«Apple», «la CFE», «banorte.» -> el nombre para buscar «from:»; None si no suena a un remitente (fechas, «el profe
    de física»): eso lo resuelve Claude con correo_buscar."""
    q = re.sub(r"^(?:la|el|los|las|mi|mis)\s+", "", (q or "").strip(" .,;:!?¿¡"), flags=re.I)
    if not q or _NO_REMITENTE.search(q) or len(q) < 2:
        return None
    return q


def _sin_signos(texto):
    """«¿Qué clima hace?» -> «Qué clima hace»: los patrones van de principio a fin y un signo los tiraba."""
    return re.sub(r"\s+", " ", (texto or "").strip().lstrip("¿¡").rstrip(" .!?…,;:")).strip()


def _campos_limpios(acciones):
    """«Pon Blinding Lights.» -> busca «Blinding Lights», no «Blinding Lights.» (lo mismo con apps y ciudades)."""
    for a in acciones or []:
        for k in ("q", "app", "ciudad"):
            if isinstance(a.get(k), str):
                a[k] = a[k].strip().rstrip(" .!?…,;:")
    return acciones


def rapido(texto):
    for patron, tipo in PATRONES:
        m = re.match(patron, texto, flags=re.I)
        if not m:
            continue
        g = m.groupdict()
        if tipo == "detener":
            return [{"tipo": "detener"}]
        if tipo == "claude_escribir":
            return [{"tipo": "claude_escribir", "texto": g["t"]}]
        if tipo == "hora":
            return [{"tipo": "hora"}]
        if tipo == "fecha":
            return [{"tipo": "fecha"}]
        if tipo in ("vol_subir", "vol_bajar"):
            return [{"tipo": "volumen", "accion": tipo[4:], "cantidad": "todo" if (g.get("todo") or g.get("max")) else None}]
        if tipo == "vol_fijar":
            return [{"tipo": "volumen", "accion": "fijar", "cantidad": int(g["n"])}]
        if tipo == "vol_silencio":
            return [{"tipo": "volumen", "accion": "silencio"}]
        if tipo in ("pausa", "siguiente", "anterior"):
            que = A.normal(" ".join(x for x in (g.get("que"), g.get("que2"), g.get("que3"), g.get("donde")) if x))
            destino = ("navegador" if re.search(r"video|youtube", que) else
                       "spotify" if re.search(r"cancion|musica|rola|spotify", que) else "")
            accion = tipo
            if tipo == "pausa":
                v = A.normal(g.get("v") or "")
                accion = ("pausa" if re.match(r"(?:pausa|pon pausa|pausal|deten|dale pausa)", v) else
                          "play" if re.search(r"play|reanuda|continua|sigue", v) else "alternar")
            return [{"tipo": "medios", "accion": accion, "destino": destino}]
        if tipo == "bloquear":
            return [{"tipo": "bloquear"}]
        if tipo == "cerrar":
            if A.normal(g["a"]).replace(" ", "") in ("pc", "computadora", "compu", "windows", "sesion", "todo", "onix"):
                return None
            return [{"tipo": "cerrar_app", "app": g["a"].strip()}]
        if tipo == "spotify":
            return [{"tipo": "spotify_reproducir", "q": g["q"]}]
        if tipo == "yt_reciente":
            return [{"tipo": "youtube_reproducir", "q": g["q"], "reciente": True}]
        if tipo == "yt_poner":
            # "pon música" / "pon spotify" no es youtube, que decida abrir o claude
            if A.normal(g["q"]) in ("spotify", "musica", "whatsapp"):
                return None
            if _PON_SIGUIENTE.match(A.normal(texto).strip(" ?¿!¡.,")):
                return [{"tipo": "medios", "accion": "siguiente", "destino": ""}]
            # «pon Blinding Lights» va a tu Spotify si está conectado o instalado, como «reproduce …»: así suena en
            # tu música y sale en la carátula del Pin con su portada (30 nov 2026; antes siempre abría YouTube). Si
            # dice video, YouTube o algo que solo está ahí (tráiler, capítulo…), sigue yendo a YouTube.
            if not re.search(_SOLO_YOUTUBE, A.normal(texto)):
                return [{"tipo": "reproducir", "q": re.sub(r"^a\s+", "", g["q"].strip(), flags=re.I)}]
            return [{"tipo": "youtube_reproducir", "q": g["q"]}]
        if tipo == "yt_buscar":
            return [{"tipo": "youtube_buscar", "q": g["q"]}]
        if tipo == "wa_mensaje":
            return [{"tipo": "whatsapp_mensaje", "contacto": g["c"], "texto": a_tu(g["t"])}]
        if tipo == "wa_llamar":
            # «llama a mi mamá / a la pizzería»: con llamadas de teléfono (Bland) lo hace Claude con llamada_telefono
            # (pregunta qué decir, confirma y marca); solo «por WhatsApp» abre WhatsApp
            if not re.search(r"whats|wasap|wa\b", A.normal(texto)):
                try:
                    from . import perfil as PF
                    from . import modulos as MO
                    cfg = PF._cfg()
                    if ((cfg.get("bland") or {}).get("clave")) and MO.activo(cfg, "llamadas"):
                        return None
                except Exception:
                    pass
            g["c"] = re.sub(r"\s+por\s+(?:whatsapp|whats|wasap)$", "", g["c"], flags=re.I)
            return [{"tipo": "whatsapp_llamar", "contacto": g["c"]}]
        if tipo == "escribir":
            return [{"tipo": "escribir", "texto": g["t"]}]
        if tipo == "archivo":
            d = A.normal(g.get("d") or "")
            destino = "cel" if any(x in d for x in ("cel", "tel")) else "auto"
            m = re.search(r"que me (?:acaba de |acabo de )?(?:mando|mandaron|envio|enviaron|paso|pasaron)(?: (?P<c>.+?))?(?: por (?:whatsapp|whats|wasap))?$",
                          A.normal(g["q"]))
            if m:                                   # "mándame a mi cel el archivo que me mandó Jaime": es de WhatsApp
                return [{"tipo": "wa_archivo", "contacto": (m.group("c") or "").strip(),
                         "accion": "mandar" if destino == "cel" or "cel" in A.normal(texto) else "abrir"}]
            return [{"tipo": "mandar_archivo", "q": g["q"], "destino": destino}]
        if tipo == "captura":
            return [{"tipo": "captura", "destino": "cel" if AL_CEL.search(texto) else "auto"}]
        if tipo == "actualizar":
            return [{"tipo": "actualizar"}]
        if tipo == "version":
            return [{"tipo": "version"}]
        if tipo.startswith("k_"):
            return [{"tipo": "teclas", "atajo": tipo[2:]}]
        if tipo == "claude_nuevo":
            que = A.normal(g["que"])
            modo = "tarea" if que == "tarea" else "sesion" if g.get("code") else "chat"   # "sesión en Claude" = chat
            return [{"tipo": "claude_nuevo", "modo": modo, "proyecto": (g.get("p") or "").strip(),
                     "prompt": re.sub(r"^que\s+", "", (g.get("t") or "").strip())}]
        if tipo == "claude_code_terminal":
            return [{"tipo": "claude_code_terminal", "proyecto": g["p"].strip(),
                     "prompt": re.sub(r"^que\s+", "", (g.get("t") or "").strip())}]
        if tipo == "terminal_proyecto":
            return [{"tipo": "terminal_proyecto", "proyecto": g["p"].strip()}]
        if tipo == "dictado":
            return [{"tipo": "dictado"}]
        if tipo == "registrar_voz":
            return [{"tipo": "registrar_voz"}]
        if tipo.startswith("habla_"):
            return [{"tipo": "habla", "nivel": tipo[6:]}]
        if tipo.startswith("extra_"):
            return [{"tipo": "extra", "que": tipo[6:], "q": (g.get("q") or "").strip()}]
        if tipo == "grabar":
            nombre = " ".join(x for x in (g.get("n"), g.get("de")) if x).strip()
            if A.normal(nombre) == "esto":
                nombre = ""
            return [{"tipo": "grabar", "accion": "empezar", "nombre": nombre[:1].upper() + nombre[1:]}]
        if tipo == "grabar_parar":
            return [{"tipo": "grabar", "accion": "parar"}]
        if tipo == "grabar_marca":
            t = (g.get("nota") or "").strip()
            if not t and re.search(r"examen", texto or "", re.I):
                t = "viene en el examen"
            return [{"tipo": "grabar", "accion": "marcar", "nombre": t}]
        if tipo == "ocr":
            de = A.normal(g.get("de") or "")
            fuente = ("portapapeles" if re.search(r"imagen|foto|captura|copie|diapositiva", de) else
                      "ventana" if re.search(r"ventana|pantalla", de) else "recorte")
            return [{"tipo": "ocr", "fuente": fuente}]
        if tipo == "enfoque":
            from . import recordatorios as R
            seg = R.segundos_de(g["dur"]) if g.get("dur") else 0
            if g.get("dur") and not seg:
                n = re.match(r"^(\d+)$", (g.get("dur") or "").strip())
                seg = int(n.group(1)) * 60 if n else 0
                if not seg:
                    return None
            pomo = bool(g.get("pomo"))
            que = A.normal(g.get("que") or "")
            que = {"concentracion": "concentración", "enfoque": "enfoque", "tarea": "tarea", "examen": "examen"}.get(
                que, "enfoque" if pomo else "estudio")
            return [{"tipo": "enfoque", "accion": "empezar", "minutos": int(seg // 60) if seg else (25 if pomo else 50),
                     "que": que}]
        if tipo == "enfoque_fin":
            return [{"tipo": "enfoque", "accion": "terminar"}]
        if tipo == "enfoque_permitir":
            return [{"tipo": "enfoque", "accion": "permitir", "sitio": g["sitio"]}]
        if tipo == "enfoque_cuanto":
            return [{"tipo": "enfoque", "accion": "cuanto"}]
        if tipo == "horas_empezar":
            return [{"tipo": "horas", "accion": "empezar", "proyecto": g["p"].strip()}]
        if tipo == "horas_terminar":
            return [{"tipo": "horas", "accion": "terminar"}]
        if tipo == "horas_ver":
            periodo, resto = _periodo(texto)
            m = re.search(r"\b(?:meti|metido|trabaje|trabajado|llevo|dedique|dedicado|inverti|invertido)\b(?:\s+\w+)??\s*"
                          r"\b(?:a|en|al|para)\s+(?:lo\s+de\s+|el\s+proyecto\s+(?:de\s+)?)?(?P<p>[\w\-\. ]{2,40})$", resto)
            proyecto = m.group("p").strip() if m else ""
            if A.normal(proyecto) in ("mis proyectos", "proyectos", "todo", "la semana", "el mes"):
                proyecto = ""
            return [{"tipo": "horas", "accion": "ver", "periodo": periodo, "proyecto": proyecto}]
        if tipo == "gastos_ver":
            periodo, resto = _periodo(texto)
            m = re.search(r"\b(?:en|de)\s+(?P<c>(?!gastos\b)[\w ]{3,30})$", resto)
            cat = m.group("c").strip() if m else ""
            if A.normal(cat) in ("gastos", "dinero", "lana", "total", "todo"):
                cat = ""
            return [{"tipo": "gastos", "accion": "ver", "periodo": periodo, "categoria": cat}]
        if tipo == "gastos_borrar":
            return [{"tipo": "gastos", "accion": "borrar"}]
        if tipo == "gastos_apuntar":
            from . import gastos as GA
            t = g.get("t") or g.get("t2") or ""
            if not GA.entender(t):
                return None                         # "compré pan" sin cantidad: que lo vea el cerebro
            return [{"tipo": "gastos", "accion": "apuntar", "texto": t}]
        if tipo == "sin_contestar":
            return [{"tipo": "sin_contestar"}]
        if tipo in ("importantes", "importantes_quitar"):
            return [{"tipo": "importantes", "nombre": g["n"].strip(), "quitar": tipo == "importantes_quitar"}]
        if tipo == "entregas":
            c = A.normal(g.get("c") or "")
            return [{"tipo": "entregas", "cuando": "hoy" if "hoy" in c else "manana" if "manana" in c else "semana"}]
        if tipo == "pp_ver":
            return [{"tipo": "portapapeles", "accion": "ver"}]
        if tipo == "pp_pegar":
            que = A.normal(g.get("que") or "")
            return [{"tipo": "portapapeles", "accion": "pegar", "cual": que or "2"}]
        if tipo == "seleccion":
            v = A.normal(g.get("v") or "")
            modo = ("leer" if v.startswith("le") else "resumir" if re.match(r"resum|haz", v) else
                    "traducir" if v.startswith("traduc") else "explicar")
            return [{"tipo": "seleccion", "modo": modo}]
        if tipo == "ruta_de":
            q = g["q"].strip()
            if A.normal(q) in ("esta carpeta", "la carpeta", "esta ventana", "donde estoy", "aqui", "archivo", "este archivo"):
                return [{"tipo": "copiar_ruta", "archivo": "archivo" in A.normal(q)}]
            return [{"tipo": "ruta_de", "q": q, "carpeta": bool(g.get("carpeta"))}]
        if tipo == "copiar_ruta":
            return [{"tipo": "copiar_ruta", "archivo": A.normal(g["que"]) == "archivo"}]
        if tipo == "correo_mandar":
            return [{"tipo": "correo_mandar", "contacto": g["c"].strip(), "asunto": (g.get("a") or "").strip(),
                     "texto": a_tu(g["t"], persona=False)}]
        if tipo == "wa_archivo":
            v, y = A.normal(g.get("v") or ""), A.normal(g.get("y") or "")
            accion = ("resolver" if re.match(r"resuel|haz|contest", y) or re.match(r"resuel|haz", v) else
                      "mandar" if (g.get("cel") or re.match(r"mand|pas|ensen", v)) and not re.match(r"abre", v) else "abrir")
            return [{"tipo": "wa_archivo", "contacto": (g.get("c") or "").strip(), "accion": accion}]
        if tipo == "wa_leer":
            return [{"tipo": "wa_leer", "contacto": (g.get("c") or "").strip()}]
        if tipo == "wa_contestar":
            return [{"tipo": "wa_contestar", "contacto": (g.get("c") or "").strip(), "texto": a_tu(g["t"])}]
        if tipo == "pestana":
            q = re.sub(r"^(?:la\s+|el\s+|mi\s+)", "", g["q"].strip())
            cerrar = A.normal(texto).startswith(("cierra", "cierrame"))
            return [{"tipo": "pestana", "q": q, "cerrar": cerrar, "cual": A.normal(g.get("cual") or "").strip()}]
        if tipo == "pestanas_listar":
            return [{"tipo": "pestana", "q": "", "listar": True}]
        if tipo == "texto_corregir":
            return [{"tipo": "texto", "modo": "corregir"}]
        if tipo == "texto_mejorar":
            return [{"tipo": "texto", "modo": "mejorar"}]
        if tipo == "texto_traducir":
            return [{"tipo": "texto", "modo": "traducir", "idioma": A.normal(g["idioma"])}]
        if tipo == "chat_ia" and A.normal(g["ia"]) == "claude":
            return [{"tipo": "claude_nuevo", "modo": "chat", "proyecto": "", "prompt": ""}]
        if tipo == "chat_ia":
            ia = A.normal(g["ia"]).replace(" ", "")
            url = {"claude": "https://claude.ai/new", "chatgpt": "https://chatgpt.com/", "gemini": "https://gemini.google.com/app"}[ia]
            return [{"tipo": "abrir_url", "url": url}]
        if tipo.startswith("sp_"):
            accion = tipo[3:]
            return [{"tipo": "spotify", "accion": accion, "q": (g.get("q") or "").strip()}]
        if tipo.startswith("br_"):
            cant = int(g["n"]) if g.get("n") else ("todo" if g.get("max") else None)
            return [{"tipo": "brillo", "accion": tipo[3:], "cantidad": cant}]
        if tipo in ("dnd_si", "dnd_no"):
            return [{"tipo": "no_molestar", "activar": tipo == "dnd_si"}]
        if tipo == "salida":
            return [{"tipo": "audio_salida", "que": (g.get("d") or "").strip()}]
        if tipo in ("minimizar", "restaurar"):
            return [{"tipo": "ventanas", "restaurar": tipo == "restaurar"}]
        if tipo == "suspender":
            return [{"tipo": "suspender"}]
        if tipo == "pc_apagar_en":
            n = g.get("n") or "1"
            n = 0.5 if n == "media" else 1 if n in ("un", "una") else int(n)
            minutos = n * 60 if (g.get("u") or "m").startswith("h") else n
            if g.get("ym"):
                minutos += 30
            return [{"tipo": "apagar_pc", "modo": "apagar", "minutos": int(round(minutos))}]
        if tipo in ("pc_apagar", "pc_reiniciar", "pc_cancelar"):
            return [{"tipo": "apagar_pc", "modo": {"pc_apagar": "apagar", "pc_reiniciar": "reiniciar"}.get(tipo, "cancelar")}]
        if tipo == "clima":
            dia = A.normal(g.get("dia") or g.get("dia2") or "hoy")
            return [{"tipo": "clima", "dia": "manana" if dia.startswith("man") else "hoy", "ciudad": (g.get("c") or "").strip()}]
        if tipo == "resumen":
            return [{"tipo": "resumen"}]
        if tipo == "wa_audio_tts":
            return [{"tipo": "wa_audio", "contacto": g["c"], "texto": a_tu(g["t"])}]
        if tipo == "wa_audio_mio":
            return [{"tipo": "wa_audio", "contacto": g["c"], "texto": None}]
        if tipo == "buscar_cel":
            return [{"tipo": "buscar_cel"}]
        if tipo == "dolar":
            return [{"tipo": "dolar"}]
        if tipo == "convertir":
            de = "usd" if A.normal(g["de"]).startswith(("dol", "usd")) else "mxn"
            return [{"tipo": "dolar", "cantidad": g["n"], "de": de}]
        if tipo.startswith("memoria_"):
            return [{"tipo": "memoria", "accion": tipo[8:], "texto": (g.get("t") or "").strip()}]
        if tipo.startswith("ventana_"):
            return [{"tipo": "ventana", "accion": tipo[8:], "lado": g.get("lado"), "app": (g.get("app") or "").strip()}]
        if tipo == "notificaciones":
            return [{"tipo": "notificaciones", "app": (g.get("app") or "")}]
        if tipo == "uso_claude":
            return [{"tipo": "uso_claude"}]
        if tipo == "correo_de":
            quien = _remitente(g.get("q") or g.get("q2") or g.get("q3") or "")
            return [{"tipo": "correo_de", "q": quien}] if quien else None
        if tipo == "correo":
            return [{"tipo": "correo"}]
        if tipo == "agenda":
            dia = A.normal(g.get("dia") or g.get("dia2") or "hoy")
            return [{"tipo": "agenda", "dia": "manana" if dia == "manana" else "pasado" if dia.startswith("pasado") else "hoy"}]
        if tipo == "claude_trabajo":
            return [{"tipo": "claude_trabajo", "proyecto": g["p"].strip(), "texto": g["t"].strip()}]
        if tipo == "listar_archivos":
            return [{"tipo": "listar_archivos", "que": A.normal(g["tipo"]), "donde": A.normal(g.get("donde") or "")}]
        if tipo == "reproducir":
            return [{"tipo": "reproducir", "q": g["q"]}]
        if tipo == "abrir":
            return [{"tipo": "abrir_app", "app": g["a"].strip()}]
        if tipo == "google":
            # "búscame audífonos en Mercado Libre que cuesten menos de mil": eso es navegar dentro de un sitio y
            # escoger, no una búsqueda en Google; que lo haga el cerebro con el navegador de Ónix
            if _NAVEGAR.search(A.normal(g["q"])):
                return None
            # Google directo solo para búsquedas cortas o cuando dices "en Google": lo demás ("investiga la cartelera
            # de Cinépolis en Antea", "búscame el horario del gym") lo hace el cerebro manejando el navegador
            explicito = bool(g.get("nav")) or re.search(r"\ben\s+(?:google|internet|la\s+web)\b", A.normal(texto))
            if not explicito and (len(g["q"].split()) > 5 or re.match(r"^\s*investiga", A.normal(texto))):
                return None
            # "busca el pdf de la tarea" es un archivo tuyo, no una búsqueda en internet
            if re.search(r"\b(archivo|pdf|documento|carpeta|word|excel|presentaci)", A.normal(g["q"])):
                return [{"tipo": "abrir_app", "app": g["q"]}]
            nav = A.normal(g.get("nav") or "")
            return [{"tipo": "google", "q": g["q"], "nav": nav if nav in A.NAVEGADORES else None}]
    return None


PROMPT_CLAUDE = """Eres el cerebro de un asistente de voz en una PC con Windows. Convierte la orden del usuario
en acciones. Responde SOLO un JSON válido, sin texto extra, con esta forma:
{{"acciones": [ ... ], "respuesta": "frase corta y casual en español mexicano para decir en voz alta"}}

Acciones posibles:
- {{"tipo":"abrir_app","app":"nombre"}}
- {{"tipo":"abrir_url","url":"https://..."}}
- {{"tipo":"youtube_buscar","q":"..."}}
- {{"tipo":"youtube_reproducir","q":"...","reciente":false}}
- {{"tipo":"whatsapp_mensaje","contacto":"nombre","texto":"mensaje tal cual se enviará"}}
- {{"tipo":"whatsapp_llamar","contacto":"nombre"}}
- {{"tipo":"claude_escribir","texto":"lo que hay que escribirle a Claude"}}
- {{"tipo":"escribir","texto":"texto para teclear en la ventana activa"}}
- {{"tipo":"google","q":"..."}}
- {{"tipo":"captura"}}  (tomar captura de pantalla y mandarla)
- {{"tipo":"volumen","accion":"subir|bajar|silencio|fijar","cantidad":null|"todo"|0-100}}
- {{"tipo":"medios","accion":"pausa|siguiente|anterior"}}
- {{"tipo":"bloquear"}}  (bloquear la PC)
Para poner una canción o video usa youtube_reproducir con el nombre de la canción y el artista.
- {{"tipo":"tarea_pc","instruccion":"..."}}  (cualquier otra cosa en la computadora: archivos,
  configuración, programas, comandos, revisar algo; la hace un agente con acceso total)
- sin acciones si solo es plática o una pregunta que puedes contestar tú: responde en "respuesta".

Reglas: contesta directo, nunca digas "espérame" ni "un segundo". Si hay tarea_pc, en "respuesta" pon
una confirmación cortita ("Va, lo reviso"); el resultado lo da el agente.
Ahora es {ahora} (hora de la PC del usuario, México).
Apps conocidas: {apps}
Contactos: {contactos}
Orden: {orden}"""


def con_claude(texto, cfg):
    contactos = list(A.cargar_json("contactos.json", {}).keys())
    prompt = PROMPT_CLAUDE.format(ahora=A.ahora_texto(), apps=", ".join(cfg.get("apps", {}).keys()),
                                  contactos=", ".join(contactos) or "ninguno", orden=texto)
    salida = A.preguntar_claude(prompt, cfg.get("modelo_para_entender", "haiku"))
    if not salida:
        return None, None
    m = re.search(r"\{.*\}", salida, flags=re.S)
    if not m:
        return [], salida.strip()[:300]
    try:
        datos = json.loads(m.group(0))
        return datos.get("acciones", []), datos.get("respuesta")
    except json.JSONDecodeError:
        return [], None


# «¿qué tengo pendiente?», «mis pendientes», «¿qué pendientes tengo hoy?»: lo que tienes que hacer de verdad (entregas
# de Canvas, recordatorios, fechas dichas en clase), igual que Tu Pulso. Antes contestaba solo con tus recordatorios y
# alarmas (30 nov 2026). «¿qué recordatorios/alarmas tengo?» sigue siendo la lista de recordatorios.
_PENDIENTES = re.compile(r"^(?:y\s+)?(?:que\s+)?(?:(?:tengo|hay|me\s+queda(?:n)?)\s+(?:de\s+)?pendientes?|pendientes?\s+"
                         r"(?:tengo|hay)|mis\s+pendientes)(?:\s+(?:para\s+)?(?:de\s+)?(?:hoy|esta\s+semana|la\s+semana))?$")


def _pide_pendientes(texto):
    n = A.normal(texto)
    return "pendiente" in n and not re.search(r"recordatorio|alarma|timer|temporizador|despertador", n)


def entender_rapido(texto, cfg=None):
    """Solo patrones locales, sin Claude. Regresa (acciones, respuesta) o (None, None)."""
    from . import recordatorios as R
    from . import rutinas as RU
    rutina = RU.buscar(texto, cfg)
    if rutina:
        return [{"tipo": "rutina", "nombre": rutina.get("nombre", "")}], None
    if _PENDIENTES.match(A.normal(texto).strip(" ?¿!¡.,")):
        return [{"tipo": "pendientes", **({"hoy": True} if re.search(r"\bhoy\b", A.normal(texto)) else {})}], None
    try:
        r = R.entender(texto)
    except Exception:
        r = None
    if r and r.get("accion") == "listar" and _pide_pendientes(texto):
        return [{"tipo": "pendientes"}], None
    if r:
        return [{**r, "clase": r.get("tipo"), "tipo": "recordatorio"}], None
    aprendida = aprendidas_buscar(texto)
    if aprendida:
        return [aprendida], None
    m = re.match(rf"^(?:pos?p{O_}n(?:la|lo|el|me)?|aplaza(?:la|lo)?|posponer|dame\s+(?P<n>\d+|cinco|diez|quince)\s+minutos\s+m{A_}s|"
                 rf"otros?\s+(?P<n2>\d+|cinco|diez|quince)\s+minutos)(?:\s+(?:la\s+alarma|el\s+recordatorio|el\s+timer))?"
                 rf"(?:\s+(?P<n3>\d+|cinco|diez|quince)\s+minutos)?$", texto, flags=re.I)
    if m:
        n = R.numero(A.normal(m.group("n") or m.group("n2") or m.group("n3") or "10")) or 10
        return [{"tipo": "recordatorio", "accion": "posponer", "minutos": n}], None
    wa = whatsapp_a_contacto(texto)
    if wa:
        return [wa], None
    # el Walkie en la gomita: «silencia el walkie», «quita el silencio del walkie», «prende el walkie»
    m = re.search(r"\b(silencia|calla|apaga|quita\s+el\s+silencio|activa|prende|enciende|desilencia|despierta)\b[^.]*\bwalki?e", texto, flags=re.I)
    if m:
        apagar = A.normal(m.group(1)) in ("silencia", "calla", "apaga")
        return [{"tipo": "walkie_pc", "silencio": apagar}], None
    acciones, respuesta = _rapido_o_none(texto)
    if not acciones:
        limpio = _sin_signos(texto)               # dictado o escrito en la app: «¿Qué clima hace?»
        if limpio and limpio != texto:
            return entender_rapido(limpio, cfg)
        sin = sin_muletillas(texto)               # "áh, abre Spotify", "este... pon tusa"
        if sin != texto:
            return entender_rapido(sin, cfg)
        m = re.search(r"¿([^¿?]{4,})\??\s*$", texto)  # "y una pregunta, ¿cómo va el bot?": solo la pregunta
        if m and m.group(1).strip() != texto.strip("¿? "):
            return entender_rapido(m.group(1).strip(), cfg)
    if acciones and _de_modulo_apagado(acciones, cfg):
        return None, None                         # que lo vea Claude: sin ese módulo, ni la herramienta tiene
    return _campos_limpios(acciones), respuesta


_MODULO_DE = {"entregas": "escuela", "claude_code_terminal": "programador",
              "terminal_proyecto": "programador", "extra:semana": "escuela", "extra:gamz": "negocio",
              "extra:seguimiento": "negocio", "extra:pedidos": "pedidos", "extra:precios": "pedidos"}


def _de_modulo_apagado(acciones, cfg=None):
    from . import modulos as M
    from . import perfil as PF
    cfg = cfg if cfg and "modulos" in cfg else PF._cfg()
    for a in acciones:
        t = a.get("tipo", "")
        mod = _MODULO_DE.get(f"extra:{a.get('que')}" if t == "extra" else t)
        if mod and not M.activo(cfg, mod):
            return True
    return False


_MULETILLAS = re.compile(rf"^(?:a+h*|{A_}h+|e+h*|em+|este|o\s+sea|o|oye|bueno|a\s+ver|haber|{O_}rale|ok(?:ey)?|va|pues|y)\b[\s,\.]*", re.I)


# Whisper oye "Cloud" / "Clod" cuando dices "Claude" (pero "Google Cloud", "iCloud" y "SoundCloud" se quedan)
_CLAUDE_MAL = re.compile(r"(?<!google )(?<!\bi )(?<!sound )\b(?:cloud|clod|clode|claud|clowd|cloude)\b", re.I)


# "close" solo cuando va pegado a algo que se le dice a Claude ("en close", "de close", "close code")
_CLOSE = re.compile(r"(?:(?<=\ben )|(?<=\bde )|(?<=\bcon )|(?<=\ba )|(?<=\bal )|(?<=\ble )|(?<=\babre )|(?<=\babro )|"
                    r"(?<=\bdile a )|(?<=\bpreg[uú]ntale a ))(?:close|clouds|claus|clot)\b|\b(?:close|claus)(?=\s+code\b)", re.I)
# al inicio de la orden Whisper a veces oye "abro" / "abra" por "abre" y "vea" por "ve a"
_INICIO_MAL = [(re.compile(r"^(?:abro|abra)\b", re.I), "abre"), (re.compile(r"^vea\s+(?=(?:mi|la|a)\b)", re.I), "ve a "),
               # Whisper a veces oye "corrigir", "corregir" o "corrije"
               (re.compile(r"^(?:corrigir|corregir|corrije|correje|corrigue|corrijas|corrijan)\b", re.I), "corrige"),
               (re.compile(r"^(?:corr[ií]jeme|corr[ií]gueme)\b", re.I), "corrígeme"),
               # Whisper oye «buscan» por «busca» y pega el verbo con la página («abrecosco.com»): ya no son
               # «No te entendí»
               (re.compile(r"^(?:buscan|buscar|buscame|búscame)\b", re.I), "busca"),
               (re.compile(r"^(abre|abrir|busca|entra\s+a|ve\s+a)(?=[a-z0-9-]{2,}\.(?:com|mx|net|org|io|app|ai|es)\b)", re.I), r"\1 "),
               (re.compile(r"^abre(?=[a-z]{3,}\b)(?!n\b)", re.I), "abre ")]


_VOS = re.compile(r"\b(mensaje|nota|audio)\s+de\s+(?:vos|boz|bos)\b", re.I)


# "dile a Rodrigo que es un pendejo" -> el mensaje es "Eres un pendejo" (no "es un pendejo"). Solo los casos que
# no se prestan a confusión: "es mañana", "está bien" o "va a llover" se quedan como los dijiste.
_A_TU = [
    (r"^es\s+(?=(?:un|una|muy|bien|tan|mi|mis|lo\s+m[aá]ximo|el\s+mejor|la\s+mejor)\b)", "eres "),
    (r"^tiene\s+", "tienes "), (r"^puede\s+(?!que\b)", "puedes "), (r"^debe\s+", "debes "),
    (r"^quiere\s+", "quieres "), (r"^necesita\s+", "necesitas "), (r"^anda\s+", "andas "),
    (r"^le\s+(?=\w+o\b)", "te "),                   # "le llamo al rato" -> "te llamo al rato"
]


def a_tu(texto, persona=True):
    """El recado como se lo dirías a él: sin el "que" del principio y, si es claro, en segunda persona.
    persona=False (correos, que suelen ir de usted): solo quita el "que"."""
    t = re.sub(r"^\s*(?:que|diciendo|dici[eé]ndole)\s+", "", (texto or "").strip(), flags=re.I)
    for patron, bien in (_A_TU if persona else []):
        nuevo = re.sub(patron, bien, t, count=1, flags=re.I)
        if nuevo != t:
            t = nuevo
            break
    return t[:1].upper() + t[1:] if t else t


# ---------------------------------------------------------------- ¿es una orden o ruido?
# Lo que el micro levanta de una plática o la tele ("ahora, what's up?", "soy tu papá", "con un balbot") se iba
# a Claude y gastaba de tu plan. Antes de mandarlo, Ónix revisa que suene a pedirle algo.
_PALABRAS_ORDEN = set("""
que qué como cómo cual cuál cuales cuáles cuando cuándo donde dónde porque quien quién quienes cuanto cuánto
cuanta cuánta cuantos cuántos cuantas cuántas abre abreme ábreme abrir cierra cierrame ciérrame cerrar pon ponme
ponle poner quita quitame quítame quitar busca buscame búscame buscar dime dile digale díselo decir manda mandale
mándale mandame mándame mandar envia envía enviale envíale enviar escribe escribele escríbele escribeme
escríbeme escribir explica explicame explícame explicar resume resumeme resúmeme resumir haz hazme hacer crea
creame créame crear ayuda ayudame ayúdame necesito quiero quieres puedes podrias podrías sabes conoces recuerdame
recuérdame recuerda acuerdate acuérdate apaga apagar prende prender enciende sube subele súbele baja bajale
bájale cambia cambiar muestra muestrame muéstrame enseña enseñame enséñame lee leeme léeme leer traduce
traduceme tradúceme traducir copia copiame cópiame copiar pega pegame pégame pegar borra borrar guarda guardar
descarga descargar revisa revisame revísame checa checame chécame compara investiga calcula cuenta cuentame
cuéntame organiza ordena mueve renombra instala actualiza reinicia toma graba grabame llama llamale llámale
contesta contestale contéstale responde respondele respóndele reproduce reproducir juega deten detén para parale
sigue continua continúa dale ve vete regresa vuelve corre ejecuta genera redacta prepara planea agenda agendame
agéndame programa avisame avísame despiertame despiértame tengo tienes hay es esta está son estan están fue
vamos mira mirame ponlo hazlo dimelo dímelo mandalo mándalo abrelo ábrelo ciérralo cierralo pasame pásame
pasale pásale corrige corrigeme corrígeme mejora arregla arreglame arréglame suspende bloquea minimiza maximiza
silencia activa desactiva conecta desconecta limpia vacia vacía inicia empieza termina cancela olvida apunta
dicta dictame díctame corregir corrigir corrije ortografia ortografía acentos comas puntuacion puntuación
gaste gasté pague pagué compre compré gastos horas modo pomodoro estudio grabar grabes recorta saca sácame""".split())


def parece_orden(texto):
    """¿Suena a que le estás pidiendo algo? (una pregunta, un verbo de orden o una frase larga)."""
    t = (texto or "").strip()
    if not t:
        return False
    if "?" in t or "¿" in t:
        return True
    palabras = re.findall(r"[\wáéíóúüñ]+", t.lower())
    if len(palabras) >= 7:
        return True
    if len(palabras) <= 3 and all(p in _SOLO_RELLENO or p not in _PALABRAS_ORDEN for p in palabras):
        return False                       # "que la es", "como es": a medias, no vale la pena mandarlo a Claude
    return any(p in _PALABRAS_ORDEN for p in palabras)


# Lo que se oye sin decir «Ónix» (mientras siguen platicando): solo cuenta si de verdad va para Ónix. Una plática
# de fondo o un video suelen ser frases largas que no empiezan pidiendo nada ni preguntando.
_NO_IMPERATIVO = set("""que qué como cómo cual cuál cuales cuáles cuando cuándo donde dónde porque quien quién quienes
cuanto cuánto cuanta cuánta cuantos cuántos cuantas cuántas tengo tienes hay es esta está son estan están fue
necesito quiero quieres puedes podrias podrías sabes conoces""".split())
_ARRANQUE = re.compile(r"^(?:y|oye|oyes|ahora|ah|bueno|entonces|porfa|por\s+favor|va|ok|ándale|andale)[\s,]+", re.I)
_PREGUNTA_INICIO = re.compile(
    r"^(?:qu[eé]|c[oó]mo|cu[aá]ndo|d[oó]nde|cu[aá]nt[oa]s?|qui[eé]n(?:es)?|por\s*qu[eé]|cu[aá]l(?:es)?|"
    r"me\s+(?:dices|puedes|ayudas|pasas|mandas|recuerdas)|puedes|podr[ií]as|sabes|tienes|hay|"
    r"(?:quiero|necesito|quisiera|ocupo)\s+que|ay[uú]dame)\b", re.I)
_CONFIRMA = re.compile(r"^(?:s[ií]|no|va|ok|okay|dale|claro|perfecto|listo|ese|esa|el\s+\w+|la\s+\w+|"
                       r"primer[oa]?|segund[oa]|tercer[oa]?|\d+|hazlo|m[aá]ndalo|cancela|para|ya)\b", re.I)


def dirigido_a_onix(texto):
    """¿Le están hablando a Ónix? (sin haber dicho su nombre): pregunta, orden al principio o confirmación corta."""
    t = (texto or "").strip()
    if not t:
        return False
    if "?" in t or "¿" in t or re.search(r"\b[oó]nix\b", t, re.I):
        return True
    t = _ARRANQUE.sub("", t.lower()).strip()
    palabras = re.findall(r"[\wáéíóúüñ]+", t)
    if not palabras:
        return False
    if _PREGUNTA_INICIO.match(t):
        return True
    if len(palabras) <= 5 and _CONFIRMA.match(t):
        return True
    primeras = palabras[:2] if palabras[0] in _ANTES_DE_ORDEN else palabras[:1]
    for p in primeras:
        if p in _PALABRAS_ORDEN and p not in _NO_IMPERATIVO:
            return True
        if _IMPERATIVO_CON_PRONOMBRE.match(p) or p in _IMPERATIVOS_EXTRA:      # «mándamelo», «apágala», «trae»
            return True
    return False


_ANTES_DE_ORDEN = {"también", "tambien", "luego", "mejor", "nomás", "nomas", "solo", "sólo", "porfa", "ya"}
_IMPERATIVO_CON_PRONOMBRE = re.compile(r"^\w*[áéíóú]\w*(?:me|te|lo|la|los|las|le|les|nos|melo|mela|selo|sela|telo|tela)$")
_IMPERATIVOS_EXTRA = {"trae", "pasa", "mira", "avisa", "agrega", "anota", "apunta", "marca", "pausa", "silencia",
                      "suspende", "bloquea", "activa", "desactiva", "quítale", "ponle", "súbele", "bájale"}


_SOLO_RELLENO = set("que qué como cómo cual cuál cuando cuándo donde dónde quien quién es esta está son hay fue "
                    "tengo tienes estan están vamos".split())


def corregir_oido(texto):
    texto = _CLAUDE_MAL.sub("Claude", texto or "")
    texto = _VOS.sub(lambda m: f"{m.group(1)} de voz", texto)
    texto = _CLOSE.sub("Claude", texto)
    for patron, bien in _INICIO_MAL:
        texto = patron.sub(bien, texto)
    return texto


def sin_muletillas(texto):
    t = texto.strip(" ,.¡!¿?")
    for _ in range(3):
        nuevo = _MULETILLAS.sub("", t, count=1).strip(" ,.")
        if nuevo == t or len(nuevo) < 3:
            break
        t = nuevo
    return t


def whatsapp_a_contacto(texto):
    """"Mándale a Rodrigo hola", "dile a mi mamá que ya voy": solo si el nombre es de tus contactos (para no
    confundirlo con "dile a Claude que...")."""
    m = re.match(rf"^(?:m{A_}ndale|manda(?:le)?|env{I_}ale|escr{I_}bele|dile|d{I_}gale|av{I_}sale)\s+(?:un\s+)?(?:mensaje\s+|whats\s+|wasap\s+|whatsapp\s+)?a\s+(?P<resto>.+)$",
                 texto.strip(" ¡!¿?."), flags=re.I)
    if not m:
        return None
    resto = m.group("resto")
    contactos = A.cargar_json("contactos.json", {})
    nombres = sorted(contactos, key=len, reverse=True)
    r_norm = A.normal(resto)
    for nombre in nombres:
        n = A.normal(nombre)
        for pref in ("", "mi ", "a "):
            clave = pref + n
            if r_norm == clave or r_norm.startswith(clave + " "):
                # recorta en el texto original la misma cantidad de palabras
                palabras = resto.split()
                cuerpo = " ".join(palabras[len(clave.split()):])
                cuerpo = re.sub(rf"^(?:que|diciendo|dici{E_}ndole|y\s+dile(?:\s+que)?|,)\s*", "", cuerpo, flags=re.I).strip()
                if not cuerpo:
                    return None
                return {"tipo": "whatsapp_mensaje", "contacto": nombre, "texto": a_tu(cuerpo)}
    return None


# ---------------------------------------------------------------- frases aprendidas
# Cuando el cerebro resuelve una orden corta con UNA sola acción simple, Ónix guarda tu frase: la próxima vez la
# hace al instante, sin Claude. Viven en ~/.onix/aprendidas.json (bórralo para que olvide).
from pathlib import Path as _Path

APRENDIDAS = _Path.home() / ".onix" / "aprendidas.json"
_aprendidas = {"mtime": None, "datos": {}}
# herramienta del cerebro -> acción rápida equivalente
_TRADUCCION = {
    "abrir_app": lambda a: {"tipo": "abrir_app", "app": a.get("nombre", "")},
    "abrir_url": lambda a: {"tipo": "abrir_url", "url": a.get("url", "")},
    "youtube_reproducir": lambda a: {"tipo": "youtube_reproducir", "q": a.get("busqueda", ""), "reciente": bool(a.get("reciente"))},
    "youtube_buscar": lambda a: {"tipo": "youtube_buscar", "q": a.get("busqueda", "")},
    "spotify_reproducir": lambda a: {"tipo": "spotify_reproducir", "q": a.get("busqueda", "")},
    "spotify_control": lambda a: {"tipo": "spotify", "accion": a.get("accion", ""), "q": a.get("busqueda", "")},
    "medios": lambda a: {"tipo": "medios", "accion": a.get("accion", "pausa")},
    "brillo": lambda a: {"tipo": "brillo", "accion": a.get("accion", "subir"), "cantidad": a.get("cantidad")},
    "no_molestar": lambda a: {"tipo": "no_molestar", "activar": bool(a.get("activar", True))},
    "salida_audio": lambda a: {"tipo": "audio_salida", "que": a.get("que", "")},
    "minimizar_ventanas": lambda a: {"tipo": "ventanas", "restaurar": bool(a.get("restaurar"))},
    "captura_pantalla": lambda a: {"tipo": "captura", "destino": a.get("destino", "auto")},
    "clima": lambda a: {"tipo": "clima", "dia": a.get("dia") or "hoy", "ciudad": a.get("ciudad") or ""},
}


def _clave_frase(texto):
    return " ".join(A.normal(sin_muletillas(texto)).split())


def _leer_aprendidas():
    try:
        mt = APRENDIDAS.stat().st_mtime
    except OSError:
        return {}
    if mt != _aprendidas["mtime"]:
        try:
            _aprendidas["datos"] = json.loads(APRENDIDAS.read_text(encoding="utf-8"))
        except Exception:
            _aprendidas["datos"] = {}
        _aprendidas["mtime"] = mt
    return _aprendidas["datos"]


def aprendidas_buscar(texto):
    d = _leer_aprendidas().get(_clave_frase(texto))
    if not d or d.get("herramienta") not in _TRADUCCION:
        return None
    return {**_TRADUCCION[d["herramienta"]](d.get("args") or {}), "aprendida": True}


def aprender(texto, herramienta, args):
    """El cerebro resolvió `texto` con una sola herramienta simple: guárdalo para la próxima."""
    if herramienta not in _TRADUCCION or len(texto.split()) > 10:
        return False
    if herramienta == "volumen":
        return False
    datos = dict(_leer_aprendidas())
    datos[_clave_frase(texto)] = {"herramienta": herramienta, "args": args, "frase": texto}
    if len(datos) > 300:
        datos = dict(list(datos.items())[-300:])
    APRENDIDAS.parent.mkdir(parents=True, exist_ok=True)
    APRENDIDAS.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def olvidar_aprendida(texto):
    datos = dict(_leer_aprendidas())
    if datos.pop(_clave_frase(texto), None) is not None:
        APRENDIDAS.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        return True
    return False


def entender(texto, cfg, hubo_pendiente=False):
    """Regresa (acciones, respuesta)."""
    if hubo_pendiente and A.normal(texto) in AFIRMACIONES:
        return [{"tipo": "confirmar_agente"}], None
    acciones, respuesta = _rapido_o_none(texto)
    if acciones:
        return acciones, respuesta
    return con_claude(texto, cfg)


def _rapido_o_none(texto):
    # órdenes que traen "y" adentro pero son una sola cosa
    m = re.match(r"^(?:abre|[aá]breme)\s+(youtube|spotify)\s+y\s+(busca|pon(?:me)?)\s+(?:a\s+)?(.+)$", texto, flags=re.I)
    if m:
        app, verbo, q = m.group(1).lower(), m.group(2).lower(), m.group(3)
        if app == "spotify":
            return [{"tipo": "abrir_url", "url": "spotify:search:" + urllib.parse.quote(q)}], f"Te busqué {q} en Spotify"
        if verbo == "busca":
            return [{"tipo": "youtube_buscar", "q": q}], None
        return [{"tipo": "youtube_reproducir", "q": q}], None
    # "abre spotify y pon X" -> dos órdenes rápidas
    partes = re.split(r"\s+y\s+(?:luego\s+|despu[eé]s\s+)?(?=(?:abre|pon|busca|m[aá]ndale|llama|escribe)\b)", texto, flags=re.I)
    todas = []
    for parte in partes:
        r = rapido(parte)
        if r is None:
            todas = None
            break
        todas += r
    if todas:
        if AL_CEL.search(texto):                      # "... a mi teléfono": todo lo que se pueda mandar, a la app
            for acc in todas:
                if acc.get("tipo") in ("captura", "mandar_archivo"):
                    acc["destino"] = "cel"
        return todas, None
    return None, None
