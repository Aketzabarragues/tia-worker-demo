# Compila el worker C# (net48) en Windows SIN el SDK de .NET.
#
# Uso:  .\scripts\compilar_sin_sdk.ps1 [-ContraReferencias] [-RutaRoslyn <dir>]
#          [-RutaRefAssemblies <dir>] [-RutaApiTia <dir>]
#
# POR QUÉ EXISTE: el worker es .NET Framework 4.8 (no .NET Core): para
# EJECUTARSE solo necesita el .NET Framework 4.8 que ya trae Windows
# 10/11/TIA, pero para COMPILARSE normalmente se usa msbuild/dotnet (SDK
# de .NET). La máquina objetivo solo puede instalar Python, así que este
# script compila con Roslyn directamente:
#   - Compilador: worker/tools/roslyn_net472/csc.exe (Microsoft.Net.
#     Compilers.Toolset 5.13.0, MIT; corre en .NET Framework puro, SIN
#     runtime .NET Core; procedencia y subconjunto en worker/tools/README.md).
#   - Reference assemblies net48: worker/tools/ref_net48/ (mscorlib, System,
#     System.Core — las ÚNICAS 3 que usa el código del worker).
# No se instala NADA en la máquina: todo viene en el repo.
# -RutaRoslyn / -RutaRefAssemblies permiten apuntar a directorios
# alternativos (csc.exe o csc.dll+dotnet; directorio de reference assemblies).
#
# ORIGEN DE LAS DLLS DE OPENNESS (decidido por flags):
#   POR DEFECTO: la API REAL de TIA Portal V21/V21.1. Detección: -RutaApiTia
#   explícita; si no, registro HKLM\SOFTWARE\Siemens\Automation\InstalledApps\
#   Totally Integrated Automation Portal V21 (valor INSTALLPATH, patrón de
#   SKILL.md:95-97 ya citado en el repo) y rutas por defecto V21/V21.1.
#   Si no la encuentra, FALLA con mensaje claro.
#   -ContraReferencias: compila contra worker/ref/ (DLLs de compilación 21.0.0.0
#   del proyecto MIT tia-portal-mcp; NOTICE.md). El exe resultante Sirve para
#   probar la TUI y el protocolo, NO para operar un TIA real de forma fiable
#   (identidad de ensamblado fuerte sin verificar; docs/NO_VERIFICADO.md).
#
# SALIDA: worker\bin\Release\net48\TiaWorker.exe + TiaWorker.exe.config + las
# DLLs de runtime copiadas al lado (Newtonsoft.Json.dll y las
# Siemens.Collaboration.Net*.dll con sus dependencias System.*.dll). Las DLLs
# de la API de Openness (Siemens.Engineering.*) NO se copian (mismo criterio
# que el csproj: Copy Local=false; en runtime las resuelve la instalación de
# TIA vía el AssemblyResolve del worker).
#
# FLAGS DE CSC (verificados en Linux con el csc.dll del SDK, misma línea):
#   -noconfig: ignora csc.rsp (referencias por nombre simple; aquí todo va
#   con ruta explícita). -nostdlib+: no referencia mscorlib automáticamente
#   (se pasa explícito desde ref_net48/). -subsystemversion:6.00: alinea el
#   PE con el que genera msbuild/dotnet build (el default de csc es 4.00;
#   ambos válidos en Windows, se prefiere consistencia con los artefactos).
#
# CODIFICACIÓN: UTF-8 CON BOM (sin BOM, PowerShell 5.1 lo lee como ANSI y los
# acentos se ven rotos). [Console]::OutputEncoding a UTF-8 al inicio.
#
# NO ejecutado en Windows (el entorno de desarrollo es Linux); la línea de
# compilación con csc SÍ se verificó en Linux: docs/NO_VERIFICADO.md.

[CmdletBinding()]
param(
    [switch]$ContraReferencias,
    [string]$RutaRoslyn,
    [string]$RutaRefAssemblies,
    [string]$RutaApiTia
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
    # En consolas sin codificación configurable se continúa con la del sistema.
}
$OutputEncoding = [System.Text.Encoding]::UTF8

$raiz = Split-Path -Parent $PSScriptRoot

