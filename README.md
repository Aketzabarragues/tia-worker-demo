# tia-worker-demo

Demo desechable (experimento, NO producto): una app Python con TUI simple que
delega todo lo de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21)
que se comunica por stdin/stdout con una línea JSON por mensaje.

> **AVISO: las operaciones de ESCRITURA son solo para un PROYECTO DE PRUEBA
> COPIADO.** Nunca ejecutes escrituras contra un proyecto de producción.

## Estructura

- `python/` — cliente, protocolo, worker falso y TUI (solo biblioteca estándar).
- `worker/` — worker C# de Openness V21 (compila en Linux contra los stubs de
  referencia; ejecutable sólo en Windows con TIA Portal V21).
- `docs/` — protocolo, checklist de pruebas en Windows, resultados y lo no verificado.
- `scripts/` — empaquetado Windows y prueba de coexistencia con `siemens_tia_scripting`.

## Cómo se ejecuta

### Con el worker falso (Linux, sin TIA Portal)

```sh
cd python
python3 -m demo_app.tui --fake
```

El worker falso simula portales, PLCs, bloques, transacciones y escrituras con
el mismo protocolo y transporte (proceso con stdin/stdout) que el worker real.

### Con el worker real (solo Windows con TIA Portal V21)

```sh
cd python
python3 -m demo_app.tui --worker "C:\ruta\a\TiaWorker.exe" --resolver=propio
```

El worker real requiere Windows + TIA Portal V21 + `Siemens.Engineering`.
Esta máquina es Linux: nada de eso existe aquí. Ver
[`docs/NO_VERIFICADO.md`](docs/NO_VERIFICADO.md) para la lista honesta de lo
no verificado. `--resolver=siemens` usa la API real del paquete NuGet
`Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` (`Api.Global.
Openness().Initialize()`); su ejecución en runtime NO está verificada aquí.

## Tres vías de compilación del worker

### (a) Compilar y probar SIN TIA Portal (Linux o Windows) — la vía por defecto

```sh
dotnet build worker -c Release
```

El csproj usa las referencias de `worker/ref/` (DLLs de compilación de la API
Openness V21 21.0.0.0, del proyecto MIT tia-portal-mcp; NOTICE.md) por UNA
SOLA vía: el paquete NuGet `Siemens.Collaboration.Net.TiaPortal.Packages.
Openness` (versión fijada 21.0.1765349347) referencia
`$(SiemensEngineeringDirectory)\*.dll` (= `worker/ref/`; el csproj NO añade
`<Reference>` manuales — dos vías sobre los mismos ficheros generaban
"Encountered conflict" en cada build). Fuentes citables del paquete en
`worker/ref/nuget/`. NO hace falta TIA instalado. Sirve para probar la TUI y
el protocolo: con `--fake` (worker falso) o con el worker compilado, que en
una máquina SIN TIA no podrá abrir ningún portal. NO es operable contra un
TIA real de forma fiable (ver vía c).

### (b) Ejecutar contra un TIA REAL

Hace falta una máquina con TIA Portal V21/V21.1 (la API y el runtime). Compila
contra la instalación real para garantizar que las firmas coinciden con la DLL
que se cargará en runtime:

```powershell
.\scripts\build_windows.ps1 -ContraTiaReal
# o a mano:
dotnet build worker -c Release -p:UseTiaPortalReferenceStubs=false `
  -p:TiaPortalV21Dir="C:\ruta\a\PublicAPI\V21\net48"
