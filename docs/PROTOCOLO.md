# Protocolo del worker

Transporte: proceso con stdin/stdout, **una línea JSON por mensaje, UTF-8**.
stdout del worker: SOLO respuestas JSON y eventos de progreso (Fase 2,
ver "Eventos de progreso"). stderr: SOLO logs. Una petición a la vez
(el cliente serializa con un lock; la segunda concurrente recibe `ocupado`).

## Mensajes

Petición:

```json
{"id": 7, "op": "listar_bloques", "args": {"plc": "PLC_1"}}
```

Respuesta ok:

```json
{"id": 7, "ok": true, "data": {"bloques": [{"nombre": "OB1", "numero": 1, "lenguaje": "KOP"}]}}
```

Respuesta error:

```json
{"id": 7, "ok": false, "error": {"tipo": "no_conectado", "mensaje": "no hay portal conectado; usa 'conectar' primero"}}
```

Reglas:

- La entrada tolera un BOM UTF-8 inicial (U+FEFF) en cada línea: se quitan los U+FEFF iniciales antes de descodificar el JSON; una línea que tras quitarlo queda en blanco se ignora sin respuesta.
- `id`: entero positivo asignado por el cliente; la respuesta lo ecoa.
- `args`: objeto JSON; los argumentos requeridos por operación se listan abajo.
- Una respuesta por petición, en el mismo orden. El cliente aplica un tiempo
  máximo por operación (global o por operación) y, si vence, mata y relanza el
  worker devolviendo error `timeout`.
- Versión de protocolo: `1.0` (`demo_app/protocolo.py:VERSION` y
  `worker/Protocolo.cs:Protocolo.Version`).

## Esquema de errores

`error.tipo` (valores posibles):

| tipo | quién lo emite | significado |
|---|---|---|
| `mensaje_invalido` | worker | la línea no es JSON válido o no tiene la forma esperada |
| `operacion_desconocida` | worker | `op` no existe en el protocolo |
| `parametros_invalidos` | worker | falta un argumento requerido o tiene tipo/rango equivocado |
| `no_conectado` | worker | la operación necesita un portal conectado (`conectar`) |
| `proyecto_no_disponible` | worker | hay portal pero no hay proyecto accesible |
| `pid_no_encontrado` | worker | `conectar`: no existe proceso TIA con ese pid |
| `plc_no_encontrado` | worker | no existe el PLC indicado |
| `bloque_no_encontrado` | worker | no existe el bloque indicado en el PLC |
| `escritura_no_permitida` | worker | falta `--permitir-escritura` |
| `crear_proyecto_no_permitido` | worker | falta `--permitir-crear` |
| `transaccion_no_activa` | worker | no hay transacción abierta |
| `transaccion_ya_activa` | worker | ya hay una transacción abierta |
| `transaccion_no_confirmable` | worker | `CanCommit=false` al confirmar (rollback automático) |
| `fallo_silencioso` | worker | `cambiar_propiedad`: el valor reído no cambió |
| `resolvedor_no_disponible` | worker | modo `siemens`: API del paquete NuGet no determinable |
| `api_no_verificada` | worker | ruta de API Openness no verificada contra las referencias |
| `error_interno` | worker | excepción no esperada (detalle en stderr), incl. fallo de Openness al escribir (`SetAttribute`) o al iniciar la transacción, con rollback/liberación |
| `ocupado` | cliente | segunda petición mientras hay una en curso (excepto `cancelar`) |
| `cancelado` | worker | el lote detectó la bandera de `cancelar` entre elementos |
| `timeout` | cliente | venció el tiempo máximo; worker mataado y relanzado |
| `worker_muerto` | cliente | el worker murió (EOF inesperado o pipe roto) |
| `respuesta_invalida` | cliente | línea de respuesta no parseable o id desincronizado |

## Operaciones (41) — un ejemplo cada una

Las escrituras solo funcionan con `--permitir-escritura` (y `--permitir-crear`
para `crear_proyecto`). El worker falso acepta los mismos mensajes.

### 1. `ping` — sin args

Petición: `{"id": 1, "op": "ping", "args": {}}`
Respuesta: `{"id": 1, "ok": true, "data": {"version": "fake-0.1.0", "entorno": "python 3.13.5", "resolvedor": "falso (sin Openness)", "pid": 1234, "ruta_instalacion_tia": null}}`
El worker real añade `tia_detectada` (bool) y su `version` es `tia-worker-0.1.0`.

### 2. `portales` — sin args

Petición: `{"id": 2, "op": "portales", "args": {}}`
Respuesta: `{"id": 2, "ok": true, "data": {"procesos": [{"pid": 4321, "proyecto": "C:\\Proyectos\\PruebaCopiado\\PruebaCopiado.ap21", "modo": "WithUserInterface"}]}}`

### 3. `conectar` — args: `pid` (entero)

Petición: `{"id": 3, "op": "conectar", "args": {"pid": 4321}}`
Respuesta: `{"id": 3, "ok": true, "data": {"pid": 4321, "proyecto": "C:\\...\\PruebaCopiado.ap21", "modo": "WithUserInterface"}}`
Error: `pid_no_encontrado`. El worker real libera el portal anterior antes de
adjuntarse (revierte cualquier transacción viva y dispose del `TiaPortal`):
no filtra sesiones Openness.

### 4. `proyecto_info` — sin args (requiere conexión)

Petición: `{"id": 4, "op": "proyecto_info", "args": {}}`
Respuesta: `{"id": 4, "ok": true, "data": {"nombre": "PruebaCopiado", "ruta": "C:\\...\\PruebaCopiado.ap21"}}`
Error: `no_conectado`.

### 5. `listar_plcs` — sin args (requiere conexión)

Petición: `{"id": 5, "op": "listar_plcs", "args": {}}`
Respuesta: `{"id": 5, "ok": true, "data": {"plcs": [{"nombre": "PLC_1", "grupo": null, "ruta": []}, {"nombre": "PLC_2", "grupo": "GrupoPrueba", "ruta": ["GrupoPrueba"]}]}}`
Cada PLC lleva su posición en los grupos de dispositivos de hardware:
`grupo` es el grupo padre directo (`null` si no hay) y `ruta` los nombres
de los grupos desde la raíz hasta el grupo padre (lista vacía si no hay).
Ruta real del worker: `Project.Devices` (Core.cs:197) + `Project.DeviceGroups`
recursivo (Core.cs:196; Hardware.cs:69, 99-109). El nombre del grupo se lee
vía `GetAttribute("Name")` (Core.cs:89) porque el stub no lo declara: a
confirmar en Windows (NO_VERIFICADO.md). El worker REAL exige además proyecto
accesible: sin proyecto responde `proyecto_no_disponible` (no
`no_conectado`); el fake solo exige conexión (diferencia documentada a
propósito, no igualada).

### 6. `listar_bloques` — args: `plc` (cadena)

Petición: `{"id": 6, "op": "listar_bloques", "args": {"plc": "PLC_1"}}`
Respuesta: `{"id": 6, "ok": true, "data": {"bloques": [{"nombre": "OB1", "numero": 1, "lenguaje": "KOP"}, {"nombre": "FB1", "numero": 1, "lenguaje": "SCL"}]}}`
Errores: `plc_no_encontrado`. Ruta real del worker: `PlcSoftware.BlockGroup`
→ `Blocks` + recursión en `Groups` (verificada contra los stubs de referencia).
Los PLC se buscan en `Devices` + `DeviceGroups` recursivo (ver sección 5).

