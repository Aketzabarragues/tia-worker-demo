# Lo NO verificado en este entorno

Lista honesta de todo lo que NO se ejecutó ni verificó en el entorno de
desarrollo (Linux, sin TIA Portal). Motivos literales donde aplique.

## Verificado el 2026-12-30 en Windows contra TIA V21 (proyecto COPIA)

Ejecución real del worker en Windows 11 build 22631 contra TIA Portal V21
(`C:\Program Files\Siemens\Automation\Portal V21`, API real en
`...\PublicAPI\V21\net48`), compilado con `scripts/compilar_sin_sdk.ps1`
(Roslyn net472 versionado, SIN SDK de .NET) contra la API REAL, sobre la
COPIA `zc-automation-suite-copia.ap21` (pid 4632). El proyecto real NO se
usó para escribir. Verificado:

- `ping`, `portales`, `conectar`, `listar_plcs`, `listar_bloques`,
  `listar_atributos`, `listar_bibliotecas`, `exportar_bloque`,
  `escanear_bloques` y `crear_proyecto` contra TIA real.
- `Api.Global.Openness().Initialize()` (`--resolver=siemens`): OK; stderr
  literal `TIA worker: resolvedor Siemens configurado vía
  Api.Global.Openness().Initialize()`; `ping`/`portales`/`conectar`/
  listados correctos con AMBOS resolvedores.
- `Projects.Open` vs `Portal.Projects`: `Projects.Open()` sobre un proyecto
  ya abierto en la UI fallaba con "Another project is already open"; el
  worker ahora busca primero en `Portal.Projects` por `Project.Path` y
  `conectar` funciona.
- `GetAttribute("Header*")` / `listar_atributos`: 32 atributos reales en
  `FC1_MAIN` (Name, Number, HeaderName, HeaderAuthor, HeaderVersion,
  MemoryLayout, ProgrammingLanguage, ...) y 35 en un DB.
- `exportar_bloque`: 10843 bytes; no sobrescribe el destino
  (`parametros_invalidos`).
- Transacciones confirmadas (Number 1 -> 991, persistió en re-escaneo) y
  revertidas (`{"revertida":true,...}`, re-escaneo vuelve al original);
  relectura con Name/Number SIEMPRE detectó el valor escrito (sin
  `fallo_silencioso` en las pruebas).
- Muerte de proceso: con `TerminateProcess` (muerte dura) TIA deshizo el
  cambio no confirmado, el proyecto NO quedó bloqueado y un worker nuevo
  conectó y pudo escribir.
- Empaquetado con `scripts/preparar_windows.ps1`: `dist\demo` (16.2 MB) con
  `demo.exe`, `fake_worker.exe`, `TiaWorker.exe` + DLLs de runtime; 0 DLLs
  `Siemens.Engineering.*` y 6 `Siemens.Collaboration.*`.
- Fix del BOM UTF-8: verificado contra el worker real (con BOM y sin BOM
  responde `{"id":1,"ok":true,...}` y `{"id":2,"ok":true,...}`).
- Errores con TIA cerrado: `portales` -> `{"procesos":[]}`,
  `conectar` -> `pid_no_encontrado`, `listar_plcs` sin conexión ->
  `no_conectado`.
