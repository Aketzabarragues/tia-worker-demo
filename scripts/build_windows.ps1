# Compila el worker C# y empaqueta la demo portable para Windows.
#
# Uso:  .\scripts\build_windows.ps1 [-Configuration Release] [-ContraTiaReal]
#
# MODOS DE COMPILACIÓN (decididos por el csproj worker/TiaWorker.csproj):
#   POR DEFECTO: compila contra las referencias de worker/ref/ (DLLs de
#   compilación de la API Openness V21 21.0.0.0, de tia-portal-mcp, MIT;
#   atribución en NOTICE.md). NO hace falta TIA Portal instalado: funciona
#   en cualquier Windows (y en Linux con dotnet). ÚNICA vía de referencias:
#   el paquete NuGet Siemens.Collaboration.Net.TiaPortal.Packages.Openness
#   referencia esas DLLs vía SiemensEngineeringDirectory (el csproj NO añade
#   <Reference> manuales; ver worker/ref/nuget/).
#   AVISO: un exe compilado contra referencias Sirve para probar la TUI y el
#   protocolo (y el worker falso), NO para operar un TIA real de forma
#   fiable: la identidad de ensamblado fuerte de las referencias no está
#   verificada contra las DLLs reales de Siemens (docs/NO_VERIFICADO.md).
#   -ContraTiaReal: compila contra la instalación REAL de TIA Portal
#   V21/V21.1 (detecta la carpeta PublicAPI\V21\net48 por el registro
#   HKLM\SOFTWARE\Siemens\Automation\InstalledApps\Totally Integrated
#   Automation Portal V21, valor INSTALLPATH, patrón de SKILL.md:95-97, y
#   cae a las rutas por defecto V21/V21.1, literal de Directory.Build.
#   props:4-5 de tia-portal-mcp). Si no la encuentra, FALLA: con
#   -ContraTiaReal el exe DEBE compilar contra la API real para garantizar
#   que las firmas coinciden con la DLL que se cargará en runtime.
#
# Requisitos:
#   - msbuild (Visual Studio / Build Tools con .NET desktop) o dotnet.
#   - TIA Portal V21/V21.1 SOLO con -ContraTiaReal.
#   - python + PyInstaller para el empaquetado (falla con mensaje claro si
#     no está instalado).
# Salida: dist\demo\ con demo.exe, fake_worker.exe y worker\TiaWorker.exe.
# NO debe incluir DLLs de la API de Openness (Siemens.Engineering.*: Copy
# Local=false en el csproj y SiemensEngineeringCopyLocal=false del paquete):
# el script lo verifica y falla si aparecen. LAS DLLs del resolvedor
# (Siemens.Collaboration.Net.*) SÍ se esperan en el output: son dependencias
# de runtime del modo --resolver=siemens (paquete NuGet del punto 2).
#
# CODIFICACIÓN: este fichero es UTF-8 CON BOM (sin BOM, PowerShell 5.1 lo
# lee como ANSI y los acentos se ven rotos: "encontrÃ³"). Además se fija
# [Console]::OutputEncoding a UTF-8 al inicio.
#
# NO ejecutado en el entorno de desarrollo (Linux): ver docs/NO_VERIFICADO.md.

[CmdletBinding()]
param(
    [string]$Configuration = "Release",
    [switch]$ContraTiaReal
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # En consolas sin codificación configurable se continúa con la del sistema.
}
$OutputEncoding = [System.Text.Encoding]::UTF8

$raiz = Split-Path -Parent $PSScriptRoot
$workerProj = Join-Path $raiz "worker\TiaWorker.csproj"
$pythonDir = Join-Path $raiz "python"
$dist = Join-Path $raiz "dist\demo"

function Falta([string]$mensaje) {
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    exit 1
}

