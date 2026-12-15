#!/usr/bin/env python3
"""Ayudantes de edición de video para el agente de Proyectos de Ónix.

Se usan desde la terminal, sin escribir ffmpeg a mano cada vez:

    python herramientas_video.py <comando> [opciones]      (python herramientas_video.py -h para la lista)

Cada comando imprime un JSON con lo que hizo (rutas de salida, avisos). Todo corre local, sin internet: lo que hace
falta (fuentes, LUTs, modelo de ruido, modelos de Whisper) lo deja INSTALAR_VIDEO en la carpeta de recursos
(~/.onix/video, o la que diga la variable ONIX_VIDEO). Si algo opcional no está (vidstab, RNNoise, OpenCV), usa la
alternativa y lo dice en "avisos".

No importa nada de Ónix: se puede copiar y correr solo.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RECURSOS = Path(os.environ.get("ONIX_VIDEO") or (Path.home() / ".onix" / "video"))
FUENTES = RECURSOS / "fuentes"
LUTS = RECURSOS / "luts"
RNNOISE = RECURSOS / "rnnoise" / "sh.rnnn"
MODELOS_WHISPER = RECURSOS / "whisper"
_SIN_VENTANA = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
_avisos = []


# ------------------------------------------------------------------ básicos
def _exe(nombre):
    exe = shutil.which(nombre)
    if exe:
        return exe
    for d in ("/opt/homebrew/bin", "/usr/local/bin", os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"),
              r"C:\ffmpeg\bin", r"C:\Program Files\ffmpeg\bin"):
        p = Path(d) / (nombre + (".exe" if sys.platform == "win32" else ""))
        if p.exists():
            return str(p)
    raise SystemExit(f"No encontré {nombre}: instálalo en App › Proyectos")


def _correr(args, ver=False, entrada=None):
    """Corre un comando; si falla, sale con las últimas líneas del error (para que el agente sepa qué pasó)."""
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", input=entrada,
                       **_SIN_VENTANA)
    if r.returncode != 0 and not ver:
        cola = "\n".join((r.stderr or "").strip().splitlines()[-12:])
        raise SystemExit(f"Falló {Path(args[0]).name}: {cola}")
    return r


def ff(*args, ver=False):
    return _correr([_exe("ffmpeg"), "-hide_banner", "-nostdin", "-y", *[str(a) for a in args]], ver=ver)


def filtros_disponibles():
    r = _correr([_exe("ffmpeg"), "-hide_banner", "-filters"], ver=True)
    return {m.group(1) for m in re.finditer(r"^\s*[TSC.]{3}\s+(\S+)", r.stdout or "", re.M)}


def _esc(ruta):
    """Una ruta dentro de un filtro de ffmpeg (Windows: C\\:/carpeta/archivo)."""
    s = str(Path(ruta).resolve()).replace("\\", "/")
    return s.replace(":", "\\:").replace("'", "\\'").replace(",", "\\,").replace("[", "\\[").replace("]", "\\]")


def info(ruta):
    """Duración, tamaño, fps, codecs y si trae audio."""
    r = _correr([_exe("ffprobe"), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(ruta)])
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), {})
    fps = 0.0
    try:
        n, m = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "0/1").split("/")
        fps = round(float(n) / float(m), 3) if float(m) else 0.0
    except (ValueError, ZeroDivisionError):
        pass
    rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = rot or int((v.get("tags") or {}).get("rotate") or 0)
    ancho, alto = int(v.get("width") or 0), int(v.get("height") or 0)
    if abs(rot) in (90, 270):
        ancho, alto = alto, ancho
    return {"ruta": str(ruta), "duracion": float(d.get("format", {}).get("duration") or 0), "ancho": ancho,
            "alto": alto, "fps": fps, "video": v.get("codec_name"), "audio": a.get("codec_name"),
            "tiene_audio": bool(a), "tiene_video": bool(v), "rotacion": rot,
            "duracion_audio": float(a.get("duration") or 0), "duracion_video": float(v.get("duration") or 0),
            "bytes": int(d.get("format", {}).get("size") or 0)}


_cod = []


def codificador():
    """El mejor codificador H.264 que sirva aquí: NVIDIA (h264_nvenc), Apple (h264_videotoolbox) o libx264."""
    if _cod:
        return _cod[0]
    for c in ("h264_nvenc", "h264_videotoolbox"):
        r = _correr([_exe("ffmpeg"), "-hide_banner", "-f", "lavfi", "-i", "color=black:s=320x240:d=0.2", "-c:v", c,
                     "-f", "null", "-"], ver=True)
        if r.returncode == 0:
            _cod.append(c)
            return c
    _cod.append("libx264")
    return "libx264"


def video_args(crf=20, rapido=True, cod=None):
    """Argumentos de video con calidad parecida en cualquier codificador (crf de libx264 como referencia)."""
    c = cod or codificador()
    if c == "h264_nvenc":
        a = ["-c:v", c, "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(crf + 3), "-b:v", "0"]
    elif c == "h264_videotoolbox":
        a = ["-c:v", c, "-q:v", str(max(40, min(80, 100 - crf * 2))), "-allow_sw", "1"]
    else:
        a = ["-c:v", "libx264", "-preset", "veryfast" if rapido else "slow", "-crf", str(crf)]
    return a + ["-pix_fmt", "yuv420p"]


def audio_args(kbps=160):
    return ["-c:a", "aac", "-b:a", f"{kbps}k", "-ar", "48000", "-ac", "2"]


def _salida(ruta, sufijo, ext=".mp4"):
    p = Path(ruta)
    return p.with_name(f"{p.stem}_{sufijo}{ext}")


# ------------------------------------------------------------------ transcribir
def transcribir(ruta, salida=None, modelo="small", idioma="es", palabras=True):
    """Transcribe con faster-whisper (tiempos por palabra, filtro de voz). Deja .json, .srt y .txt con [mm:ss]."""
    from faster_whisper import WhisperModel
    dispositivo, tipo = "cpu", "int8"
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            dispositivo, tipo = "cuda", "float16"
    except Exception:
        pass
    if sys.platform == "win32" and dispositivo == "cuda":     # las DLL de CUDA que dejó pip (nvidia-cublas/cudnn)
        import site
        for base in site.getsitepackages() + [site.getusersitepackages()]:
            for b in Path(base, "nvidia").glob("*/bin"):
                try:
                    os.add_dll_directory(str(b))
                    os.environ["PATH"] = str(b) + os.pathsep + os.environ.get("PATH", "")
                except OSError:
                    pass
    local = MODELOS_WHISPER / modelo
    nombre = str(local) if (local / "model.bin").exists() else modelo
    try:
        m = WhisperModel(nombre, device=dispositivo, compute_type=tipo,
                         cpu_threads=max(2, (os.cpu_count() or 4) - 1))
    except Exception as e:                        # CUDA a medias: en CPU, más lento pero sale
        if dispositivo != "cuda":
            raise
        _avisos.append(f"La GPU no jaló para Whisper ({e.__class__.__name__}): usé CPU")
        dispositivo, tipo = "cpu", "int8"
        m = WhisperModel(nombre, device="cpu", compute_type="int8", cpu_threads=max(2, (os.cpu_count() or 4) - 1))
    segs, inf = m.transcribe(str(ruta), language=idioma or None, word_timestamps=palabras, vad_filter=True,
                             beam_size=5, condition_on_previous_text=False)
    out = []
    for s in segs:
        out.append({"inicio": round(s.start, 2), "fin": round(s.end, 2), "texto": s.text.strip(),
                    "palabras": [{"i": round(w.start, 2), "f": round(w.end, 2), "p": w.word.strip(),
                                  "prob": round(w.probability, 2)} for w in (s.words or [])]})
    salida = Path(salida) if salida else _salida(ruta, "transcripcion", ".json")
    salida.write_text(json.dumps({"archivo": str(ruta), "idioma": inf.language, "segmentos": out},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    salida.with_suffix(".srt").write_text(_srt(out), encoding="utf-8")
    salida.with_suffix(".txt").write_text("\n".join(f"[{_mmss(s['inicio'])}-{_mmss(s['fin'])}] {s['texto']}"
                                                    for s in out), encoding="utf-8")
    dudosas = [{"t": w["i"], "p": w["p"]} for s in out for w in s["palabras"] if w["prob"] < 0.5]
    return {"json": str(salida), "srt": str(salida.with_suffix(".srt")), "txt": str(salida.with_suffix(".txt")),
            "segmentos": len(out), "dispositivo": dispositivo, "palabras_dudosas": dudosas[:40]}


def _mmss(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def _srt_t(t):
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def _srt(segs):
    return "\n".join(f"{i}\n{_srt_t(s['inicio'])} --> {_srt_t(s['fin'])}\n{s['texto']}\n"
                     for i, s in enumerate(segs, 1))


# ------------------------------------------------------------------ silencios y cortes
def silencios(ruta, db=-35.0, minimo=0.6):
    """[(inicio, fin)] de los silencios de más de `minimo` s por debajo de `db` dB."""
    r = ff("-i", ruta, "-vn", "-af", f"silencedetect=noise={db}dB:d={minimo}", "-f", "null", "-", ver=True)
    ini, salida = None, []
    for linea in (r.stderr or "").splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", linea)
        if m:
            ini = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", linea)
        if m and ini is not None:
            salida.append((round(ini, 3), round(float(m.group(1)), 3)))
            ini = None
    if ini is not None:
        salida.append((round(ini, 3), round(info(ruta)["duracion"], 3)))
    return salida


def tramos_con_voz(ruta, db=-35.0, minimo=0.6, margen=0.25):
    """Lo contrario de silencios, con `margen` s antes y después de cada parte con voz (para no comerse sílabas)."""
    dur = info(ruta)["duracion"]
    tramos, t = [], 0.0
    for a, b in silencios(ruta, db, minimo):
        if a > t:
            tramos.append([t, a])
        t = b
    if t < dur:
        tramos.append([t, dur])
    juntos = []
    for a, b in tramos:
        a, b = max(0.0, a - margen), min(dur, b + margen)
        if juntos and a <= juntos[-1][1] + 0.05:
            juntos[-1][1] = max(juntos[-1][1], b)
        else:
            juntos.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in juntos if b - a > 0.15]


def cortar(ruta, tramos, salida, crf=20):
    """Deja solo los tramos [(inicio, fin), ...] en orden, con audio y video sincronizados (recodifica)."""
    if not tramos:
        raise SystemExit("No hay tramos que dejar")
    i = info(ruta)
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in tramos)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        vf = f"select='{expr}',setpts=N/FRAME_RATE/TB"
        af = f"aselect='{expr}',asetpts=N/SR/TB"
        f.write(f"[0:v]{vf}[v]" + (f";[0:a]{af}[a]" if i["tiene_audio"] else ""))
        script = f.name
    try:
        args = ["-i", ruta, "-filter_complex_script", script, "-map", "[v]"]
        if i["tiene_audio"]:
            args += ["-map", "[a]", *audio_args()]
        ff(*args, *video_args(crf), "-movflags", "+faststart", salida)
    finally:
        os.unlink(script)
    total = sum(b - a for a, b in tramos)
    return {"salida": str(salida), "tramos": len(tramos), "duracion_nueva": round(total, 2),
            "duracion_antes": round(i["duracion"], 2)}


def quitar_silencios(ruta, salida=None, db=-35.0, minimo=0.8, margen=0.25):
    salida = salida or _salida(ruta, "sin_silencios")
    tramos = tramos_con_voz(ruta, db, minimo, margen)
    r = cortar(ruta, tramos, salida)
    r["tramos_que_quedaron"] = tramos
    return r


# ------------------------------------------------------------------ audio
def loudnorm_2pasos(ruta, salida=None, objetivo=-16.0, pico=-1.5, rango=11.0, previos="", copiar_video=True):
    """Volumen parejo de verdad (EBU R128, dos pasadas). previos: filtros antes (limpieza)."""
    salida = salida or _salida(ruta, "audio")
    pre = (previos + ",") if previos else ""
    r = ff("-i", ruta, "-vn", "-af", f"{pre}loudnorm=I={objetivo}:TP={pico}:LRA={rango}:print_format=json",
           "-f", "null", "-", ver=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr or "", re.S)
    if not m:
        raise SystemExit("loudnorm no regresó medidas (¿el archivo trae audio?)")
    med = json.loads(m.group(0))
    filtro = (f"{pre}loudnorm=I={objetivo}:TP={pico}:LRA={rango}:measured_I={med['input_i']}:"
              f"measured_TP={med['input_tp']}:measured_LRA={med['input_lra']}:measured_thresh={med['input_thresh']}:"
              f"offset={med['target_offset']}:linear=true,aresample=48000")
    i = info(ruta)
    args = ["-i", ruta, "-af", filtro, *audio_args(192)]
    if i["tiene_video"] and copiar_video:
        args = ["-i", ruta, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy", "-af", filtro, *audio_args(192)]
    ff(*args, "-movflags", "+faststart", salida)
    return {"salida": str(salida), "antes_lufs": float(med["input_i"]), "objetivo_lufs": objetivo}


def audio_pro(ruta, salida=None, objetivo=-16.0, ruido=True, voz=True):
    """Cadena de estudio para voz: quita retumbos (highpass), ruido (RNNoise o afftdn), comprime, quita eses
    filosas y deja el volumen parejo en dos pasadas. El video se copia tal cual."""
    disp = filtros_disponibles()
    cadena = ["highpass=f=80"]
    if ruido:
        if "arnndn" in disp and RNNOISE.exists():
            cadena.append(f"arnndn=m='{_esc(RNNOISE)}':mix=0.85")
        else:
            cadena.append("afftdn=nf=-25:tn=1")
            _avisos.append("Sin modelo RNNoise: usé afftdn (instala la edición avanzada en App › Proyectos para el bueno)")
    if voz:
        cadena.append("acompressor=threshold=-20dB:ratio=3:attack=8:release=180:makeup=2")
        if "deesser" in disp:
            cadena.append("deesser=i=0.4")
    r = loudnorm_2pasos(ruta, salida or _salida(ruta, "audio_pro"), objetivo, previos=",".join(cadena))
    r["cadena"] = cadena
    return r


def musica(video, cancion, salida=None, volumen=0.18, ducking=True, fade=2.0):
    """Música de fondo que baja sola cuando hablan (sidechain) y entra/sale con fade."""
    salida = salida or _salida(video, "con_musica")
    dur = info(video)["duracion"]
    base = (f"[1:a]aloop=loop=-1:size=2e9,atrim=0:{dur:.3f},volume={volumen},"
            f"afade=t=in:d={fade},afade=t=out:st={max(0, dur - fade):.3f}:d={fade}[m]")
    if ducking:
        fc = (f"{base};[0:a]asplit=2[voz][lado];[m][lado]sidechaincompress=threshold=0.03:ratio=8:attack=20:"
              f"release=400[mb];[voz][mb]amix=inputs=2:duration=first:normalize=0[a]")
    else:
        fc = f"{base};[0:a][m]amix=inputs=2:duration=first:normalize=0[a]"
    ff("-i", video, "-i", cancion, "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
       *audio_args(192), "-movflags", "+faststart", salida)
    return {"salida": str(salida)}


# ------------------------------------------------------------------ subtítulos
ESTILOS = {
    # nombre: (fuente, tamaño respecto al alto, color primario, color resaltado, borde, sombra, alineación, margen V %)
    "clasico": ("Montserrat", 0.050, "&H00FFFFFF", "&H0000E5FF", 3, 1, 2, 0.06),
    "clase": ("Poppins", 0.042, "&H00FFFFFF", "&H0000E5FF", 2, 0, 2, 0.05),
    "reels": ("Poppins", 0.060, "&H00FFFFFF", "&H0000E5FF", 5, 2, 2, 0.22),
    "grande": ("Bebas Neue", 0.085, "&H00FFFFFF", "&H0000E5FF", 5, 2, 5, 0.0),
}


def _ass_t(t):
    h, r = divmod(max(0.0, t), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _limpio_ass(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def subtitulos_ass(transcripcion, salida=None, estilo="clasico", ancho=1920, alto=1080, max_letras=42,
                   max_palabras=None, resaltar=None):
    """Arma un .ass con estilo a partir del .json de transcribir. reels: grupos de 3-4 palabras con la palabra
    que se dice resaltada (como los de TikTok); clasico/clase: dos renglones como mucho, cortando en pausas."""
    d = json.loads(Path(transcripcion).read_text(encoding="utf-8"))
    fuente, tam, prim, res, borde, sombra, alin, mv = ESTILOS.get(estilo, ESTILOS["clasico"])
    if resaltar is None:
        resaltar = estilo in ("reels", "grande")
    max_palabras = max_palabras or (4 if estilo in ("reels", "grande") else 14)
    if estilo in ("reels", "grande"):
        max_letras = min(max_letras, 24)
    palabras = [w for s in d.get("segmentos", []) for w in (s.get("palabras") or [])]
    if not palabras:                     # sin tiempos por palabra: un evento por segmento
        palabras = None
    eventos = []
    if palabras:
        grupo = []
        for k, w in enumerate(palabras):
            grupo.append(w)
            sig = palabras[k + 1] if k + 1 < len(palabras) else None
            texto = " ".join(x["p"] for x in grupo)
            pausa = sig is not None and sig["i"] - w["f"] > 0.6
            fin_frase = re.search(r"[.?!]$", w["p"]) is not None
            if sig is None or pausa or fin_frase or len(grupo) >= max_palabras or \
                    len(texto) + len(sig["p"]) + 1 > max_letras * (1 if resaltar else 2):
                eventos.append(grupo)
                grupo = []
    else:
        eventos = [[{"i": s["inicio"], "f": s["fin"], "p": s["texto"]}] for s in d.get("segmentos", [])]
    lineas = []
    for g in eventos:
        if resaltar and len(g) > 1:
            for j, w in enumerate(g):
                fin = g[j + 1]["i"] if j + 1 < len(g) else w["f"]
                partes = [(f"{{\\c{res}}}{_limpio_ass(x['p'])}{{\\c{prim}}}" if x is w else _limpio_ass(x["p"]))
                          for x in g]
                lineas.append((w["i"], max(fin, w["i"] + 0.05), " ".join(partes)))
        else:
            texto = " ".join(_limpio_ass(x["p"]) for x in g)
            if not resaltar and len(texto) > max_letras:          # dos renglones parejos
                corte = texto.rfind(" ", 0, len(texto) // 2 + 6)
                if corte > 0:
                    texto = texto[:corte] + "\\N" + texto[corte + 1:]
            lineas.append((g[0]["i"], g[-1]["f"] + 0.15, texto))
    # que no se encimen
    for k in range(len(lineas) - 1):
        a, b, t = lineas[k]
        if b > lineas[k + 1][0]:
            lineas[k] = (a, max(a + 0.05, lineas[k + 1][0]), t)
    cab = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {ancho}\nPlayResY: {alto}\nWrapStyle: 2\n"
           "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
           "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
           "MarginL, MarginR, MarginV, Encoding\n"
           f"Style: Base,{fuente},{round(alto * tam)},{prim},{res},&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,"
           f"{borde},{sombra},{alin},{round(ancho * 0.06)},{round(ancho * 0.06)},{round(alto * mv)},1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    cuerpo = "".join(f"Dialogue: 0,{_ass_t(a)},{_ass_t(b)},Base,,0,0,0,,{t}\n" for a, b, t in lineas)
    salida = Path(salida) if salida else Path(transcripcion).with_suffix(f".{estilo}.ass")
    salida.write_text(cab + cuerpo, encoding="utf-8")
    return {"salida": str(salida), "eventos": len(lineas), "fuente": fuente}


def quemar_subtitulos(video, ass, salida=None, crf=20):
    """Pone los subtítulos .ass (o .srt) encima del video, con las fuentes de Ónix."""
    salida = salida or _salida(video, "subtitulado")
    fdir = f":fontsdir='{_esc(FUENTES)}'" if FUENTES.exists() else ""
    vf = f"ass='{_esc(ass)}'{fdir}" if str(ass).lower().endswith(".ass") else f"subtitles='{_esc(ass)}'{fdir}"
    ff("-i", video, "-vf", vf, *video_args(crf), "-c:a", "copy", "-movflags", "+faststart", salida)
    return {"salida": str(salida)}


# ------------------------------------------------------------------ gráficos
def _fuente(nombre=None):
    for n in ([nombre] if nombre else []) + ["Poppins-Bold.ttf", "Montserrat.ttf", "BebasNeue-Regular.ttf"]:
        p = FUENTES / n
        if p.exists():
            return p
    for p in (Path("C:/Windows/Fonts/segoeuib.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
              Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")):
        if p.exists():
            return p
    return None


def cortinilla(texto, salida, subtexto="", dur=2.5, ancho=1920, alto=1080, fps=30, fondo="0x14161A",
               color="white", acento="0x00E5FF", fuente=None):
    """Una pantalla de título (portada, «Problema 3», cierre) con fade, texto centrado y una línea de acento.
    Trae audio en silencio para que se pueda unir con los clips sin desfasar."""
    f = _fuente(fuente)
    if not f:
        raise SystemExit("No hay fuentes: instala la edición avanzada en App › Proyectos")
    tmp = Path(tempfile.mkdtemp())
    (tmp / "t.txt").write_text(texto, encoding="utf-8")
    (tmp / "s.txt").write_text(subtexto or " ", encoding="utf-8")
    fade = min(0.5, dur / 4)
    alfa = f"if(lt(t,{fade}),t/{fade},if(gt(t,{dur - fade}),({dur}-t)/{fade},1))"
    t1 = round(alto * 0.085)
    t2 = round(alto * 0.035)
    vf = (f"drawtext=fontfile='{_esc(f)}':textfile='{_esc(tmp / 't.txt')}':fontsize={t1}:fontcolor={color}:"
          f"x=(w-text_w)/2:y=(h-text_h)/2-{t2}:alpha='{alfa}',"
          f"drawbox=x=(iw-{round(ancho * 0.08)})/2:y=ih/2+{round(t1 * 0.45)}:w={round(ancho * 0.08)}:h={max(4, alto // 180)}"
          f":color={acento}@1:t=fill,"
          f"drawtext=fontfile='{_esc(f)}':textfile='{_esc(tmp / 's.txt')}':fontsize={t2}:fontcolor={color}@0.8:"
          f"x=(w-text_w)/2:y=h/2+{round(t1 * 0.45) + t2}:alpha='{alfa}'")
    try:
        ff("-f", "lavfi", "-i", f"color=c={fondo}:s={ancho}x{alto}:r={fps}:d={dur}",
           "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo", "-t", str(dur), "-vf", vf,
           *video_args(18), *audio_args(), "-shortest", "-movflags", "+faststart", salida)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"salida": str(salida), "duracion": dur}


def cintillo(video, texto, salida=None, crf=20, fuente=None, posicion="abajo-izq"):
    """Un letrero (lower third) con fondo semitransparente: «Problema 2 · Simulación en Proteus»."""
    salida = salida or _salida(video, "cintillo")
    f = _fuente(fuente)
    i = info(video)
    tmp = Path(tempfile.mkdtemp())
    (tmp / "t.txt").write_text(texto, encoding="utf-8")
    tam = max(18, round(i["alto"] * 0.032))
    x = "w*0.04" if "izq" in posicion else "(w-text_w)/2"
    y = "h-text_h-h*0.06" if "abajo" in posicion else "h*0.06"
    vf = (f"drawtext=fontfile='{_esc(f)}':textfile='{_esc(tmp / 't.txt')}':fontsize={tam}:fontcolor=white:"
          f"box=1:boxcolor=0x000000@0.55:boxborderw={round(tam * 0.5)}:x={x}:y={y}")
    try:
        ff("-i", video, "-vf", vf, *video_args(crf), "-c:a", "copy", "-movflags", "+faststart", salida)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"salida": str(salida)}


# ------------------------------------------------------------------ unir
def _normalizar(ruta, salida, ancho, alto, fps, crf=18):
    """Mismo tamaño (con barras si hace falta), fps, formato y audio estéreo 48k: así se unen sin fallas."""
    i = info(ruta)
    vf = (f"scale={ancho}:{alto}:force_original_aspect_ratio=decrease,pad={ancho}:{alto}:(ow-iw)/2:(oh-ih)/2:black,"
          f"fps={fps},format=yuv420p,setsar=1")
    if i["tiene_audio"]:
        ff("-i", ruta, "-vf", vf, *video_args(crf), *audio_args(192), "-af", "aresample=48000", salida)
    else:
        ff("-i", ruta, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-vf", vf, "-map", "0:v", "-map", "1:a",
           *video_args(crf), *audio_args(192), "-shortest", salida)
    return info(salida)["duracion"]


def unir(lista, salida, transicion=0.0, tipo="fade", ancho=1920, alto=1080, fps=30, crf=20):
    """Une clips en orden. transicion > 0: cruce (xfade) de esa duración en video y audio."""
    tmp = Path(tempfile.mkdtemp(dir=Path(salida).resolve().parent))
    try:
        partes, durs = [], []
        for k, r in enumerate(lista):
            p = tmp / f"p{k:03d}.mp4"
            durs.append(_normalizar(r, p, ancho, alto, fps))
            partes.append(p)
        if transicion <= 0 or len(partes) == 1:
            lst = tmp / "lista.txt"
            lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in partes), encoding="utf-8")
            ff("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", salida)
        else:
            entradas = []
            for p in partes:
                entradas += ["-i", p]
            fv, fa, off = [], [], 0.0
            vprev, aprev = "[0:v]", "[0:a]"
            for k in range(1, len(partes)):
                off += durs[k - 1] - transicion
                vo, ao = f"[v{k}]", f"[a{k}]"
                fv.append(f"{vprev}[{k}:v]xfade=transition={tipo}:duration={transicion}:offset={off:.3f}{vo}")
                fa.append(f"{aprev}[{k}:a]acrossfade=d={transicion}{ao}")
                vprev, aprev = vo, ao
            ff(*entradas, "-filter_complex", ";".join(fv + fa), "-map", vprev, "-map", aprev, *video_args(crf),
               *audio_args(192), "-movflags", "+faststart", salida)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"salida": str(salida), "duracion": round(info(salida)["duracion"], 2), "clips": len(lista)}


# ------------------------------------------------------------------ imagen
def _caras(ruta, cada=0.5, max_muestras=400):
    """[(t, centro_x_relativo)] de la cara más grande cada `cada` s (OpenCV). [] si no hay OpenCV o caras."""
    try:
        import cv2
    except ImportError:
        _avisos.append("Sin OpenCV: recorte al centro (instala la edición avanzada en App › Proyectos)")
        return []
    # detector: YuNet (mejor, si INSTALAR_VIDEO bajó el modelo) o Haar (viene con OpenCV 4); si no hay, al centro
    yunet, cas = None, None
    modelo = RECURSOS / "modelos" / "yunet.onnx"
    if modelo.exists() and hasattr(cv2, "FaceDetectorYN"):
        try:
            yunet = cv2.FaceDetectorYN.create(str(modelo), "", (320, 320), 0.7)
        except Exception:
            yunet = None
    if yunet is None:
        xml = Path(getattr(getattr(cv2, "data", None), "haarcascades", "") or ".") / "haarcascade_frontalface_default.xml"
        cas = cv2.CascadeClassifier(str(xml)) if xml.exists() else None
        if cas is None or cas.empty():
            _avisos.append("Sin detector de caras (falta el modelo YuNet): recorte al centro (instala la edición avanzada en App › Proyectos)")
            return []
    cap = cv2.VideoCapture(str(ruta))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    paso = max(1, int(round(fps * max(cada, (total / fps) / max_muestras if total else cada))))
    salida, n = [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if n % paso == 0:
            ok, img = cap.retrieve()
            if ok:
                h, w = img.shape[:2]
                esc = 480 / max(w, h)
                peq = cv2.resize(img, (int(w * esc), int(h * esc)))
                if yunet is not None:
                    yunet.setInputSize((peq.shape[1], peq.shape[0]))
                    _, det = yunet.detect(peq)
                    caras = [tuple(int(v) for v in d[:4]) for d in (det if det is not None else [])]
                else:
                    gris = cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY)
                    caras = list(cas.detectMultiScale(gris, 1.1, 5, minSize=(24, 24)))
                if len(caras):
                    x, y, cw, ch = max(caras, key=lambda c: c[2] * c[3])
                    salida.append((n / fps, (x + cw / 2) / peq.shape[1]))
        n += 1
    cap.release()
    return salida


def vertical(ruta, salida=None, ancho=1080, alto=1920, crf=20):
    """9:16 para Reels/TikTok siguiendo la cara (suavizado, sin brincos). Sin caras: al centro."""
    salida = salida or _salida(ruta, "vertical")
    i = info(ruta)
    puntos = _caras(ruta)
    cw = f"ih*{ancho}/{alto}"
    if len(puntos) >= 2:
        # suavizado: promedio móvil de ~2 s y luego tramos de 2 s con interpolación lineal
        xs = [p[1] for p in puntos]
        k = 4
        suave = [sum(xs[max(0, j - k):j + k + 1]) / len(xs[max(0, j - k):j + k + 1]) for j in range(len(xs))]
        claves, ultimo = [], -10.0
        for (t, _), x in zip(puntos, suave):
            if t - ultimo >= 2.0:
                claves.append((t, x))
                ultimo = t
        claves = claves[:80]
        expr = f"{claves[-1][1]:.4f}"
        for (t0, x0), (t1, x1) in reversed(list(zip(claves, claves[1:]))):
            expr = f"if(lt(t,{t1:.2f}),{x0:.4f}+({x1:.4f}-{x0:.4f})*(t-{t0:.2f})/{max(0.01, t1 - t0):.2f},{expr})"
        expr = f"if(lt(t,{claves[0][0]:.2f}),{claves[0][1]:.4f},{expr})"
        x = f"max(0,min(iw-{cw},({expr})*iw-{cw}/2))"
        modo = "cara"
    else:
        x = f"(iw-{cw})/2"
        modo = "centro"
    vf = f"crop={cw}:ih:'{x}':0,scale={ancho}:{alto},setsar=1"
    if i["ancho"] and i["alto"] and i["ancho"] / i["alto"] < ancho / alto:      # ya es angosto: rellena arriba/abajo
        vf = (f"split[a][b];[a]scale={ancho}:{alto}:force_original_aspect_ratio=increase,crop={ancho}:{alto},"
              f"boxblur=20[f];[b]scale={ancho}:{alto}:force_original_aspect_ratio=decrease[c];[f][c]overlay=(W-w)/2:(H-h)/2")
        modo = "fondo_desenfocado"
    ff("-i", ruta, "-vf", vf, *video_args(crf), "-c:a", "copy", "-movflags", "+faststart", salida)
    return {"salida": str(salida), "modo": modo, "muestras_cara": len(puntos)}


def estabilizar(ruta, salida=None, suavizado=12, crf=20):
    """Quita la temblorina: vid.stab en dos pasadas si el ffmpeg lo trae; si no, deshake."""
    salida = salida or _salida(ruta, "estable")
    disp = filtros_disponibles()
    if {"vidstabdetect", "vidstabtransform"} <= disp:
        trf = Path(tempfile.mkdtemp()) / "mov.trf"
        try:
            ff("-i", ruta, "-vf", f"vidstabdetect=shakiness=6:accuracy=15:result='{_esc(trf)}'", "-f", "null", "-")
            ff("-i", ruta, "-vf", f"vidstabtransform=input='{_esc(trf)}':smoothing={suavizado}:zoom=1:optzoom=1,"
                                  "unsharp=5:5:0.6:3:3:0.3", *video_args(crf), "-c:a", "copy", salida)
        finally:
            shutil.rmtree(trf.parent, ignore_errors=True)
        modo = "vidstab"
    else:
        ff("-i", ruta, "-vf", "deshake", *video_args(crf), "-c:a", "copy", salida)
        modo = "deshake"
    return {"salida": str(salida), "modo": modo}


LOOKS = {
    "natural": "eq=contrast=1.06:saturation=1.12:gamma=1.0",
    "brillante": "eq=brightness=0.04:contrast=1.08:saturation=1.1",
    "calido": "colorbalance=rs=0.06:gs=0.01:bs=-0.06:rm=0.04:bm=-0.04,eq=saturation=1.08",
    "frio": "colorbalance=rs=-0.05:bs=0.06:rm=-0.03:bm=0.04,eq=saturation=1.04",
    "contraste": "curves=preset=increase_contrast",
    "bn": "hue=s=0,eq=contrast=1.15",
}


def color(ruta, salida=None, look="natural", lut=None, crf=20):
    """Corrección de color: un look de la lista (natural, brillante, calido, frio, contraste, bn, cine) o un .cube."""
    salida = salida or _salida(ruta, f"color_{look}")
    archivo = Path(lut) if lut else (LUTS / f"{look}.cube")
    if archivo.exists():
        vf = f"lut3d='{_esc(archivo)}'"
    elif look in LOOKS:
        vf = LOOKS[look]
    else:
        raise SystemExit(f"No conozco el look {look}. Hay: {', '.join(sorted(set(LOOKS) | {p.stem for p in LUTS.glob('*.cube')}))}")
    ff("-i", ruta, "-vf", vf, *video_args(crf), "-c:a", "copy", "-movflags", "+faststart", salida)
    return {"salida": str(salida), "filtro": vf}


def generar_luts(carpeta=None, n=33):
    """Deja LUTs .cube propios (sin licencias de terceros): cine (teal & orange), calido, frio, suave, bn."""
    carpeta = Path(carpeta or LUTS)
    carpeta.mkdir(parents=True, exist_ok=True)

    def norm_s(v, k):
        lo, hi = 1 / (1 + math.exp(k / 2)), 1 / (1 + math.exp(-k / 2))
        return (1 / (1 + math.exp(-k * (v - 0.5))) - lo) / (hi - lo)

    looks = {
        "cine": lambda r, g, b: _teal_orange(r, g, b, norm_s),
        "calido": lambda r, g, b: (min(1, norm_s(r, 4.5) * 1.04), norm_s(g, 4.5), norm_s(b, 4.5) * 0.93),
        "frio": lambda r, g, b: (norm_s(r, 4.5) * 0.95, norm_s(g, 4.5), min(1, norm_s(b, 4.5) * 1.05)),
        "suave": lambda r, g, b: tuple(0.04 + 0.92 * norm_s(c, 3.5) for c in (r, g, b)),
        "bn_cine": lambda r, g, b: (lambda y: (y, y, y))(norm_s(0.2126 * r + 0.7152 * g + 0.0722 * b, 6)),
    }
    hechos = []
    for nombre, f in looks.items():
        lineas = [f'TITLE "Onix {nombre}"', f"LUT_3D_SIZE {n}"]
        for bi in range(n):
            for gi in range(n):
                for ri in range(n):
                    r, g, b = (x / (n - 1) for x in (ri, gi, bi))
                    o = f(r, g, b)
                    lineas.append(" ".join(f"{max(0.0, min(1.0, c)):.6f}" for c in o))
        (carpeta / f"{nombre}.cube").write_text("\n".join(lineas) + "\n", encoding="ascii")
        hechos.append(nombre)
    return {"carpeta": str(carpeta), "luts": hechos}


def _teal_orange(r, g, b, norm_s):
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    t = norm_s(y, 5)                                       # contraste
    sombra, luz = (0.0, 0.05, 0.08), (0.08, 0.03, -0.06)   # sombras hacia azul verdoso, luces hacia naranja
    w = t
    out = []
    for c, s, l in zip((r, g, b), sombra, luz):
        v = c + (t - y)                                    # mismo contraste, color original
        v += s * (1 - w) * 0.6 + l * w * 0.6
        out.append(v)
    m = sum(out) / 3
    return tuple(m + (v - m) * 1.08 for v in out)          # un poco más de saturación


# ------------------------------------------------------------------ análisis
def escenas(ruta, umbral=None):
    """Tiempos donde cambia la escena (PySceneDetect si está; si no, ffmpeg)."""
    try:
        from scenedetect import AdaptiveDetector, detect
        lista = detect(str(ruta), AdaptiveDetector(**({"adaptive_threshold": umbral} if umbral else {})))
        seg = lambda x: float(getattr(x, "seconds", None) if not callable(getattr(x, "seconds", None))
                              and getattr(x, "seconds", None) is not None else x.get_seconds())
        return {"escenas": [(round(seg(a), 2), round(seg(b), 2)) for a, b in lista],
                "metodo": "pyscenedetect"}
    except ImportError:
        pass
    r = ff("-i", ruta, "-an", "-vf", f"select='gt(scene,{umbral or 0.3})',showinfo", "-f", "null", "-", ver=True)
    cortes = [float(m.group(1)) for m in re.finditer(r"pts_time:([\d.]+)", r.stderr or "")]
    dur = info(ruta)["duracion"]
    bordes = [0.0] + cortes + [dur]
    return {"escenas": [(round(a, 2), round(b, 2)) for a, b in zip(bordes, bordes[1:]) if b - a > 0.2],
            "metodo": "ffmpeg"}


def frames(ruta, carpeta, tiempos=None, cada=None, prefijo="frame", ancho=None, calidad=2):
    """Saca cuadros como JPG en los tiempos dados (s) o cada N s. Para fotos de evidencia o para revisar."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    dur = info(ruta)["duracion"]
    if not tiempos:
        cada = cada or max(1.0, dur / 12)
        tiempos = [round(min(dur - 0.05, t * cada + cada / 2), 2) for t in range(int(dur // cada) or 1)]
    hechos = []
    for t in tiempos:
        sal = carpeta / f"{prefijo}_{int(float(t) * 100):07d}.jpg"
        vf = ["-vf", f"scale={ancho}:-2"] if ancho else []
        ff("-ss", f"{float(t):.3f}", "-i", ruta, "-frames:v", "1", *vf, "-q:v", str(calidad), sal)
        hechos.append({"t": float(t), "archivo": str(sal)})
    return {"frames": hechos}


def hoja_de_contacto(ruta, salida, n=12, columnas=4):
    """Una sola imagen con n cuadros repartidos en todo el video (para revisar de un vistazo)."""
    dur = info(ruta)["duracion"]
    filas = math.ceil(n / columnas)
    paso = max(0.1, dur / n)
    ff("-i", ruta, "-vf", f"fps=1/{paso:.3f},scale=480:-2,drawtext=text='%{{pts\\:hms}}':x=8:y=8:fontcolor=white:"
                         f"box=1:boxcolor=black@0.5,tile={columnas}x{filas}", "-frames:v", "1", "-q:v", "3", salida)
    return {"salida": str(salida)}


def revisar(ruta, carpeta=None, objetivo=-16.0):
    """Revisión de calidad antes de entregar: duración y sincronía, cuadros negros o congelados, volumen (LUFS) y
    picos, y una hoja con cuadros de todo el video para mirarla. Regresa avisos concretos."""
    i = info(ruta)
    avisos = []
    if i["tiene_audio"] and i["duracion_audio"] and i["duracion_video"] and \
            abs(i["duracion_audio"] - i["duracion_video"]) > 0.3:
        avisos.append(f"Audio y video no duran lo mismo ({i['duracion_audio']:.2f} vs {i['duracion_video']:.2f} s)")
    r = ff("-i", ruta, "-an", "-vf", "blackdetect=d=0.6:pix_th=0.08,freezedetect=n=-60dB:d=2", "-f", "null", "-",
           ver=True)
    negros = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", r.stderr or "")]
    congelados = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r.stderr or "")]
    if negros:
        avisos.append("Pantalla negra en: " + ", ".join(f"{_mmss(a)}-{_mmss(b)}" for a, b in negros[:8]))
    if congelados:
        avisos.append("Imagen congelada (≥2 s) desde: " + ", ".join(_mmss(t) for t in congelados[:8]) +
                      " (normal en cortinillas o capturas fijas)")
    volumen = None
    if i["tiene_audio"]:
        r = ff("-i", ruta, "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-", ver=True)
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr or "", re.S)
        if m:
            med = json.loads(m.group(0))
            volumen = {"lufs": float(med["input_i"]), "pico_db": float(med["input_tp"]), "rango": float(med["input_lra"])}
            if abs(volumen["lufs"] - objetivo) > 2:
                avisos.append(f"Volumen {volumen['lufs']:.1f} LUFS (objetivo {objetivo}): usa loudnorm_2pasos")
            if volumen["pico_db"] > -0.5:
                avisos.append(f"Picos de audio a {volumen['pico_db']:.1f} dB: pueden tronar")
        r = ff("-i", ruta, "-vn", "-af", "silencedetect=noise=-50dB:d=4", "-f", "null", "-", ver=True)
        mudos = re.findall(r"silence_start: ([\d.]+)", r.stderr or "")
        if mudos:
            avisos.append("Sin sonido ≥4 s desde: " + ", ".join(_mmss(float(t)) for t in mudos[:8]))
    else:
        avisos.append("El video no trae audio")
    hoja = None
    if carpeta:
        Path(carpeta).mkdir(parents=True, exist_ok=True)
        hoja = hoja_de_contacto(ruta, Path(carpeta) / (Path(ruta).stem + "_revision.jpg"))["salida"]
    return {"info": i, "volumen": volumen, "negros": negros, "congelados": congelados, "avisos": avisos,
            "hoja": hoja, "ok": not [a for a in avisos if "normal en" not in a]}


