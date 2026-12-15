# Lo usan las versiones viejas de Ónix al darle Actualizar. Ya no hace el trabajo con PowerShell (algunos antivirus lo
# bloquean): le pasa todo a aplicar_actualizacion.py con el mismo Python de Onix.
param(
    [string]$Zip = (Join-Path $env:LOCALAPPDATA "onix-actualizacion.zip"),
    [string]$Destino = ""
)
# dónde está tu Ónix: la de un cliente vive en %LOCALAPPDATA%\Onix; la de Alex en C:\dev\onix
$candidatos = @($Destino, (Join-Path $env:LOCALAPPDATA "Onix"), "C:\dev\onix") | Where-Object { $_ }
$Destino = $candidatos | Where-Object { Test-Path (Join-Path $_ ".venv\Scripts\python.exe") } | Select-Object -First 1
if (-not $Destino) {
    Write-Host "No encontre tu Onix (busque en: $($candidatos -join ', ')). No instale nada." -ForegroundColor Red
    exit 1
}
Write-Host "Tu Onix esta en $Destino"
$py = Join-Path $Destino ".venv\Scripts\python.exe"
$codigo = "import sys, zipfile, runpy, tempfile, os; z=zipfile.ZipFile(sys.argv[1]); n=[x for x in z.namelist() if x.endswith('onix/aplicar_actualizacion.py')][0]; d=tempfile.mkdtemp(); p=os.path.join(d,'a.py'); open(p,'wb').write(z.read(n)); z.close(); sys.argv=[p,'--zip',sys.argv[1],'--destino',sys.argv[2]]; runpy.run_path(p, run_name='__main__')"
& $py -c $codigo $Zip $Destino
exit $LASTEXITCODE