### 7. `listar_bibliotecas` — sin args (requiere conexión)

Petición: `{"id": 7, "op": "listar_bibliotecas", "args": {}}`
Respuesta: `{"id": 7, "ok": true, "data": {"bibliotecas": [{"nombre": "LibreriaGlobal", "tipo": "global"}, {"nombre": "PruebaCopiado", "tipo": "proyecto"}]}}`
El worker real mezcla las globales (`TiaPortal.GlobalLibraries`, `tipo:
"global"`) y la biblioteca del proyecto (`Project.ProjectLibrary`, `tipo:
"proyecto"`; su nombre sale de `GetAttribute("Name")` porque el stub no
declara `Name`: a confirmar en Windows). El worker REAL exige proyecto
accesible (sin él, `proyecto_no_disponible`); el fake solo exige conexión
(misma diferencia documentada que en `listar_plcs`).

### 8. `exportar_bloque` — args: `plc`, `bloque`, `carpeta`

Petición: `{"id": 8, "op": "exportar_bloque", "args": {"plc": "PLC_1", "bloque": "FB1", "carpeta": "C:\\Temp\\exports"}}`
Respuesta: `{"id": 8, "ok": true, "data": {"ruta": "C:\\Temp\\exports\\PLC_1_FB1.xml", "bytes": 210}}`
El worker real crea la carpeta si falta y exporta con
`PlcBlock.Export(FileInfo, ExportOptions.None)`; `bytes` es el tamaño del
fichero exportado. Errores: `plc_no_encontrado`, `bloque_no_encontrado`,
`parametros_invalidos` (`carpeta` vacía o destino ya existente: NO
sobrescribe en silencio). Es una operación de lectura/export que no muta el
proyecto: NO exige `--permitir-escritura` (decisión tomada).

### 9. `dormir` — args: `segundos` (número entre 0 y 3600)

Petición: `{"id": 9, "op": "dormir", "args": {"segundos": 0.05}}`
Respuesta: `{"id": 9, "ok": true, "data": {"durmio": 0.05}}`
No toca TIA. Sirve para probar el tiempo máximo del cliente. Fuera del
rango 0..3600: error `parametros_invalidos` (el cast a `int` de milisegundos
desbordaría con valores mayores).

### 10. `transaccion_iniciar` — args: `texto` (cadena) (requiere escritura + conexión)

Petición: `{"id": 10, "op": "transaccion_iniciar", "args": {"texto": "cambio de prueba"}}`
Respuesta: `{"id": 10, "ok": true, "data": {"texto": "cambio de prueba"}}`
Errores: `escritura_no_permitida`, `transaccion_ya_activa`, `no_conectado`,
`error_interno` (si `ExclusiveAccess.Transaction` lanza, el acceso exclusivo
se libera para no filtrar la sesión).

### 11. `cambiar_propiedad` — args: `plc`, `bloque`, `propiedad`, `valor` (requiere escritura + transacción activa)

Petición: `{"id": 11, "op": "cambiar_propiedad", "args": {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor": "FB1_nuevo"}}`
Respuesta: `{"id": 11, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor_anterior": "FB1", "valor": "FB1_nuevo"}}`
Las propiedades escribibles están en whitelist, alineadas con la referencia
zc-automation-suite: `Name` (cadena no vacía; se usa strippeada) y `Number`
(entero NO negativo, incluido 0; `PROPIEDADES_EDITABLES = {"Name", "Number"}`,
`backend/zc_suite/tia_ops/bloques.py:58`; negativos rechazados por
`validar_numero`, `bloques.py:201-234`, regla en `:221`). Cualquier otra
propiedad (p. ej. las offline `Title`, `Comment`, `Author`, `Version`, ruta
del simulador SD en `simatic/sd/propiedades.py:46`) responde
`parametros_invalidos`. La validación del valor va ANTES de tocar TIA.
El worker real escribe con `IEngineeringObject.SetAttribute` (tipo NATIVO:
string/int) y RELEE con `GetAttribute` (las propiedades CLR de `PlcBlock`
son get-only): si el valor releído no cambió responde `fallo_silencioso`
(comparación tolerante normalizada a string, como zc:
`str(actual).strip() != str(valor).strip()`, `bloques.py:308`); si la
escritura lanza, libera la transacción con rollback y responde
`error_interno` con el mensaje real. Errores: `escritura_no_permitida`,
`transaccion_no_activa`, `parametros_invalidos`, `plc_no_encontrado`,
`bloque_no_encontrado`, `fallo_silencioso`, `error_interno`.

### 12. `transaccion_confirmar` — sin args (requiere escritura + transacción activa)

Petición: `{"id": 12, "op": "transaccion_confirmar", "args": {}}`
Respuesta: `{"id": 12, "ok": true, "data": {"confirmada": true, "texto": "cambio de prueba"}}`
El worker real llama `CommitOnDispose()` y libera `ExclusiveAccess`. Si
`CanCommit=false`: error `transaccion_no_confirmable` con rollback.

### 13. `transaccion_revertir` — sin args (requiere escritura)

Petición: `{"id": 13, "op": "transaccion_revertir", "args": {}}`
Respuesta: `{"id": 13, "ok": true, "data": {"revertida": true, "texto": "cambio de prueba"}}`
Rollback = liberar la transacción SIN `CommitOnDispose()`. Sin transacción
activa: error `transaccion_no_activa` (caso cubierto por C13).

### 14. `crear_proyecto` — args: `carpeta`, `nombre` (requiere escritura + `--permitir-crear`)

Petición: `{"id": 14, "op": "crear_proyecto", "args": {"carpeta": "C:\\Proyectos\\Pruebas", "nombre": "ProyectoContrato"}}`
Respuesta: `{"id": 14, "ok": true, "data": {"nombre": "ProyectoContrato", "ruta": "C:\\Proyectos\\Pruebas\\ProyectoContrato"}}`
Solo crea dentro de la carpeta indicada. Errores: `escritura_no_permitida`,
`crear_proyecto_no_permitido`, `parametros_invalidos` (`carpeta` vacía,
nombre con separadores, fuera de la carpeta, o transacción activa:
crear/abrir/cerrar proyectos dentro de una transacción está prohibido por
las referencias, SKILL.md:236-239).

### 15. `listar_atributos` — args: `plc`, `bloque` (requiere conexión)

Petición: `{"id": 15, "op": "listar_atributos", "args": {"plc": "PLC_1", "bloque": "FB1"}}`
Respuesta: `{"id": 15, "ok": true, "data": {"atributos": [{"nombre": "Name", "acceso": "lectura_y_escritura"}, {"nombre": "Title", "acceso": "solo_lectura"}]}}`
Errores: `plc_no_encontrado`, `bloque_no_encontrado`. Ruta real del worker:
`IEngineeringObject.GetAttributeInfos()` (Core.cs:91) →
`EngineeringAttributeInfo.Name` (Core.cs:31) + `.AccessMode` (Core.cs:32).
El string `acceso` es un mapeo PROPIO del demo del enum del stub
`EngineeringAttributeAccessMode` (None=0, Read=1, Write=2, ReadWrite=3,
Core.cs:22-27): `ninguno`, `solo_lectura`, `solo_escritura`,
`lectura_y_escritura`; un valor fuera de esos cuatro se informa como
número. El fake devuelve nombres estilo Openness (Name, Number, Title,
Comment, Author, Version) con sus modos de acceso. Los nombres de atributo
REALES se verán en Windows (NO_VERIFICADO.md); el ejemplo muestra la forma
esperada.

