# Resultados de las pruebas en Windows

Medido el 2026-12-30 en Windows 11 build 22631, TIA Portal V21
(`C:\Program Files\Siemens\Automation\Portal V21`, API real en
`...\PublicAPI\V21\net48`), Python 3.13.17 (no está en el PATH; pytest 9.2.0,
ruff 0.17.8 y pyinstaller 6.22.3 instalados con pip durante la sesión; no hay
SDK de .NET ni msbuild). Proyecto de prueba (COPIA):
`C:\ZC_Proyectos\Proyectos\zc-automation-suite-copia\zc-automation-suite-copia.ap21`,
abierto en TIA en el pid 4632. El proyecto real
`C:\ZC_Proyectos\Proyectos\zc-automation-suite\zc-automation-suite.ap21` NO se
usó para escribir en ningún momento (estaba cerrado; se abrió solo la copia).

## Compilación y resolvedores

| Variante | Compila | `ping` ok | `portales` lista procesos | Siemens.Engineering.Base carga | Notas |
|---|---|---|---|---|---|
| `--resolver=propio` | sí | sí | sí (pid 4632) | sí | `ping`/`portales`/`conectar`/listados correctos |
| `--resolver=siemens` | sí | sí | sí (pid 4632) | sí | `Api.Global.Openness().Initialize()` ok (stderr: `TIA worker: resolvedor Siemens configurado vía Api.Global.Openness().Initialize()`); `ping`/`portales`/`conectar`/listados correctos con AMBOS resolvedores |

`scripts/compilar_sin_sdk.ps1` (Roslyn net472 versionado, SIN SDK de .NET)
compila contra la API REAL de TIA:

```text
DLLs de Openness: C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48
Reference assemblies net48: C:\ZC_Proyectos\Github\tia-worker-demo\worker\tools\ref_net48
DLLs del resolvedor: C:\ZC_Proyectos\Github\tia-worker-demo\artefactos\linux-64
Compilando con C:\ZC_Proyectos\Github\tia-worker-demo\worker\tools\roslyn_net472\csc.exe...

Compilación OK (sin SDK de .NET): C:\ZC_Proyectos\Github\tia-worker-demo\worker\bin\Release\net48\TiaWorker.exe
Exe compilado contra la API REAL de TIA (C:\Program Files\Siemens\Automation\Portal V21\PublicAPI\V21\net48).
```

`scripts/build_windows.ps1` NO se pudo ejecutar: msbuild ausente y
`dotnet build` falla con "A compatible .NET SDK was not found"
(global.json pide 10.0.400):

```text
ERROR: ni msbuild ni dotnet pudieron compilar worker\TiaWorker.csproj (UseTiaPortalReferenceStubs=true). Instala Visual Studio Build Tools con la carga de trabajo .NET desktop y revisa la salida anterior.
```

## Lecturas (sobre la COPIA)

| Operación | Resultado |
|---|---|
| `ping` | 45.8 ms: `{"version":"tia-worker-0.1.0","entorno":".NET 4.0.30319.42000","resolvedor":"propio","tia_detectada":true}` |
| `portales` | 62.1 ms: `{"procesos":[{"pid":4632,"modo":"WithUserInterface","proyecto":"C:\\ZC_Proyectos\\Proyectos\\zc-automation-suite-copia\\zc-automation-suite-copia.ap21"}]}` |
| `conectar` (pid 4632) | 269.2 ms ok. Corrección previa: `Projects.Open()` sobre un proyecto ya abierto en la UI fallaba con "Another project is already open"; ahora se busca primero en `Portal.Projects` por `Project.Path` |
| `proyecto_info` sin conectar | `{"tipo":"no_conectado","mensaje":"no hay portal conectado; usa 'conectar' primero"}` |
| `listar_plcs` | 293.3 ms: `ZC_PLC_STD` (grupo null) y `PLC_SP` (grupo `_PLANTILLAS_EQUIPOS`) |
| `listar_bloques` (`ZC_PLC_STD`) | 787.3 ms: 173 bloques (OB/FC/FB/DB, LAD/SCL/DB) |
| `listar_atributos` (`FC1_MAIN`) | 734.9 ms: 32 atributos reales (Name, Number, HeaderName, HeaderAuthor, HeaderVersion, MemoryLayout, ProgrammingLanguage, ...) |
| `listar_atributos` (DB `DB2717_INST_M_SINA`) | 35 atributos |
| `listar_bibliotecas` | ok: sin globales; biblioteca de proyecto con el NOMBRE DEL PROYECTO (fix: `ProjectLibrary` no admite `GetAttribute("Name")` -> "'Name' is not supported by type 'Siemens.Engineering.Library.ProjectLibrary'") |
| `exportar_bloque` (`FC1_MAIN`) | 755.3 ms -> 10843 bytes; repetir el mismo destino -> `{"tipo":"parametros_invalidos","mensaje":"el destino ya existe: ... (exportar_bloque no sobrescribe; usa otra carpeta o borra el fichero)"}` |

## Escaneo de bloques (operación 16)

`escanear_bloques` sobre `ZC_PLC_STD` (COPIA), 173 bloques,
`duracion_ms` ~830-957 ms. Ejemplos literales de un bloque:

```json
{"nombre":"FC1_MAIN","numero":1,"tipo":"FC","ruta":"","extended":{"title":null,"author":"ABH","version":"1.0","memory_layout":"Optimized","programming_language":"LAD"}}
```

```json
{"nombre":"DB6_ENT","numero":6,"tipo":"DB","ruta":"6_Entidades",...}
```

## Benchmark

`scripts/benchmark_escaneo.py`, parte (a) worker, 5 repeticiones sobre
`ZC_PLC_STD` en la COPIA. En (a) el worker se enganchó al pid 4632 del TIA UI
(proyecto COPIA); la suite no llegó a conectarse (no se mezclaron).

