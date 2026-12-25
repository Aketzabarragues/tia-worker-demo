# Prepara TODO en Windows sin instalar el SDK de .NET: el script único que
# ejecuta el usuario en la máquina con TIA Portal V21 (o sin TIA, con
# -ContraReferencias).
#
# Uso:  .\scripts\preparar_windows.ps1 [-ContraReferencias] [-RutaRoslyn <dir>]
#          [-RutaRefAssemblies <dir>] [-RutaApiTia <dir>] [-Python <cmd>]
#
# Qué hace (deja TODO junto en dist\demo\):
#   1. compilar_tui_windows.ps1: demo.exe + fake_worker.exe (PyInstaller;
#      requiere python + PyInstaller: python -m pip install pyinstaller).
#   2. compilar_sin_sdk.ps1: TiaWorker.exe compilado con Roslyn SIN el SDK
#      de .NET (worker/tools/roslyn_net472 + worker/tools/ref_net48), contra
#      la API REAL de TIA por defecto (registro + rutas V21/V21.1; -RutaApiTia
#      para forzar carpeta) o contra worker/ref/ con -ContraReferencias.
#   3. Copia TiaWorker.exe + sus DLLs de runtime a dist\demo\ (misma carpeta
#      que demo.exe/fake_worker.exe) y verifica que NO haya DLLs de la API de
#      Openness (Siemens.Engineering.*) en dist.
# Al final imprime la ruta EXACTA de TiaWorker.exe para pasarla a la TUI.
#
# CODIFICACIÓN: UTF-8 CON BOM. NO ejecutado en Windows (Linux aquí):
# docs/NO_VERIFICADO.md.

[CmdletBinding()]
param(
    [switch]$ContraReferencias,
    [string]$RutaRoslyn,
    [string]$RutaRefAssemblies,
    [string]$RutaApiTia,
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # En consolas sin codificación configurable se continúa con la del sistema.
}
$OutputEncoding = [System.Text.Encoding]::UTF8

$raiz = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $raiz "dist\demo"

function Falta([string]$mensaje) {
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    exit 1
}

# --- 1) TUI: demo.exe + fake_worker.exe ---
& (Join-Path $PSScriptRoot "compilar_tui_windows.ps1") -Destino $dist -Python $Python
if (-not (Test-Path (Join-Path $dist "demo.exe"))) {
    Falta "compilar_tui_windows.ps1 no generó demo.exe en $dist (revisa su salida anterior)"
}
if (-not (Test-Path (Join-Path $dist "fake_worker.exe"))) {
    Falta "compilar_tui_windows.ps1 no generó fake_worker.exe en $dist (revisa su salida anterior)"
}

# --- 2) Worker C# con Roslyn (sin SDK de .NET) ---
$opts = @{}
if ($ContraReferencias) { $opts["ContraReferencias"] = $true }
if ($RutaRoslyn) { $opts["RutaRoslyn"] = $RutaRoslyn }
if ($RutaRefAssemblies) { $opts["RutaRefAssemblies"] = $RutaRefAssemblies }
if ($RutaApiTia) { $opts["RutaApiTia"] = $RutaApiTia }
& (Join-Path $PSScriptRoot "compilar_sin_sdk.ps1") @opts

$dirWorker = Join-Path $raiz "worker\bin\Release\net48"
$exeWorker = Join-Path $dirWorker "TiaWorker.exe"
if (-not (Test-Path $exeWorker)) {
    Falta "compilar_sin_sdk.ps1 no generó TiaWorker.exe en $dirWorker (revisa su salida anterior)"
}

# --- 3) Todo junto en dist\demo\ ---
Copy-Item $exeWorker $dist -Force
Copy-Item (Join-Path $dirWorker "TiaWorker.exe.config") $dist -Force
foreach ($dll in (Get-ChildItem $dirWorker -Filter "*.dll")) {
    if ($dll.Name -notlike "Siemens.Engineering.*") {
        Copy-Item $dll.FullName $dist -Force
    }
}
$siemens = Get-ChildItem $dist -Filter "Siemens.Engineering.*"
if ($siemens) {
    $nombres = ($siemens | ForEach-Object { $_.Name }) -join ", "
    Falta "dist contiene DLLs de la API de Openness ($nombres): no deberían copiarse (Copy Local=false)"
}

# --- 4) Resumen ---
$modo = $env:TIA_WORKER_MODO
if (-not $modo) { $modo = "DESCONOCIDO (compilar_sin_sdk.ps1 no dejó el modo anotado)" }
$exeDist = Join-Path $dist "TiaWorker.exe"
$tamano = (Get-ChildItem $dist -Recurse | Measure-Object -Property Length -Sum).Sum
Write-Host ""
Write-Host "================ PREPARADO EN: $dist ($([math]::Round($tamano / 1MB, 1)) MB) ================" -ForegroundColor Green
Write-Host "  demo.exe          TUI (PyInstaller)"
Write-Host "  fake_worker.exe   worker falso (--fake); está JUNTO a demo.exe, que es donde la TUI lo busca"
Write-Host "  TiaWorker.exe     worker C# net48 + sus DLLs de runtime en la misma carpeta"
Write-Host "  Worker compilado: $modo"
Write-Host ""
Write-Host "Ruta EXACTA del worker para pasárselo a la TUI:"
Write-Host "  $exeDist"
Write-Host ""
Write-Host "Usos:"
Write-Host "  $dist\demo.exe --fake"
Write-Host "  $dist\demo.exe --worker `"$exeDist`" --resolver=propio"
Write-Host "  (o desde el repo, con python instalado:)"
Write-Host "  cd python"
Write-Host "  $Python -m demo_app.tui --worker `"$exeDist`" --resolver=propio"
Write-Host ""
Write-Host "Recuerda: las escrituras son solo para un PROYECTO DE PRUEBA COPIADO."