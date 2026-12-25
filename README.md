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

## Artefactos

[`artefactos/linux-64/`](artefactos/linux-64/) contiene los binarios
generados en esta máquina (Linux x86-64), con sus notas en `NOTAS.md`:

- `TiaWorker.exe` + sus DLLs de runtime: el worker net48 compilado contra
  las referencias de `worker/ref/`. Se descarga y se usa en Windows, pero
  **no puede operar un TIA real**: para eso hay que recompilarlo allí con
  `scripts/build_windows.ps1 -ContraTiaReal` (vía b de arriba).
- `demo` y `fake_worker`: binarios LINUX de la TUI y del worker falso
  (PyInstaller; no se ejecutan en Windows).

NO hay `.exe` de Windows para la TUI: PyInstaller no cross-compila; los
`demo.exe`/`fake_worker.exe` de Windows los genera `build_windows.ps1` en
la máquina del usuario. Nada de `artefactos/` se ha ejecutado en Windows:
ver [`docs/NO_VERIFICADO.md`](docs/NO_VERIFICADO.md).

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
  (descubierta y citada en `worker/ref/nuget/`), pero su `Initialize()` NO se
  ha ejecutado nunca (sin Windows ni TIA aquí).
- El protocolo y el cliente están verificados solo contra el worker falso.
- Las escrituras (`--permitir-escritura`, `--permitir-crear`) deben usarse
  exclusivamente con un proyecto de prueba copiado.