| Repetición | (a) total | `duracion_ms` del worker | Bloques |
|---|---|---|---|
| 1 | 1106.7 ms | 832.1905 | 173 |
| 2 | 1087.2 ms | 830.8574 | 173 |
| 3 | 1159.8 ms | 906.1893 | 173 |
| 4 | 1267.2 ms | 957.4459 | 173 |
| 5 | 1284.7 ms | 956.4261 | 173 |

```text
(a) worker: n=5 mediana=1159.8 ms min=1087.2 ms max=1284.7 ms
```

Segunda tanda (2026-12-31, tras el fix de rendimiento de UDT y el cache por
tipo, pid 12996) con las TRES operaciones de escaneo (`--ops`):

| Operación | Elementos | `duracion_ms` (mediana) | Notas |
|---|---|---|---|
| `escanear_bloques` | 173 bloques | ~950 ms | 5 tipos concretos en el PLC |
| `escanear_tablas_tags` | 25 tablas | ~70 ms | |
| `escanear_tipos_usuario` | 103 tipos | ~170 ms | ANTES del fix: 260 s |

El `escanear_tipos_usuario` pasó de **260 s a ~0,17 s** al dejar de
preguntar atributos que el objeto no declara (cada excepción cuesta ~0,56 s
en V21). Detalle y desglose de costes en
`.operator-shared/guides/rendimiento-openness-v21.md`.

Parte (b) NO medida: `siemens_tia_scripting` NO está instalado en la máquina:

```text
AVISO: siemens_tia_scripting NO esta instalado: la parte (b) se omite. Instala la rueda oficial de Siemens y vuelve a ejecutar para medir la suite.
```

### Comparación con zc-automation-suite (log de la suite, 2026-12-18)

El log de la suite (`Z:\Compartida VM\zc.log`, 2026-12-18 15:10–15:25, TIA V21,
proyecto `zc-automation-suite`) trae el cronómetro de SU propio escaneo
(`zc_suite/tia_ops/bloques.py:116-129`, `time.perf_counter()` sobre el mismo
bucle `bloques_del_plc` + `_dto` por bloque). Sirve como referencia de la
parte (b) sin necesidad de instalar `siemens_tia_scripting`:

```text
2026-12-18 15:17:28.564 [DEBUG] [zc_suite.tia_ops.bloques] Escaneo de bloques: 266 bloques en 20.90 s (media 0.079 s por bloque)
2026-12-18 15:17:29.796 [DEBUG] [zc_suite.nucleo.funciones.plc.escanear] Fase tablas: 25 tablas de tags en 1.23 s
2026-12-18 15:17:58.566 [DEBUG] [zc_suite.tia_ops.bloques] Escaneo de tipos de usuario: 116 tipos en 28.55 s (media 0.246 s por tipo)
2026-12-18 15:23:03.142 [DEBUG] [zc_suite.tia_ops.bloques] Escaneo de bloques: 276 bloques en 21.24 s (media 0.077 s por bloque)
```

| Medida | Suite Python (pythonnet) | Worker C# (Openness directo) |
|---|---|---|
| Escaneo de bloques | 20.90 s (266 bloques, 0.079 s/bloque) | ~0,95 s (173 bloques, ~0,005 s/bloque) |
| Segundo escaneo | 21.24 s (276 bloques, 0.077 s/bloque) | ~0,95 s (173 bloques) |
| Tablas de tags | 1.23 s (25 tablas) | ~0,07 s (25 tablas) |
| Tipos de usuario (UDT) | 28.55 s (116 tipos, 0.246 s/tipo) | ~0,17 s (103 tipos) |
| Cargar SDK + enganchar portal | 5.22 s | 0.27 s (`conectar`) |
| Listar PLCs | 4.07 s | 0.29 s (`listar_plcs`) |

NO es una comparación A/B controlada: días y proyectos distintos (2026-12-18
suite sobre el proyecto real; 2026-12-30/31 worker sobre la COPIA, con 173
bloques en `ZC_PLC_STD` frente a 266/276 de la suite). Sirve como ORDEN DE
GRANDEZA, no como benchmark riguroso. Lo que sí explica la diferencia (mismo
bucle lógico, datos equivalentes):
- La suite lee cada propiedad con `get_property` del wrapper
  (`bloques.py:383-389`, `_numero` :435-453, `_extendidas` :500-516): cada
  lectura cruza la frontera COM una vez, y son ~8 por bloque
  (ProgrammingLanguage, Number, 4 extendidas, get_path, get_properties).
- El worker C# lee las propiedades directamente del objeto Openness
  (`GetAttribute`, `Name`, `Number`, `ProgrammingLanguage`): 0 cruces COM por
  bloque.

Desglose medido del escaneo del worker (sonda en C# contra la API real de
TIA V21, 173 bloques en 56 grupos): enumerar la composition `Blocks` de cada
grupo ~200-380 ms (inherente a Openness: un grupo VACÍO ya cuesta ~2-5 ms),
`GetAttribute` ×865 ~240 ms, `Name`+`ProgrammingLanguage` ~113 ms,
`GetAttributeInfos` cacheado por tipo ~18 ms. Detalle en
`.operator-shared/guides/rendimiento-openness-v21.md`.

## Diálogos de acceso

No se observó NINGÚN diálogo de acceso en toda la sesión (usuario presente,
no hay reportes de diálogo). La columna de texto literal queda vacía:
dato pendiente de confirmar por el usuario.

| Momento | ¿Apareció diálogo Openness? (sí/no) | Texto literal |
|---|---|---|
| Arranque del worker | no | |
| `conectar` | no | |
| Lecturas (listar/exportar) | no | |
| Transacción (confirmar) | no | |
| **Total diálogos en la sesión** | 0 observados | |

