"""Ónix como conector de Claude (MCP): que desde claude.ai, Claude de escritorio o Claude Code puedas usar a tu
asistente: tus grabaciones, tu día, tus recordatorios y cualquier orden.

Habla JSON-RPC de MCP (protocolo 2025-06-18, transporte Streamable HTTP contestando con JSON normal). No sabe de
HTTP ni de dónde vive: recibe un mensaje y regresa la respuesta, y lo de verdad lo hace un "backend":

    backend.orden(texto) -> str                 lo mismo que escribirle en la app (pasa por sus permisos)
    backend.lista(materia) -> [grabación]
    backend.buscar(q) -> [resultado]
    backend.grabacion(gid) -> dict | None
    backend.preguntar(pregunta) -> {"respuesta", "fuentes"}

En la nube lo usa nube/servidor.py (/mcp/<clave> para claude.ai y /api/mcp para tu PC); en tu PC lo usa
onix_mcp.py (por stdio, para Claude de escritorio y Claude Code), que se lo pasa a tu nube.
Lo delicado (mandar mensajes a tu nombre, dinero, borrar) sigue pidiéndote permiso igual que siempre.
"""
import json
import logging

log = logging.getLogger("onix")
PROTOCOLO = "2025-06-18"
_MAX = 60_000                       # lo más que regresa una herramienta (las transcripciones largas se cortan)

