# SESSION

## 1) Objetivo actual

Demo desechable (`tia-worker-demo`): app Python con TUI que delega todo lo
de TIA Portal en un worker C# (.NET Framework 4.8, Openness V21) por
stdin/stdout con una línea JSON por mensaje. Experimento para medir
viabilidad; NO producto. Esta máquina es Linux: sin TIA Portal, sin Windows.
El worker COMPILA en Linux contra las referencias de `worker/ref/` (SDK
.NET 10 + DLLs V21 21.0.0.0); se EJECUTA sólo en Windows.

Estado: repo PUBLICADO en GitHub (https://github.com/Aketzabarragues/tia-worker-demo.git,
rama `main`, publicación inicial `ee695aa`); CHANGELOG con la versión 0.1.0
y cambios sin publicar. Ronda activa (2026-12-25): compilar SIN TIA
instalado y modo `--resolver=siemens` con la API real del paquete NuGet de
Siemens (commits `8d8a690`, `1b99555`, `02eef2f` + docs). Ronda siguiente
(2026-12-25): preparación de Windows SIN SDK de .NET para la máquina del
usuario (solo puede instalar Python): `worker/tools/` + scripts
`compilar_sin_sdk.ps1`, `compilar_tui_windows.ps1`, `preparar_windows.ps1`.

## 2) Cambios realizados

- Fase 2 (2027-01-01): replica de `zc-automation-suite` `tia_ops` +
  `nucleo/tia`. 14 operaciones nuevas (42 total) en ficheros por área
  C# (`Bloques.cs`, `Constantes.cs`, `Compilar.cs`,
  `ExportarImportar.cs`, `Proyecto.cs`); cliente con eventos de
  progreso, `ocupado` y reconexión; capa `tia_ops_worker/` espejo con
  `transaccion()` y `TRADUCCIONES_SDK`; fake con las 14 operaciones;
  TUI con 15 trabajos reales; `docs/PARIDAD.md` + `PROTOCOLO.md`
  C29–C42. Compilar/exportar/importar/constantes por reflexión
  (API no presente en los stubs): NO verificado contra TIA real.
  `pytest` y `ruff check .` verdes en Linux.

## 3) Cambios previos

- Commits `1ebc06c`..`42cec2d`: estructura inicial, protocolo/cliente/worker
  falso Python, worker C#, docs, scripts y TUI (ver git log).
- Ronda de fixes de la primera auditoría (`12af33c`..`802199f`, 2026-12-24):
  namespaces y rutas reales de PLCs/bloques/bibliotecas verificadas contra
  stubs, SetAttribute/GetAttribute + rollback, ciclo de vida de portal,
  validaciones y contrato de tipos de error atado a `worker/Protocolo.cs`.
- Ronda de los 8 puntos (`be38709`..`4d3d247`, 2026-12-24): csproj estilo
  SDK + stubs binarios V21 en `worker/ref/` (compila en Linux),
  Newtonsoft.Json 13.0.3, `AssemblyResolve` como primera instrucción de
  `Main` + `EjecutarBucle` [NoInlining], `listar_plcs` recursivo con
  `grupo`/`ruta`, operación 15 `listar_atributos`, `cambiar_propiedad` sólo
  Name/Number con validación previa.
- Ronda de la segunda auditoría (2026-12-24, `0052ef9`..`dde7232` + fixes):
  `TiaPortalV21Dir` con default + `ValidateTiaOpennessReferences`; degradación
  del resolvedor (no matar el proceso); fake alineado; docs corregidos
  (binding redirects, `TiaPortalV21Dir`); reglas zc en `cambiar_propiedad`.
- Publicación inicial (2026-12-24): repo en GitHub
  (`Aketzabarragues/tia-worker-demo`, rama `main`, HEAD de publicación
  `ee695aa`); CHANGELOG promovido a la versión 0.1.0.
- Cerebro Operator inicializado (2026-12-24): `.operator-shared/` publicado
  y `.operator/` privado (gitignoreado): índice completo y specs en `specs/`.