### 16. `escanear_bloques` — args: `plc` (cadena) (requiere conexión)

Petición: `{"id": 16, "op": "escanear_bloques", "args": {"plc": "PLC_1"}}`
Respuesta: `{"id": 16, "ok": true, "data": {"bloques": [{"nombre": "OB1", "numero": 1, "tipo": "OB", "ruta": "", "extended": {"title": "OB1", "author": "Demo", "version": "1.0", "programming_language": "KOP", "memory_layout": "Standard"}}], "duracion_ms": 12.5}}`
Replica la semántica de `zc-automation-suite` (`backend/zc_suite/tia_ops/bloques.py:92`, DTO `:384-390`): cada bloque lleva `nombre`, `numero` (`null` para UDT), `tipo` (`DB`/`FB`/`OB`/`FC`/`UDT`/`OTHER`), `ruta` (jerarquía de grupos con `/`, vacía en la raíz del PLC) y `extended` con `title`, `author`, `version`, `programming_language` y `memory_layout` (lo que TIA no expone queda a `null`; el literal `"no value"` se normaliza a `null`). `numero` se lee de la propiedad CLR `PlcBlock.Number` (verificada 173/173 idéntica a `GetAttribute("Number")` contra TIA V21 real; un `0` leído es válido y no cae al prefijo del nombre, que solo se usa si la propiedad lanza). `extended` se lee con `GetAttributeInfos()` cacheada por tipo concreto (una por tipo runtime, no por bloque: en el PLC de prueba hay 5 tipos — FC, OB, GlobalDB, InstanceDB, FB — y la sonda contra TIA V21 real dio valores idénticos 865/865 con y sin cache) y solo se llama a `GetAttribute` para los nombres declarados (`HeaderName`→`title`, `HeaderAuthor`→`author`, `HeaderVersion`→`version`, `MemoryLayout`→`memory_layout`): las no declaradas quedan a `null` sin excepción, y las cinco claves siempre están presentes. `duracion_ms` es el tiempo total del escaneo medido con `Stopwatch` en el worker (clave fijada aquí: no `tiempo_ms`). Errores: `no_conectado`, `plc_no_encontrado`, `parametros_invalidos`, `resolvedor_no_disponible`. Diferencia documentada de la suite: en Openness V21 `PlcBlock` no declara `ISMultiInstanceCapable` ni `SecondaryType` (verificado en la API real por reflexión; `SecondaryType` solo existe en el tipo concreto `OB`), así que el tipo se deduce primero del tipo runtime (`FB`/`FC`/`OB`/`DataBlock`), con `GetAttributeInfos` como reserva, y luego por lenguaje/nombre, como en la suite.

### 17. `vci_listar_workspaces` — sin args (requiere conexión)

Petición: `{"id": 17, "op": "vci_listar_workspaces", "args": {}}`
Respuesta: `{"id": 17, "ok": true, "data": {"workspaces": [{"nombre": "Workspace_1", "root": "Z:\\Compartida VM\\", "idioma": "en-US", "ruta_biblioteca_global": null, "objetos_mapeados": 1}]}}`
El servicio VCI se obtiene del PROYECTO (no del portal: `portal.GetService<VersionControlInterface>()` devuelve NULL, verificado por sonda contra V21 real) vía `IEngineeringServiceProvider.GetService<VersionControlInterface>()`; se recorre `WorkspaceGroup.Workspaces` + los grupos de usuario. Errores: `no_conectado`, `proyecto_no_disponible`, `api_no_verificada` (sin servicio VCI). `root` es `Workspace.RootPath` (DirectoryInfo), `idioma` es `WorkspaceLanguage` (CultureInfo), `ruta_biblioteca_global` es `GlobalLibraryPath` (FileInfo, puede ser `null`) y `objetos_mapeados` es `MappedObjects.Count`.

### 18. `vci_formatos` — args: `plc`, `bloque` (requiere conexión)

Petición: `{"id": 18, "op": "vci_formatos", "args": {"plc": "PLC_1", "bloque": "FB1"}}`
Respuesta: `{"id": 18, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "formatos": ["SimaticML", "SimaticSD"]}}`
Usa `Workspace.GetSupportedFileFormats(IEngineeringObject)` sobre el primer workspace del proyecto (la firma exige una instancia de `Workspace`). Errores: `no_conectado`, `plc_no_encontrado`, `bloque_no_encontrado`, `api_no_verificada` (sin workspaces).

### 19. `listar_copias_maestras` — args: `biblioteca` (requiere conexión)

Petición: `{"id": 19, "op": "listar_copias_maestras", "args": {"biblioteca": "proyecto"}}`
Respuesta: `{"id": 19, "ok": true, "data": {"biblioteca": "proyecto", "copias_maestras": [{"nombre": "SCADA_PROF", "autor": "Demo", "carpeta": "SCADA", "tipo": "Siemens.Engineering.HW.DeviceImpl", "contenido": [{"nombre": "SCADA_PROF", "tipo": "Siemens.Engineering.HW.DeviceImpl"}]}]}}`
`biblioteca` es `"proyecto"` (biblioteca del proyecto abierto: `Project.ProjectLibrary.MasterCopyFolder`) o `"global:<ruta>"` con `.al21` (extraída: `GlobalLibraries.Open(FileInfo, OpenMode.ReadOnly)`, `Base.xml:80107`) o `.zal21` (comprimida/archivada: `GlobalLibraryComposition.Retrieve(FileInfo, DirectoryInfo, OpenMode)`, `Base.xml:80122`, que extrae a una carpeta temporal `%TEMP%\tia-worker-demo\bibliotecas\<guid>` y la borra al cerrar); en ambos casos la global se cierra al terminar, salvo que TIA ya la tenga abierta: antes de `Open(FileInfo)` se consulta `GetGlobalLibraryInfos()` (`Base.xml:80094`) y, si hay una entrada con `IsOpen` (`Base.xml:80279`) y `Path` (`Base.xml:80303`, `FileInfo.FullName` normalizada, insensible a mayúsculas) igual a la pedida, se usa `Open(GlobalLibraryInfo)` (`Base.xml:80100`) → `GlobalLibrary` solo para lectura (`MasterCopyFolder`/`Name`/`Path`) y **no se cierra** (no tiene `Close()`; cerrarla sería cerrar una biblioteca que TIA tenía abierta). Solo se cierra lo que el worker abre (`.al21` no abierta y `Retrieve`/`.zal21`). El prefijo `global:` selecciona "global"; la extensión decide si es archivo comprimido. Recorre `MasterCopyFolder.MasterCopies` + `.Folders` recursivo; `carpeta` es la ruta de subcarpetas con `/` (vacía en la raíz). Cada copia lleva `tipo` y `contenido` de `MasterCopy.ContentDescriptions` (`MasterCopyContentDescription`: `ContentName` (`string`) y `ContentType` (`System.Type`, `Base.xml:81506, 81882, 81888`): `contenido` es la lista de `{nombre: ContentName, tipo: ContentType.FullName}` y `tipo` el de la primera descripción). Verificado contra TIA V21 real: `SCADA_PROF` tiene `ContentDescriptions.Count = 1` con `ContentType = Siemens.Engineering.HW.DeviceImpl` — es un **dispositivo**, no un bloque. Errores: `no_conectado`, `proyecto_no_disponible`, `parametros_invalidos` (biblioteca desconocida o fichero inexistente), `error_interno` (fallo al abrir la global, con el literal de TIA).