function Falta([string]$mensaje) {
    Write-Host "ERROR: $mensaje" -ForegroundColor Red
    exit 1
}

# --- 0) Origen de las DLLs de Openness ---
$workerRef = Join-Path $raiz "worker\ref"
if ($RutaApiTia) {
    if (-not (Test-Path (Join-Path $RutaApiTia "Siemens.Engineering.Base.dll")) -or
        -not (Test-Path (Join-Path $RutaApiTia "Siemens.Engineering.Step7.dll"))) {
        Falta "-RutaApiTia='$RutaApiTia' no contiene Siemens.Engineering.Base.dll y Siemens.Engineering.Step7.dll"
    }
    $ApiOpenness = $RutaApiTia
    $modo = "API_REAL:$ApiOpenness"
    $avisoFinal = "Exe compilado contra la API REAL de TIA indicada en -RutaApiTia ($ApiOpenness)."
} elseif ($ContraReferencias) {
    if (-not (Test-Path (Join-Path $workerRef "Siemens.Engineering.Base.dll"))) {
        Falta "faltan las DLLs de compilación en $workerRef (deberían estar versionadas; revisa el clone)"
    }
    $ApiOpenness = $workerRef
    $modo = "REFERENCIAS:$workerRef"
    Write-Host "AVISO: compilando contra las referencias de worker/ref/, NO contra una instalación de TIA." -ForegroundColor Yellow
    Write-Host "       Sirve para probar la TUI y el protocolo (y el worker falso), NO para operar un TIA real." -ForegroundColor Yellow
    $avisoFinal = "Exe compilado contra las referencias de worker/ref/ (NO contra una instalación de TIA): sirve para probar la TUI y el protocolo, no para operar un TIA real."
} else {
    # API REAL de TIA Portal V21/V21.1: -RutaApiTia, registro INSTALLPATH
    # (patrón SKILL.md:95-97, igual que build_windows.ps1) y rutas por defecto.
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
    $ApiOpenness = Obtener-RutaPublicApi
    if (-not $ApiOpenness) {
        Falta "no se encontró la API pública de Openness (registro HKLM:...InstalledApps...Totally Integrated Automation Portal V21 ni rutas por defecto V21/V21.1). Sin las DLLs de TIA el exe NO podrá operar un TIA real. Instala TIA Portal V21/V21.1, o bien pasa -ContraReferencias para compilar contra worker/ref/ (Sirve para probar la TUI y el protocolo, NO para operar un TIA real), o indica la carpeta PublicAPI\V21\net48 con -RutaApiTia."
    }
    $modo = "API_REAL:$ApiOpenness"
    $avisoFinal = "Exe compilado contra la API REAL de TIA ($ApiOpenness)."
}
Write-Host "DLLs de Openness: $ApiOpenness"

# --- 1) Compilador Roslyn ---
$cscExe = $null
$cscDll = $null
if ($RutaRoslyn) {
    if (Test-Path (Join-Path $RutaRoslyn "csc.exe")) {
        $cscExe = Join-Path $RutaRoslyn "csc.exe"
    } elseif (Test-Path (Join-Path $RutaRoslyn "csc.dll")) {
        $cscDll = Join-Path $RutaRoslyn "csc.dll"
    } else {
        Falta "-RutaRoslyn='$RutaRoslyn' no contiene ni csc.exe ni csc.dll"
    }
} else {
    $cscBundled = Join-Path $raiz "worker\tools\roslyn_net472\csc.exe"
    if (Test-Path $cscBundled) {
        $cscExe = $cscBundled
    } else {
        # Respaldo: SDK de .NET ya instalado en la máquina (NO es el escenario
        # objetivo, pero si existe dotnet, su Roslyn bincore sirve igual).
        $dotnetCmd = Get-Command dotnet -ErrorAction SilentlyContinue
        if ($dotnetCmd) {
            $candidata = Get-ChildItem "C:\Program Files\dotnet\sdk\*\Roslyn\bincore\csc.dll" -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($candidata) { $cscDll = $candidata.FullName }
        }
        if (-not $cscDll) {
            Falta "no se encontró el compilador: falta worker\tools\roslyn_net472\csc.exe (debería estar versionado; revisa el clone) y no hay SDK de .NET con Roslyn en la máquina. Puedes indicar uno con -RutaRoslyn <dir con csc.exe o csc.dll>."
        }
        Write-Host "Aviso: usando el Roslyn del SDK de .NET de la máquina ($cscDll); se requiere dotnet en el PATH."
    }
}
if ($cscDll -and -not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    Falta "-RutaRoslyn apunta a csc.dll pero no hay dotnet en el PATH (el bincore del SDK necesita el runtime .NET; para compilar SIN instalar nada usa worker/tools/roslyn_net472/csc.exe)"
}