HERRAMIENTAS = [
    {"name": "pedir_a_onix",
     "description": "Dale una orden o hazle una pregunta al asistente personal del usuario (Ónix), igual que si le "
                    "escribiera en su app: recordatorios y alarmas («recuérdame mañana a las 9...»), mandar algo a su "
                    "celular (su app de Ónix), WhatsApp a sus contactos, su correo y su agenda, el clima, sus rutinas, su "
                    "Pin y, si su PC está prendida, cosas en su PC. Lo delicado le pide permiso al usuario en su cel. "
                    "Escribe la orden en español, completa y en primera persona como la diría el usuario.",
     "inputSchema": {"type": "object", "properties": {"texto": {"type": "string", "description": "La orden o pregunta"}},
                     "required": ["texto"]}},
    {"name": "resumen_del_dia",
     "description": "El día del usuario: clima, agenda, correos sin leer, entregas, pendientes y fechas que se "
                    "dijeron en sus clases o juntas.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "grabaciones_lista",
     "description": "Las clases, juntas y notas de voz que el usuario ha grabado (las más nuevas primero), con su id, "
                    "título, materia, fecha y duración. Úsala para encontrar el id de una grabación.",
     "inputSchema": {"type": "object", "properties": {
         "materia": {"type": "string", "description": "Opcional: solo las de esa materia"},
         "cuantas": {"type": "integer", "description": "Cuántas (por defecto 20, máximo 100)"}}}},
    {"name": "grabaciones_buscar",
     "description": "Busca palabras o un tema en todo lo que se dijo en las grabaciones del usuario. Regresa los "
                    "pedazos con la grabación y el minuto.",
     "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
    {"name": "grabaciones_preguntar",
     "description": "Contesta una pregunta sobre las clases y juntas grabadas del usuario («¿qué entra en el "
                    "examen?», «¿qué quedamos con el cliente?»), citando de qué grabación sale cada dato.",
     "inputSchema": {"type": "object", "properties": {"pregunta": {"type": "string"}}, "required": ["pregunta"]}},
    {"name": "grabacion_ver",
     "description": "Los apuntes de una grabación por su id: resumen, puntos clave, pendientes y fechas; con "
                    "que=transcripcion, lo que se dijo con el minuto y quién lo dijo.",
     "inputSchema": {"type": "object", "properties": {
         "id": {"type": "string"},
         "que": {"type": "string", "enum": ["apuntes", "transcripcion"], "description": "Por defecto apuntes"}},
         "required": ["id"]}},
]


def _mmss(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _texto(t, error=False):
    t = str(t or "").strip() or "(sin respuesta)"
    if len(t) > _MAX:
        t = t[:_MAX] + "\n\n[...cortado: es muy largo]"
    return {"content": [{"type": "text", "text": t}], "isError": bool(error)}


def _apuntes(d):
    datos = d.get("datos") or {}
    partes = [f"# {d.get('titulo') or 'Grabación'}", f"id: {d.get('id')} · materia: {d.get('materia') or '—'} · "
              f"duración: {_mmss(d.get('duracion'))}"]
    if datos.get("resumen"):
        partes.append("## Resumen\n" + str(datos["resumen"]))
    if datos.get("puntos"):
        partes.append("## Puntos clave\n" + "\n".join(f"- {p.get('tema', '')}: {p.get('detalle', '')}"
                                                       for p in datos["puntos"] if isinstance(p, dict)))
    for s in datos.get("secciones") or []:
        if isinstance(s, dict) and s.get("renglones"):
            partes.append(f"## {s.get('titulo', '')}\n" + "\n".join(f"- {r.get('texto', '')}" for r in s["renglones"]
                                                                     if isinstance(r, dict)))
    if datos.get("pendientes"):
        partes.append("## Pendientes\n" + "\n".join(f"- {p.get('que', '')}" + (f" ({p['cuando']})" if p.get("cuando") else "")
                                                    for p in datos["pendientes"] if isinstance(p, dict)))
    if datos.get("fechas"):
        partes.append("## Fechas que se dijeron\n" + "\n".join(f"- {f.get('que', '')}: {f.get('cuando', '')}"
                                                              for f in datos["fechas"] if isinstance(f, dict)))
    return "\n\n".join(partes)


def _transcripcion(d):
    renglones = [f"[{_mmss(s.get('inicio'))}] {s.get('hablante') + ': ' if s.get('hablante') else ''}{s.get('texto', '')}"
                 for s in d.get("segmentos") or [] if isinstance(s, dict)]
    return f"# {d.get('titulo') or 'Grabación'} (transcripción)\n\n" + "\n".join(renglones)


def llamar(backend, nombre, args):
    args = args if isinstance(args, dict) else {}
    try:
        if nombre == "pedir_a_onix":
            t = str(args.get("texto") or "").strip()
            return _texto(backend.orden(t)) if t else _texto("Falta el texto de la orden", True)
        if nombre == "resumen_del_dia":
            return _texto(backend.orden("dame el resumen del día"))
        if nombre == "grabaciones_lista":
            n = max(1, min(100, int(args.get("cuantas") or 20)))
            filas = backend.lista(str(args.get("materia") or ""))[:n]
            if not filas:
                return _texto("No hay grabaciones todavía")
            from datetime import datetime
            return _texto("\n".join(
                f"- {f.get('id')} · {f.get('titulo') or 'Sin título'} · {f.get('materia') or '—'} · "
                f"{datetime.fromtimestamp(f['inicio']).strftime('%Y-%m-%d %H:%M') if f.get('inicio') else ''} · "
                f"{_mmss(f.get('duracion'))}" for f in filas))
        if nombre == "grabaciones_buscar":
            q = str(args.get("q") or "").strip()
            if not q:
                return _texto("Falta qué buscar", True)
            rs = backend.buscar(q)[:30]
            if not rs:
                return _texto(f"No encontré «{q}» en las grabaciones")
            return _texto("\n".join(f"- {r.get('titulo', '')} (id {r.get('grabacion', '')}, {_mmss(r.get('inicio'))}): "
                                    f"{r.get('texto', '')}" for r in rs))
        if nombre == "grabaciones_preguntar":
            p = str(args.get("pregunta") or "").strip()
            if not p:
                return _texto("Falta la pregunta", True)
            r = backend.preguntar(p) or {}
            fuentes = r.get("fuentes") or []
            pie = "\n\nFuentes:\n" + "\n".join(f"[{i + 1}] {f.get('titulo', '')} ({_mmss(f.get('inicio'))})"
                                               for i, f in enumerate(fuentes) if isinstance(f, dict)) if fuentes else ""
            return _texto((r.get("respuesta") or "") + pie)
        if nombre == "grabacion_ver":
            d = backend.grabacion(str(args.get("id") or ""))
            if not d:
                return _texto("No encontré esa grabación; usa grabaciones_lista para ver los id", True)
            return _texto(_transcripcion(d) if args.get("que") == "transcripcion" else _apuntes(d))
        return _texto(f"No conozco la herramienta {nombre}", True)
    except Exception as e:
        log.warning("MCP %s: %s", nombre, e)
        return _texto(f"No se pudo: {e.__class__.__name__}. Puede que tu asistente esté reiniciándose; intenta otra vez.", True)


def manejar(mensaje, backend, nombre_asistente="Ónix"):
    """Un mensaje JSON-RPC (dict o lista). Regresa la respuesta (dict/lista) o None si era una notificación."""
    if isinstance(mensaje, list):
        r = [x for x in (manejar(m, backend, nombre_asistente) for m in mensaje) if x is not None]
        return r or None
    if not isinstance(mensaje, dict) or mensaje.get("jsonrpc") != "2.0" or "method" not in mensaje:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Petición inválida"}}
    mid, metodo, p = mensaje.get("id"), mensaje["method"], mensaje.get("params") or {}
    p = p if isinstance(p, dict) else {}
    if "id" not in mensaje:                     # notificación (notifications/initialized, cancelled...): sin respuesta
        return None

    def ok(resultado):
        return {"jsonrpc": "2.0", "id": mid, "result": resultado}
    if metodo == "initialize":
        pedido = str(p.get("protocolVersion") or PROTOCOLO)
        return ok({"protocolVersion": pedido if pedido in ("2025-06-18", "2025-03-26", "2024-11-05") else PROTOCOLO,
                   "capabilities": {"tools": {"listChanged": False}},
                   "serverInfo": {"name": "onix", "title": nombre_asistente, "version": "1.0.0"},
                   "instructions": f"{nombre_asistente} es el asistente personal del usuario: tiene sus grabaciones de "
                                   "clases y juntas, su día, sus recordatorios y sus avisos al celular."})
    if metodo == "ping":
        return ok({})
    if metodo == "tools/list":
        return ok({"tools": HERRAMIENTAS})
    if metodo == "tools/call":
        return ok(llamar(backend, str(p.get("name") or ""), p.get("arguments") or {}))
    if metodo in ("resources/list", "prompts/list"):
        return ok({metodo.split("/")[0]: []})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"No existe {metodo}"}}