### 20. `abrir_biblioteca` — args: `ruta` (requiere conexión)

Petición: `{"id": 20, "op": "abrir_biblioteca", "args": {"ruta": "C:\\Librerias\\Global.al21"}}`
Respuesta: `{"id": 20, "ok": true, "data": {"nombre": "Global", "ruta": "C:\\Librerias\\Global.al21", "copias_maestras": 1}}`
Abre una global en solo lectura y la cierra al terminar (`UserGlobalLibrary.Close()`, `Base.xml:81193`) solo si el worker la ha abierto: `.al21` extraída con `GlobalLibraries.Open(FileInfo, OpenMode.ReadOnly)` (`Base.xml:80107`); `.zal21` comprimida/archivada (`LibraryArchivationMode.Compressed`, `Base.xml:80443`; ver `UserGlobalLibrary.Archive`, `Base.xml:81178`) con `GlobalLibraryComposition.Retrieve(FileInfo, DirectoryInfo, OpenMode)` (`Base.xml:80122`), que extrae la biblioteca a una carpeta temporal `%TEMP%\tia-worker-demo\bibliotecas\<guid>` (única por operación) y se borra al cerrar. Si TIA ya tiene la `.al21` abierta, `Open(FileInfo)` fallaría con `Cannot change the open mode of an already open global library.`: se detecta con `GetGlobalLibraryInfos()` (`Base.xml:80094`) + `IsOpen`/`Path` (`Base.xml:80279`/`80303`) y se usa `Open(GlobalLibraryInfo)` (`Base.xml:80100`) → `GlobalLibrary` solo para lectura (`Name`, `MasterCopyFolder`), **sin reabrir ni cerrar**. `ruta` es la del ARCHIVO recibido (`.al21` o `.zal21`), no la carpeta extraída. Solo lectura: no muta nada. Errores: `no_conectado`, `parametros_invalidos` (ruta vacía, fichero inexistente u otra extensión), `error_interno` (fallo al abrir/recuperar, con el literal de TIA).

### 21. `vci_asignar` — args: `plc`, `bloque`, `workspace`, `nombre_fichero`, `formato`; opcionales `tipo_objeto`, `carpeta_relativa`, `modo` (requiere escritura)

Petición: `{"id": 21, "op": "vci_asignar", "args": {"plc": "PLC_1", "bloque": "FB1", "workspace": "Workspace_1", "nombre_fichero": "FB1", "formato": "SimaticML"}}`
Respuesta: `{"id": 21, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "tipo_objeto": "bloque", "workspace": "Workspace_1", "archivo": "FB1", "carpeta_relativa": "Bloques de programa", "api": "export", "estado": "Equal"}}`
`tipo_objeto` es `"bloque"` (por defecto), `"tabla"` o `"udt"`; `bloque` es el nombre del objeto según ese tipo. El `DirectoryInfo` pasado a la API es **siempre el `RootPath` exacto del workspace** (verificado contra TIA V21 real el 2027-01-01: `RootPath` sin barra final, `RootPath` + subcarpeta, barras delanteras, el `DirectoryPath` del propio mapeo y la ruta sin separador dan `Relative Directory Path is Invalid`; un `DirectoryInfo` relativo da `The argument 'relativeWorkspaceDirectoryPath' cannot be a relative path.`). `carpeta_relativa` de la petición se valida (relativa, sin `..`) pero **no se pasa a la API ni influye**: la subcarpeta la decide el propio workspace según el tipo de objeto (bloque → `Bloques de programa`, tabla → `Variables PLC\<grupo>`, UDT → `Tipos de datos PLC\<grupo>`; un export nuevo puede quedar en la raíz, `""`). La `carpeta_relativa` de la respuesta es **informativa**: la subcarpeta real leída del mapeo, nunca la pedida. La API se elige por el estado previo del objeto **en ese workspace** (verificado contra `Workspace.MappedObjects`):

| Estado previo | `api` devuelta | Qué hace el worker |
|---|---|---|
| no mapeado | `export` | `ExportObject` con el `RootPath` exacto (crea ficheros + mapeo) |
| mapeado `Equal` | `connect` | devuelve el mapeo **sin llamar a `ConnectObject`** (ya está conectado; con el `RootPath` exacto daría `Missing Mandatory files.` si los ficheros están en una subcarpeta) |
| mapeado `Unequal` | `synchronize` | `Synchronize` con el `modo` pedido o `workspace_a_proyecto` por defecto; el estado pasa a `Equal` |
| mapeado `WorkspaceFileMissing` | `export` | `ExportObject` de nuevo con el `RootPath` exacto |

Si está mapeado en **otro** workspace, `parametros_invalidos` con `Files are already mapped.`. La respuesta devuelve la `api` elegida (`export`/`connect`/`synchronize`) y el `estado` final (`MappedObject.Status.CompareState`: `Equal`/`Unequal`/`WorkspaceFileMissing`/`Unknown`). `RootPath` null/vacío o inexistente en disco (p. ej. UNC no montado) da `parametros_invalidos`; el formato se valida antes contra `GetSupportedFileFormats`.

Traducción de errores literales de TIA (se recorre la cadena de `InnerException`):

| Literal de TIA | Tipo del protocolo |
|---|---|
| `Missing Mandatory files.` en `export` | `parametros_invalidos` — workspace mal preparado: faltan los ficheros obligatorios (`.vci/workspace.vci.config` + ficheros exportados) |
| `Missing Mandatory files.` en `connect` | `parametros_invalidos` — el objeto no estaba mapeado: sus ficheros no existen todavía; hay que exportar, no conectar |
| `Relative Directory Path is Invalid` / `cannot be a relative path` | `parametros_invalidos` |
| `Files are already mapped.` | `parametros_invalidos` — el objeto ya está asignado |
| `Export cannot be called on a object that has a compare status of equal.` | `parametros_invalidos` |
| cualquier otro | `error_interno` con el mensaje literal |

Errores: `escritura_no_permitida`, `no_conectado`, `plc_no_encontrado`, `bloque_no_encontrado`, `parametros_invalidos` (workspace inexistente, `RootPath` vacío o inaccesible, formato no soportado, `tipo_objeto` desconocido, `carpeta_relativa` absoluta o con `..`, cadenas vacías o los literales anteriores).

### 22. `vci_sincronizar` — args: `plc`, `bloque`, `modo`; opcional `tipo_objeto` (requiere escritura)

