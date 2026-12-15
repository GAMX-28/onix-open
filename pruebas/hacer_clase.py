r"""Arma una clase de prueba con voces de Microsoft.
Primero intenta las voces en línea (Jorge y Dalia, las de Ónix). Si no hay conexión a Microsoft (Wi-Fi de hotel,
firewall), usa las voces de Windows que ya trae tu PC, sin internet. Sale en esta misma carpeta.

    & "C:\dev\onix\.venv\Scripts\python.exe" "C:\dev\onix\pruebas\hacer_clase.py"
"""
import asyncio
import subprocess
import tempfile
import wave
from pathlib import Path

GUION = """P|Buenos días a todos. Hoy en Implementación de Internet de las Cosas vamos a ver dos protocolos muy importantes para mandar datos desde los sensores: MQTT y CoAP.
P|Empecemos con MQTT. MQTT funciona con un modelo de publicación y suscripción. Hay un servidor central que se llama broker. Los sensores publican mensajes en un tema, por ejemplo casa, sala, temperatura, y los que estén suscritos a ese tema reciben el mensaje.
P|La ventaja de MQTT es que el sensor no necesita saber quién va a leer el dato. Solo lo manda al broker. Además MQTT corre sobre TCP, así que la conexión es confiable.
P|MQTT tiene tres niveles de calidad de servicio. QoS cero significa que el mensaje se manda una sola vez y no se confirma. QoS uno asegura que llegue al menos una vez, pero puede llegar repetido. Y QoS dos asegura que llegue exactamente una vez, aunque es el más lento.
A|Profe, ¿entonces cuál conviene usar en un sensor con batería?
P|Muy buena pregunta. Para un sensor con batería normalmente conviene CoAP, y les explico por qué.
P|CoAP es un protocolo tipo REST, parecido a HTTP, pero mucho más ligero. Usa métodos como GET, POST, PUT y DELETE. La diferencia es que CoAP corre sobre UDP en lugar de TCP, así que no tiene que mantener una conexión abierta todo el tiempo. Eso ahorra mucha energía.
P|CoAP también tiene mensajes confirmables y no confirmables. Un mensaje confirmable espera una respuesta de que llegó, y si no llega, lo vuelve a mandar.
P|En resumen: MQTT es mejor cuando tienen muchos dispositivos que necesitan enterarse de los mismos datos, y una red estable. CoAP es mejor para dispositivos muy chiquitos, con poca batería y redes con pérdidas.
A|¿Y esto viene en el examen?
P|Sí, esto entra en el examen parcial, que es el martes veinte de octubre a las nueve de la mañana. Estudien sobre todo la diferencia entre TCP y UDP y los niveles de QoS de MQTT.
P|De tarea, para el viernes diecisiete de octubre, me entregan un diagrama de la arquitectura de su proyecto, indicando qué protocolo van a usar entre el sensor y la nube, y por qué lo eligieron.
P|Algo que mucha gente confunde: el broker no guarda los mensajes para siempre. Si un cliente no está conectado, por defecto se pierde el mensaje, a menos que se use la opción de mensaje retenido o una sesión persistente.
A|Profe, ¿podemos usar los dos protocolos en el mismo proyecto?
P|Claro que sí. De hecho es muy común. Por ejemplo, los sensores pueden hablar con un gateway usando CoAP, y el gateway manda todo a la nube con MQTT. Eso se llama una arquitectura híbrida.
P|Para la próxima clase vamos a conectar un ESP treinta y dos a un broker de prueba. Traigan su placa y su cable. Es todo por hoy, gracias."""
AQUI = Path(__file__).resolve().parent
LINEAS = [l.split("|", 1) for l in GUION.strip().splitlines() if "|" in l]


async def _una(texto, voz, velocidad):
    import edge_tts
    datos = b""
    async for parte in edge_tts.Communicate(texto, voz, rate=velocidad).stream():
        if parte["type"] == "audio":
            datos += parte["data"]
    return datos


def en_linea():
    voces = {"P": ("es-MX-JorgeNeural", "+0%"), "A": ("es-MX-DaliaNeural", "+6%")}
    trozos = []
    for i, (quien, texto) in enumerate(LINEAS, 1):
        print(f"{i}/{len(LINEAS)} {'profe' if quien == 'P' else 'alumna'} (voz en línea)", flush=True)
        trozos.append(asyncio.run(asyncio.wait_for(_una(texto, *voces.get(quien, voces["P"])), 20)))
    salida = AQUI / "Clase de prueba IoT - MQTT y CoAP (voz Microsoft).mp3"
    salida.write_bytes(b"".join(trozos))
    return salida


def de_windows():
    """Las voces que trae Windows (System.Speech): sin internet. Profe y alumna con voces distintas si hay."""
    tmp = Path(tempfile.mkdtemp(prefix="clase-"))
    for i, (quien, texto) in enumerate(LINEAS):
        (tmp / f"{i:02d}.txt").write_text(f"{quien}|{texto}", encoding="utf-8")
    ps = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$es = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | ForEach-Object { $_.VoiceInfo }
if (-not $es) { Write-Output 'SIN-VOCES'; exit 1 }
$hombre = ($es | Where-Object { $_.Gender -eq 'Male' } | Select-Object -First 1)
$mujer = ($es | Where-Object { $_.Gender -eq 'Female' } | Select-Object -First 1)
if (-not $hombre) { $hombre = $es[0] }
if (-not $mujer) { $mujer = $es[-1] }
Write-Output ("Voces: " + $hombre.Name + " / " + $mujer.Name)
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
Get-ChildItem -Path '""" + str(tmp) + r"""' -Filter *.txt | Sort-Object Name | ForEach-Object {
  $t = Get-Content -Raw -Encoding UTF8 $_.FullName
  $q, $txt = $t.Split('|', 2)
  if ($q -eq 'A') { $s.SelectVoice($mujer.Name); $s.Rate = 1 } else { $s.SelectVoice($hombre.Name); $s.Rate = 0 }
  $s.SetOutputToWaveFile(($_.FullName -replace '\.txt$', '.wav'), $fmt)
  $s.Speak($txt)
  $s.SetOutputToNull()
  Write-Output ("Listo " + $_.Name)
}
"""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    print(r.stdout.strip())
    if "SIN-VOCES" in r.stdout or r.returncode:
        raise RuntimeError("Windows no tiene voces en español instaladas: Configuración > Hora e idioma > Voz > Agregar voces > Español (México)")
    salida = AQUI / "Clase de prueba IoT - MQTT y CoAP (voz Windows).wav"
    pausa = None
    with wave.open(str(salida), "wb") as fuera:
        for i in range(len(LINEAS)):
            with wave.open(str(tmp / f"{i:02d}.wav"), "rb") as w:
                if i == 0:
                    fuera.setparams(w.getparams())
                    pausa = b"\x00\x00" * int(w.getframerate() * 0.6)
                fuera.writeframes(w.readframes(w.getnframes()))
                fuera.writeframes(pausa)
    return salida


try:
    s = en_linea()
except Exception as e:
    print(f"No conecta con las voces en línea de Microsoft ({e.__class__.__name__}), uso las de Windows...", flush=True)
    s = de_windows()
print("Listo:", s)