def miniatura(ruta, salida, t=None, titulo=None, ancho=1280, alto=720):
    """Miniatura 16:9: el cuadro más representativo (o el del segundo t) con título grande opcional."""
    f = _fuente("Poppins-Bold.ttf")
    tmp = Path(tempfile.mkdtemp())
    try:
        filtros = [] if t is not None else ["thumbnail=120"]
        filtros.append(f"scale={ancho}:{alto}:force_original_aspect_ratio=increase,crop={ancho}:{alto}")
        if titulo and f:
            (tmp / "t.txt").write_text(titulo, encoding="utf-8")
            filtros.append(f"drawtext=fontfile='{_esc(f)}':textfile='{_esc(tmp / 't.txt')}':fontsize={round(alto * 0.11)}:"
                           f"fontcolor=white:borderw={round(alto * 0.008)}:bordercolor=black:x=(w-text_w)/2:y=h*0.72")
        args = (["-ss", str(t)] if t is not None else []) + ["-i", ruta, "-vf", ",".join(filtros), "-frames:v", "1",
                                                               "-q:v", "2", salida]
        ff(*args)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"salida": str(salida)}


# ------------------------------------------------------------------ exportar
DESTINOS = {
    "youtube": {"ancho": 1920, "alto": 1080, "fps_max": 60, "crf": 18, "audio": 192, "lufs": -14.0},
    "reels": {"ancho": 1080, "alto": 1920, "fps_max": 30, "crf": 20, "audio": 160, "lufs": -14.0},
    "clase": {"ancho": 1920, "alto": 1080, "fps_max": 30, "fps": 30, "crf": 20, "audio": 160, "lufs": -16.0},
    "whatsapp": {"ancho": 1280, "alto": 720, "fps_max": 30, "mb": 15.5, "audio": 96, "lufs": -16.0},
}


