"""La biblioteca de tus grabaciones (Escritorio\\Ónix\\Clases y juntas).

Tus carpetas son la fuente: cada grabación es una carpeta con Audio, Transcripción.txt, segmentos.json y
datos.json. Aquí solo hay un índice (~/.onix/biblioteca.db, SQLite con búsqueda de texto FTS5) que se puede
borrar y se vuelve a armar solo. Nada sale de tu PC: buscar es local y gratis. Solo "Responder con IA" y
"Volver a hacer las notas" usan Claude, y solo cuando tú los tocas.
"""
import json
import logging
import re
import shutil
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from . import perfil as PF

log = logging.getLogger("onix")
DB = Path.home() / ".onix" / "biblioteca.db"
_candado = threading.RLock()
_AUDIOS = (".ogg", ".m4a", ".wav", ".mp3", ".opus")


def carpeta_raiz():
    from . import acciones as A
    return A.carpeta_onix("Clases y juntas")


# ------------------------------------------------------------------ índice
def _con():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB), check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript("""
        CREATE TABLE IF NOT EXISTS grabaciones (
            id TEXT PRIMARY KEY, carpeta TEXT UNIQUE, titulo TEXT, materia TEXT, tipo TEXT, plantilla TEXT,
            inicio REAL, duracion REAL, audio TEXT, resumen TEXT, origen TEXT, firma TEXT, favorita INTEGER DEFAULT 0);
        CREATE VIRTUAL TABLE IF NOT EXISTS frases USING fts5(
            texto, grabacion UNINDEXED, inicio UNINDEXED, hablante UNINDEXED, tokenize='unicode61 remove_diacritics 2');
        CREATE VIRTUAL TABLE IF NOT EXISTS notas_fts USING fts5(
            texto, grabacion UNINDEXED, tipo UNINDEXED, en UNINDEXED, tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE IF NOT EXISTS hablantes (grabacion TEXT, etiqueta TEXT, nombre TEXT, PRIMARY KEY (grabacion, etiqueta));
    """)
    return c


def _id(carpeta):
    import hashlib
    return hashlib.sha1(str(Path(carpeta).name).encode("utf-8")).hexdigest()[:10]


def _firma(carpeta):
    partes = []
    for n in ("datos.json", "segmentos.json", "Transcripción.txt"):
        p = Path(carpeta) / n
        if p.exists():
            st = p.stat()
            partes.append(f"{n}:{int(st.st_mtime)}:{st.st_size}")
    return "|".join(partes)


def _leer_json(p, defecto):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def segmentos_de(carpeta):
    """Las frases con su tiempo. Si es una grabación vieja (sin segmentos.json), las saca de Transcripción.txt."""
    carpeta = Path(carpeta)
    segs = _leer_json(carpeta / "segmentos.json", None)
    if isinstance(segs, list):
        return segs
    salida = []
    tr = carpeta / "Transcripción.txt"
    if not tr.exists():
        return salida
    for linea in tr.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\[(?:(\d+):)?(\d+):(\d{2})\]\s*(?:(Tú|Llamada|[A-ZÁÉÍÓÚÑ][\wáéíóúñ ]{0,20}):\s)?(.*)$", linea)
        if m and m.group(5).strip():
            t = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            salida.append({"inicio": t, "fin": t, "texto": m.group(5).strip(), **({"hablante": m.group(4)} if m.group(4) else {})})
    for a, b in zip(salida, salida[1:]):
        a["fin"] = b["inicio"]
    if salida:
        salida[-1]["fin"] = salida[-1]["inicio"] + 10
    return salida


def _audio_de(carpeta):
    for p in sorted(Path(carpeta).iterdir()):
        if p.suffix.lower() in _AUDIOS and p.stem.lower().startswith("audio"):
            return p.name
    for p in sorted(Path(carpeta).iterdir()):
        if p.suffix.lower() in _AUDIOS:
            return p.name
    return ""


