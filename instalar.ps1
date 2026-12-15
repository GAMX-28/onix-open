param([string]$Paso = "todo")
# Instalador de Onix. El OnixSetup.exe lo corre paso por paso, escondido, con su barra y el texto de cada paso
# (-Paso python, entorno, al_dia, librerias, voz, whisper, claude, conectar, mcp, inicio). A mano (INSTALAR.bat)
# corre todo seguido en una ventana. Nada de este archivo pregunta nada: conectar la PC se hace con el instalador
# bajado desde la app (trae direccion y codigo), con la pagina del instalador o despues en Ajustes > Mi nube.
# Lo que pasa queda en instalacion.log; si un paso falla, su motivo queda en instalacion_error.txt (el
# instalador lo ensena en una ventana) y sale con codigo 1.
# "Continue": en PowerShell 5 un aviso de pip por stderr con "Stop" tumbaba el paso entero. Los errores se ven por el
# codigo de salida de cada programa
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"       # con la barra de PowerShell las descargas van lentisimo
Set-Location $PSScriptRoot
$bitacora = Join-Path $PSScriptRoot "instalacion.log"
$errorTxt = Join-Path $PSScriptRoot "instalacion_error.txt"
Remove-Item $errorTxt -ErrorAction SilentlyContinue

function Anota($texto) {
    $linea = (Get-Date -Format "yyyy-MM-dd HH:mm:ss ") + $texto
    Add-Content -Path $bitacora -Value $linea -Encoding UTF8 -ErrorAction SilentlyContinue
    if ($Paso -eq "todo") { Write-Host $texto -ForegroundColor Cyan }
}

function Falla($texto) {
    Anota "FALLO: $texto"
    Set-Content -Path $errorTxt -Value $texto -Encoding UTF8 -ErrorAction SilentlyContinue
    exit 1
}

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

function Python312 {
    try { $r = (& py -3.12 -c "import sys; print(sys.executable)") 2>$null; if ($r) { return ($r | Select-Object -Last 1).Trim() } } catch {}
    foreach ($d in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "$env:ProgramFiles\Python312\python.exe")) {
        if (Test-Path $d) { return $d }
    }
    return $null
}

function Paso-Python {
    if (Python312) { Anota "Python 3.12 ya estaba"; return }
    Anota "Instalando Python 3.12"
    try {
        winget install -e --id Python.Python.3.12 --scope user --silent --accept-source-agreements --accept-package-agreements 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
        if ($LASTEXITCODE -ne 0) {
            winget install -e --id Python.Python.3.12 --silent --accept-source-agreements --accept-package-agreements 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
        }
    } catch { Anota "winget: $_" }
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not (Python312)) {
        Falla "No se pudo instalar Python 3.12. Instalalo desde python.org (version 3.12, marca 'Add to PATH') y vuelve a abrir el instalador."
    }
}

function Pip-Librerias {
    # version exacta y hash de todo (requirements.lock); si no aplica en esta compu, las versiones fijas sin hash
    & $py -m pip install --require-hashes -r requirements.lock -q --disable-pip-version-check 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
    if ($LASTEXITCODE -ne 0) {
        & $py -m pip install -r requirements.txt -q --disable-pip-version-check 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
        if ($LASTEXITCODE -ne 0) { Falla "No se pudieron instalar las librerias de Onix. Revisa tu internet y vuelve a abrir el instalador." }
    }
}

function Paso-Entorno {
    if (-not (Test-Path $py)) {
        Anota "Creando el entorno"
        $base = Python312
        if (-not $base) { Falla "No encuentro Python 3.12. Vuelve a abrir el instalador." }
        & $base -m venv .venv 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
        if (-not (Test-Path $py)) { Falla "No se pudo preparar Python para Onix." }
    }
    Anota "Instalando librerias"
    & $py -m pip install --upgrade pip -q --disable-pip-version-check 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
    Pip-Librerias
}

function Pendiente {
    if (Test-Path "conectar_pendiente.json") {
        try { return (Get-Content "conectar_pendiente.json" -Raw | ConvertFrom-Json) } catch {}
    }
    return $null
}

function Paso-AlDia {
    # el instalador puede tener semanas: con la direccion de tu nube baja la version mas nueva (firmada por GAMZ)
    $c = Pendiente
    $dir = $null
    if ($c -and $c.direccion) { $dir = $c.direccion }
    elseif (Test-Path "nube_conexion.json") { try { $dir = (Get-Content "nube_conexion.json" -Raw | ConvertFrom-Json).url } catch {} }
    if (-not $dir) { Anota "Sin direccion: se queda la version del instalador"; return }
    & $py instalador_al_dia.py $dir 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
    # si no se pudo, se sigue con la version del instalador (luego se actualiza sola desde tu nube)
}