def exportar(ruta, destino, salida=None):
    """Versión final para un destino: youtube (1080p, -14 LUFS), reels (vertical 1080x1920), clase (1080p30,
    -16 LUFS, lo que piden en la escuela) o whatsapp (cabe en 16 MB)."""
    if destino not in DESTINOS:
        raise SystemExit(f"Destinos: {', '.join(DESTINOS)}")
    c = DESTINOS[destino]
    salida = Path(salida or _salida(ruta, destino))
    i = info(ruta)
    origen = ruta
    tmp = Path(tempfile.mkdtemp(dir=salida.resolve().parent))
    try:
        if destino == "reels" and i["ancho"] > i["alto"]:
            origen = vertical(ruta, tmp / "v.mp4")["salida"]
            i = info(origen)
        fps = c.get("fps") or min(c["fps_max"], round(i["fps"] or 30))
        vf = (f"scale={c['ancho']}:{c['alto']}:force_original_aspect_ratio=decrease,"
              f"pad={c['ancho']}:{c['alto']}:(ow-iw)/2:(oh-ih)/2:black,fps={fps},format=yuv420p,setsar=1")
        normal = tmp / "a.mp4"
        if i["tiene_audio"]:
            loudnorm_2pasos(origen, normal, c["lufs"])
            origen = normal
        if destino == "whatsapp":
            dur = max(1.0, i["duracion"])
            kbps = int((c["mb"] * 8 * 1024 * 1024 / dur) / 1000 * 0.94) - c["audio"]
            if kbps < 250:
                vf = vf.replace("1280:720", "854:480").replace(f"pad=1280:720", "pad=854:480")
            kbps = max(120, min(kbps, 4500 if "1280" in vf else 2000))   # corto: no hace falta llenar los 16 MB
            pase = tmp / "pase"
            ff("-i", origen, "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-b:v", f"{kbps}k", "-pass", "1",
               "-passlogfile", pase, "-an", "-f", "mp4", os.devnull)
            ff("-i", origen, "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-b:v", f"{kbps}k", "-pass", "2",
               "-passlogfile", pase, "-pix_fmt", "yuv420p", *audio_args(c["audio"]), "-movflags", "+faststart", salida)
        else:
            ff("-i", origen, "-vf", vf, *video_args(c["crf"], rapido=destino != "youtube"),
               *(audio_args(c["audio"]) if i["tiene_audio"] else []), "-movflags", "+faststart", salida)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    f = info(salida)
    return {"salida": str(salida), "destino": destino, "mb": round(f["bytes"] / 1048576, 2),
            "duracion": round(f["duracion"], 2), "resolucion": f"{f['ancho']}x{f['alto']}", "fps": f["fps"]}