def indexar(carpeta, con=None):
    """Mete (o actualiza) una grabación en el índice."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        return None
    datos = _leer_json(carpeta / "datos.json", {})
    segs = segmentos_de(carpeta)
    if not datos and not segs:
        return None
    if datos.get("audio_borrado"):                    # lo borraste desde la app: también se va de este lado
        for f in carpeta.glob("Audio.*"):
            try:
                f.unlink()
                log.info("Borré el audio de %s (lo pediste desde la app)", carpeta.name)
            except OSError as e:
                log.warning("No pude borrar el audio de %s: %s", carpeta.name, e)
    gid = _id(carpeta)
    m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2})\.(\d{2}) - (.+)", carpeta.name)
    inicio = datos.get("inicio") or (datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}", "%Y-%m-%d %H:%M").timestamp()
                                     if m else carpeta.stat().st_mtime)
    duracion = datos.get("duracion") or (segs[-1]["fin"] if segs else 0)
    propio = con is None
    con = con or _con()
    with _candado:
        anterior = con.execute("SELECT favorita, titulo, materia FROM grabaciones WHERE id=?", (gid,)).fetchone()
        con.execute("DELETE FROM grabaciones WHERE id=?", (gid,))
        con.execute("DELETE FROM frases WHERE grabacion=?", (gid,))
        con.execute("DELETE FROM notas_fts WHERE grabacion=?", (gid,))
        con.execute("INSERT INTO grabaciones VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            gid, str(carpeta), datos.get("titulo_editado") or datos.get("titulo") or (m.group(4) if m else carpeta.name),
            datos.get("materia") or "", datos.get("tipo") or "", datos.get("plantilla") or "", float(inicio),
            float(duracion), datos.get("audio") or _audio_de(carpeta), (datos.get("resumen") or "")[:600],
            datos.get("origen") or "pc", _firma(carpeta), anterior["favorita"] if anterior else 0))
        con.executemany("INSERT INTO frases VALUES (?,?,?,?)",
                        [(s["texto"], gid, float(s["inicio"]), s.get("hablante") or "") for s in segs])
        notas = [(datos.get("resumen") or "", "resumen", None)]
        notas += [(f"{p.get('tema')}: {p.get('detalle')}", "punto", p.get("en")) for p in datos.get("puntos") or []]
        notas += [(p.get("que", ""), "pendiente", None) for p in datos.get("pendientes") or []]
        notas += [(f"{t.get('frente')} {t.get('reverso')}", "tarjeta", None) for t in datos.get("tarjetas") or []]
        con.executemany("INSERT INTO notas_fts VALUES (?,?,?,?)", [(t, gid, k, e) for t, k, e in notas if t.strip()])
        con.commit()
    if propio:
        con.close()
    return gid


def sincronizar():
    """Revisa la carpeta: indexa lo nuevo o cambiado y quita del índice lo que ya no existe."""
    raiz = carpeta_raiz()
    con = _con()
    try:
        conocidas = {r["carpeta"]: r["firma"] for r in con.execute("SELECT carpeta, firma FROM grabaciones")}
        presentes = set()
        for d in raiz.iterdir():
            if not d.is_dir() or d.name.startswith(("_", ".")):
                continue
            presentes.add(str(d))
            if conocidas.get(str(d)) != _firma(d):
                try:
                    indexar(d, con)
                except Exception as e:
                    log.warning("Biblioteca, %s: %s", d.name, e)
        for c in set(conocidas) - presentes:
            gid = _id(c)
            with _candado:
                con.execute("DELETE FROM grabaciones WHERE id=?", (gid,))
                con.execute("DELETE FROM frases WHERE grabacion=?", (gid,))
                con.execute("DELETE FROM notas_fts WHERE grabacion=?", (gid,))
                con.commit()
    finally:
        con.close()


# ------------------------------------------------------------------ consultar
def lista(materia="", texto=""):
    con = _con()
    try:
        filas = [dict(r) for r in con.execute("SELECT * FROM grabaciones ORDER BY inicio DESC")]
    finally:
        con.close()
    if materia:
        filas = [f for f in filas if (f["materia"] or "") == materia]
    for f in filas:
        f.pop("firma", None)
    return filas


def materias():
    con = _con()
    try:
        return [r[0] for r in con.execute(
            "SELECT materia, COUNT(*) n FROM grabaciones WHERE materia != '' GROUP BY materia ORDER BY MAX(inicio) DESC")]
    finally:
        con.close()


def _fila(gid):
    con = _con()
    try:
        r = con.execute("SELECT * FROM grabaciones WHERE id=?", (gid,)).fetchone()
        nombres = {x["etiqueta"]: x["nombre"] for x in con.execute("SELECT * FROM hablantes WHERE grabacion=?", (gid,))}
    finally:
        con.close()
    return (dict(r), nombres) if r else (None, {})


def detalle(gid):
    f, nombres = _fila(gid)
    if not f:
        return None
    carpeta = Path(f["carpeta"])
    datos = _leer_json(carpeta / "datos.json", {})
    segs = segmentos_de(carpeta)
    for s in segs:
        if s.get("hablante") in nombres:
            s["hablante"] = nombres[s["hablante"]]
    f.pop("firma", None)
    try:                                               # «el viernes 17» que cae en sábado: también en las ya hechas
        from . import notas as NT
        fechas = [x for x in datos.get("fechas") or [] if isinstance(x, dict)]
        anio = next((int(x["fecha"][:4]) for x in fechas if str(x.get("fecha") or "")[:4].isdigit()), None) \
            or datetime.fromtimestamp(f["inicio"] or time.time()).year
        for x in fechas:
            x.setdefault("aviso", NT.dia_no_cuadra(x.get("cuando"), x.get("fecha") or "", anio) or None)
        for x in datos.get("pendientes") or []:
            if isinstance(x, dict):
                x.setdefault("aviso", NT.dia_no_cuadra(x.get("cuando"), "", anio) or None)
    except Exception as e:
        log.debug("aviso de fechas: %s", e)
    versiones = [{"i": i, "plantilla": v.get("plantilla", ""), "nombre": v.get("plantilla_nombre") or v.get("plantilla", ""),
                  "cuando": v.get("cuando", 0), "vista": _vista(v)}
                 for i, v in enumerate(_leer_json(carpeta / "versiones.json", []))]
    original = None
    if (carpeta / "segmentos_whisper.json").exists():    # como la oyó Whisper, para «Ver original»
        original = _leer_json(carpeta / "segmentos_whisper.json", None)
        for s in original or []:
            if s.get("hablante") in nombres:
                s["hablante"] = nombres[s["hablante"]]
    return {**f, "datos": datos, "segmentos": segs, "hablantes": nombres, "versiones": versiones, "vista": _vista(datos),
            "hay_word": (carpeta / "Resumen.docx").exists(), "segmentos_whisper": original}


def _consulta_fts(texto):
    """Lo que escribiste, en una consulta FTS5 segura: cada palabra como prefijo, todas deben aparecer."""
    palabras = [w for w in re.findall(r"[\wáéíóúüñ]+", (texto or "").lower()) if len(w) > 1][:8]
    vacias = {"el", "la", "los", "las", "de", "del", "que", "en", "un", "una", "y", "o", "a", "es", "se", "por",
              "con", "para", "lo", "al", "como", "qué", "cómo", "cuál", "dijo", "profe", "clase"}
    palabras = [w for w in palabras if w not in vacias] or palabras
    return " ".join(f'"{w}"*' for w in palabras)


def buscar(texto, gid=None, limite=40):
    """[{grabacion, titulo, materia, inicio, texto, tipo}] de frases y notas que tienen esas palabras (BM25)."""
    q = _consulta_fts(texto)
    if not q:
        return []
    con = _con()
    salida = []
    try:
        filtro = " AND grabacion = ?" if gid else ""
        args = (q, gid) if gid else (q,)
        for r in con.execute(f"SELECT grabacion, inicio, hablante, snippet(frases, 0, '[', ']', '…', 18) s, bm25(frases) b "   # sql-seguro: filtro fijo, limite int()
                             f"FROM frases WHERE frases MATCH ?{filtro} ORDER BY b LIMIT {int(limite)}", args):
            salida.append({"grabacion": r["grabacion"], "inicio": r["inicio"], "texto": r["s"], "tipo": "frase",
                           "hablante": r["hablante"], "puntos": r["b"]})
        for r in con.execute(f"SELECT grabacion, tipo, en, snippet(notas_fts, 0, '[', ']', '…', 18) s, bm25(notas_fts) b "   # sql-seguro: filtro fijo
                             f"FROM notas_fts WHERE notas_fts MATCH ?{filtro} ORDER BY b LIMIT 15", args):
            salida.append({"grabacion": r["grabacion"], "inicio": r["en"], "texto": r["s"], "tipo": r["tipo"],
                           "puntos": r["b"] - 2})        # las notas pesan un poco más: ya son lo importante
        titulos = {x["id"]: x for x in con.execute("SELECT id, titulo, materia, inicio FROM grabaciones")}
    except sqlite3.OperationalError as e:
        log.info("Búsqueda: %s", e)
        return []
    finally:
        con.close()
    salida.sort(key=lambda x: x["puntos"])
    for x in salida:
        g = titulos.get(x["grabacion"]) or {}
        x.update(titulo=g["titulo"] if g else "", materia=g["materia"] if g else "", fecha=g["inicio"] if g else 0)
    return salida[:limite]


def responder(jarvis, pregunta, gid=None, modelo="haiku"):
    """Respuesta corta con citas [n] a los pedazos donde se dijo. Usa Claude UNA vez, solo cuando lo pides."""
    from .notas import mmss
    trozos = buscar(pregunta, gid, 12)
    if not trozos:
        return {"respuesta": "No encontré nada sobre eso en tus grabaciones.", "fuentes": []}
    contexto = "\n".join(f"[{i + 1}] ({t['titulo']}, {mmss(t['inicio'] or 0)}) {t['texto'].replace('[', '').replace(']', '')}"
                         for i, t in enumerate(trozos))
    r = jarvis.redactar(
        f"Pregunta: {pregunta}\n\nLo que se dijo en sus grabaciones:\n{contexto}",
        PF.p("Contestas preguntas de «USUARIO» sobre sus propias clases y juntas usando SOLO los fragmentos que te paso. "
        "Responde en español de México, directo, en 1 a 4 frases, y cita el fragmento con [n] después de cada dato. "
        "Si los fragmentos no alcanzan para responder, dilo en una frase. Nada de listas ni markdown."),
        modelo, timeout=90) or ""
    return {"respuesta": r.strip() or "No pude contestar ahorita, revisa tu conexión.", "fuentes": trozos}


# ------------------------------------------------------------------ editar
def _actualizar_datos(gid, cambios):
    f, _ = _fila(gid)
    if not f:
        return False
    ruta = Path(f["carpeta"]) / "datos.json"
    datos = _leer_json(ruta, {})
    datos.update(cambios)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    indexar(f["carpeta"])
    return True


def renombrar(gid, titulo):
    return _actualizar_datos(gid, {"titulo_editado": titulo.strip()[:90]})


def poner_materia(gid, materia):
    return _actualizar_datos(gid, {"materia": materia.strip()[:60]})


def nombrar_hablante(gid, etiqueta, nombre):
    f, _ = _fila(gid)
    if f and nombre.strip() and etiqueta != "Tú":     # guarda la huella de esa voz para reconocerla en otras grabaciones
        huella = _leer_json(Path(f["carpeta"]) / "voces.json", {}).get(etiqueta)
        if huella:
            try:
                from . import hablantes as HB
                HB.recordar_voz(nombre.strip()[:40], huella)
            except Exception as e:
                log.info("Recordar voz: %s", e)
    con = _con()
    try:
        with _candado:
            if nombre.strip():
                con.execute("INSERT OR REPLACE INTO hablantes VALUES (?,?,?)", (gid, etiqueta, nombre.strip()[:40]))
            else:
                con.execute("DELETE FROM hablantes WHERE grabacion=? AND etiqueta=?", (gid, etiqueta))
            con.commit()
    finally:
        con.close()
    return True


def favorita(gid, si=True):
    con = _con()
    try:
        with _candado:
            con.execute("UPDATE grabaciones SET favorita=? WHERE id=?", (1 if si else 0, gid))
            con.commit()
    finally:
        con.close()
    return True


def rehacer(jarvis, gid, plantilla, modelo="haiku"):
    """Vuelve a hacer las notas con otra plantilla (UNA llamada). Guarda las anteriores en datos.anterior.json."""
    from . import notas as NT
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    segs = segmentos_de(carpeta)
    if not segs:
        raise RuntimeError("Esa grabación no tiene transcripción")
    viejos = _leer_json(carpeta / "datos.json", {})
    nuevos, clave = NT.generar(jarvis, segs, f["duracion"] or segs[-1]["fin"], viejos.get("grabada_como", ""),
                               plantilla, modelo)
    if not nuevos:
        raise RuntimeError("Claude no contestó bien, intenta otra vez")
    if viejos:
        (carpeta / "datos.anterior.json").write_text(json.dumps(viejos, ensure_ascii=False, indent=1), encoding="utf-8")
        _guardar_version(carpeta, viejos)
    meta = {k: viejos[k] for k in _META if k in viejos}
    (carpeta / "datos.json").write_text(json.dumps({**nuevos, **meta, "plantilla": clave, "plantilla_porque": "La escogiste tú"},
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    indexar(carpeta)
    return detalle(gid)


def pulir(jarvis, gid, modelo="haiku"):
    """«Pulir otra vez»: una pasada completa de corrección SOLO de esta grabación (la de Whisper se queda guardada).
    Siempre parte de lo que oyó Whisper, así pulir dos veces no va empeorando el texto."""
    from . import pulir as PU
    from .grabadora import _leer_vocabulario, _mmss
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    base = _leer_json(carpeta / "segmentos_whisper.json", None) or segmentos_de(carpeta)
    if not base:
        raise RuntimeError("Esa grabación no tiene transcripción")
    datos = _leer_json(carpeta / "datos.json", {})
    voc = _leer_vocabulario()
    terminos = list(voc.get(datos.get("materia") or "", []) or []) + list(voc.get("_todas", []) or [])
    nuevos, n = PU.pulir_completo(jarvis, base, ", ".join(terminos[:60]), modelo)
    if not (carpeta / "segmentos_whisper.json").exists():
        (carpeta / "segmentos_whisper.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    (carpeta / "segmentos.json").write_text(json.dumps(nuevos, ensure_ascii=False), encoding="utf-8")
    (carpeta / "Transcripción.txt").write_text("\n".join(
        f"[{_mmss(x['inicio'])}]{' ' + x['hablante'] + ':' if x.get('hablante') else ''} {x['texto']}" for x in nuevos),
        encoding="utf-8")
    log.info("Pulir: %d renglones corregidos en %s", n, carpeta.name)
    indexar(carpeta)
    return detalle(gid)


def hacer_parte(jarvis, gid, parte, modelo="haiku"):
    """Hace solo el mapa o solo el repaso de una grabación y lo agrega a sus notas (lo demás queda igual)."""
    from . import notas as NT
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    segs = segmentos_de(carpeta)
    if not segs:
        raise RuntimeError("Esa grabación no tiene transcripción")
    datos = _leer_json(carpeta / "datos.json", {})
    nuevo = NT.generar_parte(jarvis, segs, f["duracion"] or segs[-1]["fin"], parte, datos.get("plantilla"), modelo)
    vacio = not (nuevo.get("preguntas") or nuevo.get("tarjetas")) if parte == "repaso" else \
        not ((nuevo.get("mapa") or {}).get("ramas") or (nuevo.get("conceptos") or {}).get("relaciones"))
    if vacio:
        raise RuntimeError("La grabación es muy corta o casi no se dijo nada: no salió " + ("el repaso" if parte == "repaso" else "el mapa"))
    datos.update(nuevo)
    (carpeta / "datos.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    indexar(carpeta)
    return detalle(gid)


_META = ("grabada_como", "inicio", "duracion", "audio", "materia", "origen", "titulo_editado", "marcas_tuyas", "fotos")


def _guardar_version(carpeta, datos):
    """Cada vez que rehaces las notas, las de antes se quedan como otra versión (hasta 6) para regresar a ellas."""
    import time
    vs = _leer_json(carpeta / "versiones.json", [])
    notas = {k: v for k, v in datos.items() if k not in _META}
    vs = [v for v in vs if v.get("plantilla") != notas.get("plantilla")]     # una por plantilla: la más nueva
    vs.insert(0, {**notas, "cuando": time.time()})
    (carpeta / "versiones.json").write_text(json.dumps(vs[:6], ensure_ascii=False), encoding="utf-8")


def _vista(d):
    """Lo poquito que se enseña para comparar plantillas antes de mandar el documento."""
    return {"resumen": (d.get("resumen") or "")[:420], "secciones": [s.get("titulo") for s in d.get("secciones") or []
                                                                      if s.get("renglones")][:6],
            "puntos": len(d.get("puntos") or []), "preguntas": len(d.get("preguntas") or [])}


def borrar_audio(gid):
    """Borra el audio de una grabación (la transcripción y las notas se quedan). No se puede deshacer."""
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    ruta = carpeta / "datos.json"
    datos = _leer_json(ruta, {})
    datos.update(audio="", audio_borrado=time.time())
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    indexar(carpeta)                                  # aquí mismo borra el archivo
    return detalle(gid)


def ajustes_doc(q):
    """Lo que cambias en «Word o PDF» antes de exportar (solo para ese documento): estilo, color, títulos, renglones
    y carátula. Todo validado; lo raro se ignora."""
    from . import notas as NT
    q = q or {}
    out = {}
    if q.get("estilo") in NT.ESTILOS:
        out["estilo"] = q["estilo"]
    if q.get("color") in NT.COLORES_PLANTILLA:
        out["color"] = q["color"]
    if q.get("titulos") in NT.TITULOS:
        out["titulos"] = q["titulos"]
    if str(q.get("renglones", "")) in ("0", "1", "True", "False", "true", "false"):
        out["renglones"] = str(q["renglones"]) in ("1", "True", "true")
    if str(q.get("caratula", "")) in ("0", "1", "True", "False", "true", "false"):
        out["caratula_on"] = str(q["caratula"]) in ("1", "True", "true")
    # qué partes lleva: «partes» son las que se pudieron escoger y «lleva» las que quedaron prendidas
    sueltas = lambda v: [x for x in (v if isinstance(v, list) else str(v or "").split(",")) if x in ("mapa", "estudio", "transcripcion")]
    if q.get("partes"):
        out["lleva"] = {t: t in sueltas(q.get("lleva")) for t in sueltas(q["partes"])}
    return out


CARATULA_DE = {"cuaderno": "cuaderno", "limpio": "moderna", "colores": "moderna", "profesional": "clasica"}


def documento(gid, formato="word", version=None, ajustes=None):
    """El Word o el PDF de la grabación con la versión de notas que escojas (None = la de ahora). Regresa la ruta
    de un archivo temporal."""
    from . import acciones as A
    from . import grabadora as GR
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    datos = _leer_json(carpeta / "datos.json", {})
    if version is not None:
        vs = _leer_json(carpeta / "versiones.json", [])
        if not 0 <= int(version) < len(vs):
            raise RuntimeError("Esa versión ya no existe")
        datos = {**vs[int(version)], **{k: datos[k] for k in _META if k in datos}}
    titulo = datos.get("titulo_editado") or datos.get("titulo") or f["titulo"] or "Grabación"
    try:
        transcripcion = (carpeta / "Transcripción.txt").read_text(encoding="utf-8")
    except OSError:
        transcripcion = ""
    tmp = Path.home() / ".onix" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    nombre = A.nombre_archivo(f"{titulo} ({datos.get('plantilla_nombre') or datos.get('plantilla') or 'notas'})", 80)
    cuando = datetime.fromtimestamp(f["inicio"])
    from . import hoja_notas as HN                # con el orden, el look y los títulos de su plantilla
    from . import notas as NT
    plantilla = None
    if ajustes:                                   # lo que escogiste antes de exportar gana sobre la plantilla
        plantilla = dict(NT.plantillas().get(datos.get("plantilla") or "") or {})
        car = dict(plantilla.get("caratula") or {})
        if "caratula_on" in ajustes:
            car["on"] = ajustes["caratula_on"]
        if ajustes.get("color"):
            car["color"] = ajustes["color"]
        if ajustes.get("estilo") and ajustes["estilo"] != plantilla.get("estilo"):
            car["estilo"] = CARATULA_DE[ajustes["estilo"]]   # la carátula se viste igual que el resto
        if ajustes.get("lleva"):
            bs = [dict(b) for b in NT.bloques_de(plantilla)]
            for b in bs:
                if b.get("tipo") in ajustes["lleva"]:
                    b["on"] = ajustes["lleva"][b["tipo"]]
            bs += [{"tipo": t, "on": True} for t, on in ajustes["lleva"].items() if on and not any(b.get("tipo") == t for b in bs)]
            plantilla["bloques"] = bs
        plantilla.update({k: v for k, v in ajustes.items() if k not in ("caratula_on", "lleva")}, caratula=car)
    if formato == "word":
        docx = tmp / f"{nombre}.docx"
        try:
            HN.word(docx, titulo, cuando, f["duracion"] or 0, datos, transcripcion, datos.get("grabada_como", ""), plantilla)
        except Exception as e:
            log.warning("Word con plantilla: %s, va el de siempre", e)
            GR.hacer_word(docx, titulo, cuando, f["duracion"] or 0, datos, transcripcion, datos.get("grabada_como", ""))
        return docx
    pdf = tmp / f"{nombre}.pdf"
    try:
        HN.pdf(pdf, titulo, cuando, datos, transcripcion, plantilla)
    except ImportError:
        raise RuntimeError("Para hacer PDF falta instalar PyMuPDF en Ónix (pip install pymupdf)")
    except Exception as e:
        log.warning("PDF con plantilla: %s, va el sencillo", e)
        _pdf_de_notas(pdf, titulo, cuando, datos, transcripcion)
    return pdf


def _pdf_de_notas(ruta, titulo, cuando, datos, transcripcion):
    """PDF con PyMuPDF (Story: HTML a páginas carta), sin Word: funciona igual en la PC y en la nube."""
    import html as H
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    e = H.escape
    partes = [f"<h1>{e(titulo)}</h1><p class='meta'>{cuando:%d/%m/%Y %H:%M}"
              f"{' · ' + e(datos.get('materia')) if datos.get('materia') else ''}"
              f"{' · plantilla ' + e(datos.get('plantilla_nombre')) if datos.get('plantilla_nombre') else ''}</p>"]
    if datos.get("resumen"):
        partes.append("<h2>Resumen</h2>" + "".join(f"<p>{e(p)}</p>" for p in datos["resumen"].split("\n\n") if p.strip()))

    def lista(t, items):
        if items:
            partes.append(f"<h2>{e(t)}</h2><ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>")
    lista("Puntos clave", [f"<b>{e(p.get('tema', ''))}</b>. {e(p.get('detalle', ''))}" for p in datos.get("puntos") or []])
    for s in datos.get("secciones") or []:
        lista(s.get("titulo", ""), [e(r.get("texto", "")) for r in s.get("renglones") or []])
    lista("Pendientes", [e(p.get("que", "") + (f" ({p['cuando']})" if p.get("cuando") else "")) for p in datos.get("pendientes") or []])
    lista("Fechas", [e(f"{p.get('que', '')}: {p.get('fecha') or p.get('cuando', '')} {p.get('hora') or ''}") for p in datos.get("fechas") or []])
    lista("Quedó en el aire", [e(x) for x in datos.get("dudas") or []])
    if transcripcion:
        partes.append("<h2>Transcripción</h2>" + "".join(f"<p class='tr'>{e(l)}</p>" for l in transcripcion.splitlines() if l.strip()))
    css = ("body{font-family:sans-serif;font-size:10.5pt;line-height:1.4;color:#111} h1{font-size:18pt;margin:0 0 4pt}"
           "h2{font-size:12.5pt;margin:14pt 0 4pt} .meta{color:#666;font-size:9pt} li{margin:0 0 3pt} .tr{font-size:9pt;margin:0 0 2pt}")
    story = fitz.Story(html="".join(partes), user_css=css)
    escritor = fitz.DocumentWriter(str(ruta))
    hoja = fitz.paper_rect("letter")
    zona = hoja + (54, 54, -54, -54)
    mas = True
    while mas:
        dev = escritor.begin_page(hoja)
        mas, _ = story.place(zona)
        story.draw(dev)
        escritor.end_page()
    escritor.close()


def usar_version(gid, i):
    """Pone la versión i como la actual y la actual se vuelve versión (no gasta Claude)."""
    f, _ = _fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    carpeta = Path(f["carpeta"])
    vs = _leer_json(carpeta / "versiones.json", [])
    if not 0 <= int(i) < len(vs):
        raise RuntimeError("Esa versión ya no existe")
    elegida = vs.pop(int(i))
    actual = _leer_json(carpeta / "datos.json", {})
    (carpeta / "versiones.json").write_text(json.dumps(vs, ensure_ascii=False), encoding="utf-8")
    _guardar_version(carpeta, actual)
    meta = {k: actual[k] for k in _META if k in actual}
    elegida.pop("cuando", None)
    (carpeta / "datos.json").write_text(json.dumps({**elegida, **meta}, ensure_ascii=False, indent=1), encoding="utf-8")
    indexar(carpeta)
    return detalle(gid)


def clip(gid, de, a):
    """Un pedazo del audio (de..a segundos, máximo 3 min) en .ogg, con su texto. Para mandarlo al cel."""
    import numpy as np
    from . import grabadora as GR
    from . import voz as V
    from .notas import mmss
    f, _ = _fila(gid)
    if not f or not f.get("audio"):
        raise RuntimeError("Esta grabación no tiene audio")
    de, a = max(0.0, float(de)), float(a)
    if a <= de:
        a = de + 30
    a = min(a, de + 180)
    audio = V.decodificar_audio(Path(f["carpeta"]) / f["audio"], GR.TASA)
    pedazo = np.ascontiguousarray(audio[int(de * GR.TASA):int(a * GR.TASA)])
    if len(pedazo) < GR.TASA:
        raise RuntimeError("Ese pedazo está vacío")
    tmp = Path.home() / ".onix" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    from . import acciones as A
    nombre = A.nombre_archivo(f"{f['titulo']} {mmss(de).replace(':', '-')}", 70)
    ruta = tmp / GR.guardar_audio(pedazo, tmp / nombre)
    texto = " ".join(s["texto"] for s in segmentos_de(Path(f["carpeta"])) if s["fin"] > de and s["inicio"] < a)
    return ruta, f"{f['titulo']}, {mmss(de)} a {mmss(a)}\n\n{texto[:800]}"


# ------------------------------------------------------------------ exportar
def _nombre(f):
    from . import acciones as A
    return A.nombre_archivo(f"{datetime.fromtimestamp(f['inicio']):%Y-%m-%d} {f['titulo']}", 80)


def _srt_tiempo(s, sep=","):
    s = max(0.0, float(s))
    return f"{int(s // 3600):02d}:{int(s % 3600 // 60):02d}:{int(s % 60):02d}{sep}{int(round((s % 1) * 1000)) % 1000:03d}"


def vista_doc(gid, formato="pdf", version=None, ajustes=None, maximo=8):
    """Cómo se va a ver el documento de verdad: cada hoja como imagen chica (JPEG en base64) para la app."""
    import base64
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    ruta = documento(gid, "pdf", version, ajustes)          # el Word se ve casi igual: se muestra con el PDF
    try:
        doc = fitz.open(str(ruta))
        hojas = []
        for pag in list(doc)[:maximo]:
            pix = pag.get_pixmap(matrix=fitz.Matrix(1.25, 1.25))
            hojas.append("data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg", jpg_quality=70)).decode())
        total = len(doc)
        doc.close()
    finally:
        Path(ruta).unlink(missing_ok=True)
    return {"hojas": hojas, "total": total}


def exportar(gid, formato, q=None):
    """(nombre de archivo, bytes, tipo MIME). formato: md, srt, vtt, txt, anki, mapa, docx."""
    from .notas import mmss
    d = detalle(gid)
    if not d:
        raise RuntimeError("No encontré esa grabación")
    datos, segs, base = d["datos"], d["segmentos"], _nombre(d)
    if formato in ("srt", "vtt"):
        lineas = ["WEBVTT", ""] if formato == "vtt" else []
        for i, s in enumerate(segs, 1):
            sep = "." if formato == "vtt" else ","
            quien = f"{s['hablante']}: " if s.get("hablante") else ""
            lineas += ([str(i)] if formato == "srt" else []) + [
                f"{_srt_tiempo(s['inicio'], sep)} --> {_srt_tiempo(max(s['fin'], s['inicio'] + 0.5), sep)}",
                quien + s["texto"], ""]
        return f"{base}.{formato}", "\n".join(lineas).encode("utf-8"), "text/plain; charset=utf-8"
    if formato == "txt":
        texto = "\n".join(f"[{mmss(s['inicio'])}] {s.get('hablante') + ': ' if s.get('hablante') else ''}{s['texto']}"
                          for s in segs)
        return f"{base}.txt", texto.encode("utf-8"), "text/plain; charset=utf-8"
    if formato == "anki":
        filas = [(t["frente"], t["reverso"]) for t in datos.get("tarjetas") or []]
        filas += [(q["pregunta"], q["opciones"][q["correcta"]] + (f". {q['explicacion']}" if q.get("explicacion") else ""))
                  for q in datos.get("preguntas") or []]
        if not filas:
            raise RuntimeError("Todavía no hay tarjetas, primero haz el repaso")
        limpio = lambda t: str(t).replace("\t", " ").replace("\n", "<br>")
        texto = "#separator:tab\n#html:true\n#deck:" + limpio(d["materia"] or "Ónix") + "\n#tags column:3\n" + \
                "\n".join(f"{limpio(a)}\t{limpio(b)}\t{re.sub(r'[^A-Za-z0-9_]+', '_', d['titulo'])[:40]}" for a, b in filas)
        return f"{base} (Anki).txt", texto.encode("utf-8"), "text/plain; charset=utf-8"
    if formato == "md":
        return f"{base}.md", markdown(d).encode("utf-8"), "text/markdown; charset=utf-8"
    if formato == "ics" or formato.startswith("ics-"):            # fechas al calendario (iPhone, Google, Outlook)
        cuales = None if formato == "ics" else {int(formato[4:])} if formato[4:].isdigit() else set()
        return f"{base}.ics", calendario_ics(d, cuales).encode("utf-8"), "text/calendar; charset=utf-8"
    if formato == "mapa":
        return f"{base} (mapa).html", mapa_html(d).encode("utf-8"), "text/html; charset=utf-8"
    m = re.fullmatch(r"(pdf|word)(?:-v(\d+))?", formato)
    if m:                                          # el documento con su plantilla (y la versión que escojas)
        ruta = documento(gid, m.group(1), int(m.group(2)) if m.group(2) else None, ajustes_doc(q))
        try:
            datos_doc = Path(ruta).read_bytes()
        finally:
            Path(ruta).unlink(missing_ok=True)
        return (Path(ruta).name, datos_doc, "application/pdf" if m.group(1) == "pdf" else
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if formato == "docx":
        ruta = Path(d["carpeta"]) / "Resumen.docx"
        if not ruta.exists():
            raise RuntimeError("Esta grabación no tiene Word")
        return f"{base}.docx", ruta.read_bytes(), \
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    raise RuntimeError(f"No conozco el formato {formato}")


def calendario_ics(d, cuales=None):
    """Las fechas de la grabación que traen día (examen, entrega...) como eventos. Con hora: 1 h; sin hora: todo
    el día. Se abre en el iPhone y te pregunta si lo agregas a tu calendario."""
    from datetime import timedelta
    fechas = [(i, f) for i, f in enumerate(d["datos"].get("fechas") or []) if f.get("fecha")
              and (cuales is None or i in cuales)]
    if not fechas:
        raise RuntimeError("Esa fecha no tiene un día exacto")
    esc = lambda t: re.sub(r"([,;\\])", r"\\\1", str(t or "")).replace("\n", "\\n")
    ahora = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Onix//Grabaciones//ES", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for i, f in fechas:
        dia = datetime.strptime(f["fecha"], "%Y-%m-%d")
        out += ["BEGIN:VEVENT", f"UID:onix-{d['id']}-{i}@onix", f"DTSTAMP:{ahora}", f"SUMMARY:{esc(f['que'])}"]
        if f.get("hora"):
            h, m = (int(x) for x in f["hora"].split(":"))
            ini = dia.replace(hour=h, minute=m)
            out += [f"DTSTART:{ini:%Y%m%dT%H%M%S}", f"DTEND:{ini + timedelta(hours=1):%Y%m%dT%H%M%S}"]
        else:
            out += [f"DTSTART;VALUE=DATE:{dia:%Y%m%d}", f"DTEND;VALUE=DATE:{dia + timedelta(days=1):%Y%m%d}"]
        nota = f"Se dijo en «{d['titulo']}»" + (f" ({d['materia']})" if d.get("materia") else "") + f": {f.get('cuando', '')}"
        out += [f"DESCRIPTION:{esc(nota)}", "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY",
                f"DESCRIPTION:{esc(f['que'])}", "END:VALARM", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


def markdown(d):
    """Para Obsidian o Notion: notas arriba, transcripción abajo, con el minuto de cada cosa."""
    from .notas import mmss
    x = d["datos"]
    fecha = datetime.fromtimestamp(d["inicio"])
    out = ["---", f"titulo: \"{d['titulo']}\"", f"fecha: {fecha:%Y-%m-%d %H:%M}",
           f"materia: \"{d['materia']}\"" if d["materia"] else "materia:", f"duracion: {mmss(d['duracion'])}",
           "tags: [onix, grabacion]", "---", "", f"# {d['titulo']}", ""]
    if x.get("resumen"):
        out += [x["resumen"], ""]
    if x.get("capitulos"):
        out += ["## Capítulos", ""] + [f"- `{mmss(c['en'])}` {c['titulo']}" for c in x["capitulos"]] + [""]
    if x.get("puntos"):
        out += ["## Puntos clave", ""] + [f"- **{p['tema']}**: {p['detalle']}" + (f" `{mmss(p['en'])}`" if p.get("en") is not None else "")
                                          for p in x["puntos"]] + [""]
    if x.get("mapa", {}).get("ramas"):
        out += ["## Mapa mental", ""]
        def rama(r, nivel):
            out.append("  " * nivel + f"- {r['nombre']}")
            for h in r.get("hijos") or []:
                rama(h, nivel + 1)
        for r in x["mapa"]["ramas"]:
            rama(r, 0)
        out.append("")
    if x.get("conceptos", {}).get("relaciones"):
        nombres = {n["id"]: n["nombre"] for n in x["conceptos"]["nodos"]}
        out += ["## Conceptos", "", "```mermaid", "flowchart LR"]
        for n in x["conceptos"]["nodos"]:
            out.append(f"  {n['id']}[\"{n['nombre']}\"]")
        for r in x["conceptos"]["relaciones"]:
            out.append(f"  {r['de']} -- \"{r['como']}\" --> {r['a']}")
        out += ["```", ""]
        _ = nombres
    for sec in x.get("secciones") or []:
        if sec.get("renglones"):
            out += [f"## {sec['titulo']}", ""] + [f"- {r['texto']}" for r in sec["renglones"]] + [""]
    if x.get("pendientes"):
        out += ["## Pendientes", ""] + [f"- [ ] {p['que']}" + (f" ({p['cuando']})" if p.get("cuando") else "")
                                        for p in x["pendientes"]] + [""]
    if x.get("fechas"):
        out += ["## Fechas", ""] + [f"- {p['que']}: {p['cuando']}" for p in x["fechas"]] + [""]
    if x.get("tarjetas"):
        out += ["## Tarjetas", ""] + [f"{t['frente']}\n?\n{t['reverso']}\n" for t in x["tarjetas"]]
    out += ["## Transcripción", ""]
    for s in d["segmentos"]:
        out.append(f"`{mmss(s['inicio'])}` " + (f"**{s['hablante']}:** " if s.get("hablante") else "") + s["texto"])
    return "\n".join(out) + "\n"


def mapa_html(d):
    """El mapa mental como página que se abre sola en cualquier navegador, sin internet."""
    import html as H
    mapa = d["datos"].get("mapa") or {"tema": d["titulo"], "ramas": []}
    datos = json.dumps(mapa, ensure_ascii=False).replace("</", "<\\/")   # que un texto no cierre el <script>
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mapa de {H.escape(d['titulo'])}</title><style>
body{{margin:0;background:#f6f5f8;font:15px/1.4 "IBM Plex Sans","Segoe UI",system-ui,sans-serif;color:#1d1b22}}
h1{{font-weight:600;font-size:18px;margin:24px 28px 0}} p{{margin:4px 28px 0;color:#6b6873}}
svg{{display:block;width:100%;height:calc(100vh - 80px)}} text{{font-family:inherit}}
</style></head><body><h1>{H.escape(d['titulo'])}</h1><p>{H.escape(d['materia'] or '')}</p><svg id="m"></svg>
<script>const MAPA={datos};{_MAPA_JS}
dibujarMapa(document.getElementById('m'),MAPA,{{tinta:'#1d1b22',tenue:'#6b6873',acento:'#6d4fd6',fondo:'#f6f5f8'}});</script>
</body></html>"""


