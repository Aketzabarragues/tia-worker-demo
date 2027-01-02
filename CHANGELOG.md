# Changelog

Todos los cambios notables de este proyecto se documentan en este fichero.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### Added

- 2027-01-01: RAG/MCP local para OpenCode V2 (`siemens-v21`) con búsqueda y
  lectura de fragmentos de API XML, XSD, PDF hardware y documentación cloud
  oficial V21/V21.1; configuración en `opencode.jsonc` y dependencia opcional
  `pypdf`. La carpeta Siemens se consulta sólo lectura.
- 2027-01-01: Fase 3 verificada contra TIA V21 real en la COPIA
  (ver `docs/RESULTADOS.md`): compilación con la API real
  (`GetService<ICompilable>()`), export/import con API real
  (`ExportAsDocuments`/`Import` por grupo), reintento de `conectar`
  colgado, avisos de compilación sin cadenas vacías y liberación con
  lock. Queda `tia_cerrado` sin ejecutar; la comparación A/B con el
  wrapper está descartada.
- 2027-01-01: Fase 4B/4C: las DLLs `Siemens.Collaboration.Net*.dll` y
  los artefactos generados de `artefactos/linux-64/` salen del índice
  (quedan en disco; solo se versiona `NOTAS.md`); `NOTICE.md` corrige
  la contradicción con cita literal de la licencia de Siemens y lista
  lo pendiente de comprobar; `docs/RESULTADOS.md` y
  `docs/NO_VERIFICADO.md` podados a lo medido.

- 2027-01-01: Fase 2 — replica de TODO el contacto con TIA de
  `zc-automation-suite` en el worker C# + cliente Python. 14 operaciones
  nuevas (41 en total): `leer_bloques`, `aplicar_cambios`, `compilar_plc`,
  `compilar_bloques`, `leer_constantes`, `cambiar_valor`,
  `renombrar_constante`, `exportar_bloques`, `exportar_tablas`,
  `importar_bloques`, `importar_tablas`, `abrir_proyecto` y `cancelar`
  (el nombre de la app `escanear_tipos_de_usuario` es la op canónica
  `escanear_tipos_usuario`, sin alias), en ficheros por área
  (`Bloques.cs`, `Constantes.cs`, `Compilar.cs`, `ExportarImportar.cs`,
  `Proyecto.cs`). Cliente: eventos de progreso, `ocupado`, reconexión
  tras timeout. Nueva capa `python/demo_app/tia_ops_worker/` con las
  MISMAS funciones que `zc_suite.tia_ops` (context manager
  `transaccion()`, `TRADUCCIONES_SDK`, validaciones literales). TUI con
  15 trabajos reales usando solo `tia_ops_worker`. Docs: `docs/PARIDAD.md`
  y `docs/PROTOCOLO.md` (C29–C41, C43–C44). Compilar/exportar/importar
  invocaban la API por reflexión (no está en los stubs); en la Fase 3 se
  sustituyó por la API real V21 tipada y se verificó contra TIA real
  (solo las constantes siguen por reflexión, también verificada).
