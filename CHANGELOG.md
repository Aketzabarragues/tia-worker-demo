# Changelog

Todos los cambios notables de este proyecto se documentan en este fichero.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### Added

- 2026-12-24: Cerebro Operator inicializado: `.operator-shared/` publicado
  (instrucciones, catálogo e índice) y `.operator/` privado (gitignoreado):
  índice completo del proyecto + 6 specs de contratos (protocolo, escritura
  protegida, compilar vs funcionar, frontera stub↔API real, resolvedor
  Siemens, paquetes NuGet). SESSION, CHANGELOG y README actualizados.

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