# el mismo dibujo que usa la página de Grabaciones (árbol horizontal, ramas con curvas)
_MAPA_JS = r"""
function dibujarMapa(svg, mapa, c){
  const NS='http://www.w3.org/2000/svg'; svg.innerHTML='';
  const raiz={nombre:mapa.tema||'', hijos:mapa.ramas||[]};
  const PASO=34, SEP=56; let fila=0;
  const g=document.createElementNS(NS,'g'); svg.appendChild(g);
  const curvas=document.createElementNS(NS,'g'); g.appendChild(curvas);
  // 1) palabras: cada hoja ocupa un renglón y cada papá queda a la mitad de sus hijos
  (function poner(n,nivel){ n.nivel=nivel;
    const t=document.createElementNS(NS,'text'); t.textContent=n.nombre;
    t.setAttribute('font-size', nivel===0?20:(nivel===1?15:13.5)); t.setAttribute('font-weight', nivel<=1?600:400);
    t.setAttribute('fill', nivel===0?c.acento:(nivel===1?c.tinta:c.tenue)); g.appendChild(t); n.t=t;
    (n.hijos||[]).forEach(h=>poner(h,nivel+1));
    if(!(n.hijos||[]).length){ n.y=fila++*PASO; } else { n.y=(n.hijos[0].y+n.hijos[n.hijos.length-1].y)/2; } })(raiz,0);
  // 2) columnas tan anchas como la palabra más larga de cada nivel
  const ancho={}; (function medir(n){ const w=n.t.getComputedTextLength? n.t.getComputedTextLength():n.nombre.length*8;
    n.w=w; ancho[n.nivel]=Math.max(ancho[n.nivel]||0,w); (n.hijos||[]).forEach(medir); })(raiz);
  const x0={0:0}; for(let k=1; ancho[k]!==undefined; k++){ x0[k]=x0[k-1]+ancho[k-1]+SEP; }
  (function ubicar(n){ n.x=x0[n.nivel]; n.t.setAttribute('x',n.x); n.t.setAttribute('y',n.y+5);
    (n.hijos||[]).forEach(h=>{ const p=document.createElementNS(NS,'path');
      const a=n.x+n.w+8, b=x0[h.nivel]-8, m=(a+b)/2;
      p.setAttribute('d',`M${a} ${n.y} C${m} ${n.y}, ${m} ${h.y}, ${b} ${h.y}`); p.setAttribute('fill','none');
      p.setAttribute('stroke', n.nivel===0?c.acento:c.tenue); p.setAttribute('stroke-width', n.nivel===0?1.8:1.1);
      p.setAttribute('opacity', n.nivel===0?.85:.45); curvas.appendChild(p); ubicar(h); }); })(raiz);
  const W=Object.keys(x0).reduce((m,k)=>Math.max(m,x0[k]+ancho[k]),0);
  svg.setAttribute('viewBox',`-24 -28 ${W+48} ${Math.max(fila,1)*PASO+40}`);
}
"""


