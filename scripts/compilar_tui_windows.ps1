# Empaqueta la TUI y el worker falso como .exe en Windows (PyInstaller).
#
# Uso:  .\scripts\compilar_tui_windows.ps1 [-Destino <dir>] [-Python <cmd>]
#
# Genera demo.exe (TUI) y fake_worker.exe (worker falso, mismo protocolo que
# el real) en la MISMA carpeta: la TUI congelada (sys.frozen) busca
# fake_worker.exe JUNTO a su ejecutable (python/demo_app/tui.py,
# comando_worker). PyInstaller NO cross-compila: estos .exe solo se pueden
# generar en Windows (en Linux genera binarios sin extensión; ver
# artefactos/linux-64/).
#
# Requisitos: python en el PATH (o -Python) y PyInstaller instalado; si no,
# falla con mensaje claro (python -m pip install pyinstaller).
#
# CODIFICACIÓN: UTF-8 CON BOM. NO ejecutado en Windows (Linux aquí):
# docs/NO_VERIFICADO.md.

[CmdletBinding()]
param(
    [string]$Destino = "",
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
$pythonDir = Join-Path $raiz "python"
if (-not $Destino) {
    $Destino = Join-Path $raiz "dist\demo"
}

function Falta([string]$mensaje) {
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    exit 1
}

# --- 0) python y PyInstaller ---
if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    Falta "no se encontró '$Python' en el PATH (instala Python 3 o indica el ejecutable con -Python)"
}
& $Python -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    Falta "PyInstaller no está instalado. Instálalo con: $Python -m pip install pyinstaller"
}

# --- 1) Empaquetado (unofile; spec y work en %TEMP% para no ensuciar) ---
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
Push-Location $pythonDir
try {
    Write-Host "Empaquetando demo.exe (TUI)..."
    & $Python -m PyInstaller --onefile --name demo --distpath $Destino `
        --workpath (Join-Path $env:TEMP "pyinstaller_demo") --specpath $env:TEMP `
        --paths . demo_app\tui.py
    if ($LASTEXITCODE -ne 0) { Falta "PyInstaller falló empaquetando demo.exe" }

    Write-Host "Empaquetando fake_worker.exe..."
    & $Python -m PyInstaller --onefile --name fake_worker --distpath $Destino `
        --workpath (Join-Path $env:TEMP "pyinstaller_fake") --specpath $env:TEMP `
        --paths . demo_app\fake_worker.py
    if ($LASTEXITCODE -ne 0) { Falta "PyInstaller falló empaquetando fake_worker.exe" }
} finally {
    Pop-Location
}

# --- 2) Verificación: los dos .exe en la misma carpeta ---
foreach ($fichero in @("demo.exe", "fake_worker.exe")) {
    if (-not (Test-Path (Join-Path $Destino $fichero))) {
        Falta "no se generó $fichero en $Destino"
    }
}
Write-Host "Empaquetado OK: demo.exe y fake_worker.exe en $Destino." -ForegroundColor Green
Write-Host "Están en la MISMA carpeta: la TUI congelada busca fake_worker.exe junto a su ejecutable (--fake)."