## Tiempos

| Medición | Tiempo | Notas |
|---|---|---|
| Arranque del worker (primer `ping`, TIA cerrado) | | no probado |
| Arranque del worker (primer `ping`, TIA abierto) | | no probado |
| `ping` | 45.8 ms | resolvedor `propio` |
| `portales` | 62.1 ms | pid 4632 |
| `conectar` | 269.2 ms | ok |
| `listar_plcs` | 293.3 ms | |
| `listar_bloques` | 787.3 ms | 173 bloques |
| `listar_atributos` (`FC1_MAIN`) | 734.9 ms | 32 atributos |
| `exportar_bloque` | 755.3 ms | 10843 bytes |
| `escanear_bloques` | 830-957 ms (`duracion_ms`) | 173 bloques; ver Benchmark |

## Timeout

| Prueba | Resultado (tipo de error) | Worker relanzado (pid nuevo) |
|---|---|---|
| Dormir más que el límite | `timeout` (5s con límite 2s, 2018 ms) | sí (pid 7540 → 8508); `ping` ok tras relanzar; conexión perdida, reconectar con `1` |
| Muerte dura del worker (`TerminateProcess`, como hace el cliente al expirar el timeout) | stderr del worker morido: NINGUNO (muere sin poder escribir); EXITCODE=-1; TIA DESHIZO el cambio no confirmado (FC1_MAIN volvió a Number 1); el proyecto NO quedó bloqueado; un worker NUEVO conectó (`conectar` ok) y pudo escribir (transaccion + cambiar + revertir ok) | sí (worker nuevo) |
| Muerte por timeout del cliente (mismo mecanismo: mata y relanza) | BUG REAL destapado y CORREGIDO: la primera línea con BOM UTF-8 (EF BB BF) se rechazaba con `{"tipo":"mensaje_invalido","mensaje":"JSON mal formado: Unexpected character encountered while parsing value: ?. Path '', line 0, position 0."}`; ahora se quitan los U+FEFF iniciales de cada línea y una línea que queda en blanco se ignora sin respuesta. Verificado contra el worker real: con BOM y sin BOM responde `{"id":1,"ok":true,...}` y `{"id":2,"ok":true,...}` | sí |

## Transacciones

| Escenario | ¿El cambio persistió en TIA? | Mensaje literal | Notas |
|---|---|---|---|
| Confirmar | sí: Number de `FC1_MAIN` 1 -> 991 confirmado (`{"confirmada":true,"texto":"prueba number"}`) y el re-escaneo muestra `"numero":991` | `{"ok":true,"data":{"plc":"ZC_PLC_STD","bloque":"FC1_MAIN","propiedad":"Number","valor_anterior":1,"valor":991}}` | Restauración posterior confirmada: Number 991 -> 1 (`valor_anterior":991`) y el re-escaneo vuelve a mostrar `"numero":1`; el bloque quedó como estaba |
| Revertir | no: tras `cambiar_propiedad` Name FC1_MAIN→FC1_MAIN_TEMP (1165 ms) se eligió `r`; `transaccion_revertir` ok (604 ms) y `listar_bloques` posterior muestra FC1_MAIN sin FC1_MAIN_TEMP | `TIA worker: transacción liberada sin confirmar (revertida) = rollback` | |
| Revertir tras un cambio (Number) | no: `transaccion_revertir` ok (`{"revertida":true,...}`) y el bloque vuelve a su valor original (verificado por re-escaneo) | `{"revertida":true,...}` | |
| Matar Python a mitad (muerte dura del worker) | no: TIA deshizo el cambio no confirmado (FC1_MAIN volvió a Number 1) | | proyecto NO bloqueado; worker nuevo conectó y pudo escribir |

## cambiar_propiedad

| Propiedad probada | Valor | Resultado (ok / fallo_silencioso / otro) | Mensaje literal |
|---|---|---|---|
| Number (escribible) | 1 -> 991 | ok | `{"ok":true,"data":{"plc":"ZC_PLC_STD","bloque":"FC1_MAIN","propiedad":"Number","valor_anterior":1,"valor":991}}` |
| Title (no escribible) | | `parametros_invalidos` | `{"tipo":"parametros_invalidos","mensaje":"la propiedad 'Title' no es escribible; las propiedades escribibles de un bloque son Name (cadena) y Number (entero)"}` |
| Name | | ok (relectura) | La relectura (`fallo_silencioso`) con Name y Number SIEMPRE detectó el valor ya escrito (no hubo fallo silencioso en ninguna de las dos pruebas) |
| Number (relectura) | 991 -> 1 | ok | Restauración confirmada; relectura detectó el valor escrito |

Propiedades escribibles detectadas: Name (cadena) y Number (entero).

## Coexistencia

| Prueba (scripts/coexistencia.py) | Resultado | Diálogos | Notas |
|---|---|---|---|
| Lecturas simultáneas | no probado | | `siemens_tia_scripting` NO instalado; la suite no llegó a conectarse |
| Escritura simultánea | no probado | | `siemens_tia_scripting` NO instalado; la suite no llegó a conectarse |

## Empaquetado

| Paso | Resultado | Notas |
|---|---|---|
| build_windows.ps1 | NO se pudo ejecutar | msbuild ausente; `dotnet build` falla con "A compatible .NET SDK was not found" (global.json pide 10.0.400). Error literal en Compilación y resolvedores |
| preparar_windows.ps1 | SÍ: `PREPARADO EN: C:\ZC_Proyectos\Github\tia-worker-demo\dist\demo (16.2 MB)` | `demo.exe`, `fake_worker.exe`, `TiaWorker.exe` + DLLs de runtime |
| demo.exe arranca (fake) | sí | menú con 11 opciones |
| demo.exe arranca (worker real) | sí | `demo.exe --worker "...\dist\demo\TiaWorker.exe"` arranca y responde (con TIA cerrado, `conectar` -> `pid_no_encontrado`) |
| Funciona sin Python instalado | no probado | Python SÍ está instalado en la máquina (no se puede desinstalar sin tocar el entorno del usuario). Verificado: `demo.exe` es autónomo (PyInstaller) y `TiaWorker.exe` es net48 (no necesita runtime .NET) |

