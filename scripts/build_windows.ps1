# Compila el worker C# y empaqueta la demo portable para Windows.
#
# Uso:  .\scripts\build_windows.ps1 [-Configuration Release]
# Requisitos:
#   - msbuild (Visual Studio / Build Tools con .NET desktop) o dotnet.
#   - python + PyInstaller (falla con mensaje claro si no está instalado).
# Salida: dist\demo\ con demo.exe, fake_worker.exe y worker\TiaWorker.exe.
# NO debe incluir DLLs de Siemens (Copy Local=false en el csproj): el script
# lo verifica y falla si aparecen.
#
# NO ejecutado en el entorno de desarrollo (Linux): ver docs/NO_VERIFICADO.md.

[CmdletBinding()]
param(
    [string]$Configuration = "Release"
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$workerProj = Join-Path $raiz "worker\TiaWorker.csproj"
$pythonDir = Join-Path $raiz "python"
$dist = Join-Path $raiz "dist\demo"

function Falta([string]$mensaje) {
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    exit 1
}

# --- 1) Compilar el worker: msbuild primero, dotnet build como fallback ---
$compilado = $false
$msbuild = Get-Command msbuild -ErrorAction SilentlyContinue
if ($msbuild) {
    Write-Host "Compilando worker con msbuild..."
    & msbuild $workerProj "/p:Configuration=$Configuration" /v:m
    if ($LASTEXITCODE -eq 0) { $compilado = $true }
}
if (-not $compilado) {
    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    if ($dotnet) {
        Write-Host "msbuild no disponible o falló; probando dotnet build..."
        # Ojo: el csproj es clásico (TargetFrameworkVersion v4.8); dotnet build
        # solo funciona con proyectos estilo SDK. Si falla, usar Visual Studio.
        & dotnet build $workerProj -c $Configuration
        if ($LASTEXITCODE -eq 0) { $compilado = $true }
    }
}
if (-not $compilado) {
    Falta "ni msbuild ni dotnet pudieron compilar worker\TiaWorker.csproj. Instala Visual Studio Build Tools con la carga de trabajo .NET desktop."
}

$exeWorker = Join-Path $raiz "worker\bin\$Configuration\TiaWorker.exe"
if (-not (Test-Path $exeWorker)) {
    Falta "no se generó TiaWorker.exe en $exeWorker"
}

# --- 2) PyInstaller: obligatorio; fallo claro si no está instalado ---
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Falta "no se encontró python en el PATH"
}
& python -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    Falta "PyInstaller no está instalado. Instálalo con: python -m pip install pyinstaller"
}

# --- 3) Carpeta portable ---
if (Test-Path $dist) {
    Remove-Item $dist -Recurse -Force
}
New-Item -ItemType Directory -Path $dist | Out-Null
New-Item -ItemType Directory -Path (Join-Path $dist "worker") | Out-Null

# 3a) demo.exe (TUI) y fake_worker.exe (worker falso para --fake)
Push-Location $pythonDir
try {
    Write-Host "Empaquetando demo.exe (TUI)..."
    & python -m PyInstaller --onefile --name demo --distpath $dist --workpath (Join-Path $env:TEMP "pyinstaller_demo") --specpath $env:TEMP --paths . demo_app\tui.py
    if ($LASTEXITCODE -ne 0) { Falta "PyInstaller falló empaquetando demo.exe" }

    Write-Host "Empaquetando fake_worker.exe..."
    & python -m PyInstaller --onefile --name fake_worker --distpath $dist --workpath (Join-Path $env:TEMP "pyinstaller_fake") --specpath $env:TEMP --paths . demo_app\fake_worker.py
    if ($LASTEXITCODE -ne 0) { Falta "PyInstaller falló empaquetando fake_worker.exe" }
}
finally {
    Pop-Location
}

# 3b) Worker C# con sus dependencias gestionadas (System.Text.Json.dll).
# Las DLLs de Siemens NO se copian (Private=false); se verifica abajo.
Copy-Item (Join-Path $raiz "worker\bin\$Configuration\*") (Join-Path $dist "worker\") -Recurse

# --- 4) Verificación: nada de DLLs de Siemens en dist ---
$siemens = Get-ChildItem $dist -Recurse -Filter "Siemens*"
if ($siemens) {
    $nombres = ($siemens | ForEach-Object { $_.Name }) -join ", "
    Falta "dist contiene DLLs/ficheros de Siemens ($nombres): revisa Copy Local=false y ExcludeAssets en el csproj"
}

$tamano = (Get-ChildItem $dist -Recurse | Measure-Object -Property Length -Sum).Sum
Write-Host ""
Write-Host "Empaquetado OK: $dist ($([math]::Round($tamano / 1MB, 1)) MB)"
Write-Host "Contenido: demo.exe, fake_worker.exe, worker\TiaWorker.exe"
Write-Host "Recuerda: las escrituras son solo para un PROYECTO DE PRUEBA COPIADO."