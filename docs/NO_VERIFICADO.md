# Lo NO verificado en este entorno

Lista honesta de todo lo que NO se ejecutó ni verificó en el entorno de
desarrollo (Linux, sin TIA Portal). Motivos literales donde aplique.

## Qué SÍ está verificado (y qué no equivale a "funciona")

- **El worker C# COMPILA en Linux contra las referencias de `worker/ref/`**:
  csproj estilo SDK (net48) + `Microsoft.NETFramework.ReferenceAssemblies`
  1.0.3 + DLLs copiadas a `worker/ref/` (atribución MIT en NOTICE.md) +
  paquete NuGet `Siemens.Collaboration.Net.TiaPortal.Packages.Openness`
  21.0.1765349347 (build-only, de Siemens AG) como ÚNICA vía de
  referencias (`SiemensEngineeringDirectory` = `worker/ref/`; el csproj NO
  añade `<Reference>` manuales). Comando y
  salida literal (SDK .NET 10.0.405, `global.json` con rollForward
  `latestFeature`):

  ```text
  $ dotnet build worker -c Release
    Determining projects to restore...
    Restored /root/proyectos/tia-worker-demo/worker/TiaWorker.csproj (in 211 ms).
    Resolve Siemens.Engineering assemblies for TIA Portal V21.0 from /root/proyectos/tia-worker-demo/worker/ref
    Referencias Openness: /root/proyectos/tia-worker-demo/worker/ref (UseTiaPortalReferenceStubs=true)
    TiaWorker -> /root/proyectos/tia-worker-demo/worker/bin/Release/net48/TiaWorker.exe

  Build succeeded.
      0 Warning(s)
      0 Error(s)

  Time Elapsed 00:00:01.15
  ```

  La línea "Resolve Siemens.Engineering assemblies ... from .../worker/ref"
  la emite el target `LogSiemensEngineeringDirectory` del paquete
  (copiado a `worker/ref/nuget/`): demuestra que el paquete referenció
  NUESTRAS DLLs y que el build compila SIN TIA instalado. El paquete
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256
  también restaura aquí y trae sus DLLs de runtime
  (`Siemens.Collaboration.Net.*`) al output; NINGUNA DLL de la API de
  Openness (`Siemens.Engineering.*`) se copia (Copy Local=false).

- **Build contra la API real que FALLA con mensaje claro cuando TIA no está**:
  el csproj define `TiaPortalV21Dir` con valor por defecto (ruta V21 estándar
  + fallback V21.1, esquema de `Directory.Build.props:3-7` de tia-portal-mcp)
  y el target `ValidateTiaOpennessReferences` comprueba las DLLs antes de
  resolver. En Linux (sin TIA) la detección automática `Exists(...)` queda en
  false y se siguen usando las referencias de `worker/ref/`; forzar la API
  real falla así (además el paquete avisa por su cuenta, línea
  "Unable to locate Siemens.Engineering assemblies at ..."):

  ```text
  $ dotnet build worker -c Release -p:UseTiaPortalReferenceStubs=false
  ...
    Unable to locate Siemens.Engineering assemblies at C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48. Define property 'TiaPortalLocation' to resolve references from a local directory.
    Referencias Openness: C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48 (UseTiaPortalReferenceStubs=false)
  ... error : No se encontraron las DLLs de referencia de TIA Portal Openness en
  'C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48'. ...
  ```

- **COMPILAR NO es FUNCIONAR**: los stubs lanzan `NotSupportedException` en
  cada miembro; compilar solo prueba sintaxis, namespaces y firmas contra el
  espejo compile-only de la API V21. Ninguna operación real de Openness se
  ejecutó (sin TIA Portal, sin Windows): diálogos de acceso, transacciones,
  ExclusiveAccess, export, tiempos y rollback son no verificados.
- **El worker NO se ejecutó en esta máquina**: es net48 y no hay mono.
  Intento literal de arranque del exe compilado:

  ```text
  $ ./worker/bin/Release/net48/TiaWorker.exe
  /bin/bash: line 1: ./worker/bin/Release/net48/TiaWorker.exe: cannot execute binary file: Exec format error
  ```

  (exit 126; `which mono` → vacío).
- La suite de pytest (73 tests) SÍ pasa en este entorno contra el worker
  FALSO: lo verificado es solo el comportamiento del cliente/protocolo/falso
  en Linux.