## Tamaños

| Carpeta | Tamaño | DLLs Siemens dentro (debe ser 0) | Notas |
|---|---|---|---|
| `dist\demo` | 16.2 MB | `Siemens.Engineering.*`: 0 (criterio cumplido); `Siemens.Collaboration.*`: 6 | 15 ficheros; las `Siemens.Collaboration.*` son las del resolvedor, dependencia de runtime del modo `--resolver=siemens`, NO son la API de Openness |
| `worker\bin\Release\net48` | | | tamaño no medido |

## Errores

| Escenario | Error devuelto (tipo + mensaje literal) | ¿Cliente se colgó? |
|---|---|---|
| TIA cerrado (`portales`) | `{"ok":true,"data":{"procesos":[]}}` | |
| TIA cerrado (`conectar` pid inexistente 999999) | `{"tipo":"pid_no_encontrado","mensaje":"no hay proceso TIA con pid 999999"}` | |
| TIA cerrado (`conectar` pid 4632, ya no existía) | `{"tipo":"pid_no_encontrado","mensaje":"no hay proceso TIA con pid 4632"}` | |
| `listar_plcs` sin conexión | `{"tipo":"no_conectado","mensaje":"no hay portal conectado; usa 'conectar' primero"}` | |
| `proyecto_info` sin conexión | `{"tipo":"no_conectado","mensaje":"no hay portal conectado; usa 'conectar' primero"}` | |
| `plc_no_encontrado` | `{"tipo":"plc_no_encontrado","mensaje":"no existe el PLC 'PLC_INVENTADO'"}` | |
| `bloque_no_encontrado` | `{"tipo":"bloque_no_encontrado","mensaje":"no existe el bloque 'BLOQUE_INVENTADO' en ZC_PLC_STD"}` | |
| `exportar_bloque` destino ya existe | `{"tipo":"parametros_invalidos","mensaje":"el destino ya existe: ... (exportar_bloque no sobrescribe; usa otra carpeta o borra el fichero)"}` | |
| Primera línea con BOM UTF-8 (antes del fix) | `{"tipo":"mensaje_invalido","mensaje":"JSON mal formado: Unexpected character encountered while parsing value: ?. Path '', line 0, position 0."}` | |
| Proyecto de otra versión | no probado | |
| Escritura sin `--permitir-escritura` | no probado | |

## crear_proyecto

`{"ok":true,"data":{"nombre":"ProyectoContrato","ruta":"C:\\Users\\ZEUS\\AppData\\Local\\Temp\\opencode\\proyecto_prueba\\ProyectoContrato"}}` — carpeta creada en %TEMP%, luego limpiada.

## Contrato (C1..C27 contra el worker real)

| Caso | Ok | Desviación respecto a PROTOCOLO.md |
|---|---|---|
| C1 | sí | `ping` 45.8 ms |
| C2 | sí | `portales` 62.1 ms, pid 4632 |
| C3 | sí | `conectar` usa `Portal.Projects` (ver arriba) |
| C4 | no probado | solo probado sin conectar -> `no_conectado` |
| C5 | sí | |
| C6 | sí | 173 bloques |
| C7 | sí | `nombre` de la biblioteca del proyecto = nombre del proyecto |
| C8 | sí | 10843 bytes; no sobrescribe el destino |
| C9 | sí | `dormir` 5s/límite 2s → `timeout` + relanzamiento |
| C10 | sí | transacción confirmada con texto `prueba number` |
| C11 | sí | Number cambiado dentro de transacción y confirmado; relectura detectó el valor escrito |
| C12 | sí | `{"confirmada":true,"texto":"prueba number"}`; persistió (re-escaneo `"numero":991`) |
| C13 | sí | revertir tras cambio ok (`{"revertida":true,...}`) y re-escaneo vuelve al valor original; el error `transaccion_no_activa` sin transacción no se probó en esta sesión |
| C14 | sí | carpeta creada en %TEMP% |
| C15 | sí | 32 atributos (`FC1_MAIN`); 35 en un DB |
| C16 | sí | 173 bloques; `duracion_ms` ~950 ms tras el fix de rendimiento; claves `bloques` y `duracion_ms`, `extended` con cinco claves; valores de `extended` reales (158 con `author`, 173 con `version`/`programming_language`/`memory_layout`) |
| C17 | sí | 3 workspaces (`ZC_ESTANDAR_ALIMENTACION` 315 mapeos, `ZC_PLANTILLAS` 2, `Workspace_1` 1) |
| C18 | sí | `FC1_MAIN` -> `["SimaticML","SimaticSD"]` |
| C19 | sí | `SCADA_PROF` (autor ABH, carpeta SCADA), `tipo` = `Siemens.Engineering.HW.DeviceImpl` |
| C20 | sí | `abrir_biblioteca` con la biblioteca real de PLC `ZC_ESTANDAR_ALIMENTACION-0.0.1` (STEP 7 Basic + WinCC Professional) en las DOS formas, con JSON idéntico de copias maestras. (a) `.al21` de la CARPETA real `C:\ZC_Proyectos\Libreria\...`, ya ABIERTA por TIA -> `Open(GlobalLibraryInfo)` (`Base.xml:80100`, tras `GetGlobalLibraryInfos`/`IsOpen`, `Base.xml:80094`/`80279`) -> `{"nombre": "ZC_ESTANDAR_ALIMENTACION-0.0.1", "ruta": <.al21>, "copias_maestras": 1}`; no se cierra (es de TIA): `listar_plcs` sigue ok tras la llamada. (b) `.zal21` ARCHIVADO `C:\ZC_Estandar\...\HMI\...zal21` -> `Retrieve` (`Base.xml:80122`) a `%TEMP%\tia-worker-demo\bibliotecas\<guid>`, borrada al cerrar -> `{"nombre": ..., "ruta": <.zal21>, "copias_maestras": 1}`. `listar_copias_maestras` -> 1 copia `SCADA_PROF` (autor `ABH`, carpeta `SCADA`, tipo `Siemens.Engineering.HW.DeviceImpl`, `contenido` = `[{"nombre": "SCADA_PROF", "tipo": "Siemens.Engineering.HW.DeviceImpl"}]`), IDÉNTICA por ambas rutas. Sin la estructura de carpetas (`System/`, `Vci/`, `XRef/` junto al `.al21`) el `Open` falla: "Opening the global library failed. / La ruta introducida ... no es válida." |
| C21 | sí (2027-01-01) | `api: "connect"` en bloque/tabla/UDT ya mapeados y `export` tras desasignar; la API exige el `RootPath` EXACTO (ver "Escrituras VCI verificadas en vivo") |
| C22 | sí (2027-01-01) | `proyecto_a_workspace` y `workspace_a_proyecto`, estado `Equal` |
| C23 | sí (2027-01-01) | `desasignado: true`; el siguiente `vci_asignar` da `export` |
| C24 | sí (parcial) | `destino: "dispositivo"` creó `SCADA_PROF_1` en la COPIA; con `destino: "bloque"` -> `parametros_invalidos` (tipo incompatible) |
| C25 | sí | `Workspace_1` -> 1 mapeo; `ZC_ESTANDAR_ALIMENTACION` -> 315, todos en `WorkspaceFileMissing` |
| C26 | sí | 25 tablas; `duracion_ms` ~70 ms; 2 claves (`nombre`, `ruta`) |
| C27 | sí | 103 tipos; `duracion_ms` ~170 ms (antes del fix: 260 s); `numero` null en 103/103, `tipo` "UDT" en 103/103, `extended` con 5 claves todas a null |
| C28 | no probado | `listar_dispositivos` pendiente de verificar en vivo contra TIA; sin literales (solo compilación y worker falso) |