Petición: `{"id": 22, "op": "vci_sincronizar", "args": {"plc": "PLC_1", "bloque": "FB1", "modo": "proyecto_a_workspace"}}`
Respuesta: `{"id": 22, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "tipo_objeto": "bloque", "modo": "proyecto_a_workspace", "estado": "Equal"}}`
`modo` es `"proyecto_a_workspace"` (`SynchronizationMode.ProjectToWorkspace`) o `"workspace_a_proyecto"` (`WorkspaceToProject`). Acepta bloques, tablas de tags y UDT (`tipo_objeto`, por defecto `"bloque"`). Busca el `MappedObject` en todos los workspaces por nombre + tipo + **nombre** del `PlcSoftware` padre (la cadena `Parent` sí llega al `PlcSoftware`, pero ni `EngineeringObject == objetivo` ni `PlcSoftwareDe(candidato) == software` valen por referencia: TIA devuelve proxies distintos para el mismo objeto; un homónimo en otro PLC no se confunde con el del PLC pedido) y llama `MappedObject.Synchronize(modo)`; devuelve el estado tras sincronizar (`GetStatus().CompareState`). Si ya está en `Equal`, no llama a `Synchronize` (TIA lo rechaza) y devuelve `Equal`. Si no hay mapeo, el mensaje sugiere ejecutar antes `vci_asignar`. Errores: `escritura_no_permitida`, `no_conectado`, `plc_no_encontrado`, `bloque_no_encontrado` (objeto no asignado a ningún workspace), `parametros_invalidos`.

### 23. `vci_desasignar` — args: `plc`, `bloque`; opcional `tipo_objeto` (requiere escritura)

Petición: `{"id": 23, "op": "vci_desasignar", "args": {"plc": "PLC_1", "bloque": "FB1"}}`
Respuesta: `{"id": 23, "ok": true, "data": {"plc": "PLC_1", "bloque": "FB1", "tipo_objeto": "bloque", "workspace": "Workspace_1", "desasignado": true}}`
Acepta bloques, tablas de tags y UDT (`tipo_objeto`, por defecto `"bloque"`). Busca el `MappedObject` en todos los workspaces (misma búsqueda que `vci_sincronizar`) y llama `MappedObject.Delete()`. Si no hay mapeo, el mensaje sugiere ejecutar antes `vci_asignar`. Errores: `escritura_no_permitida`, `no_conectado`, `plc_no_encontrado`, `bloque_no_encontrado` (objeto no asignado a ningún workspace), `parametros_invalidos`.

### 24. `insertar_copia_maestra` — args: `biblioteca`, `copia`, `modo`, opcionales `plc`, `grupo`, `destino`, `nombre` (requiere escritura)

Petición: `{"id": 24, "op": "insertar_copia_maestra", "args": {"plc": "PLC_1", "biblioteca": "proyecto", "copia": "FB_PLANTILLA", "grupo": "", "modo": "rename"}}`
Respuesta: `{"id": 24, "ok": true, "data": {"plc": "PLC_1", "destino": "bloque", "nombre": "FB_PLANTILLA", "numero": 4, "grupo": ""}}`
`biblioteca` como en `listar_copias_maestras` (`"proyecto"` o `"global:<ruta .al21 o .zal21>"`, cerrada al terminar; `.zal21` vía `Retrieve` a carpeta temporal, `Base.xml:80122`). `modo` es `"throw_if_exists"`, `"rename"` o `"replace"` (`MasterCopyMode`, `Base.xml:82159`: `ThrowIfExists`/`Rename`/`Replace`). `destino` (ausente = `"bloque"`) elige la composición destino:

| destino | composición (`CreateFrom(MasterCopy, MasterCopyMode)`, salvo HW) | raíz / `grupo` |
|---|---|---|
| `bloque` | `PlcBlockComposition` (`Step7.xml:4911`) | `BlockGroup.Blocks`, o `BlockGroup.Groups.Find(grupo).Blocks` (`bloque_no_encontrado` si no existe) |
| `udt` | `PlcTypeComposition` (`Step7.xml:19103`) | `TypeGroup.Types`, o `TypeGroup.Groups.Find(grupo).Types` |
| `tabla_tags` | `PlcTagTableComposition` (`Step7.xml:13864`) | `TagTableGroup.TagTables`, o `TagTableGroup.Groups.Find(grupo).TagTables` |
| `tag` | `PlcTagComposition` (`Step7.xml:13522`) | `grupo` = tabla de tags: `TagTables.Find(grupo).Tags` |
| `constante` | `PlcUserConstantComposition` (`Step7.xml:14431`) | `grupo` = tabla de tags: `TagTables.Find(grupo).UserConstants` |
| `documento` | `PlcDocumentComposition` (`Step7.xml:8226`) | `TypeGroup.Documents`, o `TypeGroup.Groups.Find(grupo).Documents` |
| `fuente_externa` | `PlcExternalSourceComposition` (`Step7.xml:9247`) | `ExternalSourceGroup.ExternalSources`, o `.Groups.Find(grupo).ExternalSources` |
| `dispositivo` | `DeviceComposition.CreateFrom(MasterCopy)` (`Base.xml:33374`, **sin** `MasterCopyMode`) | `proyecto.Devices`; `plc` no se exige |
| `item_dispositivo` | `DeviceItemComposition.CreateFrom(MasterCopy)` (`Base.xml:33896`, sin modo) | `grupo` = dispositivo destino: `Device.DeviceItems` |
| `grupo_dispositivos` | `DeviceUserGroupComposition.CreateFrom(MasterCopy)` (`Base.xml:34095`, sin modo) | `proyecto.DeviceGroups` |
| `subred` | `SubnetComposition.CreateFrom(MasterCopy)` (`Base.xml:67041`, sin modo) | `proyecto.Subnets` |

**Validación de tipo antes de `CreateFrom`**: se lee `MasterCopy.ContentDescriptions` (`ContentType`, `System.Type`) y si no encaja con el destino, responde `parametros_invalidos` con el tipo real de la copia y lo que acepta el destino. Sin esto, `PlcBlockComposition.CreateFrom` sobre `SCADA_PROF` (`Siemens.Engineering.HW.DeviceImpl`, un dispositivo) fallaba con el error crudo de Openness: `Copying from the library failed. The copy cannot be created in the target location.` Si el texto de la copia no encaja en el destino, la excepción de Openness se propaga como `error_interno` honesto. No exige transacción activa (decisión tomada). Errores: `escritura_no_permitida`, `no_conectado`, `plc_no_encontrado`, `bloque_no_encontrado` (subgrupo de bloques inexistente), `parametros_invalidos` (copia inexistente, modo/destino desconocido, `plc` ausente en destino de PLC, tipo de copia incompatible con el destino, `nombre` duplicado o vacío, o `replace` en destino HW).

**`nombre` (opcional)**: ninguna sobrecarga de `CreateFrom` admite un nombre (`Base.xml:33374`, `Step7.xml:4911`): el objeto creado hereda el nombre de la copia maestra. Si `nombre` viene, tras el `CreateFrom` el worker renombra el objeto creado con `SetAttribute("Name", nombre)` sobre su `IEngineeringObject` (`Base.xml:78594`, mismo mecanismo que `cambiar_propiedad`), en cualquier destino (PLC o HW: `Device`/`DeviceItem`/`DeviceUserGroup`/`Subnet` son `IEngineeringObject`), y la respuesta devuelve el **nuevo** nombre en la clave `nombre`. Si el nombre ya existe en el destino, el renombrado se rechaza con `parametros_invalidos` tipado y claro (en HW se pre-chequea antes del `CreateFrom` para no dejar una inserción huérfana; en PLC, el fallo de `SetAttribute` se traduce igual y el objeto insertado queda con su nombre inicial).

