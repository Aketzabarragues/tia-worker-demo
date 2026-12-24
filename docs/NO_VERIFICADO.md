# Lo NO verificado en este entorno

Lista honesta de todo lo que NO se ejecutó ni verificó en el entorno de
desarrollo (Linux, sin TIA Portal). Motivos literales donde aplique.

## Entorno

- **Sin TIA Portal, sin Windows y sin `Siemens.Engineering` en esta máquina
  Linux**: ninguna operación real de Openness se ejecutó. Todo el comportamiento
  de TIA (diálogos de acceso, transacciones, ExclusiveAccess, export,
  tiempos) es no verificado.
- **`dotnet` NO instalado**: `dotnet build` del worker NO se ejecutó. Error
  literal obtenido en este entorno:

  ```text
  /bin/bash: line 1: dotnet: command not found
  ```

  Tampoco hay `msbuild` ni `mono`/`csc`: el worker C# NO está compilado.
  Todo `worker/*.cs` y `worker/TiaWorker.csproj` es código NO compilado:
  posible que falle la compilación (sintaxis, namespaces o firmas) y habrá
  que corregirlo en Windows en el primer `msbuild`.
- **Restore de NuGet NO ejecutado**: los `PackageReference` del csproj
  (`System.Text.Json`, `Siemens.Collaboration.Net.TiaPortal.Packages.Openness`
  21.x, `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.x) no se
  restauraron ni resolvieron aquí; las versiones flotantes (`8.*`, `21.*`,
  `2.*`) hay que validarlas en Windows.

## API de Openness no citada en las referencias

- **API del paquete `Openness.Resolver` NO descubierta**: no aparece en las
  referencias clonadas (informe `01_patrones_openness.md`, sección 7: 0
  resultados). El modo `--resolver=siemens` de `worker/Resolucion.cs` es
  defensivo (reflexión por nombre de tipo) y responde
  `resolvedor_no_disponible` si no puede determinarla; los nombres candidatos
  de tipo de setup son conjeturas, NO API verificada.
- **Rutas de enumeración hechas por reflexión** (NO están en el informe; si
  fallan, la operación responde `api_no_verificada`):
  - `Project` → colección de PLCs (`PlcSoftwares`) y nombres de `PlcSoftware`.
  - `PlcSoftware` → colección de bloques (`PlcBlocks` / `PlcBlockGroup` /
    `Blocks`): se prueban los tres nombres por reflexión.
  - `Project` → colección de bibliotecas (propiedad cuyo nombre contenga
    "Libr").
  - Que las colecciones (compositions) sean `IEnumerable` en tiempo de
    ejecución.
- **Escritura de propiedades de `PlcBlock`**: qué propiedades son escribibles
  de verdad no está verificado (`cambiar_propiedad` fija por reflexión, relee
  y responde `fallo_silencioso` si el valor no cambió).
- **`Projects.Open` sobre un proyecto ya abierto por la GUI** tras `Attach`
  (patrón usado en `conectar`): puede devolver el proyecto existente o lanzar
  excepción recuperable; comportamiento real sin verificar.
- **Namespace exacto de `PlcBlockGroup`/`PlcSoftware`**: se infiere del stub
  `Siemens.Engineering.Step7/Blocks.cs`; solo el namespace de `PlcBlock`
  (`Siemens.Engineering.SW.Blocks`) es literal citado (Blocks.cs:87).
- **Muerte del proceso padre en Windows**: un `TerminateProcess` duro no se
  puede interceptar en net48 (no hay `PosixSignalRegistration`); se cubre con
  fin de stdin + `ProcessExit` + `Console.CancelKeyPress`. El rollback real
  tras un kill duro depende de TIA Portal y no se verificó.

## Python

- La suite de pytest (66 tests) SÍ pasa en este entorno contra el worker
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