## VCI y copias maestras (operaciones 17..25)

Medido el 2026-12-30 en Windows 11 build 22631, TIA Portal V21, sobre la
COPIA `C:\ZC_Proyectos\Proyectos\zc-automation-suite-copia\zc-automation-suite-copia.ap21`
(pid 3944). `VersionControlInterface` se obtiene del PROYECTO:
`((IEngineeringServiceProvider)proyecto).GetService<VersionControlInterface>()`;
`portal.GetService<VersionControlInterface>()` devuelve NULL (verificado por sonda).

### Sonda de workspaces

| Workspace | Root (RootPath) | Idioma | Accesible desde esta máquina | Objetos mapeados |
|---|---|---|---|---|
| `ZC_ESTANDAR_ALIMENTACION` | `\\192.168.0.131\producci...\ESTANDAR\ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\` | es-ES | no: `Directory.Exists` = false, "No se ha encontrado la ruta de acceso de la red" (la unidad Z: de esta máquina es `vmware-host\Shared Folders`, no la red 192.168.0.131) | 315 |
| `ZC_PLANTILLAS` | mismo UNC (carpeta PLANTILLAS) | no indicado | no | 2 |
| `Workspace_1` | `Z:\Compartida VM\` | es-ES | sí | 1 |

### Operaciones 17..25

| Operación | Lectura/escritura | Resultado | Mensaje literal |
|---|---|---|---|
| `vci_listar_workspaces` | lectura | ok: 3 workspaces; devuelve nombre, root, idioma, `ruta_biblioteca_global` (null) y `objetos_mapeados` (315, 2 y 1) | `ZC_ESTANDAR_ALIMENTACION`, `ZC_PLANTILLAS`, `Workspace_1` |
| `vci_listar_mapeos` | lectura | ok: `Workspace_1` -> 1 mapeo (`FB15101_ZC_CALCULO_VF_RO`, SimaticSD, `Z:\Compartida VM`, estado `WorkspaceFileMissing`, objeto `FB15101_ZC_CALCULO_VF_RO`); `ZC_ESTANDAR_ALIMENTACION` -> 315 mapeos con su directorio real (p. ej. `\\192.168.0.131\...\PLC\Tipos de datos PLC\ZC_Estandar_Alimentacion\100_Utilidades`), todos en estado `WorkspaceFileMissing` | `WorkspaceFileMissing` |
| `vci_formatos` | lectura | ok: `FC1_MAIN` en `ZC_PLC_STD` -> `["SimaticML","SimaticSD"]` | `["SimaticML","SimaticSD"]` |
| `listar_copias_maestras` | lectura | ok: biblioteca `proyecto` -> `SCADA_PROF` (autor ABH, carpeta SCADA), `tipo` = `Siemens.Engineering.HW.DeviceImpl`, `contenido` = [{nombre `SCADA_PROF`, tipo `Siemens.Engineering.HW.DeviceImpl`}]. Igual con `global:<.al21>` (biblioteca de PLC real, ya abierta por TIA) y con `global:<.zal21>` (archivado, vía `Retrieve`): 1 copia `SCADA_PROF` con JSON idéntico por ambas rutas | `Siemens.Engineering.HW.DeviceImpl` |
| `insertar_copia_maestra` | escritura | ok con `destino: "dispositivo"` (`{"biblioteca":"proyecto","copia":"SCADA_PROF","destino":"dispositivo","modo":"throw_if_exists"}`): creó el dispositivo `SCADA_PROF_1` en la COPIA; con `destino: "bloque"` y la misma copia -> `parametros_invalidos` | "la copia maestra 'SCADA_PROF' es de tipo 'Siemens.Engineering.HW.DeviceImpl' (MasterCopyContentDescription.ContentType) y el destino 'bloque' solo acepta copias de bloque (PlcBlockComposition.CreateFrom(MasterCopy, MasterCopyMode)); usa destino 'dispositivo' para insertarla" |
| `insertar_copia_maestra` con `nombre` (`.zal21` comprimida, pid 12996, COPIA) | escritura | ok: `{"biblioteca":"global:C:\\ZC_Estandar\\Alimentacion\\ZC_ESTANDAR_ALIMENTACION-v0.0.1\\HMI\\ZC_ESTANDAR_ALIMENTACION-0.0.1.zal21","copia":"SCADA_PROF","destino":"dispositivo","modo":"rename","nombre":"PRUEBA_SCADA_01"}` -> `{"destino":"dispositivo","nombre":"PRUEBA_SCADA_01","grupo":""}` (renombrado tras `CreateFrom` con `SetAttribute("Name")`, `Base.xml:78594`); repetir la misma inserción -> `parametros_invalidos` tipado; la misma copia con `modo: "rename"` y sin `nombre` -> `{"destino":"dispositivo","nombre":"SCADA_PROF_1","grupo":""}` (nombre automático de TIA) | duplicado: "ya existe un objeto llamado 'PRUEBA_SCADA_01' en el destino 'dispositivo'; elige otro 'nombre' para la copia maestra insertada" |
| `insertar_copia_maestra` con `nombre` (`.al21` ya abierta por TIA, pid 12996, COPIA) | escritura | ok: `{"biblioteca":"global:C:\\ZC_Proyectos\\Libreria\\ZC_ESTANDAR_ALIMENTACION-0.0.1\\ZC_ESTANDAR_ALIMENTACION-0.0.1.al21","copia":"SCADA_PROF","destino":"dispositivo","modo":"rename","nombre":"PRUEBA_SCADA_AL21"}` -> `{"destino":"dispositivo","nombre":"PRUEBA_SCADA_AL21","grupo":""}`; tras insertar, `listar_copias_maestras` sobre la misma `.al21` sigue ok (`SCADA_PROF`, autor `ABH`, carpeta `SCADA`): la biblioteca NO se cerró | `{"nombre": "SCADA_PROF", "autor": "ABH", "carpeta": "SCADA", "tipo": "Siemens.Engineering.HW.DeviceImpl"}` |
| `vci_asignar` | escritura | verificado el 2027-01-01 (sección "Escrituras VCI verificadas en vivo"); antes solo sondas de ruta | "Relative Directory Path is Invalid"; "Missing Mandatory files." |
| `vci_sincronizar` | escritura | verificado el 2027-01-01, en los dos sentidos | — |
| `vci_desasignar` | escritura | verificado el 2027-01-01 | — |
| `abrir_biblioteca` | lectura | ok con las DOS formas de la biblioteca real de PLC `ZC_ESTANDAR_ALIMENTACION-0.0.1`: `.al21` de la carpeta real (ya abierta por TIA -> `Open(GlobalLibraryInfo)`, `Base.xml:80100`) y `.zal21` archivado (`Retrieve`, `Base.xml:80122`); JSON de copias maestras IDÉNTICO en ambas (`copias_maestras: 1`, `SCADA_PROF`) | `{"nombre": "ZC_ESTANDAR_ALIMENTACION-0.0.1", "ruta": <archivo recibido>, "copias_maestras": 1}` |

### Estado real del workspace VCI (2027-01-01, TIA V21, COPIA pid 14604)

El workspace `ZC_ESTANDAR_ALIMENTACION` con RootPath **local**
(`C:\ZC_Estandar\Alimentacion\ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\`) sí es
accesible desde esta máquina, así que por fin se pudo medir el VCI real:

| Métrica | Valor |
|---|---|
| Mapeos totales | 315 |
| Estado `Equal` | 312 |
| Estado `Unequal` | 3 (`FC2001_ZC_EA`, `FC2006_ZC_SA`, `0_GNR`) |
| Formato SimaticSD (`.s7dcl`/`.s7res`) | 276 |
| Formato SimaticML (`.xml`) | 39 |
| Subcarpetas | todos los mapeos están en subcarpetas relativas al RootPath (`Bloques de programa`, `Bloques de programa\ZC_Estandar_Alimentacion\200_Dispositivos_Estandar`, `Variables PLC\0_Procesos`, `Objetos tecnológicos\PID`, `Tipos de datos PLC\...`) |

Formato de exportación por tipo (de `.vci\workspace.vci.exportFormats.config`):
bloques/DB/UDT → `.s7dcl`+`.s7res` (SimaticSD); tablas de tags y objetos
tecnológicos → `.xml` (SimaticML).

Los 3 objetos `Unequal` son el caso real de `vci_sincronizar`:
`FC2001_ZC_EA` y `FC2006_ZC_SA` son bloques (SimaticSD) presentes en los
DOS PLCs (`ZC_PLC_STD` y `PLC_SP`), y `0_GNR` es una TABLA DE TAGS
(SimaticML, fichero `0_GNR.xml`), no un bloque.

### Escrituras VCI verificadas en vivo (2027-01-01)

Verificadas el 2027-01-01 contra TIA V21 real, proyecto COPIA
`zc-automation-suite-copia.ap21`, con el workspace
`ZC_ESTANDAR_ALIMENTACION` de RootPath local
`C:\ZC_Estandar\Alimentacion\ZC_ESTANDAR_ALIMENTACION-v0.0.1\PLC\`
(316 mapeos: 315 `Equal` + 1 `Unequal` al medir; 316 `Equal` tras
sincronizar). Salidas literales:

```
=== 1. vci_asignar de un bloque YA mapeado (Equal) -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC1_MAIN", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "FC1_MAIN", "carpeta_relativa": "Bloques de programa", "api": "connect", "estado": "Equal"}}

