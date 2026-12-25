# worker/tools/ — herramientas de compilación versionadas

Binarios versionados para poder compilar el worker en una máquina Windows
SIN instalar el SDK de .NET (la máquina del usuario solo puede instalar
Python; .NET Framework 4.8 ya viene con Windows/TIA). Los usan
`scripts/compilar_sin_sdk.ps1` y `scripts/preparar_windows.ps1`.
Atribución de licencias en `NOTICE.md`.

## roslyn_net472/ — compilador Roslyn que corre en .NET Framework

Procedencia: paquete NuGet `Microsoft.Net.Compilers.Toolset` 5.13.0
(MIT, .NET Foundation; `license type="expression"` MIT en su nuspec),
subdirectorio `tasks/net472/`. Copiado íntegramente el subconjunto que
necesita `csc.exe` para compilar C#:

- `csc.exe` + `csc.exe.config` — el compilador C# y sus binding redirects.
  Es un exe .NET Framework (sku v4.7.2): corre en el .NET Framework 4.8 que
  ya trae Windows 10/11 y TIA Portal, SIN runtime .NET (Core).
- `Microsoft.CodeAnalysis.dll`, `Microsoft.CodeAnalysis.CSharp.dll`,
  `Microsoft.CodeAnalysis.ExternalAccess.RazorCompiler.dll` — el compilador.
- `System.Buffers.dll`, `System.Collections.Immutable.dll`,
  `System.Memory.dll`, `System.Numerics.Vectors.dll`,
  `System.Reflection.Metadata.dll`, `System.Runtime.CompilerServices.Unsafe.dll`,
  `System.Text.Encoding.CodePages.dll`, `System.Threading.Tasks.Extensions.dll`
  — dependencias net472 del compilador (los binding redirects de
  `csc.exe.config` las fijan).

NO se copiaron del paquete: `csc.rsp` (referencias por nombre simple que el
script sustituye por rutas explícitas + `-noconfig`), localizaciones,
`Microsoft.CodeAnalysis.VisualBasic/Scripting*.dll` (VB/C# scripting: el
worker es C# sin scripting), `Microsoft.Build.Tasks.CodeAnalysis.dll` y los
`.targets` (solo para MSBuild), `VBCSCompiler.exe`/`csi.exe` (servidor de
compilación y REPL: `csc.exe` funciona en proceso con fallback propio),
`Microsoft.DiaSymReader.Native.*.dll` (info de depuración nativa: la
compilación normal no las carga; el bincore netcore del SDK tampoco las
lleva y compila igual) y `Microsoft.CodeAnalysis.CSharp.Scripting.dll`.

## ref_net48/ — reference assemblies de .NET Framework 4.8

Procedencia: paquete NuGet
`Microsoft.NETFramework.ReferenceAssemblies.net48` 1.0.3 (licencia MIT,
`licenseUrl` https://github.com/Microsoft/dotnet/blob/master/LICENSE),
directorio `build/.NETFramework/v4.8/`. Del paquete (237 DLLs) solo se
copian las 3 que referencia el código del worker
(`Program.cs`, `Protocolo.cs`, `Resolucion.cs`, `Operaciones/*.cs`):
`mscorlib.dll`, `System.dll`, `System.Core.dll`. Verificado compilando el
worker completo con exactamente estas 3 referencias (salida literal en
`docs/NO_VERIFICADO.md`).