# ------------------------------------------------------------------ qué hay
def herramientas():
    """Qué hay en esta compu para editar (lo usa Ónix para la tarjeta y el agente para saber qué puede)."""
    r = {"ffmpeg": bool(shutil.which("ffmpeg")) or _hay(lambda: _exe("ffmpeg")),
         "ffprobe": _hay(lambda: _exe("ffprobe"))}
    if r["ffmpeg"]:
        d = filtros_disponibles()
        r.update(vidstab="vidstabtransform" in d, rnnoise=("arnndn" in d) and RNNOISE.exists(), subtitulos="ass" in d,
                 drawtext="drawtext" in d, xfade="xfade" in d, codificador=codificador())
    for mod, clave in (("faster_whisper", "whisper"), ("cv2", "opencv"), ("scenedetect", "scenedetect")):
        try:
            __import__(mod)
            r[clave] = True
        except Exception:
            r[clave] = False
    r["auto_editor"] = bool(shutil.which("auto-editor"))
    r["fuentes"] = sorted(p.name for p in FUENTES.glob("*.ttf")) if FUENTES.exists() else []
    r["luts"] = sorted(p.stem for p in LUTS.glob("*.cube")) if LUTS.exists() else []
    r["modelos_whisper"] = sorted(p.name for p in MODELOS_WHISPER.iterdir() if (p / "model.bin").exists()) \
        if MODELOS_WHISPER.exists() else []
    try:
        import ctranslate2
        r["gpu_whisper"] = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        r["gpu_whisper"] = False
    return r