=== 2. vci_asignar de una TABLA de tags ya mapeada -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "0_GNR", "tipo_objeto": "tabla", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "0_GNR", "carpeta_relativa": "Variables PLC\\0_Procesos", "api": "connect", "estado": "Equal"}}

=== 3. vci_asignar de un UDT ya mapeado -> connect ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "UDT_ZC_CONTADOR_MINUTOS", "tipo_objeto": "udt", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "UDT_ZC_CONTADOR_MINUTOS", "carpeta_relativa": "Tipos de datos PLC\\ZC_Estandar_Alimentacion\\100_Utilidades", "api": "connect", "estado": "Equal"}}

=== 4. vci_sincronizar (proyecto -> workspace) ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC2001_ZC_EA", "tipo_objeto": "bloque", "modo": "proyecto_a_workspace", "estado": "Equal"}}

=== 5. vci_sincronizar (workspace -> proyecto) ===
{"ok": true, "data": {"plc": "ZC_PLC_STD", "bloque": "FC2006_ZC_SA", "tipo_objeto": "bloque", "modo": "workspace_a_proyecto", "estado": "Equal"}}

=== 6. vci_desasignar ===
{"ok": true, "data": {"plc": "PLC_SP", "bloque": "DB6_ENTIDAD", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "desasignado": true}}