# --- 2) Reference assemblies de .NET Framework 4.8 ---
if ($RutaRefAssemblies) {
    $refDir = $RutaRefAssemblies
} else {
    $refDir = Join-Path $raiz "worker\tools\ref_net48"
}
foreach ($dll in @("mscorlib.dll", "System.dll", "System.Core.dll")) {
    if (-not (Test-Path (Join-Path $refDir $dll))) {
        Falta "faltan las reference assemblies en '$refDir' (se esperaba $dll). Indica un directorio completo con -RutaRefAssemblies."
    }
}
Write-Host "Reference assemblies net48: $refDir"

# --- 3) Newtonsoft.Json.dll 13.0.3 (referencia + runtime) ---
$candidatosNewtonsoft = @(
    (Join-Path $raiz "artefactos\linux-64\Newtonsoft.Json.dll"),
    (Join-Path $env:USERPROFILE ".nuget\packages\newtonsoft.json\13.0.3\lib\net45\Newtonsoft.Json.dll"),
    (Join-Path $raiz "worker\bin\Release\net48\Newtonsoft.Json.dll")
)
$Newtonsoft = $candidatosNewtonsoft | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Newtonsoft) {
    Falta "no se encontró Newtonsoft.Json.dll 13.0.3 (buscado en artefactos\linux-64, %USERPROFILE%\.nuget\packages\newtonsoft.json\13.0.3\lib\net45 y worker\bin\Release\net48)"
}

# --- 4) DLLs del resolvedor Siemens (referencia + runtime) ---
# Son ensamblados PE .NET (cabecera MZ, no binarios Linux): copiarlos de
# artefactos\linux-64 a worker\bin\Release\net48 es coherente; el exe los
# carga como dependencias de runtime junto al .exe.
$resolverNombres = @(
    "Siemens.Collaboration.Net.dll",
    "Siemens.Collaboration.Net.CoreExtensions.dll",
    "Siemens.Collaboration.Net.Logging.dll",
    "Siemens.Collaboration.Net.OperatingSystem.Windows.dll",
    "Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.dll",
    "Siemens.Collaboration.Net.Windows.Authentication.dll"
)
$dependenciasSystem = @(
    "System.CodeDom.dll",
    "System.IO.FileSystem.AccessControl.dll",
    "System.Security.AccessControl.dll",
    "System.Security.Principal.Windows.dll"
)
$candidatosResolver = @(
    (Join-Path $raiz "artefactos\linux-64"),
    (Join-Path $raiz "worker\bin\Release\net48")
)
$dirResolver = $null
foreach ($candidato in $candidatosResolver) {
    $completo = $true
    foreach ($nombre in ($resolverNombres + $dependenciasSystem)) {
        if (-not (Test-Path (Join-Path $candidato $nombre))) { $completo = $false; break }
    }
    if ($completo) { $dirResolver = $candidato; break }
}
if (-not $dirResolver) {
    Falta "no se encontró el conjunto completo de DLLs del resolvedor (buscado en artefactos\linux-64 y worker\bin\Release\net48; deberían estar versionadas en artefactos\)"
}
Write-Host "DLLs del resolvedor: $dirResolver"