- Restore de NuGet ejecutado aquí para `Microsoft.NETFramework.ReferenceAssemblies`
  1.0.3, `Newtonsoft.Json` 13.0.3 y los dos paquetes de Siemens
  (`Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347 y
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256,
  versiones fijadas por encargo). SIN VERIFICAR: el restore y el build en
  Windows (no hay Windows aquí); en Linux el build con los paquetes está
  verde (0 errores, 0 warnings; el paquete es la ÚNICA vía de referencias y
  `dotnet build worker -c Release -v:diag` NO emite ningún "Encountered
  conflict" entre referencias duplicadas).

## Diferencias deliberadas frente al proyecto de referencia

- **`Microsoft.NETFramework.ReferenceAssemblies` 1.0.3** en el csproj:
  permite compilar net48 en Linux sin Mono. La referencia
  (TiaMcpServer.OpennessWorker) compila en Windows y no lo necesita.
  Consecuencia: en Windows real el build usa las DLLs de
  `TiaPortalV21Dir` (`-p:UseTiaPortalReferenceStubs=false`); el paquete no
  interfiere (PrivateAssets=All) pero no se probó allí.
- **Stubs binarios en `worker/ref/`** en vez de compilar los proyectos csproj
  de `reference-stubs/`: la referencia compila los stubs desde el código
  fuente con DelaySign + snk; copiar las DLLs precompiladas (21.0.0.0)
  evita los problemas de firma en Linux. `WinCCUnified` NO se copia: el
  worker no usa sus tipos.
- **JSON con Newtonsoft.Json 13.0.3** por decisión del encargo; DESVÍA del
  patrón de referencia, que usa System.Text.Json (informe
  `01_patrones_openness.md:313`). Opciones de serialización equivalentes
  (camelCase + ignorar nulos), ver `worker/Protocolo.cs`.
- **La comprobación de versión del AssemblyResolve DEGRADA en vez de tirar**:
  el literal citado (SKILL.md:81-82) lanza
  `FileNotFoundException("TIA Portal Openness version does not match", filePath)`
  cuando el `FullName` cargado no coincide con el solicitado. En este demo
  eso MATABA el proceso antes de poder responder: `Main` no tenía try/catch y
  el cliente veía `worker_muerto` sin explicación. `Resolucion.OnAssemblyResolve`
  ahora registra la discrepancia en stderr (versión esperada vs encontrada),
  fija `ErrorDeConfiguracion` con `resolvedor_no_disponible` y devuelve el
  ensamblado igualmente: las operaciones que llaman a `ExigirResolvedor`
  responden el error tipado y `ping` sigue funcionando. Además
  `Program.Main` envuelve `EjecutarBucle` en try/catch: cualquier fallo
  fatal sale por stderr con código de salida ≠ 0 y SIN escribir JSON en
  stdout (el protocolo no se rompe). Por qué: un worker que muere antes de
  responder es indistinguable de un crash para el cliente; un error tipado
  con motivo en stderr es diagnosticable.
- **Ruta de instalación sin registro: fallback en vez de excepción**:
  SKILL.md:109 (`GetOpennessInstallPath`) lanza
  `FileNotFoundException("TIA Portal V21 installation not found in registry.")`
  si el registro no trae `INSTALLPATH`. `Resolucion.DescubrirRutaInstalacion`
  (Resolucion.cs:90-110) DESVÍA: avisa por stderr y cae a la ruta por
  defecto (`C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\
  net48`) en vez de morir, para tolerar instalaciones no estándar; si la
  ruta tampoco contiene las DLLs, `ping` lo refleja en `tia_detectada=false`
  y el resto de operaciones falla tipadas.
- **Binding redirects**: el `TiaWorker.exe.config` generado contiene SOLO
  `<startup>` (VERIFICADO en el build de Linux: no hay ningún
  `<assemblyBinding>`). La afirmación anterior (un redirect para
  `System.Runtime.CompilerServices.Unsafe` como dependencia transitiva de
  Newtonsoft) era FALSA: la nuspec de Newtonsoft.Json 13.0.3 no declara
  ninguna dependencia para `.NETFramework4.5` (grupo vacío), la DLL se usa
  de `lib/net45`, se copia localmente (está en el directorio de salida) y es
  versión única 13.0.0.0 → no hace falta NINGÚN redirect. Si al compilar en
  Windows apareciera algún redirect (dependencias transitivas distintas),
  anótarlo en RESULTADOS.md como observación, no como premisa. SIN
  VERIFICAR: el arranque real de `TiaWorker.exe` en Windows (arriba:
  `Exec format error` en Linux).

## Miembros de la API real NO presentes en los stubs (reflexión + api_no_verificada)

Regla del demo: todo llamado Openness cita `reference-stubs/<fichero>:<línea>`;
lo que NO está en el stub se resuelve por reflexión y, si falta en tiempo de
ejecución, responde el tipo de error `api_no_verificada`. Estos son los casos:

- **`TiaPortalMode.WithoutUserInterface`** (portal headless de
  `crear_proyecto`; citado de SKILL.md:131,142-143): el enum del stub solo
  declara `WithUserInterface = 1` (Core.cs:248-251). `EscrituraOperaciones.
  CrearPortalHeadless` lo resuelve con `Enum.Parse` en tiempo de ejecución;
  si el ensamblado cargado no lo declara → `api_no_verificada`.
- **Constructor `TiaPortal(TiaPortalMode)`**: el `TiaPortal` del stub es
  `abstract` y sin constructor (Core.cs:229); la API real lo tiene concreto
  (informe `01_patrones_openness.md:75`). `CrearPortalHeadless` busca el
  constructor por reflexión; si no existe → `api_no_verificada`.
- **Nombre de los grupos de dispositivos** (`listar_plcs`): `DeviceUserGroup`
  no declara `Name` en el stub (Hardware.cs:99-106); se lee vía
  `IEngineeringObject.GetAttribute("Name")` (Core.cs:89), mismo precedente
  que `ProjectLibrary` (Library.cs:66). A confirmar en Windows.
- **Nombres de atributo y tipos de `PlcBlock`**: el demo acepta solo
  `Name` (cadena) y `Number` (entero), la whitelist verificada en
  zc-automation-suite (`PROPIEDADES_EDITABLES`,
  `backend/zc_suite/tia_ops/bloques.py:58`); `Title`/`Comment`/`Author`/
  `Version` son la ruta OFFLINE del simulador SD
  (`backend/zc_suite/simatic/sd/propiedades.py:46`), fuera del alcance del
  demo. El stub no enumera atributos (`GetAttribute`/`SetAttribute` son
  genéricos, Blocks.cs:77-78). SIN VERIFICAR: que `SetAttribute` acepte el
  tipo NATIVO (string/int) — el SDK de zc pasa `str(valor)` en su propia
  frontera (`bloques.py:301`), no verificable aquí contra Openness. Si TIA
  exigiera otra forma, los fallos quedan tipados (`error_interno` +
  rollback, o `fallo_silencioso` por releer). Los `AccessMode` reales de
  `GetAttributeInfos` (mapeo propio del demo en `listar_atributos`,
  Core.cs:22-27) tampoco se verificaron.
- **API del paquete `Openness.Resolver` DESCUBIERTA, pero SIN EJECUTAR**: la
  API real está documentada en el XML doc del paquete y en su README (copias
  citables en `worker/ref/nuget/`): `Siemens.Collaboration.Net.Api.Global`
  (paquete transitivo `Siemens.Collaboration.Net`, "Gets the access to global
  information"), extensión `GlobalExtensions.Openness(IGlobal)` →
  `IOpennessMarker` ("Gets access to operating system related methods") y
  `OpennessMarkerExtensions.Initialize(...)` ("Initializes openness and
  attaches to the assembly resolve event"). El modo `--resolver=siemens` de
  `worker/Resolucion.cs` llama el literal del README oficial
  `Api.Global.Openness().Initialize()` y degrada con
  `resolvedor_no_disponible` si lanza. SIN VERIFICAR: (1) que `Initialize()`
  sin argumentos compile/ejecute en Windows con la sobrecarga y los valores
  por defecto reales del paquete (en Linux solo se verificó la COMPILACIÓN);
  (2) el comportamiento runtime del resolvedor (registro, procesos,
  `TiaPortalLocation`, resolución V21→V21.1: documentado por Siemens en su
  README, no probado aquí); (3) el orden REAL de enganche del AssemblyResolve
  por el paquete frente al JIT de `Main`/`EjecutarBucle` en Windows; (4) la
  identidad de ensamblado fuerte de las DLLs de `worker/ref/` (snk del
  proyecto de referencia) frente a las DLLs reales de Siemens: si difiere,
  un exe compilado contra referencias NO podría cargar las DLLs reales en
  net48 (vía c del README).

## Rutas de API verificadas contra stubs, sin ejecutar

- `listar_plcs` recorre `Project.Devices` (Core.cs:197) y
  `Project.DeviceGroups` recursivo (Core.cs:196; Hardware.cs:69, 99-109).
  **`UngroupedDevicesGroup` NO existe en los stubs** (búsqueda sin
  resultados, a diferencia de lo que recorren los probes de referencia):
  los dispositivos fuera de grupo quedan cubiertos por `Project.Devices`;
  si la API real exigiera el grupo "sin agrupar" explícito, los PLC ahí
  pueden no aparecer — a confirmar en Windows.
- Bloques: `PlcSoftware.BlockGroup` → `Blocks` + recursión en `Groups`
  (Blocks.cs:97-98). `SystemBlockGroups` (Blocks.cs:108) NO se recorre (el
  probe de referencia tampoco).
- Bibliotecas: `TiaPortal.GlobalLibraries` (Core.cs:231) +
  `Project.ProjectLibrary` (Core.cs:180).
- Que las compositions sean `IEnumerable` en tiempo de ejecución real: los
  stubs lo declaran, TIA real no se ejecutó.
- **`Projects.Open` sobre un proyecto ya abierto por la GUI** tras `Attach`
  (patrón usado en `conectar`): puede devolver el proyecto existente o
  lanzar excepción recuperable; comportamiento real sin verificar.
- **Orden de carga del AssemblyResolve** (SKILL.md:44-49): el resolvedor se
  registra como PRIMERA instrucción de `Program.Main` y el código que
  transporta tipos Openness vive en `Program.EjecutarBucle` (NoInlining).
  El orden REAL de carga JIT solo se verifica en Windows con TIA.

## Escritura, transacciones y ciclo de vida

- El **rollback real** tras un fallo de `SetAttribute` (o tras un kill duro)
  depende de TIA Portal (`Dispose` sin `CommitOnDispose`, SKILL.md:230-234):
  no se verificó.
- El **dispose del `TiaPortal`** al final de la sesión y antes de reconectar
  (`LiberarPortal`, Core.cs:229): comportamiento real de TIA al disposear una
  sesión attach (diálogos, bloqueos de proyecto) sin verificar.

## Consola y proceso

- `Console.InputEncoding`/`OutputEncoding` en .NET Framework pueden lanzar
  `IOException` con stdin en pipe: se capturan y degradan con aviso a
  stderr, pero la codificación del sistema resultante (no UTF-8) podría
  romper el wire protocol con caracteres no ASCII: no verificado.
- Un `TerminateProcess` duro no se puede interceptar en net48 (no hay
  `PosixSignalRegistration`); se cubre con fin de stdin + `ProcessExit` +
  `Console.CancelKeyPress`. El rollback real tras un kill duro depende de
  TIA Portal y no se verificó.

## Scripts de Windows

- `scripts/build_windows.ps1` (PowerShell) NO se ejecutó aquí (Linux; sin pwsh
  ni siquiera para validar la sintaxis). Comportamiento ACTUAL: por defecto
  compila contra las referencias de `worker/ref/` (SIN TIA instalado) y avisa
  explícitamente de que NO es operable contra un TIA real; con
  `-ContraTiaReal` detecta la instalación real (registro `INSTALLPATH` +
  rutas por defecto, lógica previa) y compila con
  `-p:UseTiaPortalReferenceStubs=false -p:TiaPortalV21Dir=...`, fallando con
  mensaje claro si TIA no está. La verificación de `dist` filtra SOLO
  `Siemens.Engineering.*` (las DLLs de la API de Openness no deben ir
  empaquetadas); las DLLs del resolvedor `Siemens.Collaboration.Net.*` SÍ se
  esperan en el output (dependencias de runtime de `--resolver=siemens`).
  Codificación: el fichero es UTF-8 CON BOM (sin BOM, Windows PowerShell 5.1
  lo lee como ANSI y rompía los acentos: "encontrÃ³") y fija
  `[Console]::OutputEncoding` a UTF-8 al inicio; la corrección NO se probó en
  Windows. El fallback msbuild/dotnet y el empaquetado PyInstaller (`demo.exe`)
  tampoco están probados. PyInstaller 6.22.3 existe en esta máquina Linux pero
  no puede cross-compilar a Windows.
- `scripts/compilar_sin_sdk.ps1`, `scripts/compilar_tui_windows.ps1` y
  `scripts/preparar_windows.ps1` NO se han ejecutado en Windows: aquí no hay
  Windows ni siquiera pwsh (ni su sintaxis PowerShell está validada). Tampoco
  se ha probado la detección de TIA por registro (`INSTALLPATH`), ni el
  empaquetado PyInstaller a `.exe`, ni el arranque del exe que generan.
- SÍ verificada en Linux la LÍNEA DE COMPILACIÓN con `csc` (la misma lista de
  `-r:` y los mismos flags que arma `compilar_sin_sdk.ps1`, con las
  reference assemblies versionadas de `worker/tools/ref_net48/`, las DLLs de
  `worker/ref/` y las del resolvedor de `artefactos/linux-64/`): el worker
  completo (los 7 `.cs`) compila sin errores ni warnings y el exe sale
  `PE32 executable for MS Windows`. Comando y salida literales (compilador
  Roslyn del SDK, `csc.dll` 5.9.0 con host .NET 10 — el `csc.exe` net472
  versionado en `worker/tools/roslyn_net472/` es el MISMO frontend Roslyn
  pero NO se ejecutó aquí: es un exe .NET Framework y en Linux no hay mono):

  ```text
  $ dotnet /usr/local/dotnet/sdk/10.0.405/Roslyn/bincore/csc.dll \
      -nologo -noconfig -nostdlib+ -target:exe -langversion:latest \
      -subsystemversion:6.00 -out:/tmp/opencode/salida/TiaWorker_csc.exe \
      -r:worker/tools/ref_net48/mscorlib.dll -r:worker/tools/ref_net48/System.dll \
      -r:worker/tools/ref_net48/System.Core.dll \
      -r:artefactos/linux-64/Newtonsoft.Json.dll \
      -r:worker/ref/Siemens.Engineering.Base.dll -r:worker/ref/Siemens.Engineering.Step7.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.CoreExtensions.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.Logging.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.OperatingSystem.Windows.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.dll \
      -r:artefactos/linux-64/Siemens.Collaboration.Net.Windows.Authentication.dll \
      -r:artefactos/linux-64/System.CodeDom.dll \
      -r:artefactos/linux-64/System.IO.FileSystem.AccessControl.dll \
      -r:artefactos/linux-64/System.Security.AccessControl.dll \
      -r:artefactos/linux-64/System.Security.Principal.Windows.dll \
      worker/Program.cs worker/Protocolo.cs worker/Resolucion.cs \
      worker/Operaciones/ContextoTia.cs worker/Operaciones/EscrituraOperaciones.cs \
      worker/Operaciones/LecturaOperaciones.cs worker/Operaciones/OperacionBase.cs
  exit=0
  $ file /tmp/opencode/salida/TiaWorker_csc.exe
  /tmp/opencode/salida/TiaWorker_csc.exe: PE32 executable for MS Windows 6.00 (console), Intel i386 Mono/.Net assembly, 3 sections
  ```

  Esto valida que el código del worker NO depende del SDK (ni de
  `Nullable`/`ImplicitUsings`/`GenerateAssemblyInfo` del csproj): compila con
  `csc` directo. NO valida que el `csc.exe` net472 versionado ejecute en
  Windows (no hay mono aquí), ni que el exe resultante arranque en Windows
  (mismo límite que el exe de msbuild: net48 sin mono).
- `scripts/coexistencia.py` NO se ejecutó aquí: la rueda
  `siemens_tia_scripting` no está instalada y TIA no existe en Linux. La
  degradación por ausencia de la rueda se prueba parcialmente (mensaje),
  pero la coexistencia real es no verificada.

## Artefactos generados en Linux (`artefactos/linux-64/`)

- Los binarios de `artefactos/linux-64/` se generaron en Linux (x86-64)
  y NO se han ejecutado en Windows:
  - `TiaWorker.exe` es net48: en Linux NO arranca (`cannot execute binary
    file: Exec format error`, exit 126; sin mono). Su arranque real en
    Windows, junto a sus DLLs de runtime, tampoco está verificado (mismo
    exe que el de `worker/bin/`: aquí no hay Windows).
  - `demo` y `fake_worker` son binarios PyInstaller de LINUX: no sirven en
    Windows. Los `demo.exe`/`fake_worker.exe` de Windows los genera
    `scripts/build_windows.ps1` (PyInstaller no cross-compila) y tampoco
    están probados aquí.
- SÍ verificado en Linux: `fake_worker` responde a `ping` y `demo --fake`
  ejecuta el flujo completo (lanza el worker falso, ping/portales/
  proyecto_info, salida con exit 0) — salida literal en
  `artefactos/linux-64/NOTAS.md`.
- El worker compilado contra las referencias de `worker/ref/` NO puede
  operar un TIA real de forma fiable (identidad de ensamblado fuerte, vía
  c del README): en Windows hay que recompilar con `-ContraTiaReal`.