- VCI y copias maestras contra TIA V21 real (pid 3944, COPIA): lecturas
  `vci_listar_workspaces` (3 workspaces: 315/2/1 mapeos),
  `vci_listar_mapeos` y `vci_formatos` (`FC1_MAIN` -> `["SimaticML",
  "SimaticSD"]`), `listar_copias_maestras` de la biblioteca `proyecto`
  (`SCADA_PROF`, `Siemens.Engineering.HW.DeviceImpl`) e
  `insertar_copia_maestra` con `destino: "dispositivo"` (creó
  `SCADA_PROF_1`); con `destino: "bloque"` -> `parametros_invalidos`.
  Con `nombre` SÍ verificado desde `.zal21` (`PRUEBA_SCADA_01`) y
  desde la `.al21` ya abierta (`PRUEBA_SCADA_AL21`), pid 12996, COPIA.
  Sondas de `vci_asignar`: la API exige una ruta absoluta dentro del
  RootPath. La asignación completa SÍ se verificó el 2027-01-01 con el
  workspace de RootPath local `C:\ZC_Estandar\Alimentacion\
  ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\` (316 mapeos); el UNC de
  producción sigue sin probarse. Detalle en la sección VCI de abajo y
  en `docs/RESULTADOS.md`.
- Estado de la suite en esta sesión: pytest `93 passed, 1 skipped`;
  ruff `All checks passed!`; worker "Compilación OK (sin SDK de .NET)"
  contra la API REAL de TIA. `-ContraReferencias` NO compila (stubs de
  `worker/ref/` sin los miembros de VersionControl/MasterCopy).

Sigue SIN verificar (abajo y en `docs/RESULTADOS.md`):

- ~~Asignación VCI completa (`ExportObject`/`ConnectObject` con
  éxito)~~ → **RESUELTO el 2027-01-01**: verificado en vivo con el
  workspace de RootPath local `C:\ZC_Estandar\Alimentacion\
  ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\` (316 mapeos, todos `Equal` al
  final). El UNC de producción sigue sin probarse.
- Workspace VCI creado desde cero con `WorkspaceComposition.Create` (no
  implementado ni probado).
- Benchmark contra `zc-automation-suite` (parte (b)): falta
  `siemens_tia_scripting` para medirlo en la misma sesión. HAY una referencia
  indirecta: el log de la suite (`Z:\Compartida VM\zc.log`, 2026-12-18) trae
  su propio cronómetro del escaneo (20.90 s / 266 bloques, 0.079 s por
  bloque; UDT 28.55 s / 116 tipos). Es un ORDEN DE GRANDEZA (días, proyectos
  y número de bloques distintos: suite sobre el proyecto real, worker sobre
  la COPIA), NO un A/B controlado. Tabla comparativa en
  `docs/RESULTADOS.md`.
- Proyecto de otra versión (no hay ninguno disponible en la máquina).
- `scripts/build_windows.ps1` (sin SDK de .NET).
- Arrancar sin Python instalado (Python está instalado en la máquina).
- Escrituras sobre el proyecto real: nunca. UDT en el escaneo: la copia no
  tiene UDT visibles.

## Biblioteca global de PLC ya abierta en TIA (verificado el 2026-12-31 en Windows, COPIA pid 12996)

- La global `ZC_ESTANDAR_ALIMENTACION-0.0.1.al21` (STEP 7 Basic +
  WinCC Professional, V21) estaba YA ABIERTA por TIA. Con
  `Open(FileInfo, ReadOnly)` fallaba con el literal `Cannot change the
  open mode of an already open global library.`; ahora se consulta
  `GetGlobalLibraryInfos()` (`Base.xml:80094`) + `IsOpen`/`Path`
  (`Base.xml:80279`/`80303`) y se usa `Open(GlobalLibraryInfo)`
  (`Base.xml:80100`) → `GlobalLibrary` solo para lectura, sin cerrar.
  Verificado en vivo: `abrir_biblioteca` → `{"nombre":
  "ZC_ESTANDAR_ALIMENTACION-0.0.1", "ruta": <.al21>,
  "copias_maestras": 1}` y `listar_copias_maestras` `global:<.al21>` →
  1 copia: `SCADA_PROF`, autor `ABH`, carpeta `SCADA`, tipo
  `Siemens.Engineering.HW.DeviceImpl`, `contenido` =
  `[{"nombre": "SCADA_PROF", "tipo": "Siemens.Engineering.HW.DeviceImpl"}]`.
  El mismo resultado con el `.zal21` archivado (mismo nombre, 1 copia
  `SCADA_PROF`, mismo tipo y carpeta): `.al21` ya abierta y `.zal21`
  coinciden.
- Tras usar la instancia ya abierta, el proyecto sigue operativo:
  `listar_plcs` (pid 12996) → `ZC_PLC_STD` y `PLC_SP`, y una segunda
  `abrir_biblioteca` vuelve a dar `ok`. Observación honesta:
  `listar_bibliotecas` en esta sesión solo devuelve la biblioteca del
  proyecto (tanto antes como después de abrir), así que no sirve como
  prueba de que la global siga abierta en la UI; la prueba positiva
  es que `abrir_biblioteca`/`listar_copias_maestras` siguen funcionando
  repetidamente. `%TEMP%\tia-worker-demo` queda limpio tras la sonda.

## Bibliotecas globales comprimidas `.zal21` (verificado el 2026-12-31 en Windows, COPIA pid 12996)

- `GlobalLibraryComposition.Retrieve(FileInfo, DirectoryInfo, OpenMode)`
  (`Base.xml:80122`) contra el `.zal21` real
  `ZC_ESTANDAR_ALIMENTACION-0.0.1.zal21` (18 MB, ZIP con la `.al21` +
  `System/`, `Vci/`, `XRef/`, `Logs/`): `abrir_biblioteca` -> `ok` y
  `listar_copias_maestras` con `global:<.zal21>` -> `ok` con **1 copia
  maestra** `SCADA_PROF` (autor `ABH`, carpeta `SCADA`, tipo
  `Siemens.Engineering.HW.DeviceImpl`). El `.zal21` archivado es la
  biblioteca de PLC (STEP 7 Basic + WinCC Professional; su
  `LibraryInfo.txt` dice `MinimumRequired: V21.0`, así que `Retrieve` sin
  upgrade basta). Su JSON de copias maestras es IDÉNTICO al de la `.al21`
  de la carpeta real (ver sección de arriba).
- Destino de `Retrieve`: carpeta única `%TEMP%\tia-worker-demo\
  bibliotecas\<guid>` (primer intento inexistente; si TIA exigiera
  existente/vacía, reintento con carpeta vacía creada). Tras cerrar,
  la carpeta temporal se borra por completo (verificado: antes y
  después, `%TEMP%\tia-worker-demo` no existe).
- `.al21` extraída a mano (solo el fichero, sin `System/`/`Vci/`/...)
  con `Open` (`Base.xml:80107`) -> `error_interno` con el literal
  `Opening the global library failed. / La ruta introducida
  '<carpeta>' no es válida.` — la biblioteca necesita el árbol
  completo, que es lo que `Retrieve` extrae.
- **RESUELTO el 2026-12-31**: `Retrieve` con una biblioteca global de
  PLC con copias maestras YA está verificado (el `.zal21` de arriba
  devuelve `SCADA_PROF`). Sigue SIN verificar: `insertar_copia_maestra`
  desde un `.zal21` (el camino `CarpetaDeBiblioteca` es el mismo, pero no
  se ejerció en vivo una inserción con éxito).

## VCI y copias maestras (sonda contra TIA V21 real)

Firmas CONFIRMADAS por sonda (reflexión + XML doc de
`C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48`
`Siemens.Engineering.Base.xml` / `Siemens.Engineering.Step7.xml`) contra el
proyecto COPIA. Lecturas y sondas de escritura ejecutadas el 2026-12-30
contra TIA V21 real (pid 3944, COPIA); la asignación VCI completa se
verificó el 2027-01-01 (ver "Operaciones VCI de escritura — VERIFICADAS
en vivo" más abajo):

- VCI (`Siemens.Engineering.VersionControl`, en `Siemens.Engineering.Base.dll`):
  el servicio NO se obtiene del portal (`portal.GetService<VersionControlInterface>()`
  devuelve NULL); se obtiene del PROYECTO vía
  `((IEngineeringServiceProvider)proyecto).GetService<VersionControlInterface>()`
  (la interfaz `IEngineeringServiceProvider.GetService<T>` se implementa de
  forma explícita; `Project` no declara `GetService` en el XML).
  `VersionControlInterface.WorkspaceGroup` (`WorkspaceSystemGroup`) con
  `.Workspaces` (`WorkspaceComposition`: `Count`, `[int]`, `Create`,
  `Find`) y `.Groups` (`WorkspaceUserGroupComposition`; cada
  `WorkspaceUserGroup` hereda de `WorkspaceGroup` con `.Workspaces`).
  `Workspace`: `.Name`, `.Comment`, `.RootPath` (DirectoryInfo),
  `.WorkspaceLanguage` (CultureInfo), `.GlobalLibraryPath` (FileInfo),
  `.MappedObjects`, `.ConnectObject(IEngineeringObject, DirectoryInfo,
  string, string)`, `.ExportObject(...)`, `.GetSupportedFileFormats`,
  `.Delete()`. `MappedObject`: `.EngineeringObject`, `.DirectoryPath`,
  `.FileFormat`, `.FileNameWithoutExtension`, `.Status`
  (`IndividualObjectCompareResult`, `.CompareState`), `.Synchronize(
  SynchronizationMode)`, `.GetStatus()`, `.GetChildStatus()`, `.Delete()`.
  Enums: `SynchronizationMode { ProjectToWorkspace, WorkspaceToProject }`,
  `MappingState { Equal, Unequal }`,
  `CompareState { Equal, Unequal, WorkspaceFileMissing, Unknown }`.
  Formatos de un bloque en V21: `SimaticML` y `SimaticSD` (verificado).
  Workspaces reales observados: `ZC_ESTANDAR_ALIMENTACION` (red,
  315 mapeados), `ZC_PLANTILLAS` (2), `Workspace_1` (local `Z:\`).
- Copias maestras (`Siemens.Engineering.Library` /
  `.MasterCopies`, también en `Base.dll`): `GlobalLibraryComposition.Open(
  FileInfo, OpenMode)` devuelve `UserGlobalLibrary` (`.Close()` solo en
  `UserGlobalLibrary`); `MasterCopyFolder.MasterCopies` + `.Folders`;
  `MasterCopyComposition.Find(string)`; `MasterCopy` `.Name/.Author`.
  Insertar: `PlcBlockComposition.CreateFrom(MasterCopy, MasterCopyMode)` y
  `PlcBlockUserGroupComposition.CreateFrom(MasterCopy, MasterCopyMode)`
  (Step7.xml; `MasterCopyMode { ThrowIfExists, Rename, Replace }`).
  Copia maestra real visible: biblioteca del proyecto, carpeta `SCADA`,
  copia `SCADA_PROF`.
- Tipo de una copia (sonda contra TIA V21 real, proyecto COPIA):
  `MasterCopy.ContentDescriptions` (`P:...MasterCopy.ContentDescriptions`,
  `Base.xml:81506`) -> `MasterCopyContentDescriptionComposition` ->
  `MasterCopyContentDescription` con `ContentName` (`string`,
  `Base.xml:81882`) y `ContentType` (`System.Type`, `Base.xml:81888`).
  `SCADA_PROF`: `ContentDescriptions.Count = 1`, `ContentName =
  "SCADA_PROF"`, `ContentType = Siemens.Engineering.HW.DeviceImpl` — un
  **dispositivo**, no un bloque. `GetService<IEngineeringService>()`
  devuelve null y no sirve para el tipo.
- Errores literales contra TIA V21 real (proyecto COPIA) y su corrección:
  - `vci_asignar` / `vci_sincronizar` / `vci_desasignar` (verificado
    contra TIA V21 real, proyecto COPIA `zc-automation-suite-copia`,
    workspace `ZC_ESTANDAR_ALIMENTACION`, RootPath
    `C:\ZC_Estandar\Alimentacion\ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\`
    con barra final; literales extraídos de
    `C:\Program Files\Siemens\Automation\Portal V21\Bin\en\Siemens.Automation.Vci.Openness.resources.dll`):
    - **BuscarMapeo**: la cadena `Parent` sí llega al `PlcSoftware`
      (bloque: `FC -> PlcBlockUserGroup -> PlcBlockUserGroup ->
      PlcBlockSystemGroup -> PlcSoftware`; tabla: `PlcTagTable ->
      PlcTagTableUserGroup -> PlcTagTableSystemGroup -> PlcSoftware`),
      pero `EngineeringObject == objetivo` y
      `PlcSoftwareDe(candidato) == software` dan `False` aunque los
      nombres coincidan: TIA devuelve proxies distintos. La
      desambiguación es por nombre + tipo CLR + **nombre** del
      `PlcSoftware` padre. Con ello `vci_sincronizar` de
      `FC2001_ZC_EA` (bloque) y `0_GNR` (tabla) devuelve `Equal`.
    - **DirectoryInfo**: solo el **RootPath exacto** (el objeto
      `DirectoryInfo` tal cual, con barra final) pasa la validación
      de ruta. Verificado con el worker contra TIA vivo: `RootPath`
      sin barra final, `Path.Combine(RootPath, subcarpeta)`, doble
      barra, barras delanteras, barra final en la subcarpeta, el
      `DirectoryPath` del propio mapeo y la ruta sin separador ->
      `Relative Directory Path is Invalid`; `DirectoryInfo` relativo
      -> `The argument 'relativeWorkspaceDirectoryPath' cannot be a
      relative path.`; `RootPath` exacto en `export` -> OK (estado
      `Equal`); `RootPath` exacto en `connect` de un objeto con los
      ficheros en subcarpeta -> `Missing Mandatory files.`. Por eso
      `ExportObject` siempre recibe el `RootPath` exacto y `Equal`
      no llama a `ConnectObject` (se devuelve el mapeo). Los exports
      nuevos crean los ficheros en la raíz del workspace; la
      subcarpeta real la decide el workspace. Traducción a tipos del
      protocolo (recorriendo la cadena de `InnerException`):
      `Missing Mandatory files.` en `export` ->
      `parametros_invalidos` (workspace mal preparado: faltan
      `.vci/workspace.vci.config` + ficheros exportados); en
      `connect` -> `parametros_invalidos` (objeto no mapeado: hay que
      exportar, no conectar); `Relative Directory Path is Invalid` /
      `cannot be a relative path` -> `parametros_invalidos`;
      `Files are already mapped.` -> `parametros_invalidos`; cualquier
      otro literal -> `error_interno` con el mensaje literal. Otros
      literales observados en el mismo orden de validación: `The file does not exist.`,
      `the DirectoryPath is not valid or not exists`, `The specified file name extension for
      the object is invalid.`, `Use ConnectObject` (para MultiDocument),
      `The workspace root path is invalid.`, `Name cannot be null or empty`.
  - `insertar_copia_maestra` con `SCADA_PROF` en `PlcBlockComposition`:
    `Copying from the library failed. The copy cannot be created in the
    target location.` (la copia no es de bloque). El worker valida
    `ContentType` contra el destino (`destino`, por defecto `"bloque"`)
    y responde `parametros_invalidos` honesto; `dispositivo` usa
    `proyecto.Devices.CreateFrom(MasterCopy)` (`Base.xml:33374`).
    Firmas HW sin sobrecarga con `MasterCopyMode`:
    `DeviceItemComposition.CreateFrom(MasterCopy)` (`Base.xml:33896`),
    `DeviceUserGroupComposition.CreateFrom(MasterCopy)` (`Base.xml:34095`),
    `SubnetComposition.CreateFrom(MasterCopy)` (`Base.xml:67041`).
    Firmas de PLC (`Step7.xml`): `PlcTypeComposition.CreateFrom`
    (`:19103`), `PlcTagTableComposition.CreateFrom` (`:13864`),
    `PlcTagComposition.CreateFrom` (`:13522`),
    `PlcUserConstantComposition.CreateFrom` (`:14431`),
    `PlcDocumentComposition.CreateFrom` (`:8226`),
    `PlcExternalSourceComposition.CreateFrom` (`:9247`).
  - Límite de `DeviceComposition.CreateFrom`: sin `MasterCopyMode`, si
    ya existe un dispositivo con el mismo nombre TIA decide (no hay
    rename/replace vía esta composición); documentado, no simulado.

### Verificado el 2026-12-30 contra TIA V21 real (pid 3944, COPIA)

- `vci_listar_workspaces`: ok, 3 workspaces (`ZC_ESTANDAR_ALIMENTACION`
  con 315 mapeos y root `\\192.168.0.131\producci...\PLC\` no accesible,
  `Directory.Exists` = false; `ZC_PLANTILLAS` con 2, mismo UNC;
  `Workspace_1` con 1, root `Z:\Compartida VM\`), idioma es-ES
  indicado para `ZC_ESTANDAR_ALIMENTACION` y `Workspace_1` y
  `ruta_biblioteca_global` null.
- `vci_listar_mapeos`: ok, `Workspace_1` -> 1 mapeo
  (`FB15101_ZC_CALCULO_VF_RO`, SimaticSD, `Z:\Compartida VM`,
  `WorkspaceFileMissing`); `ZC_ESTANDAR_ALIMENTACION` -> 315 mapeos,
  todos `WorkspaceFileMissing`.
- `vci_formatos`: ok, `FC1_MAIN` en `ZC_PLC_STD` ->
  `["SimaticML","SimaticSD"]`.
- `listar_copias_maestras` con `biblioteca: "proyecto"`: ok,
  `SCADA_PROF` (autor ABH, carpeta SCADA), `tipo` =
  `Siemens.Engineering.HW.DeviceImpl` (de
  `MasterCopyContentDescription.ContentType` / `.ContentName`).
- `insertar_copia_maestra` con `destino: "dispositivo"` y
  `modo: "throw_if_exists"`: ok, creó el dispositivo `SCADA_PROF_1` en
  la COPIA. Con `destino: "bloque"` y la misma copia ->
  `parametros_invalidos` (mensaje literal en `docs/RESULTADOS.md`).
  Con `nombre` (pid 12996, COPIA) SÍ verificado: desde la `.zal21`
  comprimida, `modo: "rename"` + `nombre: "PRUEBA_SCADA_01"` ->
  `{"destino":"dispositivo","nombre":"PRUEBA_SCADA_01","grupo":""}`
  (renombrado tras `CreateFrom` con `SetAttribute("Name")`,
  `Base.xml:78594`); repetirlo -> `parametros_invalidos` ("ya existe
  un objeto llamado 'PRUEBA_SCADA_01'..."); sin `nombre` ->
  `nombre: "SCADA_PROF_1"` (automático). Desde la `.al21` ya abierta
  por TIA, `nombre: "PRUEBA_SCADA_AL21"` -> ok y la biblioteca sigue
  legible tras insertar (no se cierra). `listar_plcs` no enumera
  dispositivos sueltos, así que la existencia del dispositivo se
  verifica por el `nombre` devuelto y por `listar_plcs` consistente,
  no por un listado de dispositivos.
  Signatures `CreateFrom` verificadas por reflexión en V21:
  `PlcBlockComposition.CreateFrom(MasterCopy[, MasterCopyMode])`;
  `PlcBlockUserGroupComposition.CreateFrom(MasterCopy[, MasterCopyMode])`;
  `DeviceComposition.CreateFrom(MasterCopy)` (SIN overload con
  `MasterCopyMode`); `DeviceItemComposition` /
  `DeviceUserGroupComposition` / `SubnetComposition.CreateFrom(MasterCopy)`;
  `PlcTypeComposition` / `PlcTagTableComposition` / `PlcTagComposition` /
  `PlcUserConstantComposition` / `PlcDocumentComposition` /
  `PlcExternalSourceComposition.CreateFrom(MasterCopy[, MasterCopyMode])`.
  Los destinos de hardware no admiten `MasterCopyMode` -> solo
  `throw_if_exists` o `rename` (insertar y renombrar tras insertar con
  `SetAttribute("Name", nombre)`, `Base.xml:78594`; `replace` se
  rechaza con `parametros_invalidos`).
- `vci_asignar` (sondas, mismo bloque y formato, solo variando la
  ruta): relativas -> "The argument 'relativeWorkspaceDirectoryPath'
  cannot be a relative path."; absolutas distintas del RootPath ->
  "Relative Directory Path is Invalid"; RootPath exacto ->
  "Missing Mandatory files." (la raíz `Z:\Compartida VM\` tiene
  `.vci\` con `workspace.vci.config` y
  `workspace.vci.exportFormats.config` pero ningún fichero exportado).
  Errores tipados del worker: RootPath inexistente y RootPath sin
  ficheros obligatorios -> `parametros_invalidos` (mensajes literales
  en `docs/RESULTADOS.md`); "Relative Directory Path is Invalid" /
  "cannot be a relative path" y "Files are already mapped." ->
  `parametros_invalidos`; cualquier otro -> `error_interno` con el
  mensaje literal.
- Build contra `worker/ref/` (`-ContraReferencias`): NO compila. Los
  stubs tienen los tipos `VersionControl`/`MasterCopy` pero faltan
  miembros (`Workspace.ConnectObject`, `MappedObject.Status`,
  `WorkspaceSystemGroup.Groups`, `PlcBlockUserGroupComposition.Find`,
  `Workspace.WorkspaceLanguage`, `MasterCopy.Author`, ...). El build
  válido es contra la API real (`scripts/compilar_sin_sdk.ps1`,
  "Compilación OK (sin SDK de .NET)"); no se fuerza el build contra
  stubs con reflexión.

### Operaciones VCI de escritura — VERIFICADAS en vivo (2027-01-01)

Verificadas el 2027-01-01 contra TIA V21 real, proyecto COPIA
`zc-automation-suite-copia.ap21`, con el workspace de RootPath **local**
`C:\ZC_Estandar\Alimentacion\ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\`
(316 mapeos: 315 `Equal` + 1 `Unequal` al medir; 316 `Equal` tras
sincronizar).

Salidas literales:

```
=== vci_asignar de un bloque YA mapeado (Equal) -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC1_MAIN", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "FC1_MAIN", "carpeta_relativa": "Bloques de programa", "api": "connect", "estado": "Equal"}}