**`modo` en destinos de hardware**: `DeviceComposition`/`DeviceItemComposition`/`DeviceUserGroupComposition`/`SubnetComposition` solo tienen `CreateFrom(MasterCopy)` (`Base.xml:33374`, `:33896`, `:34095`, `:67041`), sin sobrecarga con `MasterCopyMode`. Por tanto: `throw_if_exists` y `rename` se aceptan — `rename` equivale a insertar con `CreateFrom(MasterCopy)` y, si viene `nombre`, renombrar tras insertar; sin `nombre`, se acepta el nombre automático de TIA ante un conflicto (observado `SCADA_PROF_1`) — y `replace` se rechaza con `parametros_invalidos` (no hay equivalente seguro). En destinos de PLC, `rename`/`replace` siguen siendo el `MasterCopyMode` real de `CreateFrom(MasterCopy, MasterCopyMode)`.

### 25. `vci_listar_mapeos` — args: `workspace` (requiere conexión)

Petición: `{"id": 25, "op": "vci_listar_mapeos", "args": {"workspace": "Workspace_1"}}`
Respuesta: `{"id": 25, "ok": true, "data": {"workspace": "Workspace_1", "mapeos": [{"nombre_fichero": "FB1", "formato": "SimaticML", "directorio": "Z:\\Compartida VM\\", "estado": "Equal", "objeto": "FB1"}]}}`
Lee `Workspace.MappedObjects` sin llamar a `ConnectObject`: permite verificar asignaciones hechas en la UI de TIA. Cada mapeo lleva `nombre_fichero` (`MappedObject.FileNameWithoutExtension`), `formato` (`FileFormat`), `directorio` (`DirectoryPath.FullName`), `estado` (`Status.CompareState`) y `objeto` (nombre del objeto de ingeniería vía `GetAttribute("Name")`, o `null` si no se puede). Errores: `no_conectado`, `proyecto_no_disponible`, `parametros_invalidos` (workspace inexistente).

### 26. `escanear_tablas_tags` — args: `plc` (cadena) (requiere conexión)

Petición: `{"id": 26, "op": "escanear_tablas_tags", "args": {"plc": "PLC_1"}}`
Respuesta: `{"id": 26, "ok": true, "data": {"tablas": [{"nombre": "Variables", "ruta": ""}, {"nombre": "Salidas", "ruta": "Procesos"}], "duracion_ms": 12.5}}`
Replica la semántica de `zc-automation-suite` (`backend/zc_suite/tia_ops/tablas.py:16-36`): cada tabla lleva exactamente `nombre` y `ruta` (jerarquía de grupos de tablas con `/`, vacía en la raíz del PLC; una tabla sin nombre legible se salta). `duracion_ms` es el tiempo solo del bucle de escaneo medido con `Stopwatch` (misma clave que `escanear_bloques`; la suite lo mide con `time.perf_counter()`). Errores: `no_conectado`, `plc_no_encontrado`, `parametros_invalidos`, `resolvedor_no_disponible`.

### 27. `escanear_tipos_usuario` — args: `plc` (cadena) (requiere conexión)

Petición: `{"id": 27, "op": "escanear_tipos_usuario", "args": {"plc": "PLC_1"}}`
Respuesta: `{"id": 27, "ok": true, "data": {"tipos": [{"nombre": "TipoMotor", "numero": null, "tipo": "UDT", "ruta": "", "extended": {"title": null, "author": null, "version": null, "programming_language": null, "memory_layout": null}}], "duracion_ms": 12.5}}`
Replica la semántica de `zc-automation-suite` (`backend/zc_suite/tia_ops/bloques.py:164-195`, DTO `_dto` `:373-390`): cada tipo lleva `nombre`, `numero` (`null`: un UDT no tiene número), `tipo` (`"UDT"`), `ruta` (jerarquía de grupos, vacía en la raíz) y `extended` con `title`, `author`, `version`, `programming_language` y `memory_layout` (lo que TIA no expone queda a `null`; el literal `"no value"` se normaliza a `null`). Los tipos de `TypeGroup.Types` son `PlcStruct` (no `PlcUserDataType`) y NO soportan `Title`/`Author`/`Version`/`MemoryLayout`: `extended` se lee con `GetAttributeInfos()` cacheada por tipo concreto (un solo tipo, `PlcStruct`) y solo `HeaderName`/`HeaderAuthor`/`HeaderVersion`/`MemoryLayout` declarados se leen con `GetAttribute`; las demás claves quedan a `null` sin excepción, y las cinco siempre están presentes. `duracion_ms` es el tiempo solo del bucle de escaneo medido con `Stopwatch` (misma clave que `escanear_bloques`; la suite lo mide con `time.perf_counter()`). Errores: `no_conectado`, `plc_no_encontrado`, `parametros_invalidos`, `resolvedor_no_disponible`.

### 28. `listar_dispositivos` — sin args (requiere conexión)

Petición: `{"id": 28, "op": "listar_dispositivos", "args": {}}`
Respuesta: `{"id": 28, "ok": true, "data": {"dispositivos": [{"nombre": "SCADA_PROF", "tipo": "Siemens.Engineering.HW.DeviceImpl", "numero_items": 3}]}}`
Recorre `Project.Devices` (Core.cs:197) — solo los dispositivos de
`Project.Devices`; los de `DeviceGroups` no se recorren aquí. Cada
dispositivo lleva `nombre` (propiedad CLR `Device.Name`, sin
`GetAttribute("Name")`: preguntar un atributo no declarado cuesta
~0,56 s por excepción en V21), `tipo` (nombre completo del tipo CLR,
`GetType().FullName`) y `numero_items` (recuento de `DeviceItems`
directos, Hardware.cs:116). Errores: `no_conectado`,
`proyecto_no_disponible`, `resolvedor_no_disponible`. Pendiente de
verificar en vivo contra TIA (NO_VERIFICADO.md): no se ha ejecutado
contra un TIA real en esta sesión y no se inventan literales.

## Casos de contrato (C1..C28)

Los reutilizan `python/tests/test_contrato.py` (automático contra el worker
falso) y las pruebas manuales de Windows (`docs/PRUEBAS_WINDOWS.md`, punto 10
y checklist general). Preconditions: "conectado" = enviar antes `conectar`
con un pid válido; "transaccion" = además `transaccion_iniciar`.