# --- 0) Elegir el origen de referencias según el modo ---
if ($ContraTiaReal) {
    # Detectar la API pública de TIA Portal V21 (API REAL, no referencias).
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
        Falta "-ContraTiaReal pedido pero no se encontró TIA Portal V21/V21.1 (registro HKLM:...InstalledApps... ni rutas por defecto). Instala TIA Portal V21/V21.1, o compila SIN -ContraTiaReal para usar las referencias de worker/ref/ (no operable contra TIA real)."
    }
    Write-Host "API pública de Openness detectada: $PublicApi"

    # El csproj valida además que las DLLs existan ahí (target
    # ValidateTiaOpennessReferences) y falla claro si no. El marcador
    # "UseTiaPortalReferenceStubs=false" de su Message se usa abajo para
    # CONFIRMAR que el exe se compiló contra la API real.
    $propsReferencias = @(
        "/p:UseTiaPortalReferenceStubs=false"
        "/p:TiaPortalV21Dir=$PublicApi"
    )
    $marcadorEsperado = "UseTiaPortalReferenceStubs=false"
    $avisoFinal = "Exe compilado contra la API REAL de TIA ($PublicApi)."
} else {
    # Modo por defecto: referencias de worker/ref/ (el csproj detecta solo
    # que no hay TIA y fija UseTiaPortalReferenceStubs=true; el paquete
    # Packages.Openness —única vía de referencias— referencia el mismo
    # directorio vía SiemensEngineeringDirectory). No se pasa ningún /p:: la
    # detección Exists(...) del csproj ya decide.
    $propsReferencias = @()
    $marcadorEsperado = "UseTiaPortalReferenceStubs=true"
    Write-Host "AVISO: compilando contra las referencias de worker/ref/, NO contra una instalación de TIA." -ForegroundColor Yellow
    Write-Host "       Sirve para probar la TUI y el protocolo (y el worker falso), NO para operar un TIA real." -ForegroundColor Yellow
    $avisoFinal = "Exe compilado contra las referencias de worker/ref/ (NO contra una instalación de TIA): sirve para probar la TUI y el protocolo, no para operar un TIA real."
}

# --- 1) Compilar el worker: msbuild primero, dotnet build como fallback ---
$compilado = $false
$salidaBuild = ""
# Con ErrorActionPreference=Stop, redirigir el stderr de un comando nativo
# (2>&1) convierte cada línea en un error que mata el script: se relaja solo
# durante la captura.
$ErrorActionPreference = "Continue"
$msbuild = Get-Command msbuild -ErrorAction SilentlyContinue
if ($msbuild) {
    Write-Host "Compilando worker con msbuild ($marcadorEsperado)..."
    $salidaBuild = & msbuild $workerProj "/p:Configuration=$Configuration" $propsReferencias /v:m 2>&1 | Out-String
    $codigoBuild = $LASTEXITCODE
    if ($codigoBuild -eq 0) { $compilado = $true }
}
if (-not $compilado) {
    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    if ($dotnet) {
        Write-Host "msbuild no disponible o falló; probando dotnet build..."
        # El csproj es estilo SDK (net48): tanto dotnet build como msbuild lo
        # compilan. La salida va a worker\bin\$Configuration\net48\.
        $salidaBuild = & dotnet build $workerProj -c $Configuration $propsReferencias 2>&1 | Out-String
        $codigoBuild = $LASTEXITCODE
        if ($codigoBuild -eq 0) { $compilado = $true }
    }
}
$ErrorActionPreference = "Stop"
Write-Host $salidaBuild
if (-not $compilado) {
    Falta "ni msbuild ni dotnet pudieron compilar worker\TiaWorker.csproj ($marcadorEsperado). Instala Visual Studio Build Tools con la carga de trabajo .NET desktop y revisa la salida anterior."
}
if ($salidaBuild -notmatch [regex]::Escape($marcadorEsperado)) {
    Falta "no se pudo confirmar el origen de las referencias (falta el marcador '$marcadorEsperado' en la salida): revisa la salida de msbuild/dotnet y el target ValidateTiaOpennessReferences del csproj."
}
Write-Host "Origen de referencias confirmado ($marcadorEsperado)."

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

# 3b) Worker C# con sus dependencias gestionadas (Newtonsoft.Json.dll y las
# DLLs del resolvedor Siemens.Collaboration.Net.*). Las DLLs de la API de
# Openness (Siemens.Engineering.*) NO se copian (Private=false y
# SiemensEngineeringCopyLocal=false); se verifica abajo.
Copy-Item (Join-Path $raiz "worker\bin\$Configuration\net48\*") (Join-Path $dist "worker\") -Recurse

# --- 4) Verificación: nada de DLLs de la API de Openness en dist ---
$siemens = Get-ChildItem $dist -Recurse -Filter "Siemens.Engineering.*"
if ($siemens) {
    $nombres = ($siemens | ForEach-Object { $_.Name }) -join ", "
    Falta "dist contiene DLLs de la API de Openness ($nombres): revisa Copy Local=false y SiemensEngineeringCopyLocal=false en el csproj"
}

$tamano = (Get-ChildItem $dist -Recurse | Measure-Object -Property Length -Sum).Sum
Write-Host ""
Write-Host "Empaquetado OK: $dist ($([math]::Round($tamano / 1MB, 1)) MB)"
Write-Host "Contenido: demo.exe, fake_worker.exe, worker\TiaWorker.exe"
Write-Host $avisoFinal
Write-Host "Recuerda: las escrituras son solo para un PROYECTO DE PRUEBA COPIADO."