=== vci_asignar de una TABLA de tags ya mapeada -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "0_GNR", "tipo_objeto": "tabla", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "0_GNR", "carpeta_relativa": "Variables PLC\\0_Procesos", "api": "connect", "estado": "Equal"}}

=== vci_asignar de un UDT ya mapeado -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "UDT_ZC_CONTADOR_MINUTOS", "tipo_objeto": "udt", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "UDT_ZC_CONTADOR_MINUTOS", "carpeta_relativa": "Tipos de datos PLC\\ZC_Estandar_Alimentacion\\100_Utilidades", "api": "connect", "estado": "Equal"}}

=== vci_sincronizar (proyecto -> workspace) ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC2001_ZC_EA", "tipo_objeto": "bloque", "modo": "proyecto_a_workspace", "estado": "Equal"}}

=== vci_sincronizar (workspace -> proyecto) ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC2006_ZC_SA", "tipo_objeto": "bloque", "modo": "workspace_a_proyecto", "estado": "Equal"}}

=== vci_desasignar ===
{"ok": true, "data": {"plc": "PLC_SP", "bloque": "DB6_ENTIDAD", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "desasignado": true}}

=== vci_asignar tras desasignar -> export ===
{"ok": true, "data": {"plc": "PLC_SP", "bloque": "DB6_ENTIDAD", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "DB6_ENTIDAD", "carpeta_relativa": "", "api": "export", "estado": "Equal"}}
```

Estado final del workspace tras la tanda: **316 mapeos, todos `Equal`**.

Hechos verificados que corrigen conclusiones anteriores:

1. **La API se elige por el estado previo**: no mapeado → `export`;
   `Equal` → se devuelve el mapeo sin llamar a `ConnectObject`
   (respuesta `api: "connect"`); `Unequal` → `synchronize`;
   `WorkspaceFileMissing` → `export`.
2. **El `DirectoryInfo` es SIEMPRE el RootPath EXACTO** del workspace
   (con su barra final). Medido con 7 variantes: RootPath exacto → OK;
   RootPath sin barra final → "Relative Directory Path is Invalid";
   RootPath + subcarpeta → "Relative Directory Path is Invalid"; ruta
   relativa → "cannot be a relative path". La doc XML
   ("relative to the workspace RootPath") NO describe el comportamiento
   real de V21.
3. **`carpeta_relativa` de la petición NO influye**: la subcarpeta la
   decide el workspace según el tipo (bloque → `Bloques de programa`,
   tabla → `Variables PLC\<grupo>`, UDT → `Tipos de datos PLC\<grupo>`).
   En la respuesta es informativa.
4. **Para encontrar el mapeo hay que comparar el PLC por NOMBRE**, no por
   referencia: TIA devuelve proxies distintos, así que
   `mapeo.EngineeringObject == bloque` y `PlcSoftwareDe(cand) == software`
   dan `False` aunque sean el mismo objeto lógico. La cadena `Parent`
   (bloque → `PlcBlockUserGroup` → … → `PlcSystemGroup` →
   `PlcSoftware`) sí llega al `PlcSoftware` correcto.
5. `tipo_objeto` admite `"bloque"` (por defecto), `"tabla"` y `"udt"` en
   las TRES operaciones.

### Literales de error de TIA (VCI) y su correspondencia

Los literales se han extraído de `C:\Program Files\Siemens\Automation\Portal V21\Bin\en\Siemens.Automation.Vci.Openness.resources.dll`. La doc XML de `ConnectObject`/`ExportObject` (`Base.xml`) describe el parámetro como relativo al RootPath, pero la implementación en V21 solo acepta el RootPath exacto (ver punto 2).

| Literal de TIA | Tipo devuelto por el worker | Condición |
|---|---|---|
| "The argument 'relativeWorkspaceDirectoryPath' cannot be a relative path." | `parametros_invalidos` | ruta relativa ("prueba_vci", ".vci", ".") |
| "Relative Directory Path is Invalid" | `parametros_invalidos` | ruta absoluta distinta del RootPath, incluido el directorio real de un objeto ya mapeado y con CWD del proceso = RootPath |
| "Missing Mandatory files." | `parametros_invalidos` | en `export`: workspace mal preparado (falta `.vci/workspace.vci.config` y/o ficheros exportados); en `connect`: objeto no mapeado, sus ficheros no existen todavía |
| "Files are already mapped." | `parametros_invalidos` | objeto ya mapeado en otro workspace |
| RootPath inexistente en disco (`Directory.Exists` = false) | `parametros_invalidos` | mensaje del worker: el workspace no es accesible (p. ej. apunta a un UNC no montado); monta la ruta o ejecuta en la red donde reside |
| RootPath existente sin ficheros obligatorios | `parametros_invalidos` | mensaje del worker: prepara el workspace copiando la carpeta `.vci` de un workspace valido |
| cualquier otro literal, p. ej. "The file does not exist.", "the DirectoryPath is not valid or not exists", "The specified file name extension for the object is invalid.", "Use ConnectObject", "The workspace root path is invalid.", "Name cannot be null or empty" | `error_interno` | con el mensaje literal |

### Pendiente

- (a) ~~La asignación VCI completa (`ExportObject`/`ConnectObject` con
  éxito)~~ → **RESUELTO el 2027-01-01**: ver "Operaciones VCI de
  escritura — VERIFICADAS en vivo" más arriba. Se verificó con el
  workspace de RootPath local (accesible desde esta máquina), no con el
  UNC de producción `\\192.168.0.131\producci...` (ese sigue sin
  probarse: requiere montar la red o ejecutar allí).
- (b) El workspace VCI creado desde cero con
  `WorkspaceComposition.Create`: no implementado ni probado.
- (c) El benchmark contra `zc-automation-suite`: falta
  `siemens_tia_scripting`.
- (d) `scripts/build_windows.ps1` (sin SDK de .NET).
- (e) Proyecto de otra versión.
- (f) Arranque sin Python instalado.
- (g) Escrituras sobre el proyecto real: nunca.
- ~~`vci_sincronizar` y `vci_desasignar`: no probados en vivo~~ →
  **RESUELTO el 2027-01-01** (ver arriba): funcionan con bloque, tabla
  de tags y UDT, en los dos sentidos de sincronización.
  `abrir_biblioteca` y `listar_copias_maestras` con `global:<.zal21>`
  SÍ verificados el 2026-12-31 (ver sección `.zal21` arriba);
  `insertar_copia_maestra` desde global SÍ ejercida en vivo con
  inserción exitosa (`.zal21` con `nombre` y `.al21` ya abierta, pid
  12996, COPIA; ver arriba y `docs/RESULTADOS.md`). El mapeo
  `ContentType.FullName` -> destino para otros tipos de copia (UDT,
  tags, documento...) y el renombrado con `nombre` en destinos PLC
  quedan sin verificar en vivo: si un `ContentType` no se reconoce, el
  worker responde `parametros_invalidos` en vez de lanzar `CreateFrom`
  a ciegas.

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
  espejo compile-only de la API V21. Actualizado el 2026-12-30: en Windows
  el worker SÍ se ejecutó contra TIA V21 real (ver sección inicial);
  diálogos de acceso: ninguno observado en la sesión (pendiente de
  confirmación del usuario). En Linux, ninguna operación real de Openness
  se ejecutó.
- **El worker NO se ejecutó en esta máquina (Linux)**: es net48 y no hay
  mono. Intento literal de arranque del exe compilado:

  ```text
  $ ./worker/bin/Release/net48/TiaWorker.exe
  /bin/bash: line 1: ./worker/bin/Release/net48/TiaWorker.exe: cannot execute binary file: Exec format error
  ```

  (exit 126; `which mono` → vacío). En Windows el exe sí se ejecutó contra
  TIA V21 (ver sección inicial).
- La suite de pytest (77 tests, 1 skip en Windows por SIGTERM) SÍ pasa
  contra el worker FALSO: lo verificado es solo el comportamiento del
  cliente/protocolo/falso.
- **Tolerancia al BOM UTF-8 verificada en Windows contra el worker real**:
  `scripts/compilar_sin_sdk.ps1` (ruta por defecto, API real V21) salió
  "Compilación OK" y el exe arrancó sin conectar a TIA; `ping` con BOM
  (EF BB BF) en la primera línea y sin BOM en la segunda respondió
  `{"id":1,"ok":true,...}` y `{"id":2,"ok":true,...}` (exit 0). Antes del
  fix, la primera línea con BOM daba `mensaje_invalido`. El fix quita
  todos los U+FEFF iniciales de cada línea en `worker/Program.cs`
  (`QuitarBomInicial`, en el bucle, sin tocar el orden de `Main`); una
  línea que tras quitarlo queda en blanco se ignora sin respuesta. El
  fake Python aplica el mismo criterio (`python/demo_app/fake_worker.py`,
  `test_bom_utf8_inicial_no_rompe_la_primera_peticion`). Actualizado el
  2026-12-30: el worker real ya ejecutó operaciones Openness contra TIA V21
  (ver sección inicial).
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
  genéricos, Blocks.cs:77-78). VERIFICADO el 2026-12-30 en Windows: 
  `SetAttribute` aceptó el tipo nativo de `Number` (1 -> 991, persistió en
  re-escaneo) y la relectura con Name/Number SIEMPRE detectó el valor
  escrito. Los `AccessMode` reales de `GetAttributeInfos` (mapeo propio del
  demo en `listar_atributos`, Core.cs:22-27) se ejercieron (32/35
  atributos reales); su mapeo exhaustivo sigue sin verificar.
- **API del paquete `Openness.Resolver` EJECUTADA en Windows el
  2026-12-30**: la API real está documentada en el XML doc del paquete y en
  su README (copias citables en `worker/ref/nuget/`): 
  `Siemens.Collaboration.Net.Api.Global` (paquete transitivo
  `Siemens.Collaboration.Net`, "Gets the access to global information"),
  extensión `GlobalExtensions.Openness(IGlobal)` → `IOpennessMarker`
  ("Gets access to operating system related methods") y
  `OpennessMarkerExtensions.Initialize(...)` ("Initializes openness and
  attaches to the assembly resolve event"). El modo `--resolver=siemens` de
  `worker/Resolucion.cs` llama el literal del README oficial
  `Api.Global.Openness().Initialize()` y degrada con
  `resolvedor_no_disponible` si lanza. VERIFICADO en Windows: 
  `Api.Global.Openness().Initialize()` OK (stderr literal) y
  `ping`/`portales`/`conectar`/listados correctos con AMBOS resolvedores.
  Sigue SIN VERIFICAR: (1) el comportamiento runtime del resolvedor en
  detalle (registro, procesos, `TiaPortalLocation`, resolución V21→V21.1:
  documentado por Siemens en su README); (2) el orden REAL de enganche del
  AssemblyResolve por el paquete frente al JIT de `Main`/`EjecutarBucle`;
  (3) la identidad de ensamblado fuerte de las DLLs de `worker/ref/` (snk
  del proyecto de referencia) frente a las DLLs reales de Siemens: si
  difiere, un exe compilado contra referencias NO podría cargar las DLLs
  reales en net48 (vía c del README).

## Rutas de API verificadas contra stubs, sin ejecutar

- `listar_plcs` recorre `Project.Devices` (Core.cs:197) y
  `Project.DeviceGroups` recursivo (Core.cs:196; Hardware.cs:69, 99-109).
  **`UngroupedDevicesGroup` NO existe en los stubs** (búsqueda sin
  resultados, a diferencia de lo que recorren los probes de referencia):
  los dispositivos fuera de grupo quedan cubiertos por `Project.Devices`.
  VERIFICADO el 2026-12-30 en Windows: `ZC_PLC_STD` aparece con grupo
  null y `PLC_SP` con grupo `_PLANTILLAS_EQUIPOS`.
- Bloques: `PlcSoftware.BlockGroup` → `Blocks` + recursión en `Groups`
  (Blocks.cs:97-98). `SystemBlockGroups` (Blocks.cs:108) NO se recorre (el
  probe de referencia tampoco).
- Bibliotecas: `TiaPortal.GlobalLibraries` (Core.cs:231) +
  `Project.ProjectLibrary` (Core.cs:180).
- Que las compositions sean `IEnumerable` en tiempo de ejecución real: los
  stubs lo declaran. VERIFICADO el 2026-12-30 en Windows: los listados
  recorrieron las compositions reales.
- **`Projects.Open` sobre un proyecto ya abierto por la GUI** tras `Attach`
  (patrón usado en `conectar`): VERIFICADO el 2026-12-30 — fallaba con
  "Another project is already open"; el worker ahora busca primero en
  `Portal.Projects` por `Project.Path`.
- **Orden de carga del AssemblyResolve** (SKILL.md:44-49): el resolvedor se
  registra como PRIMERA instrucción de `Program.Main` y el código que
  transporta tipos Openness vive en `Program.EjecutarBucle` (NoInlining).
  VERIFICADO en la práctica el 2026-12-30 en Windows: ambos resolvedores
  respondieron `ping`/`portales`/`conectar`/listados.

## `escanear_tablas_tags` y `escanear_tipos_usuario` (operaciones 26 y 27)

Firmas usadas, verificadas contra el XML doc de
`Siemens.Engineering.Step7.xml` (V21) y por reflexión sobre el stub
`worker/ref/Siemens.Engineering.Step7.dll` (contexto reflection-only):

- Tablas: `PlcSoftware.TagTableGroup` (`P:...TagTableGroup`, Step7.xml:8456,
  tipo `PlcTagTableSystemGroup`) → `TagTables` (`P:...TagTables`, :14044,
  `PlcTagTableComposition` :13791) y `Groups` (`P:...Groups`, :14032,
  `PlcTagTableUserGroupComposition` :14164) recursivo. `PlcTagTableSystemGroup`
  y `PlcTagTableUserGroup` heredan de `PlcTagTableGroup` (base con
  `TagTables`/`Groups`/`Name`, `P:...Name` :14050). `PlcTagTable.Name`
  (`P:...Name` :13735) y `PlcTagTableUserGroup.Name` (:14128).
  `PlcTagTable.Tags` (`P:...Tags` :13711, `PlcTagComposition` :13449) NO se
  recorre: la suite solo lista tablas (`tablas.py:16-36`).
- Tipos: `PlcSoftware.TypeGroup` (`P:...TypeGroup`, Step7.xml:8468, tipo
  `PlcTypeSystemGroup`) → `Types` (`P:...Types`, :19316,
  `PlcTypeComposition` :19023) y `Groups` (`P:...Groups`, :19304,
  `PlcTypeUserGroupComposition` :19508) recursivo. `PlcTypeSystemGroup` y
  `PlcTypeUserGroup` heredan de `PlcTypeGroup` (base con `Types`/`Groups`/
  `Name`). `PlcType.Name` (`P:...Name` :18862) y `PlcTypeUserGroup.Name`
  (:19472).
- **No existe `PlcUserDataType` en la API V21** (ausente del XML doc y del
  stub): los UDT son `PlcType` en `TypeGroup.Types`; los tipos de sistema
  van por `SystemTypeGroups` (:19430) y no se recorren. El stub solo
  declara `Name` en `PlcType` (sin `Title`/`Comment`): `extended` se lee
  por `GetAttribute` (`Core.cs:89`) y queda a `null` si no se expone.
- Réplica de la suite: DTO de tablas `{"nombre", "ruta"}` (`tablas.py:16-36`,
  `nombre_tabla`/`ruta_de` en `_resolver.py:83-90`/`:163-172`) y DTO de
  tipos `nombre`/`numero: null`/`tipo: "UDT"`/`ruta`/`extended`
  (`bloques.py:164-195`, `_dto` `:373-390`, `tipos_de_datos_del_plc`
  `_resolver.py:143-145`). `duracion_ms` se mide solo en el bucle con
  `Stopwatch` (la suite: `time.perf_counter()`).

Pendiente de verificar en vivo contra TIA (no ejecutado aquí): que
`TagTableGroup`/`TypeGroup` enumeren las compositions reales, que los
nombres de grupo de usuario se lean como se espera, que los UDT devuelvan
`numero: null`/`tipo: "UDT"` con `extended` a `null` donde TIA no expone
los atributos, y que los tiempos sean comparables con el log de la suite
("Fase tablas: 25 tablas" / "Escaneo de tipos de usuario: 116 tipos").

**RESUELTO el 2026-12-31 contra TIA V21 real (COPIA, pid 12996):** las tres
compositions enumeran las reales (25 tablas, 103 tipos UDT), los nombres de
grupo se leen bien (jerarquía de 3 niveles, p. ej. `ZC_Estandar_
Alimentacion/100_Utilidades`), los UDT devuelven `numero: null`,
`tipo: "UDT"` y `extended` con las cinco claves a `null`, y los tiempos son
comparables o mejores que el log de la suite (tablas 0,07 s frente a 1,23 s;
UDT 0,17 s frente a 28,55 s).

### Hallazgo de rendimiento 2026-12-31 (TIA V21 real, proyecto COPIA, PLC `ZC_PLC_STD`)

- Los que devuelve `PlcSoftware.TypeGroup.Types` son
  `Siemens.Engineering.SW.Types.PlcStruct`, NO `PlcUserDataType` (que no
  existe en la API V21). `PlcStruct` NO soporta `Title`/`Author`/
  `Version`/`MemoryLayout`: el stderr literal del worker era
  `TIA worker: GetAttribute('Title') fallo ('Title' is not supported by
  type 'Siemens.Engineering.SW.Types.PlcStruct.')` (y lo mismo para
  `Author`, `Version` y `MemoryLayout`), repetido 4 atributos × N tipos.
  Preguntar un atributo no soportado en V21 cuesta ~0,56 s (excepción
  IPC + construcción del error en TIA): 116 tipos × 4 atributos ≈ 464
  excepciones → `escanear_tipos_usuario` tardó **260.146 ms (260 s) en
  una sola llamada** y el worker quedó colgado >2 min en un caso.
- Criterio aplicado (código: `LecturaOperaciones.AtributosDeclaradosSeguros`
  / `LeerAtributoSiDeclarado`): **UNA consulta a `GetAttributeInfos()`
  (`Core.cs:91`) por TIPO CONCRETO** (cache `static` por `GetType()`,
  compartida por los escaneos; `GlobalDB` e `InstanceDB` son tipos
  distintos y no se agrupan) y `GetAttribute` (`Core.cs:89`) solo para
  los nombres declarados; los no declarados quedan a `null` sin lanzar.
  En tipos se usan los mismos nombres que en bloques —
  `HeaderName`/`HeaderAuthor`/`HeaderVersion`/`MemoryLayout` — y ya no
  `Title`/`Author`/`Version`. Mismo criterio en `escanear_bloques`
  (`ExtendidasDeBloque`: las 4 extendidas solo si están declaradas),
  conservando siempre las cinco claves de `extended` (las
  no legibles, a `null`). `numero` ya NO se lee con `GetAttribute`:
  se lee de la propiedad CLR `PlcBlock.Number` (`NumeroDeBloque`),
  con el prefijo del nombre solo si la propiedad lanza y `0` como
  último recurso (un `0` leído es válido, igual que en la suite). Si `GetAttributeInfos` falla para un tipo,
  ese tipo queda SIN conjunto declarado (no se cachea el fallo): no se
  llama a `GetAttribute` y las claves quedan a `null`.
  Verificado contra TIA V21 real (COPIA, PLC `ZC_PLC_STD`, 173 bloques,
  5 tipos concretos): la cache por tipo da los **mismos 865/865 valores**
  que la consulta por objeto; `GetAttributeInfos` pasa de ~603 ms
  (173 consultas, ~3,5 ms c/u) a ~21 ms (5 consultas). Conjuntos
  declarados: FC y OB declaran `SecondaryType`; FB declara
  `ISMultiInstanceCapable`; GlobalDB e InstanceDB NO declaran
  `ProgrammingLanguage`; todos declaran `Number`, `HeaderName`,
  `HeaderAuthor`, `HeaderVersion` y `MemoryLayout`.
- `Number` por propiedad CLR: sonda contra TIA V21 real (COPIA,
  `ZC_PLC_STD`, 173 bloques) — `PlcBlock.Number` (CLR) y
  `GetAttribute("Number")` dan **el mismo valor en los 173/173**
  (`iguales=173 difieren=0 attr-no-parseable=0`); los 9 OB tienen
  número real (1, 30, 40…) y ningún bloque devuelve `0` en CLR
  (no es centinela en este PLC). Coste equivalente: CLR 36 ms vs
  `GetAttribute` 43 ms (~0,2–0,25 ms/bloque), así que el cambio
  elimina 173 llamadas IPC sin ahorrar tiempo medible. Desglose
  medido del resto de `escanear_bloques`: enumerar `Blocks` de los
  56 grupos ~200–380 ms (inherente a Openness: incluso un grupo
  vacío cuesta ~2–5 ms), `GetAttribute` × 865 (5/bloque) ~240 ms,
  `Name` + `ProgrammingLanguage` ~113 ms, `GetAttributeInfos`
  cacheado ~18 ms. Tras el cambio, los `numero` de los 173 bloques
  son idénticos a los del worker anterior (comparativa bloque a
  bloque; el DTO solo difiere en `duracion_ms`).
- Protección de stderr: los fallos restantes se cuentan por atributo y
  por objeto y se informan **una sola vez al final de la operación**
  (`FallosDeAtributos.InformarAlFinal`: "N fallos de
  GetAttribute/GetAttributeInfos en M objetos (detalle por atributo: …)"),
  nunca una línea por fallo.
- Tiempos MEDIDOS el 2026-12-31 (mediana de 5, COPIA, `ZC_PLC_STD`,
  `scripts/benchmark_escaneo.py --repeticiones 5 --saltar-suite`):
  `escanear_bloques` `duracion_ms` 1.144 ms (externo 1.493,9 ms) /
  173 bloques — antes del cache, ~1.666 ms; el resto tras el cache son
  `GetAttribute` por bloque y rutas/DTO, no `GetAttributeInfos`;
  `escanear_tablas_tags` `duracion_ms` 80,5 ms (externo 364,1 ms) /
  25 tablas; `escanear_tipos_usuario` `duracion_ms` 159,6 ms (externo
  514,7 ms) / 103 tipos — **260.146 ms ANTES del fix** (116 tipos).
  Contrato tras el cache: bloques con `author` no nulo 158 y
  `programming_language` no nulo 173; tipos `numero: null`, `tipo:
  "UDT"` y las 5 claves de `extended` a `null` en los 103.
- `Number` se lee de la PROPIEDAD CLR `PlcBlock.Number` (no de
  `GetAttribute("Number")`): verificado contra TIA V21 real que ambos dan
  **el mismo valor en los 173 bloques** (`iguales=173 difieren=0
  attr-no-parseable=0`), y que ningún bloque devuelve `0` por `Number`
  (los 9 OB tienen número real: 30, 1, 40, 80, 83, 86, 100, 121, 122).
  Son 173 llamadas IPC menos, pero el AHORRO MEDIBLE es del orden del
  ruido: en un A/B intercalado (mismo binario con y sin el cambio, mismo
  proceso de TIA) la mediana salió 942,6 ms con el cambio y 1.120,9 ms sin
  él en un pase, y 1.110,2 ms con él y 1.016,5 ms sin él en el segundo:
  no hay mejora atribuible demostrada. El cambio se conserva porque
  elimina 173 llamadas IPC y simplifica el código, no por rendimiento.
  El orden de resolución sigue el de la suite (`_numero`, bloques.py
  :435-453): propiedad `Number` -> prefijo del nombre -> `0` (un `0` es
  un valor válido y NO cae al prefijo).
- Desglose del coste de `escanear_bloques` (sonda en C# contra la API
  REAL de TIA V21, 173 bloques en 56 grupos): enumerar la composition
  `Blocks` de cada grupo ~200-380 ms (inherente a Openness: un grupo
  VACÍO ya cuesta ~2-5 ms en materializar la composition, así que lo que
  domina es el NÚMERO DE GRUPOS, no el de bloques); `GetAttribute` ×865
  ~240 ms; `Name` + `ProgrammingLanguage` (propiedades CLR) ~113 ms;
  `GetAttributeInfos` cacheado por tipo ~18 ms. Detalle completo y
  plantilla de sonda en `.operator-shared/guides/rendimiento-openness-v21.md`.

## Escritura, transacciones y ciclo de vida

- El **rollback real** tras un fallo de `SetAttribute` (o tras un kill duro)
  depende de TIA Portal (`Dispose` sin `CommitOnDispose`, SKILL.md:230-234):
  VERIFICADO el 2026-12-30 en Windows — `transaccion_revertir` devolvió el
  bloque al valor original (re-escaneo) y, tras `TerminateProcess`, TIA
  deshizo el cambio no confirmado.
- El **dispose del `TiaPortal`** al final de la sesión y antes de reconectar
  (`LiberarPortal`, Core.cs:229): tras la muerte dura del worker, un worker
  NUEVO conectó (`conectar` ok) y pudo escribir; el comportamiento fino de
  TIA al disposear una sesión attach sigue sin verificar exhaustivamente.

## Consola y proceso

- `Console.InputEncoding`/`OutputEncoding` en .NET Framework pueden lanzar
  `IOException` con stdin en pipe: se capturan y degradan con aviso a
  stderr, pero la codificación del sistema resultante (no UTF-8) podría
  romper el wire protocol con caracteres no ASCII: no verificado.
- Un `TerminateProcess` duro no se puede interceptar en net48 (no hay
  `PosixSignalRegistration`); se cubre con fin de stdin + `ProcessExit` +
  `Console.CancelKeyPress`. VERIFICADO el 2026-12-30 en Windows: tras un
  `TerminateProcess`, TIA deshizo el cambio no confirmado y el proyecto NO
  quedó bloqueado.

## Scripts de Windows

- `scripts/build_windows.ps1` (PowerShell) NO se ejecutó aquí (Linux; sin pwsh
  ni siquiera para validar la sintaxis). Actualizado el 2026-12-30 en
  Windows: NO se pudo ejecutar — msbuild ausente y `dotnet build` falla con
  "A compatible .NET SDK was not found" (global.json pide 10.0.400); error
  literal en `docs/RESULTADOS.md`. Comportamiento ACTUAL: por defecto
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
- `scripts/compilar_sin_sdk.ps1` SÍ se ejecutó en Windows (ruta por
  defecto, API real V21: "Compilación OK") y el exe resultante arrancó y
  respondió a `ping` (ver arriba). `scripts/preparar_windows.ps1` SÍ se
  ejecutó el 2026-12-30 en Windows: `dist\demo` (16.2 MB) con `demo.exe`,
  `fake_worker.exe`, `TiaWorker.exe` + DLLs de runtime. `scripts/compilar_tui_windows.ps1`
  por separado no se ha ejecutado (cubierto vía `preparar_windows.ps1`).
  Tampoco se ha probado la detección de TIA por registro (`INSTALLPATH`) —
  en la ejecución real el registro no existía y se cayó a la ruta por defecto
  —, ni el arranque sin Python instalado.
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
  pero la coexistencia real es no verificada. Actualizado el 2026-12-30:
  tampoco en Windows — `siemens_tia_scripting` NO está instalado, la suite
  no llegó a conectarse y la parte (b) del benchmark NO se midió; UDT en
  el escaneo: la copia no tiene UDT visibles.

## Artefactos generados en Linux (`artefactos/linux-64/`)

- Los binarios de `artefactos/linux-64/` se generaron en Linux (x86-64)
  y NO se han ejecutado en Windows:
  - `TiaWorker.exe` es net48: en Linux NO arranca (`cannot execute binary
    file: Exec format error`, exit 126; sin mono). Actualizado el
    2026-12-30: el `TiaWorker.exe` compilado en Windows contra la API real
    SÍ se ejecutó en Windows (ver sección inicial). El exe de
    `artefactos/linux-64/` sigue sin ejecutarse en Windows.
  - `demo` y `fake_worker` son binarios PyInstaller de LINUX: no sirven en
    Windows. Los `demo.exe`/`fake_worker.exe` de Windows los generó
    `scripts/preparar_windows.ps1` el 2026-12-30 (`dist\demo`, 16.2 MB) y
    `demo.exe --fake` arrancó (menú con 11 opciones).
- SÍ verificado en Linux: `fake_worker` responde a `ping` y `demo --fake`
  ejecuta el flujo completo (lanza el worker falso, ping/portales/
  proyecto_info, salida con exit 0) — salida literal en
  `artefactos/linux-64/NOTAS.md`.
- El worker compilado contra las referencias de `worker/ref/` NO puede
  operar un TIA real de forma fiable (identidad de ensamblado fuerte, vía
  c del README): en Windows hay que recompilar con `-ContraTiaReal`.

## `listar_dispositivos` (operación 28) — VERIFICADO en vivo

Verificado el 2027-01-01 en Windows contra TIA V21 real (proyecto COPIA
`zc-automation-suite-copia.ap21`, pid 14604). Salida literal:

```json
{"id": 1, "ok": true, "data": {"dispositivos": [
  {"nombre": "Estación S7-1500/ET200MP_1", "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 2},
  {"nombre": "ZC_SCADA_STD", "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 2}]}}
```

Verificado en vivo: `Project.Devices` enumera los dispositivos reales,
`Device.Name` es legible por propiedad CLR (sin `GetAttribute("Name")`),
`GetType().FullName` devuelve `Siemens.Engineering.HW.DeviceImpl` y el
recuento de `DeviceItems` directos es 2 en ambos.

**Sirve además como verificación directa de la inserción de copias
maestras** (no inferida del nombre devuelto por la operación): tras
insertar `SCADA_PROF` desde la `.zal21` y la `.al21`, `listar_dispositivos`
muestra los dispositivos insertados:

```json
{"nombre": "PRUEBA_SCADA_02", "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 2},
{"nombre": "PRUEBA_SCADA_03", "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 2},
{"nombre": "SCADA_PROF_1",    "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 2}
```

Pendiente: los dispositivos insertados viven en la sesión de TIA y NO se
guardan en el `.ap21` hasta que TIA guarda el proyecto; un reinicio de
TIA los pierde (comprobado: tras reiniciar TIA, `listar_dispositivos` sólo
devolvió los 2 dispositivos originales).

Pendiente también: no se ha verificado si los dispositivos bajo
`Project.DeviceGroups` aparecen ya en `Project.Devices` o hay que
recorrer los grupos como hace `listar_plcs`.

## Fase 2 por reflexión (sin ejecutar contra TIA real)

- `leer_constantes`/`cambiar_valor`/`renombrar_constante`
  (`worker/Operaciones/Constantes.cs`): la API de constantes de usuario
  (`UserConstants`/`Value`/`Name`) no está en los stubs de `worker/ref/`;
  se accede por reflexión y se responde `api_no_verificada` si falta.
  Verificar en Windows: ejecutar las tres ops contra un PLC de copia y
  comprobar nombres/forma de los miembros reales.
- `compilar_plc`/`compilar_bloques` (`worker/Operaciones/Compilar.cs`):
  la API de compilación (`Compile`/`IsConsistent`/`ExecutionResult`) no
  está en los stubs; se invoca por reflexión y se responde
  `api_no_verificada` si falta. Verificar en Windows: compilar un PLC de
  copia y comprobar `tiene_errores`/`errores`/`avisos`/`resumen` y
  `era_inconsistente` contra un bloque consistente e inconsistente.

## Escenarios de la Fase 3 (harness listo, NO ejecutados todavia)

Harness: `scripts/pruebas_fase3.py` (un escenario por invocacion, solo
capa `tia_ops_worker`, worker real compilado). Compilacion del worker
verificada en Windows contra la API real V21 (`compilar_sin_sdk.ps1`,
exit 0). Ningun escenario de esta lista se ha ejecutado todavia: se
ejecutan uno a uno con el usuario, contra un proyecto COPIA, confirmando
dialogos en la pantalla de TIA. Cuando uno se ejecute, cambiar esta
linea a verificado con la salida literal; no borrar la lista.

- `exportar_bloques` — no ejecutado: motivo, requiere TIA V21 con un
  proyecto copia abierto y confirmacion de dialogos de Openness;
  verificar con `python scripts/pruebas_fase3.py --pid <pid> exportar_bloques <plc> <destino> [nombres]`.
- `exportar_tablas` — no ejecutado: motivo, requiere TIA V21 con
  proyecto copia; verificar con `--pid <pid> exportar_tablas <plc> <destino> [nombres] <mantener_estructura>`.
- `importar_bloques` — no ejecutado: motivo, escritura destructiva
  contra un proyecto copia; verificar con `--pid <pid> importar_bloques <plc> <origen> [carpeta_destino]` y comprobar el match UPDATE de V21.
- `importar_tablas` — no ejecutado: motivo, escritura destructiva
  contra un proyecto copia; verificar con `--pid <pid> importar_tablas <plc> <origen> [carpeta_destino]`.
- `compilar_plc` — no ejecutado: motivo, API de compilacion por
  reflexion no verificada contra TIA real; verificar con `--pid <pid> compilar_plc <plc>` y comprobar errores/avisos/resumen.
- `compilar_bloques` — no ejecutado: motivo, API de compilacion por
  reflexion no verificada; verificar con `--pid <pid> compilar_bloques <plc> <nombres...>` y comprobar `era_inconsistente`.
- `leer_constantes` — no ejecutado: motivo, API de constantes por
  reflexion no verificada; verificar con `--pid <pid> leer_constantes <plc> <tabla>`.
- `cambiar_valor` — no ejecutado: motivo, escritura destructiva
  (transaccion) contra un proyecto copia; verificar con `--pid <pid> cambiar_valor <plc> <tabla> <nombre> <valor>` y releer la constante.
- `renombrar_constante` — no ejecutado: motivo, escritura destructiva
  (transaccion) contra un proyecto copia; verificar con `--pid <pid> renombrar_constante <plc> <tabla> <nombre> <nuevo_nombre>` y releer la tabla.
- `aplicar_cambios` — no ejecutado: motivo, escritura destructiva
  (transaccion) contra un proyecto copia; verificar con `--pid <pid> aplicar_cambios <plc> <bloque> '{"Number": 9, "Name": "FB9"}'` y releer el bloque.
- `leer_bloques` — no ejecutado: motivo, requiere TIA V21 con proyecto
  abierto; verificar con `--pid <pid> leer_bloques <plc> '["FB1"]'` y comparar con `escanear_bloques`.
- `abrir_proyecto` — no ejecutado: motivo, abre un proyecto en TIA
  (posibles dialogos); verificar con `--pid <pid> abrir_proyecto <ruta .ap21 de copia>`.
- `cancelar_en_lote` — no ejecutado: motivo, requiere lote largo en
  TIA real para que `cancelar` caiga entre elementos; verificar con `--pid <pid> cancelar_en_lote <plc> '["FB1", ...]'` y comprobar error `cancelado`.
- `ocupado` — no ejecutado: motivo, requiere dos peticiones
  concurrentes contra TIA real; verificar con `--pid <pid> ocupado <plc>` y comprobar error `ocupado` en la segunda.
- `matar_python` — no ejecutado: motivo, mata el proceso Python con
  transaccion abierta y exige comprobar que el worker se cierra solo
  al cerrarse stdin y hace rollback; verificar con `--pid <pid> matar_python <plc> <bloque>` y comprobar que el proyecto no queda bloqueado.
- `tia_cerrado` — no ejecutado: motivo, requiere cerrar TIA
  manualmente antes de lanzar el escenario; verificar con `python scripts/pruebas_fase3.py tia_cerrado <plc>` (sin --pid) y comprobar el aviso "TIA Portal se ha cerrado o no responde".