=== 7. vci_asignar tras desasignar -> export ===
{"ok": true, "data": {"plc": "PLC_SP", "bloque": "DB6_ENTIDAD", "tipo_objeto": "bloque", "workspace": "ZC_ESTANDAR_ALIMENTACION", "archivo": "DB6_ENTIDAD", "carpeta_relativa": "", "api": "export", "estado": "Equal"}}
```

Estado final del workspace tras la tanda: **316 mapeos, todos `Equal`**.
La `carpeta_relativa` devuelta es la subcarpeta real que el workspace
decide por tipo (`Bloques de programa`, `Variables PLC\<grupo>`,
`Tipos de datos PLC\<grupo>`; el export tras desasignar quedó en la
raíz, `""`); el `DirectoryInfo` pasado a la API es siempre el RootPath
exacto.

### Inserción de copias maestras verificada directamente (2027-01-01)

La operación `listar_dispositivos` (operación 28) permite verificar la
inserción de forma DIRECTA, no inferida del nombre devuelto:

| Inserción | Resultado | Verificado con `listar_dispositivos` |
|---|---|---|
| `.zal21` (comprimida) con `nombre: PRUEBA_SCADA_02` | ok `{"destino":"dispositivo","nombre":"PRUEBA_SCADA_02","grupo":""}` | aparece `PRUEBA_SCADA_02` (`Siemens.Engineering.HW.DeviceImpl`) |
| `.al21` (ya abierta por TIA) con `nombre: PRUEBA_SCADA_03` | ok `{"destino":"dispositivo","nombre":"PRUEBA_SCADA_03","grupo":""}` | aparece `PRUEBA_SCADA_03` |
| sin `nombre`, `modo: rename` | ok `{"destino":"dispositivo","nombre":"SCADA_PROF_1","grupo":""}` (nombre automático de TIA) | aparece `SCADA_PROF_1` |
| duplicado (`PRUEBA_SCADA_02` otra vez) | `parametros_invalidos` tipado | — |

Literal del duplicado: "ya existe un objeto llamado 'PRUEBA_SCADA_02' en el
destino 'dispositivo'; elige otro 'nombre' para la copia maestra insertada".

### Sondas de ruta de `vci_asignar`

| Ruta probada | Resultado | Mensaje literal |
|---|---|---|
| Relativa ("prueba_vci", ".vci", ".") | error | "The argument 'relativeWorkspaceDirectoryPath' cannot be a relative path." |
| Absoluta distinta del RootPath ("Z:\Compartida VM\prueba_vci", "Z:\Compartida VM\.vci", ruta del fichero, y con CWD del proceso = RootPath) | error | "Relative Directory Path is Invalid" |
| Exacta del RootPath ("Z:\Compartida VM\") | pasa la validación de ruta y falla en la siguiente | "Missing Mandatory files." |
| Directorio real de un objeto ya mapeado ("Z:\Compartida VM") | error | "Relative Directory Path is Invalid" |

Conclusión verificada: en V21 la API EXIGE que el `DirectoryInfo` sea
EXACTAMENTE el RootPath del workspace, pese a que la doc XML lo describe
como "Relative directory path ... relative to the workspace RootPath".
Ningún otro directorio se acepta. "Missing Mandatory files." en
`Workspace_1`: la raíz `Z:\Compartida VM\` tiene la carpeta `.vci\` (con
`workspace.vci.config` y `workspace.vci.exportFormats.config`) pero NO
tiene ningún fichero exportado (ni .s7dcl/.s7res/.xml en la raíz ni en
subcarpetas); el único objeto mapeado está en estado `WorkspaceFileMissing`.

**Estas sondas eran del 2026-12-30 y la conclusión estaba incompleta.**
El 2027-01-01 se repitieron contra el workspace de RootPath **local**
(accesible) y se midieron 7 variantes del `DirectoryInfo`:

| Variante del `DirectoryInfo` | Resultado |
|---|---|
| `workspace.RootPath` exacto (con barra final) | **OK** (`ExportObject` → `Equal`) |
| `RootPath` sin barra final | "Relative Directory Path is Invalid" |
| `Path.Combine(RootPath, "Bloques de programa")` | "Relative Directory Path is Invalid" |
| doble barra / barras delanteras / barra final en la subcarpeta | "Relative Directory Path is Invalid" |
| el `DirectoryPath` del propio mapeo | "Relative Directory Path is Invalid" |
| `new DirectoryInfo("Bloques de programa")` (relativa) | "The argument 'relativeWorkspaceDirectoryPath' cannot be a relative path." |

La asignación VCI COMPLETA **queda verificada** el 2027-01-01 (ver
"Escrituras VCI verificadas en vivo"). Lo que sigue SIN verificar es el
workspace de **producción**, cuyo RootPath apunta a un UNC no montado
(`\\192.168.0.131\producci...`): para eso hay que montar la red o
ejecutar el worker donde reside.

Errores que devuelve ahora el worker (tipados, con el literal de TIA en el
mensaje):

- RootPath inexistente -> `parametros_invalidos`: "el RootPath del
  workspace 'ZC_ESTANDAR_ALIMENTACION' (\\192.168.0.131\...) no existe en
  disco desde esta maquina: el workspace no es accesible (p. ej. apunta a
  un UNC no montado); monta la ruta o ejecuta en la red donde reside"
- RootPath existente sin ficheros obligatorios -> `parametros_invalidos`:
  "el directorio del workspace 'Workspace_1' (Z:\Compartida VM\) no tiene
  los ficheros obligatorios del workspace (falta .vci/workspace.vci.config
  y/o los ficheros exportados; error literal de TIA: 'Missing Mandatory
  files.'); prepara el workspace copiando la carpeta .vci de un workspace
  valido"
- "Relative Directory Path is Invalid" / "cannot be a relative path" ->
  `parametros_invalidos`
- "Files are already mapped." -> `parametros_invalidos`
- cualquier otro -> `error_interno` con el mensaje literal

Signatures `CreateFrom` verificadas por reflexión en V21:
`PlcBlockComposition.CreateFrom(MasterCopy[, MasterCopyMode])`;
`PlcBlockUserGroupComposition.CreateFrom(MasterCopy[, MasterCopyMode])`;
`DeviceComposition.CreateFrom(MasterCopy)` (SIN overload con
`MasterCopyMode`); `DeviceItemComposition`/`DeviceUserGroupComposition`/
`SubnetComposition.CreateFrom(MasterCopy)`;
`PlcTypeComposition`/`PlcTagTableComposition`/`PlcTagComposition`/
`PlcUserConstantComposition`/`PlcDocumentComposition`/
`PlcExternalSourceComposition.CreateFrom(MasterCopy[, MasterCopyMode])`.
Limitación: los destinos de hardware (dispositivo, item_dispositivo,
grupo_dispositivos, subred) NO admiten `MasterCopyMode` -> solo
`throw_if_exists` o `rename` (este último equivale a insertar con
`CreateFrom(MasterCopy)` y renombrar tras insertar con
`SetAttribute("Name", nombre)`, `Base.xml:78594`; `replace` se rechaza).
Verificado en vivo con `nombre` desde `.zal21` y desde la `.al21` ya
abierta (pid 12996, COPIA): ver la tabla de operaciones 17..25.

### Benchmark y limitaciones

| Aspecto | Resultado | Notas |
|---|---|---|
| Tiempos de las operaciones 17..25 | no medido | no se han registrado duraciones en esta sesión |
| `vci_asignar` con éxito | sí | verificado el 2027-01-01 con RootPath local accesible |
| `vci_sincronizar` / `vci_desasignar` | sí | verificado el 2027-01-01 |
| `abrir_biblioteca` | sí con `.zal21` y con `.al21` | `Retrieve` extrae el árbol completo (no solo el `.al21`); el `.al21` extraído a mano (sin `System/`/`Vci/`) se rechaza por ruta: "Opening the global library failed. / La ruta introducida ... no es válida." Si TIA ya tiene la global abierta, `Open(FileInfo, ReadOnly)` falla con "Cannot change the open mode of an already open global library." -> se usa `Open(GlobalLibraryInfo)` (`Base.xml:80100`) y NO se cierra |
| `insertar_copia_maestra` en destinos distintos de `dispositivo` | no probado | salvo el error verificado con `destino: "bloque"` para `SCADA_PROF` |
| Workspace VCI creado desde cero con `WorkspaceComposition.Create` | no implementado ni probado | — |
| Build `-ContraReferencias` | NO compila | los stubs de `worker/ref/` no tienen los miembros de VersionControl/MasterCopy (`Workspace.ConnectObject`, `MappedObject.Status`, `WorkspaceSystemGroup.Groups`, `PlcBlockUserGroupComposition.Find`, `Workspace.WorkspaceLanguage`, `MasterCopy.Author`); el build válido es contra la API real |
| Build contra la API real | Compilación OK (sin SDK de .NET) | — |
| pytest | `99 passed, 1 skipped` | — (tras el fix de biblioteca ya abierta, 2026-12-31) |
| ruff | `All checks passed!` en `python/` y `scripts/benchmark_escaneo.py` | `scripts/coexistencia.py` conserva 3 avisos PREEXISTENTES (2× RUF100, 1× SIM102): fuera del alcance de esta sesión |
| Estado del repo | 28 operaciones en el protocolo (C1..C28); fake con el mismo contrato; TUI con las 22 opciones | — |
| Benchmark contra `zc-automation-suite` | parte (a) sí; parte (b) no | falta `siemens_tia_scripting` |
| `escanear_tipos_usuario` | ~0,17 s | ANTES: 260 s por preguntar atributos no declarados |