def _hay(f):
    try:
        f()
        return True
    except SystemExit:
        return False


# ------------------------------------------------------------------ línea de comandos
def _tramos(texto):
    """'0-12.5,20.3-40' o un .json [[a,b],...]"""
    p = Path(texto)
    if p.suffix == ".json" and p.exists():
        return [tuple(map(float, x)) for x in json.loads(p.read_text(encoding="utf-8"))]
    return [tuple(float(x) for x in par.split("-", 1)) for par in texto.split(",") if par.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="herramientas_video", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("info"); s.add_argument("ruta")
    s = sub.add_parser("herramientas")
    s = sub.add_parser("transcribir"); s.add_argument("ruta"); s.add_argument("--salida"); s.add_argument("--modelo", default="small"); s.add_argument("--idioma", default="es")
    s = sub.add_parser("silencios"); s.add_argument("ruta"); s.add_argument("--db", type=float, default=-35); s.add_argument("--min", type=float, default=0.6)
    s = sub.add_parser("quitar_silencios"); s.add_argument("ruta"); s.add_argument("--salida"); s.add_argument("--db", type=float, default=-35); s.add_argument("--min", type=float, default=0.8); s.add_argument("--margen", type=float, default=0.25)
    s = sub.add_parser("cortar", help="deja solo los tramos: '0-12.5,20-40' o tramos.json"); s.add_argument("ruta"); s.add_argument("tramos"); s.add_argument("salida")
    s = sub.add_parser("audio_pro"); s.add_argument("ruta"); s.add_argument("--salida"); s.add_argument("--lufs", type=float, default=-16); s.add_argument("--sin_ruido", action="store_true")
    s = sub.add_parser("loudnorm"); s.add_argument("ruta"); s.add_argument("--salida"); s.add_argument("--lufs", type=float, default=-16)
    s = sub.add_parser("musica"); s.add_argument("video"); s.add_argument("cancion"); s.add_argument("--salida"); s.add_argument("--volumen", type=float, default=0.18); s.add_argument("--sin_ducking", action="store_true")
    s = sub.add_parser("subtitulos", help="transcripcion.json -> .ass con estilo"); s.add_argument("transcripcion"); s.add_argument("--salida"); s.add_argument("--estilo", default="clasico", choices=sorted(ESTILOS)); s.add_argument("--ancho", type=int, default=1920); s.add_argument("--alto", type=int, default=1080)
    s = sub.add_parser("quemar"); s.add_argument("video"); s.add_argument("subs"); s.add_argument("--salida")
    s = sub.add_parser("cortinilla"); s.add_argument("texto"); s.add_argument("salida"); s.add_argument("--sub", default=""); s.add_argument("--dur", type=float, default=2.5); s.add_argument("--ancho", type=int, default=1920); s.add_argument("--alto", type=int, default=1080); s.add_argument("--fuente")
    s = sub.add_parser("cintillo"); s.add_argument("video"); s.add_argument("texto"); s.add_argument("--salida"); s.add_argument("--posicion", default="abajo-izq")
    s = sub.add_parser("unir"); s.add_argument("salida"); s.add_argument("clips", nargs="+"); s.add_argument("--transicion", type=float, default=0); s.add_argument("--tipo", default="fade"); s.add_argument("--ancho", type=int, default=1920); s.add_argument("--alto", type=int, default=1080); s.add_argument("--fps", type=int, default=30)
    s = sub.add_parser("vertical"); s.add_argument("ruta"); s.add_argument("--salida")
    s = sub.add_parser("estabilizar"); s.add_argument("ruta"); s.add_argument("--salida")
    s = sub.add_parser("color"); s.add_argument("ruta"); s.add_argument("--salida"); s.add_argument("--look", default="natural"); s.add_argument("--lut")
    s = sub.add_parser("luts"); s.add_argument("--carpeta")
    s = sub.add_parser("escenas"); s.add_argument("ruta"); s.add_argument("--umbral", type=float)
    s = sub.add_parser("frames"); s.add_argument("ruta"); s.add_argument("carpeta"); s.add_argument("--t", help="tiempos en s separados por coma"); s.add_argument("--cada", type=float); s.add_argument("--prefijo", default="frame")
    s = sub.add_parser("hoja"); s.add_argument("ruta"); s.add_argument("salida"); s.add_argument("--n", type=int, default=12)
    s = sub.add_parser("revisar"); s.add_argument("ruta"); s.add_argument("--carpeta"); s.add_argument("--lufs", type=float, default=-16)
    s = sub.add_parser("miniatura"); s.add_argument("ruta"); s.add_argument("salida"); s.add_argument("--t", type=float); s.add_argument("--titulo")
    s = sub.add_parser("exportar"); s.add_argument("ruta"); s.add_argument("destino", choices=sorted(DESTINOS)); s.add_argument("--salida")
    a = ap.parse_args(argv)
    c = a.cmd
    if c == "info": r = info(a.ruta)
    elif c == "herramientas": r = herramientas()
    elif c == "transcribir": r = transcribir(a.ruta, a.salida, a.modelo, a.idioma)
    elif c == "silencios": r = {"silencios": silencios(a.ruta, a.db, a.min)}
    elif c == "quitar_silencios": r = quitar_silencios(a.ruta, a.salida, a.db, a.min, a.margen)
    elif c == "cortar": r = cortar(a.ruta, _tramos(a.tramos), a.salida)
    elif c == "audio_pro": r = audio_pro(a.ruta, a.salida, a.lufs, ruido=not a.sin_ruido)
    elif c == "loudnorm": r = loudnorm_2pasos(a.ruta, a.salida, a.lufs)
    elif c == "musica": r = musica(a.video, a.cancion, a.salida, a.volumen, not a.sin_ducking)
    elif c == "subtitulos": r = subtitulos_ass(a.transcripcion, a.salida, a.estilo, a.ancho, a.alto)
    elif c == "quemar": r = quemar_subtitulos(a.video, a.subs, a.salida)
    elif c == "cortinilla": r = cortinilla(a.texto, a.salida, a.sub, a.dur, a.ancho, a.alto, fuente=a.fuente)
    elif c == "cintillo": r = cintillo(a.video, a.texto, a.salida, posicion=a.posicion)
    elif c == "unir": r = unir(a.clips, a.salida, a.transicion, a.tipo, a.ancho, a.alto, a.fps)
    elif c == "vertical": r = vertical(a.ruta, a.salida)
    elif c == "estabilizar": r = estabilizar(a.ruta, a.salida)
    elif c == "color": r = color(a.ruta, a.salida, a.look, a.lut)
    elif c == "luts": r = generar_luts(a.carpeta)
    elif c == "escenas": r = escenas(a.ruta, a.umbral)
    elif c == "frames": r = frames(a.ruta, a.carpeta, [float(x) for x in a.t.split(",")] if a.t else None, a.cada, a.prefijo)
    elif c == "hoja": r = hoja_de_contacto(a.ruta, a.salida, a.n)
    elif c == "revisar": r = revisar(a.ruta, a.carpeta, a.lufs)
    elif c == "miniatura": r = miniatura(a.ruta, a.salida, a.t, a.titulo)
    elif c == "exportar": r = exportar(a.ruta, a.destino, a.salida)
    else:
        ap.error("comando desconocido")
    if _avisos:
        r = {**r, "avisos_herramienta": _avisos} if isinstance(r, dict) else {"resultado": r, "avisos_herramienta": _avisos}
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
