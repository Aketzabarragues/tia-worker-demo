# Changelog

Todos los cambios notables de este proyecto se documentan en este fichero.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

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
  Openness V21 (csproj estilo SDK + DLLs en `worker/ref/`, atribución MIT en
  NOTICE.md). Suite: 72 tests.

### Changed

- 2026-12-24: Serialización JSON del worker a Newtonsoft.Json 13.0.3 fijado
  (camelCase + ignorar nulos), en vez de System.Text.Json del proyecto de
  referencia; DESVÍA anotada en el csproj y NO_VERIFICADO.md.
- 2026-12-24: `cambiar_propiedad` restringido a la whitelist Name/Number con
  validación por atributo ANTES de tocar TIA (alineado con zc-automation-
  suite); docs, TUI y worker falso alineados; rutas de salida del worker
  actualizadas al layout estilo SDK (`bin\Release\net48\`) en docs y
  `scripts/build_windows.ps1`.

### Fixed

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