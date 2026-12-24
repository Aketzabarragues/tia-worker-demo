# Compila el worker C# y empaqueta la demo portable para Windows.
#
# Uso:  .\scripts\build_windows.ps1 [-Configuration Release]
# Requisitos:
#   - msbuild (Visual Studio / Build Tools con .NET desktop) o dotnet.
#   - TIA Portal V21 o V21.1 INSTALADO: el worker se compila contra la API
#     REAL de Openness (nunca contra los stubs de worker/ref/). Detecta la
#     instalación por el registro HKLM\SOFTWARE\Siemens\Automation\
#     InstalledApps\Totally Integrated Automation Portal V21 (valor
#     INSTALLPATH, patrón de SKILL.md:95-97) y cae a las rutas por defecto
#     V21/V21.1 (literal de Directory.Build.props:4-5 de tia-portal-mcp).
#     Si no la encuentra, FALLA: empaquetar un exe compilado contra stubs
#     no serviría de nada contra TIA real.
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

# --- 0) Detectar la API pública de TIA Portal V21 (API REAL, no stubs) ---
function Obtener-RutaPublicApi {
    $candidatas = @()
    try {
        $clave = Get-ItemProperty -Path "HKLM:\SOFTWARE\Siemens\Automation\InstalledApps\Totally Integrated Automation Portal V21" -ErrorAction Stop
        if ($clave.INSTALLPATH) {
            $candidatas += (Join-Path $clave.INSTALLPATH "PublicAPI\V21\net48")
        }
    } catch {
        Write-Host "Aviso: no se pudo leer el registro de TIA ($($_.Exception.Message)); probando las rutas por defecto."
    }
    $candidatas += "C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48"
    $candidatas += "C:\Program Files\Siemens\Automation\Portal V21.1\PublicAPI\V21\net48"
    foreach ($candidata in $candidatas) {
        if ((Test-Path (Join-Path $candidata "Siemens.Engineering.Base.dll")) -and
            (Test-Path (Join-Path $candidata "Siemens.Engineering.Step7.dll"))) {
            return $candidata
        }
    }
    return $null
}

$PublicApi = Obtener-RutaPublicApi
if (-not $PublicApi) {
    Falta "no se encontró TIA Portal V21/V21.1 (registro HKLM:...InstalledApps... ni rutas por defecto). Este script compila contra la API REAL de Openness; nunca empaqueta contra los stubs de worker/ref/. Instala TIA Portal V21/V21.1 o compila a mano con -p:UseTiaPortalReferenceStubs=true si solo quieres stubs (no empaquetables)."
}
Write-Host "API pública de Openness detectada: $PublicApi"

# Propiedades para compilar contra la API real: el csproj valida además que
# las DLLs existan ahí (target ValidateTiaOpennessReferences) y falla claro
# si no. El marcador "UseTiaPortalReferenceStubs=false" de su Message se usa
# abajo para CONFIRMAR que el exe se compiló contra la API real.
$propsApiReal = @(
    "/p:UseTiaPortalReferenceStubs=false"
    "/p:TiaPortalV21Dir=$PublicApi"
)

# --- 1) Compilar el worker: msbuild primero, dotnet build como fallback ---
$compilado = $false
$salidaBuild = ""
# Con ErrorActionPreference=Stop, redirigir el stderr de un comando nativo
# (2>&1) convierte cada línea en un error que mata el script: se relaja solo
# durante la captura.
$ErrorActionPreference = "Continue"
$msbuild = Get-Command msbuild -ErrorAction SilentlyContinue
if ($msbuild) {
    Write-Host "Compilando worker con msbuild (API real: UseTiaPortalReferenceStubs=false)..."
    $salidaBuild = & msbuild $workerProj "/p:Configuration=$Configuration" $propsApiReal /v:m 2>&1 | Out-String
    $codigoBuild = $LASTEXITCODE
    if ($codigoBuild -eq 0) { $compilado = $true }
}
if (-not $compilado) {
    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    if ($dotnet) {
        Write-Host "msbuild no disponible o falló; probando dotnet build..."
        # El csproj es estilo SDK (net48): tanto dotnet build como msbuild lo
        # compilan. La salida va a worker\bin\$Configuration\net48\.
        $salidaBuild = & dotnet build $workerProj -c $Configuration $propsApiReal 2>&1 | Out-String
        $codigoBuild = $LASTEXITCODE
        if ($codigoBuild -eq 0) { $compilado = $true }
    }
}
$ErrorActionPreference = "Stop"
Write-Host $salidaBuild
if (-not $compilado) {
    Falta "ni msbuild ni dotnet pudieron compilar worker\TiaWorker.csproj contra la API real de $PublicApi. Instala Visual Studio Build Tools con la carga de trabajo .NET desktop y comprueba que TIA Portal V21 esté completo."
}
if ($salidaBuild -notmatch [regex]::Escape("UseTiaPortalReferenceStubs=false")) {
    Falta "no se pudo confirmar que el build usó la API real (falta el marcador 'UseTiaPortalReferenceStubs=false' en la salida): revisa la salida de msbuild/dotnet y el target ValidateTiaOpennessReferences del csproj."
}
Write-Host "Build contra la API REAL confirmado (UseTiaPortalReferenceStubs=false)."

$exeWorker = Join-Path $raiz "worker\bin\$Configuration\net48\TiaWorker.exe"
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

# 3b) Worker C# con sus dependencias gestionadas (Newtonsoft.Json.dll).
# Las DLLs de Siemens NO se copian (Private=false); se verifica abajo.
Copy-Item (Join-Path $raiz "worker\bin\$Configuration\net48\*") (Join-Path $dist "worker\") -Recurse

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