- Ronda 2026-12-25 (esta sesión):
  - `8d8a690` build(worker): `PackageReference`
    `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347
    (fijado) + `SiemensEngineeringDirectory = $(TiaOpennessReferenceDir)`
    (= `worker/ref/` por defecto): el paquete referencie NUESTRAS DLLs y se
    compila SIN TIA. Sin CS0433 (mismo directorio). Fuentes citables en
    `worker/ref/nuget/` (`.targets`, READMEs, `LICENSE_NuGet.org.md`).
  - `1b99555` feat(resolvedor): modo `siemens` con API REAL
    (`Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256
    fijado): `Api.Global.Openness().Initialize()` (literal del README oficial;
    firmas citadas del XML doc del paquete, copiado). Modo `propio` intacto;
    fallo de `Initialize()` degrada con `resolvedor_no_disponible`.
  - `02eef2f` feat(scripts): `build_windows.ps1` compila por defecto contra
    `worker/ref/` (aviso explícito) y con `-ContraTiaReal` contra la
    instalación real; UTF-8 con BOM + `[Console]::OutputEncoding` (arreglo de
    "encontrÃ³"); verificación de dist filtra solo `Siemens.Engineering.*`.
  - Docs: README (tres vías de compilación), PRUEBAS_WINDOWS (punto 0 sin
    TIA + 0b con TIA real; puntos 1/8/9), NO_VERIFICADO (resolver ya no es
    placeholder; qué sigue sin verificar), NOTICE (atribución Siemens AG),
    CHANGELOG y SESSION.
  - Fix referencias (esta ronda, `d233e00`): eliminados los
    `<Reference>` manuales con HintPath del csproj; el paquete
    `Packages.Openness` queda como ÚNICA vía de referencias (comodín
    `$(SiemensEngineeringDirectory)\*.dll`, `.targets:41,48-50`). Antes las
    dos vías caían sobre los MISMOS ficheros y cada build emitía
    "Encountered conflict between 'Reference:Siemens.Engineering.Base' and
    'Reference:<fichero>'" (`-v:diag`). Verificado: build verde 0/0, diag
    SIN conflictos, output sin `Siemens.Engineering.*`, fallo claro con
    `-p:UseTiaPortalReferenceStubs=false`. Docs + cerebro actualizados.
  - Ronda de artefactos (2026-12-25): binarios generados y publicados en
    `artefactos/linux-64/` — `TiaWorker.exe` net48 + sus DLLs de runtime
    (el exe NO es autónomo: Newtonsoft + resolvedor Siemens + System.*),
    `demo` y `fake_worker` (PyInstaller Linux; arranque y flujo completo
    verificados en Linux) y `NOTAS.md`; `.gitignore` con excepción
    `!artefactos/**`; fix en `tui.py` (la ruta congelada del fake worker
    ahora depende de la plataforma: `fake_worker` sin extensión en
    Linux); README (sección "Artefactos"), NO_VERIFICADO y NOTICE
    (binarios empaquetados: CPython PSF, PyInstaller GPL+excepción,
    Newtonsoft MIT) actualizados. NO ejecutados en Windows.
  - Ronda de preparación SIN SDK de .NET (2026-12-25, esta sesión): la
    máquina del usuario (Windows + TIA V21) solo puede instalar Python, así
    que msbuild/dotnet no son opción.
    - `worker/tools/roslyn_net472/` (~14 MB): `csc.exe` + dependencias del
    paquete NuGet `Microsoft.Net.Compilers.Toolset` 5.13.0 (MIT),
    subdirectorio `tasks/net472/`. CLAVE: el Roslyn del SDK (`bincore/`) NO
    sirve aquí — es net10.0 y necesita el runtime Microsoft.NETCore.App
    (`csc.runtimeconfig.json` pide 10.0.16); el net472 del Toolset corre en
    el .NET Framework 4.8 que ya trae Windows/TIA sin instalar runtime
    alguno. Subconjunto mínimo en `worker/tools/README.md` (fuera: csc.rsp,
    VB, scripting, VBCSCompiler, DiaSymReader.Native, localizaciones).
    - `worker/tools/ref_net48/` (~4.3 MB): de
    `Microsoft.NETFramework.ReferenceAssemblies.net48` 1.0.3 solo las 3
    reference assemblies que usa el código (mscorlib, System, System.Core;
    verificadas compilando el worker entero con esas 3).
    - `scripts/compilar_sin_sdk.ps1`: compila los 7 `.cs` con `csc`
    (`-noconfig -nostdlib+ -target:exe -langversion:latest
    -subsystemversion:6.00`; 6.00 alinea el PE con msbuild, el default de
    csc es 4.00). API real de TIA por defecto (registro INSTALLPATH + rutas
    V21/V21.1, misma detección que build_windows.ps1); `-ContraReferencias`
    usa `worker/ref/`. Newtonsoft y DLLs del resolvedor desde
    `artefactos/linux-64/` (versionadas) con fallbacks. Copia al exe sus
    DLLs de runtime; NO copia `Siemens.Engineering.*`.
    - `scripts/compilar_tui_windows.ps1`: PyInstaller `demo.exe` +
    `fake_worker.exe` en la misma carpeta (la TUI congelada ya busca
    `fake_worker.exe` junto a `sys.executable` en win32: Python SIN tocar).
    `scripts/preparar_windows.ps1`: TODO junto en `dist\demo\` + resumen con
    la ruta exacta del exe (deja el modo en `$env:TIA_WORKER_MODO`).
    - Verificación en Linux (literal en NO_VERIFICADO.md): compilación con
    el `csc.dll` del SDK (mismos `-r:`/flags que arma el script, refs
    versionadas) → exit 0 sin warnings, exe `PE32 executable for MS Windows
    6.00`. El código NO depende del SDK (sin Nullable/ImplicitUsings/
    GenerateAssemblyInfo). pytest 73 verdes, ruff limpio. Los scripts NO se
    ejecutaron en Windows (sin pwsh aquí: ni sintaxis validada).

## 4) Decisiones técnicas

- Fuentes de API: `/root/proyectos/_informes/01_patrones_openness.md` y los
  stubs de referencia `/root/proyectos/_referencias/tia-portal-mcp/
  reference-stubs/` (copiados a `worker/ref/`, DLLs 21.0.0.0). Cada literal
  C# cita su referencia; atribución MIT en NOTICE.md. La API del resolvedor
  Siemens se cita ahora del XML doc y README del paquete NuGet (copias en
  `worker/ref/nuget/`), NO de conjeturas.
- Compilación en Linux = UNA sola vía de referencias: el paquete
  `Packages.Openness` con `SiemensEngineeringDirectory` = `worker/ref/`
  (prioridad del `.targets` del paquete sobre registro/`TiaPortalLocation`).
  NO hay `<Reference>` manuales: dos vías sobre los MISMOS ficheros emitían
  "Encountered conflict" en cada build (latente; CS0433 si se separaban las
  rutas). `SiemensEngineeringCopyLocal=false` por defecto: ninguna DLL de la
  API de Openness sale al output.
- El resolvedor `Siemens.Collaboration.Net.*` SÍ va al output: son
  dependencias de runtime de `--resolver=siemens` (no DLLs de la API de
  Openness). `build_windows.ps1` verifica solo `Siemens.Engineering.*`.
- `TiaPortalV21Dir` con default en el csproj: la detección `Exists(...)`
  decide referencias vs API real; `SiemensEngineeringDirectory` se ata a
  `TiaOpennessReferenceDir` (no a `\ref` en crudo) para que el modo API real
  no mezcle referencias.
- Miembros ausentes en stubs (`TiaPortalMode.WithoutUserInterface`, ctor
  `TiaPortal(TiaPortalMode)`) → reflexión + `api_no_verificada` si faltan en
  el ensamblado real. NO_VERIFICADO.md es la lista honesta.
- Arranque tolerante: fallo fatal → stderr + código ≠ 0 sin JSON; versión
  Openness discordante o `Initialize()` del resolvedor Siemens fallando →
  `resolvedor_no_disponible` tipado.
- `cambiar_propiedad`: whitelist Name/Number (zc), Number no negativo,
  validación previa, SetAttribute recibe el tipo NATIVO (string/int). El fake
  reproduce el MISMO contrato de errores.
- Escritura segura: `transaccion_iniciar` + `transaccion_revertir`
  (rollback, sin cambio persistente). Ciclo de vida: `LiberarPortal()`
  separado de `LiberarTodo()`.
- Compilar en Windows SIN SDK = Roslyn net472 versionado
  (`worker/tools/roslyn_net472/`, Microsoft.Net.Compilers.Toolset 5.13.0
  MIT) + 3 reference assemblies net48 versionadas
  (`worker/tools/ref_net48/`). NO el bincore del SDK (necesita runtime
  .NET 10, que la máquina destino no puede instalar). El worker usa solo
  mscorlib/System/System.Core + Newtonsoft + Siemens.*: por eso bastan 3
  reference assemblies (verificado compilando). `-subsystemversion:6.00`
  para alinear el PE con el build de msbuild. Fuentes de runtime DLLs:
  `artefactos/linux-64/` (versionadas; mismas DLLs que el csproj copia al
  output). Licencias citadas en NOTICE.md.

## 5) Pendientes / siguiente paso inmediato

- En Windows con TIA V21: PRUEBAS_WINDOWS.md punto 0
  (`.\scripts\preparar_windows.ps1` — primera ejecución REAL de los scripts
  sin SDK: comprobar detección de TIA por registro, compilación con el
  `csc.exe` net472 versionado y codificación UTF-8 de la salida), punto 0-alt
  (compilar contra API real con dotnet), punto 1 (`ping`/`portales` con
  AMBOS resolvedores — primera verificación real de
  `Api.Global.Openness().Initialize()`), punto 8 (`build_windows.ps1` con y
  sin `-ContraTiaReal`) y resto del checklist; rellenar docs/RESULTADOS.md.
- Verificar en Windows: restore/build con los dos paquetes de Siemens en
  ambos orígenes de referencias; binding redirects por dependencias
  transitivas del resolvedor; arranque real del exe.
- SIN VERIFICAR (lista ampliada en docs/NO_VERIFICADO.md): ejecución del
  `Initialize()` del resolvedor Siemens; identidad de ensamblado fuerte de
  las DLLs de `worker/ref/` vs las DLLs reales de Siemens (vía c del README);
  `build_windows.ps1` (sin pwsh aquí: ni sintaxis validada).
- Validar arranque del exe en Windows (`Exec format error` en Linux: no hay
  mono; el exe es net48).
- Probar en Windows los artefactos de `artefactos/linux-64/`: arranque del
  `TiaWorker.exe` junto a sus DLLs de runtime y, vía `build_windows.ps1`,
  los `demo.exe`/`fake_worker.exe` (PyInstaller no cross-compila).