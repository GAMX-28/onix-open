# La isla de Onix encima de todo en Windows (uiAccess). Lo corren INSTALAR_ENCIMA.bat y QUITAR_ENCIMA.bat, como
# administrador. Se hace una sola vez: las actualizaciones de Onix no tocan Program Files y no vuelven a pedir permiso.
#
# Que hace al instalar:
#   1. Copia lanzador\OnixArriba.exe a C:\Program Files\Onix\Onix.exe (Windows solo da uiAccess a programas de ahi).
#   2. Escribe raiz.txt con la carpeta de Onix (el codigo se sigue leyendo de ahi).
#   3. Crea un certificado de firma de codigo solo para esta PC, firma ese exe, deja confiable la parte publica y
#      borra la llave privada. Sin la llave nadie puede firmar nada mas con ese certificado.
# Al quitar: borra la carpeta de Program Files y el certificado.
# Con -Salida (lo usa el boton de Ajustes) no se ve ninguna ventana: el resultado queda escrito en ese archivo.
# El exe en uso no se cierra: se le cambia el nombre (Windows deja hacerlo) y el Onix abierto se reinicia solo.
param([string]$Raiz = "", [switch]$Quitar, [string]$Salida = "")

$ErrorActionPreference = 'Stop'
$destino = Join-Path $env:ProgramFiles 'Onix'
$exe = Join-Path $destino 'Onix.exe'
$sujeto = 'CN=Onix encima de todo (solo esta PC)'
$sinBom = New-Object System.Text.UTF8Encoding($false)

function Abrir-Almacen($nombre) {
    $s = New-Object System.Security.Cryptography.X509Certificates.X509Store($nombre, 'LocalMachine')
    $s.Open('ReadWrite')
    return $s
}

function Quitar-Certificados {
    foreach ($nombre in @('Root', 'TrustedPublisher')) {
        $s = Abrir-Almacen $nombre
        @($s.Certificates | Where-Object { $_.Subject -eq $sujeto }) | ForEach-Object { $s.Remove($_) }
        $s.Close()
    }
}

function Apartar-Exe {
    # Borra los Onix.viejo-*.exe que ya no esten en uso y aparta el actual si esta abierto
    Get-ChildItem -LiteralPath $destino -Filter 'Onix.viejo-*.exe' -ErrorAction SilentlyContinue |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $exe) {
        try { Remove-Item -LiteralPath $exe -Force }
        catch { Rename-Item -LiteralPath $exe -NewName ('Onix.viejo-' + [DateTime]::Now.Ticks + '.exe') }
    }
}

function Avance($texto) {
    # el boton de Ajustes lee esto si el permiso se queda colgado: asi sabe en que paso se freno (casi siempre el
    # antivirus, al firmar)
    if ($Salida) { try { [System.IO.File]::WriteAllText($Salida, 'EN:' + $texto, $sinBom) } catch {} }
    Write-Host $texto
}

function Terminar($codigo, $texto) {
    if ($Salida) {
        try { [System.IO.File]::WriteAllText($Salida, $texto, $sinBom) } catch {}
    } elseif ($codigo -eq 0) {
        Write-Host $texto -ForegroundColor Green
        Start-Sleep -Seconds 2
    } else {
        Write-Host $texto -ForegroundColor Red
        Read-Host 'Enter para cerrar'
    }
    exit $codigo
}

try {
    if ($Quitar) {
        foreach ($f in @('raiz.txt', 'lanzador.sha256')) {
            Remove-Item -LiteralPath (Join-Path $destino $f) -Force -ErrorAction SilentlyContinue
        }
        Quitar-Certificados
        if (Test-Path -LiteralPath $destino) {
            Apartar-Exe
            Remove-Item -LiteralPath $destino -Recurse -Force -ErrorAction SilentlyContinue
        }
        Terminar 0 'Listo: la isla vuelve a ser normal.'
    }

    $Raiz = $Raiz.Trim().TrimEnd('\')
    $origen = Join-Path $Raiz 'lanzador\OnixArriba.exe'
    if (-not $Raiz -or -not (Test-Path -LiteralPath (Join-Path $Raiz 'app.py'))) { throw "No encuentro Onix en '$Raiz'." }
    if (-not (Test-Path -LiteralPath $origen)) { throw "Falta lanzador\OnixArriba.exe. Actualiza Onix con git y vuelve a correr esto." }

    Avance 'Copiando el lanzador a Program Files'
    New-Item -ItemType Directory -Force -Path $destino | Out-Null
    Apartar-Exe
    Copy-Item -LiteralPath $origen -Destination $exe -Force
    [System.IO.File]::WriteAllText((Join-Path $destino 'raiz.txt'), $Raiz, $sinBom)
    $huella = (Get-FileHash -LiteralPath $origen -Algorithm SHA256).Hash.ToLower()
    [System.IO.File]::WriteAllText((Join-Path $destino 'lanzador.sha256'), $huella, $sinBom)

    Avance 'Firmando el lanzador'
    Quitar-Certificados
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $sujeto -CertStoreLocation 'Cert:\CurrentUser\My' `
        -NotAfter (Get-Date).AddYears(30) -KeyExportPolicy NonExportable -KeyAlgorithm RSA -KeyLength 3072 -HashAlgorithm SHA256
    try {
        $publico = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2(, $cert.RawData)
        foreach ($nombre in @('Root', 'TrustedPublisher')) {
            $s = Abrir-Almacen $nombre
            $s.Add($publico)
            $s.Close()
        }
        Set-AuthenticodeSignature -LiteralPath $exe -Certificate $cert -HashAlgorithm SHA256 | Out-Null
    } finally {
        Remove-Item -LiteralPath ('Cert:\CurrentUser\My\' + $cert.Thumbprint) -DeleteKey -ErrorAction SilentlyContinue
    }

    $estado = (Get-AuthenticodeSignature -LiteralPath $exe).Status
    if ("$estado" -ne 'Valid') { throw "La firma quedo como '$estado'." }
    Terminar 0 'Listo: la isla ya puede ir encima de todo.'
} catch {
    Terminar 1 ('No se pudo: ' + $_.Exception.Message)
}