```

Sin `-p:` el csproj ya detecta la instalación (`Exists(...)` sobre las rutas
V21/V21.1 por defecto) y compila contra la API real automáticamente.

### (c) Llevar el worker compilado contra referencias a OTRA máquina con TIA real

El resolvedor del paquete `Siemens.Collaboration.Net.TiaPortal.Openness.
Resolver` busca las DLLs de Openness en runtime en el registro, en los
procesos en ejecución y en la variable de entorno `TiaPortalLocation` (README
oficial del paquete, copiado a `worker/ref/nuget/README_Openness.Resolver.md`);
compilado contra V21 resuelve también V21.1 en runtime. EL RESOLVEDOR SOLO
RESUELVE EN RUNTIME: la compilación siempre necesita las referencias (vía a o
b). OJO, con honestidad: ese comportamiento está DOCUMENTADO por Siemens pero
NO verificado aquí (no hay Windows ni TIA), y dos cosas pueden romperlo:

- La identidad de ensamblado fuerte de las DLLs de `worker/ref/` (firmadas
  con el snk del proyecto de referencia) puede no coincidir con la de las DLLs
  reales de Siemens; net48 es estricto con las identidades fuertes. SIN
  VERIFICAR.
- El modo `--resolver=propio` (el que usa `worker/ref/` por ruta de
  instalación) depende de que la ruta exista en la máquina destino.

La vía recomendada contra TIA real es (b): compilar contra la instalación
real.

## Preparar en Windows (sin SDK de .NET)

Para una máquina Windows CON TIA Portal V21 donde solo se puede instalar
Python (NO el SDK de .NET), hay un script único que genera TODO junto en
`dist\demo\`:

```powershell
.\scripts\preparar_windows.ps1
```

Requisitos previos: Python 3 y PyInstaller (`python -m pip install
pyinstaller`). Nada más: no hace falta msbuild, dotnet ni Visual Studio.

Qué hace, paso a paso:

1. `compilar_tui_windows.ps1`: empaqueta `demo.exe` (TUI) y
   `fake_worker.exe` (worker falso) con PyInstaller en la MISMA carpeta
   (la TUI congelada busca `fake_worker.exe` junto a su ejecutable).
2. `compilar_sin_sdk.ps1`: compila el worker C# net48 con Roslyn
   directamente (`csc`), SIN el SDK de .NET, contra la API REAL de TIA
   (detección por registro `INSTALLPATH` + rutas V21/V21.1; `-RutaApiTia`
   para forzar carpeta). El compilador y las reference assemblies de net48
   van VERSIONADOS en el repo (`worker/tools/`, ~18 MB; Roslyn 5.13.0 MIT +
   Microsoft.NETFramework.ReferenceAssemblies 1.0.3; procedencia en
   `worker/tools/README.md`, licencias en NOTICE.md):
   `worker/tools/roslyn_net472/csc.exe` corre en el .NET Framework 4.8 que
   ya trae Windows, sin instalar runtime alguno. Copia al lado del exe sus
   DLLs de runtime (Newtonsoft.Json + resolvedor Siemens, restauradas
   desde NuGet; no se versionan en el repo); las DLLs de la API de
   Openness NO se copian (las resuelve TIA en runtime).
3. Copia `TiaWorker.exe` + DLLs a `dist\demo\` y verifica que no haya DLLs
   de la API de Openness (`Siemens.Engineering.*`) en dist.

Al final imprime la RUTA EXACTA de `TiaWorker.exe` para pasársela a la TUI:

```powershell
.\dist\demo\demo.exe --fake
.\dist\demo\demo.exe --worker "C:\ruta\a\tia-worker-demo\dist\demo\TiaWorker.exe" --resolver=propio
```

Flags de `preparar_windows.ps1` (se delegan a los scripts individuales, que
también pueden ejecutarse por separado):

- `-ContraReferencias`: compila contra `worker/ref/` en vez de contra la
  instalación de TIA (máquinas SIN TIA: sirve para probar la TUI y el
  protocolo, NO para operar un TIA real — vía c de arriba).
- `-RutaApiTia <dir>`: carpeta `PublicAPI\V21\net48` a usar en vez de la
  detectada.
- `-RutaRoslyn <dir>` / `-RutaRefAssemblies <dir>`: compilador/reference
  assemblies alternativos en vez de los versionados.
- `-Python <cmd>`: ejecutable de python si `python` no está en el PATH.

Los tres scripts NO se han ejecutado en Windows (el entorno de desarrollo
es Linux); la línea de compilación con `csc` sí se verificó en Linux:
[`docs/NO_VERIFICADO.md`](docs/NO_VERIFICADO.md).

`scripts/build_windows.ps1` sigue disponible para quien SÍ tenga el SDK de
.NET (msbuild/dotnet) y prefiera el build oficial del csproj.

## Artefactos

[`artefactos/linux-64/`](artefactos/linux-64/) solo versiona `NOTAS.md`:
los binarios generados en esta máquina (Linux x86-64) quedan en disco
local y se regeneran con los scripts de `scripts/` (`.gitignore` los
excluye; las DLLs `Siemens.Collaboration.Net.*` se restauran desde NuGet,
ver `NOTICE.md`):

- `TiaWorker.exe` + sus DLLs de runtime: el worker net48 compilado contra
  las referencias de `worker/ref/`. Se descarga y se usa en Windows, pero
  **no puede operar un TIA real**: para eso hay que recompilarlo allí con
  `scripts/build_windows.ps1 -ContraTiaReal` (vía b de arriba).
- `demo` y `fake_worker`: binarios LINUX de la TUI y del worker falso
  (PyInstaller; no se ejecutan en Windows).

NO hay `.exe` de Windows para la TUI: PyInstaller no cross-compila; los
`demo.exe`/`fake_worker.exe` de Windows los genera
`scripts/preparar_windows.ps1` (o `build_windows.ps1`) en la máquina del
usuario. Nada de `artefactos/` se ha ejecutado en Windows: ver
[`docs/NO_VERIFICADO.md`](docs/NO_VERIFICADO.md).

## RAG/MCP local para OpenCode V2

`opencode.jsonc` registra el servidor local `siemens-v21`. Expone
`buscar_documentacion(query, version="V21", top_k=5)` y
`leer_fragmento(fragmento_id)`; no necesita TIA Portal ni el worker C# para
consultar documentación.

Fuentes indexadas en memoria:

- `net48/*.xml`: API .NET oficial V21, con ensamblado y miembro en la cita.
- `Schemas/*.xsd`: esquemas PLC y objetos tecnológicos V21.
- `HW Parameter description/TIA Portal Openness Hardware parameters.pdf`:
  manual V21 de 11/2025, indexado por página.
- Documentación cloud oficial de Openness V21/V21.1, con URL canónica de
  `docs.tia.siemens.cloud`. La búsqueda cloud requiere red; las fuentes
  locales funcionan sin ella.

Para indexar también el PDF hace falta la dependencia opcional:

```powershell
cd python
python -m pip install -e '.[mcp]'
```

Sin `pypdf`, XML, XSD y cloud siguen funcionando y el servidor avisa de que el
PDF se omite. La primera búsqueda con PDF tarda unos 44 s en esta máquina;
quedan cargados en memoria hasta reiniciar el servidor. `V21` incluye V21.1;
no se indexan V19 ni V20. La carpeta de Siemens se abre solo lectura y el
índice no genera archivos en ella.

## Pruebas y lint

```sh
cd python
python3 -m pytest -q
ruff check .
```

## Repo y cerebro del proyecto

- Remoto: https://github.com/Aketzabarragues/tia-worker-demo.git (rama `main`).
- Cerebro del proyecto: `.operator-shared/` (publicado con el repo) y
  `.operator/` (privado, no se publica): índices y specs de contratos.

## Límites

- El worker C# COMPILA aquí contra referencias de `worker/ref/` (`dotnet build
  worker -c Release`, vía a de arriba); NO se ejecuta (net48 sin mono; sin TIA
  Portal): ver `docs/NO_VERIFICADO.md`.
- `scripts/build_windows.ps1` compila POR DEFECTO contra las referencias de
  `worker/ref/` (sin TIA instalado, con aviso explícito de que NO es operable
  contra un TIA real) y con `-ContraTiaReal` contra la instalación real de
  TIA Portal V21/V21.1 (detección por registro `INSTALLPATH` + rutas por
  defecto; FALLA si no la encuentra). Nunca empaqueta DLLs de la API de
  Openness (Copy Local=false); las DLLs del resolvedor
  (`Siemens.Collaboration.Net.*`) sí van en el output: son dependencias de
  runtime de `--resolver=siemens`.
- El modo `--resolver=siemens` usa la API real del paquete NuGet de Siemens
  (descubierta y citada en `worker/ref/nuget/`); su `Initialize()` se
  verificó en Windows el 2026-12-30 contra TIA V21 con ambos resolvedores
  (ver `docs/RESULTADOS.md`). En runtime necesita junto al exe las DLLs
  `Siemens.Collaboration.Net.*` restauradas desde NuGet; `--resolver=propio`
  las carga de la instalación de TIA (ver `NOTICE.md`).
- El protocolo y el cliente están verificados solo contra el worker falso.
- Las escrituras (`--permitir-escritura`, `--permitir-crear`) deben usarse
  exclusivamente con un proyecto de prueba copiado.