def abrir_carpeta(gid):
    f, _ = _fila(gid)
    if f:
        import os
        try:
            os.startfile(f["carpeta"])  # type: ignore[attr-defined]
        except Exception as e:
            log.warning("Abrir carpeta: %s", e)


def mover_a_papelera(gid):
    """No se borra nada: la carpeta se mueve a Clases y juntas\\_papelera (de ahí la puedes regresar)."""
    f, _ = _fila(gid)
    if not f:
        return False
    origen = Path(f["carpeta"])
    papelera = origen.parent / "_papelera"
    papelera.mkdir(exist_ok=True)
    destino = papelera / origen.name
    if destino.exists():
        destino = papelera / f"{origen.name} ({int(time.time())})"
    shutil.move(str(origen), str(destino))
    sincronizar()
    return True


def _sin_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn")


# ------------------------------------------------------------------ preguntas rápidas («recetas»)
RECETAS = {
    "examen": "¿Qué entra en el examen?",
    "semana": "Resúmeme la semana",
    "pendientes": "¿Qué tengo pendiente?",
    "fechas": "¿Qué fechas dijeron?",
    "dudas": "¿Qué quedó en el aire?",
}


def receta(jarvis, cual, materia="", modelo="haiku"):
    """Las preguntas de siempre sobre tus clases. Pendientes, fechas y dudas salen directo de tus notas (gratis);
    examen y semana usan Claude UNA vez con los resúmenes y puntos clave. Regresa {respuesta, fuentes} con [n]."""
    import time as _t
    from .notas import mmss
    dias = {"semana": 7, "examen": 30, "pendientes": 14, "fechas": 45, "dudas": 14}.get(cual)
    if not dias:
        raise RuntimeError("No conozco esa pregunta")
    desde = _t.time() - dias * 86400
    gs = []
    for f in lista(materia):
        if f["inicio"] < desde:
            break
        gs.append((f, _leer_json(Path(f["carpeta"]) / "datos.json", {})))
    if not gs:
        return {"respuesta": f"No tienes grabaciones {'de ' + materia + ' ' if materia else ''}de los últimos {dias} días.",
                "fuentes": []}
    fuentes = []

    def cita(f, en, texto):
        fuentes.append({"grabacion": f["id"], "titulo": f["titulo"], "inicio": en or 0, "texto": texto})
        return f"[{len(fuentes)}]"

    if cual in ("pendientes", "dudas"):
        renglones = []
        for f, d in gs:
            for p in (d.get("pendientes") if cual == "pendientes" else [{"que": x} for x in d.get("dudas") or []]) or []:
                fs = p.get("fuentes") or []
                renglones.append(f"- {p.get('que', '')}{' (' + p['cuando'] + ')' if p.get('cuando') else ''} "
                                 + cita(f, fs[0]["de"] if fs else 0, p.get("que", "")))
        vacio = "No quedó nada pendiente" if cual == "pendientes" else "No quedó nada en el aire"
        return {"respuesta": "\n".join(renglones[:20]) or vacio + f" en los últimos {dias} días.", "fuentes": fuentes}
    if cual == "fechas":
        from . import digest as DG
        out = []
        por_titulo = {f["titulo"]: f for f, _ in gs}
        for fecha, hora, que, de, cuando in DG.fechas_proximas(45, dias):
            f = next((g for g, _ in gs if abs(g["inicio"] - cuando) < 1), None)
            out.append(f"- {que}: {DG._cuando(fecha, hora)} " + (cita(f, 0, que) if f else f"({de})"))
        _ = por_titulo
        return {"respuesta": "\n".join(out) or "No se dijo ninguna fecha que venga pronto.", "fuentes": fuentes}

    # examen o semana: con Claude, sobre lo que ya está resumido
    bloques = []
    for f, d in gs[:12]:
        ref = cita(f, 0, (d.get("resumen") or "")[:300])
        pts = "; ".join(f"{p.get('tema')}: {p.get('detalle')}" for p in (d.get("puntos") or [])[:10])
        bloques.append(f"{ref} {f['titulo']} ({f['materia'] or 'sin materia'}, "
                       f"{datetime.fromtimestamp(f['inicio']):%d/%m}): {(d.get('resumen') or '')[:1500]} Puntos: {pts}")
    if cual == "examen":
        for r in buscar("examen", limite=8):
            if r.get("grabacion") in {f["id"] for f, _ in gs}:
                bloques.append(cita({"id": r["grabacion"], "titulo": r.get("titulo", "")}, r.get("inicio"),
                                    r["texto"].replace("[", "").replace("]", "")) +
                               f" ({mmss(r.get('inicio') or 0)}) {r['texto'].replace('[', '').replace(']', '')}")
    pide = ("Di qué temas probablemente entran en el examen: primero lo que el profe dijo que entra, luego lo que más "
            "se vio. Lista corta con «- », un tema por renglón con su [n]." if cual == "examen" else
            "Resume su semana en clases y juntas: un párrafo corto por materia o tema, con lo más importante y su [n]. "
            "Al final, en un renglón, lo que tiene que hacer.")
    r = jarvis.redactar(f"Sus notas:\n" + "\n".join(bloques),
                        PF.p("Contestas sobre las clases y juntas grabadas de «USUARIO» usando SOLO estas notas. Español de "
                        "México, directo, sin markdown salvo «- » para listas, sin punto y coma. ") + pide,
                        modelo, timeout=120) or ""
    return {"respuesta": r.strip() or "No pude contestar ahorita, intenta otra vez.", "fuentes": fuentes}