function Paso-Voz {
    if (Test-Path "modelos\vosk-es") { return }
    Anota "Bajando el modelo de voz en espanol"
    New-Item -ItemType Directory -Force modelos | Out-Null
    $zip = "modelos\vosk.zip"
    try {
        Invoke-WebRequest "https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip" -OutFile $zip -UseBasicParsing -ErrorAction Stop
        Expand-Archive $zip -DestinationPath modelos -Force -ErrorAction Stop
        Rename-Item "modelos\vosk-model-small-es-0.42" "vosk-es" -ErrorAction Stop
    } catch { Anota "Modelo de voz: $_ (Onix lo vuelve a intentar al abrir)" }
    Remove-Item $zip -ErrorAction SilentlyContinue
}

function Paso-Whisper {
    Anota "Preparando la transcripcion de voz"
    & $py preparar.py 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
}

function Paso-Claude {
    & $py instalar_hooks.py 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
}

function Paso-Conectar {
    if (Test-Path "nube_conexion.json") { Anota "Ya estaba conectada"; Remove-Item "conectar_pendiente.json" -ErrorAction SilentlyContinue; return }
    $c = Pendiente
    if (-not ($c -and $c.direccion -and $c.codigo)) { Anota "Sin codigo: se conecta despues desde Ajustes > Mi nube"; return }
    Anota "Conectando esta PC con $($c.direccion)"
    $salida = (& $py vincular.py $c.direccion $c.codigo 2>&1 | Out-String).Trim()
    $codigo = $LASTEXITCODE
    Add-Content -Path $bitacora -Value $salida -Encoding UTF8 -ErrorAction SilentlyContinue
    Remove-Item "conectar_pendiente.json" -ErrorAction SilentlyContinue      # el codigo sirve una vez
    if ($codigo -ne 0) {
        $ultima = ($salida -split "`n" | Where-Object { $_.Trim() } | Select-Object -Last 1)
        Falla ("No se pudo conectar con tu Onix: $ultima`n`nOnix si quedo instalado. Pide otro codigo en la app " +
               "(Ajustes > Agregar tu PC) y ponlo en Ajustes > Mi nube de Onix en esta PC.")
    }
}

function Paso-Mcp {
    & $py instalar_mcp.py 2>&1 | Out-File -Append -Encoding UTF8 $bitacora
}

function Paso-Inicio {
    # que arranque sola al prender la PC (Onix.exe es la app; si no esta, pythonw)
    $inicio = [Environment]::GetFolderPath("Startup")
    $shell = New-Object -ComObject WScript.Shell -ErrorAction Stop
    $acceso = $shell.CreateShortcut("$inicio\Onix.lnk")
    if (Test-Path "$PSScriptRoot\Onix.exe") {
        $acceso.TargetPath = "$PSScriptRoot\Onix.exe"
        $acceso.Arguments = "--inicio"
        $acceso.IconLocation = "$PSScriptRoot\Onix.exe,0"
    } else {
        $acceso.TargetPath = "$PSScriptRoot\.venv\Scripts\pythonw.exe"
        $acceso.Arguments = "`"$PSScriptRoot\app.py`" --inicio"
    }
    $acceso.WorkingDirectory = $PSScriptRoot
    $acceso.Save()
    Anota "Onix arranca solo al iniciar sesion"
}

function Abrir-Onix {
    if (Test-Path "$PSScriptRoot\Onix.exe") {
        Start-Process "$PSScriptRoot\Onix.exe" -WorkingDirectory $PSScriptRoot
    } else {
        Start-Process "$PSScriptRoot\.venv\Scripts\pythonw.exe" -ArgumentList "`"$PSScriptRoot\app.py`"" -WorkingDirectory $PSScriptRoot
    }
}

try {
    switch ($Paso) {
        "python"    { Paso-Python }
        "entorno"   { Paso-Entorno }
        "al_dia"    { Paso-AlDia }
        "librerias" { Pip-Librerias }
        "voz"       { Paso-Voz }
        "whisper"   { Paso-Whisper }
        "claude"    { Paso-Claude }
        "conectar"  { Paso-Conectar }
        "mcp"       { Paso-Mcp }
        "inicio"    { Paso-Inicio }
        "todo" {
            Write-Host "`n  ~ Instalando Onix ~`n" -ForegroundColor White
            Paso-Python; Paso-Entorno; Paso-AlDia; Pip-Librerias; Paso-Voz; Paso-Whisper; Paso-Claude
            Paso-Conectar; Paso-Mcp; Paso-Inicio
            Write-Host "`n  Listo! Onix arranca solo cuando inicies sesion. Abriendola ahorita...`n" -ForegroundColor Green
            Abrir-Onix
        }
        default { Falla "Paso desconocido: $Paso" }
    }
} catch {
    Falla "Algo fallo en el paso '$Paso': $($_.Exception.Message)"
}
exit 0