if __name__ == "__main__":
    class Falso:
        def orden(self, t): return f"Hecho: {t}"
        def lista(self, m): return [{"id": "a1", "titulo": "Cálculo", "materia": "Cálculo", "inicio": 1760000000, "duracion": 3000}]
        def buscar(self, q): return [{"grabacion": "a1", "titulo": "Cálculo", "inicio": 65, "texto": "examen el viernes"}]
        def grabacion(self, g): return {"id": g, "titulo": "Cálculo", "datos": {"resumen": "Integrales", "pendientes": [{"que": "ejercicios", "cuando": "lunes"}]},
                                        "segmentos": [{"inicio": 3, "hablante": "Profe", "texto": "Hoy vemos integrales"}]} if g == "a1" else None
        def preguntar(self, q): return {"respuesta": "El viernes [1]", "fuentes": [{"titulo": "Cálculo", "inicio": 65}]}
    f = Falso()
    assert manejar({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, f)["result"]["serverInfo"]["name"] == "onix"
    assert manejar({"jsonrpc": "2.0", "method": "notifications/initialized"}, f) is None
    assert len(manejar({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, f)["result"]["tools"]) == len(HERRAMIENTAS)
    for n, a in [("pedir_a_onix", {"texto": "hola"}), ("grabaciones_lista", {}), ("grabaciones_buscar", {"q": "examen"}),
                 ("grabaciones_preguntar", {"pregunta": "cuándo"}), ("grabacion_ver", {"id": "a1"}),
                 ("grabacion_ver", {"id": "a1", "que": "transcripcion"}), ("grabacion_ver", {"id": "zz"})]:
        r = manejar({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": n, "arguments": a}}, f)["result"]
        print(n, "→", r["content"][0]["text"].replace("\n", " | ")[:110], "(error)" if r["isError"] else "")
    print("ok")
