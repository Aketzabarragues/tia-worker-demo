# Lo NO verificado en este entorno

Lista honesta de todo lo que NO se ejecutó ni verificó en el entorno de
desarrollo (Linux, sin TIA Portal). Motivos literales donde aplique.

## Entorno

- **Sin TIA Portal, sin Windows y sin `Siemens.Engineering` en esta máquina
  Linux**: ninguna operación real de Openness se ejecutó. Todo el
  comportamiento de TIA (diálogos de acceso, transacciones, ExclusiveAccess,
  export, tiempos, rollback) es no verificado.
- **`dotnet` NO instalado**: `dotnet build` del worker NO se ejecutó. Error
  literal obtenido en este entorno:

  ```text
  /bin/bash: line 1: dotnet: command not found
  ```

  Tampoco hay `msbuild` ni `mono`/`csc`: el worker C# NO está compilado.
  Todo `worker/*.cs` y `worker/TiaWorker.csproj` es código NO compilado:
  posible que falle la compilación (sintaxis, namespaces o firmas) y habrá
  que corregirlo en Windows en el primer `msbuild` (checklist:
  `docs/PRUEBAS_WINDOWS.md`, punto 0).
- **Restore de NuGet**: SÍ ejecutado en este entorno para
  `Microsoft.NETFramework.ReferenceAssemblies` 1.0.3 y `Newtonsoft.Json`
  13.0.3 (ambas versiones fijadas). Los `PackageReference` de Siemens
  (`Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.x,
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.x) se
  QUITARON del csproj (habrían duplicado tipos con las referencias por
  HintPath, CS0433): el modo Siemens del resolvedor exige re-añadirlos y
  restaurarlos en Windows; sin verificar aquí.

## Namespaces y compilación (auditoría A)

- Los `using` añadidos se dedujeron de los stubs compile-only de referencia:
  `Siemens.Engineering.SW.Blocks` (reference-stubs/Siemens.Engineering.Step7/
  Blocks.cs:3), `Siemens.Engineering.SW` (Software.cs:3), `Siemens.Engineering.HW`
  (Siemens.Engineering.Base/Hardware.cs:3) y `Siemens.Engineering.Library`
  (Siemens.Engineering.Base/Library.cs:8). Si los ensamblados reales V21
  declaran algo distinto, el primer msbuild fallará con CS0246. No compilado
  aquí (`dotnet: command not found`).
- **Doble referencialización**: el csproj referencia `Siemens.Engineering.Base`
  y `Siemens.Engineering.Step7` vía `<Reference HintPath>` Y, a la vez, el
  `PackageReference Siemens.Collaboration.Net.TiaPortal.Packages.Openness
  21.*`: riesgo de CS0433 (tipos duplicados en dos ensamblados) y MSB3277
  (conflicto de versiones) en el primer build. Sin verificar: el restore no
  se ejecutó aquí.
- **JSON del worker: Newtonsoft.Json 13.0.3 (fijado)** desde el commit de
  refactor; DESVÍA del patrón de referencia, que usa System.Text.Json
  (informe `01_patrones_openness.md:313`). El build en Linux SÍ genera
  `TiaWorker.exe.config` con `AutoGenerateBindingRedirects` (csproj estilo
  SDK): solo genera un redirect para `System.Runtime.CompilerServices.Unsafe`
  (dependencia transitiva); Newtonsoft es versión única, no necesita
  redirect. SIN VERIFICAR: el arranque real de `TiaWorker.exe` en Windows
  (en esta Linux no hay mono; el intento literal falla con
  `cannot execute binary file: Exec format error`, exit 126).
- **`TiaPortalMode.WithoutUserInterface`** (usado por `crear_proyecto` para
  crear un portal headless; citado de SKILL.md:131,142-143) NO aparece en el
  enum del stub (Core.cs:248-251 solo declara `WithUserInterface = 1`):
  riesgo BAJO (la API real V21 probablemente lo declara), pero si no,
  CS0117 en el primer msbuild.
- **Orden de carga del AssemblyResolve** (SKILL.md:44-49: "register the event
  before any Openness type is referenced. This includes method parameters,
  return types, and class properties — not just method bodies"): el
  resolvedor se registra como PRIMERA instrucción de `Program.Main` y todo
  el código que transporta tipos Openness (`ContextoTia` con sus campos
  `TiaPortal`/`Project`/`ExclusiveAccess`/`Transaction`, ya en
  Operaciones/ContextoTia.cs, y las clases de operaciones) se instancia
  dentro de `Program.EjecutarBucle`, marcado `NoInlining`: el JIT de Main no
  resuelve esos tipos. DESVÍA del patrón citado (SKILL.md:48-50: constructor
  estático de Program), que no acota qué IL se compila antes de la primera
  instrucción de Main. El orden real de carga JIT NO se verificó en tiempo
  de ejecución (requiere Windows + TIA real).

## Rutas de API: corregidas por conjetura razonada, nunca ejecutadas (auditoría B)

- Las rutas de PLCs y bibliotecas NO se pudieron verificar contra los stubs
  en el momento de escribir el worker: se hicieron por conjetura
  (`Project.PlcSoftwares`, la lista `{"PlcBlocks","PlcBlockGroup","Blocks"}`,
  la búsqueda de propiedades por "Libr"). La auditoría las marcó como FALSAS
  (rutas inexistentes en los stubs) y se corrigieron siguiendo stubs + probes
  de referencia: `Project.Devices` → `Device.DeviceItems` →
  `GetService<SoftwareContainer>()?.Software as PlcSoftware`
  (probes/plc-graph-create/Program.cs:251-257), `plcSoftware.BlockGroup` →
  `Blocks` + recursión en `Groups` (Blocks.cs:97-98),
  `TiaPortal.GlobalLibraries` + `Project.ProjectLibrary` (Core.cs:231,180).
  Siguen SIN verificar en tiempo de ejecución:
  - Que las compositions sean `IEnumerable` en tiempo de ejecución.
  - `listar_plcs` recorre `Project.Devices` y `Project.DeviceGroups`
    recursivo (Core.cs:196-197; Hardware.cs:69, 99-109). `UngroupedDevicesGroup`
    NO existe en los stubs (búsqueda sin resultados): los dispositivos fuera
    de grupo quedan cubiertos por `Project.Devices`. El nombre de grupo se
    lee vía `GetAttribute("Name")` (Core.cs:89) porque el stub no lo
    declara: a confirmar en Windows.
  - `SystemBlockGroups` (Blocks.cs:108) no se recorre (el probe tampoco).
  - El nombre de la biblioteca del proyecto vía `GetAttribute("Name")`
    (`ProjectLibrary` no declara `Name` en Library.cs:66-74): a confirmar en
    Windows.
- **API del paquete `Openness.Resolver` NO descubierta**: no aparece en las
  referencias clonadas (informe `01_patrones_openness.md`, sección 7: 0
  resultados). El modo `--resolver=siemens` de `worker/Resolucion.cs` es
  defensivo (reflexión por nombre de tipo) y responde
  `resolvedor_no_disponible` si no puede determinarla; los nombres candidatos
  de tipo de setup son conjeturas, NO API verificada.
- **`Projects.Open` sobre un proyecto ya abierto por la GUI** tras `Attach`
  (patrón usado en `conectar`): puede devolver el proyecto existente o lanzar
  excepción recuperable; comportamiento real sin verificar.

## Escritura de atributos y transacciones (auditorías C, H)

- **Atributos escribibles de `PlcBlock`**: el demo acepta SOLO `Name`
  (cadena) y `Number` (entero), la whitelist verificada en
  zc-automation-suite (`PROPIEDADES_EDITABLES`,
  `backend/zc_suite/tia_ops/bloques.py:58`). `Title`/`Comment`/`Author`/
  `Version` son la ruta OFFLINE del simulador SD
  (`backend/zc_suite/simatic/sd/propiedades.py:46`), fuera del alcance del
  demo. El stub no enumera nombres de atributo (`GetAttribute`/`SetAttribute`
  son genéricos, Blocks.cs:77-78). SIN VERIFICAR contra Openness real:
  (a) que `SetAttribute("Name"/"Number")` sea la vía correcta y acepte el
  tipo NATIVO (string/int) — el SDK de zc pasa `str(valor)` en su propia
  frontera (`bloques.py:301`), no verificable aquí contra Openness; si TIA
  exigiera otra forma, los fallos quedan tipados (`error_interno` +
  rollback, o `fallo_silencioso`); (b) los `AccessMode` reales que devuelve
  `GetAttributeInfos`. El caso de contrato C11 usa `Name`: a confirmar el
  comportamiento real en Windows.
- El **rollback real** tras un fallo de `SetAttribute` (o tras un kill duro)
  depende de TIA Portal (`Dispose` sin `CommitOnDispose`, SKILL.md:230-234):
  no se verificó.
- El **dispose del `TiaPortal`** al final de la sesión y antes de reconectar
  (`LiberarPortal`, Core.cs:229): comportamiento real de TIA al disposear una
  sesión attach (diálogos, bloqueos de proyecto) sin verificar.

## Consola y proceso (auditoría J)

- `Console.InputEncoding`/`OutputEncoding` en .NET Framework pueden lanzar
  `IOException` con stdin en pipe: ahora se capturan y degradan con aviso a
  stderr, pero la codificación del sistema resultante (no UTF-8) podría romper
  el wire protocol con caracteres no ASCII: no verificado.

## Muerte del proceso padre en Windows

- Un `TerminateProcess` duro no se puede interceptar en net48 (no hay
  `PosixSignalRegistration`); se cubre con fin de stdin + `ProcessExit` +
  `Console.CancelKeyPress`. El rollback real tras un kill duro depende de TIA
  Portal y no se verificó.

## Python

- La suite de pytest (69 tests) SÍ pasa en este entorno contra el worker
  FALSO. Lo verificado es solo el comportamiento del cliente/protocolo/falso
  en Linux; el worker real no se ejecutó ni una vez.
- `scripts/build_windows.ps1` (PowerShell) NO se ejecutó aquí (Linux): la
  lógica de fallback msbuild/dotnet y el empaquetado PyInstaller de Windows
  (`demo.exe`) no están probados. PyInstaller 6.22.3 existe en esta máquina
  Linux pero no puede cross-compilar a Windows.
- `scripts/coexistencia.py` NO se ejecutó aquí: la rueda
  `siemens_tia_scripting` no está instalada y TIA no existe en Linux. La
  degradación por ausencia de la rueda se prueba parcialmente (mensaje), pero
  la coexistencia real es no verificada.