| # | op | args | precondition | respuesta esperada |
|---|---|---|---|---|
| C1 | `ping` | `{}` | — | ok; claves `version`, `entorno`, `resolvedor`, `pid`, `ruta_instalacion_tia` |
| C2 | `portales` | `{}` | — | ok; clave `procesos` (lista con `pid`, `proyecto`, `modo`) |
| C3 | `conectar` | `{"pid": 4321}` | — | ok; claves `pid`, `proyecto`, `modo` |
| C4 | `proyecto_info` | `{}` | conectado | ok; claves `nombre`, `ruta` |
| C5 | `listar_plcs` | `{}` | conectado | ok; clave `plcs`; cada PLC con `nombre`, `grupo` y `ruta` |
| C6 | `listar_bloques` | `{"plc": "PLC_1"}` | conectado | ok; clave `bloques` |
| C7 | `listar_bibliotecas` | `{}` | conectado | ok; clave `bibliotecas` (objetos con `nombre` y `tipo` global/proyecto) |
| C8 | `exportar_bloque` | `{"plc": "PLC_1", "bloque": "FB1", "carpeta": <tmp>}` | conectado | ok; claves `ruta`, `bytes`; fichero existe |
| C9 | `dormir` | `{"segundos": 0.05}` | — | ok; clave `durmio` |
| C10 | `transaccion_iniciar` | `{"texto": "contrato"}` | conectado | ok; clave `texto` |
| C11 | `cambiar_propiedad` | `{"plc": "PLC_1", "bloque": "FB1", "propiedad": "Name", "valor": "FB1_nuevo"}` | transaccion | ok; claves `plc`, `bloque`, `propiedad`, `valor_anterior`, `valor` (Name/Number verificadas en zc; comportamiento real **a confirmar en Windows**) |
| C12 | `transaccion_confirmar` | `{}` | transaccion | ok; claves `confirmada`, `texto` |
| C13 | `transaccion_revertir` | `{}` | sin transacción | error `transaccion_no_activa` |
| C14 | `crear_proyecto` | `{"carpeta": <tmp>, "nombre": "ProyectoContrato"}` | — | ok; claves `nombre`, `ruta`; carpeta creada |
| C15 | `listar_atributos` | `{"plc": "PLC_1", "bloque": "FB1"}` | conectado | ok; clave `atributos`; cada atributo con `nombre` y `acceso` |
| C16 | `escanear_bloques` | `{"plc": "PLC_1"}` | conectado | ok; claves `bloques` y `duracion_ms`; cada bloque con `nombre`, `numero`, `tipo`, `ruta` y `extended` (cinco claves) |
| C17 | `vci_listar_workspaces` | `{}` | conectado | ok; clave `workspaces`; cada workspace con `nombre`, `root`, `idioma`, `ruta_biblioteca_global` y `objetos_mapeados` |
| C18 | `vci_formatos` | `{"plc": "PLC_1", "bloque": "FB1"}` | conectado | ok; claves `plc`, `bloque`, `formatos` |
| C19 | `listar_copias_maestras` | `{"biblioteca": "proyecto"}` | conectado | ok; claves `biblioteca`, `copias_maestras`; cada copia con `nombre`, `autor`, `carpeta`, `tipo`, `contenido` (`SCADA_PROF.tipo = "Siemens.Engineering.HW.DeviceImpl"`) |
| C20 | `abrir_biblioteca` | `{"ruta": "C:\\Librerias\\Global.al21"}` (también `.zal21`, vía `Retrieve`) | conectado | ok; claves `nombre`, `ruta`, `copias_maestras`; `ruta` es la del archivo |
| C21 | `vci_asignar` | `{"plc": "PLC_1", "bloque": "FB1", "workspace": "Workspace_1", "nombre_fichero": "FB1", "formato": "SimaticML"}` (`carpeta_relativa`/`tipo_objeto` opcionales) | conectado | ok; claves `workspace`, `archivo`, `carpeta_relativa`, `api` (`export` si no estaba mapeado), `estado` |
| C22 | `vci_sincronizar` | `{"plc": "PLC_1", "bloque": "FB1", "modo": "proyecto_a_workspace"}` (`tipo_objeto` opcional) | asignado | ok; claves `plc`, `bloque`, `tipo_objeto`, `modo`, `estado` |
| C23 | `vci_desasignar` | `{"plc": "PLC_1", "bloque": "FB1"}` (`tipo_objeto` opcional) | asignado | ok; claves `plc`, `bloque`, `tipo_objeto`, `workspace`, `desasignado` |
| C24 | `insertar_copia_maestra` | `{"plc": "PLC_1", "biblioteca": "proyecto", "copia": "FB_PLANTILLA", "grupo": "", "modo": "rename"}` | conectado | ok; claves `plc`, `destino`, `nombre`, `numero`, `grupo`; el bloque creado aparece en `listar_bloques` (`SCADA_PROF` es un dispositivo: con `destino: "dispositivo"` y `modo: "rename"` + `nombre` opcional inserta en `proyecto.Devices` renombrándolo; en `bloque` da `parametros_invalidos`) |
| C25 | `vci_listar_mapeos` | `{"workspace": "Workspace_1"}` | conectado | ok; claves `workspace`, `mapeos`; cada mapeo con `nombre_fichero`, `formato`, `directorio`, `estado` y `objeto` |
| C26 | `escanear_tablas_tags` | `{"plc": "PLC_1"}` | conectado | ok; claves `tablas` y `duracion_ms`; cada tabla con `nombre` y `ruta` |
| C27 | `escanear_tipos_usuario` | `{"plc": "PLC_1"}` | conectado | ok; claves `tipos` y `duracion_ms`; cada tipo con `nombre`, `numero` (`null`), `tipo` (`"UDT"`), `ruta` y `extended` (cinco claves) |
| C28 | `listar_dispositivos` | `{}` | conectado | ok; clave `dispositivos`; cada dispositivo con `nombre`, `tipo` (nombre completo del tipo CLR) y `numero_items` (entero) |

"asignado" = además `vci_asignar` del caso C21 sobre `PLC_1/FB1`.

Nota: en el worker real, C13 con transacción activa revertiría (caso positivo
cubierto por la suite Python y por PRUEBAS_WINDOWS punto 5).

## Eventos de progreso (Fase 2)

Las operaciones largas (exportar, importar, compilar, aplicar_cambios,
escaneos, leer_bloques) emiten eventos SIN respuesta final antes de la
respuesta:

```json
{"evento": "progreso", "id": 7, "actual": 2, "total": 5, "texto": "exportar_bloques: FB1"}
```

Se distinguen de la respuesta final por el campo `evento` presente: si
una línea JSON descodificada tiene `evento == "progreso"`, es un evento
y el cliente lo entrega a su callback de progreso y sigue esperando; si
no, es la respuesta final (`ok`/`error`). Una petición sigue teniendo
UNA respuesta final, en el mismo orden.

## Cancelación

La operación `cancelar` (sin args; respuesta `{"cancelado": true}`) se
atiende **durante** una operación en curso, no solo en reposo:

- **Worker**: un hilo lector dedicado lee stdin en paralelo y, si la
  petición es `cancelar`, pone la bandera `ContextoTia.Cancelado` y
  responde al instante (con el `id` de la petición de `cancelar`). Las
  demás líneas se encolan y el hilo principal las procesa en orden:
  **solo el hilo principal toca Openness**. La respuesta de `cancelar`
  es la excepción al orden habitual: llega antes que la respuesta
  final de la operación en curso.
- **Cliente**: `cancelar()` salta el bloqueo de `ocupado` (es la única
  operación que lo hace) y espera su respuesta por `id`, sin robar la
  de la operación en curso (el lector despacha por `id`).
- Los lotes consultan la bandera ENTRE elemento y elemento (nunca a
  mitad de elemento) con `ComprobarCancelacion()`. Si la detectan,
  terminan con error tipado `cancelado` (`El trabajo fue cancelado.`).
  Con transacción abierta, el context manager `transaccion()` del
  cliente hace rollback. Compilar NO es cancelable:
  `compilar_plc`/`compilar_bloques` no consultan la bandera.

## Ocupado

Una segunda petición mientras hay una en curso devuelve error tipado
`ocupado` (`Hay un trabajo en curso: Espera a que termine.`) en vez de
esperar. El worker es síncrono: lo aplica el cliente. Única excepción:
`cancelar`, que salta el bloqueo de ocupado (ver Cancelación).

## Operaciones nuevas (Fase 2, 29–41)

