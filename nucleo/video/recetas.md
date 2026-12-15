# Manual de edición de Ónix

En los comandos de abajo, **HV** significa este comando (escríbelo completo, con las comillas): `{HV}`.
Corre `python HV -h` para ver todo. Cada comando imprime un JSON y no sale a
internet. Primero corre `python HV herramientas` para saber qué hay en esta compu: el codificador (NVIDIA, Apple o
CPU), si hay vid.stab, el modelo de ruido, OpenCV, PySceneDetect, las fuentes y los LUTs. Si falta algo, usa la
alternativa que te dé el ayudante y anótalo en resultado.json.

## Flujo profesional (en este orden)

1. **Organiza.** `python HV info <video>` de cada archivo (duración, resolución, fps, rotación y si trae audio). Pon
   los intermedios en `salida/tmp/` y bórralos al final. Nunca edites los originales.
2. **Transcribe.** `python HV transcribir <video> --modelo small`. Con muchos videos o audio malo usa `--modelo medium`
   si está en `herramientas`. Deja `.json` (con tiempos por palabra), `.srt` y `.txt` con `[mm:ss]`. Lee el `.txt`
   completo. Las `palabras_dudosas` son las que Whisper no oyó bien: revísalas contra el contexto.
3. **Identifica y elige tomas.** No te fíes del nombre del archivo: usa lo que se dice y lo que se ve
   (`python HV frames <video> fr --t 12,30.5` y mira las imágenes). Para videos con cambios de escena:
   `python HV escenas <video>`. Haz una tabla: archivo, qué es, toma, bien/mal y por qué (minuto, lo que dijo contra
   lo correcto). Escoge la mejor toma de cada cosa.
4. **Corta.**
   - Quitar silencios: `python HV quitar_silencios <video> --min 0.8 --margen 0.25`.
   - Dejar tramos exactos: `python HV cortar <video> "3.2-41.8,55-80.4" out.mp4`.
   - Saca los tiempos de la transcripción. Corta **en pausas, nunca a media palabra**: usa el `f` de la última palabra
     + 0.15 s y el `i` de la siguiente − 0.15 s.
   - El corte recodifica y mantiene audio y video juntos.
5. **Audio.**
   - Voz: `python HV audio_pro <video>`. Hace highpass, RNNoise (o afftdn), compresor, de-esser y loudnorm en dos
     pasadas a −16 LUFS.
   - Solo volumen parejo: `python HV loudnorm <video> --lufs -16`.
   - Música de fondo (solo si el usuario la da): `python HV musica <video> <cancion> --volumen 0.15`. Baja sola
     cuando hablan.
6. **Imagen.**
   - Si tiembla: `python HV estabilizar <video>`.
   - Color: `python HV color <video> --look natural`. Los looks son natural, brillante, calido, frio, contraste y bn,
     más los LUTs cine, calido, frio, suave y bn_cine.
   - Aplica el mismo look a todos los clips de una pieza.
   - Para capturas de pantalla (Proteus, código) no toques el color.
7. **Gráficos.**
   - Portada o cortinilla: `python HV cortinilla "Problema 3" P3.mp4 --sub "Detector de copiadora" --dur 2`. Ya trae
     audio en silencio, así que se une sin desfase.
   - Letrero abajo: `python HV cintillo <video> "Problema 3 · Implementación física"`.
   - Miniatura: `python HV miniatura <video> mini.jpg --titulo "..."`.
8. **Subtítulos.**
   - `python HV subtitulos <video>_transcripcion.json --estilo clasico` (o `reels` en vertical con
     `--ancho 1080 --alto 1920`, `clase` o `grande`).
   - Revisa y corrige el texto del `.ass` (nombres, términos técnicos).
   - Luego `python HV quemar <video> subs.ass`.
9. **Une.** `python HV unir final.mp4 portada.mp4 p1.mp4 p2.mp4 cierre.mp4 --transicion 0.4`. Normaliza todo a
   1920x1080 a 30 fps con barras si hace falta; sin `--transicion` hace corte directo. Para vertical:
   `--ancho 1080 --alto 1920`.
10. **Exporta.** `python HV exportar final.mp4 clase` (o `youtube`, `reels`, `whatsapp`). Si el usuario pidió un
    formato exacto (crf, fps, codec), respétalo aunque no sea el del destino.
11. **Revisa SIEMPRE antes de decir que quedó.** `python HV revisar final.mp4 --carpeta salida/revision`:
    - Mira la hoja de contacto (`_revision.jpg`) y los frames de cada sección con la herramienta de leer imágenes.
    - Confirma duración, sincronía, que no haya negros ni silencios largos sin querer, y volumen a ±1 LUFS del
      objetivo.
    - Si algo falla, corrígelo y vuelve a revisar.

## Reglas

- Nunca cortes a media frase ni a media palabra. Ante la duda, deja 0.2 s más.
- Audio y video siempre juntos. Si `revisar` dice que no duran lo mismo, arréglalo antes de entregar.
- Un solo look, una sola fuente y un solo estilo de letrero por pieza. Textos cortos y sin faltas de ortografía.
- Volumen: −16 LUFS para clase, Drive y WhatsApp; −14 para YouTube y Reels. Pico máximo −1.5 dB.
- Fotos de evidencia (LED prendido o apagado, una pantalla): `frames` en el instante en que ya cambió y se ve
  completo. JPG horizontal, mira cada una y repite si salió movida.
- Si una toma está mal y no hay otra buena, NO la maquilles: dilo en resultado.json con qué hay que regrabar.

## Exportación por destino (lo hace `exportar`)

| Destino | Tamaño | fps | Video | Audio | Volumen |
|---|---|---|---|---|---|
| youtube | 1920x1080 | igual al original (máx 60) | H.264 crf 18 | AAC 192k | −14 LUFS |
| reels / TikTok | 1080x1920 (recorta siguiendo la cara si viene horizontal) | 30 | crf 20 | AAC 160k | −14 LUFS |
| clase / Drive | 1920x1080 | 30 | crf 20 veryfast | AAC 160k | −16 LUFS |
| whatsapp | 1280x720 (854x480 si es largo) | 30 | 2 pasadas a la medida para pesar menos de 16 MB | AAC 96k | −16 LUFS |

## Si algo sale mal

- **«No encontré ffmpeg» o falta una herramienta:** anótalo en resultado.json; el usuario corre INSTALAR_VIDEO.
- **Video del iPhone girado:** `info` lo dice en `rotacion`; ffmpeg lo endereza solo al recodificar.
- **Clips con distinto fps o tamaño:** `unir` los normaliza; no uses concat directo con `-c copy`.
- **Whisper lento:** usa `small`. Con GPU NVIDIA (`gpu_whisper: true`), `medium` va bien.