# --- 5) Fuentes del worker: enumeracion robusta de TODOS los .cs ---
# (antes era una lista manual de 7; la Fase 2 anadio 5 en Operaciones y
# el exe fallaba con CS0246. Se enumeran worker\ y worker\Operaciones\
# para que un fichero nuevo no vuelva a quedarse fuera.)
$fuentes = @(
    Get-ChildItem (Join-Path $raiz "worker") -Filter "*.cs" -File |
        Sort-Object Name | ForEach-Object { $_.FullName }
    Get-ChildItem (Join-Path $raiz "worker\Operaciones") -Filter "*.cs" -File |
        Sort-Object Name | ForEach-Object { $_.FullName }
)
if ($fuentes.Count -eq 0) { Falta "no se encontro ningun .cs en worker\ ni worker\Operaciones (clone incompleto?)" }
foreach ($fuente in $fuentes) {
    if (-not (Test-Path $fuente)) { Falta "falta la fuente $fuente (clone incompleto?)" }
}
Write-Host "Fuentes del worker ($($fuentes.Count) .cs):"
foreach ($fuente in $fuentes) { Write-Host "  $fuente" }

# --- 6) Compilar ---
$dirSalida = Join-Path $raiz "worker\bin\Release\net48"
New-Item -ItemType Directory -Path $dirSalida -Force | Out-Null
$exe = Join-Path $dirSalida "TiaWorker.exe"
$enCurso = Get-Process -Name "TiaWorker" -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -eq $exe }
if ($enCurso) {
    Falta "hay un TiaWorker en ejecucion (pid $($enCurso.Id -join ', ')): cierralo antes de recompilar; el exe bloqueado no se puede sustituir"
}
if (Test-Path $exe) {
    try { Remove-Item $exe -Force } catch {
        Falta "no se pudo sustituir $exe (esta bloqueado): cierralo y vuelve a compilar"
    }
}

$argumentos = @(
    "-nologo", "-noconfig", "-nostdlib+",
    "-target:exe", "-langversion:latest", "-subsystemversion:6.00",
    "-out:$exe",
    "-r:$(Join-Path $refDir 'mscorlib.dll')",
    "-r:$(Join-Path $refDir 'System.dll')",
    "-r:$(Join-Path $refDir 'System.Core.dll')",
    "-r:$Newtonsoft",
    "-r:$(Join-Path $ApiOpenness 'Siemens.Engineering.Base.dll')",
    "-r:$(Join-Path $ApiOpenness 'Siemens.Engineering.Step7.dll')"
)
foreach ($nombre in $resolverNombres) { $argumentos += "-r:$(Join-Path $dirResolver $nombre)" }
foreach ($nombre in $dependenciasSystem) { $argumentos += "-r:$(Join-Path $dirResolver $nombre)" }
$argumentos += $fuentes

if ($cscExe) {
    Write-Host "Compilando con $cscExe..."
    & $cscExe @argumentos
} else {
    Write-Host "Compilando con dotnet $cscDll..."
    & dotnet $cscDll @argumentos
}
$codigo = $LASTEXITCODE
if ($codigo -ne 0) {
    Falta "csc falló con código $codigo; revisa los errores de compilación anteriores"
}
if (-not (Test-Path $exe)) {
    Falta "csc terminó sin error pero no generó $exe"
}

# --- 7) Config + DLLs de runtime junto al exe ---
# TiaWorker.exe.config igual al que genera msbuild (solo <startup> net48;
# verificado en el build de Linux: sin binding redirects).
@'
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <startup>
    <supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.8" />
  </startup>
</configuration>
'@ | Set-Content -Path (Join-Path $dirSalida "TiaWorker.exe.config") -Encoding UTF8

Copy-Item $Newtonsoft $dirSalida -Force
foreach ($nombre in ($resolverNombres + $dependenciasSystem)) {
    Copy-Item (Join-Path $dirResolver $nombre) $dirSalida -Force
}
# Las DLLs de la API de Openness NO se copian (Copy Local=false, igual que el
# csproj): en runtime las resuelve la instalación de TIA vía AssemblyResolve.

# Modo de compilación para que scripts/preparar_windows.ps1 lo reporte.
[Environment]::SetEnvironmentVariable("TIA_WORKER_MODO", $modo, "Process")

Write-Host ""
Write-Host "Compilación OK (sin SDK de .NET): $exe" -ForegroundColor Green
Write-Host $avisoFinal
Write-Host "DLLs de runtime copiadas al lado: Newtonsoft.Json.dll + $($resolverNombres.Count + $dependenciasSystem.Count) del resolvedor/dependencias."
Write-Host "Para usarlo:  python -m demo_app.tui --worker `"$exe`" --resolver=propio"