Replica de `zc_suite/tia_ops` (ver `docs/PARIDAD.md`). Cada operación
nueva tiene un fichero por área en `worker/Operaciones/`.

### 29. `leer_bloques` — args `{"plc", "nombres": [str]}`

Subset por nombres, EN EL ORDEN PEDIDO; los inexistentes se saltan en
silencio. Respuesta: `{"bloques": [...]}` con el mismo DTO que
`escanear_bloques`.

### 30. `aplicar_cambios` — args `{"plc", "bloque", "cambios": {propiedad: valor}}`

Lote sobre un bloque en ORDEN_CAMBIO=("Number","Name"); claves
desconocidas -> `parametros_invalidos`. Exige `--permitir-escritura` y
transacción activa. Respuesta: `{"bloque": <nombre ORIGINAL>, "cambios": [{"propiedad", "valor"}]}`.

### 31. `compilar_plc` — args `{"plc"}`

FUERA de transacción (TIA no la admite dentro). Respuesta:
`{"tiene_errores": bool, "errores": [str], "avisos": [str], "resumen": str}`.

### 32. `compilar_bloques` — args `{"plc", "nombres": [str]}`

Lista vacía -> `parametros_invalidos` con el mensaje de la app.
Respuesta: `{"compilados": [{"nombre", "tiene_errores", "mensajes", "avisos", "era_inconsistente"}], "sin_cambios", "no_encontrados", "errores": [{"nombre", "error"}], "con_errores", "n_compilados_ok", "n_compilados_error", "n_sin_cambios", "n_no_encontrados", "n_errores"}`.

### 33. `leer_constantes` — args `{"plc", "tabla"}`

Respuesta: `{"constantes": [{"nombre", "valor"}]}`.

### 34. `cambiar_valor` — args `{"plc", "tabla", "nombre", "valor"}`

Exige escritura y transacción. Respuesta: `{"nombre", "valor"}`.
Relee y compara: si no cambió, error `fallo_silencioso` con valor
anterior y releído.

### 35. `renombrar_constante` — args `{"plc", "tabla", "nombre", "nuevo_nombre"}`

Equivalente de `renombrar` de la app (nombre inequívoco en el
protocolo). Respuesta: `{"nombre", "nuevo_nombre"}`.

### 36. `exportar_bloques` — args `{"plc", "destino", "nombres": [str]|null, "mantener_estructura": bool}`

Formato SimaticSD (`export_format="SimaticSD"`). `nombres` ausente o
`null` = todos; lista vacía -> `parametros_invalidos`. Respuesta:
`{"exportado_a", "cantidad", "nombres", "omitidos"}`.

### 37. `exportar_tablas` — args `{"plc", "destino", "nombres": [str]|null, "mantener_estructura": bool}`

SIN `export_format` (las tablas no lo aceptan). `mantener_estructura`
es OBLIGATORIO: con `false` la transacción muere al reimportar.
Respuesta: igual que `exportar_bloques`.

### 38. `importar_bloques` — args `{"plc", "origen", "carpeta_destino": ""}`

REGLA CRÍTICA: NO se pasa `target_folder_path` si `carpeta_destino`
está vacía (rompe el match UPDATE de V21); sin él TIA escanea
recursivamente y hace match por nombre conservando la ruta relativa.
Respuesta: `{"importado_de", "carpeta_destino", "num_ficheros", "ficheros": [relativas con "/"]}`.

### 39. `importar_tablas` — args `{"plc", "origen", "carpeta_destino": ""}`

Igual que `importar_bloques`, más `{"fallos": [{"fichero", "error"}]}`:
cada `.xml` se importa de una en una con `ImportOptions.Override` y un
fallo por fichero se registra en `fallos` sin abortar el resto.

### 40. `abrir_proyecto` — args `{"ruta"}`

Valida que el fichero existe en disco ANTES de abrir. Respuesta:
`{"abierto": true, "ruta"}`.

### 41. `cancelar` — sin args

Respuesta: `{"cancelado": true}`. Ver Cancelación.

> Nombre canónico único: `escanear_tipos_usuario` (op 27). El nombre de
> la app `escanear_tipos_de_usuario` (bloques.py:164) vive solo en
> `tia_ops_worker`, que llama a esa op; no hay alias en el protocolo.

## Casos de contrato C29–C41

| # | op | args | precondition | respuesta esperada |
|---|---|---|---|---|
| C29 | `leer_bloques` | `{"plc": "PLC_1", "nombres": ["FB1", "FALTA"]}` | conectado | ok; clave `bloques` (solo FB1) |
| C30 | `aplicar_cambios` | `{"plc": "PLC_1", "bloque": "FB1", "cambios": {"Number": 3}}` | transaccion | ok; claves `bloque`, `cambios` |
| C31 | `compilar_plc` | `{"plc": "PLC_1"}` | conectado | ok; claves `tiene_errores`, `errores`, `avisos`, `resumen` |
| C32 | `compilar_bloques` | `{"plc": "PLC_1", "nombres": ["FB1", "FALTA"]}` | conectado | ok; claves `compilados`, `sin_cambios`, `no_encontrados`, `errores`, `con_errores`, `n_*` |
| C33 | `leer_constantes` | `{"plc": "PLC_1", "tabla": "Variables"}` | conectado | ok; clave `constantes` |
| C34 | `cambiar_valor` | `{"plc": "PLC_1", "tabla": "Variables", "nombre": "POTENCIA", "valor": "42"}` | transaccion | ok; claves `nombre`, `valor` |
| C35 | `renombrar_constante` | `{"plc": "PLC_1", "tabla": "Variables", "nombre": "TIEMPO", "nuevo_nombre": "TIEMPO2"}` | transaccion | ok; claves `nombre`, `nuevo_nombre` |
| C36 | `exportar_bloques` | `{"plc": "PLC_1", "destino": <tmp>, "nombres": ["FB1"], "mantener_estructura": false}` | conectado | ok; claves `exportado_a`, `cantidad`, `nombres`, `omitidos` |
| C37 | `exportar_tablas` | `{"plc": "PLC_1", "destino": <tmp>, "mantener_estructura": true}` | conectado | ok; claves `exportado_a`, `cantidad`, `nombres`, `omitidos` |
| C38 | `importar_bloques` | `{"plc": "PLC_1", "origen": <tmp>}` | conectado | ok; claves `importado_de`, `carpeta_destino`, `num_ficheros`, `ficheros` |
| C39 | `importar_tablas` | `{"plc": "PLC_1", "origen": <tmp>}` | conectado | ok; mismas claves |
| C40 | `abrir_proyecto` | `{"ruta": <tmp>/Prueba.ap21}` | conectado | ok; claves `abierto`, `ruta` |
| C41 | `cancelar` | `{}` | — | ok; clave `cancelado` |
| C43 | `cancelar` durante `leer_bloques` | `{}` (en paralelo) | conectado, lote en curso | `cancelar` ok con `cancelado`; el lote termina con error `cancelado` entre elementos, con menos eventos de progreso que el total |
| C44 | segunda petición durante `dormir` | `{"segundos": 1.5}` | — | error `ocupado` (`Hay un trabajo en curso: Espera a que termine.`); la petición en curso sigue y termina ok |

C43 y C44 no son secuenciales: los cubren `python/tests/test_cancelacion.py`
y `test_tia_ops_worker.py::test_ocupado_segunda_peticion` contra el fake.