- 2026-12-25: Preparación de Windows SIN el SDK de .NET (máquina objetivo:
  solo puede instalar Python): `worker/tools/` versiona el compilador
  Roslyn net472 (`roslyn_net472/`, de Microsoft.Net.Compilers.Toolset
  5.13.0, MIT — corre en el .NET Framework 4.8 que ya trae Windows, sin
  runtime .NET) y las reference assemblies net48 que usa el worker
  (`ref_net48/`: mscorlib, System, System.Core, de
  Microsoft.NETFramework.ReferenceAssemblies 1.0.3). Nuevos scripts:
  `compilar_sin_sdk.ps1` (compila el worker con `csc` directo contra la API
  real de TIA —registro + rutas V21/V21.1— o contra `worker/ref/` con
  `-ContraReferencias`; copia al lado las DLLs de runtime),
  `compilar_tui_windows.ps1` (PyInstaller: `demo.exe` + `fake_worker.exe` en
  la misma carpeta) y `preparar_windows.ps1` (lo hace TODO junto en
  `dist\demo\` e imprime la ruta exacta de `TiaWorker.exe`). Verificado en
  Linux la línea de compilación con `csc` (los 7 `.cs`, exit 0, exe PE32
  6.00; salida literal en NO_VERIFICADO.md); los scripts NO se ejecutaron en
  Windows. README (sección "Preparar en Windows (sin SDK de .NET)"),
  PRUEBAS_WINDOWS (punto 0 = preparar los ejecutables; el build con dotnet
  queda como 0-alt), NO_VERIFICADO y NOTICE (atribución Roslyn MIT +
  reference assemblies) actualizados.
- 2026-12-25: Compilación del worker SIN TIA Portal instalado: paquete
  NuGet `Siemens.Collaboration.Net.TiaPortal.Packages.Openness` 21.0.1765349347
  (fijado) como ÚNICA vía de referencias, con `SiemensEngineeringDirectory`
  apuntando a `worker/ref/` (prioridad del `.targets` del paquete sobre
  registro y `TiaPortalLocation`). Fuentes citables del paquete en
  `worker/ref/nuget/` (`.targets`, READMEs, `LICENSE_NuGet.org.md`).
- 2026-12-25: Modo `--resolver=siemens` con la API REAL del paquete
  `Siemens.Collaboration.Net.TiaPortal.Openness.Resolver` 2.0.1765367256
  (fijado): `Api.Global.Openness().Initialize()` (literal del README oficial;
  firmas y summaries citados del XML doc del paquete, copiado a
  `worker/ref/nuget/`). El modo `propio` se mantiene; si `Initialize()`
  falla se degrada con `resolvedor_no_disponible` (contrato existente).
  El modo siemens NO se ha ejecutado (sin Windows ni TIA aquí).
- 2026-12-24: Cerebro Operator inicializado: `.operator-shared/` publicado
  (instrucciones, catálogo e índice) y `.operator/` privado (gitignoreado):
  índice completo del proyecto + 6 specs de contratos (protocolo, escritura
  protegida, compilar vs funcionar, frontera stub↔API real, resolvedor
  Siemens, paquetes NuGet). SESSION, CHANGELOG y README actualizados.

### Changed

- 2026-12-25: `scripts/build_windows.ps1` ya NO exige TIA: por defecto
  compila contra las referencias de `worker/ref/` (aviso explícito de que no
  es operable contra un TIA real); nuevo switch `-ContraTiaReal` para compilar
  contra la instalación real (falla claro si TIA no está). Codificación
  arreglada: UTF-8 CON BOM + `[Console]::OutputEncoding` UTF-8 (antes los
  acentos se veían rotos: "encontrÃ³"). La verificación de `dist` filtra solo
  `Siemens.Engineering.*`; las DLLs del resolvedor `Siemens.Collaboration.Net.*`
  se esperan en el output (runtime de `--resolver=siemens`).
- 2026-12-25: README con las TRES vías de compilación (sin TIA / contra TIA
  real / exe contra referencias en otra máquina con TIA, con los límites
  honestos de esta última: identidad de ensamblado fuerte de las referencias
  sin verificar). `docs/PRUEBAS_WINDOWS.md`: punto 0 pasa a "compilar SIN
  TIA" + 0b "compilar contra TIA real"; puntos 1, 8 y 9 alineados.
  `docs/NO_VERIFICADO.md` y `NOTICE.md` actualizados (atribución de los
  paquetes de Siemens AG, licencia Royalty-free).

## [0.1.0] - 2026-12-24

Primera versión publicada. Repo publicado en GitHub
(`Aketzabarragues/tia-worker-demo`, rama `main`, publicación inicial
`ee695aa`).

### Added

- 2026-12-24: Demo desechable completa: protocolo JSON de una línea por
  mensaje (14 operaciones), cliente Python serializado con timeout y
  mata-y-relanza, worker falso en Linux con journal de reversiones, worker C#
  Openness V21 (resolución `propio`/`siemens`, transacciones con rollback),
  TUI numerada, suite de 66 tests pytest, docs (protocolo, checklist Windows,
  resultados en blanco, no verificado) y scripts de empaquetado/coexistencia.
- 2026-12-24: Operación 15 `listar_atributos` (atributos de un bloque con su
  modo de acceso, vía GetAttributeInfos; mapeo propio de AccessMode);
  `listar_plcs` ampliado con `grupo` y `ruta` (recorrido recursivo de
  `Project.DeviceGroups`); compilación del worker en Linux contra stubs
  Openness V21 con SDK .NET 10 (csproj estilo SDK + DLLs en `worker/ref/`,
  atribución MIT en NOTICE.md). Suite: 72 tests.
- 2026-12-24: `TiaPortalV21Dir` con valor por defecto en el csproj (V21
  estándar + fallback V21.1, esquema de `Directory.Build.props:3-7` de
  tia-portal-mcp) y target `ValidateTiaOpennessReferences` que falla con
  mensaje claro si faltan las DLLs. `scripts/build_windows.ps1` detecta TIA
  por registro/rutas, compila contra la API REAL y falla si TIA no está.
  Bandera `--simular-fallo-silencioso` en el fake worker. Suite: 73 tests.

### Changed

- 2026-12-24: Serialización JSON del worker a Newtonsoft.Json 13.0.3 fijado
  (camelCase + ignorar nulos), en vez de System.Text.Json del proyecto de
  referencia; DESVÍA anotada en el csproj y NO_VERIFICADO.md.
- 2026-12-24: `cambiar_propiedad` restringido a la whitelist Name/Number con
  validación por atributo ANTES de tocar TIA (alineado con zc-automation-
  suite); docs, TUI y worker falso alineados; rutas de salida del worker
  actualizadas al layout estilo SDK (`bin\Release\net48\`) en docs y
  `scripts/build_windows.ps1`.
- 2026-12-24: `cambiar_propiedad` del fake: propiedad fuera de la whitelist
  → `parametros_invalidos` (antes `fallo_silencioso`, divergía del worker
  real y de PROTOCOLO.md); el fallo silencioso es demostrable con
  `--simular-fallo-silencioso`. `listar_atributos` del fake con nombres de
  atributo estilo Openness (Name, Number, Title, Comment, Author, Version).
- 2026-12-24: `Number` debe ser entero NO negativo (regla zc `validar_numero`,
  `bloques.py:201-234`) en worker real y fake; la comparación tras escribir
  es ahora tolerante, normalizada a string (precedente zc `bloques.py:308`);
  `crear_proyecto` con `carpeta` vacía → `parametros_invalidos` (antes
  `error_interno` por `Directory.CreateDirectory("")`). PROTOCOLO.md:
  diferencias de requisitos proyecto/conexión documentadas.

### Fixed

- 2026-12-25: Eliminado el conflicto de referencias a las DLLs de Openness:
  el csproj ya NO añade `<Reference>` manuales con HintPath — coexistían con
  las del paquete Packages.Openness sobre los MISMOS ficheros y cada build
  emitía "Encountered conflict between 'Reference:Siemens.Engineering.Base'
  and 'Reference:<fichero>'" (visible con `-v:diag`; latente mientras las
  rutas coincidieran, CS0433 si se separaban). El paquete queda como única
  vía (`$(SiemensEngineeringDirectory)\*.dll`, `.targets:41`). Verificado en
  Linux: build verde 0 errores/0 warnings, `-v:diag` SIN conflictos, output
  sin `Siemens.Engineering.*`.
- 2026-12-24: El worker ya NO muere al arrancar: `Program.Main` envuelve el
  bucle en try/catch (motivo a stderr, código de salida ≠ 0, SIN JSON en
  stdout) y la comprobación de versión del AssemblyResolve DEGRADA (stderr +
  `resolvedor_no_disponible`) en vez de lanzar el literal de SKILL.md:81-82.
  Documentado en NO_VERIFICADO.md junto a la desviación del fallback de
  registro (SKILL.md:109).
- 2026-12-24: En Windows se compilaría y empaquetaría contra los STUBS sin
  avisar (`TiaPortalV21Dir` no definido → HintPath roto; el script no pasaba
  `-p:`): corregido con el valor por defecto + target de validación +
  detección de TIA en `build_windows.ps1`.
- 2026-12-24: Docs corregidos: afirmación FALSA de binding redirects
  (`TiaWorker.exe.config` solo lleva `<startup>`; Newtonsoft 13.0.3 net45 sin
  dependencias, versión única 13.0.0.0, copia local); afirmación FALSA de que
  `TiaPortalV21Dir` es opcional y el csproj detecta las DLLs; citas Core.cs
  con off-by-one (Name es :31, AccessMode es :32); comentario de
  `Protocolo.cs` sobre claves de diccionario (SÍ se renombran con camelCase;
  verificadas todas las claves del protocolo: minúsculas).
- 2026-12-24: Orden de registro del resolvedor: `AssemblyResolve` se registra
  como primera instrucción de `Main` y el código que transporta tipos
  Openness vive en `Program.EjecutarBucle` marcado `[MethodImpl(NoInlining)]`
  (el JIT no debe ver tipos Openness antes del registro; SKILL.md:44-50).
- 2026-12-24: Ronda de auditoría del worker C# (NO compilado en Linux:
  `dotnet: command not found`): using ausentes de PlcBlock/PlcSoftware
  (CS0246), rutas de reflexión falsas para PLCs/bloques/bibliotecas
  sustituidas por las rutas reales verificadas contra los stubs de
  referencia, cambiar_propiedad con SetAttribute/GetAttribute y rollback +
  error con el mensaje real si la escritura lanza, portal liberado al cerrar
  la sesión y antes de reconectar, ExclusiveAccess ya no se fuga si
  Transaction lanza, crear_proyecto prohibido dentro de transacción activa,
  validaciones de dormir (0..3600) y exportar_bloque (carpeta no vacía, sin
  sobrescritura), normalización de separador final en crear_proyecto y
  codificación de consola dentro de try/catch.
- 2026-12-24: Contrato alineado entre C#, Python y docs: exportar_bloque
  devuelve bytes; tipos de error transaccion_no_confirmable y
  proyecto_no_disponible añadidos en Python con test que lee
  worker/Protocolo.cs y ata los conjuntos; fake_worker alineado
  (bibliotecas con nombre/tipo, no-sobrescritura al exportar, dormir
  acotado, crear_proyecto con transacción activa); PROTOCOLO.md actualizado;
  NO_VERIFICADO.md completado; NOTICE.md de atribución MIT añadido.